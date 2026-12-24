#!/usr/bin/env python3
"""
Brain Metadata Extractor
Uses Qwen to extract metadata from user thoughts/inputs
"""

import json
import subprocess
import psycopg2
from psycopg2.extras import RealDictCursor
import sys
import os
import paths  # noqa: F401 — single source of truth for paths
from paths import HERMES_DATA  # brain_auditor #277: bare HERMES_DATA at :687/:748
# raised NameError inside `except Exception: pass` — the guardian marker write
# and the vacation size-reduce read were both silently dead on this path.
import subprocess
import time as _time
import random
from datetime import datetime

# ── Loss cooldown helpers ─────────────────────────────────────────────────────
from hermes_file_lock import FileLock
from hermes_constants import LOSS_COOLDOWN_FILE, LOSS_COOLDOWN_BASE, LOSS_COOLDOWN_MAX, DEFAULT_TRADE_SIZE_USDT, HL_MIN_NOTIONAL_USDT, TRAILING_ACTIVATION_PCT, TRAILING_DISTANCE_PCT
from pnl_utils import compute_close_pnl, fee_notional

def _load_cooldowns() -> dict:
    try:
        with open(LOSS_COOLDOWN_FILE) as f:
            return json.load(f)
    except Exception:
        return {}

def _save_cooldowns(data: dict) -> None:
    try:
        with FileLock('loss_cooldowns'):
            with open(LOSS_COOLDOWN_FILE, 'w') as f:
                json.dump(data, f, indent=2)
    except Exception as e:
        print(f"[_save_cooldowns] FAILED: {e}")

def _record_loss_cooldown(token: str, direction: str) -> None:
    """Record a loss cooldown for token+direction. Guards against duplicates."""
    key = f"{token.upper()}:{direction.upper()}"
    data = _load_cooldowns()
    existing = data.get(key, {})
    if existing.get('reason') == 'loss':
        return  # pipeline already wrote it
    entry = data.get(key)
    if entry is None:
        streak = 1
    elif isinstance(entry, dict):
        streak = entry.get('streak', 0) + 1
    else:
        streak = 1
    hours = min(LOSS_COOLDOWN_BASE * (2 ** (streak - 1)), LOSS_COOLDOWN_MAX)
    expiry = _time.time() + (hours * 3600)
    # FIX brain_auditor #166 2026-10-26: reason was 'brain' but
    # signal_schema._is_loss_cooldown_active only honors ('loss','guardian') —
    # brain-written cooldowns were invisible to the decider (dead ladder).
    # Canonical writers (position_manager, hl-sync-guardian, pipeline) use
    # 'loss'/'guardian'; align brain with them.
    data[key] = {'expires': expiry, 'streak': streak, 'hours': hours, 'reason': 'loss'}
    _save_cooldowns(data)
    print(f"[brain.close_trade] LOSS COOLDOWN: {token} {direction} streak={streak} blocked for {hours:.1f}h")

# Database connection — use centralized secrets, fail fast if missing
try:
    from _secrets import BRAIN_DB_DICT
    DB_CONFIG = BRAIN_DB_DICT.copy()
    # Override port if not set in secrets
    DB_CONFIG.setdefault('port', 5432)
except ImportError:
    raise RuntimeError(
        "Cannot import _secrets.BRAIN_DB_DICT. "
        "Ensure /root/.hermes/.secrets.local exists with BRAIN_DB_PASSWORD set."
    )

OLLAMA_URL = "http://localhost:11434"
MODEL = "qwen2.5:1.5b"
EMBED_MODEL = "nomic-embed-text"

# Ollama health/robustness tracking
ollama_truncation_count = 0

EXTRACTION_PROMPT = """Extract structured metadata from the following thought/input.

Return ONLY valid JSON (no markdown, no explanation) with these fields:
- people: list of names of people mentioned
- topics: list of topics/subjects discussed
- action_items: list of action items or tasks mentioned
- sentiment: one of [positive, negative, neutral, mixed]
- entities: list of companies, products, or organizations
- summary: 1-sentence summary of the core idea

Input: "{content}"

Output JSON:"""

def call_ollama(prompt: str) -> dict:
    """Call Ollama API to extract metadata. Truncates prompts >3000 tokens."""
    global ollama_truncation_count

    # ── Context guard: truncate prompts >3000 tokens (rough: len/4) ─────────────
    rough_tokens = len(prompt) // 4
    if rough_tokens > 3000:
        prompt = prompt[-8000:]   # last ~2000 tokens
        ollama_truncation_count += 1
        print(f"[brain.py] Ollama prompt truncated ({rough_tokens}→~2000 tokens, "
              f"total truncations={ollama_truncation_count})")

    payload = {
        "model": MODEL,
        "prompt": prompt,
        "stream": False,
        "format": "json"
    }

    try:
        import requests as _req
        resp = _req.post(f"{OLLAMA_URL}/api/generate", json=payload, timeout=60)
        resp.raise_for_status()
        response = resp.json()
        raw_resp = response.get("response", "{}")

        # Validate response is valid JSON (prompt asks for JSON with people/topics/sentiment/etc)
        result = json.loads(raw_resp)
        if not isinstance(result, dict):
            print(f"[brain.py] Ollama response is not a dict: {type(result)}")
            return {}
        return result
    except Exception as e:
        print(f"[brain.py] Ollama call failed: {e}")
        return {}  # safe default

def get_embedding(text: str) -> list:
    """Get vector embedding for text using nomic-embed-text"""
    payload = {
        "model": EMBED_MODEL,
        "prompt": text
    }
    
    import requests as _req
    resp = _req.post(f"{OLLAMA_URL}/api/embeddings", json=payload, timeout=30)
    resp.raise_for_status()
    response = resp.json()
    return response.get("embedding", [])

def get_db_connection():
    """Get database connection"""
    return psycopg2.connect(
        host=DB_CONFIG['host'],
        port=DB_CONFIG['port'],
        database=DB_CONFIG['database'],
        user=DB_CONFIG['user'],
        password=DB_CONFIG['password']
    )

def store_thought(content: str, metadata: dict, source: str = "cli", session_id: str = None):
    """Store thought and metadata in database"""
    # Generate embedding
    print(f"Generating embedding...")
    embedding = get_embedding(content)
    
    conn = get_db_connection()
    try:
        with conn.cursor() as cur:
            # Insert thought with embedding
            cur.execute("""
                INSERT INTO thoughts (content, embedding, source, session_id)
                VALUES (%s, %s, %s, %s)
                RETURNING id
            """, (content, embedding, source, session_id))
            thought_id = cur.fetchone()[0]
            
            # Insert metadata
            for key, value in metadata.items():
                if isinstance(value, list):
                    for v in value:
                        cur.execute("""
                            INSERT INTO metadata (thought_id, key, value)
                            VALUES (%s, %s, %s)
                        """, (thought_id, key, str(v)))
                else:
                    cur.execute("""
                        INSERT INTO metadata (thought_id, key, value)
                        VALUES (%s, %s, %s)
                    """, (thought_id, key, str(value)))
            
            conn.commit()
            return thought_id
    finally:
        conn.close()

def extract_and_store(content: str, source: str = "cli", session_id: str = None) -> dict:
    """Main function: extract metadata and store"""
    # Build prompt
    prompt = EXTRACTION_PROMPT.format(content=content)
    
    # Extract metadata
    print(f"Extracting metadata...")
    metadata = call_ollama(prompt)
    
    # Store in database
    print(f"Storing thought in database...")
    thought_id = store_thought(content, metadata, source, session_id)
    
    return {"thought_id": thought_id, "metadata": metadata}

def search_memories(query: str, limit: int = 5) -> list:
    """Search memories by content (simple text search for now)"""
    conn = get_db_connection()
    try:
        with conn.cursor(cursor_factory=RealDictCursor) as cur:
            cur.execute("""
                SELECT t.id, t.content, t.created_at, t.source,
                       array_agg(json_build_object('key', m.key, 'value', m.value)) as metadata
                FROM thoughts t
                LEFT JOIN metadata m ON m.thought_id = t.id
                WHERE t.content ILIKE %s
                GROUP BY t.id
                ORDER BY t.created_at DESC
                LIMIT %s
            """, (f"%{query}%", limit))
            return cur.fetchall()
    finally:
        conn.close()

def semantic_search(query: str, limit: int = 5) -> list:
    """Search memories by semantic similarity (vector search)"""
    print(f"Generating query embedding...")
    query_embedding = get_embedding(query)
    
    conn = get_db_connection()
    try:
        with conn.cursor(cursor_factory=RealDictCursor) as cur:
            cur.execute("""
                SELECT t.id, t.content, t.created_at, t.source,
                       1 - (t.embedding <=> %s::vector) as similarity,
                       array_agg(json_build_object('key', m.key, 'value', m.value)) as metadata
                FROM thoughts t
                LEFT JOIN metadata m ON m.thought_id = t.id
                WHERE t.embedding IS NOT NULL
                GROUP BY t.id
                ORDER BY t.embedding <=> %s::vector
                LIMIT %s
            """, (query_embedding, query_embedding, limit))
            return cur.fetchall()
    finally:
        conn.close()

def get_stats() -> dict:
    """Get brain statistics"""
    conn = get_db_connection()
    try:
        with conn.cursor(cursor_factory=RealDictCursor) as cur:
            cur.execute("""
                SELECT 
                    (SELECT COUNT(*) FROM thoughts) as total_thoughts,
                    (SELECT COUNT(*) FROM metadata) as total_metadata,
                    (SELECT MIN(created_at) FROM thoughts) as oldest_thought,
                    (SELECT MAX(created_at) FROM thoughts) as newest_thought
            """)
            return dict(cur.fetchone())
    finally:
        conn.close()

def add_tag(thought_id: int, tag: str) -> bool:
    """Add a tag to a thought"""
    conn = get_db_connection()
    try:
        with conn.cursor() as cur:
            cur.execute("""
                INSERT INTO meta_tags (thought_id, tag)
                VALUES (%s, %s)
                ON CONFLICT DO NOTHING
            """, (thought_id, tag.lower()))
            conn.commit()
            return cur.rowcount > 0
    finally:
        conn.close()

def link_thoughts(source_id: int, target_id: int, link_type: str = "related") -> bool:
    """Link two thoughts together"""
    conn = get_db_connection()
    try:
        with conn.cursor() as cur:
            cur.execute("""
                INSERT INTO thought_links (source_id, target_id, link_type)
                VALUES (%s, %s, %s)
                ON CONFLICT (source_id, target_id) DO NOTHING
            """, (source_id, target_id, link_type))
            conn.commit()
            return cur.rowcount > 0
    finally:
        conn.close()

def get_related_thoughts(thought_id: int) -> list:
    """Get all related thoughts"""
    conn = get_db_connection()
    try:
        with conn.cursor(cursor_factory=RealDictCursor) as cur:
            cur.execute("""
                SELECT t.id, t.content, t.created_at, tl.link_type
                FROM thought_links tl
                JOIN thoughts t ON t.id = tl.target_id
                WHERE tl.source_id = %s
                UNION
                SELECT t.id, t.content, t.created_at, tl.link_type
                FROM thought_links tl
                JOIN thoughts t ON t.id = tl.source_id
                WHERE tl.target_id = %s
                ORDER BY created_at DESC
            """, (thought_id, thought_id))
            return cur.fetchall()
    finally:
        conn.close()

def get_thoughts_by_tag(tag: str) -> list:
    """Get all thoughts with a specific tag"""
    conn = get_db_connection()
    try:
        with conn.cursor(cursor_factory=RealDictCursor) as cur:
            cur.execute("""
                SELECT t.id, t.content, t.created_at, t.source
                FROM thoughts t
                JOIN meta_tags mt ON mt.thought_id = t.id
                WHERE mt.tag = %s
                ORDER BY t.created_at DESC
            """, (tag.lower(),))
            return cur.fetchall()
    finally:
        conn.close()

