#!/usr/bin/env python3
"""
Position Manager for Hermes Trading System
Manages open positions, SL/TP, max 10 positions.
Paper trading only — no real money.
Mirrors trades to Hyperliquid (real money) via hyperliquid_exchange.
"""

import psycopg2
import psycopg2.extras
import sys
import os
import time
import json
from datetime import datetime, timezone
from typing import List, Dict, Optional, Tuple
sys.path.insert(0, '/root/.hermes/scripts')
from hermes_file_lock import FileLock
from hermes_log import log
from hermes_constants import (
    MAX_OPEN_POSITIONS,
    DEFAULT_TRADE_SIZE_USDT,
    ATR_SL_MIN, ATR_SL_MAX, ATR_TP_MIN, ATR_TP_MAX, ATR_TP_K_MULT,
    ATR_SL_MIN_ACCEL, ATR_TP_MIN_ACCEL,
    PRICE_SANITY_MAX_DRIFT_PCT,
    ATR_SL_MIN_INIT, ATR_SL_MAX_INIT, SL_PCT_FALLBACK, TP_PCT_FALLBACK, STOP_LOSS_DEFAULT, SL_PCT_MIN,
    ATR_K_LOW_VOL, ATR_K_NORMAL_VOL, ATR_K_HIGH_VOL,
    ATR_K_INITIAL,
    ATR_PCT_LOW_THRESH, ATR_PCT_HIGH_THRESH,
    HML_VOL_ATR_MULT,
    PHASE_TIER_NEUTRAL, PHASE_TIER_BUILDING, PHASE_TIER_ACCELERATING,
    PHASE_TIER_EXHAUSTION, PHASE_TIER_EXTREME,
    K_PHASE_ACCEL_STALL, K_PHASE_ACCEL_FAST, K_PHASE_ACCEL_SLOW,
    K_PHASE_EXH_STALL, K_PHASE_EXH_FAST, K_PHASE_EXH_SLOW,
    K_PHASE_EXT_STALL, K_PHASE_EXT_FAST,
    PHASE_ACCEL_FAST_THRESH,
    WRONG_SIDE_AVG_PCT_THRESH,
    CASCADE_FLIP_ENABLED, CASCADE_FLIP_V2_ENABLED,
    ATR_UPDATE_THRESHOLD,
    TIME_EXIT_ENABLED, PEAK_EXIT_ENABLED,
    WEATHER_VANE_SHIELD_ENABLED, WEATHER_VANE_SHIELD_TRAILING_PCT,
    WEATHER_VANE_SHIELD_MAX_HOLD_MIN, WEATHER_VANE_SHIELD_LOSING_ONLY,
    UNIVERSAL_MAX_HOLD_MINUTES,
    DIRECTIONAL_OUTCOME_ENABLED, DIRECTIONAL_OUTCOME_LOSS_THRESHOLD,
    DIRECTIONAL_OUTCOME_WR_THRESHOLD, DIRECTIONAL_OUTCOME_MIN_TRADES,
    AMPLITUDE_SL_MULT, AMPLITUDE_MAX_PORTFOLIO_LOSS, TOKEN_AMP_CLASS,
    LIVE_TRADING_ENABLED,
)
from paths import *
from _secrets import BRAIN_DB_DICT
from tpsl_utils import compute_atr_sl_tp
from signal_schema import record_signal_outcome
from pnl_utils import compute_live_pnl, compute_hl_pnl_pct, compute_pnl_usdt, compute_close_pnl, fee_notional, Direction


def _match_exit_config(part):
    """Match signal part to exit config using exact or prefix match.

    FIX (2026-09-30, rev 2 — verified 385bc167): Direction-suffixed keys
    ('pump-chain+', 'pump-chain-') failed to match versioned signal names
    ('pump-chain-v5') because the matcher appended another '-' to keys
    already ending in '+/-' — 'pump-chain--' matched nothing.

    Rev 1 of this fix used a raw `part.startswith(key)` branch, which
    regressed 'volume-breakout-long+' (top signal, 70% WR) onto
    'volume-breakout-' → ride_it, because the remainder 'long+' is a
    direction word, not a version tag. Rev 2 restricts the new branches
    to genuine version suffixes only (-vN): the remainder after the
    matched key must be exactly '-vN', and the version-stripped base must
    equal the key's stem. Everything else falls through to the original
    behavior (default exit path), which is what those signals traded on.

    Hoisted to module level (2026-10-17): was a closure inside
    check_and_manage_positions; a divergent inline copy in
    check_atr_tp_sl_hits misclassified pump-chain v5/v6 LONG signals
    (bug_hunter 1b fix). Reuse this single matcher everywhere.
    """
    from hermes_constants import SIGNAL_EXIT_CONFIG
    if part in SIGNAL_EXIT_CONFIG:
        return SIGNAL_EXIT_CONFIG[part]
    import re as _re
    # Strip version suffix: 'pump-chain-v5' → 'pump-chain'
    _base = _re.sub(r'-v\d+$', '', part)
    if _base != part and _base in SIGNAL_EXIT_CONFIG:
        return SIGNAL_EXIT_CONFIG[_base]
    for key, val in SIGNAL_EXIT_CONFIG.items():
        if part.startswith(key + '-') or part.startswith(key + '_'):
            return val
        # Version-only raw-prefix match: key 'pump-chain-' + remainder '-v5'.
        # The remainder MUST be exactly a -vN tag — '-long+' etc. must not match.
        if key.endswith(('+', '-')) and part.startswith(key):
            _rem = part[len(key):]
            if _re.fullmatch(r'-v\d+', _rem):
                return val
        # Version-stripped base equals the key's stem:
        # 'pump-chain' (from 'pump-chain-v5') == stem of 'pump-chain+'.
        _key_stem = key.rstrip('+-')
        if _key_stem and _base == _key_stem:
            return val
    return None


import hype_cache as hc

# Speed tracker for stale winner/loser detection
try:
    from speed_tracker import SpeedTracker, get_token_speed
    SPEED_TRACKER = SpeedTracker()
except Exception as e:
    log(f"[Position Manager] SpeedTracker unavailable: {e}")
    SPEED_TRACKER = None

# Speed feature: stale winner/loser exit logic
# Tokens that are in profit but flat for 30+ min should be closed (book profits).
# Tokens that are in loss but flat for 15+ min should be cut (dead positions).
# Sourced from hermes_constants.py — adjust STALE_*, SPEED_HOTSET_WEIGHT there.
from hermes_constants import (
    STALE_WINNER_TIMEOUT_MINUTES, STALE_LOSER_TIMEOUT_MINUTES,
    STALE_WINNER_MIN_PROFIT, STALE_LOSER_MAX_LOSS, VEL_STALE_THRESHOLD_PCT,
    CUT_LOSER_PNL as CUT_LOSER_PNL_HERMES,
    BB_SQUEEZE_TRAIL_ARM_TIMEOUT_ENABLED, BB_SQUEEZE_TRAIL_ARM_TIMEOUT_MIN,
    PUMP_CHAIN_TRAIL_ARM_TIMEOUT_ENABLED, PUMP_CHAIN_TRAIL_ARM_TIMEOUT_MIN,
    BB_BOUNCE_TRAIL_ARM_TIMEOUT_ENABLED, BB_BOUNCE_TRAIL_ARM_TIMEOUT_SHADOW, BB_BOUNCE_TRAIL_ARM_TIMEOUT_MIN,
    JUP_TRAIL_ARM_TIMEOUT_SHADOW, JUP_TRAIL_ARM_TIMEOUT_MIN,
    VB_TRAIL_ARM_TIMEOUT_SHADOW, VB_TRAIL_ARM_TIMEOUT_MIN,
    MFE_CUT_SHADOW_ENABLED, MFE_CUT_SHADOW_MIN, MFE_CUT_SHADOW_MFE_MAX,
    MFE_EXIT_ENABLED, MFE_EXIT_GIVEBACK_PCT, MFE_EXIT_ARM_PCT, MFE_EXIT_SIGNALS,
    WIN_CAPTURE_SHADOW, WIN_CAPTURE_SHADOW_GIVEBACK,
    WIN_CAPTURE_SHADOW_SIGNALS,
    JUP_YOLO_ATRSL_SHADOW_ENABLED,
    PM_TRAIL_ACTIVATE_PCT,
    ARM_BE_SHADOW_ENABLED,
    PREARM_LOCK_SHADOW_ENABLED, PREARM_LOCK_THR_PCT, PREARM_LOCK_ENFORCE,
)

# Hyperliquid mirroring — non-blocking, failures don't stop paper trading
try:
    from hyperliquid_exchange import (
        mirror_open, mirror_close, hype_coin,
        get_open_hype_positions_curl as get_open_hype_positions,
        is_live_trading_enabled,
    )
    HYPE_AVAILABLE = True
except Exception as e:
    HYPE_AVAILABLE = False
    log(f"[Position Manager] Hyperliquid mirroring unavailable: {e}")

# ─── DB Config ────────────────────────────────────────────────────────────────
DB_CONFIG = BRAIN_DB_DICT
SERVER_NAME = "Hermes"

# Pipeline heartbeat file
_PM_HEARTBEAT_FILE = PIPELINE_HB_FILE
MAX_POSITIONS = MAX_OPEN_POSITIONS

# Shadow collectors — once-per-trade log dedup (module-level).
# PERSISTED for the two jup exit-stack OOS sets (queued #230 2026-11-06, shipped
# brain_auditor #417): per-process reset inflated [SHADOW] line counts ~222x, so
# any OOS count built on pipeline.log needed trade_id dedup. Fail-open: corrupt
# or missing file = empty set = re-log once (benign, old behavior).
def _persisted_dedup(path):
    try:
        with open(path) as f:
            return set(json.load(f))
    except Exception:
        return set()

def _persist_dedup(path, state):
    try:
        with open(path, 'w') as f:
            json.dump(sorted(state, key=lambda x: str(x)), f)  # key=str: trade_id may be int or str
    except Exception:
        pass  # best-effort — never take down the PM loop

_JUP_TAT_SHADOW_FILE = '/root/.hermes/data/jup_tat_shadow_logged.json'
_JUP_ATRSL_SHADOW_FILE = '/root/.hermes/data/jup_atrsl_shadow_logged.json'
# LOG-ONLY collectors, same persistence basis as the jup pair above (brain_auditor
# #456): position_manager is a fresh subprocess every pipeline pass, so a plain
# module set reset ~every 120s and re-logged the same trade on every pass —
# ARM-BE measured 1301 lines / 4 distinct trade_ids in one 8-day archive window
# (~325x). Only the two log-only sets are persisted here; the ENFORCEMENT sets
# (_ugb_pt_logged etc.) stay per-process on purpose — persisting those would
# swallow a retry if the first close attempt raised. Fail-open as above.
_ARM_BE_SHADOW_FILE = '/root/.hermes/data/arm_be_shadow_logged.json'
_WIN_CAPTURE_SHADOW_FILE = '/root/.hermes/data/win_capture_shadow_logged.json'
_bb_bounce_shadow_logged = set()
_bb_bounce_tat_enforced = set()
_jup_tat_shadow_logged = _persisted_dedup(_JUP_TAT_SHADOW_FILE)   # jup/vb- TAT would-fire trade_ids
_jup_atrsl_shadow_logged = _persisted_dedup(_JUP_ATRSL_SHADOW_FILE) # ATR-SL corrected-value shadow trade_ids
_mfe_cut_shadow_logged = set()
_hml_shadow_logged = set()     # trade_ids that have logged an HML-SHADOW line
_arm_be_shadow_logged = _persisted_dedup(_ARM_BE_SHADOW_FILE)  # ARM-BE would-fire trade_ids (LOG-ONLY)
_ugb_be_logged = set()         # trade_ids that have logged a UGB-BE would-fire (unarmed giveback)
_ugb_pt_logged = set()         # trade_ids that have logged a UGB-PT would-fire (unarmed giveback)
_prearm_lock_logged = set()    # trade_ids that have logged a PREARM-LOCK would-fire (dedup per process)
_win_capture_shadow_logged = _persisted_dedup(_WIN_CAPTURE_SHADOW_FILE)  # WIN-CAPTURE-SHADOW trade_ids (LOG-ONLY)

# EXT #44 peak-trail distance (off the running peak). Lives here, not in
# hermes_constants, so vacation rule no_constants_change keeps a zero git diff.
# WIDENED 0.30 -> 0.45 on 2026-10-28 — CEO label (excuses-audit consult
# 20261028) + T direct sign-off. Evidence: last-100 winners forewent $5.84 vs
# MFE while realizing $3.66 (PM-trail $4.07 of it, but PM constants are
# CEO_PROTECTED); giveback exits fire only in profit, so the loser path
# (HML / ATR SL / CUT_LOSER) is untouched by construction. Revert: 0.30
# (registered: data/shadow_disposition.json entry ugb-pt-045, deadline 11-03).
UGB_PT_DISTANCE_PCT = 0.45
# UGB-PT ENFORCEMENT (CEO GO 2026-10-24, brain_auditor run #130 2026-10-25).
# Unarmed half only: reached +0.40% favorable, PM trail never armed, live gives
# back to peak-0.30% -> exit at market. 30d candle OOS n=179 unarmed +85.48pp
# sign-p 0.00000, positive all 3 split halves, ex-top3 +78.85pp. Armed half
# measured harm (BE -0.43pp) -> excluded via profit_monster trail-state check
# (NOT trades.trailing_activated — that column only flips at close-time via DB
# trigger, always False while open; bug_hunter run #130 HIGH).
UGB_PT_ENFORCE = True

# ─── Thresholds ────────────────────────────────────────────────────────────────
CUT_LOSER_PNL = CUT_LOSER_PNL_HERMES  # from hermes_constants.py (was hardcoded -2.0)
ATR_UPDATE_THRESHOLD_PCT = ATR_UPDATE_THRESHOLD  # only push SL/TP update to HL if delta > 0.15%
MAX_LEVERAGE = 5


def structure_governed(signal, stop_loss):
    """Gates ALL THREE non-structure exit clocks for MANAGED trades
    carrying an active structure stop (CEO 2026-11-14/15 doctrine:
    EXITS ARE STRUCTURE-BREAK ONLY):
      - UNIVERSAL_MAX_HOLD (8h clock) — it cut #16902's +4.27% winner;
      - stale_exit PnL-stall (loser -1.0%/8min, winner +0.6%/120min) —
        #16909's second near-miss (verifier 0090d750 F-2);
      - the AT-TARGET hit (check_atr_tp_sl_hits) — #16913's
        manual_tp_hit cut +31.67% mid-ride (verifier bf763207).
    Safety retained for this class: the structure stop itself + the
    structure-lag trail + guardian's HL-side stop + price-FEED staleness
    (age of prices.json) + serial one-at-a-time. What does NOT run: the
    two PnL/time exit clocks above. Non-managed signals and managed
    trades WITHOUT a stop: all clocks unchanged (zombie protection
    intact). Pure function — unit-tested; import failure → False.
    """
    try:
        if not stop_loss or not signal:
            return False
        import manual_exit_manager as _mxm
        return bool(_mxm.is_managed_signal(signal))
    except Exception:
        return False


def hml_threshold(hard_pct, signal, entry, stop, direction, lev):
    """Managed STRUCTURAL trades exit at STRUCTURE (CEO doctrine;
    floor RETIRED 2026-11-14 — see below).

    History: #16896 showed the -4.00% account cap would have cut at
    ~69,210 while structure sat ~69,600-70,300 (13th: floor added as
    a -8% account backstop); #16909 showed that floor at 10x = -0.80%
    price pre-empted the 2.43%-away stop and cut an unbroken-structure
    trade — so the floor is GONE for managed trades with a valid stop:
    threshold = min(base_cap, -struct_pct) = THE STOP'S OWN DISTANCE
    (HML becomes the stop's twin, never earlier). Non-managed,
    wrong-side/absent stops, tighter structures: threshold unchanged.
    Pure function — unit-tested; any import failure -> old behavior.
    """
    try:
        if not signal or not entry or not stop:
            return hard_pct
        import manual_exit_manager as _mxm
        if not _mxm.is_managed_signal(signal):
            return hard_pct
        d = str(direction or '').upper()
        if not ((d == 'SHORT' and stop > entry) or
                (d == 'LONG' and stop < entry)):
            return hard_pct
        struct_pct = abs(stop - entry) / entry * 100.0
        # FLOOR RETIRED for managed structural trades (CEO 2026-11-14,
        # incident #16909): the -8% ACCOUNT floor at 10x = -0.80% price
        # pre-empted the structure stop (2.43% away from the fill) and cut a position
        # whose structure was never broken — 'the trend is still down...
        # we could have stayed in'. Doctrine: EXITS ARE STRUCTURE-BREAK
        # ONLY — for a managed trade carrying a valid stop, THE STOP IS
        # THE BOUND (its distance is the threshold; HML becomes its
        # twin, never earlier). Base -4% account cap still applies when
        # it is WIDER than the stop distance; non-managed and stop-less
        # managed trades are unchanged. Worst case for a managed
        # structural trade = the stop's own distance (arm-time
        # validated, lag-clamped +-5% price, serial one-at-a-time).
        return min(hard_pct, -struct_pct)
    except Exception:
        return hard_pct

# ─── ATR Internal Close System ─────────────────────────────────────────────────
# Kill switch: disables pushing SL/TP orders to Hyperliquid.
# When False, _execute_atr_bulk_updates() is NOT called from the main loop.
# Hermes self-closes on ATR hits internally and mirrors to HL via market order.
ATR_HL_ORDERS_ENABLED = False

# ── Cascade Flip Kill Switch ─────────────────────────────────────────────────
# ── Cascade Flip Config ──────────────────────────────────────────────────────
# When an open position is losing AND an opposite signal fires with strong conf,
# cascade flip: close the losing position AND enter the opposite direction.

# BUG-8 fix: Push trailing SL updates to Hyperliquid.
# The position_manager computes trailing SL and writes it to brain DB, but the
# actual HL stop-loss order was never updated when trailing tightened.
# cascade flip: close the losing position AND enter the opposite direction.
CASCADE_FLIP_ARM_LOSS        = -0.05  # System ARMED at this loss % (was -0.10 — by then trade is deeply underwater)
CASCADE_FLIP_TRIGGER_LOSS   = -0.08  # FLIP fires at this loss % (was -0.15 — too late to recover)
CASCADE_FLIP_HF_TRIGGER_LOSS = -0.06  # Fast flip for high-momentum tokens (was -0.15 — too late)
CASCADE_FLIP_MIN_CONF        = 60.0   # Opposite signal must have conf >= this % (lowered from 70)
CASCADE_FLIP_MAX_AGE_M       = 30     # Opposite signal must be created within this many minutes (expanded from 15)
CASCADE_FLIP_MIN_TYPES       = 1     # Opposite signal must have at least this many agreeing signal types
CASCADE_FLIP_MAX             = 3      # Max flips per token (permanent lockout after)
# NOTE: CASCADE_FLIP_POST_TRAIL_PCT removed 2026-04-08 — was only used by deprecated
# trailing stop. Cascade-flip positions will get their own tighter SL management
# when ATR-adaptive TP/SL is extended to cover post-flip scenarios.

# ── MACD-Triggered Cascade Flip ───────────────────────────────────────────────
# Tokens where MACD 1H crossing under signal (while LONG) or crossing over (while SHORT)
# triggers an immediate cascade flip — regardless of PnL.
# These are tokens where we entered at a local peak and MACD confirms reversal.
# Added 2026-04-06 based on TRB/IMX/SOPH/SCR post-mortems.
MACD_CASCADE_FLIP_TOKENS = {'TRB', 'IMX', 'SOPH', 'SCR'}

# cascade_flip lives in its own module (cascade_flip.py) for isolated testing.
# Also import _load_flip_counts (used by check_cascade_flip in this file).
from cascade_flip import cascade_flip, _load_flip_counts


def _get_macd_1h_state(token: str) -> Optional[str]:
    """
    Compute MACD(12,26,9) on 1h candles from Binance public API.
    Returns:
      'cross_under' — MACD line crossed under signal line (bearish, flip LONG → SHORT)
      'cross_over'  — MACD line crossed over signal line (bullish, flip SHORT → LONG)
      'none'         — no crossover on the last 1h candle
      None           — error fetching/computing
    """
    try:
        import requests
        # Fetch 40 × 1h candles (enough for MACD(12,26,9) to stabilize)
        url = f"https://api.binance.com/api/v3/klines?symbol={token}USDT&interval=1h&limit=40"
        resp = requests.get(url, timeout=10)
        if resp.status_code != 200:
            return None
        klines = resp.json()
        if len(klines) < 35:
            return None

        closes = [float(k[4]) for k in klines]  # close prices

        def ema(data, period):
            k = 2 / (period + 1)
            ema_val = data[0]
            for price in data[1:]:
                ema_val = price * k + ema_val * (1 - k)
            return ema_val

        ema_12 = ema(closes, 12)
        ema_26 = ema(closes, 26)
        macd_line = ema_12 - ema_26

        # Need prior MACD for signal line (use last 9 closes before current)
        macd_series = []
        for i in range(26, len(closes)):
            e12 = ema(closes[:i+1], 12)
            e26 = ema(closes[:i+1], 26)
            macd_series.append(e12 - e26)

        if len(macd_series) < 10:
            return None

        signal_line = ema(macd_series[-9:], 9)
        prev_macd = macd_series[-2]
        prev_signal = ema(macd_series[-10:-1], 9) if len(macd_series) >= 10 else macd_series[-2]
        curr_macd = macd_series[-1]

        # Detect crossover
        if prev_macd > prev_signal and curr_macd < signal_line:
            return 'cross_under'
        elif prev_macd < prev_signal and curr_macd > signal_line:
            return 'cross_over'
        return 'none'
    except Exception as e:
        log(f"  [MACD 1H] {token} error: {e}")
        return None


def _speed_increasing(token: str, speed_tracker) -> tuple:
    """
    Check if token's speed/momentum supports flipping.
    Returns (increasing: bool, percentile: float)
    increasing = True if speed_percentile >= 50 (token has momentum)
    """
    if speed_tracker is None:
        return (True, 50.0)  # Fail open: allow flip if no speed data
    try:
        # BUG FIX (2026-04-05): get_speed doesn't exist, should be get_token_speed
        # which returns dict, not tuple. Also add None guard for percentile.
        speed_data = speed_tracker.get_token_speed(token)
        percentile = speed_data.get("speed_percentile", 50)
        if percentile is None:
            percentile = 50
        return (percentile >= 50.0, percentile)
    except Exception:
        return (True, 50.0)  # Fail open


def _get_trigger_threshold(token: str, speed_tracker) -> float:
    """
    Return the flip trigger threshold for this token.
    High momentum (pctl > 80) → tighter threshold (-0.75%).
    Normal momentum (pctl 50-80) → standard threshold (-1.0%).
    """
    _, percentile = _speed_increasing(token, speed_tracker)
    if percentile > 80:
        return CASCADE_FLIP_HF_TRIGGER_LOSS
    return CASCADE_FLIP_TRIGGER_LOSS


# ─── Loss Cooldown Config ─────────────────────────────────────────────────────
# Imported from hermes_constants (SINGLE SOURCE). Do not redefine inline.
from hermes_constants import LOSS_COOLDOWN_FILE, LOSS_COOLDOWN_BASE, LOSS_COOLDOWN_MAX, WIN_COOLDOWN_MINUTES
LOSS_STREAK_RESET_WIN   = True   # reset streak to 0 after a win (good trend continuation)

# ─── DB Helpers ────────────────────────────────────────────────────────────────
def get_db_connection():
    """Get a connection to the brain DB."""
    try:
        conn = psycopg2.connect(**DB_CONFIG)
        return conn
    except Exception as e:
        log(f"[Position Manager] DB connection error: {e}")
        return None


def get_cursor(conn):
    """Get a dict cursor."""
    return conn.cursor(cursor_factory=psycopg2.extras.RealDictCursor)


# ─── Core Queries ─────────────────────────────────────────────────────────────
def get_open_positions(server: str = SERVER_NAME) -> List[Dict]:
    """Query brain DB for open trades for the given server."""
    conn = get_db_connection()
    if conn is None:
        return []

    try:
        cur = get_cursor(conn)
        cur.execute("""
            SELECT id, token, direction, entry_price, current_price,
                   pnl_pct, pnl_usdt, stop_loss, target, exchange,
                   open_time, close_time, status, signal, confidence,
                   leverage, paper, sl_distance, sl_group,
                   trailing_activation, trailing_distance, trailing_phase2_dist,
                   highest_price, lowest_price, volatility_regime,
                   _signal_metadata
            FROM trades
            WHERE status = 'open'
              AND server = %s
              AND (signal IS NULL OR signal NOT IN ('pump_hunter'))
            ORDER BY open_time DESC
        """, (server,))
        rows = cur.fetchall()
        return [dict(r) for r in rows]
    except Exception as e:
        log(f"[Position Manager] get_open_positions error: {e}")
        return []
    finally:
        conn.close()


def get_position_count(server: str = SERVER_NAME) -> int:
    """Count open positions for the given server (excludes pump_hunter signal only)."""
    conn = get_db_connection()
    if conn is None:
        return 0

    try:
        cur = get_cursor(conn)
        cur.execute("""
            SELECT COUNT(*) as cnt FROM trades
            WHERE status = 'open'
              AND server = %s
              AND (signal IS NULL OR signal NOT IN ('pump_hunter'))
              AND (signal IS NULL OR signal NOT LIKE '%%-hedge')
        """, (server,))
        row = cur.fetchone()
        return int(row["cnt"]) if row else 0
    except Exception as e:
        log(f"[Position Manager] get_position_count error: {e}")
        return 0
    finally:
        conn.close()


def get_pump_chain_position_count(server: str = SERVER_NAME) -> int:
    """Count open pump-chain positions for reserved slot management."""
    conn = get_db_connection()
    if conn is None:
        return 0

    try:
        cur = get_cursor(conn)
        cur.execute("""
            SELECT COUNT(*) as cnt FROM trades
            WHERE status = 'open'
              AND server = %s
              AND signal LIKE '%%pump-chain%%'
        """, (server,))
        row = cur.fetchone()
        return int(row["cnt"]) if row else 0
    except Exception as e:
        log(f"[Position Manager] get_pump_chain_position_count error: {e}")
        return 0
    finally:
        conn.close()


def is_position_open(token: str, server: str = SERVER_NAME) -> bool:
    """Check if token already has an open position (excludes pump_hunter signal only)."""
    conn = get_db_connection()
    if conn is None:
        return False

    try:
        cur = get_cursor(conn)
        cur.execute("""
            SELECT COUNT(*) as cnt FROM trades
            WHERE status = 'open'
              AND server = %s
              AND LOWER(token) = LOWER(%s)
              AND (signal IS NULL OR signal NOT IN ('pump_hunter'))
              AND (signal IS NULL OR signal NOT LIKE '%%-hedge')
        """, (server, token))
        row = cur.fetchone()
        return int(row["cnt"]) > 0 if row else False
    except Exception as e:
        log(f"[Position Manager] is_position_open error: {e}")
        return False
    finally:
        conn.close()


# ─── Decision Helpers ─────────────────────────────────────────────────────────
def should_cut_loser(pnl_pct: float, trade: Dict = None) -> bool:
    """
    Return True if price has crossed the trade's stop-loss threshold.

    Checks in order of priority:
    1. Actual stop_loss price (if set in DB) — compares live price vs SL price
    2. Trade's sl_distance (A/B test param, e.g. 0.015 = -1.5% threshold)
    3. Global CUT_LOSER_PNT (-3% default fallback)
    """
    if trade:
        sl_price = trade.get('stop_loss')
        entry_price = trade.get('entry_price')
        direction = trade.get('direction', '').upper()
        live_price = trade.get('current_price')

        # Priority 1: check actual stop_loss price if we have all values
        if sl_price and entry_price and live_price and direction:
            try:
                sl = float(sl_price)
                entry = float(entry_price)
                live = float(live_price)
                if direction == 'SHORT':
                    if live >= sl:
                        return True
                elif direction == 'LONG':
                    if live <= sl:
                        return True
            except (TypeError, ValueError):
                pass

        # Priority 2: sl_distance from A/B test — multiply by leverage
        # sl_distance is a price-move % (e.g. 0.015 = 1.5%), but pnl_pct is
        # LEVERAGED (price_move * leverage).  A 1.5% price drop at 3x = -4.5%
        # leveraged PnL, so threshold must be -1.5% * leverage = -4.5%.
        sl_dist = trade.get('sl_distance') or trade.get('sl_group')
        if sl_dist is not None:
            try:
                lev = float(trade.get('leverage') or 1)
                threshold = -float(sl_dist) * 100 * max(lev, 1)  # leveraged threshold
                return pnl_pct <= threshold
            except (TypeError, ValueError):
                pass

        # Priority 3: global hard stop — leverage-aware (CEO 2026-10-07).
        # pnl_pct param is unleveraged live_pnl; CUT_LOSER_PNL is ACCOUNT %.
        # Same unit fix as HARD_MAX_LOSS exit above.
        _p3_lev = max(float(trade.get('leverage') or 1), 1.0)
        return pnl_pct <= (CUT_LOSER_PNL / _p3_lev)


# Guardian closing marker path (same as hl-sync-guardian.py)
_GUARDIAN_CLOSING_FILE = os.path.join(HERMES_DATA, 'guardian-closing-markers.json')

def _is_closing_marker_active(token: str) -> bool:
    """Check if guardian is currently closing this token — skip ATR check if so."""
    try:
        with FileLock('guardian_closing'):
            with open(_GUARDIAN_CLOSING_FILE) as f:
                data = json.load(f)
        return token.upper() in data.get('tokens', {})
    except (FileNotFoundError, json.JSONDecodeError):
        return False


def check_atr_tp_sl_hits(open_positions: List[Dict]) -> List[Dict]:
    """
    Check every open position for ATR TP/SL hit.

    Returns list of dicts with trade_id and hit reason:
      LONG: current_price <= stop_loss  → SL hit
      LONG: current_price >= target     → TP hit
      SHORT: current_price >= stop_loss → SL hit
      SHORT: current_price <= target    → TP hit

    Handles edge cases: missing current_price, missing SL/TP in DB.
    Skips tokens that guardian is actively closing (race-condition guard).
    """
    hits = []
    # STACK-LEADER STOP (CEO 2026-11-21 'I don't want it exiting the
    # whole positions right away at breakeven' + agent-3 F-2: N rows =
    # ONE HL position — the FIRST stop to fire closes the whole stack).
    # While a coin has >1 open row, only the LEADING (oldest) row's
    # stop triggers: the trailing structure/round stop governs the
    # stack, so an add row's tight BE-cap can never preempt the ride.
    # TP checks stay per-row; the add row's own SL governs again once flat.
    # HEDGE (2026-11-23): key is (token, DIRECTION) — a hedge twin is an
    # OPPOSITE-direction row on a different account with its own stops; keyed
    # by token alone the main row always led and the hedge leg's SL could
    # never fire. Same-direction stacks keep exact old behavior (their
    # leader is unchanged; opposite rows are different leaders).
    _leader = {}
    for _p in open_positions or []:
        _t = str(_p.get('token', '')).upper()
        _d = str(_p.get('direction', '')).upper()
        _i = _p.get('id')
        _k = (_t, _d)
        if _t and _i is not None and (_k not in _leader or _i < _leader[_k]):
            _leader[_k] = _i
    for pos in open_positions:
        token = str(pos.get('token', '')).upper()
        trade_id = pos.get('id')
        direction = str(pos.get('direction', '')).upper()
        current_price = pos.get('current_price')
        stop_loss = pos.get('stop_loss')
        target = pos.get('target')

        if not trade_id or not direction:
            continue
        if direction not in ('LONG', 'SHORT'):
            continue

        # GUARDIAN CLOSING GUARD: if guardian is mid-close on this token,
        # skip ATR check — guardian owns the close, don't dual-close
        if _is_closing_marker_active(token):
            continue

        # Need a valid current_price to check
        try:
            cur = float(current_price)
            if cur <= 0:
                continue
        except (TypeError, ValueError):
            continue

        # Need both SL and TP set in DB to check ATR hits
        # 0.0 is not a valid SL/TP — treat it as unset
        try:
            sl = float(stop_loss) if stop_loss is not None else None
            tp = float(target) if target is not None else None
        except (TypeError, ValueError):
            continue

        if not sl or not tp:
            continue

        hit = None
        _is_leader = (_leader.get((token, direction), trade_id) == trade_id)
        if direction == 'LONG':
            if cur <= sl and _is_leader:
                hit = 'atr_sl_hit'
            elif cur >= tp:
                hit = 'atr_tp_hit'
        elif direction == 'SHORT':
            if cur >= sl and _is_leader:
                hit = 'atr_sl_hit'
            elif cur <= tp:
                hit = 'atr_tp_hit'

        # ── CEO trades: dedicated exit labels (manual_exit_manager owns them) ──
        # manual_tp_hit = predefined target hit; manual_sl_hit = predefined stop
        # did its job; manual_trail_hit = the close trail took profit. Makes the
        # exit-reason unambiguous about WHO managed the trade (CEO directive
        # 2026-10-22: no more rr_engine_* / atr_* labels on manual/pending).
        if hit in ('atr_sl_hit', 'atr_tp_hit'):
            import manual_exit_manager as _mxm2
            if _mxm2.is_managed_signal(pos.get('signal', '')):
                if hit == 'atr_tp_hit' and structure_governed(pos.get('signal', ''), sl):
                    # CEO 2026-11-15: "we want to catch profits with the
                    # trailing SL that moves with the structural moves" —
                    # the disaster-TP kept cutting winning rides mid-trend
                    # (#16913: +31.67% banked at the TP while its trailed
                    # stop sat PINNED at 66,265 vs price 62,8xx — the 1h
                    # favorable source never steps during a straight-line
                    # collapse; and the serial re-entry #16915 55 seconds
                    # later shows the ADD is the ladder's job, not the
                    # TP's). For structural trades the target is
                    # validation-only: the trailing structure stop is the
                    # profit-taker (third gated clock: maxhold, stale, TP).
                    hit = None
                elif hit == 'atr_tp_hit':
                    # UNREACHABLE for stop-bearing managed today (the gate
                    # above catches them and pm:619 skips stop-less managed)
                    # — kept as the fail-open wrong-side-TP labeler if that
                    # skip ever changes (bf763207 F-4).
                    # F-3 relabel guard (bug_hunter 2026-11-12): a "TP" whose
                    # level sits on the loss side of entry books a loss —
                    # label the loss family honestly instead (wrong-side-TP
                    # class; #16873 closed −0.22% labeled manual_tp_hit).
                    try:
                        _mep = float(pos.get('entry_price') or 0)
                        _mtx = float(pos.get('target') or 0)
                    except (TypeError, ValueError):
                        _mep, _mtx = 0.0, 0.0
                    _tp_loss = _mep > 0 and _mtx > 0 and (
                        (direction == 'LONG' and _mtx <= _mep) or
                        (direction == 'SHORT' and _mtx >= _mep))
                    hit = 'manual_sl_hit' if _tp_loss else 'manual_tp_hit'
                else:
                    try:
                        _mep = float(pos.get('entry_price') or 0)
                    except (TypeError, ValueError):
                        _mep = 0.0
                    _profit_side = _mep > 0 and (
                        (direction == 'LONG' and sl > _mep) or
                        (direction == 'SHORT' and sl < _mep))
                    hit = 'manual_trail_hit' if _profit_side else 'manual_sl_hit'

        # FIX (2026-09-30, verified 385bc167): reclassify profitable trail exits.
        # A trailed SL sits on the PROFIT side of entry (LONG sl>entry, SHORT
        # sl<entry). Guardian's _check_hard_stops already got this fix; this is
        # the PRIMARY exit path (historically ~46 atr_sl_hit/7d) and still
        # labeled every breach 'atr_sl_hit', so profitable ATR trail exits were
        # recorded as losses in analytics. Note: position_manager.py:1176 checks
        # `reason in ('atr_sl_hit','atr_tp_hit')` only to cancel stale HL orders
        # — 'atr_trail_hit' skips that cleanup, which is acceptable (no stale
        # trigger orders exist for an already-trailed position).
        if hit == 'atr_sl_hit':
            try:
                _ep = float(pos.get('entry_price') or 0)
            except (TypeError, ValueError):
                _ep = 0.0
            if _ep > 0:
                if (direction == 'LONG' and sl > _ep) or (direction == 'SHORT' and sl < _ep):
                    # If this trade uses RR engine exits, label as rr_engine_trail_hit
                    # so analytics show the RR engine managed the trail, not generic ATR.
                    _sig = str(pos.get('signal', '') or '')
                    _is_rr = False
                    try:
                        for _part in [s.strip() for s in _sig.split(',')]:
                            if _match_exit_config(_part) == 'rr_engine':
                                _is_rr = True
                                break
                    except Exception:
                        pass
                    hit = 'rr_engine_trail_hit' if _is_rr else 'atr_trail_hit'

        if hit:
            hits.append({
                'trade_id': trade_id,
                'token': token,
                'direction': direction,
                'hit_reason': hit,
                'current_price': cur,
                'stop_loss': sl,
                'target': tp,
            })

    return hits


