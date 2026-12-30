#!/usr/bin/env python3
"""
signal_compactor.py — Deterministic hot-set compactor (LLM-free).

Replaces _do_compaction_llm() in ai_decider.py with a pure-Python scoring
script that produces identical output using the same signal data, scoring
logic, and DB schema.

Run:
    python3 /root/.hermes/scripts/signal_compactor.py        # normal
    python3 /root/.hermes/scripts/signal_compactor.py --dry  # log only, no write
    python3 /root/.hermes/scripts/signal_compactor.py --verbose  # per-signal scoring

Exports:
    run_compaction(dry=False, verbose=False) -> dict
"""

import sys, os, time, json, sqlite3, argparse, re
from datetime import datetime, timezone, timedelta

# ── Resolve scripts dir for imports ──────────────────────────────────────────
SCRIPTS_DIR = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, SCRIPTS_DIR)

from hermes_file_lock import FileLock
from hermes_constants import SHORT_BLACKLIST, LONG_BLACKLIST, SIGNAL_SOURCE_BLACKLIST, SPEED_HOTSET_BONUS, SPEED_HOTSET_THRESHOLD, CONFLUENCE_REQUIRED, CONFLUENCE_NEUTRAL_RELAX, ACCEL_300_STANDALONE_BYPASS_ENABLED, ACCEL_300_STANDALONE_BYPASS_CONFIDENCE, ACCEL_300_REGIME_SLOPE_PCT, TOKEN_WR_THRESHOLD, TOKEN_WR_MIN_SAMPLE, STANDALONE_BYPASS_SIGNALS, FAVORITES, FAVORITES_LONG, FAVORITES_SHORT, FAVORITES_MULT, FAVORITES_RESIDENCY_DECAY, PENALTY_TOKENS, PENALTY_MULT, SHORT_NEUTRAL_BLOCK_ENABLED, LONG_NEUTRAL_BLOCK_ENABLED, LOSERS, LOSERS_LONG, LOSERS_SHORT, LOSERS_MULT, AMPLITUDE_COMPACTOR_MULT, ACCEL_300_V3_SHORT_EXTREME_BLOCK, ACCEL_300_V3_SHORT_FLAT_BLOCK, ACCEL_300_V3_LONG_EXTREME_BLOCK, ACCEL_300_V3_LONG_FLAT_BLOCK, ACCEL_300_MINUS_FLAT_BLOCK, BTC_CHOP_GATE_ENABLED, BTC_CHOP_GATE_THRESHOLD, BTC_CHOP_GATE_3H_PCT
try:
    from amplitude_cache import get_cached as _get_amp_cache
except ImportError:
    _get_amp_cache = None
from signal_schema import is_component_disabled
from tokens import is_solana_only
from hyperliquid_exchange import is_delisted
from paths import RUNTIME_DB, STATIC_DB, HOTSET_FILE, HERMES_DATA, REGIME_CACHE_FILE, SIGNALS_JSON, CANDLES_DB
from rsi_utils import compute_rsi

from hermes_log import log
# ── Market Phase Gate & Confluence Scorer ──────────────────────────────────────
try:
    from market_phase_gate import signal_family as _signal_family, get_phase_mult, detect_phase, get_phase_info, inverse_penalty
    _PHASE_GATE_ENABLED = True
    log("[INIT] Market Phase Gate loaded")
except ImportError as e:
    _PHASE_GATE_ENABLED = False
    _signal_family = None
    log(f"[INIT] Market Phase Gate disabled (import error: {e})", 'WARN')

try:
    from confluence_scorer import score_confluence, get_confluence_mult
    _CONFLUENCE_ENABLED = True
    log("[INIT] Confluence Scorer loaded")
except ImportError as e:
    _CONFLUENCE_ENABLED = False
    log(f"[INIT] Confluence Scorer disabled (import error: {e})", 'WARN')

try:
    from signal_lifecycle_filter import get_lifecycle_mult as _get_lifecycle_mult, get_lifecycle_params as _get_lifecycle_params
    _LIFECYCLE_ENABLED = True
    log("[INIT] Signal Lifecycle Filter loaded")
except ImportError as e:
    _LIFECYCLE_ENABLED = False
    log(f"[INIT] Signal Lifecycle Filter disabled (import error: {e})", 'WARN')

try:
    from volatility_gate_v2 import get_atr_pct as _get_atr_pct, classify_volatility as _classify_volatility, get_current_phase as _get_v2_phase, get_combined_multiplier as _get_combined_mult, get_sl_multiplier_v2 as _get_sl_mult_v2, get_tp_multiplier_v2 as _get_tp_mult_v2
    _VOL_GATE_V2_ENABLED = True
    log("[INIT] Volatility Gate V2 loaded (phase-aware)")
except ImportError as e:
    _VOL_GATE_V2_ENABLED = False
    log(f"[INIT] Volatility Gate V2 disabled (import error: {e})", 'WARN')

try:
    from tide_detector import get_weather_vane_adjustment as _get_tide_wv_adj, detect_tide_change as _detect_tide_change
    _TIDE_DETECTOR_ENABLED = True
    log("[INIT] Tide Detector loaded (clustering-enhanced weather vane)")
except ImportError as e:
    _TIDE_DETECTOR_ENABLED = False
    log(f"[INIT] Tide Detector disabled (import error: {e})", 'WARN')

# ── Confluence token cache (avoids per-signal DB queries) ─────────────────────
_confluence_token_cache = {}  # token_upper -> confluence_mult
_CONFLUENCE_CACHE_TTL = 120   # 2 min cache
_confluence_cache_ts = {}     # token_upper -> timestamp
# ── ATR cache (avoids per-signal DB queries to candles.db) ────────────────────
_atr_cache = {}               # token_upper -> (atr_pct, timestamp)
_ATR_CACHE_TTL = 120          # 2 min cache, matches confluence
# ── Open-position cache (avoid re-querying PostgreSQL every compaction) ─────────
_open_pos_cache = {}  # token_upper -> True/False, refreshed each run
_dir_wr_cache = {}    # (token, direction) -> (wr, count, timestamp)
_DIR_WR_CACHE_TTL = 300  # 5 min cache
# ── 30d leaderboard cache ─────────────────────────────────────────────────────
_leaderboard_cache = {}  # token_upper -> {'wr': float, 'pnl': float, 'trades': int}
_leaderboard_cache_ts = 0
_LEADERBOARD_CACHE_TTL = 300  # 5 min


def _load_leaderboard():
    """Load30d leaderboard data for scoring bonuses/penalties."""
    global _leaderboard_cache, _leaderboard_cache_ts
    import time
    now = time.time()
    if _leaderboard_cache and (now - _leaderboard_cache_ts) < _LEADERBOARD_CACHE_TTL:
        return _leaderboard_cache

    lb_file = os.path.join(HERMES_DATA, 'favorites_leaderboard.json')
    try:
        with open(lb_file) as f:
            data = json.load(f)
        cache = {}
        # Add leaderboard tokens
        for t in data.get('leaderboard', []):
            cache[t['token'].upper()] = {
                'wr': t.get('winrate', 50),
                'pnl': t.get('total_pnl_usdt', 0),
                'trades': t.get('trades', 0),
                'is_favorite': t.get('is_favorite', False),
                'direction_stats': t.get('direction_stats', {}),
            }
        # Add hall of shame tokens (may not be in leaderboard)
        for t in data.get('hall_of_shame', []):
            token = t['token'].upper()
            if token not in cache:
                cache[token] = {
                    'wr': t.get('winrate', 50),
                    'pnl': t.get('total_pnl_usdt', 0),
                    'trades': t.get('trades', 0),
                    'is_favorite': False,
                    'direction_stats': t.get('direction_stats', {}),
                }
        _leaderboard_cache = cache
        _leaderboard_cache_ts = now
        return cache
    except Exception:
        return _leaderboard_cache


def _get_leaderboard_mult(token, direction=None):
    """Get score multiplier based on 30d performance (direction-specific if available).
    - Hall of Fame (30d WR >=60%, 5+ trades): 1.3x bonus
    - Strong (30d WR >=55%): 1.15x bonus
    - Hall of Shame (30d WR <55%, 5+ trades): 0.7x penalty
    - Below average (30d WR <55%): 0.85x penalty
    - No data: 1.0x (neutral)
    """
    lb = _load_leaderboard()
    data = lb.get(token.upper())
    if not data or data['trades'] < 10:
        return 1.0

    # Try direction-specific WR first
    dir_stats = data.get('direction_stats', {})
    if direction and direction.upper() in dir_stats:
        dir_data = dir_stats[direction.upper()]
        wr = dir_data.get('winrate', 50)
        trades = dir_data.get('trades', 0)
    else:
        wr = data['wr']
        trades = data['trades']

    if wr >= 60 and trades >= 5:
        return 1.3   # Hall of Fame
    elif wr >= 55:
        return 1.15  # Strong performer
    elif wr < 55 and trades >= 5:
        return 0.7   # Hall of Shame
    elif wr < 55:
        return 0.85  # Below average
    return 1.0


# ── Token+Signal Combo Cache ──────────────────────────────────────────────────
_combo_cache = {}  # (token, signal) -> {'wr': float, 'trades': int, 'pnl': float}
_combo_cache_ts = 0
_COMBO_CACHE_TTL = 600  # 10 min


def _load_signal_combos():
    """Load30d token+signal+direction combo performance from PostgreSQL."""
    global _combo_cache, _combo_cache_ts
    import time
    now = time.time()
    if _combo_cache and (now - _combo_cache_ts) < _COMBO_CACHE_TTL:
        return _combo_cache

    conn = None
    try:
        import psycopg2
        conn = psycopg2.connect(host='/var/run/postgresql', database='brain',
                                 user='postgres', connect_timeout=5)
        cur = conn.cursor()
        cur.execute("""
            SELECT
                token,
                signal,
                direction,
                COUNT(*) as trades,
                ROUND(100.0 * SUM(CASE WHEN pnl_pct > 0 THEN 1 ELSE 0 END) / COUNT(*), 1) as wr,
                ROUND(SUM(pnl_usdt), 2) as total_pnl
            FROM trades
            WHERE server = 'Hermes'
              AND status = 'closed'
              AND pnl_pct IS NOT NULL
              AND close_time > NOW() - INTERVAL '30 days'
              AND signal IS NOT NULL
            GROUP BY token, signal, direction
            HAVING COUNT(*) >= 3
        """)
        cache = {}
        for token, signal, direction, trades, wr, pnl in cur.fetchall():
            # Normalize signal - extract primary signal before comma
            primary_sig = signal.split(',')[0].strip() if signal else signal
            # Key: (token, signal, direction)
            key = (token.upper(), primary_sig.upper(), direction.upper() if direction else None)
            cache[key] = {
                'wr': float(wr) if wr else 50,
                'trades': int(trades),
                'pnl': float(pnl) if pnl else 0,
            }
            # Also store in non-directional cache for fallback
            nd_key = (token.upper(), primary_sig.upper(), None)
            if nd_key not in cache or cache[nd_key]['trades'] < trades:
                cache[nd_key] = cache[key]
        _combo_cache = cache
        _combo_cache_ts = now
        return cache
    except Exception as e:
        log(f"Error loading signal combos: {e}")
        return _combo_cache
    finally:
        if conn:
            try: conn.close()
            except Exception: pass


def _get_combo_mult(token, signal, direction=None):
    """Get score multiplier for winning token+signal+direction combos.
    - Legendary (75%+ WR, 5+ trades): 2.5x — always wins
    - Elite (70%+ WR, 4+ trades): 2.0x
    - Strong (65%+ WR, 4+ trades): 1.5x
    - Good (60%+ WR, 3+ trades): 1.25x
    - No data or low sample: 1.0x (neutral)

    Direction-specific combos get priority over non-directional.
    """
    combos = _load_signal_combos()
    if not signal:
        return 1.0

    # Normalize signal
    primary_sig = signal.split(',')[0].strip() if signal else signal

    # Try direction-specific first, then fallback to non-directional
    dir_key = (token.upper(), primary_sig.upper(), direction.upper() if direction else None)
    nd_key = (token.upper(), primary_sig.upper(), None)

    data = combos.get(dir_key) or combos.get(nd_key)

    if not data or data['trades'] < 3:
        return 1.0

    wr = data['wr']
    trades = data['trades']

    if wr >= 75 and trades >= 5:
        return 2.5   # Legendary — always wins
    elif wr >= 70 and trades >= 4:
        return 2.0   # Elite
    elif wr >= 65 and trades >= 4:
        return 1.5   # Strong
    elif wr >= 60 and trades >= 3:
        return 1.25  # Good
    return 1.0


def _get_token_wr(token: str, direction: str) -> tuple:
    """Return (win_rate_pct, trade_count) for a token+direction in last 7 days.
    Caches for 5 min to avoid hammering PostgreSQL on every compaction cycle."""
    import time
    key = (token.upper(), direction.upper())
    now = time.time()
    if key in _dir_wr_cache:
        cached_wr, cached_count, cached_at = _dir_wr_cache[key]
        if now - cached_at < _DIR_WR_CACHE_TTL:
            return cached_wr, cached_count
    conn = None
    try:
        import psycopg2
        conn = psycopg2.connect(host='/var/run/postgresql', database='brain',
                                 user='postgres', connect_timeout=5)
        cur = conn.cursor()
        cur.execute("""
            SELECT COUNT(*) as total,
                   SUM(CASE WHEN pnl_usdt > 0 THEN 1 ELSE 0 END) as wins
            FROM trades
            WHERE token=%s AND direction=%s
              AND status='closed'
              AND close_time >= NOW() - INTERVAL '7 days'
        """, (token.upper(), direction.upper()))
        row = cur.fetchone()
        total = row[0] or 0
        wins = row[1] or 0
        if total == 0:
            wr = 50.0  # neutral — no history
        elif total < 3:
            wr = 50.0  # need 3 trades to judge
        else:
            wr = round((wins / total) * 100, 1)
        _dir_wr_cache[key] = (wr, total, now)
        return wr, total
    except Exception:
        return 50.0, 0  # neutral on error
    finally:
        if conn:
            try: conn.close()
            except Exception: pass


def _get_open_tokens() -> set:
    """Query PostgreSQL for tokens with open positions (Hermes server).
    
    DEFENSE-IN-DEPTH (2026-05-17): Also check guardian-closing-markers.json
    to exclude tokens the guardian is actively closing. Without this, a token
    the guardian is about to close can still get a new signal during the same
    pipeline run because PostgreSQL hasn't been updated yet (HL position closed
    but DB record not updated → _get_open_tokens returns nothing → signal passes).
    """
    conn = None
    try:
        import psycopg2
        conn = psycopg2.connect(host='/var/run/postgresql', database='brain',
                                user='postgres', connect_timeout=5)
        cur = conn.cursor()
        cur.execute("SELECT LOWER(token) FROM trades WHERE status='open' AND server='Hermes' "
                    "AND (signal IS NULL OR signal NOT LIKE '%-hedge')")
        tokens = {row[0] for row in cur.fetchall()}
        cur.close()
    except Exception as e:
        log(f"[WARN] Could not query open positions from PostgreSQL: {e}", 'WARN')
        tokens = set()
    finally:
        if conn:
            try: conn.close()
            except Exception: pass
    
    # DEFENSE-IN-DEPTH: Also check guardian closing markers
    # A token in closing markers means guardian has an active HL close in progress.
    # Even if PostgreSQL hasn't been updated yet (orphan case), we must block
    # signal execution to prevent the exact ATOM scenario: first trade silently
    # failed to get a DB record → guardian closing marker active → signal fires
    # anyway because _get_open_tokens only checks PostgreSQL.
    guardian_closing = set()
    closing_file = os.path.join(HERMES_DATA, 'guardian-closing-markers.json')
    try:
        if os.path.exists(closing_file):
            with FileLock('guardian_closing'):
                with open(closing_file) as f:
                    data = json.load(f)
            if not isinstance(data, dict):
                log(f"[WARN] Guardian closing markers file is corrupt (type={type(data).__name__}) — skipping", 'WARN')
                guardian_closing = set()
            else:
                guardian_closing = {k.lower() for k in data.get('tokens', {})}
            if guardian_closing:
                log(f"[OPEN-POS-FILTER] Guardian closing markers active: {sorted(guardian_closing)}")
    except Exception as e:
        log(f"[WARN] Could not read guardian closing markers: {e}", 'WARN')
    
    if guardian_closing:
        tokens = tokens | guardian_closing  # union — treat guardian-closing as open
    
    return tokens

# ── Speed cache path (written by speed_tracker.py every ~1 min) ───────────────
SPEED_CACHE_FILE = os.path.join(HERMES_DATA, "speed_cache.json")

# ── Logging ───────────────────────────────────────────────────────────────────
LOG_FILE = '/var/www/hermes/logs/trading.log'
# ── Logging ───────────────────────────────────────────────────────────────────
def get_regime_1m(coin):
    """Get 1m regime from linear regression of last 50 1m candles.
    Returns (regime_str, confidence_int 0-100).
    Slope > 0 = LONG_BIAS, slope < 0 = SHORT_BIAS, else NEUTRAL.
    R² determines confidence: higher R² = more certain trend.
    """
    import statistics
    conn = None
    try:
        conn = sqlite3.connect(CANDLES_DB, timeout=10)
        rows = conn.execute(
            "SELECT close FROM candles_1m WHERE token=? ORDER BY ts DESC LIMIT 50",
            (coin.upper(),)
        ).fetchall()
        if len(rows) < 20:
            return 'NEUTRAL', 0
        closes = [r[0] for r in reversed(rows)]
        n = len(closes)
        mean_x = (n - 1) / 2.0
        mean_y = statistics.mean(closes)
        cov = sum((i - mean_x) * (closes[i] - mean_y) for i in range(n))
        var_x = sum((i - mean_x) ** 2 for i in range(n))
        if var_x == 0:
            return 'NEUTRAL', 0
        slope = cov / var_x
        ss_tot = sum((y - mean_y) ** 2 for y in closes)
        ss_res = sum(
            (closes[i] - (mean_y + slope * (i - mean_x))) ** 2 for i in range(n)
        )
        r2 = max(0.0, 1.0 - (ss_res / ss_tot)) if ss_tot > 0 else 0.0
        confidence = int(round(r2 * 100))
        if slope > 0:
            return 'LONG_BIAS', confidence
        elif slope < 0:
            return 'SHORT_BIAS', confidence
        else:
            return 'NEUTRAL', confidence
    except Exception:
        return 'NEUTRAL', 0
    finally:
        if conn:
            try: conn.close()
            except Exception: pass


def get_regime_4h(coin):
    """Get 4h regime from PostgreSQL momentum_cache (written by 4h_regime_scanner).
    Returns (regime_str, confidence_int 0-100). Falls back to NEUTRAL if no data.
    """
    conn = None
    try:
        import psycopg2
        conn = psycopg2.connect(host='/var/run/postgresql', database='brain', user='postgres', connect_timeout=3)
        cur = conn.cursor()
        cur.execute("SELECT regime_4h FROM momentum_cache WHERE token=%s", (coin.upper(),))
        row = cur.fetchone()
        cur.close()
        if row and row[0]:
            return row[0], 80
        return 'NEUTRAL', 0
    except Exception:
        return 'NEUTRAL', 0
    finally:
        if conn:
            try: conn.close()
            except Exception: pass

# ── Signal source weights ────────────────────────────────────────────────────────
# Source-specific multipliers applied during scoring.
# > 1.0 = boost (trust more), < 1.0 = suppress (trust less).
# First match wins (longer prefixes must come before shorter ones).
SIGNAL_SOURCE_WEIGHTS = {
    # (signal_type, source_prefix) -> weight
    ('jup_liq_cascade_long',  'jup-liq+'):  1.0,   # liquidation-cascade follow (T 2026-11-05)
    ('jup_liq_cascade_short', 'jup-liq-'):  1.0,
    ('linreg_fade_long',  'linreg-fade+'): 1.0,   # regression fade LONG (regime-dependent — flag OFF until up-regime)
    ('linreg_fade_short', 'linreg-fade-'): 1.0,   # regression fade SHORT — validated 1m Oct-Nov 53.9% WR +0.154%/trade
    ('atr_trend_accel_long',  'atr-trend+'): 1.4,  # ATR expansion → trend acceleration (2026-11-06, shadow-collect). auto_1hr BOOST 2026-12-20 08:55Z: 1.0 -> 1.4 (live combo 1.3 -> 1.4 PINNED, static was inert). Admission 24h 5T 80% net +$0.23 across 5 tokens (CAKE/DOT/RUNE/SPX W, CC L) meets bar (WR>55, n>=5, net>0.05, multi-token). CAVEAT: net RUNE-heavy (RUNE +0.29 of +0.23; leave-one-out 4T 75% -$0.06) — WR spread across 4 tokens is the consistency. REVERT: un-pin self_learner PINNED_COMBO_WEIGHTS + restore combo_weights.json to 1.3 (prior live) + static back to 1.0 — trigger: post-boost (open>=2026-12-20 08:55Z) WR<=55% at n>=10 AND net-of-fee<=$0.00 AND other-LONG control flat-to-better.
    ('atr_trend_accel_short', 'atr-trend-'): 1.4,  # 24h 5T 80% WR +$0.07 net (4 winning tokens), 14d 16T 75% +$0.22 — boosted 2026-11-12 (1.25), again 2026-11-25
    ('mtf_macd',  'hmacd-'):       1.5,   # MACD crossovers — strongest trend signal
    ('macd_short_1m', 'macd-accel-'): 2.00, # per-token tuned 1m MACD SHORT, ~65% WR avg
    ('macd_long_1m',  'macd-accel-'): 1.50, # per-token tuned 1m MACD LONG, ~52% WR avg
    # macd_accel — fixed-params MACD(8,50,12) crossover + acceleration (hold=10)
    # Backtest (3000 bars, 40 tokens): SHORT avg=+0.041%, LONG avg=-0.128%
    ('macd_accel_short', 'macd-accel-'):  1.0,  # SHORT: modest edge, moderate weight
    ('macd_accel_long',  'macd-accel+'):  0.8,  # LONG: negative avg, suppress
    # macd_divergence — 5m pivot divergence between price and MACD histogram
    ('macd_divergence_long',  'macd-div+'):  1.0,  # LONG: counter-trend, conservative start
    ('macd_divergence_short', 'macd-div-'):  1.25, # SHORT: 80% WR, 5T/24h +$0.24 — boosted 2026-08-27
    ('chain_fire_long',  'chain_fire+'):  1.2,  # data-driven chain signal — slightly boosted
    ('chain_fire_short', 'chain_fire-'):  1.2,  # data-driven chain signal — slightly boosted
    ('btc_pump_rider_long', 'btc-pump-rider+'): 1.18, # REVERTED 2026-12-27 13:50Z auto_1hr: pin 1.5 -> 1.18 (prior live). Post-pin (open>=2026-12-17 13:55Z) 30T 53.3% net-of-fee -0.60 (WR<=55 at n>=10 AND net<=0 both fail) vs pre-pin matched 30d 97T 68.0% +0.24, fisher 2-sided p=0.204; other-LONG control improved (127T 40.9% -> 85T 49.4%) = tape excluded, signal-specific. n=30 >=20 not EARLY. PINNED_COMBO_WEIGHTS entry removed in self_learner + combo_weights.json restored 1.5->1.18. History: 1.3 (11-21) -> 1.4 (12-03) -> 1.5 (12-06 phantom) -> 1.5 PINNED (12-17) -> 1.18 (12-27 revert). Re-boost bar: n>=20 post-revert AND WR>=55 AND net>+$0.05 AND multi-token.
    ('momentum',  'momentum+'):    1.25,  # combined pct-hermes + accel LONG (77% hit rate)
    ('momentum',  'momentum-'):    1.25,  # combined pct-hermes + accel SHORT (77% hit rate)
    ('mtf_zscore','hzscore,pct-hermes,momentum'): 1.1,  # triple combo — slightly boosted
    ('mtf_zscore','hzscore,pct-hermes'):           1.0,  # standard zscore combo
    ('mtf_zscore','hmacd-,hzscore'):              1.25,  # hzscore without pct-hermes
    # NOTE: longer prefixes must come before shorter ones (dict iteration = first match wins)
    ('mtf_zscore','hzscore+,return_exhaustion_long'): 1.2,  # 12T 58% WR +$0.13
    ('mtf_zscore','hzscore-,return_exhaustion-'):      0.6,  # 10T 50% WR -$0.18
    # NOTE: bare 'hzscore' prefix removed — was catching ALL hzscore signals via
    # startswith() and suppressing them to 0.15 weight. Specific combos above
    # handle hzscore weights. Unrecognized hzscore signals use DEFAULT_SOURCE_WEIGHT.
    ('pattern_flag',    'pattern_scanner'): 1.25,
    ('pattern_hns',    'pattern_scanner'): 1.25,
    ('pattern_wyckoff', 'pattern_scanner'): 1.25,
    ('pattern_elliot',  'pattern_scanner'): 1.25,
    ('pattern_micro_flag', 'pattern_scanner'): 1.0,
    ('pattern_wolf',   'pattern_scanner'): 1.25,
    ('pattern_channel_long', 'pattern_scanner'): 1.2,
    ('pattern_channel_short', 'pattern_scanner'): 1.2,
    # velocity: pure acceleration signal (no pct-hermes filter) — weaker alone, 45-55% hit rate
    ('velocity',   'vel-hermes+'):  0.8,   # acceleration-only SHORT — suppress
    ('velocity',   'vel-hermes-'):   0.8,   # acceleration-only LONG — suppress
    # fast-momentum: explosive multi-TF momentum burst — high conviction quick-move signals
    ('fast_momentum', 'fast-momentum+'): 1.3,  # strong upward momentum
    ('fast_momentum', 'fast-momentum-'): 1.3,  # strong downward momentum
    # zscore_momentum: price z-score momentum — |z| > threshold = established momentum
    # Weight 1.5: strong standalone signal, want it near top of hot-set
    ('zscore_momentum', 'zscore-momentum+'):     1.5, # upward momentum confirmed by z-score
    ('zscore_momentum', 'zscore-momentum-'):     1.5, # downward momentum confirmed by z-score
    # mtp_zscore: multi-timeperiod z-score — ALL 3/3 periods must agree on direction
    # Weight 1.25: strong standalone signal (3-confluence), conservative start
    ('mtp_zscore_long',   'mtp-zscore+'):  1.25,  # 3-period upward momentum
    ('mtp_zscore_short',  'mtp-zscore-'):  1.25,  # 3-period downward momentum
    # support_resistance: RS at 25.0% WR, -0.227% avg PnL (2026-07-21 2-4h analysis)
    # Broken path (33% WR) disabled via RS_BROKEN_SHORT_ENABLED=False
    ('support_resistance', 'rs-'):       0.4,
    ('rsi-confluence', 'rsi_confluence'):    0.5,   # WR=0% — suppress
    # gap300: EMA(300) vs SMA(300) gap widening on 1m — positive avg PnL in backtest
    # FLIPPED 2026-04-28: gap-300+ now fires SHORT, gap-300- now fires LONG
    ('ema_sma_gap_300_long',  'gap-300-'):   1.0,  # gap widens bullish — strong momentum
    ('ema_sma_gap_300_short', 'gap-300+'):  1.0,  # gap widens bearish — strong momentum
    # phase_accel: wave phase acceleration signals
    ('phase_accel_long',  'phase-accel+'):  1.3,
    ('phase_accel_short', 'phase-accel-'):  1.3,
    # oc_pending: OpenClaw OC signals
    ('oc_pending', 'oc-zscore-v9+'):  1.3,
    ('oc_pending', 'oc-zscore-v9-'):  1.3,
    ('oc_pending', 'oc-mtf-macd+'):   1.0,
    ('oc_pending', 'oc-mtf-macd-'):   1.0,
    ('oc_pending', 'oc-scanner-v9+'): 1.3,
    ('oc_pending', 'oc-scanner-v9-'): 1.3,
    ('oc_rsi', 'oc-rsi+'):            1.0,
    ('oc_rsi', 'oc-rsi-'):            1.0,
    ('oc_pending', 'oc-mtf-rsi+'):    1.0,
    ('oc_pending', 'oc-mtf-rsi-'):    1.0,
    # ma_cross_5m: per-token tuned EMA(10)×EMA(200) crossover on 5m
    ('ma_cross_5m_long',  'ma-cross-5m+'):  1.0,
    ('ma_cross_5m_short', 'ma-cross-5m-'):  1.0,
    # accel_300: accel-300 overall 35.9% WR, -0.340% avg PnL (2026-07-21 2-4h analysis)
    ('accel_300_long',  'accel-300+'):  0.3,   # LONG: 24.4% WR — heavy suppression
    ('accel_300_short', 'accel-300-'):  1.0,   # SHORT: 57.1% WR — no suppression
    # accel_300_v2_short: strong trend momentum SHORT (2026-08-27)
    ('accel_300_v2_short', 'accel-300-v2-short-'):  1.0,   # V2 SHORT: proven winner
    # accel_300_v4_short: proven momentum SHORT + regime filter (2026-09-11)
    ('accel_300_v4_short', 'accel-300-v4-short-'):  1.0,   # V4 SHORT: V2 proven + FLAT block
    # accel_300_v2_long: branched from accel-300-v2 for independent LONG tuning
    ('accel_300_v2_long',  'accel-300-v2-long'):  1.0,   # V2 LONG: new branched signal
    # accel_300_v3_long: pullback entry LONG — fixes v2 local-top problem
    ('accel_300_v3_long',  'accel-300-v3-long+'):  1.0,   # V3 LONG: pullback entry
    # breakout_long: volume-confirmed breakout LONG
    ('breakout_long',  'breakout-long+'):  1.0,   # Breakout LONG: ATR compression + volume spike
    # accel_300_v2_long_5m: 5m timeframe variant for less noise
    ('accel_300_v2_long_5m',  'accel-300-v2-long-5m'):  1.0,   # V2 LONG 5m: 5m timeframe
    # inv_accel_300: suppress so accel_300 SHORT wins when both fire for same token
    ('inverse_accel_300_long',  'inv-accel-300+'):  0.7,  # LONG: lower priority than accel-300 SHORT
    ('inverse_accel_300_short', 'inv-accel-300-'):  0.6,  # SHORT: 31% WR, -$0.27 (7d) — suppressed
    # inv_accel_300_v2: SHORT-only mean reversion (2026-08-26)
    ('inverse_accel_300_v2_short', 'inv-accel-300-v2-'): 0.7,  # V2 SHORT: marginal edge, cautious weight
    # hh_hl_choch: Change of Character — structure flip signals (HH_HL↔LH_LL)
    # Higher weight than breakout/pullback — CHoCH is a stronger reversal signal
    ('hh_hl_choch', 'choch+'):  1.3,   # bullish flip (LH_LL→HH_HL)
    ('hh_hl_choch', 'choch-'):  1.3,   # bearish flip (HH_HL→LH_LL)
    # mover — fast mover signal (velocity-based)
    ('mover_long',  'mover+'):  1.0,  # new signal — start neutral, tune after 20+ trades
    ('mover_short', 'mover-'):  1.0,
    # ai-trader — AI-driven signal from trade-watchdog (full market context)
    ('ai-trader', 'ai-trader+'): 1.2,  # BOOSTED 1.0→1.2 2026-10-10 — 14d 5T 100%WR +$0.25 +1.56%avg. Trade Watchdog hourly pick.
    ('ai-trader', 'ai-trader-'): 1.0,
    # hzscore+mover+ combo — star performer (80% WR, +$0.17)
    ('mtf_zscore',  'hzscore+,mover+'): 1.3,  # boosted 2026-08-14
    # continuation V2 — smart re-entry with exhaustion detection (re-enabled 2026-08-25)
    ('continuation_long',  'continuation+'):  1.15,
    ('continuation_short', 'continuation-'):  1.15,
    # coiled_spring — volume contraction pullback in bullish trend (LONG only)
    ('coiled_spring_long', 'coil-spring+'):   1.3,   # boosted — backtested +3.3R, competitive with chain_fire/momentum
    # coiled_spring_trigger — volume-confirmed breakout (higher conviction)
    ('coiled_spring_trigger_long', 'coil-trigger+'): 1.4,  # highest weight — volume confirmation = highest quality
    # trend_momentum_near_sma — uptrend + momentum + near SMA (47.8% WR, +$9.66/14d)
    ('trend_momentum_near_sma', 'trend_momentum_near_sma+'): 1.0,
    # stop_hunt_reversal_long — CEO KILLED 2026-08-21, 10T/7d 60% WR -$0.04 break-even, 48h 50% -$0.10
    ('stop_hunt_reversal_long', 'stop_hunt_reversal_long+'): 0.0,  # DEAD — NEVER_REENABLE
    # spike_exhaustion_short — fade violent spike after exhaustion
    ('spike_exhaustion_short', 'spike_exhaustion_short-'): 1.0,
    # wave_catcher — catch violent spikes in both directions
    ('wave_catcher', 'wave_catcher+'): 1.0,
    ('wave_catcher', 'wave_catcher-'): 1.0,
    # coin_tracker_hot — signal when coin_tracker detects hot setup
    ('coin_tracker_hot_long', 'ct-hot+'): 1.0,   # Re-enabled 2026-08-21 — LONG only, composite 60+
    ('coin_tracker_hot_short', 'ct-hot-'): 1.0,
    # return_exhaustion_long — extreme negative reversal signal
    ('return_exhaustion_long', 'return_exhaustion_long'): 1.5,  # SIGNAL REPORTER 2026-08-16 — 100% WR, $0.43 (24h). Boosted.
    # engulfing: large single-candle momentum moves
    ('engulfing_long',  'engulfing+'):  1.0,
    ('engulfing_short', 'engulfing-'):  1.0,
    ('range_breakout', 'range_breakout+'):  1.0,
    ('range_breakout', 'range_breakout-'):  1.0,
    # r2_trend_long — R² trend confirmation for LONG (slow grinds, R²>0.6, slope>0)
    ('r2_trend_long', 'r2l-long'):          1.0,
    # r2_trend_v2_long — R² trend confirmation v2 for LONG (independent copy)
    ('r2_trend_v2_long', 'r2v2-long'):      1.0,
    # trendline_bounce_long — ascending trendline bounce LONG (dynamic support)
    ('trendline_bounce_long', 'tl-bounce+'): 1.0,
    # r2_trend_short — R² downtrend detector (SHORT only, R²>0.6, slope<0)
    ('r2_trend_short', 'r2-trend-short'):  1.0,
    # slow_grind_short — slow grinding downtrend detector (low volatility, high R²)
    ('slow_grind_short', 'slow-grind-'):   0.5,
    # slow_grind_long — slow grinding uptrend detector (low volatility, high R²)
    ('slow_grind_long', 'slow-grind+'):    1.0,
    # trend_ride_long — established uptrend + RSI 50-70 momentum zone
    ('trend_ride_long', 'trend-ride+'):    1.0,
    # grind_breakout — steady grind + late breakout (RSI 35-65 quality filter)
    ('grind_breakout_long',  'grind-breakout+'):  1.0,
    ('grind_breakout_short', 'grind-breakout-'):  1.0,
    # grind_trend — accumulation grind, steady drift (no breakout needed)
    ('grind_trend_long',  'grind-trend+'):  1.0,
    ('grind_trend_short', 'grind-trend-'):  1.0,
    # grind_accumulator — enter during accumulation, ride the spike
    ('grind_accumulator_long',  'grind-accum+'):  1.0,
    ('grind_accumulator_short', 'grind-accum-'):  1.0,
    # squeeze_reversal — BB squeeze → mean-reversion breakout
    ('squeeze_reversal_long',  'squeeze-reversal+'):  1.0,
    ('squeeze_reversal_short', 'squeeze-reversal-'):  1.0,
    # pullback_entry — post-impulse consolidation (mean-reversion)
    ('pullback_entry_long', 'pullback-entry+'):  1.0,  # mean-reversion, standard weight
    ('pullback_entry_short', 'pullback-entry-'): 1.0,  # mean-reversion, standard weight
    # oversold_bounce — mean reversion at extreme oversold (LONG only)
    ('oversold_bounce_long', 'oversold-bounce+'): 1.0,  # oversold bounce, standard weight
    # doji_top — doji exhaustion at top (mean-reversion)
    ('doji_top_short', 'doji-top-short'):  1.0,  # exit LONG / enter SHORT, standard weight
    # doji_bottom — doji exhaustion at bottom (mean-reversion)
    ('doji_bottom_long', 'doji-bottom-long'):  1.2,  # BOOSTED 1.0→1.2 2026-10-10 — 14d 10T 70%WR +$0.26 +1.32%avg
    # ema_reclaim — EMA20 reclaim after decline (mean-reversion, NEUTRAL diversity)
    ('ema_reclaim_long', 'ema-reclaim-long'):  1.0,  # CEO 2026-10-02 — shadow, no solo trade
    # ema300_dip_long — buy dips to EMA300 during strong uptrends
    ('ema300_dip_long', 'ema300-dip-long'):  1.2,  # SIGNAL REPORTER 2026-09-03 — 20T/24h 70%WR +$0.29, 14 tokens
    ('stoch_extreme_long',  'stoch-extreme+'):  1.0,  # %K(300)<15 fade — NEW 2026-12-30, shadow-ready (flags OFF), backtest brain/backtests/2026-12-30_stoch-extreme
    ('stoch_extreme_short', 'stoch-extreme-'):  1.0,  # %K(300)>90 fade — same
    # ema300_dip_short — sell rallies to EMA300 during strong downtrends
    ('ema300_dip_short', 'ema300-dip-short'):  1.2,  # Mirror of LONG signal
    # ema300_breakthrough — price crashes through EMA300 (15m timeframe)
    ('ema300_breakthrough_long', 'ema300-breakthrough+'):  1.1,  # NEW — 61% WR backtest, reversal LONG
    ('ema300_breakthrough_short', 'ema300-breakthrough-'):  1.2,  # NEW — 80% WR backtest, trend continuation SHORT
    # bb_bounce_v2_long — BB bounce LONG calibrated from SHORT winners
    ('bb_bounce_v2_long', 'bb-bounce-v2-long+'): 1.4,  # RE-APPLIED 2026-10-06 00:38Z brain_auditor post-freeze (queue #6). Was 1.3 (reverted freeze b960ffe8). Fresh evidence: 7d 18T 77.8%WR +$0.77 (NORMAL 9T 66.7% +$0.50, HIGH 5T 80% +$0.10, FLAT 4T 100% +$0.17). Boosts winner, blocks nothing.
    ('bb_bounce_v3_long', 'bb-bounce-v3-long+'): 0.5,  # DISABLED 2026-10-10 signal_reporter — 14d 19T -$0.33 52.6%WR. Weight lowered pending re-enable.
    ('bollinger_squeeze_long', 'bb-squeeze+'): 1.3,  # BOOSTED 1.0→1.3 2026-11-04 (CEO SHIP-LIVE, consult 20261104, T speed override) — amplification of a 14d winner: 37T 62.2%WR +$0.47 book-wide / NORMAL 30d 44T 63.6% +$0.59 (the bb-squeeze+ NORMAL winner cell). Weight drives compaction score → hotset rank → final confidence at exec, which is the admission-share lever (registry harvest-ship-2026-11-04, target: bb-squeeze+/warrior share of the next-100 fills 10%→25%). History: 0.9→1.0 on 2026-10-28 (24h 7T 71.4% +$0.29; held >65% post-boost). REVERT: 1.0. Does not touch any gate — it only scores.
    ('pump-chain', 'pump-chain+'): 1.2,  # DECAYED 1.4→1.2 2026-12-06 brain_auditor #348 — pc-plus-weight-monitor-2 cell-scoped decay limb MET: '30d EXTREME net<=0 twice consecutively'. Reads (gross pnl_usdt, signal=pump-chain+, volatility_regime=EXTREME): #253 11-13 49T 40.8% +0.18 | #303 11-26 34T 38.2% -0.21 | #348 12-06 53T 37.7% -0.30 gross / -0.84 net-of-fee (n=53, p(X<=20|p=0.542 system WR)=0.012). 3d post-1.5-revert cohort 24T 20.8% net -1.25 (p=0.0009). 40% of 30d trades never printed +0.2% MFE (mfe<0.2: 10T 0% -1.20; mfe>=0.4: 32T 59.4% +1.41) = chop-entry class. Weight only scores (score -> hotset rank), no gate touched. Prior value history: 1.2 (10-03) -> 1.4 (10-10) -> 1.5 (12-03, reverted) -> 1.4 (12-04 #342) -> 1.2 (now). RE-DECAY REVERT: back to 1.4 only if 30d EXTREME net>0 for 2 consecutive reads AND post-decay n>=20 WR>=50. Monitor pc-plus-weight-monitor-2 (12-10) still owns the full-kill question. Prior 1.4 line: #342 — boost 1.4→1.5 shipped 2026-12-03 15:00Z on n=6; post-boost (open>=12-03 15:00) 10T 8 distinct tokens 10.0%WR net '-0.66' vs its own pre-boost baseline 13T 69.2% '+0.60' (fisher p=0.0097), CONFOUNDER EXCLUDED: other LONGs in the same window went 55.6%->72.7% (p=0.34) so the tape improved while this signal collapsed; post-boost pc+ 10% vs otherLONG 72.7% p=0.0075; leave-one-out removing the single winner makes it '-0.85'; fire rate jumped ~6x (10 in 22h vs 13 in 6d) = the weight admitted marginal setups. Fails the boost's own bar on all limbs (WR>55 / net>+$0.05). n=10 < 20 STATED (early): action is a REVERT of a 22h-old experiment to the value that ran 8 weeks, not a new signal-level call. RE-BOOST BAR: n>=20 post-revert AND WR>=55 AND net-of-fee>+$0.05 AND multi-token AND otherLONG same-sign control. Prior value history: 1.2 (10-03) -> 1.4 (10-10) -> 1.5 (12-03, reverted). Monitor pc-plus-weight-monitor-2 (12-10) owns the full-kill question separately.
    ('pump-chain-v6', 'pump-chain-v6+'): 1.0,  # V6 LONG — validated gate (spec rev1, double-audited). Self-learner tunes after 5+ trades.
    ('pump-chain-v6', 'pump-chain-v6-'): 1.0,  # V6 SHORT — monitoring bet; same base weight
    # ── Combo boosts (14d data: 2026-08-09) ──────────────────────────────────
    ('bb_bounce',   'bb_bounce,hzscore+'):               1.5,  # 5T 100% WR +$0.12 (boosted)
    ('mtf_zscore',  'bb-bounce-short,hzscore-'):           1.5,  # 11T 64% WR +$0.18 (boosted)
    ('ma_100_cross','ma100-cross,return_exhaustion_long'): 1.25, # 6T 67% WR +$0.12 (boosted)
    ('range_finder','ma100-cross,range_finder'):          1.05, # 7T 57% WR +$0.07
    ('bb_bounce',   'bb_bounce+,range_finder+'):          1.35, # 41T 61% WR +$0.81 (boosted)
    # ── hzscore SHORT RS confluence boosts (2026-08-08) ─────────────────────
    ('mtf_zscore',  'hzscore-,rs-'):                      1.5,  # 7T 86% WR +$0.23 — RS confluence = high conviction
    ('mtf_zscore',  'hzscore-,ma100-cross'):              1.3,  # 1T 100% WR +$0.06 — ma100 cross confirmation
    # ── NEW: tl_break boosts (14d data: 2026-08-08) ──────────────────────────
    ('tl_break_long',  'tl_break_long'):                  1.3,  # 18T 50% WR +$0.51 — profitable standalone
    ('tl_break_short', 'tl_break_short'):                 1.2,  # 70T 41% WR +$0.21 — high volume profitable
    # ── NEW: hzscore+ LONG boosts (14d data: 2026-08-08) ─────────────────────
    ('mtf_zscore',  'hzscore+,return_exhaustion_long'):   1.2,  # 12T 67% WR +$0.13
    # ── Combo suppressions (14d data: 2026-08-09) ────────────────────────────
    ('return_exhaustion_short','return_exhaustion-'):     0.5,  # 5T 60% WR -$0.12 (suppressed)
    ('ma_100_cross','ma100-cross,return_exhaustion-'):    0.5,  # 7T 43% WR -$0.28
    ('zscore_rising_short','zscore-rising-'):             0.5,  # 38T 45% WR -$0.22
    ('ma_100_cross','ma100-cross-,range_finder-'):        0.5,  # 5T 40% WR -$0.19
    ('ma_100_cross','ma100-cross+,vortex_break_long'):    0.5,  # 6T 33% WR -$0.11 (new)
    ('vortex_break','vel-hermes-'):                       0.5,  # 52T 39% WR -$0.06 (suppressed)
    ('accel_300_velocity','accel-300-vel+'):              0.5,  # 5T 20% WR -$0.09 (new)
    ('accel_300_velocity','accel-300-vel-'):              0.3,  # 5T 0% WR -$0.12 (new)
    ('squeeze_cross','sqx-'):                             0.5,  # 10T 40% WR -$0.12 (new)
    ('squeeze_cross','sqx+'):                             0.3,  # 7T 0% WR -$0.14 (new)
    ('pattern_wolf','pattern_wolf_wave_bear'):            0.5,  # 5T 20% WR -$0.16 (new)
    ('vortex_break','ma100-cross-,vortex_break_short'):     0.5,  # 4T 25% WR -$0.15 (new)
    ('ma_100_cross','ma100-cross-,mover-'):                 0.3,  # 2T 0% WR -$0.11 (new)
    ('hl_copy_trader','bb-bounce-short,hl_copy_trader'):    0.3,  # 2T 0% WR -$0.06 (new)
    # ── inv-accel-300 DISABLED (14d data: 2026-08-08) ────────────────────────
    ('inverse_accel_300_short','inv-accel-300-'):         0.3,  # 86T 31% WR -$0.31 — biggest loser
    ('inverse_accel_300_long', 'inv-accel-300+'):         0.3,  # 74T 27% WR -$0.25 — biggest LONG loser
    # ── LONG poison combos ───────────────────────────────────────────────────
    ('bb_bounce',   'bb_bounce,ma100-cross'):             0.15, # 5T 20% WR -$0.21
    ('bb_bounce',   'bb_bounce,range_finder'):            0.5,  # 6T 33% WR -$0.03
    # Preserve winning + variants (must come before shorter prefixes)
    ('bb_bounce',   'bb_bounce,ma100-cross+'):            1.0,  # 3T 67% WR +$0.06
    # atr_spike — catch staged moves from ATR compression
    ('atr_spike_long', 'atr-spike+'):  1.0,
    # liquidation_hunt — contrarian entry at liquidation clusters
    ('liquidation_hunt_long', 'liq-hunt+'):  1.0,
    ('liquidation_hunt_short', 'liq-hunt-'): 1.0,
    # signal_confluence — meta-signal (persistence + compounding of first-order signals)
    ('signal_confluence', 'confluence+'): 1.5,
    ('signal_confluence', 'confluence-'): 1.5,
    # pump_catcher — momentum breakout (early-stage velocity + acceleration)
    ('pump_catcher_long', 'pump-catcher+'):  1.6,  # boosted for hotset competitiveness
    ('pump_catcher_short', 'pump-catcher-'): 1.6,
    # ichimoku_cloud — underperforms RS standalone (50% WR vs 70%), lowered to 0.5
    ('ichimoku_long',  'ichimoku+'):  0.5,
    ('ichimoku_short', 'ichimoku-'):  0.5,
    # btc_wave_detector — BTC EMA300 crossover + volume surge (high-conviction wave pattern)
    ('btc_wave_long', 'btc-wave+'):  1.5,  # boosted for hotset competitiveness (tsunami, not ripple)
    # open_skies — LONG-only open skies breakout (no resistance overhead)
    ('open_skies_long', 'open-skies+'): 1.4,  # BOOSTED 2026-09-11 — 77.8% WR in EXTREME, solid structural breakout
    ('resistance_break_long', 'resistance-break+'): 1.1,  # resistance break + pullback, early entry
    # sma20_dip — LONG-only SMA20 pullback in uptrend (mean reversion)
    ('sma20_dip_long', 'sma20-dip+'): 1.2,  # pullback entry at SMA20, proven INJ pattern
    # continuum_score — extreme score signals from continuum engine
    ('continuum_score_long', 'continuum+'): 1.7,           # BOOSTED 2026-09-21 — contrarian LONG at extreme bearish
    ('continuum_score_short', 'continuum-'): 1.7,          # BOOSTED 2026-09-21 — contrarian SHORT at extreme bullish
    # continuum_score momentum — zone-transition signals (score crosses 50)
    ('continuum_score_long', 'continuum-mom+'): 1.5,       # BOOSTED 2026-09-21 — momentum LONG (score crossing above 50)
    ('continuum_score_short', 'continuum-mom-'): 1.5,      # BOOSTED 2026-09-21 — momentum SHORT (score crossing below 50)
    # continuum_oscillator — score cadence momentum signals (signal_type is continuum_osc_long/short)
    ('continuum_osc_long', 'continuum-osc+'): 1.5,  # BOOSTED 2026-09-21 — momentum LONG, 88% WR when score > 80
    ('continuum_osc_short', 'continuum-osc-'): 1.5, # BOOSTED 2026-09-21 — momentum SHORT, 88% WR when score < 20
    # continuum_trend — linreg trendline alignment (structural momentum)
    ('continuum_trend_long', 'continuum-trend+'): 1.6,     # BOOSTED 2026-09-21 — trendline LONG (BULL alignment)
    ('continuum_trend_short', 'continuum-trend-'): 1.6,    # BOOSTED 2026-09-21 — trendline SHORT (BEAR alignment)
    # Warrior Trading signals (book strategy conversion 2026-09-12)
    # BOOSTED 1.2→1.6 2026-11-04 (CEO SHIP-LIVE, consult 20261104, T speed override)
    # — amplification target with the bb-squeeze+ boost above: 14d warrior-sr-
    # confirm- 5T 100%WR +$0.27 and warrior-sr-confirm+ 12T 75%WR +$0.20, both
    # already admitted (confluence PASS → HOTSET-FINAL-ADD → exec fills) but
    # emission-thin, so the only lever that raises their fill share is score: a
    # higher source_mult lifts final confidence at exec (observed exec conf 46.5
    # for CRV warrior-sr-confirm-, close to the 40 floor) and hotset rank.
    # METRIC (registry harvest-ship-2026-11-04): warrior+bb-squeeze share of the
    # next-100 fills 10%→25%. REVERT: 1.2. Score-only — touches no gate.
    ('warrior_sr_confirm_long',  'warrior-sr-confirm+'): 1.6,   # S/R + candlestick + volume
    ('warrior_sr_confirm_short', 'warrior-sr-confirm-'): 1.6,   # S/R + candlestick + volume
    ('breakout_pullback_long',   'breakout-pullback+'):  1.3,   # breakout → pullback (high R:R)
    ('breakout_pullback_short',  'breakout-pullback-'):  1.3,   # breakout → pullback (high R:R)
    ('volume_climax_long',       'volume-climax+'):      1.25,  # volume rejection reversal
    ('volume_climax_short',      'volume-climax-'):      1.25,  # volume rejection reversal
    ('hh_hl_breakout_long',      'hh-hl+'):              1.5,   # Structure Sniper — multi-confluence, high conviction
    ('hh_hl_breakout_short',     'hh-hl-'):              1.5,   # Structure Sniper — multi-confluence, high conviction
    # rr_structural — structural R:R quality signal
    ('rr_structural_long',  'rr-struct+'):  0.85,  # REDUCED 2026-09-11 — was 1.3x→1.1x→0.85x, over-weighted
    ('rr_structural_short', 'rr-struct-'):  0.85,  # REDUCED 2026-09-11 — was 1.3x→1.1x→0.85x, over-weighted
    ('rr_structural_v2_long', 'rr-struct-v2+'): 1.0,  # v2 LONG with falling-knife filter
    # wall_street_cycle — euphoria/capitulation reversal (Wall Street Psychology Cycle)
    ('wall_street_cycle_long',  'wall-st-cycle+'):  1.25,  # capitulation LONG — buy the fear
    ('wall_street_cycle_short', 'wall-st-cycle-'):  1.25,  # euphoria SHORT — sell the greed
    # trend_ignition — early-stage breakout at trend START (100% WR backtest)
    ('trend_ignition_long', 'trend-ignition+'):  1.3,  # NEW — 100% WR 7-day backtest, volume+compression breakout
    # volume_breakout — 68.8%WR +$1.41/7d, wins across 10+ tokens. signal_reporter 2026-09-22
    ('volume_breakout_long', 'volume-breakout-long+'): 1.4,  # BOOSTED 1.25→1.4 2026-10-10 — 14d 15T 46.7%WR +$1.35 +3.01%avg. High-volatility winner. CEO re-enabled 10-10.
    # volume_buildup SHORT — sustained volume accumulation SHORT. signal_reporter 2026-10-24
    ('volume_buildup_short', 'volume-buildup-'): 1.2,  # BOOSTED 1.0→1.2 — 24h 6T 83.3%WR +$0.55 across 6 tokens; 14d 22T 68.2%WR +$0.58
}
DEFAULT_SOURCE_WEIGHT = 1.0

# Load auto-tuned combo weights (written by self_learner.py)
COMBO_WEIGHTS_FILE = '/root/.hermes/data/combo_weights.json'
_AUTO_COMBO_WEIGHTS = {}
try:
    with open(COMBO_WEIGHTS_FILE) as _f:
        _AUTO_COMBO_WEIGHTS = json.load(_f)
except (FileNotFoundError, json.JSONDecodeError):
    pass

def _get_source_weight(signal_type, source):
    """Return confidence multiplier for (signal_type, source). First-match wins.
    
    Auto-tuned combo weights (from self_learner) take priority over static weights.
    Uses exact match or delimiter-bound match to avoid false prefix collisions.
    """
    if not source:
        return DEFAULT_SOURCE_WEIGHT
    # Check auto-tuned combo weights first (highest priority)
    for combo_src, weight in _AUTO_COMBO_WEIGHTS.items():
        if source == combo_src or source.startswith(combo_src + ','):
            return weight
    # Then check static weights
    for (stype, prefix), weight in SIGNAL_SOURCE_WEIGHTS.items():
        if signal_type == stype and source.startswith(prefix):
            return weight
    return DEFAULT_SOURCE_WEIGHT


# ── Temporal Confluence: signal repetition counter ───────────────────────────
# Spec: plans/temporal-confluence-spec.md
# Counts how many times the same token+direction fired in the temporal window.
# Uses decision IN ('PENDING','EXPIRED') — NOT executed=0 (expired signals have
# executed=1 but represent real detections).
def _temporal_confluence_count(token: str, direction: str) -> int:
    """Count recent signal fires for token+direction within the temporal window."""
    try:
        from hermes_constants import TEMPORAL_CONFLUENCE_WINDOW_MIN
        _tc_conn = sqlite3.connect(RUNTIME_DB, timeout=3)
        try:
            _tc_cur = _tc_conn.cursor()
            _tc_cur.execute("""
                SELECT COUNT(*) FROM signals
                WHERE token = ? AND direction = ?
                  AND decision IN ('PENDING', 'EXPIRED')
                  AND created_at > datetime('now', ?)
            """, (token.upper(), direction.upper(),
                  f'-{TEMPORAL_CONFLUENCE_WINDOW_MIN} minutes'))
            _tc_row = _tc_cur.fetchone()
            return _tc_row[0] if _tc_row else 0
        finally:
            _tc_cur.close()
            _tc_conn.close()
    except Exception:
        return 0  # fail-open: no temporal bypass on error


# ── Weather Vane: Directional Outcome Tracker ────────────────────────────────
def get_directional_outcome(direction: str) -> tuple:
    """
    Query recent trade outcomes for this direction across all tokens.
    Returns (losses, total, win_rate) from the last N trades within the time window.

    Used by _score_signal to apply the weather vane penalty when a direction
    is experiencing a cluster of losses (regime shift detection).
    """
    from hermes_constants import (
        DIRECTIONAL_OUTCOME_WINDOW,
        DIRECTIONAL_OUTCOME_TIME_WINDOW,
    )
    conn = None
    try:
        conn = sqlite3.connect(RUNTIME_DB, timeout=10)
        c = conn.cursor()
        c.execute("""
            SELECT COUNT(*) as total,
                   SUM(CASE WHEN is_win = 0 THEN 1 ELSE 0 END) as losses,
                   ROUND(100.0 * SUM(CASE WHEN is_win = 1 THEN 1 ELSE 0 END) / COUNT(*), 1) as wr
            FROM (
                SELECT is_win FROM signal_outcomes
                WHERE direction = ?
                  AND created_at > datetime('now', '-' || ? || ' minutes')
                ORDER BY created_at DESC
                LIMIT ?
            )
        """, (direction.upper(), DIRECTIONAL_OUTCOME_TIME_WINDOW, DIRECTIONAL_OUTCOME_WINDOW))
        row = c.fetchone()
        if row and row[0] > 0:
            return (row[1] or 0, row[0], row[2] or 0.0)
        return (0, 0, 0.0)
    except Exception:
        return (0, 0, 0.0)
    finally:
        if conn:
            conn.close()


def get_directional_outcome_long(direction: str) -> tuple:
    """
    Long-window version: catches slow bleeds over 4 hours that don't hit the
    short-window threshold (3 losses in 5 trades / 30 min).
    Returns (losses, total, win_rate) from a 240-minute window.
    """
    from hermes_constants import (
        DIRECTIONAL_OUTCOME_INTEGRAL_WINDOW,
        DIRECTIONAL_OUTCOME_INTEGRAL_THRESHOLD,
    )
    conn = None
    try:
        conn = sqlite3.connect(RUNTIME_DB, timeout=10)
        c = conn.cursor()
        c.execute("""
            SELECT COUNT(*) as total,
                   SUM(CASE WHEN is_win = 0 THEN 1 ELSE 0 END) as losses,
                   ROUND(100.0 * SUM(CASE WHEN is_win = 1 THEN 1 ELSE 0 END) / COUNT(*), 1) as wr
            FROM (
                SELECT is_win FROM signal_outcomes
                WHERE direction = ?
                  AND created_at > datetime('now', '-' || ? || ' minutes')
                ORDER BY created_at DESC
                LIMIT ?
            )
        """, (direction.upper(), DIRECTIONAL_OUTCOME_INTEGRAL_WINDOW, DIRECTIONAL_OUTCOME_INTEGRAL_THRESHOLD + 5))
        row = c.fetchone()
        if row and row[0] > 0:
            return (row[1] or 0, row[0], row[2] or 0.0)
        return (0, 0, 0.0)
    except Exception:
        return (0, 0, 0.0)
    finally:
        if conn:
            conn.close()


def _is_direction_locked(direction: str) -> bool:
    """Check if direction is locked due to recent catastrophic loss (3+/5 trades, velocity>=0.5).
    Returns True if lock is active (suppress all signals in this direction).
    Only outcomes from the last 2h count — stale losses from broken system
    periods should not lock fresh winning signals."""
    from hermes_constants import (
        DIRECTIONAL_OUTCOME_LOCK_ENABLED,
        DIRECTIONAL_OUTCOME_LOCK_MINUTES,
        DIRECTIONAL_OUTCOME_LOCK_VELOCITY,
    )
    if not DIRECTIONAL_OUTCOME_LOCK_ENABLED:
        return False
    conn = None
    try:
        conn = sqlite3.connect(RUNTIME_DB, timeout=10)
        c = conn.cursor()
        cutoff = (datetime.now() - timedelta(hours=2)).strftime('%Y-%m-%d %H:%M:%S')
        c.execute("""
            SELECT is_win, created_at FROM signal_outcomes
            WHERE direction = ? AND created_at >= ?
            ORDER BY created_at DESC LIMIT 5
        """, (direction.upper(), cutoff))
        rows = c.fetchall()
        if len(rows) < 5:
            return False
        losses = sum(1 for is_win, _ in rows if is_win == 0)
        loss_velocity = losses / len(rows)
        if loss_velocity < DIRECTIONAL_OUTCOME_LOCK_VELOCITY:
            return False
        last_at = rows[0][1]
        last_dt = datetime.strptime(last_at, '%Y-%m-%d %H:%M:%S')
        lock_until = last_dt + timedelta(minutes=DIRECTIONAL_OUTCOME_LOCK_MINUTES)
        locked = datetime.now() < lock_until
        if locked:
            log(f"  🔒 [DIRECTION-LOCK] {direction}: locked until {lock_until:%H:%M} ({losses}/5 catastrophic, {DIRECTIONAL_OUTCOME_LOCK_MINUTES}min lock)")
        return locked
    except Exception:
        return False
    finally:
        if conn:
            conn.close()


def check_volatility_floor(token: str) -> float:
    """Check if token has enough price volatility to trade.
    Returns penalty multiplier (1.0 = OK, 0.0 = hard block).
    Uses std/mean of last 20 5m closes as volatility metric.
    Backtested: vol<0.30% on SHORT → 74% WR on kept trades, +$1.79/14d."""
    from hermes_constants import VOL_FLOOR_ENABLED, VOL_FLOOR_THRESHOLD
    if not VOL_FLOOR_ENABLED:
        return 1.0
    conn = None
    try:
        conn = sqlite3.connect(CANDLES_DB, timeout=5)
        cur = conn.cursor()
        cur.execute("""
            SELECT close FROM candles_5m
            WHERE token = ? AND is_closed = 1
            ORDER BY ts DESC LIMIT 20
        """, (token.upper(),))
        closes = [r[0] for r in cur.fetchall()]
        if len(closes) < 10:
            return 1.0  # not enough data, fail open
        mean_c = sum(closes) / len(closes)
        if mean_c <= 0:
            return 1.0
        variance = sum((c - mean_c) ** 2 for c in closes) / len(closes)
        volatility = (variance ** 0.5) / mean_c * 100  # std/mean as %
        if volatility < VOL_FLOOR_THRESHOLD:
            return 0.0  # hard block — no energy
        return 1.0
    except Exception:
        return 1.0  # fail open on error
    finally:
        if conn:
            try:
                conn.close()
            except Exception:
                pass


def _get_btc_momentum() -> float:
    """Get BTC 3h momentum as percentage change.
    Uses 1h candles: (current - 3h ago) / 3h ago * 100.
    Returns momentum % or 0.0 on error."""
    conn = None
    try:
        conn = sqlite3.connect(CANDLES_DB, timeout=10)
        c = conn.cursor()
        c.execute("""
            SELECT close FROM candles_1h
            WHERE token = 'BTC'
            ORDER BY ts DESC LIMIT 4
        """)
        rows = c.fetchall()
        if len(rows) < 4:
            return 0.0
        now_price = rows[0][0]
        ago_price = rows[3][0]
        if ago_price <= 0:
            return 0.0
        return (now_price - ago_price) / ago_price * 100
    except Exception:
        return 0.0
    finally:
        if conn:
            try: conn.close()
            except Exception: pass


def _get_short_wr(window: int = 10) -> float:
    """Get SHORT win rate over last N trades across all tokens.
    Returns WR% (0-100) or 50.0 on error (neutral)."""
    conn = None
    try:
        conn = sqlite3.connect(RUNTIME_DB, timeout=10)
        c = conn.cursor()
        c.execute("""
            SELECT COUNT(*) as total,
                   SUM(CASE WHEN is_win = 1 THEN 1 ELSE 0 END) as wins
            FROM (
                SELECT is_win FROM signal_outcomes
                WHERE direction = 'SHORT'
                ORDER BY created_at DESC LIMIT ?
            )
        """, (window,))
        row = c.fetchone()
        if row and row[0] > 0:
            return round((row[1] or 0) / row[0] * 100, 1)
        return 50.0
    except Exception:
        return 50.0
    finally:
        if conn:
            conn.close()


def get_tide_penalty(token: str, direction: str) -> float:
    """Tide detection: BTC 3h momentum + SHORT win rate confirmation.
    Returns penalty multiplier (1.0 = no penalty, TIDE_PENALTY = suppressed).

    Bearish tide: BTC 3h falling AND SHORT WR > 55% → suppress LONG
    Bullish tide: BTC 3h rising AND SHORT WR < 45% → suppress SHORT
    """
    from hermes_constants import (
        TIDE_ENABLED, TIDE_PENALTY, TIDE_BOOST, TIDE_BTC_MOM_WINDOW,
        TIDE_BTC_MOM_FALLING, TIDE_BTC_MOM_RISING,
        TIDE_SHORT_WR_THRESHOLD_HIGH, TIDE_SHORT_WR_THRESHOLD_LOW,
    )
    if not TIDE_ENABLED:
        return 1.0
    btc_mom = _get_btc_momentum()
    short_wr = _get_short_wr()
    # Bearish tide: BTC falling + SHORT winning → suppress LONG, boost SHORT
    if btc_mom < TIDE_BTC_MOM_FALLING and short_wr > TIDE_SHORT_WR_THRESHOLD_HIGH:
        if direction.upper() == 'LONG':
            log(f"  🌊 [TIDE] {token} LONG: bearish tide (BTC {btc_mom:+.2f}%, SHORT WR={short_wr:.0f}%) → {TIDE_PENALTY}x")
            return TIDE_PENALTY
        if direction.upper() == 'SHORT':
            log(f"  🌊 [TIDE] {token} SHORT: bearish tide (BTC {btc_mom:+.2f}%, SHORT WR={short_wr:.0f}%) → {TIDE_BOOST}x")
            return TIDE_BOOST
    # Bullish tide: BTC rising + SHORT losing → suppress SHORT, boost LONG
    if btc_mom > TIDE_BTC_MOM_RISING and short_wr < TIDE_SHORT_WR_THRESHOLD_LOW:
        if direction.upper() == 'SHORT':
            log(f"  🌊 [TIDE] {token} SHORT: bullish tide (BTC {btc_mom:+.2f}%, SHORT WR={short_wr:.0f}%) → {TIDE_PENALTY}x")
            return TIDE_PENALTY
        if direction.upper() == 'LONG':
            log(f"  🌊 [TIDE] {token} LONG: bullish tide (BTC {btc_mom:+.2f}%, SHORT WR={short_wr:.0f}%) → {TIDE_BOOST}x")
            return TIDE_BOOST
    return 1.0


def get_zscore_accel_penalty(token: str, direction: str) -> float:
    """Surfing.md quadrant filter: z-score + acceleration alignment.

    Aligned (momentum with direction):  1.0 (no penalty)
    Misaligned (momentum against dir):  ZSCORE_ACCEL_PENALTY
    Neutral (no clear signal):          1.0
    """
    from hermes_constants import (
        ZSCORE_ACCEL_ENABLED, ZSCORE_ACCEL_Z_THRESHOLD,
        ZSCORE_ACCEL_ACCEL_THRESHOLD, ZSCORE_ACCEL_PENALTY,
    )
    if not ZSCORE_ACCEL_ENABLED:
        return 1.0

    conn = None
    try:
        conn = sqlite3.connect(RUNTIME_DB, timeout=5)
        cur = conn.cursor()
        cur.execute("""
            SELECT price_acceleration FROM token_speeds WHERE token = ?
        """, (token.upper(),))
        speed_row = cur.fetchone()
        cur.execute("""
            SELECT z_score FROM signals
            WHERE token = ? AND z_score IS NOT NULL
            ORDER BY created_at DESC LIMIT 1
        """, (token.upper(),))
        z_row = cur.fetchone()
    finally:
        if conn:
            try: conn.close()
            except Exception: pass

    if not speed_row or not z_row:
        return 1.0

    accel = speed_row[0] or 0.0
    z_score = z_row[0] or 0.0

    # Surfing.md quadrants: z-score = WHERE in range, accel = WHERE it's going
    # Aligned:  LONG + z>0 + accel>0 (momentum building up)
    #           SHORT + z<0 + accel<0 (downward momentum)
    # Misaligned: opposite directions — wrong wave
    if direction.upper() == 'LONG':
        if z_score > ZSCORE_ACCEL_Z_THRESHOLD and accel > ZSCORE_ACCEL_ACCEL_THRESHOLD:
            return 1.0  # aligned — momentum building for LONG
        if z_score < -ZSCORE_ACCEL_Z_THRESHOLD and accel < -ZSCORE_ACCEL_ACCEL_THRESHOLD:
            return ZSCORE_ACCEL_PENALTY  # collapsing — wrong for LONG
    elif direction.upper() == 'SHORT':
        if z_score < -ZSCORE_ACCEL_Z_THRESHOLD and accel < -ZSCORE_ACCEL_ACCEL_THRESHOLD:
            return 1.0  # aligned — downward momentum for SHORT
        if z_score > ZSCORE_ACCEL_Z_THRESHOLD and accel > ZSCORE_ACCEL_ACCEL_THRESHOLD:
            return ZSCORE_ACCEL_PENALTY  # rising — wrong for SHORT

    return 1.0  # neutral quadrant


# ── Directional Cap ──────────────────────────────────────────────────────────
def _check_directional_cap(direction: str) -> str | None:
    """
    Check if adding a position in this direction would exceed the directional cap.
    Returns None if allowed, or a reason string if blocked.

    Uses PostgreSQL to count open positions by direction.
    """
    from hermes_constants import DIRECTIONAL_CAP_MAX_PCT
    conn = None
    try:
        import psycopg2
        conn = psycopg2.connect(host='/var/run/postgresql', database='brain',
                                user='postgres', connect_timeout=5)
        cur = conn.cursor()
        cur.execute("""
            SELECT direction, COUNT(*) as cnt
            FROM trades
            WHERE status = 'open' AND server = 'Hermes'
              AND (signal IS NULL OR signal NOT LIKE '%-hedge')
            GROUP BY direction
        """)
        counts = {row[0]: row[1] for row in cur.fetchall()}
        cur.close()

        long_count = counts.get('LONG', 0)
        short_count = counts.get('SHORT', 0)
        total = long_count + short_count

        if total == 0:
            return None  # no open positions, always allowed

        # Cap only matters when BOTH directions have positions.
        # If one direction has 0 positions, allow freely — the other direction
        # needs to build up before the cap becomes meaningful.
        # 2L/0S → LONG allowed (SHORT side empty, cap N/A)
        # 4L/1S → LONG blocked (80% already at cap)
        # 4L/1S → SHORT allowed (0% SHORT, can rebalance)
        if direction.upper() == 'LONG':
            if short_count == 0:
                return None  # no SHORTs yet — cap N/A, allow LONGs
            current_ratio = (long_count / total) * 100
            if current_ratio >= DIRECTIONAL_CAP_MAX_PCT:
                return f"{long_count}/{total} LONG = {current_ratio:.0f}% at {DIRECTIONAL_CAP_MAX_PCT:.0f}% cap"
        else:
            if long_count == 0:
                return None  # no LONGs yet — cap N/A, allow SHORTs
            current_ratio = (short_count / total) * 100
            if current_ratio >= DIRECTIONAL_CAP_MAX_PCT:
                return f"{short_count}/{total} SHORT = {current_ratio:.0f}% at {DIRECTIONAL_CAP_MAX_PCT:.0f}% cap"

        return None  # within cap
    except Exception as e:
        log(f"  [WARN] _check_directional_cap PostgreSQL error: {e}", 'WARN')
        return None  # fail open — don't block trades on DB errors
    finally:
        if conn:
            try: conn.close()
            except Exception: pass


# ── RR Multiplier Tracker (for dynamic RSI ceiling) ──────────────────────────
# Stores the last RR multiplier computed by _score_signal() for each token:direction
# Used by the RSI ceiling check to allow high-RR signals at higher RSI levels
_rr_mult_tracker = {}  # {(token, direction): rr_mult}

# ── Penalty Product Tracker (CEO Fix 1 — penalty-gated execution) ────────────
# Stores the raw 26-factor multiplier product from _score_signal() per token:direction.
# decider_run reads this via hotset entry penalty_product and multiplies
# final_confidence × max(product, 0.3) before MIN_EXEC_CONFIDENCE check.
_penalty_product_tracker = {}  # {(token, direction): raw_mult_product}

# ── TVS Cooldown Override Rate Limiter ──────────────────────────────────────
# Max 1 thesis override per token:direction per 4 hours
_thesis_override_tracker = {}  # {(token, direction): (count, first_time_ts)}
_THESIS_OVERRIDE_MAX = 1
_THESIS_OVERRIDE_WINDOW = 14400  # 4 hours

def _can_override_cooldown(token, direction):
    """Check if we can apply a thesis cooldown override (rate-limited)."""
    import time
    key = (token.upper(), direction.upper())
    now = time.time()
    count, first_time = _thesis_override_tracker.get(key, (0, 0))
    if now - first_time > _THESIS_OVERRIDE_WINDOW:
        # Window expired — reset
        _thesis_override_tracker[key] = (1, now)
        return True
    if count < _THESIS_OVERRIDE_MAX:
        _thesis_override_tracker[key] = (count + 1, first_time)
        return True
    return False


# ── Scoring ───────────────────────────────────────────────────────────────────
def _score_signal(token, direction, conf, source, signal_type,
                  age_m, compact_rounds, regime, regime_conf, speed_data,
                  _btc_ctx_cached=None, _vol_regime=None, dry=False):
    """
    Deterministic score formula:

    score = confidence
            × survival_bonus   (1 + cr*0.15, only if cr>0 AND age_m<5)
            × staleness_mult  max(0, 1.0 - age_m*0.1)  → 0 at 10min (CEO: was 5min, too aggressive)
            × trend_alignment_mult  (consolidated 2026-10-01 — was reg_mult + continuum_mult + trend_filter_mult + dir_bias_mult + alt_btc_div_mult)
            × source_mult     (from _get_source_weight)
            × speed_mult      (+15% if speed_percentile >= 80)
    """
    # ── Confidence filter: block extremes (worst performers) ──────────────
    from hermes_constants import CONF_FILTER_ENABLED, CONF_FILTER_MAX, CONF_FILTER_MIN
    if CONF_FILTER_ENABLED and conf >= CONF_FILTER_MAX:
        return 0.0  # hard block — overconfident trades buy the top
    if CONF_FILTER_ENABLED and conf < CONF_FILTER_MIN:
        return 0.0  # hard block — low-confidence signals are noise (CEO 2026-09-01: <75 tier 28.6% WR -$0.72/24h)

    # ── Directional Cap: prevent monoculture (2026-09-05) ────────────────
    # CEO recommendation: cap open positions at 65% in one direction.
    # Prevents regime-transition bleed when one direction dominates.
    from hermes_constants import DIRECTIONAL_CAP_ENABLED, DIRECTIONAL_CAP_MAX_PCT
    if DIRECTIONAL_CAP_ENABLED:
        try:
            _cap_result = _check_directional_cap(direction)
            if _cap_result is not None:
                log(f"  🧢 [DIR-CAP] {token} {direction}: BLOCKED — {_cap_result}")
                return 0.0
        except Exception as e:
            log(f"  [WARN] Directional cap check failed: {e}", 'WARN')

    # ── BTC Chop Gate: block momentum signals when BTC flat (2026-09-11) ─
    # Hard gate — no voting, no overrides. When BTC 30m momentum is flat,
    # momentum signals have no tailwind and fail in chop.
    # Layer A of chop regime signal gating plan.
    # OVERRIDE: When BTC 4h is LONG_BIAS/SHORT_BIAS with strong slope, allow through (2026-09-21)
    from hermes_constants import BTC_CHOP_GATE_ENABLED, BTC_CHOP_GATE_THRESHOLD, BTC_CHOP_GATE_3H_PCT, CHOP_GATE_LOG_ONLY
    if BTC_CHOP_GATE_ENABLED:
        _gate_conn = None
        try:
            _gate_conn = sqlite3.connect(RUNTIME_DB, timeout=5)
            _gate_row = _gate_conn.execute(
                "SELECT velocity FROM momentum_cache WHERE token='BTC'"
            ).fetchone()
            if _gate_row and _gate_row[0] is not None:
                _btc_30m = _gate_row[0]
                _btc_3h_mom = _get_btc_momentum()
                # FIX T 2026-10-04: flat ONLY if BOTH velocity AND 3h % are small.
                # velocity=16×5m regression slope (unit-mismatched vs threshold);
                # 3h % is pump/dump truth. Either signal moving → not chop.
                _btc_flat = (abs(_btc_30m) < BTC_CHOP_GATE_THRESHOLD and
                             abs(_btc_3h_mom) < BTC_CHOP_GATE_3H_PCT)
                if (not _btc_flat and abs(_btc_30m) < BTC_CHOP_GATE_THRESHOLD):
                    log(f"  ✅ [BTC-CHOP-3H] {token} {direction} {signal_type} — BTC 3h={_btc_3h_mom:+.3f}% >= {BTC_CHOP_GATE_3H_PCT}%, not flat despite velocity {_btc_30m:+.3f}")
                if _btc_flat:
                    # BTC is flat — check if continuum oscillator overrides (fast indicator)
                    # CONTINUUM OVERRIDE: allow signal if BTC structure is clear
                    # Uses market_phase + linreg_direction (same as continuum authority)
                    _override = False

                    # ── BTC-exempt signals: bypass chop gate entirely ──
                    # pump-chain, mover, open-skies, accel-300 have proven standalone edge
                    _src_lower = (source or '').lower().replace('_', '-')
                    _sig_lower = (signal_type or '').lower().replace('_', '-')
                    _is_btc_exempt = any(x in _src_lower or x in _sig_lower for x in
                                         ('pump-chain', 'mover', 'open-skies', 'accel-300', 'volume-buildup'))
                    if _is_btc_exempt:
                        _override = True
                        log(f"  ✅ [BTC-CHOP-OVERRIDE] {token} {direction} {signal_type} — BTC-exempt signal type, bypassing chop gate")

                    if not _override:
                        try:
                            import os as _cont_os2
                            _cont_db2 = _cont_os2.path.join(HERMES_DATA, 'continuum.db')
                            _cont_conn2 = None
                            try:
                                _cont_conn2 = sqlite3.connect(_cont_db2, timeout=3)
                                _cont_row2 = _cont_conn2.execute(
                                    "SELECT market_phase, linreg_direction, ema300_position "
                                    "FROM continuum_states WHERE token='BTC' ORDER BY ts DESC LIMIT 1"
                                ).fetchone()
                            finally:
                                if _cont_conn2:
                                    try: _cont_conn2.close()
                                    except: pass
                            if _cont_row2:
                                _p2, _l2, _e2 = _cont_row2[0], _cont_row2[1], _cont_row2[2]
                                # Allow SHORT when BTC is DECLINING or bearish structure
                                # FIX: also allow when linreg is BEAR/LEAN_BEAR (structural downtrend) or ema300 is BELOW
                                # STORMY removed 2026-10-01 — audit found STORMY shorts lost at 30.8% WR (n=26, t=-2.40)
                                if direction.upper() == 'SHORT' and (
                                    _p2 == 'DECLINING' or
                                    (_p2 in ('CALM', 'RECOVERY') and _l2 in ('LEAN_BEAR', 'BEAR') and _e2 == 'BELOW') or
                                    (_l2 in ('LEAN_BEAR', 'BEAR') and _e2 == 'BELOW') or  # structural bear regardless of phase
                                    (_p2 == 'RANGING' and _l2 in ('LEAN_BEAR', 'BEAR'))  # ranging + bearish linreg
                                ):
                                    _override = True
                                    log(f"  ✅ [BTC-CHOP-OVERRIDE] {token} SHORT — continuum says {_p2}+{_l2}+{_e2}, allowing despite chop gate")
                                # Allow LONG when BTC is bullish structure
                                # FIX: accept AT (hysteresis considers AT→ABOVE after 55 min) (2026-09-23)
                                # FIX T 2026-10-04: structural bull any phase — mirror bear 2026-09-20 (line above)
                                elif direction.upper() == 'LONG' and (
                                    # FIX brain_auditor 2026-10-06: bare RECOVERY/NEUTRAL allowed LONG
                                    # override even in full bear structure. SUPER trend-ride+ opened
                                    # RECOVERY+LEAN_BEAR+BELOW after CONTINUUM-BLOCK, then this clause
                                    # reopened it via chop-gate override. Require non-bear linreg for
                                    # bare phase clause; structural bull still allows any phase.
                                    (_p2 in ('RECOVERY', 'NEUTRAL') and _l2 not in ('LEAN_BEAR', 'BEAR')) or
                                    (_p2 == 'CALM' and _l2 in ('LEAN_BULL', 'BULL') and _e2 in ('ABOVE', 'AT')) or
                                    (_l2 in ('LEAN_BULL', 'BULL') and _e2 in ('ABOVE', 'AT') and
                                     not (_p2 == 'DECLINING' and _e2 == 'AT'))  # structural bull; AT transitional EXCEPT DECLINING (brain_auditor 2026-10-11: DECLINING+LEAN_BULL+AT is chop flicker at EMA300 line — linreg flaps LEAN_BULL↔LEAN_BEAR minute-to-minute, 0W/3L matched trades; DECLINING+ABOVE real reclaim stays bullish)
                                ):
                                    _override = True
                                    log(f"  ✅ [BTC-CHOP-OVERRIDE] {token} LONG — continuum says {_p2}+{_l2}+{_e2}, allowing despite chop gate")
                            else:
                                log(f"  ⚠️ [BTC-CHOP-OVERRIDE] {token} {direction} — no continuum data for BTC, defaulting to override (allow)")
                                _override = True  # no continuum data → don't block
                        except Exception as e:
                            log(f"  ⚠️ [BTC-CHOP-OVERRIDE] {token} {direction} — continuum check failed: {e}, defaulting to override (allow)")
                            _override = True  # DB error → don't block
                        finally:
                            pass

                    if not _override:
                        # BTC is flat — check if signal is momentum family
                        from chop_detector import _classify_signal
                        _sig_family = _classify_signal(signal_type)
                        if _sig_family == 'MOMENTUM':
                            # FIX 2026-10-11: per-coin momentum check — GRASS +3.43% was
                            # blocked because BTC 30m=+0.012% (flat). Token has own momentum.
                            _bgc_mom = False
                            try:
                                from chop_detector import get_coin_trend_score as _bgc_gcts
                                _bgc_score = _bgc_gcts(token)
                                if _bgc_score >= 61:
                                    _bgc_mom = True
                            except Exception:
                                pass
                            if not _bgc_mom:
                                try:
                                    import sqlite3 as _bgc_sq
                                    from paths import HERMES_DATA as _bgc_hd
                                    _bgc_conn = _bgc_sq.connect(f'{_bgc_hd}/candles.db', timeout=3)
                                    try:
                                        _bgc_candles = _bgc_conn.execute(
                                            "SELECT close FROM candles_15m WHERE token=? AND is_closed=1 ORDER BY ts DESC LIMIT 20",
                                            (token.upper(),)
                                        ).fetchall()
                                    finally:
                                        _bgc_conn.close()
                                    if len(_bgc_candles) >= 10:
                                        _bgc_closes = [r[0] for r in reversed(_bgc_candles)]
                                        _bgc_vel = (_bgc_closes[-1] - _bgc_closes[-6]) / _bgc_closes[-6] * 100 if _bgc_closes[-6] > 0 else 0
                                        _bgc_sma = sum(_bgc_closes[-20:]) / len(_bgc_closes[-20:])
                                        if abs(_bgc_vel) > 0.3 and _bgc_closes[-1] > _bgc_sma:
                                            _bgc_mom = True
                                except Exception:
                                    pass
                            if _bgc_mom:
                                log(f"  ✅ [BTC-CHOP-BYPASS] {token} {direction} {signal_type} — BTC flat but coin has own momentum, allowed")
                            elif CHOP_GATE_LOG_ONLY:
                                log(f"  🚧 [BTC-CHOP-GATE] {token} {direction} {signal_type}: WOULD BLOCK — BTC 30m={_btc_30m:+.3f}% (flat), signal={_sig_family}")
                            else:
                                log(f"  🚧 [BTC-CHOP-GATE] {token} {direction} {signal_type}: BLOCKED — BTC 30m={_btc_30m:+.3f}% (flat), signal={_sig_family}")
                                return 0.0
        except Exception as e:
            log(f"  [WARN] BTC chop gate check failed: {e}", 'WARN')
        finally:
            if _gate_conn:
                try:
                    _gate_conn.close()
                except Exception:
                    pass

    # ── BTC Timing Guard: block signals when BTC already moved (2026-09-11) ─
    # Per-signal-type thresholds. Prevents chasing rallies/drops.
    from hermes_constants import (
        BTC_TIMING_GUARD_ENABLED, BTC_TIMING_GUARD_LOG_ONLY,
        BTC_TIMING_GUARD_PUMP_CHAIN_LONG, BTC_TIMING_GUARD_PUMP_CHAIN_SHORT,
        BTC_TIMING_GUARD_PULLBACK_LONG, BTC_TIMING_GUARD_PULLBACK_SHORT,
        BTC_TIMING_GUARD_OPEN_SKIES_LONG, BTC_TIMING_GUARD_ACCEL_SHORT,
    )
    if BTC_TIMING_GUARD_ENABLED:
        _tg_conn = None
        try:
            _tg_conn = sqlite3.connect(RUNTIME_DB, timeout=5)
            _tg_row = _tg_conn.execute(
                "SELECT velocity FROM momentum_cache WHERE token='BTC'"
            ).fetchone()
            if _tg_row and _tg_row[0] is not None:
                _btc_30m = _tg_row[0]
                _bare_st = signal_type.rstrip('+-') if signal_type else ''
                _block = False
                _threshold = 0
                if direction == 'LONG':
                    if _bare_st == 'pump-chain':
                        _block = _btc_30m > BTC_TIMING_GUARD_PUMP_CHAIN_LONG
                        _threshold = BTC_TIMING_GUARD_PUMP_CHAIN_LONG
                    elif _bare_st == 'pullback-entry':
                        _block = _btc_30m > BTC_TIMING_GUARD_PULLBACK_LONG
                        _threshold = BTC_TIMING_GUARD_PULLBACK_LONG
                    elif _bare_st == 'open-skies':
                        _block = _btc_30m > BTC_TIMING_GUARD_OPEN_SKIES_LONG
                        _threshold = BTC_TIMING_GUARD_OPEN_SKIES_LONG
                elif direction == 'SHORT':
                    if _bare_st == 'pump-chain':
                        _block = _btc_30m < BTC_TIMING_GUARD_PUMP_CHAIN_SHORT
                        _threshold = BTC_TIMING_GUARD_PUMP_CHAIN_SHORT
                    elif _bare_st == 'pullback-entry':
                        _block = _btc_30m < BTC_TIMING_GUARD_PULLBACK_SHORT
                        _threshold = BTC_TIMING_GUARD_PULLBACK_SHORT
                    elif _bare_st == 'accel-300-v4-short':
                        _block = _btc_30m < BTC_TIMING_GUARD_ACCEL_SHORT
                        _threshold = BTC_TIMING_GUARD_ACCEL_SHORT
                if _block:
                    if BTC_TIMING_GUARD_LOG_ONLY:
                        log(f"  ⏱️ [TIMING-GUARD] {token} {direction} {signal_type}: WOULD BLOCK — BTC 30m={_btc_30m:+.3f}% (>{_threshold:+.2f}%), chasing")
                    else:
                        log(f"  ⏱️ [TIMING-GUARD] {token} {direction} {signal_type}: BLOCKED — BTC 30m={_btc_30m:+.3f}% (>{_threshold:+.2f}%), chasing")
                        return 0.0
        except Exception as e:
            log(f"  [WARN] BTC timing guard check failed: {e}", 'WARN')
        finally:
            if _tg_conn:
                try:
                    _tg_conn.close()
                except Exception:
                    pass

    # ── Chop Detector: preserve winrates during transitions (2026-09-05) ──
    # Detects chop via WR degradation + BTC flatness + FLAT vol regime.
    # Blocks momentum signals in chop (preserves their WR for next trend).
    # Allows mean-reversion signals (they thrive in chop).
    # CEO 2026-10-01: STANDALONE_BYPASS signals skip chop detector — they have
    # proven edge and are explicitly allowed to fire solo. Chop detector exists
    # to protect momentum winrates; standalone bypass signals don't need that.
    from hermes_constants import CHOP_DETECTOR_ENABLED
    chop_score_mult = 1.0
    if CHOP_DETECTOR_ENABLED:
        _chop_sig_norm = signal_type.replace('-', '_').rstrip('_+-')
        _chop_bypass_norm = {s.replace('-', '_').rstrip('_+-') for s in STANDALONE_BYPASS_SIGNALS}
        if _chop_sig_norm not in _chop_bypass_norm:
            try:
                from chop_detector import get_regime, should_trade_signal, get_coin_trend_score, _classify_signal
                from hermes_constants import (
                    CHOP_SCORE_MULT_ENABLED, CHOP_MOMENTUM_PENALTY_MULT,
                    CHOP_MEANREV_BOOST_MULT, CHOP_SCORE_MOMENTUM_PENALIZE,
                    CHOP_SCORE_MEANREV_BOOST,
                )
                _chop_regime = get_regime()
                _allowed, _chop_reason = should_trade_signal(signal_type, _chop_regime, token=token)
                if not _allowed:
                    log(f"  🌊 [CHOP] {token} {direction} {signal_type}: BLOCKED — {_chop_reason}")
                    return 0.0
                # chop-v2-spec: weak-trend (31-59) momentum penalized, mean-rev boosted.
                # should_trade_signal already allows these paths; multipliers were never applied.
                if CHOP_SCORE_MULT_ENABLED and token and _chop_regime.get('regime') == 'CHOP':
                    _chop_sc = get_coin_trend_score(token)
                    _chop_cls = _classify_signal(signal_type)
                    if _chop_cls == 'MOMENTUM' and _chop_sc < CHOP_SCORE_MOMENTUM_PENALIZE:
                        chop_score_mult = CHOP_MOMENTUM_PENALTY_MULT
                        log(f"  🌊 [CHOP-V2] {token}: momentum penalized {chop_score_mult:.2f}x (score={_chop_sc})")
                    elif _chop_cls == 'MEAN_REVERSION' and _chop_sc < CHOP_SCORE_MEANREV_BOOST:
                        chop_score_mult = CHOP_MEANREV_BOOST_MULT
                        log(f"  🌊 [CHOP-V2] {token}: mean-rev boosted {chop_score_mult:.2f}x (score={_chop_sc})")
            except Exception as e:
                log(f"  [WARN] Chop detector check failed: {e}", 'WARN')

    # ── Time block: penalty during dead zone (03-07 UTC) ───
    from hermes_constants import TIME_BLOCK_ENABLED, TIME_BLOCK_PENALTY, TIME_BLOCK_START, TIME_BLOCK_END
    utc_hour = datetime.now(timezone.utc).hour
    time_block_mult = 1.0
    if TIME_BLOCK_ENABLED:
        if TIME_BLOCK_START <= utc_hour < TIME_BLOCK_END:
            time_block_mult = TIME_BLOCK_PENALTY  # soft penalty

    # ── pump-chain+ dead hours block ──────────────────────────────────────
    # RE-ENABLED 2026-09-22: 14d data shows hours 0-5 and 23 = 0%WR (29T -$3.30).
    # Time-of-day pattern is real — pump-chain+ LONG loses in low-liquidity hours.
    from hermes_constants import PUMP_CHAIN_LONG_DEAD_HOURS
    _pc_bare = signal_type.rstrip('+-') if signal_type else ''
    if ('pump-chain' in _pc_bare or 'pump_chain' in _pc_bare) and direction.upper() == 'LONG':
        if utc_hour in PUMP_CHAIN_LONG_DEAD_HOURS:
            log(f"  🚫 [PUMP-CHAIN-DEAD-HOUR] {token} LONG blocked — hour {utc_hour} UTC")
            return 0.0

    # ── pump-chain- SHORT dead hours block ────────────────────────────────
    # 14d data: hours 2,3 = 7T 14.3%WR -$0.83. Hour 2: 3T 0%WR, Hour 3: 4T 25%WR.
    from hermes_constants import PUMP_CHAIN_SHORT_DEAD_HOURS
    if ('pump-chain' in _pc_bare or 'pump_chain' in _pc_bare) and direction.upper() == 'SHORT':
        if utc_hour in PUMP_CHAIN_SHORT_DEAD_HOURS:
            log(f"  🚫 [PUMP-CHAIN-SHORT-DEAD-HOUR] {token} SHORT blocked — hour {utc_hour} UTC")
            return 0.0

    # ── pullback-entry- SHORT dead hours block ────────────────────────────
    # 14d data: hours 0,1,3,7,10,11 = -$2.33/14d (25T all losing).
    from hermes_constants import PULLBACK_ENTRY_SHORT_DEAD_HOURS
    _pb_bare = signal_type.rstrip('+-') if signal_type else ''
    if ('pullback-entry' in _pb_bare or 'pullback_entry' in _pb_bare) and direction.upper() == 'SHORT':
        if utc_hour in PULLBACK_ENTRY_SHORT_DEAD_HOURS:
            log(f"  🚫 [PULLBACK-DEAD-HOUR] {token} SHORT blocked — hour {utc_hour} UTC")
            return 0.0

    # ── pullback-entry- SHORT NORMAL regime block ─────────────────────────
    # 14d NORMAL: 8T 12.5%WR -$1.13 (worst). EXTREME: 53.8%WR -$0.15.
    if ('pullback-entry' in _pb_bare or 'pullback_entry' in _pb_bare) and direction.upper() == 'SHORT':
        try:
            from hermes_constants import PULLBACK_ENTRY_SHORT_NORMAL_BLOCK
            if PULLBACK_ENTRY_SHORT_NORMAL_BLOCK and _vol_regime == 'NORMAL':
                log(f"  🚫 [PULLBACK-NORMAL] {token} SHORT blocked — NORMAL vol regime, no SHORT edge (12.5% WR)")
                return 0.0
        except ImportError:
            pass

    score = float(conf)

    # Survival bonus: only if survived previous cycles AND signal is still alive (age < 10min)
    if compact_rounds > 0 and age_m < 10.0:
        survival_bonus = 1.0 + (compact_rounds * 0.15)
    else:
        survival_bonus = 1.0

    # Staleness penalty: -20% per minute, no floor
    # At age=5min → mult=0.0 (signal is dead)
    # At age=1min → mult=0.8 (20% penalty still alive)
    staleness_mult = max(0.0, 1.0 - (age_m * 0.1))  # CEO: 10min decay (was 5min) — give signals time to execute

    # ── Trend Alignment Multiplier (consolidated 2026-10-01) ──────────────────
    # Replaces: reg_mult, continuum_mult, dir_bias_mult, trend_filter_mult, alt_btc_div_mult
    # Single authority: continuum engine (most granular), fallback to token 1m regime
    # CEO approved: collapse 5 trend multipliers into 1 to reduce 85x score spread
    trend_alignment_mult = 1.0
    try:
        # Primary: continuum engine (BTC structural trend) — use cached context if available
        _ctx = _btc_ctx_cached
        if not _ctx:
            from continuum_context import get_btc_trend_context
            _ctx = get_btc_trend_context()

        if _ctx and _ctx.get('available'):
            _score = _ctx.get('score', 50)
            _bias = _ctx.get('trend_bias', 0)

            # Strong bullish: score > 70, bias > 0.3
            # OR: bullish structure (LEAN_BULL + UP trend + EMA300 AT/ABOVE) regardless of score
            _bullish_structure = (_ctx.get('linreg_direction') in ('LEAN_BULL', 'BULL') and
                                  _ctx.get('trend_quality') in ('UP', 'STRONG_UP') and
                                  _ctx.get('ema300_position') in ('AT', 'ABOVE'))
            # Strong bearish: score < 30, bias < -0.3
            # OR: bearish structure (LEAN_BEAR + DOWN trend + EMA300 BELOW) regardless of score
            # ponytail: both structure flags computed before the if/elif — an assignment between
            # if-block and elif is a SyntaxError (broke signal_compactor + position_manager 20:05 UTC)
            _bearish_structure = (_ctx.get('linreg_direction') in ('LEAN_BEAR', 'BEAR') and
                                  _ctx.get('trend_quality') in ('DOWN', 'STRONG_DOWN') and
                                  _ctx.get('ema300_position') == 'BELOW')
            if (_score > 70 and _bias > 0.3) or _bullish_structure:
                # FIX 2026-10-02: Check coin's own momentum before penalizing SHORT
                # Compute live from price_history (momentum_cache percentiles are dead)
                from hermes_constants import TREND_ALIGN_VELOCITY_THRESHOLD
                _coin_momentum_ok = False
                try:
                    import sqlite3 as _mom_sqlite
                    from paths import HERMES_DATA as _MOM_DATA
                    _mom_conn = _mom_sqlite.connect(f'{_MOM_DATA}/candles.db', timeout=3)
                    try:
                        # Get recent 15m candles for velocity calculation
                        _candles = _mom_conn.execute(
                            "SELECT close FROM candles_15m WHERE token=? AND is_closed=1 ORDER BY ts DESC LIMIT 20",
                            (token.upper(),)
                        ).fetchall()
                    finally:
                        _mom_conn.close()
                    
                    if len(_candles) >= 10:
                        _closes = [r[0] for r in reversed(_candles)]
                        # Velocity: % change over last 5 candles
                        _vel = (_closes[-1] - _closes[-6]) / _closes[-6] * 100 if _closes[-6] > 0 else 0
                        # Trend: price above/below SMA
                        _sma = sum(_closes[-20:]) / len(_closes[-20:])
                        _above_sma = _closes[-1] > _sma
                        # Coin has strong SHORT momentum: falling price + below SMA
                        if direction == 'SHORT' and _vel < -TREND_ALIGN_VELOCITY_THRESHOLD and not _above_sma:
                            _coin_momentum_ok = True
                            trend_alignment_mult = 1.0  # neutral — don't penalize
                            log(f"  📊 [TREND-ALIGN] {token} {direction}: BTC bullish BUT coin falling (vel={_vel:+.2f}%, below SMA) → 1.0x")
                except Exception as _mom_e:
                    log(f"  ⚠️ [TREND-ALIGN] {token} {direction}: momentum check failed: {_mom_e}", 'WARN')
                
                if not _coin_momentum_ok:
                    trend_alignment_mult = 1.4 if direction == 'LONG' else 0.6
                    log(f"  📊 [TREND-ALIGN] {token} {direction}: BTC bullish (score={_score:.0f}, bias={_bias:.2f}) → {trend_alignment_mult:.2f}x")
            elif (_score < 30 and _bias < -0.3) or _bearish_structure:
                # FIX 2026-10-02: Check coin's own momentum before penalizing LONG
                # Compute live from price_history (momentum_cache percentiles are dead)
                from hermes_constants import TREND_ALIGN_VELOCITY_THRESHOLD
                _coin_momentum_ok = False
                try:
                    import sqlite3 as _mom_sqlite
                    from paths import HERMES_DATA as _MOM_DATA
                    _mom_conn = _mom_sqlite.connect(f'{_MOM_DATA}/candles.db', timeout=3)
                    try:
                        # Get recent 15m candles for velocity calculation
                        _candles = _mom_conn.execute(
                            "SELECT close FROM candles_15m WHERE token=? AND is_closed=1 ORDER BY ts DESC LIMIT 20",
                            (token.upper(),)
                        ).fetchall()
                    finally:
                        _mom_conn.close()
                    
                    if len(_candles) >= 10:
                        _closes = [r[0] for r in reversed(_candles)]
                        # Velocity: % change over last 5 candles
                        _vel = (_closes[-1] - _closes[-6]) / _closes[-6] * 100 if _closes[-6] > 0 else 0
                        # Trend: price above/below SMA
                        _sma = sum(_closes[-20:]) / len(_closes[-20:])
                        _above_sma = _closes[-1] > _sma
                        # Coin has strong LONG momentum: rising price + above SMA
                        if direction == 'LONG' and _vel > TREND_ALIGN_VELOCITY_THRESHOLD and _above_sma:
                            _coin_momentum_ok = True
                            trend_alignment_mult = 1.0  # neutral — don't penalize
                            log(f"  📊 [TREND-ALIGN] {token} {direction}: BTC bearish BUT coin rising (vel={_vel:+.2f}%, above SMA) → 1.0x")
                except Exception as _mom_e:
                    log(f"  ⚠️ [TREND-ALIGN] {token} {direction}: momentum check failed: {_mom_e}", 'WARN')
                
                if not _coin_momentum_ok:
                    trend_alignment_mult = 1.4 if direction == 'SHORT' else 0.6
                    log(f"  📊 [TREND-ALIGN] {token} {direction}: BTC bearish (score={_score:.0f}, bias={_bias:.2f}) → {trend_alignment_mult:.2f}x")
            # Neutral/mixed: BTC is ranging — do NOT boost/penalize based on token regime
            # FIX 2026-10-04: Token regime is too noisy to trust when BTC is ranging.
            # LONG signals were getting 1.2x boost in ranging market, causing wrong-side trades.
            # Stay neutral (1.0x) — let signal quality (confluence, RSI, etc.) decide.
            else:
                trend_alignment_mult = 1.0
                log(f"  📊 [TREND-ALIGN] {token} {direction}: BTC neutral (score={_score:.0f}, bias={_bias:.2f}) → 1.0x neutral")
        else:
            # Continuum unavailable — stay neutral (don't guess from token regime)
            log(f"  ⚠️ [TREND-ALIGN] {token}: continuum unavailable → 1.0x neutral", 'WARN')
            trend_alignment_mult = 1.0
    except Exception as e:
        trend_alignment_mult = 1.0
        log(f"  ⚠️ [TREND-ALIGN] {token} {direction}: exception → {e} → 1.0x", 'WARN')

    # Source weight multiplier
    source_mult = _get_source_weight(signal_type, source)

    # Source count bonus: +10% when 2+ distinct sources (CEO: combos are $1.62 more profitable)
    source_count = len([s for s in (source or '').split(',') if s])
    source_mult += (0.10 if source_count >= 2 else 0)

    # Speed percentile bonus: +15% if speed_percentile >= 80
    speed_mult = 1.0 + (SPEED_HOTSET_BONUS if speed_data.get('speed_percentile', 0) >= SPEED_HOTSET_THRESHOLD else 0)

    # Weather vane: directional outcome penalty with hysteresis
    # Hysteresis: once suppressed, stay suppressed until WR recovers (prevents thrashing)
    dir_outcome_mult = 1.0
    from hermes_constants import (
        DIRECTIONAL_OUTCOME_ENABLED, DIRECTIONAL_OUTCOME_MIN_TRADES,
        DIRECTIONAL_OUTCOME_LOSS_THRESHOLD, DIRECTIONAL_OUTCOME_WR_THRESHOLD,
        DIRECTIONAL_OUTCOME_PENALTY, DIRECTIONAL_OUTCOME_RECOVERY_WR,
        DIRECTIONAL_OUTCOME_VELOCITY_ENABLED, DIRECTIONAL_OUTCOME_VELOCITY_TIERS,
    )
    if DIRECTIONAL_OUTCOME_ENABLED:
        losses, total, wr = get_directional_outcome(direction)
        if total >= DIRECTIONAL_OUTCOME_MIN_TRADES:
            # Off-course alarm: warn at 2 losses (one before trigger)
            if losses >= DIRECTIONAL_OUTCOME_LOSS_THRESHOLD - 1 and losses < DIRECTIONAL_OUTCOME_LOSS_THRESHOLD:
                log(f"  ⚠️ [WEATHER-VANE] {token} {direction}: {losses}/{total} losses ({wr}% WR) — approaching trigger")
            # Derivative: tiered penalty based on loss velocity
            loss_velocity = losses / total if total > 0 else 0
            velocity_mult = DIRECTIONAL_OUTCOME_PENALTY  # default to static penalty (fallback when velocity tiers disabled)
            if DIRECTIONAL_OUTCOME_VELOCITY_ENABLED:
                for threshold, mult in sorted(DIRECTIONAL_OUTCOME_VELOCITY_TIERS.items(), reverse=True):
                    if loss_velocity >= threshold:
                        velocity_mult = mult
                        break
            # Trigger: activate suppression
            if losses >= DIRECTIONAL_OUTCOME_LOSS_THRESHOLD or wr < DIRECTIONAL_OUTCOME_WR_THRESHOLD:
                dir_outcome_mult = velocity_mult
            # Hysteresis: stay suppressed until BOTH losses dropped AND WR recovered
            elif losses < DIRECTIONAL_OUTCOME_LOSS_THRESHOLD and wr < DIRECTIONAL_OUTCOME_RECOVERY_WR:
                dir_outcome_mult = velocity_mult  # stay suppressed (use velocity)
    # Integral: long-window catch for slow bleeds (240min window)
    from hermes_constants import (
        DIRECTIONAL_OUTCOME_INTEGRAL_ENABLED, DIRECTIONAL_OUTCOME_INTEGRAL_THRESHOLD,
        DIRECTIONAL_OUTCOME_INTEGRAL_PENALTY,
    )
    if DIRECTIONAL_OUTCOME_INTEGRAL_ENABLED:
        long_losses, long_total, long_wr = get_directional_outcome_long(direction)
        if long_losses >= DIRECTIONAL_OUTCOME_INTEGRAL_THRESHOLD:
            dir_outcome_mult = min(dir_outcome_mult, DIRECTIONAL_OUTCOME_INTEGRAL_PENALTY)

    # Direction Lock: after severe loss (3+/5), suppress for N minutes
    # Overrides all other weather vane logic — no unsuppression during lock
    if _is_direction_locked(direction):
        dir_outcome_mult = 0.0

    # ── Tide Detector: clustering-enhanced weather vane ──────────────────────
    # When signal clustering detects a phase transition, adjust the weather vane
    # to reduce penalties for the incoming phase's favored direction
    if _TIDE_DETECTOR_ENABLED and dir_outcome_mult > 0.0:  # Don't override direction lock
        try:
            tide_wv = _get_tide_wv_adj(direction, dir_outcome_mult)
            if tide_wv['tide_boost'] != 1.0:
                old_mult = dir_outcome_mult
                dir_outcome_mult = tide_wv['adjusted_mult']
                if old_mult != dir_outcome_mult:
                    log(f"  🌊 [TIDE-WV] {token} {direction}: weather vane adjusted {old_mult:.2f} → {dir_outcome_mult:.2f} ({tide_wv['reason']})")
        except Exception:
            pass

    # Tide detection: BTC 3h momentum + SHORT WR confirmation
    tide_mult = get_tide_penalty(token, direction)

    # continuum_mult REMOVED 2026-10-01 — consolidated into trend_alignment_mult
    # trend_filter_mult REMOVED 2026-10-01 — consolidated into trend_alignment_mult

    # Surfing.md quadrant filter: z-score + acceleration alignment
    zscore_accel_mult = get_zscore_accel_penalty(token, direction)

    # Favorites score boost — direction-specific
    is_long_fav = token in FAVORITES_LONG
    is_short_fav = token in FAVORITES_SHORT
    if (direction == 'LONG' and is_long_fav) or (direction == 'SHORT' and is_short_fav):
        favorites_mult = FAVORITES_MULT
    elif token in FAVORITES:  # Legacy combined check
        favorites_mult = FAVORITES_MULT
    else:
        favorites_mult = 1.0

    # ── Combo-First Reputation System (replaces leaderboard_mult + combo_mult + HALL-SHAME) ──
    # MEDIUM fix: guarded import — a half-written reputation.py must not kill the compactor
    try:
        from reputation import get_combined_multiplier as _rep_get_mult, should_block as _rep_should_block, REP_SHADOW_MODE as _REP_SHADOW
        _rep_result = _rep_get_mult(token, source, direction)
        _rep_hos = _rep_should_block(token, source, direction)
    except Exception as _rep_e:
        log(f"  ⚠️ [REP] import/call failed ({_rep_e}) — fail-open to 1.0x")
        _rep_result = {'mult': 1.0, 'combo': None, 'coin': None, 'signal': None,
                       'hos': {'mult': 1.0, 'reason': 'rep_error'}, 'hos_applied': False, 'shadow': False}
        _rep_hos = {'mult': 1.0, 'reason': 'rep_error'}
        _REP_SHADOW = False
    if _REP_SHADOW:
        # Shadow: log what WOULD happen, use old logic for actual scoring
        leaderboard_mult = _get_leaderboard_mult(token, direction)
        combo_mult = _get_combo_mult(token, source, direction)
        if combo_mult == 1.0 and signal_type:
            combo_mult = _get_combo_mult(token, signal_type, direction)
        # Old HALL-SHAME block (still active in shadow)
        lb = _load_leaderboard()
        lb_data = lb.get(token.upper())
        if lb_data and lb_data['trades'] >= 15:
            dir_stats = lb_data.get('direction_stats', {})
            if direction and direction.upper() in dir_stats:
                dir_wr = dir_stats[direction.upper()].get('winrate', 50)
                if dir_wr < 55:
                    log(f"  🚫 [HALL-SHAME] {token} {direction} BLOCKED — 30d {direction} WR={dir_wr:.1f}% < 55%")
                    return 0.0
            elif lb_data.get('wr', 50) < 55:
                log(f"  🚫 [HALL-SHAME] {token} BLOCKED — 30d WR={lb_data['wr']:.1f}% < 55%")
                return 0.0
        # Log shadow comparison
        _old_mult = leaderboard_mult * combo_mult
        log(f"  📊 [REP-SHADOW] {token}+{source}+{direction}: old={_old_mult:.3f}x new={_rep_result['mult']:.3f}x HOS={_rep_hos['mult']}x({_rep_hos['reason']})")
    else:
        # LIVE: use reputation system
        leaderboard_mult = _rep_result['mult']  # reputation handles all three levels
        combo_mult = 1.0                         # folded into leaderboard_mult
        # HOS multiplier is inside _rep_result already (replaces coin multiplier when triggered)
        # Log notable reputation decisions
        if _rep_result['mult'] < 0.5:
            log(f"  🚫 [REP] {token}+{source}+{direction}: low reputation {_rep_result['mult']:.3f}x ({_rep_hos['reason']})")
            # Reason-lie fix (claim-then-starve investigation 20261029): decay killers
            # leave no gate name — stamp it so the sweep's COALESCE keeps the truth
            # (later gates overwrite; last writer wins).
            _tombstone_pending(token, direction, 'rep-low-reputation')
        elif _rep_result['mult'] >= 1.5:
            log(f"  🏆 [REP] {token}+{source}+{direction}: high reputation {_rep_result['mult']:.3f}x")

    # Penalty list — direction-specific losers get stronger penalty
    is_long_loser = token in LOSERS_LONG
    is_short_loser = token in LOSERS_SHORT
    if (direction == 'LONG' and is_long_loser) or (direction == 'SHORT' and is_short_loser):
        penalty_mult = LOSERS_MULT
    elif token in LOSERS:  # Legacy combined check
        penalty_mult = LOSERS_MULT
    elif PENALTY_TOKENS and token in PENALTY_TOKENS:
        penalty_mult = PENALTY_MULT
    else:
        penalty_mult = 1.0

    # Amplitude class multiplier — HIGH_AMP tokens get confidence penalty (volatile, signals less reliable)
    # Use rolling amplitude cache (30d 1h candles) instead of static classification
    _amp_data = _get_amp_cache(token) if _get_amp_cache else None
    amp_class = _amp_data['amp_class'] if _amp_data else 'MED_AMP'
    amplitude_mult = AMPLITUDE_COMPACTOR_MULT.get(amp_class, 1.0)

    # ── Volatility Gate V2: combined phase+lifecycle+inverse multiplier ──
    # When V2 is enabled, it replaces the separate phase/inverse/lifecycle multipliers
    # with a single combined multiplier that considers volatility regime + market phase
    phase_mult = 1.0
    inverse_mult = 1.0
    lifecycle_mult = 1.0
    
    if _VOL_GATE_V2_ENABLED:
        try:
            # Get volatility regime for this token (with ATR caching)
            _token_key = token.upper()
            _now_ts = time.time()
            _atr_pct = None
            if _token_key in _atr_cache:
                _cached_atr, _cached_atr_ts = _atr_cache[_token_key]
                if (_now_ts - _cached_atr_ts) < _ATR_CACHE_TTL:
                    _atr_pct = _cached_atr
            if _atr_pct is None:
                _atr_pct = _get_atr_pct(token)
                _atr_cache[_token_key] = (_atr_pct, _now_ts)
            _regime = _classify_volatility(_atr_pct) if _atr_pct is not None else 'NORMAL'
            _phase = _get_v2_phase()
            
            # Compute combined multiplier (replaces phase + inverse + lifecycle)
            combined_mult = _get_combined_mult(signal_type, _regime, _phase, source=source or '')
            
            # Decompose for logging (combined = phase * inverse * lifecycle)
            # We keep the individual multipliers as 1.0 since V2 handles them
            phase_mult = 1.0  # Handled by V2
            inverse_mult = 1.0  # Handled by V2
            lifecycle_mult = combined_mult  # V2's combined output
        except Exception:
            # Fallback to separate multipliers
            family = None
            if _PHASE_GATE_ENABLED:
                try:
                    family = _signal_family(signal_type)
                    phase_mult = get_phase_mult(family)
                except Exception:
                    phase_mult = 1.0
                if family:
                    try:
                        _phase_info = detect_phase()
                        _dom_fams = _phase_info.get('dominant_families', [])
                        inverse_mult = inverse_penalty(family, _dom_fams) if _dom_fams else 1.0
                    except Exception:
                        inverse_mult = 1.0
            if _LIFECYCLE_ENABLED:
                try:
                    lifecycle_mult = _get_lifecycle_mult(signal_type)
                except Exception:
                    lifecycle_mult = 1.0
    else:
        # Original separate multipliers (fallback)
        family = None
        if _PHASE_GATE_ENABLED:
            try:
                family = _signal_family(signal_type)
                phase_mult = get_phase_mult(family)
            except Exception:
                phase_mult = 1.0
            if family:
                try:
                    _phase_info = detect_phase()
                    _dom_fams = _phase_info.get('dominant_families', [])
                    inverse_mult = inverse_penalty(family, _dom_fams) if _dom_fams else 1.0
                except Exception:
                    inverse_mult = 1.0
        if _LIFECYCLE_ENABLED:
            try:
                lifecycle_mult = _get_lifecycle_mult(signal_type)
            except Exception:
                lifecycle_mult = 1.0

    # ── Confluence Scorer: multi-family agreement bonus ───────────────────
    confluence_mult = 1.0
    if _CONFLUENCE_ENABLED:
        token_key = token.upper()
        now_ts = time.time()
        # Check token-level cache first (avoids per-signal DB queries)
        cached_ts = _confluence_cache_ts.get(token_key, 0)
        if token_key in _confluence_token_cache and (now_ts - cached_ts) < _CONFLUENCE_CACHE_TTL:
            confluence_mult = _confluence_token_cache[token_key]
        else:
            conn = None
            try:
                conn = sqlite3.connect(RUNTIME_DB, timeout=5)
                cutoff = (datetime.now(timezone.utc) - timedelta(hours=24)).strftime('%Y-%m-%d %H:%M:%S')
                rows = conn.execute(
                    "SELECT signal_type FROM signals WHERE token=? AND created_at>=?",
                    (token_key, cutoff)
                ).fetchall()
                if rows and _signal_family is not None:
                    families = list(set(_signal_family(r[0]) for r in rows))
                    confluence_mult = get_confluence_mult(families)
            except Exception:
                confluence_mult = 1.0
            finally:
                if conn:
                    conn.close()
            _confluence_token_cache[token_key] = confluence_mult
            _confluence_cache_ts[token_key] = now_ts

    # ── Risk-Reward Engine: structural R:R confidence adjustment ────────────
    rr_mult = 1.0
    rr_reason = ''
    try:
        from hermes_constants import RR_ENGINE_CONF_ENABLED, RR_ENGINE_CONF_SHADOW
        if RR_ENGINE_CONF_ENABLED:
            from risk_reward_engine import rr_confidence_multiplier
            # Get latest price for this token
            _rr_price = None
            _rr_conn = None
            try:
                import sqlite3 as _sq3
                _rr_conn = _sq3.connect(os.path.join(
                    os.environ.get('HERMES_DATA_DIR',
                        os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'data')),
                    'candles.db'), timeout=5)
                _rr_cur = _rr_conn.cursor()
                _rr_cur.execute("""
                    SELECT close FROM candles_5m
                    WHERE token = ? AND is_closed = 1
                    ORDER BY ts DESC LIMIT 1
                """, (token.upper(),))
                _rr_row = _rr_cur.fetchone()
                if _rr_row:
                    _rr_price = _rr_row[0]
            except Exception:
                pass
            finally:
                if _rr_conn:
                    try:
                        _rr_conn.close()
                    except Exception:
                        pass

            if _rr_price and _rr_price > 0:
                rr_mult, rr_reason = rr_confidence_multiplier(
                    token, direction, _rr_price, signal_type=signal_type)
                if rr_mult != 1.0:
                    log(f"  🎯 [RR-ENGINE] {token} {direction}: {rr_reason} → mult={rr_mult:.2f}")
                    if rr_mult == 0.0 and not RR_ENGINE_CONF_SHADOW:
                        # Reason-lie fix (claim-then-starve investigation 20261029):
                        # multiplier kills never wrote a gate name, so the 10-min sweep
                        # stamped 'compaction_stale_10min' over the true cause. Last
                        # tombstone wins (same helper as approval sites).
                        _tombstone_pending(token, direction, 'rr-engine-hard-block')
                # Store RAW rr_mult for dynamic RSI ceiling (before shadow override)
                _rr_mult_tracker[(token.upper(), direction.upper())] = rr_mult
                if RR_ENGINE_CONF_SHADOW:
                    rr_mult = 1.0  # shadow mode: log but don't adjust score
    except ImportError:
        pass
    except Exception as e:
        log(f"  [WARN] RR engine failed (fail-open): {e}", 'WARN')

    # dir_bias_mult REMOVED 2026-10-01 — consolidated into trend_alignment_mult
    # alt_btc_div_mult REMOVED 2026-10-01 — consolidated into trend_alignment_mult

    # ── Volatility Regime Adaptive: boost momentum in expansion, mean-rev in compression ──
    # Different vol regimes favor different signal families.
    vol_regime_mult = 1.0
    from hermes_constants import (
        VOL_GATE_ATR_RATIO_EXPANSION, VOL_GATE_ATR_RATIO_COMPRESSION,
        VOL_GATE_EXPANSION_SHORT_FALLING_BOOST, VOL_GATE_EXPANSION_LONG_RISING_BOOST,
        VOL_GATE_COMPRESSION_MOMENTUM_PENALTY, VOL_GATE_COMPRESSION_MEANREV_BOOST,
    )
    _vr_conn = None
    try:
        _vr_atr_ratio = None
        _vr_conn = sqlite3.connect(f'{HERMES_DATA}/candles.db', timeout=5)
        _vr_cur = _vr_conn.cursor()
        _vr_cur.execute("""
            SELECT open, high, low, close FROM candles_1h
            WHERE token='BTC' AND is_closed=1 ORDER BY ts DESC LIMIT 520
        """)
        _vr_rows = _vr_cur.fetchall()
        if len(_vr_rows) >= 500:
            _vr_candles = list(reversed(_vr_rows))
            _vr_trs = []
            for _i in range(1, len(_vr_candles)):
                _h, _l, _pc = _vr_candles[_i][1], _vr_candles[_i][2], _vr_candles[_i-1][3]
                _vr_trs.append(max(_h - _l, abs(_h - _pc), abs(_l - _pc)))
            if len(_vr_trs) >= 514:
                _cur_atr = sum(_vr_trs[-14:]) / 14
                _avg_atr = sum(_vr_trs[-514:-14]) / 500
                if _avg_atr > 0:
                    _vr_atr_ratio = _cur_atr / _avg_atr

        if _vr_atr_ratio is not None:
            _is_momentum = signal_type and ('mover' in signal_type or 'pump' in signal_type or 'accel' in signal_type or 'continuation' in signal_type)
            _is_mean_rev = signal_type and ('bb_bounce' in signal_type or 'range-reversion' in signal_type or 'squeeze' in signal_type or 'oversold' in signal_type or 'ema_reclaim' in signal_type or 'doji_bottom' in signal_type)

            if _vr_atr_ratio > VOL_GATE_ATR_RATIO_EXPANSION:
                if _is_momentum:
                    vol_regime_mult = 1.2  # boost momentum in expansion
                elif _is_mean_rev:
                    vol_regime_mult = 0.8  # mild penalty for mean-rev in expansion
            elif _vr_atr_ratio < VOL_GATE_ATR_RATIO_COMPRESSION:
                if _is_momentum:
                    vol_regime_mult = VOL_GATE_COMPRESSION_MOMENTUM_PENALTY
                elif _is_mean_rev:
                    vol_regime_mult = VOL_GATE_COMPRESSION_MEANREV_BOOST

            if vol_regime_mult != 1.0:
                log(f"  📊 [VOL-REGIME] {token} {signal_type}: ATR ratio={_vr_atr_ratio:.2f} → {vol_regime_mult:.2f}x")
    except Exception:
        pass
    finally:
        if _vr_conn:
            try: _vr_conn.close()
            except Exception: pass

    # ── Regime Confidence Multiplier ──────────────────────────────────────────
    # CEO Sep 24 — boost confidence in EXTREME, reduce in NORMAL. Data: EXTREME
    # 179T 49.7%WR -$0.39 (best), NORMAL 90T 46.7%WR -$1.38 (worst) over 14d.
    regime_conf_mult = 1.0
    try:
        from hermes_constants import (
            REGIME_CONF_MULTIPLIER_ENABLED, REGIME_CONF_EXTREME_MULT,
            REGIME_CONF_NORMAL_MULT, REGIME_CONF_HIGH_MULT, REGIME_CONF_FLAT_MULT,
        )
        if REGIME_CONF_MULTIPLIER_ENABLED and _vol_regime:
            _rcm_map = {
                'EXTREME': REGIME_CONF_EXTREME_MULT,
                'NORMAL': REGIME_CONF_NORMAL_MULT,
                'HIGH': REGIME_CONF_HIGH_MULT,
                'FLAT': REGIME_CONF_FLAT_MULT,
            }
            regime_conf_mult = _rcm_map.get(_vol_regime, 1.0)
            if regime_conf_mult != 1.0:
                log(f"  🎯 [REGIME-CONF] {token} {signal_type}: {_vol_regime} → {regime_conf_mult:.2f}x")
    except ImportError:
        pass

    # ── SHORT-in-NORMAL regime penalty ──────────────────────────────────────
    # SHORT struggles in NORMAL: 30T/7d 44%WR -$0.79. EXTREME 11T 81.8%WR +$1.74.
    # FIX: use _vol_regime (volatility), not regime (which is LONG_BIAS/SHORT_BIAS/NEUTRAL)
    short_normal_mult = 1.0
    from hermes_constants import SHORT_NORMAL_PENALTY
    if direction.upper() == 'SHORT' and _vol_regime == 'NORMAL':
        short_normal_mult = SHORT_NORMAL_PENALTY
        log(f"  📉 [SHORT-NORMAL] {token}: SHORT penalty {SHORT_NORMAL_PENALTY:.2f}x in NORMAL regime")

    # ── SHORT regime gate (CEO 2026-10-04) ──────────────────────────────────
    # SHORT only fires in EXTREME habitat; NORMAL/HIGH require quality gates.
    # 30d data: EXTREME least bad, NORMAL/HIGH SHORTs lose money.
    # Quality gate: confidence >= 75 OR proven SHORT family.
    # FIX: use _vol_regime (volatility), not regime (which is LONG_BIAS/SHORT_BIAS/NEUTRAL)
    if direction.upper() == 'SHORT' and _vol_regime in ('NORMAL', 'HIGH'):
        _short_quality_ok = False
        # Quality gate: high confidence
        if conf >= 75:
            _short_quality_ok = True
        # Proven SHORT families that work in NORMAL/HIGH
        # FIX 2026-10-04: removed pump-chain- (33T -$0.33), accel-300- (8T -$0.34), continuum-osc- (0T unproven)
        # Only mover- remains (3T +$0.26) — weak evidence but only positive family
        _proven_short = ('mover-',)
        if any(p in (source or '') for p in _proven_short):
            _short_quality_ok = True
        # ── A1: SHORT-REGIME-GATE shadow exemption (CEO consult 2026-11-03) ──────
        # brief-long-bias-short-market-2026-11-03.md, standing delegation
        # (CEO label = go). polarity: ENFORCE=False => log-only shadow; True =>
        # restore mult for SHORT_BIAS+conf>=60 (bar-gated). Shipped state is
        # SHADOW=True / ENFORCE=False, so the kill below stays byte-identical
        # (zero behavior change, BUG-068 class). 4h read path = get_regime_4h
        # (PG momentum_cache — the same read the confluence gates use at
        # run_compaction ~:2906; no new data path invented). Evaluated ONLY when
        # the kill is about to apply AND conf >= MIN_CONF → bounded: at most one
        # short PG query, only for NORMAL/HIGH SHORTs with conf 60-74.
        # Pre-registered bar (RECORDED, not enforced here): 14d shadow-joined
        # n>=15, net >= +$0.50, >=2/3 positive days — registry
        # short-regime-exempt-shadow (deadline 2026-11-17).
        _srge_exempt = False
        if not _short_quality_ok:
            try:
                from hermes_constants import (SHORT_REGIME_EXEMPT_SHADOW,
                                              SHORT_REGIME_EXEMPT_ENFORCE,
                                              SHORT_REGIME_EXEMPT_MIN_CONF)
            except Exception:
                # bug_hunter hardening: default = kill proceeds, shadow off
                # (ENFORCE must default False — a True here would skip the kill).
                SHORT_REGIME_EXEMPT_SHADOW = False
                SHORT_REGIME_EXEMPT_ENFORCE = False
                SHORT_REGIME_EXEMPT_MIN_CONF = 60
            if ((SHORT_REGIME_EXEMPT_SHADOW or SHORT_REGIME_EXEMPT_ENFORCE)
                    and conf >= SHORT_REGIME_EXEMPT_MIN_CONF):
                _srge_r4h, _ = get_regime_4h(token)
                if _srge_r4h == 'SHORT_BIAS':
                    if SHORT_REGIME_EXEMPT_ENFORCE:
                        _srge_exempt = True  # kill skipped — mult keeps pre-kill value
                        log(f"  ✅ [SHORT-REGIME-EXEMPT] {token} {direction} {signal_type}: conf={conf:.0f} {_vol_regime} vol regime + 4h SHORT_BIAS — kill exempt, mult {short_normal_mult:.2f} kept")
                    else:
                        log(f"  👁️ [SHORT-REGIME-EXEMPT-SHADOW] {token} {direction} {signal_type}: WOULD-PASS — conf={conf:.0f} vol_regime={_vol_regime} regime_4h=SHORT_BIAS (min_conf={SHORT_REGIME_EXEMPT_MIN_CONF}) → mult {short_normal_mult:.2f} WOULD be restored on enforce; kill stays (ENFORCE=False)")
        if not _short_quality_ok and not _srge_exempt:
            log(f"  🚫 [SHORT-REGIME-GATE] {token} SHORT blocked — {_vol_regime} vol regime, no quality gate (conf={conf:.0f}, need>=75 or proven family)")
            short_normal_mult = 0.0  # Kill score
            # A4 tombstone (CEO consult 2026-11-03): stop ~190 score-kills/day
            # hiding in the 'compaction_stale_10min' bucket. Behavior-neutral
            # (consumer proof in the A4 report): the row is score-killed to 0.0
            # and never ranks; decision_reason readers are the 10-min sweep
            # (text-append only), the storm sibling counter (allow-direction,
            # STORM_CONFLUENCE_WAIVER_ENFORCE=False), jup_yolo (same
            # APPROVAL_DEAD class either way), shadow/expiry analytics, and
            # hl_copy._pure_staleness_death whose predicate is provably
            # unsatisfiable (exact 'compaction_stale_10min' string is only ever
            # written by the >=10min sweep; the reader requires age<10min;
            # signals.created_at is never updated). dry threaded from
            # run_compaction (this site is in _score_signal, no local dry).
            _tombstone_pending(token, direction, 'short-regime-gate', dry)

    # ── Continuum Oscillator Multiplier (SHADOW MODE) ──────────────────────
    oscillator_mult = 1.0
    try:
        from hermes_constants import OSCILLATOR_MULTS, OSCILLATOR_MULT_ENABLED, OSCILLATOR_SHADOW_LOG
        btc_score = speed_data.get('btc_score') if speed_data else None
        wave_phase = speed_data.get('wave_phase') if speed_data else None
        # If btc_score not in speed_data, use pre-computed continuum context
        if btc_score is None and _btc_ctx_cached:
            btc_score = _btc_ctx_cached.get('score')
            if wave_phase is None:
                wave_phase = _btc_ctx_cached.get('wave_phase')
        if btc_score is not None and wave_phase:
            # Determine score zone
            if btc_score < 30:
                zone = 'LOW'
            elif btc_score <= 70:
                zone = 'MID'
            else:
                zone = 'HIGH'
            # Look up multiplier
            key = (zone, wave_phase)
            if key in OSCILLATOR_MULTS:
                if OSCILLATOR_MULT_ENABLED:
                    # LIVE MODE — apply multiplier to score
                    oscillator_mult = OSCILLATOR_MULTS[key]
                    log(f"  🎯 [OSCILLATOR] {token}: {zone}+{wave_phase} → {oscillator_mult:.2f}x")
                else:
                    # SHADOW MODE — log what WOULD have happened, oscillator_mult stays 1.0
                    would_be_mult = OSCILLATOR_MULTS[key]
                    shadow_entry = {
                        'timestamp': datetime.now().isoformat(),
                        'token': token,
                        'direction': direction,
                        'signal': signal_type,
                        'confidence_before': score,
                        'btc_score': btc_score,
                        'wave_phase': wave_phase,
                        'score_zone': zone,
                        'would_be_multiplier': would_be_mult,
                        'confidence_after': score * would_be_mult,
                        'actual_outcome': None
                    }
                    try:
                        shadow_log = OSCILLATOR_SHADOW_LOG
                        os.makedirs(os.path.dirname(shadow_log), exist_ok=True)
                        with open(shadow_log, 'a') as f:
                            f.write(json.dumps(shadow_entry) + '\n')
                    except Exception:
                        pass
    except ImportError:
        pass

    # ── Thesis Validation System (TVS) ────────────────────────────────────────
    # Boost/penalize based on historical thesis validation for this token+direction+signal
    thesis_validation_mult = 1.0
    try:
        from hermes_constants import (
            TVS_ENABLED, TVS_BOOST_VALIDATED, TVS_BOOST_STRONG, TVS_PENALTY_INVALIDATED,
            TVS_LOOKBACK_TRADES, TVS_MFE_THRESHOLD_STRONG,
        )
        if TVS_ENABLED:
            _tvs_conn = None
            try:
                from signal_schema import _runtime, _get_conn
                _tvs_conn = _get_conn(_runtime())
                _tvs_c = _tvs_conn.cursor()
                _tvs_c.execute("""
                    SELECT thesis_validated, thesis_mfe FROM signal_outcomes
                    WHERE token = ? AND direction = ? AND signal_type = ?
                      AND thesis_validated IS NOT NULL
                    ORDER BY created_at DESC LIMIT ?
                """, (token.upper(), direction.upper(), signal_type, TVS_LOOKBACK_TRADES))
                _tvs_rows = _tvs_c.fetchall()
                if _tvs_rows:
                    _tvs_validated = sum(1 for r in _tvs_rows if r[0] == 1)
                    _tvs_count = len(_tvs_rows)
                    _tvs_pct = _tvs_validated / _tvs_count if _tvs_count > 0 else 0
                    _tvs_avg_mfe = sum(r[1] for r in _tvs_rows if r[1] is not None) / max(1, sum(1 for r in _tvs_rows if r[1] is not None))
                    
                    if _tvs_pct > 0.8 and _tvs_avg_mfe > TVS_MFE_THRESHOLD_STRONG:
                        thesis_validation_mult = TVS_BOOST_STRONG
                        log(f"  🎯 [TVS] {token} {direction}: strong thesis ({_tvs_pct:.0%} validated, avg MFE={_tvs_avg_mfe:.2f}%) → {TVS_BOOST_STRONG}x boost")
                    elif _tvs_pct > 0.5:
                        thesis_validation_mult = TVS_BOOST_VALIDATED
                        log(f"  🎯 [TVS] {token} {direction}: thesis validated ({_tvs_pct:.0%}) → {TVS_BOOST_VALIDATED}x boost")
                    elif _tvs_pct < 0.5:
                        thesis_validation_mult = TVS_PENALTY_INVALIDATED
                        log(f"  🚫 [TVS] {token} {direction}: thesis invalidated ({_tvs_pct:.0%}) → {TVS_PENALTY_INVALIDATED}x penalty")
            except Exception as _tvs_e:
                pass  # non-fatal
            finally:
                if _tvs_conn:
                    try: _tvs_conn.close()
                    except: pass
    except ImportError:
        pass

    # 2026-10-01: 5 trend multipliers consolidated into 1 (trend_alignment_mult)
    # Removed: reg_mult, continuum_mult, trend_filter_mult, dir_bias_mult, alt_btc_div_mult
    # FIX 2026-10-04: penalty compounding floor — 26 multiplicative factors can compound
    # to near-zero (0.5 × 0.3 × 0.3 × 0.5 = 0.0225x). Floor prevents this while preserving
    # individual penalty signals.
    # BUG-12 CEO 2026-10-07: rr_mult EXEMPT from score-floor. RR penalties must bite.
    # final = score * rr_mult * max(other, 0.3). Hard blocks (any other mult = 0) still kill.
    # ── Cell Stats multiplier (CEO 2026-10-14: wiring gap fix) ──────────────
    # cell_stats.db computes per-(signal, direction, regime) WR/PnL nightly.
    # 54 admitted cells (n>=15), tradeable = admitted AND wr>=60%.
    # This wiring feeds that data into the entry scoring — previously cell_stats
    # was computed but never consumed by any live decision path.
    _cell_mult = 1.0
    try:
        _cs_conn = sqlite3.connect(os.path.join(
            os.path.dirname(HERMES_DATA), 'brain', 'cell_stats.db'), timeout=3)
        try:
            # FIX brain_auditor 2026-10-14: cell_stats.db has BOTH dash-form (pump-chain+,
            # from trades.signal) and underscore-form (pump_chain, from source) keys with
            # DIFFERENT stats. Normalizing signal_type→underscore hit the WRONG row and
            # would have BOOSTED a losing cell (pump-chain+ LONG EXTREME = 45.9%WR 85T
            # losing, vs pump_chain = 63.6%WR 22T tradeable). Match EXACT live key first
            # (signal_type, then source), fall back to normalized only if no exact hit.
            _cs_dir = (direction or '').upper()
            _cs_reg = _vol_regime or 'UNKNOWN'
            _cs_row = None
            _cs_used = None
            for _cs_key in (signal_type, source):
                if not _cs_key:
                    continue
                _cs_row = _cs_conn.execute(
                    "SELECT wr_raw, total_pnl, n, tradeable, last_close FROM cells "
                    "WHERE signal=? AND direction=? AND regime=? LIMIT 1",
                    (_cs_key, _cs_dir, _cs_reg)).fetchone()
                if _cs_row:
                    _cs_used = _cs_key
                    break
            if _cs_row is None:
                for _cs_key in (signal_type, source):
                    if not _cs_key:
                        continue
                    _cs_norm = _cs_key.replace('-', '_').replace('+', '').replace(' ', '_').lower().rstrip('_')
                    _cs_row = _cs_conn.execute(
                        "SELECT wr_raw, total_pnl, n, tradeable, last_close FROM cells "
                        "WHERE signal=? AND direction=? AND regime=? LIMIT 1",
                        (_cs_norm, _cs_dir, _cs_reg)).fetchone()
                    if _cs_row:
                        _cs_used = _cs_norm
                        break
            if _cs_row:
                _cs_wr, _cs_pnl, _cs_n, _cs_tradeable = _cs_row[:4]
                # brain_auditor #116: surface cell freshness. Decision path unchanged
                # (still wr/n/tradeable) — last_close only makes a stale-cohort boost
                # visible in the log instead of silent.
                _cs_last = (_cs_row[4] or '?')[:10]
                if _cs_tradeable:
                    _cell_mult = 1.2
                    log(f"  📊 [CELL-STATS] {token} {direction}: tradeable cell [{_cs_used}] (wr={_cs_wr*100:.0f}%, n={_cs_n}, last={_cs_last}) → 1.2x")
                elif _cs_n >= 15 and _cs_wr < 0.40:
                    _cell_mult = 0.5
                    log(f"  📊 [CELL-STATS] {token} {direction}: losing cell [{_cs_used}] (wr={_cs_wr*100:.0f}%, n={_cs_n}, last={_cs_last}) → 0.5x")
        finally:
            _cs_conn.close()
    except Exception:
        pass

    _mult_product = (survival_bonus * staleness_mult * trend_alignment_mult * dir_outcome_mult *
                     source_mult * speed_mult * tide_mult * zscore_accel_mult * favorites_mult *
                     leaderboard_mult * combo_mult * penalty_mult * amplitude_mult *
                     time_block_mult * phase_mult * confluence_mult * inverse_mult *
                     lifecycle_mult * vol_regime_mult * short_normal_mult *
                     oscillator_mult * regime_conf_mult * thesis_validation_mult * chop_score_mult *
                     _cell_mult)
    from hermes_constants import PENALTY_MULT_FLOOR as _mult_floor  # CEO 2026-10-13: 0.3→0.5
    # CEO Fix 1: store raw product for decider penalty-gated execution
    try:
        _penalty_product_tracker[(token.upper(), direction.upper())] = _mult_product
    except Exception:
        pass
    # FIX 2026-10-04 (bug_hunter): preserve hard blocks — a 0.0 multiplier is an
    # intentional kill (Volatility Gate V2 regime bans via get_combined_multiplier,
    # staleness_mult=0 at 10min). The floor applies ONLY to soft penalty stacking
    # (product > 0 but < 0.3); flooring a 0.0 resurrects hard-blocked signals.
    if _mult_product <= 0.0:
        final_score = 0.0
    else:
        _mult_adjusted = max(_mult_product, _mult_floor)
        if _mult_product < _mult_floor:
            log(f"  ⚖️ [SCORE-FLOOR] {token} {direction}: multiplier product {_mult_product:.4f} floored to {_mult_floor}")
        final_score = score * _mult_adjusted * rr_mult
    return final_score


# ── Opposing signal penalty ─────────────────────────────────────────────────
def _get_opposing_penalty(db_path: str, token: str, direction: str) -> float:
    """
    Check for opposing signals in the last 5 min for this token.
    ANY opposing signal — regardless of source — applies a penalty.
    This ensures counter_flip and other opposing signals can knock an
    original-direction combo out of the hot-set.

    Penalty: -15% per opposing source, floor 70% (5-min window).
    Returns multiplier (1.0 = no penalty).
    """
    opp_direction = 'SHORT' if direction.upper() == 'LONG' else 'LONG'
    conn = None
    try:
        conn = sqlite3.connect(db_path, timeout=10)
        c = conn.cursor()
        c.execute("""
            SELECT source FROM signals
            WHERE token = ?
              AND direction = ?
              AND decision IN ('PENDING', 'APPROVED')
              AND created_at > datetime('now', '-10 minutes')
              AND confidence >= 60
        """, (token.upper(), opp_direction))
        opp_sources = [row[0] for row in c.fetchall() if row[0]]
        if not opp_sources:
            return 1.0

        # Count total opposing sources (any opposing signal counts)
        opp_source_count = 0
        for opp_src in opp_sources:
            opp_parts = [p.strip() for p in opp_src.split(',') if p.strip()]
            opp_source_count += len(opp_parts)

        if opp_source_count > 0:
            # FIX (2026-05-05): -30% per opposing source, floor 65%.
            # Previous: floor 40% — death spiral with staleness decay kills signals in 2 cycles.
            # With floor=65%: opp_parts=5 → max(0.65, -0.50) = 0.65 → base = 57.2 (conf=88).
            # At staleness=0.6 → score=34. Survives 2+ cycles to build survival rounds.
            # With opp_parts=1-2 (typical for good signals): 70-73% multiplier — meaningful but not fatal.
            penalty = max(0.65, 1.0 - (opp_source_count * 0.30))
            log(f"  ⚠️  [OPP-PENALTY] {token} {direction}: {opp_source_count} opposing sources ({opp_direction}) → {penalty:.0%}")
            return penalty
        return 1.0
    except Exception as e:
        log(f"  [WARN] Opposing penalty query failed: {e}", 'WARN')
        return 1.0
    finally:
        if conn:
            try:
                conn.close()
            except Exception:
                pass

# ── Main compaction ────────────────────────────────────────────────────────────
def _tombstone_pending(tok, dirn, gate, dry=False, src_contains=None):
    """Tombstone fix (CEO consult 20261029T0300, T sign-off — cheap audit).

    Approval-loop blocks left rows PENDING with NO decision_reason, so the 10-min
    sweep stamped every one 'compaction_stale_10min' — a starvation lie (the
    2026-10-29 "53 SHORTS expired" diagnosis). Write the gate name at the continue
    site instead; the sweep PRESERVES existing reasons (CASE/COALESCE) and the
    APPROVED upsert clears them (decision_reason=NULL). Row stays PENDING — retry
    semantics unchanged (a gate that clears next cycle still approves, reason NULLed).

    OWNS ITS CONNECTION (code review 20acb9a4 HIGH): run_compaction's main cursor
    `c` is closed mid-function (conn.close after Step 4) and its last commit
    predates the loops — writes through `c` either rolled back (early sites) or
    raised on a closed cursor and were silently swallowed (late sites). Own
    connect+commit+close mirrors _sh_conn/_upsert_conn precedent. `dry` guard:
    without it dry-runs would start persisting. WARN on failure — the old bare
    except:pass is exactly what hid the HIGH from everyone.
    src_contains: narrow source-scoped gates (pump-chain/vol-override) so a
    sibling combo of the same token+direction with a different source does not
    inherit a gate that never applied to it.
    """
    if dry:
        return
    try:
        _tc = sqlite3.connect(RUNTIME_DB, timeout=5)
        try:
            terms = [src_contains] if isinstance(src_contains, str) else list(src_contains or [])
            if terms:
                _where = ' AND (' + ' OR '.join(["source LIKE '%' || ? || '%'" for _ in terms]) + ')'
                _tc.execute(
                    "UPDATE signals SET decision_reason = ?, updated_at = CURRENT_TIMESTAMP "
                    "WHERE token = ? AND direction = ? AND decision = 'PENDING' "
                    "AND executed = 0" + _where,
                    (f'blocked@approval: {gate}', str(tok), str(dirn),
                     *[str(t) for t in terms]))
            else:
                _tc.execute(
                    "UPDATE signals SET decision_reason = ?, updated_at = CURRENT_TIMESTAMP "
                    "WHERE token = ? AND direction = ? AND decision = 'PENDING' AND executed = 0",
                    (f'blocked@approval: {gate}', str(tok), str(dirn)))
            _tc.commit()
        finally:
            _tc.close()
    except Exception as _tbe:
        log(f"  ⚠️ tombstone failed for {tok} {dirn} ({gate}): {_tbe}", 'WARN')


def _fade_effective_source(source, regime=None):
    """RC1 effective-source rule (CEO-APPROVED-TO-FLIP, consult 20261029T1930Z).

    For contrarian-live fade sources (exact contracted parts, same predicate as
    decider._contrarian_live_hit — replicated locally to avoid importing the
    heavy decider module), return the POST-FADE ('+'-form) source so
    direction-keyed approval gates judge the direction that will actually
    trade. BOUNDED TO EXTREME when a regime is passed (review LOW-1): the
    label's evidence is EXTREME-specific (fade EXTREME OOS 67.3% n=226, split
    5434f9ac), and mapping in NORMAL would have INTRODUCED a new block
    ('NORMAL','pump-chain+')=0.0 vs the stored '-' form's 1.2 pass — an
    unlabeled kill. NORMAL fades keep pre-RC1 behavior until the CEO rules on
    that regime. Non-fade sources are returned unchanged. Keep HIGH hard block.
    Floor-site callers pass no regime (directional skip is label-wide: fades
    trade LONG post-flip)."""
    try:
        from hermes_constants import CONTRARIAN_LIVE_ENABLED, CONTRARIAN_LIVE_PREFIXES
        if not CONTRARIAN_LIVE_ENABLED or not source:
            return source
        if regime is not None and regime != 'EXTREME':
            return source
        parts = [p.strip() for p in str(source).split(',')]
        if not (set(parts) & set(CONTRARIAN_LIVE_PREFIXES)):
            return source
        return ','.join(
            (p[:-1] + '+') if p in CONTRARIAN_LIVE_PREFIXES and p.endswith('-') else p
            for p in parts)
    except Exception:
        return source


def _storm_confluence_would_pass(token, direction):
    """STORM waiver conditions (CEO consult 20261029T2130Z, T proceed 2026-10-29).

    All three must hold — (i) BTC 1h close-to-close move <= STORM_BTC_1H_MOVE_PCT,
    (ii) token RSI >= STORM_MIN_RSI via rsi_utils.compute_rsi_1m (the SAME
    authority as the exec knife floor — a waiver pass can never be a knife reject),
    (iii) a same-token+direction sibling carried an approval-gate block within
    STORM_SIBLING_WINDOW_MIN (the banned family signal IS the second source).

    Review fixes 2026-10-29 (code review 9671bf67, pre-enforce):
    (HIGH→SOLVED with a better fix than buckets) `is_closed`-hour predicates are
    blind during the storm (tick-agg flips ~1h late; seeder marks in-progress
    hours; bucket-by-ts still lags a full hour BY CONSTRUCTION — a completed hour
    cannot contain the crash happening now; replay showed 0/71 or −0.20% during
    the actual dump). (i) now uses a ROLLING 60-minute close-to-close on BTC 1m
    candles (fresh every ~30s): crosses −1.5% within minutes of the crash heart
    (replayed: −1.23% at 21:30, −1.35% at 21:15, ≈−3% at the 21:05 low) — honors
    "BTC 1h move" literally while seeing it WHILE it happens.
    (MEDIUM) (ii) was a third RSI disagreeing with BOTH the knife and the +$8.31
    evidence cohort — now delegated to the knife's own helper (k-token hole thus
    matches the knife's fail-open exactly: no waiver where the knife can't judge).
    (MEDIUM) sub-condition DEBUG lines on storm-days + never-silent exceptions
    (the shadow line was never observed end-to-end — suspected candles.db lock
    during price_collector's WAL checkpoint; storms are exactly when it contends).
    Fails safe (False) on any error/missing data. Read-only."""
    _dbg = ''
    try:
        from hermes_constants import (STORM_BTC_1H_MOVE_PCT, STORM_MIN_RSI,
                                      STORM_SIBLING_WINDOW_MIN, STORM_CONFLUENCE_WAIVER_SHADOW)
        conn = sqlite3.connect(CANDLES_DB, timeout=5)
        try:
            _now_i = int(time.time())
            _last = conn.execute(
                "SELECT close FROM candles_1m WHERE token='BTC' AND ts<=? "
                "ORDER BY ts DESC LIMIT 1", (_now_i,)).fetchone()
            _past = conn.execute(
                "SELECT close FROM candles_1m WHERE token='BTC' AND ts<=? "
                "ORDER BY ts DESC LIMIT 1", (_now_i - 3600,)).fetchone()
        finally:
            conn.close()
        if not _last or not _past or not _past[0]:
            if STORM_CONFLUENCE_WAIVER_SHADOW:
                log(f"  [STORM-CONFL-DEBUG] {token} {direction}: FAIL(i btc-data-missing) — {_dbg or 'no 1m rows'}")
            return False
        _btc_1h = (_last[0] - _past[0]) / _past[0] * 100
        _dbg = f'btc-roll60m={_btc_1h:+.2f}'
        if _btc_1h > STORM_BTC_1H_MOVE_PCT:   # e.g. -0.9 > -1.5 -> not stormy enough
            if STORM_CONFLUENCE_WAIVER_SHADOW and _btc_1h <= STORM_BTC_1H_MOVE_PCT + 1.5:
                log(f"  [STORM-CONFL-DEBUG] {token} {direction}: {_dbg} "
                    f"(not stormy enough, need <= {STORM_BTC_1H_MOVE_PCT})")
            return False
        from rsi_utils import compute_rsi_1m
        _rsi = compute_rsi_1m(token)   # knife authority (k-tokens fail-open None, same as knife)
        _dbg += f' rsi={_rsi if _rsi is None else round(_rsi, 1)}'
        if _rsi is None or _rsi < STORM_MIN_RSI:
            # CEO fix (a) 20261030T0030Z: every mid-condition exit logs under shadow —
            # "0 would-pass" must be falsifiable (armed-window context: (i) already passed).
            if STORM_CONFLUENCE_WAIVER_SHADOW:
                log(f"  [STORM-CONFL-DEBUG] {token} {direction}: FAIL(ii rsi<{STORM_MIN_RSI} or None) — {_dbg}")
            return False
        conn = sqlite3.connect(os.path.join(HERMES_DATA, 'signals_hermes_runtime.db'), timeout=5)
        try:
            _sib = conn.execute(
                "SELECT COUNT(*) FROM signals WHERE token=? AND direction=? "
                "AND decision_reason LIKE 'blocked@approval%' "
                "AND created_at > datetime('now', ?)",
                (token, direction, f'-{STORM_SIBLING_WINDOW_MIN} minutes')).fetchone()
        finally:
            conn.close()
        _n_sib = _sib[0] if _sib else 0
        _dbg += f' sib={_n_sib}'
        if _n_sib <= 0:
            if STORM_CONFLUENCE_WAIVER_SHADOW:
                log(f"  [STORM-CONFL-DEBUG] {token} {direction}: FAIL(iii no sibling<=30min) — {_dbg}")
            return False
        log(f"  ✅ [STORM-CONFL-DEBUG] {token} {direction}: {_dbg} -> ALL-3 PASS")
        return True
    except Exception as e:
        log(f"  ⚠️ [STORM-CONFL-ERROR] {token} {direction}: {e} ({_dbg}) — fail-safe False", 'WARN')
        return False


def _storm_btc_limb():
    """BTC-only storm limb — rolling 60-minute BTC 1m close-to-close move
    <= STORM_BTC_1H_MOVE_PCT. MIRROR of limb (i) inside
    _storm_confluence_would_pass (CEO 20261108T230547Z, linreg-fade
    storm-admission shadow: reuse the BTC limb ONLY — never the confluence
    (ii) RSI or sibling (iii) limbs). The waiver keeps its own inline copy
    for its per-exit debug logging; brain/analysis/storm_latch_probes_
    2026-11-08.py pins the two verdicts equal on missing / not-stormy /
    stormy fixtures (drift detector — update both sides together).
    Returns (ok, btc_1h or None). Fails safe (False, None) on any error or
    missing data. Read-only."""
    try:
        from hermes_constants import STORM_BTC_1H_MOVE_PCT
        conn = sqlite3.connect(CANDLES_DB, timeout=5)
        try:
            _now_i = int(time.time())
            _last = conn.execute(
                "SELECT close FROM candles_1m WHERE token='BTC' AND ts<=? "
                "ORDER BY ts DESC LIMIT 1", (_now_i,)).fetchone()
            _past = conn.execute(
                "SELECT close FROM candles_1m WHERE token='BTC' AND ts<=? "
                "ORDER BY ts DESC LIMIT 1", (_now_i - 3600,)).fetchone()
        finally:
            conn.close()
        if not _last or not _past or not _past[0]:
            return False, None
        _btc_1h = (_last[0] - _past[0]) / _past[0] * 100
        return (_btc_1h <= STORM_BTC_1H_MOVE_PCT), _btc_1h
    except Exception:
        return False, None


# ── linreg-fade storm-admission SHADOW (CEO 20261108T230547Z, registry
# linreg-fade-storm-admission-shadow) ────────────────────────────────────────
# (token|direction, site, UTC-hour) dedup set — same pattern as the
# tpsl_utils STOP-TIGHTEN shadows (bounds a re-evaluating approval loop;
# analysis joins by content, never by line count).
_LINREG_FADE_STORM_LOGGED = set()


def _linreg_fade_storm_shadow(tkn, direction, source, rsi, floor, dry=False):
    """[LINREG-FADE-STORM-SHADOW] log-only counterfactual (CEO 20261108T230547Z).

    Fires only when ALL hold: LINREG_FADE_STORM_SHADOW is True (polarity:
    True => lines, False => none; ENFORCE=False — no enforce flag ships, the
    floor stays 45 for everyone else), direction is SHORT, the family is
    linreg-fade- (dual-form match, decider_run bug_hunter #9 precedent), the
    BTC storm limb holds (_storm_btc_limb — BTC condition ONLY, no
    confluence/sibling limbs), and rsi is in [30,45) (the pre-registered
    band, registry linreg-fade-storm-admission-shadow threshold).

    Label hygiene (adversarial review MED-1, 2026-11-09): the band keeps its
    registered [30,45), but WOULD-ADMIT is provably false below 35 — knife<35
    is global (BANANA, dead on every path) — so rsi<35 rows get an explicit
    "can NEVER admit, exclude from bar counts" suffix; [35,45) rows are
    hard-floor-STAGE admissions only (soft-floor/1m knife downstream are not
    evaluated here). dry-run lines are tagged so they can never pad the
    n>=20 bar.

    Called from the short-rsi-hard-floor BLOCK branch, so it can only ever
    describe a real block. It never touches control flow (returns True iff a
    line was emitted — probe hook) and is double-guarded (own try/except
    inside the caller's) so a logging failure can never alter the floor
    outcome. Dedup: one line per (token|direction, site, UTC hour, dry) —
    membership is checked BEFORE the storm-limb DB open, and the key is added
    only AFTER log() returns (a failed write must never burn the hour's
    line; review LOW-4). revert: LINREG_FADE_STORM_SHADOW = False (logging
    off).
    """
    try:
        from hermes_constants import LINREG_FADE_STORM_SHADOW
        if not LINREG_FADE_STORM_SHADOW:
            return False
        if direction != 'SHORT':
            return False
        _src = source or ''
        if 'linreg-fade' not in _src and 'linreg_fade' not in _src:
            return False
        if rsi is None or not (30 <= rsi < 45):
            return False
        _key = (f'{tkn}|{direction}', 'short-rsi-hard-floor',
                int(time.time() // 3600), bool(dry))
        if _key in _LINREG_FADE_STORM_LOGGED:
            return False
        _ok, _btc_1h = _storm_btc_limb()
        if not _ok:
            return False
        _msg = (f"  👁️ [LINREG-FADE-STORM-SHADOW] {tkn} SHORT WOULD-ADMIT — "
                f"rsi={rsi:.2f} in storm band [30,45), floor {floor} holds for "
                f"everyone else — counterfactual only (ENFORCE=False)")
        if rsi < 35:
            _msg += (" [rsi<35: knife<35 stays GLOBAL (BANANA) — can NEVER "
                     "admit, exclude from bar counts]")
        if dry:
            _msg += " [dry-run — exclude from bar counts]"
        log(_msg)
        _LINREG_FADE_STORM_LOGGED.add(_key)
        return True
    except Exception:
        return False  # shadow must never alter the floor block


# ── LONG floor-20→30 COUNTERFACTUAL shadow (CEO 20261116T153048Z, registry
# long-rsi-floor30-shadow) ───────────────────────────────────────────────────
# (token, site, UTC-hour) dedup set — same pattern as _LINREG_FADE_STORM_LOGGED.
# WITHIN a process only: signal_compactor is a fresh process each pipeline
# minute, so the set resets every run — real bound at this site is the
# compaction cadence (~1 line/token/min while the band holds), NOT 24/day
# (tpsl_utils bug_hunter M2 disclosure). Analysis joins by DISTINCT token,
# never line count.
_LONG_FLOOR30_LOGGED = set()


def _long_floor30_shadow(tkn, rsi):
    """[LONG-FLOOR30-SHADOW] log-only counterfactual (CEO 20261116T153048Z).

    Fires only when LONG_RSI_FLOOR_SHADOW30 is True (polarity: True => lines,
    False => none; ENFORCE=False — LONG_RSI_FLOOR stays 20, never flipped from
    here) and rsi is in [LONG_RSI_FLOOR, 30) — the band that PASSES the live
    floor-20 gate but WOULD be blocked by a floor 30. Called from the LONG RSI
    floor gate AFTER the real block check, so it can only ever describe a pass;
    it never touches control flow (returns True iff a line was emitted — probe
    hook) and is double-guarded (own try/except inside the caller's) so a
    logging failure can never alter the floor outcome. Dedup: one line per
    (token, site 'long-rsi-floor30', UTC hour) WITHIN a process — the set
    resets each pipeline minute (see module comment; tpsl M2 disclosure),
    analysis joins by DISTINCT token, never line count; the key is added only
    AFTER log() returns (a failed write must never burn the hour's line).
    revert: LONG_RSI_FLOOR_SHADOW30 = False (logging off).
    """
    try:
        from hermes_constants import LONG_RSI_FLOOR_SHADOW30, LONG_RSI_FLOOR
        if not LONG_RSI_FLOOR_SHADOW30:
            return False
        # 30 = counterfactual floor (registry long-rsi-floor30-shadow) — NOT enforced.
        if rsi is None or not (LONG_RSI_FLOOR <= rsi < 30):
            return False
        _key = (str(tkn), 'long-rsi-floor30', int(time.time() // 3600))
        if _key in _LONG_FLOOR30_LOGGED:
            return False
        log(f"  👁️ [LONG-FLOOR30-SHADOW] {tkn} LONG WOULD-BLOCK — rsi={rsi:.1f} in [{LONG_RSI_FLOOR:.0f},30), new floor 30 counterfactual (ENFORCE=False) — cohort outcome joins at bar")
        _LONG_FLOOR30_LOGGED.add(_key)
        return True
    except Exception:
        return False  # shadow must never alter the floor block/pass path


# ── APPROVED hotset pin shadow/enforce (CEO 20261116T153048Z, registry
# hotset-pin-approved-shadow) ────────────────────────────────────────────────
# (token|direction, site, UTC-hour) dedup set — same pattern as above
# (WITHIN a process, resets each compaction minute; joins by distinct token).
_HOTSET_PIN_LOGGED = set()


def _hotset_pin_fellout(c, top10_keys):
    """SELECT-only cohort for the APPROVED hotset pin: rows with
    decision='APPROVED' AND executed=0 whose token:direction is NOT in this
    cycle's hot-set (top10_keys) — the "fell out of hotset" population, both
    leak classes (expired-this-cycle rows + still-APPROVED-but-not-in-hotset
    rows that die at decider EXEC-BLOCK).

    Returns [(id, token, direction), ...]; [] on any error. Shadow
    ([HOTSET-PIN-SHADOW] WOULD-PIN) logs when HOTSET_PIN_SHADOW is True;
    enforce (HOTSET_PIN_APPROVED) is applied by the caller. Never raises and
    never writes — double-guarded (SELECT try, then a separate logging try) so
    neither a query nor a logging failure can alter the expiry/rotation
    outcome. revert: HOTSET_PIN_SHADOW = False (lines off).
    """
    rows = []
    try:
        _tk = {str(k).upper() for k in (top10_keys or set())}
        for _rid, _tok, _direc in c.execute(
                "SELECT id, token, direction FROM signals "
                "WHERE decision='APPROVED' AND executed=0").fetchall():
            if f"{_tok}:{_direc}".upper() in _tk:
                continue
            rows.append((_rid, _tok, _direc))
    except Exception:
        return []
    try:
        from hermes_constants import HOTSET_PIN_SHADOW, HOTSET_PIN_APPROVED
        if HOTSET_PIN_SHADOW and rows:
            for _rid, _tok, _direc in rows:
                _key = (f"{_tok}:{_direc}".upper(), 'hotset-pin',
                        int(time.time() // 3600))
                if _key in _HOTSET_PIN_LOGGED:
                    continue
                log(f"  👁️ [HOTSET-PIN-SHADOW] {_tok} {_direc} WOULD-PIN — approved signal fell out of hotset (ENFORCE={HOTSET_PIN_APPROVED})")
                _HOTSET_PIN_LOGGED.add(_key)
    except Exception:
        pass  # shadow must never alter the pin/expiry outcome
    return rows


def run_compaction(dry=False, verbose=False, purge_executed=False):
    """
    Returns {'hotset': [...], 'compaction_cycle': N, 'approved': N, 'rejected': N}
    """
    log(f"Starting compaction (dry={dry})")
    start = time.time()

    # ── Step 1: Query and GROUP signals by token+direction ─────────────────
    # signal_gen creates one row per indicator. The compactor must group by
    # token+direction and MERGE sources so the confluence check (≥2 components)
    # works on combined signals, not individual indicator rows.
    # Each token+direction pair gets one consolidated row with merged source.

    # CRITICAL SECTION LOCK (ISSUE-1): Acquire before DB read, hold until after DB commit.
    # This prevents concurrent compaction runs from producing non-deterministic hotset.json.
    with FileLock('signal_compactor_critical'):
        conn = sqlite3.connect(RUNTIME_DB, timeout=30)
        c = conn.cursor()

        # ── FIX (2026-04-25): Expire PENDING signals older than 10 minutes ─────────
        # Signals older than 10 mins that haven't achieved confluence must not fish for
        # late-arriving second sources. Increased from 5min to match staleness decay.
        # EXEMPTION (2026-12-24, the CEO's zero-fills investigation): the
        # ai-trader-trend signals are ONE-SHOT break events (rare, high-
        # evidence — the 103-episode shadow) while this staleness rule is
        # designed for the CONTINUOUS sources whose pendings self-refresh
        # every minute. The trendline's lone pending always expired ~2 min
        # BEFORE the ~hourly pending-approve that would have passed it (the
        # 14:59 pending died at 15:09, the approve ran 15:11). The trendline
        # waits for the approve instead; the decider's own gap/staleness
        # guards still apply at execution, so a stale entry price cannot slip
        # through. Revert = remove the NOT LIKE clause.
        c.execute("""
            UPDATE signals
            SET decision = 'EXPIRED',
                executed = 1,
                decision_reason = CASE
                    WHEN decision_reason IS NULL OR decision_reason = ''
                    THEN 'compaction_stale_10min'
                    ELSE decision_reason || ' | expired>10min never-approved'
                END,
                updated_at = CURRENT_TIMESTAMP
            WHERE decision = 'PENDING'
              AND executed = 0
              AND created_at < datetime('now', '-10 minutes')
              AND (source NOT LIKE '%ai-trader-trend%'
                   OR created_at < datetime('now', '-60 minutes'))
        """)
        expired_count = c.rowcount
        if expired_count > 0:
            log(f"Expired {expired_count} stale PENDING signals (>10 min old)")
        conn.commit()

        # NEW MODEL (2026-04-26): Group by combo_key instead of token+direction.
        # Each distinct combo (token+direction+source-set) gets its own row,
        # so staleness is computed from that combo's own created_at, not
        # the most recent unrelated PENDING signal for the same token.
        c.execute("""
            SELECT
                token,
                direction,
                MAX(signal_type) AS signal_type,
                MAX(confidence)   AS confidence,
                -- Merge all distinct sources per combo_key
                GROUP_CONCAT(DISTINCT source) AS merged_source,
                MAX(created_at)   AS created_at,
                MAX(z_score_tier) AS z_score_tier,
                MAX(z_score)      AS z_score,
                MAX(rsi_14)        AS rsi_14,
                MAX(macd_hist)     AS macd_hist,
                MAX(macd_value)   AS macd_value,
                MAX(macd_signal)  AS macd_signal,
                MAX(momentum_state) AS momentum_state,
                MAX(compact_rounds) AS compact_rounds,
                MAX(hot_cycle_count) AS hot_cycle_count,
                MAX(signal_metadata) AS signal_metadata,
                combo_key
            FROM signals
            WHERE decision IN ('PENDING', 'APPROVED')
              AND executed = 0
              AND created_at > datetime('now', '-10 minutes')
              AND confidence >= 60
              AND token NOT LIKE '@%'
              AND combo_key IS NOT NULL
              -- Solana-only tokens excluded via is_solana_only() call after GROUP BY
            GROUP BY combo_key
            ORDER BY confidence DESC
            LIMIT 150
        """)
        rows = c.fetchall()
        log(f"Query: {len(rows)} combo_keys in 5-min window (conf>=60, not executed)")

        # ── Write raw signals (pre-filter) for dashboard ───────────────────
        try:
            raw_signals = []
            for row in rows[:100]:
                token, direction, stype, conf, source, created = row[0], row[1], row[2], row[3], row[4], row[5]
                # row[] indices follow the SELECT above: 6=z_score_tier 7=z_score
                # 8=rsi_14 9=macd_hist. Was row[9] (macd_hist) until 2026-11-28 —
                # signals.html renders this as a z-score, so the column showed
                # macd_hist magnitudes (e.g. -1.26e-06 -> "-0.000"). Dashboard-only.
                zscore = row[7] if len(row) > 7 else None
                rsi = row[8] if len(row) > 8 else None
                price_val = None
                _pc = None
                try:
                    _pc = sqlite3.connect(STATIC_DB, timeout=3)
                    _pr = _pc.execute("SELECT price FROM latest_prices WHERE token=?", (token,)).fetchone()
                    if _pr: price_val = _pr[0]
                except Exception: pass
                finally:
                    if _pc:
                        try: _pc.close()
                        except Exception: pass
                # Detect block reason
                block_reason = ''
                dir_upper = (direction or '').upper()
                source_parts_raw = [p.strip() for p in (source or '').split(',') if p.strip()]
                # bug_hunter 2026-10-31: routed through the central helper — the
                # dashboard label must agree with the actual gates (Option D
                # jup_yolo_mirrored SHORT exemption).
                from directional_block import is_directional_blocked, directional_block_reason
                if is_directional_blocked(token, direction, source):
                    block_reason = directional_block_reason(token, direction)
                elif any(is_component_disabled(p) for p in source_parts_raw):
                    block_reason = 'DISABLED_COMPONENT'
                elif len(source_parts_raw) < 2 and not any(
                    sp in STANDALONE_BYPASS_SIGNALS or sp.rstrip('+-') in STANDALONE_BYPASS_SIGNALS
                    for sp in source_parts_raw
                ):
                    block_reason = 'CONFLUENCE_GATE'
                raw_signals.append({
                    'token': token, 'direction': direction, 'signal': stype,
                    'confidence': conf, 'sources': source, 'time': created,
                    'zscore': zscore, 'rsi': rsi, 'price': price_val,
                    'blocked_by': block_reason, 'decision': 'BLOCKED' if block_reason else 'PASS'
                })
                # DEBUG: Trace open-skies signals in compaction
                if 'open-skies' in (source or ''):
                    log(f"  [DEBUG-COMPACT] open-skies: token={token} dir={direction} "
                        f"source={source} conf={conf} price={price_val} block={block_reason}")
            import json as _json
            raw_path = '/var/www/hermes/data/raw_signals.json'
            with open(raw_path, 'w') as _f:
                _json.dump({'signals': raw_signals, 'updated': time.time(), 'count': len(raw_signals)}, _f)
        except Exception as _e:
            log(f"  [RAW-SIGNALS] write failed: {_e}")

        # ── Step 2: Pre-filter ─────────────────────────────────────────────────
        signals = []
        # CEO D4 Batch-1 2026-11-20 (automation/ceo/checkpoints/20261120T221647Z-decision.md):
        # demoted-gate carrier {(token, direction): PENALTY_MULT}. The four Batch-1
        # gates (SHORT-RSI-HARD-FLOOR, LONG-NEUTRAL-CHOP, LONG-NEUTRAL,
        # SHORT-NEUTRAL) stopped hard-killing — each records its ×0.7 here and
        # Step 5 multiplies the ranking SCORE by it. NEVER `conf`: the compactor
        # SELECT floor (confidence >= 60, L2775) must keep admitting these rows.
        _d4_gate_mult = {}
        for row in rows:
            token, direction, stype, conf, source, created = row[0], row[1], row[2], row[3], row[4], row[5]
            # bug_hunter 2026-10-31: central helper — Option D jup_yolo_mirrored
            # SHORT exemption was missing HERE (commit 0c2f7a46 patched signal_schema
            # but not the compactor), so every exempted SOL SHORT died at compaction
            # one cycle after add_signal admitted it.
            from directional_block import is_directional_blocked
            if is_directional_blocked(token, direction, source):
                _tombstone_pending(token, direction, 'directional-block', dry,
                                   src_contains=source or None)
                continue
            if is_solana_only(token):
                _tombstone_pending(token, direction, 'solana-only', dry,
                                   src_contains=source or None)
                continue
            if is_delisted(token):
                _tombstone_pending(token, direction, 'delisted', dry,
                                   src_contains=source or None)
                continue

            # ── SLOPE FILTER (2026-08-13) ──────────────────────────────────────
            # Block SHORT signals when price is trending UP (positive slope).
            # Catches hzscore-, range_breakout_short, continuation- chasing upward moves.
            # Uses 20-bar linear regression on 1m candles.
            # Exempt: inv-accel-300-v2 (mean reversion fires INTO the trend)
            _is_reversion = source and 'inv-accel-300-v2' in source
            if direction.upper() == 'SHORT' and not _is_reversion:
                try:
                    conn_slope = sqlite3.connect(CANDLES_DB, timeout=5)
                    rows_slope = conn_slope.execute(
                        "SELECT close FROM candles_1m WHERE token=? ORDER BY ts DESC LIMIT 25",
                        (token.upper(),)
                    ).fetchall()
                    conn_slope.close()
                    if rows_slope and len(rows_slope) >= 20:
                        closes = [r[0] for r in reversed(rows_slope)]
                        chunk = closes[-20:]
                        x_mean = 9.5
                        y_mean = sum(chunk) / 20
                        denom = sum((i - x_mean) ** 2 for i in range(20))
                        numer = sum((i - x_mean) * (chunk[i] - y_mean) for i in range(20))
                        slope_pct = (numer / denom) / y_mean * 100 if denom > 0 and y_mean != 0 else 0
                        # Regime-aware: relax slope filter in SHORT_BIAS (short_mult > 1.0)
                        slope_threshold = ACCEL_300_REGIME_SLOPE_PCT
                        try:
                            _conn_reg = sqlite3.connect(STATIC_DB, timeout=3)
                            _reg_row = _conn_reg.execute("SELECT short_mult FROM regime_log ORDER BY timestamp DESC LIMIT 1").fetchone()
                            _conn_reg.close()
                            if _reg_row and _reg_row[0] > 1.0:
                                slope_threshold *= 3.0  # 3x tolerance in SHORT_BIAS
                        except Exception:
                            pass
                        # CONTINUUM OVERRIDE: relax slope filter when BTC structure is bearish
                        # (short-term slope can be positive even when longer-term structure is declining)
                        try:
                            _cont_conn_slope = None
                            try:
                                _cont_conn_slope = sqlite3.connect(os.path.join(HERMES_DATA, 'continuum.db'), timeout=3)
                                _cont_row_slope = _cont_conn_slope.execute(
                                    "SELECT market_phase, linreg_direction FROM continuum_states "
                                    "WHERE token='BTC' ORDER BY ts DESC LIMIT 1"
                                ).fetchone()
                            finally:
                                if _cont_conn_slope:
                                    try: _cont_conn_slope.close()
                                    except: pass
                            if _cont_row_slope and _cont_row_slope[0] in ('DECLINING',) and _cont_row_slope[1] in ('LEAN_BEAR', 'BEAR'):
                                slope_threshold *= 2.0  # 2x tolerance when BTC structure is bearish
                                log(f"  🌊 [SLOPE-OVERRIDE] {token} SHORT: BTC bearish structure → slope threshold relaxed to {slope_threshold:.4f}%")
                        except Exception:
                            pass
                        if slope_pct >= slope_threshold:
                            log(f"  🚫 [SLOPE-FILTER] {token} SHORT BLOCKED — slope={slope_pct:+.4f}% >= {slope_threshold:.4f}% — price trending up")
                            _tombstone_pending(token, direction, 'slope-filter', dry,
                                               src_contains=source or None)  # inv-accel-300-v2 exempt → src-scoped
                            continue
                except Exception:
                    pass  # non-fatal: skip slope check if DB query fails

            # ── EMA300 SLOPE FILTER (2026-09-05) ──────────────────────────────
            # Block ema300-dip-short signals when EMA300 is rising.
            # Re-validates the detection function's EMA slope condition at compactor time.
            if source and 'ema300-dip-short' in source and direction.upper() == 'SHORT':
                try:
                    _conn_ema = sqlite3.connect(HERMES_DATA + '/signals_hermes.db', timeout=5)
                    _ema_rows = _conn_ema.execute(
                        "SELECT price FROM price_history WHERE token=? ORDER BY timestamp DESC LIMIT 400",
                        (token.upper(),)
                    ).fetchall()
                    _conn_ema.close()
                    if _ema_rows and len(_ema_rows) >= 300:
                        _prices = [r[0] for r in reversed(_ema_rows)]
                        # Compute EMA300 values
                        _ema_vals = []
                        _ema_v = _prices[0]
                        _k2 = 2.0 / 301
                        for _p in _prices:
                            _ema_v = _p * _k2 + _ema_v * (1 - _k2)
                            _ema_vals.append(_ema_v)
                        _ema_slope = (_ema_vals[-1] - _ema_vals[-20]) / _ema_vals[-20] * 100 if len(_ema_vals) >= 20 else 0
                        if _ema_slope >= 0:
                            log(f"  🚫 [EMA300-SLOPE-FILTER] {token} SHORT BLOCKED — EMA300 slope={_ema_slope:+.4f}% >= 0 — EMA rising")
                            continue
                except Exception:
                    pass  # non-fatal: skip EMA300 slope check if DB query fails

            # ── CONFLUENCE ENFORCEMENT (2026-04-18) ─────────────────────────────────
            # Single-source signals must NEVER be approved to hot-set.
            # They stay PENDING until a second source appears for the same token+direction.
            # Multi-source signals (2+ sources via GROUP_CONCAT) pass through freely.
            source_parts = [p.strip() for p in (source or '').split(',') if p.strip()]
            # ── DISABLED-COMPONENT GUARD (main loop) ─────────────────────────────
            # FIX (2026-08-08): Skip signals whose components are disabled via *_ENABLED flags.
            # Catches stale DB entries generated before a flag was set to False.
            if any(is_component_disabled(p) for p in source_parts):
                log(f"  🚫 [DISABLED-COMPONENT] {token} {direction} src='{source}' — skipping stale signal with disabled component")
                continue
            conf_float = float(conf or 0)

            # ── DIRECTIONAL CONFLICT DETECTION (2026-04-18) ──────────────────────
            # Parse directional suffix from each source component.
            # ONLY count sources that are genuinely directional (pct-hermes, vel-hermes,
            # macd-accel, ma-cross, etc.). hzscore, oc-mtf-macd, oc-mtf-rsi, gap-300,
            # phase-accel, fast-momentum, zscore-momentum are z-score or momentum
            # normalizations — their +/- is NOT a direction vote, it's a regime tag.
            # If both polarities of a GENUINELY DIRECTIONAL source are present,
            # the signals are fighting each other — skip entirely.
            # e.g. 'pct-hermes-,hzscore+,vel-hermes+' → CLEAN (hzscore is not directional)
            #      'pct-hermes+,pct-hermes-' → CONFLICT (same source, opposite dirs)
            #      'macd-accel+,macd-accel-' → CONFLICT
            NON_DIRECTIONAL_PREFIXES = (
                'hzscore', 'oc-mtf-macd', 'oc-mtf-rsi', 'gap-300',
                'phase-accel', 'fast-momentum', 'zscore-momentum',
                'rs-', 'rs-r',  # support/resistance levels — not directional
            )
            directional_parts = [
                p for p in source_parts
                if not any(p.startswith(prefix) for prefix in NON_DIRECTIONAL_PREFIXES)
            ]
            long_srcs  = [p for p in directional_parts if p.endswith('+')]
            short_srcs = [p for p in directional_parts if p.endswith('-')]
            if long_srcs and short_srcs:
                log(f"  ⚔️  [CONFLICT] {token} {direction}: LONG={{{','.join(long_srcs)}}} vs SHORT={{{','.join(short_srcs)}}}, skipping")
                continue

            # ── CO-SIGNAL GATE (FIX 2026-05-06) ─────────────────────────────────────
            # Audit: 742 trades, deduplicated by token-direction-week.
            #
            # LONG rules:
            #   accel-300+ + ma-cross-5m+  → 16.7% WR  → BLOCK
            #   accel-300+ + pct-hermes+    → 35.7% WR  → BLOCK  (catches knives)
            #   accel-300+ + trend_purity+  → 62.5% WR  → PASS (no further restriction)
            #   accel-300+ + hzscore-       → 36.7% WR  → PASS (no better combo available)
            #
            # SHORT rules:
            #   hzscore+ + vel-hermes- WITHOUT pct-hermes- → 20% WR, −0.064% → BLOCK (poison)
            #   hzscore+ + vel-hermes- WITH pct-hermes-     → 46.2% WR, +0.382% → PASS
            #   hzscore+ + vel-hermes- + ma-cross-5m-       → 50% WR (2 trades) → but too sparse
            #
            # General SHORT poison (any direction):
            #   ma-cross-5m+ → poison for LONG, don't add to LONG combos
            #
            # Implementation: check poison patterns first (block), then check
            # required-co-signal patterns (require).
            has_accel_plus  = 'accel-300+'  in source_parts
            has_accel_minus = 'accel-300-' in source_parts
            has_hz_pos     = 'hzscore+'     in source_parts
            has_hz_neg     = 'hzscore-'     in source_parts
            has_vel_neg    = 'vel-hermes-'  in source_parts
            has_pct_neg    = 'pct-hermes-'  in source_parts
            has_ma5m_pos   = 'ma-cross-5m+' in source_parts
            has_trend_pos  = 'trend_purity+' in source_parts
            has_ma100      = any(p.startswith('ma100-cross') for p in source_parts)
            has_bb_bounce  = any(p.startswith('bb_bounce') for p in source_parts)
            has_re_neg     = 'return_exhaustion-' in source_parts

            # ── LONG poison blocks ──────────────────────────────────────────────
            if direction.upper() == 'LONG':
                if has_accel_plus and has_ma5m_pos:
                    log(f"  🛡️  [COSIG-GATE] {token} {direction}: accel-300+ + ma-cross-5m+ blocked (16.7% WR)")
                    continue
                # accel-300+ + pct-hermes+ = 35.7% WR — catches knives
                # But accel-300+ + pct-hermes+ + trend_purity+ = 62.5% WR (trend_purity+ overrides)
                # Only block if pct-hermes+ is present WITHOUT trend_purity+
                if has_accel_plus and 'pct-hermes+' in source_parts and not has_trend_pos:
                    log(f"  🛡️  [COSIG-GATE] {token} {direction}: accel-300+ + pct-hermes+ blocked (35.7% WR, catches knives)")
                    continue
                # POISON: bb_bounce + ma100-cross = 43% WR (7T, -$0.10) — both directions lose
                if has_bb_bounce and has_ma100:
                    log(f"  🛡️  [COSIG-GATE] {token} {direction}: bb_bounce+ma100-cross blocked (43% WR, -$0.10)")
                    continue
                # REMOVED CEO 2026-08-12: poison block was based on 0.5% SL era data.
                # 7d 33T +$0.20, 48.5% WR — cold streak at 1.2% SL, not broken.
                # Monitor: if 7d WR drops below 40%, re-add block.

            # ── LONG oversold RSI filter (2026-08-15) ───────────────────────────
            # Block LONG when RSI < 20 — price in freefall, no bounce coming.
            # Backtest: blocks 3 losers (LINEA RSI=0, SAND RSI=12.7, ICP RSI=11.9),
            # 0 winners. WR: 50% → 61.5% on ct-hot+.
            # EXCLUDE volume_breakout — structural volume signal, RSI lags on 1m candles.
            _is_vol_breakout = any('volume-breakout' in p for p in source_parts)
            if direction.upper() == 'LONG' and not _is_vol_breakout:
                try:
                    _rsi_conn = sqlite3.connect(CANDLES_DB, timeout=5)
                    _rsi_cur = _rsi_conn.cursor()
                    _rsi_cur.execute("""
                        SELECT close FROM candles_1m
                        WHERE token = ? AND is_closed = 1
                        ORDER BY ts DESC LIMIT 15
                    """, (token.upper(),))
                    _rsi_closes = [r[0] for r in _rsi_cur.fetchall()]
                    _rsi_conn.close()
                    if len(_rsi_closes) >= 14:
                        # FIX 2026-10-05 (bug_hunter): closes are DESC (newest first) — delta
                        # must be closes[i]-closes[i+1] (i+1 = older). The previous i-1 formula
                        # inverted RSI (100-true): rising pump tokens computed RSI 0.0 and were
                        # blocked as "oversold freefall" — the exact FIL conf=88 failure.
                        _rsi_deltas = [_rsi_closes[i] - _rsi_closes[i+1] for i in range(len(_rsi_closes)-1)]
                        _rsi_gains = [d if d > 0 else 0 for d in _rsi_deltas[-14:]]
                        _rsi_losses = [-d if d < 0 else 0 for d in _rsi_deltas[-14:]]
                        _rsi_ag = sum(_rsi_gains) / 14
                        _rsi_al = sum(_rsi_losses) / 14
                        if _rsi_al > 0:
                            _rsi_val = 100 - (100 / (1 + _rsi_ag / _rsi_al))
                            if _rsi_val < 20:
                                log(f"  🚫 [LONG-RSI-BLOCK] {token}: LONG blocked — RSI {_rsi_val:.1f} < 20 (oversold freefall)")
                                _tombstone_pending(token, direction, 'long-rsi-block', dry,
                                                   src_contains=source or None)  # volume-breakout exempt → src-scoped
                                continue
                except Exception:
                    pass  # non-fatal — let signal through on DB error

            # ── SHORT poison + required co-signal logic ──────────────────────────
            if direction.upper() == 'SHORT':
                # POISON: hzscore+ + vel-hermes- without pct-hermes- = 20% WR
                if has_hz_pos and has_vel_neg and not has_pct_neg:
                    log(f"  🛡️  [COSIG-GATE] {token} {direction}: hzscore++vel-hermes- without pct-hermes- blocked (20% WR, poison)")
                    continue
                # POISON: ma100-cross + return_exhaustion- = 29% WR (7 trades, -$0.30)
                if has_ma100 and has_re_neg:
                    log(f"  🛡️  [COSIG-GATE] {token} {direction}: ma100-cross+return_exhaustion- blocked (29% WR, -$0.30)")
                    continue
                # POISON: hzscore- + return_exhaustion- = 50% WR (10T, -$0.18)
                if has_hz_neg and has_re_neg:
                    log(f"  🛡️  [COSIG-GATE] {token} {direction}: hzscore-+return_exhaustion- blocked (50% WR, -$0.18)")
                    continue
                # BLANKET: return_exhaustion- standalone = 60% WR but -$0.12 (small wins, big losses)
                if has_re_neg and len(source_parts) == 1:
                    log(f"  🛡️  [COSIG-GATE] {token} {direction}: return_exhaustion- standalone blocked (60% WR, -$0.12)")
                    continue
                # accel-300- barely fires; no special gate needed
                if has_accel_minus and has_ma5m_pos:
                    log(f"  🛡️  [COSIG-GATE] {token} {direction}: accel-300- + ma-cross-5m+ blocked (low WR)")
                    continue

            # ── WEAK COMBO BLOCKS (2026-08-10) ──────────────────────────────────────
            # CEO directive: limit losses by blocking weak signal combos before entry.
            # These combos have poor WR or negative PnL in 7d data.
            has_range_finder = any(p.startswith('range_finder') for p in source_parts)
            has_range_breakout = any(p.startswith('range_breakout') for p in source_parts)
            has_continuation_neg = 'continuation-' in source_parts
            has_rs = any(p.startswith('rs-') for p in source_parts)

            # BLOCK: range_finder+/rs-* — weak RS confirmation with range finder
            # 24h: range_finder+,rs-s78 LONG -$0.04 (0% WR), range_finder+,rs-s39 -$0.06
            if has_range_finder and has_rs:
                log(f"  🛡️  [WEAK-COMBO] {token} {direction}: range_finder++rs-* blocked (weak RS confirmation)")
                continue

            # BLOCK: range_breakout+/rs-* — breakout with weak RS
            # 24h: range_breakout+,rs-s52 LONG -$0.10 (0% WR)
            if has_range_breakout and has_rs:
                log(f"  🛡️  [WEAK-COMBO] {token} {direction}: range_breakout++rs-* blocked (weak RS confirmation)")
                continue

            # BLOCK: continuation- standalone — 3/3 standalone continuation- trades lost
            # V2 pre-entry filters catch most, but this is defense-in-depth
            if has_continuation_neg and len(source_parts) == 1:
                log(f"  🛡️  [WEAK-COMBO] {token} {direction}: continuation- standalone blocked")
                continue

            # ── CONFLUENCE: collapse same-type multi-level sources (e.g. rs-s386,rs-s406) ─
            # Different bars_since values for the SAME signal type are NOT real confluence.
            # They represent the same signal re-firing at different times — fake diversity.
            # Normalize each part to its signal-type prefix, then count unique types.
            def _signal_type_key(part: str) -> str:
                # Strip ALL trailing digits that represent bars_since / level / bar counts.
                # These are the SAME signal at different timestamps — not distinct sources.
                # Pattern: source tag + optional directional suffix + digits.
                # rs-s386 → rs-s (support level 386 at different times)
                # rs-r1774 → rs-r (resistance level 1774 at different times)
                # rs-s4 → rs-s (single-digit level)
                # hhh-short4 → hhh-short (hh_hl breakout pullback)
                # hhh-long5 → hhh-long (hh_hl breakout breakout)
                # ma-death14 → ma-death (ma_cross death cross)
                # ma-golden5 → ma-golden (ma_cross golden cross)
                # pct-hermes+ → pct-hermes+ (keep directional suffix — no trailing digits)
                # macd-accel+ → macd-accel+ (keep directional suffix — no trailing digits)
                #
                # BUG FIX (2026-05-15): Previous regex only stripped ONE digit:
                #   r'^([a-z][a-z0-9_-]*)([+-]?)(\d+)$' → returns prefix+suffix+first_digit
                #   rs-s48 → 'rs-s4' (WRONG — keeps one digit)
                #   rs-s82 → 'rs-s8' (WRONG — keeps one digit)
                #   These were counted as different types → double-RS signals passed confluence.
                # FIX: Strip ALL trailing digits using re.sub(r'\d+$', '', part).
                # ALSO strip '-broken' suffix — rs-s-broken and rs-r are the SAME signal type
                # as rs-s, not distinct types. The -broken modifier describes the path, not
                # the signal family (support/resistance).
                part = re.sub(r'-broken$', '', part)
                # Collapse rs-s and rs-r to 'rs' — different directions of the same signal
                # family should not count as separate types for confluence purposes.
                # rs-s86, rs-r1774, rs-s-broken → all collapse to 'rs'
                part = re.sub(r'^rs-[sr]', 'rs', part)
                return re.sub(r'\d+$', '', part) or part

            unique_signal_types = len(set(_signal_type_key(p) for p in source_parts))
            source_count = len(source_parts)
            bare_source = re.sub(r'\d+$', '', source.rstrip('+-')) if source else ''
            # Also keep a version that only strips directional suffix (no digit strip)
            # FIX: 'accel-300-' → bare_source='accel-' (strips 300!) → misses bypass list
            # This version: 'accel-300-' → 'accel-300' → matches bypass entry
            _src_stripped = source.rstrip('+-') if source else ''

            # ══ CONFLUENCE REQUIRED ══ — 2026-05-08
            # Rule: 2+ unique signal types required (when CONFLUENCE_REQUIRED=True).
            # When CONFLUENCE_REQUIRED=False: single-source signals pass through.
            # Single-source signals stay PENDING until a co-signal arrives.
            # If no co-signal within 5 min → staleness=0 → EXPIRED.
            pass_gate = False
            gate_msg = ''
            # Regime detection: use 4h for confluence decisions (1m too noisy)
            _regime, _regime_conf = get_regime_1m(token)
            _regime_4h, _ = get_regime_4h(token)
            # Volatility regime (FLAT/NORMAL/HIGH/EXTREME) from ATR — used by signal-specific blocks
            # FIX: Compute ATR fresh instead of relying on cache (which is empty at process start,
            # defaulting to NORMAL when all altcoins are EXTREME). This caused REGIME-CONF and
            # SHORT-NORMAL-PENALTY to use wrong regime for every signal.
            _atr_for_vreg = _atr_cache.get(token.upper(), (None,))[0]
            if _atr_for_vreg is None:
                try:
                    _atr_for_vreg = _get_atr_pct(token)
                    if _atr_for_vreg is not _atr_cache.get(token.upper(), (None,))[0]:
                        _atr_cache[token.upper()] = (_atr_for_vreg, time.time())
                except Exception:
                    pass
            _vol_regime = _classify_volatility(_atr_for_vreg) if _atr_for_vreg is not None else 'NORMAL'
            # NEUTRAL regime relaxation: when market is flat (4h NEUTRAL),
            # single-type signals can't find co-signals. Allow them through.
            # FIX (CEO Aug 26): Use 4h regime instead of 1m — 1m shows LONG_BIAS
            # when 4h is NEUTRAL, preventing relax from firing.
            _neutral_relax = CONFLUENCE_NEUTRAL_RELAX and _regime_4h == 'NEUTRAL'
            # SHORT-in-NEUTRAL block: use 4h regime
            # FIX (2026-08-23): Allow SHORT when 1m shows SHORT_BIAS
            # FIX (2026-08-24): Also allow SHORT when confluence is strong (2+ types)
            # or source is standalone bypass — NEUTRAL market doesn't mean no SHORT edge
            # Layer B: Gate STANDALONE_BYPASS with BTC momentum + continuum check (2026-09-20)
            # Primary check: BTC continuum market_phase (structural view)
            # Fallback: velocity (rate of change) when continuum unavailable
            # This catches "slow bleeds" where velocity is low but structure is bearish
            _btc_mom_ok_for_bypass = True  # default: allow bypass (backwards compatible)
            _is_pump_chain = 'pump-chain' in bare_source or 'pump_chain' in bare_source
            _is_mover = bare_source in ('mover_long', 'mover+', 'mover-', 'mover_long+', 'mover_long-')
            _is_open_skies = bare_source in ('open-skies+', 'open-skies', 'open_skies')
            _is_accel_breakout = 'accel-300-breakout' in bare_source
            _is_grind_accum = 'grind-accum' in bare_source or 'grind_accum' in bare_source
            _is_volume_buildup = 'volume-buildup' in bare_source or 'volume_buildup' in bare_source
            _is_grind_breakout_v2 = 'grind-breakout-v2' in bare_source or 'grind_breakout_v2' in bare_source
            _btc_exempt = _is_pump_chain or _is_mover or _is_open_skies or _is_accel_breakout or _is_grind_accum or _is_volume_buildup or _is_grind_breakout_v2
            _continuum_phase = None  # will be set if we query continuum
            if BTC_CHOP_GATE_ENABLED and not _btc_exempt:
                _bypass_conn = None
                try:
                    _bypass_conn = sqlite3.connect(RUNTIME_DB, timeout=5)
                    # Primary: check continuum market_phase + structural indicators
                    # Actual market_phase values: NEUTRAL, STORMY, CALM, RECOVERY, DECLINING
                    _cont_row_data = {}
                    _cont_conn = None
                    try:
                        _cont_conn = sqlite3.connect(os.path.join(HERMES_DATA, 'continuum.db'), timeout=3)
                        _cont_row = _cont_conn.execute(
                            "SELECT market_phase, linreg_direction, ema300_position, state_score, ts "
                            "FROM continuum_states WHERE token='BTC' ORDER BY ts DESC LIMIT 1"
                        ).fetchone()
                        if _cont_row:
                            # Skip if stale (>10 min old)
                            _cont_ts = _cont_row[4]
                            if _cont_ts and (time.time() - _cont_ts) > 600:
                                pass  # stale, don't use
                            else:
                                _continuum_phase = _cont_row[0]
                                _cont_row_data = {
                                    'market_phase': _cont_row[0],
                                    'linreg_direction': _cont_row[1],
                                    'ema300_position': _cont_row[2],
                                    'state_score': _cont_row[3],
                                }
                    except Exception:
                        pass
                    finally:
                        if _cont_conn:
                            try: _cont_conn.close()
                            except: pass

                    _bypass_row = _bypass_conn.execute(
                        "SELECT velocity FROM momentum_cache WHERE token='BTC'"
                    ).fetchone()
                    if _bypass_row and _bypass_row[0] is not None:
                        _velocity = _bypass_row[0]
                        # FIX T 2026-10-04: velocity OR 3h % — either moving = not flat
                        _btc_3h_mom_b = _get_btc_momentum()
                        _vel_ok = (abs(_velocity) >= BTC_CHOP_GATE_THRESHOLD or
                                   abs(_btc_3h_mom_b) >= BTC_CHOP_GATE_3H_PCT)
                        if (abs(_velocity) < BTC_CHOP_GATE_THRESHOLD
                                and abs(_btc_3h_mom_b) >= BTC_CHOP_GATE_3H_PCT):
                            log(f"  ✅ [BTC-CHOP-3H] {token} {direction} — BTC 3h={_btc_3h_mom_b:+.3f}% >= {BTC_CHOP_GATE_3H_PCT}%, bypass not flat despite velocity {_velocity:+.3f}")

                        # Continuum-aware logic:
                        # Uses market_phase + structural indicators for robust regime detection
                        # FIX (Bug Hunter 2026-09-20): DECLINING alone is NOT bearish — it just means RSI<45.
                        # Require structural confirmation (linreg BEAR + BELOW EMA300) for ALL phases.
                        # Previously DECLINING was unconditionally bearish, causing 38% false positive rate
                        # and blocking LONG signals during healthy BTC pullbacks (score 80-95, STRONG_UP).
                        _cont_bearish = ((_continuum_phase in ('DECLINING', 'CALM', 'RECOVERY') and
                                          _cont_row_data.get('linreg_direction') in ('LEAN_BEAR', 'BEAR') and
                                          _cont_row_data.get('ema300_position') in ('BELOW', 'AT')))  # AT = transitional bear (mirror bullish fix; POL hole)
                        # FIX T 2026-10-04: structural bull any phase — mirror bear 2026-09-20.
                        # Was phase-gated RECOVERY/CALM/NEUTRAL; DECLINING+BULL+ABOVE blocked LONGs during pump.
                        # FIX 2026-10-05: ema AT counts as bullish — BTC can be LEAN_BULL + ema=AT
                        # (recovered to EMA, not yet crossed above). Requiring ABOVE only missed this
                        # transitional state, blocking LONGs during live pumps (score 77, 22min AT).
                        # FIX brain_auditor 2026-10-11: DECLINING+LEAN_BULL+AT is NOT structure.
                        # At EMA300 line linreg flaps LEAN_BULL↔LEAN_BEAR minute-to-minute; every
                        # LEAN_BULL flicker during DECLINING (RSI<45) allowed bypass LONGs
                        # (USELESS/INJ 0W/3L via CONTINUUM-BULL today). DECLINING+ABOVE (real
                        # reclaim above EMA300) stays bullish; RECOVERY/CALM+AT unchanged.
                        _cont_bullish = (_cont_row_data.get('linreg_direction') in ('LEAN_BULL', 'BULL') and
                                         _cont_row_data.get('ema300_position') in ('ABOVE', 'AT') and
                                         not (_continuum_phase == 'DECLINING' and
                                              _cont_row_data.get('ema300_position') == 'AT'))

                        if direction.upper() == 'SHORT' and _cont_bearish:
                            _btc_mom_ok_for_bypass = True
                            log(f"  ✅ [CONTINUUM-OVERRIDE] {token} SHORT — BTC continuum={_continuum_phase} "
                                f"linreg={_cont_row_data.get('linreg_direction')} ema300={_cont_row_data.get('ema300_position')}, "
                                f"allowing despite velocity={_velocity:.3f}")
                        elif direction.upper() == 'LONG' and _cont_bearish:
                            # FIX 2026-10-02: Check coin's own momentum before blocking LONG
                            # If coin is rising (velocity > threshold + above SMA), allow even if BTC bearish
                            # 2026-10-10: tuned to 0.75% — 0.5% too loose (41 false LONGs in bearish),
                            # 1.0% too tight (blocked PURR vel=+0.771% in chop). CEO data: 0.50-0.75% band 4T 50%WR.
                            from hermes_constants import TREND_ALIGN_VELOCITY_THRESHOLD
                            _long_override_threshold = max(TREND_ALIGN_VELOCITY_THRESHOLD * 1.5, 0.75)
                            _coin_rising = False
                            try:
                                import sqlite3 as _mom_sqlite2
                                _mom_conn2 = _mom_sqlite2.connect(CANDLES_DB, timeout=3)
                                try:
                                    _candles2 = _mom_conn2.execute(
                                        "SELECT close FROM candles_15m WHERE token=? AND is_closed=1 ORDER BY ts DESC LIMIT 20",
                                        (token.upper(),)
                                    ).fetchall()
                                finally:
                                    _mom_conn2.close()
                                
                                if len(_candles2) >= 10:
                                    _closes2 = [r[0] for r in reversed(_candles2)]
                                    _vel2 = (_closes2[-1] - _closes2[-6]) / _closes2[-6] * 100 if _closes2[-6] > 0 else 0
                                    _sma2 = sum(_closes2[-20:]) / len(_closes2[-20:])
                                    _above_sma2 = _closes2[-1] > _sma2
                                    if _vel2 > _long_override_threshold and _above_sma2:
                                        _coin_rising = True
                            except Exception as _mom_e2:
                                log(f"  ⚠️ [CONTINUUM-BLOCK] {token} momentum check failed: {_mom_e2}", 'WARN')
                            
                            if _coin_rising:
                                _btc_mom_ok_for_bypass = True
                                log(f"  ✅ [CONTINUUM-OVERRIDE] {token} LONG — BTC bearish BUT coin rising (vel={_vel2:+.2f}%, above SMA), allowing")
                            else:
                                # CEO D2 GO(a) 2026-11-20 shadow-first removal — checkpoint automation/ceo/checkpoints/20261120T050846Z-decision.md; 46d NO-EDGE (nov19_gate_summary.tsv); review 2026-12-04 (revert if admitted cohort underperforms)
                                _btc_mom_ok_for_bypass = True
                                # log-honesty fix brain_auditor #265: this flag only scopes the
                                # standalone-bypass leg of the NEUTRAL gates — confluence>=2
                                # signals still execute (ZRO #16920 block->EXEC 7s, and the
                                # #138 re-eval at n=103 closed shows the leak cohort is
                                # statistically identical to base LONG, z=0.13, no enforcement).
                                log(f"  📊 [CONTINUUM-BLOCK-SHADOW-REMOVAL] {token} LONG WOULD-BLOCK (BTC bearish structure) — gate removed shadow-first 2026-11-20, standalone-bypass allowed; review 2026-12-04")
                        elif direction.upper() == 'LONG' and _cont_bullish:
                            _btc_mom_ok_for_bypass = True
                            log(f"  ✅ [CONTINUUM-BULL] {token} LONG — BTC bullish structure ({_continuum_phase}+{_cont_row_data.get('linreg_direction')}+{_cont_row_data.get('ema300_position')}), bypass allowed")
                        elif direction.upper() == 'SHORT' and _cont_bullish:
                            # Momentum override: allow SHORT when token is dumping despite BTC bullish
                            _coin_dumping = False
                            try:
                                from hermes_constants import TREND_ALIGN_VELOCITY_THRESHOLD
                                _mom_conn3 = sqlite3.connect(CANDLES_DB, timeout=3)
                                try:
                                    _candles3 = _mom_conn3.execute(
                                        "SELECT close FROM candles_15m WHERE token=? AND is_closed=1 ORDER BY ts DESC LIMIT 20",
                                        (token.upper(),)
                                    ).fetchall()
                                finally:
                                    _mom_conn3.close()
                                if len(_candles3) >= 10:
                                    _closes3 = [r[0] for r in reversed(_candles3)]
                                    _vel3 = (_closes3[-1] - _closes3[-6]) / _closes3[-6] * 100 if _closes3[-6] > 0 else 0
                                    _sma3 = sum(_closes3[-20:]) / len(_closes3[-20:])
                                    _below_sma3 = _closes3[-1] < _sma3
                                    if _vel3 < -TREND_ALIGN_VELOCITY_THRESHOLD and _below_sma3:
                                        _coin_dumping = True
                            except Exception as _mom_e3:
                                log(f"  ⚠️ [CONTINUUM-BULL] {token} momentum check failed: {_mom_e3}", 'WARN')
                            if _coin_dumping:
                                _btc_mom_ok_for_bypass = True
                                log(f"  ✅ [CONTINUUM-OVERRIDE] {token} SHORT — BTC bullish BUT coin dumping (vel={_vel3:+.2f}%, below SMA), allowing")
                            else:
                                # CEO D2 GO(a) 2026-11-20 shadow-first removal — checkpoint automation/ceo/checkpoints/20261120T050846Z-decision.md; 46d NO-EDGE (nov19_gate_summary.tsv); review 2026-12-04 (revert if admitted cohort underperforms)
                                _btc_mom_ok_for_bypass = True
                                log(f"  📊 [CONTINUUM-BULL-SHADOW-REMOVAL] {token} SHORT WOULD-BLOCK (BTC bullish structure) — gate removed shadow-first 2026-11-20, standalone-bypass allowed; review 2026-12-04")
                        else:
                            # Fallback to velocity check
                            _btc_mom_ok_for_bypass = _vel_ok
                except Exception as e:
                    log(f"  [WARN] BTC chop bypass check failed: {e}", 'WARN')
                finally:
                    if _bypass_conn:
                        try:
                            _bypass_conn.close()
                        except Exception:
                            pass

            if SHORT_NEUTRAL_BLOCK_ENABLED and direction.upper() == 'SHORT' and _regime_4h == 'NEUTRAL':
                # CONTINUUM OVERRIDE: allow SHORT when BTC structure is bearish
                _cont_allows_short = False
                try:
                    _cont_conn_sn = None
                    try:
                        _cont_conn_sn = sqlite3.connect(os.path.join(HERMES_DATA, 'continuum.db'), timeout=3)
                        _cont_row_sn = _cont_conn_sn.execute(
                            "SELECT market_phase, linreg_direction, ema300_position FROM continuum_states "
                            "WHERE token='BTC' ORDER BY ts DESC LIMIT 1"
                        ).fetchone()
                    finally:
                        if _cont_conn_sn:
                            try: _cont_conn_sn.close()
                            except: pass
                    if _cont_row_sn:
                        _sn_phase, _sn_linreg, _sn_ema = _cont_row_sn[0], _cont_row_sn[1], _cont_row_sn[2]
                        # FIX 2026-09-24: phase-only check was triggering false bearish bypass
                        _sn_bearish = (_sn_phase in ('DECLINING', 'CALM', 'RECOVERY') and
                                       _sn_linreg in ('LEAN_BEAR', 'BEAR') and
                                       _sn_ema == 'BELOW')
                        if _sn_bearish:
                            _cont_allows_short = True
                            log(f"  ✅ [SHORT-NEUTRAL-BYPASS] {token} SHORT — BTC continuum={_sn_phase}+{_sn_linreg}+{_sn_ema}, bearish structure overrides NEUTRAL regime")
                except Exception:
                    pass

                if _cont_allows_short:
                    pass  # Allow through — continuum says bearish
                elif _regime == 'SHORT_BIAS':
                    log(f"  ✅ [SHORT-NEUTRAL-BYPASS] {token} SHORT — 4h NEUTRAL but 1m SHORT_BIAS, allowed")
                elif unique_signal_types >= 2 or ((bare_source in STANDALONE_BYPASS_SIGNALS or _src_stripped in STANDALONE_BYPASS_SIGNALS) and _btc_mom_ok_for_bypass):
                    log(f"  ✅ [SHORT-NEUTRAL-BYPASS] {token} SHORT — 4h NEUTRAL but strong confluence ({unique_signal_types} types), allowed")
                else:
                    if not _btc_mom_ok_for_bypass:
                        log(f"  📊 [SHORT-NEUTRAL] {token} SHORT WOULD-BLOCK — 4h NEUTRAL, BTC flat, standalone bypass denied — demoted 2026-11-20, ×0.7, review 2026-12-04 (D4 Batch-1)")
                        # ── [BTC-CHOP-STANDALONE-SHADOW] CEO consult 20261106T035547Z
                        # (FLOW RECOVERY PLAN, standing delegation = CEO label = go):
                        # LOG-ONLY counterfactual for the flat-deny immediately above —
                        # records what this single-source candidate WOULD do if the deny
                        # were relaxed (registry: data/shadow_disposition.json entry
                        # btc-standalone-deny-shadow, deadline 2026-11-17).
                        # ZERO behavior change: the deny line above, the `continue`
                        # below, and every counter/state/DB untouched. Inner try/except
                        # so a missing constant or import failure can never alter flow.
                        try:
                            from hermes_constants import BTC_CHOP_STANDALONE_SHADOW as _bcss
                            if _bcss:
                                log(f"  📊 [BTC-CHOP-STANDALONE-SHADOW] {token} {direction} {source}: WOULD-PASS single-source while BTC flat (conf={conf}, regime={_regime_4h}) — counterfactual only, deny stays")
                        except Exception:
                            pass
                    else:
                        log(f"  📊 [SHORT-NEUTRAL] {token} SHORT WOULD-BLOCK — 4h regime NEUTRAL, no SHORT edge — demoted 2026-11-20, ×0.7, review 2026-12-04 (D4 Batch-1)")
                    _d4_gate_mult[(token.upper(), direction.upper())] = PENALTY_MULT
            # ── BTC Regime Alignment (CEO-approved 2026-10-08, plans/align-with-btc-regime.md) ──
            # Bullish continuum (BULL_TREND/RANGING_BULL, score>=60) bypasses the LONG-NEUTRAL
            # block. Default OFF: shadow-log the would-allow counterfactual only (non-bullish =
            # status quo, already logged by the gate). Bearish/NULL never bypass (mod #4).
            _btc_align_allow = False
            if direction.upper() == 'LONG' and _regime_4h == 'NEUTRAL':
                try:
                    from hermes_constants import BTC_REGIME_ALIGN_ENABLED, BTC_REGIME_ALIGN_MIN_SCORE
                    from continuum_context import get_btc_trend_context as _brc_get
                    _brc_ctx = _brc_get()
                    _brc_bull = bool(_brc_ctx and _brc_ctx.get('available')
                                     and _brc_ctx.get('regime') in ('BULL_TREND', 'RANGING_BULL')
                                     and (_brc_ctx.get('score') or 0.0) >= BTC_REGIME_ALIGN_MIN_SCORE)
                    if _brc_bull:
                        if BTC_REGIME_ALIGN_ENABLED:
                            _btc_align_allow = True
                            log(f"  ✅ [BTC-REGIME-ALIGN] {token} LONG — bullish BTC ({_brc_ctx['regime']}, score={_brc_ctx['score']:.0f}), LONG-NEUTRAL bypassed")
                        else:
                            log(f"  📊 [BTC-REGIME-ALIGN-SHADOW] {token} LONG — would-allow ({_brc_ctx['regime']}, score={_brc_ctx['score']:.0f}); flag OFF, existing gate applies")
                except Exception:
                    pass
            if LONG_NEUTRAL_BLOCK_ENABLED and direction.upper() == 'LONG' and _regime_4h == 'NEUTRAL' and not _btc_align_allow:
                # ── BTC POSITION CHECK (2026-10-11): chop = no trend = no LONG edge ──
                # When BTC is AT/BELOW EMA300, LONG_BIAS from 1m is noise, not trend.
                # 2026-10-11 losses: AIXBT/INJ/USELESS all LONG in chop (BTC AT EMA300),
                # all hard_max_loss/atr_sl_hit. The 1m LONG_BIAS override was letting
                # breakout signals through in conditions where breakouts reverse.
                _btc_ema_pos = None
                try:
                    import os as _ln_os
                    _ln_cont = sqlite3.connect(_ln_os.path.join(HERMES_DATA, 'continuum.db'), timeout=3)
                    try:
                        _ln_row = _ln_cont.execute(
                            "SELECT ema300_position FROM continuum_states "
                            "WHERE token='BTC' ORDER BY ts DESC LIMIT 1"
                        ).fetchone()
                    finally:
                        _ln_cont.close()
                    if _ln_row:
                        _btc_ema_pos = _ln_row[0]
                except Exception:
                    pass
                _btc_in_trend = (_btc_ema_pos == 'ABOVE')  # AT/BELOW/None = chop
                # Per-coin momentum check (computed once, used in both branches).
                # FIX 2026-10-11: GRASS +2% / CFX +3.35% blocked because BTC AT EMA300
                # despite clear individual pumps. Same _coin_momentum_ok pattern as TREND-ALIGN.
                _ln_coin_mom = False
                if not _btc_in_trend:
                    try:
                        from chop_detector import get_coin_trend_score as _ln_gcts
                        _ln_score = _ln_gcts(token)
                        if _ln_score >= 61:
                            _ln_coin_mom = True
                    except Exception:
                        pass
                    if not _ln_coin_mom:
                        try:
                            import sqlite3 as _ln_sq
                            from paths import HERMES_DATA as _ln_hd
                            _ln_conn = _ln_sq.connect(f'{_ln_hd}/candles.db', timeout=3)
                            try:
                                _ln_candles = _ln_conn.execute(
                                    "SELECT close FROM candles_15m WHERE token=? AND is_closed=1 ORDER BY ts DESC LIMIT 20",
                                    (token.upper(),)
                                ).fetchall()
                            finally:
                                _ln_conn.close()
                            if len(_ln_candles) >= 10:
                                _ln_closes = [r[0] for r in reversed(_ln_candles)]
                                _ln_vel = (_ln_closes[-1] - _ln_closes[-6]) / _ln_closes[-6] * 100 if _ln_closes[-6] > 0 else 0
                                _ln_sma = sum(_ln_closes[-20:]) / len(_ln_closes[-20:])
                                if _ln_vel > 0.3 and _ln_closes[-1] > _ln_sma:
                                    _ln_coin_mom = True
                        except Exception:
                            pass
                if _regime == 'LONG_BIAS' and _btc_in_trend:
                    log(f"  ✅ [LONG-NEUTRAL-BYPASS] {token} LONG — 4h NEUTRAL but 1m LONG_BIAS + BTC ABOVE EMA300, allowed")
                elif _regime == 'LONG_BIAS' and not _btc_in_trend:
                    if _ln_coin_mom:
                        log(f"  ✅ [LONG-NEUTRAL-CHOP-BYPASS] {token} LONG — BTC AT EMA300 but coin has own momentum, allowed")
                    else:
                        log(f"  📊 [LONG-NEUTRAL-CHOP] {token} LONG WOULD-BLOCK — 4h NEUTRAL, 1m LONG_BIAS but BTC {_btc_ema_pos or 'unknown'} EMA300 (chop, no trend) — demoted 2026-11-20, ×0.7, review 2026-12-04 (D4 Batch-1)")
                        _d4_gate_mult[(token.upper(), direction.upper())] = PENALTY_MULT
                elif unique_signal_types >= 2 or ((bare_source in STANDALONE_BYPASS_SIGNALS or _src_stripped in STANDALONE_BYPASS_SIGNALS) and _btc_mom_ok_for_bypass):
                    if _btc_in_trend or _ln_coin_mom:
                        log(f"  ✅ [LONG-NEUTRAL-BYPASS] {token} LONG — 4h NEUTRAL but strong confluence ({unique_signal_types} types) + {'BTC ABOVE EMA300' if _btc_in_trend else 'coin momentum'}, allowed")
                    else:
                        log(f"  📊 [LONG-NEUTRAL-CHOP] {token} LONG WOULD-BLOCK — confluence but BTC {_btc_ema_pos or 'unknown'} EMA300 (chop, no trend) — demoted 2026-11-20, ×0.7, review 2026-12-04 (D4 Batch-1)")
                        _d4_gate_mult[(token.upper(), direction.upper())] = PENALTY_MULT
                else:
                    # Continuum score exception (2026-10-01): 60≤score<80 + mean-reversion only
                    # Audit: n=102, 61.8% WR, +$3.96 (best bucket in dataset)
                    _cont_score_ok = False
                    try:
                        from continuum_context import get_btc_trend_context
                        _ctx = get_btc_trend_context()
                        if _ctx and _ctx.get('available'):
                            _score = _ctx.get('score', 50)
                            _cont_score_ok = (60 <= _score < 80)
                    except Exception:
                        pass
                    _is_mean_reversion = False
                    try:
                        from chop_detector import _classify_signal
                        _sig_fam = _classify_signal(signal_type)
                        _is_mean_reversion = (_sig_fam == 'MEAN_REVERSION')
                    except Exception:
                        pass
                    if _cont_score_ok and _is_mean_reversion:
                        log(f"  ✅ [LONG-NEUTRAL-CONTINUUM] {token} LONG — BTC score 60-80 + mean-reversion signal, allowed")
                        continue  # D4 Batch-1: this ✅ path fell through to the shared block `continue` below pre-demotion — behavior preserved exactly
                    elif not _btc_mom_ok_for_bypass:
                        log(f"  📊 [LONG-NEUTRAL] {token} LONG WOULD-BLOCK — 4h NEUTRAL, BTC flat, standalone bypass denied — demoted 2026-11-20, ×0.7, review 2026-12-04 (D4 Batch-1)")
                        # ── [BTC-CHOP-STANDALONE-SHADOW] LONG leg of the same flat-deny
                        # (CEO consult 20261106T035547Z): LOG-ONLY counterfactual, same
                        # contract as the SHORT leg above — deny line byte-unchanged,
                        # no counter/state/DB touched, guarded so it can never alter flow.
                        try:
                            from hermes_constants import BTC_CHOP_STANDALONE_SHADOW as _bcss_l
                            if _bcss_l:
                                log(f"  📊 [BTC-CHOP-STANDALONE-SHADOW] {token} {direction} {source}: WOULD-PASS single-source while BTC flat (conf={conf}, regime={_regime_4h}) — counterfactual only, deny stays")
                        except Exception:
                            pass
                    else:
                        log(f"  📊 [LONG-NEUTRAL] {token} LONG WOULD-BLOCK — 4h regime NEUTRAL, no LONG edge — demoted 2026-11-20, ×0.7, review 2026-12-04 (D4 Batch-1)")
                    _d4_gate_mult[(token.upper(), direction.upper())] = PENALTY_MULT
            # ── LONG-BIAS-ABOVE SHADOW (brain_auditor #364 2026-12-10) ────────
            # 30d closed LONGs: token-4h LONG_BIAS = 107T net -3.57 WR 43.9%
            # (6/6 consecutive negative ISO weeks, Fisher p=0.035 vs other LONG);
            # the ABOVE-BTC-EMA300 subset = 60T net -2.33 WR 38.3% (5/5 neg weeks
            # binom p=0.031, blocks only 12.7% of 30d LONG winners). BELOW subset
            # won (+...51.7%) so the cell is label+mean-position specific, not a
            # blanket long block. Crash-month confounder NOT ruled out (30d window
            # IS the -33% Dec crash) -> LOG-ONLY shadow, BTC_REGIME_ALIGN pattern:
            # flag False = zero behavior; flip to enforce only via CEO after a 7d
            # shadow review with same-sign hold. Registry: shadow_disposition
            # entry long-bias-above-shadow (due 2026-12-17).
            if direction.upper() == 'LONG' and _regime_4h == 'LONG_BIAS':
                try:
                    from hermes_constants import LONG_BIAS_ABOVE_SHADOW as _lba
                    if _lba:
                        _lba_ema = None
                        try:
                            import os as _lba_os, sqlite3 as _lba_sq
                            from paths import HERMES_DATA as _lba_hd
                            _lba_c = _lba_sq.connect(f'{_lba_hd}/continuum.db', timeout=3)
                            try:
                                _lba_r = _lba_c.execute(
                                    "SELECT ema300_position FROM continuum_states "
                                    "WHERE token='BTC' ORDER BY ts DESC LIMIT 1").fetchone()
                            finally:
                                _lba_c.close()
                            if _lba_r:
                                _lba_ema = _lba_r[0]
                        except Exception:
                            pass
                        if _lba_ema == 'ABOVE':
                            log(f"  📊 [LONG-BIAS-ABOVE-SHADOW] {token} LONG WOULD-BLOCK — token4h LONG_BIAS + BTC ABOVE EMA300 (30d 60T net -2.33 WR 38.3%, 5/5 neg wks) — counterfactual only, no deny")
                            # ── ENFORCE (CEO GO consult 20261217T232917Z, packet #392 4/4 bars) ──
                            # Deny mirrors the sibling blocked@approval gates at this
                            # layer (pump-chain-long-high / v3-extreme / ...): 🚫 log +
                            # _tombstone_pending + continue. Shadow line above still
                            # logs in BOTH modes; enforce OFF = this branch dead =
                            # byte-identical to pre-enforce behavior. Nested under the
                            # shadow flag: SHADOW=False disables log AND deny.
                            # Fail-open: import/query errors land in the outer
                            # except -> signal passes (already logged).
                            from hermes_constants import LONG_BIAS_ABOVE_ENFORCE as _lbe
                            if _lbe:
                                log(f"  🚫 [LONG-BIAS-ABOVE] {token} LONG blocked — token4h LONG_BIAS + BTC ABOVE EMA300 (30d 60T net -2.33 WR 38.3%, 5/5 neg wks, winner-kill 11.3% <=20%, packet #392)")
                                _tombstone_pending(token, direction, 'long-bias-above', dry)
                                continue
                except Exception:
                    pass
            # ── LONG in BTC-TRANSITIONING SHADOW (brain_auditor #367 2026-12-11) ──
            # LOG-ONLY. Zero behavior. 30d closed LONGs while BTC continuum regime
            # == TRANSITIONING (|momentum|>0.6, BTC whipping): 82T gross -$3.87
            # WR 42.7% arm 43.9% across 47 tokens vs other LONG 241T +$2.30 WR 58.1%
            # (Fisher p=0.0206); same-sign 7d/14d/30d, both split-halves, 5/5 neg ISO
            # weeks, holds ex-pump-chain+ (65T -$2.91). SHORT|TRANSITIONING is
            # neutral (50T -$0.14) = direction-specific interaction. fk 35/175=20.0%
            # (7d 16.7%) -> shadow-first, never an auto-block. Multiple-comparison
            # caveat (12-cell scan) recorded in the constants block; this branch is
            # the counterfactual that resolves it. Registry: shadow_disposition
            # entry long-btc-trans-shadow (due 2026-12-18). Revert: flag False.
            if direction.upper() == 'LONG':
                try:
                    from hermes_constants import LONG_BTC_TRANSITIONING_SHADOW as _lbt
                    if _lbt:
                        from continuum_context import get_btc_trend_context as _lbt_get
                        _lbt_ctx = _lbt_get()
                        if _lbt_ctx and _lbt_ctx.get('available') and _lbt_ctx.get('regime') == 'TRANSITIONING':
                            log(f"  📊 [LONG-BTC-TRANS-SHADOW] {token} LONG WOULD-BLOCK — BTC regime TRANSITIONING (|momentum|>0.6; 30d 82T gross -$3.87 WR 42.7% vs other LONG +$2.30/58.1%, p=0.0206, fk 20.0%) — counterfactual only, no deny")
                except Exception:
                    pass
            # ── rider HIGH-vol SHADOW (brain_auditor #380 2026-12-13) ─────────
            # LOG-ONLY. Zero behavior. 30d closed btc-pump-rider+ while ATR regime
            # == HIGH: n=27 across 25 tokens, WR 44.4%, NET -1.21 (gross -0.93,
            # fees 0.28) vs rider other-regimes NET +1.06 -> blocking flips rider
            # overall from NET -0.15 (fee victim) to NET +1.06. Same-sign 7d/14d/
            # 30d (-0.70/-0.92/-1.21), split-half same-sign (-0.30 n=6 / -0.91
            # n=21), 4/4 ISO weeks negative, Fisher p=0.0145. Arm bimodality
            # matches the book: armed 12T 100% +0.58 vs unarmed 15T 0% -1.51;
            # 11/15 losers exit hard_max_loss = chop. fk 12/57 = 21.1% MARGINALLY
            # over the 20% bar and the ~64-cell scan does not survive Bonferroni
            # -> shadow-first, never an auto-block. Validated cell EXTREME|LONG
            # (53T 77.4% +1.25) is a different regime and untouched.
            # Registry: shadow_disposition entry rider-high-vol-shadow (due
            # 2026-12-20). Revert: flag False.
            if 'btc-pump-rider' in bare_source and _vol_regime == 'HIGH':
                try:
                    from hermes_constants import RIDER_HIGH_VOL_SHADOW as _rhv
                    if _rhv:
                        log(f"  📊 [RIDER-HIGH-SHADOW] {token} LONG WOULD-BLOCK — btc-pump-rider+ in ATR HIGH (30d n=27 25tok WR 44.4% NET -1.21 vs other-regime +1.06; p=0.0145, fk 21.1%) — counterfactual only, no deny")
                except Exception:
                    pass
            # ── EXTREME/FLAT regime blocks for v3 signals ──────────────────────
            # v3 SHORT: EXTREME 42% WR, FLAT 33% WR — no edge
            # v3 LONG: EXTREME 42% WR, FLAT 33% WR — no edge
            # stale_10min-lie class (orchestrator 2026-12-19): these regime blocks
            # `continue`d without tombstone → pending rows died 'compaction_stale_10min'.
            # src-scoped per combo source (slope-filter precedent); row stays PENDING.
            if 'accel-300-v3-short' in bare_source:
                if ACCEL_300_V3_SHORT_EXTREME_BLOCK and _vol_regime == 'EXTREME':
                    log(f"  🚫 [V3-SHORT-EXTREME] {token} SHORT blocked — EXTREME vol regime, no SHORT edge (42% WR)")
                    _tombstone_pending(token, direction, 'accel300-v3-short-extreme', dry,
                                       src_contains=source or None)
                    continue
                if ACCEL_300_V3_SHORT_FLAT_BLOCK and _vol_regime == 'FLAT':
                    log(f"  🚫 [V3-SHORT-FLAT] {token} SHORT blocked — FLAT vol regime, no SHORT edge (33% WR)")
                    _tombstone_pending(token, direction, 'accel300-v3-short-flat', dry,
                                       src_contains=source or None)
                    continue
            if 'accel-300-v3-long' in bare_source:
                if ACCEL_300_V3_LONG_EXTREME_BLOCK and _vol_regime == 'EXTREME':
                    log(f"  🚫 [V3-LONG-EXTREME] {token} LONG blocked — EXTREME vol regime, no LONG edge (42% WR)")
                    _tombstone_pending(token, direction, 'accel300-v3-long-extreme', dry,
                                       src_contains=source or None)
                    continue
                if ACCEL_300_V3_LONG_FLAT_BLOCK and _vol_regime == 'FLAT':
                    log(f"  🚫 [V3-LONG-FLAT] {token} LONG blocked — FLAT vol regime, no LONG edge (33% WR)")
                    _tombstone_pending(token, direction, 'accel300-v3-long-flat', dry,
                                       src_contains=source or None)
                    continue
            # ── Original accel-300 SHORT FLAT block ─────────────────────────
            # Original SHORT: 17% WR in FLAT (1W/5L) — no edge in flat market
            if 'accel-300-' in bare_source and 'v2' not in bare_source and 'v3' not in bare_source and 'v4' not in bare_source:
                if ACCEL_300_MINUS_FLAT_BLOCK and _vol_regime == 'FLAT':
                    log(f"  🚫 [ACCEL300-SHORT-FLAT] {token} SHORT blocked — FLAT vol regime, no SHORT edge (17% WR)")
                    _tombstone_pending(token, direction, 'accel300-short-flat', dry,
                                       src_contains=source or None)
                    continue
            # ── accel-300 SHORT RECOVERY block (2026-09-24) ────────────────
            # Data: RECOVERY phase = 0% WR for accel-300 SHORT. CALM = 50%.
            # In RECOVERY, market is bouncing — SHORTing a bounce = catching falling knife.
            if 'accel-300' in bare_source and direction.upper() == 'SHORT' and _continuum_phase == 'RECOVERY':
                log(f"  🚫 [ACCEL300-SHORT-RECOVERY] {token} SHORT blocked — RECOVERY phase, no SHORT edge (0% WR)")
                _tombstone_pending(token, direction, 'accel300-short-recovery', dry,
                                   src_contains=source or None)
                continue
            # ── SHORT continuum phase filter (2026-10-01) ────────────────────
            # plans/continuum-filter-analysis.md: block SHORT when score>10 AND z!=STRONG_NEG.
            # Best SHORT state = extreme bearish (score<5, z=STRONG_NEG). Neutral/other lose.
            if direction.upper() == 'SHORT':
                try:
                    from hermes_constants import (
                        SHORT_CONTINUUM_FILTER_ENABLED,
                        SHORT_CONTINUUM_SCORE_MAX,
                        SHORT_CONTINUUM_ALLOW_Z,
                        SHORT_CONTINUUM_HYSTERESIS_MIN,
                    )
                    if SHORT_CONTINUUM_FILTER_ENABLED:
                        _sc_conn = None
                        _sc_row = None
                        try:
                            _sc_conn = sqlite3.connect(os.path.join(HERMES_DATA, 'continuum.db'), timeout=3)
                            _sc_row = _sc_conn.execute(
                                "SELECT state_score, zscore_tier FROM continuum_states "
                                "WHERE token='BTC' ORDER BY ts DESC LIMIT 1"
                            ).fetchone()
                        finally:
                            if _sc_conn:
                                try: _sc_conn.close()
                                except: pass
                        if _sc_row:
                            _sc_score = float(_sc_row[0]) if _sc_row[0] is not None else 50.0
                            _sc_z = _sc_row[1] or 'NEUTRAL'
                            if _sc_score > SHORT_CONTINUUM_SCORE_MAX and _sc_z not in SHORT_CONTINUUM_ALLOW_Z:
                                # Token-level z-score exception — DISABLED by bug_hunter (avg_z has no live writer)
                                from hermes_constants import SHORT_CONTINUUM_TOKEN_Z_ENABLED
                                _token_z_ok = False
                                if SHORT_CONTINUUM_TOKEN_Z_ENABLED:
                                    _tz_conn = None
                                    try:
                                        _tz_conn = sqlite3.connect(RUNTIME_DB, timeout=3)
                                        _tz_row = _tz_conn.execute(
                                            "SELECT avg_z, z_direction FROM momentum_cache WHERE token = ?", (token,)
                                        ).fetchone()
                                        if _tz_row and _tz_row[0] is not None:
                                            _token_z = float(_tz_row[0])
                                            if _token_z < -0.5:
                                                _token_z_ok = True
                                    except Exception:
                                        pass
                                    finally:
                                        if _tz_conn:
                                            try: _tz_conn.close()
                                            except: pass
                                if _token_z_ok:
                                    log(f"  ✅ [SHORT-CONTINUUM-TOKEN-Z] {token} SHORT allowed — BTC score={_sc_score:.1f} but token z-score < -0.5 (oversold)")
                                else:
                                    # Token-level momentum override: allow SHORT when token is dumping
                                    _coin_dumping_sc = False
                                    try:
                                        from hermes_constants import TREND_ALIGN_VELOCITY_THRESHOLD
                                        _sc_mom_conn = sqlite3.connect(CANDLES_DB, timeout=3)
                                        try:
                                            _sc_candles = _sc_mom_conn.execute(
                                                "SELECT close FROM candles_15m WHERE token=? AND is_closed=1 ORDER BY ts DESC LIMIT 20",
                                                (token.upper(),)
                                            ).fetchall()
                                        finally:
                                            _sc_mom_conn.close()
                                        if len(_sc_candles) >= 10:
                                            _sc_closes = [r[0] for r in reversed(_sc_candles)]
                                            _sc_vel = (_sc_closes[-1] - _sc_closes[-6]) / _sc_closes[-6] * 100 if _sc_closes[-6] > 0 else 0
                                            _sc_sma = sum(_sc_closes[-20:]) / len(_sc_closes[-20:])
                                            _sc_below_sma = _sc_closes[-1] < _sc_sma
                                            if _sc_vel < -TREND_ALIGN_VELOCITY_THRESHOLD and _sc_below_sma:
                                                _coin_dumping_sc = True
                                    except Exception as _sc_mom_e:
                                        log(f"  ⚠️ [SHORT-CONTINUUM] {token} momentum check failed: {_sc_mom_e}", 'WARN')
                                    if _coin_dumping_sc:
                                        log(f"  ✅ [SHORT-CONTINUUM-TOKEN-MOM] {token} SHORT allowed — BTC score={_sc_score:.1f} but token dumping (vel={_sc_vel:+.2f}%, below SMA)")
                                    else:
                                        # Fix 2 (plans/short-drought-dump-day-2026-10-05.md): hysteresis —
                                        # block only when score has been > MAX for a sustained window.
                                        # Instant threshold flaps on brief bounces (score 0→45 in 2h seen live).
                                        # Constant was committed 2026-10-06 but never wired (BUG noted 2026-10-11).
                                        _hyst_sustained = False
                                        try:
                                            from hermes_constants import SHORT_CONTINUUM_HYSTERESIS_MIN
                                            _hyst_conn = sqlite3.connect(os.path.join(HERMES_DATA, 'continuum.db'), timeout=3)
                                            try:
                                                # +90s slack covers one missed 30s write slot
                                                _hyst_rows = _hyst_conn.execute(
                                                    "SELECT ts, state_score FROM continuum_states "
                                                    "WHERE token='BTC' AND ts >= ? ORDER BY ts",
                                                    (time.time() - SHORT_CONTINUUM_HYSTERESIS_MIN * 60 - 90,)
                                                ).fetchall()
                                            finally:
                                                _hyst_conn.close()
                                            if _hyst_rows and all(
                                                r[1] is not None and r[1] > SHORT_CONTINUUM_SCORE_MAX
                                                for r in _hyst_rows
                                            ):
                                                _hyst_sustained = True
                                        except Exception:
                                            _hyst_sustained = False  # fail-open: no sustained evidence = no block
                                        if _hyst_sustained:
                                            log(f"  🚫 [SHORT-CONTINUUM] {token} SHORT blocked — BTC score={_sc_score:.1f} z={_sc_z} sustained >{SHORT_CONTINUUM_SCORE_MAX} ≥{SHORT_CONTINUUM_HYSTERESIS_MIN}min (hysteresis)")
                                            _tombstone_pending(token, direction, 'short-continuum', dry)
                                            continue
                                        else:
                                            log(f"  ✅ [SHORT-CONTINUUM-HYSTERESIS] {token} SHORT allowed — BTC score={_sc_score:.1f} >{SHORT_CONTINUUM_SCORE_MAX} but not sustained ≥{SHORT_CONTINUUM_HYSTERESIS_MIN}min (flapping bounce)")
                except Exception:
                    pass
            # ── pump-chain+ HIGH regime block ──────────────────────────────
            # 14T/7d HIGH: 35.7%WR +$0.19 (noise). EXTREME: 57.1%WR +$1.65 (edge).
            if ('pump-chain' in bare_source or 'pump_chain' in bare_source) and direction.upper() == 'LONG':
                try:
                    from hermes_constants import PUMP_CHAIN_LONG_HIGH_BLOCK_ENABLED
                    if PUMP_CHAIN_LONG_HIGH_BLOCK_ENABLED and _vol_regime == 'HIGH':
                        log(f"  🚫 [PUMP-CHAIN-HIGH] {token} LONG blocked — HIGH vol regime, no pump-chain+ LONG edge (35.7%WR)")
                        _tombstone_pending(token, direction, 'pump-chain-long-high', dry,
                                           src_contains=['pump-chain', 'pump_chain'])  # CEO label 20261030
                        continue
                except ImportError:
                    pass
            # ── pump-chain- SHORT HIGH regime block ────────────────────────
            # 14d: HIGH 5T 20%WR -$0.60, EXTREME 32T 56.3%WR +$0.66
            if ('pump-chain' in bare_source or 'pump_chain' in bare_source) and direction.upper() == 'SHORT':
                try:
                    from hermes_constants import PUMP_CHAIN_SHORT_HIGH_BLOCK_ENABLED
                    if PUMP_CHAIN_SHORT_HIGH_BLOCK_ENABLED and _vol_regime == 'HIGH':
                        log(f"  🚫 [PUMP-CHAIN-SHORT-HIGH] {token} SHORT blocked — HIGH vol, no pump-chain- SHORT edge (20%WR)")
                        _tombstone_pending(token, direction, 'pump-chain-short-high', dry,
                                           src_contains=['pump-chain', 'pump_chain'])
                        continue
                except ImportError:
                    pass
            # ── bb-bounce-short FLAT regime block (2026-10-13) ──────────
            # Regime data: HIGH 64.3% WR (28T), EXTREME 100% WR (6T), NORMAL 65.5% WR (58T).
            # FLAT = 40% WR (5T) — only bad regime. Re-enabled from auto-kill.
            if 'bb-bounce-short' in bare_source.lower().replace('_', '-'):
                try:
                    from hermes_constants import BB_BOUNCE_SHORT_FLAT_BLOCK
                    if BB_BOUNCE_SHORT_FLAT_BLOCK and _vol_regime == 'FLAT':
                        log(f"  🚫 [BB-BOUNCE-SHORT-FLAT] {token} SHORT blocked — FLAT vol regime, no edge (40% WR)")
                        _tombstone_pending(token, direction, 'bb-bounce-short-flat', dry,
                                           src_contains=['bb-bounce-short', 'bb_bounce_short'])
                        continue
                except ImportError:
                    pass
            # ── volume-breakout-long+ HIGH regime block (CEO 2026-10-10) ──
            # 30d HIGH 10T 30%WR -$0.79. EXTREME 19T 68.4% +$3.56, NORMAL 9T 66.7% +$0.31 kept.
            if 'volume-breakout' in bare_source and direction.upper() == 'LONG':
                try:
                    from hermes_constants import VOLUME_BREAKOUT_LONG_HIGH_BLOCK_ENABLED
                    if VOLUME_BREAKOUT_LONG_HIGH_BLOCK_ENABLED and _vol_regime == 'HIGH':
                        log(f"  🚫 [VOLBREAK-HIGH] {token} LONG blocked — HIGH vol, volume-breakout-long+ bleeds (30%WR)")
                        _tombstone_pending(token, direction, 'volbreak-high', dry,
                                           src_contains=['volume-breakout', 'volume_breakout'])
                        continue
                except ImportError:
                    pass
            # ── pump-chain- SHORT RSI_MIN filter ────────────────────────
            # 14d: RSI<25 = 9T 22.2%WR -$0.66 (CATASTROPHIC). RSI 45-55 = 7T 85.7%WR +$0.86 (BEST).
            # Bearish override RESTORED 2026-10-08 by T directive: 118 SHORT signals expired during dump.
            # When BTC is bearish (LEAN_BEAR + BELOW EMA), oversold = continuation, not bounce.
            if bare_source == 'pump-chain-' and direction.upper() == 'SHORT':
                try:
                    from hermes_constants import PUMP_CHAIN_SHORT_RSI_MIN
                    _rsi_val_s = row[8] if len(row) > 8 else None
                    if _rsi_val_s is not None and _rsi_val_s < PUMP_CHAIN_SHORT_RSI_MIN:
                        # CEO UNCLOG flip #1 (consult 20261022T144234Z): knife
                        # (< OVERSOLD_SHORT_RSI_MAX) dead on EVERY path — the bear override
                        # below only ever applies to [35, floor).
                        from hermes_constants import OVERSOLD_SHORT_RSI_MAX
                        if _rsi_val_s < OVERSOLD_SHORT_RSI_MAX:
                            log(f"  🚫 [PUMP-CHAIN-SHORT-RSI-MIN] {token} SHORT blocked — RSI={_rsi_val_s:.1f} < {OVERSOLD_SHORT_RSI_MAX} (knife — BANANA lesson, no bearish override ever)")
                            _tombstone_pending(token, direction, 'pump-chain-rsi-knife', dry,
                                               src_contains=['pump-chain', 'pump_chain'])
                            continue
                        # Bearish override: when BTC is bearish, allow SHORT even if RSI < min
                        _pcs_bearish_override = False
                        try:
                            import os as _pcs_os
                            import time as _pcs_time
                            _pcs_cont = sqlite3.connect(_pcs_os.path.join(HERMES_DATA, 'continuum.db'), timeout=3)
                            try:
                                _pcs_row = _pcs_cont.execute(
                                    "SELECT market_phase, linreg_direction, ema300_position, ts FROM continuum_states "
                                    "WHERE token='BTC' ORDER BY ts DESC LIMIT 1"
                                ).fetchone()
                            finally:
                                _pcs_cont.close()
                            if _pcs_row:
                                _pcs_phase, _pcs_linreg, _pcs_ema, _pcs_ts = _pcs_row
                                _pcs_age = _pcs_time.time() - (_pcs_ts or 0)
                                if _pcs_age < 600:
                                    # FIX 2026-10-09: relaxed — ema=AT is also bearish (at resistance)
                                    _pcs_bearish = (_pcs_linreg in ('LEAN_BEAR', 'BEAR'))
                                    if _pcs_bearish:
                                        _pcs_bearish_override = True
                        except Exception:
                            pass
                        if _pcs_bearish_override:
                            log(f"  ✅ [PUMP-CHAIN-SHORT-RSI-MIN] {token} SHORT bypass — RSI={_rsi_val_s:.1f} < {PUMP_CHAIN_SHORT_RSI_MIN} but BTC bearish (oversold = continuation)")
                        else:
                            log(f"  🚫 [PUMP-CHAIN-SHORT-RSI-MIN] {token} SHORT blocked — RSI={_rsi_val_s:.1f} < {PUMP_CHAIN_SHORT_RSI_MIN} (oversold SHORT)")
                            _tombstone_pending(token, direction, 'pump-chain-rsi-min', dry,
                                               src_contains=['pump-chain', 'pump_chain'])
                            continue
                except ImportError:
                    pass
            # ── pump-chain+ LONG RSI_MIN/MAX filter ─────────────────────────
            # 14d: RSI<35 = 8T 0%WR -$0.67 (ALL losers). RSI>=70 = 17T 23.5%WR -$0.58 (dead zone).
            # RSI 60-70 = 15T 60%WR +$0.72 (sweet spot preserved). MIN was wired; MAX was dead code.
            if ('pump-chain' in bare_source or 'pump_chain' in bare_source) and direction.upper() == 'LONG':
                try:
                    from hermes_constants import PUMP_CHAIN_LONG_RSI_MIN, PUMP_CHAIN_LONG_RSI_MAX
                    _rsi_val = row[8] if len(row) > 8 else None
                    if _rsi_val is not None and _rsi_val < PUMP_CHAIN_LONG_RSI_MIN:
                        log(f"  🚫 [PUMP-CHAIN-RSI-MIN] {token} LONG blocked — RSI={_rsi_val:.1f} < {PUMP_CHAIN_LONG_RSI_MIN} (oversold, 0% WR in 14d)")
                        _tombstone_pending(token, direction, 'pump-chain-rsi-min-long', dry,
                                           src_contains=['pump-chain', 'pump_chain'])  # CEO label 20261030
                        continue
                    if _rsi_val is not None and _rsi_val >= PUMP_CHAIN_LONG_RSI_MAX:
                        # FIX 2026-10-11: bull structure override — during confirmed bull
                        # (score>80 + STRONG_POS), allow RSI up to 85. Pump-chain fires
                        # AFTER the pump, so RSI is naturally high. Blocking RSI>=75 in a
                        # bull means the system never enters during pumps.
                        # FIX brain_auditor 2026-10-13: >→>= boundary. CEO band analysis
                        # puts 75 in the BLOCK band (75-80 = −$0.45/36T); > let RSI=75.0
                        # through. Exactly-75.0 pump-chain+ LONG 30d: 4T 0W −$0.49
                        # (BABY/HEMI/IMX/HYPER all hard_max_loss/flat, 0 winners blocked).
                        _pc_bull_override = False
                        try:
                            _pc_bc = sqlite3.connect(os.path.join(HERMES_DATA, 'continuum.db'), timeout=3)
                            try:
                                _pc_br = _pc_bc.execute(
                                    "SELECT state_score, zscore_tier, ts FROM continuum_states "
                                    "WHERE token='BTC' ORDER BY ts DESC LIMIT 1"
                                ).fetchone()
                            finally:
                                _pc_bc.close()
                            if _pc_br and _pc_br[2] and (time.time() - _pc_br[2]) < 600:
                                _pc_bull_override = (_pc_br[0] is not None and _pc_br[0] > 80 and _pc_br[1] == 'STRONG_POS')
                        except Exception:
                            pass
                        if _pc_bull_override and _rsi_val <= 85:
                            # Replay 20261030 (CEO label #3 → NEGATIVE/done): the "up to 85"
                            # claim was a lie — the ceiling re-killed those rows every cycle
                            # (DOT 10x 'allowed' then killed). Replay: [75,80) = 3T 0% −$0.47 →
                            # LONG-RSI-CEILING owns 75+; override's lawful band = 70→ceiling.
                            # Log text fixed; behavior unchanged.
                            log(f"  ✅ [PUMP-CHAIN-RSI-OVERRIDE] {token} LONG — RSI={_rsi_val:.1f} >= {PUMP_CHAIN_LONG_RSI_MAX} but BTC bull (score>80 STRONG_POS) — admitted past {PUMP_CHAIN_LONG_RSI_MAX}; LONG-RSI-CEILING still governs the upper bound")
                        else:
                            log(f"  🚫 [PUMP-CHAIN-RSI-MAX] {token} LONG blocked — RSI={_rsi_val:.1f} >= {PUMP_CHAIN_LONG_RSI_MAX} (overbought chase, 23.5%WR at RSI>=70/14d)")
                            _tombstone_pending(token, direction, 'pump-chain-rsi-max-long', dry,
                                               src_contains=['pump-chain', 'pump_chain'])  # CEO label 20261030: census stops lying
                            continue
                except ImportError:
                    pass
            # ── Coiled Spring regime filter ──────────────────────────────────
            # 71% WR in NORMAL, 20-40% in others — only trade NORMAL
            if 'coil-spring' in bare_source:
                try:
                    from hermes_constants import COILED_SPRING_ALLOWED_REGIMES
                    if _vol_regime not in COILED_SPRING_ALLOWED_REGIMES:
                        log(f"  🚫 [COIL-SPRING-REGIME] {token} blocked — {bare_source} not allowed in {_vol_regime} vol regime (allowed: {COILED_SPRING_ALLOWED_REGIMES})")
                        _tombstone_pending(token, direction, 'coil-spring-regime', dry,
                                           src_contains=['coil-spring', 'coil_spring'])
                        continue
                except ImportError:
                    pass
            # ── STORM CONFLUENCE WAIVER — HOISTED ABOVE THE NEUTRAL-RELAX SPLIT
            # (CEO consult 20261030T0030Z reachability fix (c), T 'All three'):
            # the block previously sat inside the `elif _neutral_relax:` else — but
            # regime_4h falls back to NEUTRAL on NULL/missing momentum_cache rows
            # (MNT/MERL NULL, HBAR/BLUR NEUTRAL), so every armed-window blockee took
            # that branch and NEVER reached the waiver (only WLD did, via its stale
            # SHORT_BIAS row). Hoisting makes the waiver reachable for all singles;
            # if it passes, pass_gate=True survives the chain (gate_msg may be
            # overwritten cosmetically by later branches — harmless).
            if not pass_gate and direction == 'SHORT' and unique_signal_types == 1:
                try:
                    from hermes_constants import (STORM_CONFLUENCE_WAIVER_SHADOW,
                                                  STORM_CONFLUENCE_WAIVER_ENFORCE)
                    if _storm_confluence_would_pass(token, direction):
                        if STORM_CONFLUENCE_WAIVER_ENFORCE:
                            pass_gate = True
                            gate_msg = 'storm waiver (rolling-60m<=-1.5%, RSI>=35, sibling gate-blocked<=30min)'
                        elif STORM_CONFLUENCE_WAIVER_SHADOW:
                            # Q4 stale-text fix (CEO 20261108T230547Z): the old line
                            # hardcoded "enforcement pending >=3-storm bar" after the
                            # 3/3 bar was already met at 22:22Z 2026-11-08. No cheap
                            # machine state exists for the bar (STORM-READINESS packets
                            # are auto_1hr LLM output, not a state file), so the text is
                            # static and states the ACTUAL ruling: shadow only,
                            # NO-CONVERT, floor is the bottleneck. Log-only.
                            log(f"  🌩️ [STORM-CONFL-WAIVER-SHADOW] {token} {direction}: WOULD-PASS "
                                f"single-type confluence (storm conditions met) — shadow only "
                                f"(ENFORCE=False); conversion ruling: NO-CONVERT 20261108T230547Z, "
                                f"floor is the bottleneck [3/3 bar MET 2026-11-08 22:22Z, no longer pending]"
                                f" [limb-ii RSI clause: STORM_MIN_RSI=35 vs registered >=45 — see registry]")
                except ImportError:
                    pass
            if not CONFLUENCE_REQUIRED:
                # CONFLUENCE_REQUIRED=False: allow single-source signals
                pass_gate = True
                gate_msg = f'single-source allowed (CONFLUENCE_REQUIRED=False)'
            # ── ichimoku LONG standalone bypass (CEO 2026-10-20) ──────────────
            # Direction-aware: only ichimoku LONG gets bypass, never SHORT.
            # Reads ICHIMOKU_LONG_BYPASS_ENABLED so auto-revert actually works.
            elif (unique_signal_types == 1
                    and 'ichimoku' in bare_source
                    and direction.upper() == 'LONG'):
                try:
                    from hermes_constants import ICHIMOKU_LONG_BYPASS_ENABLED
                    if ICHIMOKU_LONG_BYPASS_ENABLED:
                        pass_gate = True
                        gate_msg = f'ichimoku LONG bypass (CEO 2026-10-20)'
                    else:
                        gate_msg = f'single-type not in standalone bypass (ichimoku bypass disabled)'
                except ImportError:
                    gate_msg = f'single-type not in standalone bypass (ichimoku import failed)'
            elif unique_signal_types >= 2:
                pass_gate = True
                gate_msg = f'{unique_signal_types} unique types'
            elif _neutral_relax:
                # NEUTRAL regime: allow single-type standalone bypass signals only
                bare_src = re.sub(r'\d+$', '', source.rstrip('+-')) if source else ''
                if bare_src in STANDALONE_BYPASS_SIGNALS:
                    pass_gate = True
                    gate_msg = f'NEUTRAL-relax: standalone bypass ({bare_src})'
                else:
                    # Part-level bypass: check if ANY source part matches
                    _nr_part_bypass = False
                    for _nr_part in source_parts:
                        _nr_part_bare = re.sub(r'\d+$', '', _nr_part.rstrip('+-'))
                        _nr_part_stripped = _nr_part.rstrip('+-')
                        if _nr_part_bare in STANDALONE_BYPASS_SIGNALS or _nr_part_stripped in STANDALONE_BYPASS_SIGNALS:
                            _nr_part_bypass = True
                            break
                    if _nr_part_bypass:
                        pass_gate = True
                        gate_msg = f'NEUTRAL-relax: standalone part ({source})'
                    else:
                        # bug_hunter pre-flight LOW: preserve the storm-waiver's gate_msg
                        # at enforce (otherwise the PASS line prints the block reason)
                        if not pass_gate and not gate_msg:
                            gate_msg = f'single-type not in standalone bypass (regime={_regime})'
            else:
                # ── Accel-300 Standalone Bypass ───────────────────────────────────
                # Strong standalone accel-300 (no RS co-signal needed) — fire on
                # high-confidence accel-300 alone when the momentum is very strong.
                if (ACCEL_300_STANDALONE_BYPASS_ENABLED
                        and unique_signal_types == 1
                        and source.startswith('accel-300')
                        and conf >= ACCEL_300_STANDALONE_BYPASS_CONFIDENCE):
                    pass_gate = True
                    gate_msg = f'standalone accel-300 conf={conf:.0f}% >= {ACCEL_300_STANDALONE_BYPASS_CONFIDENCE}%'
                # ── Backtested Signal Bypass ──────────────────────────────────────
                # Signals with proven edge from backtesting — allow standalone.
                # Strip trailing digits (bars_since) and +/- suffixes for matching.
                elif unique_signal_types == 1 and (bare_source in STANDALONE_BYPASS_SIGNALS or _src_stripped in STANDALONE_BYPASS_SIGNALS):
                    pass_gate = True
                    gate_msg = f'backtested standalone signal ({source})'
                # ── Individual part bypass: check if ANY source part matches ──
                # Multi-source signals like 'rs-r54,rs-r56' don't match merged 'rs'
                elif unique_signal_types == 1 and source_parts:
                    _part_bypass = False
                    for _part in source_parts:
                        _part_bare = re.sub(r'\d+$', '', _part.rstrip('+-'))
                        _part_stripped = _part.rstrip('+-')
                        if _part_bare in STANDALONE_BYPASS_SIGNALS or _part_stripped in STANDALONE_BYPASS_SIGNALS:
                            _part_bypass = True
                            break
                    if _part_bypass:
                        pass_gate = True
                        gate_msg = f'backtested standalone part ({source})'
                    else:
                        # ── Temporal Confluence Bypass ──────────────────────────
                        # Repetition = evidence. If this token+direction fired
                        # N+ times in the window, the setup is persistent enough
                        # to treat as confluence. Shadow mode: log only.
                        # Spec: plans/temporal-confluence-spec.md
                        try:
                            from hermes_constants import (
                                TEMPORAL_CONFLUENCE_ENABLED, TEMPORAL_CONFLUENCE_SHADOW,
                                TEMPORAL_CONFLUENCE_WINDOW_MIN, TEMPORAL_CONFLUENCE_MIN_FIRES)
                            if TEMPORAL_CONFLUENCE_ENABLED:
                                _tc_count = _temporal_confluence_count(token, direction)
                                if _tc_count >= TEMPORAL_CONFLUENCE_MIN_FIRES:
                                    if TEMPORAL_CONFLUENCE_SHADOW:
                                        log(f"  📊 [TEMPORAL-CONFLUENCE-SHADOW] {token} {direction} — would bypass ({_tc_count} fires in {TEMPORAL_CONFLUENCE_WINDOW_MIN}min), shadow mode")
                                    else:
                                        pass_gate = True
                                        gate_msg = f'temporal confluence ({_tc_count} fires in {TEMPORAL_CONFLUENCE_WINDOW_MIN}min)'
                        except ImportError:
                            pass
                        # (storm-waiver block HOISTED above the neutral-relax split —
                        # CEO 20261030T0030Z fix (c): NEUTRAL/NULL-fallback tokens
                        # never reached it from inside this else)
                        if not pass_gate and not gate_msg:
                            gate_msg = f'single-type not in standalone bypass (regime={_regime})'
                # ── Confluence Signal Bypass ──────────────────────────────────────
                # Confluence signals (source=conf-2s, conf-3s, etc.) are already merged
                # from 2+ agreeing indicators. They represent real confluence even though
                # the source field is a single 'conf-Ns' token. Allow them through.
                elif source.startswith('conf-'):
                    pass_gate = True
                    gate_msg = f'confluence signal ({source})'
                else:
                    # ponytail: backtested standalone bypass — matches final guard (line 1162)
                    bare_src = re.sub(r'\d+$', '', source.rstrip('+-')) if source else ''
                    _src_raw = source.rstrip('+-') if source else ''
                    if bare_src in STANDALONE_BYPASS_SIGNALS or _src_raw in STANDALONE_BYPASS_SIGNALS:
                        pass_gate = True
                        gate_msg = f'backtested standalone ({source})'
                    else:
                        # bug_hunter pre-flight LOW: preserve the storm-waiver's gate_msg at enforce
                        if not pass_gate and not gate_msg:
                            gate_msg = f'only {unique_signal_types} unique types {{{source}}} — need 2+'

            # CRITICAL DEBUG: log EVERY combo before gate decision — no exceptions
            log(f"  🔎 [CONFLUENCE-DEBUG] {token} {direction}: source='{source}' parts={source_parts} count={source_count} unique_types={unique_signal_types} -> {'PASS' if pass_gate else 'BLOCK'}")

            # ── item 2: BEAR-SINGLE-SOURCE-SHADOW (CEO consult 20261103T064755Z) ──
            # Single-type SHORT dying at the need-2+ confluence gate while structure
            # is bear → log the counterfactual ONLY; pass_gate stays False.
            # polarity: ENFORCE=False => log-only shadow (zero behavior change);
            # True => pass_gate=True for this cohort (NOT shipped — bar first:
            # registry bear-single-source-shadow, flip at 2026-11-10 if simulated
            # fills n>=20, WR>=55%, net >= +$1.00). CONFLUENCE_REQUIRED untouched.
            # Bear read = _regime_4h (get_regime_4h → PG momentum_cache, the same
            # established read as A1/SHORT-NEUTRAL gates, fresh at :2953 this loop);
            # ('BEAR' is a continuum-linreg token, never a momentum_cache value).
            if not pass_gate and direction.upper() == 'SHORT' and unique_signal_types == 1:
                try:
                    from hermes_constants import (BEAR_SINGLE_SOURCE_SHORT_SHADOW,
                                                  BEAR_SINGLE_SOURCE_SHORT_ENFORCE)
                    if _regime_4h in ('SHORT_BIAS', 'BEAR'):
                        if BEAR_SINGLE_SOURCE_SHORT_ENFORCE:
                            pass_gate = True  # not shipped (ENFORCE=False today)
                            gate_msg = f'bear single-source SHORT bypass ({_regime_4h})'
                        elif BEAR_SINGLE_SOURCE_SHORT_SHADOW:
                            log(f"  👁️ [BEAR-SINGLE-SOURCE-SHADOW] {token} {direction} WOULD-PASS — source={source} conf={conf} regime_4h={_regime_4h} single-type need-2+ (pass_gate stays False, ENFORCE=False)")
                except Exception:
                    pass  # shadow must never alter the gate

            if not pass_gate:
                # 2026-10-09 D4 (CEO GO): literal BLOCKED + token + dir on every
                # block line — gate census must never depend on substring-grep
                # archaeology again (v1 audit dropped 36% of block volume).
                log(f"  🔒 [CONFLUENCE-GATE-BLOCK] {token} {direction} BLOCKED — {gate_msg}")
                # src scoping (orchestrator 2026-12-17): unscoped stamp killed
                # multi-component siblings of the single-type entry (5 live rows)
                _tombstone_pending(token, direction, f'confluence: {gate_msg}', dry,
                                   src_contains=source or None)
                continue

            # ── DRIFT-A enforcement (2026-10-06): bypass must respect vol-gate 0.0 ──
            # Vol gate SIGNAL_TYPE_OVERRIDES marks dead habitats as 0.0 — mtf-regime-trend-
            # NORMAL/HIGH/EXTREME, bb-squeeze EXTREME, pump-chain+ NORMAL/HIGH, accel-300- HIGH.
            # STANDALONE_BYPASS previously set pass_gate=True without consulting them
            # (combined_mult from _score_signal is a different function — out of scope).
            # ONLY explicit per-signal 0.0 overrides: family-fallback 0.0s are sometimes stale
            # (volume-breakout-long NORMAL family=0.0 but DB 30d 66.7%WR +$0.31 — bypass correctly ignored it).
            # Single-source only: confluence (2+ types) lets scoring handle mult.
            # Fail-open: import/vol-gate error must not block trades.
            if pass_gate and unique_signal_types == 1:
                try:
                    from volatility_gate_v2 import _get_signal_type_mult
                    # RC1 (CEO-APPROVED-TO-FLIP 20261029T1930Z): evaluate the override
                    # on the POST-FADE source form for contrarian-live entries — the
                    # stored '-' sign keyed a 0.0 that killed the profitable direction
                    # (fade-LONG EXTREME 67.3% n=226) along with the bleeding SHORT.
                    _bypass_eff_src = _fade_effective_source(source, regime=_vol_regime)  # EXTREME-bounded (review LOW-1)
                    _bypass_sig_mult = _get_signal_type_mult(_bypass_eff_src, _vol_regime, source=_bypass_eff_src or '')
                    # ── item 3: VOLGATE-SHORT-EXEMPT-SHADOW (CEO consult 20261103T064755Z) ──
                    # SHORT blocked by a vol-gate 0.0 override (operative key
                    # ('EXTREME','pump-chain-') in volatility_gate_v2 SIGNAL_TYPE_OVERRIDES)
                    # while structure is bear → log the counterfactual ONLY; no
                    # multiplier change.
                    # polarity: ENFORCE=False => log-only shadow (zero behavior change);
                    # True => skip the 0.0 block for this cohort (NOT shipped — bar first:
                    # registry volgate-short-exempt-shadow, 14d n>=100 token-day fwd
                    # >= +0.15 & 2/3 positive days, deadline 2026-11-17). Evidence
                    # CONFLICT: fwd +0.265 n=129 dedup vs realized prior 141T 43.3%
                    # -$0.42 — hence shadow only. Bear read = _regime_4h (get_regime_4h,
                    # same established read as item 2/A1, fresh at :2953 this loop).
                    _vgex_exempt = False
                    if _bypass_sig_mult == 0.0 and direction.upper() == 'SHORT':
                        try:
                            from hermes_constants import (VOL_GATE_SHORT_EXEMPT_SHADOW,
                                                          VOL_GATE_SHORT_EXEMPT_ENFORCE)
                            if _regime_4h in ('SHORT_BIAS', 'BEAR'):
                                if VOL_GATE_SHORT_EXEMPT_ENFORCE:
                                    _vgex_exempt = True  # not shipped (ENFORCE=False today)
                                    log(f"  ✅ [VOLGATE-SHORT-EXEMPT] {token} {direction}: vol-gate 0.0 exempt — {_regime_4h} bear structure ('{source}' in {_vol_regime})")
                                elif VOL_GATE_SHORT_EXEMPT_SHADOW:
                                    log(f"  👁️ [VOLGATE-SHORT-EXEMPT-SHADOW] {token} {direction} WOULD-PASS — vol-gate 0.0 for '{source}' in {_vol_regime}, regime_4h={_regime_4h} (block stays, ENFORCE=False)")
                        except Exception:
                            pass  # shadow must never alter the gate
                    if _bypass_sig_mult == 0.0 and not _vgex_exempt:
                        log(f"  🚫 [VOL-GATE-BYPASS] {token} {direction} BLOCKED — bypass denied, vol gate override=0.0 for '{source}' in {_vol_regime}"
                            + (f" (post-fade '{_bypass_eff_src}' also 0.0)" if _bypass_eff_src != source else ""))
                        _tombstone_pending(token, direction, 'vol-gate-override-0.0', dry,
                                           src_contains=source)
                        continue
                    if _bypass_eff_src != source:
                        log(f"  🎭 [FADE-EFFECTIVE-SOURCE] {token} {direction}: vol-gate override evaluated "
                            f"'{_bypass_eff_src}' (post-fade LONG form) instead of stored '{source}' — RC1 CEO-approved")
                except Exception:
                    pass  # fail-open

            # ── Contrarian flip: trend_momentum_near_sma ────────────────────────
            # This signal is consistently wrong — LONG loses, SHORT wins.
            # Flip: LONG→SHORT, SHORT→LONG
            if source.rstrip('+-') == 'trend_momentum_near_sma':
                row = list(row)
                original_dir = row[1]
                row[1] = 'SHORT' if direction.upper() == 'LONG' else 'LONG'
                direction = row[1]
                log(f"  🔄 [CONTRARIAN-FLIP] {token}: {original_dir}→{direction} (trend_momentum_near_sma always wrong)")
                row = tuple(row)

            signals.append(row)
            log(f"  ✅ [CONFLUENCE-GATE-PASS] {token} {direction}: {{{source}}} ({gate_msg})")
            # ── ichimoku LONG shadow logging (CEO 2026-10-20) ──────────────
            # Shadow-log what WOULD have blocked this loosened LONG trade.
            # Fires AFTER gate evaluation so we know the bypass was actually used.
            if 'ichimoku' in gate_msg and direction.upper() == 'LONG':
                try:
                    from hermes_constants import ICHIMOKU_LONG_BYPASS_SHADOW
                    if ICHIMOKU_LONG_BYPASS_SHADOW:
                        _shadow_reasons = []
                        if _vol_regime in ('HIGH', 'EXTREME'):
                            _shadow_reasons.append(f'vol={_vol_regime}')
                        if _regime_4h == 'NEUTRAL':
                            _shadow_reasons.append('4h=NEUTRAL')
                        if _shadow_reasons:
                            log(f"  👁️ [ICHIMOKU-LONG-SHADOW] {token} LONG bypass used — would have been blocked by: {', '.join(_shadow_reasons)}")
                        else:
                            log(f"  👁️ [ICHIMOKU-LONG-SHADOW] {token} LONG bypass used — no other gates would have blocked")
                except ImportError:
                    pass

        log(f"Pre-filter: {len(signals)} signals passed safety filters")
        if verbose and signals:
            for s in signals[:5]:
                log(f"  [{s[0]} {s[1]} conf={s[3]} src={s[4]}]")

        if not signals:
            log("No signals after pre-filter — hotset_final will be empty, merge step will preserve prev_hotset")
            # NOTE: Do NOT return here — Step 12 merge logic must still run to preserve prev_hotset

        # ── Step 3: Load speed data ────────────────────────────────────────────
        # speed_tracker.py writes to token_speeds DB every ~1 min.
        # signal_compactor reads from there (DB fallback below) — speed_cache.json
        # is optional and deprecated; no warning if missing.
        speed_cache = {}
        if os.path.exists(SPEED_CACHE_FILE):
            try:
                with open(SPEED_CACHE_FILE) as f:
                    speed_cache = json.load(f)
                log(f"Speed cache: {len(speed_cache)} tokens")
            except Exception as e:
                log(f"Speed cache load failed: {e} — using DB fallback", 'WARN')

        # Fallback: load from token_speeds DB table for any missing tokens
        try:
            _conn = sqlite3.connect(RUNTIME_DB)
            _cur = _conn.cursor()
            _cur.execute("SELECT token, speed_percentile, momentum_score, wave_phase, is_overextended, price_acceleration, price_change_30m FROM token_speeds")
            for _row in _cur.fetchall():
                _tok, _sp, _mom, _wave, _over, _accel, _chg30 = _row
                if _tok.upper() not in speed_cache:
                    speed_cache[_tok.upper()] = {
                        'speed_percentile': _sp or 50.0,
                        'momentum_score': _mom or 50.0,
                        'wave_phase': _wave or 'neutral',
                        'is_overextended': bool(_over),
                        'price_acceleration': _accel or 0.0,
                        'price_change_30m': _chg30 or 0.0,
                    }
            _conn.close()
        except Exception as e:
            log(f"Speed DB fallback failed: {e} — using defaults", 'WARN')

        # ── Pre-compute BTC continuum context (once per compaction run) ──
        # Avoids N duplicate DB queries when scoring N signals
        _btc_ctx_cached = {}
        try:
            from continuum_context import get_btc_trend_context
            _btc_ctx_cached = get_btc_trend_context()
        except Exception:
            pass

        # ── Step 4: Regime cache ────────────────────────────────────────────────
        unique_tokens = list({s[0].upper() for s in signals})
        prev_hotset = {}
        prev_hotset_by_combo = {}  # combo_key -> entry for rounds lookup
        if os.path.exists(HOTSET_FILE):
            try:
                with open(HOTSET_FILE) as f:
                    data = json.load(f)
                    for s in data.get('hotset', []):
                        # Back-fill final_confidence for entries from older compaction runs
                        if 'final_confidence' not in s:
                            s['final_confidence'] = s.get('confidence', 50)
                        prev_hotset[f"{s['token']}:{s['direction']}"] = s
                        # Build combo_key -> entry lookup for rounds tracking
                        ck = s.get('combo_key')
                        if ck:
                            prev_hotset_by_combo[ck] = s
                log(f"Previous hotset: {len(prev_hotset)} entries, {len(prev_hotset_by_combo)} with combo_key")
            except Exception as e:
                log(f"Could not load previous hotset: {e}", 'WARN')

        # Close DB connection after all queries in the critical section are done.
        # Moved here from above Step 2 (was closing before Step 5 ran, breaking Issue #1 fix).
        conn.close()

        # ── Step 5: Score each signal (with opposing signal penalty) ─────────────
        # combo_key is at index 10 (added to GROUP BY query above)
        scored = []
        for row in signals:
            token, direction, stype, conf, source, created = row[0], row[1], row[2], row[3], row[4], row[5]
            cr = row[13] or 0  # compact_rounds column (index 13)
            combo_key = row[16] if len(row) > 16 else None  # combo_key (index 16)

            # Compute age of signal in minutes
            try:
                created_t = datetime.strptime(created, '%Y-%m-%d %H:%M:%S')
                age_m = (datetime.now() - created_t).total_seconds() / 60
            except Exception:
                age_m = 999

            regime, regime_conf = get_regime_1m(token)
            speed_data = speed_cache.get(token.upper(), {})
            source_parts = [p.strip() for p in (source or '').split(',') if p.strip()]
            # ── DISABLED-COMPONENT GUARD (scoring loop) ───────────────────────────
            if any(is_component_disabled(p) for p in source_parts):
                continue  # skip stale signal with disabled component
            # ── Per-token vol_regime (FIX 2026-10-04: was stale from pre-filter) ──
            # Bug: _vol_regime was computed per-token in pre-filter loop but scoring
            # loop used the leftover value from the last pre-filtered token.
            _atr_score = _atr_cache.get(token.upper(), (None,))[0]
            if _atr_score is None:
                try:
                    _atr_score = _get_atr_pct(token)
                    if _atr_score is not _atr_cache.get(token.upper(), (None,))[0]:
                        _atr_cache[token.upper()] = (_atr_score, time.time())
                except Exception:
                    pass
            _vol_regime_score = _classify_volatility(_atr_score) if _atr_score is not None else 'NORMAL'
            # ── Confluence gate (2+ unique signal types) ──────────────────────────
            # Handled at line 573-608 (pre-filter). No per-signal-type hard requirements here.
            # Previously had a hard RS requirement — removed 2026-08-06 because:
            # 1. The confluence gate already requires 2+ unique types
            # 2. Requiring RS specifically blocked valid combos (e.g. bb_bounce+tl_break)
            # ── Trend purity bonus: major confidence boost when present ──────────
            has_trend_purity = ('trend_purity+' in source_parts or 'trend_purity-' in source_parts)
            tp_bonus_mult = 1.50 if has_trend_purity else 1.0
            base_score = _score_signal(
                token=token,
                direction=direction.upper(),
                conf=conf,
                source=source or '',
                signal_type=stype or '',
                age_m=age_m,
                compact_rounds=cr,
                regime=regime,
                regime_conf=regime_conf,
                speed_data=speed_data,
                _btc_ctx_cached=_btc_ctx_cached,
                _vol_regime=_vol_regime_score,  # FIX: per-token, not stale from pre-filter
                dry=dry,  # A4: tombstone writes must respect the dry run (threaded from run_compaction)
            )

            # Opposing signal penalty: check if opposing direction is firing for this token
            opp_penalty = _get_opposing_penalty(RUNTIME_DB, token, direction)
            score = base_score * opp_penalty
            # CEO D4 Batch-1 2026-11-20: ×0.7 for demoted gates — applied to the
            # ranking score alongside the other multipliers; stored `conf` untouched.
            _d4_mult = _d4_gate_mult.get((token.upper(), direction.upper()))
            if _d4_mult:
                _score_pre_d4 = score
                score = score * _d4_mult
                log(f"  📉 [D4-SCORE-PENALTY] {token} {direction}: score {_score_pre_d4:.2f}→{score:.2f} (×{_d4_mult} D4 Batch-1 demoted gate)")

            if verbose:
                log(f"  Score {token} {direction}: conf={conf} age_m={age_m:.2f} cr={cr} "
                    f"regime={regime} speed={speed_data.get('speed_percentile','?')} "
                    f"→ score={score:.2f}")

            if score <= 0:
                if verbose:
                    log(f"  SCORE-ZERO skip {token} {direction}: age_m={age_m:.2f}")
                continue

            # FIX (2026-04-23): Use signal-source-specific cooldown check.
            # The blanket get_cooldown(token, direction) checks ALL cooldowns for a
            # token+direction — including cooldowns set by individual signal generators
            # (gap300, ma_cross_5m, zscore_momentum) for signals that never passed the
            # confluence gate. This caused all 230 PostgreSQL cooldowns to block all
            # multi-source signals, leaving hot-set.json empty.
            #
            # Instead, check only loss_cooldowns.json (guardian's authoritative
            # loss-cooldown) — which tracks actual losing trades. The 230 PostgreSQL
            # cooldowns are signal-generator cooldowns that should NOT block confluence
            # signals from other generators.
            from signal_schema import _is_loss_cooldown_active
            if _is_loss_cooldown_active(token, direction):
                # ── TVS Cooldown Override ──────────────────────────────────────
                # Override cooldown if thesis was validated and setup improved
                _tvs_override = False
                try:
                    from hermes_constants import (
                        TVS_ENABLED, TVS_COOLDOWN_OVERRIDE, TVS_COOLDOWN_OVERRIDE_MAX,
                        TVS_COOLDOWN_OVERRIDE_WINDOW, TVS_SETUP_IMPROVEMENT_THRESHOLD,
                        TVS_MIN_CONFIDENCE_FOR_OVERRIDE,
                    )
                    if TVS_ENABLED and TVS_COOLDOWN_OVERRIDE:
                        if conf and conf >= TVS_MIN_CONFIDENCE_FOR_OVERRIDE:
                            # Check thesis history
                            _tvs_conn2 = None
                            try:
                                from signal_schema import _runtime, _get_conn
                                _tvs_conn2 = _get_conn(_runtime())
                                _tvs_c2 = _tvs_conn2.cursor()
                                _tvs_c2.execute("""
                                    SELECT thesis_validated, thesis_mfe FROM signal_outcomes
                                    WHERE token = ? AND direction = ? AND signal_type = ? AND thesis_validated IS NOT NULL
                                    ORDER BY created_at DESC LIMIT ?
                                """, (token.upper(), direction.upper(), signal_type, TVS_LOOKBACK_TRADES))
                                _tvs_rows2 = _tvs_c2.fetchall()
                                if _tvs_rows2 and len(_tvs_rows2) >= 2:
                                    _tvs_validated2 = sum(1 for r in _tvs_rows2 if r[0] == 1)
                                    _tvs_pct2 = _tvs_validated2 / len(_tvs_rows2)
                                    if _tvs_pct2 > 0.5:
                                        # Check setup improvement
                                        _prev_price = None
                                        _tvs_c2.execute("""
                                            SELECT entry_price, signal_rsi_14 FROM trades
                                            WHERE token = ? AND direction = ? AND status = 'closed'
                                            ORDER BY close_time DESC LIMIT 1
                                        """, (token.upper(), direction.upper()))
                                        _prev_row = _tvs_c2.fetchone()
                                        if _prev_row:
                                            _prev_price = _prev_row[0]
                                        if _prev_price and current_price:
                                            _improvements = 0
                                            # 1. Price moved in predicted direction
                                            if (direction.upper() == 'SHORT' and current_price < _prev_price) or \
                                               (direction.upper() == 'LONG' and current_price > _prev_price):
                                                _improvements += 1
                                            # 2. Volatility regime aligned (EXTREME or HIGH)
                                            try:
                                                from volatility_gate_v2 import classify_volatility, get_atr_pct as _tv_get_atr
                                                _tv_atr = _tv_get_atr(token)
                                                if _tv_atr is not None:
                                                    _tv_vr = classify_volatility(_tv_atr)
                                                    if _tv_vr in ('EXTREME', 'HIGH'):
                                                        _improvements += 1
                                            except Exception:
                                                pass
                                            # 3. Need 2+ improvements to override cooldown
                                            if _improvements >= 2:
                                                _tvs_override = True
                            except Exception:
                                pass
                            finally:
                                if _tvs_conn2:
                                    try: _tvs_conn2.close()
                                    except: pass
                except ImportError:
                    pass
                
                if _tvs_override:
                    if _can_override_cooldown(token, direction):
                        log(f"  ✅ [TVS-OVERRIDE] {token} {direction}: cooldown overridden (thesis validated, setup improved)")
                    else:
                        log(f"  🚫 [TVS-OVERRIDE-BLOCKED] {token} {direction}: max overrides reached for this token")
                        _tvs_override = False
                
                if not _tvs_override:
                    if verbose:
                        log(f"  LOSS-COOLDOWN skip {token} {direction}")
                    continue

            scored.append({
                'row': row,
                'score': score,
                'age_m': age_m,
                'regime': regime,
                'regime_conf': regime_conf,
                'speed_data': speed_data,
                'combo_key': combo_key,
                'tp_bonus_mult': tp_bonus_mult,   # 1.5 if trend_purity present, else 1.0
            })

        # ── Step 7: Rank and select top 10 ──────────────────────────────────────
        # Apply trend_purity bonus multiplier to score for ranking purposes.
        for s in scored:
            s['score'] = s['score'] * s.get('tp_bonus_mult', 1.0)
        scored.sort(key=lambda x: x['score'], reverse=True)
        top_signals = scored[:10]

        # ── Step 7b: Cross-direction conflict resolution ─────────────────────────
        # If both LONG and SHORT for the same token are in top 10:
        #   - Winner (higher score): APPROVED, 15% score penalty applied for ranking
        #   - Loser (lower score): stays in list, back to PENDING at Step 13
        # Penalty on winner preserves conflict signal info while letting the opposing
        # direction rank higher in future cycles when conflict resolves.
        by_token = {}
        for s in top_signals:
            tok = s['row'][0]
            direction = s['row'][1]
            conf = s['score']
            if tok not in by_token:
                by_token[tok] = []
            by_token[tok].append((direction, conf, s))

        conflict_loser_signals = []
        for tok, entries in by_token.items():
            dirs = [e[0] for e in entries]
            if 'LONG' in dirs and 'SHORT' in dirs:
                entries.sort(key=lambda x: x[1], reverse=True)  # highest score first
                winner_dir, winner_conf, winner_s = entries[0]
                loser_dir, loser_conf, loser_s = entries[1]
                log(f"  ⚔️  [CROSS-DIR CONFLICT] {tok}: winner={winner_dir}({winner_conf:.1f}) loser={loser_dir}({loser_conf:.1f}) → winner -15% penalty, loser → PENDING")
                # Apply 15% penalty to winner's score for ranking purposes
                winner_s['score'] = winner_conf * 0.85
                conflict_loser_signals.append(loser_s)

        # Re-sort with penalized winner scores, then remove losers from active list
        # FIX 2026-09-02: Keep losers in recovery list — if winner gets killed by
        # spike filter or other hotset_final filters, the loser gets a second chance.
        top_signals.sort(key=lambda x: x['score'], reverse=True)
        conflict_loser_recovery = list(conflict_loser_signals)  # backup for rescue
        top_signals = [s for s in top_signals if s not in conflict_loser_signals]

        # ── Step 8: Deduplicate by token+direction ─────────────────────────────
        seen = set()
        unique_top_signals = []
        for s in top_signals:
            key = f"{s['row'][0]}:{s['row'][1]}"
            if key not in seen:
                seen.add(key)
                unique_top_signals.append(s)

        # ── Step 9: Build hot-set entries with new rounds model ───────────────────
        # NEW MODEL (2026-04-26):
        # - rounds = consecutive cycles identical combo fired together
        # - combo_key (token:direction:sorted-sources) identifies the combo
        # - Look up combo_key in prev_hotset_by_combo → rounds = prev_rounds + 1
        # - If not found → rounds = 1 (new combo)
        # - Staleness computed from MAX(created_at) of combo's sources
        hotset_entries = []
        for s in unique_top_signals:
            row = s['row']
            token, direction, stype, conf, source = row[0], row[1], row[2], row[3], row[4]
            cr = row[13] or 0  # compact_rounds (PENDING failure count — not used for rounds)
            combo_key = s.get('combo_key')  # from scored dict
            spd = s['speed_data']

            # Rounds: look up combo_key in previous hot-set
            # rounds = prev_rounds + 1 only if combo fired this cycle (DB entry exists)
            # rounds stays the same if just being preserved from previous hot-set
            prev_entry = prev_hotset_by_combo.get(combo_key) if combo_key else None
            if prev_entry:
                rounds = prev_entry.get('rounds', 0) + 1
            else:
                rounds = 1  # New combo

            # Staleness: max(0, 1 - age_min * 0.2) where age_min is from entry_origin_ts.
            # For new combos entering hot-set: entry_origin_ts = now → staleness = 1.0 (fresh).
            # For preserved combos re-entering: entry_origin_ts carries forward from when
            # the combo first entered hot-set — preserving continuous staleness timeline.
            # This means a combo that survived 3 cycles has staleness computed from its
            # original entry, not from when it most recently fired. Age from DB created_at
            # is only used for score weighting in _score_signal (age_m parameter).
            #
            # FIX (2026-09-04): When prev_entry is None (entry dropped from hotset, new signal
            # fires), carry forward entry_origin_ts from the DB signal's created_at instead of
            # resetting to time.time(). This prevents the zombie loop where:
            # 1. Signal drops (staleness=0) → removed from preserve
            # 2. New PENDING signal fires → DB path picks it up
            # 3. entry_origin_ts = time.time() → staleness resets to 1.0
            # 4. Signal re-enters hotset → cycle repeats indefinitely
            # With this fix, entry_origin_ts reflects the original signal creation time,
            # preventing staleness resets on re-entry.
            if prev_entry:
                prev_origin_ts = prev_entry.get('entry_origin_ts')
                if isinstance(prev_origin_ts, (int, float)) and prev_origin_ts > 0:
                    entry_origin_ts = prev_origin_ts
                else:
                    entry_origin_ts = time.time()
            else:
                # Try to carry forward from DB signal's created_at
                try:
                    _db_created = row[5]  # created_at is at index 5 in the SELECT
                    if _db_created:
                        import datetime as _dt
                        _ts = _dt.datetime.strptime(_db_created, '%Y-%m-%d %H:%M:%S')
                        _ts = _ts.replace(tzinfo=_dt.timezone.utc)
                        entry_origin_ts = _ts.timestamp()
                    else:
                        entry_origin_ts = time.time()
                except Exception:
                    entry_origin_ts = time.time()
            age_from_entry = (time.time() - entry_origin_ts) / 60.0
            staleness = max(0.0, 1.0 - (age_from_entry * 0.2))

            # ponytail: volume_spike computed inline from BTC 1m candles.
            # _compute_volume_spike exists in btc_crash_filter but importing it
            # would pull in hermes_constants deps at module level. Inline = simpler.
            _volume_spike = 0.0
            try:
                _vol_sql_conn = sqlite3.connect('/root/.hermes/data/candles.db', timeout=3)
                try:
                    _vol_cur = _vol_sql_conn.cursor()
                    _vol_cur.execute("SELECT volume FROM candles_1m WHERE token='BTC' ORDER BY ts DESC LIMIT 21")
                    _vols = [r[0] for r in _vol_cur.fetchall()]
                    if len(_vols) >= 11:
                        _avg_vol = sum(_vols[1:]) / len(_vols[1:])
                        _volume_spike = round(_vols[0] / _avg_vol, 2) if _avg_vol > 0 else 0.0
                finally:
                    try: _vol_sql_conn.close()
                    except: pass
            except Exception:
                pass

            # AI-TRADER+ EXTREME LONG conf-demote SHADOW (brain_auditor 2026-10-18).
            # Zero-behavior: logs would-demote conf to metadata for Oct 19 re-eval.
            _ai_xlm_shadow = False
            _ai_xlm_demoted = None
            try:
                from hermes_constants import (
                    AI_TRADER_EXTREME_LONG_SHADOW_ENABLED,
                    AI_TRADER_EXTREME_LONG_SHADOW_MULT,
                )
                if (AI_TRADER_EXTREME_LONG_SHADOW_ENABLED
                        and 'ai-trader+' in (source or '')
                        and direction.upper() == 'LONG'
                        and _vol_regime == 'EXTREME'):
                    _ai_xlm_shadow = True
                    _ai_xlm_demoted = round(conf * AI_TRADER_EXTREME_LONG_SHADOW_MULT, 1)
                    log(f"  👁️ [AI-XLM-SHADOW] {token} ai-trader+ EXTREME LONG: conf {conf:.0f}→{_ai_xlm_demoted:.0f} (shadow, no behavior)")
            except ImportError:
                pass

            hotset_entries.append({
                'token': token,
                'direction': direction.upper(),
                'confidence': conf,
                'final_confidence': conf,  # decider_run reads this field
                'ai_xlm_shadow': _ai_xlm_shadow,
                'ai_xlm_shadow_demoted_conf': _ai_xlm_demoted,
                'penalty_product': _penalty_product_tracker.get((token.upper(), direction.upper()), 1.0),
                'volume_spike': _volume_spike,  # BTC 1m volume spike ratio
                'source': source,
                'signal_type': stype,
                'z_score': row[7] or 0,  # z_score column (index 7)
                'combo_key': combo_key,
                'rounds': rounds,  # replaces survival_round (no +1 offset)
                'staleness': staleness,
                'compact_rounds': cr,  # PENDING failure count (kept for DB tracking)
                'survival_round': rounds,  # backward compat — same as rounds
                'survival_score': rounds * 0.5,  # kept for backward compat
                'age_m': s['age_m'],
                'regime': s.get('regime', 'NEUTRAL'),       # 15m regime from signal_compactor
                'regime_conf': s.get('regime_conf', 0),     # 15m regime confidence
                'wave_phase': spd.get('wave_phase', 'neutral'),
                'is_overextended': spd.get('is_overextended', False),
                'price_acceleration': spd.get('price_acceleration', 0.0),
                'price_change_30m': spd.get('price_change_30m', 0.0),
                'momentum_score': spd.get('momentum_score', 50.0),
                'speed_percentile': spd.get('speed_percentile', 50.0),
                'score': s['score'],
                'tp_bonus_mult': s.get('tp_bonus_mult', 1.0),  # 1.5 if trend_purity present
                'entry_origin_ts': entry_origin_ts,  # carried forward if combo existed, else now
                # JSONB catch-all: all signal indicator values at entry time (future-proof)
                'signal_metadata': row[15] if len(row) > 15 else None,
                'rsi_14': row[8] if len(row) > 8 else None,
                'macd_hist': row[9] if len(row) > 9 else None,
                'momentum_state': row[12] if len(row) > 12 else None,
            })

        # ── Step 10: Build reason strings ───────────────────────────────────────
        for entry in hotset_entries:
            spd = entry
            entry['reason'] = (
                f"deterministic score={entry['score']:.1f} "
                f"rounds={entry['survival_round']} "
                f"wave={spd.get('wave_phase','unknown')} "
                f"momentum={spd.get('momentum_score','?')} "
                f"speed={spd.get('speed_percentile','?')} "
                f"overextended={spd.get('is_overextended',False)}"
            )

        # ── Step 11 (pre): Get tokens with open positions ─────────────────────────
        open_tokens = _get_open_tokens()
        if open_tokens:
            log(f"[OPEN-POS-FILTER] Tokens with open positions: {sorted(open_tokens)}")

        # ── Step 11: Safety filters on entries ─────────────────────────────────
        hotset_final = []
        for entry in hotset_entries:
            tkn = entry['token']
            direction = entry['direction']
            src = entry.get('source', '')

            # bug_hunter 2026-10-31: central helper (Option D jup_yolo_mirrored
            # SHORT exemption — src carries the source).
            from directional_block import is_directional_blocked, directional_block_reason
            if is_directional_blocked(tkn, direction, src):
                log(f"  🚫 [HOTSET-FILTER] {tkn}: {direction} blocked — {directional_block_reason(tkn, direction)}")
                _tombstone_pending(tkn, direction, 'directional-block', dry,
                                   src_contains=src or None)
                continue
            if is_solana_only(tkn):
                log(f"  🚫 [HOTSET-FILTER] {tkn}: blocked — Solana-only")
                _tombstone_pending(tkn, direction, 'solana-only', dry,
                                   src_contains=src or None)
                continue
            if is_delisted(tkn):
                log(f"  🚫 [HOTSET-FILTER] {tkn}: blocked — delisted")
                _tombstone_pending(tkn, direction, 'delisted', dry,
                                   src_contains=src or None)
                continue
            # ── Global spike filter: block SHORT after recent bullish 5m candle ──
            # Prevents entering SHORT at spike highs (TIA/CFX/IO pattern)
            # EXEMPTION: Skip in downtrends (linreg BEAR) — green candles are normal pullbacks (2026-09-23)
            from hermes_constants import SPIKE_FILTER_ENABLED, SPIKE_FILTER_5M_THRESHOLD, SPIKE_FILTER_RSI_THRESHOLD, SHORT_VEL_FILTER_ENABLED, SHORT_VEL_FILTER_VEL_THRESHOLD, SHORT_VEL_FILTER_GREEN_THRESHOLD, SHORT_RSI_FLOOR, SHORT_RSI_HARD_FLOOR, SHORT_RSI_CEILING, SHORT_BB_DEAD_ZONE_MIN, SHORT_BB_DEAD_ZONE_MAX, SHORT_BB_DEAD_ZONE2_MIN, SHORT_BB_DEAD_ZONE2_MAX, LONG_RSI_FLOOR, LONG_RSI_CEILING, LONG_RSI_SWEET_SPOT_MIN, LONG_RSI_SWEET_SPOT_MAX, LONG_RSI_SWEET_SPOT_BOOST, LONG_MIDBAND_RSI_MIN, LONG_MIDBAND_RSI_MAX, LONG_MIDBAND_NON_EXTREME_BLOCK, LONG_HIGH_OVERBOUGHT_RSI_MIN, LONG_HIGH_OVERBOUGHT_BLOCK, BTC_PUMP_RIDER_LONG_HIGH_SHADOW
            if direction == 'SHORT' and SPIKE_FILTER_ENABLED:
                # Skip spike filter in downtrends — green candles are pullbacks, not reversals
                _skip_spike = False
                _cont_sf = None
                try:
                    import os as _sf_os
                    _cont_sf = sqlite3.connect(_sf_os.path.join(HERMES_DATA, 'continuum.db'), timeout=3)
                    _cont_row_sf = _cont_sf.execute(
                        "SELECT market_phase, linreg_direction, ema300_position "
                        "FROM continuum_states WHERE token='BTC' ORDER BY ts DESC LIMIT 1"
                    ).fetchone()
                    if _cont_row_sf:
                        _sf_phase, _sf_linreg, _sf_ema = _cont_row_sf[0], _cont_row_sf[1], _cont_row_sf[2]
                        # Skip spike filter in downtrends — green candles are pullbacks, not reversals
                        # FIX: also skip when market_phase=DECLINING (was only checking linreg, too narrow)
                        # FIX: also skip when ema300=BELOW (price below long-term average = bearish structure)
                        if (_sf_linreg in ('BEAR', 'LEAN_BEAR') or
                                _sf_phase in ('DECLINING', 'STORMY') or
                                _sf_ema == 'BELOW'):
                            _skip_spike = True
                            log(f"  ✅ [SPIKE-FILTER] {tkn}: SHORT — spike filter SKIPPED (BTC={_sf_phase}+{_sf_linreg}+{_sf_ema}, green candles are pullbacks)")
                except Exception as e:
                    log(f"  ⚠️ [SPIKE-FILTER] {tkn}: downtrend check failed: {e}", 'WARN')
                finally:
                    if _cont_sf:
                        try: _cont_sf.close()
                        except: pass

                if _skip_spike:
                    log(f"  ✅ [SPIKE-FILTER] {tkn}: SHORT — spike filter SKIPPED (downtrend, green candles are pullbacks)")
                else:
                    _conn_sf = None
                    try:
                        _skip = False
                        _conn_sf = sqlite3.connect(CANDLES_DB, timeout=5)
                        _cur_sf = _conn_sf.cursor()
                        _cur_sf.execute("""
                            SELECT close, open FROM candles_5m
                            WHERE token = ? AND is_closed = 1
                            ORDER BY ts DESC LIMIT 3
                        """, (tkn.upper(),))
                        for _cl, _op in _cur_sf.fetchall():
                            if _op and _op > 0 and (_cl - _op) / _op * 100 > SPIKE_FILTER_5M_THRESHOLD:
                                log(f"  🚫 [SPIKE-FILTER] {tkn}: SHORT blocked — recent bullish 5m candle +{(_cl-_op)/_op*100:.3f}%")
                                _skip = True
                                break
                        if not _skip:
                            # No spike — check RSI
                            _cur_sf.execute("""
                                SELECT close FROM candles_5m
                                WHERE token = ? AND is_closed = 1
                                ORDER BY ts DESC LIMIT 15
                            """, (tkn.upper(),))
                            _closes = [r[0] for r in _cur_sf.fetchall()]
                            if len(_closes) >= 15:
                                # FIX: Use closes[i]-closes[i+1] (not i-1) for DESC-ordered data
                                # Previous formula computed 100-true_RSI (inverted)
                                _deltas = [_closes[i] - _closes[i+1] for i in range(len(_closes)-1)]
                                _gains = [d if d > 0 else 0 for d in _deltas[-14:]]
                                _losses = [-d if d < 0 else 0 for d in _deltas[-14:]]
                                _ag = sum(_gains) / 14
                                _al = sum(_losses) / 14
                                if _al > 0:
                                    _rsi = 100 - (100 / (1 + _ag / _al))
                                    if _rsi < SPIKE_FILTER_RSI_THRESHOLD:
                                        log(f"  🚫 [SPIKE-FILTER] {tkn}: SHORT blocked — RSI {_rsi:.1f} < {SPIKE_FILTER_RSI_THRESHOLD}")
                                        _skip = True
                        if _skip:
                            _tombstone_pending(tkn, direction, 'spike-filter-short', dry)  # token-level gate, no src scope
                            continue
                    except Exception:
                        pass  # non-fatal — let signal through on DB error
                    finally:
                        if _conn_sf:
                            try:
                                _conn_sf.close()
                            except Exception:
                                pass
            # ── SHORT RSI floor: block SHORT at extreme oversold (bounce imminent) ──
            # Differs from spike filter: runs independently, catches stale signals where
            # RSI was OK at detection but dipped to oversold by execution time.
            # KILLED 2026-10-07 brain_auditor: bear-structure override REMOVED.
            # Standing decision 2026-10-06 (decider_run.py) already removed exec-side override —
            # "exec RSI>=45 all paths, no bearish override." Compactor-side override restored
            # post-freeze (2026-10-06 Fix 1) contradicted that decision and re-opened the bleed.
            # Evidence (meta.rsi_14, DRIFT-E-safe): 7d SHORT RSI<45 = 28T 39.3%WR -$1.17 vs
            # RSI>=45 = 15T 46.7%WR +$0.49. 30d RSI<45 = 136T ~45%WR -$4.64 (62W +$5.96,
            # 70L -$10.60 — losers 1.5x bigger). Bear override was LIVE at kill time
            # (BTC RECOVERY+LEAN_BEAR+BELOW+score 8.13<30) — actively manufacturing the bleed.
            # RSI<45 SHORT = shorting oversold = wrong side (fundamental truth).
            # FIX (BUG-052, 2026-10-11 CEO): mirror exec-time HARD FLOOR at approval.
            # decider_run.py:1952 + brain.py both hard-block SHORT when exec RSI < 45
            # with NO bearish override — any signal approved below that is a
            # guaranteed-reject (claimed EXECUTED, brain rejects, no trade). The 20
            # false CFX/NEO EXECUTED rows (2026-10-11 21:59-22:42) were exactly this
            # loop: compactor bearish-override approved RSI 34-41 SHORTs, exec floor
            # killed every one. Zero trading-behavior change (exec already rejected
            # 100% of these) — only stops the approval→claim→reject waste.
            # T directive 2026-10-08 (restore bear override on SHORT_RSI_FLOOR) stays
            # intact below for the FLOOR tier; HARD tier is alignment, not policy change.
            # ── MAXXED volatility tier block (2026-10-12, T directive) ──────────
            # ATR% >= MAXXED_ATR_PCT_THRESH (4.0) = "maxxed out" — explosive top tier
            # above EXTREME. Verified bad BOTH directions (brain/regime-recalibration
            # backtest 2026-10-12, CEO-independent-repro confirmed): LONG 44.4% WR
            # -$1.48 (n=54), SHORT 24.0% WR -$1.16 (n=25). Blocks BOTH directions.
            # COMPLEMENTARY — classify_volatility() still returns EXTREME here, so all
            # existing EXTREME restrictions keep firing (cannot unblock anything); this
            # only ADDS a stricter tier on top. Revert: MAXXED_BLOCK_ENABLED=False.
            from hermes_constants import MAXXED_BLOCK_ENABLED, MAXXED_REGIME_LOG, MAXXED_ATR_PCT_THRESH
            if MAXXED_BLOCK_ENABLED or MAXXED_REGIME_LOG:
                try:
                    from volatility_gate_v2 import is_maxxed, get_atr_pct as _v2_get_atr_pct
                    _mx_atr = _v2_get_atr_pct(tkn)  # shared helper — was inlined duplicate (drift risk)
                    if is_maxxed(_mx_atr):
                        if MAXXED_REGIME_LOG:
                            log(f"  🔥 [MAXXED] {tkn} {direction}: ATR%={_mx_atr:.2f} >= {MAXXED_ATR_PCT_THRESH} (maxxed-out tier)")
                        # ── item 4: MAXXED-SHORT-EXEMPT-SHADOW (CEO consult 20261103T064755Z) ──
                        # SHORT + bear structure at the maxxed tier → log the
                        # counterfactual ONLY; block stays.
                        # polarity: ENFORCE=False => log-only shadow (zero behavior change);
                        # True => skip the block for this cohort (NOT shipped — bar first:
                        # registry maxxed-short-exempt-shadow, n>=20 token-days,
                        # deadline 2026-11-17 — data-starved today: 12 tok-days).
                        # Bear read = get_regime_4h(tkn) FRESH (this is the approval
                        # loop — _regime_4h here would be the stale pre-filter value);
                        # bounded to maxxed SHORTs only. Same read as item 2/A1.
                        _mxs_exempt = False
                        if direction.upper() == 'SHORT':
                            try:
                                from hermes_constants import (MAXXED_SHORT_EXEMPT_SHADOW,
                                                              MAXXED_SHORT_EXEMPT_ENFORCE)
                                if MAXXED_SHORT_EXEMPT_SHADOW or MAXXED_SHORT_EXEMPT_ENFORCE:
                                    _mxs_r4h, _ = get_regime_4h(tkn)
                                    if _mxs_r4h in ('SHORT_BIAS', 'BEAR'):
                                        if MAXXED_SHORT_EXEMPT_ENFORCE:
                                            _mxs_exempt = True  # not shipped (ENFORCE=False today)
                                            log(f"  ✅ [MAXXED-SHORT-EXEMPT] {tkn} {direction}: maxxed exempt — {_mxs_r4h} bear structure (ATR%={_mx_atr:.2f})")
                                        elif MAXXED_SHORT_EXEMPT_SHADOW:
                                            log(f"  👁️ [MAXXED-SHORT-EXEMPT-SHADOW] {tkn} {direction} WOULD-PASS — ATR%={_mx_atr:.2f} >= {MAXXED_ATR_PCT_THRESH} maxxed tier, regime_4h={_mxs_r4h} (block stays, ENFORCE=False)")
                            except Exception:
                                pass  # shadow must never alter the block
                        if MAXXED_BLOCK_ENABLED and not _mxs_exempt:
                            log(f"  🚫 [MAXXED-BLOCK] {tkn} {direction} blocked at approval — ATR% {_mx_atr:.2f} >= {MAXXED_ATR_PCT_THRESH} (explosive vol, bad both directions)")
                            _tombstone_pending(tkn, direction, 'maxxed-vol', dry)
                            continue
                except Exception:
                    pass  # non-fatal — fail-open on MAXXED check
            # RC1 (CEO-APPROVED-TO-FLIP 20261029T1930Z): fades trade LONG post-flip —
            # SHORT floors must not judge them (_fade_effective_source == source = not a fade).
            if direction == 'SHORT' and SHORT_RSI_HARD_FLOOR > 0 and _fade_effective_source(source) == source:
                # CEO UNCLOG flip #1: import hoisted ABOVE the try below — a failure inside
                # the non-fatal try would be swallowed and fail-OPEN (signal approved despite
                # RSI<45). Knife check must not depend on code the outer except can eat.
                from hermes_constants import OVERSOLD_SHORT_RSI_MAX, SHORT_RSI_HARD_FLOOR_JUP_YOLO
                # CEO 2026-10-30 Option D: source floor select — jup_yolo_mirrored
                # uses 35 here or the approval layer blocks what exec would have
                # taken (approval→exec contradiction = zombie). Hoisted with the
                # knife import for the same fail-OPEN reason. Knife (<35) unchanged.
                from directional_block import is_giant_source
                _rsh_floor = (SHORT_RSI_HARD_FLOOR_JUP_YOLO if is_giant_source(source)
                              else SHORT_RSI_HARD_FLOOR)
                _conn_rsh = None
                try:
                    _conn_rsh = sqlite3.connect(CANDLES_DB, timeout=5)
                    _cur_rsh = _conn_rsh.cursor()
                    _cur_rsh.execute("""
                        SELECT close FROM candles_5m
                        WHERE token = ? AND is_closed = 1
                        ORDER BY ts DESC LIMIT 15
                    """, (tkn.upper(),))
                    _rsh_closes = [r[0] for r in _cur_rsh.fetchall()]
                    if len(_rsh_closes) >= 15:
                        _rsh_deltas = [_rsh_closes[i] - _rsh_closes[i+1] for i in range(len(_rsh_closes)-1)]
                        _rsh_gains = [d if d > 0 else 0 for d in _rsh_deltas[-14:]]
                        _rsh_losses = [-d if d < 0 else 0 for d in _rsh_deltas[-14:]]
                        _rsh_ag = sum(_rsh_gains) / 14
                        _rsh_al = sum(_rsh_losses) / 14
                        if _rsh_al > 0:
                            _rsh_rsi = 100 - (100 / (1 + _rsh_ag / _rsh_al))
                            if _rsh_rsi < _rsh_floor:  # Option D: source floor (jup=35, else global)
                                # CEO UNCLOG flip #1 — consult 20261022T144234Z, T directive
                                # 2026-10-22 14:39 UTC: BTC-bear structure exemption, mirror of the
                                # pump-chain/soft/oversold overrides below (linreg LEAN_BEAR/BEAR,
                                # age<600s) — oversold = continuation in a dump. RSI <
                                # OVERSOLD_SHORT_RSI_MAX (35) stays hard-dead on every path (BANANA).
                                # This approval layer had NO override while hard==soft==45, so it
                                # fired first (265 kills in the 00:00-02:59 dump window) and made
                                # every override below it dead code. (OVERSOLD_SHORT_RSI_MAX
                                # is imported above, outside the non-fatal try.)
                                _rsh_bear_override = False
                                _rsh_linreg = None
                                _rsh_age_s = None
                                if _rsh_rsi >= OVERSOLD_SHORT_RSI_MAX:
                                    try:
                                        import os as _rsh_os
                                        import time as _rsh_time
                                        _rsh_cont = sqlite3.connect(_rsh_os.path.join(HERMES_DATA, 'continuum.db'), timeout=3)
                                        try:
                                            _rsh_row = _rsh_cont.execute(
                                                "SELECT linreg_direction, ts FROM continuum_states "
                                                "WHERE token='BTC' ORDER BY ts DESC LIMIT 1"
                                            ).fetchone()
                                        finally:
                                            _rsh_cont.close()
                                        if (_rsh_row and _rsh_row[1] and (_rsh_time.time() - _rsh_row[1]) < 600
                                                and _rsh_row[0] in ('LEAN_BEAR', 'BEAR')):
                                            _rsh_bear_override = True
                                            _rsh_linreg = _rsh_row[0]       # A2 shadow context (log only)
                                            _rsh_age_s = _rsh_time.time() - _rsh_row[1]
                                    except Exception:
                                        pass
                                # EXPIRY (brain_auditor #102): flip#1 waiver has a recorded
                                # expiry nobody read. Fail-closed → reverts to the pre-waiver
                                # block message below.
                                # A2 SHADOW (CEO consult 2026-11-03, brief-long-bias-short-market):
                                # bear-structure override conditions hold but flip1_active() is
                                # False (waiver expired 10-24) → log the counterfactual and
                                # continue into the existing blocked path — behavior STAYS
                                # blocked. polarity: ENFORCE=False => log-only shadow; True =>
                                # honor the bear override regardless of waiver expiry (bar-gated
                                # re-arm; the re-arm needs a NEW expiry via the existing waiver
                                # mechanism — a later CEO act, not this change).
                                # Pre-registered bar (RECORDED, not enforced here): 14d shadow
                                # n>=20, net >= +$1.00, leave-one-out positive — registry
                                # flip1-bear-override-reshadow (deadline 2026-11-17).
                                try:
                                    from hermes_constants import (FLIP1_BEAR_OVERRIDE_SHADOW,
                                                                  FLIP1_BEAR_OVERRIDE_ENFORCE)
                                except Exception:
                                    # bug_hunter MED hardening: this import sits inside the
                                    # outer non-fatal try — a missing constant must NEVER skip
                                    # the fail-closed check below. Defaulting both False
                                    # reproduces the pre-shadow behavior exactly (block stays).
                                    FLIP1_BEAR_OVERRIDE_SHADOW = False
                                    FLIP1_BEAR_OVERRIDE_ENFORCE = False
                                _rsh_flip1_on = None
                                if _rsh_bear_override and not FLIP1_BEAR_OVERRIDE_ENFORCE:
                                    try:
                                        from waiver_expiry import flip1_active
                                        _rsh_flip1_on = flip1_active()
                                        if not _rsh_flip1_on:
                                            _rsh_bear_override = False
                                    except Exception:
                                        _rsh_bear_override = False
                                    if FLIP1_BEAR_OVERRIDE_SHADOW and _rsh_flip1_on is False:
                                        log(f"  👁️ [FLIP1-OVERRIDE-SHADOW] {tkn} {direction} WOULD-ALLOW — rsi={_rsh_rsi:.2f} < {_rsh_floor} but BTC-bear structure (linreg={_rsh_linreg}, age={_rsh_age_s:.0f}s<600) and flip1_active()=False (waiver expired); shadow only, stays blocked")
                                if _rsh_bear_override:
                                    log(f"  ✅ [SHORT-RSI-HARD-FLOOR] {tkn}: SHORT allowed at approval — RSI {_rsh_rsi:.2f} < {_rsh_floor} but BTC bearish (oversold = continuation)")
                                else:
                                    # ── LINREG-FADE-STORM-SHADOW (CEO 20261108T230547Z,
                                    # registry linreg-fade-storm-admission-shadow) ──
                                    # log-only counterfactual BEFORE the floor block: the
                                    # block below MUST still fire (identity outcome, block
                                    # line byte-identical). Double-guarded (helper has its
                                    # own try/except) so it can never alter the floor.
                                    try:
                                        _linreg_fade_storm_shadow(
                                            tkn, direction, source, _rsh_rsi,
                                            _rsh_floor, dry)
                                    except Exception:
                                        pass  # shadow must never alter the block
                                    log(f"  📊 [SHORT-RSI-HARD-FLOOR] {tkn}: SHORT WOULD-BLOCK at approval — RSI {_rsh_rsi:.2f} < {_rsh_floor} (exec-time floor would reject anyway) — demoted 2026-11-20, ×0.7, review 2026-12-04 (D4 Batch-1)")
                                    entry['score'] = entry['score'] * PENALTY_MULT
                except Exception:
                    pass  # non-fatal
                finally:
                    if _conn_rsh:
                        try:
                            _conn_rsh.close()
                        except Exception:
                            pass
            if direction == 'SHORT' and SHORT_RSI_FLOOR > 0 and _fade_effective_source(source) == source:  # RC1: fades trade LONG post-flip
                # CEO verdict 2026-10-31: giant soft-floor carve (mirror of the
                # hard-floor carve — hard let 35-45 through, soft re-killed it:
                # the approval→exec contradiction inverted). Hoisted with the
                # knife import for the same fail-OPEN reason. Knife <35 below
                # stays global and fires first.
                from directional_block import is_giant_source as _rsf_giant
                from hermes_constants import (SHORT_RSI_FLOOR_JUP_YOLO,
                                              SHORT_RSI_FLOOR_PUMP_CHAIN)
                # pump-chain first (same precedence as decider ctx/exec —
                # bug_hunter LOW: no pc carve here was a latent inverted
                # contradiction IF the pc carve is ever re-lowered; today
                # pc==45==global so this branch is behavior-neutral)
                if 'pump-chain' in (source or ''):
                    _rsf_floor = SHORT_RSI_FLOOR_PUMP_CHAIN
                elif _rsf_giant(source):
                    _rsf_floor = SHORT_RSI_FLOOR_JUP_YOLO
                else:
                    _rsf_floor = SHORT_RSI_FLOOR
                _conn_rsf = None
                try:
                    _conn_rsf = sqlite3.connect(CANDLES_DB, timeout=5)
                    _cur_rsf = _conn_rsf.cursor()
                    _cur_rsf.execute("""
                        SELECT close FROM candles_5m
                        WHERE token = ? AND is_closed = 1
                        ORDER BY ts DESC LIMIT 15
                    """, (tkn.upper(),))
                    _rsf_closes = [r[0] for r in _cur_rsf.fetchall()]
                    if len(_rsf_closes) >= 15:
                        _rsf_deltas = [_rsf_closes[i] - _rsf_closes[i+1] for i in range(len(_rsf_closes)-1)]
                        _rsf_gains = [d if d > 0 else 0 for d in _rsf_deltas[-14:]]
                        _rsf_losses = [-d if d < 0 else 0 for d in _rsf_deltas[-14:]]
                        _rsf_ag = sum(_rsf_gains) / 14
                        _rsf_al = sum(_rsf_losses) / 14
                        if _rsf_al > 0:
                            _rsf_rsi = 100 - (100 / (1 + _rsf_ag / _rsf_al))
                            if _rsf_rsi < _rsf_floor:
                                # CEO UNCLOG flip #1 (consult 20261022T144234Z): knife
                                # (< OVERSOLD_SHORT_RSI_MAX) dead on EVERY path — the bear
                                # override below only ever applies to [35, floor).
                                from hermes_constants import OVERSOLD_SHORT_RSI_MAX
                                if _rsf_rsi < OVERSOLD_SHORT_RSI_MAX:
                                    log(f"  🚫 [SHORT-RSI-FLOOR] {tkn}: SHORT blocked — RSI {_rsf_rsi:.1f} < {OVERSOLD_SHORT_RSI_MAX} (knife — BANANA lesson, no bearish override ever)")
                                    _tombstone_pending(tkn, direction, 'short-rsi-floor-knife', dry)
                                    continue
                                # Bearish override: when BTC is bearish, oversold = continuation
                                # T directive 2026-10-08: restore override — 118 SHORT signals expired during dump
                                _rsf_bearish_override = False
                                try:
                                    import os as _rsf_os
                                    import time as _rsf_time
                                    _rsf_cont = sqlite3.connect(_rsf_os.path.join(HERMES_DATA, 'continuum.db'), timeout=3)
                                    try:
                                        _rsf_row = _rsf_cont.execute(
                                            "SELECT market_phase, linreg_direction, ema300_position, ts FROM continuum_states "
                                            "WHERE token='BTC' ORDER BY ts DESC LIMIT 1"
                                        ).fetchone()
                                    finally:
                                        _rsf_cont.close()
                                    if _rsf_row:
                                        _rsf_phase, _rsf_linreg, _rsf_ema, _rsf_ts = _rsf_row
                                        _rsf_age = _rsf_time.time() - (_rsf_ts or 0)
                                        if _rsf_age < 600:
                                            # FIX 2026-10-09: relaxed — ema=AT is also bearish (at resistance)
                                            _rsf_bearish = (_rsf_linreg in ('LEAN_BEAR', 'BEAR'))
                                            if _rsf_bearish:
                                                _rsf_bearish_override = True
                                except Exception:
                                    pass
                                if _rsf_bearish_override:
                                    log(f"  ✅ [SHORT-RSI-FLOOR] {tkn}: SHORT bypass — RSI {_rsf_rsi:.1f} < {_rsf_floor} but BTC bearish (oversold = continuation)")
                                else:
                                    log(f"  🚫 [SHORT-RSI-FLOOR] {tkn}: SHORT blocked — RSI {_rsf_rsi:.1f} < {_rsf_floor} (extreme oversold)")
                                    _tombstone_pending(tkn, direction, 'short-rsi-floor', dry)
                                    continue
                except Exception:
                    pass  # non-fatal
                finally:
                    if _conn_rsf:
                        try:
                            _conn_rsf.close()
                        except Exception:
                            pass
            # ── Oversold SHORT guard: prevent BANANA-repeat (RSI < 35) ──
            # Separate from SHORT_RSI_FLOOR — uses 1m candles for tighter detection.
            # BANANA lesson: SHORT at extreme oversold = catching falling knife in reverse.
            # bf96d7cd completion 2026-10-03: NO bearish override — oversold = bounce risk even in bear.
            try:
                from hermes_constants import OVERSOLD_SHORT_RSI_MAX
                if direction == 'SHORT' and OVERSOLD_SHORT_RSI_MAX > 0:
                    _conn_os = None
                    try:
                        _conn_os = sqlite3.connect(CANDLES_DB, timeout=5)
                        _cur_os = _conn_os.cursor()
                        _cur_os.execute("""
                            SELECT close FROM candles_1m
                            WHERE token = ? AND is_closed = 1
                            ORDER BY ts DESC LIMIT 15
                        """, (tkn.upper(),))
                        _os_closes = [r[0] for r in _cur_os.fetchall()]
                        if len(_os_closes) >= 15:
                            _os_deltas = [_os_closes[i] - _os_closes[i+1] for i in range(len(_os_closes)-1)]
                            _os_gains = [d if d > 0 else 0 for d in _os_deltas[-14:]]
                            _os_losses = [-d if d < 0 else 0 for d in _os_deltas[-14:]]
                            _os_ag = sum(_os_gains) / 14
                            _os_al = sum(_os_losses) / 14
                            if _os_al > 0:
                                _os_rsi = 100 - (100 / (1 + _os_ag / _os_al))
                                if _os_rsi < OVERSOLD_SHORT_RSI_MAX:
                                    # CEO UNCLOG flip #1 (consult 20261022T144234Z, T directive
                                    # 2026-10-22): knife <35 dead on EVERY path — the prior bear
                                    # override here could only ever admit knife entries (this
                                    # block triggers exclusively below OVERSOLD_SHORT_RSI_MAX) and
                                    # was only masked by the 5m hard floor when that compute
                                    # succeeds (len>=15 candles). Supersedes the 2026-10-08-era
                                    # bear allow AT THIS SITE ONLY; [35,45) bear allowance lives
                                    # in the hard-floor blocks above.
                                    log(f"  🚫 [OVERSOLD-SHORT] {tkn}: SHORT blocked — 1m RSI {_os_rsi:.1f} < {OVERSOLD_SHORT_RSI_MAX} (BANANA repeat prevention — no bearish override ever)")
                                    _tombstone_pending(tkn, direction, 'oversold-knife', dry)
                                    continue
                    finally:
                        if _conn_os:
                            try: _conn_os.close()
                            except: pass
            except Exception:
                pass  # non-fatal
            # ── LONG RSI floor: block LONG at extreme oversold (falling knife) ──
            # 14d: RSI<30 LONG = 12T 8.3%WR -$1.45. 7d: 0/3 winners at RSI<30.
            # Catches pump-chain+, doji-bottom-long, mover+ entering LONG when RSI is oversold.
            # Blocks 7 losers ($1.45), 0 winners ($0). Net: +$1.32/14d = +$0.66/7d.
            if direction == 'LONG' and LONG_RSI_FLOOR > 0:
                try:
                    _lrf_rsi = compute_rsi(tkn, tf='5m', max_age_s=900)
                    if _lrf_rsi is not None and _lrf_rsi < LONG_RSI_FLOOR:
                        log(f"  🚫 [LONG-RSI-FLOOR] {tkn}: LONG blocked — RSI {_lrf_rsi:.1f} < {LONG_RSI_FLOOR} (extreme oversold — falling knife)")
                        _tombstone_pending(tkn, direction, 'long-rsi-floor', dry)  # CEO label 20261030
                        continue
                    # ── [LONG-FLOOR30-SHADOW] counterfactual (CEO 20261116T153048Z) ──
                    # Band [20,30) PASSES the live floor-20 gate above (block path
                    # untouched) but WOULD be blocked by floor 30 — log-only cohort
                    # join, double-guarded inside the helper (registry long-rsi-floor30-shadow).
                    _long_floor30_shadow(tkn, _lrf_rsi)
                except Exception:
                    pass  # non-fatal
            # ── LONG RSI sweet-spot: boost confidence when RSI is in best band ──────
            # Meta band evidence (brain_auditor 2026-10-16): 30d 55-60 = 72T 59.7%WR +$3.82 t=2.20;
            # window set to 55-60 only (40-55 wash, 60-65 30d wash). Does NOT block — only boosts.
            if direction == 'LONG' and LONG_RSI_SWEET_SPOT_BOOST > 0:
                try:
                    # FIX brain_auditor 2026-10-14: prefer meta rsi_14 (DRIFT-E-safe) —
                    # live-5m compute_rsi diverges from signal-time RSI (median 12.6 pts).
                    # Same pattern as midband/ceiling meta-source fixes.
                    _lss_rsi = None
                    _lss_meta = entry.get('signal_metadata')
                    if _lss_meta:
                        try:
                            import json as _json_lss
                            _lss_md = _json_lss.loads(_lss_meta) if isinstance(_lss_meta, str) else (_lss_meta if isinstance(_lss_meta, dict) else {})
                            _lss_rsi = _lss_md.get('rsi_14')
                        except Exception:
                            _lss_rsi = None
                    if _lss_rsi is None:
                        _lss_rsi = compute_rsi(tkn, tf='5m', max_age_s=900)
                    if _lss_rsi is not None and LONG_RSI_SWEET_SPOT_MIN <= float(_lss_rsi) <= LONG_RSI_SWEET_SPOT_MAX:
                        entry['confidence'] = min(entry.get('confidence', 50) + LONG_RSI_SWEET_SPOT_BOOST, 100)
                        log(f"  🎯 [LONG-RSI-SWEET-SPOT] {tkn}: LONG RSI {float(_lss_rsi):.1f} in {LONG_RSI_SWEET_SPOT_MIN}-{LONG_RSI_SWEET_SPOT_MAX} — +{LONG_RSI_SWEET_SPOT_BOOST} confidence (meta-source)")
                except Exception:
                    pass  # non-fatal
            # ── LONG mid-band chop block: RSI 60-70 outside EXTREME = death zone ─────
            # 30d non-EXTREME 60-70 = 96T 39.6%WR -$4.56; EXTREME 60-70 = +$2.31 (keep).
            # Breakout signals fire into this band by construction — trail never arms.
            # EXEMPT bb-squeeze: module enforces RSI window 60-65 (BB_SQUEEZE_LONG_RSI_MIN/MAX);
            # that band is 14d 8T 100%WR +$0.74 non-EXTREME 0 HML. Midband would kill the entire
            # squeeze LONG habitat (filter collision — brain_auditor 2026-10-12).
            if direction == 'LONG' and LONG_MIDBAND_NON_EXTREME_BLOCK and 'bb-squeeze' not in (src or ''):
                try:
                    # FIX brain_auditor 2026-10-14: prefer meta rsi_14 (the basis of the
                    # midband backtest) — live-5m compute_rsi diverges (USUAL meta=69.2 vs
                    # live-5m=58.1 at entry; BABY meta=68.8 walked through). Fallback live.
                    _lmb_rsi = None
                    _lmb_meta = entry.get('signal_metadata')
                    if _lmb_meta:
                        try:
                            import json as _json_lmb
                            _lmb_md = _json_lmb.loads(_lmb_meta) if isinstance(_lmb_meta, str) else (_lmb_meta if isinstance(_lmb_meta, dict) else {})
                            _lmb_rsi = _lmb_md.get('rsi_14')
                        except Exception:
                            _lmb_rsi = None
                    if _lmb_rsi is None:
                        _lmb_rsi = compute_rsi(tkn, tf='5m', max_age_s=900)
                    if _lmb_rsi is not None and LONG_MIDBAND_RSI_MIN <= float(_lmb_rsi) <= LONG_MIDBAND_RSI_MAX:
                        _lmb_atr = _get_atr_pct(tkn)
                        _lmb_vreg = _classify_volatility(_lmb_atr) if _lmb_atr is not None else 'NORMAL'
                        if _lmb_vreg != 'EXTREME':
                            log(f"  🚫 [LONG-MIDBAND] {tkn}: LONG blocked — RSI {float(_lmb_rsi):.1f} in {LONG_MIDBAND_RSI_MIN}-{LONG_MIDBAND_RSI_MAX} + {_lmb_vreg} vol (chop death zone; EXTREME only; meta-source)")
                            # src scoping (orchestrator 2026-12-17): unscoped tombstone
                            # stamped EVERY PENDING row for token+direction — a sibling
                            # non-exempt block (grind/atr-trend) killed exempt bb-squeeze+
                            # rows (SUSHI 12-12, USUAL 12-17). Stamp only same-source rows.
                            _tombstone_pending(tkn, direction, 'long-midband', dry, src_contains=src or None)  # CEO label 20261030
                            continue
                except Exception:
                    pass  # non-fatal
            # ── HIGH-regime overbought LONG block: RSI >70 in HIGH = exhaustion chase ──
            # Complements midband (covers <=70). HIGH 70+ = bad-RR tail. NORMAL 70-75 stays open.
            if direction == 'LONG' and LONG_HIGH_OVERBOUGHT_BLOCK:
                try:
                    # FIX brain_auditor 2026-10-14: prefer meta rsi_14 (DRIFT-E-safe) —
                    # same pattern as midband/ceiling/sweet-spot meta-source fixes.
                    _lhb_rsi = None
                    _lhb_meta = entry.get('signal_metadata')
                    if _lhb_meta:
                        try:
                            import json as _json_lhb
                            _lhb_md = _json_lhb.loads(_lhb_meta) if isinstance(_lhb_meta, str) else (_lhb_meta if isinstance(_lhb_meta, dict) else {})
                            _lhb_rsi = _lhb_md.get('rsi_14')
                        except Exception:
                            _lhb_rsi = None
                    if _lhb_rsi is None:
                        _lhb_rsi = compute_rsi(tkn, tf='5m', max_age_s=900)
                    if _lhb_rsi is not None and float(_lhb_rsi) > LONG_HIGH_OVERBOUGHT_RSI_MIN:
                        _lhb_atr = _get_atr_pct(tkn)
                        _lhb_vreg = _classify_volatility(_lhb_atr) if _lhb_atr is not None else 'NORMAL'
                        if _lhb_vreg == 'HIGH':
                            log(f"  🚫 [LONG-HIGH-70] {tkn}: LONG blocked — RSI {float(_lhb_rsi):.1f} > {LONG_HIGH_OVERBOUGHT_RSI_MIN} + HIGH vol (exhaustion chase; meta-source)")
                            _tombstone_pending(tkn, direction, 'long-high-70', dry)  # CEO label 20261030
                            continue
                except Exception:
                    pass  # non-fatal
            # ── rider LONG in HIGH vol SHADOW (brain_auditor #364 2026-12-10) ──────
            # Log-only counterfactual — zero behavior, no tombstone, no continue.
            # Full evidence + pre-registered ENFORCE bar: hermes_constants
            # BTC_PUMP_RIDER_LONG_HIGH_SHADOW block. Component match on src so combo
            # fills (e.g. 'btc-pump-rider+,r2v2-long6') are captured too; the 30d
            # evidence cohort is the exact cell (24T -$0.79), combo slice 3T -$0.23
            # same-sign. src= is logged so a later join can split the two.
            if direction == 'LONG' and BTC_PUMP_RIDER_LONG_HIGH_SHADOW and 'btc-pump-rider+' in (src or ''):
                try:
                    _rhl_atr = _get_atr_pct(tkn)
                    _rhl_vreg = _classify_volatility(_rhl_atr) if _rhl_atr is not None else 'NORMAL'
                    if _rhl_vreg == 'HIGH':
                        log(f"  👁️ [RIDER-HIGH-LONG-SHADOW] {tkn} LONG WOULD-BLOCK — src={src} HIGH vol (30d exact cell n=24 gross -$0.79 WR45.8% fisher p=0.0168 vs EXTREME +$1.34 76.5%; ENFORCE=False)")
                except Exception:
                    pass  # non-fatal
            # ── SHORT RSI ceiling: block SHORT at overbought RSI (momentum favors LONG) ──
            # Opposite of RSI floor — prevents SHORTing into strength where bounce risk is low
            # but momentum continuation risk is high. 7d: 20T RSI>=65 50%WR -$1.02.
            # CEO Fix5 2026-10-02: RSI 65-75 bear-structure-gated exemption (overbought+pump in bear
            # = short per philosophy). RSI>75 (HARD_CEILING) always blocked — no exemption.
            if direction == 'SHORT' and SHORT_RSI_CEILING > 0:
                from hermes_constants import SHORT_RSI_HARD_CEILING
                try:
                    _rsc_rsi = compute_rsi(tkn, tf='1m', max_age_s=900)
                    if _rsc_rsi is not None and _rsc_rsi > SHORT_RSI_CEILING:
                        # Hard ceiling: RSI>75 always blocked
                        if SHORT_RSI_HARD_CEILING > 0 and _rsc_rsi > SHORT_RSI_HARD_CEILING:
                            log(f"  🚫 [SHORT-RSI-CEILING] {tkn}: SHORT blocked — RSI {_rsc_rsi:.1f} > {SHORT_RSI_HARD_CEILING} (hard ceiling — no bear exemption)")
                            _tombstone_pending(tkn, direction, 'short-rsi-ceiling', dry)
                            continue
                        # RSI 65-75: bear-structure-gated exemption
                        _rsc_bearish = False
                        try:
                            import os as _rsc_os
                            _rsc_cont = sqlite3.connect(_rsc_os.path.join(HERMES_DATA, 'continuum.db'), timeout=3)
                            try:
                                _rsc_row = _rsc_cont.execute(
                                    "SELECT market_phase, linreg_direction, ema300_position "
                                    "FROM continuum_states WHERE token='BTC' ORDER BY ts DESC LIMIT 1"
                                ).fetchone()
                            finally:
                                _rsc_cont.close()
                            if _rsc_row:
                                _rsc_phase, _rsc_linreg, _rsc_ema = _rsc_row
                                # FIX 2026-10-09 brain_auditor: OR→AND. Sibling SHORT-NEUTRAL-BYPASS
                                # was fixed to AND on 2026-09-24 for the same false-bypass disease
                                # (phase-only or linreg-only triggered on shallow bear structure).
                                # LDO SHORT@70.19 wrong-side 2026-10-09 slipped through on
                                # DECLINING+LEAN_BEAR while ema=AT (not BELOW). Require full
                                # bear structure: phase AND linreg AND ema-below.
                                if (_rsc_linreg in ('BEAR', 'LEAN_BEAR') and
                                        _rsc_phase in ('DECLINING', 'STORMY') and
                                        _rsc_ema == 'BELOW'):
                                    _rsc_bearish = True
                        except Exception:
                            pass
                        if _rsc_bearish:
                            log(f"  ✅ [SHORT-RSI-CEILING-OVERRIDE] {tkn}: SHORT allowed — RSI {_rsc_rsi:.1f} in 65-75 but BTC bearish (overbought pump = short)")
                        else:
                            log(f"  🚫 [SHORT-RSI-CEILING] {tkn}: SHORT blocked — RSI {_rsc_rsi:.1f} > {SHORT_RSI_CEILING} (overbought)")
                            _tombstone_pending(tkn, direction, 'short-rsi-ceiling', dry)
                            continue
                except Exception:
                    pass  # non-fatal
            # ── LONG RSI ceiling: block LONG at extreme overbought (pullback risk) ──
            # Mirror of SHORT_RSI_CEILING — prevents LONGing into overextension.
            # 30d: RSI>80 LONG = 4T 50%WR -$0.22. WCT RSI=98.86 -$0.15 (caught).
            # Blocks extreme overbought entries where momentum is exhausted.
            # Bullish override 2026-10-02: in uptrend, overbought = momentum confirming, not exhaustion.
            if direction == 'LONG' and LONG_RSI_CEILING > 0:
                # Dynamic RSI ceiling based on R:R grade
                # Grade A (R:R>=4.0, mult>=1.30): RSI ceiling 80
                # Grade B (R:R 2.0-4.0, mult>=1.15): RSI ceiling 70
                # Neutral (mult=1.0, fail-open, tracker-miss): RSI ceiling 70 (default)
                # Grade C/D (R:R<2.0, mult<1.15): RSI ceiling 60
                _rr_m = _rr_mult_tracker.get((tkn.upper(), direction.upper()), 1.0)
                if _rr_m >= 1.30:
                    _dynamic_ceiling = 80  # Grade A — exceptional R:R justifies higher RSI
                elif _rr_m >= 1.15:
                    _dynamic_ceiling = LONG_RSI_CEILING  # Grade B — standard ceiling
                elif _rr_m >= 1.0:
                    _dynamic_ceiling = LONG_RSI_CEILING  # Neutral/fail-open — default ceiling
                else:
                    _dynamic_ceiling = min(LONG_RSI_CEILING, 60)  # Grade C/D — tighter ceiling
                # Bullish override: check BTC continuum — if bullish, overbought = momentum
                _lrc_bullish_override = False
                try:
                    import os as _lrc_os
                    import time as _lrc_time
                    _lrc_cont = sqlite3.connect(_lrc_os.path.join(HERMES_DATA, 'continuum.db'), timeout=3)
                    try:
                        _lrc_row = _lrc_cont.execute(
                            "SELECT market_phase, linreg_direction, ema300_position, ts FROM continuum_states "
                            "WHERE token='BTC' ORDER BY ts DESC LIMIT 1"
                        ).fetchone()
                    finally:
                        _lrc_cont.close()
                    if _lrc_row:
                        _lrc_phase, _lrc_linreg, _lrc_ema, _lrc_ts = _lrc_row
                        _lrc_age = _lrc_time.time() - (_lrc_ts or 0)
                        if _lrc_age < 600:
                            # FIX 2026-10-04: relaxed — phase can lag behind momentum
                            # When linreg=LEAN_BULL + ema=ABOVE, phase may still say DECLINING
                            # Trust momentum indicators over lagging phase
                            # FIX 2026-10-05: ema AT counts — same transitional-state fix as _cont_bullish
                            _lrc_bullish = (_lrc_linreg in ('LEAN_BULL', 'BULL') and
                                            _lrc_ema in ('ABOVE', 'AT'))
                            if _lrc_bullish:
                                _lrc_bullish_override = True
                except Exception:
                    pass
                try:
                    # FIX brain_auditor 2026-10-14: prefer meta rsi_14 (DRIFT-E-safe) —
                    # live-5m let SEI@meta84.21 through (live-5m=53.9), hard_max_loss −0.23.
                    # Same pattern as LONG-MIDBAND fix. Fallback live-5m when meta absent.
                    _lrc_rsi = None
                    _lrc_meta = entry.get('signal_metadata')
                    if _lrc_meta:
                        try:
                            import json as _json_lrc
                            _lrc_md = _json_lrc.loads(_lrc_meta) if isinstance(_lrc_meta, str) else (_lrc_meta if isinstance(_lrc_meta, dict) else {})
                            _lrc_rsi = _lrc_md.get('rsi_14')
                        except Exception:
                            _lrc_rsi = None
                    if _lrc_rsi is None:
                        _lrc_rsi = compute_rsi(tkn, tf='5m', max_age_s=900)
                    if _lrc_rsi is not None and float(_lrc_rsi) > _dynamic_ceiling:
                        # FIX brain_auditor 2026-10-14: bullish override is BOUNDED by LONG_RSI_CEILING.
                        # Previously unbounded — LEAN_BULL+ABOVE flicker during failed EMA300 reclaim
                        # (08:15-08:30 today) let MON@78.1 / RUNE@79 / ACE@75.5 LONGs through →
                        # MON hard_max_loss −4.70%. 7d verify: 0 winners with meta RSI >75, 7 losers −$0.60.
                        # Override still serves its purpose in the Grade C/D tightening band (60-75).
                        # Grade A ceiling 80 untouched (CEO 2026-10-09).
                        if _lrc_bullish_override and float(_lrc_rsi) <= LONG_RSI_CEILING:
                            log(f"  ✅ [LONG-RSI-CEILING] {tkn}: LONG bypass — RSI {float(_lrc_rsi):.1f} > {_dynamic_ceiling} but BTC bullish (overbought = momentum)")
                        else:
                            log(f"  🚫 [LONG-RSI-CEILING] {tkn}: LONG blocked — RSI {float(_lrc_rsi):.1f} > {_dynamic_ceiling} (overbought — pullback risk, rr_mult={_rr_m:.2f}, meta-source)")
                            _tombstone_pending(tkn, direction, 'long-rsi-ceiling', dry)  # CEO label 20261030
                            continue
                except Exception:
                    pass  # non-fatal
            # ── SHORT BB dead zone: block SHORT at mid-upper band (noise zone) ──
            # 0.70-0.85 BB = not extreme enough for mean-reversion, not low enough for trend.
            # 7d: 17T 41.2%WR -$1.05. Other zones: 162T 57.8%WR +$3.77.
            if direction == 'SHORT' and SHORT_BB_DEAD_ZONE_MIN > 0:
                try:
                    _bb_meta = entry.get('signal_metadata')
                    if _bb_meta:
                        import json as _json_bb
                        _bb_data = _json_bb.loads(_bb_meta) if isinstance(_bb_meta, str) else (_bb_meta if isinstance(_bb_meta, dict) else {})
                        _bb_pos = _bb_data.get('bb_position')
                        if _bb_pos is not None and SHORT_BB_DEAD_ZONE_MIN <= _bb_pos <= SHORT_BB_DEAD_ZONE_MAX:
                            log(f"  🚫 [SHORT-BB-DEAD-ZONE] {tkn}: SHORT blocked — bb_position {_bb_pos:.4f} in [{SHORT_BB_DEAD_ZONE_MIN},{SHORT_BB_DEAD_ZONE_MAX}] (noise zone)")
                            _tombstone_pending(tkn, direction, 'short-bb-dead-zone', dry,
                                               src_contains=src or None)  # bb_position is per-entry → src-scoped
                            continue
                except Exception:
                    pass  # non-fatal
            # ── SHORT BB dead zone 2: block SHORT at mid band (chop zone) ──
            # 0.35-0.55 BB = chop, no edge. 25T 44%WR -$0.99/7d. Preserves 0.55-0.70 (70.6%WR +$0.95).
            if direction == 'SHORT' and SHORT_BB_DEAD_ZONE2_MIN > 0:
                try:
                    _bb_meta2 = entry.get('signal_metadata')
                    if _bb_meta2:
                        import json as _json_bb2
                        _bb_data2 = _json_bb2.loads(_bb_meta2) if isinstance(_bb_meta2, str) else (_bb_meta2 if isinstance(_bb_meta2, dict) else {})
                        _bb_pos2 = _bb_data2.get('bb_position')
                        if _bb_pos2 is not None and SHORT_BB_DEAD_ZONE2_MIN <= _bb_pos2 <= SHORT_BB_DEAD_ZONE2_MAX:
                            log(f"  🚫 [SHORT-BB-DEAD-ZONE2] {tkn}: SHORT blocked — bb_position {_bb_pos2:.4f} in [{SHORT_BB_DEAD_ZONE2_MIN},{SHORT_BB_DEAD_ZONE2_MAX}] (chop zone)")
                            _tombstone_pending(tkn, direction, 'short-bb-dead-zone2', dry,
                                               src_contains=src or None)  # bb_position is per-entry → src-scoped
                            continue
                except Exception:
                    pass  # non-fatal
            # ── Global spike filter LONG: block LONG after recent bearish 5m candle ──
            # Mirror of SHORT spike filter — prevents entering LONG at dump lows
            # EXEMPT: v3 pullback signals (accel-300-v3-long+) — bearish candle IS the pullback
            # EXEMPT: range_reversion_long — bearish candle IS the dip we're buying
            # CEO 2026-09-06: momentum signals exempt ONLY when price > EMA20 (uptrend)
            _is_v3_pullback = src and 'accel-300-v3-long' in src
            _is_range_rev_long = src and 'range-reversion-long' in src
            _is_momentum_signal = src and any(s in src for s in ['open-skies', 'pump-chain', 'coil-spring'])
            if direction == 'LONG' and SPIKE_FILTER_ENABLED and not _is_v3_pullback and not _is_range_rev_long:
                _conn_sf2 = None
                try:
                    _skip_long = False
                    _conn_sf2 = sqlite3.connect(CANDLES_DB, timeout=5)
                    _cur_sf2 = _conn_sf2.cursor()
                    # TREND FILTER: check if price > EMA20 (uptrend = healthy dip)
                    _cur_sf2.execute("""
                        SELECT close FROM candles_5m
                        WHERE token = ? AND is_closed = 1
                        ORDER BY ts DESC LIMIT 20
                    """, (tkn.upper(),))
                    _ema20_closes = [r[0] for r in _cur_sf2.fetchall()]
                    _in_uptrend = False
                    _effective_threshold = SPIKE_FILTER_5M_THRESHOLD
                    if len(_ema20_closes) >= 20:
                        _ema20 = sum(_ema20_closes) / 20
                        _current_price = _ema20_closes[0]
                        if _current_price > _ema20:
                            _in_uptrend = True
                            _effective_threshold *= 1.5  # 50% more room in uptrend
                    # CEO: momentum signals exempt ONLY in uptrend
                    if _is_momentum_signal and _in_uptrend:
                        log(f"  📈 [SPIKE-FILTER] {tkn}: momentum signal exempt (uptrend, price > EMA20)")
                    else:
                        _cur_sf2.execute("""
                            SELECT close, open FROM candles_5m
                            WHERE token = ? AND is_closed = 1
                            ORDER BY ts DESC LIMIT 3
                        """, (tkn.upper(),))
                        for _cl, _op in _cur_sf2.fetchall():
                            if _op and _op > 0 and (_op - _cl) / _op * 100 > _effective_threshold:
                                log(f"  🚫 [SPIKE-FILTER] {tkn}: LONG blocked — recent bearish 5m candle -{(_op-_cl)/_op*100:.3f}% > {_effective_threshold:.2f}%")
                                _skip_long = True
                                break
                    if not _skip_long:
                        # BUG-A CEO 2026-10-08: SPIKE-FILTER must not be stricter than
                        # documented LONG RSI ceilings. LONG_RSI_CEILING=85 (raised 70→85
                        # Oct 7 — RSI≥70 still prints). volume-breakout+ wins at RSI 70-95
                        # (VOLUME_BREAKOUT_LONG_RSI_CEILING=95). Blanket 100-SPIKE_FILTER_RSI_THRESHOLD
                        # (=70) was killing both before their own ceilings could allow them.
                        try:
                            from hermes_constants import LONG_RSI_CEILING, VOLUME_BREAKOUT_LONG_RSI_CEILING
                            _spike_rsi_ceiling = LONG_RSI_CEILING
                            if src and 'volume-breakout' in (src or '').lower():
                                _spike_rsi_ceiling = VOLUME_BREAKOUT_LONG_RSI_CEILING
                        except Exception:
                            _spike_rsi_ceiling = 100 - SPIKE_FILTER_RSI_THRESHOLD
                        _cur_sf2.execute("""
                            SELECT close FROM candles_5m
                            WHERE token = ? AND is_closed = 1
                            ORDER BY ts DESC LIMIT 15
                        """, (tkn.upper(),))
                        _closes_l = [r[0] for r in _cur_sf2.fetchall()]
                        if len(_closes_l) >= 15:
                            # FIX 2026-10-05 (bug_hunter): DESC-ordered closes — i+1 is older (was i-1, RSI inverted)
                            _deltas_l = [_closes_l[i] - _closes_l[i+1] for i in range(len(_closes_l)-1)]
                            _gains_l = [d if d > 0 else 0 for d in _deltas_l[-14:]]
                            _losses_l = [-d if d < 0 else 0 for d in _deltas_l[-14:]]
                            _ag_l = sum(_gains_l) / 14
                            _al_l = sum(_losses_l) / 14
                            if _al_l == 0 and _ag_l > 0:
                                # All gains, no losses → RSI = 100 (max overbought) → block LONG
                                log(f"  🚫 [SPIKE-FILTER] {tkn}: LONG blocked — RSI 100.0 > {_spike_rsi_ceiling} (no losses in 14 periods)")
                                _skip_long = True
                            elif _al_l > 0:
                                _rsi_l = 100 - (100 / (1 + _ag_l / _al_l))
                                if _rsi_l > _spike_rsi_ceiling:
                                    log(f"  🚫 [SPIKE-FILTER] {tkn}: LONG blocked — RSI {_rsi_l:.1f} > {_spike_rsi_ceiling}")
                                    _skip_long = True
                    if _skip_long:
                        _tombstone_pending(tkn, direction, 'spike-filter-long', dry)  # CEO label 20261030
                        continue
                except Exception:
                    pass
                finally:
                    if _conn_sf2:
                        try:
                            _conn_sf2.close()
                        except Exception:
                            pass
            # ── Global SHORT velocity filter (backtested: vel>0.1% OR last3_green>=3 → 12% WR) ──
            # CEO Fix3 2026-10-02: bear-gated downtrend exemption — mirror spike filter.
            # In confirmed bear structure, positive 5h vel / green candles are pullbacks inside a
            # downtrend, not reversal risk. Exemption is bear-structure-gated, NOT blanket.
            if direction == 'SHORT' and SHORT_VEL_FILTER_ENABLED:
                _skip_vel = False
                try:
                    import os as _vel_os
                    _vel_cont = sqlite3.connect(_vel_os.path.join(HERMES_DATA, 'continuum.db'), timeout=3)
                    try:
                        _vel_row = _vel_cont.execute(
                            "SELECT market_phase, linreg_direction, ema300_position "
                            "FROM continuum_states WHERE token='BTC' ORDER BY ts DESC LIMIT 1"
                        ).fetchone()
                    finally:
                        _vel_cont.close()
                    if _vel_row:
                        _vel_phase, _vel_linreg, _vel_ema = _vel_row
                        if (_vel_linreg in ('BEAR', 'LEAN_BEAR') or
                                _vel_phase in ('DECLINING', 'STORMY') or
                                _vel_ema == 'BELOW'):
                            _skip_vel = True
                            log(f"  ✅ [VEL-FILTER] {tkn}: SHORT — vel filter SKIPPED (BTC={_vel_phase}+{_vel_linreg}+{_vel_ema}, pullback in downtrend)")
                except Exception as e:
                    log(f"  ⚠️ [VEL-FILTER] {tkn}: downtrend check failed: {e}", 'WARN')
                if not _skip_vel:
                    _conn_vel = None
                    try:
                        import sqlite3 as _sqlite3_vel
                        _conn_vel = _sqlite3_vel.connect(CANDLES_DB, timeout=5)
                        _cur_vel = _conn_vel.cursor()
                        _cur_vel.execute("""
                            SELECT close FROM candles_5m
                            WHERE token = ? AND is_closed = 1
                            ORDER BY ts DESC LIMIT 10
                        """, (tkn.upper(),))
                        _vel_closes = [r[0] for r in _cur_vel.fetchall()]
                        _cur_vel.close()
                        if len(_vel_closes) >= 6:
                            _vel_5h = (_vel_closes[0] - _vel_closes[5]) / _vel_closes[5] * 100 if _vel_closes[5] > 0 else 0
                            # Check newest N candles for green (DESC order: [0]=newest)
                            # NOTE: range must match threshold — was range(3) with threshold=5 = dead code
                            _lastN_green = sum(1 for i in range(SHORT_VEL_FILTER_GREEN_THRESHOLD) if i + 1 < len(_vel_closes) and _vel_closes[i] > _vel_closes[i + 1])
                            if _vel_5h > SHORT_VEL_FILTER_VEL_THRESHOLD or _lastN_green >= SHORT_VEL_FILTER_GREEN_THRESHOLD:
                                log(f"  🚫 [VEL-FILTER] {tkn}: SHORT blocked — vel={_vel_5h:+.3f}% lastNg={_lastN_green}")
                                _tombstone_pending(tkn, direction, 'vel-filter-short', dry,
                                                   src_contains=src or None)
                                continue
                    except Exception:
                        pass  # non-fatal
                    finally:
                        if _conn_vel:
                            try:
                                _conn_vel.close()
                            except Exception:
                                pass
            # ── Pump-chain LONG velocity filter: block LONG when token 30m velocity declining ──
            # D4 R4 deadband (CEO GO 2026-10-12): vel < PUMP_CHAIN_VEL_30M_MIN (-0.3%), not vel<0.
            # Founding claim "ALL 10 losses neg vel / ALL 26 winners pos" FALSIFIED (AIXBT +4.59%
            # entered at vel -0.21%). Mirror of SHORT_VEL_FILTER_VEL_THRESHOLD=0.3 precedent (Aug 16).
            if direction == 'LONG' and 'pump-chain' in (src or ''):
                from hermes_constants import PUMP_CHAIN_VEL_30M_MIN
                log(f"  🔍 [PUMP-CHAIN-VEL-CHECK] {tkn}: checking LONG velocity filter")
                _conn_vel_30 = None
                try:
                    _conn_vel_30 = sqlite3.connect(CANDLES_DB, timeout=5)
                    _cur_vel_30 = _conn_vel_30.cursor()
                    _cur_vel_30.execute("""
                        SELECT close FROM candles_5m
                        WHERE token = ? AND is_closed = 1
                        ORDER BY ts DESC LIMIT 6
                    """, (tkn.upper(),))
                    _vel_30_closes = [r[0] for r in _cur_vel_30.fetchall()]
                    _cur_vel_30.close()
                    if len(_vel_30_closes) >= 6 and _vel_30_closes[-1] > 0:
                        _vel_30m = (_vel_30_closes[0] - _vel_30_closes[-1]) / _vel_30_closes[-1] * 100
                        log(f"  🔍 [PUMP-CHAIN-VEL-CHECK] {tkn}: vel_30m={_vel_30m:+.3f}%")
                        if _vel_30m < PUMP_CHAIN_VEL_30M_MIN:
                            log(f"  🚫 [PUMP-CHAIN-VEL] {tkn}: LONG blocked — 30m vel={_vel_30m:+.3f}% < {PUMP_CHAIN_VEL_30M_MIN}% (token declining)")
                            _tombstone_pending(tkn, direction, 'pump-chain-vel', dry,
                                               src_contains=['pump-chain', 'pump_chain'])  # FIX-A (autopsy 20261030): last-lying gate
                            continue
                except Exception:
                    pass  # non-fatal
                finally:
                    if _conn_vel_30:
                        try:
                            _conn_vel_30.close()
                        except Exception:
                            pass
            # ── Pump-chain SHORT velocity filter: block SHORT when token 30m velocity rising ──
            # Mirror of LONG filter with same deadband (D4 R4): block if vel > +0.3%, not vel>0.
            if direction == 'SHORT' and 'pump-chain' in (src or ''):
                from hermes_constants import PUMP_CHAIN_VEL_30M_MIN
                try:
                    _conn_vel_30s = sqlite3.connect(CANDLES_DB, timeout=5)
                    _cur_vel_30s = _conn_vel_30s.cursor()
                    _cur_vel_30s.execute("""
                        SELECT close FROM candles_5m
                        WHERE token = ? AND is_closed = 1
                        ORDER BY ts DESC LIMIT 6
                    """, (tkn.upper(),))
                    _vel_30_closes_s = [r[0] for r in _cur_vel_30s.fetchall()]
                    _cur_vel_30s.close()
                    if len(_vel_30_closes_s) >= 6 and _vel_30_closes_s[0] > 0 and _vel_30_closes_s[-1] > 0:
                        _vel_30m_s = (_vel_30_closes_s[0] - _vel_30_closes_s[-1]) / _vel_30_closes_s[-1] * 100
                        if _vel_30m_s > -PUMP_CHAIN_VEL_30M_MIN:
                            log(f"  🚫 [PUMP-CHAIN-VEL-SHORT] {tkn}: SHORT blocked — 30m vel={_vel_30m_s:+.3f}% > {-PUMP_CHAIN_VEL_30M_MIN:+.3f}% (token rising)")
                            _tombstone_pending(tkn, direction, 'pump-chain-vel-short', dry,
                                               src_contains=['pump-chain', 'pump_chain'])
                            continue
                except Exception:
                    pass  # non-fatal
                finally:
                    try:
                        _conn_vel_30s.close()
                    except Exception:
                        pass
                # ── Rise 1M filter: block SHORT when 2+ consecutive rising 1m candles ──
                # Independent audit verified: kills 9 wins, catches 16 losses, net=+$2.09
                # Catches late-entry pattern (price already bouncing before SHORT)
                try:
                    _conn_rise_1m = sqlite3.connect(CANDLES_DB, timeout=5)
                    _cur_rise_1m = _conn_rise_1m.cursor()
                    _cur_rise_1m.execute("""
                        SELECT close FROM candles_1m
                        WHERE token = ?
                        ORDER BY ts DESC LIMIT 10
                    """, (tkn.upper(),))
                    _rise_1m_closes = [r[0] for r in _cur_rise_1m.fetchall()]
                    _cur_rise_1m.close()
                    if len(_rise_1m_closes) >= 2:
                        _rise_count = 0
                        for _ri in range(len(_rise_1m_closes) - 1):
                            if _rise_1m_closes[_ri] > _rise_1m_closes[_ri + 1]:
                                _rise_count += 1
                            else:
                                break
                        if _rise_count >= 2:
                            log(f"  🚫 [PUMP-CHAIN-RISE1M-SHORT] {tkn}: SHORT blocked — rise_1m={_rise_count} >= 2 (late entry, price already bouncing)")
                            _tombstone_pending(tkn, direction, 'pump-chain-rise1m-short', dry,
                                               src_contains=['pump-chain', 'pump_chain'])
                            continue
                except Exception:
                    pass  # non-fatal
                finally:
                    try:
                        _conn_rise_1m.close()
                    except Exception:
                        pass
            # ── Volatility floor filter: block low-vol entries (no energy = no trade) ──
            vol_ok = check_volatility_floor(tkn)
            if vol_ok == 0.0:
                log(f"  🚫 [VOL-FLOOR] {tkn}: blocked — price volatility too low (<0.30%)")
                _tombstone_pending(tkn, direction, 'vol-floor', dry,
                                   src_contains=src or None)
                continue
            # ── SL Zone filter: block entries near death zones ────────────────────────
            # Checks if entry price is too close to a known SL zone (previous stops).
            # LONG blocked near RESISTANCE zones (previous LONG stops above).
            # SHORT blocked near SUPPORT zones (previous SHORT stops below).
            try:
                from sl_zones import entry_distance_filter
                from hermes_constants import (
                    CONTRARIAN_ZONE_ENABLED, CONTRARIAN_ZONE_MIN_STRENGTH,
                    CONTRARIAN_ZONE_MIN_HITS, CONTRARIAN_ZONE_MAX_DISTANCE_PCT,
                    CONTRARIAN_ZONE_POSITION_SIZE_MULT
                )
                _conn_slz = sqlite3.connect(CANDLES_DB, timeout=5)
                try:
                    _cur_slz = _conn_slz.cursor()
                    _cur_slz.execute("""
                        SELECT close FROM candles_5m
                        WHERE token = ? AND is_closed = 1
                        ORDER BY ts DESC LIMIT 1
                    """, (tkn.upper(),))
                    _slz_row = _cur_slz.fetchone()
                    _cur_slz.close()
                finally:
                    _conn_slz.close()
                if _slz_row and _slz_row[0] and _slz_row[0] > 0:
                    _slz_price = _slz_row[0]
                    _slz_atr_pct = _atr_cache.get(tkn.upper(), (None,))[0]
                    _slz_atr = _slz_price * (_slz_atr_pct / 100) if _slz_atr_pct else _slz_price * 0.01
                    _slz_pass, _slz_score, _slz_reason, _slz_zone = entry_distance_filter(
                        tkn.upper(), direction, _slz_price, _slz_atr
                    )
                    if not _slz_pass:
                        _do_contrarian = False
                        if (CONTRARIAN_ZONE_ENABLED and _slz_zone is not None
                                and _slz_zone.strength >= CONTRARIAN_ZONE_MIN_STRENGTH
                                and _slz_zone.hit_count >= CONTRARIAN_ZONE_MIN_HITS):
                            _cz_dist = abs(_slz_zone.center - _slz_price) / _slz_price * 100
                            if _cz_dist <= CONTRARIAN_ZONE_MAX_DISTANCE_PCT:
                                _contrarian_dir = 'LONG' if direction == 'SHORT' else 'SHORT'
                                log(f"  🔄 [CONTRARIAN-ZONE] {tkn}: {direction} → {_contrarian_dir} "
                                    f"(zone={_slz_zone.center:.4f}, str={_slz_zone.strength:.2f}, "
                                    f"hits={_slz_zone.hit_count}, dist={_cz_dist:.2f}%)")
                                direction = _contrarian_dir
                                entry['direction'] = _contrarian_dir
                                # Fix 1: drop stale penalty_product (computed for old direction)
                                entry.pop('penalty_product', None)
                                entry['contrarian'] = True
                                entry['zone_center'] = _slz_zone.center
                                entry['zone_strength'] = _slz_zone.strength
                                _do_contrarian = True
                        if not _do_contrarian:
                            log(f"  🚫 [SL-ZONE] {tkn} {direction}: BLOCKED — {_slz_reason}")
                            _tombstone_pending(tkn, direction, 'sl-zone', dry,
                                               src_contains=src or None)
                            continue
            except ImportError:
                pass  # sl_zones not available
            except Exception as e:
                log(f"  ⚠️ [SL-ZONE] Filter error: {e}", 'WARN')  # log instead of silent swallow
            # ── Source blacklist filter (mirrors signal_schema.validate_source) ─────────
            # Uses validate_source() for correct handling:
            # 1. Exact match: whole source in blacklist → block
            # 2. 3+ signals: if blacklist combo is subset → ALLOW
            # 3. vel-hermes+ blocked via sentinel suffix-agnostic match
            from signal_schema import validate_source
            src = src.strip() if src else ''
            if validate_source(src) == 'unknown':
                log(f"  🚫 [HOTSET-FILTER] {tkn}: blocked — source '{src}' in blacklist")
                _tombstone_pending(tkn, direction, 'source-blacklist', dry,
                                   src_contains=src or None)
                continue
            source_parts = [p.strip() for p in (src or '').split(',') if p.strip()]
            # ── DISABLED-COMPONENT GUARD (hotset filter) ──────────────────────────
            if any(is_component_disabled(p) for p in source_parts):
                log(f"  🚫 [HOTSET-DISABLED] {tkn}: blocked — source '{src}' contains disabled component")
                _tombstone_pending(tkn, direction, 'disabled-component', dry,
                                   src_contains=src or None)
                continue
            # ── CONFLUENCE CHECK ──────────────────────────────────────────────────
            # Previously required RS as a hard gate here (line 929-937).
            # Removed 2026-08-06 — confluence gate at line 573-608 already requires
            # 2+ unique signal types. No per-type hard requirements.
            # ── Trend purity bonus: major confidence boost when present ─────────────
            # trend_purity is no longer a hard requirement — it's a scoring bonus.
            # Signals with trend_purity+ (LONG) or trend_purity- (SHORT) get +50% source weight.
            # This rewards trend-confirmed entries without blocking trend-agnostic ones.
            has_trend_purity = ('trend_purity+' in source_parts or 'trend_purity-' in source_parts)
            tp_bonus_mult = 1.50 if has_trend_purity else 1.0
            # ── OC Signal Block (2026-04-29) ─────────────────────────────────────────
            # oc_pending/oc_rsi signals are generated by OpenClaw's external system
            # and should NOT drive Hermes trades on their own.
            # HOWEVER: they CAN contribute to confluence (the 2+ source requirement).
            # If this combo has at least one real (non-OC) source, let it through —
            # the OC contribution is valid confluence even if the final direction
            # is ultimately driven by real indicators (pct-hermes, macd-accel, etc.).
            # Only block if the combo is PURELY OC-driven (no real source overlap).
            sig_type = entry.get('signal_type', '')
            if sig_type in ('oc_pending', 'oc_rsi'):
                # Check if any source component is a real (non-OC) signal
                oc_only = True
                for p in source_parts:
                    if not p.startswith('oc_'):
                        oc_only = False
                        break
                if oc_only:
                    log(f"  🚫 [HOTSET-FILTER] {tkn}: blocked — OC-only combo (no real source confluence)")
                    _tombstone_pending(tkn, direction, 'oc-only', dry,
                                       src_contains=src or None)
                    continue
                # Else: has real confluence — let it through
            # Skip tokens that already have an open position — prevents ghost
            # APPROVED signals that block all future real trades for this token
            if tkn.lower() in open_tokens:
                log(f"  🚫 [HOTSET-FILTER] {tkn}: blocked — already has open position")
                _tombstone_pending(tkn, direction, 'open-position', dry,
                                   src_contains=src or None)
                continue
            # ── Flip eviction: skip tokens recently cascade-flipped ───────────────
            # cascade_flip_helpers.mark_token_flipped() sets hotset_evicted=True
            # for ~10 minutes after a flip so signal_compactor doesn't add a
            # redundant second position while the post-flip position is proving itself.
            try:
                from cascade_flip_helpers import is_token_evicted, clear_expired_evictions
                clear_expired_evictions()  # clean up any deadlines that have passed
                if is_token_evicted(tkn):
                    log(f"  🚫 [HOTSET-FILTER] {tkn}: blocked — recently flipped (eviction active)")
                    _tombstone_pending(tkn, direction, 'token-evicted', dry,
                                       src_contains=src or None)
                    continue
            except Exception:
                pass  # non-fatal — helper may not be available in all environments
            # ── Per-coin WR filter (2026-05-11) ─────────────────────────────────
            # Block tokens with <50% WR and ≥3 trades — prevents signal_compactor
            # from building hot-set entries for tokens that decider_run would
            # block anyway. Stops the feedback loop of selecting losers.
            wr, wr_count = _get_token_wr(tkn, direction)
            if wr < TOKEN_WR_THRESHOLD and wr_count >= TOKEN_WR_MIN_SAMPLE:
                log(f"  🚫 [HOTSET-FILTER] {tkn}: {direction} blocked — WR={wr:.0f}% ({wr_count} trades)")
                _tombstone_pending(tkn, direction, 'token-wr', dry,
                                   src_contains=src or None)
                continue
            # CRITICAL DEBUG: log every entry entering hotset_final — catch single-source bypass
            src_parts = [p.strip() for p in (src or '').split(',') if p.strip()]
            # ── EMA300-DIP-LONG RE-VALIDATION (2026-09-09) ──────────────────
            # FIX: Signals bypass detection function when emitted directly (not preserved)
            # Re-run detection to verify signal still passes new filters
            if src == 'ema300-dip-long' and direction.upper() == 'LONG':
                log(f"  🔍 [REVALIDATE-CHECK] {tkn}:{direction} ema300-dip-long — checking...")
                try:
                    from signals.ema300_dip_long import detect_ema300_dip_long, _get_candles_1m
                    _re_candles = _get_candles_1m(tkn)
                    if _re_candles and len(_re_candles) >= 500:
                        _re_price = entry.get('price', 0)
                        _re_result = detect_ema300_dip_long(tkn, _re_candles, _re_price)
                        if _re_result is None:
                            log(f"  🚫 [HOTSET-FINAL-REVALIDATE-BLOCK] {tkn}:{direction} ema300-dip-long — detection function returned None (filters not passed)")
                            continue
                        else:
                            log(f"  ✅ [REVALIDATE-PASS] {tkn}:{direction} ema300-dip-long — detection function passed")
                    else:
                        log(f"  ⚠️ [REVALIDATE-SKIP] {tkn}:{direction} insufficient candles ({len(_re_candles) if _re_candles else 0})")
                except Exception as _re_e:
                    log(f"  ⚠️ [HOTSET-FINAL-REVALIDATE-ERROR] {tkn}:{direction} re-validation failed: {_re_e}")
            # ── FINAL CONFLUENCE GUARD (2026-05-12) ─────────────────────────────────
            # This is the last line of defense: even if a single-source entry somehow
            # passed _filter_safe_prev_hotset (preservation path) or the DB query path,
            # it is HARD-BLOCKED here before entering hotset_final.
            # BUG FIX: MERL/ME/BRETT executed single-source (accel-300+) at 16:49 on May 12.
            # The confluence gate at Step 2 (line 537) and _filter_safe_prev_hotset both
            # have the correct logic, but a race condition or DB state edge case allowed
            # single-source entries to slip through into hotset_final. This guard
            # catches that edge case permanently.
            if CONFLUENCE_REQUIRED and len(src_parts) < 2:
                # ponytail: backtested standalone bypass — matches Step 2 gate (line 726)
                bare_src = re.sub(r'\d+$', '', src.rstrip('+-')) if src else ''
                # FIX: also check rstripped-only version (without digit strip)
                # 'pump-chain-v5' → bare_src='pump-chain-v' (digit stripped, WRONG)
                #               → _src_stripped='pump-chain-v5' (correct match)
                _src_stripped = src.rstrip('+-') if src else ''
                if bare_src in STANDALONE_BYPASS_SIGNALS or _src_stripped in STANDALONE_BYPASS_SIGNALS:
                    log(f"  ➡️  [HOTSET-FINAL-BYPASS] {tkn}:{direction} backtested standalone ({src}) allowed at final guard")
                    # ── Contrarian flip: trend_momentum_near_sma ────────────────
                    # This signal is consistently wrong — LONG loses, SHORT wins.
                    # Flip: LONG→SHORT, SHORT→LONG. Must happen here too because
                    # standalone signals bypass the confluence gate flip (line 765).
                    if bare_src == 'trend_momentum_near_sma':
                        original_dir = direction
                        direction = 'SHORT' if direction.upper() == 'LONG' else 'LONG'
                        entry['direction'] = direction
                        # Fix 1: drop stale penalty_product (computed for old direction)
                        entry.pop('penalty_product', None)
                        log(f"  🔄 [CONTRARIAN-FLIP-FINAL] {tkn}: {original_dir}→{direction} (trend_momentum_near_sma always wrong)")
                elif ACCEL_300_STANDALONE_BYPASS_ENABLED and src.startswith('accel-300'):
                    log(f"  ➡️  [HOTSET-FINAL-BYPASS] {tkn}:{direction} accel-300 standalone ({src}) allowed at final guard")
                # ── ichimoku LONG standalone bypass (CEO 2026-10-20) ──────────
                elif ('ichimoku' in bare_src and direction.upper() == 'LONG'):
                    try:
                        from hermes_constants import ICHIMOKU_LONG_BYPASS_ENABLED
                        if ICHIMOKU_LONG_BYPASS_ENABLED:
                            log(f"  ➡️  [HOTSET-FINAL-BYPASS] {tkn}:{direction} ichimoku LONG bypass (CEO 2026-10-20) at final guard")
                        else:
                            log(f"  🚫 [HOTSET-FINAL-BLOCK] {tkn}:{direction} SINGLE-SOURCE BLOCKED at final guard — ichimoku bypass disabled")
                            continue
                    except ImportError:
                        log(f"  🚫 [HOTSET-FINAL-BLOCK] {tkn}:{direction} SINGLE-SOURCE BLOCKED at final guard — ichimoku import failed")
                        continue
                elif CONFLUENCE_NEUTRAL_RELAX:
                    _r4h, _ = get_regime_4h(tkn)
                    bare_src_final = re.sub(r'\d+$', '', src.rstrip('+-')) if src else ''
                    _src_stripped_final = src.rstrip('+-') if src else ''
                    if _r4h == 'NEUTRAL' and (bare_src_final in STANDALONE_BYPASS_SIGNALS or _src_stripped_final in STANDALONE_BYPASS_SIGNALS):
                        log(f"  ➡️  [HOTSET-FINAL-BYPASS] {tkn}:{direction} NEUTRAL-relax: standalone bypass ({bare_src_final}) at final guard (4h={_r4h})")
                    else:
                        log(f"  🚫 [HOTSET-FINAL-BLOCK] {tkn}:{direction} SINGLE-SOURCE BLOCKED at final guard — src='{src}' (4h={_r4h}, not standalone bypass)")
                        continue
                else:
                    log(f"  🚫 [HOTSET-FINAL-BLOCK] {tkn}:{direction} SINGLE-SOURCE BLOCKED at final guard — src='{src}' (this should never happen — investigate confluence gate or preservation path)")
                    continue
            elif not CONFLUENCE_REQUIRED and len(src_parts) < 2:
                log(f"  ➡️  [HOTSET-FINAL-ALLOW] {tkn}:{direction} single-source allowed (CONFLUENCE_REQUIRED=False) — src='{src}'")
            
            log(f"  ➡️  [HOTSET-FINAL-ADD] {tkn}:{direction} src='{src}' parts={src_parts} parts_count={len(src_parts)} conf={entry.get('confidence')} score={entry.get('score',0):.2f}")
            hotset_final.append(entry)
            # ── signal_history write (replaces defunct ai_decider path) ─────────
            # Survived final guard → record for trade_patterns bridge on close.
            try:
                _sh_conn = sqlite3.connect(RUNTIME_DB, timeout=5)
                try:
                    _sh_cur = _sh_conn.cursor()
                    _sh_cur.execute("""
                        INSERT INTO signal_history
                            (token, direction, signal_type, compact_round, survived,
                             score_before, score_after, reason, trade_id)
                        VALUES (?, ?, ?, ?, 1, ?, ?, ?, NULL)
                    """, (
                        tkn.upper(), direction.upper(),
                        (entry.get('signal_type') or src or 'unknown')[:80],
                        int(entry.get('compact_rounds') or entry.get('compact_round') or 0),
                        float(entry.get('score') or 0),
                        float(entry.get('score') or 0),
                        f"hotset_final:{(src or '')[:60]}",
                    ))
                    _sh_conn.commit()
                finally:
                    _sh_conn.close()
            except Exception as _sh_err:
                log(f"  ⚠️ [SIGNAL-HISTORY] write failed for {tkn}:{direction}: {_sh_err}", "WARN")

        # ── Step 12: Preserve previous hotset entries that didn't make it from DB ──
        # FIX (2026-04-27): Always run _filter_safe_prev_hotset and merge with DB entries.
        # Previously: if hotset_final was non-empty, prev_hotset was DISCARDED entirely.
        # This caused breakout_engine entries (not in DB) to be dropped when DB had signals.
        # Now: preserve prev entries that pass safety + staleness, merge with DB entries
        # per token:direction, keeping the higher-scoring entry.
        preserved = _filter_safe_prev_hotset(prev_hotset)
        if preserved:
            # Bug-10 fix: open one connection, reuse for all preserved entries.
            # Subagent review: commit AFTER the loop (atomic), reuse one cursor.
            _upsert_conn = sqlite3.connect(RUNTIME_DB, timeout=30)
            try:
                _cur = _upsert_conn.cursor()
                try:
                    # Build keyed dict of DB entries for merge
                    db_by_key = {f"{e['token']}:{e['direction']}": e for e in hotset_final}
                    # For each preserved entry: if no DB entry exists for that token:direction,
                    # add it; if DB entry exists, keep the one with higher score
                    for pe in preserved:
                        key = f"{pe['token']}:{pe['direction']}"
                        existing = db_by_key.get(key)
                        # ── FINAL CONFLUENCE GUARD for preserved entries (2026-05-12) ─────────
                        # Preserved entries passed _filter_safe_prev_hotset which has a confluence
                        # check. But when they merge with DB entries (existing), the merged entry
                        # could theoretically become single-source if the DB entry has a conflicting
                        # single source. This guard ensures the merged entry still has 2+ sources.
                        #
                        # SCOPE NOTE (bug_hunter 2026-10-12): preserved prev_hotset entries merged
                        # here sit OUTSIDE the compactor pre-filter loop, so they do NOT run the
                        # approval-time vol-gate override check added for BUG-052 (the
                        # [VOL-GATE-BYPASS] 0.0 check near line 3267). A preserved bb-squeeze+ LONG
                        # in EXTREME could therefore re-enter the hotset here each cycle without
                        # being dropped at approval.
                        #
                        # This is NOT a live gap, but the exec backstop is a DIFFERENT gate than the
                        # one missing here: decider_run.py does NOT call VOL-GATE-BYPASS /
                        # _get_signal_type_mult at execution. Instead preserved dead-habitat entries
                        # are caught by should_trade_v2 (decider_run.py:1655), which (a) skips any
                        # non-structural signal in EXTREME ("storm: ATR>1.5%") and (b) hard-SKIPs
                        # when get_combined_multiplier==0.0 ("regime_block: banned"). That gate is
                        # strictly stronger than the DRIFT-A override, so no position opens and no
                        # false-EXECUTED row is created — correctness does not depend on the approval
                        # block being comprehensive.
                        #
                        # The only real residual is per-cycle CHURN (re-score + re-log each pass),
                        # not a money leak. Mirror the vol-gate override here only to cut that churn.
                        pe_src = pe.get('source', '')
                        pe_parts = [p.strip() for p in (pe_src or '').split(',') if p.strip()]
                        if CONFLUENCE_REQUIRED and len(pe_parts) < 2:
                            bare_pe = re.sub(r'\d+$', '', pe_src.rstrip('+-')) if pe_src else ''
                            if bare_pe in STANDALONE_BYPASS_SIGNALS:
                                log(f"  ➡️  [PRESERVE-MERGE-BYPASS] {pe['token']}:{pe['direction']} backtested standalone ({pe_src}) allowed at merge")
                                # ── Contrarian flip for preserved entries ──────────
                                if bare_pe == 'trend_momentum_near_sma':
                                    original_dir = pe['direction']
                                    pe['direction'] = 'SHORT' if pe['direction'].upper() == 'LONG' else 'LONG'
                                    # Fix 1: drop stale penalty_product (computed for old direction)
                                    pe.pop('penalty_product', None)
                                    key = f"{pe['token']}:{pe['direction']}"
                                    log(f"  🔄 [CONTRARIAN-FLIP-PRESERVE] {pe['token']}: {original_dir}→{pe['direction']} (trend_momentum_near_sma always wrong)")
                            elif ACCEL_300_STANDALONE_BYPASS_ENABLED and pe_src.startswith('accel-300'):
                                log(f"  ➡️  [PRESERVE-MERGE-BYPASS] {pe['token']}:{pe['direction']} accel-300 standalone ({pe_src}) allowed at merge")
                            # ── ichimoku LONG standalone bypass (CEO 2026-10-20) ──
                            elif ('ichimoku' in bare_pe and pe['direction'].upper() == 'LONG'):
                                try:
                                    from hermes_constants import ICHIMOKU_LONG_BYPASS_ENABLED
                                    if ICHIMOKU_LONG_BYPASS_ENABLED:
                                        log(f"  ➡️  [PRESERVE-MERGE-BYPASS] {pe['token']}:{pe['direction']} ichimoku LONG bypass (CEO 2026-10-20) at merge")
                                    else:
                                        log(f"  🚫 [PRESERVE-MERGE-BLOCK] {pe['token']}:{pe['direction']} SINGLE-SOURCE BLOCKED at merge — ichimoku bypass disabled")
                                        continue
                                except ImportError:
                                    log(f"  🚫 [PRESERVE-MERGE-BLOCK] {pe['token']}:{pe['direction']} SINGLE-SOURCE BLOCKED at merge — ichimoku import failed")
                                    continue
                            else:
                                log(f"  🚫 [PRESERVE-MERGE-BLOCK] {pe['token']}:{pe['direction']} SINGLE-SOURCE BLOCKED at merge — src='{pe_src}' — investigate _filter_safe_prev_hotset confluence check")
                                continue
                        elif not CONFLUENCE_REQUIRED and len(pe_parts) < 2:
                            log(f"  ➡️  [PRESERVE-MERGE-ALLOW] {pe['token']}:{pe['direction']} single-source allowed (CONFLUENCE_REQUIRED=False) — src='{pe_src}'")
                        # ── DISABLED-COMPONENT GUARD ──────────────────────────────────────
                        # FIX (2026-08-08): Preserved entries with disabled components were
                        # re-inserted without checking *_ENABLED flags. E.g. ma100-cross-
                        # (MA_100_CROSS_MINUS_ENABLED=False) still appeared in combos.
                        _has_disabled = any(is_component_disabled(p) for p in pe_parts)
                        if _has_disabled:
                            log(f"  🚫 [PRESERVE-DISABLED-BLOCK] {pe['token']}:{pe['direction']} src='{pe_src}' — contains disabled component(s)")
                            continue
                        # ── EMA300-DIP-LONG RE-VALIDATION (2026-09-09) ──────────────────
                        # FIX: Preserved entries bypass detection function — stale filters slip through
                        # Re-run detection to verify signal still passes new filters
                        if pe_src == 'ema300-dip-long' and pe.get('direction', '').upper() == 'LONG':
                            try:
                                from signals.ema300_dip_long import detect_ema300_dip_long, _get_candles_1m
                                _re_candles = _get_candles_1m(pe['token'])
                                if _re_candles and len(_re_candles) >= 500:
                                    _re_price = pe.get('price', 0)
                                    _re_result = detect_ema300_dip_long(pe['token'], _re_candles, _re_price)
                                    if _re_result is None:
                                        log(f"  🚫 [PRESERVE-REVALIDATE-BLOCK] {pe['token']}:{pe['direction']} ema300-dip-long — detection function returned None (filters not passed)")
                                        continue
                            except Exception as _re_e:
                                log(f"  ⚠️ [PRESERVE-REVALIDATE-ERROR] {pe['token']}:{pe['direction']} re-validation failed: {_re_e}")
                        # ── SPIKE FILTER for preserved SHORT entries ──────────────────────
                        # FIX: Preserved entries skip pre-filter, so oversold SHORT signals
                        # (RSI < 30) slip through and get stopped out (BLUR/BCH pattern).
                        from hermes_constants import SPIKE_FILTER_ENABLED as _SPIKEEnabled, SPIKE_FILTER_RSI_THRESHOLD as _SpikeRSI
                        if pe.get('direction', '').upper() == 'SHORT' and _SPIKEEnabled:
                            try:
                                _sf_conn = sqlite3.connect(CANDLES_DB, timeout=5)
                                _sf_cur = _sf_conn.cursor()
                                _sf_cur.execute("""
                        SELECT close FROM candles_1m
                        WHERE token = ? AND is_closed = 1
                        ORDER BY ts DESC LIMIT 15
                                """, (pe['token'].upper(),))
                                _sf_closes = [r[0] for r in _sf_cur.fetchall()]
                                _sf_conn.close()
                                if len(_sf_closes) >= 15:
                                    # FIX 2026-10-05 (bug_hunter): DESC-ordered closes — i+1 is older (was i-1, RSI inverted)
                                    _sf_deltas = [_sf_closes[i] - _sf_closes[i+1] for i in range(len(_sf_closes)-1)]
                                    _sf_gains = [d if d > 0 else 0 for d in _sf_deltas[-14:]]
                                    _sf_losses = [-d if d < 0 else 0 for d in _sf_deltas[-14:]]
                                    _sf_ag = sum(_sf_gains) / 14
                                    _sf_al = sum(_sf_losses) / 14
                                    if _sf_al > 0:
                                        _sf_rsi = 100 - (100 / (1 + _sf_ag / _sf_al))
                                        if _sf_rsi < _SpikeRSI:
                                            log(f"  🚫 [PRESERVE-SPIKE-BLOCK] {pe['token']} SHORT preserved entry blocked — RSI {_sf_rsi:.1f} < {_SpikeRSI}")
                                            continue
                            except Exception:
                                pass  # non-fatal — let signal through on DB error
                        # ── CHOP FILTER for preserved entries ────────────────────────────────
                        # FIX (2026-09-10): Preserved entries bypass CHOP filter, allowing
                        # momentum signals to fire in choppy markets (GRASS loss #15202).
                        from hermes_constants import CHOP_DETECTOR_ENABLED
                        if CHOP_DETECTOR_ENABLED:
                            try:
                                from chop_detector import get_regime as _chop_get_regime, should_trade_signal as _chop_should_trade
                                _chop_regime_p = _chop_get_regime()
                                _chop_allowed_p, _chop_reason_p = _chop_should_trade(pe_src, _chop_regime_p, token=pe['token'])
                                if not _chop_allowed_p:
                                    log(f"  🌊 [PRESERVE-CHOP-BLOCK] {pe['token']}:{pe['direction']} preserved entry blocked — {_chop_reason_p}")
                                    continue
                            except Exception:
                                pass  # non-fatal
                        # ── DIRECTION-LOCK for preserved entries ──────────────────────────────
                        # FIX (2026-09-10): Preserved entries bypass DIRECTION-LOCK, allowing
                        # trades in locked directions (GRASS loss #15202).
                        if _is_direction_locked(pe.get('direction', '')):
                            log(f"  🔒 [PRESERVE-LOCK-BLOCK] {pe['token']}:{pe['direction']} preserved entry blocked — direction locked")
                            continue
                        # ── PUMP-CHAIN VELOCITY FILTER for preserved entries ──────────────────
                        # FIX (2026-09-10): Preserved entries bypass pump-chain velocity filters.
                        # FIX (2026-09-11): Added 15m velocity check — catches bounce-in-progress.
                        pe_direction = pe.get('direction', '').upper()
                        if 'pump-chain' in pe_src:
                            from hermes_constants import PUMP_CHAIN_VEL_30M_MIN
                            try:
                                _pv_conn = sqlite3.connect(CANDLES_DB, timeout=5)
                                _pv_cur = _pv_conn.cursor()
                                _pv_cur.execute("""
                                    SELECT close FROM candles_5m
                                    WHERE token = ? AND is_closed = 1
                                    ORDER BY ts DESC LIMIT 6
                                """, (pe['token'].upper(),))
                                _pv_closes = [r[0] for r in _pv_cur.fetchall()]
                                _pv_conn.close()
                                if len(_pv_closes) >= 6 and _pv_closes[0] > 0 and _pv_closes[-1] > 0:
                                    _pv_vel_30m = (_pv_closes[0] - _pv_closes[-1]) / _pv_closes[-1] * 100
                                    if pe_direction == 'LONG' and _pv_vel_30m < PUMP_CHAIN_VEL_30M_MIN:
                                        log(f"  🚫 [PRESERVE-PUMP-CHAIN-BLOCK] {pe['token']} LONG preserved — 30m vel={_pv_vel_30m:+.3f}% (token declining)")
                                        continue
                                    if pe_direction == 'SHORT' and _pv_vel_30m > -PUMP_CHAIN_VEL_30M_MIN:
                                        log(f"  🚫 [PRESERVE-PUMP-CHAIN-BLOCK] {pe['token']} SHORT preserved — 30m vel={_pv_vel_30m:+.3f}% (token rising)")
                                        continue
                            except Exception:
                                pass  # non-fatal
                            # ── Rise 1M filter for preserved SHORT entries ──
                            if pe_direction == 'SHORT':
                                try:
                                    _pv_rise_conn = sqlite3.connect(CANDLES_DB, timeout=5)
                                    _pv_rise_cur = _pv_rise_conn.cursor()
                                    _pv_rise_cur.execute("""
                                        SELECT close FROM candles_1m
                                        WHERE token = ?
                                        ORDER BY ts DESC LIMIT 10
                                    """, (pe['token'].upper(),))
                                    _pv_rise_closes = [r[0] for r in _pv_rise_cur.fetchall()]
                                    _pv_rise_conn.close()
                                    if len(_pv_rise_closes) >= 2:
                                        _pv_rise_count = 0
                                        for _pri in range(len(_pv_rise_closes) - 1):
                                            if _pv_rise_closes[_pri] > _pv_rise_closes[_pri + 1]:
                                                _pv_rise_count += 1
                                            else:
                                                break
                                        if _pv_rise_count >= 2:
                                            log(f"  🚫 [PRESERVE-PUMP-CHAIN-RISE1M] {pe['token']} SHORT preserved — rise_1m={_pv_rise_count} >= 2 (late entry)")
                                            continue
                                except Exception:
                                    pass  # non-fatal
                        # Track whether preserved entry won the merge (for APPROVED upsert below)
                        _preserved_won = False
                        if existing is None:
                            # CRITICAL DEBUG: preserved entry enters hotset (no DB entry competition)
                            log(f"  🔄 [PRESERVE-ADD] {pe['token']}:{pe['direction']} src='{pe_src}' parts={pe_parts} parts_count={len(pe_parts)} score={pe.get('score',0):.2f} (preserved, no DB entry)")
                            db_by_key[key] = pe  # no DB entry — take preserved
                            _preserved_won = True
                        elif existing.get('score', 0) <= 0 and pe.get('score', 0) <= 0:
                            # FIX (2026-05-05): Both expired (score=0). Keep the one with lower age_m
                            # (newer entry has better chance of being genuinely expired vs. a stale
                            # entry from a prior compaction run that missed expiry). If pe is newer
                            # (lower age_m), replace. If existing is newer, keep it.
                            existing_age = existing.get('age_m', 999)
                            pe_age = pe.get('age_m', 999)
                            if pe_age < existing_age:
                                db_by_key[key] = pe
                                _preserved_won = True
                        elif existing.get('score', 0) < pe.get('score', 0):
                            db_by_key[key] = pe  # preserved has higher score — use it
                            _preserved_won = True
                        # else: keep DB entry (higher score)

                        # ── APPROVED-DB upsert when preserved entry won the merge (2026-05-21) ──
                        # FIX: Preserved entries bypass the PENDING→APPROVED gate because they have
                        # no DB row (or the DB row lost the merge). Without an APPROVED row in the DB,
                        # decider_run's get_approved_signals() returns [] and no trades fire — even
                        # though the token is legitimately in hotset.json. This ensures decider_run
                        # can find and execute the preserved entry.
                        #
                        # FIX (2026-09-04): Add max age guard — don't create APPROVED rows for
                        # preserved entries older than PRESERVE_UPSERT_MAX_AGE_MIN (30 min).
                        # Without this, PRESERVE-APPROVED-UPSERT creates fresh APPROVED rows
                        # with CURRENT_TIMESTAMP every cycle, allowing signals to survive
                        # indefinitely through the zombie cycle: DB→hotset→preserve→UPSERT→DB.
                        _pe_age_min = (time.time() - pe.get('entry_origin_ts', time.time())) / 60.0 if pe.get('entry_origin_ts') else 0
                        _preserve_max_age = 30  # max minutes for preserved entry to get UPSERT
                        if _pe_age_min > _preserve_max_age:
                            log(f"  🚫 [PRESERVE-APPROVED-AGE-BLOCK] {pe['token']}:{pe.get('direction')} — preserved entry too old ({_pe_age_min:.1f}min > {_preserve_max_age}min), skipping UPSERT")
                        elif _preserved_won and not dry:
                            try:
                                _pe_ck = pe.get('combo_key') or f"{pe['token']}:{pe['direction']}:{pe_src}"
                                _upsert_suppressed = False
                                _cur.execute("""
                                    SELECT id, survival_rounds FROM signals
                                    WHERE token=? AND direction=? AND decision='APPROVED' AND executed=0
                                    LIMIT 1
                                """, (pe['token'], pe.get('direction','')))
                                _row = _cur.fetchone()
                                if _row:
                                    _prev_sr = _row[1] or 0
                                    _new_sr = max(_prev_sr, int(pe.get('rounds', 1)))
                                    _cur.execute("""
                                        UPDATE signals
                                        SET survival_rounds=MAX(COALESCE(survival_rounds,0), ?),
                                            hot_cycle_count=COALESCE(hot_cycle_count,0)+1,
                                            updated_at=CURRENT_TIMESTAMP,
                                            source=?,
                                            combo_key=?,
                                            signal_metadata=COALESCE(?, signal_metadata)
                                        WHERE id=?
                                    """, (_new_sr, pe_src, _pe_ck, pe.get('signal_metadata'), _row[0]))
                                else:
                                    # FIX (CEO 20261120T002223Z Phase 1 item 2, MED→HIGH
                                    # accepted): the SELECT above only sees executed=0 — a
                                    # prior executed=1 row (decision EXECUTED/FAILED; terminal
                                    # "never re-claimed", CEO 2026-10-08) for this
                                    # token:direction MISSES it -> fresh APPROVED/0 re-INSERT =
                                    # double-open path + 4-5x EXEC churn. Widen the check:
                                    # any executed=1 row present -> suppress the re-INSERT
                                    # (one log line for verification).
                                    _cur.execute("""
                                        SELECT id, decision FROM signals
                                        WHERE token=? AND direction=? AND executed=1
                                        ORDER BY id DESC LIMIT 1
                                    """, (pe['token'], pe.get('direction','')))
                                    _exec_row = _cur.fetchone()
                                    if _exec_row:
                                        _upsert_suppressed = True
                                        log(f"  ⏭️  [PRESERVE-APPROVED-UPSERT-SUPPRESSED] {pe['token']}:{pe.get('direction')} — prior executed row id={_exec_row[0]} decision={_exec_row[1]}, skipping re-INSERT (double-open guard)")
                                    # FIX (2026-09-04): Use original entry_origin_ts as created_at
                                    # instead of CURRENT_TIMESTAMP. This prevents the zombie loop
                                    # where PRESERVE-APPROVED-UPSERT refreshes created_at every cycle,
                                    # allowing signals to survive indefinitely through:
                                    # DB→hotset→preserve→UPSERT→DB→hotset→...
                                    _pe_origin_ts = pe.get('entry_origin_ts')
                                    if _pe_origin_ts:
                                        import datetime as _dt
                                        _pe_created = _dt.datetime.fromtimestamp(_pe_origin_ts, tz=_dt.timezone.utc).strftime('%Y-%m-%d %H:%M:%S')
                                    else:
                                        _pe_created = None  # fallback to DB default
                                    if not _exec_row:
                                        _cur.execute("""
                                            INSERT INTO signals (
                                                token, direction, signal_type, source, confidence,
                                                decision, executed, z_score, survival_rounds,
                                                hot_cycle_count, combo_key, price, signal_metadata,
                                                created_at, updated_at
                                            ) VALUES (?, ?, ?, ?, ?, 'APPROVED', 0, ?, ?, 1, ?, ?, ?,
                                                ?, CURRENT_TIMESTAMP)
                                        """, (
                                            pe['token'], pe.get('direction',''),
                                            pe.get('signal_type','hot-set'),
                                            pe_src,
                                            pe.get('confidence', 50.0) or 50.0,
                                            pe.get('z_score', 0) or 0,
                                            int(pe.get('rounds', 1)),
                                            _pe_ck,
                                            pe.get('price') or 0,
                                            pe.get('signal_metadata') or '{}',
                                            _pe_created,
                                        ))
                                if not _upsert_suppressed:
                                    log(f"  ✅ [PRESERVE-APPROVED-UPSERT] {pe['token']}:{pe.get('direction')} — APPROVED row upserted for decider_run")
                            except Exception as _e:
                                import traceback
                                log(f"  ⚠️  [PRESERVE-APPROVED-FAIL] {pe['token']}: {_e}")
                                log(f"     Stack: {traceback.format_exc()[:200]}")
                    # Single atomic commit after all preserved entries processed
                    _upsert_conn.commit()
                finally:
                    _cur.close()
                hotset_final = list(db_by_key.values())
                # Re-sort by score descending
                hotset_final.sort(key=lambda x: x.get('score', 0), reverse=True)
                log(f"Merged {len(preserved)} preserved entries with {len(db_by_key)} DB entries")
            finally:
                _upsert_conn.close()

        # ── Conflict loser rescue ─────────────────────────────────────────────
        # FIX 2026-09-02: If the conflict winner was killed by spike filter or
        # other hotset_final filters, promote the loser so at least one direction enters.
        # FIX 2026-09-05: Run safety checks before promoting (blacklist, delisted, open-pos)
        if conflict_loser_recovery:
            entered_tokens = {e['token'].upper() for e in hotset_final}
            _open_toks = {t.lower() for t in _get_open_tokens()} if '_get_open_tokens' in dir() else set()
            for loser in conflict_loser_recovery:
                tok = loser['row'][0]
                direc = loser['row'][1]
                if tok.upper() not in entered_tokens:
                    # Safety checks before rescue
                    _rescue_ok = True
                    # bug_hunter 2026-10-31: central helper (row[4] = merged source)
                    from directional_block import is_directional_blocked
                    _lr_row = loser.get('row') or ()
                    _lr_src = _lr_row[4] if len(_lr_row) > 4 else ''
                    if is_directional_blocked(tok, direc, _lr_src):
                        _rescue_ok = False
                    if is_delisted(tok.upper()):
                        _rescue_ok = False
                    if tok.lower() in _open_toks:
                        _rescue_ok = False
                    # Spike filter check (same as hotset_final)
                    if _rescue_ok and direc.upper() == 'SHORT' and SPIKE_FILTER_ENABLED:
                        try:
                            _sf_conn = sqlite3.connect(CANDLES_DB, timeout=5)
                            _sf_cur = _sf_conn.cursor()
                            _sf_cur.execute("SELECT close, open FROM candles_5m WHERE token=? AND is_closed=1 ORDER BY ts DESC LIMIT 3", (tok.upper(),))
                            for _cl, _op in _sf_cur.fetchall():
                                if _op and _op > 0 and (_cl - _op) / _op * 100 > SPIKE_FILTER_5M_THRESHOLD:
                                    _rescue_ok = False
                                    break
                            _sf_conn.close()
                        except Exception:
                            pass
                    # CEO UNCLOG-2 #4 (consult 20261024T154339Z, T directive 2026-10-24
                    # 15:40): conflict rescue deliberately does NOT re-check the volatility
                    # floor. The floor had already killed the conflict WINNER (first-pass
                    # check with tkn), so re-checking the same token's floor here guaranteed
                    # the demoted loser could never be rescued either — both sides of every
                    # cross-dir conflict died and the signal sat PENDING until
                    # compaction_stale_10min (1,183 SHORT expiries since 10-22 16:00; the
                    # 11:11-14:14 BTC SHORT gap on 10-24). Scope: rescue path ONLY —
                    # first-pass admission everywhere still applies the floor. Monitor 48h
                    # for wrong-direction admits (CEO risk note).
                    # ── Pump-chain velocity filter for conflict rescue ────────
                    # FIX (2026-09-10): Conflict rescue bypasses velocity filter,
                    # allowing wrong-direction entries (same class as PRESERVE bug).
                    # FIX (2026-09-11): Added 15m velocity check — catches bounce-in-progress.
                    if _rescue_ok and 'pump-chain' in (loser.get('source', '') or ''):
                        from hermes_constants import PUMP_CHAIN_VEL_30M_MIN
                        try:
                            _pv_conn_r = sqlite3.connect(CANDLES_DB, timeout=5)
                            _pv_cur_r = _pv_conn_r.cursor()
                            _pv_cur_r.execute("""
                                SELECT close FROM candles_5m
                                WHERE token = ? AND is_closed = 1
                                ORDER BY ts DESC LIMIT 6
                            """, (tok.upper(),))
                            _pv_closes_r = [r[0] for r in _pv_cur_r.fetchall()]
                            _pv_conn_r.close()
                            # 30m velocity check (6 x 5m candles) — sustained rise filter
                            if _rescue_ok and len(_pv_closes_r) >= 6 and _pv_closes_r[0] > 0 and _pv_closes_r[-1] > 0:
                                _pv_vel_r = (_pv_closes_r[0] - _pv_closes_r[-1]) / _pv_closes_r[-1] * 100
                                if direc.upper() == 'LONG' and _pv_vel_r < PUMP_CHAIN_VEL_30M_MIN:
                                    _rescue_ok = False
                                    log(f"  🚫 [RESCUE-PUMP-CHAIN-VEL] {tok} LONG rescue blocked — 30m vel={_pv_vel_r:+.3f}% (token declining)")
                                elif direc.upper() == 'SHORT' and _pv_vel_r > -PUMP_CHAIN_VEL_30M_MIN:
                                    _rescue_ok = False
                                    log(f"  🚫 [RESCUE-PUMP-CHAIN-VEL] {tok} SHORT rescue blocked — 30m vel={_pv_vel_r:+.3f}% (token rising)")
                        except Exception:
                            pass  # non-fatal
                    # ── Rise 1M filter for rescued SHORT entries ──
                    if _rescue_ok and direc.upper() == 'SHORT' and 'pump-chain' in (loser.get('source', '') or ''):
                        try:
                            _pv_rise_conn_r = sqlite3.connect(CANDLES_DB, timeout=5)
                            _pv_rise_cur_r = _pv_rise_conn_r.cursor()
                            _pv_rise_cur_r.execute("""
                                SELECT close FROM candles_1m
                                WHERE token = ?
                                ORDER BY ts DESC LIMIT 10
                            """, (tok.upper(),))
                            _pv_rise_closes_r = [r[0] for r in _pv_rise_cur_r.fetchall()]
                            _pv_rise_conn_r.close()
                            if len(_pv_rise_closes_r) >= 2:
                                _pv_rise_count_r = 0
                                for _pri in range(len(_pv_rise_closes_r) - 1):
                                    if _pv_rise_closes_r[_pri] > _pv_rise_closes_r[_pri + 1]:
                                        _pv_rise_count_r += 1
                                    else:
                                        break
                                if _pv_rise_count_r >= 2:
                                    _rescue_ok = False
                                    log(f"  🚫 [RESCUE-PUMP-CHAIN-RISE1M] {tok} SHORT rescue blocked — rise_1m={_pv_rise_count_r} >= 2 (late entry)")
                        except Exception:
                            pass  # non-fatal
                    if not _rescue_ok:
                        log(f"  🔄 [CONFLICT-RESCUE-BLOCK] {tok} {direc} BLOCKED — safety check failed, not rescued")
                        continue
                    row = loser['row']
                    l_token, l_direction, l_stype, l_conf, l_source = row[0], row[1], row[2], row[3], row[4]
                    l_combo_key = loser.get('combo_key')
                    l_spd = loser.get('speed_data', {})
                    rescue_entry = {
                        'token': l_token,
                        'direction': l_direction.upper(),
                        'confidence': l_conf,
                        'final_confidence': l_conf,
                        'penalty_product': _penalty_product_tracker.get((l_token.upper(), l_direction.upper()), 1.0),
                        'source': l_source,
                        'signal_type': l_stype,
                        'z_score': row[7] if len(row) > 7 else 0,
                        'combo_key': l_combo_key,
                        'rounds': 1,
                        'staleness': 1.0,
                        'compact_rounds': row[13] if len(row) > 13 else 0,
                        'survival_round': 1,
                        'survival_score': 0.5,
                        'age_m': loser.get('age_m', 0),
                        'regime': loser.get('regime', 'NEUTRAL'),
                        'regime_conf': loser.get('regime_conf', 0),
                        'wave_phase': l_spd.get('wave_phase', 'neutral'),
                        'is_overextended': l_spd.get('is_overextended', False),
                        'price_acceleration': l_spd.get('price_acceleration', 0.0),
                        'price_change_30m': l_spd.get('price_change_30m', 0.0),
                        'momentum_score': l_spd.get('momentum_score', 50.0),
                        'speed_percentile': l_spd.get('speed_percentile', 50.0),
                        'score': loser.get('score', 0),
                        'tp_bonus_mult': loser.get('tp_bonus_mult', 1.0),
                        'entry_origin_ts': time.time(),
                        'signal_metadata': row[15] if len(row) > 15 else None,
                        'rsi_14': row[8] if len(row) > 8 else None,
                    }
                    hotset_final.append(rescue_entry)
                    log(f"  🔄 [CONFLICT-RESCUE] {tok}:{direc} — winner killed, promoting conflict loser (src={l_source})")
                    # ── EMA300-DIP-LONG RE-VALIDATE RESCUE ENTRIES ──────────────────
                    if l_source == 'ema300-dip-long' and direc.upper() == 'LONG':
                        try:
                            from signals.ema300_dip_long import detect_ema300_dip_long, _get_candles_1m
                            _re_candles = _get_candles_1m(tok)
                            if _re_candles and len(_re_candles) >= 500:
                                _re_price = rescue_entry.get('price', 0)
                                _re_result = detect_ema300_dip_long(tok, _re_candles, _re_price)
                                if _re_result is None:
                                    hotset_final.remove(rescue_entry)
                                    log(f"  🚫 [RESCUE-REVALIDATE-BLOCK] {tok}:{direc} ema300-dip-long — detection function returned None")
                        except Exception:
                            pass

        # Cap at 10
        hotset_final = hotset_final[:10]

        # ── Step 13: Update DB decisions ─────────────────────────────────────────
        # NEW MODEL (2026-04-26):
        # - PENDING signals wait for confluence — no rejection on cr>=5
        # - PENDING signals with staleness=0 are marked EXPIRED
        # - When combo enters top-10: survival_rounds = prev+1 or 1 (new)
        # - APPROVED signals still in top-10: survival_rounds++
        # - APPROVED signals out of top-10 with staleness=0: EXPIRED
        if not dry:
            conn = sqlite3.connect(RUNTIME_DB, timeout=30)
            c = conn.cursor()

            # ── Step 12b: Proactively expire signals with newly-blacklisted sources ─
            # FIX (2026-05-05): When hermes_constants.SIGNAL_SOURCE_BLACKLIST is updated,
            # existing PENDING/APPROVED signals from before the blacklist change are never
            # purged — validate_source() only fires on NEW writes. This catches any stale
            # entries that survived from before the blacklist update and expire them.
            from signal_schema import validate_source
            cur = c.execute("SELECT id, source FROM signals WHERE decision IN ('PENDING','APPROVED') AND executed=0")
            expired_ids = []
            for row_id, src in cur.fetchall():
                if validate_source(src or '') == 'unknown':
                    c.execute("""
                        UPDATE signals
                        SET decision='EXPIRED', decision_reason='expired: unknown/invalid source',
                            expired_at=CURRENT_TIMESTAMP, updated_at=CURRENT_TIMESTAMP
                        WHERE id=? AND decision IN ('PENDING','APPROVED') AND executed=0
                    """, (row_id,))
                    expired_ids.append(row_id)
            if expired_ids:
                log(f"EXPIRED {len(expired_ids)} signals whose sources were blacklisted since entry (enforcement gap fix)")

            # ── Step 12c: Proactively expire signals for blacklisted tokens ──────
            # FIX (2026-08-07): When a token is added to SHORT/LONG_BLACKLIST,
            # existing PENDING signals for that token are never purged — add_signal()
            # only blocks NEW writes. This catches stale entries for blacklisted tokens.
            cur = c.execute("SELECT id, token, direction, source FROM signals WHERE decision IN ('PENDING','APPROVED') AND executed=0")
            expired_token_ids = []
            # bug_hunter 2026-10-31: central helper — this site was tombstoning
            # Option D's exempted jup_yolo_mirrored SHORT signals ('expired: token
            # on LONG/SHORT blacklist') one cycle after add_signal admitted them.
            from directional_block import is_directional_blocked
            for row_id, tok, direc, _sig_src in cur.fetchall():
                blocked = is_directional_blocked(tok, direc, _sig_src)
                if blocked:
                    c.execute("""
                        UPDATE signals
                        SET decision='EXPIRED', decision_reason='expired: token on LONG/SHORT blacklist',
                            expired_at=CURRENT_TIMESTAMP, updated_at=CURRENT_TIMESTAMP
                        WHERE id=? AND decision IN ('PENDING','APPROVED') AND executed=0
                    """, (row_id,))
                    expired_token_ids.append(row_id)
            if expired_token_ids:
                log(f"EXPIRED {len(expired_token_ids)} signals for blacklisted tokens (enforcement gap fix)")

            top10_keys = {f"{e['token']}:{e['direction']}" for e in hotset_final}
            top10_combos = {e.get('combo_key') for e in hotset_final if e.get('combo_key')}

            # ── APPROVED hotset PIN (CEO 20261116T153048Z, registry hotset-pin-approved-shadow) ──
            # Shadow (HOTSET_PIN_SHADOW=True): [HOTSET-PIN-SHADOW] WOULD-PIN per fell-out
            # row, logged here at the fell-out site (the EXPIRE updates below).
            # Enforce (HOTSET_PIN_APPROVED=True): pin ids are excluded from those updates
            # via _pin_clause (keep APPROVED) AND their prev-hotset entry is re-appended
            # to hotset_final so the token stays in hotset.json (decider EXEC-BLOCK
            # requires hot-set membership — both leak classes: 42 fell-out + 13 not-in-hotset).
            # Flag False (default): only the SELECT+log runs — UPDATE SQL byte-identical,
            # hotset_final untouched (probe: rotation identical with flag off).
            # FAIL-SAFE: defaults first, whole block guarded — any pin error degrades
            # to flag-off behavior (a pin bug must never abort compaction / stall hotset).
            _pin_ids = []
            _pin_clause = ""
            try:
                from hermes_constants import HOTSET_PIN_APPROVED
                _pin_rows = _hotset_pin_fellout(c, top10_keys)
                _pin_ids = [r[0] for r in _pin_rows] if HOTSET_PIN_APPROVED else []
                if _pin_ids:
                    _pin_clause = f" AND id NOT IN ({','.join(['?'] * len(_pin_ids))})"
                    _pin_seen = {f"{e.get('token', '')}:{e.get('direction', '')}".upper()
                                 for e in hotset_final}
                    _pin_prev = {str(k).upper(): v for k, v in prev_hotset.items()}
                    for _rid, _ptok, _pdir in _pin_rows:
                        _pk = f"{_ptok}:{_pdir}".upper()
                        if _pk in _pin_seen:
                            continue
                        _pe = _pin_prev.get(_pk)
                        # Step 15's write indexes these keys directly (no .get) — only a
                        # full prev-hotset output dict may be re-appended; anything else
                        # keeps the row APPROVED only (never a compaction crash).
                        if not isinstance(_pe, dict) or not all(k in _pe for k in (
                                'token', 'direction', 'confidence', 'wave_phase',
                                'is_overextended', 'price_acceleration',
                                'momentum_score', 'speed_percentile')):
                            log(f"  ⚠️ [HOTSET-PIN] {_ptok} {_pdir}: no pinnable prev-hotset entry — kept APPROVED only (not re-added)")
                            continue
                        hotset_final.append(_pe)
                        _pin_seen.add(_pk)
                        log(f"  📌 [HOTSET-PIN] {_ptok} {_pdir}: pinned into hotset (fell-out APPROVED, ENFORCE=True)")
            except Exception as _pin_e:
                _pin_ids, _pin_clause = [], ""  # degrade to flag-off (SQL untouched)
                log(f"  ⚠️ [HOTSET-PIN] block error — degraded to flag-off: {type(_pin_e).__name__}: {_pin_e}")

            # ── Process PENDING/WAIT candidates ───────────────────────────────────
            # FIX (2026-08-14): Removed NOT IN exclusion — PENDING signals for tokens
            # with APPROVED signals are now considered for cross-combo confluence merge.
            # Example: wave_catcher+ is APPROVED for STBL LONG, ct-hot+ fires PENDING —
            # they merge into a 2-source combo and get confluence bonus.
            c.execute("""
                SELECT id, token, direction, COALESCE(compact_rounds, 0) AS cr,
                       combo_key, created_at, source
                FROM signals
                WHERE decision IN ('PENDING', 'WAIT')
                  AND executed = 0
                  AND created_at > datetime('now', '-60 minutes')
                  AND token NOT LIKE '@%'
            """)
            all_sig_rows = c.fetchall()

            # Build lookup: (token:direction) -> set of APPROVED sources
            # Used for cross-combo confluence merging
            approved_sources_by_key = {}
            c.execute("""
                SELECT token, direction, source FROM signals
                WHERE decision = 'APPROVED' AND executed = 0
            """)
            for _tok, _dir, _src in c.fetchall():
                _key = f"{_tok.upper()}:{_dir.upper()}"
                if _key not in approved_sources_by_key:
                    approved_sources_by_key[_key] = set()
                if _src:
                    approved_sources_by_key[_key].update(
                        p.strip() for p in _src.split(',') if p.strip()
                    )

            approved_ids = []      # PENDING→APPROVED transitions
            expired_ids = []      # PENDING→EXPIRED (staleness=0)
            still_pending_ids = [] # PENDING stays PENDING (not yet expired)

            for sid, tok, d, cr, ck, sig_created_at, source in all_sig_rows:
                key = f"{tok.upper()}:{d.upper()}"
                # ── CROSS-COMBO CONFLUENCE MERGE (2026-08-14) ─────────────────────
                # Merge PENDING source with any APPROVED sources for same token+direction.
                # If wave_catcher+ is APPROVED and ct-hot+ fires PENDING, they combine
                # into a 2-source combo — confluence strengthens the signal.
                pending_src_parts = [p.strip() for p in (source or '').split(',') if p.strip()]
                approved_src_parts = list(approved_sources_by_key.get(key, set()))
                all_src_parts = list(set(pending_src_parts + approved_src_parts))
                merged_source = ','.join(sorted(all_src_parts)) if all_src_parts else source

                if key in top10_keys:
                    # ── CONFLUENCE CHECK (2026-05-12) ─────────────────────────────────
                    # A PENDING row entering top-10 must have 2+ unique signal sources.
                    # Now counts BOTH pending sources AND approved sources for same token.
                    src_parts = all_src_parts  # merged pending + approved sources
                    # ── DISABLED-COMPONENT GUARD (pending approve) ────────────────────
                    if any(is_component_disabled(p) for p in src_parts):
                        log(f"  🚫 [PENDING-DISABLED-BLOCK] {tok}:{d} — src='{source}' contains disabled component, skipping approval")
                        continue
                    if CONFLUENCE_REQUIRED and len(src_parts) < 2:
                        bare_src = re.sub(r'\d+$', '', source.rstrip('+-')) if source else ''
                        _src_stripped = source.rstrip('+-') if source else ''
                        if bare_src in STANDALONE_BYPASS_SIGNALS or _src_stripped in STANDALONE_BYPASS_SIGNALS:
                            log(f"  ➡️  [PENDING-APPROVE-BYPASS] {tok}:{d} backtested standalone ({source}) allowed at pending approve")
                            # ── Contrarian flip at pending approve ────────────────────
                            if bare_src == 'trend_momentum_near_sma':
                                original_dir = d
                                d = 'SHORT' if d.upper() == 'LONG' else 'LONG'
                                log(f"  🔄 [CONTRARIAN-FLIP-APPROVE] {tok}: {original_dir}→{d} (trend_momentum_near_sma always wrong)")
                        elif ACCEL_300_STANDALONE_BYPASS_ENABLED and source.startswith('accel-300'):
                            log(f"  ➡️  [PENDING-APPROVE-BYPASS] {tok}:{d} accel-300 standalone ({source}) allowed at pending approve")
                        # ── ichimoku LONG standalone bypass (CEO 2026-10-20) ──
                        elif ('ichimoku' in bare_src and d.upper() == 'LONG'):
                            try:
                                from hermes_constants import ICHIMOKU_LONG_BYPASS_ENABLED
                                if ICHIMOKU_LONG_BYPASS_ENABLED:
                                    log(f"  ➡️  [PENDING-APPROVE-BYPASS] {tok}:{d} ichimoku LONG bypass (CEO 2026-10-20) at pending approve")
                                else:
                                    log(f"  🔒 [PENDING-APPROVE-BLOCK] {tok}:{d} single-source blocked from APPROVE — ichimoku bypass disabled")
                                    continue
                            except ImportError:
                                log(f"  🔒 [PENDING-APPROVE-BLOCK] {tok}:{d} single-source blocked from APPROVE — ichimoku import failed")
                                _tombstone_pending(tok, d, 'pending-approve-single-source(ichimoku-importfail)', dry)
                                continue
                        else:
                            log(f"  🔒 [PENDING-APPROVE-BLOCK] {tok}:{d} single-source blocked from APPROVE — src='{source}' parts={len(src_parts)} — need 2+ for confluence")
                            _tombstone_pending(tok, d, 'pending-approve-single-source(need-2+)', dry)
                            continue
                    elif not CONFLUENCE_REQUIRED and len(src_parts) < 2:
                        log(f"  ➡️  [PENDING-APPROVE-ALLOW] {tok}:{d} single-source allowed (CONFLUENCE_REQUIRED=False) — src='{source}'")
                    # ── Log cross-combo merge ────────────────────────────────────────
                    if approved_src_parts and pending_src_parts != approved_src_parts:
                        log(f"  🔗 [CONFLUENCE-MERGE] {tok}:{d} — pending {pending_src_parts} + approved {approved_src_parts} → {len(src_parts)} sources")
                    # Combo entered top-10 → APPROVED immediately.
                    # No age gate — if it's in top-10 it's signal-worthy.
                    # If it stops firing, staleness=0 will expire it within 5 min.
                    prev_combo = prev_hotset_by_combo.get(ck) if ck else None
                    if prev_combo:
                        new_sr = prev_combo.get('rounds', 0) + 1
                    else:
                        new_sr = 1  # New combo
                    c.execute("""
                        UPDATE signals
                        SET decision = 'APPROVED',
                            decision_reason = NULL,  -- tombstone fix: clear blocked@approval on approve
                            source = ?,
                            survival_rounds = ?,
                            hot_cycle_count = COALESCE(hot_cycle_count, 0) + 1,
                            review_count = COALESCE(review_count, 0) + 1,
                            updated_at = CURRENT_TIMESTAMP
                        WHERE id = ?
                    """, (merged_source, new_sr, sid))
                    approved_ids.append(sid)
                else:
                    # Not in top-10: check staleness directly via created_at
                    # Staleness=0 means no firing for 5 min → EXPIRED
                    # FIX (2026-04-26): Use created_at age, NOT compact_rounds.
                    # compact_rounds is PENDING failure count — it doesn't tell us
                    # whether the signal fired recently. A cr=0 signal could be 10
                    # minutes old and should be expired. A cr>0 signal could have
                    # just entered the merge window and should stay PENDING.
                    created_ts = time.mktime(time.strptime(sig_created_at, '%Y-%m-%d %H:%M:%S'))
                    age_m = (time.time() - created_ts) / 60.0
                    # Staleness = SIGNAL_EXPIRY_MINUTES (default 15min). Signals must
                    # find confluence (enter top-10) within this window or they expire.
                    from hermes_constants import SIGNAL_EXPIRY_MINUTES
                    if age_m < SIGNAL_EXPIRY_MINUTES:
                        still_pending_ids.append(sid)
                    elif 'ai-trader-trend' in (merged_source or ''):
                        # the one-shot exemption (the Step-1 sweep's twin —
                        # the audit's finding 8: the original clause covered
                        # only the >10min sweep, and this 15min per-row
                        # expiry still killed the trendline's lone pendings)
                        still_pending_ids.append(sid)
                    else:
                        # age_m >= threshold: no new firing → EXPIRED
                        c.execute("""
                            UPDATE signals
                            SET decision = 'EXPIRED',
                                decision_reason = ?,
                                expired_at = CURRENT_TIMESTAMP,
                                updated_at = CURRENT_TIMESTAMP
                            WHERE id = ?
                        """, (f'expired: no refire for {SIGNAL_EXPIRY_MINUTES}min (stale signal)',))
                        expired_ids.append(sid)

            if approved_ids:
                log(f"APPROVED {len(approved_ids)} signals (combo entered top-10)")
            if expired_ids:
                log(f"EXPIRED {len(expired_ids)} PENDING signals (staleness=0)")
            if still_pending_ids:
                log(f"PENDING {len(still_pending_ids)} signals (still waiting for top-10)")

            # ── Maintain APPROVED signals ─────────────────────────────────────────
            # APPROVED signals still in top-10: bump survival_rounds
            if top10_combos:
                c.execute(f"""
                    UPDATE signals
                    SET survival_rounds = COALESCE(survival_rounds, 0) + 1,
                        hot_cycle_count = COALESCE(hot_cycle_count, 0) + 1,
                        updated_at = CURRENT_TIMESTAMP
                    WHERE decision = 'APPROVED'
                      AND executed = 0
                      AND combo_key IN ({','.join(['?' for _ in top10_combos])})
                """, list(top10_combos))
                refreshed = c.rowcount
                if refreshed:
                    log(f"Refreshed {refreshed} APPROVED signals still in hot-set")

            # APPROVED signals that left top-10 and are stale: EXPIRED
            # FIX (2026-05-12): Two bugs caused APPROVED signals to hang indefinitely:
            # 1. combo_key IS NULL signals were never expired (gate required combo_key IS NOT NULL)
            # 2. hot_cycle_count >= 2 gate meant hcc=0 or hcc=1 signals survived an extra cycle
            # NEW BEHAVIOR: Any APPROVED signal not refreshed in top-10 within 5 min expires.
            # This matches the 5-min staleness boundary used for PENDING signals.
            if approved_ids:
                # FIX (BUG-014): Don't expire APPROVED signals still in current hotset_final.
                # Preserved signals (PRESERVE-APPROVED-UPSERT) are written as APPROVED but
                # have no corresponding PENDING row — the old logic expired them immediately.
                c.execute(f"""
                    UPDATE signals
                    SET decision = 'EXPIRED',
                        decision_reason = 'expired: APPROVED combo fell out of hotset',
                        expired_at = CURRENT_TIMESTAMP,
                        updated_at = CURRENT_TIMESTAMP
                    WHERE decision = 'APPROVED'
                      AND executed = 0
                      AND id NOT IN ({','.join(['?' for _ in approved_ids])})
                      AND (
                          -- Has combo_key but it's not in current hot-set
                          (combo_key IS NOT NULL AND combo_key NOT IN (
                              SELECT combo_key FROM signals
                              WHERE decision = 'PENDING'
                                AND executed = 0
                                AND combo_key IS NOT NULL
                                AND created_at > datetime('now', '-10 minutes')
                          ))
                          -- No combo_key (null signals never expire — FIX: now they do)
                          OR (combo_key IS NULL)
                      )
                      AND combo_key NOT IN ({','.join(['?' for _ in top10_combos]) if top10_combos else "''"}){_pin_clause}
                """, ((approved_ids + list(top10_combos)) if top10_combos else approved_ids) + _pin_ids)
            else:
                # FIX (BUG-014): Don't expire APPROVED signals still in current hotset_final.
                # Preserved signals (PRESERVE-APPROVED-UPSERT) are written as APPROVED but
                # have no corresponding PENDING row — the old logic expired them immediately.
                c.execute(f"""
                    UPDATE signals
                    SET decision = 'EXPIRED',
                        decision_reason = 'expired: APPROVED combo fell out of hotset',
                        expired_at = CURRENT_TIMESTAMP,
                        updated_at = CURRENT_TIMESTAMP
                    WHERE decision = 'APPROVED'
                      AND executed = 0
                      AND (
                          (combo_key IS NOT NULL AND combo_key NOT IN (
                              SELECT combo_key FROM signals
                              WHERE decision = 'PENDING'
                                AND executed = 0
                              AND combo_key IS NOT NULL
                              AND created_at > datetime('now', '-10 minutes')
                          ))
                          OR (combo_key IS NULL)
                      )
                      AND combo_key NOT IN ({','.join(['?' for _ in top10_combos]) if top10_combos else "''"}){_pin_clause}
                """, (list(top10_combos) if top10_combos else []) + _pin_ids)
            left_and_stale = c.rowcount
            if left_and_stale:
                log(f"EXPIRED {left_and_stale} APPROVED signals (left hot-set, staleness=0)")

            conn.commit()
            conn.close()

        # ── Step 14: Compute compaction cycle ───────────────────────────────────
        prev_cycle = 0
        if os.path.exists(HOTSET_FILE):
            try:
                with open(HOTSET_FILE) as f:
                    prev_data = json.load(f)
                    prev_cycle = prev_data.get('compaction_cycle', 0)
            except Exception:
                pass
        compaction_cycle = prev_cycle + 1

        # ── Step 15: Write hotset.json ──────────────────────────────────────────
        hotset_output = []
        for e in hotset_final:
            src = e.get('source', '')
            # Count raw source entries (comma-separated, e.g. 'hwave+,hzscore-,hzscore+' → 3)
            parts = [p.strip() for p in (src or '').split(',') if p.strip()]
            entries_count = len(parts) if parts else 1

            # CRITICAL SAFETY GATE: last-resort block of single-source entries
            # If a single-source entry somehow got past the confluence gate above,
            # this is the final catch before it reaches decider_run.
            if CONFLUENCE_REQUIRED and entries_count < 2:
                bare_src = re.sub(r'\d+$', '', (src or '').rstrip('+-'))
                _src_stripped_s = (src or '').rstrip('+-')
                if bare_src in STANDALONE_BYPASS_SIGNALS or _src_stripped_s in STANDALONE_BYPASS_SIGNALS:
                    log(f"  🛡️ [SAFETY-FILTER-BYPASS] {e['token']}:{e.get('direction')} backtested standalone ({src}) allowed at safety filter")
                    # ── Contrarian flip at safety filter (last resort) ───────────
                    if bare_src == 'trend_momentum_near_sma':
                        original_dir = e.get('direction')
                        e['direction'] = 'SHORT' if (original_dir or '').upper() == 'LONG' else 'LONG'
                        log(f"  🔄 [CONTRARIAN-FLIP-SAFETY] {e['token']}: {original_dir}→{e['direction']} (trend_momentum_near_sma always wrong)")
                elif ACCEL_300_STANDALONE_BYPASS_ENABLED and (src or '').startswith('accel-300'):
                    log(f"  🛡️ [SAFETY-FILTER-BYPASS] {e['token']}:{e.get('direction')} accel-300 standalone ({src}) allowed at safety filter")
                # ── ichimoku LONG standalone bypass (CEO 2026-10-20) ──────────
                elif ('ichimoku' in bare_src and (e.get('direction') or '').upper() == 'LONG'):
                    try:
                        from hermes_constants import ICHIMOKU_LONG_BYPASS_ENABLED
                        if ICHIMOKU_LONG_BYPASS_ENABLED:
                            log(f"  🛡️ [SAFETY-FILTER-BYPASS] {e['token']}:{e.get('direction')} ichimoku LONG bypass (CEO 2026-10-20) at safety filter")
                        else:
                            log(f"  🛡️ [SAFETY-FILTER] {e['token']}:{e.get('direction')} BLOCKED from hotset.json — ichimoku bypass disabled (LAST RESORT BLOCK)")
                            continue
                    except ImportError:
                        log(f"  🛡️ [SAFETY-FILTER] {e['token']}:{e.get('direction')} BLOCKED from hotset.json — ichimoku import failed (LAST RESORT BLOCK)")
                        continue
                else:
                    log(f"  🛡️ [SAFETY-FILTER] {e['token']}:{e.get('direction')} BLOCKED from hotset.json — single-source src='{src}' parts_count={entries_count} (LAST RESORT BLOCK)")
                    continue
            elif not CONFLUENCE_REQUIRED and entries_count < 2:
                log(f"  🛡️ [SAFETY-FILTER-ALLOW] {e['token']}:{e.get('direction')} single-source allowed (CONFLUENCE_REQUIRED=False) — src='{src}'")

            log(f"  💾 [HOTSET-WRITE] {e['token']}:{e.get('direction')} src='{src}' parts={parts} entries_count={entries_count} score={e.get('score',0):.2f}")

            hotset_output.append({
                'token': e['token'],
                'direction': e['direction'],
                'confidence': e['confidence'],
                'final_confidence': e.get('final_confidence', e['confidence']),  # decider_run reads this
                'penalty_product': e.get('penalty_product', _penalty_product_tracker.get((e['token'].upper(), e['direction'].upper()), 1.0)),
                'reason': e.get('reason', ''),
                'source': src,
                'signal_type': e.get('signal_type', ''),  # actual signal_type from DB (not merged source)
                'entries_count': entries_count,
                'z_score': e.get('z_score', 0),
                'rsi_14': e.get('rsi_14', 50),             # RSI at entry
                'macd_hist': e.get('macd_hist', 0),         # MACD histogram at entry
                'combo_key': e.get('combo_key'),       # NEW: combo identity
                'rounds': e.get('rounds', 1),            # NEW: survival rounds (no +1 offset)
                'staleness': e.get('staleness', 1.0),   # NEW: staleness (1.0=fresh, 0.0=dead)
                'compact_rounds': e.get('compact_rounds', 0),  # PENDING failure count
                'final_score': e.get('score', 0.0),
                'tp_bonus_mult': e.get('tp_bonus_mult', 1.0),   # 1.5 if trend_purity present
                'survival_score': e.get('survival_score', 0.0),  # backward compat
                'survival_round': e.get('survival_round', 1),    # backward compat (= rounds)
                'entry_origin_ts': e.get('entry_origin_ts', e.get('timestamp', time.time())),  # staleness tracking
                'regime': e.get('regime', 'NEUTRAL'),            # 15m regime
                'regime_conf': e.get('regime_conf', 0),          # 15m regime confidence
                'wave_phase': e['wave_phase'],
                'is_overextended': e['is_overextended'],
                'price_acceleration': e['price_acceleration'],
                'momentum_score': e['momentum_score'],
                'speed_percentile': e['speed_percentile'],
                'signal_metadata': e.get('signal_metadata'),     # FIX: carry trader metadata (wallet, score, etc.) to hotset.json
                'timestamp': time.time(),
            })

        # BTC exemption is handled by guardian (close_position_hl and _close_paper_trade_db skip BTC)
        # No need to add BTC to hotset — guardian won't close BTC positions regardless

        if not dry:
            # FIX (2026-04-23): Remove tokens with open positions right before writing.
            # This closes the ~1-minute gap where guardian fires a trade but compactor
            # hasn't run yet. Guardian writes to PostgreSQL immediately on trade open,
            # but hotset.json only updates on the next compaction cycle. By checking
            # live PostgreSQL data here, we ensure that any token guardian just opened
            # is immediately removed from hot-set.json — preventing ghost signals and
            # the re-entry loop (MEME kept coming back because new signals kept appearing
            # while the traded one was stuck in hot-set).
            live_open_tokens = _get_open_tokens()
            if live_open_tokens:
                before = len(hotset_output)
                hotset_output = [e for e in hotset_output if e['token'].lower() not in live_open_tokens]
                removed = before - len(hotset_output)
                if removed:
                    log(f"  🛡️  [HOTSET-FILTER] Removed {removed} traded tokens (open pos): {sorted(live_open_tokens & {e['token'].lower() for e in hotset_output[:before]})}")

            import tempfile
            with FileLock('hotset_json'):
                tmp_fd, tmp_path = tempfile.mkstemp(
                    dir=os.path.dirname(HOTSET_FILE), prefix='hotset_', suffix='.tmp')
                try:
                    with os.fdopen(tmp_fd, 'w') as f:
                        json.dump({
                            'hotset': hotset_output,
                            'compaction_cycle': compaction_cycle,
                            'timestamp': time.time(),
                        }, f, indent=2)
                        f.flush()
                        os.fsync(tmp_fd)
                    os.replace(tmp_path, HOTSET_FILE)   # atomic on POSIX
                except Exception:
                    os.unlink(tmp_path, ignore_errors=True)
                    raise
            log(f"Wrote hotset.json with {len(hotset_output)} tokens (cycle={compaction_cycle})")

            # ── SYNC: signals.json is owned exclusively by hermes-trades-api.py ─────
            # hermes-trades-api rebuilds signals.json every 1 min from hotset.json.
            # signal_compactor previously called _enrich_and_write_signals() here,
            # creating a race: hermes-trades-api would overwrite it 1-4 min later
            # with its own DB view, causing Approved count to bounce around.
            # REMOVED (2026-04-28): signal_compactor no longer writes signals.json.

            # Heartbeat
            try:
                with FileLock('hotset_last_updated'):
                    hb_path = '/var/www/hermes/data/hotset_last_updated.json'
                    os.makedirs(os.path.dirname(hb_path), exist_ok=True)
                    with open(hb_path, 'w') as f:
                        json.dump({'last_compaction_ts': time.time()}, f)
            except Exception as e:
                log(f"Heartbeat write failed: {e}", 'WARN')
        else:
            log(f"[DRY] Would write hotset.json with {len(hotset_output)} tokens (cycle={compaction_cycle})")

        elapsed = time.time() - start
        log(f"Compaction done in {elapsed:.2f}s — {len(hotset_output)} tokens in hotset")

        # Purge executed signals older than 1 hour (keeps DB lean)
        # TWO-TIER PURGE (do not re-open as a defect — audit #241, 2026-11-09):
        #   tier 1 (here): fast-path 1h EXECUTED/FAILED + 2h EXPIRED/SKIPPED where executed=0.
        #   tier 2: scripts/archive-signals.py (hermes-archive-signals.timer 04:00Z) archives
        #     decision IN (SKIPPED,EXPIRED,EXECUTED,COMPACTED,WAIT,FAILED) older than 336h (14d)
        #     to archive/signals/signals_YYYY-MM.jsonl.gz (decision_reason preserved) then DELETE+VACUUM.
        #   sweep-expired rows (decision='EXPIRED' AND executed=1) match NEITHER tier-1 purge and are
        #   therefore called "zombies" — tier 2 already covers them at 14d. That is the retention
        #   window, not a leak: runtime DB min(created_at) stays ~15d old. Do NOT extend tier-1 WHERE.
        if purge_executed:
            _purge_executed_signals(hours=1, dry=dry)
            _purge_stale_unexecuted(hours=2, dry=dry)

        return {
            'hotset': hotset_output,
            'compaction_cycle': compaction_cycle,
            'approved': len(hotset_final),
            'rejected': 0,
        }
    # END OF CRITICAL SECTION LOCK (ISSUE-1)


def _purge_executed_signals(hours=1, dry=False):
    """Delete executed signals older than `hours` from the runtime DB.

    FIX (2026-05-19): Before deleting, cross-check PostgreSQL to ensure the
    signal actually has a corresponding trade. If a signal was marked EXECUTED
    but the brain.py DB INSERT failed (phantom execution), the signal must be
    restored to PENDING so decider_run retries it next cycle.

    Without this check, a failed DB INSERT + orphaned HL position causes:
      1. Signal marked EXECUTED in SQLite
      2. Compactor purges the EXECUTED signal
      3. HL position still open (no DB record)
      4. Guardian detects orphan, closes at loss
      5. New signal for same token can't execute (old EXECUTED still blocking)
    """
    # First: get all EXECUTED signals older than cutoff
    conn = sqlite3.connect(RUNTIME_DB, timeout=30)
    c = conn.cursor()
    c.execute("""
        SELECT id, token, direction FROM signals
        WHERE decision = 'EXECUTED'
          AND updated_at < datetime('now', '-' || ? || ' hours')
    """, (hours,))
    old_executed = c.fetchall()
    if not old_executed:
        conn.close()
        if dry:
            log(f"[DRY] Would check 0 executed signals older than {hours}h — nothing to do")
        else:
            log(f"Purged 0 executed signals older than {hours}h (none found)")
        return

    if dry:
        log(f"[DRY] Would check {len(old_executed)} executed signals older than {hours}h:")
        for sid, tok, d in old_executed:
            log(f"  [DRY]   id={sid} {tok} {d}")
        conn.close()
        return

    # Cross-check each old EXECUTED signal against PostgreSQL
    try:
        import psycopg2
        pg_conn = psycopg2.connect(host='/var/run/postgresql', database='brain', user='postgres')
        pg_cur = pg_conn.cursor()
    except Exception as pg_err:
        log(f"[WARN] Could not connect to PostgreSQL to verify signals: {pg_err}")
        log(f"  Falling back to blind purge — signal-to-trade linkage check SKIPPED")
        deleted = _do_purge(conn, c, hours)
        conn.close()
        return

    try:
        restored = 0
        for sid, tok, d in old_executed:
            # Check if there's ANY trade for this token (open or closed).
            # If a trade exists, the signal was legitimately executed (DB INSERT succeeded).
            # Only restore to PENDING if no trade record exists at all (phantom execution).
            pg_cur.execute("""
                SELECT id, status FROM trades
                WHERE token=%s AND direction=%s AND server='Hermes'
                ORDER BY id DESC
                LIMIT 1
            """, (tok.upper(), d.upper()))
            row = pg_cur.fetchone()
            if not row:
                # No trade found for this specific token+direction — phantom execution.
                # Restore to PENDING so decider_run can retry cleanly.
                # Note: guardian_orphan trades use 'guardian_orphan_insert' signal, not
                # the original signal source, so they won't match the signal's token+direction
                # in a way that masks phantom executions.
                # First check if there's already a PENDING signal with the same combo_key
                c.execute("SELECT combo_key FROM signals WHERE id=?", (sid,))
                ck_row = c.fetchone()
                if ck_row and ck_row[0]:
                    # Delete ALL signals with this combo_key that are PENDING (match the UNIQUE index)
                    c.execute("DELETE FROM signals WHERE combo_key=? AND decision='PENDING' AND executed=0", (ck_row[0],))
                try:
                    c.execute("""
                        UPDATE signals
                        SET decision='PENDING', executed=0, updated_at=CURRENT_TIMESTAMP
                        WHERE id=?
                    """, (sid,))
                except Exception as upd_err:
                    # Handle UNIQUE constraint race condition gracefully
                    if 'UNIQUE constraint' in str(upd_err):
                        log(f"  [PURGE-VERIFY] Skipping signal id={sid} ({tok} {d}) — combo_key conflict (race condition)")
                    else:
                        raise
                restored += 1
                log(f"  [PURGE-VERIFY] Restored signal id={sid} ({tok} {d}) to PENDING — no recent trade found")
    finally:
        pg_cur.close()
        pg_conn.close()

    deleted = _do_purge(conn, c, hours)
    conn.close()

    log(f"Purged {deleted} executed signals older than {hours}h"
        + (f", restored {restored} phantom signals to PENDING" if restored else ""))


def _do_purge(conn, c, hours):
    """Execute the actual DELETE for _purge_executed_signals. Returns rowcount.
    FIX (BUG-052): includes FAILED (claimed-but-no-trade) — same lifecycle as
    EXECUTED; FAILED means known-no-trade so no PG phantom-restore check needed."""
    c.execute("""
        DELETE FROM signals
        WHERE decision IN ('EXECUTED', 'FAILED')
          AND updated_at < datetime('now', '-' || ? || ' hours')
    """, (hours,))
    deleted = c.rowcount
    conn.commit()
    log(f"Purged {deleted} executed signals older than {hours}h")
    return deleted


def _purge_stale_unexecuted(hours=2, dry=False):
    """Delete dead unexecuted signals (EXPIRED/SKIPPED) older than `hours`.

    Keeps PENDING (live candidates) and EXECUTED (handled by _purge_executed_signals).
    Extends signal-purge per health-monitor recommendation 2026-10-08 — 28k+ stale
    unexecuted rows were accumulating because purge only covered executed signals.
    """
    conn = sqlite3.connect(RUNTIME_DB, timeout=30)
    try:
        c = conn.cursor()
        c.execute("""
            SELECT count(*) FROM signals
            WHERE decision IN ('EXPIRED','SKIPPED')
              AND executed = 0
              AND updated_at < datetime('now', '-' || ? || ' hours')
        """, (hours,))
        n = c.fetchone()[0]
        if dry:
            log(f"[DRY] Would purge {n} stale unexecuted signals (EXPIRED/SKIPPED older than {hours}h)")
            return n
        if n == 0:
            log(f"Purged 0 stale unexecuted signals (EXPIRED/SKIPPED older than {hours}h)")
            return 0
        c.execute("""
            DELETE FROM signals
            WHERE decision IN ('EXPIRED','SKIPPED')
              AND executed = 0
              AND updated_at < datetime('now', '-' || ? || ' hours')
        """, (hours,))
        deleted = c.rowcount
        conn.commit()
        log(f"Purged {deleted} stale unexecuted signals (EXPIRED/SKIPPED older than {hours}h)")
        return deleted
    finally:
        conn.close()


def _filter_safe_prev_hotset(prev_hotset):
    """Filter previous hotset entries through all safety rules.

    FIX (2026-04-22): Also check cooldown — tokens in loss cooldown must NOT be
    preserved from previous hotset. Without this, a cooldown'd token that survived
    in hotset from the previous cycle would be re-added on every compaction even
    though it should be blocked.
    """
    from signal_schema import _is_loss_cooldown_active
    filtered = []
    for entry in prev_hotset.values():
        tok = entry.get('token', '')
        direction = entry.get('direction', '').upper()
        src = entry.get('source', '')

        # CRITICAL DEBUG: log ALL preserved entries and their filter outcomes
        sp_debug = [p.strip() for p in (src or '').split(',') if p.strip()]
        debug_msg = f"  🔍 [PRESERVE-CHECK] {tok}:{direction} src='{src}' parts={sp_debug} count={len(sp_debug)}"

        # FIX (bug_hunter H1/H2, scoped to mirrors): jup_yolo entries are NEVER
        # preserved. The mirror refreshes every 60s — a carried-forward entry is
        # pure staleness risk: preserved → PRESERVE-APPROVED-UPSERT → decider
        # re-attempts EXEC every cycle on a gate-skipped row (row never re-approved
        # because UPSERT's decision='APPROVED' SELECT misses SKIPPED → clones).
        # A fresh mirror signal replaces it next cycle, so preservation has no value here.
        if 'jup_yolo' in (src or ''):
            log(f"  🪞 [PRESERVE-EXCLUDE] {tok}:{direction} — jup_yolo mirror never preserved (staleness guard)")
            continue

        # Cooldown check: skip tokens in loss cooldown (guardian loss cooldown only)
        # Do NOT use get_cooldown() here — it checks ALL PostgreSQL cooldowns,
        # including per-signal-generator cooldowns that would block valid multi-source
        # signals that never caused a losing trade.
        if _is_loss_cooldown_active(tok, direction):
            # ── TVS Cooldown Override (preserve path) ────────────────────────
            # Override cooldown if thesis was validated and setup improved
            # CRITICAL: Must match main scoring loop logic or override gets undone
            _tvs_preserve_override = False
            try:
                from hermes_constants import TVS_ENABLED, TVS_COOLDOWN_OVERRIDE, TVS_MIN_CONFIDENCE_FOR_OVERRIDE
                if TVS_ENABLED and TVS_COOLDOWN_OVERRIDE:
                    _conf = entry.get('confidence', 0)
                    if _conf and _conf >= TVS_MIN_CONFIDENCE_FOR_OVERRIDE:
                        _tvs_pc = None
                        try:
                            from signal_schema import _runtime, _get_conn
                            _tvs_pc = _get_conn(_runtime())
                            _tvs_pcc = _tvs_pc.cursor()
                            _tvs_pcc.execute("""
                                SELECT thesis_validated FROM signal_outcomes
                                WHERE token = ? AND direction = ? AND signal_type = ? AND thesis_validated IS NOT NULL
                                ORDER BY created_at DESC LIMIT ?
                            """, (tok.upper(), direction.upper(), src.split(',')[0].strip() if src else '', TVS_LOOKBACK_TRADES))
                            _tvs_pcr = _tvs_pcc.fetchall()
                            if _tvs_pcr and len(_tvs_pcr) >= 2:
                                _tvs_pv = sum(1 for r in _tvs_pcr if r[0] == 1)
                                _tvs_pp = _tvs_pv / len(_tvs_pcr)
                                if _tvs_pp > 0.5:
                                    _tvs_preserve_override = True
                        except Exception:
                            pass
                        finally:
                            if _tvs_pc:
                                try: _tvs_pc.close()
                                except: pass
            except ImportError:
                pass
            
            if not _tvs_preserve_override or not _can_override_cooldown(tok, direction):
                continue
        src = entry.get('source', '')
        # bug_hunter 2026-10-31: central helper (Option D jup_yolo_mirrored SHORT exemption)
        from directional_block import is_directional_blocked
        if is_directional_blocked(tok, direction, src):
            continue
        if is_solana_only(tok):
            continue
        if is_delisted(tok):
            continue
        # Skip tokens with open positions — don't preserve entries for tokens already traded
        live_open = _get_open_tokens()
        if tok.lower() in live_open:
            continue
        # Staleness check: drop entries that are too old
        # (recomputed in _preserve_previous_hotset, but must be checked here too)
        entry_staleness = entry.get('staleness', 0)
        if entry_staleness <= 0.01:
            continue  # too old — don't preserve
        # ── TIME-BASED STALENESS: don't preserve entries older than 5 minutes ──
        # FIX: Preserved entries bypass detection function — stale signals slip through
        entry_time = entry.get('time', '')
        if entry_time:
            try:
                entry_ts = time.mktime(time.strptime(entry_time[:19], '%Y-%m-%d %H:%M:%S'))
                if time.time() - entry_ts > 300:  # 5 minutes
                    log(f"  🚫 [PRESERVE-TIME-BLOCK] {tok}:{direction} preserved entry too old ({(time.time()-entry_ts)/60:.0f}min)")
                    continue
            except Exception:
                pass
        # ── CONF_FILTER: block preserved entries outside valid confidence range ──
        # Without this, entries with conf >= CONF_FILTER_MAX or conf < CONF_FILTER_MIN
        # survive through the preserved hotset path (they were added before the filter
        # was implemented, or entered via a path that bypassed _score_signal).
        from hermes_constants import CONF_FILTER_ENABLED as _CFE, CONF_FILTER_MAX as _CFX, CONF_FILTER_MIN as _CFN
        _entry_conf = entry.get('confidence', 0)
        if _CFE and (_entry_conf >= _CFX or _entry_conf < _CFN):
            log(f"  🛡️  [CONF-FILTER-PRESERVE] {tok} {direction} BLOCKED — conf={_entry_conf:.0f} outside [{_CFN},{_CFX})")
            continue
        src_str = src.strip() if src else ''
        # ── Source blacklist filter (mirrors signal_schema.validate_source) ─────────
        from signal_schema import validate_source
        if validate_source(src_str) == 'unknown':
            continue
        sp = [p.strip() for p in src_str.split(',') if p.strip()]
        # ── Hard requirements for preserve entries ──────────────────────────────
        # Empty — no hard requirements. Add constraints here to filter
        # preserve entries (e.g. require RS, require minimum confidence).
        # These apply only to PRESERVED (prev_hotset) entries, not fresh signals.
        HARD_REQUIREMENTS = []  # e.g. ['rs'] to require RS component
        # ── Trend purity: bonus multiplier (not hard requirement) ─────────────
        # Signals with trend_purity get +75% final score (boosted from +50% 2026-09-11).
        has_trend_purity = ('trend_purity+' in sp or 'trend_purity-' in sp)
        tp_bonus = 1.75 if has_trend_purity else 1.0
        entry['tp_bonus_mult'] = tp_bonus
        # breakout is single-source but exempt from confluence requirement
        # (it writes to DB directly and bypasses the normal pipeline)
        if src == 'breakout':
            pass  # exempt, allow through
        elif not CONFLUENCE_REQUIRED and len(sp) >= 1:
            pass  # ponytail: CONFLUENCE_REQUIRED=False → single-source allowed through preserve
        elif len(sp) < 2:
            # Check if single-source signal is in the standalone bypass list
            bare_src_check = re.sub(r'\d+$', '', src.rstrip('+-')) if src else ''
            _src_stripped_p = src.rstrip('+-') if src else ''
            if bare_src_check in STANDALONE_BYPASS_SIGNALS or _src_stripped_p in STANDALONE_BYPASS_SIGNALS:
                pass  # backtested standalone — allow through preserve
            # ── ichimoku LONG standalone bypass (CEO 2026-10-20) ──────────
            elif ('ichimoku' in bare_src_check and direction.upper() == 'LONG'):
                try:
                    from hermes_constants import ICHIMOKU_LONG_BYPASS_ENABLED
                    if ICHIMOKU_LONG_BYPASS_ENABLED:
                        pass  # ichimoku LONG bypass — allow through preserve
                    else:
                        log(f"  🚫 [PRESERVE-FILTER] {tok}:{direction} skipped — ichimoku bypass disabled")
                        continue
                except ImportError:
                    log(f"  🚫 [PRESERVE-FILTER] {tok}:{direction} skipped — ichimoku import failed")
                    continue
            else:
                log(f"  🚫 [PRESERVE-FILTER] {tok}:{direction} skipped — only {len(sp)} sources (need 2+): {sp}")
                continue
        # NOTE: The old hzscore-only filter (first-source='hzscore' + no comma) was
        # removed — it was redundant with the confluence gate above. If a preserved
        # entry has 2+ sources it passed the gate legitimately. If it has 1 source
        # it's already filtered by the < 2 check above.
        # Back-fill final_confidence for entries from older compaction runs
        if 'final_confidence' not in entry:
            entry['final_confidence'] = entry.get('confidence', 50)
        # FIX (2026-04-26): Refresh timestamp AND recompute staleness.
        # Previously only timestamp was refreshed, leaving staleness stale.
        # Staleness should reflect how long the combo has been continuously in the
        # hot-set — computed from entry_origin_ts (first time the combo entered).
        # Each preserve pass: age = (now - entry_origin_ts) / 60, staleness = max(0, 1 - age/5).
        # On first entry: entry_origin_ts = current_ts (fresh start).
        # On subsequent preserves: entry_origin_ts preserved from first entry.
        entry_origin_ts = entry.get('entry_origin_ts')
        current_ts = time.time()
        if entry_origin_ts is None:
            entry_origin_ts = current_ts  # First time this entry is in hot-set
            entry['entry_origin_ts'] = entry_origin_ts
        entry['timestamp'] = current_ts
        age_min = (current_ts - entry_origin_ts) / 60.0
        decay_rate = FAVORITES_RESIDENCY_DECAY if tok in FAVORITES else 0.2
        entry['staleness'] = max(0.0, 1.0 - age_min * decay_rate)
        # Expire entries with staleness <= 0.01 (5+ minutes old from entry_origin_ts)
        if entry['staleness'] <= 0.01:
            continue
        # ── Per-coin WR filter (2026-05-11) ─────────────────────────────────
        # Same WR check as run_compaction hotset_final loop — apply to
        # preserved entries too, so blocked tokens don't sneak back in.
        wr, wr_count = _get_token_wr(tok, direction)
        if wr < TOKEN_WR_THRESHOLD and wr_count >= TOKEN_WR_MIN_SAMPLE:
            continue
        # NOTE: rounds and compact_rounds are NOT decremented here.
        # Rounds only increment when the combo fires again in a new cycle.
        # compact_rounds is irrelevant for hot-set exit — staleness is the only timer.
        filtered.append(entry)
        log(f"  ✅ [PRESERVE-PASS] {tok}:{direction} src='{src}' parts={sp_debug} count={len(sp_debug)} passed all filters -> preserved")
    if filtered:
        log(f"Preserving {len(filtered)} tokens from previous hotset")
    else:
        log(f"  ℹ️  [PRESERVE-EMPTY] 0 tokens preserved from previous hotset")
    return filtered


def _preserve_previous_hotset(dry=False):
    """Called when no signals available — preserve previous hotset if safe."""
    prev_hotset = {}
    if os.path.exists(HOTSET_FILE):
        try:
            with open(HOTSET_FILE) as f:
                data = json.load(f)
                for s in data.get('hotset', []):
                    # Back-fill final_confidence for entries from older compaction runs
                    if 'final_confidence' not in s:
                        s['final_confidence'] = s.get('confidence', 50)
                    # Recompute staleness from entry_origin_ts so stale values from disk
                    # don't persist across compaction cycles. Without this, staleness read
                    # from file is carried forward until _filter_safe_prev_hotset corrects
                    # it in-memory — but the corrected value never persists to file until
                    # the next compaction write.
                    origin = s.get('entry_origin_ts')
                    if origin:
                        age_m = (time.time() - origin) / 60.0
                        decay_rate = FAVORITES_RESIDENCY_DECAY if s.get('token', '') in FAVORITES else 0.2
                        s['staleness'] = max(0.0, 1.0 - age_m * decay_rate)
                    prev_hotset[f"{s['token']}:{s['direction']}"] = s
        except Exception as e:
            pass

    filtered = _filter_safe_prev_hotset(prev_hotset)
    prev_cycle = 0
    if os.path.exists(HOTSET_FILE):
        try:
            with open(HOTSET_FILE) as f:
                prev_cycle = json.load(f).get('compaction_cycle', 0)
        except Exception:
            pass
    compaction_cycle = prev_cycle + 1

    hotset_output = []
    for e in filtered:
        src = e.get('source', '')
        # Count raw source entries (comma-separated)
        parts = [p.strip() for p in (src or '').split(',') if p.strip()]
        entries_count = len(parts) if parts else 1
        entry = dict(e, timestamp=time.time())
        # FIX (2026-05-12): Always recalculate entries_count from the current source string.
        # Previously used e.get('entries_count', entries_count) which preserved a stale
        # entries_count from a previous cycle when source had more components.
        # This caused single-source signals to slip through the confluence filter
        # (len(source_parts) < 2) because their stale entries_count claimed 2 sources.
        entry['entries_count'] = entries_count
        hotset_output.append(entry)

    # BTC exemption is handled by guardian — no need to add to hotset

    if not dry:
        with FileLock('hotset_json'):
            with open(HOTSET_FILE, 'w') as f:
                json.dump({
                    'hotset': hotset_output[:20],
                    'compaction_cycle': compaction_cycle,
                    'timestamp': time.time(),
                }, f, indent=2)
        log(f"Preserved {len(hotset_output)} tokens from previous hotset (cycle={compaction_cycle})")

        try:
            with FileLock('hotset_last_updated'):
                hb_path = '/var/www/hermes/data/hotset_last_updated.json'
                os.makedirs(os.path.dirname(hb_path), exist_ok=True)
                with open(hb_path, 'w') as f:
                    json.dump({'last_compaction_ts': time.time()}, f)
        except Exception:
            pass
    else:
        log(f"[DRY] Would preserve {len(hotset_output)} tokens from previous hotset")

    return {
        'hotset': hotset_output[:20],
        'compaction_cycle': compaction_cycle,
        'approved': 0,
        'rejected': 0,
    }


def _enrich_and_write_signals(hotset_entries):
    """
    Write signals.json with the hot_set enriched from the freshly-written hotset.json.
    This is called immediately after writing hotset.json in the same compaction
    cycle, ensuring both files are always in sync.

    Previously, hermes-trades-api.py would re-read hotset.json up to 5 minutes
    later, rebuild the hot_set from DB queries, and write signals.json separately.
    This caused hot_set divergence: tokens visible on the dashboard could differ
    from what was actually in the hot-set.
    """
    import fcntl

    def _atomic_write(data, path):
        lock_path = path + '.lock'
        with open(lock_path, 'w') as lf:
            fcntl.flock(lf.fileno(), fcntl.LOCK_EX)
            with open(path, 'w') as f:
                json.dump(data, f, indent=2)
            fcntl.flock(lf.fileno(), fcntl.LOCK_UN)

    def _live_rsi(tok, cur):
        try:
            cur.execute(
                "SELECT rsi_14 FROM signals WHERE token=? AND rsi_14 IS NOT NULL "
                "ORDER BY created_at DESC LIMIT 1", (tok,)
            )
            row = cur.fetchone()
            return row[0] if row else None
        except Exception:
            return None

    def _live_macd(tok, cur):
        try:
            cur.execute(
                "SELECT macd_hist FROM signals WHERE token=? AND macd_hist IS NOT NULL "
                "ORDER BY created_at DESC LIMIT 1", (tok,)
            )
            row = cur.fetchone()
            return row[0] if row else None
        except Exception:
            return None

    def _live_zscore(tok, cur):
        try:
            cur.execute(
                "SELECT z_score FROM signals WHERE token=? AND z_score IS NOT NULL "
                "ORDER BY created_at DESC LIMIT 1", (tok,)
            )
            row = cur.fetchone()
            return row[0] if row else None
        except Exception:
            return None

    def _live_price(tok, cur):
        try:
            cur.execute(
                "SELECT price FROM signals WHERE token=? AND price IS NOT NULL AND price > 0 "
                "ORDER BY created_at DESC LIMIT 1", (tok,)
            )
            row = cur.fetchone()
            return row[0] if row else None
        except Exception:
            return None

    # Build hot_set from hotset_entries (same format hermes-trades-api uses)
    hot_set = []
    conn = sqlite3.connect(RUNTIME_DB, timeout=30)
    conn.row_factory = sqlite3.Row
    cur = conn.cursor()

    for e in hotset_entries:
        tok = e['token']
        rsi = _live_rsi(tok, cur)
        macd = _live_macd(tok, cur)
        z = _live_zscore(tok, cur)
        price = _live_price(tok, cur)

        entry = {
            'token': tok,
            'direction': e.get('direction', 'SHORT').upper(),
            'type': 'hot set',
            'sources': e.get('source', ''),
            'confidence': round(float(e.get('confidence', 0)), 1),
            'base_conf': round(float(e.get('confidence', 0)), 1),
            'entry_count': e.get('entries_count', e.get('compact_rounds', 1)),
            'price': price or e.get('price', 0),
            'rsi': rsi,
            'macd': macd,
            'zscore': e.get('z_score', 0),
            'rounds': e.get('survival_round', 0),
            'survival': e.get('survival_score', 0),
            'last_seen': str(e.get('timestamp', time.time())),
            'speed_pctl': round(float(e.get('speed_percentile', 50) or 50), 1),
            'vel_5m': round(float(e.get('price_velocity_5m', 0) or 0), 3),
            'accel': round(float(e.get('price_acceleration', 0) or 0), 3),
            'is_stale': False,
            'wave_phase': e.get('wave_phase', 'neutral'),
            'is_overextended': e.get('is_overextended', False),
            'decision': 'APPROVED',
        }
        hot_set.append(entry)

    conn.close()

    # Read existing signals.json and update only hot_set + timestamp
    # (keep signals[], approved, executed, pending, stats from the last API run)
    result = {'hot_set': hot_set, 'updated': datetime.now(timezone.utc).isoformat().replace('+00:00', 'Z')}
    if os.path.exists(SIGNALS_JSON):
        try:
            with open(SIGNALS_JSON) as f:
                existing = json.load(f)
            # Carry over all fields except hot_set and updated
            for key in existing:
                if key not in ('hot_set', 'updated'):
                    result[key] = existing[key]
        except Exception:
            pass  # Write what we have

    _atomic_write(result, SIGNALS_JSON)


if __name__ == '__main__':
    import time as _t
    _main_start = _t.time()
    parser = argparse.ArgumentParser(description='Deterministic signal compactor')
    parser.add_argument('--dry', action='store_true', help='Dry run (log only, no write)')
    parser.add_argument('--verbose', action='store_true', help='Log per-signal scoring details')
    parser.add_argument('--purge-executed', action='store_true', help='Purge executed (>1h) and stale unexecuted EXPIRED/SKIPPED (>2h) signals')
    parser.add_argument('--purge-only', action='store_true', help='Only purge — skip compaction entirely')
    args = parser.parse_args()

    if args.purge_only:
        _purge_executed_signals(hours=1, dry=args.dry)
        _purge_stale_unexecuted(hours=2, dry=args.dry)
        print("Purge complete.")
        sys.exit(0)

    try:
        result = run_compaction(dry=args.dry, verbose=args.verbose, purge_executed=args.purge_executed)
        _elapsed = _t.time() - _main_start
        print(f"\nResult: {len(result['hotset'])} hotset entries | cycle={result['compaction_cycle']} | "
              f"approved={result['approved']} | rejected={result['rejected']} | {_elapsed:.1f}s total", flush=True)
    except Exception as e:
        import traceback
        _elapsed = _t.time() - _main_start
        print(f"\nFATAL ERROR in run_compaction ({_elapsed:.1f}s):", file=sys.stderr)
        traceback.print_exc(file=sys.stderr)
        sys.exit(1)