def validate_levels(side: str, entry: float, sl, target, signal: str = None) -> None:
    """Wrong-side level guard (bug_hunter F-1 2026-11-12, F-MED-1 sentinel
    exemption, V-1/V-2 hardening): levels must sit ≥0.1% on the profit side of
    entry (round-trip fees ~0.09%) — a wrong-side level births a loss-labeling
    "TP hit" (#16873/#16878 class). 0/None = unset or the ATR-deferral
    SENTINEL (decider delayed entries pass --sl 0 --target 0 for
    position_manager._collect_atr_updates to fill on the first cycle) → exempt
    for NON-managed adds only (V-2: a managed trade never gets an ATR
    first-set — a 0 level there = a ride with no TP/SL). V-1: side is
    normalized and unknown sides raise — no silent validation skip.
    Raises ValueError; CLI maps it to parser.error (pre-side-effect).
    """
    side = str(side).lower()
    if side not in ("long", "short"):
        raise ValueError(f"unknown side {side!r} — validation would silently skip")
    if not entry or entry <= 0:
        return
    _managed = False
    if signal:
        try:
            from manual_exit_manager import is_managed_signal as _ims
            _managed = _ims(str(signal))
        except Exception:
            _managed = False
    if target:
        if side == "short" and target > entry * 0.999:
            raise ValueError(f"target {target} wrong-side: short needs "
                             f"≥0.1% below entry {entry}")
        if side == "long" and target < entry * 1.001:
            raise ValueError(f"target {target} wrong-side: long needs "
                             f"≥0.1% above entry {entry}")
    elif _managed:
        raise ValueError(f"managed signal {signal} needs an explicit target — "
                         f"0/None is only an ATR-deferral sentinel for "
                         f"non-managed adds")
    if sl:
        if side == "short" and sl < entry * 1.001:
            raise ValueError(f"sl {sl} wrong-side: short needs "
                             f"≥0.1% above entry {entry}")
        if side == "long" and sl > entry * 0.999:
            raise ValueError(f"sl {sl} wrong-side: long needs "
                             f"≥0.1% below entry {entry}")
    elif _managed:
        raise ValueError(f"managed signal {signal} needs an explicit stop-loss — "
                         f"0/None is only an ATR-deferral sentinel for "
                         f"non-managed adds")

def _fill_time_rsi(token: str):
    """Fill-time rsi_14 for the SHORT money gate when the caller attested nothing.

    brain_auditor #273 (2026-11-17): trade_watchdog's pending fills pass no
    --signal-rsi-14 / --signal-metadata-json, so the floor check ran with
    _rsi_chk=None and skipped — while #117's backfill (which stamps the RSI)
    runs AFTER the check. Measured leak: 21/21 knife-zone (<35) SHORT fills
    in 30d are ai-trader-pending, all meta_source=brain_add_entry_backfill,
    net -$0.57 (BANANA lesson unenforced on this path). Fail-open on error
    (same behavior as pre-fix when enrichment is unavailable)."""
    try:
        from signal_schema import _enrich_indicators
        rsi = (_enrich_indicators(token) or {}).get('rsi_14')
        return float(rsi) if rsi is not None else None
    except Exception:
        return None

def _prearmed_add_band_ok(direction: str, rsi) -> bool:
    """D2.3 (CEO 2026-11-21): prearmed ladder-ADD RSI band. False = block."""
    if rsi is None:
        return True  # fail-open — matches enrichment-miss behavior
    from hermes_constants import OVERSOLD_SHORT_RSI_MAX, SIGNAL_FILTER_RSI_MAX
    try:
        rsi = float(rsi)
    except (TypeError, ValueError):
        return True  # uncoercible RSI fails open (a band block must
        # never become a terminal error / rung burn — agent-5 LOW)
    if direction == 'SHORT':
        return rsi >= OVERSOLD_SHORT_RSI_MAX
    return rsi <= SIGNAL_FILTER_RSI_MAX