def check_stale_position(token: str, live_pnl: float, direction: str) -> Tuple[bool, str]:
    """
    SPEED FEATURE: Check if a position should be closed due to being stale.

    Logic: if speed has stalled (speed_percentile in a low range) for 15+ minutes,
    cut the loser. Winners are allowed more time.

    Speed stall is measured by speed_percentile being in bottom third (< ~33)
    AND velocity below threshold — indicates a flat/out-of-trend token.

    Returns: (should_close, reason)
    """
    if SPEED_TRACKER is None:
        return False, ""

    # Speed data already updated once per pipeline run in check_and_manage_positions
    speed_data = SPEED_TRACKER.get_token_speed(token)
    if speed_data is None:
        return False, ""

    vel_5m = speed_data.get('price_velocity_5m', 0)
    speed_pctl = speed_data.get('speed_percentile', 50)  # 0-100
    is_stale = speed_data.get('is_stale', False)
    last_move_at = speed_data.get('last_move_at')

    # ── Speed stall check ───────────────────────────────────────────────────
    # Speed in bottom third (<33) + velocity near zero = stalled
    SPEED_STALL_THRESHOLD = 33  # bottom third of percentile range
    is_stalled = speed_pctl < SPEED_STALL_THRESHOLD and abs(vel_5m) < VEL_STALE_THRESHOLD_PCT

    # ── Stale loser: pnl < -1% AND stalled for 15+ min ──────────────────────
    if live_pnl <= STALE_LOSER_MAX_LOSS:
        if is_stalled:
            stale_minutes = 0
            if last_move_at:
                try:
                    last_dt = datetime.fromisoformat(last_move_at.replace('Z', '+00:00'))
                    stale_minutes = int((time.time() - last_dt.timestamp()) / 60)
                except Exception:
                    stale_minutes = 0
            if stale_minutes >= STALE_LOSER_TIMEOUT_MINUTES:  # Cut losers faster
                reason = f"stalled_loser_pnl{live_pnl:+.1f}%_spd{speed_pctl:.0f}_vel{vel_5m:+.3f}%_{stale_minutes}m"
                return True, reason

    # ── Stale winner: pnl > +1% AND stalled for 30+ min ────────────────────
    if live_pnl >= STALE_WINNER_MIN_PROFIT:
        if is_stalled:
            stale_minutes = 0
            if last_move_at:
                try:
                    last_dt = datetime.fromisoformat(last_move_at.replace('Z', '+00:00'))
                    stale_minutes = int((time.time() - last_dt.timestamp()) / 60)
                except Exception:
                    stale_minutes = 0
            if stale_minutes >= STALE_WINNER_TIMEOUT_MINUTES:  # Give winners more time
                reason = f"stalled_winner_pnl{live_pnl:+.1f}%_spd{speed_pctl:.0f}_vel{vel_5m:+.3f}%_{stale_minutes}m"
                return True, reason

    return False, ""


# ─── Trade Operations ─────────────────────────────────────────────────────────

# ─── Signal Quality Tracking ──────────────────────────────────────────────────

SIGNAL_DB = RUNTIME_DB

def _ensure_signal_outcomes_table():
    """Create signal_outcomes table if it doesn't exist. Add trade_id/regime columns if missing."""
    import sqlite3
    conn = None
    try:
        conn = sqlite3.connect(SIGNAL_DB)
        c = conn.cursor()
        c.execute("""
            CREATE TABLE IF NOT EXISTS signal_outcomes (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                token TEXT NOT NULL,
                direction TEXT NOT NULL,
                signal_type TEXT NOT NULL,
                is_win INTEGER NOT NULL,
                pnl_pct REAL NOT NULL,
                pnl_usdt REAL NOT NULL,
                confidence REAL,
                trade_id INTEGER,
                regime TEXT,
                created_at TEXT DEFAULT CURRENT_TIMESTAMP,
                closed_at TEXT DEFAULT CURRENT_TIMESTAMP
            )
        """)
        # Add trade_id column if missing from existing table
        try:
            c.execute("SELECT trade_id FROM signal_outcomes LIMIT 1")
        except Exception:
            c.execute("ALTER TABLE signal_outcomes ADD COLUMN trade_id INTEGER")
        # Add regime column if missing from existing table (2026-09-01)
        try:
            c.execute("SELECT regime FROM signal_outcomes LIMIT 1")
        except Exception:
            c.execute("ALTER TABLE signal_outcomes ADD COLUMN regime TEXT")
        # Add thesis validation columns (2026-09-29 — Thesis Validation System)
        try:
            c.execute("SELECT thesis_validated FROM signal_outcomes LIMIT 1")
        except Exception:
            c.execute("ALTER TABLE signal_outcomes ADD COLUMN thesis_validated INTEGER DEFAULT NULL")
        try:
            c.execute("SELECT thesis_mfe FROM signal_outcomes LIMIT 1")
        except Exception:
            c.execute("ALTER TABLE signal_outcomes ADD COLUMN thesis_mfe REAL DEFAULT NULL")
        # P0 learning columns (2026-10-04): exit_reason, mfe/mae, entry RSI band.
        # PRAGMA table_info guard — same pattern as the trade_id/regime additions above.
        c.execute("PRAGMA table_info(signal_outcomes)")
        _sigout_cols = {row[1] for row in c.fetchall()}
        for _col, _coltype in (('exit_reason', 'TEXT'), ('mfe_pct', 'REAL'),
                               ('mae_pct', 'REAL'), ('entry_rsi_band', 'TEXT')):
            if _col not in _sigout_cols:
                c.execute(f"ALTER TABLE signal_outcomes ADD COLUMN {_col} {_coltype}")
        c.execute("""
            CREATE INDEX IF NOT EXISTS idx_sigout_token ON signal_outcomes(token, direction)
        """)
        c.execute("""
            CREATE INDEX IF NOT EXISTS idx_sigout_stype ON signal_outcomes(signal_type)
        """)
        c.execute("""
            CREATE INDEX IF NOT EXISTS idx_sigout_regime ON signal_outcomes(regime)
        """)
        conn.commit()
    except Exception as e:
        log(f"[Position Manager] signal_outcomes table error: {e}")
    finally:
        if conn:
            try:
                conn.close()
            except Exception:
                pass


def get_signal_streak(token: str, direction: str, signal_type: str = None) -> Dict:
    """Get recent win/loss streak and streak-adjusted weight for a signal.

    Returns:
        streak: net wins - losses over last 20 outcomes (positive = hot, negative = cold)
        multiplier: 1.0 base, +0.1 per consecutive win, -0.1 per consecutive loss
                    Cap at 2.0x (very hot) and 0.5x (very cold)
        win_rate_20: win rate over last 20 outcomes
    """
    _ensure_signal_outcomes_table()
    import sqlite3
    conn = sqlite3.connect(SIGNAL_DB)
    c = conn.cursor()
    try:
        base_query = """
            SELECT is_win, pnl_pct FROM signal_outcomes
            WHERE token = ? AND direction = ?
        """
        if signal_type:
            base_query += " AND signal_type = ?"
            params = (token.upper(), direction.upper(), signal_type)
        else:
            params = (token.upper(), direction.upper())

        base_query += " ORDER BY id DESC LIMIT 20"
        c.execute(base_query, params)
        rows = c.fetchall()
        conn.close()

        if not rows:
            return {'streak': 0, 'multiplier': 1.0, 'win_rate_20': 0.5, 'n': 0}

        wins = sum(1 for r in rows if r[0])
        losses = len(rows) - wins
        streak = wins - losses

        # Streak multiplier: consecutive wins/losses at the tail
        # Walk backwards from most recent to find run length
        consecutive = 0
        direction_run = None
        for r in rows:
            if direction_run is None:
                direction_run = r[0]
                consecutive = 1
            elif r[0] == direction_run:
                consecutive += 1
            else:
                break

        # multiplier: +0.1 per consecutive win, -0.1 per consecutive loss, capped [0.5, 2.0]
        if direction_run == 1:  # last outcome was a win
            mult = min(2.0, 1.0 + (consecutive * 0.1))
        else:  # last outcome was a loss
            mult = max(0.5, 1.0 - (consecutive * 0.1))

        return {
            'streak': streak,
            'multiplier': round(mult, 2),
            'win_rate_20': round(wins / len(rows), 3),
            'n': len(rows),
            'consecutive': consecutive,
            'last_was_win': rows[0][0] if rows else None
        }
    except Exception as e:
        log(f"[Position Manager] get_signal_streak error: {e}")
        return {'streak': 0, 'multiplier': 1.0, 'win_rate_20': 0.5, 'n': 0}


def _bridge_signal_history_to_patterns(token: str, direction: str, trade_id: int,
                                       is_win: bool, compact_rounds: int = 0):
    """
    Bridge hot-set signal_history data → brain.trade_patterns.

    When a trade closes with compact_rounds >= 3, record the signal as a
    permanent pattern in brain.trade_patterns so survival knowledge persists
    beyond the 5-minute hot-set window.

    WIN  → positive pattern (survived AI review and turned profitable)
    LOSS → cautionary pattern (survived review but lost — weaker signal)
    """
    if compact_rounds < 3:
        return  # only record patterns from signals that survived >= 3 AI reviews

    try:
        import sqlite3 as _sqlite3
    except ImportError:
        return

    # Read signals from signal_history for this trade (trade_id when linked;
    # else recent survived rows for token+direction — trade_id set at open).
    sig_db = RUNTIME_DB
    try:
        conn_sig = _sqlite3.connect(sig_db, timeout=5)
        c_sig = conn_sig.cursor()
        c_sig.execute("""
            SELECT signal_type, compact_round, survived, score_before, score_after, reason
            FROM signal_history
            WHERE token=? AND direction=? AND survived=1
              AND (trade_id IS NULL OR trade_id=?)
            ORDER BY CASE WHEN trade_id=? THEN 0 ELSE 1 END, id DESC
            LIMIT 10
        """, (token.upper(), direction.upper(), trade_id, trade_id))
        rows = c_sig.fetchall()
        conn_sig.close()
    except Exception as e:
        log(f"[Position Manager] _bridge: failed to read signal_history: {e}")
        return

    if not rows:
        return  # no survival data

    # Write to brain.trade_patterns
    try:
        conn_brain = psycopg2.connect(**BRAIN_DB_DICT)
        try:
            cur_brain = conn_brain.cursor()

            for row in rows:
                sig_type, cround, survived, score_b, score_a, reason = row
                # Pattern name: direction + token + signal_type + outcome
                pattern_name = f"survival_{direction.lower()}_{token.lower()}_{sig_type}_{'win' if is_win else 'loss'}"
                is_positive = 1 if is_win else 0

                cur_brain.execute("""
                    INSERT INTO trade_patterns
                        (pattern_name, token, side, regime, is_positive, confidence,
                         adjustment, sample_count, reason, created_at)
                    VALUES (%s, %s, %s, %s, %s, %s, %s, 1, %s, NOW())
                    ON CONFLICT (token, side, regime, pattern_name) DO UPDATE SET
                        sample_count = trade_patterns.sample_count + 1,
                        is_positive = CASE
                            WHEN trade_patterns.is_positive = 1 THEN 1
                            WHEN trade_patterns.is_positive = 0 AND %s = 1 THEN 1
                            ELSE trade_patterns.is_positive END,
                        confidence = (trade_patterns.confidence * trade_patterns.sample_count + %s)
                                    / (trade_patterns.sample_count + 1),
                        last_seen = NOW(),
                        updated_at = NOW()
                """, (
                    pattern_name, token.upper(), direction.upper(), 'unknown',
                    is_positive,
                    0.7 if is_win else 0.4,
                    json.dumps({'compact_rounds': cround, 'score_before': score_b,
                                'score_after': score_a, 'survival_reason': reason}),
                    reason or 'no_reason',
                    is_positive,
                    0.7 if is_win else 0.4,
                ))

            conn_brain.commit()
            cur_brain.close()
            log(f"[Position Manager] _bridge: wrote {len(rows)} patterns for {token} {direction} ({'WIN' if is_win else 'LOSS'})")
        finally:
            conn_brain.close()
    except Exception as e:
        log(f"[Position Manager] _bridge: failed to write to trade_patterns: {e}")


def _record_signal_outcome(token: str, direction: str, pnl_pct: float, pnl_usdt: float,
                            signal_type: str = None, confidence: float = None,
                            net_pnl: float = None, trade_id: int = None):
    """Record outcome for a signal type so we can track win/loss streaks.
    
    win/loss is determined by net_pnl if provided (after fees), otherwise gross pnl_usdt.
    """
    _ensure_signal_outcomes_table()
    import sqlite3
    # BUG-42 fix: use net_pnl (after fees) for win/loss classification if available
    record_pnl = net_pnl if net_pnl is not None else pnl_usdt
    is_win = 1 if float(record_pnl or 0) > 0 else 0
    try:
        conn = sqlite3.connect(SIGNAL_DB)
        try:
            c = conn.cursor()
            # Dedup: skip if we already recorded this exact outcome in the last 5 min
            c.execute("""
                SELECT id FROM signal_outcomes
                WHERE token=? AND direction=? AND ABS(pnl_pct - ?) < 0.0001
                AND created_at > datetime('now', '-5 minutes')
            """, (token.upper(), direction.upper(), float(pnl_pct or 0)))
            if c.fetchone():
                log(f"[Signal Quality] Dedup: {signal_type or 'unknown'} {direction} {token} "
                      f"already recorded recently, skipping")
                return
            c.execute("""
                INSERT INTO signal_outcomes
                    (token, direction, signal_type, is_win, pnl_pct, pnl_usdt, confidence, trade_id)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            """, (token.upper(), direction.upper(),
                  signal_type or 'unknown', is_win,
                  float(pnl_pct or 0), float(pnl_usdt or 0), float(confidence or 0),
                  trade_id))
            conn.commit()
            log(f"[Signal Quality] {signal_type or 'unknown'} {direction} {token}: "
                  f"{'WIN' if is_win else 'LOSS'} (conf={confidence}, pnl={pnl_pct:+.2f}%)")
        finally:
            conn.close()
    except Exception as e:
        log(f"[Position Manager] _record_signal_outcome error: {e}")

    # FIX (2026-04-22): Also write loss cooldowns to PostgreSQL so signal_gen's
    # get_cooldown() can find them. get_cooldown() checks JSON FIRST (streak-based)
    # then falls back to PostgreSQL (flat 1h). Writing to both ensures coverage
    # even if JSON is empty/expired or the JSON-only path is bypassed.
    # HEDGE (2026-11-23): shadow hedge P&L must never block real re-entries —
    # this is the SECOND cooldown writer in the close path (first is guarded in
    # close_paper_position); found by the live-fire test leaking BTC:SHORT.
    if is_win == 0 and not str(signal_type or '').endswith('-hedge'):  # loss
        set_loss_cooldown(token, direction)


# ─── A/B Results Recording ─────────────────────────────────────────────────────

def _record_ab_close(token, direction, pnl_pct, pnl_usdt, experiment, sl_dist, net_pnl=None,
                     signal_type=None, confidence=None, trade_id=None):
    """Record trade close to ab_results table + signal_outcomes table.

    experiment can be:
      - A pipe-separated string: "sl-distance-test:SL1pct|entry-timing-test:IMMEDIATE|..."
      - A dict: {'experiment': 'sl-distance-test:SL1pct|...'}
      - A garbled JSON string (old format)

    net_pnl is the true PnL after Hyperliquid fees (0.045% per side on notional).
    Used for win/loss determination if provided.

    signal_type and confidence: if not provided, fetches from trades DB.
    """
    import psycopg2, json, re
    ab_data_present = bool(experiment and experiment != 'None')

    # ── Auto-fetch signal_type and confidence from trades DB if not provided ───
    if signal_type is None or confidence is None:
        try:
            conn_fetch = psycopg2.connect(**BRAIN_DB_DICT)
            cur_fetch = conn_fetch.cursor()
            cur_fetch.execute(
                "SELECT signal, confidence FROM trades WHERE token=%s AND server='Hermes' "
                "AND status IN ('closed','open') ORDER BY id DESC LIMIT 1",
                (token.upper(),))
            row = cur_fetch.fetchone()
            if row:
                if signal_type is None:
                    signal_type = row[0]  # e.g. 'conf-2s', 'rsi_confluence', etc.
                if confidence is None:
                    confidence = row[1]
            cur_fetch.close()
            conn_fetch.close()
        except Exception as fetch_err:
            log(f"[Position Manager] signal fetch fallback error: {fetch_err}")


    # Use net_pnl for win/loss and recording (or raw pnl_usdt if fees not available)
    record_pnl = net_pnl if net_pnl is not None else pnl_usdt
    is_win = float(record_pnl or 0) > 0

    # ── A/B Results recording — only if we have experiment data ─────────────
    if ab_data_present:
        # Normalize experiment to a plain string
        if isinstance(experiment, dict):
            exp_str = experiment.get('experiment', '')
        elif isinstance(experiment, str) and experiment.startswith('{'):
            try:
                exp_str = json.loads(experiment).get('experiment', '')
            except Exception:
                exp_str = experiment
        else:
            exp_str = str(experiment)

        # Parse test_name:variant_id pairs from pipe-separated string
        test_map = {}
        for part in exp_str.split('|'):
            if ':' in part:
                test_name, variant_id = part.split(':', 1)
                test_name = test_name.strip()
                variant_id = variant_id.strip()
                test_map[test_name] = variant_id

        try:
            conn = psycopg2.connect(**BRAIN_DB_DICT)
            cur = conn.cursor()
            for test_name, variant_id in test_map.items():
                if not test_name or not variant_id:
                    continue
                try:
                    cur.execute("""
                        INSERT INTO ab_results (test_name, variant_id, trades, wins, losses,
                                               total_pnl_pct, total_pnl_usdt, updated_at)
                        VALUES (%s, %s, 1, %s, %s, %s, %s, now())
                        ON CONFLICT (test_name, variant_id)
                        DO UPDATE SET
                            trades = ab_results.trades + 1,
                            wins = ab_results.wins + %s,
                            losses = ab_results.losses + %s,
                            total_pnl_pct = ab_results.total_pnl_pct + %s,
                            total_pnl_usdt = ab_results.total_pnl_usdt + %s,
                            win_rate_pct = CASE
                                WHEN ab_results.trades + 1 > 0
                                THEN (ab_results.wins + %s)::float / (ab_results.trades + 1) * 100
                                ELSE 0 END,
                            updated_at = now()
                    """, (test_name, variant_id,
                          1 if is_win else 0, 0 if is_win else 1,
                          float(pnl_pct or 0), float(record_pnl or 0),
                          1 if is_win else 0, 0 if is_win else 1,
                          float(pnl_pct or 0), float(record_pnl or 0),
                          1 if is_win else 0))
                    log(f"[Position Manager] AB UPSERT OK: test={test_name} variant={variant_id} is_win={is_win}")
                except Exception as ue:
                    import traceback; traceback.print_exc()
                    log(f"[Position Manager] AB UPSERT FAIL: test={test_name} variant={variant_id} — {ue}")
            conn.commit()
            cur.close(); conn.close()
        except Exception as e:
            import traceback; traceback.print_exc()
            log(f"[Position Manager] ab_results close error: {e}")

        # ── Also write to ab-tests.jsonl for the dashboard ─────────────────────
        for test_name, variant_id in test_map.items():
            if test_name and variant_id:
                try:
                    from hermes_ab_utils import record_ab_outcome
                    record_ab_outcome(
                        test_name,
                        variant_id,
                        "win" if is_win else "loss",
                        metric_value=float(pnl_pct or 0)
                    )
                except Exception as ab_e:
                    log(f"[Position Manager] ab_utils.record_ab_outcome error: {ab_e}")

    # Signal outcomes recording moved to line ~1184 (record_signal_outcome from signal_schema)
    # Loss cooldown handled there too — avoid double-recording to signal_outcomes


def _xmirror_pro_sz(pos, token):
    """Net size the tracked pro holds in `token` (hl_copy.trader_positions).

    Returns None when there is no evidence (no trader_wallet in metadata, no
    position row, or read error) — callers must treat None as 'hold', never
    as 'exit'. Sign convention: >0 long, <0 short.
    """
    meta = pos.get('signal_metadata') or pos.get('_signal_metadata')
    if isinstance(meta, str):
        try:
            meta = json.loads(meta)
        except (ValueError, TypeError):
            meta = None
    wallet = meta.get('trader_wallet') if isinstance(meta, dict) else None
    if not wallet:
        return None
    try:
        import sqlite3 as _sqlite3_xm
        from paths import HL_COPY_DB as _HL_COPY_DB_XM
        _conn_xm = _sqlite3_xm.connect(_HL_COPY_DB_XM, timeout=5)
        try:
            _row_xm = _conn_xm.execute(
                "SELECT sz FROM trader_positions WHERE wallet = ? AND coin = ?",
                (str(wallet), str(token).upper())).fetchone()
        finally:
            _conn_xm.close()
        return float(_row_xm[0]) if _row_xm else None
    except Exception:
        return None


