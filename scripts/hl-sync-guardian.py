#!/usr/bin/env python3
"""
hl-sync-guardian.py — Continuous watchdog that keeps HL positions in sync with paper DB.

Runs as a background daemon. Every 60s:
  1. Fetch live HL positions
  2. Fetch paper DB open trades (exchange = 'Hyperliquid')
  3. Reconcile: if HL position exists but no paper trade → CREATE paper trade first, then close (orphan recovery)
  4. Reconcile: if paper trade exists but no HL position → mirror paper→HL (paper orphans)
  5. Sync HL realized PnL back to paper trades
  6. Close missing DB trades (position no longer on HL)
  7. Log sync status

Migrated from combined-trading.py:
  - get_copied_trades() / save_copied_trades() — tracks paper→HL mirrors
  - reconcile_hype_to_paper() — HL→paper reconciliation (key fix: creates paper trade before orphan close)
  - sync_pnl_from_hype() — syncs HL realized PnL to brain.trades
  - get_token_intel() — provides token data to ai-decider (simplified)
  - record_entry_features() / record_exit_features() — feature logging
  - close_orphan_paper_trades() — paper→HL mirroring
"""
import sys, time, json, subprocess, argparse, os, re, fcntl, math
sys.path.insert(0, '/root/.hermes/scripts')
from _secrets import BRAIN_DB_DICT
from hermes_file_lock import FileLock
from pnl_utils import compute_close_pnl, compute_live_pnl, fee_blob, fee_notional

# Non-HL tokens that appear in HL data but are not tradeable (phantom positions)
HL_TOKEN_BLOCKLIST=frozenset({'HILL', 'FIRE', 'FORTH', 'ALPINE', 'DOGET', 'XRP',
    'JELLY', 'FRIEND', 'FTM', 'CANTO', 'MANTA',
    'LOOM', 'SRM', 'SAGE', 'SAMO', 'DUST', 'HNT', 'STABLE', 'STBL'})

# ── Self-close (UNPROTECTABLE coins) ──────────────────────────────────────────
# Coins where HL rejects TP/SL trigger orders. Guardian maintains tpsl_self_close
# table and monitors breach locally, replacing self_close_watcher.py (2026-04-23).
SELF_CLOSE_TABLE = "tpsl_self_close"
UNPROTECTABLE_COINS = frozenset({'AAVE', 'MORPHO', 'ASTER', 'PAXG', 'BTC', 'AVNT', 'PENDLE', 'MET'})

# ── Shared HL positions cache (avoids redundant /info calls within a cycle) ────
_hl_positions_cache = {}        # {coin: position_data}
_hl_positions_cache_time = 0
_HL_POSITIONS_CACHE_TTL = 30    # seconds — valid for one guardian cycle

def _get_cached_hl_positions():
    """Return cached HL positions if fresh, else refetch.
    
    Tries shared hype_cache first (written by pipeline), falls back to direct
    API call only if the cache is stale (>60s) or missing. This eliminates
    duplicate /info API calls when both guardian and pipeline run on the same
    60s schedule.
    """
    global _hl_positions_cache, _hl_positions_cache_time
    if time.time() - _hl_positions_cache_time < _HL_POSITIONS_CACHE_TTL:
        return _hl_positions_cache
    
    # ── Step 1: Try shared hype_cache (written by pipeline's position_manager) ──
    # This avoids a redundant /info API call when pipeline ran recently.
    try:
        import hype_cache as hc
        cached = hc.get_cached_positions()
        if cached:
            _hl_positions_cache = cached
            _hl_positions_cache_time = time.time()
            return _hl_positions_cache
    except Exception:
        pass  # Shared cache miss/stale — fall through to direct fetch
    
    # ── Step 2: Direct API fallback (only if cache is cold) ──
    try:
        fresh = get_open_hype_positions_curl()
        _hl_positions_cache = fresh  # already {coin: position_data} dict
        _hl_positions_cache_time = time.time()
    except Exception:
        pass  # Return stale cache on error
    return _hl_positions_cache

def _is_token_tradeable(token: str) -> bool:
    """Check if token is on HL blocklist (non-tradeable phantom tokens).
    Uses shared hype_cache instead of direct HL API call."""
    if token.upper() in HL_TOKEN_BLOCKLIST:
        return False
    # Verify via shared cache (written by price_collector)
    try:
        import hype_cache as hc
        mids = hc.get_allMids()
        if token not in mids:
            return False
    except:
        pass
    return True


# Clean up heartbeat on normal exit
import atexit
def _cleanup_guardian():
    global _LOCK_ACQUIRED
    _LOCK_ACQUIRED = False
    try:
        if os.path.exists(_HEARTBEAT_FILE):
            os.unlink(_HEARTBEAT_FILE)
    except Exception:
        pass
    try:
        if _lock_fd is not None:
            fcntl.flock(_lock_fd, fcntl.LOCK_UN)
            os.close(_lock_fd)
    except Exception:
        pass

atexit.register(_cleanup_guardian)

# ── Process lock: prevent multiple guardian instances ───────────────────────
# Uses a heartbeat file instead of simple flock — allows stale lock detection
# so a standby guardian can take over if the primary dies unexpectedly.
_LOCK_FILE = '/tmp/hermes-guardian.lock'
_HEARTBEAT_FILE = '/tmp/hermes-guardian-heartbeat.json'
_LOCK_ACQUIRED = False

def _is_primary_alive():
    """Check if the primary guardian process is still alive by reading its PID from heartbeat."""
    try:
        with open(_HEARTBEAT_FILE) as f:
            hb = json.load(f)
        pid = hb.get('pid')
        if pid is None:
            return True  # No PID yet, assume we're primary
        import os
        try:
            os.kill(pid, 0)
            return True  # Process alive
        except OSError:
            return False  # Process dead
    except (FileNotFoundError, json.JSONDecodeError):
        return True  # No heartbeat file — we're primary

def _write_heartbeat():
    """Write heartbeat with PID so other guardians can detect if we're alive."""
    try:
        with open(_HEARTBEAT_FILE, 'w') as f:
            json.dump({'pid': os.getpid(), 'started': time.strftime('%Y-%m-%d %H:%M:%S'), 'beat': time.time()})
    except Exception:
        pass