def add_trade(token: str, side_type: str, amount_usdt: float, entry_price: float,
               exchange: str = "Hyperliquid", strategy: str = None, paper: bool = False,
               stop_loss: float = None, target: float = None, server: str = "Hermes",
               signal: str = None, confidence: float = None, address: str = None,
               sl_group: str = "control", sl_distance: float = None,
               trailing_activation: float = None, trailing_distance: float = None,
               trailing_phase2_dist: float = None,
               leverage: int = 1, experiment: str = None,
               flipped_from_trade: bool = False,
               prearmed: bool = False,
               prearmed_add: bool = False,
               band_exempt: bool = False,
               dup_exempt: str = None,
               regime: str = None,
               volatility_regime: str = None,  # NEW: FLAT/NORMAL/HIGH/EXTREME
               # ── Signal indicator fields (captured at entry from hotset) ──
               signal_z_score: float = None,
               signal_rsi_14: float = None,
                order_type: str = "Market",
                limit_px: float = None,
                maker_window_s: float = None,
               signal_macd_hist: float = None,
               signal_macd_value: float = None,
               signal_macd_signal: float = None,
               signal_momentum_state: str = None,
               signal_z_score_tier: str = None,
               signal_decision: str = None,
               signal_leverage: int = None,
               signal_created_at: str = None,
               # ── A/B test variant tags ──
               test_sl_variant: str = None,
               test_timing_variant: str = None,
               test_trailing_variant: str = None,
               # ── JSONB catch-all for future signal indicators ──
               # Stores arbitrary signal values: {accel_300: {conf: 85}, rs: {bounce: true}}
               # Eliminates need for per-signal columns — new signals just write to this dict.
               signal_metadata: dict = None,
               exp_metadata: dict = None,
               is_manual: bool = False,
               force: bool = False):
    """
    Add a new trade. HL-first: open on Hyperliquid FIRST, write to local DB only
    if HL confirms. Eliminates phantom trades (DB writes deleted when HL fails,
    leaving consumed signals with no corresponding position).

    is_manual=True: direct CEO command — bypasses vacation pause marker.
    force=True: deliberate second tranche — bypasses the same-coin duplicate
    guard (protocol §7 adds). NEVER passed by the automated pipeline.
    prearmed=True: PRE-ARMED LEVEL ORDER (the ladder rungs / CEO arms via
    the pending-order pipeline) — skips ONLY the SHORT knife/floor RSI
    gates (BANANA <35 / HARD_FLOOR): the entry is a committed
    structure-level order with explicit SL/TP, serial + stacking guarded,
    and the CEO directive 2026-11-20 is 'we need to catch these shorts'.
    Every OTHER gate stays (dup, kill switch, vacation, shape,
    validate_levels, blacklist/penalty paths).
    prearmed_add=True: ladder ADD on a prearmed level (CEO D2.3 2026-11-21)
    — re-applies the RSI band first-entry --prearmed skips (SHORT < 35 /
    LONG > 75 rejected); RSI None fails open.
    """
    import sys, os, random

    # ── Normalize direction ──────────────────────────────────────────────
    side_type = side_type.lower() if side_type else 'long'
    direction = 'LONG' if side_type == 'long' else 'SHORT'

    # ── Prearmed ADD RSI band (CEO D2.3 2026-11-21 — band applies to ADDS
    # only; first entries keep prearmed catchability). RSI resolution
    # mirrors the SHORT money gate below: caller → signal_metadata →
    # fill-time enrichment, fail-open when None.
    if prearmed and prearmed_add:
        _band_rsi = signal_rsi_14
        _band_meta = signal_metadata
        if isinstance(_band_meta, str):
            try:
                _band_meta = json.loads(_band_meta)
            except Exception:
                _band_meta = None
        if _band_rsi is None and isinstance(_band_meta, dict):
            _band_rsi = _band_meta.get('rsi_14', _band_meta.get('rsi'))
        if _band_rsi is None:
            _band_rsi = _fill_time_rsi(token)
        if not _prearmed_add_band_ok(direction, _band_rsi):
            from hermes_constants import (OVERSOLD_SHORT_RSI_MAX,
                                          SIGNAL_FILTER_RSI_MAX)
            # RIP-ADD EXEMPTION (CEO 2026-11-23: "as it rips through we
            # should be adding" — three rip-adds were band-killed at RSI
            # 77-91 in one straight-up move). An escape-qualified fill
            # (band_exempt) skips ONLY the LONG-add ceiling: the rip's
            # momentum IS the quality. The SHORT knife (RSI < 35) is
            # NEVER exempt — the BANANA lesson stands untouched.
            if band_exempt and direction == 'LONG':
                print(f"[brain.py] rip-add band exemption (CEO 2026-11-23): {token} LONG ADD RSI {_band_rsi} > ceiling — escape-qualified fill, ceiling skipped (knife/short side never exempt)")
            elif direction == 'SHORT':
                print(f"[brain.py] ❌ REJECTED: {token} {direction} — prearmed ADD SHORT RSI {_band_rsi} < knife {OVERSOLD_SHORT_RSI_MAX} (D2.3 band: adds need quality, first entries catch)")
                return None
            else:
                print(f"[brain.py] ❌ REJECTED: {token} {direction} — prearmed ADD LONG RSI {_band_rsi} > ceiling {SIGNAL_FILTER_RSI_MAX} (D2.3 band: adds need quality, first entries catch)")
                return None

    # ── SHORT oversold hard floor (defense-in-depth, all entry paths) ────
    # Root cause 2026-10-06: LTC pump-chain- SHORT entered with entry_rsi_14=9.90
    # via brain.py trade add. decider_run CTX-GATE/EXEC floors exist, but this
    # path is the final money gate — reject extreme oversold SHORTs here too.
    # CEO UNCLOG flip #1 (consult 20261022T144234Z, T directive 2026-10-22 14:39):
    # knife (< OVERSOLD_SHORT_RSI_MAX) rejects on EVERY path (BANANA lesson);
    # band [35, HARD_FLOOR) allowed only under BTC bear structure — otherwise the
    # ctx/exec exemptions die here at the final gate (approval→exec→brain
    # contradiction → FAILED claim + hotset cooldown). Bear-query errors fail
    # CLOSED (block), mirroring the decider helper.
    if direction == 'SHORT' and prearmed:
        print(f"[brain.py] \u23ed PREARMED {token} SHORT: knife/floor RSI gate "
              f"skipped (pre-armed level order — structure/SL govern)")
    if direction == 'SHORT' and not prearmed:
        try:
            from hermes_constants import (SHORT_RSI_HARD_FLOOR, SHORT_RSI_HARD_FLOOR_JUP_YOLO,
                                          OVERSOLD_SHORT_RSI_MAX)
            # CEO 2026-10-30 Option D: jup_yolo_mirrored gets floor 35 (carve-out,
            # same shape as pump-chain) — floor 45 here would create the
            # approval→brain zombie the decider carve-out exists to prevent.
            # Knife (< OVERSOLD_SHORT_RSI_MAX=35) stays GLOBAL: below 35
            # is still rejected on this path (BANANA).
            from directional_block import is_giant_source
            _floor = (SHORT_RSI_HARD_FLOOR_JUP_YOLO
                      if is_giant_source(signal) else SHORT_RSI_HARD_FLOOR)
            _rsi_chk = signal_rsi_14
            if _rsi_chk is None and signal_metadata:
                if isinstance(signal_metadata, str):
                    import json as _j
                    try:
                        signal_metadata = _j.loads(signal_metadata)
                    except Exception:
                        signal_metadata = None
                if isinstance(signal_metadata, dict):
                    _rsi_chk = signal_metadata.get('rsi_14', signal_metadata.get('rsi'))
            if _rsi_chk is None:
                # #273: un-attested fill (pending/manual pass nothing) — enrich
                # fill-time RSI so knife/floor apply on EVERY path. Stored
                # metadata is untouched here (#117 backfill below still owns it).
                _rsi_chk = _fill_time_rsi(token)
                if _rsi_chk is None:
                    # bug_hunter #273 MEDIUM: enrichment miss (sparse candles)
                    # fails open — make the hole visible instead of silent.
                    print(f"[brain.py] ⚠️ {token} SHORT money gate: no RSI "
                          f"(caller+metadata empty, enrichment empty) — "
                          f"gate SKIPPED fail-open")
            if _rsi_chk is not None and float(_rsi_chk) < _floor:
                _rsi_chk = float(_rsi_chk)
                if _rsi_chk < OVERSOLD_SHORT_RSI_MAX:
                    print(f"[brain.py] ❌ REJECTED: {token} {direction} — SHORT RSI {_rsi_chk} < knife {OVERSOLD_SHORT_RSI_MAX} (BANANA lesson — no bearish override ever)")
                    return None
                _bear_exempt = False
                # EXPIRY (brain_auditor #102): flip#1 waiver expiry was read by nothing;
                # fail-closed here so the final money gate reverts to pre-waiver blocking.
                try:
                    from waiver_expiry import flip1_active as _flip1
                    _flip1_on = _flip1()
                except Exception:
                    _flip1_on = False
                try:
                    import sqlite3 as _s3
                    _s3_conn = _s3.connect(os.path.join(paths.HERMES_DATA, 'continuum.db'), timeout=3)
                    try:
                        _s3_row = _s3_conn.execute(
                            "SELECT linreg_direction, ts FROM continuum_states "
                            "WHERE token='BTC' ORDER BY ts DESC LIMIT 1"
                        ).fetchone()
                    finally:
                        _s3_conn.close()
                    if (_flip1_on and _s3_row and _s3_row[1] and (_time.time() - _s3_row[1]) < 600
                            and _s3_row[0] in ('LEAN_BEAR', 'BEAR')):
                        _bear_exempt = True
                except Exception:
                    _bear_exempt = False  # fail-closed: no bear data → block
                if not _bear_exempt:
                    print(f"[brain.py] ❌ REJECTED: {token} {direction} — SHORT RSI {_rsi_chk} < HARD_FLOOR {_floor} (extreme oversold)")
                    return None
                print(f"[brain.py] ✅ UNCLOG: {token} {direction} — SHORT RSI {_rsi_chk} < {_floor} allowed — BTC bearish structure (oversold = continuation)")
        except Exception:
            pass  # non-fatal — other gates still apply

    # ── Auto-compute volatility regime if not provided ───────────────────
    if volatility_regime is None:
        try:
            from signal_schema import _get_volatility_regime
            volatility_regime = _get_volatility_regime(token)
        except Exception:
            volatility_regime = 'UNKNOWN'

    # ── Entry metadata backfill (brain_auditor #117, 2026-10-24) ─────────
    # Root cause: callers that omit --signal-metadata-json (trade_watchdog
    # _exec_pending_order is the live one) insert '{}' → every meta-keyed
    # read is blind for that fill: trade_watchdog meta_rsi, feature_recorder
    # DRIFT-E entry_rsi_14, and all offline counterfactuals. Measured 14d:
    # 37 closed trades with no meta.rsi_14, incl. 14/14 ai-trader-pending
    # (14.3% WR, -$0.30 = worst signal). One chokepoint covers all callers.
    # PLACEMENT IS LOAD-BEARING: runs AFTER the SHORT hard-floor check above
    # (which reads the caller's metadata) and BEFORE the _cluster_size block,
    # which would see a dict where it previously saw None — cluster_size is
    # never set here, so _cluster_size stays 1 and sizing is unchanged.
    # ponytail: rsi_14 only — the one field every gate/counterfactual reads.
    if not signal_metadata or (isinstance(signal_metadata, dict)
                               and signal_metadata.get('rsi_14') is None):
        try:
            from signal_schema import _enrich_indicators as _enrich_meta
            _en = _enrich_meta(token) or {}
            if _en.get('rsi_14') is not None:
                _base = signal_metadata if isinstance(signal_metadata, dict) else {}
                _base['rsi_14'] = _en['rsi_14']  # direct assign: guard matches an explicit null too
                _base.setdefault('meta_source', 'brain_add_entry_backfill')
                signal_metadata = _base
        except Exception as _meta_bf_e:
            print(f'[brain.py] ⚠️ {token} {direction} metadata backfill skipped: '
                  f'{type(_meta_bf_e).__name__}: {_meta_bf_e}')

    # brain_auditor #277: stamp BTC tape state on this path (zero-behavior —
    # write-only, no gate reads these keys; same source as decider_run #191).
    # Pending fills (trade_watchdog -> brain.py trade add) pass no
    # --signal-metadata-json, so the #117 rsi-only backfill left btc_ema300_*
    # absent on 38/192 (20%) of 14d closes — all ai-trader-pending — blinding
    # the tape-at-long re-measure (due 2026-11-29) to a fifth of the book.
    if not (isinstance(signal_metadata, dict)
            and 'btc_ema300_position' in signal_metadata):
        try:
            import sqlite3 as _sq3
            _tape_c = _sq3.connect(
                os.path.join(paths.HERMES_DATA, 'continuum.db'), timeout=3)
            try:
                _tape_row = _tape_c.execute(
                    "SELECT price, ema300, ema300_position, ema300_duration, "
                    "trend_quality, ts FROM continuum_states WHERE token='BTC' "
                    "AND timeframe='1m' ORDER BY ts DESC LIMIT 1").fetchone()
            finally:
                _tape_c.close()
            if _tape_row and _tape_row[5] and (_time.time() - _tape_row[5]) < 600:
                _tbase = signal_metadata if isinstance(signal_metadata, dict) else {}
                if _tape_row[1] and _tape_row[0] is not None:
                    _tbase['btc_ema300_dist_pct'] = round(
                        (float(_tape_row[0]) - float(_tape_row[1]))
                        / float(_tape_row[1]) * 100, 4)
                _tbase['btc_ema300_position'] = _tape_row[2]
                _tbase['btc_ema300_duration'] = _tape_row[3]
                _tbase['btc_trend_quality'] = _tape_row[4]
                _tbase.setdefault('meta_source', 'brain_add_entry_backfill')
                signal_metadata = _tbase
        except Exception as _tape_e:
            print(f'[brain.py] ⚠️ {token} {direction} tape stamp skipped: '
                  f'{type(_tape_e).__name__}: {_tape_e}')

    # ── Step 1: Pre-flight checks ───────────────────────────────────────

    # Block conf-1s at the trade entry level
    if strategy and strategy.startswith('Hermes-conf-'):
        try:
            num = int(strategy.split('-')[-1].rstrip('s'))
            if num == 1:
                print(f"✗ REJECTED: {token} {side_type} — conf-1s (single-source, min 2 required)")
                print(f"  Signal: '{signal}' | Strategy: '{strategy}'")
                return None
        except (ValueError, IndexError):
            pass
    if signal == 'conf-1s':
        print(f"✗ REJECTED: {token} {side_type} — conf-1s (single-source, min 2 required)")
        return None

    # Block noisy signal sources
    NOISE_SIGNALS = {'pct-hermes', 'vel-hermes', 'rsi-hermes'}
    if signal in NOISE_SIGNALS:
        print(f"✗ REJECTED: {token} {side_type} — noisy signal source '{signal}' blocklisted")
        return None

    # ── Step 2: HL-first — open on Hyperliquid before any DB write ─────
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    # paths already imported at module level (line 13)
    from hyperliquid_exchange import (mirror_open, hype_coin,
                                       is_live_trading_enabled, is_delisted)

    # ── AUDIT: Log open attempt BEFORE any HL/DB call ──────────────────────────
    try:
        from audit_logger import (trade_open_attempt, trade_open_success, trade_open_failed)
        trade_open_attempt(
            token=token.upper(), direction=direction,
            signal=signal or '', entry_price=float(entry_price),
            amount_usdt=float(amount_usdt) if amount_usdt else 0.0,
            source='add_trade')
    except Exception as _a:
        pass  # Never let audit crash the trade path

    # manual CEO trades bypass the vacation pause marker — only the constant gates them
    print(f"[brain.py] DEBUG is_live_trading_enabled(is_manual={is_manual}) = {is_live_trading_enabled(is_manual=is_manual)}")
    if not is_live_trading_enabled(is_manual=is_manual):
        print(f"[brain.py] ❌ REJECTED: {token} {direction} — live_trading is DISABLED")
        print(f"[brain.py] DEBUG token={token}, direction={direction}, entry_price={entry_price}, paper={paper}")
        return None

    if is_delisted(token):
        print(f"[brain.py] ❌ REJECTED: {token} {direction} — delisted on Hyperliquid")
        return None

    hype_token = hype_coin(token)

    # Blacklist check
    # CEO 2026-10-30 Option D: central helper — jup_yolo_mirrored exempt from
    # SHORT_BLACKLIST only; `signal` carries the source string.
    from directional_block import is_directional_blocked, directional_block_reason
    if is_directional_blocked(hype_token, direction, signal):
        bl = directional_block_reason(hype_token, direction)
        print(f"[brain.py] ❌ REJECTED: {token} {direction} — blocked by {bl}")
        return None

    # ── Minimum notional check: reject trades below HL minimum ─────────────
    # HL minimum notional is $11 (HL_MIN_NOTIONAL_USDT = $10 + $1 buffer).
    # Trades below this may fail on HL or have severe slippage.
    # Check signal-level amount_usdt as a proxy since actual HL notional
    # isn't known until after mirror_open fills.
    effective_amount = amount_usdt if amount_usdt is not None else DEFAULT_TRADE_SIZE_USDT
    if effective_amount < HL_MIN_NOTIONAL_USDT:
        print(f"[brain.py] ❌ REJECTED: {token} {direction} — amount_usdt={effective_amount} < HL_MIN={HL_MIN_NOTIONAL_USDT} (would fail on HL)")
        return None

    # Duplicate open check (local DB constraint)
    # HEDGE: '-hedge' experiment rows are invisible to gating — they must not
    # block (or be blocked by) real opens (spec 2026-11-23).
    conn_check = get_db_connection()
    cur_check = conn_check.cursor()
    cur_check.execute(
        "SELECT id, direction FROM trades WHERE token=%s AND server=%s AND status='open' "
        "AND (signal IS NULL OR signal NOT LIKE '%%-hedge') ORDER BY id DESC LIMIT 1",
        (token, server))
    dup_row = cur_check.fetchone()
    # the exemption is scoped THREE ways (the re-audit): the SAME direction
    # (an opposite open on HL's netted book would flip the position), the
    # source seen EITHER as the signal (signal_type wins the insert race and
    # is often foreign on merged rows — live evidence jup_yolo_long) OR the
    # strategy (Hermes-{source} always carries the merged source), and only
    # for the trendline substring.
    _dup_exempt_hit = bool(dup_row and dup_exempt
                           and (dup_row[1] or '').upper() == (direction or '').upper()
                           and (dup_exempt in (signal or '')
                                or dup_exempt in (strategy or '')))
    if dup_row and not force and not _dup_exempt_hit:
        print(f"[brain.py] ❌ REJECTED: {token} {direction} — DUPLICATE: open trade exists in PostgreSQL (id={dup_row[0]})")
        cur_check.close(); conn_check.close()
        return None
    if _dup_exempt_hit:
        print(f"[brain.py] ➕ DUP-EXEMPT ({dup_exempt}): second {direction} row on {token} allowed alongside open trade id={dup_row[0]} (the trendline add)")
    if dup_row and force:
        print(f"[brain.py] ⚠️ FORCE: second tranche on {token} alongside open trade id={dup_row[0]} (CEO --force)")
    cur_check.close(); conn_check.close()
    if not dup_row:
        print(f"[brain.py] ✔ no duplicate open in PostgreSQL for {token}")

    # ── Stale orphan check: reject if DB has a zombie open trade with no HL position ──
    # These are trades left behind by failed mirror_open attempts or guardian orphan
    # closes that didn't clean up properly. Re-opening over them causes double entries.
    try:
        conn_orphan = get_db_connection()
        cur_orphan = conn_orphan.cursor()
        # HEDGE: '-hedge' rows carry a real hl_entry_price and are never orphans —
        # exclude so a lingering hedge twin can't fail the next open as "stale".
        cur_orphan.execute("""
            SELECT id, paper, hl_entry_price, open_time
            FROM trades
            WHERE token=%s AND server=%s AND status='open'
              AND (hl_entry_price IS NULL OR hl_entry_price = 0)
              AND (signal IS NULL OR signal NOT LIKE '%%-hedge')
            LIMIT 1
        """, (token, server))
        orphan_row = cur_orphan.fetchone()
        cur_orphan.close(); conn_orphan.close()
        if orphan_row:
            oid, paper_val, hl_ep, open_time = orphan_row
            age_hrs = (datetime.now() - open_time).total_seconds() / 3600 if open_time else 0
            print(f"[brain.py] \u274c REJECTED: {token} — STALE ORPHAN: {token} id={oid} hl_ep={hl_ep} age={age_hrs:.1f}h — rejecting to prevent double-entry")
            return None
    except Exception as orphan_err:
        print(f"[brain.py] stale orphan check error for {token}: {orphan_err} — proceeding anyway")

    # A/B params (needed for HL order sizing)
    if sl_distance is None:
        groups = {"control": 0.03, "test_a": 0.015, "test_b": 0.01}
        sl_group = random.choice(list(groups.keys()))
        sl_distance = groups[sl_group]
    if trailing_activation is None:
        trailing_activation = TRAILING_ACTIVATION_PCT
    if trailing_distance is None:
        trailing_distance = TRAILING_DISTANCE_PCT

    leverage = max(1, int(leverage))  # caller (decider_run.py:2415) already caps at 5x

    # ── RACE CONDITION FIX: Write marker BEFORE mirror_open ────────────────
    # Guardian checks this file to skip orphan creation for recently opened trades.
    # Must be written BEFORE mirror_open to prevent guardian from seeing HL position
    # before DB record exists.
    # Uses file lock to prevent TOCTOU race where concurrent writes overwrite each other.
    try:
        import fcntl
        _marker_path = os.path.join(HERMES_DATA, 'guardian_recently_opened.json')
        _marker_fd = open(_marker_path, 'r+' if os.path.exists(_marker_path) else 'w+')
        try:
            fcntl.flock(_marker_fd, fcntl.LOCK_EX)
            _marker = {}
            try:
                _marker = json.loads(_marker_fd.read())
            except (json.JSONDecodeError, ValueError):
                _marker = {}
            _marker_fd.seek(0)
            _marker_fd.truncate()
            _marker[token.upper()] = _time.time()
            _marker = {k: v for k, v in _marker.items() if _time.time() - v < 60}
            json.dump(_marker, _marker_fd)
            _marker_fd.flush()
        finally:
            fcntl.flock(_marker_fd, fcntl.LOCK_UN)
            _marker_fd.close()
    except Exception:
        pass  # non-fatal (FIX 2026-10-08, BUG-029: removed duplicate unreachable `except Exception: pass` — artifact of a botched edit)

    # ── Step 3: mirror_open on HL ──────────────────────────────────────
    # Cluster size multiplier: multiple pro traders agreeing = bigger position
    _cluster_size = 1
    if signal_metadata and isinstance(signal_metadata, dict):
        _cluster_size = int(signal_metadata.get('cluster_size', 1) or 1)
    _size_mult = 1.0
    _cluster_mult = 1.0   # brain-owned input only (kept separate — see BUG-070 honored path)
    if _cluster_size > 1:
        from hermes_constants import HL_COPY_CLUSTER_SIZE_MULT
        _size_mult = 1.0 + (_cluster_size - 1) * HL_COPY_CLUSTER_SIZE_MULT
        _cluster_mult = _size_mult
        print(f"[brain.py] 📊 Cluster bonus: {_cluster_size} traders → size_mult={_size_mult:.2f}")

    # Apply favorites/losers multiplier (direction-specific)
    try:
        from decider_run import _get_favorite_size_mult
        _fav_mult = _get_favorite_size_mult(token, direction)
        if _fav_mult != 1.0:
            _size_mult *= _fav_mult
            print(f"[brain.py] ❤️ Favorites multiplier ({direction}): {_fav_mult:.1f}x → size_mult={_size_mult:.2f}")
    except Exception:
        pass

    # brain_auditor #197: stamp final size_mult into _signal_metadata (zero behavior —
    # no gate reads it; base size drifts with account balance so amount-forensics on
    # exact multiples like 22.10=2.0x cannot reconstruct Hall-of-Fame boosts later)
    try:
        if isinstance(signal_metadata, dict):
            signal_metadata['size_mult'] = round(float(_size_mult), 4)
    except Exception:
        pass

    # Compute pre-computed size and pass to mirror_open
    from hyperliquid_exchange import _get_trade_size_usdt as _get_hl_base_size
    _base_size = _get_hl_base_size()
    # FIX 2026-10-21 (bug_hunter HIGH): apply vacation size-reduce here too.
    # brain.py recomputes size directly from _get_hl_base_size(), bypassing
    # decider_run's _get_dynamic_position_size() which reads the size-reduce flag.
    # Without this, the size-reduce multiplier is discarded for every trade.
    try:
        _sr_path = os.path.join(HERMES_DATA, 'vacation_size_reduce.json')
        if os.path.exists(_sr_path):
            with open(_sr_path) as _sr_f:
                _sr = json.load(_sr_f)
            if _sr.get('size_reduce'):
                _base_size = _base_size * _sr.get('size_multiplier', 0.3)
    except Exception:
        pass
    # BUG-070 FIX (2026-10-30, main-session): HONOR the caller's size argument.
    # Previously brain DISCARDED amount_usdt and rebuilt base×(cluster×favorite),
    # silently killing every decider-side multiplier — the CEO-labeled winner-cell
    # 1.25x logged 'x1.25' while HL received $11.11 (CAKE #16535: decider arg
    # 12.375, actual 11.1097), amplitude likewise. The decider has already applied
    # dynamic base + size-reduce + favorite + amplitude + winner-cell + HL_MIN
    # floor; manual-trade skill says AMOUNT *is* the size. Apply only the cluster
    # bonus (brain's own metadata input). Fallback (no/short arg) keeps legacy math.
    if amount_usdt and float(amount_usdt) >= HL_MIN_NOTIONAL_USDT:
        _precomputed_size = float(amount_usdt) * _cluster_mult
        print(f"[brain.py] ⚖️ size honored from arg: ${float(amount_usdt):.2f} × cluster {_cluster_mult:.2f} "
              f"→ ${_precomputed_size:.2f} (was: discarded, base×mults)")
    else:
        _precomputed_size = _base_size * _size_mult
    # FIX 2026-10-12 (code review RISK 1): this chain bypasses every cap in
    # decider_run (they cap _trade_size, not this override) and relies solely on
    # mirror_open's epsilon gate. Any future multiplier added to _size_mult would
    # compound into an uncapped product. Cap here for defense-in-depth — mirror_open
    # skips its own sizing entirely when size_usdt_override is passed.
    _precomputed_size = max(_precomputed_size, HL_MIN_NOTIONAL_USDT)
    print(f"[brain.py] → mirror_open({hype_token}, {direction}, entry_price={entry_price}, leverage={leverage}, size_mult={_size_mult}, size_usdt=${_precomputed_size:.2f}, is_manual={is_manual})")
    result = mirror_open(hype_token, direction, float(entry_price), leverage=leverage, size_mult=_size_mult, size_usdt_override=_precomputed_size, is_manual=is_manual,
                         order_type=order_type, limit_px=limit_px,
                         maker_window_s=maker_window_s)
    print(f"[brain.py] ← mirror_open returned: success={result.get('success')}, "
          f"size={result.get('size')}, total_sz={result.get('total_sz')}, "
          f"notional_usdt={result.get('notional_usdt')}, entry_price={result.get('entry_price')}")
    # 2026-12-11 accuracy fix: record the CONFIRMED venue leverage, not the
    # request (the unchecked updateLeverage let BTC positions sit at the
    # venue's 40 while the record said 10 — the risk gates then read 4× the
    # real liquidation room). Falls back to the request when the readback
    # is unavailable.
    _conf_lev = result.get("leverage_confirmed")
    if _conf_lev and int(_conf_lev) != int(leverage or 0):
        print(f"[brain.py] ⚠️ {hype_token} leverage: requested {leverage}x, "
              f"venue CONFIRMED {_conf_lev}x — recording {_conf_lev}")
        leverage = int(_conf_lev)
    if not result.get("success"):
        print(f"[brain.py] ❌ mirror_open FAILED for {hype_token}: {result.get('message')}")
        return None   # ← NO DB write, signal stays alive for retry

    # ── VERIFY: Confirm HL actually has the position before writing to DB ────
    # mirror_open returning success=True means the order was SENT, not that it filled.
    # We must verify the position appears in /info before committing to DB.
    # This prevents phantom DB records when HL fills are rejected (margin, delist, etc.)
    # NOTE: get_open_hype_positions() returns a DICT keyed by coin, not a list.
    try:
        from hyperliquid_exchange import get_open_hype_positions
        # re-GO (c) 2026-12-22: maker fills settle async — a single immediate
        # read raced the fill (NXPC 12-13: ALO FILLED @44s, verify ran before the
        # position propagated -> false 'not in positions' -> rollback -> ghost HL
        # position; 5 guardian_orphans 12-08..12-14 all matched to maker attempts).
        # Retry with backoff for Limit fills only — Market path stays single-read.
        _verify_attempts = 3 if str(order_type).lower() == 'limit' else 1
        pos_data = None
        for _va in range(_verify_attempts):
            verify_positions = get_open_hype_positions()
            # verify_positions is {"DOT": {"size": 9.5, ...}, "HYPE": {...}}
            pos_data = verify_positions.get(hype_token.upper())
            if pos_data and float(pos_data.get('size', 0)) != 0:
                break
            if _va < _verify_attempts - 1:
                print(f"[brain.py] ⏳ {hype_token} not visible on HL yet "
                      f"(verify {_va + 1}/{_verify_attempts}) — retrying in 3s")
                _time.sleep(3)
        if not pos_data or float(pos_data.get('size', 0)) == 0:
            print(f"[brain.py] ❌ mirror_open reported success but {hype_token} not in HL positions — rolling back")
            try:
                from hyperliquid_exchange import close_position
                close_position(hype_token)  # clean up any partial fill
            except Exception:
                pass
            return None
        print(f"[brain.py]    ✅ {hype_token} confirmed on HL (verification passed)")
    except Exception as verify_err:
        print(f"[brain.py] ⚠️ HL verification error for {hype_token}: {verify_err} — proceeding on HL confirmation")
        # Proceed if verification fails — mirror_open already succeeded, guardian will catch orphans

    # ── Step 4: HL confirmed — write to local DB ───────────────────────
    hl_entry = result.get("hl_entry_price") or result.get("entry_price")
    sz = result.get("size")
    # Compute actual HL notional from fill data: total_sz × entry_price
    # This is what was actually sent to HL (differs from signal-level size_usdt)
    total_sz = result.get("total_sz")
    fill_px   = result.get("entry_price") or result.get("hl_entry_price")
    if total_sz and fill_px:
        hl_notional = round(total_sz * fill_px, 4)
        print(f"[brain.py]    ✓ hl_notional computed: total_sz={total_sz} × fill_px={fill_px} = {hl_notional}")
    else:
        # [FIX-BUG2] mirror_get_entry_fill fell back — do NOT use signal-level size_usdt
        # Store None so guardian knows to use hype_realized_pnl_usdt as ground truth
        # instead of a corrupted inflated notional
        hl_notional = None
        print(f"[brain.py]    ⚠️ total_sz or fill_px missing — hl_notional=None (guardian will use HL realized PnL)")
        print(f"[brain.py]       total_sz={total_sz}, fill_px={fill_px}, notional_usdt={result.get('notional_usdt')}")
    print(f"[brain.py] → PostgreSQL INSERT for {token} {direction} trade "
          f"(hl_entry={hl_entry}, sz={sz}, hl_notional={hl_notional})")

    conn = get_db_connection()
    cur = conn.cursor()
    # Build _exp_metadata_str BEFORE _params so it can be used in a placeholder
    _exp_metadata_str = json.dumps(exp_metadata, default=str) if exp_metadata else '{}'
    _db_committed = False  # once True, outer except must NOT close the HL position (trade is live + recorded)
    try:
        # DEBUG: Log the tuple construction so we can see exactly what brain.py sends
        # ── DEBUG: log the column-to-position mapping before INSERT ─────────────
        # CRITICAL: column numbers in _col_map MUST match SQL column ordinal position (1-45)
        # SQL has 45 columns: 11 before open_time, open_time=DEFAULT, 33 after
        # TOTAL = 11 + 1 + 33 = 45 columns, 45 placeholders (open_time uses DEFAULT keyword, not %s)
        # Store the ACTUAL HL trade size in DB — NOT the hardcoded signal-level amount_usdt.
        # mirror_open() calculates size from _get_trade_size_usdt() (7% of withdrawable),
        # so this reflects the real position sizing that scales with account balance.
        _actual_amount = float(result.get('usdt', 0) or 0)
        if _actual_amount <= 0:
            # Fallback: use signal amount × cluster multiplier
            _actual_amount = float(amount_usdt or 0)
            if _size_mult > 1.0 and _actual_amount > 0:
                _actual_amount = round(_actual_amount * _size_mult, 2)
        print(f"[brain.py]    💰 amount_usdt: signal=${float(amount_usdt or 0):.2f} → actual=${_actual_amount:.2f} (7% of withdrawable)")

        _col_map = [
            # Col  Name                   Value
            (1,   'token',               token),
            (2,   'direction',           direction),
            (3,   'amount_usdt',          _actual_amount),
            (4,   'entry_price',          hl_entry),
            (5,   'exchange',             exchange),
            (6,   'strategy',             strategy),
            (7,   'paper',                paper),
            (8,   'stop_loss',            stop_loss),
            (9,   'target',               target),
            (10,  'server',               server),
            (11,  'status',               'open'),
            (12,  'open_time',            'now'),  # ← added: was DEFAULT, now explicit param
            (13,  'signal',              signal),
            (14,  'confidence',          confidence),
            (15,  'token_address',        None),
            (16,  'pnl_usdt',            0.0),
            (17,  'pnl_pct',             0.0),
            (18,  'sl_distance',          sl_distance),
            (19,  'trailing_activation',  trailing_activation),
            (20,  'trailing_distance',    trailing_distance),
            (21,  'trailing_phase2_dist', trailing_phase2_dist),
            (22,  'leverage',            leverage),
            (23,  'experiment',           experiment),
            (24,  'flipped_from_trade',   int(flipped_from_trade) if flipped_from_trade else 0),
            (25,  'flip_variant',         'signal-flip'),
            (26,  'hl_entry_price',       hl_entry),
            (27,  'hl_notional_usdt',     hl_notional),
            (28,  'highest_price',        hl_entry if direction == 'LONG' else 0),
            (29,  'lowest_price',         hl_entry if direction == 'SHORT' else 0),
            (30,  'signal_z_score',       signal_z_score),
            (31,  'signal_rsi_14',        signal_rsi_14),
            (32,  'signal_macd_hist',     signal_macd_hist),
            (33,  'signal_macd_value',    signal_macd_value),
            (34,  'signal_macd_signal',   signal_macd_signal),
            (35,  'signal_momentum_state', signal_momentum_state),
            (36,  'signal_z_score_tier',  signal_z_score_tier),
            (37,  'signal_decision',      signal_decision),
            (38,  'signal_leverage',      signal_leverage),
            (39,  'signal_created_at',    signal_created_at),
            (40,  'test_sl_variant',      test_sl_variant),
            (41,  'test_timing_variant',  test_timing_variant),
            (42,  'test_trailing_variant', test_trailing_variant),
            (43,  '_signal_metadata',     json.dumps(signal_metadata, default=str) if signal_metadata else '{}'),
            (44,  '_exp_metadata',        _exp_metadata_str),
            (45,  'regime',               regime),
            (46,  'volatility_regime',    volatility_regime),
        ]
        _params = [row[2] for row in _col_map]
        print(f"[brain.py] DEBUG _col_map: {len(_col_map)} entries → {len(_params)} params")

        # Validate: 46 params must match 46 %s in VALUES
        if len(_params) != 46:
            print(f"[brain.py] ❌ MISMATCH: params={len(_params)} (need 46)")
            for i, (col_num, col_name, val) in enumerate(_col_map):
                print(f"  [{i:2d}] col={col_num:2d} {col_name:30s} = {repr(val)[:60]}")
        else:
            print(f"[brain.py] ✅ 46 params ready")

        # ── ACTUAL INSERT with retry logic ────────────────────────────────────
        # Retry up to 3 times on transient errors (connection, lock, serialization).
        _max_retries = 3
        _trade_id = None
        for _attempt in range(_max_retries):
            try:
                cur.execute("""
                INSERT INTO trades (token, direction, amount_usdt, entry_price,
                          exchange, strategy, paper, stop_loss, target, server, status, open_time,
                          signal, confidence, token_address, pnl_usdt, pnl_pct,
                          sl_distance, trailing_activation, trailing_distance,
                          trailing_phase2_dist, leverage, experiment,
                          flipped_from_trade, flip_variant,
                          hl_entry_price, hl_notional_usdt,
                          highest_price, lowest_price,
                          signal_z_score, signal_rsi_14, signal_macd_hist,
                          signal_macd_value, signal_macd_signal,
                          signal_momentum_state, signal_z_score_tier,
                          signal_decision, signal_leverage, signal_created_at,
                          test_sl_variant, test_timing_variant, test_trailing_variant,
                          _signal_metadata, _exp_metadata, regime, volatility_regime)
                VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)
                RETURNING id
                """, tuple(_params))
                _trade_id = cur.fetchone()[0]
                conn.commit()
                _db_committed = True  # DB row is durable — never HL-rollback after this point
                break  # success
            except Exception as _insert_err:
                _err_msg = str(_insert_err).lower()
                _is_transient = any(k in _err_msg for k in ['lock', 'deadlock', 'serialization', 'connection', 'timeout', 'could not'])
                if _is_transient and _attempt < _max_retries - 1:
                    print(f"[brain.py] INSERT attempt {_attempt+1}/{_max_retries} failed (transient): {_insert_err}")
                    _time.sleep(1)  # FIX (2026-10-08, BUG-026): was bare time.sleep — module imports `time as _time`, so NameError killed the retry and rolled back the HL position instead
                    conn.rollback()
                    continue
                print(f"[brain.py] INSERT EXCEPTION (attempt {_attempt+1}/{_max_retries}): {type(_insert_err).__name__}: {_insert_err}")
                raise
        trade_id = _trade_id
        print(f"[brain.py] ✅ {hype_token} {direction} trade #{trade_id} confirmed on HL @ ${hl_entry:.6f}")
        print(f"[brain.py]    📊 PnL notional: signal-level=${result.get('notional_usdt', 'N/A')} → actual HL=${hl_notional} "
              f"(ratio: {round(hl_notional / float(result.get('notional_usdt', 1)) * 100, 1) if (hl_notional and result.get('notional_usdt')) else 'N/A'}%)")
        # ── AUDIT: Log success ───────────────────────────────────────────────
        try:
            from audit_logger import trade_open_success
            trade_open_success(token=token.upper(), direction=direction,
                               trade_id=int(trade_id), hl_entry_price=float(hl_entry),
                               signal=signal or '', source='add_trade')
        except Exception as _a:
            pass
        # ── Record entry features (RSI, MACD, etc.) ──────────────────────────
        try:
            from feature_recorder import record_entry_features
            record_entry_features(int(trade_id), token.upper())
        except Exception as _feat_err:
            print(f"[brain.py] ⚠️ Feature record failed: {_feat_err}")
    except Exception as e:
        import traceback
        if _db_committed:
            # DB row committed + trade_id assigned — the trade is live AND recorded.
            # Any exception here is post-commit (success prints, etc). Closing the HL
            # position now would orphan the DB row. Log and fall through to return.
            print(f"[brain.py] ⚠️ Post-commit error for {hype_token} trade #{trade_id} (DB kept, HL left open): {e}")
            print(traceback.format_exc())
        else:
            # CRITICAL: mirror_open already succeeded — HL has this position live.
            # If DB write fails we MUST roll back the HL position to avoid a phantom live trade.
            # Capture full exception details for debugging
            error_details = traceback.format_exc()
            print(f"[brain.py] ❌ DB INSERT FAILED for {hype_token}: {e}")
            print(f"[brain.py]    Exception type: {type(e).__name__}")
            print(f"[brain.py]    Full traceback:\n{error_details}")
            print(f"[brain.py]    INSERT params: token={token}, direction={direction}, entry={hl_entry}, exchange={exchange}")
            print(f"[brain.py]    hl_notional={hl_notional}, total_sz={total_sz}, fill_px={fill_px}")
            print(f"[brain.py]    Rolling back HL position to prevent phantom live trade...")
            try:
                conn.rollback()
            except Exception as rb_exc:
                print(f"[brain.py]    ⚠️ conn.rollback() failed: {rb_exc}")
            try:
                # Bug-Fix (2026-05-20): mirror_close raises RuntimeError if
                # LIVE_TRADING_ENABLED=False (kill switch), but we need to close
                # the position even when the kill switch is off — the position was
                # already opened under live trading. Use close_position (lower-level,
                # no is_live_trading_enabled() gate) so rollback always works.
                from hyperliquid_exchange import close_position
                result = close_position(hype_token)
                if result and result.get('success'):
                    print(f"[brain.py]    ✅ HL rollback succeeded for {hype_token}")
                else:
                    print(f"[brain.py]    ⚠️ HL rollback returned: {result}")
            except Exception as mc_err:
                print(f"[brain.py]    ⚠️ HL rollback failed: {mc_err} — {hype_token} may be orphaned on HL!")
                # ── AUDIT: Log failure with orphan flag ─────────────────────────
                try:
                    from audit_logger import trade_open_failed
                    trade_open_failed(token=token.upper(), direction=direction,
                                      reason=f'DB INSERT failed then HL rollback failed: {mc_err}',
                                      hl_position_left_open=True, source='add_trade')
                except Exception:
                    pass
                # [AUDIT] Log the full state at failure point for post-mortem
                print(f"[brain.py]    === AUDIT: DB INSERT FAILURE STATE ===")
                print(f"[brain.py]       coin={hype_token} direction={direction} leverage={leverage}")
                print(f"[brain.py]       hl_entry={hl_entry} sz={sz} hl_notional={hl_notional}")
                print(f"[brain.py]       total_sz={total_sz} fill_px={fill_px}")
                print(f"[brain.py]       signal={signal} confidence={confidence}")
                print(f"[brain.py]       exception={type(mc_err).__name__}: {mc_err}")
                print(f"[brain.py]       HL position may be orphaned — guardian must detect on next sync")
            # ALWAYS exit with failure when INSERT failed — HL was rolled back
            # (or rollback failed). Without this, code falls through to line 748
            # where trade_id is undefined (NameError). (USUAL 08-26, INJ 08-24)
            # sys.exit OUTSIDE try/except so all error prints flush before exit.
            sys.exit(1)
    finally:
        cur.close(); conn.close()

    # ── Step 4b: hedge-experiment leg (spec 2026-11-23) ─────────────────────
    # Shadow/live opposite-position twin of this trade. Own row, own stops,
    # independent exits. Gates (mode/signal/coin/paper) live in hedge_leg;
    # a hedge failure NEVER affects the main trade.
    try:
        from hedge_leg import maybe_open_hedge
        maybe_open_hedge(int(trade_id))
    except Exception as _hedge_err:
        print(f"[brain.py] ⚠️ hedge leg skipped (main trade #{trade_id} unaffected): "
              f"{type(_hedge_err).__name__}: {_hedge_err}")

    # ── Step 5: Place SL + TP on HL ── DISABLED 2026-05-17 ───────────────
    # TP/SL is now managed LOCALLY by position_manager via DB.
    # HL trigger orders are NOT placed — guardian reads ATR levels from DB.
    if sz and stop_loss:
        pass  # DISABLED — see _execute_atr_bulk_updates (disabled 2026-05-15)

    print(f"[brain.py] ✅ {hype_token} {direction} trade #{trade_id} confirmed on HL @ ${hl_entry:.6f}")
    return trade_id