def close_paper_position(trade_id: int, reason: str, exit_detail: str = None) -> bool:
    """Close a paper position via direct SQL UPDATE.

    P0 (2026-10-04): `reason` should be a CANONICAL exit label (e.g. 'hard_max_loss')
    — no per-trade numbers. Numeric detail goes in `exit_detail` (e.g.
    'hard_max_loss_pct=-1.04%') and is stored in exit_conditions, keeping
    exit_reason GROUP BY-able. No more [:20] truncation — column widened to TEXT.
    """
    conn = get_db_connection()
    if conn is None:
        return False

    try:
        cur = get_cursor(conn)
        now = datetime.now(timezone.utc)

        # Fetch trade details before closing
        cur.execute("""
            SELECT token, direction, entry_price, current_price,
                   pnl_pct, experiment, sl_distance, amount_usdt, signal,
                   hl_notional_usdt, leverage, open_time,
                   highest_price, lowest_price, entry_rsi_14
            FROM trades WHERE id = %s
        """, (trade_id,))
        row = cur.fetchone()
        if not row:
            conn.rollback()
            return False
        token = row['token']
        direction = row['direction']
        # [COPY-STALE] audit #268 shipped this guard ONLY in hl_fill_monitor's
        # copy_exit path, but live hl_copy phantoms close here via XMIRROR-EXIT
        # (position_manager, 2026-11-15 WLD x2 + ZRO = 1.1s, 0 log lines) —
        # one guard on the shared close covers every caller. Log-only.
        try:
            _cs_ot = row['open_time']
            if _cs_ot is not None:
                if _cs_ot.tzinfo is None:
                    _cs_ot = _cs_ot.replace(tzinfo=timezone.utc)
                _cs_age = (now - _cs_ot).total_seconds()
                if _cs_age < 5:
                    log(f"  [COPY-STALE] trade #{trade_id} {token} closed {_cs_age:.1f}s after open "
                        f"(signal={row['signal']}, reason={reason}) — phantom mirror, "
                        f"pro had already exited in our poll window")
        except Exception:
            pass
        entry_price = float(row['entry_price'] or 0)
        current_price = float(row['current_price'] or entry_price)
        # Bug-fix (2026-05-20): `or` treated 0.0 as falsy → phantom $50 fee base.
        # Use explicit None check so 0.0 is kept as real data.
        amount_usdt = float(row['amount_usdt']) if row['amount_usdt'] is not None else DEFAULT_TRADE_SIZE_USDT
        # calc_notional: use actual HL notional if recorded, else fall back to amount_usdt * leverage.
        # Bug-fix (2026-05-20): `if row['hl_notional_usdt']` treated 0.0 as falsy — 
        # an HL trade with $0 notional (theoretical) or NULL both need the fallback.
        # Bug-fix (2026-08-21): amount_usdt is MARGIN, not notional. Multiply by leverage
        # to get actual position size when hl_notional_usdt is missing.
        # Bug-fix (2026-08-22): SELECT now includes 'leverage' column.
        # Previous SELECT was missing it, so row.get('leverage') returned None
        # and defaulted to 10 — inflating pnl_pct by 2x for 5x trades.
        leverage = float(row['leverage']) if row['leverage'] is not None else 10
        if row['hl_notional_usdt'] is not None:
            calc_notional = float(row['hl_notional_usdt'])
        else:
            calc_notional = amount_usdt * leverage
        # FIX 2026-10-06: capture STORED pnl_pct before current_price recompute.
        # current_price reverts at close → raw_move≈0 → pnl_pct overwritten to ~0,
        # losing the real leveraged % (IO: stored -3.5731 became ~0 at close).
        try:
            _pnl_pct_stored = float(row['pnl_pct']) if row['pnl_pct'] is not None else 0.0
        except Exception:
            _pnl_pct_stored = 0.0
        # Dust guard: hl_notional <$1 is not a real position size — use margin basis.
        _hl_notional = float(row['hl_notional_usdt']) if row['hl_notional_usdt'] is not None else None
        _notional_for_pnl = calc_notional
        if _hl_notional is not None and 0 < _hl_notional < 1.0 and amount_usdt > 0:
            _notional_for_pnl = amount_usdt * leverage  # paper margin×lev, not HL dust
        experiment = row['experiment']
        sl_dist = row['sl_distance']
        signal_type = row['signal']  # fallback for record_signal_outcome
        # HEDGE twin rows (spec 2026-11-23): their P&L is shadow/counterfactual —
        # it must never drive REAL risk controls (loss cooldown, streaks,
        # loss-direction analysis). Exits/trail still run normally.
        _is_hedge_row = str(signal_type or '').endswith('-hedge')
        # P0 (review fix #4): capture entry RSI NOW — the HL-realized-pnl backfill
        # below rebinds `row` to a 2-column fetch, which would shadow this value
        # and null entry_rsi_band on exactly the live (HL-confirmed) closes.
        try:
            _entry_rsi_raw = row['entry_rsi_14']
        except Exception:
            _entry_rsi_raw = None

        # BUG-FIX (2026-04-19): 'confidence' was never fetched in this function scope
        # causing "name 'confidence' is not defined" errors in record_signal_outcome.
        # Fix: fetch confidence from the trades table alongside signal_type.
        try:
            cur.execute("SELECT confidence FROM trades WHERE id = %s", (trade_id,))
            conf_row = cur.fetchone()
            confidence = float(conf_row['confidence'] or 0) if conf_row and conf_row['confidence'] else None
        except Exception:
            confidence = None

        # ── Fee calculation ──────────────────────────────────────────
        # Hyperliquid charges 0.045% per side on NOTIONAL value
        TAKER_FEE = 0.00045
        # Bug-fix (2026-08-22): SELECT now includes 'leverage' column.
        # Previous SELECT was missing it, so row.get('leverage') returned None
        # and defaulted to 10 — inflating pnl_pct by 2x for 5x trades.
        leverage = float(row['leverage']) if row['leverage'] is not None else 10
        entry_fee_paid = float(row.get('entry_fee') or 0)
        # BUG-099 residue fix (2026-11-22): the fee base is NOTIONAL, never the
        # PnL calc_notional — calc_notional's amount_usdt*leverage fallback (hl
        # NULL) inflated fee_total by EXACTLY the leverage (3/5/10x) on 76 closes
        # post-8/22. fee_notional() = hl_notional_usdt else amount_usdt, no lev.
        notional = fee_notional(row['hl_notional_usdt'], amount_usdt)

        # If entry_fee was never recorded, calculate it now
        if entry_fee_paid == 0 and notional > 0:
            entry_fee_paid = notional * TAKER_FEE

        exit_fee = notional * TAKER_FEE
        fee_total = entry_fee_paid + exit_fee

        # Calculate pnl_usdt at close (direction-aware)
        # pnl_pct = leveraged return (raw price move × leverage)
        # pnl_usdt = calc_notional * raw_price_move (proportional to actual HL capital)
        # calc_notional = hl_notional_usdt when set, else amount_usdt * leverage.
        if direction == 'LONG':
            raw_move = ((current_price - entry_price) / entry_price * 100) if entry_price > 0 else 0
        else:
            raw_move = ((entry_price - current_price) / entry_price * 100) if entry_price > 0 else 0
        pnl_usdt = calc_notional * (abs(raw_move) / 100) * (1 if raw_move >= 0 else -1)
        pnl_usdt_val = float(pnl_usdt or 0)
        # pnl_pct = leveraged return (what dashboard displays)
        pnl_pct = raw_move * leverage

        # Net PnL after fees
        net_pnl = pnl_usdt_val - fee_total

        # ── Trigger loss cooldown (incremental: 2h → 4h → 8h per consecutive loss) ──
        # FIX (2026-04-05): if pnl_usdt is 0 but reason contains a realized PnL%
        # (e.g. "trailing_exit_-0.55%"), use that to determine loss/win.
        # close_paper_position() uses current_price which may have reverted to entry
        # by the time the exit is processed, losing the realized PnL info.
        # Bug-20 fix: use tolerance instead of strict == 0 (float comparison).
        if abs(pnl_usdt_val) < 0.01 and reason:
            import re
            # P0 (review fix #2): search ONLY exit_detail — canonical labels carry no
            # number, and legacy reason strings (macd indicator %, rr_engine levels)
            # are NOT pnl. exit_detail is written only by canonicalized call sites
            # and holds the genuine exit pnl% — identical extraction to the old
            # truncated-reason behavior for those sites; legacy sites with
            # exit_detail=None get no override (hype_realized fallback), same as before.
            # P0 (review fix #2/#3, final): extract ONLY from LABELED fields
            # (pnl=, _pct=, now=, profit=) — never from arbitrary %-numbers, so
            # macd indicator distance %, rr_engine price levels, candles=, h=
            # can never override the recorded pnl. Canonicalized sites label their
            # pnl field explicitly (hard_max_loss_pct=, time_exit pnl=, peak_exit
            # now=, ride_it profit=…).
            m = re.search(r'(?:pnl=|_pct=|now=|profit=)([+-]?\d+(?:\.\d+)?)%', exit_detail) if exit_detail else None
            if m:
                pnl_pct_from_reason = float(m.group(1))
                # pnl_pct_from_reason is the realized pnl% at time of exit
                pnl_usdt_val = calc_notional * (abs(pnl_pct_from_reason) / 100) * (1 if pnl_pct_from_reason >= 0 else -1)
                pnl_pct = pnl_pct_from_reason  # also correct the stored pnl_pct
                # BUG-49 fix: net_pnl must be kept in sync after reason override
                net_pnl = pnl_usdt_val - fee_total
            else:
                # FIX (2026-05-17): reason has no PnL% pattern (e.g. "atr_sl_hit").
                # Fall back to hype_realized_pnl_usdt if available — this captures
                # the actual HL fill price which doesn't revert like current_price does.
                # hype_realized_pnl_usdt is set by the guardian after HL fills confirm,
                # so it reflects true realized loss/profit.
                try:
                    cur.execute("SELECT hype_realized_pnl_usdt FROM trades WHERE id=%s", (trade_id,))
                    hr_row = cur.fetchone()
                    if hr_row and hr_row['hype_realized_pnl_usdt'] is not None:
                        hype_val = float(hr_row['hype_realized_pnl_usdt'])
                        if hype_val != 0:
                            pnl_usdt_val = round(hype_val, 4)
                            # Compute pnl_pct from the corrected pnl_usdt
                            if calc_notional > 0:
                                pnl_pct = round(pnl_usdt_val / calc_notional * 100, 4)
                            net_pnl = pnl_usdt_val - fee_total
                except Exception:
                    pass  # Keep pnl_usdt_val=0 if fallback also fails
        is_loss = pnl_usdt_val < 0
        log(f"[Position Manager] close_paper_position trade_id={trade_id} reason='{reason}' "
              f"pnl_usdt_val={pnl_usdt_val} is_loss={is_loss}")
        if is_loss:
            if _is_hedge_row:
                log(f"[Position Manager] trade_id={trade_id} HEDGE row — skipping "
                    f"loss cooldown / direction analysis (shadow P&L never gates real trades)")
            else:
                log(f"[Position Manager] >>> LOSS DETECTED — calling set_loss_cooldown({token}, {direction})")
                set_loss_cooldown(token, direction)
                log(f"[Position Manager] >>> set_loss_cooldown returned — verify in loss_cooldowns.json")
                # Post-mortem: if we lost on a direction, was the market moving against us first?
                _analyze_loss_direction(token, direction, entry_price, current_price)
        else:
            # SENTINEL: Check if hype_realized_pnl_usdt has a hidden loss that we missed
            try:
                cur.execute("SELECT hype_realized_pnl_usdt FROM trades WHERE id=%s", (trade_id,))
                hr_row = cur.fetchone()
                if hr_row and hr_row['hype_realized_pnl_usdt'] is not None:
                    hype_val = float(hr_row['hype_realized_pnl_usdt'])
                    if hype_val < 0:
                        log(f"[Position Manager] ⚠️  ALERT: is_loss=False but hype_realized_pnl_usdt={hype_val} < 0 — cooldown may be missed!")
                        log(f"[Position Manager] ⚠️  This means the loss was confirmed by HL but not recorded in cooldown! Calling set_loss_cooldown as fallback.")
                        if not _is_hedge_row:   # HEDGE defense-in-depth: shadow never gates
                            set_loss_cooldown(token, direction)
            except Exception:
                pass

        # ── Trigger win: clear loss streak since WIN confirms this was the right direction ──
        is_win = pnl_usdt_val > 0
        if is_win and LOSS_STREAK_RESET_WIN and not _is_hedge_row:
            clear_loss_streak(token, direction)

        # ── Compute MFE/MAE — price history first, tracked extremes fallback ──
        # P0 (2026-10-04): _compute_mfe_mae reads signals_hermes.db price_history
        # and returns None when no rows exist (the common case — only ~7% coverage).
        # Fallback: compute from highest_price/lowest_price maintained by the
        # trailing logic on every cycle — direction-aware, same formulas as the
        # brain-DB backfill. MFE/MAE now get written on EVERY close.
        mfe_pct_val, mae_pct_val, mfe_price_val, mae_price_val = None, None, None, None
        try:
            trade_open_time = row['open_time']
            if trade_open_time and entry_price > 0:
                from hl_sync_guardian import _compute_mfe_mae
                mfe_pct_val, mae_pct_val, mfe_price_val, mae_price_val = _compute_mfe_mae(
                    token, direction, entry_price, trade_open_time, now
                )
        except Exception as _mfe_e:
            pass  # non-fatal — MFE is nice-to-have, don't block trade close
        try:
            _hp = float(row['highest_price'] or 0)
            _lp = float(row['lowest_price'] or 0)
            if entry_price > 0 and (mfe_pct_val is None or mae_pct_val is None):
                if str(direction).upper() == 'LONG':
                    if mfe_pct_val is None and _hp > 0:
                        mfe_pct_val = (_hp - entry_price) / entry_price * 100
                        mfe_price_val = _hp
                    if mae_pct_val is None and _lp > 0:
                        mae_pct_val = (entry_price - _lp) / entry_price * 100
                        mae_price_val = _lp
                else:  # SHORT
                    if mfe_pct_val is None and _lp > 0:
                        mfe_pct_val = (entry_price - _lp) / entry_price * 100
                        mfe_price_val = _lp
                    if mae_pct_val is None and _hp > 0:
                        mae_pct_val = (_hp - entry_price) / entry_price * 100
                        mae_price_val = _hp
        except Exception:
            pass  # non-fatal

        # exit_conditions carries the numeric detail; exit_reason stays canonical
        _exit_conditions = f"{reason} {exit_detail}" if exit_detail else reason
        cur.execute("""
            UPDATE trades
            SET status = 'closed',
                close_time = %s,
                close_reason = %s,
                exit_reason = %s,
                exit_price = %s,
                pnl_pct = %s,
                pnl_usdt = %s,
                fees = %s,
                is_guardian_close = FALSE,
                hype_realized_pnl_usdt = %s,
                hype_realized_pnl_pct = %s,
                exit_conditions = %s,
                trade_duration = EXTRACT(EPOCH FROM (%s::timestamp - open_time)),
                mfe_pct = %s, mae_pct = %s, mfe_price = %s, mae_price = %s
            WHERE id = %s AND status = 'open'
        """, (now, reason, reason, current_price,
              round(pnl_pct, 4), round(pnl_usdt_val, 4),
              json.dumps({'entry_fee': round(entry_fee_paid, 6), 'exit_fee': round(exit_fee, 6), 'fee_total': round(fee_total, 6), 'net_pnl': round(net_pnl, 6)}),
              None, None,  # hype_realized_pnl_* will be backfilled after HL confirms
              _exit_conditions,
              now, mfe_pct_val, mae_pct_val, mfe_price_val, mae_price_val,
              trade_id))
        if cur.rowcount == 0:
            log(f"[Position Manager] Dedup: trade {trade_id} already closed, skipping")
            conn.rollback()
            return False
        # DB UPDATE done — commit immediately to release row lock.
        # Guardian may need to update the same row; long transactions cause deadlocks.
        # If HL close fails, guardian sync will catch it next cycle.
        conn.commit()
        log(f"[Position Manager] Closed trade {trade_id} ({reason})")

        # ── ARM-GAP instrumentation (brain_auditor 2026-10-20, zero-behavior) ──
        # 45T/14d closed with MFE>=0.40, trailing_activated=FALSE, negative pnl
        # (giveback cohort, -$3.26). Logs whether trail never registered the arm.
        # EXT #44: + peak-trail counterfactual estimate (D=0.3% from mfe_price) —
        # 7d trades-level: 24T saved +85.6pts vs 15T FK -70.9pts = NET +14.7pts
        # (fragile, IMX outlier carries it; needs candle OOS before any flip).
        # UNITS + TEMPORAL (brain_auditor #222, bug_hunter-audited):
        #   peakTrail@ = UNLEVERAGED price-move % —
        #       (mfe_price*(1-UGB_PT_DISTANCE_PCT/100)/entry-1)*100, no leverage.
        #   pnl=       = local pnl_pct at close-time commit (raw_move x leverage).
        #   pg_pnl_pct = trades.pnl_pct read back IMMEDIATELY after that commit —
        #       at this instant it EQUALS pnl= (same write). It is logged as a
        #       BASELINE so a later PG query can measure the post-close rewrite:
        #       hl_sync_guardian._backfill_hl_pnl_recent_closes() overwrites
        #       pnl_pct with HL-fill ground truth >=30s after close
        #       (measured XPL #16731 close-time -4.15 -> PG -2.90;
        #        FARTCOIN #16739 -5.30 -> -3.71; ~43%).
        #   NEVER pair peakTrail@ (price %) with pnl=/pg_pnl_pct (leveraged %) in
        #   money math — #193 units landmine, third sighting. Money truth =
        #   a POST-backfill PG query, not this line.
        try:
            if mfe_pct_val is not None and float(mfe_pct_val) >= 0.40 and float(pnl_pct) < 0:
                cur.execute("SELECT trailing_activated, mfe_price, entry_price, pnl_pct FROM trades WHERE id=%s", (trade_id,))
                _ag_row = cur.fetchone()
                # FIX (brain_auditor 2026-10-21): cur is RealDictCursor — row is
                # dict-like; integer index [0]/[1]/[2] raised KeyError, swallowed
                # by except:pass, so ARM-GAP never logged (CRV #16318 miss).
                if _ag_row and not _ag_row['trailing_activated']:
                    _ag_pt = ""
                    try:
                        _ag_mfe_p, _ag_entry = float(_ag_row['mfe_price'] or 0), float(_ag_row['entry_price'] or 0)
                        if _ag_mfe_p > 0 and _ag_entry > 0:
                            _ag_d = UGB_PT_DISTANCE_PCT / 100.0  # was hardcoded 0.3% — tracks the live constant (widened 0.45 2026-10-28)
                            if str(direction).upper() == 'LONG':
                                _ag_cf = (_ag_mfe_p * (1 - _ag_d) / _ag_entry - 1) * 100
                            else:
                                _ag_cf = (1 - _ag_mfe_p * (1 + _ag_d) / _ag_entry) * 100
                            _ag_pt = f" peakTrail@{UGB_PT_DISTANCE_PCT:.2f}%={_ag_cf:+.2f}%"
                    except Exception:
                        pass
                    try:
                        _ag_raw = _ag_row['pnl_pct']
                        _ag_pgs = " pg_pnl_pct=NA" if _ag_raw is None else f" pg_pnl_pct={float(_ag_raw):+.2f}%"
                    except Exception:
                        _ag_pgs = " pg_pnl_pct=NA"
                    log(f"  [ARM-GAP] {token} {direction} MFE={float(mfe_pct_val):.2f}% trail=FALSE exit={reason} pnl={float(pnl_pct):+.2f}%{_ag_pgs}{_ag_pt} trade={trade_id}")
        except Exception as _ag_e:
            log(f"  [ARM-GAP-ERROR] trade={trade_id}: {_ag_e}")

        # ── AUDIT: Log trade close ───────────────────────────────────────────
        try:
            from audit_logger import trade_close
            trade_close(trade_id=int(trade_id),
                        token=token.upper(), direction=direction,
                        entry_price=float(entry_price),
                        exit_price=float(current_price),
                        pnl_usdt=float(pnl_usdt_val),
                        pnl_pct=float(pnl_pct),
                        close_reason=reason,
                        hype_realized_pnl_usdt=None,
                        is_loss=bool(is_loss),
                        source='position_manager')
        except Exception as _a:
            pass

        # ── Mirror to Hyperliquid (real trade) ───────────────────────
        # Commit DB FIRST, then close on HL. This prevents the worst-case scenario
        # where HL closes but DB rollback leaves them permanently divergent.
        # If DB commit succeeds but HL close fails → hype-sync catches it next run.
        # If DB commit fails → rollback (safe), HL is still open for retry.
        # Capture HL exit info for backfill — but don't let errors prevent DB commit
        hl_exit_info = None
        # FIX (2026-10-17, bug_hunter HIGH): close mirror no longer gated by
        # vacation pause marker — only by the LIVE_TRADING_ENABLED constant.
        # A pause gates opens only; protective exits must always mirror to HL
        # or DB/HL diverge (DB close commits, HL position stays open).
        if _is_hedge_row:
            # HEDGE twin (spec 2026-11-23): NEVER touch the main account's HL
            # state. mirror_close / cancel_all_open_orders act BY TOKEN on the
            # main account — running them for a hedge row would close the main
            # leg's real position and cancel its trigger orders. Shadow rows
            # have no HL position of their own; account-2 live routing is a
            # separate, not-yet-built path (hedge_leg refuses live mode).
            pass
        elif HYPE_AVAILABLE and LIVE_TRADING_ENABLED:
            hype_token = hype_coin(token)
            # DB already committed above — row lock released

            # ── Best-effort HL order cleanup for ATR hits ─────────────────────
            # If closing due to ATR SL/TP hit, cancel any stale HL trigger orders
            # so they don't fire after the position is already closed.
            # This is best-effort: failures don't block the mirror_close.
            if reason in ('atr_sl_hit', 'atr_tp_hit',
                          'manual_sl_hit', 'manual_tp_hit', 'manual_trail_hit'):
                try:
                    from hyperliquid_exchange import cancel_all_open_orders as _cancel_all
                    cleanup = _cancel_all(hype_token)
                    if cleanup.get('cancelled'):
                        log(f"  [ATR CLEANUP] Cancelled {len(cleanup['cancelled'])} stale HL orders for {hype_token}")
                    if cleanup.get('errors'):
                        for e in cleanup['errors']:
                            log(f"  [ATR CLEANUP] Warning: {e}")
                except Exception as cleanup_err:
                    log(f"  [ATR CLEANUP] Failed to cancel stale orders for {hype_token}: {cleanup_err}")

            try:
                hl_exit_info = mirror_close(hype_token, direction)
                if isinstance(hl_exit_info, dict) and hl_exit_info.get('deferred'):
                    log(f"[Position Manager] HYPE mirror_close DEFERRED: {hype_token} — {hl_exit_info.get('message')}")
                else:
                    log(f"[Position Manager] HYPE mirror_close SUCCESS: {hype_token}")
            except RuntimeError as me:
                log(f"[Position Manager] HYPE mirror_close FAILED (DB committed, HL still open): {me}")
                log(f"[Position Manager] hype-sync will reconcile on next run")
                hl_exit_info = None
            except Exception as me:
                log(f"[Position Manager] HYPE mirror_close ERROR (DB committed, HL still open): {me}")
                log(f"[Position Manager] hype-sync will reconcile on next run")
                hl_exit_info = None
        elif HYPE_AVAILABLE:
            # Live trading OFF → paper only
            log(f"[Position Manager] Live trading OFF — paper close only (no HL)")
            conn.commit()
        else:
            # No HYPE available at all
            conn.commit()

        # ── Backfill HL ground truth after close ───────────────────
        # mirror_close returns {success, hl_exit_price, hl_realized_pnl} — backfill
        # these into hype_realized_pnl_* columns for ground-truth PnL.
        # Bug-3 fix: check success key explicitly, not dict truthiness (empty dict is falsy).
        # Bug-F fix: wrap in try/finally to prevent connection leak on partial failure.
        hl_exit_price_used = None  # Track HL exit price for signal_outcomes
        # (bug_hunter finding 5, noted): a DEFERRED row closes with paper pnl
        # and hype_realized_pnl=NULL, while the LAST row's close backfills the
        # WHOLE merged position's HL realized pnl onto itself — group sums
        # overstate by the deferred row's share, and the #391 netted-sibling
        # reconcile only pairs rows closing within 15s (deferral-separated
        # exits won't meet it). Exposure safety wins; widen #391's pairing
        # window or allocate by notional when the adds become frequent.
        if hl_exit_info and hl_exit_info.get('success') and hl_exit_info.get('hl_realized_pnl') is not None:
            try:
                conn2 = get_db_connection()
                if conn2:
                    try:
                        cur2 = conn2.cursor()
                        hl_rp = hl_exit_info.get('hl_realized_pnl', 0)
                        hl_ep = hl_exit_info.get('hl_exit_price')
                        hl_exit_price_used = hl_ep  # Save for signal_outcomes
                        # Use stored amount_usdt for pct calculation
                        cur2.execute(
                            "SELECT amount_usdt, hl_notional_usdt FROM trades WHERE id=%s",
                            (trade_id,))
                        # P0 (review fix #4): renamed row → hl_row; the outer `row`
                        # (full trade fetch) must survive for entry_rsi_14 reads below
                        hl_row = cur2.fetchone()
                        # Bug-fix (2026-05-20): same 0.0-falsy issue — use explicit None check.
                        amt = float(hl_row[0]) if hl_row and hl_row[0] is not None else DEFAULT_TRADE_SIZE_USDT
                        # Bug-fix (2026-08-21): fallback must include leverage (amt alone = margin, not notional)
                        calc_notional = float(hl_row[1]) if hl_row and hl_row[1] is not None else amt * leverage
                        hype_pct = round(hl_rp / calc_notional * 100, 4) if calc_notional else 0
                        cur2.execute("""
                            UPDATE trades SET
                                hype_realized_pnl_usdt = %s,
                                hype_realized_pnl_pct = %s,
                                exit_price = COALESCE(%s, exit_price)
                            WHERE id=%s
                        """, (round(hl_rp, 4), hype_pct, hl_ep, trade_id))
                        conn2.commit()
                        log(f"[Position Manager] Backfilled HL realized_pnl={hl_rp:+.4f} "
                              f"({hype_pct:+.4f}%) for trade {trade_id}")
                    finally:
                        cur2.close()
                        conn2.close()
            except Exception as e:
                log(f"[Position Manager] HL backfill failed (non-fatal): {e}")

        # ── PG-NETTED sibling reconciliation (brain_auditor #391) ──────────────
        # One HL position = ONE realized pnl. When a same token+direction
        # sibling closed within 15s, both PG rows map to the SAME HL close:
        # leader (lower id) books ground truth, the other row books 0.
        # Without this the group sum lands at N x truth (pg_netted_audit
        # measured 5/8 historical groups wrong, +0.65 USDT/30d overstatement).
        # Runs regardless of mirror_close success — truth is read from
        # whichever sibling already carries hype_realized_pnl_usdt.
        # Known limit: signal_outcomes/ab_results keep their pre-reconcile
        # values (trades table is the source of truth); paper groups with no
        # hype on either row are left untouched (audit can still see them).
        try:
            # Aliased columns: cur is RealDictCursor (position_manager.py:405) —
            # duplicate bare column names collapse and tuple-unpack silently
            # fails (bug_hunter #391 finding 1).
            # Open-window overlap in the JOIN: sequential re-entries that close
            # within 15s but never co-exist are NOT one netted position
            # (finding 3, AAVE #12472/#12473 repro).
            cur.execute("""
                SELECT s.id AS s_id,
                       s.hype_realized_pnl_usdt AS s_hype,
                       t.hype_realized_pnl_usdt AS t_hype,
                       COALESCE(s.hl_notional_usdt, s.amount_usdt * s.leverage) AS s_not,
                       COALESCE(t.hl_notional_usdt, t.amount_usdt * t.leverage) AS t_not,
                       s.leverage AS s_lev,
                       t.leverage AS t_lev
                FROM trades t
                JOIN trades s ON s.token = t.token AND s.direction = t.direction
                             AND s.id <> t.id AND s.status = 'closed'
                             AND s.open_time < t.close_time
                             AND t.open_time < s.close_time
                WHERE t.id = %s AND t.status = 'closed'
                  AND ABS(EXTRACT(EPOCH FROM (s.close_time - t.close_time))) < 15
                ORDER BY s.id
                LIMIT 1
            """, (trade_id,))
            _pg_sib = cur.fetchone()
            if _pg_sib:
                _s_id = _pg_sib['s_id']
                _s_hype = _pg_sib['s_hype']
                _t_hype = _pg_sib['t_hype']
                _s_not = _pg_sib['s_not']
                _t_not = _pg_sib['t_not']
                _s_lev = _pg_sib['s_lev']
                _t_lev = _pg_sib['t_lev']
                # Both stamped with DIFFERENT truth = two distinct HL positions
                # (netted groups carry identical hype on every row) -> leave alone.
                _distinct = (_t_hype is not None and _s_hype is not None
                             and abs(float(_t_hype) - float(_s_hype)) > 1e-9)
                _pg_truth = None if _distinct else (
                    _t_hype if _t_hype is not None else _s_hype)
                if _pg_truth is not None:
                    _pg_self_is_leader = (trade_id < _s_id)
                    _leader_id = trade_id if _pg_self_is_leader else _s_id
                    _zero_id = _s_id if _pg_self_is_leader else trade_id
                    _lead_not = _t_not if _pg_self_is_leader else _s_not
                    _lead_lev = _t_lev if _pg_self_is_leader else _s_lev
                    # pnl_pct = truth / notional * 100 * leverage (leveraged %,
                    # matches hype close convention verified vs 10 normal closes).
                    # Notional fallback = amount_usdt * leverage (margin -> notional),
                    # NOT bare amount_usdt (finding 5: bare margin + *lev = 5-10x pct).
                    _lead_pct = (round(float(_pg_truth) / float(_lead_not)
                                       * 100 * int(_lead_lev or 1), 4)
                                 if _lead_not else 0)
                    cur.execute(
                        "UPDATE trades SET pnl_usdt=%s, pnl_pct=%s "
                        "WHERE id=%s AND status='closed'",
                        (round(float(_pg_truth), 4), _lead_pct, _leader_id))
                    cur.execute(
                        "UPDATE trades SET pnl_usdt=0, pnl_pct=0 "
                        "WHERE id=%s AND status='closed'",
                        (_zero_id,))
                    conn.commit()
                    log(f"[Position Manager] [PG-NETTED] reconciled #{_leader_id}+#{_zero_id} "
                        f"{token} {direction}: leader books truth={float(_pg_truth):+.4f}, "
                        f"sibling books 0 (one HL position = one pnl, #391)")
        except Exception as e:
            log(f"[Position Manager] [PG-NETTED] sibling reconcile skipped (non-fatal): {e}")

        # Record to ab_results on close — wrap with verbose logging so failures are never silent
        ab_errors = []
        if experiment and sl_dist:
            exp_str = ''
            if isinstance(experiment, dict):
                exp_str = experiment.get('experiment', '')
            elif isinstance(experiment, str) and experiment.startswith('{'):
                import json as _json
                try:
                    exp_str = _json.loads(experiment).get('experiment', '')
                except Exception as _e:
                    exp_str = experiment
                    ab_errors.append(f"json parse fail: {_e}")
            else:
                exp_str = str(experiment)
        # ── Always record outcome (A/B + signal_outcomes) — single call ─────────
        # _record_ab_close handles both: A/B data if present, signal_outcomes always
        _record_ab_close(token, direction, pnl_pct, pnl_usdt, experiment, sl_dist, net_pnl=net_pnl, trade_id=trade_id)

        # ── Signal outcomes via signal_schema (with real PnL) ────────────────────
        # Use net_pnl (after fees) as the authoritative PnL for the outcomes table
        # If HL exit price is available, use it for accurate PnL calculation
        if hl_exit_price_used and hl_exit_price_used > 0 and entry_price > 0:
            # Calculate PnL using actual HL exit price
            if direction == 'LONG':
                hl_pnl_pct = ((hl_exit_price_used - entry_price) / entry_price * 100)
            else:
                hl_pnl_pct = ((entry_price - hl_exit_price_used) / entry_price * 100)
            hl_pnl_usdt = calc_notional * (abs(hl_pnl_pct) / 100) * (1 if hl_pnl_pct >= 0 else -1)
            # Use HL PnL if available, otherwise fall back to calculated PnL
            actual_pnl_usdt = hl_pnl_usdt if hl_pnl_usdt is not None else (net_pnl if net_pnl is not None else pnl_usdt_val)
            actual_pnl_pct = hl_pnl_pct if hl_pnl_pct is not None else ((actual_pnl_usdt / calc_notional * 100) if calc_notional > 0 else pnl_pct)
            log(f"[Position Manager] Using HL exit price ${hl_exit_price_used:.4f} for signal_outcomes "
                  f"(HL PnL: {hl_pnl_pct:+.4f}%, ${hl_pnl_usdt:+.4f})")
        else:
            actual_pnl_usdt = net_pnl if net_pnl is not None else pnl_usdt_val
            # Use calc_notional for % calculation — reflects actual HL capital deployed
            actual_pnl_pct = (actual_pnl_usdt / calc_notional * 100) if calc_notional > 0 else pnl_pct
        
        try:
            # P0 (2026-10-04): populate learning columns — exit_reason (canonical),
            # mfe/mae (price-history or tracked-extremes), entry RSI band.
            try:
                from signal_schema import rsi_band_label as _rsi_band
            except ImportError:
                _rsi_band = lambda r: None  # noqa: E731
            # P0 (review fix #4): use the value captured BEFORE the HL-backfill
            # rebinds `row` — live (HL-confirmed) closes previously nulled the band
            _entry_rsi = _entry_rsi_raw
            # HEDGE (bug-hunter B1, 2026-11-23): signal_outcomes rows are read by
            # direction gates with NO signal_type filter (signal_compactor
            # get_directional_outcome → direction-LOCK ×0.5/0.0 penalties on ALL
            # real signals). Shadow hedge outcomes must never be recorded there —
            # the trades table remains the experiment's record.
            if not _is_hedge_row:
                record_signal_outcome(
                    token=token,
                    direction=direction,
                    pnl_pct=round(actual_pnl_pct, 4),
                    pnl_usdt=round(actual_pnl_usdt, 4),
                    signal_type=signal_type or 'unknown',
                    confidence=confidence,
                    trade_id=trade_id,
                    mfe_pct=mfe_pct_val,  # Thesis Validation System: pass MFE for thesis validation
                    mae_pct=mae_pct_val,
                    exit_reason=reason,
                    entry_rsi_band=_rsi_band(_entry_rsi),
                )
        except Exception as rso_err:
            log(f"[Position Manager] record_signal_outcome error (non-fatal): {rso_err}")

        # ── Hebbian write-back: strengthen/weaken concept pairs from this trade ──
        # BUG-FIX (2026-08-10): close_paper_position() was the primary close path
        # but never called HebbianEngine().learn_trade_outcome(). The only call
        # lived in brain.close_trade() (brain.py:872) which is only invoked from
        # hype-sync.py — a dead timer (last fire Aug 8). Result: ~141 closes
        # produced zero Hebbian writes. Wire it here, single-source. Fail-open.
        # HEDGE (bug-hunter B3): hebbian trade_log feeds SHARED token/direction
        # synapses + correlation token_chains → entry_gates.hebbian_gate can
        # hard-block real trades from shadow P&L. Skip hedge rows.
        if not _is_hedge_row:
            try:
                from hebbian_engine import HebbianEngine
                HebbianEngine().learn_trade_outcome(
                    token=token,
                    signal=signal_type or 'unknown',
                    direction=direction,
                    pnl_pct=round(actual_pnl_pct, 4),
                    exit_reason=reason,
                    leverage=int(leverage),
                    close_time=now,
                )
            except Exception as hebb_err:
                log(f"[Position Manager] Hebbian learn_trade_outcome error (non-fatal): {hebb_err}")

        # ── Correlation engine: ingest for pump chain learning ──────────────
        # Independent of Hebbian — runs even if Hebbian fails.
        # HEDGE: shadow closes pollute token_chains — skip.
        if not _is_hedge_row:
            try:
                from correlation_engine import CorrelationEngine
                from datetime import timezone as _tz_corr
                _corr = CorrelationEngine()
                _corr.ingest_trade(
                    token=token,
                    signal=signal_type or "unknown",
                    direction=direction or "unknown",
                    won=bool(actual_pnl_pct > 0),
                    pnl_pct=float(actual_pnl_pct or 0),
                    close_time=now.isoformat() if hasattr(now, 'isoformat') else str(now)
                )
            except Exception as corr_err:
                pass  # fail-open

        # Loss cooldown — block re-entry after loss (prevents revenge trading)
        # HEDGE (2026-11-23): shadow hedge P&L must never block real re-entries —
        # this is THE site that fired in the live-fire test (leaked BTC:SHORT
        # despite the guard at the is_loss block above; three writers total).
        is_win = 1 if float(actual_pnl_usdt or 0) > 0 else 0
        if is_win == 0 and not _is_hedge_row:
            try:
                set_loss_cooldown(token, direction)
            except Exception as lc_err:
                log(f"[Position Manager] set_loss_cooldown error (non-fatal): {lc_err}")

        # ── Bridge signal_history → brain.trade_patterns ─────────────────────────
        # Persist hot-set survival data as permanent knowledge in brain DB.
        # compact_rounds >= 3 means the AI reviewed the signal multiple times
        # and kept it alive — good signal. Record the pattern.
        try:
            import sqlite3 as _sqlite3
            conn_s = _sqlite3.connect(RUNTIME_DB, timeout=5)
            c_s = conn_s.cursor()
            c_s.execute("""
                SELECT MAX(compact_round) FROM signal_history
                WHERE token=? AND direction=? AND survived=1
                  AND (trade_id IS NULL OR trade_id=?)
            """, (token.upper(), direction.upper(), trade_id))
            row_cr = c_s.fetchone()
            conn_s.close()
            compact_rounds_val = row_cr[0] or 0 if row_cr else 0
        except Exception:
            compact_rounds_val = 0
        # HEDGE: shadow is_win must never rewrite real trade_patterns rows — skip.
        if not _is_hedge_row:
            _bridge_signal_history_to_patterns(token, direction, trade_id, is_win, compact_rounds_val)

        return True
    except Exception as e:
        conn.rollback()
        log(f"[Position Manager] close_position error: {e}")
        return False
    finally:
        conn.close()


def adjust_stop_loss(trade_id: int, new_sl: float) -> bool:
    """Update SL in brain DB."""
    conn = get_db_connection()
    if conn is None:
        return False

    try:
        cur = get_cursor(conn)
        cur.execute("""
            UPDATE trades SET stop_loss = %s WHERE id = %s AND paper = TRUE
        """, (float(new_sl), trade_id))
        conn.commit()
        return True
    except Exception as e:
        conn.rollback()
        log(f"[Position Manager] adjust_stop_loss error: {e}")
        return False
    finally:
        conn.close()


def enforce_max_positions(max_pos: int = MAX_POSITIONS) -> bool:
    """Return True if new positions can be opened (under max)."""
    count = get_position_count()
    return count < max_pos


# ─── Trade Parameters ─────────────────────────────────────────────────────────
# ATR-based SL for position_manager internal use.
# Imports the same ATR engine from decider-run (shared module-level cache).

def _pm_get_atr(token: str, period: int = 14, interval: str = '15m') -> float | None:
    """
    Fetch ATR(14) for token. Reuses _ATR_CACHE from decider-run if available
    via module-level cache. Falls back to direct HL API call.
    Default interval: 15m (intraday feel vs 1h swing-trade).
    """
    import time as _time
    _ATR_TTL = 300

    # Try local atr_cache.json (shared file, no decider_run dependency)
    try:
        cache_file = ATR_CACHE_FILE
        if _os.path.exists(cache_file):
            with open(cache_file) as f:
                data = _json.load(f)
            entry = data.get(token.upper(), {})
            atr_val = entry.get('atr')
            ts = entry.get('ts', 0)
            if atr_val is not None and (_time.time() - ts) < _ATR_TTL:
                return float(atr_val)
    except Exception:
        pass

    # Direct fetch
    try:
        from hyperliquid.info import Info
        info = Info('https://api.hyperliquid.xyz', skip_ws=True)
        now = _time.time()
        end_t = int(now * 1000)
        # 15m candles: each interval = 15min = 15*60*1000 ms
        start_t = end_t - (15 * 60 * 1000 * (period + 5))
        candles = info.candles_snapshot(token.upper(), interval, start_t, end_t)
        if not candles or len(candles) < period + 1:
            return None
        trs = []
        for i in range(1, min(period + 1, len(candles))):
            high = float(candles[i]['h'])
            low  = float(candles[i]['l'])
            prev_close = float(candles[i - 1]['c'])
            tr = max(high - low, abs(high - prev_close), abs(low - prev_close))
            trs.append(tr)
        return sum(trs) / len(trs) if trs else None
    except Exception:
        return None


# ─── ATR-Adaptive TP/SL ────────────────────────────────────────────────────

def _atr_multiplier(atr_pct: float) -> float:
    """Canonical k multiplier — must match decider_run._atr_multiplier."""
    if atr_pct < ATR_PCT_LOW_THRESH:
        return ATR_K_LOW_VOL    # LOW_VOLATILITY: tight SL for stable tokens
    elif atr_pct > ATR_PCT_HIGH_THRESH:
        return ATR_K_HIGH_VOL   # HIGH_VOLATILITY: wide SL for volatile tokens
    else:
        return ATR_K_NORMAL_VOL  # NORMAL_VOLATILITY: balanced


def _dr_atr(token: str, atr_pct: float) -> float:
    """Local proxy — uses _atr_multiplier from this module (no decider_run dependency)."""
    return _atr_multiplier(atr_pct)


def _atr_sl_k_scaled(
    token: str,
    direction: str,
    atr_pct: float,
    speed_percentile: float = 50,
    momentum_stats: dict = None,
) -> float:
    """
    Scale k_SL by z-score exhaustion + velocity stall + speed.
    Returns k multiplier to apply on top of base _dr_atr().
    momentum_stats: from get_momentum_stats(token) — {percentile_long, percentile_short, velocity, phase}
    """
    from hermes_constants import PHASE_BUILDING, PHASE_ACCELERATING, PHASE_EXHAUSTION, PHASE_EXTREME
    from market_phase_gate import detect_phase

    base_k = _dr_atr(token, atr_pct)

    if momentum_stats is None:
        return base_k  # can't assess — no change

    phase_str = momentum_stats.get('phase', 'neutral')
    velocity = momentum_stats.get('velocity', 0)

    # Direction-aware percentile — use LONG/SHORT specific pct for phase classification
    if direction == 'LONG':
        pct = momentum_stats.get('percentile_long', 50)
    else:
        pct = momentum_stats.get('percentile_short', 50)

    # FIX (2026-04-28): phase was computed from OVERALL percentile in get_momentum_stats
    # (percentile=1.1 → 'quiet'), ignoring direction-specific conviction (percentile_long=95.5).
    # Re-compute phase using DIRECTION-SPECIFIC percentile so LONG conviction drives tight k.
    phase = detect_phase(pct, velocity)

    # Phase tier map (string -> int for comparison)
    PHASE_TIER = {
        'neutral':     PHASE_TIER_NEUTRAL,
        'building':    PHASE_TIER_BUILDING,
        'accelerating':PHASE_TIER_ACCELERATING,
        'exhaustion':  PHASE_TIER_EXHAUSTION,
        'extreme':     PHASE_TIER_EXTREME,
    }
    phase_tier = PHASE_TIER.get(phase, PHASE_TIER_NEUTRAL)

    # Velocity stall: negative velocity at accelerating+ phase = tired
    stalling = (velocity < 0) and (phase_tier >= PHASE_TIER_ACCELERATING)

    # Phase-based multiplier — TIGHT: first candle against us, we're out
    if phase_tier < PHASE_TIER_ACCELERATING:
        return base_k  # neutral/building — no change
    elif phase_tier == PHASE_TIER_ACCELERATING:
        # ACCELERATING: first candle against us, OUT. mult < 1.0 = tighter SL.
        # ATR% is the only stop we need — floor is the hard floor.
        if stalling:
            mult = K_PHASE_ACCEL_STALL  # stalling + accelerating = momentum fading, snap out
        elif speed_percentile >= PHASE_ACCEL_FAST_THRESH:
            mult = K_PHASE_ACCEL_FAST   # fast momentum but first reversal = out
        else:
            mult = K_PHASE_ACCEL_SLOW   # low speed = no room needed, stay tight
    elif phase_tier == PHASE_TIER_EXHAUSTION:
        # EXHAUSTION: still tight — 1.25-1.5× only
        if stalling:
            mult = K_PHASE_EXH_STALL    # stalling exhaustion = snap out faster
        elif speed_percentile >= PHASE_ACCEL_FAST_THRESH:
            mult = K_PHASE_EXH_FAST     # fast momentum
        else:
            mult = K_PHASE_EXH_SLOW     # slow momentum
    else:
        # EXTREME: 1.5× max
        if stalling:
            mult = K_PHASE_EXT_STALL   # stalling extreme
        else:
            mult = K_PHASE_EXT_FAST     # fast extreme

    return base_k * mult


def _force_fresh_atr(token: str, period: int = 14, interval: str = '15m') -> float | None:
    """
    Get ATR for a token. Reads from local atr_cache.json FIRST (no rate limits).
    If cache is stale (>300s), fetches from HL API.
    If HL fails (rate-limited) AND no cache exists, falls back to Binance public API.
    Saved ATR values are in dollar terms (converted from Binance quote currency).
    This makes position_manager the authoritative ATR writer (every 1 min via pipeline).
    Default interval: 15m (intraday feel vs 1h swing-trade).
    """
    import time as _time
    import json as _json
    import os as _os
    import requests as _requests

    cache_file = ATR_CACHE_FILE
    cache_key = token.upper()
    _STALE_MAX = 3600  # accept cache up to 1h old as fallback during rate limiting

    # 1. Try persistent cache first
    stale_cached_atr = None
    try:
        if _os.path.exists(cache_file):
            with open(cache_file) as f:
                data = _json.load(f)
            entry = data.get(cache_key, {})
            atr_val = entry.get('atr')
            ts = entry.get('ts', 0)
            age = _time.time() - ts
            if atr_val is not None and age < 300:
                return float(atr_val)  # fresh cache — return immediately
            elif atr_val is not None and age < _STALE_MAX:
                stale_cached_atr = float(atr_val)  # save for fallback below
    except Exception:
        pass

    # 2. Cache miss or stale — fetch from HL API
    atr = None
    try:
        from hyperliquid.info import Info
        info = Info('https://api.hyperliquid.xyz', skip_ws=True)
        now = _time.time()
        end_t = int(now * 1000)
        start_t = end_t - (15 * 60 * 1000 * (period + 5))
        candles = info.candles_snapshot(token.upper(), interval, start_t, end_t)
        if candles and len(candles) >= period + 1:
            trs = []
            for i in range(1, min(period + 1, len(candles))):
                high = float(candles[i]['h'])
                low  = float(candles[i]['l'])
                prev_close = float(candles[i - 1]['c'])
                tr = max(high - low, abs(high - prev_close), abs(low - prev_close))
                trs.append(tr)
            atr = sum(trs) / len(trs) if trs else None
    except Exception:
        pass  # HL failed

    # 3. No ATR from HL AND no stale cache — try Binance public API
    if atr is None and stale_cached_atr is None:
        try:
            # Binance klines: interval mapping
            binance_interval = '15m'  # maps directly to Binance
            url = (f"https://api.binance.com/api/v3/klines"
                   f"?symbol={token.upper()}USDT&interval={binance_interval}&limit={period + 1}")
            resp = _requests.get(url, timeout=10)
            if resp.status_code == 200:
                klines = resp.json()
                if klines and len(klines) >= period + 1:
                    trs = []
                    for i in range(1, min(period + 1, len(klines))):
                        high = float(klines[i][2])   # high price
                        low  = float(klines[i][3])   # low price
                        prev_close = float(klines[i - 1][4])  # previous close
                        tr = max(high - low, abs(high - prev_close), abs(low - prev_close))
                        trs.append(tr)
                    atr = sum(trs) / len(trs) if trs else None
                    if atr is not None:
                        log(f"  [ATR] {token}: Binance ATR={atr:.4f} ({atr/float(klines[-1][4])*100:.2f}%)")
        except Exception:
            pass  # Binance also failed

    # 4. Save to atr_cache.json
    if atr is not None:
        try:
            file_data = {}
            if _os.path.exists(cache_file):
                with open(cache_file) as f:
                    file_data = _json.load(f)
            file_data[cache_key] = {'atr': atr, 'ts': _time.time()}
            _os.makedirs(os.path.dirname(cache_file), exist_ok=True)
            with open(cache_file, 'w') as f:
                _json.dump(file_data, f)
        except Exception:
            pass

    # 5. Return fresh ATR if available, otherwise fall back to stale cache
    if atr is not None:
        return atr
    if stale_cached_atr is not None:
        try:
            if _os.path.exists(cache_file):
                with open(cache_file) as f:
                    data = _json.load(f)
                ts = data.get(cache_key, {}).get('ts', 0)
                age = _time.time() - ts
                log(f"  [ATR] {token}: using stale cache (age={age:.0f}s)")
        except Exception:
            pass
        return stale_cached_atr

    return None

def _compute_dynamic_sl(token: str, direction: str, entry_price: float,
                        current_price: float,
                        sl_pct_fallback: float = SL_PCT_FALLBACK) -> float:
    """
    Compute dynamic trailing SL using ATR(14). Same formula used by decider_run and guardian.
    ATR-based SL replaces fixed % SL. Falls back to sl_pct_fallback if ATR unavailable.

    Trailing behavior:
      LONG  → SL starts at entry - k·ATR, trails DOWN as price rises (locks in profit)
      SHORT → SL starts at entry + k·ATR, trails DOWN as price falls (locks in profit)

    SL is always on the profitable side of current price.
    """
    atr = _force_fresh_atr(token)
    if atr is None:
        if direction == 'LONG':
            return current_price * (1 - sl_pct_fallback)
        else:
            return current_price * (1 + sl_pct_fallback)

    atr_pct = atr / current_price
    k = _atr_multiplier(atr_pct)
    
    # R:R-based k override (2026-09-23): Grade A gets wider SL, Grade D gets tighter
    try:
        from hermes_constants import RR_K_GRADE_A, RR_K_GRADE_B, RR_K_GRADE_C, RR_K_GRADE_D
        _conf = 70  # default
        if hasattr(trade, 'confidence') and trade.confidence:
            _conf = trade.confidence
        elif hasattr(trade, '_signal_metadata') and trade._signal_metadata:
            try:
                _meta = json.loads(trade._signal_metadata) if isinstance(trade._signal_metadata, str) else trade._signal_metadata
                _conf = _meta.get('confidence', 70)
            except:
                pass
        if _conf >= 90:
            k = RR_K_GRADE_A  # Grade A: wide SL, let winners run
        elif _conf >= 75:
            k = RR_K_GRADE_B  # Grade B: standard SL
        elif _conf >= 60:
            k = RR_K_GRADE_C  # Grade C: tighter SL
        else:
            k = RR_K_GRADE_D  # Grade D: very tight SL
    except Exception:
        pass

    # ATR_SL_MIN (0.8%) used for trailing, ATR_SL_MIN_INIT (1.0%) used as final floor
    effective_sl_pct = max(atr_distance / current_price, ATR_SL_MIN)
    effective_sl_pct = min(effective_sl_pct, ATR_SL_MAX)

    # Amplitude-based SL floor: HIGH_AMP tokens need wider stops to avoid noise
    amp_class = TOKEN_AMP_CLASS.get(token.upper(), 'MED_AMP')
    amp_mult = AMPLITUDE_SL_MULT.get(amp_class, 1.25)
    # Default avg amplitude by class: LOW=1.0%, MED=2.0%, HIGH=4.0%, CHAOTIC=4.4%
    amp_defaults = {'LOW_AMP': 1.0, 'MED_AMP': 2.0, 'HIGH_AMP': 4.0, 'CHAOTIC': 4.4}
    avg_amp_pct = amp_defaults.get(amp_class, 2.0)
    amp_sl_pct = min(avg_amp_pct * amp_mult / 100, AMPLITUDE_MAX_PORTFOLIO_LOSS / 5.0)  # assume 5x lev
    # Use wider of ATR SL and amplitude SL
    effective_sl_pct = max(effective_sl_pct, amp_sl_pct)

    if direction == 'LONG':
        # SL = entry - k·ATR, never above current price (catches drops)
        sl = entry_price * (1 - effective_sl_pct)
        # Use ATR_SL_MIN_INIT as floor to prevent premature stops
        result = min(sl, current_price * (1 - ATR_SL_MIN_INIT))
        log(f"  [_dynSL] {token} {direction}: entry={entry_price:.6f} current={current_price:.6f} ATR={atr:.4f} atr_pct={atr_pct*100:.2f}% k={k:.3f} eff_sl={effective_sl_pct*100:.3f}% amp_sl={amp_sl_pct*100:.3f}% → SL={result:.6f}")
        return result
    else:
        # SHORT: SL = entry + k·ATR, never below current price (catches rallies)
        sl = entry_price * (1 + effective_sl_pct)
        # Use ATR_SL_MIN_INIT as floor to prevent premature stops
        result = max(sl, current_price * (1 + ATR_SL_MIN_INIT))
        log(f"  [_dynSL] {token} {direction}: entry={entry_price:.6f} current={current_price:.6f} ATR={atr:.4f} atr_pct={atr_pct*100:.2f}% k={k:.3f} eff_sl={effective_sl_pct*100:.3f}% amp_sl={amp_sl_pct*100:.3f}% → SL={result:.6f}")
        return result