def _acquire_lock_with_heartbeat():
    """Acquire lock using flock + heartbeat file for stale lock detection."""
    global _LOCK_ACQUIRED
    import os

    _lock_fd = os.open(_LOCK_FILE, os.O_CREAT | os.O_RDWR, 0o644)
    try:
        fcntl.flock(_lock_fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
        _LOCK_ACQUIRED = True
    except (IOError, OSError):
        os.close(_lock_fd)
        _lock_fd = None
        if not _is_primary_alive():
            log('[WARN] Primary guardian dead — taking over lock', 'WARN')
            _lock_fd = os.open(_LOCK_FILE, os.O_CREAT | os.O_RDWR, 0o644)
            try:
                fcntl.flock(_lock_fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
                _LOCK_ACQUIRED = True
            except (IOError, OSError):
                os.close(_lock_fd)
                _lock_fd = None
                print('[FATAL] Could not acquire guardian lock — exiting')
                sys.exit(1)
        else:
            print('[FATAL] Guardian already running — exiting')
            sys.exit(1)

    _write_heartbeat()

    import threading
    def heartbeat_loop():
        while _LOCK_ACQUIRED:
            _write_heartbeat()
            time.sleep(30)
    hb_thread = threading.Thread(target=heartbeat_loop, daemon=True)
    hb_thread.start()

    return _lock_fd

_lock_fd = None  # only acquire when run as script, not when imported (position_manager imports _compute_mfe_mae)
if __name__ == '__main__':
    _lock_fd = _acquire_lock_with_heartbeat()
sys.path.insert(0, '/root/.hermes/scripts')

from paths import *
from hermes_ab_utils import get_cached_ab_variant
from hermes_constants import SHORT_BLACKLIST, LONG_BLACKLIST, ATR_SL_MIN, ATR_SL_MAX, ATR_TP_MIN, ATR_TP_MAX, ATR_TP_K_MULT, ATR_SL_MIN_ACCEL, ATR_TP_MIN_ACCEL, ATR_K_NORMAL_VOL, ATR_PCT_FALLBACK, MAX_HYPE_POSITIONS, STALE_ROTATION_ENABLED, MAX_OPEN_POSITIONS
from hyperliquid_exchange import (
    get_open_hype_positions_curl, get_exchange, get_realized_pnl,
    get_trade_history, is_live_trading_enabled, mirror_open, mirror_open_batch,
    hype_coin, is_delisted, replace_sl, replace_tp, place_tp_sl_batch,
    _hl_price_decimals, cancel_all_open_orders,
)

import json  # for json.dumps in penalty recording

# ── Loss cooldown ─────────────────────────────────────────────────────────────
# Imported from paths.py (SINGLE SOURCE). Previous inline definitions were
# duplicated across hl-sync-guardian.py, position_manager.py, and cascade_flip.py.
from hermes_constants import LOSS_COOLDOWN_FILE, LOSS_COOLDOWN_BASE, LOSS_COOLDOWN_MAX

from hermes_log import log
def _load_cooldowns() -> dict:
    try:
        with open(LOSS_COOLDOWN_FILE) as f:
            return json.load(f)
    except Exception:
        return {}

def _save_cooldowns(data: dict) -> None:
    from hermes_file_lock import FileLock
    try:
        with FileLock('loss_cooldown'):
            with open(LOSS_COOLDOWN_FILE, 'w') as f:
                json.dump(data, f, indent=2)
    except Exception as e:
        log(f'[_save_cooldowns] FAILED to write {LOSS_COOLDOWN_FILE}: {e}', 'FAIL')
        raise  # Re-raise so caller knows the save failed

def _is_loss_cooldown_active(token: str, direction: str) -> bool:
    key = f"{token.upper()}:{direction.upper()}"
    data = _load_cooldowns()
    import time as _time
    now = _time.time()
    entry = data.get(key)
    if not entry:
        return False
    expiry = entry.get('expires', 0) if isinstance(entry, dict) else entry
    return expiry > now

def _record_loss_cooldown(token: str, direction: str) -> None:
    """
    Record a loss cooldown for token+direction. Called when guardian closes a losing trade.

    Guardian is purely protective — only writes if the pipeline did NOT already write a
    cooldown entry. If an entry already exists (from pipeline with reason='loss'), skip.
    Writes with reason='guardian' to distinguish from pipeline's reason='loss'.
    """
    if _is_loss_cooldown_active(token, direction):
        return  # Already in cooldown (pipeline or prior guardian entry)
    key = f"{token.upper()}:{direction.upper()}"
    data = _load_cooldowns()
    # Skip if pipeline already wrote a proper loss cooldown
    existing = data.get(key, {})
    if existing.get('reason') == 'loss':
        log(f'  [Guardian] Pipeline already recorded loss cooldown for {key} — skipping', 'INFO')
        return
    entry = data.get(key)
    if entry is None:
        streak = 1
    elif isinstance(entry, dict):
        streak = entry.get('streak', 0) + 1
    else:
        streak = 1
    hours = min(LOSS_COOLDOWN_BASE * (2 ** (streak - 1)), LOSS_COOLDOWN_MAX)
    import time as _time
    expiry = _time.time() + (hours * 3600)
    data[key] = {'expires': expiry, 'streak': streak, 'hours': hours, 'reason': 'guardian'}
    try:
        _save_cooldowns(data)
        log(f'  [Guardian] LOSS COOLDOWN: {token} {direction} streak={streak} blocked for {hours:.1f}h', 'WARN')
    except Exception as e:
        log(f'  [Guardian] LOSS COOLDOWN FAILED for {token} {direction}: {e}', 'FAIL')

# ── Instrumented checkpoint + event logging ──────────────────────────────────
try:
    from checkpoint_utils import checkpoint_write, checkpoint_read_last, detect_incomplete_run
except Exception:
    checkpoint_write = lambda *a, **k: ''
    checkpoint_read_last = detect_incomplete_run = lambda *a, **a2: None

try:
    from event_log import log_event, EVENT_POSITION_OPEN, EVENT_POSITION_CLOSED, EVENT_CHECKPOINT_RECOVERY
except Exception:
    log_event = lambda *a, **k: None

DRY = False  # Default is LIVE. Use --dry flag (not --apply) for dry-run mode.
# NOTE: systemd service runs WITHOUT --apply by default — set DRY=False here to enable guardian closes.
# Override with --apply flag if you need temporary dry-run without changing this file.
INTERVAL = 60  # seconds between checks
# BUG-FIX: CUT_LOSER_THRESHOLD was used on line ~901 before being defined at ~918 inside
# the same function → UnboundLocalError at runtime. Now defined at module scope.
CUT_LOSER_THRESHOLD = -3.0
MAX_CONSECUTIVE_FAILURES = 5
# BUG-5: Configurable slippage for guardian market closes (was hardcoded 0.01).
# 0.005 = 0.5% — conservative for liquid markets, safe for illiquid tokens.
CLOSE_SLIPPAGE = 0.005
LOG_FILE = '/root/.hermes/logs/sync-guardian.log'
DATA_DIR = '/root/.hermes/data'
COPIED_TRADES_FILE = os.path.join(DATA_DIR, 'copied-trades-state.json')

# FIX (2026-04-01): Persistent reconciliation state — prevents guardian from creating
# duplicate trade records when the same HL position is seen across multiple guardian cycles.
# Key: token.upper() -> {trade_id, entry_px, direction, reconciled_at}
# When guardian reconciles an HL position, record it here.
# Next cycle: if HL pos exists AND token is in reconciled state with a live trade_id,
# DO NOT create a new record — the existing one is the source of truth.
_RECONCILED_STATE_FILE = os.path.join(DATA_DIR, 'reconciled-hl-positions.json')

def _load_reconciled_state():
    """Load persisted reconciled state from disk."""
    try:
        with open(_RECONCILED_STATE_FILE) as f:
            return json.load(f)
    except:
        return {}

def _save_reconciled_state(state):
    """Persist reconciled state to disk, pruning entries older than 24 hours."""
    try:
        # Prune stale entries (not updated in >24h — position was closed and forgotten)
        cutoff = time.time() - 86400  # 24 hours ago
        pruned = 0
        cleaned = {}
        for tok, entry in state.items():
            reconciled_at_str = entry.get('reconciled_at', '')
            if reconciled_at_str:
                try:
                    entry_ts = time.mktime(time.strptime(reconciled_at_str, '%Y-%m-%d %H:%M:%S'))
                    if entry_ts < cutoff:
                        pruned += 1
                        continue
                except (ValueError, TypeError):
                    pass  # malformed timestamp — keep entry
            cleaned[tok] = entry
        if pruned > 0:
            log(f'  [STALE-CLEANUP] removed {pruned} stale reconciled entries (>24h old)')
        with FileLock('reconciled_state'):
            with open(_RECONCILED_STATE_FILE, 'w') as f:
                json.dump(cleaned, f)
    except Exception as e:
        log(f'  Warning: could not save reconciled state: {e}', 'WARN')

def _mark_hl_reconciled(token, trade_id, entry_px, direction):
    """Record that an HL position has been reconciled to a specific trade_id."""
    state = _load_reconciled_state()
    state[token.upper()] = {
        'trade_id': trade_id,
        'entry_px': entry_px,
        'direction': direction,
        'reconciled_at': time.strftime('%Y-%m-%d %H:%M:%S')
    }
    _save_reconciled_state(state)

def _get_reconciled_trade_id(token):
    """Get the trade_id that was reconciled for this HL position, or None."""
    state = _load_reconciled_state()
    return state.get(token.upper(), {}).get('trade_id')

def _clear_reconciled_token(token):
    """Clear reconciled state when an HL position is gone (closed on HL)."""
    state = _load_reconciled_state()
    if token.upper() in state:
        del state[token.upper()]
        _save_reconciled_state(state)

# ── Guardian Closing Markers (race-condition fix) ─────────────────────────────
# When guardian initiates a close for a token (orphan recovery or HL→paper close),
# it writes a marker here BEFORE calling market_close. This allows signal_compactor/
# decider_run to skip executing new trades for that token while the close is in-flight.
#
# Key race: guardian sees HL position with no DB record → closes it. But a concurrent
# signal_compactor cycle has already approved a new signal for the same token and
# decider_run is about to execute it. The marker tells decider_run "this token is being
# closed by guardian — skip execution".
#
# File format: {tokens: {"ZK": {"started": "2026-05-04 21:34:12", "trade_id": 123}}}
_GUARDIAN_CLOSING_FILE = os.path.join(DATA_DIR, 'guardian-closing-markers.json')

def _save_closing_marker(token: str, trade_id=None):
    """Mark a token as being closed by guardian (before market_close is called)."""
    try:
        markers = _load_closing_markers()
        markers[token.upper()] = {
            'started': time.strftime('%Y-%m-%d %H:%M:%S'),
            'trade_id': trade_id,
            'pid': os.getpid()
        }
        with FileLock('guardian_closing'):
            with open(_GUARDIAN_CLOSING_FILE, 'w') as f:
                json.dump({'tokens': markers, 'saved_at': time.strftime('%Y-%m-%d %H:%M:%S')}, f, indent=2)
    except Exception as e:
        log(f'  [_save_closing_marker] FAILED for {token}: {e}', 'WARN')

def _clear_closing_marker(token: str):
    """Clear the closing marker after guardian close completes (success or exhausted)."""
    try:
        markers = _load_closing_markers()
        if token.upper() in markers:
            del markers[token.upper()]
            with FileLock('guardian_closing'):
                with open(_GUARDIAN_CLOSING_FILE, 'w') as f:
                    json.dump({'tokens': markers, 'saved_at': time.strftime('%Y-%m-%d %H:%M:%S')}, f, indent=2)
    except Exception as e:
        log(f'  [_clear_closing_marker] FAILED for {token}: {e}', 'WARN')

def _load_closing_markers() -> dict:
    """Load the current closing markers dict."""
    try:
        with FileLock('guardian_closing'):
            with open(_GUARDIAN_CLOSING_FILE) as f:
                data = json.load(f)
        return data.get('tokens', {})
    except (FileNotFoundError, json.JSONDecodeError):
        return {}

def _is_closing_marker_active(token: str) -> bool:
    """Check if guardian is currently closing this token."""
    return token.upper() in _load_closing_markers()

# ── Pending orphan close retry state ─────────────────────────────────────────
# When market_close fails (rate-limited), we record the token here so the next
# cycle can immediately retry the close without waiting INTERVAL seconds.
_PENDING_RETRY_FILE = os.path.join(DATA_DIR, 'guardian-pending-retry.json')

# ── Missing Tracking (fix for 429 rate-limit false positives) ─────────────────
# When HL returns 429, real positions may be invisible for 1 cycle.
# We track which tokens have been "missing from HL" for consecutive cycles.
# A paper=False trade is only closed as HL_CLOSED after 2+ consecutive missing cycles.
# A single 429-induced invisible cycle will not close the trade.
_MISSING_TRACKING_FILE = os.path.join(DATA_DIR, 'guardian-missing-tracking.json')

def _load_missing_tracking():
    """Load {token: {'cycles': N, 'first_seen': timestamp}} for tokens missing from HL."""
    try:
        with open(_MISSING_TRACKING_FILE) as f:
            return json.load(f)
    except (FileNotFoundError, json.JSONDecodeError):
        return {}

def _save_missing_tracking(state):
    """Persist missing tracking state."""
    try:
        with FileLock('missing_tracking'):
            with open(_MISSING_TRACKING_FILE, 'w') as f:
                json.dump(state, f, indent=2)
    except Exception as e:
        log(f'  Warning: could not save missing tracking: {e}', 'WARN')

def _load_pending_retry_unlocked():
    """Load set of tokens pending orphan close retry (no lock — caller holds it)."""
    try:
        with open(_PENDING_RETRY_FILE) as f:
            data = json.load(f)
        return set(data.get('tokens', []))
    except (FileNotFoundError, json.JSONDecodeError):
        return set()

def _load_pending_retry():
    """Load set of tokens pending orphan close retry (thread-safe)."""
    with FileLock('pending_retry'):
        return _load_pending_retry_unlocked()

def _save_pending_retry(tokens: list):
    """Save tokens that need orphan close retry."""
    with FileLock('pending_retry'):
        with open(_PENDING_RETRY_FILE, 'w') as f:
            json.dump({'tokens': list(tokens), 'saved_at': time.strftime('%Y-%m-%d %H:%M:%S')}, f)

def _clear_pending_retry(tokens: list):
    """Remove tokens from pending retry set after successful close."""
    # FIX: Wrap entire read-modify-write in the lock to prevent lost updates
    # when two processes clear concurrently.
    with FileLock('pending_retry'):
        pending = _load_pending_retry_unlocked()
        for t in tokens:
            pending.discard(t.upper())
        with open(_PENDING_RETRY_FILE, 'w') as f:
            json.dump({'tokens': list(pending), 'saved_at': time.strftime('%Y-%m-%d %H:%M:%S')}, f)

def _retry_phantom_close_fills():
    """
    FIX (2026-04-14): PHANTOM_CLOSE trades have exit_price=0 because HL fills
    hadn't propagated when the guardian first closed them. On each guardian cycle,
    try to find the real HL fill price and backfill the trade record.

    Uses _get_fills_cached which has a 5-min TTL — if HL fills have propagated
    by the next guardian cycle (up to 60s later), they will be in the cache
    and this will update exit_price at zero API cost.

    Only processes up to 5 PHANTOM_CLOSE trades per cycle to avoid slow cycles.
    """
    import psycopg2  # local import like other functions in this file
    from _secrets import BRAIN_DB_DICT
    try:
        conn = psycopg2.connect(**BRAIN_DB_DICT)
        cur = conn.cursor()
        # Find PHANTOM_CLOSE trades with exit_price=0 that haven't been retried
        # recently (don't retry same trade every cycle — wait at least 60s between attempts)
        cur.execute('''
            SELECT id, token, direction, entry_price, pnl_pct,
                   EXTRACT(EPOCH FROM (NOW() - close_time)) as age_seconds
            FROM trades
            WHERE server = %s
              AND status = 'closed'
              AND close_reason = 'PHANTOM_CLOSE'
            ORDER BY close_time ASC
            LIMIT 5
        ''', ('Hermes',))
        phantom_trades = cur.fetchall()
        if not phantom_trades:
            return

        log(f'PHANTOM_CLOSE backfill: found {len(phantom_trades)} trades to retry', 'INFO')
        updated = 0
        for trade_row in phantom_trades:
            trade_id, token, direction, entry_price, pnl_pct, age_seconds = trade_row
            if age_seconds < 60:
                # Already retried recently, skip
                continue

            # Try to get HL fill price
            window_end = int(time.time() * 1000)
            window_start = window_end - 300_000  # 5 min lookback
            fills = _get_fills_cached(token.upper(), window_start, window_end)
            # BUG-FIX (2026-06-10): same root cause as line 2523 fix.
            # side=='B' only matches SHORT closes — misses ALL LONG closes.
            # Fix: filter on dir field containing 'Close'.
            close_fills = [f for f in fills
                         if f['coin'].upper() == token.upper() and 'Close' in str(f.get('dir', ''))]

            if close_fills:
                total_sz = sum(f['sz'] for f in close_fills)
                wavg_exit = sum(f['px'] * f['sz'] for f in close_fills) / total_sz
                # Recalculate pnl_pct from real HL data
                entry_px = float(entry_price)
                # BUG-FIX (2026-06-10): PnL formula must be direction-aware.
                # LONG: profit when exit > entry. SHORT: profit when exit < entry.
                if direction == 'SHORT':
                    pnl_pct = ((entry_px - wavg_exit) / entry_px) * 100
                else:
                    pnl_pct = ((wavg_exit - entry_px) / entry_px) * 100
                # Round to 6 decimal places
                pnl_pct = round(pnl_pct, 6)

                cur.execute('''
                    UPDATE trades
                    SET exit_price = %s,
                        pnl_pct = %s,
                        close_reason = 'phantom_close_filled',
                        close_time = NOW()
                    WHERE id = %s
                ''', (wavg_exit, pnl_pct, trade_id))
                conn.commit()
                updated += 1
                log(f'  {token} PHANTOM_CLOSE backfilled: exit={wavg_exit:.4f} pnl={pnl_pct:.3f}%', 'PASS')
            else:
                log(f'  {token} PHANTOM_CLOSE: no HL fill yet (age={age_seconds:.0f}s) — will retry next cycle', 'WARN')

        log(f'PHANTOM_CLOSE backfill complete: {updated}/{len(phantom_trades)} updated', 'INFO')
    except Exception as e:
        log(f'PHANTOM_CLOSE backfill error: {e}', 'FAIL')
    finally:
        try:
            conn.close()
        except Exception:
            pass


def backfill_pnl_clobber_guard(total_pnl, amount_usdt, hl_raw_move_pct):
    """True when the HL closed_pnl sum is safe to write over the computed row.

    ponytail: one-sided guard for the observed failure only — a dust/race close
    fill sums to ~0 while the price move (same function, wavg_exit vs entry)
    is material. Writing that pair stores pnl_usdt=0.00 against a material
    pnl_pct, which every WR/kill screen then counts as a non-win.
    Upgrade path: also reject material-total vs ~0-implied if that ever shows.
    """
    try:
        if total_pnl is None or amount_usdt is None or hl_raw_move_pct is None:
            return True
        if abs(float(total_pnl)) >= 0.005:
            return True
        implied = float(amount_usdt) * float(hl_raw_move_pct) / 100.0
        return abs(implied) < 0.011
    except (TypeError, ValueError):
        return True


def _backfill_hl_pnl_recent_closes():
    """
    FIX (2026-08-21): Position_manager closes trades BEFORE guardian runs,
    setting pnl_usdt from computed values (amount_usdt as notional). Guardian
    then can't find the trade (status='closed') to overwrite with HL ground truth.

    This backfill finds trades closed in the last 5 minutes by position_manager
    (is_guardian_close=FALSE), fetches HL fills, and overwrites pnl_usdt/pnl_pct
    with HL realized PnL when available.

    Only processes up to 5 trades per cycle to avoid slow cycles.
    """
    import psycopg2
    from _secrets import BRAIN_DB_DICT
    conn = None
    try:
        conn = psycopg2.connect(**BRAIN_DB_DICT)
        cur = conn.cursor()
        cur.execute('''
            SELECT id, token, direction, entry_price, amount_usdt, leverage,
                   EXTRACT(EPOCH FROM (NOW() - close_time)) as age_seconds
            FROM trades
            WHERE status = 'closed'
              AND server = 'Hermes'
              AND is_guardian_close = FALSE
              AND close_time > NOW() - INTERVAL '5 minutes'
              AND pnl_usdt IS NOT NULL
              AND (signal IS NULL OR signal NOT LIKE '%-hedge')
            ORDER BY close_time DESC
            LIMIT 5
        ''')
        recent = cur.fetchall()
        if not recent:
            return

        log(f'HL PNL backfill: found {len(recent)} recently closed trades to check', 'INFO')
        updated = 0
        for trade_row in recent:
            trade_id, token, direction, entry_price, amount_usdt, leverage, age_seconds = trade_row
            if age_seconds < 30:
                continue  # Too fresh — HL fills may not have propagated

            entry_px = float(entry_price)

            # Fetch HL fills for this token
            window_end = int(time.time() * 1000)
            window_start = window_end - 300_000
            fills = _get_fills_cached(token.upper(), window_start, window_end)
            close_fills = [f for f in fills
                          if f['coin'].upper() == token.upper() and 'Close' in str(f.get('dir', ''))]
            if not close_fills:
                continue

            # Compute HL ground truth PnL
            total_pnl = sum(f.get('closed_pnl', 0) or 0 for f in close_fills)
            if total_pnl == 0:
                continue

            # Compute HL-based pnl_pct from actual fill prices (leveraged)
            total_sz = sum(f['sz'] for f in close_fills)
            if total_sz == 0:
                continue
            wavg_exit = sum(f['px'] * f['sz'] for f in close_fills) / total_sz
            if direction == 'SHORT':
                hl_raw_move = ((entry_px - wavg_exit) / entry_px) * 100
            else:
                hl_raw_move = ((wavg_exit - entry_px) / entry_px) * 100
            lev = float(leverage) if leverage else 10
            hl_pnl_pct = round(hl_raw_move * lev, 4)

            # Audit #433: dust/race close fills sum to ~0 closed_pnl while the
            # price move above is material — writing both halves stores
            # pnl_usdt=0.00 against a material pnl_pct (STX#17579 12-25:
            # closed_pnl +0.0006 vs price-implied +0.0914), which flips the
            # bb-squeeze+ kill screen WR 52.4% -> 47.6%. Keep the computed row.
            if not backfill_pnl_clobber_guard(total_pnl, amount_usdt, hl_raw_move):
                log(f'  {token}#{trade_id} HL PNL backfill SKIPPED: closed_pnl '
                    f'{total_pnl:+.4f} vs price-implied '
                    f'{float(amount_usdt) * hl_raw_move / 100.0:+.4f} — keeping computed', 'WARN')
                continue

            # PG-NETTED sibling rule (bug_hunter #391 finding 2): netted-group
            # rows all map to ONE HL close — only the group leader (lower id)
            # books pnl_usdt; the sibling stamps hype/exit (ground truth) but
            # books 0. Without this the backfill re-writes full truth onto
            # EVERY sibling row ~60s after close-path reconcile and re-doubles
            # the group (log-proven 2026-12-15: #17426/#17428 rewritten at
            # 09:34/09:35/09:36/09:37). Overlap guard = same netted signature
            # as position_manager (sequential re-entries are NOT siblings).
            _pg_zero_pnl = False
            try:
                cur.execute('''
                    SELECT s.id
                    FROM trades t
                    JOIN trades s ON s.token = t.token AND s.direction = t.direction
                                 AND s.id <> t.id AND s.status = 'closed'
                                 AND s.open_time < t.close_time
                                 AND t.open_time < s.close_time
                    WHERE t.id = %s
                      AND ABS(EXTRACT(EPOCH FROM (s.close_time - t.close_time))) < 15
                    ORDER BY s.id
                    LIMIT 1
                ''', (trade_id,))
                _pg_sib_row = cur.fetchone()
                if _pg_sib_row and trade_id > _pg_sib_row[0]:
                    _pg_zero_pnl = True
            except Exception:
                _pg_zero_pnl = False

            # Update trade with HL ground truth
            if _pg_zero_pnl:
                cur.execute('''
                    UPDATE trades
                    SET pnl_usdt = 0, pnl_pct = 0,
                        hype_realized_pnl_usdt = %s, hype_realized_pnl_pct = %s,
                        exit_price = %s
                    WHERE id = %s AND is_guardian_close = FALSE
                ''', (round(total_pnl, 6), hl_pnl_pct,
                      wavg_exit, trade_id))
            else:
                cur.execute('''
                    UPDATE trades
                    SET pnl_usdt = %s, pnl_pct = %s,
                        hype_realized_pnl_usdt = %s, hype_realized_pnl_pct = %s,
                        exit_price = %s
                    WHERE id = %s AND is_guardian_close = FALSE
                ''', (round(total_pnl, 4), hl_pnl_pct,
                      round(total_pnl, 6), hl_pnl_pct,
                      wavg_exit, trade_id))
            conn.commit()
            updated += 1
            if _pg_zero_pnl:
                log(f'  {token}#{trade_id} HL PNL backfill: PG-NETTED sibling -> pnl_usdt 0 '
                    f'(leader books truth), hype={total_pnl:+.4f} exit={wavg_exit:.4f}', 'PASS')
            else:
                log(f'  {token}#{trade_id} HL PNL backfill: pnl_usdt {total_pnl:+.4f} (was computed) '
                    f'exit={wavg_exit:.4f}', 'PASS')

        if updated:
            log(f'HL PNL backfill complete: {updated}/{len(recent)} updated', 'INFO')
    except Exception as e:
        log(f'HL PNL backfill error: {e}', 'FAIL')
    finally:
        if conn:
            try:
                conn.close()
            except Exception:
                pass


# ── BUG-4/15: Persistent closed-trade dedup set ─────────────────────────────────
_CLOSED_SET_FILE = os.path.join(DATA_DIR, 'guardian-closed-set.json')
_KILL_SWITCH_FILE = os.path.join(DATA_DIR, 'guardian_kill_switch.json')

# ── BUG-FIX B7: Manual close kill switch ─────────────────────────────────────
# T can tell guardian "I manually closed this token" by adding it to this file.
# Guardian will NOT close that token — it will treat it as an orphan HL close.
def _load_kill_switch() -> set:
    """Load set of tokens T has manually closed (guardian will skip these)."""
    try:
        with open(_KILL_SWITCH_FILE) as f:
            data = json.load(f)
            return set(data.get('closed', []))
    except (FileNotFoundError, json.JSONDecodeError):
        return set()

def _is_token_killed(token: str) -> bool:
    """Check if token is in the manual kill switch (T closed it manually)."""
    return token.upper() in _load_kill_switch()

def _add_to_kill_switch(token: str):
    """Add a token to the kill switch. Call this when T manually closes a token."""
    try:
        with FileLock('kill_switch'):
            ks = _load_kill_switch()
            ks.add(token.upper())
            with open(_KILL_SWITCH_FILE, 'w') as f:
                json.dump({'description': 'Guardian kill switch — tokens in closed list will NOT be closed by guardian', 'closed': sorted(ks)}, f, indent=2)
        log(f'Kill switch: added {token.upper()}', 'INFO')
    except Exception as e:
        log(f'Kill switch write error: {e}', 'FAIL')

def _remove_from_kill_switch(token: str):
    """Remove a token from the kill switch (e.g., when re-entering the position)."""
    try:
        ks = _load_kill_switch()
        ks.discard(token.upper())
        with open(_KILL_SWITCH_FILE, 'w') as f:
            json.dump({'description': 'Guardian kill switch', 'closed': sorted(ks)}, f, indent=2)
    except Exception:
        pass


def _load_closed_set() -> set:
    """Load persisted closed-trade IDs from disk."""
    try:
        with open(_CLOSED_SET_FILE) as f:
            data = json.load(f)
        return set(int(x) for x in data)  # BUG-6 fix: return integers to match _close_paper_trade_db trade_id type
    except:
        return set()


def _save_closed_set():
    """Persist closed-trade IDs to disk for crash-restart dedup."""
    try:
        with FileLock('closed_trade_ids'):
            with open(_CLOSED_SET_FILE, 'w') as f:
                json.dump(list(_CLOSED_THIS_CYCLE), f)
    except Exception as e:
        log(f'  Warning: could not save closed set: {e}', 'WARN')

# Deduplication: track trade IDs closed this cycle to prevent duplicate closes.
# Both record_closed_trade() (Step 6) and _close_paper_trade_db() (Steps 7-8)
# may fire for the same trade. Once a trade_id is closed this cycle, skip re-closes.
_CLOSED_THIS_CYCLE=_load_closed_set()  # loaded from disk for crash-restart dedup
_CLOSED_HL_COINS=set()  # tokens where HL position was closed this cycle
# Module-level so the except handler's `_failure_count += 1` can't NameError on the
# first sync() failure (BUG-035: crashed main() → systemd Restart=always burned the cycle).
_failure_count = 0

# Ensure data dir exists
os.makedirs(DATA_DIR, exist_ok=True)


def get_copied_trades():
    """
    Returns dict with 'copied' and 'closed' lists.
    Handles corrupt/bad-state files (was crashing with [] instead of dict).
    State file: /root/.hermes/data/copied-trades-state.json
    """
    try:
        with open(COPIED_TRADES_FILE) as f:
            data = json.load(f)
        if not isinstance(data, dict):
            data = {"copied": [], "closed": []}
            save_copied_trades(data)
        return data
    except (FileNotFoundError, json.JSONDecodeError):
        return {"copied": [], "closed": []}


def save_copied_trades(state):
    """Save copied trades state to JSON file."""
    with FileLock('copied_trades'):
        with open(COPIED_TRADES_FILE, 'w') as f:
            json.dump(state, f)


# ─── DB Helpers ────────────────────────────────────────────────────────────────

def get_db_connection():
    """Get a psycopg2 connection to the brain DB."""
    import psycopg2
    try:
        return psycopg2.connect(**BRAIN_DB_DICT)
    except Exception as e:
        log(f'DB connection error: {e}', 'FAIL')
        return None


def get_db_open_trades():
    """Get open trades from paper DB where exchange = Hyperliquid. Includes 'id' for Step 8."""
    r = subprocess.run([
        'psql', '-U', 'postgres', '-d', 'brain', '-t', '-c',
        "SELECT id, token, direction, entry_price, leverage, amount_usdt, paper FROM trades WHERE status = 'open' AND exchange = 'Hyperliquid' AND (signal IS NULL OR signal NOT IN ('pump_hunter')) AND (signal IS NULL OR signal NOT LIKE '%-hedge')"
    ], capture_output=True, text=True, timeout=10)
    if r.returncode != 0:
        log(f'get_db_open_trades FAILED: {r.stderr}', 'FAIL')
        return []
    trades = []
    for line in r.stdout.strip().splitlines():
        if '|' in line:
            parts = [p.strip() for p in line.split('|')]
            if len(parts) >= 5:
                trades.append({
                    'id': int(parts[0]) if parts[0] else None,
                    'token': parts[1],
                    'direction': parts[2],
                    'entry_price': float(parts[3]) if parts[3] else 0,
                    'leverage': float(parts[4]) if parts[4] else 1,
                    'amount_usdt': float(parts[5]) if parts[5] else 50,
                    'paper': parts[6].lower() == 't' if len(parts) > 6 else True,
                    'status': 'open',   # SQL already filters status='open'; added for reconcile_tp_sl filter
                })
    return trades


def get_all_open_trades():
    """Get ALL open trades (paper and real) from DB."""
    r = subprocess.run([
        'psql', '-U', 'postgres', '-d', 'brain', '-t', '-c',
        "SELECT token, direction, entry_price, leverage, amount_usdt, paper FROM trades WHERE status = 'open' AND (signal IS NULL OR signal NOT IN ('pump_hunter')) AND (signal IS NULL OR signal NOT LIKE '%-hedge')"
    ], capture_output=True, text=True, timeout=10)
    if r.returncode != 0:
        log(f'get_all_open_trades FAILED: {r.stderr}', 'FAIL')
        return []
    trades = []
    for line in r.stdout.strip().splitlines():
        if '|' in line:
            parts = [p.strip() for p in line.split('|')]
            if len(parts) >= 4:
                trades.append({
                    'token': parts[0],
                    'direction': parts[1],
                    'entry_price': float(parts[2]) if parts[2] else 0,
                    'leverage': float(parts[3]) if parts[3] else 1,
                    'amount_usdt': float(parts[4]) if len(parts) > 4 and parts[4] else 50,
                    'paper': parts[5].lower() == 't' if len(parts) > 5 else True,
                })
    return trades


# ─── Brain.py Integration (add_trade equivalent) ───────────────────────────────

def add_orphan_trade(token: str, direction: str, entry_price: float,
                      amount_usdt: float, leverage: int,
                      stop_loss: float = None, target: float = None,
                      signal_z_score: float = None) -> int:
    """
    Create a paper trade in the brain DB (equivalent to brain.py add_trade).
    Returns the new trade_id, or None if creation failed.
    This is used for orphan recovery: create the paper trade first, then close it.

    FIX: Uses atomic INSERT with NOT EXISTS to prevent race-condition duplicates
    when guardian and pipeline run simultaneously.
    """
    if DRY:
        log(f'  [DRY] Would add_orphan_trade: {token} {direction} @ {entry_price} x{leverage}', 'WARN')
        return None

    conn = get_db_connection()
    if conn is None:
        return None
    try:
        cur = conn.cursor()
        # Atomic: INSERT only if no open trade exists for this token.
        # Eliminates race condition between SELECT-then-INSERT.
        # Auto-compute volatility_regime from candles_1h ATR.
        try:
            from signal_schema import _get_volatility_regime
            vol_regime = _get_volatility_regime(token)
        except Exception:
            vol_regime = 'UNKNOWN'

        # DRIFT-E FIX 2026-10-10: write minimal _signal_metadata so record_entry_features
        # can find it. Orphan trades have no signal-time RSI (signal data is gone),
        # so rsi_14 is intentionally absent — record_entry_features will correctly
        # fall back to the price_history computation for these.
        import json as _json
        _orphan_meta = _json.dumps({
            'source': 'orphan_recovery',
            'z_score': float(signal_z_score) if signal_z_score is not None else None,
            'vol_regime': vol_regime,
        })

        cur.execute("""
            INSERT INTO trades (token, direction, amount_usdt, entry_price, hl_entry_price,
                exchange, paper, stop_loss, target, server, signal, status, open_time,
                pnl_usdt, pnl_pct, leverage, sl_distance, trailing_activation, trailing_distance,
                guardian_closed, is_guardian_close,
                signal_z_score, volatility_regime, _signal_metadata)
            SELECT %s, %s, %s, %s, %s, 'Hyperliquid', true, %s, %s, 'Hermes', 'guardian_orphan', 'open', NOW(),
                   0, 0, %s, 0.03, 0.01, 0.01, TRUE, TRUE,
                   %s, %s, %s::jsonb
            WHERE NOT EXISTS (
                SELECT 1 FROM trades WHERE token=%s AND server='Hermes' AND status='open'
                AND (signal IS NULL OR signal NOT LIKE '%%-hedge')
            )
            RETURNING id
        """, (token, direction, amount_usdt, entry_price, entry_price,
              stop_loss, target, leverage, signal_z_score, vol_regime, _orphan_meta, token))
        row = cur.fetchone()
        if row is None:
            # No row returned = INSERT was skipped (open trade already exists)
            cur.close()
            conn.close()
            log(f'  {token} already has an open trade in DB — skipping add', 'WARN')
            return None

        trade_id = row[0]
        conn.commit()
        cur.close()
        conn.close()
        log(f'  Created orphan recovery trade #{trade_id}: {token} {direction} @ {entry_price} x{leverage}', 'PASS')
        # Record entry features (RSI, MACD, etc.)
        try:
            record_entry_features(int(trade_id), token.upper())
        except Exception as _feat_err:
            log(f'  Feature record failed for {token}: {_feat_err}', 'WARN')
        return trade_id
    except Exception as e:
        try:
            conn.rollback()
            conn.close()
        except:
            pass
        log(f'  add_orphan_trade FAILED for {token}: {e}', 'FAIL')
        return None


# ─── HL Closing ────────────────────────────────────────────────────────────────

def _hl_has_position(coin: str) -> bool:
    """True if coin still has an open HL position (fresh user_state)."""
    try:
        from hyperliquid_exchange import get_exchange, MAIN_ACCOUNT_ADDRESS
        ex = get_exchange()
        addr = getattr(ex, 'account_address', None) or MAIN_ACCOUNT_ADDRESS
        state = ex.info.user_state(addr)
        for p in state.get('assetPositions', []) or []:
            item = p.get('position') or {}
            if item.get('coin') == coin and abs(float(item.get('szi') or 0)) > 0:
                return True
        return False
    except Exception as e:
        log(f'  ⚠️ {coin}: position check failed: {e}', 'WARN')
        return True  # fail-closed: assume still open so we retry


def _btc_continuum_exempt(token: str, reason: str) -> bool:
    """True = this BTC close must NOT happen (continuum manages BTC).

    Orphan carve-out (brain_auditor #425): reason 'guardian_orphan' means an HL
    position with NO open DB row — by definition not continuum-managed, because
    continuum records its own BTC trades in `trades` (strategy='continuum').
    Without the carve-out a BTC residue can never be cleaned: guardian retries
    forever and the closing marker blocks every new BTC entry. Live case
    2026-12-23 20:49Z: trade #17547 trail-exit deferred the HL close (missing
    exclude_trade_id — see profit_monster fix), leaving BTC LONG 0.00024 @47134
    unmanaged; guardian then looped 458x and signal_compactor blocked 1,296 BTC
    compactions over 8h. Mirrors the reason carve-out on the paper-close path
    (reason not in ('HL_CLOSED', 'guardian_missing')).
    """
    return token.upper() == 'BTC' and reason != 'guardian_orphan'


def close_position_hl(coin: str, reason: str) -> bool:
    """Close a position on HL. Returns True on success.
    SDK market_close returns None when coin not in positions (already flat) —
    that is SUCCESS, not rate-limit. Retry once on real failures."""
    # CONTINUUM EXEMPTION: Never close BTC positions managed by the continuum engine
    # (orphan closes carved out — see _btc_continuum_exempt)
    if _btc_continuum_exempt(coin, reason):
        log(f'  ⛔ CONTINUUM: skipping HL close for {coin} ({reason}) — continuum manages BTC', 'WARN')
        return False
    log(f'  → close_position_hl({coin}, reason={reason}) — initiating HL market close')
    if DRY:
        log(f'  [DRY] Would close {coin} ({reason})')
        return True

    def _parse_result(result) -> str:
        """Return 'ok' | 'gone' | 'fail'."""
        if result is None:
            # SDK returns None when no matching open position — already closed
            return 'gone' if not _hl_has_position(coin) else 'fail'
        if not isinstance(result, dict):
            return 'fail'
        response_data = result.get('response')
        if isinstance(response_data, dict):
            if 'error' in response_data or response_data.get('status') == 'err':
                return 'fail'
            statuses = response_data.get('data', {}).get('statuses', [])
            if not statuses:
                return 'gone' if not _hl_has_position(coin) else 'fail'
            for s in statuses:
                if isinstance(s, dict) and 'error' in s:
                    return 'fail'
            return 'ok'
        # Unexpected structure — check if flat
        return 'ok' if not _hl_has_position(coin) else 'ok'

    try:
        exchange = get_exchange()
        for attempt in range(2):
            if attempt:
                time.sleep(5 + attempt * 5)
                log(f'  → retry market_close {coin} attempt={attempt+1}', 'WARN')
            log(f'  → exchange.market_close(coin={coin}, slippage={CLOSE_SLIPPAGE})')
            result = exchange.market_close(coin=coin, slippage=CLOSE_SLIPPAGE)
            log(f'  ← market_close returned: {type(result).__name__} = {str(result)[:300]}')
            status = _parse_result(result)
            if status in ('ok', 'gone'):
                log(f'  ✅ {coin} closed ({reason}) [{status}]', 'PASS')
                return True
            log(f'  ❌ {coin}: market_close not confirmed (attempt {attempt+1})', 'FAIL')
        # Final: if already flat, treat as success so markers clear
        if not _hl_has_position(coin):
            log(f'  ✅ {coin} already flat on HL after failed close — treating success', 'PASS')
            return True
        return False
    except Exception as e:
        log(f'  ❌ {coin}: EXCEPTION {e}', 'FAIL')
        if not _hl_has_position(coin):
            log(f'  ✅ {coin} already flat after exception — treating success', 'PASS')
            return True
        return False


# ── In-memory fill cache — prevents duplicate get_trade_history calls ───────────
# Key: (token, window_start_ms, window_end_ms) → list of fills
# Keeps fills for 5 minutes to avoid re-fetching same window
_FILL_CACHE = {}          # {(tok, w_start, w_end): {'fills': [...], 'fetched_at': timestamp}}
_FILL_CACHE_TTL = 300      # Keep cached fills for 5 minutes
_MAX_API_CALLS_PER_CYCLE = 3  # Conservative rate-limit guard

def _get_fills_cached(token: str, window_start_ms: int, window_end_ms: int):
    """
    Fetch HL fills with in-memory caching and rate-limit protection.
    Returns list of fill dicts (same as get_trade_history).
    Uses cached fills if already fetched within last 5 min.
    Limits to _MAX_API_CALLS_PER_CYCLE actual API calls per guardian cycle.
    """
    cache_key = (token.upper(), window_start_ms, window_end_ms)
    now = time.time()

    # Check cache first
    if cache_key in _FILL_CACHE:
        cached = _FILL_CACHE[cache_key]
        if now - cached['fetched_at'] < _FILL_CACHE_TTL:
            return cached['fills']  # Cache hit

    # Check rate limit guard
    cycle_key = f"_cycle_{int(now // 60)}"  # New cycle every 60s
    if not hasattr(_get_fills_cached, '_call_count'):
        _get_fills_cached._call_count = {}
    count = _get_fills_cached._call_count.get(cycle_key, 0)

    if count >= _MAX_API_CALLS_PER_CYCLE:
        log(f'  [RATE-LIMIT] get_trade_history called {count}x this cycle — using fallback', 'WARN')
        # BUG-FIX: If rate-limited, return stale cache if available instead of []
        if cache_key in _FILL_CACHE:
            cached = _FILL_CACHE[cache_key]
            return cached['fills']
        return []

    # Fetch from HL
    _get_fills_cached._call_count[cycle_key] = count + 1
    try:
        fills = get_trade_history(window_start_ms, window_end_ms)
        _FILL_CACHE[cache_key] = {'fills': fills, 'fetched_at': now}
        return fills
    except Exception as e:
        log(f'  [RATE-LIMIT] get_trade_history failed: {e}', 'WARN')
        return []


def _poll_open_fill_once(token: str):
    """
    Fetch the most recent HL open fill for a token.
    Returns (wavg_open, total_sz) or (None, None) if no open fills found.
    Used to get the actual HL fill price when creating or correcting orphan records.
    """
    window_end = int(time.time() * 1000)
    window_start = window_end - 300_000  # 5 min lookback
    fills = _get_fills_cached(token, window_start, window_end)
    token_opens = [f for f in fills
                   if f['coin'].upper() == token.upper() and 'Open' in str(f.get('dir', ''))]
    if token_opens:
        total_sz = sum(float(f['sz']) for f in token_opens)
        wavg_open = sum(float(f['px']) * float(f['sz']) for f in token_opens) / total_sz
        return wavg_open, total_sz
    return None, None


def _poll_close_fills_once(token: str):
    """
    Shared inner loop for polling HL close fills once (no sleep).
    Returns (wavg_exit, realized_pnl) or (None, None) if no fills.
    """
    window_end = int(time.time() * 1000)
    window_start = window_end - 300_000  # 5 min lookback
    fills = _get_fills_cached(token, window_start, window_end)
    # BUG-FIX (2026-06-10): side=='B' only matches SHORT closes (dir="Close Short").
    # It MISSES all LONG closes (dir="Close Long" has side='A').
    # Same root cause as the 2026-04-19 fix in _close_paper_trade_db (line 2523).
    # Fix: filter on dir field containing 'Close' to catch both LONG and SHORT closes.
    token_closes = [f for f in fills
                    if f['coin'].upper() == token.upper() and 'Close' in str(f.get('dir', ''))]
    if token_closes:
        total_sz = sum(float(f['sz']) for f in token_closes)
        wavg_exit = sum(float(f['px']) * float(f['sz']) for f in token_closes) / total_sz
        realized_pnl = sum(float(f.get('closed_pnl', 0) or 0) for f in token_closes)
        return wavg_exit, realized_pnl
    return None, None


def _poll_hl_fills_for_close(token: str, close_start_ms: int):
    """
    Poll get_trade_history() up to 3 times with 5s delay to get actual HL fill data
    for a recently-closed position.
    Returns (hl_exit_price, realized_pnl) or (0.0, None) if no fills found.

    FIX (2026-04-14): Now uses _get_fills_cached to consolidate API calls.
    FIX (2026-04-17): Delegated to shared _poll_close_fills_once helper.
    """
    # FIX (2026-06-12): Extended from 3×5s=15s to 6×5s=30s to handle HL API
    # latency spikes during high-load periods. 15s was causing premature
    # "no fills found" returns and orphan trades being created for positions
    # that were actually closing successfully.
    for attempt in range(6):
        time.sleep(5)
        wavg, pnl = _poll_close_fills_once(token)
        if wavg is not None:
            return wavg, pnl
        log(f'  Fill poll attempt {attempt+1}/6 — no close fills yet for {token}', 'WARN')
    log(f'  No HL close fills found for {token} after 6 polls (30s)', 'FAIL')
    return 0.0, None  # None = no data found, distinguish from breakeven (0.0)


def _wait_for_position_closed(token: str, timeout: int = 15) -> bool:
    """
    Wait for a position to actually disappear from HL.
    Returns True if position is gone (closed/filled), False if still open.
    Polls every 2s for up to 'timeout' seconds.
    Force-fetches from HL each iteration (bypasses cache) — cached data
    is stale right after a close (HL API takes 1-5s to reflect fills).
    """
    deadline = time.time() + timeout
    while time.time() < deadline:
        time.sleep(2)
        try:
            # Force fresh fetch — bypass the 30s cache
            positions = get_open_hype_positions_curl()
            if token not in positions or float(positions.get(token, {}).get('size', 0)) == 0:
                log(f'  [FILL CONFIRMED] {token} position closed on HL')
                return True
            log(f'  [FILL WAIT] {token} still on HL, retrying...', 'WARN')
        except Exception as e:
            log(f'  [FILL WAIT] Error checking HL positions: {e}', 'WARN')
    log(f'  [FILL TIMEOUT] {token} still on HL after {timeout}s — proceeding anyway', 'FAIL')
    return False


def _get_hl_exit_price(token: str, fallback: float = 0.0) -> float:
    """
    Attempt to get the actual HL fill price for a recently-closed position.
    Polls trade history up to 3 times with 5s delay using _get_fills_cached.
    Returns the weighted-average close-fill price, or fallback if no fills found.

    FIX (2026-04-14): Uses _get_fills_cached to avoid duplicate API calls.
    FIX (2026-04-17): Uses shared _poll_close_fills_once helper.
    If no fills found after 3 attempts (15s), falls back to provided fallback.

    FIX (2026-04-16): When no fills are found AND fallback is 0.0, return the
    current market price from the price cache. This prevents guardian from
    closing trades with exit_price=0 (which corrupts PnL calculations) when
    HL fills are unavailable due to rate-limits or the fallback entry price
    was never recorded in the paper trade.
    """
    # FIX (2026-06-12): Extended from 3×5s=15s to 6×5s=30s.
    for attempt in range(6):
        time.sleep(5)
        wavg, _ = _poll_close_fills_once(token)
        if wavg is not None:
            log(f'  HL exit price for {token}: {wavg:.4f}')
            return wavg
    log(f'  ⚠️ guardian_missing {token}: no HL close fills found after 6 polls (30s) — using fallback', 'WARN')
    # FIX (2026-04-16): If fallback is 0.0 or None, try to get current market price
    if not fallback or fallback <= 0:
        try:
            import hype_cache as hc
            mids = hc.get_allMids()
            if token.upper() in mids:
                curr = float(mids[token.upper()])
                if curr > 0:
                    log(f'  ⚠️ {token} using current market price {curr} as exit (fallback was 0.0)')
                    return curr
        except Exception:
            pass
        log(f'  ⚠️ {token} exit price unavailable: fallback={fallback}, HL fills not found, no market price — treating as 0', 'WARN')
        return 0.0  # Last resort — guardian will handle 0.0 in caller
    return fallback


def record_closed_trade(token: str, direction: str, entry_px: float, exit_px: float,
                        pnl_pct: float, lev: float, amount: float, reason: str,
                        use_hl_fills: bool = True):
    """
    DEPRECATED — Orphan HL positions are now handled by _close_orphan_paper_trade_by_id
    which does an UPDATE (not INSERT) to avoid duplicate trade records.
    This function is kept for backward compatibility but does nothing.
    """
    log(f'  record_closed_trade() is deprecated — orphan closes now use '
        f'_close_orphan_paper_trade_by_id (UPDATE not INSERT)', 'WARN')


# ─── Reconcile HL→Paper (migrated from combined-trading.py) ───────────────────

def reconcile_hype_to_paper(hl_pos, prices):
    """
    Two-way reconciliation: Update paper trades with real HL entry prices.
    
    RULE 3 (from combined-trading.py): When position exists in BOTH (HL + Paper):
    - HL data is sole source of truth
    - Update DB: entry_price, stop_loss, target, leverage, amount, side
    - Overwrite any mismatched paper data

    Also handles the key orphan fix: if HL position exists but no paper trade,
    create the paper trade FIRST using HL entry data, then close it.
    This prevents the KAITO/WLFI/FARTCOIN orphan problem where trades were
    closed on HL without being recorded in the paper DB.
    """
    conn = get_db_connection()
    if conn is None:
        return 0
    updated = 0
    updated_tokens = []

    try:
        cur = conn.cursor()

        for coin, pos_data in hl_pos.items():
            entry_px = float(pos_data.get('entry_px', 0))
            sz = float(pos_data.get('size', 0))
            if entry_px == 0 or sz == 0:
                continue

            direction = pos_data.get('direction', 'LONG')
            lev = float(pos_data.get('leverage', 1)) or 1

            # Calculate SL/TP defaults — use acceleration-phase floors for tight stops
            sl_pct = ATR_SL_MIN_ACCEL   # 0.50% floor
            tp_pct = ATR_TP_MIN_ACCEL   # 0.50% floor
            if direction == 'SHORT':
                # SHORT: SL above entry (price rises = bad), TP below entry (price falls = good)
                sl_price = round(entry_px * (1 + sl_pct), 8)
                tp_price = round(entry_px * (1 - tp_pct), 8)
            else:
                # LONG: SL below entry (price drops = bad), TP above entry (price rises = good)
                sl_price = round(entry_px * (1 - sl_pct), 8)
                tp_price = round(entry_px * (1 + tp_pct), 8)

            # Find paper trade for this token (peaks folded in: no second round-trip,
            # which would also abort this transaction on a blip)
            cur.execute("""
                SELECT id, entry_price, direction, stop_loss, target, leverage, amount_usdt,
                       highest_price, lowest_price
                FROM trades
                WHERE token=%s AND status = 'open' AND exchange = 'Hyperliquid'
                AND (signal IS NULL OR signal NOT LIKE '%%-hedge')
                LIMIT 1
            """, (coin,))
            row = cur.fetchone()

            if row:
                # RULE 3: HL is truth — update paper trade with HL data
                trade_id, paper_entry, paper_direction, paper_sl, paper_tp, paper_lev, paper_amt, paper_high, paper_low = row
                needs_update = False
                update_fields = []
                update_values = []

                # Entry price — always update BOTH entry_price and hl_entry_price
                # together (entry-hl invariant, audit #297): the old 0.1% gate left
                # entry_price stale while hl_entry_price moved, so the columns
                # diverged (5/647 30d, up to 1.01%). Peak re-anchor still runs
                # only when the value actually changes.
                entry_delta = 0.0
                if paper_entry is not None and paper_entry > 0:
                    entry_delta = abs(float(entry_px) - float(paper_entry)) / float(paper_entry)
                if entry_delta > 0.001:
                    log(f'  🔄 {coin} entry: ${paper_entry:.4f} → ${entry_px:.4f}')
                    # Peak re-anchor (same root cause as position_manager._reanchor_seed_peak):
                    # highest/lowest were seeded from creation-time entry_price, so rewriting
                    # entry alone leaves the delta as a phantom favorable peak (entry correction
                    # read as MFE) and peak-based exits can fire on entry disagreement alone.
                    # Only moves a peak that is still the untouched creation seed.
                    # Both columns checked (not direction-picked): a side correction in the
                    # same UPDATE would make the old direction's column the wrong pick, and
                    # both columns are seeded from the same creation entry.
                    try:
                        from position_manager import _reanchor_seed_peak
                        for _pk, _raw in (('highest_price', paper_high), ('lowest_price', paper_low)):
                            _seed = float(_raw or 0)
                            _new = _reanchor_seed_peak(paper_entry, entry_px, _seed)
                            if _new:
                                update_fields.append(f"{_pk} = %s")
                                update_values.append(_new)
                                log(f'  🔁 {coin} peak re-anchor: {_pk} {_seed} → {_new} (moves with entry)')
                    except Exception as _pk_err:
                        log(f'  ⚠️ {coin} peak re-anchor skipped: {_pk_err}', 'WARN')
                # Always sync both columns from HL — authoritative fill price.
                update_fields.append("entry_price = %s")
                update_values.append(entry_px)
                update_fields.append("hl_entry_price = %s")
                update_values.append(entry_px)

                # Side
                if paper_direction != direction:
                    needs_update = True
                    update_fields.append("direction = %s")
                    update_values.append(direction)
                    log(f'  🔄 {coin} side: {paper_direction} → {direction}')

                # Leverage
                if paper_lev and int(paper_lev) != int(lev):
                    needs_update = True
                    update_fields.append("leverage = %s")
                    update_values.append(int(lev))
                    log(f'  🔄 {coin} leverage: {paper_lev}x → {lev}x')

                # Stop loss — ATR SL is owned by position_manager. Never overwrite it here.
                # Target — ATR TP is owned by position_manager. Never overwrite it here.

                if needs_update or "hl_entry_price = %s" in update_fields:
                    update_values.append(trade_id)
                    cur.execute(
                        f"UPDATE trades SET {', '.join(update_fields)} WHERE id = %s",
                        update_values
                    )
                    updated += 1
                    updated_tokens.append(coin)
            else:
                # GUARDIAN CLOSING GUARD: if a closing marker exists for this token,
                # the guardian is mid-close or just confirmed a close. Do NOT create
                # a new orphan paper trade — it would be a duplicate of the closing one.
                if _is_closing_marker_active(coin):
                    log(f'  Skipping orphan-create for {coin}: guardian closing marker active (incoming close in progress)', 'INFO')
                    continue

                # KEY FIX: Orphan HL position — check if already reconciled first.
                # FIX (2026-04-01): Previously guardian would create a new record each cycle
                # because _CLOSED_THIS_CYCLE cleared between cycles while copied_state persisted.
                # Solution: use persistent _reconciled_state to track token→trade_id mapping.
                reconciled_id = _get_reconciled_trade_id(coin)
                if reconciled_id:
                    # Already reconciled this HL position to a specific trade_id.
                    # HL is source of truth — update that existing record instead of creating new.
                    # Use actual HL open fill price for entry (not stale hype_cache estimate).
                    hl_open_fill, fill_sz = _poll_open_fill_once(coin)
                    if hl_open_fill and hl_open_fill > 0:
                        log(f'  HL open fill for {coin}: ${hl_open_fill:.6f} (sz={fill_sz})', 'INFO')
                        reconciled_entry = hl_open_fill
                    else:
                        reconciled_entry = entry_px
                        log(f'  ⚠️ {coin} no HL open fill — using entry_px ${entry_px:.6f}', 'WARN')
                    log(f'  ✅ {coin} already reconciled to trade #{reconciled_id} — updating', 'PASS')
                    # Update entry price / direction / leverage from HL
                    try:
                        conn_upd = get_db_connection()
                        try:
                            cur_upd = conn_upd.cursor()
                            # NOTE: stop_loss and target are NOT updated here.
                            # SL/TP is owned by position_manager's ATR trailing engine.
                            # Writing fixed-% SL/TP here would overwrite the ATR-computed values.
                            cur_upd.execute("""
                                UPDATE trades SET entry_price=%s, hl_entry_price=%s, direction=%s, leverage=%s,
                                    highest_price=%s, lowest_price=%s
                                WHERE id=%s AND status='open'
                            """, (reconciled_entry, reconciled_entry, direction, int(lev),
                                  reconciled_entry if direction == 'LONG' else 0,   # highest_price: LONG starts at entry
                                  reconciled_entry if direction == 'SHORT' else 0,  # lowest_price: SHORT starts at entry
                                  reconciled_id))
                            conn_upd.commit()
                        finally:
                            cur_upd.close()
                            conn_upd.close()
                    except Exception as upd_err:
                        log(f'  Update reconciled trade failed: {upd_err}', 'WARN')
                    continue  # Don't create new record, don't add to updated_tokens

                # DUPLICATE GUARD: Also check PostgreSQL trades DB directly.
                # signal_gen may have opened a paper trade within the same minute as this
                # guardian cycle. reconciled_state only tracks guardian-opened trades.
                # If a paper trade already exists for this coin, don't create a duplicate orphan.
                # Skip pump_hunter records — they manage their own lifecycle.
                try:
                    conn_dup = get_db_connection()
                    try:
                        cur_dup = conn_dup.cursor()
                        cur_dup.execute(
                            "SELECT id, signal, direction FROM trades WHERE token=%s AND status='open' AND signal NOT IN ('pump_hunter') "
                            "AND (signal IS NULL OR signal NOT LIKE '%%-hedge') LIMIT 1",
                            (coin.upper(),))
                        dup_row = cur_dup.fetchone()
                    finally:
                        cur_dup.close()
                        conn_dup.close()
                    if dup_row:
                        existing_id = dup_row[0]
                        existing_direction = dup_row[2]  # matched trade's direction, not HL coin's direction
                        # Fetch actual HL open fill price for accurate entry update
                        hl_open_fill, fill_sz = _poll_open_fill_once(coin)
                        if hl_open_fill and hl_open_fill > 0:
                            dup_entry = hl_open_fill
                            log(f'  HL open fill for {coin}: ${hl_open_fill:.6f} (sz={fill_sz})', 'INFO')
                        else:
                            dup_entry = entry_px
                            log(f'  ⚠️ {coin} no HL open fill — using entry_px ${entry_px:.6f}', 'WARN')
                        log(f'  ⚠️ {coin} orphan HL position but paper trade #{existing_id} already exists — closing both with existing ID', 'WARN')
                        try:
                            conn_upd2 = get_db_connection()
                            try:
                                cur_upd2 = conn_upd2.cursor()
                                cur_upd2.execute("""
                                    UPDATE trades SET entry_price=%s, hl_entry_price=%s, direction=%s, leverage=%s
                                    WHERE id=%s AND status='open'
                                """, (dup_entry, dup_entry, existing_direction, int(lev), existing_id))
                                conn_upd2.commit()
                            finally:
                                cur_upd2.close()
                                conn_upd2.close()
                        except Exception as upd_err2:
                            log(f'Update existing trade failed: {upd_err2}', 'WARN')
                        _mark_hl_reconciled(coin, existing_id, dup_entry, existing_direction)
                        # FIX: Close the orphan HL position AND close the paper trade
                        # BOTH using the existing_id — no new record created, no duplicates.
                        # Close HL position first to eliminate real-money risk.
                        if not DRY:
                            _CLOSED_HL_COINS.add(coin.upper())
                            close_ok = close_position_hl(coin, f"orphan_recovery_trade_{existing_id}")
                            if close_ok:
                                log(f'  Orphan {coin} HL position closed via market order (existing_id={existing_id})', 'PASS')
                                time.sleep(6)
                                _close_paper_trade_db(existing_id, coin, entry_px, 'ORPHAN_PAPER')
                            else:
                                _CLOSED_HL_COINS.discard(coin.upper())
                                log(f'  ⚠️ Orphan {coin} market_close failed (existing_id={existing_id}) — will retry', 'WARN')
                        continue
                except Exception as dup_err:
                    log(f'  Duplicate guard DB check failed for {coin}: {dup_err}', 'WARN')

                # ORPHAN: HL position has no DB record — create guardian_orphan paper trade.
                # Use actual HL fill price from _poll_open_fill_once, not stale hype_cache entry_px.
                log(f'  👑 ORPHAN: {coin} HL position has no DB record — creating guardian_orphan paper trade', 'WARN')

                # ── Orphan detected checkpoint ─────────────────────────────────────
                # trade_id is defined here (after add_orphan_trade below) — safe to reference
                # keeping checkpoint minimal; main work happens in add_orphan_trade path

                # FIX (2026-04-02): Check if token is tradeable before creating orphan trade.
                # Previously _is_token_tradeable() was not called here, allowing blocked tokens
                # (e.g. STBL) to be created as phantom paper trades.
                if not _is_token_tradeable(coin):
                    log(f'  🚫 {coin} on blocklist or not tradeable — skipping orphan creation', 'WARN')
                    continue

                # FIX (2026-08-06): Race condition guard — if a trade for this token was
                # closed in the last 60s, skip orphan creation. The close may not have
                # propagated from HL yet, so guardian sees a stale position.
                try:
                    import psycopg2
                    from _secrets import BRAIN_DB_DICT as _rc_db
                    with psycopg2.connect(**_rc_db) as _conn_rc:
                        with _conn_rc.cursor() as _cur_rc:
                            _cur_rc.execute("""
                                SELECT 1 FROM trades
                                WHERE token = %s AND status = 'closed'
                                AND close_time > NOW() - INTERVAL '60 seconds'
                                LIMIT 1
                            """, (coin,))
                            if _cur_rc.fetchone():
                                log(f'  ⏳ {coin} recently closed (<60s) — skipping orphan creation', 'INFO')
                                continue
                except Exception:
                    pass  # non-fatal: proceed if check fails

                # FIX (2026-08-06): Race condition guard — if signal pipeline just opened
                # a trade for this token (marker file), skip orphan creation. The DB
                # record may not have committed yet when guardian queries.
                # Uses file lock to prevent TOCTOU race with concurrent writers.
                try:
                    _marker_path = os.path.join(HERMES_DATA, 'guardian_recently_opened.json')
                    if os.path.exists(_marker_path):
                        import fcntl
                        _marker_fd = open(_marker_path, 'r')
                        try:
                            fcntl.flock(_marker_fd, fcntl.LOCK_SH)
                            _marker = json.loads(_marker_fd.read())
                        finally:
                            fcntl.flock(_marker_fd, fcntl.LOCK_UN)
                            _marker_fd.close()
                        if coin.upper() in _marker:
                            _age = time.time() - _marker[coin.upper()]
                            if _age < 60:
                                log(f'  ⏩ {coin} recently opened by signal ({_age:.0f}s ago) — skipping orphan', 'WARN')
                                continue
                except Exception:
                    pass  # non-fatal

                # Calculate approximate position USD value
                # Size is in contracts, price in USD per token
                curr_price = prices.get(coin) if prices else entry_px
                position_usd = abs(sz) * entry_px
                # FIX (2026-09-03): Don't overwrite amount_usdt if it already has a valid value.
                # amount_usdt should store the INTENDED trade size ($11 or $16.50 for favorites).
                # hl_notional_usdt stores the ACTUAL HL fill size.
                # Guardian was overwriting amount_usdt with actual HL notional, losing intended size.

                # FIX (2026-06-11): Use actual HL open fill price, not stale hype_cache entry_px.
                # _poll_open_fill_once queries the 5-min window for 'Open' fills and returns
                # the weighted-average fill price — this is the ground-truth HL entry price.
                hl_open_fill, fill_sz = _poll_open_fill_once(coin)
                if hl_open_fill and hl_open_fill > 0:
                    log(f'  HL open fill for {coin}: ${hl_open_fill:.6f} (sz={fill_sz})', 'INFO')
                    hl_entry = hl_open_fill
                else:
                    # FIX (2026-07-27): get_realized_pnl() averages ALL open fills for a token
                    # (mixing LONG and SHORT), causing wrong entry when multiple positions exist.
                    # E.g., a large LONG open (149 sz @ 0.0324) drowns a small SHORT open (0.6 sz @ 0.03176).
                    # Instead, match the specific open fill by direction using fill dir field.
                    start_ms = int(time.time() * 1000) - 86400000  # look back 24h
                    end_ms = int(time.time() * 1000)
                    try:
                        all_fills = _get_fills_cached(coin, start_ms, end_ms)
                        token_fills = [f for f in all_fills if f['coin'].upper() == coin.upper()]
                        # Find the open fill matching the detected direction
                        dir_key = 'Open Long' if direction == 'LONG' else 'Open Short'
                        matching_opens = [f for f in token_fills if dir_key in str(f.get('dir', ''))]
                        if matching_opens:
                            total_sz = sum(float(f['sz']) for f in matching_opens)
                            hl_entry = sum(float(f['px']) * float(f['sz']) for f in matching_opens) / total_sz
                            log(f'  HL direction-matched open fill for {coin} ({dir_key}): ${hl_entry:.6f} (sz={total_sz:.2f})', 'INFO')
                        else:
                            # No matching direction fill — fall back to any open fill
                            realized = get_realized_pnl(coin, start_ms)
                            hl_entry = realized.get('entry_price', entry_px)
                            if hl_entry == 0:
                                hl_entry = entry_px
                            log(f'  ⚠️ {coin} no direction-matched open fill — using fallback ${hl_entry:.6f}', 'WARN')
                    except Exception as fill_err:
                        hl_entry = entry_px
                        log(f'  ⚠️ {coin} fill lookup failed ({fill_err}) — using entry_px ${hl_entry:.6f}', 'WARN')

                # Create paper trade
                # FIX (2026-04-05): entry_price and amount_usdt were SWAPPED in the call.
                # add_orphan_trade signature: (token, direction, entry_price, amount_usdt, leverage, ...)
                # This caused entry_price to receive amount_usdt (~$10 for BTC) and amount_usdt
                # to receive hl_entry (~$67K for BTC), corrupting all PnL calculations.
                # FIX (2026-09-03): Check total position count before creating orphan trade.
                # Guardian was creating trades without checking MAX_OPEN_POSITIONS, causing
                # position limit to be exceeded (8 positions when limit is 6).
                from position_manager import get_position_count
                current_count = get_position_count()
                if current_count >= MAX_OPEN_POSITIONS:
                    log(f'  ⚠️ Orphan {coin} skipped — at max positions ({current_count}/{MAX_OPEN_POSITIONS})', 'WARN')
                    continue

                # FIX (BUG-034, 2026-10-08): was `amount_usdt` — undefined NameError that
                # crashed reconcile_hype_to_paper on EVERY real orphan (live evidence:
                # COMP 9/30, POL 10/1, ME 10/2 in sync-guardian.log), so orphan HL positions
                # were market-closed with no brain-DB trade created — real PnL untracked.
                # The 2026-09-03 fix deleted the amount_usdt assignment but left this
                # reference. position_usd = actual HL notional (abs(sz)*entry_px).
                trade_id = add_orphan_trade(
                    coin, direction, hl_entry, position_usd, int(lev), sl_price, tp_price
                )
                if trade_id:
                    _mark_hl_reconciled(coin, trade_id, hl_entry, direction)

                # KEY FIX: Actually close the orphan HL position after creating the paper trade.
                # Previously, add_orphan_trade() was called but the HL position was never closed.
                # This left real money at risk on Hyperliquid.
                # FIX (2026-04-04): Add to _CLOSED_HL_COINS BEFORE close to prevent race with Step 6.
                # FIX (2026-04-12): If market_close returns None (rate-limited or HL silent failure),
                # do NOT mark as copied. Schedule a retry: leave DB open, mark as pending_retry in
                # reconciled state so the next cycle immediately retries the close without waiting 60s.
                pending_retry_tokens = []
                if trade_id and not DRY:
                    _CLOSED_HL_COINS.add(coin.upper())  # Prevent Step 6 double-close (move before close)
                    close_result = close_position_hl(coin, f"orphan_recovery_trade_{trade_id}")
                    if close_result:
                        log(f'  Orphan {coin} HL position closed via market order', 'PASS')
                        # Mark as copied only after confirmed close
                        copied_state = get_copied_trades()
                        copied_state['copied'].append(str(trade_id))
                        save_copied_trades(copied_state)
                        log(f'  Orphan {coin} marked as copied (trade #{trade_id})', 'WARN')
                        # Immediately poll for fills and close the DB orphan trade
                        time.sleep(6)
                        # Compute actual HL notional: sz (coin units) × hl_entry (actual fill price).
                        # Uses the actual HL fill price (hl_entry) from _poll_open_fill_once, not
                        # the stale entry_px from hl_pos (which is the /info estimate).
                        # pos_data is the loop variable from for coin, pos_data in hl_pos.items().
                        _sz = float(pos_data.get('size', 0))
                        _hl_notional = abs(_sz * hl_entry) if _sz > 0 and hl_entry > 0 else None
                        _close_orphan_paper_trade_by_id(
                            trade_id, coin, direction, hl_entry, int(lev),
                            'guardian_orphan',
                            amount_usdt_override=_hl_notional
                        )
                    else:
                        log(f'  ⚠️ Orphan {coin} market_close failed (trade #{trade_id}) — will retry next cycle', 'WARN')
                        _CLOSED_HL_COINS.discard(coin.upper())  # Remove from closed set on failure
                        # Mark pending retry so next cycle knows to immediately retry
                        pending_retry_tokens.append(coin.upper())
                        # DO NOT mark as copied — orphan trade stays open in DB for retry
                elif DRY:
                    log(f'  [DRY] Would mark orphan {coin} as copied', 'WARN')

                # Save pending retry tokens so next cycle can immediately retry closes without waiting
                if pending_retry_tokens and not DRY:
                    try:
                        _save_pending_retry(pending_retry_tokens)
                    except Exception as e:
                        log(f'  Could not save pending retry tokens: {e}', 'WARN')

        conn.commit()
        cur.close()
        conn.close()
    except Exception as e:
        try:
            conn.rollback()
            conn.close()
        except:
            pass
        log(f'  reconcile_hype_to_paper error: {e}', 'FAIL')

    if updated > 0:
        log(f'  Reconciled {updated} paper trades from HL: {updated_tokens}')
    return updated


# ─── Sync PnL from HL (migrated from combined-trading.py) ──────────────────────


# ─── Flip Trade Logic ─────────────────────────────────────────────────────────

def _check_and_execute_flip(trade: dict, pnl_pct: float, prices: dict):
    """
    [DEFUNCT-2026-04-17] Flip logic removed from guardian.
    Cascade-flip now lives in position_manager.py (CASCADE_FLIP_ENABLED).
    Guardian is orphan/cascade recovery only — NOT a trading executor.
    """
    return  # guardian does not trade

    from hyperliquid_exchange import place_order

    token = trade['token']
    direction = trade['direction']
    trade_id = trade['id']
    lev = float(trade.get('leverage') or 10)
    amount = float(trade.get('amount_usdt') or 50)
    entry_px = float(trade.get('entry_price') or prices.get(token, 0))

    # Get flip A/B variant
    flip_cfg = get_cached_ab_variant(token, direction, 'flip-trade-strategy')

    # Fallback defaults when flip config is missing/empty.
    # If flip config is not configured, apply sensible defaults so flip still works.
    if not flip_cfg or not flip_cfg.get('config'):
        flip_cfg = {
            'id': 'default-fallback',
            'config': {
                'flipOnSoftSL': True,   # arm flip at -1% loss
                'flipOnHardSL': True,   # execute flip at -2% loss
                'flipTrailing': False,
                'flipTrailingActivation': 0.005,
                'flipTrailingDistance': 0.005,
            }
        }

    cfg = flip_cfg.get('config', {})
    flip_on_soft = cfg.get('flipOnSoftSL', False)
    flip_on_hard = cfg.get('flipOnHardSL', False)
    flip_trailing = cfg.get('flipTrailing', False)
    trail_act = cfg.get('flipTrailingActivation', 0.005)
    trail_dist = cfg.get('flipTrailingDistance', 0.005)
    variant_id = flip_cfg.get('id', 'unknown')

    # Thresholds
    SOFT_SL = -1.0   # 1% loss → arm flip
    HARD_SL = -2.0   # 2% loss → execute flip

    conn = get_db_connection()
    if conn is None:
        return

    try:
        cur = conn.cursor()

        # Check current flip state
        cur.execute("SELECT flip_armed FROM trades WHERE id=%s", (trade_id,))
        row = cur.fetchone()
        flip_armed = bool(row[0]) if row else False

        if pnl_pct <= HARD_SL and flip_on_hard:
            # HARD SL HIT — execute flip
            opposite = 'SHORT' if direction == 'LONG' else 'LONG'
            sz = round(amount / (prices.get(token, entry_px) or entry_px), 4)

            log(f'  [FLIP] HARD SL hit on {token} trade#{trade_id} | PnL={pnl_pct:.2f}% | variant={variant_id}', 'WARN')
            log(f'  [FLIP] Closing {direction} → opening {opposite} | sz={sz} | lev={lev}', 'WARN')

            # Close current position
            from hyperliquid_exchange import close_position
            close_result = close_position(token, slippage=CLOSE_SLIPPAGE)

            # BUG-3 fix: Wait for HL fill confirmation before opening opposite.
            # sleep(3) was unreliable — use _wait_for_position_closed() instead.
            # Retry close once if it failed or hasn't filled yet.
            if not close_result.get('success'):
                log(f'  [FLIP] Close order failed: {close_result.get("error", "unknown")} — retrying once', 'WARN')
                close_result = close_position(token, slippage=CLOSE_SLIPPAGE)

            filled = _wait_for_position_closed(token, timeout=15)
            if not filled:
                log(f'  [FLIP] FATAL: {token} still on HL after 2 close attempts — not opening opposite', 'FAIL')
                return  # Do NOT open opposite position while original is still open

            # Verify token is tradeable on HL before opening (use cache)
            try:
                import hype_cache as hc
                mids_check = hc.get_allMids()
                if token not in mids_check:
                    log(f'  [FLIP] SKIP: {token} not tradeable on HL (not in all_mids)', 'FAIL')
                    return
            except Exception as mid_err:
                log(f'  [FLIP] Could not verify HL token list: {mid_err}', 'WARN')

            # Open opposite position
            flip_side = 'BUY' if opposite == 'LONG' else 'SELL'
            open_result = place_order(token, flip_side, sz, price=None,
                                      order_type='Market', tif='Gtc')

            if open_result.get('success'):
                # BUG-8/13 fix: look up actual regime from momentum_cache instead of 'unknown'.
                flip_intel = get_token_intel(token)
                # BUG-8 fix: use numeric encoding for regime (BULL=1, BEAR=-1, unknown=0)
                # BUG-9 fix: added LONG_BIAS/SHORT_BIAS/NEUTRAL
                _REGIME_MAP = {'BULL': 1, 'bull': 1, 'BEAR': -1, 'bear': -1, 'LONG_BIAS': 1, 'SHORT_BIAS': -1, 'NEUTRAL': 0}
                flip_regime_4h = _REGIME_MAP.get(str(flip_intel.get('regime_4h', 'unknown')), 0)
                flip_regime_1h = _REGIME_MAP.get(str(flip_intel.get('regime_1h', 'unknown')), 0)
                flip_regime_15m = _REGIME_MAP.get(str(flip_intel.get('regime_15m', 'unknown')), 0)

                # FIX (2026-04-02): read SL/TP from A/B test config instead of hardcoding -2.0/-4.0
                sl_ab_cfg = get_cached_ab_variant(token, opposite, 'sl-distance-test')
                sl_pct = 2.0  # default fallback
                tp_pct = 4.0  # default fallback (2x risk:reward)
                if sl_ab_cfg and sl_ab_cfg.get('config', {}).get('slPct'):
                    sl_pct = float(sl_ab_cfg['config']['slPct'])
                    tp_pct = sl_pct * 2  # standard 2:1 risk:reward ratio
                log(f'  [FLIP] Using SL={sl_pct}% TP={tp_pct}% (from sl-distance-test A/B)', 'INFO')

                # Record flipped trade
                trail_act_val = float(trail_act) if flip_trailing else None
                trail_dist_val = float(trail_dist) if flip_trailing else None
                cur.execute("""
                    INSERT INTO trades (token, direction, entry_price, hl_entry_price, leverage,
                        amount_usdt, exchange, status, paper,
                        entry_regime_4h, entry_regime_1h, entry_regime_15m,
                        stop_loss, target, trailing_activation, trailing_distance,
                        flip_armed, flip_variant, flipped_from_trade, created_at)
                    VALUES (%s, %s, %s, %s, %s, %s, 'Hyperliquid', 'open', FALSE,
                        %s, %s, %s, %s, %s, %s, %s,
                        FALSE, %s, %s, NOW())
                """, (
                    token, opposite,
                    prices.get(token, entry_px),
                    prices.get(token, entry_px),
                    lev, amount, flip_regime_4h, flip_regime_1h, flip_regime_15m,
                    -sl_pct, -tp_pct, trail_act_val, trail_dist_val,
                    variant_id, trade_id
                ))

                # BUG-G5 fix: use _close_paper_trade_db for proper PnL calculation and
                # loss cooldown recording. The old direct UPDATE missed loss cooldown
                # (same token could re-enter immediately) and left pnl_usdt/pnl_pct NULL.
                # flip_variant is set separately since _close_paper_trade_db doesn't handle it.
                flip_exit_px = prices.get(token, entry_px)
                _close_paper_trade_db(trade_id, token, flip_exit_px, 'CASCADE_FLIP')
                # Set flip_variant on the now-closed trade record
                conn = get_db_connection()
                if conn:
                    try:
                        cu = conn.cursor()
                        cu.execute("UPDATE trades SET flip_variant=%s WHERE id=%s", (variant_id, trade_id))
                        conn.commit()
                        cu.close()
                        conn.close()
                    except Exception:
                        pass
                log(f'  [FLIP] Done: opened trade #{trade_id} opposite direction', 'INFO')
                # Record entry features for flipped trade
                try:
                    record_entry_features(int(trade_id), token.upper())
                except Exception as _feat_err:
                    log(f'  [FLIP] Feature record failed for {token}: {_feat_err}', 'WARN')
            else:
                log(f'  [FLIP] FAILED: {open_result.get("error")}', 'FAIL')

        elif SOFT_SL <= pnl_pct < 0 and flip_on_soft and not flip_armed:
            # SOFT SL HIT — arm the flip for next cycle
            cur.execute("UPDATE trades SET flip_armed=TRUE WHERE id=%s", (trade_id,))
            log(f'  [FLIP] {token} armed for flip (soft SL {pnl_pct:.2f}%) | variant={variant_id}', 'WARN')

        elif flip_armed and pnl_pct > 0:
            # Recovered from soft SL — disarm
            cur.execute("UPDATE trades SET flip_armed=FALSE WHERE id=%s", (trade_id,))
            log(f'  [FLIP] {token} disarmed (recovered to {pnl_pct:.2f}%)', 'INFO')

        conn.commit()
        cur.close()
        conn.close()

    except Exception as e:
        try:
            conn.rollback()
            conn.close()
        except:
            pass
        log(f'  [FLIP] error: {e}', 'FAIL')


def sync_pnl_from_hype(prices):
    """
    Sync HL unrealized PnL to paper trades.
    Uses HL's margin-based calculation (matches HL UI PnL display).
    """
    conn = get_db_connection()
    if conn is None:
        return

    try:
        cur = conn.cursor()

        # Get HL positions with unrealized PnL — use cache when available
        try:
            hl_pos = _get_cached_hl_positions()
        except Exception as e:
            log(f'  sync_pnl_from_hype: failed to fetch HL positions: {e}', 'FAIL')
            conn.close()
            return

        if not hl_pos:
            conn.close()
            return

        # Update each open trade with HL's PnL data
        cur.execute("""
            SELECT id, token, amount_usdt, leverage, entry_price, direction,
                   signal, _signal_metadata
            FROM trades
            WHERE status='open' AND exchange='Hyperliquid'
            AND (signal IS NULL OR signal NOT LIKE '%-hedge')
        """)
        _open_rows = cur.fetchall()
        # Stacked ladder rungs share ONE netted HL position — split its uPnL
        # by notional share, else every row carries the full value and
        # Portfolio's SUM(open pnl_usdt) double-counts.
        cur.execute("""
            SELECT token, COALESCE(SUM(amount_usdt),0) FROM trades
            WHERE status='open' AND exchange='Hyperliquid'
            AND (signal IS NULL OR signal NOT LIKE '%-hedge')
            GROUP BY token
        """)
        _amt_tot = {t: float(s or 0) for t, s in cur.fetchall()}

        updated = 0
        for row in _open_rows:
            trade_id, token, amount, lev, entry, direction, _sig_str, _sig_meta = row
            # T1 EXACT MIRROR: rotation + guardian cut-loser are OUR exits —
            # the pro's exit (check_trader_exits) or the catastrophic floor
            # govern exact-mirror trades (bug_hunter 2026-10-31).
            try:
                from trust_tiers import is_exact_mirror_trade as _g_ixm
                _t1_xm = _g_ixm({'signal': _sig_str, '_signal_metadata': _sig_meta})
            except Exception:
                _t1_xm = False  # fail-safe: old behavior
            if token in hl_pos:
                pos_data = hl_pos[token]
                # FIX (2026-12-15): snake_case FIRST — get_open_hype_positions_curl()
                # (and hype_cache, which stores its output) normalize to
                # entry_px/unrealized_pnl; reading camelCase here silently
                # zeroed pnl_usdt on every open trade. camelCase kept as fallback.
                _raw_upnl = pos_data.get('unrealized_pnl',
                                         pos_data.get('unrealizedPnl', 0))
                try:
                    unrealized_pnl = float(_raw_upnl) if _raw_upnl is not None else 0.0
                    if math.isnan(unrealized_pnl):
                        unrealized_pnl = 0.0
                except (TypeError, ValueError):
                    unrealized_pnl = 0.0
                # Safe float extraction for currentPrice AND entryPrice.
                # HL can return NaN, null, or non-numeric strings which crash float().
                # Guard both values before any arithmetic.
                _raw_ep = pos_data.get('entry_px',
                                       pos_data.get('entryPrice'))
                try:
                    entry_price_hl = float(_raw_ep) if _raw_ep is not None else float(entry)
                    if math.isnan(entry_price_hl) or entry_price_hl <= 0:
                        entry_price_hl = float(entry)
                except (TypeError, ValueError):
                    entry_price_hl = float(entry)
                _raw_cp = pos_data.get('current_price',
                                       pos_data.get('currentPrice'))
                try:
                    curr_price_hl = float(_raw_cp) if _raw_cp is not None else float(prices.get(token, entry) or entry)
                    if math.isnan(curr_price_hl) or curr_price_hl <= 0:
                        curr_price_hl = float(prices.get(token, entry) or entry)
                except (TypeError, ValueError):
                    curr_price_hl = float(prices.get(token, entry) or entry)

                # FIX (2026-05-20): Always update prices and pnl_pct, even when
                # unrealized_pnl == 0 (breakeven positions). The old guard skipped
                # the entire update when pnl was zero, leaving current_price stale.
                # We use unrealized_pnl for pnl_usdt (HL's authoritative USDT value)
                # and compute_live_pnl for pnl_pct (unleveraged, entry-based %).
                _tot = _amt_tot.get(token, 0.0)
                _share = (float(amount or 0) / _tot) if _tot > 0 else 1.0
                pnl_usdt = round(unrealized_pnl * _share, 4)  # per-rung share of HL uPnL
                # Defensive: ensure prices are float before arithmetic
                entry_price_hl = float(entry_price_hl)
                curr_price_hl = float(curr_price_hl)
                try:
                    if entry_price_hl > 0 and curr_price_hl > 0:
                        pnl_pct = compute_live_pnl(entry_price_hl, curr_price_hl, direction)  # pnl_utils
                    else:
                        pnl_pct = 0.0
                except Exception:
                    pnl_pct = 0.0
                if entry_price_hl <= 0 or curr_price_hl <= 0:
                    pnl_pct = round(unrealized_pnl / float(amount or 50) * 100, 4)

                cur.execute("""
                    UPDATE trades SET pnl_usdt = %s, pnl_pct = %s,
                        current_price = %s
                    WHERE id = %s
                """, (pnl_usdt, pnl_pct,
                      float(prices.get(token, entry) or entry) if prices else float(entry),
                      trade_id))

                # [DEFUNCT-2026-04-17] flip now handled by position_manager CASCADE_FLIP
                # _check_and_execute_flip({...})

                # ── Stale Trade Rotation (2026-04-05) ────────────────────────────────
                # If trade hasn't moved >1% in 15min AND a faster hot-set token exists
                # → close stale trade, let ai_decider refill from hot-set.
                # Runs after pnl update; skipped for trades already being cut (<-5%).
                # [DEFUNCT-2026-04-17] flip moved to position_manager CASCADE_FLIP.
                if (not _t1_xm) and pnl_pct > CUT_LOSER_THRESHOLD and pnl_pct < 0.5 and STALE_ROTATION_ENABLED:
                    # Only rotate trades that are flat or slightly negative (-3% to +0.5%)
                    # Don't rotate trades in profit — let profit_monster handle those
                    _check_stale_rotation(
                        {'id': trade_id, 'token': token, 'direction': direction,
                         'leverage': lev, 'amount_usdt': amount, 'entry_price': entry},
                        pnl_pct, prices, conn, cur)

                updated += 1
                # Cut-loser: emergency exit at -5% loss
                # [DEFUNCT-2026-04-17] flip moved to position_manager CASCADE_FLIP.
                # ── Cut-loser: BUG-2/3/28 fix ────────────────────────────────────────
                # IMPORTANT: close_position() sends order but does NOT wait for fill.
                # BUG-2 old: marked DB closed BEFORE HL confirmed fill. Fix: wait first.
                # BUG-3: flip order placed without verifying close succeeded. Fix: verify.
                # BUG-28: no retry on failure. Fix: retry once, then alert.
                # NOTE: CUT_LOSER_THRESHOLD moved to module scope (line 74) — was causing
                # UnboundLocalError when used at line 904 before local def at line 931.
                if (not _t1_xm) and pnl_pct <= CUT_LOSER_THRESHOLD:
                        log(f'  [CUT-LOSER] {token} PnL={pnl_pct:.2f}% <= {CUT_LOSER_THRESHOLD}% — closing', 'FAIL')
                        # CONTINUUM EXEMPTION: Never close BTC (continuum manages it)
                        if token.upper() == 'BTC':
                            log(f'  ⛔ CONTINUUM: skipping CUT-LOSER close for {token}', 'WARN')
                            continue
                        from hyperliquid_exchange import close_position

                        # Retry close up to 2 times on failure
                        closed_ok = False
                        for attempt in range(2):
                            close_result = close_position(token, slippage=CLOSE_SLIPPAGE)
                            if close_result.get('success'):
                                filled = _wait_for_position_closed(token, timeout=15)
                                if filled:
                                    closed_ok = True
                                    break
                                # Still on HL — retry close
                                log(f'  [CUT-LOSER] Retry {attempt+2}/2: {token} still open on HL', 'WARN')
                            else:
                                log(f'  [CUT-LOSER] Attempt {attempt+1}/2 failed: '
                                    f'error={close_result.get("error","?")} message={close_result.get("message","?")}', 'WARN')

                        if not closed_ok:
                            # BUG-FIX (2026-04-20): When HL close fails after 2 attempts,
                            # force-close the paper trade to prevent it from becoming an orphan.
                            log(f'  [CUT-LOSER] FATAL: could not close {token} on HL after 2 attempts '
                                f'— force-closing paper trade', 'FAIL')
                            try:
                                _close_paper_trade_db(trade_id, token, curr_price_hl, 'CUT_LOSER_FAILED')
                                log(f'  [CUT-LOSER] {token} paper trade force-closed '
                                    f'at {curr_price_hl:.6f} ({pnl_pct:.2f}%) — HL position may be ghost', 'WARN')
                            except Exception as db_err:
                                log(f'  [CUT-LOSER] Paper force-close also failed for {token}: {db_err}', 'FAIL')
                        else:
                            # FIX: Use _close_paper_trade_db instead of direct UPDATE.
                            # The old UPDATE skipped pnl_pct (unleveraged), exit_price,
                            # and _clear_reconciled_token — same bug as hard_sl path.
                            _CLOSED_HL_COINS.add(token.upper())
                            _close_paper_trade_db(trade_id, token, curr_price_hl, 'CUT_LOSER')
                            log(f'  [CUT-LOSER] {token} trade #{trade_id} closed via _close_paper_trade_db', 'PASS')
                        continue  # Skip flip check — already closing

        conn.commit()
        cur.close()
        conn.close()

        if updated > 0:
            log(f'  Synced PnL from HL for {updated} positions')

    except Exception as e:
        import traceback
        tb = traceback.format_exc()
        try:
            conn.rollback()
        except Exception:
            pass
        log(f'  sync_pnl_from_hype failed: {e}', 'FAIL')
        log(f'  Traceback: {tb}', 'FAIL')
    finally:
        try:
            conn.close()
        except Exception:
            pass


# ── Guardian hard-stop backup (emergency last line of defense) ─────────────────
# Guardian watches ALL open trades. If price crosses the stored DB SL or TP,
# it closes immediately — INDEPENDENT of position_manager's ATR engine.
# This is purely price-based: no ATR, no momentum, no phase detection.
# It reads the SL/TP that position_manager wrote to the DB (ATR-computed values).
def _check_hard_stops(prices: dict):
    """
    Emergency backup: close any trade whose price has crossed its DB SL or TP.
    This is the guardian's independent hard-stop check — completely separate from
    position_manager's ATR logic. If ATR engine fails or HL orders don't execute,
    this ensures we still exit at the stored levels.
    Only fires when price has crossed the level by >0.1% (avoids edge-case touching).
    """
    from hyperliquid_exchange import close_position

    conn = get_db_connection()
    if conn is None:
        return
    try:
        cur = conn.cursor()
        # GUARDIAN HARD-STOP: Fires for ALL positions with SL set.
        # ATR-managed positions are also covered — catches cases where ATR engine
        # produces an unfillable SL (e.g., wrong-side guard chasing price).
        # Safety margin: only fires when price is >0.1% beyond SL (atr_managed)
        # or >0% (non-ATR) to avoid race conditions with position_manager's own
        # SL checks. Reduced from 0.5% → 0.1% on 2026-09-30 (was costing 1.5-2.5%
        # extra leveraged loss on every hard_sl close).
        cur.execute("""
            SELECT id, token, direction, entry_price, stop_loss, target,
                   leverage, amount_usdt, paper, atr_managed, signal
            FROM trades
            WHERE status='open' AND exchange='Hyperliquid'
            AND stop_loss IS NOT NULL AND stop_loss > 0
            AND (signal IS NULL OR signal NOT LIKE '%-hedge')
        """)
        rows = cur.fetchall()
        cur.close()
        conn.close()

        # STACK-LEADER STOP (same rule as pm, CEO 2026-11-21 + F-2):
        # while a coin has >1 open row only the OLDEST row's hard-stop
        # triggers — an add row's tight stop must not close the whole
        # stack at its own breakeven.
        _leader = {}
        for _r in rows:
            _t = str(_r[1] or '').upper()
            if _t and (_t not in _leader or _r[0] < _leader[_t]):
                _leader[_t] = _r[0]

        for trade_id, token, direction, entry_px, sl, tp, lev, amt, paper, atr_managed, signal in rows:
            token = token.upper()
            cur_price = prices.get(token)
            if cur_price is None:
                continue

            direction = direction.upper()
            sl = float(sl)
            tp = float(tp) if tp else 0
            entry_px = float(entry_px)
            hit_reason = None

            # Import SIGNAL_EXIT_CONFIG once for both branches
            from hermes_constants import SIGNAL_EXIT_CONFIG
            signal_str = str(signal or '')
            signal_parts = [s.strip() for s in signal_str.split(',')]
            # FIX: Use prefix matching — 'rs-s34' should match 'rs' key in config
            def _match_exit_config(part):
                # FIX (2026-09-30): same fix as position_manager._match_exit_config —
                # direction-suffixed keys didn't match versioned names ('pump-chain-v5').
                # Also try the key as a raw prefix and strip -vN version suffixes.
                if part in SIGNAL_EXIT_CONFIG:
                    return SIGNAL_EXIT_CONFIG[part]
                import re as _re
                _base = _re.sub(r'-v\d+$', '', part)
                if _base != part and _base in SIGNAL_EXIT_CONFIG:
                    return SIGNAL_EXIT_CONFIG[_base]
                for key, val in SIGNAL_EXIT_CONFIG.items():
                    if part.startswith(key + '-') or part.startswith(key + '_'):
                        return val
                    # Version-only raw-prefix match (rev 2, verified 385bc167):
                    # the remainder after the key MUST be exactly a -vN tag.
                    # Rev 1 allowed any remainder, which regressed
                    # 'volume-breakout-long+' onto 'volume-breakout-' → ride_it.
                    if key.endswith(('+', '-')) and part.startswith(key):
                        _rem = part[len(key):]
                        if _re.fullmatch(r'-v\d+', _rem):
                            return val
                    _key_stem = key.rstrip('+-')
                    if _key_stem and _base == _key_stem:
                        return val
                return None
            is_rr_engine = any(_match_exit_config(p) == 'rr_engine' for p in signal_parts)

            if direction == 'SHORT':
                # SHORT: SL is ABOVE entry. Price rising TO or ABOVE SL = loss.
                # TP is BELOW entry. Price falling TO or BELOW TP = profit target.
                # Safety margin: reduced from 0.5% to 0.1% — was causing 1.5-2.5% extra leveraged loss
                _margin = 0.001 if (atr_managed) else 0.0
                if cur_price >= sl * (1 + _margin) and (_leader.get(token, trade_id) == trade_id):
                    hit_reason = 'hard_sl'
                # Skip hard_tp for RR engine-managed signals — let RR engine handle exits
                if tp > 0 and cur_price <= tp * (1 - _margin):
                    if not is_rr_engine:
                        hit_reason = 'hard_tp'
            elif direction == 'LONG':
                # LONG: SL is BELOW entry. Price falling TO or BELOW SL = loss.
                # TP is ABOVE entry. Price rising TO or ABOVE TP = profit target.
                _margin = 0.001 if (atr_managed) else 0.0
                if cur_price <= sl * (1 - _margin) and (_leader.get(token, trade_id) == trade_id):
                    hit_reason = 'hard_sl'
                # Skip hard_tp for RR engine-managed signals
                if tp > 0 and cur_price >= tp * (1 + _margin):
                    if not is_rr_engine:
                        hit_reason = 'hard_tp'

            # FIX (2026-09-30): Distinguish trailing profit-lock exits from genuine
            # protective SL hits. A trailed SL sits on the PROFIT side of entry
            # (LONG: sl > entry, SHORT: sl < entry). Labeling these 'hard_sl' made
            # profitable trail exits look like stop-loss losses in analytics.
            # Bug-hunter verified: DOT/BLUR/COMP/DYDX/IOTA "hard_sl" exits were all
            # trail locks (+0.03% to +1.04% PnL); only ADA/LDO/ALGO were real SL hits.
            if hit_reason == 'hard_sl':
                if (direction == 'LONG' and sl > entry_px) or \
                   (direction == 'SHORT' and sl < entry_px):
                    hit_reason = 'trail_sl'

            # FIX (2026-10-24, bug_hunter trail-SL audit F-1): CEO trades
            # (ai-trader-manual/pending/auto) also close through guardian's
            # hard-stop check, and the exit contract requires the manual_*
            # ownership labels regardless of WHICH actor fired the cross.
            # Money was identical (atr_managed=false → margin 0.0) but the
            # taxonomy leaked: 2 CEO trades were recorded 'hard_tp'.
            if hit_reason:
                try:
                    import manual_exit_manager as _mxm_guard
                    if _mxm_guard.is_managed_signal(signal_str):
                        hit_reason = {'hard_tp': 'manual_tp_hit',
                                      'trail_sl': 'manual_trail_hit',
                                      'hard_sl': 'manual_sl_hit'}.get(
                                          hit_reason, hit_reason)
                except Exception:
                    pass                    # label fix must never block a close

            if hit_reason:
                pnl_pct = 0
                if entry_px > 0 and cur_price > 0:
                    if direction == 'SHORT':
                        pnl_pct = round((entry_px - cur_price) / entry_px * 100, 2)
                    else:
                        pnl_pct = round((cur_price - entry_px) / entry_px * 100, 2)

                # RACE CONDITION GUARD: Check if position is still on HL before closing.
                # Position_manager may have already closed it (e.g., ATR SL hit).
                # If HL shows no position, skip — position_manager handled it.
                from hyperliquid_exchange import get_open_hype_positions
                hl_pos = get_open_hype_positions()
                # SAFETY: get_open_hype_positions() returns {} on API error.
                # If hl_pos is empty AND we have a trade, that's an API error —
                # don't skip, proceed with close. Only skip when hl_pos is
                # non-empty AND token is missing (position_manager closed it).
                if hl_pos and token.upper() not in hl_pos:
                    log(f'  [HARD-{hit_reason.upper()}] {token} trade#{trade_id} — '
                        f'NOT on HL (position_manager already closed) — skipping', 'INFO')
                    # FIX: Use _close_paper_trade_db instead of direct UPDATE.
                    # The old UPDATE skipped pnl_usdt (stayed 0.00) and wrote
                    # unleveraged pnl_pct (missing * leverage). _close_paper_trade_db
                    # properly computes both and records loss cooldown.
                    _CLOSED_HL_COINS.add(token.upper())
                    try:
                        _close_paper_trade_db(trade_id, token, cur_price,
                                               f'position_manager_{hit_reason}')
                    except Exception as e:
                        log(f'  [HARD-{hit_reason.upper()}] DB close failed for '
                            f'trade#{trade_id}: {e}', 'FAIL')
                    continue
                elif not hl_pos:
                    log(f'  [HARD-{hit_reason.upper()}] {token} — HL API returned empty '
                        f'(possible error), proceeding with close', 'WARN')

                log(f'  [HARD-{hit_reason.upper()}] {token} trade#{trade_id} '
                    f'{"LONG" if direction=="LONG" else "SHORT"} '
                    f'entry={entry_px:.6f} cur={cur_price:.6f} '
                    f'{"SL" if "sl" in hit_reason else "TP"}={sl:.6f} '
                    f'PnL={pnl_pct:.2f}% — closing', 'WARN')

                # Retry close up to 2 times on failure
                closed_ok = False
                hl_fill_price = None
                for attempt in range(2):
                    result = close_position(token, slippage=CLOSE_SLIPPAGE,
                                            direction=direction,
                                            exclude_trade_id=trade_id)
                    if isinstance(result, dict) and result.get('deferred'):
                        # a sibling row still holds the merged position — this
                        # row's stop is honored on paper only; the HL position
                        # stays for the sibling (the last-out closes it). Not a
                        # failure: skip the retry + force-close branches.
                        log(f'  [HARD-{hit_reason.upper()}] {token} HL close DEFERRED '
                            f'({result.get("message")}) — closing paper only', 'INFO')
                        closed_ok = True
                        hl_fill_price = None
                        break
                    if result.get('success'):
                        filled = _wait_for_position_closed(token, timeout=15)
                        if filled:
                            closed_ok = True
                            # Extract HL fill price from result
                            try:
                                statuses = result.get('result', {}).get('response', {}).get('data', {}).get('statuses', [])
                                for s in statuses:
                                    avg_px = s.get('filled', {}).get('avgPx')
                                    if avg_px:
                                        hl_fill_price = float(avg_px)
                                        break
                            except Exception:
                                pass
                            break
                        log(f'  [HARD-STOP] Retry {attempt+2}/2: {token} still open on HL', 'WARN')
                    else:
                        log(f'  [HARD-STOP] Attempt {attempt+1}/2 failed: '
                            f'error={result.get("error","?")} message={result.get("message","?")}', 'WARN')
                    time.sleep(3)

                if closed_ok:
                    # Use HL fill price if available, otherwise fall back to position_manager price
                    exit_price = hl_fill_price if hl_fill_price else cur_price
                    # FIX: Use _close_paper_trade_db instead of direct UPDATE.
                    # The old UPDATE had two bugs:
                    #   1. pnl_usdt was never written (stayed 0.00 from open state)
                    #   2. pnl_pct was unleveraged (missing * leverage multiplier)
                    # _close_paper_trade_db properly computes leveraged pnl_pct,
                    # fetches HL fills for ground truth pnl_usdt, records loss
                    # cooldown, and clears reconciled state.
                    _CLOSED_HL_COINS.add(token.upper())
                    _close_paper_trade_db(trade_id, token, exit_price, hit_reason)
                    log(f'  [HARD-{hit_reason.upper()}] {token} closed at {exit_price:.6f} '
                        f'[hl_fill={hl_fill_price}]', 'PASS')
                else:
                    # BUG-FIX (2026-04-20): When HL close fails after 2 attempts,
                    # force-close the paper trade to prevent it from becoming an orphan.
                    # HL may have a ghost position — paper side must be closed regardless.
                    log(f'  [HARD-{hit_reason.upper()}] FATAL: could not close {token} '
                        f'on HL after 2 attempts — force-closing paper trade', 'FAIL')
                    # Add to _CLOSED_HL_COINS so Step 11 doesn't also attempt to close this token
                    _CLOSED_HL_COINS.add(token.upper())
                    try:
                        _close_paper_trade_db(trade_id, token, cur_price,
                                               f'{hit_reason}_FAILED' if hit_reason == 'trail_sl' else 'HARD_SL_FAILED')
                        log(f'  [HARD-{hit_reason.upper()}] {token} paper trade force-closed '
                            f'at {cur_price:.6f} ({pnl_pct:.2f}%) — HL position may be ghost', 'WARN')
                    except Exception as db_err:
                        log(f'  [HARD-{hit_reason.upper()}] Paper force-close also failed for '
                            f'{token}: {db_err}', 'FAIL')

    except Exception as e:
        log(f'  [HARD-STOP] check failed: {e}', 'FAIL')
        try:
            conn.rollback()
            conn.close()
        except Exception:
            pass


# ─── Stale Trade Rotation (2026-04-05) ───────────────────────────────────────

def _check_stale_rotation(trade: dict, pnl_pct: float, prices: dict,
                           db_conn, db_cur):
    """
    Stale Trade Rotation: close trades whose price has been flat (velocity near 0)
    if a faster hot-set token is available.

    Rule: if an open trade's price_velocity_5m indicates stasis
    AND hot-set contains a token with higher speed_percentile and same direction
    → close the stale trade, let ai_decider refill from hot-set.

    Guards:
    - Skips trades already in cut-loser territory (<-5%) — caller enforces this
    - Skips trades with flip_armed=True — caller enforces this
    - Skips DRY mode
    - Rate-limited: max 1 rotation per 3 minutes per token

    BUG-FIXES applied:
    - Threshold: was 1.0%, now 0.2% — aligned with speed_tracker STALE_VELOCITY_5M.
      The price_velocity_5m field uses 0.2% as the noise floor; 1.0% was too loose.
    - Direction: was ignoring hot-set direction (hd variable extracted but never used).
      Now filters candidates to same-direction entries only.
    - SHORT staleness: was using abs(velocity) so +0.5% and -0.5% both = stale.
      For SHORT, only positive velocity (price rising) and flat are stale.
      For LONG, only negative velocity (price falling) and flat are stale.
    - updated_at: was loaded but never checked. Now verifies data age < 15 min.
    - is_stale from DB: now respected as a fast-path skip before recalculating.
    """
    if DRY:
        return

    import json as _json, time as _time, sqlite3 as _sqlite3
    from signal_schema import _is_loss_cooldown_active

    token = trade['token']
    trade_id = trade['id']
    entry_px = float(trade.get('entry_price') or 0)
    direction = trade.get('direction', 'SHORT')
    direction_upper = direction.upper()

    # BUG-FIX (2026-04-26): If this token+direction is in loss cooldown from a
    # previous losing trade, do NOT rotate — that would be revenge trading.
    # _is_loss_cooldown_active checks loss_cooldowns.json (guardian loss cooldowns
    # only, not signal-generator cooldowns) and returns True if still active.
    if _is_loss_cooldown_active(token, direction_upper):
        return

    # 0.2% matches speed_tracker.py STALE_VELOCITY_5M — the noise floor for 5m velocity.
    # Using 1.0% here was 5x too loose and inconsistent with how is_stale is computed.
    STALE_VEL_PCT = 0.2
    STALE_AGE_SEC = 15 * 60   # 15 minutes
    RATE_LIMIT_SEC = 180      # 3 min cooldown between rotations

    # ── 1. Load speed data from runtime signals DB ──────────────────────────────
    db_path = RUNTIME_DB
    if not os.path.exists(db_path):
        return

    speed_data = {}
    try:
        conn_s = _sqlite3.connect(db_path, timeout=5)
        c_s = conn_s.cursor()
        c_s.execute("""
            SELECT token, speed_percentile, price_velocity_5m, is_stale, updated_at
            FROM token_speeds
            WHERE token=?
        """, (token,))
        row = c_s.fetchone()
        if row:
            speed_data = {
                'token': row[0],
                'speed_percentile': row[1] or 50,
                'price_velocity_5m': row[2] or 0,
                'is_stale': bool(row[3]),
                'updated_at': row[4],
            }
        conn_s.close()
    except Exception as e:
        log(f'  [STALE-ROTATION] {token} speed query failed: {e}', 'WARN')
        return

    if not speed_data:
        return

    # ── 1b. Check data freshness ───────────────────────────────────────────────
    # BUG-FIX: updated_at was loaded but never used — could act on stale data
    if speed_data.get('updated_at'):
        try:
            age_sec = _time.time() - float(speed_data['updated_at'])
        except (TypeError, ValueError):
            age_sec = 0
        if age_sec > STALE_AGE_SEC:
            log(f'  [STALE-ROTATION] {token} speed data is {age_sec:.0f}s old — skipping', 'WARN')
            return

    signed_vel = speed_data.get('price_velocity_5m', 0) or 0  # signed velocity
    sp = speed_data.get('speed_percentile', 50) or 50

    # ── 2. Check if this trade is stale ───────────────────────────────────────
    # Respect the DB-computed is_stale as a fast path (uses correct 0.2% threshold).
    # Then apply direction-specific logic:
    #   SHORT: stale if price not falling enough (vel >= -STALE_VEL_PCT means flat or rising)
    #   LONG:  stale if price not rising enough (vel <= +STALE_VEL_PCT means flat or falling)
    # BUG-FIX: was using abs(signed_vel) so both +0.5% and -0.5% registered as stale,
    # treating a SHORT in profit (-0.5%) as stale when it should not be.
    if direction_upper == 'SHORT':
        # For SHORT: negative velocity = price fell = good (NOT stale)
        # stale if vel >= -0.2% (price is flat or rising)
        is_stale = signed_vel >= -STALE_VEL_PCT
    else:
        # For LONG: positive velocity = price rose = good (NOT stale)
        # stale if vel <= +0.2% (price is flat or falling)
        is_stale = signed_vel <= STALE_VEL_PCT

    if not is_stale:
        return  # Trade is moving fine

    # ── 3. Load hot-set and find a faster replacement ──────────────────────────
    hotset_path = HOTSET_FILE
    if not os.path.exists(hotset_path):
        return

    try:
        with FileLock('hotset_json'):
            with open(hotset_path) as f:
                hs = _json.load(f)
        hotset = hs.get('hotset', [])
    except Exception as e:
        log(f'  [STALE-ROTATION] hotset.json load error: {e}', 'WARN')
        return

    # Find tokens in hot-set with higher speed than this trade's token
    # Exclude: same token, opposite direction (conflicts), tokens already have open positions
    # BUG-FIX: hd (hot-set direction) was extracted but never checked — now enforced
    db_cur.execute("SELECT token, direction FROM trades WHERE status='open' AND exchange='Hyperliquid' AND (signal IS NULL OR signal NOT LIKE '%-hedge')")
    open_by_dir = {}
    for r in db_cur.fetchall():
        open_by_dir.setdefault(r[0].upper(), set()).add(r[1].upper())
    # Release read snapshot immediately — prevents deadlock with profit_monster/position_manager
    db_conn.rollback()

    candidates = []
    for h in hotset:
        ht = h['token'].upper()
        hd = h.get('direction', 'SHORT').upper()
        if ht == token.upper():
            continue  # same token
        # Bug-D fix: check if the HOT-SET CANDIDATE (ht) already has an open position
        # in this direction. Was checking token.upper() which is the current trade's token
        # — always false since we already filtered ht != token.upper().
        if ht in open_by_dir and hd in open_by_dir[ht]:
            continue  # hot-set candidate already has open position in this direction
        if hd != direction_upper:
            continue  # BUG-FIX: opposite direction — don't replace SHORT with LONG or vice versa
        # Get speed for this hot-set token
        try:
            conn_hs = _sqlite3.connect(db_path, timeout=5)
            c_hs = conn_hs.cursor()
            c_hs.execute("SELECT speed_percentile, price_velocity_5m FROM token_speeds WHERE token=?", (ht,))
            hr = c_hs.fetchone()
            conn_hs.close()
            if hr:
                hs_sp = hr[0] or 50
                hs_vel = abs(hr[1] or 0)
                if hs_sp > sp and hs_vel >= STALE_VEL_PCT:
                    candidates.append({
                        'token': ht, 'direction': hd,
                        'speed_percentile': hs_sp,
                        'velocity_5m': hs_vel,
                        'confidence': h.get('confidence', 80),
                    })
        except:
            pass

    if not candidates:
        return  # No faster replacement available

    # Sort by speed_percentile descending
    candidates.sort(key=lambda x: -x['speed_percentile'])
    best = candidates[0]

    # ── 4. Rate-limit: don't rotate same token more than once per 3 min ─────────
    rate_file = STALE_ROTATION_RATE_FILE
    rate_data = {}
    try:
        if os.path.exists(rate_file):
            with open(rate_file) as f:
                rate_data = _json.load(f)
        last_rot = rate_data.get(token, 0)
        if _time.time() - last_rot < RATE_LIMIT_SEC:
            return  # still in cooldown
    except:
        pass

    # Update rate limit BEFORE closing so it persists even if HL close fails.
    # Guard with try in case rate_file is unwritable.
    def _update_rate():
        try:
            rate_data[token] = _time.time()
            with open(rate_file, 'w') as f:
                _json.dump(rate_data, f)
        except:
            pass
    _update_rate()

    # CONTINUUM EXEMPTION: Never close BTC (continuum manages it)
    if token.upper() == 'BTC':
        log(f'  ⛔ CONTINUUM: skipping STALE-ROTATION close for {token}', 'WARN')
        return

    from hyperliquid_exchange import close_position

    close_result = close_position(token, slippage=CLOSE_SLIPPAGE)
    if not close_result.get('success'):
        log(f'  [STALE-ROTATION] {token} close failed: {close_result.get("error")}', 'FAIL')
        return

    filled = _wait_for_position_closed(token, timeout=15)
    if not filled:
        log(f'  [STALE-ROTATION] {token} NOT closed after 15s — aborting rotation', 'FAIL')
        return

    # BUG-G1/G2/G3 fix: use _close_paper_trade_db for proper PnL calculation,
    # loss cooldown recording, and _clear_reconciled_token. The old direct UPDATE
    # (a) used stale pnl_pct instead of computing from actual close price,
    # (b) never recorded loss cooldown allowing immediate re-entry,
    # (c) never cleared reconciled state blocking re-reconciliation.
    exit_px_rot = prices.get(token, entry_px)
    # Enrich close reason with velocity and replacement details
    repl_token = best.get('token', '?')
    repl_sp = best.get('speed_percentile', 0)
    vel_pct = signed_vel * 100
    close_detail = f'STALE_ROT({vel_pct:+.1f}%,{repl_sp:.0f}%)'[:20]
    close_ok = _close_paper_trade_db(trade_id, token, exit_px_rot, close_detail)
    if close_ok:
        log(f'  [STALE-ROTATION] {token} trade #{trade_id} closed (stale)', 'PASS')
    else:
        log(f'  [STALE-ROTATION] DB close failed for trade #{trade_id} — will retry', 'FAIL')

    log(f'  [STALE-ROTATION] Replaced {token} → {best["token"]} ({best["direction"]}) '
        f'conf={best["confidence"]:.0f}% sp={best["speed_percentile"]:.0f}%', 'INFO')


# ─── Token Intel (simplified from combined-trading.py) ───────────────────────

def get_token_intel(token: str) -> dict:
    """
    Token intel: reads from momentum_cache, falls back to computing from price_history.
    Returns dict with rsi_14, macd_hist, atr_14, bb_position, slope_4h, regime_4h, trend.

    SINGLE SOURCE OF TRUTH since brain_auditor #104 (2026-10-23): this was a byte-copy of
    feature_recorder.get_token_intel and carried the same dead gate — momentum_cache.rsi_14
    is NULL in every row (4h_regime_scanner only writes slope_4h/regime_4h/trend), so the
    cache branch never fired and trades.entry_slope_4h/entry_regime_4h/entry_trend stayed
    NULL on 0/707 trades over 30d. Delegates now so the two copies cannot drift again.
    feature_recorder imports nothing from this module (it was extracted from here).
    """
    import os as _os
    import sys as _sys
    _here = _os.path.dirname(_os.path.abspath(__file__))
    if _here not in _sys.path:
        _sys.path.insert(0, _here)
    from feature_recorder import get_token_intel as _get_token_intel
    return _get_token_intel(token)


def _compute_intel_from_prices(token: str) -> dict:
    """Compute indicators from price_history and candles_5m."""
    import sqlite3
    from paths import STATIC_DB, CANDLES_DB

    result = {
        'rsi_14': None, 'macd_hist': None, 'atr_14': None,
        'bb_position': None, 'slope_4h': None, 'regime_4h': None, 'trend': None,
    }

    # Get 1m close prices
    try:
        with sqlite3.connect(STATIC_DB, timeout=5) as db:
            rows = db.execute(
                'SELECT price FROM price_history WHERE token=? ORDER BY timestamp DESC LIMIT 60',
                (token.upper(),)
            ).fetchall()
        prices = [r[0] for r in reversed(rows)] if rows else []
    except Exception:
        prices = []

    if len(prices) < 26:
        return result

    # RSI
    if len(prices) >= 15:
        changes = [prices[i] - prices[i-1] for i in range(1, len(prices))]
        gains = [c for c in changes[-14:] if c > 0]
        losses = [-c for c in changes[-14:] if c < 0]
        ag = sum(gains) / 14 if gains else 0
        al = sum(losses) / 14 if losses else 0
        result['rsi_14'] = round(100.0 if al == 0 else 100 - 100 / (1 + ag / al), 2)

    # MACD
    def _ema(vals, period):
        k = 2 / (period + 1)
        e = sum(vals[:period]) / period
        for v in vals[period:]:
            e = v * k + e * (1 - k)
        return e

    if len(prices) >= 35:
        ml = _ema(prices[-35:], 12) - _ema(prices[-35:], 26)
        mvs = []
        for i in range(26, len(prices) + 1):
            chunk = prices[max(0, i - 35):i]
            if len(chunk) >= 26:
                mvs.append(_ema(chunk, 12) - _ema(chunk, 26))
        if len(mvs) >= 9:
            sig = _ema(mvs, 9)
            result['macd_hist'] = round(ml - sig, 8)

    # BB position
    w = prices[-20:]
    mean = sum(w) / len(w)
    var = sum((p - mean) ** 2 for p in w) / len(w)
    std = var ** 0.5
    if std > 0:
        result['bb_position'] = round((prices[-1] - (mean - 2 * std)) / (4 * std), 4)

    # ATR from 5m candles
    try:
        with sqlite3.connect(CANDLES_DB, timeout=5) as db:
            rows = db.execute(
                'SELECT high, low, close FROM candles_5m WHERE token=? AND is_closed=1 ORDER BY ts DESC LIMIT 15',
                (token.upper(),)
            ).fetchall()
        if len(rows) >= 2:
            trs = []
            for i in range(1, len(rows)):
                h, l, c = rows[i-1]
                prev_c = rows[i][2]
                tr = max(h - l, abs(h - prev_c), abs(l - prev_c))
                trs.append(tr)
            result['atr_14'] = round(sum(trs[:14]) / min(len(trs), 14), 8) if trs else None
    except Exception:
        pass

    return result


# ─── Feature Logging (migrated from combined-trading.py) ──────────────────────

def record_entry_features(trade_id: int, token: str):
    """
    Record technical indicators at trade entry.
    Updates brain.trades with entry_rsi_14, entry_macd_hist, etc.

    DRIFT-E FIX 2026-10-10: entry_rsi_14 now prefers _signal_metadata.rsi_14
    (signal-time ground truth) over the price_history computation. The old path
    computed RSI from price_history snapshots at trade-open time, which drifted
    from signal-time RSI by 10-50 points (PURR stored 100.00 vs actual 68.71).
    """
    import json as _json

    intel = get_token_intel(token)

    # DRIFT-E FIX: prefer signal-time RSI from _signal_metadata over computed value
    # Uses a SEPARATE connection for the metadata read — the UPDATE below needs a fresh one.
    _meta_rsi = None
    _meta_conn = get_db_connection()
    if _meta_conn is not None:
        try:
            cur = _meta_conn.cursor()
            cur.execute("SELECT _signal_metadata FROM trades WHERE id = %s", (trade_id,))
            _meta_row = cur.fetchone()
            cur.close()
            if _meta_row and _meta_row[0]:
                _meta = _json.loads(_meta_row[0]) if isinstance(_meta_row[0], str) else _meta_row[0]
                _meta_rsi = _meta.get('rsi_14')
        except Exception as _meta_e:
            log(f'  Feature entry: {token} trade #{trade_id} metadata read failed: {_meta_e} — falling back to computed RSI', 'WARN')
        finally:
            try:
                _meta_conn.close()
            except:
                pass

    if _meta_rsi is not None:
        try:
            intel['rsi_14'] = float(_meta_rsi)
            log(f'  Feature entry: {token} trade #{trade_id} — using signal-time rsi={_meta_rsi} (DRIFT-E fix)')
        except (TypeError, ValueError):
            log(f'  Feature entry: {token} trade #{trade_id} metadata rsi_14={_meta_rsi!r} not numeric — using computed RSI', 'WARN')

    if not intel or not any(intel.values()):
        return False

    conn = get_db_connection()
    if conn is None:
        return False

    try:
        cur = conn.cursor()
        cur.execute("""
            UPDATE trades SET
                entry_rsi_14 = %s,
                entry_macd_hist = %s,
                entry_atr_14 = %s,
                entry_bb_position = %s,
                entry_slope_4h = %s,
                entry_regime_4h = %s,
                entry_trend = %s,
                features_recorded = TRUE,
                predicted_return = %s
            WHERE id = %s
        """, (
            intel.get('rsi_14'),
            intel.get('macd_hist'),
            intel.get('atr_14'),
            intel.get('bb_position'),
            intel.get('slope_4h'),
            intel.get('regime_4h'),
            intel.get('trend'),
            0.0,
            trade_id
        ))
        conn.commit()
        cur.close()
        conn.close()
        log(f'  Feature entry: {token} trade #{trade_id} — regime={intel.get("regime_4h")}, trend={intel.get("trend")}')
        return True
    except Exception as e:
        try:
            conn.rollback()
            conn.close()
        except:
            pass
        log(f'  record_entry_features error: {e}', 'FAIL')
        return False


def record_exit_features(trade_id: int, exit_price: float, exit_reason: str):
    """
    Record exit details and calculate actual vs predicted return.
    """
    conn = get_db_connection()
    if conn is None:
        return

    try:
        cur = conn.cursor()
        cur.execute("""
            SELECT entry_price, direction, entry_regime_4h, leverage
            FROM trades WHERE id = %s
        """, (trade_id,))
        row = cur.fetchone()

        if not row:
            conn.close()
            return

        entry_price, direction, regime, leverage = row
        if entry_price is None:
            conn.close()
            return
        entry_price = float(entry_price)
        leverage = float(leverage) if leverage else 10

        if direction == 'LONG':
            actual_return = ((exit_price - entry_price) / entry_price) * 100 * leverage
        else:
            actual_return = ((entry_price - exit_price) / entry_price) * 100 * leverage

        cur.execute("""
            UPDATE trades SET
                exit_reason = %s,
                actual_return = %s
            WHERE id = %s
        """, (exit_reason, round(actual_return, 4), trade_id))
        conn.commit()
        cur.close()
        conn.close()
        log(f'  Feature exit: trade #{trade_id} {exit_reason} actual_return={actual_return:.2f}% regime={regime}')
    except Exception as e:
        try:
            conn.rollback()
            conn.close()
        except:
            pass
        log(f'  record_exit_features error: {e}', 'FAIL')


# ─── Mirror Paper → HL (migrated from combined-trading.py) ────────────────────

def close_orphan_paper_trades(hl_pos, prices):
    """
    Handle paper trades that don't have corresponding HL position.
    If room exists on HL → mirror the paper trade (batched, single API call).
    If at max positions → close the paper trade.

    Quality filter: only sync top 5 paper trades by confidence.

    Rate-limit strategy:
      - Collect ALL eligible trades first
      - Call mirror_open_batch() ONCE for all of them
        → single /info price fetch (shared), single /exchange leverage cycle,
          single /exchange bulk orders call
      - Falls back to per-trade mirror_open() only on batch failure
    """
    conn = get_db_connection()
    if conn is None:
        return 0, 0

    try:
        conn.close()

        added_count = 0
        closed_count = 0

        # Count current HL positions (zscore-pump is fully separate, never counted here)
        hype_count = len([p for p in hl_pos.values() if float(p.get('size', 0)) != 0])

        # ── Paper=True path: mirror hot-set trades to HL (BATCHED) ────────────────
        conn2 = get_db_connection()
        cur2 = conn2.cursor()
        cur2.execute("""
            SELECT id, token, direction, entry_price, leverage, amount_usdt, signal,
                   _signal_metadata
            FROM trades
            WHERE status = 'open' AND paper = true AND exchange = 'Hyperliquid'
            AND (signal IS NULL OR signal NOT LIKE '%-hedge')
        """)
        all_paper_trades = cur2.fetchall()
        conn2.close()

        # Get copied trades state once
        copied_state = get_copied_trades()
        copied_ids = set(str(x) for x in copied_state.get('copied', []))

        # Pass 1: handle already-copied trades (verify HL registration)
        # ─────────────────────────────────────────────────────────────────────────
        for row in all_paper_trades:
            trade_id, token, direction, entry, lev, amount, trade_sig, trade_meta = row
            trade_id_str = str(trade_id)

            if trade_id_str not in copied_ids:
                continue  # Not copied yet — handled in Pass 2

            # Verify HL position still exists
            if token in hl_pos and float(hl_pos[token].get('size', 0)) != 0:
                log(f'  ✅ {token} verified on HL (copied trade #{trade_id})')
                continue

            # HL position not yet registered — wait before assuming missing.
            # Race: paper trade created, HL order submitted, but HL hasn't confirmed yet.
            # Retry up to 6 times with 5s delay = 30s total.
            registered = False
            for retry in range(6):
                time.sleep(5)
                try:
                    hl_pos_retry = _get_cached_hl_positions()
                    if token in hl_pos_retry and float(hl_pos_retry[token].get('size', 0)) != 0:
                        log(f'  ✅ {token} verified on HL after {retry+1} retries')
                        registered = True
                        break
                except Exception as e:
                    log(f'  ⚠️ Retry {retry+1} failed for {token}: {e}', 'WARN')
            if not registered:
                log(f'  ⚠️ {token} copied but no HL position after retries — closing paper', 'WARN')
                _close_paper_trade_db(trade_id, token, prices.get(token, entry), 'ORPHAN_PAPER')
                closed_count += 1
                try:
                    copied_state['copied'].remove(trade_id_str)
                    copied_state['closed'].append(trade_id_str)
                    save_copied_trades(copied_state)
                except:
                    pass

        # Pass 2: collect eligible NEW trades for batch mirroring
        # ─────────────────────────────────────────────────────────────────────────
        batch_eligible = []   # [(trade_id, token, direction, lev_int, curr_price)]

        for row in all_paper_trades:
            trade_id, token, direction, entry, lev, amount, trade_sig, trade_meta = row
            trade_id_str = str(trade_id)

            if trade_id_str in copied_ids:
                continue  # Already handled in Pass 1
            if token in hl_pos:
                continue  # Position exists, will be reconciled

            curr_price = prices.get(token) if prices else None
            if not curr_price:
                continue

            lev_int = int(lev) if lev else 10

            if hype_count >= MAX_HYPE_POSITIONS:
                log(f'  At max positions ({MAX_HYPE_POSITIONS}), closing paper: {token}', 'WARN')
                _close_paper_trade_db(trade_id, token, curr_price, 'MAX_POSITIONS')
                closed_count += 1
                continue

            # HOT-SET + blacklist checks (same logic as before)
            ht = hype_coin(token)
            try:
                conn_s = sqlite3.connect(RUNTIME_DB)
                cur_s = conn_s.cursor()
                cur_s.execute("SELECT 1 FROM signals WHERE token=? AND hot_cycle_count>=1 LIMIT 1", (ht,))
                in_hot = cur_s.fetchone() is not None
                conn_s.close()
            except Exception:
                in_hot = False
            # CEO 2026-10-30 Option D: central helper — jup_yolo_mirrored exempt
            # from SHORT_BLACKLIST only; trade.signal carries the source.
            from directional_block import is_directional_blocked
            blocked = is_directional_blocked(ht, direction, trade_sig)
            if not in_hot:
                log(f'  {token}: NOT in hot-set — paper only, live mirror blocked', 'WARN')
                # BUG FIX (2026-04-26): Do NOT increment hype_count here.
                # This trade never consumed an HL slot (it was closed before the batch
                # reservation step). Incrementing hype_count would overcount open slots,
                # causing legitimate trades to be rejected as "at max positions."
                # T1 EXACT MIRROR: don't rotate out a trade the pro still
                # holds just because it fell off the hotset — keep the paper
                # trade open, still no live mirror (no hot = no slot).
                _t1_nh = False
                try:
                    from trust_tiers import is_exact_mirror_trade as _nh_ixm
                    _t1_nh = _nh_ixm({'signal': trade_sig, '_signal_metadata': trade_meta})
                except Exception:
                    _t1_nh = False
                if _t1_nh:
                    log(f'  {token}: T1 exact mirror — NOT_HOTSET sweep skipped '
                        f'(hold while pro holds)', 'WARN')
                    continue
                _close_paper_trade_db(trade_id, token, curr_price, 'NOT_HOTSET')
                closed_count += 1
                continue
            if blocked:
                bl = 'SHORT_BLACKLIST' if direction.upper() == 'SHORT' else 'LONG_BLACKLIST'
                log(f'  {token}: on {bl} ({direction}) — closing paper trade', 'WARN')
                # BUG FIX (2026-04-26): Do NOT increment hype_count here.
                # Same reason as NOT_HOTSET: this trade never consumed an HL slot.
                _close_paper_trade_db(trade_id, token, curr_price, 'HOTSET_BLOCKED')
                closed_count += 1
                continue

            # DRY mode — log only, do NOT increment hype_count (nothing was actually placed)
            if DRY:
                log(f'  [DRY] Would mirror {token} {direction} @ {curr_price} x{lev_int}', 'WARN')
                added_count += 1  # report what would have been mirrored
                continue

            # Collect for batch
            batch_eligible.append((trade_id_str, ht, direction, lev_int, curr_price))
            hype_count += 1  # reserve HL slot — will be confirmed after batch executes

        # ── Batch mirror all eligible trades in ONE API call ─────────────────────
        if batch_eligible and is_live_trading_enabled():
            batch_info = [
                {"token": ht, "direction": dir_, "entry_price": px, "leverage": lev}
                for (tid, ht, dir_, lev, px) in batch_eligible
            ]
            # mirror_open_batch uses local prices dict (avoid per-token /info fetch)
            prices_for_batch = {ht: px for (_, ht, _, _, px) in batch_eligible}

            log(f'  BATCH: mirroring {len(batch_info)} trades to HL in single API call...', 'INFO')
            batch_result = mirror_open_batch(batch_info, prices=prices_for_batch)

            if batch_result.get('success') and batch_result.get('placed', 0) > 0:
                placed_tokens = []
                for r in batch_result.get('results', []):
                    if r.get('success'):
                        placed_tokens.append(r['token'])
                        # Mark signal as executed
                        try:
                            from signal_schema import mark_signal_executed
                            # Explicit reason: this is a long-running daemon, so the
                            # get_last_log_msg() fallback would capture a stale message
                            # from potentially minutes (and another token) ago.
                            mark_signal_executed(r['token'].upper(), r.get('side', '').upper(),
                                                 reason='hl-sync-guardian: batch-mirrored live copy trade')
                        except Exception:
                            pass
                log(f'  BATCH mirrored: {placed_tokens}', 'PASS')
                added_count += len(placed_tokens)
                # NOTE: hype_count already incremented per batch_eligible entry above (slot reservation)
                # Do NOT re-increment here — that would double-count

                # Update copied_state + persist
                for (trade_id_str, ht, direction, lev_int, curr_price) in batch_eligible:
                    if ht in placed_tokens:
                        copied_state['copied'].append(trade_id_str)
                save_copied_trades(copied_state)
            else:
                # Batch failed — fall back to per-trade mirror_open
                errors = batch_result.get('errors', [])
                log(f'  BATCH failed ({errors}), falling back to per-trade mirroring...', 'WARN')
                # Undo batch slot reservation — batch consumed no HL slots
                hype_count -= len(batch_eligible)
                for (trade_id_str, ht, direction, lev_int, curr_price) in batch_eligible:
                    try:
                        result = mirror_open(ht, direction, float(curr_price), leverage=lev_int)
                        if result.get('success'):
                            copied_state['copied'].append(trade_id_str)
                            fill_price = result.get('entry_price')
                            if fill_price and fill_price > 0:
                                # Write HL fill price back to DB (same pattern as the original per-trade path)
                                conn4 = get_db_connection()
                                if conn4:
                                    cur4 = conn4.cursor()
                                    try:
                                        # Peak re-anchor: this writeback rewrites entry_price,
                                        # so a brain-seeded peak must move with it or the delta
                                        # becomes a phantom favorable MFE (same class as
                                        # position_manager._reanchor_seed_peak — finding #1
                                        # of the 2026-10-26 bug_hunter audit).
                                        cur4.execute("""
                                            SELECT entry_price, highest_price, lowest_price
                                            FROM trades WHERE id=%s AND status='open'
                                        """, (int(trade_id_str),))
                                        _pk_row4 = cur4.fetchone()
                                        _pk_set, _pk_vals = '', []
                                        if _pk_row4 and _pk_row4[0] and float(_pk_row4[0]) > 0:
                                            try:
                                                from position_manager import _reanchor_seed_peak
                                                for _pk, _raw in (('highest_price', _pk_row4[1]),
                                                                  ('lowest_price', _pk_row4[2])):
                                                    _seed = float(_raw or 0)
                                                    _new = _reanchor_seed_peak(float(_pk_row4[0]),
                                                                               float(fill_price), _seed)
                                                    if _new:
                                                        _pk_set += f", {_pk} = %s"
                                                        _pk_vals.append(_new)
                                                        log(f'  🔁 {ht} peak re-anchor: {_pk} {_seed} → {_new} (mirror fill)')
                                            except Exception as _pk_err4:
                                                log(f'  ⚠️ {ht} peak re-anchor skipped: {_pk_err4}', 'WARN')
                                        cur4.execute(f"""
                                            UPDATE trades SET entry_price = %s, hl_entry_price = %s{_pk_set}
                                            WHERE id = %s AND status = 'open'
                                        """, [fill_price, fill_price] + _pk_vals + [int(trade_id_str)])
                                        conn4.commit()
                                    except Exception:
                                        pass
                                    cur4.close()
                                    conn4.close()
                            try:
                                from signal_schema import mark_signal_executed
                                # Explicit reason: long-running daemon — the
                                # get_last_log_msg() fallback would be stale here.
                                mark_signal_executed(ht.upper(), direction.upper(),
                                                     reason='hl-sync-guardian: mirrored live copy trade')
                            except Exception:
                                pass
                            hype_count += 1
                            added_count += 1
                        else:
                            log(f'  Mirror failed for {ht}: {result.get("message")}', 'WARN')
                    except Exception as me:
                        log(f'  Mirror error for {ht}: {me}', 'WARN')
                save_copied_trades(copied_state)

        # ── Paper=False path: place missing real trades on HL immediately ──
        # These trades were created with paper=False (live) but never reached HL.
        # Mirror them now. Skip if already in copied (guardian crashed after placing).
        conn3 = get_db_connection()
        cur3 = conn3.cursor()
        # FIX (2026-10-16): Add 5-minute grace period for newly created trades.
        # Manual trades via brain.py trade add are paper=false but HL position
        # may not appear immediately — LIVE-MISS was creating duplicates.
        # COALESCE: open_time has NO DEFAULT; NULL rows (cascade flips) would
        # be permanently exempt. Fall back to created_at which defaults to NOW().
        cur3.execute("""
            SELECT id, token, direction, entry_price, leverage, amount_usdt, stop_loss, target
            FROM trades
            WHERE status = 'open' AND paper = false AND exchange = 'Hyperliquid'
              AND COALESCE(open_time, created_at) < NOW() - INTERVAL '5 minutes'
        """)
        live_missing = cur3.fetchall()
        conn3.close()

        for row in live_missing:
            trade_id, token, direction, entry, lev, amount, sl, tp = row
            trade_id_str = str(trade_id)
            if token in hl_pos and float(hl_pos[token].get('size', 0)) != 0:
                continue  # On HL — reconciled by Step 3
            # FIX: Check if this token was recently closed on HL (profit_monster, guardian, TP/SL).
            # Without this, LIVE-MISS re-opens positions that were just intentionally closed,
            # overwriting the original entry price and losing the profit record.
            try:
                close_start_ms = int(time.time() * 1000) - 1800000  # last 30 min
                hl_exit_px, _ = _poll_hl_fills_for_close(token, close_start_ms)
                if hl_exit_px > 0:
                    log(f'  [LIVE-MISS] {token}: recently closed on HL (exit={hl_exit_px}) — NOT re-opening', 'WARN')
                    # Detect close reason by comparing exit price to SL/TP (same logic as paper-trade block)
                    close_reason = 'hl_recently_closed'
                    sl_f = float(sl) if sl else 0
                    tp_f = float(tp) if tp else 0
                    exit_f = float(hl_exit_px)
                    if sl_f > 0 and tp_f > 0:
                        if direction.upper() == 'LONG' and exit_f >= tp_f:
                            close_reason = 'HL_TP_CLOSED'
                        elif direction.upper() == 'LONG' and exit_f <= sl_f:
                            close_reason = 'HL_SL_CLOSED'
                        elif direction.upper() == 'SHORT' and exit_f <= tp_f:
                            close_reason = 'HL_TP_CLOSED'
                        elif direction.upper() == 'SHORT' and exit_f >= sl_f:
                            close_reason = 'HL_SL_CLOSED'
                        else:
                            close_reason = 'HL_CLOSED'
                    else:
                        close_reason = 'HL_CLOSED'
                    log(f'  [LIVE-MISS] {token} close reason: {close_reason} (exit={exit_f}, sl={sl_f}, tp={tp_f})', 'INFO')
                    # Close this stale DB trade
                    # FIX: Use _close_paper_trade_db for proper PnL computation.
                    # The old direct UPDATE skipped pnl_pct and pnl_usdt entirely.
                    try:
                        _CLOSED_HL_COINS.add(token.upper())
                        _close_paper_trade_db(trade_id, token, hl_exit_px, close_reason)
                        log(f'  [LIVE-MISS] Closed stale trade #{trade_id} {token}', 'PASS')
                    except Exception as close_err:
                        log(f'  [LIVE-MISS] Failed to close stale trade #{trade_id}: {close_err}', 'FAIL')
                    continue
            except Exception as fill_err:
                log(f'  [LIVE-MISS] Fill check failed for {token}: {fill_err} — proceeding with mirror', 'WARN')
            if hype_count >= MAX_HYPE_POSITIONS:
                log(f'  [LIVE-MISS] {token}: max positions — cannot mirror', 'WARN')
                continue
            if not is_live_trading_enabled():
                # FIX (2026-04-14): Live trading is off. Don't leave phantom paper trades —
                # delete them so they don't get closed as phantom HL_CLOSED later.
                try:
                    conn_del = get_db_connection()
                    cur_del = conn_del.cursor()
                    cur_del.execute(
                        "DELETE FROM trades WHERE id=%s AND paper=false AND status='open'",
                        (trade_id,))
                    conn_del.commit()
                    cur_del.close(); conn_del.close()
                    log(f'  [LIVE-MISS] Deleted phantom paper trade #{trade_id} ({token}) — live trading is OFF', 'WARN')
                except Exception as del_err:
                    log(f'  [LIVE-MISS] Failed to delete phantom trade #{trade_id}: {del_err}', 'WARN')
                continue
            curr_price = prices.get(token) if prices else None
            if not curr_price:
                log(f'  [LIVE-MISS] {token}: no price — cannot mirror', 'WARN')
                continue
            lev_int = int(lev) if lev else 10
            ht = hype_coin(token)
            try:
                result = mirror_open(ht, direction, float(curr_price), leverage=lev_int)
                if result and result.get('success'):
                    hype_count += 1
                    log(f'  [LIVE-MISS] Mirrored {token} {direction} @ {curr_price} → {result}', 'PASS')
                    try:
                        from signal_schema import mark_signal_executed
                        # Explicit reason: long-running daemon — the
                        # get_last_log_msg() fallback would be stale here.
                        mark_signal_executed(ht.upper(), direction.upper(),
                                             reason='hl-sync-guardian: LIVE-MISS mirrored open trade')
                        log(f'  [LIVE-MISS] Marked {ht} {direction} signal as executed in DB', 'PASS')
                    except Exception as sig_err:
                        log(f'  [LIVE-MISS] Failed to mark signal executed: {sig_err}', 'WARN')
                else:
                    msg = result.get('message', str(result)) if result else 'unknown'
                    log(f'  [LIVE-MISS] Mirror failed for {token}: {msg} — deleting phantom', 'WARN')
                    try:
                        conn_del = get_db_connection()
                        cur_del = conn_del.cursor()
                        cur_del.execute(
                            "DELETE FROM trades WHERE id=%s AND paper=false AND status='open'",
                            (trade_id,))
                        conn_del.commit()
                        cur_del.close(); conn_del.close()
                        log(f'  [LIVE-MISS] Deleted phantom paper trade #{trade_id} ({token})', 'WARN')
                    except Exception as del_err:
                        log(f'  [LIVE-MISS] Failed to delete phantom trade #{trade_id}: {del_err}', 'WARN')
            except Exception as me:
                log(f'  [LIVE-MISS] Mirror error for {token}: {me}', 'WARN')

        if added_count > 0 or closed_count > 0:
            log(f'  Paper→HL mirror: {added_count} added, {closed_count} closed')

        return added_count, closed_count

    except Exception as e:
        try:
            conn.rollback()
            conn.close()
        except:
            pass
        log(f'  close_orphan_paper_trades error: {e}', 'FAIL')
        return 0, 0


def _compute_mfe_mae(token, direction, entry_price, open_time, close_time):
    """Compute MFE (Maximum Favorable Excursion) and MAE (Maximum Adverse Excursion).
    
    For LONG: MFE = highest price reached, MAE = lowest price reached
    For SHORT: MFE = lowest price reached, MAE = highest price reached
    
    Returns (mfe_pct, mae_pct, mfe_price, mae_price) or (None, None, None, None) on error.
    """
    try:
        import sqlite3 as _sqlite3
        from paths import HERMES_DATA
        conn = _sqlite3.connect(os.path.join(HERMES_DATA, 'signals_hermes.db'), timeout=10)
        try:
            cur = conn.cursor()
            cur.execute("""
                SELECT timestamp, price FROM price_history 
                WHERE token = ? AND timestamp BETWEEN ? AND ?
                ORDER BY timestamp ASC
            """, (token.upper(), int(open_time.timestamp()), int(close_time.timestamp())))
            rows = cur.fetchall()
        finally:
            conn.close()
        
        if not rows:
            return None, None, None, None
        
        prices = [(ts, float(p)) for ts, p in rows]
        min_price = min(p for _, p in prices)
        max_price = max(p for _, p in prices)
        
        if direction.upper() == 'LONG':
            mfe_pct = (max_price - entry_price) / entry_price * 100
            mae_pct = abs(min_price - entry_price) / entry_price * 100  # always positive
            mfe_price = max_price
            mae_price = min_price
        else:  # SHORT
            mfe_pct = (entry_price - min_price) / entry_price * 100
            mae_pct = abs(max_price - entry_price) / entry_price * 100  # always positive
            mfe_price = min_price
            mae_price = max_price
        
        return mfe_pct, mae_pct, mfe_price, mae_price
    except Exception as e:
        log(f'  MFE/MAE computation failed for {token}: {e}', 'WARN')
        return None, None, None, None


def _close_paper_trade_db(trade_id, token, exit_price, reason):
    """Close a paper trade in the DB without touching HL. Idempotent — checks status='open'.
    Calculates pnl_usdt and pnl_pct from entry_price stored in DB.

    BUG-FIX B7: Kill switch — if token is in kill switch, skip the close.
    BUG-FIX B6: Standardized reason vocabulary:
        ORPHAN_PAPER   = paper has no HL position
        MAX_POSITIONS  = at max HL positions
        HOTSET_BLOCKED = token on hot-set blocklist
        NOT_HOTSET     = token not in hot-set (not mirrored)
        CUT_LOSER      = cut loser triggered
        STALE_ROTATION = stale rotation
        CASCADE_FLIP   = cascade flip
        MANUAL_CLOSE   = T manually closed via kill switch
    """
    # BUG-FIX B7: Kill switch check — skip if T manually closed this token
    # (checked BEFORE continuum exemption so T can manually close BTC)
    if _is_token_killed(token):
        log(f'  Kill switch: skipping close for {token} ({reason})', 'INFO')
        return
    # CONTINUUM EXEMPTION: Never close BTC trades managed by the continuum engine
    # BUT allow paper close when HL position is already gone (keeps DB in sync)
    if token.upper() == 'BTC' and reason not in ('HL_CLOSED', 'guardian_missing'):
        log(f'  ⛔ CONTINUUM: skipping paper close for {token} ({reason}) — continuum manages BTC', 'WARN')
        return
    if DRY:
        log(f'  [DRY] Would close paper trade #{trade_id} ({reason})', 'WARN')
        return
    if trade_id in _CLOSED_THIS_CYCLE:
        log(f'  Dedup: trade #{trade_id} already closed this cycle, skipping', 'WARN')
        return
    _CLOSED_THIS_CYCLE.add(trade_id)
    _save_closed_set()  # BUG-4: persist so crash/restart doesn't lose dedup

    conn = get_db_connection()
    if conn is None:
        return
    try:
        cur = conn.cursor()
        # Look up entry price, direction, amount, leverage, paper flag, and open_time for PnL calc
        cur.execute(
            "SELECT entry_price, direction, amount_usdt, leverage, paper, open_time, hl_notional_usdt, "
            "signal, confidence, entry_rsi_14, highest_price, lowest_price "
            "FROM trades WHERE id=%s AND status='open'",
            (trade_id,))
        row = cur.fetchone()
        if not row:
            log(f'  Dedup: trade #{trade_id} ({token}) already closed, skipping', 'WARN')
            cur.close(); conn.close()
            return

        (entry_price, direction, amount_usdt, leverage, is_paper, open_time, hl_notional_usdt,
         _signal_type, _confidence, _entry_rsi, _hp_raw, _lp_raw) = row

        # FIX (2026-04-05): Sanity-check entry_price against current market price.
        # If entry_price is <10% or >10x current market, the entry was corrupted (e.g.
        # add_orphan_trade swapped entry_price and amount_usdt, causing ep=~$10 for BTC).
        # This is separate from the PnL>1000% check which validates exit price via HL PnL.
        # When entry is corrupted, use current market price as entry to get a realistic close.
        try:
            curr_mkt = float(exit_price)  # exit_price is already validated as current mkt price
            ep_f = float(entry_price)
            if ep_f > 0 and curr_mkt > 0:
                ratio = ep_f / curr_mkt
                if ratio < 0.1 or ratio > 10:
                    log(f'  ⚠️ {token} entry_price {ep_f:.4f} is {ratio:.4f}x market price '
                        f'{curr_mkt:.4f} — corrupted (swap bug?). Using market price as entry.', 'WARN')
                    entry_price = curr_mkt
        except Exception as ep_err:
            log(f'  Entry price sanity check failed: {ep_err}', 'WARN')

        # BUG-25 fix: sanity-check exit price against entry + market price.
        # If exit price is >20% different from current market, something is wrong.
        # Reject the HL fill and fall back to current market price.
        # NOTE: prices not available in Step8 scope — removed inline check.
        # exit_price already validated by _get_hl_exit_price() caller.
        # Calculate PnL using centralized pnl_utils
        if not entry_price or not exit_price or exit_price <= 0:
            log(f'  Skipping trade #{trade_id} ({token}): missing entry/exit price', 'WARN')
            cur.close(); conn.close()
            return

        amount_usdt = float(amount_usdt or 50)
        leverage = float(leverage or 1)

        # ── Try HL ground truth first ───────────────────────────────────
        # Bug-O fix: skip HL fill fetch for paper-only trades (no HL position)
        hype_pnl_usdt = None
        if not is_paper:
            try:
                # FIX (2026-04-14): Use _get_fills_cached instead of direct get_trade_history
                # to consolidate API calls and respect rate limits.
                window_end = int(time.time() * 1000)
                window_start = window_end - 300_000
                fills = _get_fills_cached(token, window_start, window_end)
                token_fills = [f for f in fills if f['coin'].upper() == token.upper()]
                # BUG-FIX (2026-04-19): was filtering by side=='B' but HL fill data uses
                # side + dir together: LONG close = side='A' dir='Close Long' (side!='B').
                # SHORT close = side='B' dir='Close Short' (side=='B' happens to match).
                # Using side=='B' alone misses all LONG closes — same root cause as the
                # 2026-04-18 fix in hyperliquid_exchange.py (get_realized_pnl / mirror_get_exit_fill).
                # Fix: filter on dir field containing 'Close' to catch both LONG and SHORT closes.
                close_fills = [f for f in token_fills if 'Close' in str(f.get('dir', ''))]
                if close_fills:
                    hype_pnl_usdt = round(sum(f.get('closed_pnl', 0) or 0 for f in close_fills), 6)
                    log(f'  {token} HL realized_pnl: {hype_pnl_usdt:+.4f}')
            except Exception as hl_err:
                log(f'  {token} HL PnL fetch failed (using calc): {hl_err}', 'WARN')

        # Centralized PnL calculation via pnl_utils
        # calc_notional: use actual HL notional if recorded, else amount_usdt * leverage
        if hl_notional_usdt is not None:
            calc_notional = float(hl_notional_usdt)
        else:
            calc_notional = amount_usdt * leverage
        pnl_pct, pnl_usdt, _ = compute_close_pnl(float(entry_price), exit_price, direction, calc_notional, leverage)

        # Use HL ground truth if available
        if hype_pnl_usdt is not None and hype_pnl_usdt != 0:
            hype_pnl_pct = round(hype_pnl_usdt / calc_notional * 100, 4) if calc_notional else 0
            final_pnl_usdt = round(hype_pnl_usdt, 4)
            final_pnl_pct = hype_pnl_pct
        else:
            final_pnl_usdt = pnl_usdt
            final_pnl_pct = pnl_pct

        # FIX (2026-04-04): Sanity-check PnL before committing.
        # If exit price from cache is corrupted (>1000% or <-99%), reject the close
        # and fall back to a zero PnL close at entry price instead of corrupting DB.
        if abs(final_pnl_pct) > 1000:
            log(f'  ⚠️ {token} PnL {final_pnl_pct:+.2f}% suspicious — cache price may be corrupted. '
                f'Setting pnl=0 to prevent DB corruption. entry={entry_price} exit={exit_price}', 'WARN')
            final_pnl_usdt = 0.0
            final_pnl_pct = 0.0
            exit_price = entry_price  # close at entry = no loss/no win

        # Compute MFE/MAE from price history, with tracked-extremes fallback
        # P0 (2026-10-04): _compute_mfe_mae returns None when price_history has no
        # rows (common case). Fallback: compute from highest_price/lowest_price
        # maintained by trailing logic — direction-aware, same formulas as the
        # brain-DB backfill. MFE/MAE now get written on EVERY guardian close.
        from datetime import datetime, timezone
        _close_time = datetime.now(timezone.utc)
        mfe_pct, mae_pct, mfe_price, mae_price = _compute_mfe_mae(
            token, direction, float(entry_price), open_time, _close_time
        )
        try:
            _hp = float(_hp_raw or 0)
            _lp = float(_lp_raw or 0)
            _ep = float(entry_price or 0)
            if _ep > 0 and (mfe_pct is None or mae_pct is None):
                if str(direction).upper() == 'LONG':
                    if mfe_pct is None and _hp > 0:
                        mfe_pct = (_hp - _ep) / _ep * 100
                        mfe_price = _hp
                    if mae_pct is None and _lp > 0:
                        mae_pct = (_ep - _lp) / _ep * 100
                        mae_price = _lp
                else:  # SHORT
                    if mfe_pct is None and _lp > 0:
                        mfe_pct = (_ep - _lp) / _ep * 100
                        mfe_price = _lp
                    if mae_pct is None and _hp > 0:
                        mae_pct = (_hp - _ep) / _ep * 100
                        mae_price = _hp
        except Exception:
            pass  # non-fatal

        # Commit IMMEDIATELY to release row lock — prevents deadlocks with position_manager
        # P0 (2026-10-04): exit_reason column widened to TEXT — no more [:20] truncation
        cur.execute("""
            UPDATE trades SET status = 'closed', exit_price = %s,
                pnl_pct = %s, pnl_usdt = %s,
                fees = COALESCE(fees, %s),
                close_time = NOW(), close_reason = %s, exit_reason = %s,
                is_guardian_close = TRUE, guardian_closed = TRUE, guardian_reason = %s,
                hype_realized_pnl_usdt = %s, hype_realized_pnl_pct = %s,
                mfe_pct = %s, mae_pct = %s, mfe_price = %s, mae_price = %s,
                trade_duration = EXTRACT(EPOCH FROM (NOW() - open_time))
            WHERE id = %s AND status = 'open'
        """, (exit_price, final_pnl_pct, final_pnl_usdt,
              fee_blob(fee_notional(hl_notional_usdt, amount_usdt), final_pnl_usdt),
              reason, reason, reason,
              hype_pnl_usdt, final_pnl_pct if hype_pnl_usdt is not None else None,
              mfe_pct, mae_pct, mfe_price, mae_price,
              trade_id))
        if cur.rowcount == 0:
            log(f'  Dedup: trade #{trade_id} ({token}) already closed, skipping', 'WARN')
            conn.rollback()
        else:
            conn.commit()  # release row lock immediately
            log(f'  Closed paper trade #{trade_id} ({reason}): {token} @ {exit_price} '
                f'pnl={final_pnl_pct:+.4f}% ({final_pnl_usdt:+.2f})', 'PASS')
            # ── Loss cooldown: record if this was a losing trade ──────────────────
            if final_pnl_usdt < 0:
                _record_loss_cooldown(token, direction)
            # FIX (2026-04-01): Clear reconciled state so token can be re-reconciled on next open.
            _clear_reconciled_token(token)
            # ── P0 (2026-10-04): signal_outcomes write — was MISSING on ALL guardian ──
            # exit paths (hard_sl, trail_sl, hard_tp, HL_CLOSED, ORPHAN_PAPER,
            # PHANTOM_CLOSE, CUT_LOSER…). 54/217 closes in the prior 7 days had no
            # outcome row. Single funnel: every guardian close passes through here.
            try:
                from signal_schema import record_signal_outcome as _rso, rsi_band_label as _rsi_band
                _rso(
                    token=token,
                    direction=direction,
                    pnl_pct=round(float(final_pnl_pct or 0), 4),
                    pnl_usdt=round(float(final_pnl_usdt or 0), 4),
                    signal_type=_signal_type or 'unknown',
                    confidence=float(_confidence) if _confidence is not None else None,
                    trade_id=trade_id,
                    exit_reason=reason,
                    mfe_pct=mfe_pct,
                    mae_pct=mae_pct,
                    entry_rsi_band=_rsi_band(_entry_rsi),
                )
            except Exception as _rso_err:
                log(f'  Signal outcome record error (non-fatal): {_rso_err}', 'WARN')
        cur.close()
        conn.close()
    except Exception as e:
        try:
            conn.rollback()
            conn.close()
        except:
            pass
        log(f'  _close_paper_trade_db error: {e}', 'FAIL')


def _close_orphan_paper_trade_by_id(trade_id, token, direction, entry_px, lev, reason, amount_usdt_override=None):
    """
    Close a specific orphan paper trade by ID using actual HL fill data.
    Looks up the HL exit price + realized PnL, then updates the trade and
    records signal_outcomes + self-correction (flip+penalty on loss).

    amount_usdt_override: optional float — if provided, use this instead of
    DB lookup. Allows guardian to pass actual HL notional (sz × entry_px)
    computed at orphan-close time before DB INSERT creates the record.
    """
    # CONTINUUM EXEMPTION: Never close BTC trades managed by the continuum engine
    # (orphan closes carved out — see _btc_continuum_exempt)
    if _btc_continuum_exempt(token, reason):
        log(f'  ⛔ CONTINUUM: skipping orphan close for {token} ({reason}) — continuum manages BTC', 'WARN')
        return False
    if DRY:
        log(f'  [DRY] Would _close_orphan_paper_trade_by_id #{trade_id} ({reason})', 'WARN')
        return True  # DRY mode: treat as success (no marker to leak)

    from hyperliquid_exchange import get_trade_history
    import time as _time

    # BUG-16 fix: look back 300s (was 120s) — guardian sleeps 6s after HL close,
    # but HL fills can take up to 5 min to appear in user_fills_by_time.
    close_start_ms = int(_time.time() * 1000) - 300000
    hl_exit_px, realized_pnl = _poll_hl_fills_for_close(token, close_start_ms)

    if hl_exit_px == 0.0:
        log(f'  No HL fill for {token} trade #{trade_id}, will retry next cycle', 'WARN')
        return False  # FAILED: marker must stay so decider_run keeps blocking

    # Look up amount_usdt and leverage from DB (don't use hardcoded 20.0)
    # amount_usdt_override: HL notional passed from guardian at orphan-close time
    # (computed as abs(sz × entry_px) from the actual HL position data).
    # This replaces the DB lookup with the true HL notional, fixing PnL inflation.
    #
    # FIX (2026-06-12): Removed `lev = 1` that shadowed the function parameter.
    # When amount_usdt_override is provided (orphan path), the passed-in `lev` is correct
    # (int(lev) from hl_pos). When override is None, DB lookup provides it.
    conn_lookup = get_db_connection()
    amount_usdt = 50.0
    # lev retains its passed-in value from the function parameter.
    # Only override from DB when amount_usdt_override is None.
    if amount_usdt_override is not None:
        amount_usdt = float(amount_usdt_override)
        log(f'  [_close_orphan_paper_trade_by_id] PnL TIER-2: using HL_notional_override=${amount_usdt:.2f} '
            f'(trade_id={trade_id}, reason={reason})', 'INFO')
    elif conn_lookup:
        try:
            cl = conn_lookup.cursor()
            cl.execute("SELECT amount_usdt, leverage FROM trades WHERE id=%s", (trade_id,))
            row = cl.fetchone()
            if row:
                amount_usdt = float(row[0] or 50)
                lev = float(row[1] or 1)
            cl.close()
        except:
            pass
        finally:
            conn_lookup.close()

    # Calculate PnL — prefer HL realized_pnl, fall back to price-based calc
    # calc_notional: use HL notional if override provided, else amount_usdt * leverage
    if amount_usdt_override is not None:
        calc_notional_orphan = float(amount_usdt_override)
    else:
        calc_notional_orphan = amount_usdt * lev
    if realized_pnl is not None and realized_pnl != 0:
        computed_pnl_pct = round(realized_pnl / calc_notional_orphan * 100, 4) if calc_notional_orphan else 0
        computed_pnl_usdt = round(realized_pnl, 4)
    else:
        # Fallback: price-based calculation
        if direction.upper() == 'SHORT':
            computed_pnl_pct = round((entry_px - hl_exit_px) / entry_px * 100, 4)
        else:
            computed_pnl_pct = round((hl_exit_px - entry_px) / entry_px * 100, 4)
        computed_pnl_pct = round(computed_pnl_pct * lev, 4)  # leveraged
        computed_pnl_usdt = round(computed_pnl_pct / 100 * calc_notional_orphan, 4)

    is_win = float(computed_pnl_pct or 0) > 0

    # ── P0 (2026-10-04): MFE/MAE + learning fields for this close ─────────────
    _orphan_mfe, _orphan_mae, _orphan_mfe_px, _orphan_mae_px = None, None, None, None
    _orphan_signal, _orphan_conf, _orphan_rsi = None, None, None
    try:
        _conn_m = get_db_connection()
        if _conn_m is not None:
            try:
                _cur_m = _conn_m.cursor()
                _cur_m.execute(
                    "SELECT signal, confidence, entry_rsi_14, highest_price, lowest_price, open_time "
                    "FROM trades WHERE id=%s", (trade_id,))
                _rm = _cur_m.fetchone()
                _cur_m.close()
                if _rm:
                    _orphan_signal, _orphan_conf, _orphan_rsi = _rm[0], _rm[1], _rm[2]
                    _ohp = float(_rm[3] or 0)
                    _olp = float(_rm[4] or 0)
                    _oep = float(entry_px or 0)
                    _otm = _rm[5]
                    if _oep > 0 and _otm is not None:
                        try:
                            from datetime import datetime as _dtm, timezone as _tzm
                            _oct = _dtm.now(_tzm.utc)
                            _orphan_mfe, _orphan_mae, _orphan_mfe_px, _orphan_mae_px = _compute_mfe_mae(
                                token, direction, _oep, _otm, _oct)
                        except Exception:
                            pass
                    if _oep > 0 and (_orphan_mfe is None or _orphan_mae is None):
                        if str(direction).upper() == 'LONG':
                            if _orphan_mfe is None and _ohp > 0:
                                _orphan_mfe = (_ohp - _oep) / _oep * 100
                                _orphan_mfe_px = _ohp
                            if _orphan_mae is None and _olp > 0:
                                _orphan_mae = (_oep - _olp) / _oep * 100
                                _orphan_mae_px = _olp
                        else:  # SHORT
                            if _orphan_mfe is None and _olp > 0:
                                _orphan_mfe = (_oep - _olp) / _oep * 100
                                _orphan_mfe_px = _olp
                            if _orphan_mae is None and _ohp > 0:
                                _orphan_mae = (_ohp - _oep) / _oep * 100
                                _orphan_mae_px = _ohp
            finally:
                _conn_m.close()
    except Exception:
        pass  # non-fatal — learning fields must never block an orphan close

    # ── Position closed event log ───────────────────────────────────────────────
    try:
        log_event(EVENT_POSITION_CLOSED, {'token': token, 'close_reason': reason})
    except Exception:
        pass

    conn = get_db_connection()
    if conn is None:
        return False  # FAILED: DB unavailable, keep marker

    close_success = False
    try:
        cur = conn.cursor()
        # P0 (2026-10-04): exit_reason column widened to TEXT — no [:20] truncation
        cur.execute("""
            UPDATE trades SET status='closed', exit_price=%s,
                pnl_pct=%s, pnl_usdt=%s,
                fees = COALESCE(fees, %s),
                close_time=NOW(), close_reason=%s, exit_reason=%s,
                last_updated=NOW(), updated_at=NOW(),
                is_guardian_close=TRUE, guardian_closed=TRUE, guardian_reason=%s,
                hype_realized_pnl_usdt=%s, hype_realized_pnl_pct=%s,
                mfe_pct=%s, mae_pct=%s, mfe_price=%s, mae_price=%s,
                trade_duration = EXTRACT(EPOCH FROM (NOW() - open_time))
            WHERE id=%s AND status='open'
        """, (hl_exit_px, computed_pnl_pct, computed_pnl_usdt,
              # BUG-099 residue (2026-11-22): fee base = HL notional override
              # else amount_usdt — never amount*leverage (calc_notional_orphan).
              fee_blob(fee_notional(amount_usdt_override, amount_usdt), computed_pnl_usdt),
              reason, reason, reason,
              realized_pnl if realized_pnl else None,
              computed_pnl_pct if realized_pnl else None,
              _orphan_mfe, _orphan_mae, _orphan_mfe_px, _orphan_mae_px,
              trade_id))
        if cur.rowcount == 0:
            log(f'  Dedup: orphan trade #{trade_id} ({token}) already closed, skipping', 'WARN')
            conn.rollback()
            close_success = True  # Already closed is OK — not a failure
        else:
            conn.commit()
            log(f'  Closed orphan trade #{trade_id}: {token} {direction} exit={hl_exit_px:.6f} '
                f'pnl={computed_pnl_pct:+.4f}% {"WIN" if is_win else "LOSS"}', 'PASS')
            if not is_win:
                _record_loss_cooldown(token, direction)
            _clear_reconciled_token(token)  # must be inside success path before return
            close_success = True
            # ── P0 (2026-10-04): signal_outcomes write — was MISSING on orphan closes ──
            try:
                from signal_schema import record_signal_outcome as _rso, rsi_band_label as _rsi_band
                _rso(
                    token=token,
                    direction=direction,
                    pnl_pct=round(float(computed_pnl_pct or 0), 4),
                    pnl_usdt=round(float(computed_pnl_usdt or 0), 4),
                    signal_type=_orphan_signal or 'unknown',
                    confidence=float(_orphan_conf) if _orphan_conf is not None else None,
                    trade_id=trade_id,
                    exit_reason=reason,
                    mfe_pct=_orphan_mfe,
                    mae_pct=_orphan_mae,
                    entry_rsi_band=_rsi_band(_orphan_rsi),
                )
            except Exception as _rso_err:
                log(f'  Signal outcome record error (non-fatal): {_rso_err}', 'WARN')
        cur.close()
        conn.close()

    except Exception as e:
        try:
            conn.rollback()
            conn.close()
        except:
            pass
        log(f'  _close_orphan_paper_trade_by_id error: {e}', 'FAIL')
        return False  # FAILED: exception, keep marker

    # NOTE: _clear_reconciled_token is called INSIDE the try block above
    # (after successful conn.commit) to ensure it's actually executed.
    return close_success  # True=success (close recorded, marker can be cleared)


def _record_trade_outcome(token, direction, pnl_pct, pnl_usdt, trade_id):
    """
    Record trade outcome to signal_outcomes + self-correct on loss.

    P0 fix (2026-10-07): this path previously INSERTed without learning columns
    (signal_type='unknown', no mfe/exit_reason). Prefer the P0 funnel in
    _close_paper_trade_db / _close_orphan_paper_trade_by_id. If this stub is
    wired, it looks up PG and routes through signal_schema so cells_st/TVS
    get exit_reason + mfe.
    """
    is_win = float(pnl_pct or 0) > 0

    # ── Record to signal_outcomes via signal_schema (learning columns) ──────
    try:
        from signal_schema import record_signal_outcome as _rso, rsi_band_label as _rsi_band
        signal_type, confidence, exit_reason, mfe, mae, rsi = None, None, None, None, None, None
        try:
            import psycopg2 as _pg2
            from _secrets import BRAIN_DB_DICT as _bdb
            with _pg2.connect(**_bdb) as _conn:
                _cur = _conn.cursor()
                _cur.execute(
                    """
                    SELECT signal, confidence, exit_reason, mfe_pct, mae_pct, entry_rsi_14
                    FROM trades WHERE id=%s
                    """,
                    (trade_id,),
                )
                _row = _cur.fetchone()
                if _row:
                    signal_type, confidence, exit_reason, mfe, mae, rsi = _row
        except Exception:
            pass  # fall through with Nones — signal_schema still records the row
        _rso(
            token=token,
            direction=direction,
            pnl_pct=float(pnl_pct or 0),
            pnl_usdt=float(pnl_usdt or 0),
            signal_type=signal_type or 'unknown',
            confidence=float(confidence) if confidence is not None else None,
            trade_id=trade_id,
            exit_reason=exit_reason,
            mfe_pct=mfe,
            mae_pct=mae,
            entry_rsi_band=_rsi_band(rsi),
        )
        log(f'  Signal outcome: {token} {direction} -> {"WIN" if is_win else "LOSS"} '
            f'(pnl={pnl_pct:+.4f}%)', 'PASS')
    except Exception as sig_err:
        log(f'  Signal outcome record error: {sig_err}', 'WARN')

    # ── Self-correction on loss ───────────────────────────────────────────
    if not is_win:
        # Block re-entry in the SAME direction that just lost (prevents revenge trading).
        # CASCADE_FLIP handles the flip decision in position_manager — not here.
        _record_loss_cooldown(token, direction)
        log(f'  COOLDOWN: {token} {direction} blocked after loss', 'INFO')

        # Record penalty to trade_patterns via UPSERT (incrementing sample_count each time)
        try:
            import psycopg2 as _pg2
            conn_b = _pg2.connect(**BRAIN_DB_DICT)
            cur_b = conn_b.cursor()
            # Look up original signal confidence to compute penalty
            cur_b.execute("""
                SELECT signal, confidence FROM trades
                WHERE token=%s AND direction=%s AND server='Hermes'
                ORDER BY id DESC LIMIT 1
            """, (token.upper(), direction.upper()))
            row = cur_b.fetchone()
            cur_b.close()
            conf = float(row[1] or 50) if row else 50
            penalty = min(15, conf * 0.3)
            # psycopg2 JSONB accepts Python dict directly — no json.dumps() needed.
            # ON CONFLICT (token, side, regime, pattern_name): increments sample_count.
            # Also upserts adjustment so the latest penalty is always stored.
            cur_b2 = conn_b.cursor()
            cur_b2.execute("""
                INSERT INTO trade_patterns
                    (token, side, regime, pattern_name, confidence, adjustment, sample_count)
                VALUES (UPPER(%s), UPPER(%s), 'unknown', 'wrong_direction_signal',
                        0.5, (%s), 1)
                ON CONFLICT (token, side, regime, pattern_name)
                DO UPDATE SET
                    confidence = GREATEST(trade_patterns.confidence, EXCLUDED.confidence),
                    adjustment = EXCLUDED.adjustment,
                    sample_count = trade_patterns.sample_count + 1,
                    last_seen = NOW()
            """, (token.upper(), direction.upper(),
                  _pg2.extras.Json({'confidence_adj': -penalty, 'sl_mult': 0.9})))
            conn_b.commit()
            cur_b2.close()
            conn_b.close()
            log(f'  PENALTY: {token} {direction} future signals -{penalty:.1f}pts '
                f'(conf {conf:.0f}->{max(0,conf-penalty):.0f})', 'INFO')
        except Exception as pen_err:
            log(f'  Penalty record error: {pen_err}', 'WARN')


# ─── Main Sync Cycle ──────────────────────────────────────────────────────────

def _sweep_blocklist_trades(prices):
    """
    Step 9 (2026-04-05): Sweep all open paper trades and close any on SHORT or LONG blacklist.
    This is the last line of defense against external systems writing blocklisted tokens.
    Only closes paper=true trades — live trades get real HL fill data.
    """
    if DRY:
        log('[DRY] _sweep_blocklist_trades: would check all open paper trades against SHORT/LONG blacklist')
        return 0

    conn = get_db_connection()
    if conn is None:
        return 0

    closed = 0
    try:
        cur = conn.cursor()
        cur.execute("""
            SELECT id, token, direction, entry_price, leverage, signal
            FROM trades
            WHERE status = 'open'
              AND paper = TRUE
              AND exchange = 'Hyperliquid'
              AND (signal IS NULL OR signal NOT LIKE '%-hedge')
        """)
        for (trade_id, token, direction, entry_px, lev, trade_sig) in cur.fetchall():
            ht = token.upper()
            # CEO 2026-10-30 Option D: central helper with source
            from directional_block import is_directional_blocked
            if not is_directional_blocked(ht, direction, trade_sig):
                continue
            blocked_short = direction.upper() == 'SHORT' and ht in SHORT_BLACKLIST
            blocked_long = direction.upper() == 'LONG' and ht in LONG_BLACKLIST

            # Determine direction-appropriate close reason
            reason = 'HOTSET_BLOCKED_S' if blocked_short else 'HOTSET_BLOCKED_L'
            exit_price = prices.get(ht) or prices.get(token) or entry_px or 0

            trade_id_str = str(trade_id)
            if trade_id_str in _CLOSED_THIS_CYCLE:
                continue

            _close_paper_trade_db(trade_id, token, exit_price, reason)
            _CLOSED_THIS_CYCLE.add(trade_id_str)
            _save_closed_set()
            closed += 1
            log(f'  [BLOCKLIST SWEEP] {token} {direction} (#{trade_id}) — closed: {reason}', 'WARN')

        cur.close()
        conn.close()
    except Exception as e:
        log(f'_sweep_blocklist_trades error: {e}', 'FAIL')
        try:
            cur.close()
            conn.close()
        except:
            pass

    return closed


# ─── TP/SL Reconciliation ────────────────────────────────────────────────────

# Per-token cooldown: prevents the guardian from hammering HL with TP/SL updates
# Key = token.upper(), Value = Unix timestamp of last TP/SL reconcile
_TPSL_RECONCILE_COOLDOWN = {}   # module-level, persists across sync cycles
_TPSL_COOLDOWN_SEC = 30          # 30-second cooldown per token


# ── Self-close helpers (UNPROTECTABLE coins) ───────────────────────────────────

def _ensure_self_close_table():
    """Create tpsl_self_close table if it doesn't exist."""
    conn = get_db_connection()
    cur = conn.cursor()
    cur.execute(f"""
        CREATE TABLE IF NOT EXISTS {SELF_CLOSE_TABLE} (
            id SERIAL PRIMARY KEY,
            coin VARCHAR(16) NOT NULL,
            direction VARCHAR(8) NOT NULL,
            size REAL NOT NULL,
            entry_px REAL NOT NULL,
            sl_price REAL NOT NULL,
            tp_price REAL NOT NULL,
            created_at TIMESTAMP DEFAULT NOW(),
            updated_at TIMESTAMP DEFAULT NOW(),
            last_checked_at TIMESTAMP,
            triggered_at TIMESTAMP,
            close_result JSONB,
            UNIQUE(coin)
        )
    """)
    conn.commit()
    cur.close()
    conn.close()


def _upsert_self_close(coin: str, direction: str, size: float,
                        entry_px: float, sl_price: float, tp_price: float):
    """Store or update SL/TP for an unprotectable coin."""
    conn = get_db_connection()
    if not conn:
        return
    try:
        cur = conn.cursor()
        cur.execute(f"""
            INSERT INTO {SELF_CLOSE_TABLE} (coin, direction, size, entry_px, sl_price, tp_price, updated_at)
            VALUES (%s, %s, %s, %s, %s, %s, NOW())
            ON CONFLICT (coin) DO UPDATE SET
                direction = EXCLUDED.direction,
                size = EXCLUDED.size,
                entry_px = EXCLUDED.entry_px,
                sl_price = EXCLUDED.sl_price,
                tp_price = EXCLUDED.tp_price,
                updated_at = NOW(),
                last_checked_at = NOW()
        """, (coin.upper(), direction.upper(), abs(float(size)),
              float(entry_px), float(sl_price), float(tp_price)))
        conn.commit()
    except Exception as e:
        log(f'  [SELF-CLOSE] DB upsert failed for {coin}: {e}', 'WARN')
    finally:
        try:
            cur.close()
        except Exception:
            pass
        conn.close()


def _get_all_self_close_records() -> list:
    """Load all self-close TP/SL records from DB."""
    conn = get_db_connection()
    if not conn:
        return []
    try:
        cur = conn.cursor()
        cur.execute(f"SELECT coin, direction, size, entry_px, sl_price, tp_price FROM {SELF_CLOSE_TABLE}")
        rows = cur.fetchall()
        return [{'coin': r[0], 'direction': r[1], 'size': r[2],
                 'entry_px': r[3], 'sl_price': r[4], 'tp_price': r[5]} for r in rows]
    except Exception as e:
        log(f'  [SELF-CLOSE] Failed to load records: {e}', 'WARN')
        return []
    finally:
        conn.close()


def _mark_self_close_triggered(coin: str, result: dict):
    """Record that self-close was triggered."""
    conn = get_db_connection()
    if not conn:
        return
    try:
        cur = conn.cursor()
        cur.execute(f"""
            UPDATE {SELF_CLOSE_TABLE}
            SET triggered_at = NOW(), close_result = %s, last_checked_at = NOW()
            WHERE coin = %s
        """, (json.dumps(result), coin.upper()))
        conn.commit()
    except Exception as e:
        log(f'  [SELF-CLOSE] Failed to mark triggered for {coin}: {e}', 'WARN')
    finally:
        conn.close()


# ── Breach detector (Step 11 — handles both normal + unprotectable coins) ───────

def _check_and_close_breached_trades(hl_pos: dict, prices: dict, db_trades: list) -> int:
    """
    Step 11 (2026-04-08): Plan B breach detector — fires when HL TP/SL placement fails.
    Also handles UNPROTECTABLE coins (AAVE/MORPHO/etc) that can't have HL TP/SL orders.
    Merged from self_close_watcher.py (2026-04-23).

    For each open HL position with a DB trade:
      - Checks if current price has crossed the DB stop_loss (SL breach) OR target (TP breach)
      - LONG: breached if curr < SL  OR curr > TP
      - SHORT: breached if curr > SL OR curr < TP
      - If breached → fires close_position_hl (market close on HL) + closes DB trade

    Returns count of positions closed due to breach.

    This is the fallback when HL trigger orders are rejected (PENDLE/MET) or as redundant
    safety net even when HL TP/SL exists (guardian catches breaches in ~60s vs HL's instant trigger).
    """
    if DRY:
        log('[DRY] _check_and_close_breached_trades: would check and close breached trades', 'WARN')
        return 0

    breach_closed = 0

    # ── UNPROTECTABLE coins: check self-close table ─────────────────────────────
    # These coins cannot have HL TP/SL orders placed. We maintain our own tpsl_self_close
    # table and check price breaches locally (same logic as former self_close_watcher.py).
    _ensure_self_close_table()

    # Get open HL positions for unprotectable coins
    unprot_hl_pos = {
        coin.upper(): data for coin, data in hl_pos.items()
        if coin.upper() in UNPROTECTABLE_COINS and float(data.get('size', 0)) != 0
    }

    if unprot_hl_pos:
        for coin, pos_data in unprot_hl_pos.items():
            if coin in _CLOSED_HL_COINS:
                continue
            sz = float(pos_data.get('size', 0))
            entry_px = float(pos_data.get('entry_px', 0))
            direction = pos_data.get('direction', 'LONG')
            sz = abs(sz)
            if entry_px == 0 or sz == 0:
                continue
            curr = prices.get(coin, 0)
            if curr == 0:
                continue

            # ── Refresh TP/SL FIRST, then breach check ─────────────────────────────
            # FIX (2026-07-20): Previously the breach check ran BEFORE the refresh,
            # using stale sl_price from DB (e.g. AAVE sl=97.99 from Apr-28 when AAVE
            # was ~$98, causing false guardian_sl when new trade opened at $90).
            # Now: compute fresh SL/TP based on current price, upsert to DB, THEN
            # check breach against the fresh values.
            from atr_cache import get_atr
            real_atr = get_atr(coin, interval='1h')
            if real_atr is not None and curr > 0:
                atr_pct = real_atr / curr
            else:
                atr_pct = ATR_PCT_FALLBACK
            k = ATR_K_NORMAL_VOL
            k_tp = k * ATR_TP_K_MULT
            # Guardian SL: 1.0-2.0% from current (wider than position_manager's 0.4%)
            # This is the last-resort safety net — should NOT trigger on normal pullbacks
            _GUARDIAN_SL_MIN = 0.010  # 1.0% minimum
            _GUARDIAN_SL_MAX = 0.020  # 2.0% maximum
            sl_pct = max(_GUARDIAN_SL_MIN, min(_GUARDIAN_SL_MAX, k * atr_pct))
            tp_pct = max(ATR_TP_MIN, min(ATR_TP_MAX, k_tp * atr_pct))
            if direction == 'LONG':
                fresh_sl = curr * (1 - sl_pct)
                fresh_tp = curr * (1 + tp_pct)
            else:
                fresh_sl = curr * (1 + sl_pct)
                fresh_tp = curr * (1 - tp_pct)
            # ── STOP-TIGHTEN (exec-time node, Lane-2 rule) ──────────────────────
            # Self-close ATR SL RE-PLACEMENT for unprotectable coins — guardian
            # is the LIVE successor of the deprecated self_close_watcher (merged
            # 2026-04-23), i.e. the real scw_open node. Clamp check runs at the
            # exact upsert point, every cycle, against HL entry (registry: % of
            # price from ENTRY). Source is unknown at this layer (HL-keyed by
            # coin), so it is resolved from the open trade ONLY when the clamp
            # could apply (distance > cap AND loss side) — no query otherwise.
            # ENFORCE=True since 2026-11-04 (CEO T-override, consult 20261104):
            # the helper returns the CLAMPED fresh_sl when the cap binds and
            # _upsert_self_close stores it; ENFORCE=False => log-only, stores
            # exactly what it stored before (inert).
            # ⚠ GUARDIAN RESTART REQUIRED on every constants change: the daemon
            # binds STOP_TIGHTEN_* at IMPORT TIME (sys.modules cached for the life
            # of the process), so without a service restart this node silently
            # stays on the old cap/flag while decider/position_manager (fresh
            # subprocess each pipeline minute) already enforce. Reported to the
            # parent on 2026-11-04 for exactly that reason.
            # Guarded: lookup/hook failure never blocks placement or breach check.
            try:
                from hermes_constants import STOP_TIGHTEN_MAX_PRICE_PCT as _st_cap
                _st_dist = abs(fresh_sl - entry_px) / entry_px * 100.0 if entry_px > 0 else 0.0
                _st_dir = (direction or '').upper()   # mirror the helper's normalization
                _st_loss_side = ((_st_dir == 'LONG' and fresh_sl < entry_px)
                                 or (_st_dir == 'SHORT' and fresh_sl > entry_px))
                if _st_dist > _st_cap and _st_loss_side:
                    _st_conn = None
                    _st_cur = None
                    try:
                        _st_conn = get_db_connection()
                        _st_cur = _st_conn.cursor()
                        _st_cur.execute(
                            "SELECT id, signal, stop_loss FROM trades "
                            "WHERE token=%s AND status='open' "
                            "AND (signal IS NULL OR signal NOT LIKE '%%-hedge') "
                            "ORDER BY id DESC LIMIT 1", (coin.upper(),))
                        _st_row = _st_cur.fetchone()
                    finally:
                        for _st_obj in (_st_cur, _st_conn):
                            try:
                                if _st_obj:
                                    _st_obj.close()
                            except Exception:
                                pass
                    if _st_row and _st_row[1]:
                        from tpsl_utils import stop_tighten_sl as _st_hook
                        # bug_hunter L1: pass the real current SL (was hardcoded
                        # 0.0 -> payload dist_current always None / sl_cur=none)
                        try:
                            _st_cur_sl = float(_st_row[2]) if _st_row[2] else 0.0
                        except (TypeError, ValueError):
                            _st_cur_sl = 0.0
                        fresh_sl, _st_payload = _st_hook(
                            _st_row[1], entry_px, fresh_sl, current_sl=_st_cur_sl,
                            token=coin, direction=direction,
                            trade_id=_st_row[0], site='guardian_selfclose')
            except Exception as _st_e:
                log(f"  [STOP-TIGHTEN-SHADOW] hook error {coin}: {type(_st_e).__name__}: {_st_e}", 'WARN')
            _upsert_self_close(coin, direction, sz, entry_px, fresh_sl, fresh_tp)

            # ── Breach check (uses FRESH values) ───────────────────────────────────
            breach_triggered = False
            breach_reason_str = None
            if direction == 'LONG':
                if fresh_sl > 0 and curr <= fresh_sl:
                    breach_triggered = True
                    breach_reason_str = f"guardian_sl (px={curr} <= sl={fresh_sl})"
                elif fresh_tp > 0 and curr >= fresh_tp:
                    breach_triggered = True
                    breach_reason_str = f"guardian_tp (px={curr} >= tp={fresh_tp})"
            elif direction == 'SHORT':
                if fresh_sl > 0 and curr >= fresh_sl:
                    breach_triggered = True
                    breach_reason_str = f"guardian_sl (px={curr} >= sl={fresh_sl})"
                elif fresh_tp > 0 and curr <= fresh_tp:
                    breach_triggered = True
                    breach_reason_str = f"guardian_tp (px={curr} <= tp={fresh_tp})"

            # ── Fire breach if triggered ──────────────────────────────────────────
            if breach_triggered and breach_reason_str:
                log(f'  [SELF-CLOSE] 🚨 {coin} BREACH ({direction}): {breach_reason_str}', 'WARN')
                _CLOSED_HL_COINS.add(coin.upper())
                _save_closing_marker(coin)  # prevent profit_monster from racing
                success = close_position_hl(coin, breach_reason_str)
                result = {"ok": success, "coin": coin, "reason": breach_reason_str}
                _mark_self_close_triggered(coin, result)
            else:
                # No breach — log fresh SL/TP for this cycle and continue
                log(f'  [SELF-CLOSE] {coin} SL={fresh_sl:.6f} TP={fresh_tp:.6f} (no breach, px={curr})', 'INFO')
                continue
            if success:
                log(f'  [SELF-CLOSE] ✅ {coin} market close OK', 'PASS')
                # ── FIX (2026-04-26): Also close the corresponding trades table entry ──
                # The self-close block only wrote to tpsl_self_close, not the trades table.
                # Mirror the DB update logic from the normal breach handler (lines 3077-3103).
                db_by_token_local = {t['token'].upper(): t for t in db_trades if t.get('status') == 'open'}
                trade_record = db_by_token_local.get(coin.upper())
                if trade_record and trade_record.get('id'):
                    try:
                        close_start_ms = int(time.time() * 1000) - 300000
                        time.sleep(6)  # Wait for HL fills to appear before polling
                        hl_exit_px, realized_pnl = _poll_hl_fills_for_close(coin, close_start_ms)
                        entry_px_sc = float(trade_record.get('entry_price', 0))
                        amount_usdt_sc = trade_record.get('amount_usdt', 50.0)
                        lev_sc = float(trade_record.get('leverage', 1) or 1)
                        direction_sc = trade_record.get('direction', 'LONG')
                        hl_notional_sc = trade_record.get('hl_notional_usdt')
                        calc_notional_sc = float(hl_notional_sc) if hl_notional_sc is not None else amount_usdt_sc * lev_sc
                        if realized_pnl is not None and realized_pnl != 0:
                            computed_pnl_pct = round(realized_pnl / calc_notional_sc * 100, 4) if calc_notional_sc else 0
                            computed_pnl_usdt = round(realized_pnl, 4)
                        elif hl_exit_px > 0:
                            if direction_sc.upper() == 'SHORT':
                                raw_move_sc = round((entry_px_sc - hl_exit_px) / entry_px_sc * 100, 4)
                            else:
                                raw_move_sc = round((hl_exit_px - entry_px_sc) / entry_px_sc * 100, 4)
                            computed_pnl_pct = round(raw_move_sc * lev_sc, 4)
                            computed_pnl_usdt = round(computed_pnl_pct / 100 * calc_notional_sc, 4)
                        else:
                            # No fill data — use current price as proxy (best available estimate)
                            # FIX: Multiply by lev_sc for leveraged pnl_pct, use calc_notional_sc
                            # for pnl_usdt (was using amount_usdt=margin, missing leverage).
                            if direction_sc.upper() == 'SHORT':
                                raw_move_sc = round((entry_px_sc - curr) / entry_px_sc * 100, 4)
                            else:
                                raw_move_sc = round((curr - entry_px_sc) / entry_px_sc * 100, 4)
                            computed_pnl_pct = round(raw_move_sc * lev_sc, 4)
                            computed_pnl_usdt = round(raw_move_sc / 100 * calc_notional_sc, 4)
                            hl_exit_px = curr
                        conn_sc = get_db_connection()
                        cur_sc = conn_sc.cursor()
                        realized_pnl_value = realized_pnl if realized_pnl is not None else 0
                        # BUG-35 fix: use correct schema columns (exit_price, hype_realized_pnl_usdt)
                        cur_sc.execute("""
                            UPDATE trades SET
                                status='closed',
                                close_time=NOW(),
                                trade_duration=EXTRACT(EPOCH FROM (NOW()::timestamp - open_time)),
                                close_reason=%s,
                                exit_reason=%s,
                                guardian_closed=TRUE,
                                exit_price=%s,
                                pnl_pct=%s,
                                pnl_usdt=%s,
                                fees = COALESCE(fees, %s),
                                hype_realized_pnl_usdt=%s
                            WHERE id=%s
                        """, (
                            breach_reason_str.split('(')[0].strip(),  # e.g. "guardian_sl" or "guardian_tp"
                            breach_reason_str.split('(')[0].strip(),
                            hl_exit_px,
                            computed_pnl_pct,
                            computed_pnl_usdt,
                            fee_blob(fee_notional(hl_notional_sc, amount_usdt_sc), computed_pnl_usdt),
                            realized_pnl_value,
                            trade_record['id']
                        ))
                        conn_sc.commit()
                        # Record loss cooldown BEFORE closing conn (before any failure path)
                        if computed_pnl_usdt < 0:
                            _record_loss_cooldown(coin, direction_sc)
                        _clear_reconciled_token(coin)
                        cur_sc.close()
                        log(f'  [SELF-CLOSE] ✅ DB trade #{trade_record["id"]} closed — exit={hl_exit_px:.6f}, pnl={computed_pnl_pct:.2f}%', 'PASS')
                    except Exception as sc_db_err:
                        log(f'  [SELF-CLOSE] ❌ DB update failed for {coin}: {sc_db_err}', 'FAIL')
                        if computed_pnl_usdt < 0:
                            _record_loss_cooldown(coin, direction_sc)
                    finally:
                        # Bug-I fix: ensure connection is closed even on exception
                        try:
                            cur_sc.close()
                        except Exception:
                            pass
                        try:
                            conn_sc.close()
                        except Exception:
                            pass
                        breach_closed += 1
            else:
                _clear_closing_marker(coin)  # Clear marker so signal compactor isn't blocked (2026-09-08 fix)
                log(f'  [SELF-CLOSE] ❌ {coin} market close failed — cleared closing marker, will retry next cycle', 'FAIL')
            time.sleep(3)

    # ── Normal breach check (protected coins with DB trades) ─────────────────────
    db_by_token = {t['token'].upper(): t for t in db_trades if t.get('status') == 'open'}

    conn = get_db_connection()
    if conn is None:
        return 0

    for coin, pos_data in hl_pos.items():
        tok = coin.upper()
        if tok not in db_by_token:
            continue

        # Skip if already closed this cycle (dedup)
        if tok in _CLOSED_HL_COINS:
            continue

        entry_px = float(pos_data.get('entry_px', 0))
        direction = pos_data.get('direction', 'LONG')
        sz = float(pos_data.get('size', 0))
        if entry_px == 0 or sz == 0:
            continue

        db_trade = db_by_token[tok]
        trade_id = db_trade.get('id')
        sl = db_trade.get('stop_loss') or 0
        tp = db_trade.get('target') or 0
        curr = prices.get(coin, 0)
        if curr == 0:
            continue

        # Determine breach
        breached = False
        breach_reason = None
        if direction == 'LONG':
            if sl > 0 and curr <= sl:
                breached = True
                breach_reason = 'guardian_sl'
            elif tp > 0 and curr >= tp:
                breached = True
                breach_reason = 'guardian_tp'
        else:  # SHORT
            if sl > 0 and curr >= sl:
                breached = True
                breach_reason = 'guardian_sl'
            elif tp > 0 and curr <= tp:
                breached = True
                breach_reason = 'guardian_tp'

        if not breached:
            continue

        log(f'  🚨 {coin} BREACH DETECTED ({direction}): {breach_reason} — '
            f'entry={entry_px}, curr={curr:.6f}, SL={sl:.6f}, TP={tp:.6f}', 'WARN')

        # Mark coin as closed BEFORE closing to prevent race conditions
        _CLOSED_HL_COINS.add(tok)

        # Phase-3 fix: add trade_id to dedup set and persist BEFORE calling HL.
        # This prevents duplicate closes if this process crashes after HL call
        # but before the DB update below.
        if trade_id:
            _CLOSED_THIS_CYCLE.add(str(trade_id))
            _save_closed_set()

        # File lock to prevent this exact close from racing with another guardian cycle.
        # Bug-E fix: hold the lock through the entire close, release AFTER critical section.
        lock_path = f'/tmp/hermes-close-lock-{tok}.lock'
        lock_fd = os.open(lock_path, os.O_CREAT | os.O_RDWR, 0o644)
        fcntl.flock(lock_fd, fcntl.LOCK_EX)  # blocking lock

        # Fire market close on HL
        _save_closing_marker(tok)  # prevent profit_monster from racing
        success = close_position_hl(coin, breach_reason)
        if not success:
            _CLOSED_HL_COINS.discard(tok)  # Remove on failure, allow retry next cycle
            _clear_closing_marker(tok)  # Clear marker so signal compactor isn't blocked (2026-09-08 fix)
            log(f'  ❌ {coin} breach close failed — cleared closing marker, will retry next cycle', 'FAIL')
            # Bug-fix: removed os.close(lock_fd) here — the `finally` block handles
            # lock release for ALL paths including this continue.
            continue

        # Wait for HL fills to appear (close_position_hl returns immediately, fills take time)
        time.sleep(6)

        # Close DB paper trade using actual HL fill price
        try:
            from hyperliquid_exchange import get_trade_history
            close_start_ms = int(time.time() * 1000) - 300000
            hl_exit_px, realized_pnl = _poll_hl_fills_for_close(tok, close_start_ms)

            amount_usdt = db_trade.get('amount_usdt', 50.0)
            lev = db_trade.get('leverage', 1)
            hl_notional_db = db_trade.get('hl_notional_usdt')
            calc_notional_db = float(hl_notional_db) if hl_notional_db is not None else amount_usdt * lev

            if realized_pnl is not None and realized_pnl != 0:
                computed_pnl_pct = round(realized_pnl / calc_notional_db * 100, 4) if calc_notional_db else 0
                computed_pnl_usdt = round(realized_pnl, 4)
            elif hl_exit_px > 0:
                if direction.upper() == 'SHORT':
                    raw_move_db = round((entry_px - hl_exit_px) / entry_px * 100, 4)
                else:
                    raw_move_db = round((hl_exit_px - entry_px) / entry_px * 100, 4)
                computed_pnl_pct = round(raw_move_db * lev, 4)
                computed_pnl_usdt = round(computed_pnl_pct / 100 * calc_notional_db, 4)
            else:
                # No fill data — close at current price as estimate
                if direction.upper() == 'SHORT':
                    raw_move_db = round((entry_px - curr) / entry_px * 100, 4)
                else:
                    raw_move_db = round((curr - entry_px) / entry_px * 100, 4)
                computed_pnl_pct = round(raw_move_db * lev, 4)
                computed_pnl_usdt = round(computed_pnl_pct / 100 * calc_notional_db, 4)
                hl_exit_px = curr

            if trade_id:
                # Record loss cooldown BEFORE the try block (so it's recorded even if UPDATE fails)
                if computed_pnl_usdt < 0:
                    _record_loss_cooldown(tok, direction)
                _clear_reconciled_token(tok)
                cur = conn.cursor()
                try:
                    cur.execute("""
                        UPDATE trades SET
                            status='closed',
                            close_time=NOW(),
                            trade_duration=EXTRACT(EPOCH FROM (NOW()::timestamp - open_time)),
                            close_reason=%s,
                            exit_reason=%s,
                            guardian_closed=TRUE,
                            guardian_reason=%s,
                            exit_price=%s,
                            pnl_pct=%s,
                            pnl_usdt=%s,
                            fees = COALESCE(fees, %s),
                            hype_realized_pnl_usdt=%s,
                            hype_realized_pnl_pct=%s,
                            updated_at=NOW(),
                            last_updated=NOW()
                        WHERE id=%s
                    """, (
                        breach_reason,
                        breach_reason,
                        breach_reason,
                        hl_exit_px,
                        computed_pnl_pct,
                        computed_pnl_usdt,
                        fee_blob(fee_notional(hl_notional_db, amount_usdt), computed_pnl_usdt),
                        computed_pnl_usdt if realized_pnl is not None else 0,
                        computed_pnl_pct if realized_pnl is not None else None,
                        trade_id
                    ))
                    conn.commit()
                    cur.close()
                    _CLOSED_THIS_CYCLE.add(str(trade_id))
                    breach_closed += 1
                    log(f'  ✅ {coin} DB trade #{trade_id} closed — {breach_reason}, '
                        f'exit={hl_exit_px:.6f}, pnl={computed_pnl_pct:.2f}%', 'PASS')
                except Exception as e:
                    log(f'  ❌ {coin} DB trade close error: {e}', 'FAIL')
                    # guardian_closed was already set above before try — trade IS closed
                    # Only increment breach_closed here so it's counted regardless of outcome
        except Exception as e:
            log(f'  ❌ {coin} breach trade error: {e}', 'FAIL')
            try:
                conn.rollback()
            except Exception:
                pass
        finally:
            os.close(lock_fd)  # release lock after critical section completes

        time.sleep(3)

    conn.close()
    return breach_closed


def _is_tpsl_cooldown_active(token: str) -> bool:
    """Return True if token is in 30s cooldown since last reconcile_tp_sl."""
    tok = token.upper()
    if tok not in _TPSL_RECONCILE_COOLDOWN:
        return False
    elapsed = time.time() - _TPSL_RECONCILE_COOLDOWN[tok]
    return elapsed < _TPSL_COOLDOWN_SEC


def _set_tpsl_cooldown(token: str):
    """Mark token as having just been reconciled (start 30s cooldown)."""
    _TPSL_RECONCILE_COOLDOWN[token.upper()] = time.time()


def _should_move_sl(entry_px: float, direction: str, ideal_sl: float, current_sl: float) -> bool:
    """
    Decide if SL should be moved to ideal_sl from current_sl.
    Only move in the FAVORABLE direction:
      - LONG:  favorable = moving SL HIGHER (closer to entry = less risk, tighter stop)
               BUT actually we want to protect profits → move SL UP (higher = better for LONG)
               Wait: for LONG, SL price < entry. Moving SL UP means price goes up (toward entry).
               Favorable for LONG = SL moves higher (further from entry, gives trade more room)
               No wait: for profit protection, you move SL UP (to lock in more profit)
               Actually: for LONG, favorable = SL moving higher (away from entry = lock in more profit
               before being stopped out)
      - SHORT: favorable = moving SL LOWER (closer to entry for SHORT)

    Actually re-reading: "moves TP/SL only in favorable direction" means:
    - Long: SL should only move UP (higher price, more protection/profit lock-in)
           TP should only move UP (higher price, more profit)
    - Short: SL should only move DOWN (lower price, more protection/profit lock-in)
             TP should only move DOWN (lower price, more profit)

    Wait, let me think again more carefully:
    - For LONG: entry_px is the base. SL is below entry. TP is above entry.
      - SL moving DOWN (lower) = worse (wider, further from entry) — NOT favorable
      - SL moving UP (higher) = better (tighter stop, closer to entry) OR profit lock-in?
      Actually: SL at $90 with entry at $100. SL moving to $95 = better (stops closer to entry).
      So for LONG: favorable SL = moving UP (higher price, closer to entry or lock-in)
      TP at $110 with entry $100. TP moving to $115 = better (more profit).
      So for LONG: favorable TP = moving UP (higher price, more profit)

    - For SHORT: entry_px is the base. SL is above entry. TP is below entry.
      - SL moving UP (higher) = worse (wider, further from entry)
      - SL moving DOWN (lower) = better (closer to entry or lock-in)
      - TP moving DOWN (lower) = better (more profit)
      - TP moving UP (higher) = worse (less profit)

    So:
      LONG:  favorable = SL moves UP (higher), TP moves UP (higher)
      SHORT: favorable = SL moves DOWN (lower), TP moves DOWN (lower)
    """
    if current_sl is None or current_sl == 0:
        return True  # No existing SL, always set

    if direction.upper() == 'LONG':
        # For LONG: favorable = SL moves UP (higher price = better protection)
        return ideal_sl > current_sl
    else:  # SHORT
        # For SHORT: favorable = SL moves DOWN (lower price = better protection)
        return ideal_sl < current_sl


def _should_move_tp(entry_px: float, direction: str, ideal_tp: float, current_tp: float) -> bool:
    """Same logic for TP."""
    if current_tp is None or current_tp == 0:
        return True

    if direction.upper() == 'LONG':
        # For LONG: favorable = TP moves UP (higher price = more profit)
        return ideal_tp > current_tp
    else:  # SHORT
        # For SHORT: favorable = TP moves DOWN (lower price = more profit)
        return ideal_tp < current_tp


def _place_or_replace_tp(coin: str, direction: str, new_tp_price: float, size: float) -> dict:
    """
    Place a new TP order if none exists, or replace the existing TP order.
    Returns {"success": True} on success, {"success": False, "error": ...} on failure.
    """
    from hyperliquid_exchange import (
        place_tp, replace_tp, _find_open_trigger_order, _hl_price_decimals, _hl_tick_round
    )
    from hyperliquid_exchange import get_exchange
    import hyperliquid_exchange as hl_ex
    _exchange = hl_ex.get_exchange()

    tp_oid, tp_cloid, existing_tp_sz, existing_tp_px = _find_open_trigger_order(coin, "tp")

    price_decimals = _hl_price_decimals(coin)
    tp_rounded = _hl_tick_round(new_tp_price, price_decimals)

    if tp_oid is None:
        # No existing TP — place a new one
        return place_tp(coin, direction, tp_rounded, size)
    else:
        # Existing TP found — replace it
        return replace_tp(coin, direction, tp_rounded, size)


def reconcile_tp_sl(hl_pos: dict, prices: dict, db_trades: list):
    """
    DEPRECATED (2026-04-15) — ATR SL/TP computation moved to position_manager._collect_atr_updates().
    This function is fully disabled and returns (0, 0, []) immediately.

    Former behaviour:
      1. Compute ideal SL/TP using ATR-based logic (ATR distance from current_price)
      2. Persist to DB and optionally push to HL

    Sole ATR engine now: position_manager._collect_atr_updates() + _persist_atr_levels()
    called every pipeline cycle from check_and_manage_positions() in position_manager.

    Returns:
      moved (int): always 0
      failed (int): always 0
      failed_coins (list): always []
    """
    log('[DEBUG] reconcile_tp_sl DISABLED — position_manager is sole ATR engine', 'WARN')
    return 0, 0, []



def _update_trades_json_atr(db_by_token: dict):
    """
    Update SL/TP values in trades.json for the tokens that were just ATR-updated.
    This is a lightweight targeted update — only touches the open trades array.
    Reads current trades.json, updates matching tokens, writes back atomically.
    """
    import sqlite3
    TRADES_JSON = '/var/www/hermes/data/trades.json'
    PRICE_DB = STATIC_DB

    try:
        with open(TRADES_JSON) as f:
            data = json.load(f)
    except Exception as e:
        log(f'  [WARN] trades.json update skipped: {e}')
        return

    # Build token -> db_trade lookup for quick access
    if not db_by_token:
        return

    try:
        # Get current prices for all tokens
        conn_p = sqlite3.connect(PRICE_DB, timeout=3)
        cur_p = conn_p.cursor()
        prices = {}
        for tok in db_by_token.keys():
            cur_p.execute(
                'SELECT price FROM price_history WHERE token=? ORDER BY timestamp DESC LIMIT 1',
                (tok,))
            row = cur_p.fetchone()
            prices[tok] = float(row[0]) if row else None
        conn_p.close()
    except Exception as e:
        log(f'  [WARN] trades.json price fetch failed: {e}')
        return

    updated = 0
    for tok, db_trade in db_by_token.items():
        # Find matching open trade in trades.json
        for jt in data.get('open', []):
            if jt.get('coin', '').upper() == tok:
                entry_px = float(db_trade.get('entry_price') or 0)
                direction = db_trade.get('direction', '')
                current_px = prices.get(tok, entry_px) or entry_px
                sl = float(db_trade.get('stop_loss') or 0)
                tp = float(db_trade.get('target') or 0)

                # Recalculate PnL from ATR values
                if entry_px > 0 and current_px > 0:
                    if direction.upper() == 'SHORT':
                        pnl_pct = round((entry_px - current_px) / entry_px * 100, 2)
                    else:
                        pnl_pct = round((current_px - entry_px) / entry_px * 100, 2)
                    amt = float(db_trade.get('amount_usdt') or 50)
                    pnl_usdt = round(pnl_pct / 100 * amt, 2)
                else:
                    pnl_pct = 0
                    pnl_usdt = 0

                jt['sl'] = round(sl, 6)
                jt['tp'] = round(tp, 6)
                jt['current'] = round(current_px, 6)
                jt['pnl_pct'] = pnl_pct
                jt['pnl_usdt'] = pnl_usdt
                updated += 1
                break

    try:
        lock_path = TRADES_JSON + '.lock'
        with open(lock_path, 'w') as lf:
            fcntl.flock(lf.fileno(), fcntl.LOCK_EX)
            with open(TRADES_JSON, 'w') as f:
                json.dump(data, f, indent=2)
            fcntl.flock(lf.fileno(), fcntl.LOCK_UN)
        log(f'  [WARN] trades.json ATR update: {updated} trades updated')
    except Exception as e:
        log(f'  [WARN] trades.json write failed: {e}')


def sync():
    """Run one full sync cycle."""

    # FIX (2026-04-16): Load miss tracking ONCE at start. This state is used by
    # Step 8 (not the early block below) — the early block is removed because it
    # was double-incrementing: it incremented in-memory missing_state, but Step 8
    # re-loaded from disk and incremented again, resetting cycles to 1 instead of 2.
    try:
        missing_state = _load_missing_tracking()
    except Exception:
        missing_state = {}

    global _CLOSED_THIS_CYCLE, _CLOSED_HL_COINS
    _CLOSED_THIS_CYCLE.clear()
    _CLOSED_HL_COINS.clear()
    _save_closed_set()  # BUG-4: persist cleared state

    # RACE-CONDITION FIX: Stale marker cleanup.
    # If a closing marker exists for a token that is NO LONGER in hl_pos (HL position
    # was successfully closed), clear the marker — the close is done.
    # If the token IS still in hl_pos, keep the marker active (guardian is mid-close
    # or the close failed — either way decider_run should stay blocked).
    #
    # BUG-FIX (2026-05-20): Must run AFTER hl_pos is fetched (not before), otherwise
    # when HL is rate-limited and returns empty {}, ALL markers are incorrectly cleared
    # as "stale" before the orphan close ever runs. This caused the closing marker bug
    # where ada/mon/strk/tia markers kept reappearing every cycle.
    # Move to after Step 1 (HL fetch) — see line 3561.

    log(f'── Sync cycle ──')

    # Step 1: Get HL positions (use shared cache, retry on error)
    # FIX (2026-08-16): Use cached positions first to avoid redundant /info calls.
    # Only fall back to direct API if cache is stale (>60s).
    hl_pos = _get_cached_hl_positions()
    if not hl_pos:
        # Cache cold or stale — try direct API with retry
        for attempt in range(4):
            try:
                hl_pos = get_open_hype_positions_curl()
                break
            except Exception as e:
                log(f'HL fetch error: {e}', 'WARN')
                if attempt < 3:
                    wait = 5 * (2 ** attempt)
                    log(f'Retrying in {wait}s... ({attempt+1}/4)', 'WARN')
                    time.sleep(wait)
            else:
                log('HL still erroring after 4 retries — skipping this cycle', 'WARN')
                _CLOSED_HL_COINS.clear()
                return

    # Populate module-level cache so all subsequent functions reuse this result
    global _hl_positions_cache, _hl_positions_cache_time
    _hl_positions_cache = hl_pos.copy()
    _hl_positions_cache_time = time.time()

    # Step 2: Get current prices from shared cache (written by price_collector)
    prices = {}
    try:
        import hype_cache as hc
        mids = hc.get_allMids()
        prices = {k: float(v) for k, v in mids.items()}
    except Exception as e:
        log(f'Failed to fetch prices: {e}', 'WARN')

    # Stale marker cleanup — AFTER hl_pos is populated (not before).
    # When HL was rate-limited and returned {}, all markers were incorrectly cleared
    # as "stale" before the orphan close ever ran, causing the closing marker bug.
    # Stale marker cleanup — AFTER hl_pos is populated.
    # Only clear markers for tokens that the guardian has CONFIRMED closed.
    # Tokens with active closing markers that are still on HL must stay blocked
    # (guardian is mid-close or the close failed — either way decider_run stays blocked).
    # Tokens NOT in hl_pos but WITHOUT an active marker: their close was already
    # confirmed in a prior cycle, so the marker should have been cleared already.
    # Don't auto-clear these either — let orphan-recovery handle them if needed.
    try:
        # _load_closing_markers() returns {TOK: {started, ...}} already unwrapped
        marker_map = _load_closing_markers()
        _MARKER_MAX_AGE_S = 5 * 60  # 5 min — was 30 min, caused phantom position blocks (BTC/HBAR stale markers 2026-09-08)
        now_ts = time.time()
        for tok in list(marker_map.keys()):
            tok_u = tok.upper()
            meta = marker_map.get(tok) or {}
            started = meta.get('started') if isinstance(meta, dict) else None
            age_s = None
            if started:
                try:
                    age_s = now_ts - time.mktime(time.strptime(started, '%Y-%m-%d %H:%M:%S'))
                except Exception:
                    age_s = None
            if tok_u not in hl_pos and tok_u in _CLOSED_HL_COINS:
                log(f'  [STALE-MARKER] {tok} confirmed closed (fill received) — clearing closing marker')
                _clear_closing_marker(tok)
                pending = _load_pending_retry()
                if tok_u in pending:
                    log(f'  [STALE-MARKER] {tok} also in pending retry — clearing pending retry', 'WARN')
                    _clear_pending_retry([tok])
            elif tok_u not in hl_pos and (age_s is None or age_s > _MARKER_MAX_AGE_S):
                # Not on HL and marker old/unknown — clear so decider isn't blocked forever
                # (JUP marker from 2026-07-29 was still active weeks later)
                log(f'  [STALE-MARKER] {tok} not on HL, age={age_s}s — clearing stuck marker', 'WARN')
                _clear_closing_marker(tok)
                try:
                    _clear_pending_retry([tok_u])
                except Exception:
                    pass
            elif tok_u not in hl_pos:
                log(f'  [STALE-MARKER] {tok} not on HL age={age_s:.0f}s — keeping briefly', 'WARN')
    except Exception:
        pass

    # Step 3: Get paper DB open trades
    try:
        db_trades = get_db_open_trades()
    except Exception as e:
        log(f'Failed to fetch DB trades: {e}', 'FAIL')
        return

    # ── Guardian cycle checkpoint ───────────────────────────────────────────────
    try:
        checkpoint_write('guardian_cycle', {'workflow_state': 'IDLE', 'open_trade_count': len(db_trades)})
    except Exception:
        pass

    hl_tokens=set(hl_pos.keys())
    db_tokens={t['token'] for t in db_trades}

    orphans = sorted(hl_tokens - db_tokens)       # on HL, not in DB
    missing = sorted(db_tokens - hl_tokens)      # in DB, not on HL

    log(f'HL: {len(hl_tokens)} positions | DB: {len(db_tokens)} open trades')
    log(f'Orphans (HL only):  {orphans or "none"}')
    log(f'Missing (DB only): {missing or "none"}')

    # Step 4: Reconcile HL→Paper (update existing, create orphans before closing)
    reconcile_hype_to_paper(hl_pos, prices)

    # Step 5: Sync PnL from HL
    sync_pnl_from_hype(prices)

    # Step 5b: Guardian hard-stop backup — independent price-based SL/TP check.
    # Reads SL/TP from DB (written by position_manager's ATR engine).
    # Closes any trade whose price has crossed its SL or TP.
    # This is the guardian's emergency backup — completely separate from ATR engine.
    _check_hard_stops(prices)

    # Step 6: Close orphan HL positions (paper trade was already created by reconcile_hype_to_paper)
    # IMPORTANT: close the existing orphan paper trade directly by ID using the actual
    # HL exit price. Do NOT call record_closed_trade() — that INSERTS a new row which
    # duplicates the orphan paper trade that reconcile_hype_to_paper already created.
    # Token set is tracked so Step 7-8 skip these tokens.
    if orphans:
        log(f'Closing {len(orphans)} orphan HL position(s)...', 'WARN')
        for coin in orphans:
            # RACE CONDITION FIX: Skip orphan close if signal pipeline just opened
            # this token (marker file). The DB record may not have committed yet.
            # reconcile_hype_to_paper's marker check skipped it, but Step 6 would
            # still close it — must check here too.
            # Uses file lock to prevent TOCTOU race with concurrent writers.
            try:
                _marker_path = os.path.join(HERMES_DATA, 'guardian_recently_opened.json')
                if os.path.exists(_marker_path):
                    import fcntl
                    _marker_fd = open(_marker_path, 'r')
                    try:
                        fcntl.flock(_marker_fd, fcntl.LOCK_SH)
                        _marker = json.loads(_marker_fd.read())
                    finally:
                        fcntl.flock(_marker_fd, fcntl.LOCK_UN)
                        _marker_fd.close()
                    if coin.upper() in _marker:
                        _age = time.time() - _marker[coin.upper()]
                        if _age < 60:
                            log(f'  ⏩ Step 6: {coin} recently opened by signal ({_age:.0f}s ago) — skipping close', 'WARN')
                            continue
            except Exception:
                pass

            _CLOSED_HL_COINS.add(coin.upper())
            p = hl_pos.get(coin, {})
            entry_px = float(p.get('entry_px', 0))
            direction = p.get('direction', 'LONG')
            lev = float(p.get('leverage', 1)) or 1

            # RACE-CONDITION FIX: Write closing marker BEFORE market_close.
            # This tells signal_compactor/decider_run "guardian is closing this token —
            # skip any new executions for it" to prevent the dual-execution race.
            _save_closing_marker(coin)

            success = close_position_hl(coin, 'guardian_orphan')
            if success:
                # FIX: Wait up to 30s for HL fill confirmation before closing DB.
                # Previously used time.sleep(6) which was never enough — fills can take
                # 30-60s to appear on HL, causing duplicate orphan trades each cycle.
                filled = _wait_for_position_closed(coin.upper(), timeout=30)
                if not filled:
                    log(f'  Orphan {coin}: fill not confirmed after 30s — keeping marker, will retry next cycle', 'WARN')
                    # Keep the closing marker active so decider_run stays blocked
                    continue

                # Find the orphan paper trade that reconcile_hype_to_paper created
                # and close it directly with the actual HL exit price.
                # Skip if already closed this cycle (dedup).
                conn_orphan = get_db_connection()
                if conn_orphan:
                    try:
                        cur_orphan = conn_orphan.cursor()
                        cur_orphan.execute(
                            "SELECT id FROM trades WHERE token=%s AND status='open' "
                            "AND exchange='Hyperliquid' "
                            "AND (signal IS NULL OR signal NOT LIKE '%%-hedge') "
                            "LIMIT 1",
                            (coin.upper(),))
                        orphan_row = cur_orphan.fetchone()
                        close_ok = False  # default: not confirmed close (dedup/no-record cases)
                        if orphan_row:
                            orphan_id = orphan_row[0]
                            if orphan_id in _CLOSED_THIS_CYCLE:
                                log(f'  Dedup: orphan trade #{orphan_id} already closed, skipping', 'WARN')
                            else:
                                _CLOSED_THIS_CYCLE.add(orphan_id)
                                _save_closed_set()  # BUG-4: persist orphan close
                                # Compute actual HL notional from sz × entry_px (from hl_pos).
                                # This replaces the $50 fallback for accurate PnL calculation.
                                sz = float(p.get('size', 0))
                                entry_px_raw = float(p.get('entry_px', 0))
                                hl_notional_override = abs(sz * entry_px_raw) if sz > 0 and entry_px_raw > 0 else None
                                if hl_notional_override:
                                    log(f'  Orphan {coin}: sz={sz}, entry_px={entry_px_raw:.6f}, HL_notional=${hl_notional_override:.2f}', 'INFO')
                                else:
                                    log(f'  Orphan {coin}: sz={sz}, entry_px={entry_px_raw} — using DB/50 fallback for notional', 'WARN')
                                close_ok = _close_orphan_paper_trade_by_id(
                                    orphan_id, coin, direction, entry_px, lev,
                                    'guardian_orphan',
                                    amount_usdt_override=hl_notional_override
                                )
                        # Only clear the closing marker if the DB was actually updated.
                        # If _close_orphan_paper_trade_by_id returned False (no HL fill yet
                        # or DB error), the marker stays active so decider_run keeps
                        # blocking the token. It will be cleared on the next guardian
                        # cycle when the position is gone from HL.
                        if close_ok:
                            _clear_closing_marker(coin)
                            _CLOSED_HL_COINS.add(coin.upper())  # prevent Step 11 double-close
                            _clear_pending_retry([coin.upper()])
                        else:
                            log(f'  Orphan close incomplete for {coin} — keeping closing marker active', 'WARN')
                    finally:
                        cur_orphan.close()
                        conn_orphan.close()
            else:
                # market_close failed — if already flat, clear marker; else keep + retry next cycle.
                if not _hl_has_position(coin):
                    log(f'  guardian_orphan {coin}: HL already flat — clearing marker', 'PASS')
                    _clear_closing_marker(coin)
                    _CLOSED_HL_COINS.add(coin.upper())
                    _clear_pending_retry([coin.upper()])
                else:
                    _CLOSED_HL_COINS.add(coin.upper())
                    try:
                        pending = _load_pending_retry()
                        pending.add(coin.upper())
                        _save_pending_retry(list(pending))
                    except Exception as e:
                        log(f'  Could not save pending retry for {coin}: {e}', 'WARN')
                    log(f'  guardian_orphan close failed for {coin} — keeping closing marker, pending retry', 'WARN')
            time.sleep(3)

    # Step 7: Close orphan paper trades (mirror paper→HL or close)
    if missing:
        log(f'Syncing {len(missing)} paper-only trade(s)...', 'WARN')
        added, closed = close_orphan_paper_trades(hl_pos, prices)
        log(f'Paper→HL: {added} mirrored, {closed} closed')

    # Step 8: Close remaining "missing" DB trades ONLY if they weren't externally closed.
    # Bug fix (2026-04-02): T manually closed STABLE. Without guardian_closed flag,
    # guardian detected it as "missing from HL" and closed ALL other DB trades in cascade.
    # Safeguard: only close if guardian_closed=FALSE and the trade wasn't manually closed.
    #
    # FIX (2026-04-13): 429 rate-limit false positives.
    # When HL returns 429, real positions are invisible for 1 cycle. If guardian closes
    # DB trades as "HL_CLOSED" based on a single invisible cycle, real positions are lost.
    # Fix: track tokens missing from HL across consecutive cycles. Only close a paper=False
    # trade as HL_CLOSED after 2+ consecutive missing cycles. Single 429 = wait for 2nd cycle.
    if missing:
        # Load missing tracking state
        missing_state = _load_missing_tracking()
        now_ts = time.strftime('%Y-%m-%d %H:%M:%S')

        # Update tracking: increment cycle count for missing tokens, clear for present tokens
        for tok_missing in missing:
            tok_upper = tok_missing.upper()
            if tok_upper in missing_state:
                missing_state[tok_upper]['cycles'] += 1
                log(f'  Missing tracking: {tok_upper} now {missing_state[tok_upper]["cycles"]} cycles', 'WARN')
            else:
                missing_state[tok_upper] = {'cycles': 1, 'first_seen': now_ts}
                log(f'  Missing tracking: {tok_upper} first miss at {now_ts}', 'WARN')

        # Clear tracking for tokens that ARE on HL this cycle
        all_db_tokens = {t['token'].upper() for t in db_trades}
        for tok_on_hl in (all_db_tokens & set(hl_tokens)):
            if tok_on_hl in missing_state:
                log(f'  Missing tracking: {tok_on_hl} is back on HL — clearing', 'INFO')
                del missing_state[tok_on_hl]

        # Persist updated tracking state
        _save_missing_tracking(missing_state)

        conn_guard = get_db_connection()
        if conn_guard:
            try:
                cur_guard = conn_guard.cursor()
                # Pre-fetch which trades are guardian_closed
                cur_guard.execute("""
                    SELECT id, token FROM trades
                    WHERE status='open' AND exchange='Hyperliquid'
                    AND guardian_closed=FALSE
                    AND (signal IS NULL OR signal NOT LIKE '%-hedge')
                """)
                safe_to_close = {str(r[0]): r[1] for r in cur_guard.fetchall()}
                cur_guard.close()
                conn_guard.close()
            except Exception:
                safe_to_close = {}

            for t in db_trades:
                tok = t['token'].upper()
                trade_id = t['id']

                if tok in _CLOSED_HL_COINS:
                    continue  # Already closed in Step 6
                if tok not in [x.upper() for x in missing]:
                    continue  # Not actually missing

                # BUG-FIX: guardian_closed logic was INVERTED.
                # guardian_closed=FALSE  → externally closed by T/cut-loser → skip (don't re-close)
                # guardian_closed=TRUE   → guardian set flag but close failed (stale) → attempt close
                # safe_to_close = guardian_closed=FALSE trades → skip these
                # NOT in safe_to_close = guardian_closed=TRUE → stale flag, try to close
                # FIX (2026-04-02): paper=f trades are LIVE trades — never skip them.
                # They MUST be closed when missing from HL, regardless of guardian_closed flag.
                # FIX (2026-04-09): Paper trades missing from HL are NOT expected —
                # they mean HL closed the position (via TP/SL or otherwise) and the
                # DB must be updated. Previously this block skipped paper trades,
                # leaving phantom open positions in DB and breaking the pipeline.
                #
                # Logic:
                #  - Paper=True, missing from HL → HL closed it → close DB with TP/SL reason
                #  - Paper=False, guardian_closed=FALSE → externally closed → skip (don't re-close)
                #  - Paper=False, guardian_closed=TRUE  → stale orphan → close as MANUAL_CLOSE
                if t.get('paper') == True:
                    # Paper=True trades are mirror-only. Missing from HL = HL closed it via TP/SL.
                    # Close DB immediately to keep paper trail in sync.
                    # FIX (2026-04-16): Added hl_entry_price to SELECT so we can detect
                    # PHANTOM_CLOSE when hl_entry_price IS NULL (HL mirror never confirmed).
                    try:
                        conn_trade = get_db_connection()
                        if conn_trade:
                            try:
                                cur_trade = conn_trade.cursor()
                                cur_trade.execute(
                                    "SELECT stop_loss, target, direction, hl_entry_price FROM trades WHERE id=%s",
                                    (trade_id,))
                                row_trade = cur_trade.fetchone()
                            finally:
                                cur_trade.close()
                                conn_trade.close()
                            sl = float(row_trade[0]) if row_trade and row_trade[0] else 0
                            tp = float(row_trade[1]) if row_trade and row_trade[1] else 0
                            direction = row_trade[2] if row_trade else ''
                            hl_entry_price = float(row_trade[3]) if row_trade and row_trade[3] else None
                        else:
                            sl = tp = 0
                            direction = t.get('direction', '')
                            hl_entry_price = None

                        fallback_price = prices.get(tok) or prices.get(t['token']) or t.get('entry_price') or 0
                        exit_price = _get_hl_exit_price(tok, fallback_price)

                        # FIX (2026-04-16): Require 2+ consecutive misses before closing
                        # paper=True trades (same as paper=False). This prevents 429
                        # false positives from closing real HL positions prematurely.
                        miss_cycles_paper = missing_state.get(tok.upper(), {}).get('cycles', 0)
                        if miss_cycles_paper < 2:
                            log(f'  Step8 SKIP {tok} #{trade_id}: paper=True missing only {miss_cycles_paper} cycle(s) — waiting for 2nd miss (possible 429)', 'WARN')
                            continue

                        has_hl_confirmation = bool(hl_entry_price)

                        # Check if trade already has a close reason set by profit_monster/stale_rotation
                        # If so, don't overwrite — the actual reason is already recorded
                        try:
                            conn_chk = get_db_connection()
                            cur_chk = conn_chk.cursor()
                            cur_chk.execute("SELECT close_reason FROM trades WHERE id=%s", (trade_id,))
                            existing = cur_chk.fetchone()
                            cur_chk.close(); conn_chk.close()
                            if existing and existing[0]:
                                log(f'  Step8 {tok} #{trade_id}: already closed by {existing[0]} — skipping', 'INFO')
                                continue
                        except Exception:
                            pass

                        if not has_hl_confirmation:
                            close_reason = 'PHANTOM_CLOSE'
                        else:
                            # Check HL fills to determine actual close reason
                            close_reason = 'HL_CLOSED'
                            try:
                                from hyperliquid_exchange import get_exchange, MAIN_ACCOUNT_ADDRESS
                                ex = get_exchange()
                                addr = getattr(ex, 'account_address', None) or MAIN_ACCOUNT_ADDRESS
                                close_fills = ex.info.user_fills_by_time(addr, int(time.time() * 1000) - 1800000, int(time.time() * 1000))
                                for cf in close_fills:
                                    if cf.get('coin', '').upper() == tok.upper() and 'Close' in str(cf.get('dir', '')):
                                        # Found close fill — determine reason
                                        if tp > 0 and sl > 0:
                                            if direction.upper() == 'LONG' and exit_price >= tp:
                                                close_reason = 'HL_TP_CLOSED'
                                            elif direction.upper() == 'LONG' and exit_price <= sl:
                                                close_reason = 'HL_SL_CLOSED'
                                            elif direction.upper() == 'SHORT' and exit_price <= tp:
                                                close_reason = 'HL_TP_CLOSED'
                                            elif direction.upper() == 'SHORT' and exit_price >= sl:
                                                close_reason = 'HL_SL_CLOSED'
                                            else:
                                                close_reason = 'HL_CLOSED'
                                        else:
                                            close_reason = 'HL_CLOSED'
                                        break
                            except Exception:
                                pass

                        log(f'  Step8 closing {tok} #{trade_id}: exit={exit_price} reason={close_reason} hl_confirmed={has_hl_confirmation}', 'INFO')
                        _close_paper_trade_db(trade_id, tok, exit_price, close_reason)
                    except Exception as e:
                        log(f'  DB close failed for paper {tok}: {e}', 'FAIL')
                    continue

                if str(trade_id) in safe_to_close:
                    # FIX (2026-04-09): Trade missing from HL with guardian_closed=FALSE.
                    # Previously skipped as "externally closed". But this includes HL TP/SL closes
                    # (NIL, AAVE, CFX, LAYER) where the user didn't manually close — HL did.
                    # Determine close_reason from TP/SL in DB, then close with HL_CLOSED reason.
                    #
                    # FIX (2026-04-13): 429 rate-limit false positives.
                    # paper=False trades are LIVE trades. If HL returns 429, we should NOT close
                    # them as HL_CLOSED based on a single invisible cycle. Only close after 2+
                    # consecutive missing cycles (to survive 1-cycle 429 without losing the trade).
                    #
                    # FIX (2026-10-16): Add 5-minute grace period for newly created trades.
                    # Manual trades via brain.py trade add may not appear on HL immediately.
                    # Step 8 was closing them 2 minutes after open (see BTC #16239 incident).
                    # Use COALESCE(open_time, created_at) because open_time has no DEFAULT.
                    try:
                        conn_age = get_db_connection()
                        cur_age = conn_age.cursor()
                        cur_age.execute(
                            "SELECT COALESCE(open_time, created_at) FROM trades WHERE id=%s",
                            (trade_id,))
                        age_row = cur_age.fetchone()
                        cur_age.close()
                        conn_age.close()
                        if age_row and age_row[0]:
                            trade_age = age_row[0]
                            if hasattr(trade_age, 'tzinfo') and trade_age.tzinfo is None:
                                from datetime import timezone as _tz
                                trade_age = trade_age.replace(tzinfo=_tz.utc)
                            age_minutes = (datetime.now(timezone.utc) - trade_age).total_seconds() / 60
                            if age_minutes < 5:
                                log(f'  Step8 SKIP {tok} #{trade_id}: trade only {age_minutes:.1f} min old — grace period', 'WARN')
                                continue
                    except Exception:
                        pass  # fail open — proceed with existing checks

                    missing_cycles = missing_state.get(tok, {}).get('cycles', 0)
                    if missing_cycles < 2:
                        log(f'  Step8 SKIP {tok} #{trade_id}: missing only {missing_cycles} cycle(s) — waiting for 2nd miss before closing (possible 429)', 'WARN')
                        continue
                    try:
                        conn_trade = get_db_connection()
                        if conn_trade:
                            try:
                                cur_trade = conn_trade.cursor()
                                cur_trade.execute(
                                    "SELECT stop_loss, target, direction, hl_entry_price FROM trades WHERE id=%s",
                                    (trade_id,))
                                row_trade = cur_trade.fetchone()
                            finally:
                                cur_trade.close()
                                conn_trade.close()
                            sl = float(row_trade[0]) if row_trade and row_trade[0] else 0
                            tp = float(row_trade[1]) if row_trade and row_trade[1] else 0
                            direction = row_trade[2] if row_trade else t.get('direction', '')
                            hl_entry_price = float(row_trade[3]) if row_trade and row_trade[3] else None
                        else:
                            sl = tp = 0
                            direction = t.get('direction', '')
                            hl_entry_price = None

                        fallback_price = prices.get(tok) or prices.get(t['token']) or t.get('entry_price') or 0
                        exit_price = _get_hl_exit_price(tok, fallback_price)
                        if not exit_price or exit_price <= 0:
                            raise ValueError(f"No valid exit price for {tok} trade #{trade_id}: fallback={fallback_price}")

                        # FIX (2026-04-14): Only close paper=False trades as HL_CLOSED if HL
                        # actually confirmed the position (hl_entry_price IS NOT NULL).
                        # If hl_entry_price IS NULL, the HL mirror likely failed (rate limit,
                        # balance, blacklist, etc.) and this is a PHANTOM paper trade — close
                        # it as PHANTOM_CLOSE instead of HL_CLOSED.
                        has_hl_confirmation = bool(hl_entry_price)

                        if not has_hl_confirmation:
                            # PHANTOM: HL mirror never succeeded — close without HL fill
                            close_reason = 'PHANTOM_CLOSE'
                            log(f'  Step8 {tok} #{trade_id}: PHANTOM (no HL confirmation, never reached HL) — closing as phantom', 'WARN')
                        else:
                            # HL confirmed — use TP/SL logic to determine close reason
                            if tp > 0 and sl > 0 and direction:
                                if direction.upper() == 'LONG':
                                    if exit_price >= tp:
                                        close_reason = 'HL_TP_CLOSED'
                                    elif exit_price <= sl:
                                        close_reason = 'HL_SL_CLOSED'
                                    else:
                                        close_reason = 'HL_CLOSED'
                                else:  # SHORT
                                    if exit_price <= tp:
                                        close_reason = 'HL_TP_CLOSED'
                                    elif exit_price >= sl:
                                        close_reason = 'HL_SL_CLOSED'
                                    else:
                                        close_reason = 'HL_CLOSED'
                            else:
                                close_reason = 'HL_CLOSED'

                        log(f'  Step8 closing {tok} #{trade_id}: exit={exit_price} reason={close_reason}', 'INFO')
                        _close_paper_trade_db(trade_id, tok, exit_price, close_reason)
                    except Exception as e:
                        log(f'  DB close failed for {tok}: {e}', 'FAIL')
                    continue

                # guardian_closed=TRUE but trade is missing from HL — stale orphan, close now
                # FIX (2026-04-16): Also check hl_entry_price to detect PHANTOM trades
                # (paper=False trades where HL mirror never succeeded). Close these as
                # PHANTOM_CLOSE rather than MANUAL_CLOSE so they're correctly labeled.
                try:
                    conn_trade2 = get_db_connection()
                    if conn_trade2:
                        cur_trade2 = conn_trade2.cursor()
                        cur_trade2.execute(
                            "SELECT hl_entry_price FROM trades WHERE id=%s",
                            (trade_id,))
                        row_trade2 = cur_trade2.fetchone()
                        cur_trade2.close()
                        conn_trade2.close()
                        orphan_hl_entry = float(row_trade2[0]) if row_trade2 and row_trade2[0] else None
                    else:
                        orphan_hl_entry = None
                except Exception:
                    orphan_hl_entry = None

                if not orphan_hl_entry:
                    orphan_close_reason = 'PHANTOM_CLOSE'
                    log(f'  Step8 {tok} #{trade_id}: PHANTOM (guardian_closed=TRUE but no HL confirmation) — closing as phantom', 'WARN')
                else:
                    orphan_close_reason = 'MANUAL_CLOSE'
                    log(f'  Step8 closing {tok} #{trade_id}: guardian_closed=TRUE but missing from HL — closing stale orphan (HL confirmed)', 'WARN')

                try:
                    fallback_price = prices.get(tok) or prices.get(t['token']) or t.get('entry_price') or 0
                    exit_price = _get_hl_exit_price(tok, fallback_price)
                    if not exit_price or exit_price <= 0:
                        raise ValueError(f"No valid exit price for stale orphan {tok} trade #{trade_id}: fallback={fallback_price}")

                    _close_paper_trade_db(trade_id, tok, exit_price, orphan_close_reason)
                except Exception as e:
                    log(f'  DB close failed for {tok}: {e}', 'FAIL')

            # Step 9: SWEEP SHORT/LONG BLACKLIST — close any paper trades on the directional blacklist.
    # External systems (e.g. OpenClaw) can write directly to brain.trades, bypassing
    # signal_gen.py blacklist checks. This is the last line of defense: any paper trade
            # on SHORT_BLACKLIST or LONG_BLACKLIST gets closed regardless
    # of how it was created. Only closes paper=true trades — live trades use HL fills.
    if True:  # always run, even when live trading is OFF
        sweep_closed = _sweep_blocklist_trades(prices)
        if sweep_closed > 0:
            log(f'Step9 blocklist sweep: closed {sweep_closed} paper trades on SHORT/LONG blacklist')

    # Step 10: ATR SL/TP — DISABLED (2026-04-15)
    # ATR SL/TP computation is now handled EXCLUSIVELY by position_manager._collect_atr_updates()
    # which runs every 1 min via the pipeline. position_manager writes to DB via _persist_atr_levels().
    # Guardian reads from DB (no recomputation) — it only handles HL execution, not ATR math.
    # See: https://github.com/.../issues/atr-sl-uniqueness
    if db_trades:
        log(f'[DEBUG] Step10 ATR reconcile DISABLED — position_manager is sole ATR engine')

    # Step 11 (2026-04-08): Plan B — Internal breach detector
    # Runs if HL TP/SL placement failed (PENDLE/MET still missing) or as redundant safety net.
    # Checks if current price has crossed SL or TP for any open HL position.
    # If breached → fires market close on HL (Plan A backup) + closes DB trade.
    breach_closed = _check_and_close_breached_trades(hl_pos, prices, db_trades)
    if breach_closed > 0:
        log(f'Step11 breach detector: closed {breach_closed} position(s) — TP/SL backup')

    log(f'── Sync done ──')


def main():
    global DRY

    parser = argparse.ArgumentParser(description='HL sync guardian daemon')
    parser.add_argument('--dry', action='store_true', help='Dry-run mode (no closes/records)')
    parser.add_argument('--interval', type=int, default=60, help='Seconds between checks (default: 60)')
    args = parser.parse_args()

    DRY = args.dry

    mode = 'DRY RUN' if DRY else 'LIVE SYNC'
    log(f'hl-sync-guardian starting — {mode}', 'INFO')
    log(f'PID: {os.getpid()}', 'INFO')

    # Module-level counter — persists across loop iterations
    global _failure_count

    # ── Checkpoint recovery on startup ─────────────────────────────────────────
    try:
        recovered = detect_incomplete_run()
        if recovered:
            log_event(EVENT_CHECKPOINT_RECOVERY, {'recovered': recovered})
            log(f'[CHECKPOINT] Recovered from incomplete run: {recovered}', 'WARN')
    except Exception:
        pass

    while True:
        # ── VmSize context window monitoring ──────────────────────────────
        try:
            import resource
            rss_mb = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1024
            if rss_mb > 1024:
                log(f'FATAL: VmSize {rss_mb:.0f}MB > 1GB — context window risk. Exiting.', 'FAIL')
                sys.exit(1)
            elif rss_mb > 500:
                log(f'VmSize warning: {rss_mb:.0f}MB (>{500}MB threshold)', 'WARN')
        except Exception as vm_err:
            pass  # Non-critical

        # ── Pending orphan close retry ─────────────────────────────────────────────
        # If any orphan closes failed last cycle (market_close returned None),
        # retry them immediately before the normal sync cycle.
        pending = _load_pending_retry()
        if pending:
            # FIX (2026-06-12): Check if pending tokens are still in HL positions.
            # If HL position is gone (filled by a prior cycle or 429 made it temporarily
            # invisible), skip close_position_hl and just clear the pending retry + DB trade.
            try:
                # FIX (2026-08-16): Use cached positions to avoid redundant /info call
                hl_pos_pending = _get_cached_hl_positions()
                if not hl_pos_pending:
                    hl_pos_pending = get_open_hype_positions_curl()
            except Exception:
                hl_pos_pending = {}
            pending_in_hl = [t for t in sorted(pending) if t.upper() in hl_pos_pending]
            pending_gone  = [t for t in sorted(pending) if t.upper() not in hl_pos_pending]
            for tok in pending_gone:
                            log(f'  [PENDING-RETRY] {tok}: HL position gone, clearing pending retry', 'WARN')
                            trade_id = _get_reconciled_trade_id(tok)
                            if trade_id:
                                _CLOSED_HL_COINS.add(tok.upper())  # prevent Step 11 double-close
                            # FIX: Always clear pending retry regardless of trade_id.
                            # If no trade_id (orphan never reconciled), there's no DB record to close anyway.
                            # Skipping _clear_pending_retry when trade_id=None would leak the token in the
                            # pending retry file and cause infinite retries every cycle.
                            _clear_pending_retry([tok])
            log(f'Retrying {len(pending_in_hl)} pending orphan close(s): {pending_in_hl}', 'WARN')
            for token in pending_in_hl:
                # FIX: Skip if Step 6 already handled this token this cycle.
                # Step 6 clears pending retry when it succeeds, so a token still in
                # pending_in_hl at this point means Step 6 hasn't run for it yet.
                # But we still check _CLOSED_HL_COINS as a belt-and-suspenders guard.
                if token.upper() in _CLOSED_HL_COINS:
                    log(f'  [PENDING-RETRY] {token}: already in _CLOSED_HL_COINS — skipping (Step 6 will handle)', 'WARN')
                    _clear_pending_retry([token])
                    continue
                trade_id = _get_reconciled_trade_id(token)
                if not trade_id:
                    log(f'  {token}: no reconciled trade_id — clearing pending retry', 'WARN')
                    _CLOSED_HL_COINS.add(token.upper())  # prevent Step 11 double-close
                    _clear_pending_retry([token])
                    continue
                try:
                    import hype_cache as hc
                    mids = hc.get_allMids()
                    prices = {k: float(v) for k, v in mids.items()}
                except Exception:
                    prices = {}
                curr_price = prices.get(token, 0)
                result = close_position_hl(token, 'pending_retry')
                if result:
                    time.sleep(6)
                    # FIX: Use actual HL exit price from _poll_hl_fills_for_close,
                    # not the stale mid price. curr_price is a mid estimate — the actual
                    # fill price is needed for accurate PnL recording.
                    try:
                        conn_t = get_db_connection()
                        cur_t = conn_t.cursor()
                        cur_t.execute("SELECT direction, leverage FROM trades WHERE id=%s", (trade_id,))
                        row_t = cur_t.fetchone()
                        if row_t:
                            retry_direction = row_t[0]
                            retry_lev = row_t[1] if row_t[1] else 1
                        else:
                            retry_direction = 'LONG'
                            retry_lev = 1
                        conn_t.close()
                    except Exception:
                        retry_direction = 'LONG'
                        retry_lev = 1
                    # Fetch actual HL exit fill price
                    close_start_ms = int(time.time() * 1000) - 300000
                    hl_exit_px, realized_pnl = _poll_hl_fills_for_close(token, close_start_ms)
                    _close_orphan_paper_trade_by_id(
                        trade_id, token, retry_direction, hl_exit_px, retry_lev,
                        'orphan_retry',
                        amount_usdt_override=None
                    )
                    _CLOSED_HL_COINS.add(token.upper())  # prevent Step 11 double-close
                    _clear_pending_retry([token])
                    log(f'  {token}: pending retry succeeded (HL exit={hl_exit_px:.6f})', 'PASS')
                else:
                    log(f'  {token}: pending retry still failing — will retry again next cycle', 'WARN')
            # Refresh HL state after retries — use cache
            try:
                hl_pos_retry = _get_cached_hl_positions()
                if hl_pos_retry:
                    log(f'HL state refreshed after retry: {len(hl_pos_retry)} positions', 'INFO')
            except Exception:
                pass

        # ── PHANTOM_CLOSE exit-price backfill ──────────────────────────────────────
        # FIX (2026-04-14): PHANTOM_CLOSE trades have exit_price=0 because HL fills
        # hadn't propagated when the guardian first closed them. Now that we have
        # _get_fills_cached with a 5-min cache, subsequent guardian cycles can find
        # the real HL fill prices without making extra API calls.
        # Only retry trades where: close_reason=PHANTOM_CLOSE AND exit_price=0.
        _retry_phantom_close_fills()

        # ── HL PNL backfill for position_manager closes ────────────────────────
        # FIX (2026-08-21): Position_manager closes trades before guardian runs,
        # using computed PnL. This backfills HL ground truth for recent closes.
        _backfill_hl_pnl_recent_closes()

        try:
            sync()
            _failure_count = 0  # Reset on success
        except Exception as e:
            _failure_count += 1
            import traceback; traceback.print_exc()
            log(f'Sync cycle error #{_failure_count}: {e}', 'FAIL')
            if _failure_count >= MAX_CONSECUTIVE_FAILURES:
                log(f'FATAL: {_failure_count} consecutive failures — exiting', 'FAIL')
                sys.exit(1)

        log(f'Sleeping {INTERVAL}s...', 'INFO')
        time.sleep(INTERVAL)


if __name__ == '__main__':
    main()