def close_trade(trade_id: int, exit_price: float, pnl_usdt: float = None,
                 notes: str = None, close_reason: str = None, skip_hl: bool = False,
                 exit_conditions: str = None):
    """Close an existing trade. Computes PnL from signal prices (no extra HL API calls).

    Args:
        skip_hl: If True, skip HL /info lookup and use signal-based PnL directly.
                 Saves 1 HL API call per close. Use for automated closes (profit-monster,
                 guardian, etc.) where signal exit price is sufficient.
        exit_conditions: Optional string describing exit conditions at close time.
                         Stored in trades.exit_conditions for exit analysis.

    Bug-G fix: wrap entire body in try/finally to prevent connection leak on any error.
    """
    # Bug-G fix: use try/finally wrapper for connection safety
    conn = get_db_connection()
    try:
        cur = conn.cursor()
        try:
            return _close_trade_impl(trade_id, exit_price, pnl_usdt, notes, close_reason, skip_hl, conn, cur, exit_conditions)
        finally:
            cur.close()
    finally:
        conn.close()


def _close_trade_impl(trade_id, exit_price, pnl_usdt, notes, close_reason, skip_hl, conn, cur, exit_conditions=None):
    """Implementation of close_trade. Assumes conn/cur are managed by caller."""
    # Get trade metadata
    cur.execute("""SELECT entry_price, amount_usdt, direction, leverage,
                          token, open_time, hl_notional_usdt,
                          signal, signal_z_score_tier, signal_momentum_state,
                          signal_decision, status
                   FROM trades WHERE id = %s""", (trade_id,))
    row = cur.fetchone()
    if not row:
        return False

    entry_price, amount_usdt, direction, stored_lev, token, open_time, hl_notional_usdt, signal, signal_z_score_tier, signal_momentum_state, signal_decision, _trade_status = row
    # FIX (2026-10-08, BUG-027 follow-up / review finding 11): early-out on
    # already-closed/missing trades BEFORE the optional HL realized-PnL network
    # call below — previously a close of a closed trade wasted one HL API call
    # (rate-limit budget) just to discover at the UPDATE that nothing was open.
    if _trade_status != 'open':
        print(f"[close_trade] trade #{trade_id} ({token}) status={_trade_status} — not open, refusing close (no HL call made)")
        return False
    lev = float(stored_lev or 1)
    # Bug-fix (2026-05-20): `or` treated 0.0 as falsy. Use explicit None check.
    amount_usdt = float(amount_usdt) if amount_usdt is not None else DEFAULT_TRADE_SIZE_USDT
    # Actual HL notional at open — use this for PnL math when available.
    # Bug-Fix (2026-05-20): was `if hl_notional_usdt` which treated 0.0 as falsy,
    # falling back to amount_usdt (~50) and inflating PnL by ~5x for small positions.
    # Use `is not None` so 0.0 is treated as a real value (valid for tiny positions).
    # Bug-Fix (2026-08-21): amount_usdt is MARGIN, not notional. Multiply by leverage
    # to get actual position size when hl_notional_usdt is missing.
    if hl_notional_usdt is not None:
        calc_notional = float(hl_notional_usdt)
    else:
        calc_notional = amount_usdt * lev

    # ── Get HL realized PnL (ground truth) — skip if skip_hl ───────────────────
    hype_pnl_usdt = None
    hype_pnl_pct  = None
    hl_exit_price = None

    # BUG-028 fix: explicit manual --pnl override wins — skip HL lookup + signal calc
    if pnl_usdt is not None:
        skip_hl = True

    if not skip_hl:
        try:
            import sys, os
            sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
            from hyperliquid_exchange import get_realized_pnl
            from datetime import datetime as _dt2, timezone as _tz2

            # Convert open_time to ms timestamp
            if open_time:
                if isinstance(open_time, str):
                    dt = datetime.fromisoformat(open_time.replace('Z', '+00:00'))
                else:
                    dt = open_time
                start_ms = int(dt.timestamp() * 1000)
            else:
                # Fallback: last 24 hours
                start_ms = int((datetime.now().timestamp() - 86400) * 1000)

            # Query HL for realized PnL for this token
            hl_data = get_realized_pnl(token.upper(), start_ms)

            if hl_data and hl_data.get("realized_pnl") is not None:
                hype_pnl_usdt = hl_data["realized_pnl"]
                # Use actual HL notional for % calculation — this is ground-truth return
                hype_pnl_pct  = (hype_pnl_usdt / calc_notional * 100) if calc_notional else 0
                hl_exit_price = hl_data.get("exit_price") or exit_price
                print(f"[close_trade] HL ground truth — {token} pnl={hype_pnl_usdt:+.4f} ({hype_pnl_pct:+.2f}%) "
                      f"exit={hl_exit_price:.6f}")
            else:
                print(f"[close_trade] HL no fill data for {token}, using signal calc")

        except Exception as e:
            print(f"[close_trade] HL sync failed (non-fatal): {e}")

    # ── Fallback: signal-based PnL ─────────────────────────────────────────────
    if pnl_usdt is not None and hype_pnl_usdt is None:
        # Caller estimate fills the gap ONLY when the venue had no data
        # (2026-12-11 accuracy fix: the HL ground truth at 1246 was being
        # overwritten here — the 74-row drift: the record's wish, not the
        # venue's fact. Manual --pnl still wins when the venue is silent.)
        hype_pnl_usdt = float(pnl_usdt)
        print(f"[close_trade] caller PnL (no venue data) — {token} pnl={hype_pnl_usdt:+.4f}")
    elif hype_pnl_usdt is None:
        # Use actual HL notional (calc_notional) when available for accurate sizing.
        # When hl_notional_usdt is set, it reflects what was actually sent to HL
        # (≈$7). When not set (legacy trades), falls back to amount_usdt (≈$50).
        # Centralized via pnl_utils (direction-aware, unleveraged).
        pnl_pct, hype_pnl_usdt, _ = compute_close_pnl(
            float(entry_price or 1), float(exit_price), direction, calc_notional, lev
        )

    # ONE pct definition for every branch (2026-12-11): the MARGIN return
    # at the recorded leverage = venue pnl × lev / notional — matches the
    # ab_results historical basis (the old per-branch lines wrote the
    # unleveraged notional %, making the column mixed-basis).
    if calc_notional:
        hype_pnl_pct = (hype_pnl_usdt * float(lev or 0) / calc_notional * 100) \
            if lev else (hype_pnl_usdt / calc_notional * 100)

    # Use HL exit price if available and > 0, else signal-provided exit price
    final_exit = hl_exit_price if hl_exit_price and hl_exit_price > 0 else exit_price

    # ── Write to DB ────────────────────────────────────────────────────────────
    # close_reason: explicit param wins, else default to 'manual_close'
    close_reason_val = close_reason if close_reason else 'manual_close'
    # BUG-FIX (2026-04-19): exit_reason was not being set in close_trade().
    # profit_monster and any other caller using brain.py close_trade() would get
    # NULL exit_reason in the trades table, making exit attribution impossible.
    # Fix: write exit_reason = close_reason_val so both columns are always set.
    #
    # brain_auditor #196 (2026-10-29): also stamp mfe_pct/mae_pct at close.
    # Every brain-CLI-routed close (profit-monster, cut_loser, hl_fill —
    # corrected 2026-10-31 #211: guardian does NOT route through this function)
    # left them NULL until cell_stats.backfill_mfe_mae ran nightly (00:20Z) —
    # up to a 24h NULL window during which arm-rate KPIs count trail winners as
    # unarmed (measured: watchdog read LONG arm 46.9% "tripwire OPEN" at 00:11Z
    # pre-backfill vs 53.7% actual 9s after backfill). Formula is byte-identical
    # to cell_stats.backfill_mfe_mae (same highest_price/lowest_price source), so
    # values the nightly job would have written are written now instead — no new
    # fabrication risk (PRICE_SANITY guards the peak upstream). COALESCE keeps any
    # value another writer already stamped. Self-check:
    # brain/analysis/mfe_write_at_close_2026-10-29.py --selfcheck
    #
    # brain_auditor #211 (2026-10-31): also stamp fees JSON at close — same
    # #196 class. This path left fees NULL on every brain-CLI close (measured
    # 7d: 0/86 profit-monster-trail, 0/13 cut-loser-CL-T1, 0/4 hard_sl rows had
    # fee records while 100% of position_manager closes did) so the fees column
    # was EXIT-PATH-biased — any net-of-fees KPI summed from it charged fees on
    # losers but never on the trail winners that pay them too. Callers here:
    # profit_monster, cut_loser, sniper_exit, hl_fill (guardian does NOT route
    # through this function — it closes via hl_sync_guardian's own UPDATE).
    # Fee model is byte-identical to pnl_utils.compute_close_pnl (0.045% x 2
    # sides) on the NOTIONAL base fee_notional(hl_notional_usdt, amount_usdt) —
    # BUG-099 residue fix (2026-11-22): was calc_notional, whose amount*leverage
    # fallback (hl NULL) inflated fee_total by exactly the leverage (3/5/10x,
    # 76 rows post-8/22 incl. profit-monster-trail). net = stored pnl - fee
    # verified correct for the
    # HL-ground-truth branch too: 30d empirical, hype_pnl_usdt matches price
    # gross on 190 decisive rows vs gross-fee on 12 (#211 audit) — HL fills
    # closedPnl behaves gross here, so subtracting is not a double-charge.
    # Non-fatal: on any error fees stays NULL, close proceeds.
    _fees_json = None
    try:
        _fee_side = round(abs(fee_notional(hl_notional_usdt, amount_usdt)) * 0.00045, 6)
        _fee_total = round(_fee_side * 2, 6)
        _fees_json = json.dumps({
            'entry_fee': _fee_side,
            'exit_fee': _fee_side,
            'fee_total': _fee_total,
            'net_pnl': round(float(hype_pnl_usdt or 0) - _fee_total, 6),
        })
    except Exception:
        _fees_json = None
    cur.execute("""
        UPDATE trades SET
            exit_price    = %s,
            pnl_usdt      = %s,
            pnl_pct       = %s,
            hype_pnl_usdt = %s,
            hype_pnl_pct  = %s,
            status        = 'closed',
            close_time    = NOW(),
            trade_duration = EXTRACT(EPOCH FROM (NOW()::timestamp - open_time)),
            close_reason  = %s,
            exit_reason   = %s,
            exit_conditions = COALESCE(%s, exit_conditions),
            notes         = COALESCE(%s, ''),
            fees          = COALESCE(fees, %s),
            mfe_pct       = COALESCE(mfe_pct, CASE
                              WHEN entry_price > 0 AND highest_price > 0 AND lowest_price > 0
                                AND direction IN ('LONG','SHORT') THEN
                                CASE direction WHEN 'LONG'
                                  THEN ROUND(((highest_price - entry_price) / entry_price * 100)::numeric, 4)
                                  ELSE ROUND(((entry_price - lowest_price) / entry_price * 100)::numeric, 4) END
                              END),
            mae_pct       = COALESCE(mae_pct, CASE
                              WHEN entry_price > 0 AND highest_price > 0 AND lowest_price > 0
                                AND direction IN ('LONG','SHORT') THEN
                                CASE direction WHEN 'LONG'
                                  THEN ROUND(((entry_price - lowest_price) / entry_price * 100)::numeric, 4)
                                  ELSE ROUND(((highest_price - entry_price) / entry_price * 100)::numeric, 4) END
                              END)
        WHERE id = %s AND status = 'open'
    """, (final_exit, hype_pnl_usdt, hype_pnl_pct, hype_pnl_usdt, hype_pnl_pct, close_reason_val, close_reason_val, exit_conditions, notes, _fees_json, trade_id))

    # FIX (2026-10-08, BUG-027): the UPDATE above has `WHERE status='open'` — if the
    # trade was already closed by another exit engine (profit-monster runs as its own
    # service alongside position_manager), rowcount is 0 and everything below must be
    # skipped: otherwise the loss cooldown is recorded again and Hebbian/correlation
    # learn the same outcome twice, skewing learning stats.
    if cur.rowcount == 0:
        print(f"[close_trade] trade #{trade_id} ({token}) was not open (already closed or missing) — skipping close side-effects")
        return False

    conn.commit()

    # ── Copy trader performance tracking (close) ──────────────────────────
    # When a copy trade closes, update trader_performance in hl_copy.db
    # so exit correlation and aggregate stats stay current.
    if signal and 'hl_copy_trader' in str(signal):
        try:
            from hl_fill_monitor import update_trader_performance as _update_cp
            _update_cp(int(trade_id), float(final_exit), str(close_reason_val))
        except Exception as _cp_err:
            print(f"[close_trade] COPY-PERF update failed (non-fatal): {_cp_err}")

    # ── AUDIT: Log trade close ───────────────────────────────────────────
    try:
        from audit_logger import trade_close
        trade_close(trade_id=int(trade_id),
                    token=str(token).upper() if token else '',
                    direction=str(direction).upper() if direction else '',
                    entry_price=float(entry_price) if entry_price else 0.0,
                    exit_price=float(final_exit),
                    pnl_usdt=float(hype_pnl_usdt) if hype_pnl_usdt is not None else 0.0,
                    pnl_pct=float(hype_pnl_pct) if hype_pnl_pct is not None else 0.0,
                    close_reason=str(close_reason_val),
                    hype_realized_pnl_usdt=float(hype_pnl_usdt) if hype_pnl_usdt is not None else None,
                    is_loss=bool(hype_pnl_usdt < 0) if hype_pnl_usdt is not None else None,
                    source='brain_close_trade')
    except Exception:
        pass

    # ── Loss cooldown: record if this was a losing trade ──────────────────
    # FIX (2026-04-28): brain.close_trade() was closing trades without recording
    # loss cooldowns, allowing immediate re-entry after HL TP/SL closes synced
    # via hype-sync.py or profit-monster closes.
    if hype_pnl_usdt is not None and hype_pnl_usdt < 0:
        _record_loss_cooldown(token, direction)

    # ── Hebbian write-back: learn from outcome ────────────────────────
    # Won → strengthen all concept pairs (token↔signal↔direction↔tier↔momentum).
    # Lost → weaken pairs. Fail-open: errors never block trade close.
    # Enrich indicators at close time for full Hebbian learning.
    # Also save LLM decision (GO/WARN/NAY/FLIP) for learning.
    if hype_pnl_pct is not None and signal:
        try:
            from hebbian_engine import HebbianEngine
            from signal_schema import _enrich_indicators
            from datetime import timezone as _tz
            # Enrich indicators from current market state
            enriched = _enrich_indicators(token)
            # Use enriched data if trade record fields are NULL
            z_tier = signal_z_score_tier or enriched.get('z_score_tier')
            momentum = signal_momentum_state or enriched.get('momentum_state')
            rsi = enriched.get('rsi_14')
            z_score = enriched.get('z_score')
            speed = enriched.get('speed_percentile')
            phase = enriched.get('wave_phase')
            accel = enriched.get('price_acceleration')
            # LLM decision from signal_decision field
            llm_decision = signal_decision  # GO, WARN, NAY, FLIP
            _heb_result = HebbianEngine().learn_trade_outcome(
                token=token, signal=signal, direction=direction,
                pnl_pct=hype_pnl_pct, z_score_tier=z_tier,
                momentum_state=momentum,
                rsi=rsi, z_score=z_score, speed=speed,
                phase=phase, acceleration=accel,
                llm_decision=llm_decision,
                exit_reason=close_reason,
                leverage=int(float(stored_lev or 1)),
                close_time=datetime.now(_tz.utc),
            )
            print(f"[close_trade] Hebbian: {_heb_result}")

            # Update circuit breaker stats with actual outcome
            try:
                import json as _json
                import tempfile as _tf
                stats_file = '/root/.hermes/data/hebbian_gate_stats.json'
                with open(stats_file) as f:
                    stats = _json.load(f)
                # Find matching auto-decision (same token+signal+direction, no actual yet)
                for dec in reversed(stats.get('auto_decisions', [])):
                    if (dec.get('token') == token.upper() and 
                        dec.get('signal') == signal and
                        dec.get('direction') == direction and
                        dec.get('actual') is None):
                        dec['actual'] = hype_pnl_pct > 0
                        break
                # Atomic write
                fd, tmp = _tf.mkstemp(dir='/root/.hermes/data', suffix='.tmp')
                try:
                    with os.fdopen(fd, 'w') as f:
                        fd = None  # fdopen takes ownership
                        _json.dump(stats, f, indent=2)
                    os.replace(tmp, stats_file)
                    tmp = None  # replace succeeded
                except Exception:
                    if fd is not None:
                        try: os.close(fd)
                        except Exception: pass
                    if tmp is not None:
                        try: os.unlink(tmp)
                        except Exception: pass
            except Exception:
                pass
        except Exception as _heb_err:
            print(f"[close_trade] Hebbian error: {_heb_err}")
            pass  # fail-open

    # ── Correlation engine: ingest for pump chain learning ──────────────
    # Independent of Hebbian — runs even if Hebbian fails.
    if hype_pnl_pct is not None and signal:
        try:
            from correlation_engine import CorrelationEngine
            from datetime import timezone as _tz_corr
            _corr = CorrelationEngine()
            _corr.ingest_trade(
                token=token,
                signal=signal or "unknown",
                direction=direction or "unknown",
                won=bool(hype_pnl_pct > 0),
                pnl_pct=float(hype_pnl_pct or 0),
                close_time=datetime.now(_tz_corr.utc).isoformat()
            )
        except Exception:
            pass  # fail-open

    return True