def _compute_dynamic_tp(token: str, direction: str, entry_price: float,
                        current_price: float,
                        tp_pct_fallback: float = TP_PCT_FALLBACK) -> float:
    """
    Compute dynamic TP using ATR(14). Same formula used by decider_run and guardian.
    TP = current_price ± (k_tp * ATR(14)) where k_tp = k * ATR_TP_K_MULT (1.25).
    """
    atr = _force_fresh_atr(token)
    if atr is None:
        if direction == 'LONG':
            return current_price * (1 + tp_pct_fallback)
        else:
            return current_price * (1 - tp_pct_fallback)

    atr_pct = atr / current_price
    k = _atr_multiplier(atr_pct)
    k_tp = k * ATR_TP_K_MULT  # TP tighter — book profit, don't let it ride
    atr_distance_tp = k_tp * atr

    effective_tp_pct = max(atr_distance_tp / current_price, ATR_TP_MIN)
    effective_tp_pct = min(effective_tp_pct, ATR_TP_MAX)

    if direction == 'LONG':
        result = current_price * (1 + effective_tp_pct)
        log(f"  [_dynTP] {token} {direction}: entry={entry_price:.6f} current={current_price:.6f} ATR={atr:.4f} atr_pct={atr_pct*100:.2f}% k={k:.3f} k_tp={k_tp:.3f} eff_tp={effective_tp_pct*100:.3f}% → TP={result:.6f}")
        return result
    else:
        result = current_price * (1 - effective_tp_pct)
        log(f"  [_dynTP] {token} {direction}: entry={entry_price:.6f} current={current_price:.6f} ATR={atr:.4f} atr_pct={atr_pct*100:.2f}% k={k:.3f} k_tp={k_tp:.3f} eff_tp={effective_tp_pct*100:.3f}% → TP={result:.6f}")
        # BUG CHECK: SHORT TP should be BELOW entry (profit target)
        if entry_price > 0 and current_price > 0:
            log(f"  [_dynTP]   SHORT BUG-CHECK: TP-entry={((result-entry_price)/entry_price)*100:.2f}% (should be negative for SHORT in profit)")
        return result


def _collect_atr_updates(open_positions: List[Dict]) -> List[Dict]:
    """
    Collect all open positions whose SL/TP has drifted from current ATR.
    Delegated to tpsl_utils.compute_atr_sl_tp() for all SL/TP computation.

    Called once per cycle after the main position loop.
    Returns list of update dicts:
      {trade_id, token, direction, entry_price,
       old_sl, new_sl, old_tp, new_tp,
       needs_sl, needs_tp, atr, atr_pct, k}
    """
    if not open_positions:
        return []

    # Deduplicate tokens — one ATR fetch per unique token
    tokens_seen: Dict[str, Optional[float]] = {}
    for pos in open_positions:
        # T1 EXACT MIRROR: engine SL/TP must never be persisted for exact-
        # mirror trades — hl-sync-guardian enforces trades.stop_loss/target
        # against live HL positions (~60s), which would give T1 trades engine
        # ATR exits within a minute (bug_hunter HIGH). Their exits are ours;
        # guardian's breach check skips NULL/0 levels.
        try:
            from trust_tiers import is_exact_mirror_trade as _atr_ixm
            if _atr_ixm(pos):
                continue
        except Exception:
            pass  # fail-safe: old behavior
        token = str(pos.get('token', '')).upper()
        if token and token not in tokens_seen:
            atr = _force_fresh_atr(token)
            tokens_seen[token] = atr

    # Fetch momentum and speed for each unique token once (dedup like ATR)
    momentum_by_token: Dict[str, Any] = {}
    speed_by_token: Dict[str, float] = {}
    for pos in open_positions:
        try:
            from trust_tiers import is_exact_mirror_trade as _atr_ixm2
            if _atr_ixm2(pos):
                continue
        except Exception:
            pass
        token = str(pos.get('token', '')).upper()
        if token and token not in momentum_by_token:
            # ponytail: signal_gen removed — momentum_stats defaults to None
            momentum_by_token[token] = None
        if token and token not in speed_by_token:
            try:
                sd = SPEED_TRACKER.get_token_speed(token) if SPEED_TRACKER else None
                speed_by_token[token] = sd.get('speed_percentile', 50) if sd else 50
            except Exception:
                speed_by_token[token] = 50

    # P2 FIX (2026-04-19): Re-read peak prices from DB to ensure _collect_atr_updates
    # always has fresh values. The in-memory pos dict might not have been refreshed
    # with the latest persisted values from the previous cycle's
    # refresh_current_prices() call.
    _peak_cache: Dict[int, tuple] = {}
    try:
        _conn_peak = get_db_connection()
        if _conn_peak:
            _cur_peak = _conn_peak.cursor()
            _trade_ids = [p.get('id') for p in open_positions if p.get('id')]
            if _trade_ids:
                _placeholders = ','.join(['%s'] * len(_trade_ids))
                _cur_peak.execute(
                    f"SELECT id, highest_price, lowest_price FROM trades WHERE id IN ({_placeholders}) AND status = 'open'",
                    _trade_ids
                )
                for _row in _cur_peak.fetchall():
                    _peak_cache[int(_row[0])] = (_row[1], _row[2])
            _cur_peak.close()
            _conn_peak.close()
    except Exception:
        pass

    updates = []
    for pos in open_positions:
        token = str(pos.get('token', '')).upper()
        direction = str(pos.get('direction', '')).upper()
        # MANUAL CEO TRADES: skip ATR SL/TP management entirely. The CEO sets
        # explicit levels at open (--sl/--target); the ATR engine was clobbering
        # them on the first cycle (trade #16263: SL 81530→81465, TP 81898→82936).
        # CEO trades are owned by manual_exit_manager (predefined SL/TP + close
        # trailing) — ATR level management is for signal trades only.
        # (bug_hunter 2026-10-22: filter now uses is_managed_signal so the
        # ai-trader-auto tag is covered before auto_trader leaves shadow.)
        _sig_chk = str(pos.get('signal', '') or '')
        # T1 EXACT MIRROR: same ownership rule as CEO manual trades — ATR level
        # management is for engine-managed trades only; guardian enforces these
        # levels against live HL positions (bug_hunter HIGH).
        try:
            from trust_tiers import is_exact_mirror_trade as _upd_ixm
            if _upd_ixm(pos):
                continue
        except Exception:
            pass  # fail-safe: old behavior
        import manual_exit_manager as _mxm_atr
        if _mxm_atr.is_managed_signal(_sig_chk):
            continue
        # linreg-fade OWNS its exits (wide 6% SL/TP, no trailing, ride the
        # 8h universal close) — ATR level updates would rebuild the V6 exit
        # structure (2%/ATR + trailing ratchet) that backtest-proven destroys
        # this signal's edge (V6/V7 lose, V8 wins — brain/linreg-fade-research.md).
        # Dual-form match (bug_hunter #9): trades.signal is the source today
        # ('linreg-fade-') but would become signal_type ('linreg_fade_short')
        # if get_approved_signals ever gains a signal_type key.
        if 'linreg-fade' in _sig_chk or 'linreg_fade' in _sig_chk:
            continue
        entry_price = float(pos.get('entry_price') or 0)
        current_price = float(pos.get('current_price') or 0)
        trade_id = pos.get('id')
        current_sl = float(pos.get('stop_loss') or 0)
        current_tp = float(pos.get('target') or 0)
        pnl_pct = float(pos.get('pnl_pct', 0) or 0)

        # Use DB-cached peak prices for accurate trailing
        if trade_id and trade_id in _peak_cache:
            _db_high, _db_low = _peak_cache[trade_id]
            pos['highest_price'] = float(_db_high) if _db_high else 0
            pos['lowest_price'] = float(_db_low) if _db_low else 0

        _peak_high = float(pos.get('highest_price') or 0) or 0
        _peak_low  = float(pos.get('lowest_price')  or 0) or 0

        # ── Post-flip eviction check ────────────────────────────────────────────
        flip_k_override = None
        try:
            from cascade_flip_helpers import is_token_evicted
            if is_token_evicted(token):
                flip_k_override = 1.0
                log(f"  [ATR] {token}: post-flip eviction active — forcing k=1.0")
        except Exception:
            pass

        if not token or not trade_id:
            continue

        atr = tokens_seen.get(token)
        if atr is None:
            continue

        # ── Resolve effective entry price ──────────────────────────────────────
        _entry = entry_price
        if not _entry or float(_entry) <= 0:
            if current_price and float(current_price) > 0:
                _entry = float(current_price)
                log(f"  [ATR] {token}: used current_price {_entry:.6f} as entry (DB entry was 0/None)")
            else:
                continue

        # ── Delegate SL/TP computation to tpsl_utils ───────────────────────────
        # tpsl_utils.compute_atr_sl_tp handles:
        #   - k scaling (phase + speed + momentum)
        #   - new-trade INIT floor vs established ACCEL floor
        #   - anchor price (highest/lowest/current/entry)
        #   - trailing SL gate (only tighten, never loosen)
        #   - trailing TP gate (only tighten, never loosen)
        #   - INIT-to-ACCEL migration detection
        # ── PHANTOM TRADE DEBUG (2026-08-07) ────────────────────────────────────
        _sl_dist = abs(current_sl - _entry) / _entry * 100 if current_sl > 0 and _entry > 0 else 0
        if _sl_dist < 0.15 and current_sl > 0:
            log(f"  ⚠️ [PHANTOM-DBG] {token} {direction}: TIGHT SL DETECTED sl={current_sl:.6f} entry={_entry:.6f} dist={_sl_dist:.3f}% — tracing compute_atr_sl_tp inputs")

        # ── Volatility regime for SL/TP adjustment ───────────────────────────
        vol_regime = 'NORMAL'
        sl_mult = 1.0
        try:
            from volatility_gate import should_trade, get_atr_pct, get_sl_multiplier
            atr_pct = get_atr_pct(token)
            if atr_pct:
                sl_mult = get_sl_multiplier(atr_pct)
            _, vol_regime = should_trade(token)
        except Exception:
            pass

        # ── Get confidence for R:R-based k override (2026-09-23) ────────────────
        _trade_confidence = 70  # default
        try:
            _conf_conn = psycopg2.connect(**BRAIN_DB_DICT)
            _conf_cur = _conf_conn.cursor()
            _conf_cur.execute("SELECT confidence FROM trades WHERE token=%s AND status='open' ORDER BY open_time DESC LIMIT 1", (token,))
            _conf_row = _conf_cur.fetchone()
            if _conf_row and _conf_row[0]:
                _trade_confidence = float(_conf_row[0])
            _conf_conn.close()
        except Exception:
            pass

        # ── Lifecycle role for SL/TP adjustment ─────────────────────────────
        _lifecycle_role = 'concurrent'
        try:
            from signal_lifecycle_filter import get_lifecycle_role
            _sig = pos.get('signal', '')
            if _sig:
                _lifecycle_role = get_lifecycle_role(_sig)
        except Exception:
            pass

        result = compute_atr_sl_tp(
            token=token,
            direction=direction,
            entry_price=_entry,
            current_price=current_price,
            highest_price=_peak_high,
            lowest_price=_peak_low,
            pnl_pct=pnl_pct,
            current_sl=current_sl,
            current_tp=current_tp,
            momentum_stats=momentum_by_token.get(token),
            speed_percentile=speed_by_token.get(token, 50),
            flip_k_override=flip_k_override,
            trade_open_time=pos.get('open_time'),
            volatility_regime=vol_regime,
            sl_multiplier=sl_mult,
            trailing_distance=pos.get('trailing_distance'),
            lifecycle_role=_lifecycle_role,
            confidence=_trade_confidence,  # R:R-based k override (2026-09-23)
        )

        new_sl = result['new_sl']
        new_tp = result['new_tp']
        needs_sl = result['needs_sl']
        needs_tp = result['needs_tp']

        # ── PHANTOM TRADE DEBUG — result trace ─────────────────────────────────
        if _sl_dist < 0.15 and current_sl > 0:
            _new_dist = abs(new_sl - _entry) / _entry * 100 if new_sl > 0 and _entry > 0 else 0
            log(f"  ⚠️ [PHANTOM-DBG] {token} {direction}: RESULT sl={current_sl:.6f}→{new_sl:.6f} "
                f"old_dist={_sl_dist:.3f}% new_dist={_new_dist:.3f}% needs_sl={needs_sl} "
                f"is_new={result['is_new_trade']} anchor={result.get('anchor','?')} "
                f"eff_sl={result.get('eff_sl_pct',0)*100:.3f}% k={result.get('k',0):.3f}")

        # ── Force-write conditions (bypass delta gate for stale/missing values) ──
        sl_stale = not current_sl or float(current_sl) <= 0
        tp_stale = not current_tp or float(current_tp) <= 0

        # INIT-to-ACCEL migration: correct stale accel-floor SLs on new trades
        is_init_to_accel = result.get('is_init_to_accel_migration', False)

        # ── Delta check (only gates HL push, NOT DB persistence) ────────────────
        if needs_sl:
            sl_delta = abs(new_sl - current_sl) / current_sl if current_sl > 0 else 1.0
            hl_needs_sl = sl_delta > ATR_UPDATE_THRESHOLD_PCT or sl_stale
        else:
            hl_needs_sl = False

        if needs_tp:
            tp_delta = abs(new_tp - current_tp) / current_tp if current_tp > 0 else 1.0
            hl_needs_tp = tp_delta > ATR_UPDATE_THRESHOLD_PCT or tp_stale
        else:
            hl_needs_tp = False

        # ── Persist to DB (delta gate only affects HL push) ─────────────────────
        # Also force-write if TPSL flagged the current_sl as wrong-sided
        is_force = result.get('_force_write', False)
        if needs_sl or needs_tp or sl_stale or tp_stale or is_init_to_accel or is_force:
            # ── STOP-TIGHTEN (exec-time node, Lane-2 rule) ─────────────────────
            # Clamp check AT the exact ATR SL placement/replacement point (this
            # update dict is what _persist_atr_levels writes — initial placement,
            # ratchet re-placement and TP-only re-persists all flow through here),
            # so the logged counterfactual is the SL we would actually clamp.
            # NOT signal-time. Guarded: a hook/logging failure never breaks the
            # ATR update.
            # ENFORCE PHASE (since 2026-11-04, CEO T-override consult 20261104):
            # STOP_TIGHTEN_ENFORCE=True means the helper returns the CLAMPED SL
            # and _st_sl != _st_base_sl whenever it engaged. ENFORCE=False returns
            # the proposed SL unchanged (identity, zero live effect).
            # ENFORCE-PHASE CHECKLIST (executed with the flip, 2026-11-04):
            # hl_needs_sl above is computed from the PRE-clamp new_sl, so it is
            # re-derived from the CLAMPED value below. HONEST SCOPE (audit
            # 2026-11-04): the update dict's `needs_sl` currently has NO consumer
            # — _persist_atr_levels writes the DB unconditionally and the bulk HL
            # push (_execute_atr_bulk_updates) does not exist with
            # ATR_HL_ORDERS_ENABLED=False. HL-side stops for a new position come
            # from brain.py at open (decider_open, which IS clamped) plus the
            # watchdog/guardian. The recompute is therefore inert today but is the
            # documented checklist item and becomes load-bearing the moment that
            # push path is re-enabled — it must compare the CLAMPED value then.
            _st_base_sl = result['_atr_computed_new_sl'] if is_init_to_accel else new_sl
            _st_sl = _st_base_sl
            try:
                from tpsl_utils import stop_tighten_sl as _st_hook
                _st_sl, _st_payload = _st_hook(
                    _sig_chk, _entry, _st_base_sl, current_sl=current_sl,
                    token=token, direction=direction, trade_id=trade_id,
                    site='pm_collect_atr')
            except Exception as _st_e:
                _st_sl = _st_base_sl
                log(f"  [STOP-TIGHTEN-SHADOW] hook error id={trade_id} {token}: "
                    f"{type(_st_e).__name__}: {_st_e}")
            # Re-derive the delta gate from the CLAMPED value when the clamp
            # actually engaged (no-op identity when ENFORCE=False or no clamp:
            # _st_sl == _st_base_sl there, so behavior is unchanged).
            if _st_sl != _st_base_sl and current_sl and float(current_sl) > 0:
                _st_delta = abs(_st_sl - float(current_sl)) / float(current_sl)
                hl_needs_sl = _st_delta > ATR_UPDATE_THRESHOLD_PCT or sl_stale
                log(f"  [STOP-TIGHTEN-ENFORCE] id={trade_id} {token} {direction}: "
                    f"clamp engaged {_st_base_sl:.6f} -> {_st_sl:.6f} "
                    f"(delta { _st_delta*100:.3f}% vs threshold "
                    f"{ATR_UPDATE_THRESHOLD_PCT*100:.3f}%, hl_needs_sl={hl_needs_sl})")
            updates.append({
                'trade_id': trade_id,
                'token': token,
                'direction': direction,
                'entry_price': entry_price,
                'peak_high': _peak_high,
                'peak_low': _peak_low,
                'old_sl': current_sl,
                'new_sl': _st_sl,
                'old_tp': current_tp,
                'new_tp': new_tp,
                'needs_sl': hl_needs_sl or is_force,  # force HL push too if wrong-sided
                'needs_tp': hl_needs_tp or is_force,
                'atr': atr,
                'atr_pct': atr / _entry if _entry > 0 else 0.0,
                'k': result.get('k', 1.0),
            })

    return updates


def _persist_sl(trade_id, new_sl, token=None, direction=None, entry_price=None):
    """Persist trailing SL to brain DB for pump-exit."""
    if not trade_id or new_sl is None or new_sl <= 0:
        return
    # Phantom-SL guard: block writes where SL is <0.15% from entry (instant-close risk)
    if entry_price and entry_price > 0:
        dist = abs(new_sl - entry_price) / entry_price * 100
        if dist < 0.15:
            log(f"  ⚠️ [PUMP-EXIT-PHANTOM] {token} {direction}: BLOCKED tight SL={new_sl:.6f} entry={entry_price:.6f} dist={dist:.3f}%")
            return
    conn = get_db_connection()
    if conn is None:
        return
    cur = None
    try:
        cur = get_cursor(conn)
        cur.execute("UPDATE trades SET stop_loss = %s WHERE id = %s AND status = 'open'",
                    (round(new_sl, 8), trade_id))
        conn.commit()
    except Exception as e:
        log(f"  [PUMP-EXIT] DB persist failed: {e}", "WARN")
    finally:
        try:
            if cur:
                cur.close()
        except Exception:
            pass
        try:
            conn.close()
        except Exception:
            pass


def _phantom_trail_lock_ok(direction, entry, peak_high, peak_low) -> bool:
    """True when the trade has already run >= PM_TRAIL_ACTIVATE favorable.

    Used by the PHANTOM-WRITE guard (brain_auditor #399) to distinguish the
    ATR trail's legitimate final lock (peak >= 0.40%, candidate transits the
    loss-side 0.15%-from-entry band) from the phantom fresh-entry class
    (peak ~ 0) the guard exists for. ponytail: pure predicate so the guard
    keeps one runnable check (test_phantom_trail_lock.py).
    """
    try:
        entry = float(entry or 0)
        pk_h = float(peak_high or 0)
        pk_l = float(peak_low or 0)
        _dir = str(direction or '').upper()
        if entry <= 0:
            return False
        if _dir == 'LONG':
            # only the favorable-side peak is needed (review #399 fix-2)
            if pk_h <= 0:
                return False
            fav = (pk_h / entry - 1.0) * 100
        elif _dir == 'SHORT':
            if pk_l <= 0:
                return False
            fav = (1.0 - pk_l / entry) * 100
        else:
            return False  # unknown direction fails closed (review #399 fix-1)
        return fav >= PM_TRAIL_ACTIVATE_PCT * 100
    except Exception:
        return False


def _persist_atr_levels(updates: List[Dict]) -> None:
    """
    Write ATR-computed SL/TP levels to brain DB.
    Called once per cycle after _collect_atr_updates() — BEFORE hit detection.
    This wires the dynamic ATR levels into check_atr_tp_sl_hits() next cycle.

    NOTE: unlike _execute_atr_bulk_updates (HL path), this ALWAYS writes to DB
    regardless of ATR_UPDATE_THRESHOLD_PCT. The delta gate only controls whether
    we push orders to Hyperliquid, not whether we update our own self-close levels.
    """
    if not updates:
        return

    conn = get_db_connection()
    if conn is None:
        return

    try:
        cur = get_cursor(conn)
        for u in updates:
            trade_id = u.get('trade_id')
            new_sl = u.get('new_sl')
            new_tp = u.get('new_tp')
            if not trade_id or new_sl is None or new_tp is None:
                continue
            # ── PHANTOM TRADE DEBUG — catch tight SL at write time ──────────
            _entry_chk = float(u.get('entry_price', 0) or 0)
            _dir_chk = u.get('direction', '')
            if _entry_chk > 0 and new_sl > 0:
                # FIX (2026-10-09): Only block LOSS-side tight SLs, not profit locks.
                # An SL above entry for LONG (or below entry for SHORT) is a profit
                # lock — allow it even if close to entry.
                _is_profit_lock = False
                if _dir_chk == 'LONG' and new_sl > _entry_chk:
                    _is_profit_lock = True
                elif _dir_chk == 'SHORT' and new_sl < _entry_chk:
                    _is_profit_lock = True

                # FIX (brain_auditor #399, 2026-12-18): TRAIL-LOCK carve-out.
                # The <0.15%-from-entry block exists for the phantom fresh-entry
                # class (MORPHO: sub-60s trades whose ATR anchor glitched onto a
                # wrong-side tight stop, peak ~= 0). It was ALSO swallowing the
                # ATR trail's legitimate final lock: once a trade has run >=0.40%
                # favorable (PM_TRAIL_ACTIVATE), the nadir+TRAILING_DISTANCE
                # candidate transits the loss-side band (entry, entry+0.15%) on
                # its way to a profit lock — peak in ~(1.04%, 1.19%) lands it
                # there forever, and every write is blocked, leaving the stale
                # wider stop to round-trip the full giveback.
                # Verified live: GOAT #17471 SHORT peak 1.163% — 37 consecutive
                # blocked writes of 0.009550 (nadir+1.2%), stale 0.009569 hit at
                # -0.27% instead of the trail's -0.04%; CFX #17445 same class
                # (-0.29). Carve-out requires peak >= 0.40% so the phantom
                # fresh-entry class (peak ~0) stays blocked. Armed trades are
                # inert here (PM trail stop sits far tighter, fires first).
                _is_trail_lock = _phantom_trail_lock_ok(_dir_chk, _entry_chk,
                                                        u.get('peak_high'),
                                                        u.get('peak_low'))

                if not _is_profit_lock and not _is_trail_lock:
                    _dist = abs(new_sl - _entry_chk) / _entry_chk * 100
                    if _dist < 0.15:
                        log(f"  ⚠️ [PHANTOM-WRITE] {u.get('token')} {u.get('direction')}: "
                            f"BLOCKED tight SL={new_sl:.6f} entry={_entry_chk:.6f} dist={_dist:.3f}% "
                            f"(old_sl={u.get('old_sl')}) trade_id={trade_id}")
                        continue  # Skip this write — SL too tight, likely ATR bug
                elif _is_trail_lock and not _is_profit_lock:
                    try:
                        _dist_chk = abs(new_sl - _entry_chk) / _entry_chk * 100
                        if _dist_chk < 0.15:
                            log(f"  [PHANTOM-ALLOW] {u.get('token')} {u.get('direction')}: "
                                f"trail lock past peak (SL={new_sl:.6f} entry={_entry_chk:.6f} "
                                f"dist={_dist_chk:.3f}%) trade_id={trade_id}")
                    except Exception:
                        pass
            # ENTRY-SIDE TP GUARD (bug_hunter F-7 2026-11-12): a first-set or
            # tightened TP on the loss side of entry would birth a
            # loss-labeling "TP hit" (#16873 class) — skip this cycle (the SL
            # write rides along; next cycle recomputes once price is back
            # onside). Managed trio never reaches here (loop gate :2152).
            try:
                _tp_wrong = ((_dir_chk == 'LONG' and new_tp is not None
                              and new_tp < _entry_chk * 1.001) or
                             (_dir_chk == 'SHORT' and new_tp is not None
                              and new_tp > _entry_chk * 0.999))
            except Exception:
                _tp_wrong = False
            if _tp_wrong:
                log(f"  [TP-GUARD] trade_id={trade_id}: TP {new_tp} wrong-side of "
                    f"entry {_entry_chk} — write skipped this cycle")
                continue
            cur.execute(
                "UPDATE trades SET stop_loss = %s, target = %s, atr_managed = TRUE WHERE id = %s AND status = 'open'",
                (round(new_sl, 8), round(new_tp, 8), trade_id)
            )
            # DEBUG: log every DB write with context
            log(f"  [PERSIST] trade_id={trade_id} token={u.get('token')} dir={u.get('direction')} "
                  f"SL_write={new_sl:.6f} TP_write={new_tp:.6f} "
                  f"atr={u.get('atr')} atr_pct={u.get('atr_pct',0)*100:.2f}% k={u.get('k')} "
                  f"old_sl={u.get('old_sl')} old_tp={u.get('old_tp')} "
                  f"entry={u.get('entry_price')}")
        conn.commit()
    except Exception as e:
        log(f"  [ATR] DB persist error: {e}")
    finally:
        conn.close()



def get_trade_params(direction: str, price: float, max_leverage: int = MAX_LEVERAGE,
                     token: str = '', sl_pct_fallback: float = SL_PCT_FALLBACK) -> Dict:
    """
    Compute SL and TP for a new trade.
    SL is ATR(14)-based via _dr_atr() → _atr_multiplier():
      atr_pct < ATR_PCT_LOW_THRESH (1%)  → k=ATR_K_LOW_VOL (1.0)
      atr_pct <= ATR_PCT_HIGH_THRESH (3%) → k=ATR_K_NORMAL_VOL (1.25)
      atr_pct > ATR_PCT_HIGH_THRESH (3%)  → k=ATR_K_HIGH_VOL (1.5)
    Clamped by ATR_SL_MIN_INIT / ATR_SL_MAX_INIT floors and caps.
    Falls back to sl_pct_fallback if ATR unavailable or token not provided.
    TP = k * ATR_TP_K_MULT (1.25) * atr_pct, floored at TP_PCT_FALLBACK (8%).
    """
    direction = direction.upper()
    leverage = min(max_leverage, MAX_LEVERAGE)

    token = token.upper()

    # ── ATR-based SL ─────────────────────────────────────────────────────
    if token:
        atr = _pm_get_atr(token)
        if atr is not None:
            atr_pct = atr / price
            k = ATR_K_INITIAL  # separate k for initial SL — wider than trailing k
            atr_sl_pct = (k * atr) / price
            effective_sl_pct = max(atr_sl_pct, ATR_SL_MIN_INIT)
            effective_sl_pct = min(effective_sl_pct, ATR_SL_MAX_INIT)
        else:
            effective_sl_pct = sl_pct_fallback
    else:
        effective_sl_pct = sl_pct_fallback

    # ── ATR-based TP (2:1 R:R — TP = 2 × SL distance) ───────────────────
    tp_pct = TP_PCT_FALLBACK  # fallback
    if token:
        atr = _pm_get_atr(token)
        if atr is not None:
            atr_pct_tp = atr / price
            k_tp = _dr_atr(token, atr_pct_tp) * ATR_TP_K_MULT
            tp_pct = k_tp * atr_pct_tp  # canonical: k × 1.25 × atr_pct
            tp_pct = max(tp_pct, TP_PCT_FALLBACK)     # floor at 8%

    if direction == "LONG":
        stop_loss = round(price * (1 - effective_sl_pct), 8)
        target = round(price * (1 + tp_pct), 8)
    elif direction == "SHORT":
        stop_loss = round(price * (1 + effective_sl_pct), 8)
        target = round(price * (1 - tp_pct), 8)
    else:
        raise ValueError(f"Invalid direction: {direction}")

    return {
        "stop_loss": stop_loss,
        "target": target,
        "leverage": leverage,
    }


# ─── Volume Confirmation Cache (HL candles via ccxt) ────────────────────────────
# One fetch per 60s — shared across all trades in the same pipeline run.
# NOTE: Volume confirmation is unused by the new ATR-adaptive TP/SL system but


# ─── Position Management ──────────────────────────────────────────────────────

def _reanchor_seed_peak(entry, ep, seed):
    """Return a corrected peak, or None when no re-anchor is due.

    brain.py seeds highest_price/lowest_price from creation-time hl_entry_price.
    This loop rewrites entry_price to HL's own entry_px when they disagree, but
    the seed is left behind — so the delta between the two entry records reads as
    a phantom favorable peak (entry correction counted as MFE) and peak-based
    exits (UGB-PT) fire on entry-price disagreement alone.
    ETH #16421 (2026-10-26 14:12:30): creation entry/seed 2301.98 vs HL entry
    2312.60 -> fav=+0.46% -> UGB-PT exit 1.45s after open.
    Re-anchors ONLY while the peak is still the untouched creation seed, so a
    genuine post-open favorable move is never erased.
    """
    try:
        entry = float(entry); ep = float(ep); seed = float(seed)
    except (TypeError, ValueError):
        return None
    if entry <= 0 or ep <= 0 or seed <= 0:
        return None
    if abs(ep - entry) <= entry * 0.001:          # no material entry correction
        return None
    if abs(seed - entry) > entry * 1e-9:           # peak already moved: real MFE
        return None
    return ep