def list_trades(status: str = None, limit: int = 20):
    """List trades from the database"""
    conn = get_db_connection()
    cur = conn.cursor(cursor_factory=RealDictCursor)
    
    if status:
        cur.execute("""
            SELECT * FROM trades 
            WHERE status = %s 
            ORDER BY open_time DESC LIMIT %s
        """, (status, limit))
    else:
        cur.execute("SELECT * FROM trades ORDER BY open_time DESC LIMIT %s", (limit,))
    
    results = cur.fetchall()
    cur.close()
    conn.close()
    return results

def backfill_embeddings():
    """Backfill embeddings for thoughts without them"""
    conn = get_db_connection()
    try:
        with conn.cursor(cursor_factory=RealDictCursor) as cur:
            cur.execute("SELECT id, content FROM thoughts WHERE embedding IS NULL")
            thoughts = cur.fetchall()
            
            if not thoughts:
                print("All thoughts already have embeddings!")
                return
            
            print(f"Backfilling {len(thoughts)} embeddings...")
            for t in thoughts:
                print(f"  Generating embedding for thought #{t['id']}...")
                embedding = get_embedding(t['content'])
                cur.execute("UPDATE thoughts SET embedding = %s WHERE id = %s", (embedding, t['id']))
            
            conn.commit()
            print(f"Backfilled {len(thoughts)} embeddings!")
    finally:
        conn.close()