def refresh_current_prices(server: str = SERVER_NAME):
    """
    Fetch live prices from Hyperliquid, update pnl_pct in brain DB for open positions.

    FIX (2026-04-03): Use HL's authoritative unrealized_pnl directly instead of
    computing from mids (which was stale/wrong due to per-fill averaging).
    HL's unrealized_pnl = (entryPx - currentPx) / entryPx * positionValue * leverage
    This is the GROUND TRUTH — use it for all exit decisions.

    FIX (2026-04-10): Also persist pnl_pct, pnl_usdt, current_price to DB.
    Previously only updated in-memory dict, so direct DB queries returned stale values.

    DB↔HL reconciliation (orphans/ghosts) is handled exclusively by
    hl-sync-guardian.py (300s cycle). This function ONLY updates current_price
    and pnl_pct for positions already confirmed in the DB.
    """

    # Get brain DB positions (source of truth for trade IDs and metadata)
    positions = get_open_positions(server)
    if not positions:
        return []

    # Get HL's authoritative position data (includes unrealized_pnl)
    # Try shared hype_cache first (written by this same pipeline run), then fall
    # back to direct API call. This avoids a duplicate /info call when the cache
    # has already been populated by fetch_and_cache_positions() above.
    try:
        import hype_cache as hc
        hl_positions = hc.get_cached_positions()
    except Exception:
        hl_positions = {}
    
    if not hl_positions:
        try:
            hl_positions = get_open_hype_positions()
        except Exception as e:
            log(f"  [Position Manager] HL positions API failed: {e}")
            hl_positions = {}
    
    # Legacy fallback: read hl_cache.json directly (before our new get_cached_positions)
    if not hl_positions:
        try:
            import json as _json
            _cache = '/var/www/hermes/data/hl_cache.json'
            if os.path.exists(_cache):
                with open(_cache) as _f:
                    _cached = _json.load(_f)
                _cached_pos = {_p['coin']: _p for _p in _cached.get('positions', [])}
                hl_positions = {}
                for _tok, _pdata in _cached_pos.items():
                    hl_positions[_tok] = {
                        'entry_px': float(_pdata.get('entryPrice', 0) or 0),
                        'unrealized_pnl': float(_pdata.get('unrealizedPnl', 0) or 0),
                        'size': float(_pdata.get('size', 0) or 0),
                        'leverage': float(_pdata.get('leverage', 1) or 1),
                        'direction': _pdata.get('side', '').upper(),
                    }
                if hl_positions:
                    log(f"  [Position Manager] Using legacy hl_cache.json fallback ({len(hl_positions)} positions)")
        except Exception:
            pass

    # Fetch live mids for current_price (more accurate than deriving from unrealized_pnl)
    try:
        mids = hc.get_allMids()
    except Exception as e:
        log(f"  [Position Manager] Failed to fetch mids: {e}")
        mids = {}

    if not hl_positions:
        log(f"  [Position Manager] No HL position data available (rate limited + no cache or account flat)")
        # Still push fresh mids into current_price (DB + in-memory) so per-row
        # stop/trail checks keep firing. A hedge twin routinely outlives the
        # main leg while the account is FLAT — frozen prices would freeze its
        # stops (spec 2026-11-23). No PnL guesswork here: current_price only.
        if mids:
            _flat_conn = get_db_connection()
            _flat_cur = _flat_conn.cursor() if _flat_conn else None
            for pos in positions:
                try:
                    _tok = str(pos.get('token') or '').upper()
                    _cp = round(float(mids.get(_tok, '0')), 6)
                    if _cp <= 0:
                        continue
                    pos['current_price'] = _cp
                    if _flat_cur:
                        _flat_cur.execute(
                            "UPDATE trades SET current_price = %s, updated_at = NOW() "
                            "WHERE id = %s AND status = 'open'", (_cp, pos.get('id')))
                except Exception:
                    continue
            try:
                if _flat_conn:
                    _flat_conn.commit()
                    _flat_cur.close()
                    _flat_conn.close()
            except Exception:
                pass
        return positions

    # Warn if paper trading without HL access
    if not HYPE_AVAILABLE:
        log(f"  [Position Manager] WARNING: Paper trading WITHOUT Hyperliquid — prices may be stale")

    # DB connection for persisting PnL (BUG FIX 2026-04-10)
    db_conn = get_db_connection()
    db_cur = db_conn.cursor() if db_conn else None

    updated = 0
    # ── PG-NETTED detection (brain_auditor #386) — LOG-ONLY, zero behavior ──
    # hl_positions is keyed BY COIN (one netted HL position per coin) but PG can
    # hold N same-direction rows for it (btc-auto-ladder legs). Every row then
    # receives the SAME hl_entry and the SAME hl_unrealized -> entry_price
    # rewrite + pnl_usdt double-count, both unrealized (portfolio heat) and
    # realized (close recomputes from the rewritten entry). Census 30d: 8
    # overlapping same-token pairs, 2 confirmed identical-pnl double-counts
    # (#17274/17276 +0.66, #17372/17375 +0.24). The hedge-twin case below
    # already skips for exactly this reason; same-direction ladder legs do not.
    # Makes the class visible same-hour instead of at the next audit.
    # Accounting fix = separate change (shadow_disposition
    # pg-netted-position-double-count, bug_hunter required).
    _pg_tok_rows = {}
    for _p in positions:
        _pk = (str(_p.get('token') or '').upper(),
               str(_p.get('direction') or '').upper())
        if _pk[0]:
            _pg_tok_rows[_pk] = _pg_tok_rows.get(_pk, 0) + 1
    _pg_netted_logged = set()
    _pg_share_fb_logged = set()
    for pos in positions:
            token = str(pos.get('token') or '').upper()
            trade_id = pos.get('id')
            if not trade_id:
                continue
            direction = str(pos.get('direction') or '').upper()
            entry = float(pos.get('entry_price') or 0)
            leverage = float(pos.get('leverage') or 1)

            # Get current price from HL mids (most up-to-date)
            cur_price_str = mids.get(token, '0')
            try:
                cur_price = round(float(cur_price_str), 6)
            except (TypeError, ValueError):
                cur_price = 0

            # Fallback for entry=0: use mid price as proxy
            if not entry and cur_price > 0:
                entry = cur_price
                pos['entry_price'] = cur_price
                if db_cur:
                    try:
                        db_cur.execute("""
                            UPDATE trades SET entry_price = %s, hl_entry_price = %s
                            WHERE id = %s AND status = 'open'
                        """, (cur_price, cur_price, trade_id))
                    except Exception:
                        pass

            # HEDGE twin (spec 2026-11-23): hl_data is keyed BY COIN — it holds
            # the MAIN leg's position, so the ground-truth path would stamp the
            # opposite row with the main leg's signed pnl_usdt / entry re-anchor.
            # Mids are global, so a mids-based direction-aware update is exact
            # for both shadow and (future) account-2 live legs.
            if str(pos.get('signal') or '').endswith('-hedge') and direction in ('LONG', 'SHORT'):
                if cur_price > 0 and entry > 0:
                    _raw = ((cur_price - entry) / entry if direction == 'LONG'
                            else (entry - cur_price) / entry) * 100
                    _pnl_pct = _raw * leverage
                    _hi = float(pos.get('highest_price') or 0) or 0
                    _lo = float(pos.get('lowest_price') or 0) or 0
                    if _hi <= 0:
                        _hi = entry if direction == 'SHORT' else cur_price
                    if _lo <= 0:
                        _lo = entry if direction == 'LONG' else cur_price
                    _hi = max(_hi, cur_price)
                    _lo = min(_lo, cur_price)
                    pos['current_price'] = cur_price
                    pos['pnl_pct'] = _pnl_pct
                    pos['highest_price'] = _hi
                    pos['lowest_price'] = _lo
                    updated += 1
                    if db_cur:
                        try:
                            db_cur.execute("""
                                UPDATE trades
                                SET pnl_pct = %s, current_price = %s,
                                    highest_price = %s, lowest_price = %s,
                                    updated_at = NOW()
                                WHERE id = %s AND status = 'open'
                            """, (_pnl_pct, cur_price, _hi, _lo, trade_id))
                            db_conn.commit()
                        except Exception as e:
                            log(f"  [Position Manager] hedge PnL persist failed for {trade_id}: {e}")
                continue

            # Get HL authoritative data for this token
            hl_data = hl_positions.get(token)
            if hl_data:
                # Use HL unrealized_pnl as ground truth for PnL
                hl_entry = float(hl_data.get('entry_px', 0))
                hl_unrealized = float(hl_data.get('unrealized_pnl', 0))
                hl_size = float(hl_data.get('size', 0))

                # PG-NETTED warn (brain_auditor #386, log-only): >1 open row on
                # this coin+direction shares the ONE netted HL position, so the
                # entry rewrite + hl_unrealized below stamp every row = double-count.
                _pg_n = _pg_tok_rows.get((token, direction), 0)
                _pg_share = 1.0
                if _pg_n > 1:
                    # PG-NETTED accounting fix (brain_auditor #391, disposition
                    # pg-netted-position-double-count): ONE HL position = ONE
                    # unrealized pnl. Each sibling row stamps hl_unrealized ×
                    # row_share (own notional / sum of sibling notionals) so the
                    # group SUM equals HL truth for BOTH classes (phantom-twin
                    # and real 2-leg) — no 1.5x discriminator needed (that
                    # design was measured to miss 4/5 historical double-counts,
                    # see evidence_391 in the disposition).
                    if (token, direction) not in _pg_netted_logged:
                        _pg_netted_logged.add((token, direction))
                        _pg_ids = ",".join(
                            str(p.get('id')) for p in positions
                            if str(p.get('token') or '').upper() == token
                            and str(p.get('direction') or '').upper() == direction)
                        log(f"  [PG-NETTED] {token} {direction} {_pg_n} open PG rows (ids {_pg_ids}) "
                            f"share ONE HL position — stamping hl_unrealized={hl_unrealized} "
                            f"split by row notional share. "
                            f"see shadow_disposition pg-netted-position-double-count")
                    try:
                        _pg_share_ok = False
                        if db_cur:
                            db_cur.execute(
                                "SELECT id, amount_usdt, leverage FROM trades "
                                "WHERE status='open' AND server='Hermes' "
                                "AND token=%s AND direction=%s",
                                (token, direction))
                            _pg_sib = db_cur.fetchall()
                            _pg_tot = sum(float(r[1] or 0) * float(r[2] or 1) for r in _pg_sib)
                            _pg_own = sum(float(r[1] or 0) * float(r[2] or 1)
                                          for r in _pg_sib if r[0] == trade_id)
                            if _pg_tot > 0 and _pg_own > 0:
                                _pg_share = _pg_own / _pg_tot
                                _pg_share_ok = True
                        if not _pg_share_ok:
                            # Silent 1.0 fallback = full stamp = the original
                            # double-count (bug_hunter #391 finding 6) — log it.
                            if (token, direction) not in _pg_share_fb_logged:
                                _pg_share_fb_logged.add((token, direction))
                                log(f"  [PG-NETTED] {token} {direction} share query "
                                    f"unavailable (db_cur={bool(db_cur)}) — stamping "
                                    f"FULL hl_unrealized (double-count risk, #391)")
                    except Exception as e:
                        _pg_share = 1.0
                        if (token, direction) not in _pg_share_fb_logged:
                            _pg_share_fb_logged.add((token, direction))
                            log(f"  [PG-NETTED] {token} {direction} share query failed "
                                f"({e}) — stamping FULL hl_unrealized "
                                f"(double-count risk, #391)")

                # If entry is 0 but HL has it, backfill from HL
                if entry <= 0 and hl_entry > 0:
                    entry = hl_entry
                    pos['entry_price'] = hl_entry
                    if db_cur:
                        try:
                            db_cur.execute("""
                                UPDATE trades SET entry_price = %s, hl_entry_price = %s
                                WHERE id = %s AND status = 'open'
                            """, (hl_entry, hl_entry, trade_id))
                        except Exception:
                            pass

                # ── PRICE SANITY (brain_auditor 2026-10-21) ────────────────────
                # Cross-check the mids tick against HL's own unrealized PnL
                # (independent source) before it is allowed to become
                # current_price / a permanent peak. See
                # PRICE_SANITY_MAX_DRIFT_PCT for the incident census.
                if hl_entry > 0 and hl_size > 0 and cur_price > 0:
                    _san_pct = compute_hl_pnl_pct(hl_unrealized, hl_entry * hl_size)
                    if direction == 'SHORT':
                        _san_price = hl_entry * (1 - _san_pct / 100.0)
                    else:
                        _san_price = hl_entry * (1 + _san_pct / 100.0)
                    if _san_price > 0:
                        _san_drift = abs(cur_price / _san_price - 1) * 100.0
                        if _san_drift > PRICE_SANITY_MAX_DRIFT_PCT:
                            log(f"  [PriceSanity] {token} mids={cur_price} hl_implied={_san_price:.6f} "
                                f"drift={_san_drift:.3f}% > {PRICE_SANITY_MAX_DRIFT_PCT}% — using HL price "
                                f"(entry={hl_entry} trade={trade_id})")
                            cur_price = round(_san_price, 6)

                # Use mid price as current_price (most accurate real-time value)
                if cur_price > 0:
                    pos['current_price'] = cur_price

                if entry > 0 and cur_price > 0 and direction:
                    # Use hl_entry for PnL computation, NOT the DB entry_price.
                    # DB entry may be stale/wrong (e.g. stale signal price vs actual HL fill).
                    # HL's unrealized_pnl is already computed against hl_entry, so using
                    # hl_entry here ensures PnL is consistent with what HL reports.
                    # If hl_entry is 0 (edge case), fall back to DB entry.
                    _ep = hl_entry if hl_entry > 0 else entry
                    # Peak re-anchor: entry_price is about to be rewritten to HL truth,
                    # so a creation-seed peak must move with it (see _reanchor_seed_peak).
                    _seed_pk = ('highest_price' if direction == 'LONG'
                                else 'lowest_price' if direction == 'SHORT' else None)
                    _seed_new = (_reanchor_seed_peak(entry, _ep, pos.get(_seed_pk))
                                 if _seed_pk else None)
                    pnl_pct = compute_live_pnl(_ep, cur_price, direction)   # pnl_utils
                    pos['pnl_pct'] = pnl_pct
                    # _pg_share < 1 only when >1 open row shares the ONE HL
                    # position (#391): group sum of pnl_usdt must equal HL truth.
                    # pnl_pct stays a per-row rate (not additive) — untouched.
                    pos['pnl_usdt'] = (hl_unrealized if hl_unrealized else 0) * _pg_share
                    pos['entry_price'] = _ep  # fix in-memory entry to match HL
                    if _seed_new:
                        log(f"  [PeakReanchor] {token} {direction} trade={trade_id} "
                            f"entry {entry} -> {_ep}, {_seed_pk} {pos.get(_seed_pk)} -> {_seed_new} "
                            f"(creation seed moved with entry; phantom-MFE gap closed)")
                        pos[_seed_pk] = _seed_new
                    updated += 1
                    if db_cur:
                        try:
                            # Single statement so entry and seed can never diverge
                            # (a partial apply would leave the phantom peak for good).
                            # hl_entry_price rides along: entry-hl invariant (audit #297) —
                            # rewriting entry alone left the columns disagreeing (5/647 30d).
                            _set_cols = ("current_price = %s, pnl_pct = %s, pnl_usdt = %s, "
                                         "entry_price = %s, hl_entry_price = %s")
                            _set_args = [cur_price, pnl_pct, pos['pnl_usdt'], _ep, _ep]
                            if _seed_new:
                                _set_cols += ", " + _seed_pk + " = %s"
                                _set_args.append(_seed_new)
                            # F-1b gap fix (bug_hunter 2026-11-12): entry is
                            # being rewritten to the REAL fill — if the fill
                            # gapped past the target, the TP now sits on the
                            # loss side of entry and would book a "TP hit"
                            # loss (#16873 class). Reposition preserving the
                            # planned distance (old entry → target) from the
                            # real fill, atomically with the entry rewrite.
                            try:
                                _tgt = float(pos.get('target') or 0)
                            except (TypeError, ValueError):
                                _tgt = 0.0
                            if _tgt > 0 and entry and _ep and _ep > 0:
                                _tp_wrong = ((direction == 'LONG' and _tgt <= _ep * 1.001) or
                                             (direction == 'SHORT' and _tgt >= _ep * 0.999))
                                if _tp_wrong:
                                    # F-LOW-1 (bug_hunter): floor the distance
                                    # at 0.15% of fill (fees ~0.09%) — a
                                    # sub-band distance re-triggered this fix
                                    # every cycle (log spam + a sub-fee target
                                    # the relabel still calls loss-side).
                                    _dist = abs(_tgt - entry) or (_ep * 0.01)
                                    if _dist < _ep * 0.0015:
                                        _dist = _ep * 0.0015
                                    _new_tgt = round(_ep + _dist, 8) if direction == 'LONG' \
                                        else round(_ep - _dist, 8)
                                    _set_cols += ", target = %s"
                                    _set_args.append(_new_tgt)
                                    pos['target'] = _new_tgt
                                    log(f"  [TP-GAP-FIX] {token} {direction} trade={trade_id}: "
                                        f"fill {_ep} gapped past target {_tgt} — target "
                                        f"repositioned to {_new_tgt} (planned distance "
                                        f"{_dist:.6f} kept from the real fill)")
                            db_cur.execute(
                                "UPDATE trades SET " + _set_cols + ", updated_at = NOW() "
                                "WHERE id = %s AND status = 'open'", _set_args + [trade_id])
                        except Exception:
                            pass
            else:
                # No HL position data — skip PnL update (only mids price available)
                if cur_price > 0:
                    pos['current_price'] = cur_price
                continue

            # ── HL position data available — use authoritative PnL + peak tracking ──
            if hl_size <= 0 or hl_entry <= 0:
                continue

            # FIX (2026-04-17): If entry_price in DB is 0 but HL has a valid entry_px,
            # update entry_price too — so _collect_atr_updates can compute ATR levels.
            if entry <= 0 and hl_entry > 0:
                entry = hl_entry
                pos['entry_price'] = hl_entry  # patch in-memory so _collect_atr_updates sees it
                if db_cur:
                    try:
                        db_cur.execute("""
                            UPDATE trades SET entry_price = %s, hl_entry_price = %s
                            WHERE id = %s AND status = 'open'
                        """, (hl_entry, hl_entry, trade_id))
                    except Exception as e:
                        log(f"  [Position Manager] Failed to fix entry_price for trade {trade_id}: {e}")

            # pnl_pct from HL's unrealized_pnl (ground truth)
            # unrealized_pnl = (entryPx - currentPx) / entryPx * positionValue
            # where positionValue = entryPx * size (leverage already baked into size)
            position_value = hl_entry * hl_size
            pnl_pct = compute_hl_pnl_pct(hl_unrealized, position_value)   # pnl_utils

            # current_price from mids (most accurate for DB)
            if cur_price <= 0:
                cur_price_str = mids.get(token, '0')
                try:
                    cur_price = round(float(cur_price_str), 6)
                except (TypeError, ValueError):
                    cur_price = 0

            # pnl_usdt = unrealized_pnl directly (already in USDT)
            # _pg_share: netted-group split (#391) — this block persists LAST,
            # so the share MUST be applied here or it would overwrite the
            # scaled stamp from the PeakReanchor block above with the full
            # hl_unrealized on every sibling row (the original double-count).
            pnl_usdt = round(hl_unrealized * _pg_share, 2)

            if cur_price > 0:
                # ── Peak price tracking for trailing SL ────────────────────────
                # SHORT: track highest_price (peak pump), SL trails DOWN from highest
                # LONG:  track lowest_price (bottom trough), SL trails UP from lowest
                existing_high = float(pos.get('highest_price') or 0) or 0
                existing_low  = float(pos.get('lowest_price')  or 0) or 0

                # FIX (2026-04-25): Initialize peak to entry_price when trade just opened
                # and no real peak has formed yet. This prevents ATR trailing from using
                # current_price as a moving reference instead of a true peak anchor.
                if existing_high <= 0 and direction == "SHORT":
                    existing_high = entry  # SHORT: start tracking from entry
                if existing_low <= 0 and direction == "LONG":
                    existing_low = entry   # LONG: start tracking from entry
                # FIX (2026-08-26): Initialize missing peaks to current_price
                # SHORT needs lowest_price (nadir) for trailing — without it, SL anchors to current
                # LONG needs highest_price (peak) for trailing — without it, SL anchors to current
                if existing_low <= 0 and direction == "SHORT":
                    existing_low = cur_price  # SHORT: start tracking lowest from current
                if existing_high <= 0 and direction == "LONG":
                    existing_high = cur_price  # LONG: start tracking highest from current

                if direction == "SHORT":
                    new_high = max(existing_high, cur_price)
                    new_low  = min(existing_low, cur_price)   # track new lows for SHORT
                elif direction == "LONG":
                    new_high = max(existing_high, cur_price)  # track peak for LONG trailing
                    new_low  = min(existing_low, cur_price)
                else:
                    new_high = existing_high
                    new_low  = existing_low

                # Update in-memory so subsequent checks use fresh values
                pos['pnl_pct'] = pnl_pct
                pos['current_price'] = cur_price
                pos['pnl_usdt'] = pnl_usdt
                pos['highest_price'] = new_high
                pos['lowest_price']  = new_low
                updated += 1

                # BUG FIX (2026-04-10): persist to DB so direct DB queries return correct PnL
                # Also persist peak prices for trailing SL (BUG FIX 2026-04-19)
                if db_cur:
                    try:
                        db_cur.execute("""
                            UPDATE trades
                            SET pnl_pct = %s, pnl_usdt = %s, current_price = %s,
                                highest_price = %s, lowest_price = %s, updated_at = NOW()
                            WHERE id = %s AND status = 'open'
                        """, (pnl_pct, pnl_usdt, cur_price, new_high, new_low, trade_id))
                        db_conn.commit()  # release row lock immediately per-position
                    except Exception as e:
                        log(f"  [Position Manager] Failed to persist PnL for trade {trade_id}: {e}")

    # Commit and close DB connection
    if db_conn:
        try:
            db_conn.commit()
        except Exception as e:
            log(f"  [Position Manager] DB commit failed: {e}")
        finally:
            if db_cur:
                db_cur.close()
            if db_conn:
                db_conn.close()

    if updated:
        log(f"  [Position Manager] Updated {updated} position prices from HL")
    return positions


def _apply_weather_vane_shield(positions: List[Dict]) -> int:
    """
    Weather Vane Position Shield: tighten trailing stops on counter-regime
    LOSING positions when Weather Vane detects a regime shift.

    Returns number of positions shielded.
    """
    if not WEATHER_VANE_SHIELD_ENABLED or not DIRECTIONAL_OUTCOME_ENABLED:
        return 0

    try:
        from signal_compactor import get_directional_outcome
    except ImportError:
        return 0

    shielded = 0
    now = datetime.now(timezone.utc)

    for direction in ('LONG', 'SHORT'):
        losses, total, wr = get_directional_outcome(direction)
        if total < DIRECTIONAL_OUTCOME_MIN_TRADES:
            continue
        # Check if this direction is suppressed by Weather Vane
        is_suppressed = (losses >= DIRECTIONAL_OUTCOME_LOSS_THRESHOLD
                         or wr < DIRECTIONAL_OUTCOME_WR_THRESHOLD)
        if not is_suppressed:
            continue

        # Find open positions in the suppressed direction
        for pos in positions:
            pos_dir = str(pos.get('direction', '')).upper()
            if pos_dir != direction:
                continue
            # T1 EXACT MIRROR: shield must not force-close or retighten a
            # trade whose pro is still holding (bug_hunter 2026-10-31).
            try:
                from trust_tiers import is_exact_mirror_trade as _wv_ixm
                if _wv_ixm(pos):
                    continue
            except Exception:
                pass  # fail-safe: old behavior
            # linreg-fade exempt (bug_hunter #7): 30min force-close of a
            # losing position is an early loss-lock — not in the V8 structure
            # (wide 6% SL + 8h close). Portfolio-wide suppression still blocks
            # NEW linreg-fade entries via the regime/vol gates.
            _wv_sig = str(pos.get('signal', '') or '')
            if 'linreg-fade' in _wv_sig or 'linreg_fade' in _wv_sig:
                continue
            # turtle exemption (2026-12-21, CEO: system must run its own
            # course): a 30min loss-lock is an early exit the Turtle system
            # does not have — its exit is structure (2xATR floor / 10d low).
            # Same argument as the linreg-fade exemption above. Entries stay
            # portfolio-gated via the regime/vol gates regardless.
            # try/except like the sibling trust_tiers import: a broken
            # turtle_core must not take down position_manager (review MED).
            try:
                from turtle_core import is_turtle_signal as _wv_turtle
                if _wv_turtle(_wv_sig):
                    continue
            except Exception:
                pass  # fail-safe: old behavior (shield applies)
            if WEATHER_VANE_SHIELD_LOSING_ONLY:
                pnl = float(pos.get('pnl_pct') or 0)
                if pnl >= 0:
                    continue  # winners left alone

            trade_id = pos.get('id')
            token = pos.get('token', '?')
            if not trade_id:
                continue

            # Check max hold time
            open_time = pos.get('open_time')
            if open_time and WEATHER_VANE_SHIELD_MAX_HOLD_MIN > 0:
                try:
                    if hasattr(open_time, 'timestamp'):
                        age_min = (now - open_time).total_seconds() / 60
                    else:
                        age_min = 0
                    if age_min >= WEATHER_VANE_SHIELD_MAX_HOLD_MIN:
                        log(f"  [SHIELD] {token} {direction}: force-close — held {age_min:.0f}min > {WEATHER_VANE_SHIELD_MAX_HOLD_MIN}min during regime shift")
                        close_paper_position(trade_id, "WEATHER_VANE_SHIELD_MAX_HOLD")
                        shielded += 1
                        continue
                except Exception:
                    pass

            # Tighten trailing distance in DB
            try:
                conn = get_db_connection()
                if conn:
                    cur = get_cursor(conn)
                    cur.execute(
                        "UPDATE trades SET trailing_distance = %s WHERE id = %s AND status = 'open'",
                        (WEATHER_VANE_SHIELD_TRAILING_PCT, trade_id)
                    )
                    conn.commit()
                    cur.close()
                    conn.close()
                    log(f"  [SHIELD] {token} {direction}: tightened trail to {WEATHER_VANE_SHIELD_TRAILING_PCT*100:.2f}% "
                        f"(regime shift: {losses}/{total} losses, {wr}% WR)")
                    shielded += 1
            except Exception as e:
                log(f"  [SHIELD] {token} {direction}: DB update failed: {e}")

    return shielded


def _btc_ema300_state():
    """One read of the BTC 1m continuum state per pipeline run (shadow probe only).

    ponytail: returns (position, last_cross_ts, ts) or None — no history scan,
    `last_cross_ts` already tells us whether a cross happened after entry.
    """
    conn = None
    try:
        import sqlite3
        conn = sqlite3.connect(os.path.join(HERMES_DATA, 'continuum.db'), timeout=2)
        row = conn.execute(
            "SELECT ema300_position, last_cross_ts, ts FROM continuum_states "
            "WHERE token='BTC' AND timeframe='1m' ORDER BY ts DESC LIMIT 1"
        ).fetchone()
    except Exception as _e:
        log(f"  [STRUCT-FLIP-SHADOW] BTC continuum read failed: {type(_e).__name__} — probe skipped")
        return None
    finally:
        if conn is not None:
            try:
                conn.close()
            except Exception:
                pass
    if not row or not row[0] or not row[2] or (time.time() - row[2]) > 900:
        return None
    return row


def _struct_flip_shadow(pos, btc_state):
    """LOG-ONLY shadow for amplify-structure-flip-early-exit (brain_auditor #286).

    Fires when BTC 1m ema300_position is AGAINST the open direction AND the last
    EMA300 cross happened after this trade opened (= a structure flip mid-hold,
    not a contra entry). Zero behavior: writes a log line and returns nothing —
    no exit, no SL change, armed trades untouched by construction.
    """
    try:
        if btc_state is None:
            return
        trade_id = pos.get('id')
        direction = str(pos.get('direction') or '').upper()
        if not trade_id or direction not in ('LONG', 'SHORT'):
            return
        cur_pos, last_cross, _ts = btc_state
        against = (direction == 'LONG' and cur_pos == 'BELOW') or \
                  (direction == 'SHORT' and cur_pos == 'ABOVE')
        if not against:
            return
        opened = pos.get('open_time')
        if opened is None or last_cross is None:
            return
        try:
            opened_epoch = (opened.replace(tzinfo=timezone.utc).timestamp()
                            if opened.tzinfo is None else opened.timestamp())
        except Exception:
            return
        if last_cross <= opened_epoch:
            return  # cross predates the entry — contra entry, not a mid-hold flip
        # live MFE from recorded extremes (close-time mfe_pct not written yet)
        entry = float(pos.get('entry_price') or 0)
        # UNITS: trades.trailing_activation is a FRACTION (0.004 = 0.40% — see
        # TRAILING_ACTIVATION_PCT); mfe below is a PERCENT. brain_auditor #415:
        # comparing 0.004 to 0.18 labelled every nonzero-mfe trade armed=1
        # (394/984 logged lines carried armed=1 with mfe<0.40).
        arm_thr = float(pos.get('trailing_activation') or 0.004) * 100.0
        mfe = None
        if entry > 0:
            if direction == 'LONG' and pos.get('highest_price'):
                mfe = (float(pos['highest_price']) - entry) / entry * 100
            elif direction == 'SHORT' and pos.get('lowest_price'):
                mfe = (entry - float(pos['lowest_price'])) / entry * 100
        armed = (mfe is not None and mfe >= arm_thr)
        log(f"  [STRUCT-FLIP-SHADOW] #{trade_id} {pos.get('token')} {direction} "
            f"BTC ema300={cur_pos} (cross {int(last_cross)} after open) "
            f"mfe={'%.3f' % mfe if mfe is not None else 'n/a'} armed={int(armed)} "
            f"pnl_pct={pos.get('pnl_pct')} signal={pos.get('signal')} "
            f"— log-only, no exit (amplify-structure-flip-early-exit)")
    except Exception:
        pass  # shadow probe must never break the manage loop


def check_and_manage_positions() -> Tuple[int, int, int]:
    """
    Called every pipeline run.

    Exit priority (all exits self-close via close_paper_position):
    1. ATR TP/SL hit      — price crossed dynamically-computed ATR SL/TP (DB-written each cycle)
    2. MACD cascade flip  — MTF MACD alignment reversal (MACD_CASCADE_FLIP_TOKENS)
    3. Cascade flip       — loss > -0.25% + speed increasing + opposite signal
    4. Wave turn exit     — z-score extreme (>±1.5) + acceleration reversing
    5. Stale winner/loser — flat >15min in profit OR flat >30min in loss

    ATR SL/TP is recomputed each cycle via _collect_atr_updates() (z-score/speed-adaptive k)
    and written to the brain DB via _persist_atr_levels() before hit detection runs.
    HL order push (_execute_atr_bulk_updates) is controlled by ATR_HL_ORDERS_ENABLED kill switch.

    Returns: (open_count, closed_count, adjusted_count)
    """
    # ── Pre-fetch HL positions into shared cache for guardian and downstream ──────
    # Both refresh_current_prices() and _execute_atr_bulk_updates() call
    # get_open_hype_positions() directly. Writing to the shared cache here means
    # they can both read from it instead of making 2 separate /info API calls.
    try:
        import hype_cache as hc
        hc.fetch_and_cache_positions()
    except Exception:
        pass  # Never fail the pipeline over a cache write

    positions = refresh_current_prices()

    # SPEED FEATURE: update speed tracker once per pipeline run (<2s)
    if SPEED_TRACKER is not None:
        SPEED_TRACKER.update()

    # ── Weather Vane Position Shield ────────────────────────────────────────
    # Tighten trailing stops on counter-regime losing positions when regime shifts.
    # Runs BEFORE ATR updates so tightened trail_distance is used in this cycle.
    _shield_count = _apply_weather_vane_shield(positions)
    if _shield_count:
        # Refresh positions if any were force-closed by shield
        positions = refresh_current_prices()

    # ── 0. Refresh ATR SL/TP levels in DB ─────────────────────────────────────
    # Compute fresh ATR-based SL/TP for all positions and write to DB.
    # check_atr_tp_sl_hits() will use these new levels in this cycle's hit checks.
    # This wires the z-score/speed-adaptive k multiplier into self-close detection.
    _atr_updates = _collect_atr_updates(positions)
    if _atr_updates:
        _persist_atr_levels(_atr_updates)  # NEW: write to DB (always runs)
        # BUG FIX: also update in-memory positions so check_atr_tp_sl_hits() sees fresh values
        # (check_atr_tp_sl_hits reads from the in-memory dict, not the DB)
        updates_by_id = {u['trade_id']: u for u in _atr_updates}
        for pos in positions:
            tid = pos.get('id')
            if tid in updates_by_id:
                u = updates_by_id[tid]
                pos['stop_loss'] = u['new_sl']
                pos['target'] = u['new_tp']
        if ATR_HL_ORDERS_ENABLED:
            # bug_hunter 2026-10-22 (sideways): _execute_atr_bulk_updates is
            # called but DEFINED NOWHERE — flipping this flag used to NameError
            # the whole manage loop. Look the function up defensively; if it's
            # ever (re)implemented, the flag works again.
            _atr_bulk_fn = globals().get('_execute_atr_bulk_updates')
            if callable(_atr_bulk_fn):
                _atr_bulk_fn(_atr_updates)  # HL path (kill switch controlled)
            else:
                log("  [ATR] HL orders ENABLED but _execute_atr_bulk_updates "
                    "is not implemented — flag ignored, DB path only", "WARN")
        else:
            log(f"  [ATR] HL orders DISABLED — SL/TP managed locally by guardian via DB")
        log(f"  [ATR] Updated {len(_atr_updates)} position SL/TP levels")

    open_count = len(positions)
    closed_count = 0
    adjusted_count = 0
    original_closed = closed_count  # FIX (2026-04-09): track baseline before exit logic

    # STRUCT-FLIP shadow (log-only, amplify-structure-flip-early-exit): one BTC
    # state read per run, then a log line per open position that flipped against
    # its direction mid-hold. Never exits anything — and it must never be able to
    # take the exit loop down with it, so the read is guarded at the call site.
    _btc_state = None
    try:
        _btc_state = _btc_ema300_state()
    except Exception:
        _btc_state = None

    for pos in positions:
        _struct_flip_shadow(pos, _btc_state)
        # ── EXIT PRIORITY ORDER ─────────────────────────────────────────────────
        # 1. Wave turn exit      — z-score extreme (>±1.5) + acceleration reversing
        #                          (HIGHEST CONVICTION — fires before ATR if in profit)
        # 2. ATR TP/SL hit       — price crossed DB SL/TP (dynamically updated above)
        # 3. MACD cascade flip   — MTF MACD alignment reversal (MACD_CASCADE_FLIP_TOKENS)
        # 4. Cascade flip        — loss > -0.25% + speed increasing + opposite signal
        # ─────────────────────────────────────────────────────────────────────────────
        token = str(pos.get("token", "UNKNOWN"))
        direction = str(pos.get("direction", "UNKNOWN")).upper()
        pnl_pct = float(pos.get("pnl_pct") or 0)
        trade_id = pos.get("id")
        open_time = pos.get('open_time')
        # CEO trades (ai-trader-manual/pending/auto): the MANUAL EXIT MANAGER is
        # the SOLE SL/TP authority — predefined levels honored as set, close
        # trailing only (CEO directive 2026-10-22). Hoisted to loop top: guards
        # sl_zones (0b), soft trigger (6b), and the RR exclusion (step 0) all
        # read this one flag.
        import manual_exit_manager as _mxm
        is_ceo_trade = _mxm.is_managed_signal(pos.get('signal', ''))
        # linreg-fade ownership flag — hoisted to loop top so EVERY exit actor
        # below (zone 0b, wave_turn, stale, soft-trail, MFE, engines, UGB-PT
        # via bypass list) sees the same definition. Dual-form match (bug_hunter
        # #9): source form 'linreg-fade' / signal_type form 'linreg_fade'.
        # N-1 (verifier 39bce62e, HIGH): _pos_signal read at the stale gate
        # BEFORE its :3954 first assignment -> UnboundLocalError killed the
        # whole cycle (stops included) on the first stale position, or the
        # previous iteration's signal leaked in (gate wrong both ways).
        # Hoisted to the loop top beside is_linreg_fade_pos so every exit
        # actor below sees THIS position's signal.
        _pos_signal = str(pos.get('signal', '') or '')
        _sig_for_fade = str(pos.get('signal', '') or '')
        is_linreg_fade_pos = ('linreg-fade' in _sig_for_fade
                              or 'linreg_fade' in _sig_for_fade)

        # ── Compute live pnl first (before any exit decisions) ──
        entry = float(pos.get("entry_price") or 0)
        cur = float(pos.get("current_price") or 0)
        if entry > 0 and cur > 0:
            live_pnl = compute_live_pnl(entry, cur, direction)   # pnl_utils
        else:
            live_pnl = pnl_pct

        # ── T1 EXACT MIRROR (trust tiers — T directive 2026-10-31) ──────────
        # Shadow-proven top-top traders: THEIR exits are our exits.
        # check_trader_exits closes us when the pro fully exits; our exit
        # engines (0b SL zones, RR trail, ATR, wave turn, MACD, cascade,
        # cut-loser, stale, soft trigger) are skipped for this trade so we
        # ride exactly what they ride. ONLY the catastrophic floor remains —
        # same math as the HARD MAX-LOSS safety net below (account loss
        # CUT_LOSER_PNL_HERMES ÷ leverage → price %) so we never ride their
        # liquidation. T2 trades unchanged; tier comes from trade metadata
        # (trust_tiers.is_exact_mirror_trade — missing/stale tier never
        # reaches here, it reads as non-T1).
        try:
            from trust_tiers import is_exact_mirror_trade as _is_xmirror
            _exact_mirror = _is_xmirror(pos)
        except Exception:
            _exact_mirror = False  # fail-safe: engines stay ON (old behavior)
        if _exact_mirror:
            _xmf_lev = max(float(pos.get('leverage') or 1), 1.0)
            _xmf_pct = CUT_LOSER_PNL_HERMES / _xmf_lev
            # Clear engine SL/TP ONCE: levels were set at open (decider ATR) —
            # guardian enforces trades.stop_loss/target against live HL positions
            # within ~60s (bug_hunter HIGH). NULL/0 → its breach checks skip.
            if pos.get('stop_loss') or pos.get('target'):
                # FIX (bug_hunter re-verify BUG-1): the original used `db_cur`
                # — a function-local first bound ~340 lines BELOW this guard
                # (RR block) → UnboundLocalError crash of position_manager on
                # the first T1 trade with levels (and no commit → guardian
                # leak persisted anyway). Dedicated short-lived connection,
                # commit before close, mirrors the RR-block pattern.
                try:
                    _xmf_conn = get_db_connection()
                    if _xmf_conn is not None:
                        try:
                            _xmf_cur = get_cursor(_xmf_conn)
                            _xmf_cur.execute(
                                "UPDATE trades SET stop_loss = NULL, target = NULL "
                                "WHERE id = %s AND status = 'open'", (trade_id,))
                            _xmf_conn.commit()
                            pos['stop_loss'] = None
                            pos['target'] = None
                            log(f"  [XMIRROR] {token} {direction}: engine SL/TP cleared — "
                                f"exact mirror rides pro's exit (catastrophic floor only)")
                        finally:
                            _xmf_conn.close()
                except Exception as _xmf_e:
                    log(f"  [XMIRROR] {token}: SL/TP clear failed — {_xmf_e}", "WARN")
            if live_pnl <= _xmf_pct:
                close_paper_position(trade_id, 'hard_max_loss',
                    exit_detail=(f'exact-mirror catastrophic floor: '
                                 f'pnl={live_pnl:.2f}% <= {_xmf_pct:.2f}%'))
                closed_count += 1
            else:
                # MIRROR EXIT (brain_auditor #266): the only profitable T1 exit —
                # pro fully flattening the coin — had NEVER fired (0 trader_exit
                # closes all-time; book-holding wallets rarely reach sz~0), so every
                # T1 trade was floor-bound by construction. A direction flip IS their
                # exit of our side, so mirror it. Fail-safe: no wallet/row = hold.
                try:
                    from trust_tiers import pro_position_side_gone as _xmf_gone
                    _xmf_sz = _xmirror_pro_sz(pos, token)
                    if _xmf_gone(_xmf_sz, direction):
                        if close_paper_position(trade_id, 'trader_exit',
                                exit_detail=(f'exact-mirror: pro net position no longer on '
                                             f'our side (pro_sz={_xmf_sz}, our={direction})')):
                            closed_count += 1
                            log(f"  [XMIRROR-EXIT] {token} {direction}: pro net sz={_xmf_sz} "
                                f"— they left our side, mirrored exit (trader_exit)")
                except Exception as _xmf_e2:
                    log(f"  [XMIRROR-EXIT] {token}: check failed — {_xmf_e2}", "WARN")
            continue  # hold while they hold — engine exits skipped

        # ── 0b. SL Zone Exit Check — tighten trail near death zones ────────────
        # If price is approaching a known SL zone, tighten trailing to protect profit.
        try:
            import sqlite3 as _sqlite3_slz
            from sl_zones import zone_aware_exit_check
            _conn_slz_exit = _sqlite3_slz.connect(CANDLES_DB, timeout=5)
            try:
                _cur_slz_exit = _conn_slz_exit.cursor()
                _cur_slz_exit.execute("""
                    SELECT open, high, low, close FROM candles_1h
                    WHERE token = ? AND is_closed = 1
                    ORDER BY ts DESC LIMIT 20
                """, (token.upper(),))
                _atr_rows_slz = _cur_slz_exit.fetchall()
                _cur_slz_exit.close()
            finally:
                _conn_slz_exit.close()
            _atr_slz = 0
            if len(_atr_rows_slz) >= 15:
                # BUG FIX: query returns DESC, reverse to ASC for correct TR computation
                _atr_rows_slz.reverse()
                _trs_slz = []
                for i in range(1, len(_atr_rows_slz)):
                    _h, _l, _pc = _atr_rows_slz[i][1], _atr_rows_slz[i][2], _atr_rows_slz[i-1][3]
                    _trs_slz.append(max(_h - _l, abs(_h - _pc), abs(_l - _pc)))
                _atr_slz = sum(_trs_slz[-14:]) / 14
            _exit_check = zone_aware_exit_check(token, direction, cur, _atr_slz)
            # CEO trades: zone tightening is a THIRD SL actor — forbidden;
            # manual_exit_manager owns their SL exclusively (2026-10-22).
            if _exit_check['action'] == 'tighten_trail' and _exit_check.get('new_trail_pct') and not is_ceo_trade and not is_linreg_fade_pos:
                _new_trail_pct = _exit_check['new_trail_pct']
                if direction == 'LONG':
                    _zone_sl = round(cur * (1 - _new_trail_pct), 8)
                    _cur_sl_zone = float(pos.get('stop_loss') or 0)
                    if _zone_sl > _cur_sl_zone:
                        pos['stop_loss'] = _zone_sl
                        _persist_sl(trade_id, _zone_sl, token, direction, entry)
                        log(f"  [SL-ZONE-EXIT] {token} {direction}: trail tightened → {_zone_sl:.6f} ({_exit_check['reason']})")
                else:
                    _zone_sl = round(cur * (1 + _new_trail_pct), 8)
                    _cur_sl_zone = float(pos.get('stop_loss') or 0)
                    if _zone_sl < _cur_sl_zone:
                        pos['stop_loss'] = _zone_sl
                        _persist_sl(trade_id, _zone_sl, token, direction, entry)
                        log(f"  [SL-ZONE-EXIT] {token} {direction}: trail tightened → {_zone_sl:.6f} ({_exit_check['reason']})")
            elif _exit_check['action'] == 'watch':
                log(f"  [SL-ZONE-WATCH] {token} {direction}: {_exit_check['reason']}")
        except ImportError:
            pass  # sl_zones not available
        except Exception as e:
            log(f"  ⚠️ [SL-ZONE-EXIT] Error for {token}: {e}", 'WARN')

        # ── Shared: match signal parts to exit config ────────────────────────
        signal = str(pos.get("signal", "") or "")
        from hermes_constants import SIGNAL_EXIT_CONFIG, RR_EXIT_ENABLED
        signal_parts = [s.strip() for s in signal.split(',')]
        # _match_exit_config is now module-level — reuse the single matcher
        # linreg-fade OWNS its exits end-to-end (V8: wide SL/TP, no engine
        # early exits, always the 8h universal close). Confluence partners'
        # exit engines (pump_exit/ride_it/rr_engine) must not run on a trade
        # that contains linreg-fade — they rebuild the exit structures that
        # backtest-proven destroy this signal's edge (V2/V6/V7/V9 all lose).
        # is_linreg_fade_pos is hoisted to loop top (see above).

        # ── 0a. Pump-Exit (ATR trailing + momentum + time) ──────────────────
        # Check if this trade's signal uses pump-exit
        use_pump_exit = False
        if RR_EXIT_ENABLED:
            for part in signal_parts:
                if _match_exit_config(part) == 'pump_exit':
                    use_pump_exit = True
                    break
        # CEO trades never enter pump/ride exit paths — matcher resolution
        # alone is not enough (comma-combo signals could leak; bug_hunter #8).
        if use_pump_exit and not is_ceo_trade and not is_linreg_fade_pos:
            try:
                import sqlite3 as _sqlite3
                from hermes_constants import (
                    PUMP_EXIT_TRAIL_MULT, PUMP_EXIT_MOMENTUM_VEL,
                    PUMP_EXIT_MOMENTUM_CANDLES, PUMP_EXIT_TIME_THRESHOLD,
                    PUMP_EXIT_TIME_HOURS
                )
                
                entry_price = float(pos.get("entry_price") or 0)
                current_sl = float(pos.get("stop_loss") or 0)
                highest_price = float(pos.get("highest_price") or entry_price)
                
                # Get ATR
                _conn_atr = _sqlite3.connect(CANDLES_DB, timeout=5)
                _cur_atr = _conn_atr.cursor()
                _cur_atr.execute("""
                    SELECT open, high, low, close FROM candles_1h
                    WHERE token = ? AND is_closed = 1
                    ORDER BY ts DESC LIMIT 20
                """, (token.upper(),))
                _atr_rows = _cur_atr.fetchall()
                _cur_atr.close()
                _conn_atr.close()

                atr = 0
                if len(_atr_rows) >= 15:
                    # BUG FIX: query returns DESC, reverse to ASC for correct TR computation
                    _atr_rows.reverse()
                    trs = []
                    for i in range(1, len(_atr_rows)):
                        h, l, pc = _atr_rows[i][1], _atr_rows[i][2], _atr_rows[i-1][3]
                        trs.append(max(h - l, abs(h - pc), abs(l - pc)))
                    atr = sum(trs[-14:]) / 14
                
                # Calculate trailing stop (DIRECTION-AWARE)
                # Skip trailing if ATR is 0 (insufficient candle data)
                if atr <= 0:
                    log(f"  [PUMP-EXIT] {token} {direction}: ATR=0, skipping trailing SL")
                else:
                    trail_distance = atr * PUMP_EXIT_TRAIL_MULT
                    if direction == 'LONG':
                        peak_price = max(cur, highest_price)
                        trailing_sl = peak_price - trail_distance
                        new_sl = max(current_sl, trailing_sl) if current_sl > 0 else trailing_sl
                        # FIX (2026-10-13): enforce ATR_SL_MIN_ACCEL floor — trail SL
                        # must stay at least 0.3% below entry. Without this, trail
                        # could move SL too close to entry and hard_sl fires instantly.
                        _accel_floor = entry_price * (1 - ATR_SL_MIN_ACCEL) if entry_price > 0 else 0
                        if _accel_floor > 0 and new_sl > _accel_floor:
                            new_sl = _accel_floor
                        if new_sl > current_sl:
                            pos['stop_loss'] = new_sl
                            _persist_sl(trade_id, new_sl, token, direction, entry_price)
                            log(f"  [PUMP-EXIT] {token} {direction}: TRAIL_SL → ${new_sl:.4f}")
                    else:
                        lowest_price = float(pos.get("lowest_price") or cur)
                        trough_price = min(cur, lowest_price)
                        trailing_sl = trough_price + trail_distance
                        new_sl = min(current_sl, trailing_sl) if current_sl > 0 else trailing_sl
                        # FIX (2026-10-13): enforce ATR_SL_MIN_ACCEL floor — trail SL
                        # must stay at least 0.3% above entry. Without this, trail
                        # could move SL too close to entry and hard_sl fires instantly.
                        _accel_ceiling = entry_price * (1 + ATR_SL_MIN_ACCEL) if entry_price > 0 else 0
                        if _accel_ceiling > 0 and new_sl < _accel_ceiling:
                            new_sl = _accel_ceiling
                        if new_sl < current_sl:
                            pos['stop_loss'] = new_sl
                            _persist_sl(trade_id, new_sl, token, direction, entry_price)
                            log(f"  [PUMP-EXIT] {token} {direction}: TRAIL_SL → ${new_sl:.4f}")
                
                # Check momentum exit (DIRECTION-AWARE)
                momentum_candles = PUMP_EXIT_MOMENTUM_CANDLES
                
                _conn_vel = _sqlite3.connect(CANDLES_DB, timeout=5)
                _cur_vel = _conn_vel.cursor()
                _cur_vel.execute("""
                    SELECT close FROM candles_5m
                    WHERE token = ? AND is_closed = 1
                    ORDER BY ts DESC LIMIT ?
                """, (token.upper(), momentum_candles + 1))
                _vel_closes = [r[0] for r in _cur_vel.fetchall()]
                _cur_vel.close()
                _conn_vel.close()
                
                if len(_vel_closes) >= momentum_candles + 1:
                    # Direction-aware: LONG exits on negative velocity, SHORT exits on positive velocity
                    #
                    # FIX (2026-10-08, BUG-030): _vel_closes is fetched ORDER BY ts DESC
                    # (index 0 = NEWEST). The old loop ran range(1, len) — newest interval
                    # first, oldest LAST — and because the counter RESETS on a
                    # non-qualifying candle, the final counter value reflected the OLDEST
                    # consecutive run in the window, not the newest. Result: the exit
                    # fired on stale momentum and MISSED current dumps (and vice-versa
                    # for SHORT). Verified: with newest-2 dumping the old code returned
                    # False (held a falling knife); with newest-2 recovering it returned
                    # True (cut a winner). Iterating the range in reverse evaluates the
                    # newest interval LAST, so the surviving counter run is the most
                    # recent candles — the direction semantics are unchanged.
                    _vel_range = range(len(_vel_closes) - 1, 0, -1)  # oldest interval → newest
                    if direction == 'LONG':
                        # LONG: exit when price dropping (negative velocity)
                        neg_count = 0
                        for i in _vel_range:
                            period_vel = (_vel_closes[i-1] - _vel_closes[i]) / _vel_closes[i] * 100 if _vel_closes[i] > 0 else 0
                            if period_vel < PUMP_EXIT_MOMENTUM_VEL:
                                neg_count += 1
                            else:
                                neg_count = 0
                        exit_momentum = neg_count >= momentum_candles
                    else:
                        # SHORT: exit when price rising (positive velocity)
                        pos_count = 0
                        for i in _vel_range:
                            period_vel = (_vel_closes[i-1] - _vel_closes[i]) / _vel_closes[i] * 100 if _vel_closes[i] > 0 else 0
                            if period_vel > abs(PUMP_EXIT_MOMENTUM_VEL):
                                pos_count += 1
                            else:
                                pos_count = 0
                        exit_momentum = pos_count >= momentum_candles
                    
                    if exit_momentum:
                        # P0: canonical label; numeric/detail moved to exit_detail
                        # (stored in exit_conditions, keeps exit_reason GROUP BY-able)
                        _detail = f"dir={direction}, candles={momentum_candles}"
                        close_paper_position(trade_id, "pump_exit_momentum", exit_detail=_detail)
                        closed_count += 1
                        log(f"  [PUMP-EXIT] {token} {direction}: pump_exit_momentum {_detail}")
                        continue
                
                # Check time exit (DIRECTION-AWARE profit calculation)
                time_threshold = PUMP_EXIT_TIME_THRESHOLD
                time_hours = PUMP_EXIT_TIME_HOURS
                
                open_time_str = pos.get('open_time')
                if open_time_str:
                    try:
                        # Handle both datetime objects and strings
                        if isinstance(open_time_str, datetime):
                            entry_dt = open_time_str
                            if entry_dt.tzinfo is None:
                                entry_dt = entry_dt.replace(tzinfo=timezone.utc)
                        else:
                            entry_dt = datetime.fromisoformat(str(open_time_str).replace('Z', '+00:00'))
                        hold_hours = (datetime.now(timezone.utc) - entry_dt).total_seconds() / 3600
                        # Direction-aware profit calculation
                        if direction == 'LONG':
                            profit_pct = (cur - entry_price) / entry_price * 100 if entry_price > 0 else 0
                        else:
                            profit_pct = (entry_price - cur) / entry_price * 100 if entry_price > 0 else 0
                        
                        if profit_pct < time_threshold and hold_hours > time_hours:
                            if len(_vel_closes) >= 2:
                                vel_check = (_vel_closes[0] - _vel_closes[1]) / _vel_closes[1] * 100 if _vel_closes[1] > 0 else 0
                                # Direction-aware: LONG exits on negative vel, SHORT on positive vel
                                vel_fading = (direction == 'LONG' and vel_check < 0) or (direction == 'SHORT' and vel_check > 0)
                                if vel_fading:
                                    # P0: canonical label; hold/pnl/vel detail → exit_detail
                                    _detail = f"hold={hold_hours:.1f}h,pnl={profit_pct:+.2f}%,vel={vel_check:.2f}%"
                                    close_paper_position(trade_id, "pump_exit_dead_money", exit_detail=_detail)
                                    closed_count += 1
                                    log(f"  [PUMP-EXIT] {token} {direction}: pump_exit_dead_money {_detail}")
                                    continue
                    except Exception as _dm_e:
                        # Instrumented 2026-10-12 (winning-dna §9 ask d): this swallow hid a
                        # datetime TypeError that kept the dead-money TIME exit dead for 8 days.
                        log(f"  [PUMP-EXIT] {token} dead_money time-exit check failed: {_dm_e}", "WARN")
            except Exception as e:
                log(f"  [PUMP-EXIT] Error: {e}", "WARN")
        
        # ── 0b. Ride-It Exit (2-phase + volume spike override) ──────────────
        # Check if this trade's signal uses ride-it exit
        use_ride_it = False
        if RR_EXIT_ENABLED:
            for part in signal_parts:
                if _match_exit_config(part) == 'ride_it':
                    use_ride_it = True
                    break
        if use_ride_it and not is_ceo_trade and not is_linreg_fade_pos:
            try:
                from ride_it_exit import manage_ride_it_exit
                ride_result = manage_ride_it_exit(token, direction, cur, pos, trade_id)
                ride_action = ride_result.get('action', 'HOLD')
                if ride_action == 'EXIT':
                    # P0: canonical label; full engine reason (may embed numbers/%)
                    # preserved in exit_detail → exit_conditions
                    _rr_ride_reason = ride_result.get('reason', 'ride_it_exit')
                    close_paper_position(trade_id, "ride_it_exit", exit_detail=_rr_ride_reason)
                    closed_count += 1
                    log(f"  [RIDE-IT] {token} {direction}: {_rr_ride_reason}")
                    continue
                elif ride_action == 'TRAIL_SL':
                    new_sl = ride_result.get('new_sl')
                    if new_sl and new_sl > 0:
                        pos['stop_loss'] = new_sl
            except ImportError:
                pass  # ride_it_exit not available
            except Exception as e:
                log(f"  [RIDE-IT] Error: {e}", "WARN")
        
        # ── 0. Exit routing ────────────────────────────────────────────────────
        # CEO trades (manual/pending/auto): the MANUAL EXIT MANAGER owns their
        # SL/TP — predefined levels honored as set + close trailing only.
        # RR engine EXCLUDED for them (CEO directive 2026-10-22: it moved these
        # SLs structurally — #16306/#16317 — and mislabelled exits rr_engine_*).
        # FIX: prefix matching — 'rs-s34' should match 'rs' key in config
        # (is_ceo_trade + _mxm hoisted to loop top)
        use_rr_engine = False
        if RR_EXIT_ENABLED and not is_ceo_trade and not is_linreg_fade_pos:
            for part in signal_parts:
                if _match_exit_config(part) == 'rr_engine':
                    use_rr_engine = True
                    break
        if is_ceo_trade:
            try:
                _mx_cur = float(pos.get("current_price") or 0)
                _mx_entry = float(pos.get("entry_price") or 0)
                if _mxm.update_trail(pos, direction, _mx_cur, _mx_entry):
                    adjusted_count += 1
            except Exception as e:
                log(f"  [MANUAL-TRAIL] {token} {direction}: error — {e}", "WARN")
        if use_rr_engine:
            try:
                from risk_reward_engine import manage_exit
                current_sl = float(pos.get("stop_loss") or 0)
                entry_price = float(pos.get("entry_price") or 0)
                # FIX (2026-10-16): was passing cursor `cur` instead of current price
                current_price = float(pos.get("current_price") or entry_price or 0)
                rr_result = manage_exit(token, direction, current_price, entry_price, current_sl if current_sl > 0 else None)
                rr_action = rr_result.get('action', 'HOLD')
                if rr_action in ('TAKE_PROFIT', 'CUT_LOSS', 'EXIT'):
                    # P0: canonical family label — engine reasons embed per-trade
                    # numbers after the colon ('support_break: 123.4567 broken
                    # (touches=3)'), which fragmented exit_reason. Family = text
                    # before the first ':'; full string preserved in exit_detail.
                    _rr_raw = rr_result.get('reason', rr_action) or rr_action
                    _rr_family = 'rr_engine_' + _rr_raw.split(':')[0].replace(' ', '_').strip('_')
                    close_paper_position(trade_id, _rr_family, exit_detail=f"rr_engine {_rr_raw}")
                    closed_count += 1
                    log(f"  [RR-ENGINE] {token} {direction}: {rr_action} — {_rr_raw}")
                    continue  # skip other exit checks
                elif rr_action == 'TRAIL_SL':
                    # Update SL in memory AND persist to DB
                    new_sl = rr_result.get('new_sl')
                    if new_sl and new_sl > 0 and entry_price > 0:
                        old_sl_in_memory = float(pos.get("stop_loss") or 0)
                        pos['stop_loss'] = new_sl
                        # Persist to DB so ATR SL check uses the tighter value
                        # BUG-1 FIX (2026-10-16): CAS write — only update if SL hasn't
                        # changed since we read it. Prevents clobbering manual edits.
                        # BUG-4 FIX (2026-10-16): Add AND status='open' — don't update
                        # closed trades (bug_hunter BUG-4)
                        db_conn = None
                        db_cur = None
                        try:
                            import psycopg2
                            from _secrets import BRAIN_PASSWORD, BRAIN_HOST
                            db_conn = psycopg2.connect(host=BRAIN_HOST, dbname='brain',
                                                    user='postgres', password=BRAIN_PASSWORD,
                                                    connect_timeout=5)
                            db_cur = db_conn.cursor()
                            db_cur.execute(
                                "UPDATE trades SET stop_loss = %s WHERE id = %s AND status = 'open' AND stop_loss = %s",
                                (float(new_sl), trade_id, old_sl_in_memory))
                            if db_cur.rowcount == 0:
                                log(f"  [RR-ENGINE] {token}: CAS skip — SL changed since read (manual edit?)", "WARN")
                            db_conn.commit()
                        except Exception as e:
                            log(f"  [RR-ENGINE] DB persist failed: {e}", "WARN")
                        finally:
                            try:
                                if db_cur: db_cur.close()
                            except Exception:
                                pass
                            try:
                                if db_conn: db_conn.close()
                            except Exception:
                                pass
                        adjusted_count += 1
                        log(f"  [RR-ENGINE] {token} {direction}: TRAIL_SL → ${new_sl:.4f}")
                        # IMMEDIATE BREACH CHECK: if price already breaches the
                        # new trailed SL, close with rr_engine_trail_hit and
                        # skip the ATR check — otherwise the ATR check steals
                        # the label (atr_trail_hit instead of rr_engine_*).
                        _cur_px = float(pos.get("current_price") or 0)
                        if _cur_px > 0:
                            _breached = (
                                (direction == 'LONG' and _cur_px <= new_sl) or
                                (direction == 'SHORT' and _cur_px >= new_sl)
                            )
                            if _breached:
                                close_paper_position(trade_id, 'rr_engine_trail_hit',
                                                     exit_detail=f"rr_engine trail SL breached: px={_cur_px:.4f} sl={new_sl:.4f}")
                                closed_count += 1
                                log(f"  [RR-ENGINE] {token} {direction}: TRAIL SL IMMEDIATELY BREACHED — closing at rr_engine_trail_hit")
                                continue
                    elif new_sl and new_sl > 0:
                        # BUG-2 FIX (2026-10-16): entry_price invalid — skip the
                        # trail (breakeven guard would be disabled), but FALL
                        # THROUGH to ATR/other exit checks. The old `continue`
                        # here skipped ALL exit checks for this position, so an
                        # entry_price=0 trade never got ATR-checked (bug_hunter
                        # MED finding 2026-10-17).
                        log(f"  [RR-ENGINE] {token} {direction}: skip trail — entry_price={entry_price} invalid", "WARN")
            except Exception as e:
                log(f"  [RR-ENGINE] {token} {direction}: error — {e}", "WARN")

        # ── 1. ATR TP/SL hit detection (internal close) ────────────────────────
        # ATR TP/SL is the primary exit — run FIRST so standard exits always fire
        # before speculative wave_turn counter-trend exits.
        # close_paper_position() handles internal DB close + market mirror to HL.
        # H-1 (agent-4 HIGH): passing [pos] made the stack-leader map
        # self-only → the gate never suppressed anything here (the live
        # success was the guardian's ordering-luck, not this gate). Pass
        # the FULL list and filter to this row: the leader map sees the
        # siblings, each iteration still only closes its own row.
        atr_hits = [h for h in check_atr_tp_sl_hits(positions)
                    if h.get('trade_id') == pos.get('id')]
        for hit in atr_hits:
            log(f"  [ATR HIT] {token} {direction} {hit['hit_reason']}: "
                  f"price={hit['current_price']:.6f} SL={hit['stop_loss']:.6f} TP={hit['target']:.6f}")
            close_paper_position(hit['trade_id'], hit['hit_reason'])
            closed_count += 1
        if atr_hits:
            continue  # Position closed — skip remaining checks

        # ── 2. WAVE TURN EXIT (SPEED FEATURE) ─────────────────────────────────
        # Wave turn detection: z-score extreme AND acceleration flipping direction.
        # Fires AFTER ATR — wave turns are counter-trend exits that should only
        # fire on positions that survived standard TP/SL.
        #
        # TOP FORMING:  z_score > +1.5 AND acceleration < 0 → close LONGs
        # BOTTOM FORMING: z_score < -1.5 AND acceleration > 0 → close SHORTs
        wave_turn_fired = False
        # Bug-B fix: removed trailing_active (always False, trailing is via ATR SL)
        if SPEED_TRACKER is not None:
            spd = SPEED_TRACKER.get_token_speed(token)
            if spd:
                z_score = spd.get('price_velocity_5m', 0)
                accel = spd.get('price_acceleration', 0)
                wave_turn = False
                if direction == 'LONG' and z_score > 1.5 and accel is not None and accel < 0:
                    wave_turn = True
                    reason = f"wave_turn_top_z{z_score:+.2f}_acc{accel:+.4f}"
                elif direction == 'SHORT' and z_score < -1.5 and accel is not None and accel > 0:
                    wave_turn = True
                    reason = f"wave_turn_bottom_z{z_score:+.2f}_acc{accel:+.4f}"

                if wave_turn and not is_linreg_fade_pos:
                    # Bug-B fix: removed trailing_active check (always False, trailing is via ATR SL)
                    # P0: canonical label 'wave_turn'; z/accel detail kept in exit_detail
                    # linreg-fade exempt: early counter-trend cut not in V8 structure.
                    close_paper_position(trade_id, "wave_turn", exit_detail=reason)
                    closed_count += 1
                    wave_turn_fired = True
                    log(f"  🌊 WAVE TURN EXIT {token} {direction} {live_pnl:+.2f}% [{reason}]")

                    # ── 2b. Counter-signal injection ──────────────────────────
                    opposite_dir = 'SHORT' if direction == 'LONG' else 'LONG'
                    counter_source = 'wave_turn,momentum'
                    counter_conf = min(85, max(60, abs(accel) * 500 + 60))
                    counter_sig_type = 'wave_turn'
                    try:
                        from signal_schema import add_signal as _add_sig
                        new_sid = _add_sig(
                            token=token,
                            direction=opposite_dir,
                            signal_type=counter_sig_type,
                            source=counter_source,
                            confidence=counter_conf,
                            value=str(abs(accel)),
                            price=cur,  # Bug-C fix: was 0, decider_run rejects price=0
                            exchange='hyperliquid',
                            timeframe='5m',
                            z_score=z_score,
                            z_score_tier='wave_turn_exit',
                        )
                        log(f"  🌊 WAVE TURN counter injected: {token} {opposite_dir} conf={counter_conf:.0f}% sig_id={new_sid}")
                    except Exception as inj_err:
                        log(f"  🌊 WAVE TURN counter injection failed for {token}: {inj_err}")

                    continue  # Position closed — skip remaining checks

        # ── 3. MACD-Rules Engine Cascade Flip (2026-04-06) ───────────────────
        # Use macd_rules.py for proper entry/exit/flip signal detection.
        # Replaces the simple cross_under/cross_over check with full state machine.
        if token.upper() in MACD_CASCADE_FLIP_TOKENS:
            from macd_rules import get_macd_exit_signal, compute_macd_state, compute_mtf_macd_alignment

            # ── MTF MACD Alignment ultra-confirmation (2026-04-06) ──────────
            # If ALL 3 TFs (4H/1H/15m) flip direction, this is an extremely
            # rare event — trigger cascade flip immediately with max confidence.
            mtf_align = compute_mtf_macd_alignment(token)
            mtf_all_flipped = False
            if mtf_align is not None:
                # all_tfs_bearish means all 3 TFs bearish → SHORT direction confirmed
                # If we're LONG and all TFs bearish → immediate cascade flip
                # all_tfs_bullish means all 3 TFs bullish → LONG direction confirmed
                # If we're SHORT and all TFs bullish → immediate cascade flip
                if mtf_align['all_tfs_bearish'] and direction == 'LONG':
                    mtf_all_flipped = True
                    log(f"  [MTF ALIGN] {token} 4H/1H/15m all bearish → immediate cascade flip")
                elif mtf_align['all_tfs_bullish'] and direction == 'SHORT':
                    mtf_all_flipped = True
                    log(f"  [MTF ALIGN] {token} 4H/1H/15m all bullish → immediate cascade flip")

                # Log TF states for monitoring
                for tf_name, state in mtf_align['tf_states'].items():
                    if state is not None:
                        log(f"    [MTF ALIGN {tf_name}] regime={state.regime.name} "
                              f"bull_score={state.bullish_score:+d} macd_above={state.macd_above_signal} "
                              f"hist={state.histogram:+.6f}")

            macd_result = get_macd_exit_signal(token, direction)

            if macd_result['state'] is not None:
                s = macd_result['state']
                # Log MACD state for monitoring
                log(f"  [MACD] {token} bull_score={s.bullish_score:+d} "
                      f"regime={'BULL' if s.regime.value==1 else 'BEAR' if s.regime.value==-1 else 'NEUTRAL'} "
                      f"xover={'FRESH' if abs(s.crossover_freshness.value)==2 else 'STALE'} "
                      f"hist={s.histogram:+.6f} rate={s.histogram_rate:+.2f}")

            if CASCADE_FLIP_ENABLED and mtf_all_flipped:
                # Ultra-confirmed cascade flip — all TFs flipped direction
                flip_info = {
                    'opposite_dir': 'SHORT' if direction == 'LONG' else 'LONG',
                    'conf': 95.0,
                    'source': 'mtf_macd_alignment',
                    'reason': 'all_tfs_reversed',
                    'sig_id': None,
                }
                cascade_flipped = cascade_flip(
                    token, direction, trade_id,
                    live_pnl, flip_info,
                    entry_price=float(pos.get('entry_price') or 0)
                )
                if cascade_flipped:
                    closed_count += 1
                    continue

            # ── Cascade Direction Flip (2026-04-06) ─────────────────────────────
            # If cascade is ACTIVE and the cascade direction is OPPOSITE to our
            # current position — flip immediately. Cascade is the LEAD indicator
            # and means the market is already cascading in the other direction.
            from macd_rules import cascade_entry_signal
            cascade = cascade_entry_signal(token)
            if CASCADE_FLIP_ENABLED and cascade['cascade_active'] and cascade['cascade_direction'] and cascade['cascade_direction'] != direction:
                log(f"  [CASCADE FLIP] {token} {direction} → {cascade['cascade_direction']} "
                      f"(cascade active, lead={cascade['lead_tf']}, confirm={cascade['confirmation_count']}, "
                      f"reason={cascade['entry_block_reason']})")
                flip_info = {
                    'opposite_dir': cascade['cascade_direction'],
                    'conf': 95.0,
                    'source': 'cascade_direction',
                    'reason': f'cascade_{cascade["cascade_direction"].lower()}_confirmed',
                    'sig_id': None,
                }
                cascade_flipped = cascade_flip(
                    token, direction, trade_id,
                    live_pnl, flip_info,
                    entry_price=float(pos.get('entry_price') or 0)
                )
                if cascade_flipped:
                    closed_count += 1
                    continue

            if CASCADE_FLIP_ENABLED and macd_result['should_flip'] and macd_result['reasons']:
                primary_reason = macd_result['reasons'][0]
                log(f"  [MACD FLIP] {token} {direction} → flipping: {macd_result['reasons']}")
                flip_info = {
                    'opposite_dir': 'SHORT' if direction == 'LONG' else 'LONG',
                    'conf': 85.0,
                    'source': 'macd_rules_engine',
                    'reason': primary_reason[:80],
                    'sig_id': None,
                }
                cascade_flipped = cascade_flip(
                    token, direction, trade_id,
                    live_pnl, flip_info,
                    entry_price=float(pos.get('entry_price') or 0)
                )
                if cascade_flipped:
                    closed_count += 1
                    continue
            elif macd_result['should_exit'] and macd_result['reasons']:
                # Exit without flip (market not set up for reverse)
                for reason in macd_result['reasons']:
                    if reason.startswith('FLIP:'):
                        continue
                    log(f"  [MACD EXIT] {token} {direction} → exiting: {reason}")
                    # P0 (review fix #2/#5): macd reasons embed indicator distance %
                    # (NOT pnl — e.g. 'macd_diverging_bear_52.3%'). Strip the trailing
                    # numeric-% token for the label; full string → exit_detail so the
                    # pnl-extraction regex never sees the indicator value.
                    _macd_family = reason
                    if _macd_family.endswith('%'):
                        _macd_parts = _macd_family.rsplit('_', 1)
                        if len(_macd_parts) == 2:
                            _macd_family = _macd_parts[0]
                    close_paper_position(trade_id, _macd_family, exit_detail=reason)
                    closed_count += 1
                    break
                if closed_count > original_closed:
                    continue

        # ── 3. Cascade flip (speed-armed reversal — fires before cut_loser) ───
        # Only fires if trailing is NOT active (don't flip during trailing).
        # Speed-armed state machine inside check_cascade_flip():
        #   loss > -0.25%  → not armed, nothing fires
        #   loss <= -0.25% → armed: speed check, log, wait for trigger
        #   loss <= -0.50% (pctl 50-80) OR -0.35% (pctl > 80) → FLIP
        cascade_flipped = False
        # Bug-B fix: removed trailing_active check (always False, trailing is via ATR SL)
        if CASCADE_FLIP_ENABLED and live_pnl <= CASCADE_FLIP_ARM_LOSS:
            flip_info = check_cascade_flip(token, direction, live_pnl, SPEED_TRACKER)
            if flip_info:
                cascade_flipped = cascade_flip(
                    token, direction, trade_id,
                    live_pnl, flip_info,
                    entry_price=float(pos.get('entry_price') or 0)
                )
                if cascade_flipped:
                    closed_count += 1
                    continue  # Position was flipped — skip remaining checks

        # ── 3b. Cascade Flip V2 (unified scoring engine) ──────────────────────
        # V2: directional momentum + confidence-weighted adaptive threshold.
        # Runs AFTER v1 checks — if v1 already flipped, skip.
        # Both CASCADE_FLIP_ENABLED AND CASCADE_FLIP_V2_ENABLED must be True.
        if not cascade_flipped and CASCADE_FLIP_ENABLED and CASCADE_FLIP_V2_ENABLED:
            try:
                from cascade_flip_v2 import compute_flip_score, cascade_flip_v2
                from cascade_flip_v2 import is_in_post_flip_window, get_flip_budget, get_current_flip_count

                # Anti-whipsaw: skip if token is in post-flip cooldown window
                if is_in_post_flip_window(token):
                    log(f"  [CFV2] {token} in post-flip window — skipping evaluation")
                else:
                    # Adaptive budget: skip if token at flip limit
                    budget = get_flip_budget(token)
                    current_flips = get_current_flip_count(token)
                    if current_flips >= budget:
                        log(f"  [CFV2] {token} at flip budget ({current_flips}/{budget}) — skipped")
                    else:
                        flip_score = compute_flip_score(
                            token, direction, live_pnl, SPEED_TRACKER
                        )
                        if flip_score and flip_score['flip_score'] >= flip_score['threshold']:
                            flip_info_v2 = {
                                'opposite_dir': flip_score['opposite_dir'],
                                'conf': flip_score['flip_score'],
                                'source': flip_score['source'],
                                'sig_id': None,
                                'price': flip_score.get('price', 0),
                                'flip_score': flip_score['flip_score'],
                                'threshold': flip_score['threshold'],
                                'reasons': flip_score['reasons'],
                            }
                            cascade_flipped = cascade_flip_v2(
                                token, direction, trade_id,
                                live_pnl, flip_info_v2,
                                entry_price=float(pos.get('entry_price') or 0)
                            )
                            if cascade_flipped:
                                closed_count += 1
                                continue
                        elif flip_score:
                            log(f"  [CFV2] {token} score={flip_score['flip_score']:.0f} "
                                f"< threshold={flip_score['threshold']:.0f} — no flip")
            except ImportError:
                pass  # cascade_flip_v2 not available
            except Exception as e:
                log(f"  [CFV2] {token} error: {e}")

        # ── 5. Cut loser — immediate SL breach only ──────────────────────────────
        # Only fires when actual stop_loss price is breached (Priority 1 in should_cut_loser).
        # Probabilistic cutting is handled by cut_loser.py (two-tier + trailing).
        # Race prevention: check guardian markers before closing.
        if should_cut_loser(live_pnl, pos):
            # P0: canonical label; pnl detail moved to exit_detail (exit_conditions)
            # LABEL FIX (CEO 2026-11-11: "last trade was killed by cut_loser" —
            # it was #16861's plain SL breach, the label made it look like an
            # exotic actor). CEO-trade stops are the ownership receipt:
            # manual_sl_hit (stop side) / manual_trail_hit (profit side).
            _reason = "cut_loser"
            try:
                import manual_exit_manager as _mxm_lc
                if _mxm_lc.is_managed_signal(pos.get('signal')):
                    _ep = float(pos.get('entry_price') or 0)
                    _slv = float(pos.get('stop_loss') or 0)
                    _dir = str(pos.get('direction') or direction or '').upper()
                    _on_profit = bool(_ep and _slv) and (
                        (_dir == 'SHORT' and _slv < _ep) or
                        (_dir == 'LONG' and _slv > _ep))
                    _reason = "manual_trail_hit" if _on_profit else "manual_sl_hit"
            except Exception:
                pass
            close_paper_position(trade_id, _reason, exit_detail=f"cut_loser_pct={live_pnl:+.2f}%")
            closed_count += 1
            log(f"  {'CUT_LOSER' if _reason == 'cut_loser' else _reason.upper() + ' (stop breach)'} {token} {direction} {live_pnl:+.2f}%")
            # bug_hunter 2026-10-31: every other close site in this loop
            # continues. Falling through let stale/time/peak/UGB-PT/MFE-EXIT
            # re-close the SAME trade in this iteration: the row update dedups,
            # but close_paper_position runs set_loss_cooldown() BEFORE the
            # status-guarded UPDATE → double streak increments (2h→4h→8h
            # escalates at 2x), inflated closed_count, and bogus would-fire
            # lines in the shadow eval sets (DISTINCT-id based).
            continue

        # ── 6. SPEED: Stale winner/loser exit ─────────────────────────────────
        # SPEED FEATURE: closes positions that are in profit but flat (stale winner)
        # or in loss but flat for 30+ min (stale loser).
        # Fires alongside trailing SL — doesn't replace it. Compliments cascade_flip.
        # Bug-B fix: removed trailing_active check (always False, trailing is via ATR SL)
        stale_close, stale_reason = check_stale_position(token, live_pnl, direction)
        # linreg-fade exempt (bug_hunter #5): stale-loser cuts at -1.0% after
        # 8min — the same early loss-lock V9 measured as fatal (WR 53.6->38.3).
        # CEO 2026-11-14 structure-only doctrine (F-2, verifier 0090d750):
        # stale_exit is a PnL-stall exit, NOT a structure break — loser
        # -1.0%/8min, winner +0.6%/120min (hermes_constants:585-587) — and
        # it was #16909's second near-miss (4min stall < 8min). Managed
        # trades carrying an active stop are structure-governed: this clock
        # skips them (both branches). Non-managed / stop-less unchanged;
        # linreg-fade exemption unchanged.
        if stale_close and not is_linreg_fade_pos and not structure_governed(_pos_signal, pos.get('stop_loss')):
            # P0: canonical label; stalled_* detail moved to exit_detail.
            # (Old f"stale_exit_{stale_reason}" produced 55-char close_reasons that
            # overflowed varchar(50) — likely why no stale_exit rows ever landed.)
            close_paper_position(trade_id, "stale_exit", exit_detail=stale_reason)
            closed_count += 1
            log(f"  STALE EXIT {token} {direction} {live_pnl:+.2f}% [{stale_reason}]")
            continue  # Skip trailing SL update for closed position

        # ── 6a. UNIVERSAL MAX HOLD — Safety Net ─────────────────────────────
        # Force-close any position held longer than UNIVERSAL_MAX_HOLD_MINUTES.
        # Prevents stale positions from locking capital (WLFI 678min, SEI 1161min).
        # BUG FIX: exempt ride_it signals — their 24h max hold is longer than 8h universal.
        # bug_hunter fix: align with _match_exit_config — add underscore variants.
        # own-conclusions fix: 'mover' -> 'mover-' to avoid over-matching mover+ (removed from ride_it).
        _pos_signal = str(pos.get('signal', '') or '')
        _is_ride_it = any(s in _pos_signal for s in (
            'ride_it', 'trend-ride', 'trend_ride',
            'volume-breakout', 'volume_breakout',
            'mover-',  # mover- maps to ride_it; mover+ was removed (own-conclusions 2026-10-06)
        )) and 'linreg-fade' not in _pos_signal and 'linreg_fade' not in _pos_signal  # linreg-fade always gets the 8h close (V8)
        # atr-trend exit trial (CEO deep run 20261119T225832Z): when the flag
        # is True, atr-trend rides are exempt from the 8h universal hold too
        # (sim assumed 24h). Flag False = no-op, identical to today. The
        # linreg-fade exclusion is preserved (V8 always gets the 8h close).
        from hermes_constants import ATR_TREND_EXIT_TRIAL_ENABLED
        if ATR_TREND_EXIT_TRIAL_ENABLED and ('atr-trend' in _pos_signal or 'atr_trend' in _pos_signal) \
                and 'linreg-fade' not in _pos_signal and 'linreg_fade' not in _pos_signal:
            _is_ride_it = True
        _mh_exempt = structure_governed(_pos_signal, pos.get('stop_loss'))
        if UNIVERSAL_MAX_HOLD_MINUTES > 0 and open_time and not _is_ride_it \
                and not _mh_exempt:
            try:
                if isinstance(open_time, str):
                    _open_dt = datetime.fromisoformat(open_time.replace('Z', '+00:00'))
                else:
                    _open_dt = open_time
                if _open_dt.tzinfo is None:
                    _open_dt = _open_dt.replace(tzinfo=timezone.utc)
                _age_min = (datetime.now(timezone.utc) - _open_dt).total_seconds() / 60
                if _age_min >= UNIVERSAL_MAX_HOLD_MINUTES:
                    close_paper_position(trade_id, "UNIVERSAL_MAX_HOLD")
                    closed_count += 1
                    log(f"  MAX_HOLD {token} {direction} {live_pnl:+.2f}% — held {_age_min:.0f}min > {UNIVERSAL_MAX_HOLD_MINUTES}min")
                    continue
            except Exception:
                pass  # age check failure — skip, don't crash

        # ── 6b. SOFT PEAK-EXIT TRIGGER (1hr tight trail) ────────────────────────
        # After 1 hour open, if trade is flat/negative (hasn't gone in our direction),
        # set a tight trailing SL 0.3% from current price. The trailing engine then
        # tightens this as price moves favorably. Captures whatever profit is available.
        SOFT_TRIGGER_HOURS = 2.0  # was 1.0 — 1h kills trades that haven't developed yet
        # FIX 2026-10-21: widened 0.003→0.006. T directive: "SL is too tight, we're
        # getting stopped out in chop." Bug_hunter found this was the REAL cause of
        # BTC (-0.31%), NEO (-0.33%), SOL (-0.23%) stop-outs — not the ATR floor.
        # At 0.3%, any noise dip in chop hits the SL. 0.6% survives chop noise while
        # still protecting against real reversals. Evidence: 0.5-1.0% SL band has
        # 51% WR vs 32.8% for <0.5% band.
        SOFT_TRAIL_PCT = 0.006  # 0.6% trailing distance (was 0.3%)
        _ot = pos.get('open_time')
        # CEO trades: soft trigger rewrites the predefined SL on old losers —
        # third actor, forbidden; CEO levels + safety nets only (2026-10-22).
        # linreg-fade: same exclusion — the 2h soft-trail locks losses BEFORE
        # the 8h mean-reversion recovery (backtest V9 vs V8: 1m SHORT WR
        # 38.3% vs 53.6%, avg +0.074% vs +0.132%). Its protection is the wide
        # 6% SL + the 8h UNIVERSAL_MAX_HOLD close (V8 = validated structure,
        # brain/linreg-fade-research.md).
        if _ot and live_pnl <= 0 and not is_ceo_trade and not is_linreg_fade_pos:
            try:
                if isinstance(_ot, str):
                    _ot_dt = datetime.fromisoformat(_ot.replace('Z', '+00:00'))
                else:
                    _ot_dt = _ot
                if _ot_dt.tzinfo is None:
                    _ot_dt = _ot_dt.replace(tzinfo=timezone.utc)
                _age_h = (datetime.now(timezone.utc) - _ot_dt).total_seconds() / 3600
                if _age_h >= SOFT_TRIGGER_HOURS:
                    cur_sl = float(pos.get('stop_loss') or 0)
                    cur_price = float(pos.get('current_price') or 0)
                    if cur_sl > 0 and cur_price > 0:
                        need_update = False
                        if direction == 'LONG':
                            # Tight trail: SL just below current price
                            soft_sl = round(cur_price * (1 - SOFT_TRAIL_PCT), 8)
                            # Only raise SL (trailing gate semantics) — never lower
                            if soft_sl > cur_sl:
                                new_sl = soft_sl
                                need_update = True
                        elif direction == 'SHORT':
                            # Tight trail: SL just above current price
                            soft_sl = round(cur_price * (1 + SOFT_TRAIL_PCT), 8)
                            # Only lower SL (trailing gate semantics) — never raise
                            if soft_sl < cur_sl:
                                new_sl = soft_sl
                                need_update = True
                        if need_update:
                            pos['stop_loss'] = new_sl
                            # Persist to DB so ATR engine sees the floor
                            _conn_st = get_db_connection()
                            if _conn_st:
                                _cur_st = None
                                try:
                                    _cur_st = get_cursor(_conn_st)
                                    _cur_st.execute("""
                                        UPDATE trades SET stop_loss = %s, updated_at = NOW()
                                        WHERE id = %s AND status = 'open'
                                    """, (new_sl, trade_id))
                                    _conn_st.commit()
                                except Exception as e:
                                    log(f"  SOFT TRIGGER DB write failed for {token}: {e}")
                                finally:
                                    if _cur_st:
                                        _cur_st.close()
                                    _conn_st.close()
                            log(f"  SOFT TRIGGER {token} {direction} SL set to {new_sl:.6f} "
                                  f"(was {cur_sl:.6f}, 0.3% trail from {cur_price:.6f}, "
                                  f"age={_age_h:.1f}h, pnl={live_pnl:+.2f}%)")
            except Exception as e:
                log(f"  SOFT TRIGGER error for {token}: {e}")

        # ── 7. HARD MAX-LOSS EXIT ──────────────────────────────────────────────
        # Safety net: if trade is losing >= HARD_MAX_LOSS_PCT, close immediately.
        # No stall/speed/SL checks — this is a hard stop to prevent deep bleeding.
        # Covers the gap between stale loser (-0.6%) and guardian cut_loser (-5%).
        #
        # LEVERAGE-AWARE (CEO 2026-10-07): live_pnl is unleveraged price-move %;
        # CUT_LOSER_PNL is ACCOUNT %. Account loss = price_move × leverage.
        # Was: -1% price at lev 4 = -4% account bleed (hard_max_loss 7d 0%WR).
        # Now: fire when account loss exceeds CUT_LOSER_PNL (-1.50% account).
        # VOL-SCALED (brain_auditor 2026-10-08): trail arms at +0.40% price but
        # HML killed at -0.30% price @lev5 — EXTREME noise never let trail work.
        # 7d HML 66T -$8.72 #1 bleed, 56/66 MFE>0. Widen by ATR when ATR provides
        # more room than the account threshold. HML only fires on losers.
        _hml_lev = max(float(pos.get('leverage') or 1), 1.0)
        HARD_MAX_LOSS_PCT = CUT_LOSER_PNL_HERMES / _hml_lev
        # SHADOW (CEO 2026-10-18): log what HML would be with ATR floor.
        # MoE finding: CUT_LOSER_PNL=-3% account → -0.6% price @lev5 preempts
        # the 1.3% ATR stop on every trade. Shadow logs the corrected threshold
        # without changing behavior. Data for 7d eval before enforcement.
        try:
            from hermes_constants import ATR_SL_MIN as _shadow_atr_min
            # UNIT FIX (brain_auditor 2026-10-22): ATR_SL_MIN is a FRACTION
            # (0.015 = 1.5%) while live_pnl / HARD_MAX_LOSS_PCT are PERCENT.
            # Was: min(HML, -0.015) — shadow always == actual, so the CEO
            # 2026-10-18 pre-registered shadow logged 0 lines since ship (7d
            # eval would have had no data). Now: -1.5% price ATR floor.
            _shadow_hml = min(HARD_MAX_LOSS_PCT, -abs(_shadow_atr_min) * 100.0)
            if _shadow_hml != HARD_MAX_LOSS_PCT and trade_id not in _hml_shadow_logged:
                _hml_shadow_logged.add(trade_id)
                # trade_id in line: _hml_shadow_logged is per-process and position_manager
                # is a fresh process every pipeline minute, so dedup does not persist
                # across runs (102 lines / 1 trade observed 2026-10-22). Eval must
                # DISTINCT on trade_id.
                # live_pnl added (brain_auditor 2026-10-22): without it every line is
                # identical thresholds, so the Oct 25 eval cannot tell an exit-time
                # poll from an idle one. Filter lines where live_pnl ~= actual.
                log(f"  📊 [HML-SHADOW] {token}: actual={HARD_MAX_LOSS_PCT:.3f}% shadow={_shadow_hml:.3f}% "
                    f"live_pnl={live_pnl:+.3f}% (ATR floor {_shadow_atr_min * 100:.2f}%, "
                    f"lev={_hml_lev:.0f}, trade_id={trade_id})", 'INFO')
        except Exception:
            pass
        # D3 TRAIL-MIN-GAP REMOVED (CEO 2026-10-12): the -0.60% trail floor only
        # ever fired at lev>=4, and only to WIDEN HML past CUT_LOSER account limit
        # (lev5: -0.60% price = -3.0% acct vs limit -2.0% acct) — same bug class as
        # the vol floor (capped Oct 10). 7d hard_max_loss 49T avg -3.35% acct,
        # 80% never armed trail (MFE<0.40%). Account limit now governs everywhere.
        # HML_TRAIL_MIN_GAP_PCT left in constants (unused) — do not re-add floor.
        try:
            from volatility_gate_v2 import get_atr_pct as _hml_get_atr
            _hml_atr = _hml_get_atr(token)
        except Exception:
            _hml_atr = None
        if _hml_atr is not None and _hml_atr > 0:
            # Vol floor in price move %: -HML_VOL_ATR_MULT × ATR
            _hml_vol_floor = -float(HML_VOL_ATR_MULT) * float(_hml_atr)
            # FIX (2026-10-10): vol floor must NOT be wider than account limit.
            # Vol floor is price %; account limit is CUT_LOSER_PNL/lev (also price %).
            # If vol floor is wider, it allows account loss beyond CUT_LOSER_PNL.
            # Example: ATR 1.57, lev 5 → vol floor -0.785% price = -3.93% account
            # but CUT_LOSER_PNL = -2.00% account. Cap vol floor at account limit.
            _hml_account_cap = CUT_LOSER_PNL_HERMES / _hml_lev  # account limit in price %
            if _hml_vol_floor < _hml_account_cap:
                _hml_vol_floor = _hml_account_cap  # don't exceed account limit
            if _hml_vol_floor < HARD_MAX_LOSS_PCT:
                HARD_MAX_LOSS_PCT = _hml_vol_floor
        # ponytail: self-check — lev5 CUT_LOSER -0.30 → D3 floor -0.60; EXTREME ATR 1.5 → -0.75; NORMAL ATR 0.3 → -0.60
        # JUP HML shadow (CEO verdict 2026-10-31 #1: SHADOW ONLY, ship-now
        # rejected). Would-fire marks for mirror trades at -0.65/-0.50 price
        # against the CURRENT -4.00 CUT_LOSER baseline. Eval: DISTINCT id on
        # `[JUP-SHADOW-HML]` lines (fresh process per pipeline minute logs
        # every poll below threshold — same basis as UGB-BE's 504 lines).
        try:
            if 'jup_yolo' in (_pos_signal or '').lower():
                from hermes_constants import JUP_YOLO_HML_SHADOW_THRESHOLDS as _jhs_ts
                _jhs_fired = ' '.join(
                    f"{abs(t):.2f}={'Y' if live_pnl <= t else 'n'}" for t in _jhs_ts)
                log(f"  [JUP-SHADOW-HML] id={trade_id} {token} {direction} "
                    f"live={live_pnl:+.3f}% act_thresh={HARD_MAX_LOSS_PCT:+.2f}% "
                    f"would={_jhs_fired}")
        except Exception as _jhs_e:
            # bug_hunter audit: this was still a bare pass — the exact swallow
            # that hid the trail block's NameError. Never hide a shadow death.
            log(f"  [JUP-SHADOW-HML] error for {token}: {type(_jhs_e).__name__}: {_jhs_e}")

        # JUP trail shadow (CEO verdict 2026-10-31 #2: APPROVED via
        # automatic-implementation — ship OFF). Counterfactual: arm at
        # JUP_YOLO_TRAIL_SHADOW_ARM_ATR_MULT×ATR instead of the fixed
        # PM_TRAIL_ACTIVATE_PCT, plus a scaled-distance mark. PM_TRAIL_* are
        # CEO_PROTECTED_FLAGS — this logs only; the fixed arm stays live.
        # Eval: `[JUP-SHADOW-TRAIL]` DISTINCT id, take max fav; compare
        # would-armed vs actual exits at JUP_YOLO_SHADOW_EVAL_N trades.
        try:
            if 'jup_yolo' in (_pos_signal or '').lower():
                from hermes_constants import (JUP_YOLO_TRAIL_SHADOW_ARM_ATR_MULT as _jts_am,
                                              JUP_YOLO_TRAIL_SHADOW_DIST_ATR_MULT as _jts_dm,
                                              # PM_TRAIL_DISTANCE_PCT is NOT a module-level
                                              # name here (only ACTIVATE is imported) — the
                                              # bare except below hid a NameError and the
                                              # whole shadow never logged.
                                              PM_TRAIL_DISTANCE_PCT)
                from volatility_gate_v2 import get_atr_pct as _jts_atr
                _jts_a = _jts_atr(token)
                _jts_en = float(pos.get('entry_price') or 0)
                _jts_hi = float(pos.get('highest_price') or 0)
                _jts_lo = float(pos.get('lowest_price') or 0)
                # _jts_hi > 0 guard (bug_hunter): a LONG whose HL data never
                # fetched would log fav=-100% every poll — misleading eval data.
                if (_jts_a and _jts_a > 0 and _jts_en > 0
                        and ((_jts_hi > 0) if direction == 'LONG' else True)):
                    if direction == 'LONG':
                        _jts_fav = (_jts_hi / _jts_en - 1.0) * 100
                    else:
                        _jts_fav = (1.0 - _jts_lo / _jts_en) * 100 if _jts_lo else 0.0
                    _jts_arm = float(_jts_a) * float(_jts_am)
                    _jts_dist = float(_jts_a) * float(_jts_dm)
                    log(f"  [JUP-SHADOW-TRAIL] id={trade_id} {token} {direction} "
                        f"live={live_pnl:+.3f}% fav={_jts_fav:+.3f}% atr={_jts_a:.3f} "
                        f"arm_act={PM_TRAIL_ACTIVATE_PCT * 100:.2f} arm_scd={_jts_arm:.3f} "
                        f"armed_scd={'Y' if _jts_fav >= _jts_arm else 'n'} "
                        f"dist_act={PM_TRAIL_DISTANCE_PCT * 100:.2f} dist_scd={_jts_dist:.3f}")
        except Exception as _jts_e:
            # NEVER bare-pass a shadow again — this exact swallow hid the
            # NameError above for a full day-equivalent of passes.
            log(f"  [JUP-SHADOW-TRAIL] error for {token}: {type(_jts_e).__name__}: {_jts_e}")

        # ── ATR-SL CORRECTED-VALUE SHADOW (CEO 2026-11-02, item (d)) ──────────
        # Log what the ATR SL/TP WOULD be with input normalized to fraction
        # (tpsl_utils.compute_atr_*_pct_norm) vs the shipped constant path —
        # jup-scoped, ZERO behavior change (read + log only; no close, no DB
        # write, no continue — the HARD_MAX_LOSS_PCT check below always runs).
        # The actual fix ships only after jup shadow → OOS → widen (CEO: not
        # system-wide this week — every signal's stop moves).
        # DEDUP PERSISTED (bug_hunter 2026-11-02 comment fix; shipped brain_auditor
        # #417): _jup_atrsl_shadow_logged reloads from _JUP_ATRSL_SHADOW_FILE at
        # import and saves on each add — one line per trade total, not one per
        # pipeline pass. Eval still DISTINCTs on trade_id; take the FIRST line
        # per id (≈ placement: pre-ratchet, db levels = initial ATR SL).
        if (JUP_YOLO_ATRSL_SHADOW_ENABLED and trade_id not in _jup_atrsl_shadow_logged
                and 'jup_yolo' in (_pos_signal or '').lower()):
            try:
                from volatility_gate_v2 import get_atr_pct as _asl_get
                from tpsl_utils import (compute_atr_sl_pct as _asl_act_sl,
                                        compute_atr_tp_pct as _asl_act_tp,
                                        compute_atr_sl_pct_norm as _asl_fix_sl,
                                        compute_atr_tp_pct_norm as _asl_fix_tp)
                _asl_a = _asl_get(token)
                _asl_en = float(pos.get('entry_price') or 0) or 0
                _asl_sl = float(pos.get('stop_loss') or 0) or 0
                _asl_tp = float(pos.get('target') or 0) or 0
                if _asl_a and _asl_a > 0 and _asl_en > 0:
                    # stored levels as direction-aware price-% from entry
                    if direction == 'LONG':
                        _asl_db_sl = ((_asl_en - _asl_sl) / _asl_en * 100
                                      if _asl_sl > 0 else None)
                        _asl_db_tp = ((_asl_tp - _asl_en) / _asl_en * 100
                                      if _asl_tp > 0 else None)
                    else:
                        _asl_db_sl = ((_asl_sl - _asl_en) / _asl_en * 100
                                      if _asl_sl > 0 else None)
                        _asl_db_tp = ((_asl_en - _asl_tp) / _asl_en * 100
                                      if _asl_tp > 0 else None)
                    _jup_atrsl_shadow_logged.add(trade_id)
                    _persist_dedup(_JUP_ATRSL_SHADOW_FILE, _jup_atrsl_shadow_logged)
                    log(f"  [JUP-SHADOW-ATRSL] id={trade_id} {token} {direction} "
                        f"atr={_asl_a:.3f}% act_sl={_asl_act_sl(_asl_a) * 100:.2f}% "
                        f"fix_sl={_asl_fix_sl(_asl_a) * 100:.2f}% "
                        f"act_tp={_asl_act_tp(_asl_a) * 100:.2f}% "
                        f"fix_tp={_asl_fix_tp(_asl_a) * 100:.2f}% "
                        f"db_sl={None if _asl_db_sl is None else round(_asl_db_sl, 2)} "
                        f"db_tp={None if _asl_db_tp is None else round(_asl_db_tp, 2)}")
            except Exception as _asl_e:
                # logged, never swallowed — same rule as the JUP shadows
                log(f"  [JUP-SHADOW-ATRSL] error for {token}: {type(_asl_e).__name__}: {_asl_e}")

        # Managed structural trades hold to STRUCTURE: the HML threshold
        # becomes the structure-stop's own distance (account floor
        # retired for this class, CEO 2026-11-14 / #16909); non-managed
        # unchanged. See position_manager.hml_threshold (pure, tested).
        HARD_MAX_LOSS_PCT = hml_threshold(
            HARD_MAX_LOSS_PCT, _pos_signal,
            float(pos.get('entry_price') or 0),
            float(pos.get('stop_loss') or 0),
            pos.get('direction'), _hml_lev)
        if live_pnl <= HARD_MAX_LOSS_PCT:
            # P0: canonical label 'hard_max_loss' — pnl detail moved to exit_detail.
            # (Old f-string produced ~25 fragmented per-trade labels like
            # 'hard_max_loss_-1.04%', each with 1-4 rows, invisible in GROUP BY.)
            close_paper_position(trade_id, "hard_max_loss",
                                 exit_detail=f"hard_max_loss_pct={live_pnl:+.2f}%,lev={_hml_lev:.1f},thresh={HARD_MAX_LOSS_PCT:+.2f}%,atr={_hml_atr}")
            closed_count += 1
            log(f"  HARD MAX-LOSS EXIT {token} {direction} {live_pnl:+.2f}% [>{HARD_MAX_LOSS_PCT}% @ lev {_hml_lev:.1f} atr={_hml_atr}]")
            continue

        # ── 7b. TRAIL-ARM TIMEOUT (LONG stall pre-emption) ─────────────────────
        # Verdict PASS 2026-10-12 (plans/2026-10-12_bb-squeeze-trail-arm-timeout-verdict.md):
        # bb-squeeze LONG holds >=60m that never reach PM_TRAIL_ACTIVATE die to hard_max_loss.
        # 30d counterfactual +$1.48 (20/21 blocked; $1.75 saved losers / $0.24 forgone winners).
        # Extended to pump-chain+ LONG 2026-10-12 15:40Z (brain_auditor): >=45m never-armed
        # = 13T 0%WR -$1.75; >=45m winners all MFE 2-10% (immune to live_pnl < arm guard).
        # live_pnl is unleveraged price % (compute_live_pnl); PM_TRAIL_ACTIVATE_PCT is fraction.
        if direction == 'LONG':
            _tat_sig_l = (_pos_signal or '').lower()
            _tat_min = None
            if BB_SQUEEZE_TRAIL_ARM_TIMEOUT_ENABLED and 'bb-squeeze' in _tat_sig_l:
                _tat_min = BB_SQUEEZE_TRAIL_ARM_TIMEOUT_MIN
            elif PUMP_CHAIN_TRAIL_ARM_TIMEOUT_ENABLED and 'pump-chain' in _tat_sig_l:
                _tat_min = PUMP_CHAIN_TRAIL_ARM_TIMEOUT_MIN
            if _tat_min is not None:
                try:
                    _tat_ot = pos.get('open_time') or open_time
                    if _tat_ot:
                        if isinstance(_tat_ot, str):
                            _tat_dt = datetime.fromisoformat(_tat_ot.replace('Z', '+00:00'))
                        else:
                            _tat_dt = _tat_ot
                        if _tat_dt.tzinfo is None:
                            _tat_dt = _tat_dt.replace(tzinfo=timezone.utc)
                        _tat_age_m = (datetime.now(timezone.utc) - _tat_dt).total_seconds() / 60
                        _tat_arm_pct = PM_TRAIL_ACTIVATE_PCT * 100  # 0.004 → 0.40% (live_pnl units)
                        if _tat_age_m >= _tat_min and live_pnl < _tat_arm_pct:
                            close_paper_position(trade_id, "trail_arm_timeout",
                                                 exit_detail=f"trail_arm_timeout hold={_tat_age_m:.0f}m pnl={live_pnl:+.2f}% arm<{_tat_arm_pct:.2f}%")
                            closed_count += 1
                            log(f"  TRAIL-ARM TIMEOUT {token} {direction} {live_pnl:+.2f}% [{_tat_age_m:.0f}m < arm {_tat_arm_pct:.2f}%]")
                            continue
                except Exception as e:
                    log(f"  TRAIL-ARM TIMEOUT error for {token}: {e}")

        # ── 7b-shadow. TRAIL-ARM TIMEOUT — bb-bounce + ai-trader+ (variant-C enforced) ──
        # brain_auditor 2026-10-16 22:30Z (bb-bounce) / 2026-10-17 00:40Z (ai-trader+).
        # Logs would-fires; variant-C enforcement live since 2026-10-24 (see constants comment).
        # FIX 2026-10-20: 'ai-trader' matched ai-trader-manual/pending (CEO trades — never
        # TAT-eligible). 7/16 unique shadow fires were manual/pending, polluting flip cohort.
        # Variant-C ENFORCEMENT (brain_auditor 2026-10-24) — cut only when actually negative.
        # Mandated candle OOS re-run shipped as analysis/tat_variant_c_candle_oos_2026-10-24.py:
        # 30d 21 fires, net +$0.71, fk 5/57 = 8.8% of cohort winners (BASE was 41.9% = FAIL).
        # Enforcement has its OWN dedup set: the shadow set dedups the log line at first
        # poll where pnl < arm, and reusing it would silently disable enforcement for a
        # trade that goes negative after its first (non-negative) shadow sighting.
        # The shadow log below keeps running for 0 <= pnl < arm stalls.
        if direction == 'LONG' and (BB_BOUNCE_TRAIL_ARM_TIMEOUT_SHADOW or BB_BOUNCE_TRAIL_ARM_TIMEOUT_ENABLED):
            _bbs_sig_l = (_pos_signal or '').lower()
            if 'bb-bounce' in _bbs_sig_l or 'ai-trader+' in _bbs_sig_l:
                try:
                    _bbs_ot = pos.get('open_time') or open_time
                    if _bbs_ot:
                        if isinstance(_bbs_ot, str):
                            _bbs_dt = datetime.fromisoformat(_bbs_ot.replace('Z', '+00:00'))
                        else:
                            _bbs_dt = _bbs_ot
                        if _bbs_dt.tzinfo is None:
                            _bbs_dt = _bbs_dt.replace(tzinfo=timezone.utc)
                        _bbs_age_m = (datetime.now(timezone.utc) - _bbs_dt).total_seconds() / 60
                        _bbs_arm_pct = PM_TRAIL_ACTIVATE_PCT * 100
                        if _bbs_age_m >= BB_BOUNCE_TRAIL_ARM_TIMEOUT_MIN:
                            if (BB_BOUNCE_TRAIL_ARM_TIMEOUT_ENABLED and live_pnl < 0
                                    and trade_id not in _bb_bounce_tat_enforced):
                                _bb_bounce_tat_enforced.add(trade_id)
                                _bb_bounce_shadow_logged.add(trade_id)
                                close_paper_position(trade_id, "trail_arm_timeout",
                                                     exit_detail=f"bb-bounce TAT variant-C age={_bbs_age_m:.0f}m pnl={live_pnl:+.2f}%")
                                closed_count += 1
                                log(f"  TRAIL-ARM TIMEOUT {token} {direction} {live_pnl:+.2f}% [variant-C {_bbs_age_m:.0f}m >= {BB_BOUNCE_TRAIL_ARM_TIMEOUT_MIN}m & pnl<0]")
                                continue
                            if (BB_BOUNCE_TRAIL_ARM_TIMEOUT_SHADOW and live_pnl < _bbs_arm_pct
                                    and trade_id not in _bb_bounce_shadow_logged):
                                _bb_bounce_shadow_logged.add(trade_id)
                                log(f"  [SHADOW] TRAIL-ARM would-fire {token} {direction} {live_pnl:+.2f}% [{_bbs_age_m:.0f}m < arm {_bbs_arm_pct:.2f}%] trade={trade_id} sig={_pos_signal}")
                except Exception as e:
                    log(f"  [SHADOW] BB-BOUNCE TRAIL-ARM error for {token}: {e}")

        # ── 7b-shadow3. TAT SHADOW — jup_yolo + volume-buildup (zero behavior) ──
        # brain_auditor #214 2026-11-01: coverage gap — these families own ~50% of
        # the 7d never-armed bleed (jup 24T -$2.23 / vb- 17T -$2.05) with 0 TAT coverage.
        # Shadow only — logs would-fires for candle OOS before any enforce.
        # ⚠️ DEDUP PERSISTED (brain_auditor #230 queued 2026-11-06, shipped #417):
        # _jup_tat_shadow_logged now reloads from _JUP_TAT_SHADOW_FILE at import and
        # saves on each add — no more per-pass reset (old behavior inflated
        # pipeline.log 6,437 [SHADOW] lines = 29 unique trade_ids, 222x). First line
        # per trade = first eligibility. Fail-open: corrupt file = empty set = re-log.
        if JUP_TRAIL_ARM_TIMEOUT_SHADOW or VB_TRAIL_ARM_TIMEOUT_SHADOW:
            _jvb_sig_l = (_pos_signal or '').lower()
            _jvb_min = None
            _jvb_fam = None
            if JUP_TRAIL_ARM_TIMEOUT_SHADOW and 'jup_yolo' in _jvb_sig_l:
                _jvb_min = JUP_TRAIL_ARM_TIMEOUT_MIN
                _jvb_fam = 'jup'
            elif VB_TRAIL_ARM_TIMEOUT_SHADOW and 'volume-buildup-' in _jvb_sig_l:
                _jvb_min = VB_TRAIL_ARM_TIMEOUT_MIN
                _jvb_fam = 'vb-'
            if _jvb_min is not None:
                try:
                    _jvb_ot = pos.get('open_time') or open_time
                    if _jvb_ot:
                        if isinstance(_jvb_ot, str):
                            _jvb_dt = datetime.fromisoformat(_jvb_ot.replace('Z', '+00:00'))
                        else:
                            _jvb_dt = _jvb_ot
                        if _jvb_dt.tzinfo is None:
                            _jvb_dt = _jvb_dt.replace(tzinfo=timezone.utc)
                        _jvb_age_m = (datetime.now(timezone.utc) - _jvb_dt).total_seconds() / 60
                        _jvb_arm_pct = PM_TRAIL_ACTIVATE_PCT * 100
                        if (_jvb_age_m >= _jvb_min and live_pnl < _jvb_arm_pct
                                and trade_id not in _jup_tat_shadow_logged):
                            _jup_tat_shadow_logged.add(trade_id)
                            _persist_dedup(_JUP_TAT_SHADOW_FILE, _jup_tat_shadow_logged)
                            log(f"  [SHADOW] TAT would-fire {token} {direction} {live_pnl:+.2f}% [{_jvb_fam} {_jvb_age_m:.0f}m >= {_jvb_min}m < arm {_jvb_arm_pct:.2f}%] trade={trade_id} sig={_pos_signal}")
                except Exception as e:
                    log(f"  [SHADOW] JUP/VB TAT error for {token}: {e}")

        # ── 7b-shadow2. MFE-CUT SHADOW — cut-if-stall@45m (zero behavior) ───────
        # brain_auditor 2026-10-17. Logs would-fires only; never closes.
        # ⚠️ CANDLE OOS ALREADY RAN AND FAILED (2026-10-17 ~11:00 UTC) — the
        # "54T avoid -$7.46 / fk 3T" trades-level counterfactual below was
        # SELECTION-ON-OUTCOME (conditioned on FINAL MFE<0.20). 30d candle OOS:
        # 517 fires, 145 false-kills (40.2% of 30d winners), net COST ~$9.90/30d;
        # every (T, MFE) grid cell net-negative or >=10% fk. FLIP PATH BLOCKED.
        # Full verdict + numbers: hermes_constants.py above MFE_CUT_SHADOW_ENABLED,
        # and brain/verdicts via analysis/trail_arm_candle_oos_2026-10-17.
        # DO NOT flip live on the old trades-level numbers. Redesign required:
        # signal-family-scoped timeouts, not a universal cut.
        # ⚠️ PER-PROCESS DEDUP (brain_auditor #230, 2026-11-06): _mfe_cut_shadow_logged
        # resets every pipeline pass -> measured 8,548 [SHADOW] MFE-CUT would-fire lines
        # = 65 unique trade_ids (131x). Dedup by trade_id before any count (same class
        # as the jup/vb TAT block above and gate-shadow-dedup-convention).
        if MFE_CUT_SHADOW_ENABLED and trade_id not in _mfe_cut_shadow_logged:
            try:
                _mcs_ot = pos.get('open_time') or open_time
                if _mcs_ot:
                    if isinstance(_mcs_ot, str):
                        _mcs_dt = datetime.fromisoformat(_mcs_ot.replace('Z', '+00:00'))
                    else:
                        _mcs_dt = _mcs_ot
                    if _mcs_dt.tzinfo is None:
                        _mcs_dt = _mcs_dt.replace(tzinfo=timezone.utc)
                    _mcs_age_m = (datetime.now(timezone.utc) - _mcs_dt).total_seconds() / 60
                    # MFE-based, NOT live_pnl-at-T: the validated cohort (zero
                    # winners) is "never reached +0.20% MFE". live_pnl-at-T would
                    # also fire on retraced-after-spike grinds (dead_money class).
                    # Fail-open: unknown peak (no high/low data) => no shadow fire.
                    _mcs_mfe = None
                    _mcs_high = float(pos.get('highest_price') or 0) or 0
                    _mcs_low = float(pos.get('lowest_price') or 0) or 0
                    _mcs_entry = float(pos.get('entry_price') or 0) or 0
                    if direction == 'LONG' and _mcs_high > 0 and _mcs_entry > 0:
                        _mcs_mfe = (_mcs_high / _mcs_entry - 1.0) * 100
                    elif direction == 'SHORT' and _mcs_low > 0 and _mcs_entry > 0:
                        _mcs_mfe = (1.0 - _mcs_low / _mcs_entry) * 100
                    if (_mcs_age_m >= MFE_CUT_SHADOW_MIN and _mcs_mfe is not None
                            and _mcs_mfe < MFE_CUT_SHADOW_MFE_MAX):
                        _mfe_cut_shadow_logged.add(trade_id)
                        log(f"  [SHADOW] MFE-CUT would-fire {token} {direction} live={live_pnl:+.2f}% mfe={_mcs_mfe:+.2f}% [{_mcs_age_m:.0f}m < mfe_max {MFE_CUT_SHADOW_MFE_MAX:.2f}%] trade={trade_id} sig={_pos_signal}")
            except Exception as e:
                log(f"  [SHADOW] MFE-CUT error for {token}: {e}")

        # ── 7b-shadow3. ARM-BE-STOP SHADOW — armed-then-breakeven (zero behavior) ──
        # brain_auditor 2026-10-18. Verdict PASS 2026-10-17 (arm-breakeven-stop.md):
        # 30d candle OOS, non-EXTREME fk 9.7% net +$3.46; split-sample positive both
        # halves. Once trail arms (peak >= PM_TRAIL_ACTIVATE), if price returns
        # to <= entry, log would-fire. Complements TAT (never-armed stallers) — this
        # catches armed-then-reversed trades. Scope: non-EXTREME, exclude volume-.
        # Zero behavior — logs would-fires only. Flip live only with CEO GO + v6.
        # FIX 2026-10-24 run #127: arm state moved from the module-level
        # _arm_be_shadow_armed set to DB highest/lowest_price. position_manager is
        # a fresh subprocess every pipeline pass (run_pipeline STEPS_EVERY_MIN),
        # so the set reset every ~120s and the arm->cross sequence could never
        # survive one process — 0 runtime fires 2026-10-18..24 while UGB-BE
        # (DB-state, sibling below) logged 504. ponytail: same persistence basis
        # as UGB-BE; this keeps the non-EXTREME/non-volume- scope at collection.
        if ARM_BE_SHADOW_ENABLED and trade_id not in _arm_be_shadow_logged:
            try:
                _abe_sig_l = (_pos_signal or '').lower()
                _abe_regime = str(pos.get('volatility_regime') or '')
                if 'volume-' not in _abe_sig_l and _abe_regime != 'EXTREME':
                    _abe_en = float(pos.get('entry_price') or 0) or 0
                    _abe_hi = float(pos.get('highest_price') or 0) or 0
                    _abe_lo = float(pos.get('lowest_price') or 0) or 0
                    _abe_arm_pct = PM_TRAIL_ACTIVATE_PCT * 100
                    if _abe_en > 0 and _abe_hi > 0 and _abe_lo > 0:
                        if direction == 'LONG':
                            _abe_fav = (_abe_hi / _abe_en - 1.0) * 100
                        else:
                            _abe_fav = (1.0 - _abe_lo / _abe_en) * 100
                        if _abe_fav >= _abe_arm_pct and live_pnl <= 0:
                            _arm_be_shadow_logged.add(trade_id)
                            _persist_dedup(_ARM_BE_SHADOW_FILE, _arm_be_shadow_logged)
                            log(f"  [SHADOW] ARM-BE would-fire {token} {direction} live={live_pnl:+.2f}% fav={_abe_fav:+.2f}% [armed@{_abe_arm_pct:.2f}% then crossed entry] trade={trade_id} sig={_pos_signal}")
            except Exception as e:
                log(f"  [SHADOW] ARM-BE error for {token}: {e}")

        # 7b-shadow3b. PREARM-LOCK SHADOW — pre-arm BE lock (zero behavior) ──
        # brain_auditor #258 (2026-11-14). Walk exit_stack_walk_2026_11_14.py:
        # thr 0.25 30d net +$6.69 / fk 13.9% / 14d +$3.17 / halves same sign =
        # ALL BARS MET (SHIP CANDIDATE, enforce needs CEO GO + independent verify).
        # highest_price is monotonic EXCEPT guardian orphan-reconcile resets, so
        # fav in [thr, arm) usually proves the peak preceded now and the trade
        # never hit the 0.40 arm — but PMonster arms on its OWN sampled price
        # (bug-hunter #258 finding #1), so the DB peak can lag a live arm:
        # double-check profit_monster trail state and skip armed trades.
        # live_pnl <= 0 = price back at/below entry. Brief sub-entry dips that
        # recover between polls are missed (poll ~1-2m) — logged counts are a
        # lower bound. Per-process dedup; consumers join by trade_id.
        if PREARM_LOCK_SHADOW_ENABLED and trade_id not in _prearm_lock_logged:
            try:
                _pl_en = float(pos.get('entry_price') or 0) or 0
                _pl_hi = float(pos.get('highest_price') or 0) or 0
                _pl_lo = float(pos.get('lowest_price') or 0) or 0
                _pl_arm = PM_TRAIL_ACTIVATE_PCT * 100
                _pl_armed_live = False
                if _pl_en > 0 and _pl_hi > 0 and _pl_lo > 0:
                    if direction == 'LONG':
                        _pl_fav = (_pl_hi / _pl_en - 1.0) * 100
                    else:
                        _pl_fav = (1.0 - _pl_lo / _pl_en) * 100
                    if PREARM_LOCK_THR_PCT <= _pl_fav < _pl_arm and live_pnl <= 0:
                        try:
                            from profit_monster import _load_trail_state
                            _pl_armed_live = str(trade_id) in _load_trail_state()
                        except Exception:
                            _pl_armed_live = False  # fail-open to logging; analysis joins pm_armed_at
                        if not _pl_armed_live:
                            _prearm_lock_logged.add(trade_id)
                            log(f"  [SHADOW] PREARM-LOCK would-fire {token} {direction} live={live_pnl:+.2f}% peak={_pl_fav:+.2f}% [thr {PREARM_LOCK_THR_PCT:.2f}% peak then back to entry, never armed {_pl_arm:.2f}%] trade={trade_id} sig={_pos_signal}")
                            if PREARM_LOCK_ENFORCE:
                                # PREARM-ENFORCE EXIT — CEO GO (consult 20261120T002223Z
                                # 2026-11-20): walk A ALL BARS (n=368, net30 +$6.51, fk
                                # 13.9%, net14 +$3.17, halves same-sign); first read
                                # 11-21 amplify-prearm-breakeven-lock. Same condition as
                                # the would-fire line above (unarmed [thr, arm) round
                                # trip to entry) — exits AT breakeven. REVERT:
                                # PREARM_LOCK_ENFORCE=False in hermes_constants.
                                close_paper_position(trade_id, "prearm_lock",
                                    exit_detail=f"prearm_lock peak={_pl_fav:+.2f}%,pnl={live_pnl:+.2f}%,thr={PREARM_LOCK_THR_PCT:.2f}%,armed=FALSE")
                                closed_count += 1
                                log(f"  PREARM-LOCK EXIT {token} {direction} {live_pnl:+.2f}% [peak={_pl_fav:+.2f}% >= thr {PREARM_LOCK_THR_PCT:.2f}% back to entry, never armed] trade={trade_id} sig={_pos_signal}")
                                continue
            except Exception as e:
                log(f"  [SHADOW] PREARM-LOCK error for {token}: {e}")

        # ── 7b-shadow4. UGB — UNARMED-GIVEBACK (PT live since run #130) ─────────
        # brain_auditor 2026-10-22. Delivers the candle OOS EXT #44 was waiting on,
        # plus a simpler breakeven variant. Cohort = ARM-GAP class: reached
        # +0.40% favorable (PM_TRAIL_ACTIVATE) and the PM trail never armed.
        # 30d candle walk, n=179 unarmed: ACTUAL -7.24pp |
        #   UGB-BE  (exit at entry on round trip)  +27.61pp = +34.85pp, sign-p 0.00000
        #   UGB-PT  (trail 0.3% off running peak)  +78.24pp = +85.48pp, sign-p 0.00000  [backtest D=0.30; live D=0.45 since 2026-10-28 — widen was NOT re-backtested at 0.45, watch entry registered]
        # positive in all 3 split halves (last7d +21.84 / d8-14 +22.59 / d15-21 +13.19
        # for PT); worst single trade -8.24pp, ex-top3 still +78.85pp (no outlier carry).
        # MEASURED HARM on the armed half (BE -0.43pp on trailing_activated=TRUE) ->
        # ship the UNARMED half only. UGB-PT ENFORCED live 2026-10-25 (CEO GO;
        # run #130) — closes on giveback to peak-0.30%, armed half excluded via
        # profit_monster trail-state. UGB-BE still shadow-only (PT subsumes it:
        # PT fires first on the giveback path). Shadow logs kept for both —
        # ARM_BE_SHADOW_ENABLED gates the whole block (kill switch for shadow
        # AND enforcement: set False to disable both). Gated so hermes_constants
        # stays untouched.
        if ARM_BE_SHADOW_ENABLED and (trade_id not in _ugb_be_logged
                                      or trade_id not in _ugb_pt_logged):
            try:
                _ugb_en = float(pos.get('entry_price') or 0) or 0
                _ugb_hi = float(pos.get('highest_price') or 0) or 0
                _ugb_lo = float(pos.get('lowest_price') or 0) or 0
                _ugb_arm_pct = PM_TRAIL_ACTIVATE_PCT * 100
                _ugb_fav = None
                if _ugb_en > 0 and _ugb_hi > 0 and _ugb_lo > 0:
                    if direction == 'LONG':
                        _ugb_fav = (_ugb_hi / _ugb_en - 1.0) * 100
                    else:
                        _ugb_fav = (1.0 - _ugb_lo / _ugb_en) * 100
                if _ugb_fav is not None and _ugb_fav >= _ugb_arm_pct:
                    if trade_id not in _ugb_pt_logged and live_pnl <= _ugb_fav - UGB_PT_DISTANCE_PCT:
                        _ugb_pt_logged.add(trade_id)
                        # UGB-PT ENFORCE (CEO GO, run #130). Unarmed half only —
                        # armed half measured harm. Trail state from profit_monster
                        # (live arming signal); trades.trailing_activated is
                        # close-time-only and always False while open (bug_hunter HIGH).
                        # FIX (2026-10-31): skip bypassed signals — PM Trail never arms
                        # on them by design, so "trail state empty" is expected, not a
                        # giveback signal. UGB-PT was firing on pump-chain+/- (pump-exit
                        # correctly trailing) because profit_monster trail state is
                        # always empty for PROFIT_MONSTER_BYPASS_SIGNALS.
                        # FIX (bug_hunter LOW-1, 2026-11-05): bypass check hoisted
                        # ABOVE the shadow log — a bypassed trade (e.g. linreg-fade,
                        # which never arms a trail by design) must not log
                        # "[SHADOW] UGB-PT would-fire" every minute it is in profit.
                        from profit_monster import _load_trail_state
                        from hermes_constants import PROFIT_MONSTER_BYPASS_SIGNALS, PM_TRAIL_BYPASS_SIGNALS
                        # NULL signal: PM's SQL NOT LIKE excludes NULLs → trail
                        # never arms → same bug class. Treat empty as bypassed.
                        # PM_TRAIL_BYPASS signals: run_trail actively deletes them
                        # from trail state → always empty → same bug class.
                        _is_bypassed = (not _pos_signal) or \
                            any(_s in _pos_signal for _s in PROFIT_MONSTER_BYPASS_SIGNALS) or \
                            any(_s in _pos_signal for _s in PM_TRAIL_BYPASS_SIGNALS)
                        if not _is_bypassed:
                            log(f"  [SHADOW] UGB-PT would-fire {token} {direction} live={live_pnl:+.2f}% fav={_ugb_fav:+.2f}% [peak-trail -{UGB_PT_DISTANCE_PCT:.2f}%] trade={trade_id} sig={_pos_signal}")
                            if UGB_PT_ENFORCE and str(trade_id) not in _load_trail_state():
                                close_paper_position(trade_id, "ugb_pt",
                                    exit_detail=f"ugb_pt fav={_ugb_fav:+.2f}%,pnl={live_pnl:+.2f}%,trail=FALSE,peak={UGB_PT_DISTANCE_PCT:.2f}%")
                                closed_count += 1
                                log(f"  UGB-PT EXIT {token} {direction} {live_pnl:+.2f}% [fav={_ugb_fav:+.2f}% giveback {UGB_PT_DISTANCE_PCT:.2f}%] trade={trade_id} sig={_pos_signal}")
                                continue
                    if trade_id not in _ugb_be_logged and live_pnl <= 0:
                        _ugb_be_logged.add(trade_id)
                        log(f"  [SHADOW] UGB-BE would-fire {token} {direction} live={live_pnl:+.2f}% fav={_ugb_fav:+.2f}% [round trip to entry] trade={trade_id} sig={_pos_signal}")
            except Exception as e:
                log(f"  [SHADOW] UGB error for {token}: {e}")

        # ── 7c. MFE-GIVEBACK EXIT (T 2026-10-31) ──────────────────────────────
        # Close when price gives back MFE_EXIT_GIVEBACK_PCT of the peak
        # favorable move: threshold_fav = peak_fav × (1 − giveback) → exit at
        # 70% of peak. Proportional sibling of UGB-PT (fixed 0.45% giveback
        # since 2026-10-28 — mfe threshold wins below peak 1.5%, UGB above).
        # First touch closes: for peaks below ~0.67% this threshold sits ABOVE
        # PM trail's fixed 0.20% distance (fires first); above it PM trail still
        # wins the race — so no bypass-list changes, the layers just compete.
        # Requires peak >= MFE_EXIT_ARM_PCT (0.40% — the no-arm run churned
        # 38s-5min fee-negative closes on micro-peaks, T: "isn't exactly what
        # we were looking for") so never-positive and blip trades stay with
        # the floor exits. Unknown peak (no high/low data) fails open — never
        # close on missing data.
        # INDEPENDENTLY AUDITED (brain/verdicts/2026-10-31_mfe-exit-sim-
        # independent-verify.md): engine verified 288/288 + 3/3 hand-checks;
        # direction robust (+17…+36 vs floor stack across intra-bar
        # conventions), but +42 vs actual closes on the frozen 45T cohort is
        # NOT significant (p=0.135) and net-of-fees CI includes 0 — magnitude
        # unproven, direction positive. Re-measure protocol in the verdict.
        # Scope = MFE_EXIT_SIGNALS (mirror book). Revert = MFE_EXIT_ENABLED
        # False (hermes_constants).
        # CEO RULING 2026-11-21 after the four-trade night ledger
        # (#17007 mfe +$0.20 / #17008 SL −$0.12 / #17010 prearm $0 /
        # #17013 mfe $0 — realized +$0.08 while the moves ran
        # 2,501/1,585/600pts): "look at what the drawdown was for these
        # trades, you need to stay in." The three profit-lock exits fired
        # with ZERO-to-tiny drawdown (#17013 adverse = 0pts) — exiting a
        # safe trade is the violation. Ladder/pending (structure-governed)
        # trades are therefore NOT mfe-closed: they stay in until a STOP
        # moves them (BE-cap, structure-trail, HML, disaster — all
        # drawdown-driven). mfe_exit remains live for its audited home:
        # the mirror book (jup_yolo scope, non-managed). Reverts the
        # 2026-11-20 governed gate (ba4c5a2d) — prearm_lock stays
        # as-is (CEO: keep), fill-leak accepted (CEO: accept).
        if MFE_EXIT_ENABLED and not is_linreg_fade_pos:
            try:
                _mfe_sig_l = (_pos_signal or '').lower()
                # The LIVE giveback keeps its ORIGINAL gates — the
                # is_ceo_trade managed-signal protection AND
                # MFE_EXIT_SIGNALS (own-conclusions 2026-12-21 CLAIM-4:
                # the old outer gate `not is_ceo_trade` skipped the whole
                # block for ai-trader-auto, which made the shadow-scope
                # fix 4e60a661 dead code). The shadow has its OWN scope
                # (the CEO's 2026-12-21 "if the shadow data isn't on, we
                # need that on yesterday" order), is log-only, and runs
                # even on managed fills.
                _mfe_live = (not is_ceo_trade) and any(
                    _s in _mfe_sig_l for _s in MFE_EXIT_SIGNALS)
                _mfe_shadow_scope = any(_s in _mfe_sig_l
                                        for _s in WIN_CAPTURE_SHADOW_SIGNALS)
                if _mfe_live or _mfe_shadow_scope:
                    _mfe_en = float(pos.get('entry_price') or 0) or 0
                    _mfe_hi = float(pos.get('highest_price') or 0) or 0
                    _mfe_lo = float(pos.get('lowest_price') or 0) or 0
                    _mfe_fav = None
                    if _mfe_en > 0:
                        if direction == 'LONG' and _mfe_hi > 0:
                            _mfe_fav = (_mfe_hi / _mfe_en - 1.0) * 100
                        elif direction == 'SHORT' and _mfe_lo > 0:
                            _mfe_fav = (1.0 - _mfe_lo / _mfe_en) * 100
                    _mfe_arm = float(MFE_EXIT_ARM_PCT) * 100.0
                    if (_mfe_fav is not None and _mfe_fav > 0
                            and _mfe_fav >= _mfe_arm):
                        _mfe_thr = _mfe_fav * (1.0 - float(MFE_EXIT_GIVEBACK_PCT))
                        # ── WIN-CAPTURE-SHADOW (registry win-side-capture-shadow,
                        # CEO 20261118T224556Z BUILD) — LOG-ONLY counterfactual for
                        # giveback 0.30 -> 0.20. Logs ONE line per trade on the live
                        # 0.30 exit OR on the 0.20 what-if touch alone (the
                        # "additional capture" cohort). Zero behavior change: no
                        # exit, no state write, dedup by trade_id, double-guarded
                        # (inner try + the site's outer try) so a logging failure
                        # can never move the exit. NEVER touches MFE_EXIT_GIVEBACK_
                        # PCT or PM_TRAIL_* (CEO_PROTECTED).
                        if WIN_CAPTURE_SHADOW and _mfe_shadow_scope:
                            try:
                                _wc_thr = _mfe_fav * (1.0 - float(WIN_CAPTURE_SHADOW_GIVEBACK))
                                if ((live_pnl <= _mfe_thr or live_pnl <= _wc_thr)
                                        and trade_id not in _win_capture_shadow_logged):
                                    _win_capture_shadow_logged.add(trade_id)
                                    _persist_dedup(_WIN_CAPTURE_SHADOW_FILE, _win_capture_shadow_logged)
                                    _wc_cap = "YES" if live_pnl <= _wc_thr else "NO"
                                    log(f"[WIN-CAPTURE-SHADOW] {token} {direction} "
                                        f"{trade_id}: peak_mfe={_mfe_fav:.2f}% "
                                        f"giveback={MFE_EXIT_GIVEBACK_PCT:.0%} "
                                        f"(what-if {WIN_CAPTURE_SHADOW_GIVEBACK:.0%}) "
                                        f"— would-capture={_wc_cap} — counterfactual only")
                            except Exception as _wc_e:
                                # observability without risk: surface the shadow
                                # failure, but guard the error-log too so NOTHING
                                # from this block can ever reach the exit path.
                                try:
                                    log(f"  [WIN-CAPTURE-SHADOW-ERROR] {token} "
                                        f"{trade_id}: {type(_wc_e).__name__}: {_wc_e}")
                                except Exception:
                                    pass
                        if _mfe_live and live_pnl <= _mfe_thr:
                            close_paper_position(
                                trade_id, "mfe_exit",
                                exit_detail=(f"mfe_giveback={MFE_EXIT_GIVEBACK_PCT:.0%},"
                                             f"peak={_mfe_fav:+.2f}%,"
                                             f"thr={_mfe_thr:+.2f}%,"
                                             f"now={live_pnl:+.2f}%"))
                            closed_count += 1
                            log(f"  MFE-EXIT {token} {direction} {live_pnl:+.2f}% "
                                f"[peak={_mfe_fav:+.2f}% give back "
                                f"{MFE_EXIT_GIVEBACK_PCT:.0%} → {_mfe_thr:+.2f}%] "
                                f"trade={trade_id} sig={_pos_signal}")
                            continue
            except Exception as e:
                # logged, never swallowed — same rule as the JUP shadows
                log(f"  MFE-EXIT error for {token}: {type(e).__name__}: {e}")

        # ── 8. TIME-BASED EXIT (slow bleed / gave-it-all-back) ──────────────────
        # Catches two patterns:
        #   a) Slow bleed: open > 2h AND in loss → close
        #   b) Gave-it-all-back: was in profit (peak > +0.3%) but now losing, open > 1h → close
        #    Prevents watching a winning trade turn into a loser.
        _ot = pos.get('open_time')
        if _ot:
            try:
                if isinstance(_ot, str):
                    _ot_dt = datetime.fromisoformat(_ot.replace('Z', '+00:00'))
                else:
                    _ot_dt = _ot
                if _ot_dt.tzinfo is None:
                    _ot_dt = _ot_dt.replace(tzinfo=timezone.utc)
                _age_h = (datetime.now(timezone.utc) - _ot_dt).total_seconds() / 3600

                # (a) Time exit: 2h in loss → move to next setup
                if TIME_EXIT_ENABLED and live_pnl < 0 and _age_h >= 2.0:  # 2 hours
                    # P0: canonical label; age/pnl detail moved to exit_detail
                    close_paper_position(trade_id, "time_exit",
                                         exit_detail=f"time_exit_h={_age_h:.1f},pnl={live_pnl:+.2f}%")
                    closed_count += 1
                    log(f"  TIME EXIT {token} {direction} {live_pnl:+.2f}% [{_age_h:.1f}h open]")
                    continue

                # (b) Gave-it-all-back: was in profit but now losing, 1h+ open
                if PEAK_EXIT_ENABLED and live_pnl < 0 and _age_h >= 1.0:
                    peak_high = float(pos.get('highest_price') or 0)
                    peak_low = float(pos.get('lowest_price') or 0)
                    entry_f = float(pos.get('entry_price') or 0)
                    if entry_f > 0:
                        if direction == 'LONG' and peak_high > 0:
                            peak_pnl_pct = (peak_high - entry_f) / entry_f * 100
                            if peak_pnl_pct >= 0.3:
                                # P0 (review fix #3): now= (realized exit pnl) FIRST —
                                # the pnl-extraction regex takes the first %-suffixed
                                # number, which must be the realized pnl, not the peak.
                                close_paper_position(trade_id, "peak_exit",
                                                     exit_detail=f"now={live_pnl:+.2f}%,peak={peak_pnl_pct:+.2f}%,h={_age_h:.1f}")
                                closed_count += 1
                                log(f"  PEAK EXIT {token} {direction} {live_pnl:+.2f}% "
                                      f"[was +{peak_pnl_pct:.2f}%, now {live_pnl:+.2f}%, {_age_h:.1f}h]")
                                continue
                        elif direction == 'SHORT' and peak_low > 0:
                            peak_pnl_pct = (entry_f - peak_low) / entry_f * 100
                            if peak_pnl_pct >= 0.3:
                                close_paper_position(trade_id, "peak_exit",
                                                     exit_detail=f"now={live_pnl:+.2f}%,peak={peak_pnl_pct:+.2f}%,h={_age_h:.1f}")
                                closed_count += 1
                                log(f"  PEAK EXIT {token} {direction} {live_pnl:+.2f}% "
                                      f"[was +{peak_pnl_pct:.2f}%, now {live_pnl:+.2f}%, {_age_h:.1f}h]")
                                continue
            except Exception as e:
                log(f"  TIME EXIT error for {token}: {e}")

    # ── End of per-position loop ─────────────────────────────────────────────

    log(f"Position Manager: {open_count} open | {closed_count} closed | {adjusted_count} adjusted")

    # ── Pipeline heartbeat ─────────────────────────────────────────────────────
    _update_pm_heartbeat()

    return open_count, closed_count, adjusted_count