if __name__ == "__main__":
    if '--selfcheck-meta-backfill' in sys.argv:
        # brain_auditor #117 — one check for the entry-metadata backfill.
        # Placement is load-bearing (see the comment in add_trade), so the
        # first assertions are source-ordering; the last proves the helper
        # path actually yields an rsi_14 for a token we trade.
        _src = open(os.path.abspath(__file__)).read()
        _floor = _src.index('_rsi_chk = signal_rsi_14')
        _bf = _src.index('metadata backfill (brain_auditor #117')
        _clu = _src.index('_cluster_size = 1')
        assert _floor < _bf < _clu, \
            f'backfill out of order: floor={_floor} backfill={_bf} cluster={_clu}'
        # #273: un-attested-fill enrichment must feed the knife comparison
        # (runs after RSI resolution, before the < _floor test) — the exact
        # gap that let 21 knife-zone pending SHORTs through in 30d. Exact
        # assignment literal (bug_hunter MEDIUM): a discarded `_ = ...` call
        # would keep index order true while leaving the gate bypassed.
        assert '_rsi_chk = _fill_time_rsi(token)' in _src, \
            '#273 enrichment not assigned into _rsi_chk — gate dataflow broken'
        _enr_call = _src.index('_fill_time_rsi(token)')
        _knife = _src.index('float(_rsi_chk) < _floor')
        assert _floor < _enr_call < _knife, \
            f'#273 gate enrichment out of order: floor={_floor} enr={_enr_call} knife={_knife}'
        assert _fill_time_rsi('BTC') is not None, '_fill_time_rsi(BTC) gave no rsi'
        _blk = _src[_bf:_src.index('Step 1: Pre-flight checks', _bf)]
        # strip comments first — the block comment legitimately names both keys
        _blk_code = '\n'.join(l.split('#', 1)[0] for l in _blk.splitlines())
        for _forbidden in ('cluster_size', 'confidence'):
            assert _forbidden not in _blk_code, f'backfill writes {_forbidden} — changes sizing/grades'
        _branch = ('if not signal_metadata or (isinstance(signal_metadata, dict)\n'
                   '                               and signal_metadata.get(\'rsi_14\') is None):')
        assert _branch in _src, 'backfill guard predicate changed — re-read invariants'
        from signal_schema import _enrich_indicators
        _en = _enrich_indicators('BTC') or {}
        assert _en.get('rsi_14') is not None, f'_enrich_indicators(BTC) gave no rsi_14: {_en}'
        print(f'selfcheck-meta-backfill PASS: order floor<backfill<cluster, no sizing keys, '
              f'BTC rsi_14={_en["rsi_14"]}')
        sys.exit(0)

    if len(sys.argv) < 2:
        print("Usage:")
        print("  brain.py add \"Your thought here\"")
        print("  brain.py search \"query\"           # Text search")
        print("  brain.py semantic \"query\"        # AI semantic search")
        print("  brain.py stats")
        print("  brain.py tag <thought_id> <tag>")
        print("  brain.py link <source_id> <target_id> [type]")
        print("  brain.py related <thought_id>")
        print("  brain.py bytag <tag>")
        print("  brain.py trade add <token> <side> <amt> <entry> [options]")
        print("  brain.py trade close <id> <exit_price>")
        print("  brain.py trade list [--status open|closed] [--limit N]")
        sys.exit(1)
    
    command = sys.argv[1]
    
    if command == "add":
        content = " ".join(sys.argv[2:])
        result = extract_and_store(content, source="cli")
        print(f"Stored thought #{result['thought_id']}")
        print(f"Metadata: {json.dumps(result['metadata'], indent=2)}")
    
    elif command == "search":
        query = " ".join(sys.argv[2:])
        results = search_memories(query)
        print(f"Found {len(results)} results:")
        for r in results:
            print(f"\n--- Thought #{r['id']} ---")
            print(f"Content: {r['content'][:200]}...")
            print(f"Date: {r['created_at']}")
            print(f"Source: {r['source']}")
    
    elif command == "semantic":
        query = " ".join(sys.argv[2:])
        results = semantic_search(query)
        print(f"Found {len(results)} semantic results:")
        for r in results:
            similarity = round(r['similarity'] * 100, 1)
            print(f"\n--- Thought #{r['id']} (similarity: {similarity}%) ---")
            print(f"Content: {r['content'][:200]}...")
            print(f"Date: {r['created_at']}")
            print(f"Source: {r['source']}")
    
    elif command == "stats":
        stats = get_stats()
        print(f"Total thoughts: {stats['total_thoughts']}")
        print(f"Total metadata entries: {stats['total_metadata']}")
        print(f"Oldest thought: {stats['oldest_thought']}")
        print(f"Newest thought: {stats['newest_thought']}")
    
    elif command == "tag":
        if len(sys.argv) < 4:
            print("Usage: brain.py tag <thought_id> <tag>")
            sys.exit(1)
        thought_id = int(sys.argv[2])
        tag = sys.argv[3]
        if add_tag(thought_id, tag):
            print(f"Added tag '{tag}' to thought #{thought_id}")
        else:
            print(f"Tag '{tag}' already exists for thought #{thought_id}")
    
    elif command == "link":
        if len(sys.argv) < 4:
            print("Usage: brain.py link <source_id> <target_id> [type]")
            sys.exit(1)
        source_id = int(sys.argv[2])
        target_id = int(sys.argv[3])
        link_type = sys.argv[4] if len(sys.argv) > 4 else "related"
        if link_thoughts(source_id, target_id, link_type):
            print(f"Linked thought #{source_id} -> #{target_id} ({link_type})")
        else:
            print(f"Link already exists between #{source_id} and #{target_id}")
    
    elif command == "related":
        if len(sys.argv) < 3:
            print("Usage: brain.py related <thought_id>")
            sys.exit(1)
        thought_id = int(sys.argv[2])
        related = get_related_thoughts(thought_id)
        print(f"Found {len(related)} related thoughts:")
        for r in related:
            print(f"\n--- Thought #{r['id']} ({r['link_type']}) ---")
            print(f"Content: {r['content'][:150]}...")
            print(f"Date: {r['created_at']}")
    
    elif command == "bytag":
        if len(sys.argv) < 3:
            print("Usage: brain.py bytag <tag>")
            sys.exit(1)
        tag = sys.argv[2]
        thoughts = get_thoughts_by_tag(tag)
        print(f"Found {len(thoughts)} thoughts with tag '{tag}':")
        for t in thoughts:
            print(f"\n--- Thought #{t['id']} ---")
            print(f"Content: {t['content'][:150]}...")
            print(f"Date: {t['created_at']}")
    
    elif command == "backfill":
        backfill_embeddings()
    
    elif command == "trade":
        # brain.py trade add <token> <side> <amount> <entry> [--exchange X] [--strategy X] [--paper] [--real] [--sl X] [--target X] [--server X]
        # brain.py trade close <id> <exit_price> [pnl]
        # brain.py trade list [open|closed] [limit]
        import argparse
        parser = argparse.ArgumentParser(prog="brain.py trade")
        subparsers = parser.add_subparsers(dest="subcommand", help="Trade subcommands")
        
        add_parser = subparsers.add_parser("add", help="Add a new trade")
        add_parser.add_argument("token", help="Token/symbol")
        add_parser.add_argument("side", choices=["long","short"], help="long or short")
        add_parser.add_argument("amount", type=float, help="Amount in USDT")
        add_parser.add_argument("entry", type=float, help="Entry price")
        add_parser.add_argument("--exchange", default="Hyperliquid", help="Exchange name")
        add_parser.add_argument("--strategy", help="Strategy name")
        add_parser.add_argument("--paper", action="store_true", default=False, help="Paper trade")
        add_parser.add_argument("--real", action="store_true", help="Real trade (not paper)")
        add_parser.add_argument("--sl", type=float, help="Stop loss price")
        add_parser.add_argument("--target", type=float, help="Target price")
        # maker entry: Limit = ALO post-only at --limit-px (fill-or-cancel;
        # maker_not_filled writes no DB row so the signal retries)
        add_parser.add_argument("--order-type", default="Market",
                                choices=["Market", "Limit"],
                                help="Entry order type (default Market=taker)")
        add_parser.add_argument("--limit-px", type=float, default=None,
                                help="Limit price for --order-type Limit")
        add_parser.add_argument("--maker-window-s", type=float, default=None,
                                help="ALO fill wait seconds (default: LINREG_FADE_MAKER_WINDOW_S)")
        # FIX (2026-10-16, bug_hunter): default was "Tokyo" — trades added without
        # --server landed on server='Tokyo', which NO exit manager sees:
        # position_manager.get_open_positions(), profit_monster.py:93 and
        # cut_loser.py:72 all filter server='Hermes'. Trade #16246 (BTC SHORT)
        # sat through its entire TP window unmanaged because of this default.
        add_parser.add_argument("--server", default="Hermes", help="Server (Hermes=managed by position_manager)")
        add_parser.add_argument("--signal", help="Signal source (alert/script/webhook)")
        add_parser.add_argument("--address", help="Token contract address")
        add_parser.add_argument("--confidence", type=float, help="Confidence factor (0-100)")
        add_parser.add_argument("--sl-group", choices=["control", "test_a", "test_b"], default="control", help="A/B test group for SL distance")
        add_parser.add_argument("--sl-distance", type=float, help="SL distance (0.005 = 0.5%%, 0.01 = 1%%)")
        add_parser.add_argument("--trailing-threshold", type=float, dest="trailing_activation", help="Trailing activation threshold")
        add_parser.add_argument("--trailing-distance", type=float, dest="trailing_distance", help="Trailing distance (e.g. 0.010 = 1%%)")
        add_parser.add_argument("--trailing-phase2", type=float, dest="trailing_phase2", help="Phase 2 trailing distance (tighter, activates after phase 1)")
        add_parser.add_argument("--leverage", type=int, default=1, help="Leverage (1-10)")
        add_parser.add_argument("--experiment", help="A/B test experiment info (JSON)")
        add_parser.add_argument("--manual", action="store_true", default=False,
                                help="Manual CEO trade — bypasses vacation pause marker")
        add_parser.add_argument("--force", action="store_true", default=False,
                                help="Deliberate second tranche — bypasses same-coin duplicate guard (CEO-directed adds and CEO-configured pending orders; the signal pipeline never passes it)")
        add_parser.add_argument("--dup-exempt", default=None,
                                help="Source substring exempt from the duplicate guard (e.g. ai-trader-trend — the CEO's add-to-existing directive 2026-12-21); only matches when the signal itself contains it")
        add_parser.add_argument("--flipped", action="store_true", default=False,
                                help="Mark this trade as flipped from original signal direction")
        add_parser.add_argument("--prearmed", action="store_true", default=False,
                                help="Pre-armed level order (ladder rung / CEO arm via pending pipeline) — skips ONLY the SHORT knife/floor RSI gates; all other gates intact (CEO 2026-11-20)")
        add_parser.add_argument("--band-exempt", action="store_true", default=False,
                                help="Rip-add: escape-qualified fill — skip the LONG-add RSI ceiling only (the short knife never exempt; CEO 2026-11-23)")
        add_parser.add_argument("--prearmed-add", action="store_true", default=False,
                                help="Ladder ADD on a prearmed level — re-applies the D2.3 RSI band (SHORT <35 / LONG >75 rejected) that first-entry --prearmed skips (CEO 2026-11-21)")
        add_parser.add_argument("--signal-z-score", type=float, dest="signal_z_score",
                                help="z_score at signal entry")
        add_parser.add_argument("--signal-rsi-14", type=float, dest="signal_rsi_14",
                                help="RSI-14 at signal entry")
        add_parser.add_argument("--signal-macd-hist", type=float, dest="signal_macd_hist",
                                help="MACD histogram at signal entry")
        add_parser.add_argument("--signal-macd-value", type=float, dest="signal_macd_value",
                                help="MACD value at signal entry")
        add_parser.add_argument("--signal-macd-signal", type=float, dest="signal_macd_signal",
                                help="MACD signal at signal entry")
        add_parser.add_argument("--signal-momentum-state", dest="signal_momentum_state",
                                help="Momentum state at signal entry")
        add_parser.add_argument("--signal-z-score-tier", dest="signal_z_score_tier",
                                help="z_score tier at signal entry")
        add_parser.add_argument("--signal-decision", dest="signal_decision",
                                help="Signal decision at entry")
        add_parser.add_argument("--signal-leverage", type=int, dest="signal_leverage",
                                help="Leverage at signal entry")
        add_parser.add_argument("--signal-created-at", dest="signal_created_at",
                                help="Signal creation timestamp ISO")
        add_parser.add_argument("--test-sl-variant", dest="test_sl_variant",
                                help="A/B test SL variant tag")
        add_parser.add_argument("--test-timing-variant", dest="test_timing_variant",
                                help="A/B test entry timing variant tag")
        add_parser.add_argument("--test-trailing-variant", dest="test_trailing_variant",
                                help="A/B test trailing variant tag")
        add_parser.add_argument("--signal-metadata-json", dest="signal_metadata_json",
                                help="JSON string of all signal metadata at entry (future-proof catch-all)")
        add_parser.add_argument("--exp-metadata-json", dest="exp_metadata_json",
                                help="JSON string of all experiment metadata at entry")
        add_parser.add_argument("--regime", dest="regime",
                                help="Market regime at entry (BULL/BEAR/NEUTRAL/VOLATILE)")
        
        close_parser = subparsers.add_parser("close", help="Close a trade")
        close_parser.add_argument("id", type=int, help="Trade ID")
        close_parser.add_argument("exit_price", type=float, help="Exit price")
        close_parser.add_argument("--pnl", type=float, help="Manual PnL override")
        close_parser.add_argument("--notes", help="Exit notes")
        close_parser.add_argument("--close-reason", help="Close reason tag (e.g. profit-monster)")
        close_parser.add_argument("--exit-conditions", dest="exit_conditions",
                                  help="Exit conditions description (stored in trades.exit_conditions)")
        close_parser.add_argument("--skip-hl", action="store_true",
                                  help="Skip HL /info lookup — use signal-based PnL (saves 1 API call)")
        
        list_parser = subparsers.add_parser("list", help="List trades")
        list_parser.add_argument("--status", choices=["open", "closed"], help="Filter by status")
        list_parser.add_argument("--limit", type=int, default=20, help="Limit results")
        
        args = parser.parse_args(sys.argv[2:])
        
        if args.subcommand == "add":
            # LEVEL-SIDE VALIDATION (bug_hunter F-1 2026-11-12; F-MED-1
            # zero-sentinel exemption): wrong-side levels rejected pre-side-
            # effect; 0/None passes (ATR-deferral sentinel — decider delayed
            # entries rely on it). See brain.validate_levels.
            try:
                validate_levels(args.side, args.entry, args.sl, args.target,
                                args.signal)
            except ValueError as _ve:
                parser.error(str(_ve))
            trade_id = add_trade(
                token=args.token,
                side_type=args.side,  # long or short (positional)
                amount_usdt=args.amount,
                entry_price=args.entry,
                exchange=args.exchange,
                strategy=args.strategy,
                paper=not args.real,
                stop_loss=args.sl,
                target=args.target,
                order_type=args.order_type,
                limit_px=args.limit_px,
                maker_window_s=args.maker_window_s,
                server=args.server,
                signal=args.signal,
                dup_exempt=args.dup_exempt,
                address=args.address,
                confidence=args.confidence,
                sl_group=args.sl_group,
                sl_distance=args.sl_distance,
                # FIX (2026-09-30): falsy-zero bug — `0 or None` converted an explicit
                # 0 (pump mode "disable trailing") to None, which then defaulted to
                # TRAILING_ACTIVATION_PCT/TRAILING_DISTANCE_PCT downstream. Pass the
                # raw value through; None still means "use default" via the checks at
                # brain.py:487-490, but 0 now stays 0.
                trailing_activation=args.trailing_activation,
                trailing_distance=args.trailing_distance,
                trailing_phase2_dist=args.trailing_phase2,
                leverage=args.leverage,
                experiment=args.experiment,
                flipped_from_trade=args.flipped,
                is_manual=args.manual,
                force=args.force,
                prearmed=args.prearmed,
                prearmed_add=args.prearmed_add,
                band_exempt=getattr(args, 'band_exempt', False),
                regime=args.regime,
                signal_z_score=args.signal_z_score,
                signal_rsi_14=args.signal_rsi_14,
                signal_macd_hist=args.signal_macd_hist,
                signal_macd_value=args.signal_macd_value,
                signal_macd_signal=args.signal_macd_signal,
                signal_momentum_state=args.signal_momentum_state,
                signal_z_score_tier=args.signal_z_score_tier,
                signal_decision=args.signal_decision,
                signal_leverage=args.signal_leverage,
                signal_created_at=args.signal_created_at,
                test_sl_variant=args.test_sl_variant,
                test_timing_variant=args.test_timing_variant,
                test_trailing_variant=args.test_trailing_variant,
                signal_metadata=json.loads(args.signal_metadata_json) if args.signal_metadata_json else None,
                exp_metadata=json.loads(args.exp_metadata_json) if args.exp_metadata_json else None,
            )
            if trade_id is None:
                sys.exit(1)  # Signal was rejected — propagate failure to caller
            print(f"✓ Added trade #{trade_id}: {args.side.upper()} {args.amount} USDT {args.token} @ ${args.entry}")
            print(f"  Exchange: {args.exchange} | Server: {args.server} | Paper: {not args.real} | Signal: {args.signal or 'N/A'} | Lev: {args.leverage}x")
        
        elif args.subcommand == "close":
            # FIX (2026-10-08, BUG-027): honor close_trade's return value — previously
            # printed "✓ Closed" even when the trade was already closed / not found.
            _closed = close_trade(args.id, args.exit_price, args.pnl, args.notes, args.close_reason,
                                  skip_hl=args.skip_hl, exit_conditions=args.exit_conditions)
            if _closed:
                print(f"✓ Closed trade #{args.id} @ ${args.exit_price}")
            else:
                print(f"✗ trade #{args.id} was not open or not found — nothing closed")
                sys.exit(1)
        
        elif args.subcommand == "list":
            trades = list_trades(args.status, args.limit)
            print(f"\n{'ID':<4} {'Token':<10} {'Side':<6} {'Amount':<10} {'Entry':<10} {'Exit':<8} {'PnL%':<8} {'Status':<8} {'Server':<8}")
            print("-" * 80)
            for t in trades:
                pnl = t.get('pnl_pct', 0) or 0
                exit_price = t.get('exit_price') or 0
                amount = t.get('amount_usdt') or 0
                entry = t.get('entry_price') or 0
                print(f"{t['id']:<4} {t['token']:<10} {t.get('direction', 'N/A'):<6} ${amount:<9.2f} ${entry:<9.2f} ${exit_price:<8.2f} {pnl:>6.2f}% {t['status']:<8} {t.get('server', 'Tokyo'):<8}")
        
        else:
            parser.print_help()
        sys.exit(0)
    
    else:
        print(f"Unknown command: {command}")
        sys.exit(1)