# ─── Cascade Flip ─────────────────────────────────────────────────────────────
# When an open position is losing and an opposite signal fires, close and reverse.


def check_cascade_flip(token: str, position_direction: str,
                      live_pnl: float, speed_tracker=None) -> Optional[Dict]:
    """
    Speed-armed cascade flip check.

    State machine (tightened 2026-04-06):
      pnl > -0.25%                             → NOT ARMED: nothing fires
      -0.50% < pnl <= -0.25% (pctl 50-80)    → ARMED: speed check, log, wait
      -0.35% < pnl <= -0.25% (pctl > 80)      → ARMED: speed check, log, wait
      pnl <= -0.50% (pctl 50-80)              → FLIP TRIGGERED
      pnl <= -0.35% (pctl > 80)               → FAST FLIP (high momentum)

    Opposite signal confluence required:
      - Signal in PENDING/WAIT/APPROVED state
      - Confidence >= 60% (lowered from 70 to catch near-breakeven wrong-direction)
      - Created within last 30 minutes (expanded from 15 — signals expire before flip fires)
      - At least 1 distinct signal type agreeing

    Returns: Dict with flip details {opposite_dir, conf, source, sig_id, price}
             or None if no flip warranted.
    """
    import sqlite3

    # ── 1. Arm check ───────────────────────────────────────────────────────────
    if live_pnl > CASCADE_FLIP_ARM_LOSS:
        return None  # Not even armed yet

    # ── 2. Flip count check ────────────────────────────────────────────────────
    flip_counts = _load_flip_counts()
    current_flips = flip_counts.get(token.upper(), {}).get('flips', 0)
    if current_flips >= CASCADE_FLIP_MAX:
        log(f"  [CASCADE FLIP] {token} at max flips ({CASCADE_FLIP_MAX}) — skipped")
        return None

    # ── 3. Speed check ─────────────────────────────────────────────────────────
    speed_ok, percentile = _speed_increasing(token, speed_tracker)
    trigger_pct = _get_trigger_threshold(token, speed_tracker)

    if not speed_ok:
        # Armed but speed not increasing — log and wait
        log(f"  [CASCADE ARMED] {token} armed (loss={live_pnl:+.2f}%, "
              f"speed_pctl={percentile:.1f}, waiting for trigger <={trigger_pct:.2f}%)")
        return None

    # ── 4. Trigger check ───────────────────────────────────────────────────────
    if live_pnl > trigger_pct:
        # Armed, speed increasing, but haven't hit trigger yet
        log(f"  [CASCADE ARMED] {token} armed (loss={live_pnl:+.2f}%, "
              f"speed_pctl={percentile:.1f}, trigger={trigger_pct:.2f}%)")
        return None

    # ── 5. Flip warranted — NO SIGNAL REQUIRED ─────────────────────────────────
    # T: don't wait for opposing signal. Momentum + loss is enough to flip.
    # Use coin-regime momentum as the signal source always.
    opposite_dir = 'SHORT' if position_direction == 'LONG' else 'LONG'

    if speed_tracker is not None:
        try:
            spd = speed_tracker.get_token_speed(token)
            vel = spd.get('price_velocity_5m', 0) or 0
            accel = spd.get('price_acceleration', 0) or 0
            regime_conf = min(100.0, max(0.0, abs(vel) * 30))  # vel 1.0→30%, 2.0→60%
            if regime_conf >= 20.0:  # Require some minimum momentum to flip
                log(f"  [CASCADE FLIP] {token} flipping on momentum: vel={vel:+.2f} accel={accel:+.4f} conf={regime_conf:.0f}%")
                return {
                    'opposite_dir': opposite_dir,
                    'conf': regime_conf,
                    'source': 'coin-regime',
                    'sig_id': None,
                    'price': 0,
                    'created_at': None,
                    'signal_type': 'coin-regime',
                }
            else:
                log(f"  [CASCADE FLIP] {token} not flipping: vel={vel:+.2f} conf={regime_conf:.0f}% < 20%")
                return None
        except Exception as e:
            log(f"  [CASCADE FLIP] {token} speed lookup error: {e}")
            return None
    return None


# ── BUG-FIX B4: Cascade sequence PnL tracking ─────────────────────────────────
# ─── Loss Cooldown
# ─── Loss Cooldown (Incremental) ──────────────────────────────────────────────
# Entries store: {key: {"expires": unix_ts, "streak": 3}}
# Each consecutive loss: streak++, hours doubles (2h → 4h → 8h cap)
# Wins optionally reset the streak (LOSS_STREAK_RESET_WIN)

def _load_cooldowns() -> Dict:
    """Load cooldown data from JSON file.

    Handles two formats:
    - Old: {"KEY": unix_timestamp} — convert to new format
    - New: {"KEY": {"expires": unix_ts, "streak": N, ...}}
    """
    try:
        if os.path.exists(LOSS_COOLDOWN_FILE):
            with open(LOSS_COOLDOWN_FILE) as f:
                raw = json.load(f)
            # Migrate old float entries to new dict format
            migrated = False
            for k, v in raw.items():
                if isinstance(v, float):
                    raw[k] = {"expires": v, "streak": 1}
                    migrated = True
            if migrated:
                _save_cooldowns(raw)
                log(f"[Position Manager] Migrated {migrated} old cooldown entries to new format")
            return raw
    except Exception as e:
        log(f"[Position Manager] Error loading cooldowns: {e}")
    return {}


def _save_cooldowns(data: Dict) -> None:
    """Save cooldown data to JSON file."""
    try:
        with FileLock('loss_cooldowns'):
            os.makedirs(os.path.dirname(LOSS_COOLDOWN_FILE), exist_ok=True)
            with open(LOSS_COOLDOWN_FILE, "w") as f:
                json.dump(data, f, indent=2, default=str)
    except Exception as e:
        log(f"[Position Manager] Error saving cooldowns: {e}")


def _clean_expired(data: Dict) -> Dict:
    """Remove expired entries. Handles both old float and new dict formats."""
    now = datetime.now(timezone.utc).timestamp()
    def expiry(v):
        if isinstance(v, dict):
            return v.get("expires", 0)
        return v  # old float format
    return {k: v for k, v in data.items() if expiry(v) > now}


def is_loss_cooldown_active(token: str, direction: str) -> bool:
    """Return True if token+direction is in loss cooldown.

    FIX (2026-04-22): Check BOTH stores.
    - Primary: loss_cooldowns.json (guardian's streak-based cooldowns).
    - Fallback: PostgreSQL signal_cooldowns (1h flat, written by HL live-close path
      via _record_trade_outcome). Without this check, HL live closes (HL_SL_CLOSED,
      HL_CLOSED, etc.) were invisible to this function, allowing immediate re-entry.

    PostgreSQL stores tokens as 'TOKEN:DIRECTION' (e.g. 'BTC:LONG').
    """
    key = f"{token.upper()}:{direction.upper()}"

    # Primary: loss_cooldowns.json (guardian's streak-based cooldowns)
    data = _clean_expired(_load_cooldowns())
    if key in data:
        return True

    # Fallback: PostgreSQL signal_cooldowns (written by _record_trade_outcome on
    # HL live closes — HL_SL_CLOSED, HL_CLOSED, etc. never write to JSON)
    try:
        import psycopg2
        from _secrets import BRAIN_DB_DICT
        conn = psycopg2.connect(**BRAIN_DB_DICT)
        cur = conn.cursor()
        # PostgreSQL stores token='BTC:LONG', direction='LONG' — check both match
        cur.execute(
            "SELECT 1 FROM signal_cooldowns WHERE token=%s AND direction=%s AND expires_at > NOW()",
            (key, direction.upper()))
        result = cur.fetchone()
        cur.close()
        conn.close()
        if result:
            return True
    except Exception:
        pass

    return False


def get_opposite_direction_cooldown_hours(token: str, direction: str) -> float:
    """
    Return hours remaining on the OPPOSITE direction's cooldown.
    Used by scanner to boost signals when the opposing trade is about to clear —
    a cooldown clears because the direction was wrong, so the opposite is now
    more likely correct.
    Returns 0.0 if no cooldown or already expired.
    """
    opp_dir = 'SHORT' if direction.upper() == 'LONG' else 'LONG'
    key = f"{token.upper()}:{opp_dir.upper()}"
    data = _load_cooldowns()
    entry = data.get(key)
    if not entry:
        return 0.0
    now = datetime.now(timezone.utc).timestamp()
    if isinstance(entry, dict):
        expires = entry.get("expires", 0)
    else:
        expires = entry  # old float format
    remaining = (expires - now) / 3600.0
    return max(0.0, remaining)


def set_loss_cooldown(token: str, direction: str, hours: float = None) -> None:
    """Increment loss streak and set cooldown for token+direction."""
    key = f"{token.upper()}:{direction.upper()}"
    data = _load_cooldowns()
    entry = data.get(key, None)

    # Handle old float format: convert to new dict
    if entry is None:
        streak = 1
    elif isinstance(entry, float):
        streak = 1  # old entry expired already in this case, start fresh
    else:
        streak = entry.get("streak", 0) + 1

    # Incremental hours: 2 → 4 → 8 (capped)
    if hours is None:
        hours = min(LOSS_COOLDOWN_BASE * (2 ** (streak - 1)), LOSS_COOLDOWN_MAX)

    now = datetime.now(timezone.utc).timestamp()
    expiry = now + (hours * 3600)
    data[key] = {"expires": expiry, "streak": streak, "hours": hours, "reason": "loss"}
    _save_cooldowns(data)
    log(f"[Position Manager] LOSS COOLDOWN: {token} {direction} streak={streak} blocked for {hours:.1f}h")
    # DEBUG: immediately verify the write succeeded
    verify = _load_cooldowns().get(key)
    log(f"[Position Manager] DEBUG: loss_cooldowns.json verify after write = {verify}")
    # ── AUDIT: Log loss cooldown ───────────────────────────────────────
    try:
        from audit_logger import loss_cooldown_set
        loss_cooldown_set(token=token.upper(), direction=direction.upper(),
                          streak=streak, hours=hours, reason='loss')
    except Exception:
        pass


def clear_loss_streak(token: str, direction: str) -> None:
    """Clear loss cooldown and streak entirely. Used when a win confirms the direction."""
    key = f"{token.upper()}:{direction.upper()}"
    data = _load_cooldowns()
    if key in data:
        del data[key]
        _save_cooldowns(data)
        log(f"[Position Manager] LOSS STREAK CLEARED: {token} {direction}")


def get_loss_streak(token: str, direction: str) -> int:
    """Return current loss streak for token+direction, or 0."""
    key = f"{token.upper()}:{direction.upper()}"
    data = _clean_expired(_load_cooldowns())
    return data.get(key, {}).get("streak", 0)


def get_loss_cooldown_remaining(token: str, direction: str) -> float:
    """Return hours remaining on loss cooldown, or 0 if none."""
    key = f"{token.upper()}:{direction.upper()}"
    data = _load_cooldowns()
    entry = data.get(key, {})
    # Old format: entry is a float (unix ts). New: entry is a dict.
    if isinstance(entry, float):
        expiry = entry
    else:
        expiry = entry.get("expires", 0)
    now = datetime.now(timezone.utc).timestamp()
    if expiry <= now:
        return 0.0
    return max(0, (expiry - now) / 3600)


# ─── Wrong-Side Learning ────────────────────────────────────────────────────────
# After a loss, analyze whether the market moved against us FIRST
# before eventually moving in our favor (wrong-side entry = we faded a real move)
# Stores findings in a JSON file for decider to use as a pre-trade filter

WRONG_SIDE_FILE = '/var/www/hermes/data/wrong_side_learning.json'


def _load_wrong_side() -> Dict:
    """Load wrong-side learning data."""
    try:
        if os.path.exists(WRONG_SIDE_FILE):
            with open(WRONG_SIDE_FILE) as f:
                return json.load(f)
    except Exception:
        pass
    return {}


def _save_wrong_side(data: Dict) -> None:
    """Save wrong-side learning data."""
    try:
        with FileLock('wrong_side_learning'):
            os.makedirs(os.path.dirname(WRONG_SIDE_FILE), exist_ok=True)
            with open(WRONG_SIDE_FILE, "w") as f:
                json.dump(data, f, indent=2, default=str)
    except Exception:
        pass


def _analyze_loss_direction(token: str, direction: str, entry_price: float, exit_price: float) -> None:
    """
    Post-mortem on a losing trade.

    Check: did price move AGAINST us first (counter-move), before eventually
    moving in our favor and hitting our SL?

    Example: we SHORT at $10, price spikes to $10.50 (we're wrong), then
    eventually drifts back down and we exit near $10.30 via trailing SL.
    This tells us the initial move was real — we were on the wrong side.

    Stores count + avg counter-move % per token+direction.
    Future SHORTs on KAITO will check this and require stronger confirmation.
    """
    import sqlite3 as _sqlite3

    token_upper = token.upper()
    key = f"{token_upper}:{direction.upper()}"

    try:
        # Get price history for the last ~4 hours to find the counter-move
        conn = _sqlite3.connect(STATIC_DB)
        cur = conn.cursor()
        cur.execute("""
            SELECT timestamp, price FROM price_history
            WHERE token=? AND timestamp > datetime('now', '-4 hours')
            ORDER BY timestamp ASC
        """, (token_upper,))
        rows = cur.fetchall()
        conn.close()

        if len(rows) < 5:
            return

        prices = [(int(r[0]), float(r[1])) for r in rows]  # (unix_ts, price)
        entry_ts = None

        # Find the bar closest to entry_price (within 2%)
        entry_val = float(entry_price or 0)
        for ts, p in prices:
            if entry_val > 0 and abs(p - entry_val) / entry_val < 0.02:
                entry_ts = ts
                break

        if entry_ts is None:
            return

        # Slice prices from entry onward
        post_entry = [(ts, p) for ts, p in prices if ts >= entry_ts]
        if len(post_entry) < 2:
            return

        if direction.upper() == 'SHORT':
            # For SHORT: we want price to go DOWN. Bad = price went UP first (counter-move)
            worst_idx = max(range(len(post_entry)), key=lambda i: post_entry[i][1])
            worst_ts, worst_price = post_entry[worst_idx]
            counter_move = (worst_price - entry_val) / entry_val * 100
        else:  # LONG
            # For LONG: we want price to go UP. Bad = price went DOWN first (counter-move)
            worst_idx = min(range(len(post_entry)), key=lambda i: post_entry[i][1])
            worst_ts, worst_price = post_entry[worst_idx]
            counter_move = (entry_val - worst_price) / worst_price * 100

        # Only record if counter-move > 0.5% (small noise doesn't count)
        if counter_move < 0.5:
            log(f"[Loss Analysis] {token} {direction}: no counter-move ({counter_move:.2f}%)")
            return

        # Check how long until the counter-move peak (in minutes)
        counter_minutes = (worst_ts - entry_ts) / 60 if worst_ts > entry_ts else 0

        # Update learning data
        data = _load_wrong_side()
        if key not in data:
            data[key] = {"count": 0, "total_counter_pct": 0.0, "total_minutes": 0, "last_seen": None}

        entry = data[key]
        entry["count"] = entry.get("count", 0) + 1
        entry["total_counter_pct"] = entry.get("total_counter_pct", 0.0) + counter_move
        entry["total_minutes"] = entry.get("total_minutes", 0) + counter_minutes
        entry["last_seen"] = datetime.now(timezone.utc).isoformat()
        entry["avg_counter_pct"] = round(entry["total_counter_pct"] / entry["count"], 2)
        entry["avg_minutes"] = round(entry["total_minutes"] / entry["count"], 1)

        _save_wrong_side(data)
        log(f"[Loss Analysis] WRONG SIDE: {token} {direction} counter-move=+{counter_move:.2f}% "
              f"(took {counter_minutes:.0f}min) | avg now={entry['avg_counter_pct']:.2f}% | n={entry['count']}")

    except Exception as e:
        log(f"[Loss Analysis] Error analyzing {token} {direction}: {e}")


def is_wrong_side_risky(token: str, direction: str, confidence: float = 70) -> Tuple[bool, str]:
    """
    Pre-trade check: should we be more careful entering this token+direction?

    Returns (is_risky, reason_str)
    - True if wrong-side entries are common (>3 occurrences) AND avg counter-move > 1.5%
    - Reduces confidence by 15 pts as a penalty for wrong-side history
    """
    key = f"{token.upper()}:{direction.upper()}"
    data = _load_wrong_side()
    entry = data.get(key, {})

    if not entry:
        return False, ""

    count = entry.get("count", 0)
    avg_pct = entry.get("avg_counter_pct", 0)
    avg_min = entry.get("avg_minutes", 0)

    if count >= 3 and avg_pct >= WRONG_SIDE_AVG_PCT_THRESH:
        reason = f"wrong-side x{count} avg+{avg_pct:.1f}%/{avg_min:.0f}min"
        return True, reason

    return False, ""


# ─── Win Cooldown ────────────────────────────────────────────────────────────────
def _win_cd_key(token: str, direction: str) -> str:
    """Key for win cooldown entries in the cooldown file."""
    return f"WIN:{token.upper()}:{direction.upper()}"


def _set_win_cooldown(token: str, direction: str, minutes: float = WIN_COOLDOWN_MINUTES) -> None:
    """Block re-entry for same token+direction for N minutes after a win."""
    key = _win_cd_key(token, direction)
    expiry = datetime.now(timezone.utc).timestamp() + (minutes * 60)
    data = _load_cooldowns()
    data[key] = {"expires": expiry, "streak": 0}
    _save_cooldowns(data)
    log(f"[Position Manager] WIN COOLDOWN: {token} {direction} blocked for {minutes:.0f}min")


def _is_win_cooldown_active(token: str, direction: str) -> bool:
    """Return True if token+direction is in win cooldown."""
    key = _win_cd_key(token, direction)
    data = _clean_expired(_load_cooldowns())
    return key in data



def _update_pm_heartbeat():
    """Update pipeline heartbeat for position_manager."""
    try:
        with FileLock('pipeline_heartbeat'):
            data = {}
            if os.path.exists(_PM_HEARTBEAT_FILE):
                with open(_PM_HEARTBEAT_FILE) as f:
                    data = json.load(f)
            data['position_manager'] = {
                "timestamp": datetime.now(timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ'),
                "status": "ok"
            }
            with open(_PM_HEARTBEAT_FILE, 'w') as f:
                json.dump(data, f, indent=2)
    except Exception:
        pass  # never crash on heartbeat failures


# ─── Main / Test ──────────────────────────────────────────────────────────────
def main():
    """Test run — print current position state and run management check."""
    try:
        log(f"[Position Manager] Starting check at {datetime.now()}")
        log(f"[Position Manager] Connecting to DB: {DB_CONFIG.get('host')}/{DB_CONFIG.get('database','?')}")

        # refresh_current_prices() is called inside check_and_manage_positions()
        # Run management check (it calls refresh_current_prices internally)
        print()
        open_n, closed_n, adjusted_n = check_and_manage_positions()
        log(f"\n[Position Manager] Done. Open: {open_n} | Closed: {closed_n} | Adjusted: {adjusted_n}")
    except Exception as e:
        import traceback
        log(f"[Position Manager] FATAL in main(): {e}")
        traceback.print_exc()
        raise


if __name__ == "__main__":
    try:
        main()
    except Exception as e:
        import traceback
        log(f"[Position Manager] FATAL: {e}")
        traceback.print_exc()
        exit(1)
