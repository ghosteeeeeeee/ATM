#!/usr/bin/env python3
"""
decider_run.py — Execute approved signals via brain.py.
Respects hype_live_trading.json: paper=False (live by default).
Reads APPROVED signals, checks position limits, computes SL/TP, places trades.
Also processes delayed-entry signals from pending-delayed-entries.json.
"""
import sys, subprocess, sqlite3, time, os, json, random, psycopg2, fcntl
from typing import NamedTuple
sys.path.insert(0, '/root/.hermes/scripts')
from signal_schema import (init_db, get_approved_signals, get_pending_signals,
                           mark_signal_executed, cleanup_stale_approved,
                           update_signal_decision, validate_source,
                           is_component_disabled,
                           mark_signal_failed, release_signal_claim)
from paths import *
# NOTE: legacy LLM-based compaction removed. Current pipeline uses:
#   signal_compactor.py (runs every 1 min via hermes-signal-compactor.timer) → writes hotset.json
#   decider_run.py (runs every 1 min via hermes-pipeline.timer) → reads hotset.json, executes trades
# get_regime is pre-computed in hotset.json by signal_compactor
from _secrets import BRAIN_DB_DICT
from position_manager import (get_position_count, is_position_open, enforce_max_positions,
                              get_trade_params, set_loss_cooldown,
                              is_wrong_side_risky)
from signal_schema import _is_loss_cooldown_active
from hermes_constants import (
    # FIX (bug_hunter N4): SHORT_BLACKLIST/LONG_BLACKLIST removed — all
    # directional checks route through directional_block since Option D.
    MAX_OPEN_POSITIONS, HOTSET_ENABLED,
    PUMP_CATCHER_MAX_STALENESS_MIN, PUMP_SL_PCT, PUMP_TP_PCT,
    RS_DECIDER_MIN_TOUCHES, RS_DECIDER_ZBONUS_TOUCHES, RS_DECIDER_ZBONUS_ZSCORE,
    RS_DECIDER_CONF_PENALTY, RS_DECIDER_CONF_FLOOR,
    RS_TOUCH_HARD_CAP,
    TRAILING_ACTIVATION_PCT, TRAILING_DISTANCE_PCT,
    CONFLUENCE_REQUIRED,
    MOMENTUM_EXHAUSTION_THRESHOLD,
    BTC_ACCEL_ENABLED, BTC_ACCEL_VEL_THRESHOLD, BTC_ACCEL_WINDOW, BTC_ACCEL_BLOCK_DURATION,
    SIGNAL_INVERSION_ENABLED, SIGNAL_INVERSION_MAP,
    DYNAMIC_INVERSION_ENABLED, INVERT_WR_THRESHOLD, INVERT_MIN_TRADES,
    INVERT_LOOKBACK_HOURS, INVERT_CACHE_TTL, INVERT_SIGNALS,
    DEAD_HOURS_ENABLED, DEAD_HOURS_START, DEAD_HOURS_END,
    DEAD_HOURS_SIGNALS, DEAD_HOURS_DEFAULT,
    COPY_BAD_HOURS_ENABLED, COPY_BAD_HOURS,
     CONTEXT_GATE_ENABLED, CONTEXT_GATE_LLM_ENABLED, CONTEXT_GATE_LLM_MODEL,
     CONTEXT_GATE_SPEED_MIN, CONTEXT_GATE_Z_COUNTER_TREND,
     CONTEXT_GATE_Z_RANGING, CONTEXT_GATE_RANGING_SPEED,
     CONTEXT_GATE_SPEED_CONFIRM, CONTEXT_GATE_CACHE_TTL,
     CONTEXT_GATE_LLM_TIMEOUT, CONTEXT_GATE_FAIL_OPEN,
     CONTEXT_GATE_RULES_ENABLED, CONTEXT_GATE_RULES_SHADOW,
    SIGNAL_FILTER_ENABLED, SIGNAL_FILTER_SPEED_MIN, SIGNAL_FILTER_NEUTRAL_SPEED_MIN, SPEED_MIN_THRESHOLD_LONG, SIGNAL_FILTER_MOMENTUM_MIN,
    SIGNAL_FILTER_RSI_MIN, SIGNAL_FILTER_RSI_MAX,
    SIGNAL_FILTER_Z_MIN, SIGNAL_FILTER_Z_MAX,
    ZSCORE_ACCEL_ENABLED, ZSCORE_ACCEL_Z_THRESHOLD, ZSCORE_ACCEL_ACCEL_THRESHOLD,
    SIMILAR_SETUP_LOOKUP_ENABLED, SIMILAR_SETUP_MIN_SAMPLE,
    SIMILAR_SETUP_HARD_BLOCK_WR, SIMILAR_SETUP_HARD_BLOCK_MIN_N,
    SIMILAR_SETUP_PENALTY_40, SIMILAR_SETUP_PENALTY_30,
    SIMILAR_SETUP_RSI_BAND, SIMILAR_SETUP_CACHE_TTL,
    LLM_CONFIDENCE_PENALTY,
     TOKEN_WR_THRESHOLD, TOKEN_WR_MIN_SAMPLE,
     WRONG_SIDE_PENALTY, WRONG_SIDE_SKIP_THRESHOLD,
    HEBBIAN_BOOST_WR, HEBBIAN_BOOST_AMOUNT, HEBBIAN_BOOST_MIN_N,
    HEBBIAN_PENALTY_WR, HEBBIAN_PENALTY_AMOUNT, HEBBIAN_PENALTY_MIN_N,
    HEBBIAN_CACHE_TTL,
    HEBBIAN_GATE_ENABLED, HEBBIAN_AUTO_APPROVE_WR, HEBBIAN_AUTO_REJECT_WR,
    HEBBIAN_AUTO_MIN_N, HEBBIAN_AUTO_MIN_N_HIGH_CONF, HEBBIAN_HIGH_CONF_EXIT_RATIO,
    HEBBIAN_EXIT_PROFIT_BOOST, HEBBIAN_EXIT_SL_PENALTY,
    HEBBIAN_EXIT_SL_AUTO_REJECT_RATIO, HEBBIAN_EXIT_SL_AUTO_REJECT_MIN_N,
    HEBBIAN_COMBO_PART_BOOST, HEBBIAN_TOKEN_WR_BOOST, HEBBIAN_TOKEN_WR_MIN_N,
    HEBBIAN_TOKEN_WR_RATIO_HIGH, HEBBIAN_TOKEN_WR_RATIO_LOW,
    HEBBIAN_CIRCUIT_BREAKER_WR, HEBBIAN_CIRCUIT_BREAKER_N, HEBBIAN_CIRCUIT_BREAKER_COOLDOWN_SEC,
     TOKEN_SENTIMENT_ENABLED, TOKEN_SENTIMENT_K,
    TOKEN_SENTIMENT_SKIP_THRESHOLD, TOKEN_SENTIMENT_HARD_SKIP_THRESHOLD,
    TOKEN_SENTIMENT_BOOST_THRESHOLD, TOKEN_SENTIMENT_BOOST_AMOUNT,
    AMPLITUDE_SIZE_MULT, TOKEN_AMP_CLASS,
)
from tokens import is_solana_only
from hermes_file_lock import FileLock
from hyperliquid_exchange import is_live_trading_enabled, is_delisted
import hype_cache as hc

# ── OPTION 1: Signal Direction Flip ──────────────────────────────────────
# Signal direction flip — disabled 2026-04-05 (flip test concluded)
# Previously enabled to test if signals were direction-inverted (WR 13.8%).
# KILL SWITCH: set to True to re-enable flip. Effect takes place on next pipeline run (~1 min).
_FLIP_SIGNALS = False

# ── Dynamic Signal Inversion (WR-based auto-invert) ────────────────────
# ponytail: single cache dict, per-process. TTL prevents DB hammering.
_dynamic_invert_cache = {}  # {signal_type: should_invert}
_dynamic_invert_ts = 0

def _should_dynamic_invert(source):
    """Check if a signal source should be dynamically inverted based on24h WR.

    Returns True if the signal's WR is below INVERT_WR_THRESHOLD with enough trades.
    Caches results for INVERT_CACHE_TTL seconds.
    """
    import time as _time
    global _dynamic_invert_cache, _dynamic_invert_ts

    if not DYNAMIC_INVERSION_ENABLED or not source:
        return False

    now = _time.time()
    if now - _dynamic_invert_ts > INVERT_CACHE_TTL:
        _dynamic_invert_cache = {}
        _dynamic_invert_ts = now

    if source in _dynamic_invert_cache:
        return _dynamic_invert_cache[source]

    # Query signal_outcomes for24h WR of this signal_type
    try:
        import sqlite3 as _sqlite3
        from paths import RUNTIME_DB
        conn = _sqlite3.connect(RUNTIME_DB, timeout=5)
        try:
            # LIKE handles both standalone ('zscore-rising+') and compound
            # ('zscore-rising+,tl_break_long') signal_type values
            row = conn.execute("""
                SELECT COUNT(*) as trades,
                       ROUND(CAST(SUM(is_win) AS FLOAT)/COUNT(*)*100, 1) as wr
                FROM signal_outcomes
                WHERE signal_type LIKE '%' || ? || '%'
                  AND created_at > datetime('now', '-' || ? || ' hours')
                  AND trade_id IS NOT NULL
            """, (source, INVERT_LOOKBACK_HOURS)).fetchone()
        finally:
            conn.close()

        if row and row[0] >= INVERT_MIN_TRADES and row[1] is not None and row[1] < INVERT_WR_THRESHOLD:
            _dynamic_invert_cache[source] = True
            return True
    except Exception:
        pass  # fail open — don't block trades on DB errors

    _dynamic_invert_cache[source] = False
    return False


def _contrarian_live_hit(source):
    """True when source contains an EXACT contracted name from CONTRARIAN_LIVE_PREFIXES
    (comma-combo aware). Exact-part match, NOT startswith: 'pump-chain-v6-' is a
    separate family outside the approved OOS evidence and must NOT flip
    (scope-smoke-tested 2026-10-27). Fails safe (False) on constants errors."""
    try:
        from hermes_constants import CONTRARIAN_LIVE_ENABLED, CONTRARIAN_LIVE_PREFIXES
        if not CONTRARIAN_LIVE_ENABLED or not source:
            return False
        parts = {p.strip() for p in str(source).split(',')}
        return bool(parts & set(CONTRARIAN_LIVE_PREFIXES))
    except Exception:
        return False


# ── OFFENSE (CEO consult 20261029T173906Z, T sign-off 2026-10-29) ─────────────
# Fade gate-exemption (shadow-first) + winner-cell sizing. Evidence + bars live in
# hermes_constants (OFFENSE block): CTX-misalignment + LONG knife killed 82% of the
# 39 live fade flips; fade OOS 64.6% n=350. _FADE_CTX is set per-candidate right
# after _apply_inversion in BOTH entry paths (main + delayed) so it can never leak
# across candidates (single mutable holder — no global-rebind needed).
_FADE_CTX = {'on': False}


def _fade_exempt_allowed(gate_label, token, direction, extra=''):
    """Shadow/enforce gate for CONTRARIAN-LIVE fade entries.

    SHADOW (default, CONTRARIAN_CTX_EXEMPT_SHADOW=True): logs WOULD-FILL, caller
    STILL blocks — zero behavior change while the 7d bar accumulates (>=15 fade
    fills & >= +$1.00, deadline 2026-11-10).
    ENFORCE (CONTRARIAN_CTX_EXEMPT_ENFORCE=False until the flip): returns True —
    caller falls through and the entry proceeds. knife<35 doctrine stays global:
    the knife leg gets HALF-SIZE only (FADE_EXEMPT_KNIFE_SIZE_MULT), never a band
    bypass — the half-size plumbing ships with the enforce flip, not before.
    Non-faded entries always get False. Fails safe on constants errors."""
    if not _FADE_CTX['on']:
        return False
    try:
        from hermes_constants import CONTRARIAN_CTX_EXEMPT_SHADOW, CONTRARIAN_CTX_EXEMPT_ENFORCE
    except Exception:
        return False
    try:
        if CONTRARIAN_CTX_EXEMPT_ENFORCE:
            log(f'  👻 [FADE-EXEMPT] {token} {direction}: {gate_label} exempted '
                f'(fade OOS 64.6% n=350){extra}')
            return True
        if CONTRARIAN_CTX_EXEMPT_SHADOW:
            log(f'  👻 [FADE-EXEMPT-SHADOW] {token} {direction}: WOULD-FILL past {gate_label} '
                f'(fade OOS 64.6%){extra} — enforcement pending 7d bar (>=15 fills & >=+$1.00, deadline 11-10)')
    except Exception:
        pass
    return False


def _get_winner_cell_size_mult(token, source, direction, regime=None):
    """Winner-cell notional multiplier (CEO consult 20261029T173906Z, T 'proceed').

    1.25x (WINNER_CELL_SIZE_MULT, cap WINNER_CELL_SIZE_MULT_CAP) when the signal
    substring + volatility regime + DIRECTION match a validated
    WINNER_CELLS_VALIDATED cell (direction added brain_auditor #241 — cells are
    validated on one leg's trades and must not size up the other).

    Regime source (brain_auditor #205 fix 2026-10-30): prefer the SIGNAL-TIME
    regime (vol-gate classify at approval) when the caller passes `regime=`.
    Live reclass via get_atr_pct drifts between approval and open (ATR walks
    mid-window) — 7d: only 7/67 stored-regime winner-cell trades got the boost
    (60 at base $11.10) because live often said HIGH/EXTREME when the cell was
    NORMAL. Cells were VALIDATED on the trade's stored volatility_regime, so
    sizing must use the same basis. Live classify is fallback only (delayed
    entries / missing regime). Fails safe -> 1.0.
    Caller keeps the HL_MIN_NOTIONAL floor AFTER this multiplier (units guard)."""
    try:
        from hermes_constants import (WINNER_CELLS_VALIDATED, WINNER_CELL_SIZE_MULT,
                                      WINNER_CELL_SIZE_MULT_CAP)
        if not WINNER_CELLS_VALIDATED or WINNER_CELL_SIZE_MULT <= 1.0:
            return 1.0
        _wc_regime = regime
        if not _wc_regime:
            try:
                from volatility_gate_v2 import get_atr_pct, classify_volatility
                _wc_regime = classify_volatility(get_atr_pct(token))
            except Exception:
                return 1.0
        _wc_src = str(source or '')
        _wc_dir = (direction or '').strip().upper()
        for _sig, _reg, _cell_dir in WINNER_CELLS_VALIDATED:
            if _sig in _wc_src and _wc_regime == _reg and _wc_dir == _cell_dir:
                _wc_mult = min(WINNER_CELL_SIZE_MULT, WINNER_CELL_SIZE_MULT_CAP)
                log(f'  🎯 [WINNER-CELL-SIZE] {token} {direction}: {_sig} in {_reg} cell '
                    f'-> x{_wc_mult:.2f} (cap {WINNER_CELL_SIZE_MULT_CAP:.2f}, regime_src={"sig" if regime else "live"})')
                return _wc_mult
        return 1.0
    except Exception:
        return 1.0


def _apply_inversion(direction, source, token=''):
    """Apply static + dynamic signal inversion. Returns (new_direction, was_flipped)."""
    # 0) Contrarian LIVE — SHADOW-RECKONING #1 (CEO consult 20261027T024741Z, T
    #    sign-off 2026-10-27): unconditional scoped fade when the source CONTAINS
    #    'pump-chain-' (fade OOS 64.7% n=348). Runs at the SAME call sites as
    #    static/dynamic inversion, so downstream decider gates (z-flip, context
    #    gate, exec floors) validate the NEW direction.
    #    Revert: CONTRARIAN_LIVE_ENABLED = False.
    if _contrarian_live_hit(source):
        flipped = 'SHORT' if direction == 'LONG' else 'LONG'
        log(f'  [CONTRARIAN-LIVE] {token} {source}: {direction} → {flipped} '
            f'(scoped fade, CEO 2026-10-27)')
        return flipped, True

    # 1) Static map (explicit overrides)
    if SIGNAL_INVERSION_ENABLED:
        for prefix, should_invert in SIGNAL_INVERSION_MAP.items():
            if should_invert and source and source.startswith(prefix):
                flipped = 'SHORT' if direction == 'LONG' else 'LONG'
                log(f'  [INVERT] {token} {source}: {direction} → {flipped} (static map)')
                return flipped, True

    # 2) Dynamic WR-based auto-invert
    if DYNAMIC_INVERSION_ENABLED and source:
        # Check each monitored signal type as a prefix match
        for sig_type in INVERT_SIGNALS:
            if source.startswith(sig_type) and _should_dynamic_invert(sig_type):
                flipped = 'SHORT' if direction == 'LONG' else 'LONG'
                log(f'  [INVERT] {token} {source}: {direction} → {flipped} (dynamic WR<{INVERT_WR_THRESHOLD}%)')
                return flipped, True

    # 3) Legacy global flip
    if _FLIP_SIGNALS:
        flipped = 'SHORT' if direction == 'LONG' else 'LONG'
        log(f'  [FLIP] {token} {direction} → {flipped} (legacy)')
        return flipped, True

    return direction, False


# ── ATR-based Dynamic Stop Loss ─────────────────────────────────────────
# ATR(14) from Hyperliquid 1h candles — cached per token for 5 min.
# SL = entry_price ± (k * ATR(14)) where k varies by volatility regime.
# This replaces fixed % SL which was too tight for volatile tokens (71.5%
# of losses had <1% adverse move — SL fired on noise).
#
# k multipliers (confirmed against hermes_constants.py ATR_K_LOW/NORMAL/HIGH_VOL):
#   LOW_VOLATILITY:    k=1.0  (SL ≈ 1× ATR — tight for low-vol tokens)
#   NORMAL_VOLATILITY: k=2.0  (SL ≈ 2× ATR — gives trade room to breathe)
#   HIGH_VOLATILITY:   k=2.5  (SL ≈ 2.5× ATR — tokens like TAO, SOL need room)
# Minimum SL guard: never tighter than sl_pct (A/B test value), use ATR if wider.


# ── Checkpoint & Event-log instrumentation ───────────────────────────────
try:
    from checkpoint_utils import checkpoint_write, checkpoint_read_last, detect_incomplete_run
except Exception:
    checkpoint_write = lambda *a, **k: ''
    checkpoint_read_last = detect_incomplete_run = lambda *a, **a2: None

try:
    from event_log import log_event, EVENT_TRADE_ENTERED, EVENT_TRADE_FAILED, EVENT_HOTSET_UPDATED
except Exception:
    log_event = lambda *a, **k: None

# Speed feature: speed-weighted hot set scoring
from hermes_constants import SPEED_HOTSET_WEIGHT as SPEED_WEIGHT
from hermes_log import log  # hoisted: module-level prints below must be able to log()
try:
    from speed_tracker import SpeedTracker
    speed_tracker_dr = SpeedTracker()
except Exception as e:
    log(f"[decider-run] SpeedTracker unavailable: {e}")
    speed_tracker_dr = None

# Hot-set discipline: track when signal_compactor last ran compaction.
# The hot-set is THE single gate for execution — it comes from signal_compactor output.
# signal_compactor.py runs every 1 min (hermes-signal-compactor.timer) and writes hotset.json.
# We track the last compaction timestamp to detect if the pipeline is stalled.
_HOTSET_LAST_UPDATED_FILE = HOTSET_META_FILE

def _get_hotset_last_updated():
    """Return Unix timestamp of last signal_compactor compaction, or 0 if never."""
    try:
        if os.path.exists(_HOTSET_LAST_UPDATED_FILE):
            with open(_HOTSET_LAST_UPDATED_FILE) as f:
                data = json.load(f)
            return data.get('last_compaction_ts', 0)
    except Exception:
        pass
    return 0


from hermes_constants import DEFAULT_TRADE_SIZE_USDT, HL_MIN_NOTIONAL_USDT, FAVORITES, FAVORITES_LONG, FAVORITES_SHORT, FAVORITES_SIZE_MULT, LOSERS, LOSERS_LONG, LOSERS_SHORT, LOSERS_SIZE_MULT

BRAIN_CMD       = '/root/.hermes/scripts/brain.py'


def _barg(opt, val):
    """Format a CLI option as '--opt=value' (equals form).

    FIX (2026-10-08, BUG-023): argparse rejects space-separated values that look
    like options. Python renders tiny negative floats in scientific notation
    (e.g. macd_hist=-4.29e-06), and argparse's negative-number matcher
    (r'^-\\d+$|^\\-?\\d*\\.\\d+$') does NOT match '-4.29e-06' — so '--signal-macd-hist
    -4.29e-06' raised "expected one argument" (RC=2) and the trade silently
    failed. 64 RC=2 trade failures in 4 days. The equals form makes argparse
    accept any value, negative scientific notation included. Module-level so
    every brain.py argv site (main execute_trade + delayed-entry) shares it.
    """
    return f'{opt}={val}'


SERVER          = 'Hermes'
MAX_POS         = MAX_OPEN_POSITIONS
POSITION_SIZE_USD = DEFAULT_TRADE_SIZE_USDT   # fallback — overwritten by _get_dynamic_position_size()


def _get_dynamic_position_size() -> float:
    """Get position size as % of account balance (scales with account growth).

    Uses 7% of withdrawable balance with HL minimum floor ($11).
    Falls back to DEFAULT_TRADE_SIZE_USDT on API error.
    T directive 2026-10-17: reads vacation_size_reduce.json — when guardrail
    detects low WR, cuts position sizes to 50% instead of pausing trading
    (write_size_reduce writes size_multiplier=0.5; the 0.3 fallback below only
    applies to a marker written without the key — stale "30%" docstring fixed
    2026-11-04, working-brake side-finding 2).
    This lets WR recover (new trades still come in) while minimizing losses.
    NOTE (working-brake 2026-11-04): at the current balance this path is INERT
    — base $11.00 = HL_MIN_NOTIONAL floor, so x0.5 floors straight back to
    $11.00. The live capital brake is DAILY_FILL_CAP (Cap D, see exec loop).
    """
    try:
        from hyperliquid_exchange import _get_trade_size_usdt
        dynamic = _get_trade_size_usdt()
        if dynamic >= HL_MIN_NOTIONAL_USDT:
            # Check vacation size-reduce flag
            try:
                _sr_path = os.path.join(HERMES_DATA, 'vacation_size_reduce.json')
                if os.path.exists(_sr_path):
                    with open(_sr_path) as _sr_f:
                        _sr = json.load(_sr_f)
                    if _sr.get('size_reduce'):
                        _sr_mult = _sr.get('size_multiplier', 0.3)
                        _sr_base = dynamic
                        dynamic = dynamic * _sr_mult
                        if dynamic < HL_MIN_NOTIONAL_USDT:
                            # log() not print(): run_pipeline only echoes the LAST 8 stdout
                            # lines of decider_run, so a print here is structurally invisible
                            # (brain_auditor #95 — the #92 shadow never showed any fire).
                            try:
                                log(f'[SIZE-REDUCE-SHADOW] base={_sr_base:.2f} x{_sr_mult} -> {dynamic:.2f} '
                                    f'floored to {HL_MIN_NOTIONAL_USDT:.2f} '
                                    f'(effective cut {max(0.0, 100.0 * (1.0 - HL_MIN_NOTIONAL_USDT / _sr_base)):.0f}%)'
                                    + (' NO-OP: base already at HL floor' if HL_MIN_NOTIONAL_USDT >= _sr_base else ''))
                            except Exception:
                                pass
                            return HL_MIN_NOTIONAL_USDT  # Don't go below minimum
                        try:
                            log(f'[SIZE-REDUCE-SHADOW] base={_sr_base:.2f} x{_sr_mult} -> {dynamic:.2f} '
                                f'(effective cut {100.0 * (1.0 - dynamic / _sr_base):.0f}%)')
                        except Exception:
                            pass
            except Exception:
                pass
            return round(dynamic, 2)
    except Exception as e:
        log(f"[decider_run] WARN: dynamic sizing failed ({e}), using default")
    return DEFAULT_TRADE_SIZE_USDT
LOG_FILE        = '/var/www/hermes/logs/signals.log'
DELAYED_FILE    = '/var/www/hermes/data/pending-delayed-entries.json'
AB_CONFIG_FILE  = '/root/.hermes/data/ab-test-config.json'
EPSILON         = 0.20   # 20% exploration rate

# Rate limit: cache last entry timestamp, refresh from DB every 5 minutes
_RATE_LIMIT_CACHE = {"last_entry": None, "cached_at": 0}
_RATE_LIMIT_TTL    = 300  # seconds

os.makedirs(os.path.dirname(LOG_FILE), exist_ok=True)


def _has_enough_trades(token, min_trades=5, days=7):
    """Check if token has enough recent trades to justify FAVORITES_SIZE_MULT."""
    conn = None
    try:
        import psycopg2
        from _secrets import BRAIN_DB_DICT
        conn = psycopg2.connect(**BRAIN_DB_DICT)
        cur = conn.cursor()
        cur.execute("""
            SELECT COUNT(*) FROM trades
            WHERE token = %s AND server = 'Hermes' AND status = 'closed'
              AND close_time > NOW() - INTERVAL '%s days'
        """, (token, days))
        count = cur.fetchone()[0]
        return count >= min_trades
    except Exception:
        return True  # fail open — apply multiplier if DB check fails
    finally:
        if conn:
            try: conn.close()
            except Exception: pass


def _get_amplitude_size_mult(token):
    """Get position size multiplier based on token amplitude class.
    HIGH_AMP tokens get reduced size to normalize risk across tokens.
    """
    amp_class = TOKEN_AMP_CLASS.get(token.upper(), 'MED_AMP')
    return AMPLITUDE_SIZE_MULT.get(amp_class, 1.0)


# ── Min-notional size floor ──────────────────────────────────────────────────
# Cache per-process: decider_run/brain.py are short-lived one-shot processes, so
# one live account fetch per process instead of one per call (R2: this sits on the
# trade hot path and get_account_value_curl has no caching + a global /info rate
# limit that sleeps >=2s). Stale-within-process is harmless — a single run lasts
# seconds and sizing does not change intra-run.
_min_notional_floor_cache = {'val': None}

def _get_min_notional_floor():
    """Largest size MULTIPLIER reduction that still clears the HL $11 minimum.

    Size penalties (LOSERS/Hall of Shame = 0.5x) are applied to the base size, but
    when the account is near the $11 minimum the base is already floored at $11, so
    0.5x → $5.50 → mirror_open rejects with "Balance too low". A PENALTY becomes a
    total execution KILL (50 failed trades on 2026-10-12: APT/CFX/ADA).

    Returns HL_MIN_NOTIONAL_USDT / live base size, so the penalty is inert exactly
    while it would otherwise kill the trade, and re-activates once 7% of balance
    exceeds the minimum. Uses the LIVE base, not the DEFAULT constant — dividing by
    the constant gives 11/11=1.0 at every balance, permanently disabling the
    penalty entirely (that flaw is why the LOSERS guard was dead code).
    """
    if _min_notional_floor_cache['val'] is None:
        try:
            from hyperliquid_exchange import _get_trade_size_usdt as _base_fn
            _base = _base_fn()
            _min_notional_floor_cache['val'] = HL_MIN_NOTIONAL_USDT / max(_base, HL_MIN_NOTIONAL_USDT)
        except Exception as _floor_e:
            # Safe direction: 1.0 = penalty inert, trade proceeds at full size.
            log(f'  ⚠️ [_min_notional_floor] live base size unavailable ({_floor_e}) — '
                f'falling back to constant ratio, size penalties inert this run', 'WARN')
            _min_notional_floor_cache['val'] = HL_MIN_NOTIONAL_USDT / DEFAULT_TRADE_SIZE_USDT
    return _min_notional_floor_cache['val']


def _get_favorite_size_mult(token, direction=None):
    """Get position size multiplier based on direction-specific favorites/losers status + Hall of Fame.
    - Direction-specific losers: 0.5x (penalized)
    - Hall of Fame (30d WR >=60%, direction-specific): 2.0x
    - Direction-specific favorites 75%+ WR (7d): 1.8x
    - Direction-specific favorites 50%+ WR (7d): 1.5x
    - Direction-specific favorites <50% WR (7d): 1.2x
    - Hall of Shame (30d WR <45%): 0.5x
    - Normal: 1.0x
    """
    token_upper = token.upper()

    # Direction-specific losers get penalized first
    # FIX 2026-10-12: was max(LOSERS_SIZE_MULT, HL_MIN/DEFAULT) = max(0.5, 11/11) = 1.0
    # at EVERY balance — the constant ratio permanently disabled the LOSERS penalty
    # (dead code). Now uses the live base size via _get_min_notional_floor().
    if direction:
        if (direction == 'LONG' and token_upper in LOSERS_LONG) or \
           (direction == 'SHORT' and token_upper in LOSERS_SHORT):
            return max(LOSERS_SIZE_MULT, _get_min_notional_floor())
    # Legacy combined check
    if LOSERS and token_upper in LOSERS:
        return max(LOSERS_SIZE_MULT, _get_min_notional_floor())

    # Check Hall of Fame status first (highest priority boost)
    try:
        from signal_compactor import _get_leaderboard_mult, _load_leaderboard
        lb_mult = _get_leaderboard_mult(token, direction)
        lb = _load_leaderboard()
        lb_data = lb.get(token_upper, {})
        dir_stats = lb_data.get('direction_stats', {})

        # Direction-specific Hall of Fame check
        # FIX 2026-10-12: Hall of Shame returned 0.5 UNCONDITIONALLY, unlike the
        # LOSERS branches above which guard with a min-notional floor. At low
        # balance _get_trade_size_usdt() already floors to the $11 HL minimum, so a
        # 0.5x multiplier produced $5.50 < MIN_TRADE_USDT and mirror_open failed
        # with "Balance too low" — 50 failed trades in one day (APT/CFX/ADA). A size
        # PENALTY became a total execution KILL. Floored via the shared lazy helper.
        if direction and direction.upper() in dir_stats:
            dir_wr = dir_stats[direction.upper()].get('winrate', 50)
            dir_trades = dir_stats[direction.upper()].get('trades', 0)
            if dir_wr >= 60 and dir_trades >= 5:
                return 2.0  # Hall of Fame — extra boost
            elif dir_wr < 45 and dir_trades >= 5:
                return max(0.5, _get_min_notional_floor())  # Hall of Shame — floored at HL min notional
        # Combined Hall of Fame check
        elif lb_data.get('wr', 50) >= 60 and lb_data.get('trades', 0) >= 15:
            return 2.0  # Hall of Fame — extra boost
        elif lb_data.get('wr', 50) < 45 and lb_data.get('trades', 0) >= 15:
            return max(0.5, _get_min_notional_floor())  # Hall of Shame — floored at HL min notional
    except Exception:
        pass

    # Check direction-specific favorites
    is_fav = False
    if direction:
        if (direction == 'LONG' and token_upper in FAVORITES_LONG) or \
           (direction == 'SHORT' and token_upper in FAVORITES_SHORT):
            is_fav = True
    if not is_fav and token_upper in FAVORITES:
        is_fav = True

    if not is_fav:
        return 1.0
    if not _has_enough_trades(token):
        return 1.0

    conn = None
    try:
        import psycopg2
        from _secrets import BRAIN_DB_DICT
        conn = psycopg2.connect(**BRAIN_DB_DICT)
        cur = conn.cursor()
        # Query direction-specific WR if direction provided
        if direction:
            cur.execute("""
                SELECT
                    ROUND(100.0 * SUM(CASE WHEN pnl_pct > 0 THEN 1 ELSE 0 END) / COUNT(*), 1) as wr
                FROM trades
                WHERE token = %s AND direction = %s AND server = 'Hermes' AND status = 'closed'
                  AND close_time > NOW() - INTERVAL '7 days'
            """, (token, direction))
        else:
            cur.execute("""
                SELECT
                    ROUND(100.0 * SUM(CASE WHEN pnl_pct > 0 THEN 1 ELSE 0 END) / COUNT(*), 1) as wr
                FROM trades
                WHERE token = %s AND server = 'Hermes' AND status = 'closed'
                  AND close_time > NOW() - INTERVAL '7 days'
            """, (token,))
        row = cur.fetchone()
        if row and row[0] is not None:
            wr = float(row[0])
            if wr >= 75:
                base_mult = 1.8  # High conviction — extra bump
            elif wr >= 50:
                base_mult = 1.5  # Standard favorite
            else:
                base_mult = 1.2  # Underperformer — reduced size
            return base_mult
        return FAVORITES_SIZE_MULT  # Default if no data
    except Exception:
        return FAVORITES_SIZE_MULT  # Fail open
    finally:
        if conn:
            try: conn.close()
            except Exception: pass


os.makedirs(os.path.dirname(DELAYED_FILE), exist_ok=True)

# ─── Guardian Closing Marker Check ─────────────────────────────────────────────
# When guardian closes an orphan position, it writes a marker to this file BEFORE
# calling market_close. decider_run checks it before executing any trade for a
# token that guardian is actively closing. This prevents the race:
#   guardian closes orphan → signal_compactor approves new signal → dual execution.
_GUARDIAN_CLOSING_FILE = os.path.join(HERMES_DATA, 'guardian-closing-markers.json')

def _is_guardian_closing(token: str) -> bool:
    """Return True if guardian is currently closing this token (closing marker active)."""
    try:
        if os.path.exists(_GUARDIAN_CLOSING_FILE):
            with FileLock('guardian_closing'):
                with open(_GUARDIAN_CLOSING_FILE) as f:
                    data = json.load(f)
            return token.upper() in data.get('tokens', {})
    except Exception:
        pass
    return False

# ─── Direction Awareness ─────────────────────────────────────────────────────
# If a direction has < 50% win rate in recent history, pause it.
# This prevents the system from bleeding on a consistently losing direction.
_DIR_WR_CACHE = {}      # {(token, direction): (wr, count, timestamp)}
_DIR_WR_TTL    = 3600    # 1 hour

def _get_direction_wr(token: str, direction: str) -> tuple:
    """Return (win_rate_pct, trade_count) for a token+direction in last 7 days."""
    key = (token.upper(), direction.upper())
    now = time.time()
    if key in _DIR_WR_CACHE:
        cached_wr, cached_count, cached_at = _DIR_WR_CACHE[key]
        if now - cached_at < _DIR_WR_TTL:
            return cached_wr, cached_count

    conn = None
    try:
        conn = psycopg2.connect(**BRAIN_DB_DICT)
        cur = conn.cursor()
        cur.execute("""
            SELECT COUNT(*) as total,
                   SUM(CASE WHEN pnl_usdt > 0 THEN 1 ELSE 0 END) as wins
            FROM trades
            WHERE token=%s AND direction = %s
              AND status = 'closed'
              AND close_time >= NOW() - INTERVAL '7 days'
        """, (token.upper(), direction.upper()))
        row = cur.fetchone()
        total = row[0] or 0
        wins = row[1] or 0
        wr = (wins / total * 100) if total >= 3 else 50.0  # need at least 3 trades to judge
        _DIR_WR_CACHE[key] = (wr, total, now)
        return wr, total
    except Exception:
        return 50.0, 0  # neutral if DB error
    finally:
        if conn:
            try: conn.close()
            except Exception: pass


# ─── Per-token Leverage Cache ──────────────────────────────────────────────────
_LEVERAGE_CACHE = {}          # {token: {'leverage': int, 'cached_at': float}}
_LEVERAGE_CACHE_TTL = 3600   # 1 hour

def _update_decider_heartbeat():
    """Update pipeline heartbeat for decider-run."""
    import json
    hb_file = PIPELINE_HB_FILE
    try:
        with FileLock('pipeline_heartbeat'):
            data = {}
            if os.path.exists(hb_file):
                with open(hb_file) as f:
                    data = json.load(f)
            data['decider_run'] = {"timestamp": time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime()), "status": "ok"}
            with open(hb_file, 'w') as f:
                json.dump(data, f, indent=2)
    except Exception:
        pass  # never crash on heartbeat failures


def get_current_price(token):
    """Fetch current price — uses shared HL cache first, falls back to live."""
    import hype_cache as hc
    mids = hc.get_allMids()
    return float(mids.get(token, 0)) or None


def get_max_leverage(token: str) -> int:
    """
    Get max leverage for a token from Hyperliquid meta API.
    Cached for 1 hour to avoid rate limiting.
    Returns 1-50, capped at MAX_LEVERAGE (10).
    """
    token_upper = token.upper()
    now = time.time()

    if token_upper in _LEVERAGE_CACHE:
        cached = _LEVERAGE_CACHE[token_upper]
        if now - cached.get('cached_at', 0) < _LEVERAGE_CACHE_TTL:
            return cached['leverage']

    try:
        # Use shared cache (written by price_collector) instead of direct HL API call
        meta = hc.get_meta()
        for u in meta.get('universe', []):
            if u.get('name') == token_upper:
                max_lev = int(u.get('maxLeverage', 10))
                lev = min(max_lev, 10)  # cap at 10x
                _LEVERAGE_CACHE[token_upper] = {'leverage': lev, 'cached_at': now}
                return lev
    except Exception:
        pass

    # Cache negative (fetch failed) for 5 min to avoid hammering API
    _LEVERAGE_CACHE[token_upper] = {'leverage': 10, 'cached_at': now - _LEVERAGE_CACHE_TTL + 300}
    return 10  # fallback


# ─── Delayed Entry Processor ──────────────────────────────────────

def _load_delayed():
    """Load pending delayed entries."""
    try:
        with open(DELAYED_FILE) as f:
            data = json.load(f)
            # Support both {"pending": [...]} and [...] formats
            if isinstance(data, dict):
                return data.get('pending', [])
            return data if isinstance(data, list) else []
    except (FileNotFoundError, json.JSONDecodeError):
        return []


def _save_delayed(entries):
    """Save pending delayed entries."""
    with FileLock('delayed_entries'):
        with open(DELAYED_FILE, 'w') as f:
            json.dump(entries, f, indent=2)


# ─── Thompson Sampling A/B Selection ───────────────────────────────────────────

def get_ab_variant(test_name: str, direction: str) -> dict:
    """
    Canonical A/B variant selection — delegates to ab_utils.get_ab_variant().
    This ensures Thompson sampling is used consistently everywhere.
    """
    from hermes_ab_utils import get_ab_variant as _get
    return _get(test_name, direction)



def _record_ab_trade_opened(token, direction, experiment, variant_id, test_name):
    """Record trade open in ab_results table."""
    if not experiment:
        return
    try:
        import psycopg2
        conn = psycopg2.connect(**BRAIN_DB_DICT)
        cur = conn.cursor()
        cur.execute("""
            INSERT INTO ab_results (test_name, variant_id, trades, wins, losses,
                                    total_pnl_pct, total_pnl_usdt, updated_at)
            VALUES (%s, %s, 1, 0, 0, 0, 0, now())
            ON CONFLICT (test_name, variant_id)
            DO UPDATE SET
                trades = ab_results.trades + 1,
                updated_at = now()
        """, (test_name, variant_id))
        conn.commit()
        cur.close(); conn.close()
    except Exception as e:
        log(f'[AB] record opened error: {e}')


def get_ab_params_for_trade(direction: str) -> dict:
    """
    Get all A/B params for a trade using Thompson sampling (via ab_utils).
    Returns dict with sl_pct, trailing_activation, trailing_distance, experiment metadata.
    """
    # SL test
    sl_variant = get_ab_variant('sl-distance-test', direction)
    sl_pct = max(0.005, sl_variant.get('config', {}).get('slPct', 0.02))  # floor at 0.5% (was 0.5 = 50%, verified 385bc167)

    # Entry timing test
    entry_variant = get_ab_variant('entry-timing-test', direction)
    entry_mode = entry_variant.get('config', {}).get('entryMode', 'immediate')

    # Trailing stop test — ab_tests.json stores values like 0.5 (= 50%) or 1.0 (= 100%)
    # FIX (2026-04-02): old condition raw >= 1.0 never triggered for 0.5 → trailing = 50%!
    ts_variant = get_ab_variant('trailing-stop-test', direction)
    raw_act  = ts_variant.get('config', {}).get('trailingActivationPct')
    raw_dist = ts_variant.get('config', {}).get('trailingDistancePct')
    def _norm_pct(val, default=None):
        if val is None or val < 0:
            return default  # None means use hermes_constants value; 0 is VALID (disabled)
        if val > 0.01:   # value like 0.5 (= 50%) or 1.0 (= 100%) — divide by 100
            return val / 100.0
        return val        # already a small fraction like 0.005 (= 0.5%), or 0 (disabled)
    # FIX (2026-09-30): `_norm_pct(...) or DEFAULT` was a falsy-zero bug — an explicit
    # 0 (meaning "disabled") was swallowed by `or` and replaced with the default.
    # Use explicit None checks so 0 passes through as 0.
    _act_raw = _norm_pct(raw_act)
    trailing_activation = TRAILING_ACTIVATION_PCT if _act_raw is None else _act_raw
    _dist_raw = _norm_pct(raw_dist)
    trailing_distance = TRAILING_DISTANCE_PCT if _dist_raw is None else _dist_raw
    trailing_phase2_dist = _norm_pct(ts_variant.get('config', {}).get('trailingPhase2DistancePct'))

    # Experiment metadata
    experiments = []
    if sl_variant:
        experiments.append(('sl-distance-test', sl_variant.get('id', '')))
    if entry_variant:
        experiments.append(('entry-timing-test', entry_variant.get('id', '')))
    if ts_variant:
        experiments.append(('trailing-stop-test', ts_variant.get('id', '')))

    experiment_str = None
    if experiments:
        parts = [f'{t}:{v}' for t, v in experiments]
        experiment_str = '|'.join(parts)

    return {
        'sl_pct': sl_pct,
        'entry_mode': entry_mode,
        'trailing_activation': trailing_activation,
        'trailing_distance': trailing_distance,
        'trailing_phase2_dist': trailing_phase2_dist,
        'experiment': experiment_str,
        'sl_variant': sl_variant.get('id', '') if sl_variant else '',
        'entry_variant': entry_variant.get('id', '') if entry_variant else '',
        'ts_variant': ts_variant.get('id', '') if ts_variant else '',
    }


# ── DailyFillCap state-change visibility (CEO consult 20261110T184624Z,
# verdict "LEAVE as designed; add a visibility surfacing") — LOG-ONLY. ──
# One ENGAGED/RELEASED summary line per (state, UTC hour) WITHIN a process —
# same dedup pattern as the stop-tighten sets (tpsl_utils._STOP_TIGHTEN_LOGGED):
# a module-level set keyed by (state, UTC-hour). pm/decider respawn every
# pipeline minute, so the set resets each run there — at those sites the bound
# is execution cadence, not 24/day (stop-tighten M2 note applies verbatim).
# _DFC_K counts blocked candidates since the last flip: it increments ONLY
# inside the block branch and resets only on a release flip. Engagement state
# is tracked via the module set (any 'ENGAGED' key = engaged); release discards
# those keys so a same-hour re-engagement logs again. Every log() call sits in
# its own try/except and the whole helper is guarded: a logging failure must
# never change _daily_fill_cap_block's decision — its SQL, return values, and
# per-candidate SKIP bytes are untouched (pure logging addition).
_DFC_STATE_LOGGED = set()   # {('ENGAGED'|'RELEASED', 'YYYY-MM-DDTHH')}
_DFC_K = 0                  # blocked candidates since last state flip


def _daily_fill_cap_state_line(blocked, n, net, cap_max):
    """Log-only ENGAGED/RELEASED state line for DailyFillCap (Cap D).

    Never raises (state mutation and every log() call are individually
    guarded), so it can never alter _daily_fill_cap_block's return value.
    No return value (None); at most one line per (state, UTC hour) per process.
    """
    global _DFC_K
    try:
        _hhmm = time.strftime('%H:%M', time.gmtime())
        _hour_key = time.strftime('%Y-%m-%dT%H', time.gmtime())
        if blocked:
            _DFC_K += 1
            _key = ('ENGAGED', _hour_key)
            if _key not in _DFC_STATE_LOGGED:
                _DFC_STATE_LOGGED.add(_key)
                try:
                    log(f'DailyFillCap ENGAGED {_hhmm}Z — {n}/{cap_max} opens, fee-net {net:+.2f}'
                        f' — releases on count roll-off below {cap_max} OR first green 24h'
                        f' (sawtooth, ~1h typical); candidates blocked since last flip: {_DFC_K}')
                except Exception:
                    pass
        else:
            if any(_s == 'ENGAGED' for _s, _h in _DFC_STATE_LOGGED):
                # list() first: difference_update over a generator that walks
                # THIS set raises "Set changed size during iteration"
                _DFC_STATE_LOGGED.difference_update(
                    [_k for _k in _DFC_STATE_LOGGED if _k[0] == 'ENGAGED'])
                _key = ('RELEASED', _hour_key)
                _first = _key not in _DFC_STATE_LOGGED
                if _first:
                    _DFC_STATE_LOGGED.add(_key)
                _k_held = _DFC_K
                _DFC_K = 0
                if _first:
                    try:
                        log(f'DailyFillCap RELEASED {_hhmm}Z — opens {n} < {cap_max} (roll-off)'
                            f' or fee-net {net:+.2f} >= 0 — {_k_held} candidates were held during engagement')
                    except Exception:
                        pass
    except Exception:
        return


# ── Brake counterfactual shadow (registry `brake-counterfactual-shadow`,
# CEO 20261120T1548Z crash-shorts verdict) — LOG-ONLY persistence, no behavior.
# brain_auditor #231 gave the SKIP line a candidate identity, but a log line
# joins nothing: this records the blocked identity + brake state so
# scripts/shadow_tag_join.py can join every block to fwd_4h and answer "what
# did the brake cost during the crash". Own NEW SQLite file
# (brain/brake_shadow.db) — zero schema risk to hot DBs (spec: least
# invasive). Dedup per (token,direction,UTC-hour) via dedup_key UNIQUE +
# INSERT OR IGNORE: the raw line flood is ~1,144 SKIP lines/day (registry:
# counts != lines). DOUBLE-GUARDED: this function never raises (whole body in
# try/except, the _ctx_rules_shadow_agree pattern) AND the call site wraps it
# in its own try/except — a DB/IO failure can never change
# _daily_fill_cap_block's decision or SKIP bytes.
# Never reached when DAILY_FILL_CAP_ENABLED=False (the helper returns before
# the blocked branch). Revert: drop this helper + its one call site.
_BRAKE_SHADOW_DB = '/root/.hermes/brain/brake_shadow.db'


def _brake_shadow_record(token, direction, source, opens_24h, fee_net_24h):
    """Append one deduped brake-block row to brain/brake_shadow.db.

    Never raises (whole body in try/except); ts is UTC 'YYYY-MM-DD HH:MM:SS'
    — the same shape as pipeline.log timestamps, so shadow_tag_join's
    window/dedup/entry_ts machinery reads it verbatim. Rows with no identity
    cannot join an outcome, so they are not written (the log SKIP line still
    carries the raw count).
    """
    try:
        if not token or not direction:
            return
        import sqlite3 as _sq
        from datetime import datetime as _dt, timezone as _tz
        _now = _dt.now(_tz.utc)
        _conn = _sq.connect(_BRAKE_SHADOW_DB, timeout=5)
        try:
            _c = _conn.cursor()
            _c.execute("""
                CREATE TABLE IF NOT EXISTS events (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    ts TEXT, token TEXT, direction TEXT, source TEXT,
                    fee_net_24h REAL, opens_24h INTEGER,
                    dedup_key TEXT UNIQUE
                )""")
            _c.execute(
                "INSERT OR IGNORE INTO events "
                "(ts, token, direction, source, fee_net_24h, opens_24h, dedup_key) "
                "VALUES (?,?,?,?,?,?,?)",
                (_now.strftime('%Y-%m-%d %H:%M:%S'), token, direction, source,
                 fee_net_24h, opens_24h,
                 f'{token}|{direction}|{_now.strftime("%Y-%m-%dT%H")}'))
            _conn.commit()
        finally:
            _conn.close()
    except Exception:
        return  # shadow only — a write failure must never surface


def _daily_fill_cap_block(token=None, direction=None, source=None):
    """DailyFillCap / Cap D (CEO SHIP 2026-11-04, consult 20261104T172347Z
    "SHIP (a)+(e). REJECT (b),(c),(d)" — the working capital brake).

    Returns True when a NEW fill must be blocked: live (paper=false) opens in
    the last 24h >= DAILY_FILL_CAP_MAX (15) AND the 24h fee-net of closed
    JSON-fee fills is < 0. ONE PG read supplies both numbers.

    RELEASE IS EMBEDDED in that AND: the first fee-net-green 24h makes the
    second limb false, so the cap lifts itself — no marker file, hence no
    BH-SR-1 auto-clear conflict (the rule that killed the 16:34 size-reduce
    brake at 16:42 cannot touch this).

    Contract: STATELESS (log + return only — no mark_signal_executed, no state
    write) and FAIL-OPEN (any exception -> WARN + False, never raises; callers
    therefore never see a PG outage as "block"). The brake-counterfactual-
    shadow row (_brake_shadow_record) is append-only telemetry for
    scripts/shadow_tag_join.py, not decision state: it runs after the SKIP
    line, is double-guarded, and cannot change this function's return value.

    token/direction/source are OPTIONAL LOG CONTEXT ONLY (brain_auditor #231
    2026-11-07): the SKIP line used to carry no candidate identity, so the
    opportunity cost of the brake was unmeasurable (we could not join a braked
    candidate to a later outcome). Decision logic does not read them.

    SCOPE: shared by BOTH automated fill paths in this file (main exec loop and
    process_delayed_entries — mirrored the same way _long_bypass_short_bias_block
    is, because delayed entries open via brain.py directly). Manual/CEO trades
    (manual-trade-override / ai_trader_precheck) never reach either path and
    bypass the cap by design. REVERT: DAILY_FILL_CAP_ENABLED=False (constants
    block DAILY FILL CAP, hermes_constants.py).
    PENDING-BYPASS NUANCE (CEO consult 20261110T184624Z, documented observation, not a code change): 5 of the 15 slots can be ai-trader-pending fills which bypass this gate but consume its budget → effective automated budget while red ≈ 10/day.
    """
    try:
        from hermes_constants import DAILY_FILL_CAP_ENABLED, DAILY_FILL_CAP_MAX
        if not DAILY_FILL_CAP_ENABLED:
            return False
        _conn = None
        _cur = None
        try:
            _conn = psycopg2.connect(host='/var/run/postgresql', dbname='brain', user='postgres')
            _cur = _conn.cursor()
            # ONE SQL: live opens (paper=false) + fee-net of JSON-fee closed
            # fills, both over the rolling 24h. fees LIKE '{%' keeps the ::json
            # cast off non-JSON rows (fees is text); FILTER is applied before
            # the aggregate argument is evaluated, so excluded rows never cast.
            _cur.execute("""
                SELECT COUNT(*) FILTER (WHERE paper = false
                                        AND open_time > NOW() - INTERVAL '24 hours'),
                       COALESCE(SUM(pnl_usdt) FILTER (WHERE status = 'closed'
                                AND close_time > NOW() - INTERVAL '24 hours'
                                AND fees LIKE '{%'), 0)
                     - COALESCE(SUM(COALESCE((fees::json->>'fee_total')::numeric, 0))
                           FILTER (WHERE status = 'closed'
                                AND close_time > NOW() - INTERVAL '24 hours'
                                AND fees LIKE '{%'), 0)
                FROM trades
            """)
            _row = _cur.fetchone()
        finally:
            try:
                if _cur is not None:
                    _cur.close()
            finally:
                if _conn is not None:
                    _conn.close()
        _n = int(_row[0] or 0)
        _net = float(_row[1] or 0)
        if _n >= DAILY_FILL_CAP_MAX and _net < 0:
            # State-change visibility (CEO 20261110T184624Z): log-only, fires
            # on the engagement flip (per-hour dedup) — guarded so a log
            # failure can never change this block decision.
            try:
                _daily_fill_cap_state_line(True, _n, _net, DAILY_FILL_CAP_MAX)
            except Exception:
                pass
            _ctx = ' '.join(str(x) for x in (token, direction, source) if x)
            log(f'SKIP: DailyFillCap — {_n} opens in last 24h (max {DAILY_FILL_CAP_MAX}) while fee-net {_net:+.2f} < 0 — brake until first green 24h'
                + (f' [blocked {_ctx}]' if _ctx else ''))
            # brake-counterfactual-shadow: persistence AFTER the SKIP line is
            # emitted; both guards wrap ONLY this call, so neither a slow nor
            # a failing store write can reach the decision (return True below)
            # or change the SKIP bytes above.
            try:
                _brake_shadow_record(token, direction, source, _n, _net)
            except Exception:
                pass
            return True
        try:
            _daily_fill_cap_state_line(False, _n, _net, DAILY_FILL_CAP_MAX)
        except Exception:
            pass
        return False
    except Exception as _dfc_err:
        log(f'WARN: DailyFillCap check failed ({_dfc_err}) — proceeding without fill cap (fail-open)')
        return False


def process_delayed_entries(paper=False):
    """
    Check pending delayed-entry signals.
    For each: if pullback reached OR max_wait expired → execute or expire.
    Returns (executed, expired).
    """
    pending = _load_delayed()
    if not pending:
        return 0, 0

    executed = 0
    expired = 0
    still_pending = []

    for entry in pending:
        token = entry['token']
        direction  = entry['direction']
        source = entry.get('source', '')
        # DEBUG: Trace open-skies source extraction
        if 'open-skies' in (source or ''):
            log(f"  [DEBUG-HOTSET] open-skies: token={token} dir={direction} source={source} "
                f"confidence={entry.get('confidence')} price={entry.get('price')}")
        # ── Signal Inversion (static + dynamic) for delayed entries ───────
        direction, _flipped_delayed = _apply_inversion(direction, source, token)
        entry['direction'] = direction
        # OFFENSE (CEO 20261029): delayed-entry path marks fade entries too —
        # mirror the main loop's formula (code review LOW-1: capture _flipped so
        # an enforce-flip wired into this path cannot exempt non-flipped entries)
        _FADE_CTX['on'] = bool(_flipped_delayed and _contrarian_live_hit(source))

        # ── Dead-Hours Filter for delayed entries ────────────────────────
        if DEAD_HOURS_ENABLED:
            import datetime as _dt
            _utc_hour = _dt.datetime.utcnow().hour
            if DEAD_HOURS_START <= _utc_hour < DEAD_HOURS_END:
                # Check if this signal is in the dead-hours block list
                _signal = entry.get('signal', '')
                _should_block = DEAD_HOURS_DEFAULT  # default behavior
                for prefix in DEAD_HOURS_SIGNALS:
                    if _signal.startswith(prefix):
                        _should_block = False  # allowlisted — don't block
                        break
                if _should_block:
                    log(f'⏰ DELAYED DEAD-HOURS: {token} {direction} blocked: {_utc_hour:02d}:XX UTC (signal={_signal})')
                    still_pending.append(entry)  # retry after dead hours end
                    continue

        sig_price = entry['signal_price']   # price when signal fired
        pullback   = entry.get('pullback_pct', 0.01)
        max_wait   = entry.get('max_wait_minutes', 30)
        sl_pct     = entry.get('sl_pct', 0.02)
        conf       = entry.get('confidence', 50)
        queued_at  = entry.get('queued_at', '')

        # Check expiry
        if queued_at:
            try:
                queued_time = time.mktime(time.strptime(queued_at, '%Y-%m-%dT%H:%M:%S.%f'))
            except ValueError:
                try:
                    queued_time = time.mktime(time.strptime(queued_at, '%Y-%m-%dT%H:%M:%S'))
                except ValueError:
                    queued_time = time.time()
            if time.time() - queued_time > max_wait * 60:
                log(f'⏰ DELAYED EXPIRED: {token} {direction} (waited {max_wait}min, no pullback)')
                expired += 1
                continue

        # Get current price
        cur_price = get_current_price(token)
        if not cur_price or cur_price <= 0:
            still_pending.append(entry)
            continue

        # Determine if pullback reached
        if direction.upper() == 'LONG':
            # Pullback = price dropped from sig_price
            drop_pct = (sig_price - cur_price) / sig_price
            triggered = drop_pct >= pullback
        else:
            # SHORT: pullback = price rose from sig_price
            rise_pct = (cur_price - sig_price) / sig_price
            triggered = rise_pct >= pullback

        if not triggered:
            still_pending.append(entry)
            continue

        # FIX (2026-09-03): Check position limit before executing delayed entry.
        # Previously, delayed entries could bypass MAX_OPEN_POSITIONS and push
        # positions above the limit.
        from position_manager import get_position_count
        if get_position_count() >= MAX_POS:
            log(f'⏰ DELAYED BLOCKED: {token} {direction} — max positions reached ({get_position_count()}/{MAX_POS})')
            still_pending.append(entry)  # retry later
            continue

        # ── DailyFillCap / Cap D (second fill path) ──────────────────────────
        # Same convention as the LONG-BYPASS mirror below: this path opens via
        # brain.py directly, so without the gate the daily cap would not be a
        # cap on delayed fills (they would eat past 15/day while red). Shared
        # helper = single SQL source with the main exec loop. RETRIED (not
        # dropped) while engaged — the cap self-releases on the first green
        # 24h, and max_wait expiry above still applies on the retry.
        if _daily_fill_cap_block(token, direction, source):
            log(f'  ⏳ DELAYED-ENTRY-HELD: {token} {direction} — DailyFillCap (retry until first green 24h)')
            still_pending.append(entry)
            continue

        # ── LONG-BYPASS-SHORT-BIAS-BLOCK (second fill path) ─────────────────────
        # process_delayed_entries opens trades via brain.py directly (it does NOT
        # route through execute_trade), so the exec-time block is mirrored here or
        # the bypass hole stays open on this path. Same scope: bypass-admitted
        # LONG only, SHORT_BIAS only; multi-source confluence LONGs and every
        # SHORT untouched. Entry dropped (not retried) while the block applies.
        if _long_bypass_short_bias_block(token, direction, source):
            log(f'  ⏭️ DELAYED-ENTRY-DROPPED: {token} {direction} — {source} (LONG bypass blocked in SHORT_BIAS)')
            continue

        # Pullback reached → execute trade
        log(f'🎯 DELAYED ENTRY: {token} {direction} @ ${cur_price:.6f} '
            f'(sig=${sig_price:.4f}, pullback={pullback*100:.1f}%)')

        # ATR SL/TP is set by position_manager on the first cycle (within 1 min of entry).
        # Passing sl=0, tp=0 defers to position_manager._collect_atr_updates().
        sl = 0
        tp = 0
        # FIX (2026-10-08, BUG-024): brain.py trade add's `side` positional has
        # choices=["long","short"] — passing 'buy'/'sell' made EVERY delayed-entry
        # trade die in argparse with RC=2 (feature was 100% dead).
        cmd_side = 'long' if direction.upper() == 'LONG' else 'short'

        experiment = entry.get('experiment', 'control')
        variant_id = entry.get('variant_id', '')
        test_name  = entry.get('test_name', '')

        exp_arg = []
        if experiment and experiment != 'control':
            exp_json = json.dumps({'test': test_name, 'variant': variant_id, 'experiment': experiment})
            exp_arg = [_barg('--experiment', exp_json)]

        _base_size = _get_dynamic_position_size()
        _trade_size = _base_size * _get_favorite_size_mult(token, direction) * _get_amplitude_size_mult(token)
        # OFFENSE (CEO 20261029): winner-cell 1.25x on validated cells (HL_MIN floor below)
        # #205: prefer signal-time regime stored on the delayed entry, else live reclass.
        _trade_size *= _get_winner_cell_size_mult(
            token, source, direction,
            regime=entry.get('volatility_regime'))
        # FIX 2026-10-12 (code review R775): this delayed-entry path was MISSING the
        # HL_MIN cap that the main execution path has (see ~line 2202). AMPLITUDE_SIZE_MULT
        # includes 0.5 (CHAOTIC), so $11 x 1.0 x 0.5 = $5.50 — brain.py's add_trade gate
        # then hard-rejects with "amount_usdt < HL_MIN". Same "penalty becomes kill" class
        # as the Hall of Shame bug. Cap after multipliers, matching the main path.
        # (Winner-cell mult applies BEFORE this floor — units guard, audit #193.)
        _trade_size = max(_trade_size, HL_MIN_NOTIONAL_USDT)

        # ── RACE CONDITION FIX: Write marker BEFORE brain.py subprocess ────
        # Uses file lock to prevent TOCTOU race where concurrent writes overwrite each other.
        try:
            _marker_path = os.path.join(HERMES_DATA, 'guardian_recently_opened.json')
            import fcntl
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
                _marker[token.upper()] = time.time()
                _marker = {k: v for k, v in _marker.items() if time.time() - v < 60}
                json.dump(_marker, _marker_fd)
                _marker_fd.flush()
            finally:
                fcntl.flock(_marker_fd, fcntl.LOCK_UN)
                _marker_fd.close()
        except Exception:
            pass

        # FIX (2026-10-08, BUG-023 follow-up): delayed-entry block migrated to
        # module-level _barg() equals form — same argparse sci-notation hazard
        # as the main execute_trade path once this revived path (BUG-024) starts
        # carrying real signal values.
        cmd = ([sys.executable, BRAIN_CMD, 'trade', 'add',
                token, cmd_side, str(_trade_size), str(round(cur_price, 6)),
                _barg('--exchange', 'Hyperliquid'),
                _barg('--strategy', 'delayed-entry'),
                '--paper' if paper else '--real',
                _barg('--sl', str(round(sl, 6))),
                _barg('--target', str(round(tp, 6))),
                _barg('--server', SERVER),
                _barg('--signal', 'delayed-entry'),
                _barg('--confidence', str(round(conf, 1))),
                _barg('--leverage', '5')]
               + exp_arg)
        # CEO UNCLOG follow-up (code review b6d1b071): delayed entries previously passed
        # no --signal-rsi-14 and no metadata → brain's final RSI money gate skipped
        # entirely (a delayed SHORT could open at RSI 10). Pass live entry-time 1m RSI so
        # brain's knife(<35 dead)/[35,45)-under-bear gate applies like every other path.
        # Missing RSI → flag omitted → behavior unchanged (same fail-open as before).
        try:
            from rsi_utils import compute_rsi_1m as _de_rsi_fn
            # bug_hunter MED-3 (2026-10-22): max_age_s=900 — without it rsi_utils
            # happily computes RSI from arbitrarily old candles (HYPER lesson); the
            # delayed path has no ctx/exec floors, so brain's input must be fresh.
            _de_rsi = _de_rsi_fn(token, max_age_s=900)
            if _de_rsi is not None:
                cmd += [_barg('--signal-rsi-14', str(round(float(_de_rsi), 2)))]
        except Exception:
            pass

        try:
            result = subprocess.run(cmd, capture_output=True, text=True, timeout=60)
            if result.returncode == 0 and 'trade' in result.stdout.lower():
                log(f'  ✅ DELAYED ENTERED: {token} {direction}')
                executed += 1
            else:
                # FIX (2026-10-08, BUG-025 follow-up): tail, not head — argparse's
                # real error line is the LAST line, after the usage block.
                # FIX (BUG-058, 2026-10-11): also log the STDOUT tail. brain.py prints
                # INSERT-failure tracebacks to STDOUT, so stderr alone still showed
                # "(empty)" and hid the real cause on the delayed-entry path — the
                # exact gap the main site's stdout_tail fix (BUG-047) already closed.
                _derr = (result.stderr or '').strip()
                _dout = (result.stdout or '').strip()
                log(f'  ❌ DELAYED FAILED rc={result.returncode}: '
                    f'stdout_tail={chr(10).join(_dout.splitlines()[-3:]) if _dout else "(empty)"} '
                    f'| stderr_tail={chr(10).join(_derr.splitlines()[-2:]) if _derr else "(empty)"}'[:500])
                still_pending.append(entry)  # keep for retry
        except Exception as e:
            log(f'  ❌ DELAYED ERROR: {e}')
            still_pending.append(entry)

    _save_delayed(still_pending)
    if expired > 0 or executed > 0:
        log(f'  Delayed entries: {executed} executed | {expired} expired | {len(still_pending)} still waiting')
    return executed, expired


# ─── Context Gate (Rule-Based + LLM) ─────────────────────────────
# Two-layer gate: rule-based (free, instant) → LLM (quota, 5-10 calls/hr).
# Only fires after ALL other filters pass — last gate before execute_trade.

_CTX_CACHE_FILE = '/dev/shm/hermes-ctx-gate-cache.json'

def _ctx_load_cache():
    """Load persistent LLM cache from tmpfs (shared across pipeline runs)."""
    try:
        with open(_CTX_CACHE_FILE, 'r') as f:
            return json.load(f)
    except (FileNotFoundError, json.JSONDecodeError):
        return {}

def _ctx_save_cache(cache):
    """Save persistent LLM cache to tmpfs."""
    try:
        with open(_CTX_CACHE_FILE, 'w') as f:
            json.dump(cache, f)
    except Exception:
        pass

def _get_recent_prices(token, n=20):
    """Get last N close prices from get_price_history. Returns list of floats or empty."""
    try:
        from signal_schema import get_price_history
        rows = get_price_history(token, lookback_minutes=n)
        return [r[1] for r in rows[-n:]] if rows else []
    except Exception:
        return []

def _ctx_gate_get_speed(token):
    """Get speed percentile — same source as EXEC path (SpeedTracker).
    CEO 2026-08-02: was reading token_speeds DB and mapping is_stale→0 while
    EXEC used SpeedTracker live percentile → 27% vs 0% mismatch / false SKIP."""
    try:
        if speed_tracker_dr is not None:
            spd = speed_tracker_dr.get_token_speed(token)
            if spd is None:
                return None
            # Missing token returns default 50 — treat as unknown, not real speed
            if not speed_tracker_dr.get_all_speeds().get(token.upper()):
                return None
            return spd.get('speed_percentile')
        with sqlite3.connect(RUNTIME_DB) as conn:
            row = conn.execute(
                'SELECT speed_percentile FROM token_speeds WHERE upper(token) = ?',
                (token.upper(),)
            ).fetchone()
            return row[0] if row else None
    except Exception:
        return None

def _ctx_gate_get_zscore(token):
    """Compute z-score from price_history. Returns float or None."""
    try:
        prices = _get_recent_prices(token, 20)
        if not prices or len(prices) < 10:
            return None
        mean = sum(prices) / len(prices)
        variance = sum((p - mean) ** 2 for p in prices) / len(prices)
        std = variance ** 0.5
        if std == 0:
            return None
        return (prices[-1] - mean) / std
    except Exception:
        return None

def _ctx_gate_get_rsi(token):
    """Compute RSI from live 1m candles. Returns float or None.
    FIX 2026-10-04: consolidated to rsi_utils for consistent methodology."""
    try:
        from rsi_utils import compute_rsi_1m
        return compute_rsi_1m(token)
    except ImportError:
        # Fallback to inline calculation if rsi_utils not available
        try:
            import sqlite3
            from paths import CANDLES_DB
            conn = sqlite3.connect(CANDLES_DB, timeout=5)
            cur = conn.cursor()
            cur.execute("""
                SELECT close FROM candles_1m
                WHERE token = ? AND is_closed = 1
                ORDER BY ts DESC LIMIT 15
            """, (token.upper(),))
            closes = [r[0] for r in cur.fetchall()]
            conn.close()
            if len(closes) < 15:
                return None
            deltas = [closes[i] - closes[i+1] for i in range(len(closes)-1)]
            gains = [d if d > 0 else 0 for d in deltas[-14:]]
            losses = [-d if d < 0 else 0 for d in deltas[-14:]]
            avg_gain = sum(gains) / 14
            avg_loss = sum(losses) / 14
            if avg_loss == 0:
                return 100.0
            return 100 - (100 / (1 + avg_gain / avg_loss))
        except Exception:
            return None

def _ctx_gate_get_phase(token):
    """Get current market phase from token_speeds. Returns phase string or None."""
    try:
        from tpsl_utils import _get_current_phase
        return _get_current_phase(token)
    except Exception:
        return None

def _ctx_gate_get_momentum(token):
    """Get momentum_score and price_acceleration from speed tracker. Returns dict or None."""
    try:
        from speed_tracker import SpeedTracker
        st = SpeedTracker()
        spd = st.get_token_speed(token)
        if not spd:
            return None
        return {
            'momentum': spd.get('momentum_score', 50),
            'acceleration': spd.get('price_acceleration', 0),
            'wave_phase': spd.get('wave_phase', 'neutral'),
        }
    except Exception:
        return None

def _ctx_gate_get_btc_continuum():
    """BTC continuum state for LLM context. Returns dict or None."""
    try:
        import os as _bc_os
        import time as _bc_time
        _bc_conn = sqlite3.connect(_bc_os.path.join(HERMES_DATA, 'continuum.db'), timeout=3)
        try:
            _bc_row = _bc_conn.execute(
                "SELECT market_phase, linreg_direction, ema300_position, state_score, zscore_tier, ts "
                "FROM continuum_states WHERE token='BTC' AND timeframe='1m' ORDER BY ts DESC LIMIT 1"
            ).fetchone()
        finally:
            _bc_conn.close()
        if not _bc_row:
            return None
        _bc_ts = _bc_row[5] or 0
        if _bc_time.time() - _bc_ts > 600:
            return None
        _phase, _linreg, _ema, _score, _z, _ = _bc_row
        _bearish = (_phase in ('DECLINING', 'CALM', 'RECOVERY') and
                    _linreg in ('LEAN_BEAR', 'BEAR') and _ema == 'BELOW')
        return {'phase': _phase, 'linreg': _linreg, 'ema': _ema,
                'score': _score, 'z': _z, 'bearish': _bearish}
    except Exception:
        return None

def _ctx_gate_get_market_context():
    """Get BTC/ETH z-scores + BTC continuum for market context. Returns dict."""
    btc_z = _ctx_gate_get_zscore('BTC')
    eth_z = _ctx_gate_get_zscore('ETH')
    btc_cont = _ctx_gate_get_btc_continuum()
    return {'btc_z': btc_z, 'eth_z': eth_z, 'btc_continuum': btc_cont}

def _short_rsi_floor_bear_exempt():
    """BTC bear-structure exemption for the SHORT RSI<floor blocks.

    CEO UNCLOG flip #1 — consult 20261022T144234Z, T directive 2026-10-22 14:39 UTC
    ("unclog the system"). Mirrors the compactor's bear overrides
    (signal_compactor.py pump-chain/soft/oversold blocks): BTC continuum linreg in
    {LEAN_BEAR, BEAR} and fresher than 600s → oversold = continuation in a dump.
    Callers must keep RSI < OVERSOLD_SHORT_RSI_MAX (35) hard-dead on every path
    (BANANA lesson — falling knife, no exemption). Fail-CLOSED on DB error: returns
    False → block, so a stale/broken continuum never opens the band by accident.

    EXPIRY (brain_auditor #102): vacation_mode.json rules.unclog_waiver.expires was
    read by nothing, so the planned Oct-24 lapse would never have happened. Gate it
    here — every decider flip#1 call site routes through this one helper. Fail-closed:
    unreadable expiry → False → band blocks. Flip#2 (volgate) intentionally untouched.
    """
    try:
        # flip1_state (run #103): 'expired' = T's timestamp passed; 'unreadable:*' =
        # file/key problem fail-closing EARLY. They logged identically before, which
        # hid a 20-minute false lapse (2026-10-23 17:36-17:56, key missing from
        # vacation_mode.json) behind an "expired" message 6h before the real expiry.
        from waiver_expiry import flip1_state
        _flip1_on, _flip1_why = flip1_state()
        if not _flip1_on:
            log(f'  🚫 [UNCLOG-EXPIRED] flip#1 waiver gate OFF ({_flip1_why}) — SHORT RSI<floor bear exemption lapsed (band blocks again)')
            return False
    except Exception:
        return False
    try:
        _sr_conn = sqlite3.connect(os.path.join(HERMES_DATA, 'continuum.db'), timeout=3)
        try:
            _sr_row = _sr_conn.execute(
                "SELECT linreg_direction, ts FROM continuum_states "
                "WHERE token='BTC' ORDER BY ts DESC LIMIT 1"
            ).fetchone()
        finally:
            _sr_conn.close()
        if (_sr_row and _sr_row[1] and (time.time() - _sr_row[1]) < 600
                and _sr_row[0] in ('LEAN_BEAR', 'BEAR')):
            return True
    except Exception:
        pass
    return False

def rule_based_context_gate(token, direction, source, sig):
    """
    Free, instant gate. Returns (verdict, data):
      - ('GO', None)
      - ('SKIP', reason)
      - ('AMBIGUOUS', ctx_dict with speed, z_score, phase, momentum, accel, market)
    Note: FLIP was disabled 2026-08-01 — was inverting 31% of trades to wrong direction.
    """
    if not CONTEXT_GATE_ENABLED:
        return ('GO', None, 0)

    speed = _ctx_gate_get_speed(token)
    # Use signal z-score if available (from tl_break signal), otherwise compute from current prices
    z_score = sig.get('z_score') if isinstance(sig, dict) and sig.get('z_score') is not None else _ctx_gate_get_zscore(token)
    # FIX 2026-07-31: Use signal's phase/momentum when available, not speed_tracker
    # Signal metadata has the correct values at signal generation time.
    # Speed_tracker may have different values at execution time, causing wrong flips.
    if isinstance(sig, dict) and sig.get('signal_metadata'):
        try:
            meta = json.loads(sig['signal_metadata']) if isinstance(sig['signal_metadata'], str) else sig['signal_metadata']
            phase = meta.get('wave_phase') or _ctx_gate_get_phase(token)
            mom_data = {
                'momentum': meta.get('momentum_score', 50),
                'acceleration': meta.get('price_acceleration', 0),
                'wave_phase': meta.get('wave_phase', 'neutral'),
            }
        except Exception:
            phase = _ctx_gate_get_phase(token)
            mom_data = _ctx_gate_get_momentum(token)
    else:
        phase = _ctx_gate_get_phase(token)
        mom_data = _ctx_gate_get_momentum(token)
    market = _ctx_gate_get_market_context()

    momentum = mom_data.get('momentum', 50) if mom_data else 50
    accel = (mom_data.get('acceleration') or 0) if mom_data else 0
    wave_phase = mom_data.get('wave_phase', 'neutral') if mom_data else 'neutral'

    # Determine if this is a trend signal (not inv-accel)
    is_inv_accel = 'inv-accel' in (source or '')
    is_trend_signal = not is_inv_accel  # tl_break, accel-300, etc.

    # 1. Speed too low = no wave (surfing: whitewater) — AMBIGUOUS, not SKIP
    if speed is not None and speed < CONTEXT_GATE_SPEED_MIN:
        return ('AMBIGUOUS', f'speed {speed:.0f}% < {CONTEXT_GATE_SPEED_MIN}% (no wave)', 20)

    # 1b. Global signal filters (FIX 2026-07-31) — apply to ALL signals
    # Based on winning trade analysis: speed>50%, momentum>25, RSI 30-70, z neutral
    if SIGNAL_FILTER_ENABLED:
        # Speed filter: penalize when momentum is weak
        # CEO 2026-08-15: NEUTRAL regime override — relaxed speed threshold
        _regime = sig.get('volatility_regime') if isinstance(sig, dict) else None
        _speed_min = SIGNAL_FILTER_NEUTRAL_SPEED_MIN if _regime == 'NEUTRAL' else (SPEED_MIN_THRESHOLD_LONG if direction == 'LONG' else SIGNAL_FILTER_SPEED_MIN)
        if speed is not None and speed < _speed_min:
            return ('AMBIGUOUS', f'speed {speed:.0f}% < {_speed_min:.0f}% (weak momentum, regime={_regime})', 15)

        # Momentum filter: penalize when trend is weak
        if momentum < SIGNAL_FILTER_MOMENTUM_MIN:
            return ('AMBIGUOUS', f'momentum {momentum:.0f} < {SIGNAL_FILTER_MOMENTUM_MIN} (weak trend)', 15)

        # RSI filter: penalize overbought/oversold entries
        # FIX 2026-09-22: signals store RSI as 'rsi', not 'rsi_14' — field name mismatch
        # FIX brain_auditor 2026-10-12: LONG overbought AMBIGUOUS→SKIP (hard block).
        # AMBIGUOUS verdict fell through as PASS at caller (decider_run.py:4490 else-branch)
        # and was further converted to GO by fail-open paths — gate was completely toothless.
        # CFX@74.5 / HYPE@76.6 entered despite SIGNAL_FILTER_RSI_MAX and both hard_max_loss'd
        # (watchdog steer-deep-005). Threshold 72→75 aligns with CEO-verified LONG_RSI_CEILING;
        # 7d at >75: saves 5 losers -$0.60, blocks 1 winner +$0.10 (INJ@75.2) = net +$0.50.
        # SHORT oversold stays AMBIGUOUS — SHORT_RSI_HARD_FLOOR=45 already hard-SKIPs at :2027.
        rsi = sig.get('rsi') or sig.get('rsi_14') if isinstance(sig, dict) else None
        if rsi is not None:
            if direction == 'LONG' and rsi > SIGNAL_FILTER_RSI_MAX:
                return ('SKIP', f'RSI {rsi:.1f} > {SIGNAL_FILTER_RSI_MAX} (overbought — hard block)', 0)
            if direction == 'SHORT' and rsi < SIGNAL_FILTER_RSI_MIN:
                return ('AMBIGUOUS', f'RSI {rsi:.1f} < {SIGNAL_FILTER_RSI_MIN} (oversold)', 10)

        # Z-score filter: penalize chasing entries (only when speed is low)
        # KEY INSIGHT: Extreme z + high speed = reversal (win), Extreme z + low speed = chasing (lose)
        if z_score is not None:
            _spd_str = f'{speed:.0f}' if speed is not None else '?'
            if direction == 'LONG' and z_score < SIGNAL_FILTER_Z_MIN and (speed is None or speed < SIGNAL_FILTER_SPEED_MIN):
                return ('AMBIGUOUS', f'z={z_score:.2f} < {SIGNAL_FILTER_Z_MIN} + speed={_spd_str}% (chasing downtrend)', 15)
            if direction == 'SHORT' and z_score > SIGNAL_FILTER_Z_MAX and (speed is None or speed < SIGNAL_FILTER_SPEED_MIN):
                return ('AMBIGUOUS', f'z={z_score:.2f} > {SIGNAL_FILTER_Z_MAX} + speed={_spd_str}% (chasing uptrend)', 15)

    # 1b-ext. SHORT RSI floor safety checks (always active — NOT gated on SIGNAL_FILTER_ENABLED)
    # These are loss-prevention guardrails, not tunable signal quality filters
    # CEO 2026-09-23: Extended from pullback-entry-only to ALL SHORT signals.
    # accel-300-breakout SHORT bypasses signal_compactor (STANDALONE_BYPASS), was missing floor check.
    from hermes_constants import SHORT_RSI_FLOOR, SHORT_RSI_HARD_FLOOR
    if direction == 'SHORT':
        # CAKE DNA: SHORTing into oversold (RSI < SHORT_RSI_FLOOR) = bounce risk
        # FIX (brain_auditor 2026-09-20): Use LIVE RSI (like SHORT_RSI_CEILING does).
        # FIX (brain_auditor 2026-09-23): Fallback to detection-time RSI when live RSI unavailable.
        # _ctx_gate_get_rsi() returns None when <15 1m candles — without fallback, oversold SHORTs bypass filter.
        _live_rsi_floor = _ctx_gate_get_rsi(token)
        _detect_rsi_floor = None
        if isinstance(sig, dict) and sig.get('signal_metadata'):
            try:
                _meta = json.loads(sig['signal_metadata']) if isinstance(sig['signal_metadata'], str) else sig['signal_metadata']
                _detect_rsi_floor = _meta.get('rsi_14')
            except Exception:
                pass
        # DRIFT-002 fix: fall back to top-level sig RSI when metadata lacks rsi_14
        if _detect_rsi_floor is None and isinstance(sig, dict):
            _detect_rsi_floor = sig.get('rsi_14') or sig.get('rsi')
        # HARD FLOOR — RSI < OVERSOLD_SHORT_RSI_MAX (35) is dead on EVERY path (BANANA lesson:
        # falling knife, no override ever). Band [35, floor) gets the BTC-bear structure exemption.
        # CEO UNCLOG flip #1 — consult 20261022T144234Z, T directive 2026-10-22 14:39 UTC: both
        # floors were 45, so the bear override below this block was dead code AND the exec layer
        # rejected whatever the compactor let through ("no bearish override") — approval→exec
        # contradiction that could never survive execution.
        # pump-chain SHORT gets lower floor (40 vs 45) — own-conclusions 2026-10-12: 40-45 band = 19T 63.2%WR +$0.48.
        from hermes_constants import SHORT_RSI_HARD_FLOOR_PUMP_CHAIN, OVERSOLD_SHORT_RSI_MAX, SHORT_RSI_HARD_FLOOR_JUP_YOLO
        # CEO 2026-10-30 Option D: jup_yolo_mirrored → floor 35 (carve-out like
        # pump-chain). Late-mirror timing enters dumps when detection-RSI already
        # <45; knife (<35) stays global — jup below 35 still blocked.
        from directional_block import is_giant_source
        if 'pump-chain' in (source or ''):
            _hard_floor = SHORT_RSI_HARD_FLOOR_PUMP_CHAIN
        elif is_giant_source(source):
            _hard_floor = SHORT_RSI_HARD_FLOOR_JUP_YOLO
        else:
            _hard_floor = SHORT_RSI_HARD_FLOOR
        _floor_bear_cache = {}
        def _floor_bear_ok():
            if 'v' not in _floor_bear_cache:
                _floor_bear_cache['v'] = _short_rsi_floor_bear_exempt()
            return _floor_bear_cache['v']
        if _live_rsi_floor is not None and _live_rsi_floor < _hard_floor:
            if _live_rsi_floor < OVERSOLD_SHORT_RSI_MAX:
                return ('SKIP', f'{source or "SHORT"}: LIVE RSI {_live_rsi_floor:.1f} < {OVERSOLD_SHORT_RSI_MAX} (knife — BANANA lesson, no bearish override ever)', 0)
            if not _floor_bear_ok():
                return ('SKIP', f'{source or "SHORT"}: LIVE RSI {_live_rsi_floor:.1f} < {_hard_floor} (extreme oversold — hard block, no bearish override)', 0)
            log(f'  ✅ [CTX-RSI-FLOOR-BEAR] {token} {source}: LIVE RSI {_live_rsi_floor:.1f} < {_hard_floor} allowed — BTC bearish structure (oversold = continuation)')
        if _detect_rsi_floor is not None and _detect_rsi_floor < _hard_floor:
            if _detect_rsi_floor < OVERSOLD_SHORT_RSI_MAX:
                return ('SKIP', f'{source or "SHORT"}: DETECT RSI {_detect_rsi_floor:.1f} < {OVERSOLD_SHORT_RSI_MAX} (knife — BANANA lesson, no bearish override ever)', 0)
            if not _floor_bear_ok():
                return ('SKIP', f'{source or "SHORT"}: DETECT RSI {_detect_rsi_floor:.1f} < {_hard_floor} (extreme oversold — hard block, no bearish override)', 0)
            log(f'  ✅ [CTX-RSI-FLOOR-BEAR] {token} {source}: DETECT RSI {_detect_rsi_floor:.1f} < {_hard_floor} allowed — BTC bearish structure (oversold = continuation)')
        # FIX 2026-10-05 CEO: b960ffe8 fail-closed gap — both RSI sources None = allow.
        # IMX mtf-regime-trend- SHORT entry_rsi=14.47 + HBAR pump-chain- SHORT entry_rsi=24.30 leaked 2026-10-05.
        if _live_rsi_floor is None and _detect_rsi_floor is None:
            return ('SKIP', f'{source or "SHORT"}: no RSI data (live+detect both None) — SHORT hard floor fail-closed', 0)
        # Block if EITHER live or detection-time RSI < floor
        # Detection-time RSI can be below floor even when live RSI recovered — signal was detected in oversold
        _sig_label = source or 'SHORT'
        # Bearish structure override: if BTC continuum says bearish, oversold = continuation
        _ctx_bearish_override = False
        try:
            import os as _ctx_os
            import time as _ctx_time
            _ctx_cont = sqlite3.connect(_ctx_os.path.join(HERMES_DATA, 'continuum.db'), timeout=3)
            try:
                _ctx_row = _ctx_cont.execute(
                    "SELECT market_phase, linreg_direction, ema300_position, ts FROM continuum_states "
                    "WHERE token='BTC' ORDER BY ts DESC LIMIT 1"
                ).fetchone()
            finally:
                _ctx_cont.close()
            if _ctx_row:
                _ctx_phase, _ctx_linreg, _ctx_ema, _ctx_ts = _ctx_row
                _ctx_age = _ctx_time.time() - (_ctx_ts or 0)
                if _ctx_age < 600:
                    _ctx_bearish = (_ctx_phase in ('DECLINING', 'CALM', 'RECOVERY') and
                                    _ctx_linreg in ('LEAN_BEAR', 'BEAR') and
                                    _ctx_ema == 'BELOW')
                    if _ctx_bearish:
                        _ctx_bearish_override = True
        except Exception:
            pass
        
        # pump-chain SHORT gets lower floor (40 vs 45) — own-conclusions 2026-10-12.
        # CEO UNCLOG flip #1: same knife/bear pattern as the hard floor above — with both floors
        # at 45 this block would instantly re-kill every signal the hard-floor exemption let pass.
        from hermes_constants import SHORT_RSI_FLOOR_PUMP_CHAIN, SHORT_RSI_FLOOR_JUP_YOLO
        from directional_block import is_giant_source
        # CEO verdict 2026-10-31: giant soft-floor branch (was the missing
        # half of Option D — hard floor carved, soft floor still 45).
        if 'pump-chain' in (source or ''):
            _soft_floor = SHORT_RSI_FLOOR_PUMP_CHAIN
        elif is_giant_source(source):
            _soft_floor = SHORT_RSI_FLOOR_JUP_YOLO
        else:
            _soft_floor = SHORT_RSI_FLOOR
        if _live_rsi_floor is not None and _live_rsi_floor < _soft_floor:
            if _live_rsi_floor < OVERSOLD_SHORT_RSI_MAX:
                return ('SKIP', f'{_sig_label}: LIVE RSI {_live_rsi_floor:.1f} < {OVERSOLD_SHORT_RSI_MAX} (knife — BANANA lesson, no bearish override ever)', 0)
            if not _floor_bear_ok():
                return ('SKIP', f'{_sig_label}: LIVE RSI {_live_rsi_floor:.1f} < {_soft_floor} (extremely oversold — bounce risk)', 0)
        if _detect_rsi_floor is not None and _detect_rsi_floor < _soft_floor:
            if _detect_rsi_floor < OVERSOLD_SHORT_RSI_MAX:
                return ('SKIP', f'{_sig_label}: DETECT RSI {_detect_rsi_floor:.1f} < {OVERSOLD_SHORT_RSI_MAX} (knife — BANANA lesson, no bearish override ever)', 0)
            if not _floor_bear_ok():
                return ('SKIP', f'{_sig_label}: DETECT RSI {_detect_rsi_floor:.1f} < {_soft_floor} (detected in oversold — bounce risk)', 0)
        # XPL DNA: LIVE z > 0.5 means price above mean — downtrend weakened (pullback-entry only)
        # Catches trades where detect() 5m z passed but execution-time 1m z is positive
        _is_pullback = source and 'pullback-entry' in source
        if _is_pullback:
            _live_z = _ctx_gate_get_zscore(token)
            if _live_z is not None and _live_z > 0.5:
                return ('AMBIGUOUS', f'pullback-entry SHORT: LIVE z={_live_z:.2f} > 0.5 (price above mean — downtrend weakened)', 20)

    # 1b-ext2. Execution-time SHORT RSI ceiling — catches RSI drift between detection and execution
    # brain_auditor: 5 SHORT trades entered RSI>65 (all losers, -$0.98). Detection-time RSI was OK.
    # brain_auditor: Changed AMBIGUOUS→SKIP (hard block). FOGO RSI=100.0 SHORT executed today despite ceiling=65.
    # Same bug pattern as SHORT_RSI_FLOOR — STANDALONE_BYPASS signals bypass signal_compactor.py.
    if direction == 'SHORT':
        from hermes_constants import SHORT_RSI_CEILING
        _live_rsi = _ctx_gate_get_rsi(token)
        _detect_rsi_short = None
        if isinstance(sig, dict) and sig.get('signal_metadata'):
            try:
                _meta_short = json.loads(sig['signal_metadata']) if isinstance(sig['signal_metadata'], str) else sig['signal_metadata']
                _detect_rsi_short = _meta_short.get('rsi_14')
            except Exception:
                pass
        # DRIFT-002 fix: signals store RSI as top-level 'rsi'/'rsi_14' (bb-bounce etc);
        # metadata may lack rsi_14 at gate time. Fall back to sig dict fields.
        if _detect_rsi_short is None and isinstance(sig, dict):
            _detect_rsi_short = sig.get('rsi_14') or sig.get('rsi')
        # Check BOTH live and detection-time RSI
        if _live_rsi is not None and _live_rsi > SHORT_RSI_CEILING:
            return ('SKIP', f'SHORT RSI ceiling: LIVE RSI {_live_rsi:.1f} > {SHORT_RSI_CEILING} (overbought — bounce risk)', 0)
        if _detect_rsi_short is not None and _detect_rsi_short > SHORT_RSI_CEILING:
            return ('SKIP', f'SHORT RSI ceiling: DETECT RSI {_detect_rsi_short:.1f} > {SHORT_RSI_CEILING} (detected overbought — bounce risk)', 0)

    # 1b-ext3. Execution-time LONG RSI ceiling + floor — mirrors SHORT pattern
    # brain_auditor: LONG_RSI_CEILING/FLOOR only checked at detection time (signal_compactor.py).
    # RSI can drift between detection and execution — WCT entered at RSI=98.86, lost -$0.15.
    # DRIFT-002 fix: (1) volume-breakout exemption (RSI 70-95 = 7T 100%WR +$1.55 — was killed by global ceiling=70)
    # (2) detection-time fallback to sig.rsi/sig.rsi_14 when metadata lacks rsi_14 (BTC bb-bounce rsi=77.32 leak).
    if direction == 'LONG':
        from hermes_constants import LONG_RSI_CEILING, LONG_RSI_FLOOR, VOLUME_BREAKOUT_LONG_RSI_CEILING
        _live_rsi_long = _ctx_gate_get_rsi(token)
        _detect_rsi_long = None
        if isinstance(sig, dict) and sig.get('signal_metadata'):
            try:
                _meta = json.loads(sig['signal_metadata']) if isinstance(sig['signal_metadata'], str) else sig['signal_metadata']
                _detect_rsi_long = _meta.get('rsi_14')
            except Exception:
                pass
        if _detect_rsi_long is None and isinstance(sig, dict):
            _detect_rsi_long = sig.get('rsi_14') or sig.get('rsi')
        # volume-breakout rides momentum — higher ceiling (matches execute_trade path ~line 1801)
        _long_ceiling = VOLUME_BREAKOUT_LONG_RSI_CEILING if 'volume-breakout' in (source or '') else LONG_RSI_CEILING
        # Check BOTH live and detection-time RSI for ceiling and floor
        # Detection RSI is checked independently — live RSI being None doesn't skip it
        if _live_rsi_long is not None:
            if _long_ceiling > 0 and _live_rsi_long > _long_ceiling:
                return ('SKIP', f'LONG RSI ceiling: LIVE RSI {_live_rsi_long:.1f} > {_long_ceiling} (overbought — chasing extended move)', 0)
            if LONG_RSI_FLOOR > 0 and _live_rsi_long < LONG_RSI_FLOOR:
                if not _fade_exempt_allowed('LONG-RSI-FLOOR(live-knife)', token, direction,
                                            extra=' [enforce: HALF-SIZE per FADE_EXEMPT_KNIFE_SIZE_MULT]'):
                    return ('SKIP', f'LONG RSI floor: LIVE RSI {_live_rsi_long:.1f} < {LONG_RSI_FLOOR} (extreme oversold — falling knife)', 0)
        if _detect_rsi_long is not None:
            if _long_ceiling > 0 and _detect_rsi_long > _long_ceiling:
                return ('SKIP', f'LONG RSI ceiling: DETECT RSI {_detect_rsi_long:.1f} > {_long_ceiling} (detected overbought — chasing extended move)', 0)
            if LONG_RSI_FLOOR > 0 and _detect_rsi_long < LONG_RSI_FLOOR:
                if not _fade_exempt_allowed('LONG-RSI-FLOOR(detect-knife)', token, direction,
                                            extra=' [enforce: HALF-SIZE per FADE_EXEMPT_KNIFE_SIZE_MULT]'):
                    return ('SKIP', f'LONG RSI floor: DETECT RSI {_detect_rsi_long:.1f} < {LONG_RSI_FLOOR} (detected oversold — falling knife)', 0)

    # 1c. Z-Score + Acceleration alignment (surfing.md quadrants)
    # Hard block: misaligned direction = low WR (CEO backtested)
    # Aligned: LONG z>0 + accel>0 (76.4%), SHORT z<0 + accel<0 (63.3%)
    # Misaligned: LONG z<0 + accel<0 (24.7%), SHORT z>0 + accel>0 (23.8%)
    if ZSCORE_ACCEL_ENABLED and z_score is not None and accel is not None:
        if direction == 'LONG' and z_score < -ZSCORE_ACCEL_Z_THRESHOLD and accel < -ZSCORE_ACCEL_ACCEL_THRESHOLD:
            if not _fade_exempt_allowed('Z-ACCEL-MISALIGNED', token, direction):
                return ('SKIP', f'misaligned LONG: z={z_score:.2f} accel={accel:+.4f} (collapsing, wrong for LONG)', 0)
        if direction == 'SHORT' and z_score > ZSCORE_ACCEL_Z_THRESHOLD and accel > ZSCORE_ACCEL_ACCEL_THRESHOLD:
            if not _fade_exempt_allowed('Z-ACCEL-MISALIGNED', token, direction):
                return ('SKIP', f'misaligned SHORT: z={z_score:.2f} accel={accel:+.4f} (rising, wrong for SHORT)', 0)

    # 2. Clear setup: z + speed both strong → GO (no LLM needed)
    # But only if price history is fresh (< 5 min old)
    # GO conditions: speed >= 70% AND z strongly confirms direction:
    #   LONG + z < -1.0 (price below average = good entry for buying)
    #   SHORT + z > 1.0 (price above average = good entry for selling)
    # FLIP territory (NEVER GO): LONG + z > 1.0, SHORT + z < -1.0 (was 0.5 — too aggressive, normal market noise)
    if speed is not None and speed >= CONTEXT_GATE_SPEED_CONFIRM:
        if z_score is not None:
            # Check if z is in FLIP territory — if so, don't give GO
            in_flip_territory = (
                (direction == 'LONG' and z_score > 1.0) or
                (direction == 'SHORT' and z_score < -1.0)
            )
            if not in_flip_territory:
                # Check if z confirms direction (strong setup)
                z_confirms = (
                    (direction == 'LONG' and z_score < -1.0) or
                    (direction == 'SHORT' and z_score > 1.0)
                )
                if z_confirms:
                    # Strong setup — give GO
                    try:
                        import sqlite3 as _sqlite3
                        from paths import HERMES_DATA
                        _conn = _sqlite3.connect(f'{HERMES_DATA}/signals_hermes.db', timeout=5)
                        _cur = _conn.cursor()
                        _cur.execute("SELECT MAX(timestamp) FROM price_history WHERE token=?", (token,))
                        _row = _cur.fetchone()
                        _conn.close()
                        if _row and _row[0]:
                            import time as _time
                            _age = time.time() - _row[0]
                            if _age > 300:  # >5 min stale
                                return ('AMBIGUOUS', {'speed': speed, 'z_score': z_score, 'phase': phase,
                                                       'momentum': momentum, 'acceleration': accel,
                                                       'wave_phase': wave_phase, 'market': market,
                                                       'stale_price': True}, 0)
                    except Exception:
                        pass  # if we can't check, proceed with GO
                    return ('GO', None, 0)
                # z doesn't confirm (e.g., LONG with z between -0.5 and 0.5)
                # Fall through to LLM gate for ambiguous cases

    # 3. Counter-trend trap: z contradicts direction + low speed
    if z_score is not None and speed is not None:
        if abs(z_score) > CONTEXT_GATE_Z_COUNTER_TREND and speed < 50:
            if (direction == 'LONG' and z_score < -CONTEXT_GATE_Z_COUNTER_TREND) or \
               (direction == 'SHORT' and z_score > CONTEXT_GATE_Z_COUNTER_TREND):
                return ('SKIP', f'counter-trend trap: z={z_score:.2f}, speed={speed:.0f}%', 0)

    # 4. Ranging market + low speed = no clear wave
    if z_score is not None and speed is not None:
        if abs(z_score) < CONTEXT_GATE_Z_RANGING and speed < CONTEXT_GATE_RANGING_SPEED:
            return ('SKIP', f'ranging market: |z|={abs(z_score):.2f} < {CONTEXT_GATE_Z_RANGING}, speed={speed:.0f}%', 0)

    # 5. Wrong phase for signal type
    if phase and source:
        if 'accel-300' in source and 'inverse' not in source:
            if phase in ('exhaustion', 'extreme'):
                return ('SKIP', f'wrong phase: {phase} for accel-300 (wave cresting)', 0)
        if 'inverse' in source or 'inv-accel' in source:
            if phase in ('quiet', 'building'):
                return ('SKIP', f'wrong phase: {phase} for inv-accel (no reversal)', 0)

    # 6. FLIP: DISABLED 2026-08-01 — was flipping 31% of tl_break signals to wrong direction
    # Phase/z-score flips are net negative: signal generator already accounts for these.
    # tl_break_long (4.5% WR) and tl_break_short (5.6% WR) are already terrible;
    # flipping them to the opposite direction makes them worse (0% WR on flipped trades).
    # If re-enabling, gate on HIGH confidence signals only (conf >= 90) to limit damage.

    # 7. Momentum + acceleration cross-check (trend signals only)
    if is_trend_signal and momentum < 25:
        if direction == 'LONG' and accel < -0.005:
            return ('SKIP', f'weak momentum opposing LONG (mom={momentum:.0f}, accel={accel:+.4f})', 0)
        if direction == 'SHORT' and accel > 0.005:
            return ('SKIP', f'weak momentum opposing SHORT (mom={momentum:.0f}, accel={accel:+.4f})', 0)

    # Ambiguous — needs LLM
    ctx = {
        'speed': speed, 'z_score': z_score, 'phase': phase,
        'momentum': momentum, 'acceleration': accel, 'wave_phase': wave_phase,
        'market': market,
    }
    return ('AMBIGUOUS', ctx, 0)

def llm_context_gate(token, direction, source, sig, rule_result, setup=None, heb=None):
    """
    LLM fallback for ambiguous cases. Returns (verdict, reason):
      - ('GO', None): allow trade as-is
      - ('WARN', reason): confidence penalty (soft advisory, trade still executes)
      - ('NAY', reason): hard block (trade rejected)
      - ('FLIP', reason): reverse direction (e.g., LONG→SHORT)
    Rule-based gate is the primary hard blocker.
    Caches results for CONTEXT_GATE_CACHE_TTL seconds.
    """
    if not CONTEXT_GATE_LLM_ENABLED:
        return ('GO', None)  # LLM disabled → allow

    cache_key = f"{token}:{source}:{direction}"
    now = time.time()

    # Check persistent cache (shared across pipeline runs)
    cache = _ctx_load_cache()
    if cache_key in cache:
        cached = cache[cache_key]
        if now - cached['ts'] < CONTEXT_GATE_CACHE_TTL:
            return (cached['verdict'], None)

    # Build prompt with Hebbian recall data + market context
    ctx = rule_result if isinstance(rule_result, dict) else {}
    market = ctx.get('market', {})
    _prompt_rsi = _ctx_gate_get_rsi(token)
    # bug_hunter F3-1 fix: rule_based_context_gate returns STRING on most paths → market={}
    # Fetch fresh as fallback (mirrors _prompt_rsi pattern) so continuum always reaches LLM.
    _prompt_cont = market.get('btc_continuum') or _ctx_gate_get_btc_continuum()
    _cont_str = 'N/A'
    if _prompt_cont:
        _score_val = _prompt_cont.get('score')
        _score_str = f"{_score_val:.1f}" if _score_val is not None else '?'
        _cont_str = (f"{_prompt_cont.get('phase','?')}+{_prompt_cont.get('linreg','?')}"
                     f"+{_prompt_cont.get('ema','?')} score={_score_str}"
                     f" z={_prompt_cont.get('z','?')}")
        if _prompt_cont.get('bearish'):
            _cont_str += ' [BEAR STRUCTURE]'
    _rsi_str = f"{_prompt_rsi:.1f}" if _prompt_rsi is not None else 'N/A'

    heb_section = ""
    if setup:
        heb_section += f"\nSimilar setup history: {setup.n} trades, WR={setup.win_rate*100:.0f}%, avg PnL={setup.avg_pnl:+.2f}%"
    if heb:
        wr_est, n, weight, concepts = heb[0], heb[1], heb[2], heb[3]
        exit_quality = heb[4] if len(heb) > 4 else None
        combo_parts = heb[5] if len(heb) > 5 else []
        is_token_specific = heb[6] if len(heb) > 6 else False
        wr_pct = wr_est * 100
        heb_section += f"\nHebbian estimate: WR={wr_pct:.0f}% (n={n}, weight={weight:.2f}, {'token-specific' if is_token_specific else 'aggregate'})"
        # Add exit-quality context
        if exit_quality and exit_quality['profit_n'] + exit_quality['sl_n'] >= 3:
            heb_section += f"\nExit quality: profit={exit_quality['profit_n']}T SL={exit_quality['sl_n']}T ratio={exit_quality['ratio']:.1f}"
        # Add combo-part context
        if combo_parts:
            parts_str = ', '.join(f'{p[0]}={p[1]*100:.0f}%' for p in combo_parts)
            heb_section += f"\nCombo parts: {parts_str}"
        # Add concept context for LLM
        if concepts:
            # Group concepts by type for readability
            concept_groups = {}
            for concept, label, cw, cn in concepts:
                if concept not in concept_groups:
                    concept_groups[concept] = {'weight': cw, 'count': cn}
            # Show top concepts by weight
            top_concepts = sorted(concept_groups.items(), key=lambda x: x[1]['weight'], reverse=True)[:8]
            if top_concepts:
                heb_section += "\nHistorical patterns:"
                for concept, data in top_concepts:
                    heb_section += f"\n  - {concept}: weight={data['weight']:.1f}, trades={data['count']}"
    if not heb_section:
        heb_section = "\nNo historical data available for this setup."

    prompt = f"""You are a crypto trading gate. Evaluate this signal and reply ONE of: GO, WARN, NAY, or FLIP.

GO = allow trade as-is (high confidence, z confirms direction)
WARN = caution (reduced confidence, trade still executes)
NAY = block this trade (hard reject — do not enter)
FLIP = reverse direction (e.g., LONG→SHORT or SHORT→LONG)

=== TRADE CANDIDATE ===
Token: {token}
Direction: {direction}
Signal: {source}
Live RSI: {_rsi_str}

=== MARKET STATE ===
Speed: {ctx.get('speed', 'N/A')}%
Z-Score: {ctx.get('z_score', 'N/A')}
Phase: {ctx.get('wave_phase', ctx.get('phase', 'N/A'))}
Momentum: {ctx.get('momentum', 'N/A')}
Acceleration: {ctx.get('acceleration', 'N/A')}

=== MARKET CONTEXT ===
BTC Z-Score: {market.get('btc_z', 'N/A')}
ETH Z-Score: {market.get('eth_z', 'N/A')}
BTC Continuum: {_cont_str}
{heb_section}

CRITERIA (be decisive!):

GO (strong confidence):
- Speed > 70% AND z confirms direction (LONG: z < -0.5, SHORT: z > 0.5)
- Clear trend signal with strong momentum
- SHORT with BTC bear structure (LEAN_BEAR/BEAR + BELOW) AND live RSI 40-60 = valid continuation short during confirmed downtrend. Oversold RSI in a bear trend means the dump is IN PROGRESS, not bounce risk.

WARN (cautious):
- Speed 20-70% (moderate momentum)
- Z-score is neutral (-0.5 to 0.5)
- Hebbian WR 30-50% with limited data

NAY (hard block):
- Historical WR < 30% with 5+ trades for this setup
- Z-score extreme AND speed low: |z| > 1.5 AND speed < 30
- LONG with z > 1.5 AND speed < 40 (overbought + no momentum)
- SHORT with live RSI < 40 (oversold — bounce risk regardless of BTC regime)
- SHORT with z < -1.5 AND speed < 40 AND live RSI < 40 (true falling knife)

FLIP (reverse direction):
- LONG with z > 0.7 (overbought → flip to SHORT)
- SHORT with z < -0.7 AND live RSI >= 40 (momentum fading, but NOT when already oversold)
- Momentum < 25 with acceleration opposing direction

DEFAULT:
- If uncertain AND BTC has bear structure AND live RSI >= 40: reply GO (continuation short is valid)
- If uncertain otherwise: reply NAY (better to miss a trade than lose money)

Reply only GO, WARN, NAY, or FLIP:"""

    try:
        import subprocess as _sp
        import shutil as _sh
        _oc = _sh.which('opencode') or '/root/.opencode/bin/opencode'
        result = _sp.run(
            [_oc, 'run', prompt, '-m', CONTEXT_GATE_LLM_MODEL],
            capture_output=True, text=True, timeout=CONTEXT_GATE_LLM_TIMEOUT
        )
        response = (result.stdout or '').strip().upper()
        # Parse verdict: GO, WARN, NAY (FLIP disabled 2026-08-01 — was inverting 31% of trades)
        if 'NAY' in response:
            verdict = 'NAY'
        elif 'GO' in response and 'WARN' not in response:
            verdict = 'GO'
        else:
            verdict = 'WARN'  # default to WARN for ambiguous responses

        # Cache it (persistent across pipeline runs)
        cache[cache_key] = {'verdict': verdict, 'ts': now}
        _ctx_save_cache(cache)
        return (verdict, None)

    except Exception as e:
        log(f'  ⚠️ [CTX-GATE] LLM failed for {token}: {e}')
        if CONTEXT_GATE_FAIL_OPEN:
            # Fail-open: allow the trade (unchanged live behavior), but mark the
            # reason so the SHADOW agreement recorder can tell this apart from a
            # genuine LLM 'GO'. Otherwise an LLM outage during shadow would be
            # scored as a real verdict and bias the agreement ratio — potentially
            # flipping a correct rules port into a wrong REJECT (bug_hunter #5).
            return ('GO', f'LLM_FAIL_OPEN: {e}')
        return ('SKIP', 'LLM failed, fail-closed')

# ── Context Gate: deterministic rules (SHADOW, CEO 2026-10-27 item 4) ─────────
# A literal port of the LLM prompt's numeric criteria. Runs BESIDE the LLM and
# logs as CTX-RULES-SHADOW — it changes NOTHING while CONTEXT_GATE_RULES_SHADOW
# is True. The LLM still decides; we measure verdict agreement over >=7 days,
# then CEO decides enforce/relax/reject.
#
# Design note (from the CEO consult): the LLM's real job is NAYing trades the
# rule gate already passed, and its DEFAULT rule is "if uncertain → NAY". A pure
# literal port will not reproduce that uncertainty-NAY, so the DEFAULT clause is
# encoded explicitly below (DEFAULT_NAY_UNCERTAIN) and its disagreement with the
# LLM is exactly what the shadow period measures.
def _ctx_rules_shadow(token, direction, source, ctx, rsi, heb, _cont_str=''):
    """Deterministic verdict mirroring the LLM prompt. Returns (verdict, reason).

    Pure function of already-computed signals — no I/O, no subprocess, no latency.
    Order matches the prompt: NAY (hard block) checked before GO/WARN because a
    hard block should win over a soft pass.
    """
    # FIX 2026-11-08 (CEO 20261108T023837Z root-cause ask): most AMBIGUOUS paths
    # of rule_based_context_gate return a reason STRING, not the ctx dict the
    # docstring promises (same class as bug_hunter F3-1 and the 2026-10-30
    # caller guard at :2559). Unguarded ctx.get('speed') raised AttributeError →
    # "[CTX-RULES-SHADOW] rules error (shadow skipped)" 3x/24h on MERL. A
    # malformed ctx means the gate was uncertain → no speed/z/mom → rules fall
    # to DEFAULT NAY, which is the correct shadow verdict for AMBIGUOUS.
    if not isinstance(ctx, dict):
        ctx = {}
    speed = ctx.get('speed')
    z = ctx.get('z_score')
    mom = ctx.get('momentum')
    # hebbian: (wr_est, n, weight, ...) — mirrors heb_section construction
    heb_wr = heb[0] if heb and len(heb) > 0 else None
    heb_n = heb[1] if heb and len(heb) > 1 else 0

    def _num(v):
        try:
            return float(v)
        except (TypeError, ValueError):
            return None

    speed, z, mom, rsi = _num(speed), _num(z), _num(mom), _num(rsi)
    heb_wr_pct = (heb_wr * 100) if isinstance(heb_wr, (int, float)) else None

    # ── NAY (hard block) — prompt order ───────────────────────────────────
    # - Historical WR < 30% with 5+ trades for this setup
    if heb_wr_pct is not None and heb_n >= 5 and heb_wr_pct < 30:
        return ('NAY', f'hebbian WR {heb_wr_pct:.0f}% < 30 with n={heb_n}')
    # - Z-score extreme AND speed low: |z| > 1.5 AND speed < 30
    if z is not None and speed is not None and abs(z) > 1.5 and speed < 30:
        return ('NAY', f'|z|={abs(z):.2f} > 1.5 and speed={speed:.0f} < 30')
    # - LONG with z > 1.5 AND speed < 40
    if direction == 'LONG' and z is not None and speed is not None and z > 1.5 and speed < 40:
        return ('NAY', f'LONG overbought: z={z:.2f} > 1.5, speed={speed:.0f} < 40')
    # - SHORT with live RSI < 40 (oversold — bounce risk)
    if direction == 'SHORT' and rsi is not None and rsi < 40:
        return ('NAY', f'SHORT oversold: live RSI {rsi:.1f} < 40 (bounce risk)')
    # - SHORT with z < -1.5 AND speed < 40 AND live RSI < 40 (true falling knife)
    if (direction == 'SHORT' and z is not None and speed is not None and rsi is not None
            and z < -1.5 and speed < 40 and rsi < 40):
        return ('NAY', f'SHORT falling knife: z={z:.2f}, speed={speed:.0f}, RSI={rsi:.1f}')

    # ── GO (strong confidence) — prompt order ─────────────────────────────
    # - Speed > 70% AND z confirms direction (LONG: z < -0.5, SHORT: z > 0.5)
    if speed is not None and z is not None and speed > 70:
        if (direction == 'LONG' and z < -0.5) or (direction == 'SHORT' and z > 0.5):
            return ('GO', f'speed {speed:.0f} > 70 and z={z:.2f} confirms {direction}')

    # ── WARN (cautious) ───────────────────────────────────────────────────
    # - Speed 20-70% (moderate momentum)
    if speed is not None and 20 <= speed <= 70:
        return ('WARN', f'moderate momentum: speed={speed:.0f}% (20-70)')
    # - Z-score is neutral (-0.5 to 0.5)
    if z is not None and -0.5 <= z <= 0.5:
        return ('WARN', f'neutral z={z:.2f} (-0.5..0.5)')
    # - Hebbian WR 30-50% with limited data
    if heb_wr_pct is not None and 30 <= heb_wr_pct <= 50:
        return ('WARN', f'hebbian WR {heb_wr_pct:.0f}% (30-50), n={heb_n}')

    # ── DEFAULT (prompt): uncertain → NAY unless bear continuation ────────
    # - If uncertain AND BTC has bear structure AND live RSI >= 40: GO
    bear = isinstance(_cont_str, str) and 'BEAR' in _cont_str.upper()
    if bear and rsi is not None and rsi >= 40:
        return ('GO', f'uncertain but bear continuation (RSI {rsi:.1f} >= 40)')
    # - If uncertain otherwise: NAY (better to miss a trade than lose money)
    return ('NAY', 'default: uncertain — better to miss than lose (prompt DEFAULT)')


def ctx_gate_rules_shadow_call(token, direction, source, ctx, rsi, heb, _cont_str=''):
    """Log-only shadow wrapper. NEVER changes the verdict while shadow is on.

    In enforcement mode (CONTEXT_GATE_RULES_SHADOW=False, CEO-only) this returns
    the rules verdict for the caller to apply. In shadow mode it stashes the
    verdict in _pending_shadow (for the agreement row the caller writes after the
    LLM answers) and returns None — the LLM keeps deciding.
    """
    try:
        if not CONTEXT_GATE_RULES_ENABLED:
            return None
        verdict, reason = _ctx_rules_shadow(token, direction, source, ctx, rsi, heb, _cont_str)
        if not CONTEXT_GATE_RULES_SHADOW:
            # ENFORCEMENT (CEO sign-off only) — caller applies this verdict
            return (verdict, reason)
        # SHADOW — log only, stash for agreement, do not return a decision
        log(f'  [CTX-RULES-SHADOW] {token} {direction}: {verdict} — {reason}')
        _pending_shadow['key'] = f'{token}|{direction}|{source}'
        _pending_shadow['verdict'] = verdict
        return None
    except Exception as e:
        # Shadow must never break the money path
        log(f'  [CTX-RULES-SHADOW] {token}: rules error (shadow skipped): {e}')
        _pending_shadow['key'] = _pending_shadow['verdict'] = None
        return None


_CTX_SHADOW_DB = '/root/.hermes/brain/ctx_gate_shadow.db'

# Pending rules verdict awaiting the LLM's answer so we can record agreement.
# Single-slot: the gate is synchronous, one signal at a time, so a slot (not a
# dict) is correct and leak-free.
_pending_shadow = {'key': None, 'verdict': None}


def _ctx_rules_shadow_agree(token, direction, source, llm_verdict, llm_reason=None):
    """Record rules-vs-LLM agreement for one signal. Shadow mode only.

    Key-match guard: the pending verdict is only used if it was stashed by THIS
    signal (token|direction|source). Ordering already prevents misattribution,
    but the check makes it an invariant rather than an accident (review #2).

    Scoring: NAY vs GO are the decisions that matter (block vs allow), so the
    comparison is purely "did each side say NAY?" — rules_nay == llm_nay. That
    means WARN on either side counts as "not NAY": rules=NAY vs llm=WARN scores
    agree=0 (a real disagreement — the rules would block a trade the LLM let
    through). Both sides WARN, or WARN vs GO, score agree=1 (neither blocks).

    Two cases are recorded with agree=NULL and EXCLUDED from the ratio, because
    neither is a real LLM judgment:
      * SKIP  — LLM hard-failed on the fail-closed path (review #7).
      * reason starting LLM_FAIL_OPEN — the LLM errored and we let the trade
        through; the 'GO' is synthetic, not a verdict. Under the live
        CONTEXT_GATE_FAIL_OPEN=True this is the COMMON failure mode, and scoring
        it as a real GO would bias agreement downward during outages — possibly
        flipping a correct rules port into a wrong REJECT (bug_hunter #5).
    """
    try:
        import sqlite3 as _sq
        from datetime import datetime as _dt, timezone as _tz
        want_key = f'{token}|{direction}|{source}'
        rules_v = _pending_shadow['verdict']
        got_key = _pending_shadow['key']
        _pending_shadow['key'] = _pending_shadow['verdict'] = None
        if rules_v is None:
            return
        if got_key != want_key:
            log(f'  [CTX-RULES-SHADOW] pending key mismatch (got {got_key}, want {want_key}) — dropping stale verdict')
            return
        # Synthetic/absent verdict → record with agree=NULL, exclude from ratio.
        synthetic = (llm_verdict == 'SKIP') or (
            isinstance(llm_reason, str) and llm_reason.startswith('LLM_FAIL_OPEN'))
        if synthetic:
            agree = None
        else:
            rules_nay = (rules_v == 'NAY')
            llm_nay = (llm_verdict == 'NAY')
            agree = 1 if rules_nay == llm_nay else 0
        _conn = _sq.connect(_CTX_SHADOW_DB, timeout=5)
        try:
            _c = _conn.cursor()
            _c.execute("""
                CREATE TABLE IF NOT EXISTS shadow_events (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    ts TEXT, token TEXT, direction TEXT, source TEXT,
                    rules_verdict TEXT, llm_verdict TEXT, agree INTEGER, reason TEXT
                )""")
            _c.execute(
                "INSERT INTO shadow_events (ts, token, direction, source, rules_verdict, llm_verdict, agree) "
                "VALUES (?,?,?,?,?,?,?)",
                (_dt.now(_tz.utc).isoformat(), token, direction, source,
                 rules_v, llm_verdict, agree))
            _conn.commit()
        finally:
            _conn.close()
        if agree == 0:
            log(f'  [CTX-RULES-SHADOW] DISAGREE {token} {direction}: rules={rules_v} vs LLM={llm_verdict}')
    except Exception as e:
        log(f'  [CTX-RULES-SHADOW] agree-log failed: {e}')


class SetupStats(NamedTuple):
    """Historical stats for similar setups. Field names prevent tuple-shape bugs."""
    n: int
    win_rate: float       # 0.0-1.0
    avg_pnl: float        # signed pct

_setup_lookup_cache = {}  # cache_key → SetupStats, expiry_ts

def similar_setup_lookup(token, source, direction, rsi=None, z_tier=None):
    """Query PostgreSQL for past trades with same signal+direction+similar conditions.
    Returns SetupStats(n, win_rate, avg_pnl) or None. Fail-open on error."""
    if not SIMILAR_SETUP_LOOKUP_ENABLED:
        return None
    cache_key = f"{token}:{source}:{direction}:{rsi or ''}:{z_tier or ''}"
    now = time.time()
    cached = _setup_lookup_cache.get(cache_key)
    if cached and now - cached[1] < SIMILAR_SETUP_CACHE_TTL:
        return cached[0]
    try:
        conn = psycopg2.connect(**BRAIN_DB_DICT)
        try:
            c = conn.cursor()
            c.execute("""
                SELECT COUNT(*) AS n,
                       AVG(CASE WHEN pnl_pct > 0 THEN 1.0 ELSE 0.0 END) AS wr,
                       AVG(pnl_pct) AS avg_pnl
                FROM trades
                WHERE close_time IS NOT NULL
                    AND (',' || signal || ',') LIKE '%%,' || %s || ',%%' AND direction = %s
                    AND (%s IS NULL OR signal_z_score_tier = %s)
                    AND (%s IS NULL OR signal_rsi_14 IS NULL OR signal_rsi_14 BETWEEN %s AND %s)
            """, (source, direction, z_tier, z_tier, rsi,
                  (rsi or 0) - SIMILAR_SETUP_RSI_BAND, (rsi or 100) + SIMILAR_SETUP_RSI_BAND))
            row = c.fetchone()
            n, wr, avg_pnl = row[0], row[1], row[2]
        finally:
            conn.close()
        if n and n >= SIMILAR_SETUP_MIN_SAMPLE:
            stats = SetupStats(n=int(n), win_rate=float(wr), avg_pnl=float(avg_pnl or 0))
            _setup_lookup_cache[cache_key] = (stats, now)
            return stats
    except Exception as e:
        log(f'  [SETUP-RECALL] {token} {source} {direction} lookup failed: {e}')
    return None

_hebbian_cache = {}  # cache_key → (wr, n, weight, concepts, exit_quality, combo_parts, expiry, is_token_specific, token_wr)

# ── Hebbian circuit breaker + audit logging ──────────────────────────────
_GATE_STATS_FILE = '/root/.hermes/data/hebbian_gate_stats.json'

def _load_gate_stats():
    try:
        with open(_GATE_STATS_FILE) as f:
            return json.load(f)
    except Exception:
        return {'auto_decisions': [], 'disabled_until': None}

def _save_gate_stats(stats):
    import tempfile
    fd, tmp = None, None
    try:
        fd, tmp = tempfile.mkstemp(dir='/root/.hermes/data', suffix='.tmp')
        with os.fdopen(fd, 'w') as f:
            fd = None  # fdopen takes ownership
            json.dump(stats, f, indent=2)
        os.replace(tmp, _GATE_STATS_FILE)
        tmp = None  # replace succeeded, nothing to clean up
    except Exception:
        if fd is not None:
            try: os.close(fd)
            except Exception: pass
        if tmp is not None:
            try: os.unlink(tmp)
            except Exception: pass

def _log_auto_decision(token, signal, direction, decision, wr_est, n, conf_adj):
    """Log auto-decision for audit trail."""
    from datetime import datetime, timezone
    stats = _load_gate_stats()
    stats['auto_decisions'].append({
        'ts': datetime.now(timezone.utc).isoformat(),
        'token': token, 'signal': signal, 'direction': direction,
        'decision': decision, 'wr_est': round(wr_est, 3), 'n': n,
        'conf_adj': conf_adj, 'actual': None,
    })
    # Keep last 200 entries
    if len(stats['auto_decisions']) > 200:
        stats['auto_decisions'] = stats['auto_decisions'][-200:]
    _save_gate_stats(stats)

def _check_circuit_breaker():
    """Check if circuit breaker should disable the gate."""
    stats = _load_gate_stats()
    # Check if cooldown is active
    if stats.get('disabled_until'):
        from datetime import datetime as _dt, timezone as _tz
        try:
            disabled_until = _dt.fromisoformat(stats['disabled_until'])
            if _dt.now(_tz) < disabled_until:
                return True  # still disabled
            else:
                stats['disabled_until'] = None
                _save_gate_stats(stats)
        except Exception:
            stats['disabled_until'] = None
            _save_gate_stats(stats)
    # Check accuracy over last N auto-decisions
    recent = [d for d in stats.get('auto_decisions', []) if d.get('actual') is not None]
    if len(recent) >= HEBBIAN_CIRCUIT_BREAKER_N:
        last_n = recent[-HEBBIAN_CIRCUIT_BREAKER_N:]
        wins = sum(1 for d in last_n if d['actual'] == True)
        wr = wins / len(last_n)
        if wr < HEBBIAN_CIRCUIT_BREAKER_WR:
            from datetime import datetime as _dt, timezone as _tz, timedelta
            cooldown = timedelta(seconds=HEBBIAN_CIRCUIT_BREAKER_COOLDOWN_SEC)
            stats['disabled_until'] = (_dt.now(_tz) + cooldown).isoformat()
            _save_gate_stats(stats)
            log(f'  [HEBBIAN-GATE] CIRCUIT BREAKER TRIPPED: WR={wr:.0%} over {len(last_n)} auto-decisions. Disabled for {HEBBIAN_CIRCUIT_BREAKER_COOLDOWN_SEC//3600}h')
            return True
    return False

def hebbian_trade_boost(token, signal):
    """Estimate historical win rate from Hebbian memory for (token, signal) pair.
    Returns (wr, n, weight, concepts, exit_quality, combo_parts, is_token_specific, token_wr) or None.
    Fail-open. 10min cache.
    is_token_specific = True if data is from token↔signal, False if from direction↔signal fallback.
    token_wr = token-level WR estimate or None."""
    from hebbian_engine import HebbianEngine
    cache_key = f"{token}:{signal}"
    now = time.time()
    cached = _hebbian_cache.get(cache_key)
    if cached and now - cached[6] < HEBBIAN_CACHE_TTL:
        if cached[0] is None:
            # FIX 2026-09-05: Even when WR is None, check exit_quality for profit dominance
            _cached_eq = cached[4] if len(cached) > 4 else None
            if _cached_eq and _cached_eq.get('profit_n', 0) > 0 and _cached_eq.get('sl_n', 0) == 0:
                return (0.5, _cached_eq['profit_n'], 1.0, [], _cached_eq, [], True, None)
            return None
        return (cached[0], cached[1], cached[2], cached[3], cached[4], cached[5], cached[7], cached[8])
    try:
        engine = HebbianEngine()
        # Try decayed WR first (time-weighted, recent trades count more)
        result = engine.decayed_wr_estimate(token, signal)
        is_token_specific = True
        if not result:
            # Fallback to standard WR estimate
            result = engine.wr_estimate(token, signal)
        if not result:
            # Fallback to direction-agnostic lookup
            direction = 'LONG' if '+' in (signal or '') else 'SHORT' if '-' in (signal or '') else None
            if direction:
                result = engine.decayed_wr_estimate(direction, signal)
                is_token_specific = False
                if not result:
                    result = engine.wr_estimate(direction, signal)
        recall = engine.recall(token, k=20)
        concepts = [(c, l, w, n) for c, l, w, n in recall
                    if l == 'concept' and c not in ('SHORT_BIAS', 'LONG_BIAS', 'NEUTRAL',
                                                     'APPROVED', 'HOT_APPROVED', 'WAIT', 'SKIPPED')]
        exit_quality = engine.exit_quality_score(signal) if signal else None
        combo_parts = engine.combo_part_wr(token, signal) if signal else []
        token_wr = engine.token_overall_wr(token)
    except Exception:
        return None
    if result is None:
        # FIX 2026-09-05: Even when WR lookup fails, return exit_quality if available
        # so the LLM fail-open can check profit dominance
        if exit_quality and exit_quality.get('profit_n', 0) > 0 and exit_quality.get('sl_n', 0) == 0:
            log(f'  [HEBBIAN] {token} {signal}: no WR data but exit_quality profit dominant (profit={exit_quality["profit_n"]}, sl={exit_quality["sl_n"]})')
            _hebbian_cache[cache_key] = (0.5, exit_quality['profit_n'], 1.0, [], exit_quality, [], now, True, None)
            return (0.5, exit_quality['profit_n'], 1.0, [], exit_quality, [], True, None)
        _hebbian_cache[cache_key] = (None, None, None, [], None, None, now, None, None)
        return None
    wr, n, weight = result
    _hebbian_cache[cache_key] = (wr, n, weight, concepts, exit_quality, combo_parts, now, is_token_specific, token_wr)
    return (wr, n, weight, concepts, exit_quality, combo_parts, is_token_specific, token_wr)

def context_gate(token, direction, source, sig):
    """
    Main entry point. Volatility gate → Rule-based → similar setup → LLM.
    Returns (verdict, reason_or_data, penalty):
      - ('GO', None, 0): pass through
      - ('SKIP', reason, 0): hard block (no penalty, trade blocked)
      - ('FLIP', {'new_dir': str, 'reason': str}, 0): flip direction
      - ('WARN', reason, penalty_pts): soft advisory, trade executes with reduced confidence
    """
    if not CONTEXT_GATE_ENABLED:
        return ('GO', None, 0)

    # ── Volatility Gate (surfing analogy) ─────────────────────────────────
    # FLAT (<0.48% ATR): no wave to surf — skip
    # EXTREME (>1.5% ATR): storm — skip
    # NORMAL (0.48-1.0%): sweet spot — standard SL
    # HIGH (1.0-1.5%): big waves — wider SL
    # CEO 2026-10-06 post-freeze: v1→v2 (MoE #1). v2 enforces regime mult 0.0 as hard SKIP
    # (bb-bounce-v3 NORMAL, mtf-regime-trend- HIGH/EXTREME) and returns combined_mult.
    # Fail-open on vol-gate ERROR removed — loss-prevention gate must fail-closed.
    try:
        from volatility_gate_v2 import should_trade_v2, get_atr_pct as _v2_get_atr_pct, get_sl_multiplier_v2
        # FIX 2026-09-04: Extract clean signal name from source string
        # Source may contain chain correlation data (e.g., "APEX(1.75x),TAO(1.71x)),chain(STBL(1.97x),pump-chain+")
        # volatility gate needs just the signal name part
        _vol_source = source
        if source and ('chain(' in source or 'APEX(' in source or 'TAO(' in source):
            # Strip chain evidence first (handles nested parens like chain(ADA(1.73x)))
            import re as _re_vol
            _vol_source = _re_vol.sub(r',?chain\(.*\)$', '', source).strip(',').strip()
            if not _vol_source:
                _vol_source = source
        _v2_result = should_trade_v2(token, signal=_vol_source)
        if isinstance(_v2_result, tuple) and len(_v2_result) == 2:
            _v2_verdict, _v2_info = _v2_result
        else:
            _v2_verdict, _v2_info = ('SKIP', f'bad v2 result: {_v2_result!r}')
        atr_pct = None
        vol_regime = None
        if isinstance(_v2_info, dict):
            atr_pct = _v2_info.get('atr_pct')
            vol_regime = _v2_info.get('regime')
        if _v2_verdict == 'SKIP':
            _v2_reason = _v2_info if isinstance(_v2_info, str) else str(_v2_info)
            # RC1 BINDING (CEO consult 20261029T1930Z): without this wrap the approval
            # unlock is NULL — the post-fade LONG dies here at exec (direction-blind
            # should_trade_v2, combined mult 0.0 for the stored '-' form). SHADOW under
            # the existing 7d bar (would-fill log, still blocks); the single enforce
            # flip (with half-size knife leg) exempts. Verified live-in-one-row: BIGTIME
            # #16457 only filled because the v6 sibling key shadows the 0.0 in dict order.
            if _fade_exempt_allowed('VOL-GATE-V2-REGIME', token, direction):
                pass  # enforce mode: fall through — entry proceeds to remaining gates
            else:
                log(f'  [VOL-GATE-v2] {token}: SKIP — {_v2_reason}')
                return ('SKIP', f'volatility gate v2: {_v2_reason}', 0)
        atr_str = f'{atr_pct:.4f}%' if atr_pct is not None else 'N/A'
        _v2_mult = _v2_info.get('combined_mult') if isinstance(_v2_info, dict) else None
        log(f'  [VOL-GATE-v2] {token}: ATR={atr_str} regime={vol_regime} mult={_v2_mult}')
        # Store regime in sig for downstream use (SL/TP adjustment)
        if isinstance(sig, dict):
            sig['volatility_regime'] = vol_regime
            sig['sl_multiplier'] = get_sl_multiplier_v2(atr_pct, signal_type=_vol_source) if atr_pct else 1.0
        # ── pump-chain+ HIGH regime block (mirrors signal_compactor.py) ──
        # STANDALONE_BYPASS signals skip signal_compactor, so this catch is needed.
        if vol_regime == 'HIGH' and direction.upper() == 'LONG' and source and ('pump-chain' in source or 'pump_chain' in source):
            try:
                from hermes_constants import PUMP_CHAIN_LONG_HIGH_BLOCK_ENABLED
                if PUMP_CHAIN_LONG_HIGH_BLOCK_ENABLED:
                    log(f'  🚫 [PUMP-CHAIN-HIGH] {token} LONG blocked — HIGH vol (decider_run)')
                    return ('SKIP', 'pump-chain+ HIGH regime block', 0)
            except ImportError:
                pass
        # ── pump-chain- SHORT HIGH regime block ──
        # 14d: HIGH 5T 20%WR -$0.60, EXTREME 32T 56.3%WR +$0.66
        if vol_regime == 'HIGH' and direction.upper() == 'SHORT' and source and ('pump-chain' in source or 'pump_chain' in source):
            try:
                from hermes_constants import PUMP_CHAIN_SHORT_HIGH_BLOCK_ENABLED
                if PUMP_CHAIN_SHORT_HIGH_BLOCK_ENABLED:
                    log(f'  🚫 [PUMP-CHAIN-SHORT-HIGH] {token} SHORT blocked — HIGH vol, no pump-chain- SHORT edge (decider_run)')
                    return ('SKIP', 'pump-chain- SHORT HIGH regime block', 0)
            except ImportError:
                pass
        # ── pump-chain- SHORT EXTREME regime block ──
        # all-time: EXTREME 84T 52.4%WR -$0.14 (bleed), NORMAL 7T 85.7%WR +$0.16 (edge).
        # v2 gate Pump_Flow:0.0 exists but STANDALONE_BYPASS + fail-open let trades through.
        # signal_reporter 2026-10-01
        if vol_regime == 'EXTREME' and direction.upper() == 'SHORT' and source and ('pump-chain' in source or 'pump_chain' in source):
            try:
                from hermes_constants import PUMP_CHAIN_SHORT_EXTREME_BLOCK_ENABLED
                if PUMP_CHAIN_SHORT_EXTREME_BLOCK_ENABLED:
                    log(f'  🚫 [PUMP-CHAIN-SHORT-EXTREME] {token} SHORT blocked — EXTREME vol, pump-chain- SHORT bleeds (decider_run)')
                    return ('SKIP', 'pump-chain- SHORT EXTREME regime block', 0)
            except ImportError:
                pass
        # ── bb-squeeze+ LONG EXTREME regime block (signal_reporter 2026-10-02) ──
        # 12T EXTREME 50%WR -$0.15 (hard_sl/hard_max_loss). HIGH 63.6%WR +$0.14 edge kept.
        # STANDALONE_BYPASS skips signal_compactor — catch here like pump-chain.
        if vol_regime == 'EXTREME' and direction.upper() == 'LONG' and source and 'bb-squeeze' in source:
            try:
                from hermes_constants import BB_SQUEEZE_LONG_EXTREME_BLOCK_ENABLED
                if BB_SQUEEZE_LONG_EXTREME_BLOCK_ENABLED:
                    log(f'  🚫 [BB-SQUEEZE-EXTREME] {token} LONG blocked — EXTREME vol, bb-squeeze+ LONG bleeds (decider_run)')
                    return ('SKIP', 'bb-squeeze+ LONG EXTREME regime block', 0)
            except ImportError:
                pass
        # ── volume-breakout-long+ HIGH regime block (CEO 2026-10-10) ──
        # 30d HIGH 10T 30%WR -$0.79. EXTREME 19T 68.4% +$3.56, NORMAL 9T 66.7% +$0.31 kept.
        # STANDALONE_BYPASS skips signal_compactor — catch here like pump-chain.
        if vol_regime == 'HIGH' and direction.upper() == 'LONG' and source and 'volume-breakout' in source:
            try:
                from hermes_constants import VOLUME_BREAKOUT_LONG_HIGH_BLOCK_ENABLED
                if VOLUME_BREAKOUT_LONG_HIGH_BLOCK_ENABLED:
                    log(f'  🚫 [VOLBREAK-HIGH] {token} LONG blocked — HIGH vol, volume-breakout-long+ bleeds (decider_run)')
                    return ('SKIP', 'volume-breakout-long+ HIGH regime block', 0)
            except ImportError:
                pass
    except Exception as e:
        # CEO 2026-10-06 post-freeze: fail-open REMOVED — vol gate is loss-prevention.
        # Unknown regime must not let trades through (DRIFT-A/D class).
        log(f'  [VOL-GATE] {token}: error {e} (fail-closed — loss prevention)')
        return ('SKIP', f'volatility gate error (fail-closed): {e}', 0)

    # ── CONF_FILTER parity SHADOW (brain_auditor #88, 2026-10-23) ───────────
    # CONF_FILTER_MAX/MIN are referenced ONLY inside signal_compactor._score_signal.
    # STANDALONE_BYPASS signals skip signal_compactor, so the [70,95) window is
    # unenforced on that path — same toothless-gate class as the SIGNAL_FILTER_RSI_MAX
    # hardening (hermes_constants.py:897 / decider_run.py:1101).
    # Measured on trades.confidence (14d): outside-window 288T '-$4.86' vs in-window
    # 58T '+$0.82'; 30d '-$7.71' vs '+$2.23'. Confluence-path trades cannot reach this
    # line out-of-window (blocked upstream), so ANY line here = a genuine leak.
    # LOG-ONLY — zero behaviour. Flip needs a CEO ruling: fk would be 102/127 = 80% of
    # 14d winners (fails the <20% fk bar) while net is +$4.86/14d — net-vs-fk is a CEO call.
    try:
        from hermes_constants import CONF_FILTER_ENABLED as _CFE, CONF_FILTER_MAX as _CFX, CONF_FILTER_MIN as _CFN
        if _CFE and isinstance(sig, dict):
            _cf_raw = sig.get('confidence')
            _cf_fin = sig.get('final_confidence')
            _cf_val = _cf_raw if _cf_raw is not None else _cf_fin
            _cf_used = 'raw' if _cf_raw is not None else 'final'
            if _cf_val is not None and (_cf_val >= _CFX or _cf_val < _CFN):
                log(f'  [CONF-FILTER-SHADOW] {token} {direction}: would-block used={_cf_used} '
                    f'conf={_cf_val} raw={_cf_raw} final={_cf_fin} window=[{_CFN},{_CFX}) src={source}')
    except Exception as _cf_e:
        log(f'  [CONF-FILTER-SHADOW] {token}: error {_cf_e}')

    verdict, ctx, _ = rule_based_context_gate(token, direction, source, sig)

    if verdict == 'SKIP':
        return ('SKIP', ctx, 0)
    if verdict == 'FLIP':
        return ('FLIP', ctx, 0)  # ctx = {'new_dir': ..., 'reason': ...}

    # CEO FIX 2026-08-10: similar_setup_lookup runs ALWAYS, even on GO path.
    # Bad historical WR should override strong speed/z-score.
    rsi = sig.get('rsi') or sig.get('rsi_14') if isinstance(sig, dict) else None
    z_tier = sig.get('z_score_tier') if isinstance(sig, dict) else None
    setup = similar_setup_lookup(token, source, direction, rsi, z_tier)
    if setup:
        wr_pct = setup.win_rate * 100
        log(f'  [SETUP-RECALL] {token} {source} {direction}: n={setup.n} WR={wr_pct:.0f}%')
        if setup.n >= SIMILAR_SETUP_HARD_BLOCK_MIN_N and wr_pct < SIMILAR_SETUP_HARD_BLOCK_WR:
            # ── [SETUP-RECALL-SHADOW] CEO consult 20261106T035547Z (FLOW RECOVERY
            # PLAN, standing delegation = CEO label = go): LOG-ONLY counterfactual —
            # records what this rule-based hard block WOULD allow (registry:
            # data/shadow_disposition.json entry setup-recall-shadow, deadline
            # 2026-11-17). ZERO behavior change: the SKIP return below is
            # byte-identical with the flag on or off, no counter/state touched.
            # Inner try/except so a missing constant can never alter the block.
            try:
                from hermes_constants import SETUP_RECALL_SHADOW as _srs
                if _srs:
                    log(f'  [SETUP-RECALL-SHADOW] {token} {source} {direction}: WOULD-ALLOW n={setup.n} WR={wr_pct:.0f}% (hard block fires at n<{SIMILAR_SETUP_HARD_BLOCK_MIN_N} / WR<{SIMILAR_SETUP_HARD_BLOCK_WR}%) — counterfactual only')
            except Exception:
                pass
            return ('SKIP', f'similar setup: n={setup.n} WR={wr_pct:.0f}% < {SIMILAR_SETUP_HARD_BLOCK_WR}% (hard block)', 0)
        if wr_pct < 50 and setup.n >= SIMILAR_SETUP_MIN_SAMPLE:
            penalty = SIMILAR_SETUP_PENALTY_30 if wr_pct < 40 else SIMILAR_SETUP_PENALTY_40
            log(f'  [SETUP-RECALL] {token}: WR={wr_pct:.0f}% → confidence penalty -{penalty} (advisory)')
            return ('WARN', f'similar setup: n={setup.n} WR={wr_pct:.0f}% → -{penalty} confidence', penalty)

    if verdict == 'GO':
        return ('GO', None, 0)

    # Token sentiment (Hebbian Phase 3a — chronic loser filter) — AMBIGUOUS, not SKIP
    if TOKEN_SENTIMENT_ENABLED:
        try:
            from hebbian_engine import HebbianEngine
            _eng = HebbianEngine()
            sentiment = _eng.token_sentiment(token, k=TOKEN_SENTIMENT_K)
            if sentiment != 0.0:
                log(f'  [TOKEN-SENTIMENT] {token}: sentiment={sentiment:.2f}')
                if sentiment <= TOKEN_SENTIMENT_HARD_SKIP_THRESHOLD:
                    return ('AMBIGUOUS', f'token sentiment {sentiment:.2f} <= {TOKEN_SENTIMENT_HARD_SKIP_THRESHOLD} (chronic loser)', 25)
                if sentiment <= TOKEN_SENTIMENT_SKIP_THRESHOLD:
                    return ('AMBIGUOUS', f'token sentiment {sentiment:.2f} <= {TOKEN_SENTIMENT_SKIP_THRESHOLD} (negative history)', 15)
                if sentiment >= TOKEN_SENTIMENT_BOOST_THRESHOLD:
                    log(f'  [TOKEN-SENTIMENT] boost: +{TOKEN_SENTIMENT_BOOST_AMOUNT} confidence (positive sentiment)')
                    return ('WARN', f'token sentiment {sentiment:.2f} >= {TOKEN_SENTIMENT_BOOST_THRESHOLD}', -TOKEN_SENTIMENT_BOOST_AMOUNT)
        except Exception as e:
            log(f'  [TOKEN-SENTIMENT] {token}: error {e} (fail-open)')

    # Hebbian WR estimate (brain.db token ↔ signal weight)
    # Check circuit breaker first
    heb = None
    if HEBBIAN_GATE_ENABLED and _check_circuit_breaker():
        log(f'  [HEBBIAN-GATE] DISABLED (circuit breaker active)')
    else:
        heb = hebbian_trade_boost(token, source)
        if heb:
            wr_est, n, weight, concepts, exit_quality, combo_parts, is_token_specific, token_wr = heb
            wr_pct = wr_est * 100
            data_src = 'token-specific' if is_token_specific else 'direction-agg'
            log(f'  [HEBBIAN] {token} {source}: est WR={wr_pct:.0f}% (n={n}, weight={weight:.2f}, {data_src})')

            # ── Exit-quality enrichment ──────────────────────────────────
            exit_boost = 0
            if exit_quality:
                eq = exit_quality
                if eq['profit_n'] >= 3 and eq['ratio'] > 2.0:
                    exit_boost = HEBBIAN_EXIT_PROFIT_BOOST
                    log(f'  [HEBBIAN] exit-quality: profit dominant (ratio={eq["ratio"]:.1f}) → +{exit_boost}')
                elif eq['sl_n'] >= 3 and eq['ratio'] < 0.5:
                    exit_boost = -HEBBIAN_EXIT_SL_PENALTY
                    log(f'  [HEBBIAN] exit-quality: SL dominant (ratio={eq["ratio"]:.1f}) → {exit_boost}')

            # ── Combo-part enrichment ────────────────────────────────────
            combo_boost = 0
            if combo_parts and len(combo_parts) >= 2:
                all_high = all(cp[1] >= HEBBIAN_BOOST_WR for cp in combo_parts)
                any_low = any(cp[1] <= HEBBIAN_PENALTY_WR for cp in combo_parts if cp[2] >= 3)
                if all_high:
                    combo_boost = HEBBIAN_COMBO_PART_BOOST
                    log(f'  [HEBBIAN] combo-parts: all high WR → +{combo_boost}')
                elif any_low:
                    combo_boost = -HEBBIAN_COMBO_PART_BOOST
                    log(f'  [HEBBIAN] combo-parts: one low WR → {combo_boost}')

            # ── Token overall WR boost ───────────────────────────────────
            token_wr_boost = 0
            if token_wr and token_wr['profit_n'] + token_wr['sl_n'] >= HEBBIAN_TOKEN_WR_MIN_N:
                if token_wr['ratio'] > HEBBIAN_TOKEN_WR_RATIO_HIGH:
                    token_wr_boost = HEBBIAN_TOKEN_WR_BOOST
                    log(f'  [HEBBIAN] token WR: profitable (ratio={token_wr["ratio"]:.1f}) → +{token_wr_boost}')
                elif token_wr['ratio'] < HEBBIAN_TOKEN_WR_RATIO_LOW:
                    token_wr_boost = -HEBBIAN_TOKEN_WR_BOOST
                    log(f'  [HEBBIAN] token WR: losing (ratio={token_wr["ratio"]:.1f}) → {token_wr_boost}')

            # ── Existing boost/penalty logic (soft advisories) ───────────
            if n >= HEBBIAN_BOOST_MIN_N and wr_est >= HEBBIAN_BOOST_WR:
                log(f'  [HEBBIAN] boost: +{HEBBIAN_BOOST_AMOUNT} confidence (high WR history)')
                return ('WARN', f'hebbian boost: est WR={wr_pct:.0f}% (n={n})', -HEBBIAN_BOOST_AMOUNT)
            if n >= HEBBIAN_PENALTY_MIN_N and wr_est <= HEBBIAN_PENALTY_WR:
                log(f'  [HEBBIAN] penalty: -{HEBBIAN_PENALTY_AMOUNT} confidence (low WR history)')
                return ('WARN', f'hebbian penalty: est WR={wr_pct:.0f}% (n={n})', HEBBIAN_PENALTY_AMOUNT)

            # ── Exit-sl auto-reject (regardless of WR) ───────────────────
            if is_token_specific and exit_quality:
                eq = exit_quality
                if eq['sl_n'] >= HEBBIAN_EXIT_SL_AUTO_REJECT_MIN_N and eq['ratio'] < HEBBIAN_EXIT_SL_AUTO_REJECT_RATIO:
                    log(f'  [HEBBIAN-GATE] AUTO-REJECT: exit_sl dominant (ratio={eq["ratio"]:.2f}, sl_n={eq["sl_n"]})')
                    _log_auto_decision(token, source, direction, 'AUTO-REJECT', wr_est, n, exit_boost + combo_boost + token_wr_boost)
                    return ('SKIP', f'hebbian auto-reject: SL dominant (ratio={eq["ratio"]:.2f})', 0)

            # ── Autonomous gate — tiered min-n ────────────────────────────────
            if HEBBIAN_GATE_ENABLED and is_token_specific:
                total_conf_adj = exit_boost + combo_boost + token_wr_boost

                # Path A: tiered min-n
                is_high_conf = (exit_quality and exit_quality['ratio'] > HEBBIAN_HIGH_CONF_EXIT_RATIO and exit_quality['profit_n'] >= 3)
                min_n = HEBBIAN_AUTO_MIN_N_HIGH_CONF if is_high_conf else HEBBIAN_AUTO_MIN_N
                if n >= min_n:
                    if wr_est >= HEBBIAN_AUTO_APPROVE_WR and total_conf_adj >= 0:
                        log(f'  [HEBBIAN-GATE] AUTO-APPROVE (n-based): WR={wr_pct:.0f}% n={n} (min={min_n}) exit={exit_boost} combo={combo_boost} token={token_wr_boost}')
                        _log_auto_decision(token, source, direction, 'AUTO-APPROVE', wr_est, n, total_conf_adj)
                        return ('GO', f'hebbian auto-approve: WR={wr_pct:.0f}% (n={n})', total_conf_adj)
                    if wr_est <= HEBBIAN_AUTO_REJECT_WR and exit_boost <= 0:
                        log(f'  [HEBBIAN-GATE] AUTO-REJECT (n-based): WR={wr_pct:.0f}% n={n} (min={min_n}) exit={exit_boost} combo={combo_boost} token={token_wr_boost}')
                        _log_auto_decision(token, source, direction, 'AUTO-REJECT', wr_est, n, total_conf_adj)
                        return ('SKIP', f'hebbian auto-reject: WR={wr_pct:.0f}% (n={n})', 0)

                # ponytail: composite scoring removed — it bypassed HEBBIAN_AUTO_MIN_N,
                # rubber-stamping n=1-2 trades. Path A (n-based) enforces min_n=5.
                if total_conf_adj != 0:
                    log(f'  [HEBBIAN-GATE] uncertain: WR={wr_pct:.0f}% → adj={total_conf_adj}, escalate to LLM')

    # ── Correlation engine: pump chain suggestions ──────────────────────
    # When a token fires, check if correlated tokens tend to follow.
    # Logs chain suggestions for visibility. Does NOT block trades —
    # chain data is advisory only until we have enough volume to trust.
    try:
        from correlation_engine import CorrelationEngine
        _eng = CorrelationEngine()
        _chains = _eng.next_tokens(token, k=3)
        if _chains:
            _best = _chains[0]
            if _best['lift'] > 1.3 and _best['confidence'] > 0.55:
                log(f'  [CORRELATION] {token} → {_best["token_b"]} tends to follow '
                    f'(wr={_best["win_rate"]:.0%}, lift={_best["lift"]:.1f}x, n={_best["co_fires"]})')
                # Log all chain suggestions for downstream use
                for _c in _chains:
                    if _c['co_fires'] >= 3:
                        log(f'  [CORRELATION]   chain: {token} → {_c["token_b"]} '
                            f'wr={_c["win_rate"]:.0%} lift={_c["lift"]:.1f}x n={_c["co_fires"]}')
    except Exception as _corr_err:
        pass  # fail-open, never block trade

    # Still ambiguous → LLM (soft advisory or hard block)
    # FAIL-OPEN: skip LLM when hebbian data is too thin (< min_n trades)
    # LLM shouldn't hard-block on n=1-2 — not enough data to judge
    heb_n = heb[1] if heb and len(heb) > 1 else 0
    if heb_n > 0 and heb_n < HEBBIAN_AUTO_MIN_N:
        log(f'  [CTX-GATE] {token}: skip LLM — hebbian n={heb_n} < {HEBBIAN_AUTO_MIN_N} (insufficient data, fail-open)')
        return ('GO', None, 0)
    # FAIL-OPEN: skip LLM when exit_quality shows profit dominance
    # If exit_profit >> exit_sl, the signal has proven edge — LLM shouldn't override
    if heb and len(heb) > 4:
        _exit_quality = heb[4]
        if _exit_quality and _exit_quality.get('profit_n', 0) > 0 and _exit_quality.get('sl_n', 0) == 0:
            log(f'  [CTX-GATE] {token}: skip LLM — exit_quality profit dominant (profit={_exit_quality["profit_n"]}, sl={_exit_quality["sl_n"]})')
            return ('GO', None, 0)
    # SHADOW (CEO 2026-10-27 item 4): compute deterministic verdict BESIDE the
    # LLM. In shadow mode (CONTEXT_GATE_RULES_SHADOW=True) this returns None and
    # changes nothing — the LLM still decides, and we record agreement below.
    # In ENFORCEMENT mode (CONTEXT_GATE_RULES_SHADOW=False, CEO sign-off only)
    # it returns the (verdict, reason) tuple and the LLM is BYPASSED entirely.
    # FIX 2026-10-30: rule_based_context_gate returns STRING on most AMBIGUOUS
    # paths (same class as F3-1, cf. llm_context_gate:1599 guard) — unguarded
    # ctx.get('market') here raised AttributeError and killed the whole decider
    # run mid-loop 16x on Oct 29 14:34-16:03 (remaining signals unprocessed).
    # Also format continuum as str: _ctx_rules_shadow:1809 bear check needs
    # isinstance(_cont_str, str) + 'BEAR' — the raw dict made that rule dead.
    _ctx_mkt = ctx.get('market') if isinstance(ctx, dict) else {}
    _pc = _ctx_mkt.get('btc_continuum') if isinstance(_ctx_mkt, dict) else None
    _shadow_rules = ctx_gate_rules_shadow_call(
        token, direction, source, ctx,
        rsi=_ctx_gate_get_rsi(token), heb=heb,
        _cont_str=(f"{_pc.get('phase', '?')}+{_pc.get('linreg', '?')}+{_pc.get('ema', '?')}"
                   if isinstance(_pc, dict) else ''))

    if _shadow_rules is not None:
        # ENFORCEMENT MODE — rules decide, LLM subprocess never runs.
        # (Non-None only when CONTEXT_GATE_RULES_SHADOW=False; in shadow the
        # wrapper returns None, so this branch is unreachable while shadowed.)
        verdict, reason = _shadow_rules
        log(f'  [CTX-RULES-ENFORCE] {token} {direction}: {verdict} — {reason}')
    else:
        # SHADOW MODE — LLM decides; pair its verdict with the rules verdict
        # for the agreement measurement that drives the enforce/relax/reject call.
        verdict, reason = llm_context_gate(token, direction, source, sig, ctx, setup=setup, heb=heb)
        if CONTEXT_GATE_RULES_SHADOW:
            # reason carries the LLM_FAIL_OPEN sentinel when the LLM errored —
            # agree=NULL for those rows so an outage can't skew the ratio.
            _ctx_rules_shadow_agree(token, direction, source, verdict, reason)

    if verdict == 'WARN':
        log(f'  [CTX-GATE] {token}: LLM WARN → confidence penalty -{LLM_CONFIDENCE_PENALTY}')
        return ('WARN', f'LLM advisory: {LLM_CONFIDENCE_PENALTY} confidence penalty', LLM_CONFIDENCE_PENALTY)
    if verdict == 'NAY':
        log(f'  [CTX-GATE] {token}: LLM NAY → BLOCKED: {reason or "setup is actively harmful"}')
        return ('SKIP', f'LLM rejected: {reason or "setup is actively harmful"}', 0)
    # FLIP disabled 2026-08-01 — LLM FLIP was inverting 31% of trades to wrong direction
    if verdict == 'FLIP':
        log(f'  [CTX-GATE] {token}: LLM FLIP ignored (disabled) → treating as WARN')
        return ('WARN', f'LLM FLIP disabled: {reason or "setup uncertain"}', LLM_CONFIDENCE_PENALTY)
    return (verdict, reason, 0)


# ─── Trade Execution ──────────────────────────────────────────────

def _is_bypass_admitted_single_type(source):
    """True when `source` is a SINGLE signal type that reached admission ONLY
    through STANDALONE_BYPASS membership (the bypass path), i.e. NOT through
    multi-source confluence.

    Two DIFFERENT normalizations, each copied from signal_compactor so this
    agrees with the approval layer exactly (audit MINOR 2026-11-04):
      * the UNIQUENESS COUNT uses signal_compactor._signal_type_key semantics
        (signal_compactor.py:2915-2943): keep the +/- suffix, strip '-broken',
        collapse rs-[sr] -> rs, then strip ALL trailing digits. Getting this
        wrong would make 'volume-buildup+,volume-buildup' (2 types to the
        compactor = confluence, never blockable) read as a single-type bypass
        here and wrongly block a confluence LONG.
      * the MEMBERSHIP test uses the compactor's bypass test (confluence gate
        signal_compactor.py:3675/3680): part.rstrip('+-') or the digit-stripped
        bare form is in STANDALONE_BYPASS_SIGNALS (whole-source variants too).
    Returns False on any problem (fail-open: a broken source string must never
    be able to block a fill by accident).
    """
    try:
        import re as _re
        from hermes_constants import STANDALONE_BYPASS_SIGNALS
        parts = [p.strip() for p in (source or '').split(',') if p.strip()]
        if not parts:
            return False

        def _type_key(part):
            # verbatim mirror of signal_compactor._signal_type_key
            p = _re.sub(r'-broken$', '', part)
            p = _re.sub(r'^rs-[sr]', 'rs', p)
            return _re.sub(r'\d+$', '', p) or p

        if len({_type_key(p) for p in parts}) != 1:
            return False          # 2+ unique types = confluence path, never blocked
        _bypass = set(STANDALONE_BYPASS_SIGNALS)
        # whole-source forms (compactor conditions 1/3) — identical to the
        # part-level test for a single-part source, needed only for multi-part
        # same-type sources
        _whole_stripped = (source or '').rstrip('+-')
        if _whole_stripped in _bypass or _re.sub(r'\d+$', '', _whole_stripped) in _bypass:
            return True
        for _p in parts:
            _stripped = _p.rstrip('+-')
            if _stripped in _bypass or _re.sub(r'\d+$', '', _stripped) in _bypass:
                return True
        return False
    except Exception:
        return False


def _long_bypass_short_bias_block(token, direction, source):
    """LONG-BYPASS-SHORT-BIAS-BLOCK (CEO SHIP-LIVE 2026-11-04, consult 20261104,
    T speed override; registry long-bypass-regime-shadow superseded to LIVE).

    Returns True when this fill must be BLOCKED: a LONG admitted through the
    STANDALONE_BYPASS single-source path landing on a coin whose 4h regime is
    SHORT_BIAS (worst cell 94T -$0.65/14d).

    SCOPE (deliberate): the BYPASS PATH ONLY. Multi-source confluence LONGs in
    SHORT_BIAS are NOT affected (unique_signal_types >= 2 never matches), and
    no SHORT is ever affected. Flag polarity: True = block live; False = revert
    to no block (LONG_BIAS_BYPASS_SHORT_BIAS_BLOCK_ENABLED).

    Regime read = the established fresh signal_compactor.get_regime_4h()
    (PG momentum_cache.regime_4h) — the same read fix-round-2 used; it never
    raises (falls back to NEUTRAL), so a missing row can only ever let the
    trade through, never falsely block it.
    """
    try:
        if (direction or '').strip().upper() != 'LONG':
            return False
        from hermes_constants import LONG_BIAS_BYPASS_SHORT_BIAS_BLOCK_ENABLED
        if not LONG_BIAS_BYPASS_SHORT_BIAS_BLOCK_ENABLED:
            return False
        if not _is_bypass_admitted_single_type(source):
            return False          # confluence LONG (or SHORT) — untouched by design
        from signal_compactor import get_regime_4h as _lb_g4
        _lb_regime, _lb_conf = _lb_g4(token)
        if _lb_regime != 'SHORT_BIAS':
            return False
        log(f'  🚫 [LONG-BYPASS-SHORT-BIAS-BLOCK] {token} {direction} BLOCKED — '
            f'bypass-admitted single source (src={source}) in SHORT_BIAS '
            f'regime_4h={_lb_regime} conf={_lb_conf} '
            f'(LONG_BIAS_BYPASS_SHORT_BIAS_BLOCK_ENABLED=True; multi-source '
            f'confluence LONGs and all SHORTs unaffected)')
        return True
    except Exception as _lb_e:
        # Fail-open on infrastructure error (same convention as the EXEC-MAXXED
        # backstop): a missing constant/import must never take trading down.
        try:
            log(f'  [LONG-BYPASS-SHORT-BIAS-BLOCK] check error {token}: '
                f'{type(_lb_e).__name__}: {_lb_e}')
        except Exception:
            pass
        return False


# ── [MAKER-SHORT] log identity (CEO verdict 20261208T162241Z, read 12-12) ──
# One line per (token, direction, outcome, limit px) per process — same
# module-set dedup pattern as tpsl_utils._STOP_TIGHTEN_LOGGED (resets each
# pipeline respawn, so the bound is execution cadence). Logging never raises
# and never changes an execution decision.
_MAKER_SHORT_LOGGED = set()


def _maker_short_line(msg):
    """Log one '  [MAKER-SHORT] {msg}' line per unique msg per process."""
    try:
        if msg not in _MAKER_SHORT_LOGGED:
            _MAKER_SHORT_LOGGED.add(msg)
            log(f'  [MAKER-SHORT] {msg}')
    except Exception:
        pass


def _maker_short_limit_px(direction, price, source=''):
    """CEO GO 20261208T162241Z: SHORT-only maker (ALO) entry.

    Returns the ALO sell-limit price = price * (1 + MAKER_SHORT_OFFSET_PCT)
    (0.05% ABOVE mark — a better-than-market SELL never crosses, so post-only
    cannot become a taker fill), or None = plain taker path (byte-identical
    baseline): flag off, LONG (unconditional taker — the LONG-only maker
    variant was rejected), linreg-fade (owns its own 0.10% maker path), or
    any import failure.
    """
    try:
        from hermes_constants import (MAKER_SHORT_ENTRY_ENABLED,
                                      MAKER_SHORT_OFFSET_PCT)
        if not MAKER_SHORT_ENTRY_ENABLED:
            return None
        if str(direction).upper() != 'SHORT':
            return None
        if 'linreg-fade' in (source or '') or 'linreg_fade' in (source or ''):
            return None
        return price * (1 + MAKER_SHORT_OFFSET_PCT)
    except Exception:
        return None


def _is_orphan_position(has_hl_position, has_open_db_row):
    """True when an HL position exists with no open trades row (kill-gap orphan).

    Pure predicate for the TimeoutExpired recovery path: brain.py SIGKILLed by
    subprocess.run(timeout=...) after the HL fill but before the trades INSERT
    committed — the in-brain rollback (brain.py:1122-1171) never runs.
    """
    return bool(has_hl_position) and not bool(has_open_db_row)


def execute_trade(token, direction, price, confidence, source,
                  signal_type=None,  # actual signal_type from DB (not merged source tags)
                  leverage=10, paper=False, sl_pct=0.02,
                  trailing_activation=TRAILING_ACTIVATION_PCT, trailing_distance=TRAILING_DISTANCE_PCT,
                  trailing_phase2_dist=None,
                  experiment=None, variant_id=None, test_name=None,
                  live_trading=False, flipped=False, regime=None,
                  # ── Signal indicator fields (from hotset at entry) ──
                  signal_z_score=None, signal_rsi_14=None,
                  signal_macd_hist=None, signal_momentum_state=None,
                  signal_z_score_tier=None, signal_decision=None,
                  test_sl_variant=None, test_timing_variant=None,
                  test_trailing_variant=None,
                  signal_metadata=None,  # JSON dict of all signal values for future-proof capture
                  vol_regime=None):  # signal-time volatility regime (winner-cell match basis)
    """Execute a trade via brain.py. Returns (success, trade_id_or_msg)."""
    # CONF-CALIB 2026-10-15 brain_auditor: confidence stacks past 100 via
    # hebbian+sentiment+hot+rr boosts (7d: 42/195 trades, pump-chain avg 188,
    # MNT 162.9). Sizing doesn't scale, but conf>100 breaks calibration
    # analytics and MIN_EXEC_CONFIDENCE comparisons are meaningless above 100.
    # Single choke point — all execute_trade callers route here.
    try:
        confidence = max(min(float(confidence or 0), 100.0), 0.0)
    except (TypeError, ValueError):
        confidence = 0.0
    cmd_side = direction.lower()  # long or short

    # ── MAXXED volatility backstop at execution time (2026-10-12, T directive) ──
    # Last line of defense: a signal that slipped past approval-time MAXXED block
    # (signal_compactor) is stopped here before brain.py. ATR% >= MAXXED_ATR_PCT_THRESH
    # (4.0) = "maxxed out" — verified bad BOTH directions (regime-recalibration backtest
    # 2026-10-12, CEO-independent-repro confirmed: LONG 44.4% WR, SHORT 24.0% WR).
    # COMPLEMENTARY tier — classify_volatility() still returns EXTREME, so all existing
    # EXTREME restrictions keep firing; this only ADDS a stricter block. Revert: flag off.
    try:
        from hermes_constants import MAXXED_BLOCK_ENABLED, MAXXED_REGIME_LOG, MAXXED_ATR_PCT_THRESH
        if MAXXED_BLOCK_ENABLED or MAXXED_REGIME_LOG:
            from volatility_gate_v2 import get_atr_pct as _mx_get_atr, is_maxxed as _mx_is_maxxed
            _mx_atr = _mx_get_atr(token)
            if _mx_is_maxxed(_mx_atr):
                if MAXXED_REGIME_LOG:
                    log(f'  🔥 [EXEC-MAXXED] {token} {direction}: ATR%={_mx_atr:.2f} >= maxxed tier')
                # ── item 4: MAXXED-SHORT-EXEMPT-SHADOW (CEO consult 20261103T064755Z) ──
                # Exec-time mirror of the approval-layer hook (signal_compactor
                # MAXXED site): SHORT + bear structure → log the counterfactual
                # ONLY; block/return stays.
                # polarity: ENFORCE=False => log-only shadow (zero behavior change);
                # True => skip the block for this cohort (NOT shipped — bar first:
                # registry maxxed-short-exempt-shadow, n>=20 token-days, deadline
                # 2026-11-17). Bear read = signal_compactor.get_regime_4h (PG
                # momentum_cache — same established read as item 2/A1; lazy import
                # precedent decider_run.py:502). Inner try/except: a missing
                # constant or import failure must NEVER skip this block (bug_hunter
                # MED class) — _mxs_exempt stays False = block proceeds.
                _mxs_exempt = False
                if direction.upper() == 'SHORT':
                    try:
                        from hermes_constants import (MAXXED_SHORT_EXEMPT_SHADOW,
                                                      MAXXED_SHORT_EXEMPT_ENFORCE)
                        if MAXXED_SHORT_EXEMPT_SHADOW or MAXXED_SHORT_EXEMPT_ENFORCE:
                            from signal_compactor import get_regime_4h as _mxs_g4
                            _mxs_r4h, _ = _mxs_g4(token)
                            if _mxs_r4h in ('SHORT_BIAS', 'BEAR'):
                                if MAXXED_SHORT_EXEMPT_ENFORCE:
                                    _mxs_exempt = True  # not shipped (ENFORCE=False today)
                                    log(f'  ✅ [MAXXED-SHORT-EXEMPT] {token} {direction}: exec maxxed exempt — {_mxs_r4h} bear structure (ATR%={_mx_atr:.2f})')
                                elif MAXXED_SHORT_EXEMPT_SHADOW:
                                    log(f'  👁️ [MAXXED-SHORT-EXEMPT-SHADOW] {token} {direction} WOULD-PASS — ATR%={_mx_atr:.2f} >= {MAXXED_ATR_PCT_THRESH} maxxed tier, regime_4h={_mxs_r4h} (block stays, ENFORCE=False)')
                    except Exception:
                        pass  # shadow must never alter the block
                if MAXXED_BLOCK_ENABLED and not _mxs_exempt:
                    log(f'  🚫 [EXEC-MAXXED-BLOCK] {token} {direction} BLOCKED — ATR% {_mx_atr:.2f} >= {MAXXED_ATR_PCT_THRESH} (maxxed-out vol, bad both directions)')
                    return False, f'MAXXED vol: ATR% {_mx_atr:.2f} >= maxxed threshold (exec backstop)'
    except Exception:
        pass  # non-fatal — fail-open on MAXXED check

    # ── LONG-BYPASS-SHORT-BIAS-BLOCK (CEO SHIP-LIVE 2026-11-04, consult 20261104) ──
    # Exec-time admission point — execute_trade is the single choke point for
    # DECIDER fills (one call site, run() loop), so the block is reachable for
    # the actual fills; the one other opening path (process_delayed_entries,
    # which shells out to brain.py directly) carries its own copy of this block
    # at decider_run.py:927. It blocks ONLY a LONG that was admitted by the
    # STANDALONE_BYPASS single-source path while the coin's 4h regime is
    # SHORT_BIAS (worst cell 94T -$0.65/14d). Multi-source confluence LONGs in
    # SHORT_BIAS and every SHORT are untouched by design.
    # POLARITY: LONG_BIAS_BYPASS_SHORT_BIAS_BLOCK_ENABLED True = block (live
    #   2026-11-04, CEO T-override) / False = REVERT (no block).
    # Log tag: [LONG-BYPASS-SHORT-BIAS-BLOCK] (token + regime). Fail-open on
    #   infrastructure error — same convention as the MAXXED backstop above.
    if _long_bypass_short_bias_block(token, direction, source):
        return False, 'LONG bypass blocked in SHORT_BIAS (LONG_BIAS_BYPASS_SHORT_BIAS_BLOCK_ENABLED)'

    # ── RSI Floor/Ceiling at Execution Time ────────────────────────────────────
    # FIX: RSI floor only checked at compaction time (hours earlier). By execution
    # time, RSI may have dropped into danger zone. Check NOW at execution time.
    # CASHCAT教训: RSI 15.5 and 33.4 at entry → -6.4% loss (price bounced from oversold)
    try:
        from hermes_constants import SHORT_RSI_FLOOR, SHORT_RSI_HARD_FLOOR, SHORT_RSI_CEILING, SHORT_RSI_HARD_CEILING, LONG_RSI_FLOOR, LONG_RSI_CEILING, VOLUME_BREAKOUT_LONG_RSI_CEILING
        # FIX 2026-10-04: consolidated RSI to rsi_utils for consistent methodology
        # FIX 2026-10-04 (bug_hunter): max_age_s=900 restores the pre-refactor
        # staleness fail-closed — rsi_utils otherwise returns an RSI computed
        # from arbitrarily old candles (HYPER SHORT lesson: 900s threshold).
        from rsi_utils import compute_rsi
        _exec_rsi = compute_rsi(token, tf='5m', max_age_s=900)
        # FIX 2026-10-06: fall back to 1m RSI when 5m candles are stale.
        # 5m candles age faster than 1m (fewer updates per token in seeder cycle).
        # BABY: 5m=1015s stale, 1m=775s fresh — 1m fallback unblocks execution.
        if _exec_rsi is None:
            _exec_rsi = compute_rsi(token, tf='1m', max_age_s=900)
            if _exec_rsi is not None:
                log(f'  ℹ️ [EXEC-RSI] {token}: 5m stale, using 1m fallback RSI={_exec_rsi:.1f}')
        # FIX 2026-10-05 CEO: fail-closed — missing exec RSI must not skip SHORT hard floor.
        # Wrapping everything in `if _exec_rsi is not None` let oversold SHORTs through when 5m data stale/absent.
        if _exec_rsi is None and direction.upper() == 'SHORT':
            log(f'  🚫 [EXEC-RSI-HARD-FLOOR] {token} SHORT BLOCKED — exec RSI unavailable (fail-closed, SHORT_RSI_HARD_FLOOR)')
            return False, 'RSI hard floor: exec RSI unavailable for SHORT (fail-closed)'
        if _exec_rsi is not None:
            # volume-breakout-long+ rides momentum — use higher ceiling (RSI>70 is its best band)
            _long_ceiling = VOLUME_BREAKOUT_LONG_RSI_CEILING if 'volume-breakout' in (source or '') else LONG_RSI_CEILING
            # HARD FLOOR — knife (< OVERSOLD_SHORT_RSI_MAX) dead on every path (BANANA lesson);
            # [35, floor) gets the BTC-bear structure exemption. CEO UNCLOG flip #1 — consult
            # 20261022T144234Z, T directive 2026-10-22 14:39 UTC: mirrors the compactor bear
            # override (linreg LEAN_BEAR/BEAR, age<600s). This layer previously said
            # "no bearish override" and rejected whatever the compactor's own override let
            # through — the approval→exec contradiction (morning rec #3) that killed YGG
            # (detect 23.5 / live 49.5) and every dump-window short.
            from hermes_constants import SHORT_RSI_HARD_FLOOR_PUMP_CHAIN, OVERSOLD_SHORT_RSI_MAX, SHORT_RSI_HARD_FLOOR_JUP_YOLO
            # CEO 2026-10-30 Option D: exec-time mirror of the approval carve-out —
            # without this, compactor approves (floor 35) and exec rejects (floor 45)
            # → the exact approval→exec zombie D exists to prevent.
            from directional_block import is_giant_source
            if 'pump-chain' in (source or ''):
                _exec_hard_floor = SHORT_RSI_HARD_FLOOR_PUMP_CHAIN
            elif is_giant_source(source):
                _exec_hard_floor = SHORT_RSI_HARD_FLOOR_JUP_YOLO
            else:
                _exec_hard_floor = SHORT_RSI_HARD_FLOOR
            _exec_bear_cache = {}
            def _exec_bear_ok():
                if 'v' not in _exec_bear_cache:
                    _exec_bear_cache['v'] = _short_rsi_floor_bear_exempt()
                return _exec_bear_cache['v']
            if direction.upper() == 'SHORT' and _exec_hard_floor > 0 and _exec_rsi < _exec_hard_floor:
                if _exec_rsi < OVERSOLD_SHORT_RSI_MAX:
                    log(f'  🚫 [EXEC-RSI-HARD-FLOOR] {token} SHORT BLOCKED — RSI {_exec_rsi:.1f} < {OVERSOLD_SHORT_RSI_MAX} (knife — BANANA lesson, no bearish override ever)')
                    return False, f'RSI knife floor: {_exec_rsi:.1f} < {OVERSOLD_SHORT_RSI_MAX}'
                if not _exec_bear_ok():
                    log(f'  🚫 [EXEC-RSI-HARD-FLOOR] {token} SHORT BLOCKED — RSI {_exec_rsi:.1f} < {_exec_hard_floor} at execution time (extreme oversold — no bearish override)')
                    return False, f'RSI hard floor: {_exec_rsi:.1f} < {_exec_hard_floor}'
                log(f'  ✅ [EXEC-RSI-FLOOR-BEAR] {token} {source}: RSI {_exec_rsi:.1f} < {_exec_hard_floor} allowed at execution — BTC bearish structure (oversold = continuation)')
            # BUGFIX brain_auditor 2026-10-13: detect-RSI hard-floor for STANDALONE_BYPASS path.
            # Context gate (non-bypass) blocks when EITHER live OR detect RSI < floor. Bypass
            # signals skip the context gate, so a signal fired in oversold (meta RSI < floor)
            # that bounced above floor by exec entered short-into-bounce. ICP@35.3, ADA@38.9,
            # BLUR@39.3 meta — live RSI recovered >=40 at exec, all losers/flat 2026-10-13.
            # 14d hole cohort: 8T 2W +$0.08 winners vs 6L -$0.54 losers = net -$0.46.
            _detect_floor_rsi = signal_rsi_14
            if _detect_floor_rsi is None:
                try:
                    _sm_floor = signal_metadata
                    if isinstance(_sm_floor, str):
                        _sm_floor = json.loads(_sm_floor)
                    if isinstance(_sm_floor, dict):
                        _detect_floor_rsi = _sm_floor.get('rsi_14') or _sm_floor.get('rsi')
                except Exception:
                    _detect_floor_rsi = None
            try:
                _detect_floor_rsi = float(_detect_floor_rsi) if _detect_floor_rsi is not None else None
            except (TypeError, ValueError):
                _detect_floor_rsi = None
            if (direction.upper() == 'SHORT' and _exec_hard_floor > 0
                    and _detect_floor_rsi is not None and _detect_floor_rsi < _exec_hard_floor):
                # CEO UNCLOG flip #1: knife dead / bear-exempt band, same as live floor above.
                if _detect_floor_rsi < OVERSOLD_SHORT_RSI_MAX:
                    log(f'  🚫 [EXEC-RSI-DETECT-FLOOR] {token} SHORT BLOCKED — detect RSI {_detect_floor_rsi:.1f} < {OVERSOLD_SHORT_RSI_MAX} (knife — fired in deep oversold, no bearish override ever)')
                    return False, f'RSI knife floor (detect): {_detect_floor_rsi:.1f} < {OVERSOLD_SHORT_RSI_MAX}'
                if not _exec_bear_ok():
                    log(f'  🚫 [EXEC-RSI-DETECT-FLOOR] {token} SHORT BLOCKED — detect RSI {_detect_floor_rsi:.1f} < {_exec_hard_floor} (signal fired in oversold; live recovered to {_exec_rsi:.1f})')
                    return False, f'RSI hard floor (detect): {_detect_floor_rsi:.1f} < {_exec_hard_floor}'
                log(f'  ✅ [EXEC-RSI-FLOOR-BEAR] {token} {source}: detect RSI {_detect_floor_rsi:.1f} < {_exec_hard_floor} allowed at execution — BTC bearish structure (oversold = continuation; live={_exec_rsi:.1f})')
            # 2026-10-06 brain_auditor: removed c4097276 exec bear override on SHORT_RSI_FLOOR.
            # Standing decision: exec RSI>=45 all paths; HARD_FLOOR=45 (aligned 2026-10-07) no override.
            # 7d SHORT meta RSI<40: 13T 31%WR -$0.77; pump-chain- RSI<40: 3T 0%WR -$0.38.
            # Live-signal winner impact: 0 — the 4 RSI<40 winners were accel-300-/mtf-regime-trend- (disabled/killed).
            # pump-chain SHORT gets lower floor (40 vs 45) — own-conclusions 2026-10-12.
            from hermes_constants import SHORT_RSI_FLOOR_PUMP_CHAIN, SHORT_RSI_FLOOR_JUP_YOLO
            from directional_block import is_giant_source
            # CEO verdict 2026-10-31: giant soft-floor branch at exec time —
            # without it, compactor approves (35) and exec re-kills (45) =
            # the approval→exec contradiction Option D exists to prevent.
            if 'pump-chain' in (source or ''):
                _exec_soft_floor = SHORT_RSI_FLOOR_PUMP_CHAIN
            elif is_giant_source(source):
                _exec_soft_floor = SHORT_RSI_FLOOR_JUP_YOLO
            else:
                _exec_soft_floor = SHORT_RSI_FLOOR
            if direction.upper() == 'SHORT' and _exec_soft_floor > 0 and _exec_rsi < _exec_soft_floor:
                # CEO UNCLOG flip #1: knife dead / bear-exempt band — with soft==hard==45 this
                # block would otherwise instantly re-kill what the hard-floor exemption passed.
                if _exec_rsi < OVERSOLD_SHORT_RSI_MAX:
                    log(f'  🚫 [EXEC-RSI-FLOOR] {token} SHORT BLOCKED — RSI {_exec_rsi:.1f} < {OVERSOLD_SHORT_RSI_MAX} (knife — BANANA lesson, no bearish override ever)')
                    return False, f'RSI knife floor: {_exec_rsi:.1f} < {OVERSOLD_SHORT_RSI_MAX}'
                if not _exec_bear_ok():
                    log(f'  🚫 [EXEC-RSI-FLOOR] {token} SHORT BLOCKED — RSI {_exec_rsi:.1f} < {_exec_soft_floor} at execution time (oversold — standing decision: no bearish override)')
                    return False, f'RSI floor: {_exec_rsi:.1f} < {_exec_soft_floor}'
                log(f'  ✅ [EXEC-RSI-FLOOR-BEAR] {token} {source}: RSI {_exec_rsi:.1f} < {_exec_soft_floor} allowed at execution (soft floor) — BTC bearish structure')
            if direction.upper() == 'LONG' and LONG_RSI_FLOOR > 0 and _exec_rsi < LONG_RSI_FLOOR:
                if not _fade_exempt_allowed('EXEC-RSI-LONG-FLOOR', token, direction,
                                            extra=' [enforce: HALF-SIZE per FADE_EXEMPT_KNIFE_SIZE_MULT]'):
                    log(f'  🚫 [EXEC-RSI-FLOOR] {token} LONG BLOCKED — RSI {_exec_rsi:.1f} < {LONG_RSI_FLOOR} at execution time')
                    return False, f'RSI floor: {_exec_rsi:.1f} < {LONG_RSI_FLOOR}'
            # brain_auditor 2026-10-16: SHORT mid-band death band 45-55 — mirror of LONG_MIDBAND.
            # Non-pump-chain 14d 9T 0W -$0.89; 7d 8T 0W -$0.76; 48h 0W (watchdog pattern alert).
            # pump-chain exempt: 14d 16T 4W +$0.42 (only profitable pocket in band).
            # Meta-first (backtest basis, DRIFT-E-safe), live fallback — same as LONG midband fix.
            from hermes_constants import SHORT_MIDBAND_BLOCK_ENABLED, SHORT_MIDBAND_RSI_MIN, SHORT_MIDBAND_RSI_MAX
            if SHORT_MIDBAND_BLOCK_ENABLED and direction.upper() == 'SHORT' and 'pump-chain' not in (source or ''):
                _smb_rsi = _detect_floor_rsi if _detect_floor_rsi is not None else _exec_rsi
                if _smb_rsi is not None and SHORT_MIDBAND_RSI_MIN <= float(_smb_rsi) <= SHORT_MIDBAND_RSI_MAX:
                    log(f'  🚫 [SHORT-MIDBAND] {token} SHORT BLOCKED — RSI {float(_smb_rsi):.1f} in {SHORT_MIDBAND_RSI_MIN}-{SHORT_MIDBAND_RSI_MAX} death band (non-pump-chain; 14d 9T 0W -$0.89)')
                    return False, f'SHORT mid-band death band: {float(_smb_rsi):.1f} in {SHORT_MIDBAND_RSI_MIN}-{SHORT_MIDBAND_RSI_MAX}'
            # CEO Fix5 2026-10-02: RSI 65-75 bear-structure-gated exemption; RSI>75 always blocked.
            if direction.upper() == 'SHORT' and SHORT_RSI_CEILING > 0 and _exec_rsi > SHORT_RSI_CEILING:
                if SHORT_RSI_HARD_CEILING > 0 and _exec_rsi > SHORT_RSI_HARD_CEILING:
                    log(f'  🚫 [EXEC-RSI-CEILING] {token} SHORT BLOCKED — RSI {_exec_rsi:.1f} > {SHORT_RSI_HARD_CEILING} at execution time (hard ceiling — no bear exemption)')
                    return False, f'RSI hard ceiling: {_exec_rsi:.1f} > {SHORT_RSI_HARD_CEILING}'
                _exec_ceiling_bearish = False
                try:
                    import os as _ec_os
                    _ec_cont = sqlite3.connect(_ec_os.path.join(HERMES_DATA, 'continuum.db'), timeout=3)
                    try:
                        _ec_row = _ec_cont.execute(
                            "SELECT market_phase, linreg_direction, ema300_position FROM continuum_states "
                            "WHERE token='BTC' ORDER BY ts DESC LIMIT 1"
                        ).fetchone()
                    finally:
                        _ec_cont.close()
                    # FIX 2026-10-09 brain_auditor: OR→AND, mirrors signal_compactor.py fix.
                    # Sibling SHORT-NEUTRAL-BYPASS already AND (2026-09-24). Require full
                    # bear structure: phase AND linreg AND ema-below. LDO@70.19 wrong-side
                    # was the OR-logic false bypass.
                    if _ec_row and (_ec_row[1] in ('LEAN_BEAR', 'BEAR') and
                                    _ec_row[0] in ('DECLINING', 'STORMY') and
                                    _ec_row[2] == 'BELOW'):
                        _exec_ceiling_bearish = True
                except Exception:
                    pass
                if not _exec_ceiling_bearish:
                    log(f'  🚫 [EXEC-RSI-CEILING] {token} SHORT BLOCKED — RSI {_exec_rsi:.1f} > {SHORT_RSI_CEILING} at execution time (overbought — bounce risk)')
                    return False, f'RSI ceiling: {_exec_rsi:.1f} > {SHORT_RSI_CEILING}'
                log(f'  ✅ [EXEC-RSI-CEILING-OVERRIDE] {token} SHORT allowed — RSI {_exec_rsi:.1f} in 65-75 but BTC bearish (overbought pump = short)')
            if direction.upper() == 'LONG' and _exec_rsi > _long_ceiling:
                log(f'  🚫 [EXEC-RSI-CEILING] {token} LONG BLOCKED — RSI {_exec_rsi:.1f} > {_long_ceiling} at execution time (overbought — chasing)')
                return False, f'RSI ceiling: {_exec_rsi:.1f} > {_long_ceiling}'
            # BUGFIX brain_auditor 2026-10-14: detect-RSI ceiling for LONG — mirror of SHORT
            # detect-floor (2067-2070). Bypass signals (r2-trend-long4 etc.) skip the context
            # gate where detect-ceiling lives (1248-1250). SEI meta=84.21 entered with live=53.9
            # (DRIFT-E), hard_max_loss −0.23. Live-recovered-into-overbought = chasing.
            _detect_ceiling_rsi = signal_rsi_14
            if _detect_ceiling_rsi is None:
                try:
                    _sm_ceil = signal_metadata
                    if isinstance(_sm_ceil, str):
                        _sm_ceil = json.loads(_sm_ceil)
                    if isinstance(_sm_ceil, dict):
                        _detect_ceiling_rsi = _sm_ceil.get('rsi_14') or _sm_ceil.get('rsi')
                except Exception:
                    _detect_ceiling_rsi = None
            try:
                _detect_ceiling_rsi = float(_detect_ceiling_rsi) if _detect_ceiling_rsi is not None else None
            except (TypeError, ValueError):
                _detect_ceiling_rsi = None
            if (direction.upper() == 'LONG' and _long_ceiling > 0
                    and _detect_ceiling_rsi is not None and _detect_ceiling_rsi > _long_ceiling):
                log(f'  🚫 [EXEC-RSI-DETECT-CEILING] {token} LONG BLOCKED — detect RSI {_detect_ceiling_rsi:.1f} > {_long_ceiling} (signal fired overbought; live={_exec_rsi:.1f})')
                return False, f'RSI ceiling (detect): {_detect_ceiling_rsi:.1f} > {_long_ceiling}'
        else:
            # rsi_utils returned None — stale/insufficient data
            if direction.upper() == 'SHORT' and SHORT_RSI_HARD_FLOOR > 0:
                log(f'  🚫 [EXEC-RSI-HARD-FLOOR] {token} SHORT BLOCKED — candle data stale/insufficient — fail-closed')
                return False, 'RSI hard floor: stale candles — SHORT blocked (fail-closed)'
    except Exception as _rsi_exc:
        # FIX 2026-10-03: fail-closed for SHORT on any exception
        # Loss-prevention guardrail should never fail-open
        if direction.upper() == 'SHORT':
            log(f'  🚫 [EXEC-RSI-EXCEPTION] {token} SHORT BLOCKED — RSI check error: {type(_rsi_exc).__name__}: {_rsi_exc} — fail-closed')
            return False, f'RSI check exception: {type(_rsi_exc).__name__} — SHORT blocked (fail-closed)'
        # LONG can fail-open (not a loss-prevention guardrail)
        pass

    # ── Pump Mode ─────────────────────────────────────────────
    # Spike/pump trades: tight SL/TP, NO trailing. Enter fast, exit fast.
    is_pump = 'pump-' in (source or '')
    # ── Linreg Fade exit structure (V8 backtest — 2026-11-05) ──────────────
    # 'linreg-fade' mean-reversion entries must RIDE to the 8h universal
    # close: wide 6% SL/TP, trailing NEVER arms. Tight ATR stops (V2), the
    # production 2%+trailing defaults (V6), and wide-SL-with-trailing (V7)
    # all destroy the edge (WR 37-44% < breakeven); wide-SL/no-trail (V8)
    # preserves it (1m SHORT 53.9% WR +0.154%/trade). See
    # brain/linreg-fade-research.md. position_manager skips ATR updates
    # for this source so these levels stick.
    # dual-form match (bug_hunter #9): source 'linreg-fade' or signal_type 'linreg_fade'
    is_linreg_fade = ('linreg-fade' in (source or '') or 'linreg_fade' in (source or ''))

    # ── MAKER SHORT-only entry — CEO GO (consult 20261208T162241Z, ruling 2) ──
    # ENFORCE: SHORT enters ALO post-only at MAKER_SHORT_OFFSET_PCT (0.05%)
    # instead of taker Market. LONG stays taker UNCONDITIONALLY (LONG-only
    # variant rejected: fill 59.4%, fk 46%). linreg-fade keeps its own maker
    # path (0.10% offset) — _maker_short_limit_px excludes it, so nothing
    # changes there. False/None = byte-identical baseline taker path.
    is_maker_short = _maker_short_limit_px(direction, price, source) is not None

    # Default values for non-pump trades (avoid UnboundLocalError)
    sl = 0.0
    tp = 0.0
    sl_pct_val = 0.0
    tp_pct_val = 0.0

    if is_linreg_fade:
        from hermes_constants import (LINREG_FADE_SL_PCT, LINREG_FADE_TP_PCT,
                                      LINREG_FADE_TRAILING_ACTIVATION)
        sl_pct_val = LINREG_FADE_SL_PCT      # wide 6% — rarely hit within 8h
        tp_pct_val = LINREG_FADE_TP_PCT      # wide 6% — rare upside capture
        trailing_activation = LINREG_FADE_TRAILING_ACTIVATION  # 999% — never arms
        trailing_distance   = TRAILING_DISTANCE_PCT
        log(f'  [LINREG-FADE] {token} {direction} — wide SL={sl_pct_val*100:.1f}% TP={tp_pct_val*100:.1f}% trailing=NEVER (V8 exit structure → ride to 8h universal close)')
    elif is_pump:
        sl_pct_val = PUMP_SL_PCT    # 1.5% SL
        tp_pct_val = PUMP_TP_PCT    # 2.5% TP
        # FIX (2026-09-30): pump mode previously set trailing_activation=0 /
        # trailing_distance=0 ("NO trailing"), but a falsy-zero bug in brain.py
        # (`or None`) silently converted 0 → None → defaults (0.006/0.012), and
        # tpsl_utils + the RR engine both ignore per-trade trailing config anyway.
        # Net effect: pump trades HAVE been trailing at 1.2% — and it HELPS.
        # DOT +2.61% MFE locked +1.04%; BLUR +2.38% MFE locked +0.93%; all 5
        # "hard_sl" trail exits were profitable. Disabling trailing would turn
        # these into round-trip losses. We now set defaults EXPLICITLY so the
        # code is honest and the behavior is intentional.
        trailing_activation = TRAILING_ACTIVATION_PCT
        trailing_distance   = TRAILING_DISTANCE_PCT
        log(f'  [PUMP MODE] {token} {direction} — SL={PUMP_SL_PCT*100:.1f}% TP={PUMP_TP_PCT*100:.1f}% trailing={trailing_distance*100:.2f}% (explicit)')
    else:
        sl_pct_val = float(sl_pct)  # sl_pct is already a fraction (0.01 = 1%)

    # ── ATR SL/TP ─────────────────────────────────────────────
    # ATR-based SL/TP is handled by position_manager every 1 min.
    # Decider_run passes sl=0, tp=0 to defer to position_manager._collect_atr_updates().
    if is_linreg_fade:
        # V8 levels written at open; position_manager skips ATR updates for
        # 'linreg-fade' sources so these persist until TP/SL/8h close.
        # Precedence over pump: a fade-containing trade gets fade exits.
        from hermes_constants import (LINREG_FADE_SL_PCT, LINREG_FADE_TP_PCT)
        _live_price = get_current_price(token) or price
        price = _live_price
        if direction == 'LONG':
            sl = round(_live_price * (1 - LINREG_FADE_SL_PCT), 8)
            tp = round(_live_price * (1 + LINREG_FADE_TP_PCT), 8)
        else:
            sl = round(_live_price * (1 + LINREG_FADE_SL_PCT), 8)
            tp = round(_live_price * (1 - LINREG_FADE_TP_PCT), 8)
        log(f'  [LINREG-FADE] {token} {direction} — levels SL={sl:.6f} TP={tp:.6f} @live {_live_price:.6f} (6%/6%, no ATR, no trailing)')
    elif is_pump:
        # Pump mode: tight fixed SL/TP, NO trailing. Enter fast, exit fast.
        if direction == 'LONG':
            sl = round(price * (1 - PUMP_SL_PCT), 8)
            tp = round(price * (1 + PUMP_TP_PCT), 8)
        else:
            sl = round(price * (1 + PUMP_SL_PCT), 8)
            tp = round(price * (1 - PUMP_TP_PCT), 8)
    else:
        # Set initial SL/TP at trade open to eliminate the 60s zero-SL window.
        # Use CURRENT market price (not signal price) — signal may be stale.
        from hermes_constants import ATR_SL_MIN_INIT, ATR_TP_MIN
        _live_price = get_current_price(token) or price
        price = _live_price  # use live price for entry, not stale signal price
        # volume_breakout: use ATR-based SL from the start (not fixed 1.3%)
        _is_vol_breakout = 'volume-breakout' in (source or '')
        if _is_vol_breakout:
            try:
                from volatility_gate import get_atr_pct as _get_atr_pct
                from tpsl_utils import compute_atr_sl_pct, compute_atr_tp_pct
                _atr_pct = _get_atr_pct(token)
                if _atr_pct and _atr_pct > 0:
                    sl_pct_val = compute_atr_sl_pct(_atr_pct)
                    tp_pct_val = compute_atr_tp_pct(_atr_pct)
                    if direction == 'LONG':
                        sl = round(_live_price * (1 - sl_pct_val), 8)
                        tp = round(_live_price * (1 + tp_pct_val), 8)
                    else:
                        sl = round(_live_price * (1 + sl_pct_val), 8)
                        tp = round(_live_price * (1 - tp_pct_val), 8)
                    log(f'  [ATR-SL] {token} {direction} — SL={sl:.6f} ({sl_pct_val*100:.2f}%) TP={tp:.6f} ({tp_pct_val*100:.2f}%) ATR={_atr_pct:.2f}% [volume-breakout]')
                else:
                    # ATR unavailable, fall back to fixed
                    if direction == 'LONG':
                        sl = round(_live_price * (1 - ATR_SL_MIN_INIT), 8)
                        tp = round(_live_price * (1 + ATR_TP_MIN), 8)
                    else:
                        sl = round(_live_price * (1 + ATR_SL_MIN_INIT), 8)
                        tp = round(_live_price * (1 - ATR_TP_MIN), 8)
                    sl_pct_val = ATR_SL_MIN_INIT
                    tp_pct_val = ATR_TP_MIN
                    log(f'  [INIT-SL] {token} {direction} — SL={sl:.6f} ({ATR_SL_MIN_INIT*100:.1f}%) TP={tp:.6f} ({ATR_TP_MIN*100:.1f}%) [volume-breakout fallback, no ATR]')
            except Exception as _e:
                if direction == 'LONG':
                    sl = round(_live_price * (1 - ATR_SL_MIN_INIT), 8)
                    tp = round(_live_price * (1 + ATR_TP_MIN), 8)
                else:
                    sl = round(_live_price * (1 + ATR_SL_MIN_INIT), 8)
                    tp = round(_live_price * (1 - ATR_TP_MIN), 8)
                sl_pct_val = ATR_SL_MIN_INIT
                tp_pct_val = ATR_TP_MIN
                log(f'  [INIT-SL] {token} {direction} — SL={sl:.6f} ({ATR_SL_MIN_INIT*100:.1f}%) TP={tp:.6f} ({ATR_TP_MIN*100:.1f}%) [volume-breakout ATR error: {_e}]')
        else:
            if direction == 'LONG':
                sl = round(_live_price * (1 - ATR_SL_MIN_INIT), 8)
                tp = round(_live_price * (1 + ATR_TP_MIN), 8)
            else:
                sl = round(_live_price * (1 + ATR_SL_MIN_INIT), 8)
                tp = round(_live_price * (1 - ATR_TP_MIN), 8)
            sl_pct_val = ATR_SL_MIN_INIT
            tp_pct_val = ATR_TP_MIN
            log(f'  [INIT-SL] {token} {direction} — SL={sl:.6f} ({ATR_SL_MIN_INIT*100:.1f}%) TP={tp:.6f} ({ATR_TP_MIN*100:.1f}%) live_price={_live_price:.6f}')

    # Sanity check: SL must provide real protection (only when sl > 0)
    if sl > 0 and direction == 'LONG' and sl >= price:
        sl = price * 0.99
        log(f'  [WARN] SL sanity check triggered for LONG {token}, reset to 1%')
    elif direction == 'SHORT' and sl <= price:
        sl = price * 1.01
        log(f'  [WARN] SL sanity check triggered for SHORT {token}, reset to 1%')

    # ── STOP-TIGHTEN (exec-time node, Lane-2 rule) ────────────────────────────
    # Initial ATR SL placement at trade OPEN — clamp check runs here, at the
    # placement point, NOT at signal detection (price = live entry above).
    # ENFORCE=True since 2026-11-04 (CEO T-override, consult 20261104): the
    # helper returns the CLAMPED sl when the cap binds, and `sl` below is what
    # brain.py writes. ENFORCE=False => log-only, returns `sl` unchanged.
    # Fully guarded: a hook/logging failure can never break trade execution.
    if sl and sl > 0:
        try:
            from tpsl_utils import stop_tighten_sl as _st_hook
            sl, _st_payload = _st_hook(
                source, price, sl, current_sl=0.0, token=token,
                direction=direction, trade_id=None, site='decider_open')
        except Exception as _st_e:
            log(f'  [STOP-TIGHTEN-SHADOW] hook error {token}: {type(_st_e).__name__}: {_st_e}')

    # Build experiment JSON for brain.py
    import json as _json
    exp_json = None
    if experiment and variant_id and test_name:
        exp_json = _json.dumps({'experiment': experiment, 'variant_id': variant_id, 'test_name': test_name})

    # --paper when live_trading=False, --real when live_trading=True
    paper_flag = '--paper' if not live_trading else '--real'

    _base_size = _get_dynamic_position_size()
    _trade_size = _base_size * _get_favorite_size_mult(token, direction) * _get_amplitude_size_mult(token)
    # OFFENSE (CEO 20261029): winner-cell 1.25x on validated cells (HL_MIN floor below)
    # brain_auditor #205: pass signal-time vol_regime (not live reclass) so the
    # cell matches the basis it was validated on.
    _trade_size *= _get_winner_cell_size_mult(token, source, direction, regime=vol_regime)
    # FIX 2026-09-06: Cap at HL_MIN after multipliers — amplitude/fav mults can reduce below minimum
    _trade_size = max(_trade_size, HL_MIN_NOTIONAL_USDT)

    # ── SL Zone position sizing: reduce size when death zone ahead ────────────
    try:
        from sl_zones import zone_adjusted_size
        _zone_atr = 0
        try:
            import sqlite3 as _sqlite3_zone
            from paths import CANDLES_DB as _CANDLES_DB_ZONE
            _conn_zone_sz = _sqlite3_zone.connect(_CANDLES_DB_ZONE, timeout=5)
            try:
                _cur_zone_sz = _conn_zone_sz.cursor()
                _cur_zone_sz.execute("""
                    SELECT open, high, low, close FROM candles_1h
                    WHERE token = ? AND is_closed = 1
                    ORDER BY ts DESC LIMIT 20
                """, (token.upper(),))
                _atr_rows_zone = _cur_zone_sz.fetchall()
                _cur_zone_sz.close()
            finally:
                _conn_zone_sz.close()
            if len(_atr_rows_zone) >= 15:
                # FIX (2026-10-08, BUG-046): query returns DESC (newest first), but the
                # TR loop pairs rows[i] (candle H/L) with rows[i-1][3] (previous close).
                # Without reversing, rows[i] is the OLDER candle and rows[i-1] the NEWER
                # close — inverting the TR pairing. Reverse to ASC first, matching the
                # identical (already-correct) calc in position_manager.py ~2714.
                _atr_rows_zone.reverse()
                _trs_zone = []
                for i in range(1, len(_atr_rows_zone)):
                    _h, _l, _pc = _atr_rows_zone[i][1], _atr_rows_zone[i][2], _atr_rows_zone[i-1][3]
                    _trs_zone.append(max(_h - _l, abs(_h - _pc), abs(_l - _pc)))
                _zone_atr = sum(_trs_zone[-14:]) / 14
        except Exception as e:
            log(f"  ⚠️ [SL-ZONE-SIZE] Error for {token}: {e}", 'WARN')
        _zone_adjusted = zone_adjusted_size(_trade_size, token, direction, price, _zone_atr)
        if _zone_adjusted < _trade_size:
            log(f"  [SL-ZONE-SIZE] {token} {direction}: size reduced from {_trade_size:.2f} to {_zone_adjusted:.2f} (death zone ahead)")
            _trade_size = _zone_adjusted
            # FIX 2026-10-12 (code review): zone reduction runs AFTER the HL_MIN cap
            # above, so it could push size back below $11 and brain.py's add_trade gate
            # would hard-reject the trade. Re-cap — the zone should shrink a position,
            # never delete it.
            _trade_size = max(_trade_size, HL_MIN_NOTIONAL_USDT)
    except ImportError:
        pass  # sl_zones not available
    except Exception as e:
        log(f"  ⚠️ [SL-ZONE-SIZE] Error: {e}", 'WARN')

    # DEBUG: Trace open-skies trade opening
    if 'open-skies' in (source or ''):
        log(f"  [DEBUG-TRADE] open-skies: token={token} dir={cmd_side} price={price} "
            f"source={source} conf={confidence} size={_trade_size}")

    # Use signal_type from hotset (actual signal type from DB) instead of source (merged tags)
    # This fixes the bug where trades had wrong signal type (e.g., 'pump-chain+' instead of 'support_resistance')
    _signal_for_trade = signal_type or source

    # FIX (2026-10-08, BUG-023): all brain.py value options use the '--opt=value'
    # equals form via module-level _barg() — see its docstring for the argparse
    # negative scientific-notation failure this prevents (64 lost trades in 4 days).
    cmd = [sys.executable, BRAIN_CMD, 'trade', 'add',
           token, cmd_side, str(_trade_size), str(round(price, 6)),
           _barg('--exchange', 'Hyperliquid'),
           _barg('--strategy', f'Hermes-{source}'),
           paper_flag,
           _barg('--sl', str(round(sl, 6))),
           _barg('--target', str(round(tp, 6))),
           _barg('--server', SERVER),
           _barg('--signal', _signal_for_trade),
           _barg('--dup-exempt', 'ai-trader-trend'),
           _barg('--confidence', str(round(confidence, 1))),
           _barg('--leverage', str(leverage)),
           _barg('--sl-distance', str(sl_pct_val)),
           _barg('--trailing-threshold', str(trailing_activation)),
           _barg('--trailing-distance', str(trailing_distance))]
    if trailing_phase2_dist is not None:
        cmd += [_barg('--trailing-phase2', str(trailing_phase2_dist))]
    # linreg-fade maker entry: ALO post-only a fixed offset from the live
    # price (better-than-market price + maker fee 0.015% vs taker 0.045%).
    # Unfilled -> brain returns maker_not_filled, NO DB row, claim released
    # below for a bounded retry while the signal is still valid (<10min).
    if is_linreg_fade:
        from hermes_constants import LINREG_FADE_MAKER_OFFSET_PCT
        if direction == 'LONG':
            _lim_px = price * (1 - LINREG_FADE_MAKER_OFFSET_PCT)
        else:
            _lim_px = price * (1 + LINREG_FADE_MAKER_OFFSET_PCT)
        cmd += [_barg('--order-type', 'Limit'),
                _barg('--limit-px', str(round(_lim_px, 8)))]
    elif is_maker_short:
        # MAKER-SHORT (CEO GO 20261208T162241Z): same ALO fill-or-cancel path
        # as linreg-fade — SELL limit 0.05% ABOVE mark (better-than-market sell
        # = maker fee 0.015% vs taker 0.045%; price tick-rounded SHORT-ceil in
        # mirror_open, so this can never cross the market). Offset 0.05% NOT
        # 0.10%: #348 measured adverse selection at 0.10 (filled cohort
        # -$3.27 vs missed +$3.39) — 0.05% is half the harm.
        _lim_px = _maker_short_limit_px(direction, price, source)  # price*(1+MAKER_SHORT_OFFSET_PCT)
        # MAKER_SHORT_WINDOW_S (180s) matches the GO evidence basis (fill@180s);
        # shared LINREG_FADE_MAKER_WINDOW_S is 20s and measured 6.2% live fill.
        from hermes_constants import MAKER_SHORT_WINDOW_S as _MSW
        cmd += [_barg('--order-type', 'Limit'),
                _barg('--limit-px', str(round(_lim_px, 8))),
                _barg('--maker-window-s', str(int(_MSW)))]
        _maker_short_line(f'{token} {direction}: offset=0.05% limit={round(_lim_px, 8)} '
                          f'(mark={round(price, 8)}) window={int(_MSW)}s placed')
    if exp_json:
        cmd += [_barg('--experiment', exp_json)]
    if flipped:
        cmd += ['--flipped']
    # ── Signal indicator fields (from hotset at entry) ──
    # FIX (2026-10-08, BUG-023): all value args use '--opt=value' form — see _barg above.
    if signal_z_score is not None:
        cmd += [_barg('--signal-z-score', str(signal_z_score))]
    if signal_rsi_14 is not None:
        cmd += [_barg('--signal-rsi-14', str(signal_rsi_14))]
    if signal_macd_hist is not None:
        cmd += [_barg('--signal-macd-hist', str(signal_macd_hist))]
    if signal_momentum_state is not None:
        cmd += [_barg('--signal-momentum-state', str(signal_momentum_state))]
    if signal_z_score_tier is not None:
        cmd += [_barg('--signal-z-score-tier', str(signal_z_score_tier))]
    if signal_decision is not None:
        cmd += [_barg('--signal-decision', str(signal_decision))]
    if test_sl_variant is not None:
        cmd += [_barg('--test-sl-variant', str(test_sl_variant))]
    if test_timing_variant is not None:
        cmd += [_barg('--test-timing-variant', str(test_timing_variant))]
    if test_trailing_variant is not None:
        cmd += [_barg('--test-trailing-variant', str(test_trailing_variant))]
    if signal_metadata is not None:
        import json as _json
        cmd += [_barg('--signal-metadata-json', _json.dumps(signal_metadata))]
    if regime is not None:
        cmd += [_barg('--regime', str(regime))]

    # ── Duplicate-entry guard ───────────────────────────────────────────────
    # FIX (2026-04-14): If there's already an open trade for this token+direction
    # (in DB or on HL), skip. Prevents the system from opening multiple positions
    # on the same token and diluting capital across entries.
    from psycopg2 import connect as pg_connect
    try:
        _dup_conn = pg_connect(host='/var/run/postgresql', database='brain', user='postgres')
        _dup_cur = _dup_conn.cursor()
        _dup_cur.execute(
            "SELECT id, pnl_pct FROM trades WHERE server='Hermes' AND token=%s AND direction=%s AND status='open' "
            "AND (signal IS NULL OR signal NOT LIKE '%%-hedge') ORDER BY id DESC LIMIT 1",
            (token.upper(), direction.upper()))
        _dup_row = _dup_cur.fetchone()
        _dup_cur.close(); _dup_conn.close()
        if _dup_row:
            dup_id, dup_pnl = _dup_row
            # the CEO's directive (2026-12-21): "should add to trades if
            # there is already one going on (in the same direction)" — a
            # trendline break ADDS a second trade row instead of being
            # blocked (the system has no position-level pyramiding, so the
            # add IS a new row with the standard sizing and its own SL/TP;
            # exposure stays bounded by MAX_OPEN_POSITIONS). Every other
            # source keeps the original guard.
            if 'ai-trader-trend' in (source or ''):
                log(f'  ➕ TRENDLINE ADD-ALLOWED: {token} {direction} already open (#{dup_id}, pnl={float(dup_pnl or 0):.3f}%) — the trendline break bypasses the dup guard (the CEO directive); the row is claimed by the ENTERED line only after brain.py accepts it')
            else:
                log(f'  ⛔ DUPLICATE ENTRY BLOCKED in PostgreSQL: {token} {direction} already open (#{dup_id}, pnl={float(dup_pnl or 0):.3f}%) — skipping')
                return False, f'duplicate_entry_blocked token={token} direction={direction} existing_id={dup_id}'
        else:
            log(f'  ✔ PostgreSQL duplicate check passed: no open trade for {token} {direction}')
    except Exception as dup_err:
        log(f'  [WARN] Duplicate-entry guard DB check failed for {token}: {dup_err}')
        # Don't block on DB errors — proceed with the trade

    # ── RACE CONDITION FIX: Write marker BEFORE brain.py subprocess ────────
    # Guardian's orphan sweep may run between brain.py subprocess start and its
    # internal marker write (line 495). Write the marker HERE first so guardian
    # sees it immediately and skips orphan creation for this token.
    try:
        _marker_path = os.path.join(HERMES_DATA, 'guardian_recently_opened.json')
        # FIX (BUG-050, 2026-10-11): use flock like the sibling write sites (line ~2325,
        # ~776). The old code did unlocked json.loads(open().read()) + truncate-write;
        # concurrent writers (multiple decider cycles, guardian) could interleave and a
        # guardian mid-read could see partial JSON → treat as "no marker" → create an
        # orphan on a token being opened. Also swallowed errors with bare except:pass.
        import fcntl as _fcntl
        with open(_marker_path, 'r+' if os.path.exists(_marker_path) else 'w+') as _marker_fd:
            _fcntl.flock(_marker_fd, _fcntl.LOCK_EX)
            try:
                _marker_fd.seek(0)
                try:
                    _marker = json.loads(_marker_fd.read() or '{}')
                except (json.JSONDecodeError, ValueError):
                    _marker = {}
                _marker[token.upper()] = time.time()
                # Prune entries older than 60s
                _marker = {k: v for k, v in _marker.items() if time.time() - v < 60}
                _marker_fd.seek(0)
                _marker_fd.truncate()
                json.dump(_marker, _marker_fd)
                _marker_fd.flush()
                os.fsync(_marker_fd.fileno())
            finally:
                _fcntl.flock(_marker_fd, _fcntl.LOCK_UN)
    except Exception as _mk_e:
        log(f'  ⚠️ guardian recently-opened marker write failed for {token}: {_mk_e}', 'WARN')

    # ── V2 EXECUTION-TIME RE-VALIDATION ──────────────────────────────────
    # Re-check velocity and momentum before placing trade.
    # Signals are detected at one time but executed later. Conditions may
    # have changed between detection and execution (signal staleness).
    if source and 'bb-bounce-v2-long' in source:
        try:
            import sys as _sys
            _sys.path.insert(0, '/root/.hermes/scripts')
            from signals.bb_bounce_v2_long import _get_15m_velocity, _get_30m_momentum
            from hermes_constants import BB_BOUNCE_V2_VEL_MIN, BB_BOUNCE_V2_MOM_MIN
            
            _vel = _get_15m_velocity(token)
            _mom = _get_30m_momentum(token)
            
            if _vel is not None and _vel < BB_BOUNCE_V2_VEL_MIN:
                log(f'  🚫 [V2-RECHECK] {token} {direction} BLOCKED — velocity {_vel:.3f}% < {BB_BOUNCE_V2_VEL_MIN}% (still falling)')
                return False, f'v2 recheck: velocity {_vel:.3f}% < {BB_BOUNCE_V2_VEL_MIN}%'
            if _mom is not None and _mom < BB_BOUNCE_V2_MOM_MIN:
                log(f'  🚫 [V2-RECHECK] {token} {direction} BLOCKED — momentum {_mom:.4f} < {BB_BOUNCE_V2_MOM_MIN} (not uptrend)')
                return False, f'v2 recheck: momentum {_mom:.4f} < {BB_BOUNCE_V2_MOM_MIN}'
        except Exception as e:
            log(f'  ⚠️ [V2-RECHECK] {token} {direction} — error {e} (fail-open)')

    try:
        log(f'  [brain.py] EXEC: {" ".join(cmd[:8])}... [{paper_flag}]')
        # FIX (audit2 Issue 4): maker entries wait up to
        # LINREG_FADE_MAKER_WINDOW_S (20s) for an ALO fill plus place/cancel
        # round-trips and rate-limit gaps — 60s was at the edge (and
        # subprocess.run timeout SIGKILLs, which the in-brain SIGTERM guard
        # cannot catch). 120s keeps the kill path clear; run_pipeline's
        # decider-step timeout (360s) still bounds the overall step.
        # MAKER-SHORT waits MAKER_SHORT_WINDOW_S (180s) → 240s budget so the
        # subprocess cannot SIGKILL mid-wait; linreg-fade keeps 120s @ 20s window.
        if is_maker_short:
            from hermes_constants import MAKER_SHORT_WINDOW_S as _MSW_T
            _brain_timeout = int(_MSW_T) + 60
        else:
            _brain_timeout = 120 if is_linreg_fade else 60
        result = subprocess.run(cmd, capture_output=True, text=True,
                                timeout=_brain_timeout)
        # FIX (2026-10-08, BUG-047): log the TAIL of stdout, not the head. brain.py's
        # INSERT-failure path prints its full traceback to STDOUT then sys.exit(1)
        # (stderr only carries earlier [LOCK-WAIT] info). The old stdout[:200] cut off
        # exactly those diagnostics — 2 real trade-add failures today (CC LONG) had
        # zero visible reason. Mirror of the stderr-tail fix (BUG-025).
        _out = (result.stdout or '').strip()
        _out_tail = '\n'.join(_out.splitlines()[-6:]) if _out else '(empty)'
        log(f'  [brain.py] RC={result.returncode} stdout_tail={_out_tail[-600:]}')
        if result.returncode == 0:
            import re
            # Bug-14 fix: use regex instead of fragile substring split.
            # brain.py outputs "✅ trade #123" on success, "trade #None" on rejection.
            trade_match = re.search(r'trade\s*#\s*(\S+)', result.stdout, re.IGNORECASE)
            if trade_match:
                tid = trade_match.group(1)
                if tid == 'none':
                    return False, f'brain.py rejected: conf-1s or blacklist blocked (output: {result.stdout.strip()[:80]})'
                # FIX (2026-05-19): Only mark signal EXECUTED after brain.py actually
                # confirmed the DB INSERT succeeded. brain.py prints "✅ trade #N"
                # to stdout on success. If brain.py exits with RC=0 but no 'trade #'
                # in stdout (e.g. INSERT failed silently), treat as failure — do NOT
                # mark signal EXECUTED, let decider_run retry next cycle.
                # MARKER: Write token to recently-opened file so guardian skips orphan creation
                # Uses file lock to prevent TOCTOU race where concurrent writes overwrite each other.
                try:
                    _marker_path = os.path.join(HERMES_DATA, 'guardian_recently_opened.json')
                    import fcntl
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
                        _marker[token.upper()] = time.time()
                        _marker = {k: v for k, v in _marker.items() if time.time() - v < 60}
                        json.dump(_marker, _marker_fd)
                        _marker_fd.flush()
                    finally:
                        fcntl.flock(_marker_fd, fcntl.LOCK_UN)
                        _marker_fd.close()
                except Exception:
                    pass  # non-fatal
                # ── Copy trader performance tracking ──────────────────────────────
                # When source contains hl_copy_trader, record the trade in trader_performance
                # so exit correlation (hl_fill_monitor.check_trader_exits) can track it.
                if 'hl_copy_trader' in (source or '') and signal_metadata:
                    try:
                        _trader_wallet = signal_metadata.get('trader_wallet')
                        if _trader_wallet:
                            from hl_copy_db import get_db as _get_hl_db
                            _hl_conn = _get_hl_db()
                            try:
                                _hl_conn.execute("""
                                    INSERT OR IGNORE INTO trader_performance
                                    (wallet, trade_id, token, direction, signal_time, entry_price,
                                     status, created_at)
                                    VALUES (?, ?, ?, ?, ?, ?, 'open', ?)
                                """, (
                                    _trader_wallet, int(tid), token.upper(), direction.upper(),
                                    int(time.time()), round(price, 6), int(time.time()),
                                ))
                                _hl_conn.commit()
                                log(f'  [COPY-PERF] Recorded trade #{tid} for trader {_trader_wallet[:10]}...')
                            finally:
                                _hl_conn.close()
                    except Exception as _cp_err:
                        import traceback
                        log(f'  [COPY-PERF] Failed: {_cp_err}\n{traceback.format_exc()[:300]}')
                if is_maker_short:
                    _maker_short_line(f'{token} #{tid}: offset=0.05% filled')
                return True, f'trade #{tid}'
            # RC=0 but no 'trade #' found in stdout — DB INSERT may have failed silently.
            # Do NOT mark signal EXECUTED — return failure so decider_run retries.
            log(f'  [brain.py] ⚠️ RC=0 but no trade ID in stdout — treating as failure. stdout={result.stdout[:100]}')
            return False, f'brain.py RC=0 but no trade ID in stdout'
        else:
            # FIX (2026-10-08, BUG-025): log the TAIL of stderr, not the head. argparse
            # prints the ~900-char usage block FIRST and the actual "error: ..." line
            # LAST — truncating from the front ([:800]) always cut off the real error,
            # which is why BUG-023 hid in the logs for days.
            _err = (result.stderr or '').strip()
            _err_tail = '\n'.join(_err.splitlines()[-4:]) if _err else '(empty)'
            log(f'  [brain.py] ❌ FAILED rc={result.returncode}: stderr_tail={_err_tail[-600:]}')
            # COO-SCOPE (code review 20acb9a4 MED): brain prints policy rejects to
            # STDOUT ("REJECTED ... BANANA lesson / extreme oversold") then exits 1;
            # stderr is empty -> old msg was just 'brain.py rc=1' and
            # _is_policy_refusal never saw the markers, so brain-layer knife
            # rejections kept crediting the 2-fails cooldown (the WLFI pattern via
            # the brain layer). Fold the stdout tail in — classification stays
            # narrow because it is marker-gated, so conf-1s/blacklist/delisted
            # texts (no markers) still count as legacy/infra.
            _out = (result.stdout or '').strip()
            _out_tail = _out[-160:] if _out else ''
            _msg = ' | '.join(x for x in (_out_tail, _err[-120:]) if x) or f'brain.py rc={result.returncode}'
            if is_maker_short and ('maker_' in _msg or 'maker_' in _out):
                # ALO unfilled → cancelled by mirror_open (fill-or-cancel), NO DB
                # row; run() releases the claim for a bounded retry (see the
                # MAKER-MISS branch there). Join key: token + outcome + offset.
                # re-GO (a) 2026-12-22: log the ACTUAL mirror_open outcome line
                # from full stdout, not the [:80] tail fragment — the 12-08..12-14
                # run logged 'missed — e' / 'missed — None, total_sz=None...' and
                # told us nothing about why orders died.
                _mk = None
                for _ln in reversed(_out.splitlines()):
                    if ('mirror_open FAILED' in _ln or 'maker_not_filled' in _ln
                            or 'maker_cancel' in _ln
                            or 'mirror_open reported success' in _ln):
                        _mk = _ln.strip()
                        break
                if _mk is None:
                    for _ln in reversed(_out.splitlines()):
                        if 'maker_' in _ln:
                            _mk = _ln.strip()
                            break
                _mk = _mk or _msg.split("|")[0][:160]
                _maker_short_line(f'{token} {direction}: offset=0.05% missed — {_mk[-240:]}')
            return False, _msg
    except subprocess.TimeoutExpired as te:
        # FIX (guardian RCA Phase 0, 2026-12-25): subprocess.run SIGKILLs brain.py
        # on timeout. If the HL fill landed but the trades INSERT never committed,
        # the in-brain rollback (brain.py:1122-1171) cannot run → unmanaged HL
        # position. Real case: ADA 2026-12-25 00:05 (fill 85 sz @ 0.13088 ≈
        # $11.12), self-healed ~2min later by hl-sync-guardian. Recovery failure
        # must NEVER change the (bool, str) contract — the orphan outcome is only
        # appended to the timeout message.
        _msg = str(te)[:80]
        try:
            from hyperliquid_exchange import get_open_hype_positions, close_position
            # Detection bounded ≤10s wall-clock: helper's internal curl timeout is
            # 15s, so run it in a daemon thread with join(10). On timeout the dict
            # stays empty → "no orphan" (fail-safe: never close on unknown).
            _hl_pos = {}

            def _q_hl():
                try:
                    _hl_pos.update(get_open_hype_positions() or {})
                except Exception:
                    pass

            import threading
            _th = threading.Thread(target=_q_hl, daemon=True)
            _th.start()
            _th.join(10)
            _p = _hl_pos.get(token.upper()) or {}
            _has_hl = bool(_p) and float(_p.get('size') or 0) != 0
            # DB check: same brain/pg pattern as the dup guard above (~line 3496)
            _has_row = False
            from psycopg2 import connect as pg_connect
            _oc = pg_connect(host='/var/run/postgresql', database='brain',
                             user='postgres', connect_timeout=5)
            try:
                _ocur = _oc.cursor()
                _ocur.execute(
                    "SELECT id FROM trades WHERE token=%s AND status='open' LIMIT 1",
                    (token.upper(),))
                _has_row = _ocur.fetchone() is not None
                _ocur.close()
            finally:
                _oc.close()
            if _is_orphan_position(_has_hl, _has_row):
                # Same close the in-brain rollback uses (brain.py:1143-1144).
                # close_position's sibling gate defers if a row appeared meanwhile.
                _rc = close_position(token.upper())
                _ok = isinstance(_rc, dict) and bool(_rc.get('success'))
                if _ok:
                    log(f'  [GAP] orphan-rollback token={token} closed HL position with no trades row (timeout)')
                    _msg = _msg + ' | orphan closed'
                else:
                    log(f'  [GAP] orphan-rollback token={token} close FAILED: {str(_rc)[:120]}', 'WARN')
                    _msg = _msg + f' | orphan close failed: {str(_rc)[:40]}'
            else:
                log(f'  [GAP] brain.py timeout token={token} — no orphan (hl={_has_hl} open_row={_has_row})')
                _msg = _msg + ' | no orphan'
        except Exception as _rec_e:
            log(f'  [GAP] orphan recovery errored token={token}: {_rec_e}', 'WARN')
            _msg = _msg + f' | orphan-check error: {str(_rec_e)[:40]}'
        return False, _msg
    except Exception as e:
        return False, str(e)[:80]


# ─── Hot-Set Auto-Approver (runs every minute in decider-run) ─────
# Per-token failure tracking for back-to-back cooldown
_HOTSET_FAILURE_FILE = HOTSET_FAILURES_FILE

# Rate limit: max 3 new hot-set approvals per minute (NEW RULE)
_HOTSET_APPROVAL_RATE_FILE = HOTSET_APPROVAL_FILE

def _get_hotset_approval_rate() -> tuple:
    """Return (count, window_start_ts). Resets if window expired (>60s)."""
    try:
        if os.path.exists(_HOTSET_APPROVAL_RATE_FILE):
            with open(_HOTSET_APPROVAL_RATE_FILE) as f:
                data = json.load(f)
        else:
            return 0, 0
        count = data.get('count', 0)
        window_start = data.get('window_start', 0)
        now = time.time()
        if now - window_start > 60:
            _increment_hotset_approval_rate(0, now)  # reset to disk
            return 0, now
        return count, window_start
    except Exception:
        return 0, time.time()

def _increment_hotset_approval_rate(count: int, window_start: float):
    """Save updated approval rate counter."""
    try:
        with FileLock('hotset_approval_rate'):
            with open(_HOTSET_APPROVAL_RATE_FILE, 'w') as f:
                json.dump({'count': count, 'window_start': window_start}, f)
    except Exception:
        pass

def _load_hotset_failures():
    """Load per-direction failure counts. {TOKEN: {'LONG': {'count': N, 'last': ts}, 'SHORT': {...}}}"""
    try:
        with open(_HOTSET_FAILURE_FILE) as f:
            return json.load(f)
    except (FileNotFoundError, json.JSONDecodeError):
        return {}

def _save_hotset_failures(data):
    try:
        with FileLock('hotset_failures'):
            try:
                with open(_HOTSET_FAILURE_FILE) as f:
                    existing = json.load(f)
            except (FileNotFoundError, json.JSONDecodeError):
                existing = {}
            existing.update(data)
            with open(_HOTSET_FAILURE_FILE, 'w') as f:
                json.dump(existing, f)
    except Exception as e:
        log(f"Save hotset failures error: {e}")

def _check_hotset_cooldown(token: str, direction: str, failures: dict) -> tuple:
    """
    Returns (blocked: bool, reason: str) for back-to-back failure cooldown.

    Rule: If 2+ same-direction trades failed recently, block that direction for 1hr.
    Only allow opposite-direction trades from hot-set during cooldown.
    Resets failure count after cooldown expires so tokens aren't permanently blocked.
    """
    token = token.upper()
    now = time.time()
    # Cooldown: 1 hour = 3600 seconds
    COOLDOWN_SECS = 3600
    
    token_failures = failures.get(token, {})
    dir_failures = token_failures.get(direction, {})
    opp_direction = 'SHORT' if direction == 'LONG' else 'LONG'
    opp_failures = token_failures.get(opp_direction, {})
    
    # Check if this direction is in cooldown (2+ failures within 1hr)
    dir_count = dir_failures.get('count', 0)
    dir_last = dir_failures.get('last', 0)
    if dir_count >= 2 and (now - dir_last) < COOLDOWN_SECS:
        remaining = int(COOLDOWN_SECS - (now - dir_last))
        return True, f'{direction} in cooldown ({remaining}s left, {dir_count} failures)'
    
    # Reset failure count after cooldown expires
    if dir_count >= 2 and (now - dir_last) >= COOLDOWN_SECS:
        dir_failures['count'] = 0
        dir_failures['last'] = 0
        failures[token][direction] = dir_failures
        _save_hotset_failures(failures)
    # CEO UNCLOG-2 #2 follow-up (code review 89047f90): stale count==1 entries never
    # decayed (reset path only ran at count>=2) — one genuine failure on a months-old
    # refusal would arm a fresh 1h cooldown. Expire single-failure entries past the
    # window; a fresh (<1h) first failure still counts toward the 2-strike rule.
    if 0 < dir_count < 2 and (now - dir_last) >= COOLDOWN_SECS:
        dir_failures['count'] = 0
        dir_failures['last'] = 0
        failures[token][direction] = dir_failures
        _save_hotset_failures(failures)
    
    # Check if opposite direction has failures (to allow opposite signals through)
    opp_count = opp_failures.get('count', 0)
    opp_last = opp_failures.get('last', 0)
    if opp_count >= 2 and (now - opp_last) < COOLDOWN_SECS:
        return False, f'opposite {opp_direction} in cooldown ({opp_count} failures) — allowing {direction}'
    
    return False, ''

def _run_hot_set():
    """
    READ-ONLY hot-set enforcer (defunct approval logic — signal_compactor.py is the sole
    APPROVAL authority as of 2026-04-16).
    
    This function runs every 1 min via decider_run.main() but is now READ-ONLY.
    It enforces hot-set eligibility (blacklist, cooldown, position, overextended checks)
    against tokens in hotset.json, but NEVER writes APPROVED to the DB.
    
    decider_run.main() picks the best APPROVED signals for execution using
    the survival_rounds + confidence ranking from signal_compactor's output.
    
    If hotset.json is stale (>20 min old), all tokens are blocked — decider_run
    will not execute any trades until the next compaction cycle.
    """
    import sqlite3, os, time as _time, json as _json

    SIGNALS_DB = RUNTIME_DB
    if not os.path.exists(SIGNALS_DB):
        return 0

    conn = sqlite3.connect(SIGNALS_DB)
    c = conn.cursor()
    now_str = time.strftime('%Y-%m-%d %H:%M:%S')
    approved_count = 0

    # ── HOT-SET DISCIPLINE: Read canonical hot-set from JSON ─────────────────
    # hotset.json is written by signal_compactor.py after each compaction (every 1 min).
    # It is the SOLE source of truth for what tokens are in the hot-set.
    hotset_file = HOTSET_FILE
    if not os.path.exists(hotset_file):
        log('  🧊 [HOT-SET] hotset.json missing — signal_compactor may not have run yet')
        conn.close()
        return 0

    try:
        with FileLock('hotset_json'):
            with open(hotset_file) as f:
                hotset_data = _json.load(f)
    except Exception as e:
        log(f'  🧊 [HOT-SET] failed to read hotset.json: {e}')
        conn.close()
        return 0

    hotset = hotset_data.get('hotset', [])
    if not hotset:
        log('  🧊 [HOT-SET] hotset.json is empty — no signals survived compaction')
        conn.close()
        return 0

    hotset_ts = hotset_data.get('timestamp', 0)
    age = time.time() - hotset_ts
    # signal_compactor runs every 1 min, so hotset should be <1 min old normally.
    # 20 min threshold accounts for pipeline delays if signal_compactor is slow
    # or temporarily paused. If hotset is older than 20 min, something is wrong.
    if age > 1200:
        log(f'  🧊 [HOT-SET] hotset.json stale ({age/60:.1f}m > 20m) — blocking new approvals')
        conn.close()
        return 0

    log(f'  🔥 [HOT-SET] {len(hotset)} tokens in hot-set (age={age:.0f}s)')

    # NEW RULE (2026-04-05): max 3 new approvals per minute — prevent flooding
    rate_count, rate_window = _get_hotset_approval_rate()
    if rate_count >= 3:
        log(f'  🚫 [HOT-SET] Rate limit: 3 approvals already this minute — skipping')
        conn.close()
        return 0
    log(f'  ⚡ [HOT-SET] Approval rate: {rate_count}/3 this minute')

    try:
        # Load hot-set failure tracking
        failures = _load_hotset_failures()

        # SPEED FEATURE: update speed tracker once per hot-set run (<2s)
        if speed_tracker_dr is not None:
            speed_tracker_dr.update()

        # ── BTC CRASH FILTER v2 (2026-08-24) ─────────────────────────────────────
        # Multi-layer crash detection: price + volume + contagion + acceleration.
        # Module: btc_crash_filter.py — replaces inline crash/accel logic.
        _btc_crash_blocked = False
        _btc_accel_blocked = False
        _btc_accel_block_time = 0
        _btc_block_until = 0  # absolute timestamp when block expires
        _btc_block_direction = ''  # '' = all directions, 'LONG'/'SHORT' = direction-specific
        _crash_signal = None
        try:
            from btc_crash_filter import check_crash
            _crash_signal = check_crash()
            if _crash_signal.blocked:
                log(f'  🚨 [{_crash_signal.severity}] {_crash_signal.reason}')
                _btc_block_direction = _crash_signal.blocked_direction or ''
                if 'ACCEL' in (_crash_signal.layer or '') and 'PRICE' not in (_crash_signal.layer or ''):
                    # Accel-only trigger (no price crash) — use time-based expiry
                    _btc_accel_blocked = True
                    _btc_accel_block_time = time.time()
                    _btc_block_until = _crash_signal.block_until
                else:
                    # Price crash or multi-layer — block for this entire pipeline run
                    _btc_crash_blocked = True
        except Exception as e:
            log(f'  ⚠️ [BTC-CRASH] filter failed: {e}')

        # ── HOT-SET ITERATION ORDER: smart selection ──────────────────────────
        # FIX 2026-09-04: Enhanced selection with WR and hebbian quality
        # Previously: survival_rounds first, then confidence (no WR consideration)
        # Now: composite score incorporating signal WR, token WR, and hebbian quality
        def _hotset_selection_score(entry):
            """Compute selection score for hotset ranking.
            Higher = better candidate for execution."""
            score = 0.0

            # 1. Survival rounds (proven against market conditions)
            survival = entry.get('survival_round', 0)
            score += survival * 10  # +10 per round survived

            # 2. Confidence (signal quality)
            conf = entry.get('confidence', 0) or 0
            score += conf * 0.5  # +0.5 per confidence point

            # 3. Signal WR boost (cached from pre-computed dict)
            _tok = entry.get('token', '').upper()
            _dir = entry.get('direction', '').upper()
            _src = entry.get('source', '')
            _src_clean = (_src.split(',')[0].strip() if _src else '')
            _sig_key = f"{_src_clean}:{_dir}"
            if _sig_key in _sig_wr_cache:
                score += _sig_wr_cache[_sig_key] * 30

            # 4. Token WR boost (cached from pre-computed dict)
            _tok_key = f"{_tok}:{_dir}"
            if _tok_key in _tok_wr_cache:
                score += _tok_wr_cache[_tok_key] * 20

            # 5. Hebbian quality (cached from pre-computed dict)
            if _src_clean in _hebbian_cache:
                score += _hebbian_cache[_src_clean]

            return score

        # Pre-compute WR and hebbian data with single DB connection
        _sig_wr_cache = {}
        _tok_wr_cache = {}
        _hebbian_cache = {}
        try:
            from signal_schema import _get_conn, _static
            _conn = _get_conn(_static())
            _cur = _conn.cursor()

            # Signal WR: group by signal+direction
            _cur.execute("""
                SELECT signal, direction,
                       SUM(CASE WHEN won=1 THEN 1 ELSE 0 END) as wins,
                       COUNT(*) as total
                FROM trade_log
                GROUP BY signal, direction
                HAVING COUNT(*) >= 3
            """)
            for _sig, _dir, _wins, _total in _cur.fetchall():
                if _wins is not None and _total and _total > 0:
                    _sig_wr_cache[f"{_sig}:{_dir}"] = (_wins or 0) / _total

            # Token WR: group by token+direction
            _cur.execute("""
                SELECT token, direction,
                       SUM(CASE WHEN won=1 THEN 1 ELSE 0 END) as wins,
                       COUNT(*) as total
                FROM trade_log
                GROUP BY token, direction
                HAVING COUNT(*) >= 3
            """)
            for _tok, _dir, _wins, _total in _cur.fetchall():
                if _wins is not None and _total and _total > 0:
                    _tok_wr_cache[f"{_tok}:{_dir}"] = (_wins or 0) / _total

            _conn.close()
        except Exception:
            pass

        # Hebbian quality: single engine instance
        try:
            from hebbian_engine import HebbianEngine
            _he = HebbianEngine()
            # Pre-fetch for common signals in hotset
            _src_set = set()
            for entry in hotset:
                _s = entry.get('source', '')
                if _s:
                    _src_set.add(_s.split(',')[0].strip())
            for _src_clean in _src_set:
                try:
                    _eq = _he.exit_quality_score(_src_clean)
                    if _eq and (_eq['profit_n'] + _eq['sl_n']) >= 2:
                        _ratio = (_eq['profit_n'] or 0) / max(_eq['sl_n'] or 0, 1)
                        _hebbian_cache[_src_clean] = min(_ratio * 5, 25)
                except Exception:
                    pass
        except Exception:
            pass

        hotset_sorted = sorted(hotset, key=_hotset_selection_score, reverse=True)
        _order = [f"{s['token']}(r{s.get('survival_round', 0)} sc={_hotset_selection_score(s):.0f})" for s in hotset_sorted[:10]]
        log(f'  🔥 [HOT-SET] iteration order: {_order}...')

        # Iterate over canonical hot-set from JSON (SOLE source of truth)
        for hot_sig in hotset_sorted:
            token = hot_sig.get('token', '').upper()
            direction = hot_sig.get('direction', '').upper()
            rounds = hot_sig.get('survival_round', 0)  # use survival_round for iteration priority
            z_score = hot_sig.get('z_score', 0.0) or 0.0

            if not token or not direction:
                continue

            # BTC FLASH CRASH: block new entries during cascade
            if _btc_crash_blocked:
                # Direction-specific block: only block if direction matches (or block all)
                if _btc_block_direction and direction != _btc_block_direction:
                    pass  # direction doesn't match — allow this entry
                else:
                    _crash_msg = f'BTC crash detected'
                    if _crash_signal and _crash_signal.severity:
                        _crash_msg = f'{_crash_signal.severity} — {_crash_signal.layer}'
                    log(f'  🚨 [BTC-CRASH] {token} {direction} BLOCKED — {_crash_msg}')
                    # NOTE: BTC-CRASH blocks do NOT count as failures — they're market-level, not token-level
                    continue

            # BTC ACCELERATION: block entries until block_until expires
            if _btc_accel_blocked:
                if time.time() < _btc_block_until:
                    _remaining = (_btc_block_until - time.time()) / 60
                    log(f'  🚨 [BTC-ACCEL] {token} {direction} BLOCKED — BTC accelerating down ({_remaining:.1f}min remaining)')
                    # NOTE: BTC-ACCEL blocks do NOT count as failures — they're market-level, not token-level
                    continue
                else:
                    _btc_accel_blocked = False  # block expired

            # SAFETY: blacklist filter (defense-in-depth — hotset.json should already be clean)
            # CEO 2026-10-30 Option D: central helper with source — hotset entries
            # carry source, so jup_yolo_mirrored gets its SHORT_BLACKLIST exemption
            # here too (a signal-layer-only exemption would zombie at this gate).
            from directional_block import is_directional_blocked, directional_block_reason
            if is_directional_blocked(token, direction, hot_sig.get('source', '')):
                _db_reason = directional_block_reason(token, direction)
                log(f'  🚫 [HOT-SET] {token} {direction} BLOCKED — in {_db_reason}')
                continue

            # Defense-in-depth. is_solana_only tokens can't be traded
            # on Hyperliquid. decider-run is the final gate.
            if is_solana_only(token):
                log(f'  🚫 [HOT-SET] {token} BLOCKED — Solana-only (not on Hyperliquid)')
                continue

            # Back-to-back failure cooldown check (2+ failures in 1hr → block for 1hr)
            blocked, reason = _check_hotset_cooldown(token, direction, failures)
            if blocked:
                log(f'  🚫 [HOT-SET] {token} {direction} BLOCKED — {reason}')
                continue

            if ((is_position_open(token)
                 and ('ai-trader-trend' not in (hot_sig.get('source') or '')
                      or not _same_direction_open(token, direction)))
                    or get_position_count() >= MAX_POS):
                continue

            # ── Staleness check: skip if hotset entry is too old ──────────────────
            # Prevents executing stale signals that sat in hotset waiting for fill.
            # entry_origin_ts is set when the combo first enters the hotset.
            _entry_origin = hot_sig.get('entry_origin_ts', 0)
            _hotset_age_min = (time.time() - _entry_origin) / 60.0 if _entry_origin else 0
            _is_pump_src = 'pump-catcher' in (hot_sig.get('source', '') or '')
            if _is_pump_src and _hotset_age_min > PUMP_CATCHER_MAX_STALENESS_MIN:
                log(f'  🚫 [HOT-SET] {token} {direction} BLOCKED — pump signal stale ({_hotset_age_min:.1f}min > {PUMP_CATCHER_MAX_STALENESS_MIN}min)')
                continue

            # Check: is this token+direction already APPROVED (don't double-approve)?
            c.execute("""
                SELECT 1 FROM signals
                WHERE token=? AND direction=? AND decision='APPROVED' AND executed=0
                LIMIT 1
            """, (token, direction))
            if c.fetchone():
                continue

            # Find best PENDING signal for this token+direction
            c.execute("""
                SELECT id, signal_type, source, confidence
                FROM signals
                WHERE token=? AND direction=? AND decision IN ('PENDING','WAIT') AND executed=0
                ORDER BY CASE WHEN signal_type='confluence' THEN 0 ELSE 1 END, confidence DESC
                LIMIT 1
            """, (token, direction))
            best = c.fetchone()
            if not best:
                continue

            sig_id, sig_type, sig_src, sig_conf = best
            should_approve, reason = False, ''
            reason_suffix = ''

            # ── ZSCORE-PUMP INTEGRITY GATE ─────────────────────────────────────
            # If zscore-pump appears in sig_src but z_score is effectively 0 or None,
            # the zscore-pump signal was either rejected or got wiped by a merge bug.
            # Treat this as RS-only — apply a confidence penalty. If it drops below
            # the approval threshold, block the trade.
            # (This is the second line of defense; signal_schema.py COALESCE fix is first.)
            if 'zscore-pump' in sig_src and abs(z_score) < 0.1:
                conf_penalty = 12
                sig_conf -= conf_penalty
                log(f'  📭 [ZSCORE-GATE] {token} {direction}: zscore-pump in source '
                    f'but z={z_score:.3f} → penalty {conf_penalty}pt (conf {sig_conf+conf_penalty:.0f}%→{sig_conf:.0f}%)')
                if sig_conf < 55:
                    log(f'  🚫 [ZSCORE-GATE] {token} {direction} BLOCKED: zscore-pump '
                        f'failed/invalid (effective conf={sig_conf:.0f}% < 55)')
                    continue

            # ── RS TOUCH COUNT GATE (FIX 3, 2026-05-21) ─────────────────────────
            # Parse touch count from sig_src (format: rs-s<N> or rs-r<N>)
            # Low-touch levels (weak support) correlate with losing trades.
            # Apply penalty or block accordingly.
            import re
            touch_match = re.search(r'rs-[sr](\d+)', sig_src or '')
            if touch_match:
                rs_touches = int(touch_match.group(1))
                # Hard cap: levels touched too many times are exhausted/trampled — block at decider
                if RS_TOUCH_HARD_CAP and rs_touches > RS_TOUCH_HARD_CAP:
                    log(f'  🚫 [TOUCH-CAP] {token} {direction}: rs_touches={rs_touches} > {RS_TOUCH_HARD_CAP} '
                        f'→ blocked (level is exhausted/trampled)')
                    continue
                # Z-score bonus: strong momentum (|z| > threshold) compensates for weaker level
                min_touches = RS_DECIDER_ZBONUS_TOUCHES if abs(z_score) >= RS_DECIDER_ZBONUS_ZSCORE else RS_DECIDER_MIN_TOUCHES
                if rs_touches < min_touches:
                    sig_conf -= RS_DECIDER_CONF_PENALTY
                    log(f'  📉 [TOUCH-GATE] {token} {direction}: rs_touches={rs_touches} < {min_touches} '
                        f'→ -{RS_DECIDER_CONF_PENALTY}pt penalty (conf {sig_conf+RS_DECIDER_CONF_PENALTY:.0f}%→{sig_conf:.0f}%)')
                    if sig_conf < RS_DECIDER_CONF_FLOOR:
                        log(f'  🚫 [TOUCH-GATE] {token} {direction} BLOCKED: weak level '
                            f'(touches={rs_touches}, effective conf={sig_conf:.0f}% < {RS_DECIDER_CONF_FLOOR})')
                        continue

            # ── WAVE-AWARENESS FILTER (SPEED FEATURE, 2026-04-03) ─────────────
            # Entry philosophy:
            #   accelerating + LONG  → ride the wave up (mild boost)
            #   decelerating + SHORT → ride the reversal down (mild boost)
            #   bottoming   + LONG  → BEST: catching the reversal bounce
            #   falling     + SHORT → BEST: continuing momentum
            #   counter to wave phase → hard to enter (threshold goes up)
            #   overextended → BLOCK: wave has peaked, reversal is imminent
            #
            # Use hotset.json data if available (enriched at compaction time),
            # fall back to speed_tracker_dr for runtime freshness.
            _wave = hot_sig.get('wave_phase', 'neutral')
            _overext = hot_sig.get('is_overextended', False)
            _momentum = hot_sig.get('momentum_score', 50.0)
            _vel = hot_sig.get('price_velocity_5m', 0.0)
            _speed_pctl = hot_sig.get('speed_percentile', 50.0)
            if _wave == 'neutral' and speed_tracker_dr is not None:
                spd = speed_tracker_dr.get_token_speed(token)
                if spd:
                    _wave = spd.get('wave_phase', 'neutral')
                    _overext = spd.get('is_overextended', False)
                    _momentum = spd.get('momentum_score', 50.0)
                    _vel = spd.get('price_velocity_5m', 0.0)
                    _speed_pctl = spd.get('speed_percentile', 50.0)

            # Regime from hotset.json (enriched by signal_compactor at compaction time).
            # This avoids expensive get_regime() calls per token per cycle.
            _regime = hot_sig.get('regime', 'NEUTRAL')
            _regime_conf = hot_sig.get('regime_conf', 0)

            # BLOCK overextended tokens: velocity has moved too far from the 15m
            # baseline. Example: vel_5m > +3% means price ripped up too fast — reversal
            # is more likely than continuation. Entering here is catching the top.
            # Exception: bottoming + LONG is always allowed (the bounce IS the reversal).
            if _overext and not (_wave == 'bottoming' and direction == 'LONG'):
                log(f'  🌊 [HOT-SET] {token} {direction} BLOCKED: overextended '
                    f'(vel={_vel:+.2f}%, phase={_wave})')
                continue

            # ── MOMENTUM EXHAUSTION FILTER ────────────────────────────────────────
            # If price has already moved >0.5% in 30m, don't enter — catching the top.
            # This catches cases where overextended (3% threshold) doesn't trigger
            # but price has still run too far. Example: SKR +0.8% in 1hr → bad entry.
            # Exception: bottoming + LONG or falling + SHORT (the move IS the signal).
            _chg_30m = hot_sig.get('price_change_30m', 0.0) or 0.0
            # FIX 2026-08-21: fall back to fresh speed_tracker data (hotset data goes stale
            # between compaction and execution — especially problematic for 5m candle granularity)
            if _chg_30m == 0.0 and speed_tracker_dr is not None:
                spd_chg = speed_tracker_dr.get_token_speed(token)
                if spd_chg:
                    _chg_30m = spd_chg.get('price_change_30m', 0.0) or 0.0
            if abs(_chg_30m) > MOMENTUM_EXHAUSTION_THRESHOLD:
                if direction == 'LONG' and _chg_30m > 0:
                    log(f'  ⚡ [HOT-SET] {token} {direction} BLOCKED: momentum exhausted '
                        f'(30m move={_chg_30m:+.2f}% > +{MOMENTUM_EXHAUSTION_THRESHOLD}%)')
                    continue
                elif direction == 'SHORT' and _chg_30m < 0:
                    log(f'  ⚡ [HOT-SET] {token} {direction} BLOCKED: momentum exhausted '
                        f'(30m move={_chg_30m:+.2f}% < -{MOMENTUM_EXHAUSTION_THRESHOLD}%)')
                    continue

            # Compute direction-wave alignment multiplier (affects threshold)
            # > 1.0 = easier entry, < 1.0 = harder entry
            ALIGN_BOOST   = 1.15   # bottoming+direction, accelerating+direction
            NEUTRAL_BOOST = 1.00   # no wave conviction
            COUNTER_PENALTY = 0.88  # counter to wave phase — be patient

            if _wave == 'bottoming' and direction == 'LONG':
                wave_mult = ALIGN_BOOST
                wave_tag = f'🌱 bottoming@{_momentum:.0f}'
            elif _wave == 'accelerating' and direction == 'LONG':
                wave_mult = 1.10
                wave_tag = f'⬆️ accelerating@{_vel:+.2f}%'
            elif _wave == 'decelerating' and direction == 'SHORT':
                wave_mult = ALIGN_BOOST
                wave_tag = f'⬇️ decelerating@{_vel:+.2f}%'
            elif _wave == 'falling' and direction == 'SHORT':
                wave_mult = 1.10
                wave_tag = f'🔻 falling@{_vel:+.2f}%'
            elif _wave in ('accelerating', 'decelerating') and direction == 'SHORT':
                wave_mult = COUNTER_PENALTY
                wave_tag = f'⬆️ counter@{_vel:+.2f}%'
            elif _wave in ('accelerating', 'decelerating') and direction == 'LONG':
                wave_mult = COUNTER_PENALTY
                wave_tag = f'⬇️ counter@{_vel:+.2f}%'
            elif _wave == 'bottoming' and direction == 'SHORT':
                wave_mult = 0.70  # very hard — catching a falling knife
                wave_tag = f'🌱 counter@{_momentum:.0f}'
            elif _wave == 'falling' and direction == 'LONG':
                wave_mult = 0.70  # very hard — fighting strong down momentum
                wave_tag = f'🔻 counter@{_vel:+.2f}%'
            else:
                wave_mult = NEUTRAL_BOOST
                wave_tag = f'~ neutral@{_momentum:.0f}'

            # SPEED FEATURE: add speed_percentile contribution to effective confidence.
            # Formula: speed_factor = (speed_pctl - 50) / 100 → pctl 100 = +0.50, pctl 0 = -0.50
            # Speed pts = speed_factor × SPEED_WEIGHT × sig_conf
            # pctl 100: +0.50 × 0.15 × 80 = +6.0 pts boost
            # pctl 0:   -0.50 × 0.15 × 80 = -6.0 pts penalty
            # pctl 50:   0.0 × 0.15 × 80 = 0 pts (neutral)
            speed_factor = (_speed_pctl - 50.0) / 100.0
            speed_pts = speed_factor * SPEED_WEIGHT * float(sig_conf)
            speed_tag = f' spd@{_speed_pctl:.0f}({speed_pts:+.1f})'

            effective_conf = float(sig_conf) * wave_mult + speed_pts
            confidence = effective_conf  # BUG FIX (2026-04-10): was never initialized; penalties now apply to this
            reason_suffix = f'+{wave_tag}{speed_tag}'

            # ── COUNTER-TREND TRAP FILTER ────────────────────────────────────
            # If the token's own z-score contradicts the direction AND we're in
            # the corresponding regime → PENALIZE (not block). Strong signals survive.
            trap_penalty, trap_reason = _check_counter_trend_trap(token, direction, _regime, _regime_conf)
            if trap_penalty > 0:
                confidence -= trap_penalty
                if confidence < 55:
                    log(f'  🧊 [HOT-SET] {token} {direction} BLOCKED: {trap_reason} '
                        f'(counter-trend trap penalty={trap_penalty}, conf below threshold)')
                    continue
                log(f'  🧊 [HOT-SET] {token} {direction} penalized {trap_penalty}pts: {trap_reason} (conf now {confidence:.0f}%)')

            # ── REGIME ESCALATION / DE-ESCALATION PROTOCOL ──────────────────────────
            #
            # Counter-regime signals are NEVER hard-blocked. They earn their place
            # through survival. The gradient does all the work:
            #
            #   • Regime penalty = regime_conf × 0.4, capped at 30 pts
            #   • Escalation: +survival_rounds × 2 pts of penalty forgiveness
            #     (each compaction round survived = proven against regime headwinds)
            #   • Effective_conf = base_conf - penalty + escalation_bonus
            #
            # GRADUAL FADE: As regime_conf rises, penalty grows proportionally.
            # Counter-regime signals naturally sink in the execution order.
            # GRACEFUL ENTRY: New counter-regime signals enter with their base conf
            # minus penalty. If regime is weak (conf < 60), penalty is small (≤24pts).
            # Regime check: counter-trend signals are allowed but de-escalated.
            # Both directions can coexist when the regime is unclear.
            #
            # Regime from hotset.json (enriched by signal_compactor at compaction time).
            # Per-coin regime was looked up once at compaction time — no per-token
            # get_regime() calls needed here.
            _regime = hot_sig.get('regime', 'NEUTRAL')
            _regime_conf = hot_sig.get('regime_conf', 0)
            _survival_rounds = hot_sig.get('survival_round', hot_sig.get('rounds', 1))
            if _regime not in ('NEUTRAL', '') and _regime_conf > 50:
                if (_regime in ('LONG_BIAS', 'LONG') and direction == 'SHORT') or \
                   (_regime in ('SHORT_BIAS', 'SHORT') and direction == 'LONG'):
                    # Base penalty: scales with regime strength, max 30 pts
                    penalty = min(int(_regime_conf * 0.4), 30)
                    # Escalation bonus: each survival round partially forgives penalty
                    # A signal that's survived 3 rounds against a 95% regime has proven
                    # it can hold — reward that with +6 pts back
                    escalation = min(_survival_rounds * 2, 10)
                    effective_penalty = max(penalty - escalation, 0)
                    confidence -= effective_penalty
                    if effective_penalty > 0:
                        log(f'  🧊 [REGIME] {token} {direction}: {penalty}pt penalty → -{escalation}pt survival bonus = {effective_penalty}net (conf {hot_sig["confidence"]:.0f}%→{confidence:.0f}%, regime={_regime} {_regime_conf:.0f}%, rounds={_survival_rounds})')
            # ── NEUTRAL MARKET PENALTY ─────────────────────────────────────────────
            # No regime conviction = no market edge. Apply a mild flat penalty
            # to ensure only the strongest signals (high base conf + good wave/speed)
            # survive. Milder than counter-regime penalty (max 30pt) since the
            # compactor already applied trend_alignment_mult at scoring stage.
            elif _regime == 'NEUTRAL':
                neutral_penalty = 10  # flat 10 pts — enough to filter weak entries
                # Survival round forgiveness: each round proves the signal holds in
                # directionless market, reduce penalty by 2 pts (cap at 6)
                neutral_escalation = min(_survival_rounds * 2, 6)
                effective_neutral = max(neutral_penalty - neutral_escalation, 0)
                confidence -= effective_neutral
                if effective_neutral > 0:
                    log(f'  🌐 [NEUTRAL] {token} {direction}: -{neutral_penalty}pt → -{neutral_escalation}pt survival = {effective_neutral}net (conf {hot_sig["confidence"]:.0f}%→{confidence:.0f}%)')

            # ── TOKEN-LEVEL REGIME CHECK (z_score_tier) — INERT, do not trust it ──
            # DESIGN: local bottom -> LONG ideal / SHORT -20pt; local top -> SHORT
            # ideal / LONG -20pt (graceful de-escalation over survival rounds).
            # INERT SINCE INCEPTION — verified 2026-11-28 (brain_auditor #312), 3 defects:
            #   (1) KEY ABSENT: hot_sig is flat hotset.json; signal_compactor writes
            #       z_score at 4 sites and NEVER z_score_tier -> _z_tier always ''.
            #   (2) VOCAB (latent): the producer that does write z_score_tier
            #       (signal_schema.py:475) emits {extreme_high,high,neutral,low,
            #       extreme_low} — signals table 13,403 rows, 0 'rising'/'falling';
            #       those two are momentum_cache.z_direction, a different field.
            #   (3) GUARD (latent): _momentum is momentum_score (numeric, :4071), so
            #       `_momentum in ('bottoming','neutral')` could never be True.
            # EVIDENCE: 0 `[Z-SCORE]` lines in logs/pipeline.log + all rotated archives.
            # DO NOT "just fix" it: the cell this gate would block (z_score_tier='high'
            # x LONG, PG 30d) is n=80 / -2.15 / fisher p=0.073 = FAILS the p<0.05 bar
            # (14d p=0.231; fk14 9.2%; 5/5 weeks negative). Enabling a non-significant
            # cell is the failure mode this repo bans. Re-measure: disposition
            # zscore-long-gate-deadcode (due 2026-12-05). z IS guarded elsewhere:
            # Z-FLIP :5642, CHASE_ZSCORE_MAX :6478, ACCEL-V3/V4 :5813/:5945.

            # ── SINGLE-SOURCE hzscore FILTER ────────────────────────────────────
            # hzscore is combo-only, never solo. Must have pct-hermes (or vel-hermes)
            # merged to pass. source='hzscore' = bare hzscore, no confluence → block.
            if sig_src == 'hzscore':
                log(f'  🚫 [HOT-SET] {token} {direction} BLOCKED: hzscore (combo-only, no confluence)')
                continue

            # APPROVAL IS NOW THE SOLE RESPONSIBILITY OF signal_compactor.py (every 5 min).
            # _run_hot_set() is READ-ONLY here — it enforces hot-set eligibility
            # (blacklist, cooldown, position checks) but never writes APPROVED.
            # decider_run.main() picks the best APPROVED signals for execution
            # based on survival rounds + confidence, using the ranking step below.
    except Exception as e:
        import traceback; traceback.print_exc()
        log(f'HOT-SET error: {e}')
    finally:
        conn.close()

    # READ-ONLY: never writes APPROVED — signal_compactor.py is sole approval authority.
    return 0

# Exec-precheck refusal family (CEO consult 20261029T0300, T sign-off): deterministic
# local checks at decider :2393-2571 (knife/hard/soft RSI floors, midband, ceilings,
# MAXXED vol, stale/RSI-exception fail-closed) + brain-side rejects containing
# 'BANANA lesson' / 'extreme oversold'. NOT infrastructure failures.
_POLICY_REFUSAL_MARKERS = (
    'RSI knife floor', 'RSI hard floor', 'RSI floor', 'SHORT mid-band',
    'RSI ceiling', 'RSI hard ceiling', 'MAXXED vol', 'stale candles',
    'RSI check exception', 'BANANA lesson', 'extreme oversold',
    # LONG-BYPASS-SHORT-BIAS-BLOCK (2026-11-04): regime-conditional refusal —
    # clears when the coin's 4h regime leaves SHORT_BIAS, so it must not feed
    # the 2-fails->1h cooldown (same class as the RSI floors above).
    'LONG bypass blocked in SHORT_BIAS',
)


def _is_policy_refusal(msg: str) -> bool:
    """True when a trade-failed msg is an exec-policy refusal (no cooldown credit).

    COO-APPROVED-TO-FLIP 2026-10-29 (see HOTSET_FAIL_COUNT_POLICY_REFUSALS): these
    refusals clear when RSI/conditions recover — recording them fed the 2-fails→1h
    cooldown and locked tokens out exactly when the band reopened (WLFI refused at
    28.7 then skipped at 46.1; BTC SHORT 2 knife refusals 02:59-03:02 -> locked).
    Substring match so brain-side reject texts classify too. Infra failures
    (brain/HL API, notional, position-exists, timeout, websocket) contain none of
    these markers and MUST keep counting (BUG-049 backstop)."""
    if not msg:
        return False
    return any(p in str(msg) for p in _POLICY_REFUSAL_MARKERS)


def _record_hotset_failure(token: str, direction: str, failures: dict):
    """Record a failed trade for back-to-back cooldown tracking.

    CEO UNCLOG-2 #2 (consult 20261024T154339Z, T directive 2026-10-24 15:40):
    called ONLY from the trade-failed (brain execution) branch — the BUG-049
    backstop. Quality/refusal paths (LOSERS-BLOCK, HARD-BLOCK, ZSCORE-GATE,
    TOUCH-CAP/GATE, overextended, momentum-exhaustion, trap, hzscore, stale)
    must NOT count: their refusals were recorded as "failures", 2 refusals →
    a 1h token+direction cooldown mid-dump (BTC 10-24: the only 2 actionable
    BTC SHORTs became the 2 failures that then locked the signal out for ~58min).
    """
    now = time.time()
    if token not in failures:
        failures[token] = {'LONG': {'count': 0, 'last': 0}, 'SHORT': {'count': 0, 'last': 0}}
    dir_data = failures[token].setdefault(direction, {'count': 0, 'last': 0})
    dir_data['count'] = dir_data.get('count', 0) + 1
    dir_data['last'] = now
    _save_hotset_failures(failures)


def _get_token_zscore(token: str) -> float:
    """
    Get z-score for a token. Returns 0.0 (signal_gen removed — dead import).
    """
    return 0.0


def _check_counter_trend_trap(token: str, direction: str, regime: str = 'NEUTRAL', regime_conf: float = 0) -> tuple:
    """
    SPEED FEATURE: Counter-trend trap detection.
    PENALTY not block: strong signals survive despite counter-trend setup.

    Returns (penalty: int, reason: str) — penalty=0 means no counter-trend penalty.
    Only penalized if: is_stale=True AND z_score direction contradicts regime.

    Args:
        token, direction: trade parameters
        regime: pre-computed per-coin regime from hotset.json (avoids get_regime() call)
        regime_conf: pre-computed regime confidence from hotset.json
    """
    if speed_tracker_dr is None:
        return 0, ''

    spd = speed_tracker_dr.get_token_speed(token)
    if not spd or not spd.get('is_stale'):
        return 0, ''

    z_score = _get_token_zscore(token)

    if regime_conf < 60:
        return 0, ''

    # Counter-trend trap: stale token near bottom of range trying to go SHORT
    # (z<0 = price near local bottom, but regime says SHORT = catching falling knife)
    if regime in ('SHORT_BIAS', 'SHORT') and z_score < 0:
        penalty = min(int(regime_conf * 0.4), 30)
        return penalty, f'counter_trend_trap: stale+z<0+short_regime(z={z_score:+.2f})'
    if regime in ('LONG_BIAS', 'LONG') and z_score > 0:
        penalty = min(int(regime_conf * 0.4), 30)
        return penalty, f'counter_trend_trap: stale+z>0+long_regime(z={z_score:+.2f})'

    return 0, ''


# ─── Volume Cache Warm-Up ────────────────────────────────────────────────────────
def _warmup_volume_cache():
    """
    Pre-fetch HL volume data for all tokens with open positions.
    Runs in a background thread — does NOT block decider-run pipeline.
    Writes to the shared volume_cache.json so position_manager reads it
    warm on the same pipeline cycle.
    """
    import threading

    def _background_warmup():
        try:
            from position_manager import (
                _fetch_volume_data, _load_volume_cache, _save_volume_cache,
                VOLUME_CACHE_FILE, VOLUME_CACHE_TTL
            )
            import time as _time
        except Exception as e:
            log(f"[Volume Warmup] import failed: {e}")
            return

        try:
            conn = psycopg2.connect(**BRAIN_DB_DICT)
            cur = conn.cursor()
            cur.execute("SELECT DISTINCT token FROM trades WHERE status = 'open' AND server = 'Hermes'")
            open_tokens = [r[0].upper() for r in cur.fetchall()]
            conn.close()
        except Exception as e:
            log(f"[Volume Warmup] failed to get open tokens: {e}")
            return

        if not open_tokens:
            return

        cache = _load_volume_cache()
        now = time.time()
        fresh_tokens = [t for t in open_tokens
                        if cache.get(t) and (now - cache[t].get("ts", 0)) < VOLUME_CACHE_TTL]
        tokens_to_fetch = [t for t in open_tokens if t not in fresh_tokens]
        if not tokens_to_fetch:
            return  # all already fresh

        fetched = errors = 0
        for token in tokens_to_fetch:
            try:
                data = _fetch_volume_data(token)
                if data:
                    cache[token] = data
                    fetched += 1
                else:
                    errors += 1
            except Exception:
                errors += 1

        if cache:
            _save_volume_cache(cache)
        log(f"[Volume Warmup] {fetched} fetched, {errors} errors ({len(open_tokens)} open tokens)")

    t = threading.Thread(target=_background_warmup, daemon=True)
    t.start()
    # Don't join — let it run in background while pipeline proceeds


# ─── BTC-CRASH continuum override (SHARED) + fade post-flip shadow ───────────
# Extracted 2026-11-04 (CEO hail-mary item 7, registry fade-btc-crash-postflip)
# so the LOG-ONLY post-flip shadow below evaluates the SAME continuum rules the
# live gate uses — one source of truth instead of a duplicated decision block.

def _continuum_allows_crash_bypass(row, direction):
    """PURE predicate: does BTC continuum structure let `direction` bypass the
    BTC-CRASH filter? row = (market_phase, linreg_direction, ema300_position)
    or None.

    Rules are exactly the brain_auditor 2026-10-06 fixes that used to live
    inline in the exec-loop crash gate (F2 'AT' transitional + bare-phase
    tightening): LONG = (RECOVERY/NEUTRAL and not LEAN_BEAR/BEAR) OR
    (CALM and LEAN_BULL/BULL and ABOVE/AT) OR (LEAN_BULL/BULL and ABOVE/AT);
    SHORT = DECLINING OR (CALM/RECOVERY and LEAN_BEAR/BEAR and BELOW).
    No DB access, no logging, no side effects — fails safe to False.
    Equivalence to the pre-extraction inline block probed 2026-11-04 over the
    full phase x linreg x ema x direction matrix (all equal)."""
    try:
        d = (direction or '').upper()
        if not row or d not in ('LONG', 'SHORT'):
            return False
        _p, _l, _e = row[0], row[1], row[2]
        if d == 'LONG':
            return bool(
                (_p in ('RECOVERY', 'NEUTRAL') and _l not in ('LEAN_BEAR', 'BEAR')) or
                (_p == 'CALM' and _l in ('LEAN_BULL', 'BULL') and _e in ('ABOVE', 'AT')) or
                (_l in ('LEAN_BULL', 'BULL') and _e in ('ABOVE', 'AT')))
        return bool(
            _p == 'DECLINING' or
            (_p in ('CALM', 'RECOVERY') and _l in ('LEAN_BEAR', 'BEAR') and _e == 'BELOW'))
    except Exception:
        return False


def _fetch_btc_continuum_row():
    """Latest BTC continuum row (market_phase, linreg_direction, ema300_position)
    — shared by the live crash gate and the fade post-flip shadow. Returns None
    on ANY error (fail-open = no override); connection closed in finally (house
    convention: no SQLite leaks)."""
    _conn = None
    try:
        _db = os.path.join(os.environ.get('HERMES_DATA', '/root/.hermes/data'), 'continuum.db')
        _conn = sqlite3.connect(_db, timeout=3)
        return _conn.execute(
            "SELECT market_phase, linreg_direction, ema300_position "
            "FROM continuum_states WHERE token='BTC' ORDER BY ts DESC LIMIT 1"
        ).fetchone()
    except Exception:
        return None
    finally:
        if _conn:
            try:
                _conn.close()
            except Exception:
                pass


_CONT_ROW_UNSET = object()  # sentinel: "caller did not pass a pre-fetched continuum row"


def _fade_crash_postflip_shadow(token, source, pre_direction, live_verdict, crash,
                                stage='inversion', cont_row=_CONT_ROW_UNSET):
    """[FADE-CRASH-POSTFLIP-SHADOW] — LOG-ONLY post-flip crash verdict.

    Registry: fade-btc-crash-postflip (kind=wiring, disposition FIX-SHADOW);
    wired 2026-11-04 as CEO hail-mary item 7; deadline moved 11-05 -> 11-06 so
    the registered 24h read can actually happen.

    WHY: the exec-loop BTC-CRASH gate (the ACTUAL enforcement point —
    _run_hot_set()'s identical gate is cosmetic and cannot kill a trade)
    evaluates the signal's ORIGINAL direction, while the fade flip
    (_apply_inversion / CONTRARIAN-LIVE) happens LATER in the SAME iteration.
    Autopsy RC2: 7 wrong-side SHORT kills of would-be faded LONGs + 9 mirror
    evasions of the LONG-side block. This line records BOTH verdicts for faded
    candidates so the 24h read can judge direction-coherence.

    ARGs:
      stage      'crash-gate' = emitted inside the gate on an observed KILL
                              (candidate stops right there);
                 'inversion' = emitted after _apply_inversion on an observed
                              ALLOW — BEFORE ~30 downstream gates, so a line
                              here is NOT proof the entry executed. The 11-06
                              read must join signals.executed for fill counts
                              (bug_hunter 2026-11-04 MED-2).
      cont_row   optional pre-fetched continuum row (KILL side passes the row
                 the LIVE gate just used -> no second DB read, no TOCTOU).
                 Default = fetch it here (ALLOW side has none in scope).

    CONTRACT (read before touching): LOG-ONLY — it blocks nothing, allows
    nothing, never touches skipped/failures/mark_signal_executed/decision
    state, and raises nothing (any exception => no log, no behavior change).
    Its only side effects are the log line itself (appends logs/pipeline.log
    via hermes_log.log, which also sets hermes_log._LAST_LOG_MSG — the reason
    this call is placed AFTER mark_signal_executed on the KILL side) and at
    most one read-only continuum.db query (sqlite3.connect creates an empty
    db file if it is missing — same as the pre-existing live code).
    The pre-flip verdict stays authoritative: registry default_action = KEEP
    pre-flip behavior until the CEO flips it on evidence. Scope = fade candidates
    only (_contrarian_live_hit) — this entry is registered about faded entries;
    static/dynamic/legacy inversion types are deliberately out of scope, so a
    hoist-wide fix would cover MORE than this collector measures (documented in
    the registry notes for the 11-06 read)."""
    try:
        if not _contrarian_live_hit(source):
            return
        # The candidate must be one that could actually reach _apply_inversion:
        # validate_source() rewrites blacklisted sources to 'unknown' (those get
        # skipped at the source-validation gate and can never become a faded
        # entry), so they must not count toward the registry's would-kill tally.
        # Fail-safe: if the check itself errors, keep logging — this is a
        # log-only collector, never a gate.
        try:
            from signal_schema import validate_source
            if validate_source(source) == 'unknown':
                return
        except Exception:
            pass
        pre = (pre_direction or '').upper()
        if pre not in ('LONG', 'SHORT'):
            return
        post = 'SHORT' if pre == 'LONG' else 'LONG'
        if crash is None:
            log(f'  👻 [FADE-CRASH-POSTFLIP-SHADOW] {token} {source}: fade {pre}->{post} | '
                f'live pre-flip verdict={live_verdict} (authoritative) | shadow post-flip verdict=UNKNOWN '
                f'(crash filter errored this cycle) | stage={stage} | log-only, no behavior change')
            return
        blocked = bool(getattr(crash, 'blocked', False))
        block_dir = (getattr(crash, 'blocked_direction', '') or '')
        post_dir_match = (not block_dir) or (post == block_dir.upper())
        post_override = False
        if blocked and post_dir_match:
            # continuum bypass for the FLIPPED direction, judged by the SAME rules
            # (and, on the KILL side, the SAME row) the live gate just used
            _row = cont_row if cont_row is not _CONT_ROW_UNSET else _fetch_btc_continuum_row()
            post_override = _continuum_allows_crash_bypass(_row, post)
        post_kill = bool(blocked and post_dir_match and not post_override)
        sev = str(getattr(crash, 'severity', '') or 'clear')
        layer = str(getattr(crash, 'layer', '') or '')
        post_txt = 'WOULD-KILL' if post_kill else 'WOULD-ALLOW'
        # crash=BLOCKED(...)/crash=clear is the machine-readable field the 11-06
        # read filters on (bug_hunter MED-3: crash=clear lines are proof-of-life
        # and would otherwise inflate any coherence ratio toward 100%).
        crash_txt = (f'BLOCKED:{sev}/{layer}' if layer else f'BLOCKED:{sev}') if blocked else 'clear'
        coherent_txt = 'YES' if ((live_verdict == 'KILL') == post_kill) else 'NO'
        log(f'  👻 [FADE-CRASH-POSTFLIP-SHADOW] {token} {source}: fade {pre}->{post} | '
            f'live pre-flip verdict={live_verdict} (authoritative — pre-flip default keeps operating) | '
            f'shadow post-flip verdict={post_txt} | crash={crash_txt} '
            f'block_dir={block_dir.upper() or "ALL"} post_override={"yes" if post_override else "no"} | '
            f'stage={stage} coherent={coherent_txt} — log-only, no behavior change')
    except Exception:
        pass


# ─── Main Run ────────────────────────────────────────────────────

def _same_direction_open(token: str, direction: str) -> bool:
    """True when an open DB row exists for THIS token+direction (the
    trendline add exemption's scope — the opposite direction must keep
    the original skip: HL nets one position per coin, an opposite open
    would flip it while the DB records two opposing rows). DB errors
    return False = no exemption (fail-closed — the code is authoritative,
    this prose matches it as of the round-3 audit)."""
    try:
        from psycopg2 import connect as _pgc
        _c = _pgc(host='/var/run/postgresql', database='brain', user='postgres')
        _cu = _c.cursor()
        _cu.execute(
            "SELECT 1 FROM trades WHERE token=%s AND direction=%s AND status='open' "
            "AND (signal IS NULL OR signal NOT LIKE '%%-hedge') LIMIT 1",
            (token.upper(), direction.upper()))
        _row = _cu.fetchone()
        _cu.close(); _c.close()
        return _row is not None
    except Exception:
        # fail-CLOSED for the exemption: on a DB error we cannot prove a
        # same-direction row exists, so return False -> the caller keeps
        # the original skip (the docstring's contract; the audit caught the
        # inverted True which granted the exemption on error)
        return False


def run(dry_run=False):
    paper = not is_live_trading_enabled()
    mode = "LIVE" if not paper else "PAPER"
    log(f'=== Decider Run ({mode}) ===')
    init_db()

    # ── Warm-up volume cache ────────────────────────────────────────────────
    # Volume data is now seeded lazily inside position_manager on first call —
    # the cache file is shared across both scripts so it's already warm by the
    # time position_manager checks it. No blocking import or threading needed.

    # ── Checkpoint recovery ───────────────────────────────────────────────
    try:
        incomplete = detect_incomplete_run()
        if incomplete:
            log(f'[RECOVERY] Detected incomplete run from {incomplete.get("ts")}')
            last = checkpoint_read_last('trade_pending')
            if last:
                log(f'[RECOVERY] Last trade: {last.get("token")} {last.get("direction")}')
            checkpoint_write('decider_recovery_complete', {'workflow_state': 'IDLE'})
    except Exception as e:
        log(f'[RECOVERY] Check failed: {e}')

    # Run hot-set auto-approver every minute
    _run_hot_set()

    # Process delayed-entry signals first
    de_exec, de_exp = process_delayed_entries(paper=paper)

    # Check position count
    open_count = get_position_count()
    log(f'Open positions: {open_count}/{MAX_POS}')

    # ── Rate limit: minimum 15 seconds between new entries ─────────
    try:
        conn_rate = psycopg2.connect(**BRAIN_DB_DICT)
        c_rate = conn_rate.cursor()
        c_rate.execute("SELECT open_time FROM trades WHERE status='open' ORDER BY open_time DESC LIMIT 1")
        row = c_rate.fetchone()
        conn_rate.close()
        if row and row[0]:
            import datetime
            # DB column is timestamp without time zone (naive). Localize as UTC
            # so subtraction with timezone-aware now() works correctly.
            ts = row[0].replace(tzinfo=datetime.timezone.utc) if row[0].tzinfo is None else row[0]
            gap = (datetime.datetime.now(datetime.timezone.utc) - ts).total_seconds()
            if gap < 15:
                log(f'SKIP: Rate limit — last entry {gap:.0f}s ago (min 15s gap)')
                return 0, 0
    except Exception as e:
        import traceback; traceback.print_exc()
        log(f'Rate limit check failed (DB error): {e} — proceeding without rate limit')

    # Get approved signals
    # Clean up stale approvals before fetching (expire anything >1h old)
    stale = cleanup_stale_approved(hours=1)
    if stale > 0:
        log(f'Expired {stale} stale approved signals (>1h old)')

    approved = get_approved_signals(hours=24)
    log(f'Approved signals: {len(approved)}')

    # ── HOT-SET DISCIPLINE: NO BYPASS ─────────────────────────────────────
    # Every entry comes from the hot-set. The >=95% confluence fallback has been
    # removed — signals that haven't survived signal_compactor compaction do NOT execute.
    # If approved is empty, we wait for the next signal_compactor run to populate the hot-set.
    # This is the "no shortcuts" rule from surfing.md.

    # ── Confidence floor: reject signals below 50% ──────────────────────────
    # Lowered from 65% on 2026-04-11 — signals were being generated at 59-65% conf
    # but 100% blocked at execution gate, causing empty hotset and pipeline stall.
    # 50% is still a meaningful quality floor for pre-qualified hot-set tokens.
    # CEO 2026-10-10: lowered 50→40. Penalty gate counterfactual showed blocked
    # signals avg move +0.03% (noise). Penalty product still scales confidence —
    # unanimously-penalized trades (product <0.3) land at ~30% and stay blocked.
    MIN_EXEC_CONFIDENCE = 40

    # ── HOTSET_ENABLED bypass ──────────────────────────────────────────────
    # When HOTSET_ENABLED=False, skip the hot-set gate entirely.
    # Any PENDING signal passing blacklist/cooldown/regime checks can execute
    # immediately — no survival_rounds or hot-set compaction required.
    if not HOTSET_ENABLED:
        # Pull best PENDING signal per token+direction (skip APPROVED/hot-set gate)
        pending = get_pending_signals(hours=24)
        pending = [s for s in pending if s.get('confidence', 0) >= MIN_EXEC_CONFIDENCE]
        # Normalize pending signals to match approved signal schema (final_confidence)
        for s in pending:
            s['final_confidence'] = s.get('confidence', 0)
            s['source'] = s.get('source', 'bypass')
        # Score by confidence (no survival round filter)
        pending_sorted = sorted(pending, key=lambda s: s.get('final_confidence', 0), reverse=True)
        log(f'[HOTSET-BYPASS] {len(pending_sorted)} pending signals eligible (no hot-set gate)')
        # Reuse the same approved processing loop by substituting pending as approved
        approved = pending_sorted
    # Surfing gate: require signal to survive N hot-set cycles before executing.
    # Cycle 1: signal appears in hot-set for the FIRST time as APPROVED → survival_rounds=1
    # Cycle 2+: signal reappears as APPROVED → survival_rounds=2 → NOW eligible
    # Setting to 1 = signal must have survived at least 1 hot-set cycle (the "prove it" gate).
    # The original value of 2 was unachievable on first-pass signals.
    MIN_SURVIVAL_ROUNDS = 1
    # 2026-10-09 D3 (CEO GO 00:45): per-signal conf-floor logging — the 50%
    # floor previously rejected silently (only the aggregate "No signals above
    # 50%" line existed; which signals died at the floor was unrecoverable).
    # Log-only, filter behavior unchanged.
    for _s in approved:
        if _s.get('final_confidence', 0) < MIN_EXEC_CONFIDENCE:
            log(f"  🚫 [CONF-FLOOR] {_s.get('token','?')} {_s.get('direction','?')} "
                f"conf={_s.get('final_confidence',0):.0f}% < {MIN_EXEC_CONFIDENCE}% "
                f"(src={_s.get('source','?')})")
    approved = [s for s in approved if s.get('final_confidence', 0) >= MIN_EXEC_CONFIDENCE]
    if not approved:
        log(f'No signals above {MIN_EXEC_CONFIDENCE}% confidence — skipping execution')
        return 0, 0

    # ── Contrarian shadow logging (2026-10-13) ──────────────────────────────
    # When a signal classified as LOSER (30d WR<45% + unprofitable) reaches
    # execution, log what the contrarian trade WOULD have done. No execution.
    # Data collected by contrarian_shadow.py — evaluated after 48h.
    try:
        from contrarian_shadow import classify_signal as _cs_classify, log_contrarian_shadow as _cs_log
        for _s in approved:
            _cs_sig = _s.get('source', '') or ''
            _cs_cls = _cs_classify(_cs_sig)
            if _cs_cls == 'LOSER':
                # SHADOW-RECKONING #1: sources trading their fade LIVE must not also
                # record "would-contrarian" events — the counterfactual is now the real trade.
                if _contrarian_live_hit(_cs_sig):
                    continue
                _cs_log(
                    token=_s.get('token', '?'),
                    signal_name=_cs_sig,
                    original_direction=_s.get('direction', '?'),
                    entry_price=_s.get('price', 0) or get_current_price(_s.get('token', '?')) or 0,
                    confidence=_s.get('final_confidence', 0),
                    reason=f'would-contrarian (30d classification: LOSER)'
                )
                log(f"  📊 [CONTRARIAN-SHADOW] {_s.get('token','?')} {_s.get('direction','?')} "
                    f"src={_cs_sig} — classified LOSER, contrarian logged (SHADOW)")
    except Exception as _cs_e:
        log(f"  [WARN] Contrarian shadow failed: {_cs_e}", 'WARN')

    # ── Multi-factor execution ranking ─────────────────────────────────────────
    # PRIMARY: survival rounds — signals that survived more hot-set compaction cycles
    # have proven themselves against market volatility. Execute veterans first.
    # Secondary: final_confidence (includes hot_bonus = min(20, hot_rounds * 5)
    # Speed and z are NOT used here — they would incorrectly prioritize fresh high-speed
    # signals over proven survivors.
    def _exec_score(sig):
        conf = sig.get('final_confidence', 0)
        rounds = sig.get('hot_rounds', 0)  # survival rounds from DB (0 if never hot-set)
        # PRIMARY: survival rounds — most battle-tested signals execute first.
        # Secondary: confidence — higher quality within same round-tier.
        return (rounds, conf)  # rounds-first, confidence tiebreak

    # Override scoring for bypass mode: pure confidence sort (no hot-set rounds bias)
    if not HOTSET_ENABLED:
        def _exec_score(sig):
            return sig.get('final_confidence', 0)

    scored = sorted(approved, key=_exec_score, reverse=True)

    # Pre-build regime lookup from hotset.json for execution block.
    # signal_compactor writes regime+regime_conf to hotset.json at compaction time.
    _hotset_regime = {}
    try:
        import json as _json
        _hf_path = HOTSET_FILE
        with open(_hf_path) as _hf:
            for _s in _json.load(_hf).get('hotset', []):
                _hotset_regime[_s['token'].upper()] = (_s.get('regime', 'NEUTRAL'), _s.get('regime_conf', 0))
    except Exception:
        pass

    # Load current hot-set for execution gate check
    # NOTE: hot-set is reloaded on EACH iteration inside the loop, not once
    # at the top. This prevents a race where signal_compactor runs mid-loop
    # and writes a new hot-set that could allow previously-blocked tokens through.
    _current_hotset = []
    _hot_tokens = set()
    _hotset_regime = {}
    try:
        with open(HOTSET_FILE) as _hf:
            _hs_data = _json.load(_hf)
            _current_hotset = _hs_data.get('hotset', [])
            _hot_tokens = {_t['token'].upper() for _t in _current_hotset}
            for _s in _current_hotset:
                _hotset_regime[_s['token'].upper()] = (_s.get('regime', 'NEUTRAL'), _s.get('regime_conf', 0))
    except Exception:
        pass

    entered = 0
    skipped = 0
    failures = _load_hotset_failures()  # ponytail: loaded once per run, _run_hot_set() also loads independently
    _processed_tokens_this_run = set()
    _regime = 'NEUTRAL'  # default — overridden per-token in hotset loop above

    for i, sig in enumerate(scored):
        _crash_signal = None  # init per-signal (set in crash check below)

        # Re-load hot-set on each iteration — prevents race with signal_compactor
        # running mid-loop and updating hotset.json between signals
        try:
            with open(HOTSET_FILE) as _hf:
                _hs_data = _json.load(_hf)
                _current_hotset = _hs_data.get('hotset', [])
                _hot_tokens = {_t['token'].upper() for _t in _current_hotset}
                for _s in _current_hotset:
                    _hotset_regime[_s['token'].upper()] = (_s.get('regime', 'NEUTRAL'), _s.get('regime_conf', 0))
        except Exception:
            pass

        # ── DEBUG: Log every signal disposition ─────────────────────────────────
        sig_id = sig.get('signal_id')
        token = sig.get('token', '').upper()
        direction = sig['direction']
        # ponytail: merge final_confidence + volume_spike + penalty_product from hotset.json into sig dict (was 100% NULL)
        for _hs in _current_hotset:
            if _hs.get('token', '').upper() == token and _hs.get('direction', '').upper() == direction.upper():
                if sig.get('final_confidence') is None and _hs.get('final_confidence') is not None:
                    sig['final_confidence'] = _hs['final_confidence']
                if _hs.get('volume_spike') is not None:
                    sig['volume_spike'] = _hs['volume_spike']
                if _hs.get('penalty_product') is not None:
                    sig['penalty_product'] = _hs['penalty_product']
                break
        confidence = sig.get('final_confidence')
        # CEO Fix 1: penalty-gated execution — multiply confidence by max(product, 0.3)
        # Floor preserves mixed-signal trades; heavy penalty stacks (conf 93 × 0.3 = 28) block.
        # CEO 2026-10-09: hl_copy signals EXEMPT — quality filter (75%+ WR) already applied upstream.
        # Old penalty history poisons new qualified signals.
        source_for_penalty = sig.get('source', '')
        _pp = sig.get('penalty_product')
        if 'hl_copy' in (source_for_penalty or '') or 'jup_yolo' in (source_for_penalty or ''):
            _pp = None  # bypass penalty: quality-filtered copy + leaderboard mirror (proven uPnL conviction)
        if _pp is not None and confidence is not None:
            _raw_conf = confidence
            from hermes_constants import PENALTY_MULT_FLOOR as _pen_floor  # CEO 2026-10-13: 0.3→0.5
            _exec_mult = max(_pp, _pen_floor)  # CEO 2026-10-13: was hardcoded 0.3, now PENALTY_MULT_FLOOR
            confidence = confidence * _exec_mult
            sig['final_confidence'] = confidence
            if _pp < 1.0:
                log(f"  ⚖️ [PENALTY-GATE] {token} {direction}: conf {_raw_conf:.0f}×penalty_raw {_pp:.3f}×mult {_exec_mult:.3f}→exec {confidence:.1f}%")
            # FLOOR-ADMIT SHADOW 2026-10-15 brain_auditor — log-only. When PENALTY_MULT_FLOOR
            # (0.5 since Oct 13) raised the multiplier above the raw product, the trade only
            # reaches exec because of the floor. Counterfactual exec at 0.3 recorded so the
            # 0.5-vs-0.3 cohort can be aged with real PnL before any floor decision.
            # Zero trading impact — never raises/lowers confidence, never blocks.
            if _pp < _exec_mult:
                try:
                    # counterfactual at the pre-Oct-13 floor (0.3): raw product still wins if > 0.3
                    _exec_at_floor_03 = _raw_conf * max(_pp, 0.3)
                    # pp-conditional floor counterfactual (brain_auditor 2026-10-17 creative):
                    # pp<0.10 (catastrophic combo history) -> floor 0.3; pp>=0.10 -> floor 0.5 (current).
                    # Zero behavior — log-only so CEO floor decision has the third option quantified.
                    _cond_floor = 0.3 if _pp < 0.10 else 0.5
                    _exec_at_pp_cond = _raw_conf * max(_pp, _cond_floor)
                    with open(os.path.join(HERMES_DATA, 'floor_admit_shadow.jsonl'), 'a') as _f:
                        _f.write(json.dumps({
                            'ts': time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime()),
                            'token': token, 'direction': direction,
                            'source': source_for_penalty,
                            'raw_conf': round(_raw_conf, 1),
                            'penalty_raw': round(_pp, 3),
                            'exec_mult': round(_exec_mult, 3),
                            'exec_conf': round(confidence, 1),
                            'exec_conf_at_floor_03': round(_exec_at_floor_03, 1),
                            'exec_conf_at_pp_cond': round(_exec_at_pp_cond, 1),
                            'pp_cond_would_block': bool(_exec_at_pp_cond < MIN_EXEC_CONFIDENCE <= confidence),
                            'floor_admitted': bool(_exec_at_floor_03 < MIN_EXEC_CONFIDENCE <= confidence),
                        }) + '\n')
                except Exception as _e:
                    log(f"  ⚠️ [FLOOR-SHADOW-WRITE-FAIL] {token} {direction}: {_e}")  # shadow must never break execution
        # CEO Fix 1: re-check AFTER penalty multiplication (initial filter at :3227 used raw conf)
        # DRIFT/HAZARD brain_auditor 2026-10-25 (#146) — this is NOT the final cutoff:
        # three reductions run after it and their result is what brain.py stores as
        # trades.confidence — WRONG_SIDE_PENALTY :4308, CTX-GATE WARN :4811 (-20 typical),
        # LOSERS_CONF_PENALTY :4856 (-50). 14d: 58/58 trades stored below 40 were >=40
        # here (avg divergence +18.2), gate-time conf<30 over 30d = 0/649 while
        # stored conf<30 = 56. Any confidence floor calibrated on `trades.confidence`
        # (see brain/fk_definitions.md) MUST be enforced AFTER :4856 or it is a
        # structural no-op. _signal_metadata.final_confidence = this site's value.
        # Reproduce: python3 brain/analysis/conf_field_semantics_2026-10-25.py --selfcheck
        if confidence is not None and confidence < MIN_EXEC_CONFIDENCE:
            log(f'  🚫 [PENALTY-BLOCK] {token} {direction} BLOCKED — exec_conf {confidence:.1f}% < {MIN_EXEC_CONFIDENCE}% after penalty product')
            if sig_id:
                mark_signal_executed(token, direction, 'SKIPPED', signal_id=sig_id)
            skipped += 1
            continue
        source = sig.get('source', '')
        in_hotset = token in _hot_tokens
        log(f"[DECIDER-LOOP] #{i+1} {token} {direction} conf={confidence} hotset={'YES' if in_hotset else 'NO'} src={source[:60]}")
        # HOT-SET DISCIPLINE: execution REQUIRES token to be in hotset.json.
        # signal_compactor is the sole approval authority — signals not in hotset
        # have not passed compaction and must NOT execute.
        if not in_hotset:
            log(f'  🚫 [EXEC-BLOCK] {token} {direction} NOT in hot-set — bypass attempt blocked')
            if sig_id:
                mark_signal_executed(token, direction, 'SKIPPED', signal_id=sig_id)
            skipped += 1
            continue

        # ── DISABLED-COMPONENT guard (defense-in-depth) ──────────────────────
        # signal_compactor has this check, but decider_run.py processes signals
        # from the hot-set which may contain stale entries from before a kill flag
        # was set. Catches killed signals (e.g. MOVER_PLUS_ENABLED=False) that
        # bypassed signal_compactor due to race conditions.
        source_parts = [p.strip() for p in source.split(',') if p.strip()]
        if any(is_component_disabled(p) for p in source_parts):
            log(f'  🚫 [DISABLED-COMPONENT] {token} {direction} src="{source}" — skipping disabled signal')
            if sig_id:
                mark_signal_executed(token, direction, 'SKIPPED', signal_id=sig_id)
            skipped += 1
            continue

        # BUG-FIX (2026-05-15): Skip if this token was already processed in this pipeline run.
        # Hot-set can have duplicate token+direction entries via signal_compactor.
        # PostgreSQL duplicate check reads pre-run state — two approved signals for the same
        # token in the same run would both pass. This set tracks tokens processed in THIS run.
        if token in _processed_tokens_this_run:
            log(f'  [SKIP] {token} {direction} — already processed in this pipeline run')
            if sig_id:
                mark_signal_executed(token, direction, 'SKIPPED', signal_id=sig_id)
            skipped += 1
            continue
        _processed_tokens_this_run.add(token)

        # BUG-26: extract signal_id for atomic claim BEFORE any trade execution.
        # This prevents double-execution when multiple scripts run same minute.
        sig_id = sig.get('signal_id')

        # ── BTC-CRASH FILTER (defense-in-depth in exec loop) ─────────────────
        # _run_hot_set() is READ-ONLY and can't block execution. This check in the
        # main exec loop is the actual enforcement point. Without this, BTC-CRASH
        # "BLOCKED" logs are cosmetic — trades execute anyway. (BANANA 09-08 loop)
        try:
            from btc_crash_filter import check_crash
            _crash = check_crash()
            _crash_signal = _crash  # expose to metadata injection below
            if _crash.blocked:
                _block_dir = getattr(_crash, 'blocked_direction', None) or ''
                if not _block_dir or direction.upper() == _block_dir.upper():
                    # CONTINUUM OVERRIDE: allow signal if BTC structure is bullish
                    # LOGIC EXTRACTED 2026-11-04 (CEO hail-mary item 7, registry
                    # fade-btc-crash-postflip) into _fetch_btc_continuum_row() +
                    # _continuum_allows_crash_bypass() so the LOG-ONLY
                    # [FADE-CRASH-POSTFLIP-SHADOW] shadow judges the FLIPPED
                    # direction by the identical rules. Behavior unchanged: same
                    # row, same predicate, same [BTC-CRASH-OVERRIDE] log line.
                    _continuum_override = False
                    try:
                        _cont_row = _fetch_btc_continuum_row()
                        if _continuum_allows_crash_bypass(_cont_row, direction):
                            _continuum_override = True
                            log(f'  ✅ [BTC-CRASH-OVERRIDE] {token} {str(direction).upper()} — continuum says {_cont_row[0]}+{_cont_row[1]}+{_cont_row[2]}, allowing despite crash filter')
                    except Exception:
                        pass
                    if not _continuum_override:
                        log(f'  🚨 [BTC-CRASH] {token} {direction} BLOCKED — {_crash.severity}: {_crash.reason}')
                        if sig_id:
                            mark_signal_executed(token, direction, 'SKIPPED', signal_id=sig_id)
                        skipped += 1
                        # ── FADE POST-FLIP CRASH SHADOW (LOG-ONLY, hail-mary item 7) ──
                        # PLACED AFTER mark_signal_executed on purpose (bug_hunter
                        # 2026-11-04 MED-1): log() sets hermes_log._LAST_LOG_MSG, and
                        # mark_signal_executed(reason=None) persists that as
                        # signals.decision_reason — logging the shadow line FIRST would
                        # overwrite the real crash reason for this signal. Live verdict
                        # here is an observed KILL on the PRE-flip direction; the shadow
                        # line records what the same verdict would be for the FADED
                        # (post-flip) direction, judged with the SAME continuum row the
                        # live gate just read. Nothing after this call changes.
                        _fade_crash_postflip_shadow(
                            token, source, direction, 'KILL', _crash,
                            stage='crash-gate',
                            cont_row=locals().get('_cont_row', _CONT_ROW_UNSET))
                        continue
        except Exception as _e:
            log(f'  ⚠️ [BTC-CRASH] filter error in exec loop: {_e} (fail-open)')

        # NOTE (hail-mary item 7): the "crash verdict = ALLOW" side of the fade
        # post-flip shadow is logged LATER, right after _apply_inversion — only
        # there do we know the candidate really flipped (and with the validated
        # source). The KILL side is logged above, inside the gate, because those
        # candidates never reach inversion.

        # ── Layer 3: Kill-Switch Execution Gate ────────────────────────────────
        # This is the FINAL gate before execution — even if a signal survived
        # add_signal() (Layer 2), it gets stopped here if its *_ENABLED flag is False.
        try:
            from hermes_constants import (
                PCT_HERMES_ENABLED, PCT_HERMES_PLUS_ENABLED, PCT_HERMES_MINUS_ENABLED,
                VEL_HERMES_ENABLED, VEL_HERMES_PLUS_ENABLED, VEL_HERMES_MINUS_ENABLED,
                HZSCORE_ENABLED, HZSCORE_PLUS_ENABLED, HZSCORE_MINUS_ENABLED,
                HMACD_ENABLED, HMACD_PLUS_ENABLED, HMACD_MINUS_ENABLED,
                MTF_MOMENTUM_ENABLED, MTF_MOMENTUM_PLUS_ENABLED, MTF_MOMENTUM_MINUS_ENABLED,
                PHASE_ACCEL_ENABLED, PHASE_ACCEL_PLUS_ENABLED, PHASE_ACCEL_MINUS_ENABLED,
                FAST_MOMENTUM_ENABLED, FAST_MOMENTUM_PLUS_ENABLED, FAST_MOMENTUM_MINUS_ENABLED,
                RS_ENABLED, GAP_300_ENABLED, GAP_300_PLUS_ENABLED, GAP_300_MINUS_ENABLED,
                MA_CROSS_ENABLED, MA_CROSS_PLUS_ENABLED, MA_CROSS_MINUS_ENABLED,
                MA_CROSS_5M_ENABLED, MA_CROSS_5M_PLUS_ENABLED, MA_CROSS_5M_MINUS_ENABLED,
                HH_HL_ENABLED, GUPPY_ENABLED, MACD_ACCEL_ENABLED,
                TREND_PURITY_ENABLED, EMA9_SMA20_ENABLED,
                R2_REV_ENABLED, R2_TREND_ENABLED,
                VOLUME_HL_ENABLED, MA300_CANDLE_ENABLED,
                ATR_COMPRESSION_ENABLED, EXHAUSTION_ENABLED,
                BB_BOUNCE_ENABLED,
            )
            _skip_signal = False
            _components = source.split(',')
            for _comp in _components:
                if _comp == 'pct-hermes+' and not PCT_HERMES_PLUS_ENABLED:
                    log(f'  SKIP {token} {direction}: PCT_HERMES_PLUS_ENABLED=False')
                    skipped += 1; _skip_signal = True; break
                if _comp == 'pct-hermes-' and not PCT_HERMES_MINUS_ENABLED:
                    log(f'  SKIP {token} {direction}: PCT_HERMES_MINUS_ENABLED=False')
                    skipped += 1; _skip_signal = True; break
                if _comp == 'pct-hermes' and not PCT_HERMES_ENABLED:
                    log(f'  SKIP {token} {direction}: PCT_HERMES_ENABLED=False')
                    skipped += 1; _skip_signal = True; break
                if _comp == 'vel-hermes+' and not VEL_HERMES_PLUS_ENABLED:
                    log(f'  SKIP {token} {direction}: VEL_HERMES_PLUS_ENABLED=False')
                    skipped += 1; _skip_signal = True; break
                if _comp == 'vel-hermes-' and not VEL_HERMES_MINUS_ENABLED:
                    log(f'  SKIP {token} {direction}: VEL_HERMES_MINUS_ENABLED=False')
                    skipped += 1; _skip_signal = True; break
                if _comp == 'hzscore+' and not HZSCORE_PLUS_ENABLED:
                    log(f'  SKIP {token} {direction}: HZSCORE_PLUS_ENABLED=False')
                    skipped += 1; _skip_signal = True; break
                if _comp == 'hzscore-' and not HZSCORE_MINUS_ENABLED:
                    log(f'  SKIP {token} {direction}: HZSCORE_MINUS_ENABLED=False')
                    skipped += 1; _skip_signal = True; break
                if _comp == 'hmacd+' and not HMACD_PLUS_ENABLED:
                    skipped += 1; _skip_signal = True; break
                if _comp == 'hmacd-' and not HMACD_MINUS_ENABLED:
                    skipped += 1; _skip_signal = True; break
                if _comp in ('gap-300+', 'gap300-5m+') and not GAP_300_PLUS_ENABLED:
                    log(f'  SKIP {token} {direction}: GAP_300_PLUS_ENABLED=False')
                    skipped += 1; _skip_signal = True; break
                if _comp in ('gap-300-', 'gap300-5m-') and not GAP_300_MINUS_ENABLED:
                    log(f'  SKIP {token} {direction}: GAP_300_MINUS_ENABLED=False')
                    skipped += 1; _skip_signal = True; break
                if _comp == 'ma_cross+' and not MA_CROSS_PLUS_ENABLED:
                    log(f'  SKIP {token} {direction}: MA_CROSS_PLUS_ENABLED=False')
                    skipped += 1; _skip_signal = True; break
                if _comp == 'ma_cross-' and not MA_CROSS_MINUS_ENABLED:
                    log(f'  SKIP {token} {direction}: MA_CROSS_MINUS_ENABLED=False')
                    skipped += 1; _skip_signal = True; break
                if _comp == 'ma_cross_5m+' and not MA_CROSS_5M_PLUS_ENABLED:
                    log(f'  SKIP {token} {direction}: MA_CROSS_5M_PLUS_ENABLED=False')
                    skipped += 1; _skip_signal = True; break
                if _comp == 'ma_cross_5m-' and not MA_CROSS_5M_MINUS_ENABLED:
                    log(f'  SKIP {token} {direction}: MA_CROSS_5M_MINUS_ENABLED=False')
                    skipped += 1; _skip_signal = True; break
                if _comp == 'r2_rev' and not R2_REV_ENABLED:
                    log(f'  SKIP {token} {direction}: R2_REV_ENABLED=False')
                    skipped += 1; _skip_signal = True; break
                if _comp == 'fast-momentum-' and not FAST_MOMENTUM_MINUS_ENABLED:
                    log(f'  SKIP {token} {direction}: FAST_MOMENTUM_MINUS_ENABLED=False')
                    skipped += 1; _skip_signal = True; break
                if _comp == 'bb_bounce' and not BB_BOUNCE_ENABLED:
                    log(f'  SKIP {token} {direction}: BB_BOUNCE_ENABLED=False')
                    skipped += 1; _skip_signal = True; break
        except ImportError:
            pass  # hermes_constants not available — skip gate

        if _skip_signal:
            continue

        # V2 (2026-08-29): Get current price first (needed for staleness check)
        price = sig.get('price') or get_current_price(token)

        # Track staleness + gap for _signal_metadata recording
        _staleness_min = None
        _gap_at_entry = None

        if not price:
            log(f'SKIP: {token} — no price available')
            skipped += 1
            continue

        # V2 (2026-08-29): Signal staleness check — block if signal too old or price drifted
        # (M1e fix: initialized BEFORE the try so an ImportError below can never leave it
        # undefined (NameError) or stale from a previous loop iteration.)
        _v6_min_age_pending = False
        try:
            from hermes_constants import SIGNAL_STALENESS_MAX_AGE_MIN, SIGNAL_STALENESS_PRICE_PCT
            signal_created_at = sig.get('created_at')
            if signal_created_at:
                import datetime as _dt
                # Parse SQLite datetime string
                if isinstance(signal_created_at, str):
                    try:
                        sig_ts = _dt.datetime.strptime(signal_created_at, '%Y-%m-%d %H:%M:%S')
                        sig_ts = sig_ts.replace(tzinfo=_dt.timezone.utc)
                        now = _dt.datetime.now(_dt.timezone.utc)
                        age_min = (now - sig_ts).total_seconds() / 60
                        _staleness_min = round(age_min, 2)
                        # FIX 2026-09-04: Remove hard 5min staleness block
                        # Condition-based checks (ACCEL-V2-STALE, VOLATILITY GATE, price drift)
                        # already verify validity. A signal with valid conditions should execute
                        # regardless of age. The hard block was killing signals that survived
                        # hotset rounds but couldn't execute before the 5min deadline.
                        if age_min > SIGNAL_STALENESS_MAX_AGE_MIN:
                            log(f'  ⏰ [STALE-WARN] {token} {direction}: signal {age_min:.1f}min old (max {SIGNAL_STALENESS_MAX_AGE_MIN}min) — conditions will be verified')
                    except ValueError:
                        pass  # unparseable timestamp — skip staleness check
            # ── PUMP-CHAIN V6 min-age pre-check (MUST run before the drift kill) ──
            # bug_hunter M1 fix (2026-10-09): the drift check below measures vs the
            # DETECTION price, so drift accumulated BY the mandated <2min wait would
            # consume the signal before the min-age guard ever sees it (spec §6.5:
            # "the skip path must not trip the drift block merely due to the wait").
            # Flag under-age v6 LONG signals here; the guard below does the skip +
            # re-anchors the drift baseline so the wait cannot compound on re-check.
            # (Flag itself initialized above the try — M1e.)
            try:
                from hermes_constants import PUMP_CHAIN_V6_ENABLED as _V6_EN, PUMP_CHAIN_V6_MIN_AGE_MIN as _V6_AGE
                # Match on source substring OR signal_type (merged-group hardening:
                # get_approved_signals groups by token+direction and returns MAX(source)
                # + an arbitrary row id, so a v6 row sharing a group with a
                # later-sorting source would be missed by substring alone).
                _v6_src_hit = 'pump-chain-v6+' in (source or '') or 'pump-chain-v6' in (sig.get('types') or '')
                if (_V6_EN and direction == 'LONG' and _v6_src_hit
                        and _staleness_min is not None and _staleness_min < _V6_AGE):
                    _v6_min_age_pending = True
            except ImportError:
                pass  # constants not available — no exemption
            # Price drift check
            sig_price = sig.get('price')
            if sig_price and price and sig_price > 0:
                drift_pct = abs(price - sig_price) / sig_price * 100
                if drift_pct > SIGNAL_STALENESS_PRICE_PCT:
                    if _v6_min_age_pending:
                        log(f'  ⏳ [V6-MIN-AGE] {token} LONG drift {drift_pct:.2f}% deferred — signal still under min-age; baseline re-anchored at skip')
                    else:
                        log(f'  🚫 [DRIFT] {token} {direction}: price drifted {drift_pct:.2f}% (max {SIGNAL_STALENESS_PRICE_PCT}%)')
                        if sig_id:
                            mark_signal_executed(token, direction, 'SKIPPED', signal_id=sig_id)
                        skipped += 1
                        continue
        except ImportError:
            pass  # constants not available — skip staleness check

        # ── PUMP-CHAIN V6 min-age guard (spec pump_chain_v6_spec.md rev1 §6.5) ──
        # LONG entries executed <2 min after detection lose (32.7% WR, -$1.86, n=55;
        # Fisher p=0.0099 vs >=2min). SKIP but leave the signal PENDING — do NOT mark
        # executed — so a later cycle re-examines it once it is >=2 min old.
        # (SIGNAL_STALENESS_MAX_AGE_MIN is warn-only since 2026-09-04, so there is no
        # hard 5-min ceiling conflict. Bounds on the pending window: age is monotonic so
        # the guard can only fire below 2 min; the generic 15-min staleness skip and the
        # signal expire process (signal_schema) eventually reap anything left.)
        # On skip, the signal's price is RE-ANCHORED to the current price so the drift
        # baseline restarts — the mandated wait itself can then never trip the drift kill.
        # SHORT: no min-age — 5m+ is the BEST SHORT band (58.1% WR) — age helps SHORTs.
        if _v6_min_age_pending:
            try:
                from hermes_constants import PUMP_CHAIN_V6_MIN_AGE_MIN
                log(f'  ⏳ [V6-MIN-AGE] {token} LONG: signal {_staleness_min:.1f}min old '
                    f'(< {PUMP_CHAIN_V6_MIN_AGE_MIN}min) — leaving pending for re-check')
                if sig_id:
                    try:
                        import sqlite3 as _sq
                        from paths import RUNTIME_DB as _RTDB
                        _rc = _sq.connect(_RTDB, timeout=5)
                        try:
                            # Scoped by token+direction+signal_type (not bare id): the
                            # merged-group id may point at a different row's signal.
                            _rc.execute(
                                "UPDATE signals SET price = ? "
                                "WHERE token = ? AND direction = ? "
                                "AND signal_type = 'pump-chain-v6' AND executed = 0",
                                (price, token, direction))
                            _rc.commit()
                        finally:
                            _rc.close()
                        log(f'  ⏳ [V6-MIN-AGE] #{sig_id} drift baseline re-anchored to {price}')
                    except Exception as _re:
                        log(f'  ⚠️ [V6-MIN-AGE] drift re-anchor failed for #{sig_id}: {type(_re).__name__}: {_re}')
                skipped += 1
                continue
            except ImportError:
                pass  # constants not available — guard disabled

        if not price:
            log(f'SKIP: {token} — no price available')
            skipped += 1
            continue

        # ── Pre-execution price sanity check ─────────────────────────────
        # Guard against corrupted/stale signal prices (>5x from cached)
        # or out-of-bounds absolute values to prevent bad fills.
        cached = get_current_price(token)
        if cached and cached > 0 and price > 0:
            ratio = price / cached
            if ratio > 5:
                log(f'SKIP: {token} SUSPICIOUS PRICE {price} vs cached {cached} (ratio {ratio:.2f}x) — skipping')
                if sig_id:
                    mark_signal_executed(token, direction, 'SKIPPED', signal_id=sig_id)
                skipped += 1
                continue

        if price > 1_000_000 or price < 0.00001:
            log(f'SKIP: {token} price {price} out of absolute bounds [$0.00001-$1 000 000]')
            if sig_id:
                mark_signal_executed(token, direction, 'SKIPPED', signal_id=sig_id)
            skipped += 1
            continue

        # Check if already open
        # the CEO's add directive (2026-12-21): a trendline break ADDS to an
        # existing position IN THE SAME DIRECTION — this gate (direction-
        # agnostic is_position_open) is what actually blocks it before
        # execute_trade is reached, so the exemption lives HERE, SCOPED TO
        # THE SAME DIRECTION: an opposite-direction row keeps the original
        # skip (on HL's netted book an opposite open would flip the position
        # while the DB records two opposing rows). The DB error path keeps
        # the original skip (fail-closed for the exemption).
        if is_position_open(token):
            _tl_add = 'ai-trader-trend' in (sig.get('source') or '')
            if not _tl_add or not _same_direction_open(token, direction):
                log(f'SKIP: {token} already open')
                if sig_id:
                    mark_signal_executed(token, direction, 'SKIPPED', signal_id=sig_id)
                skipped += 1
                continue

        # ── Guardian closing race-condition gate ───────────────────────────────
        # Guardian writes a marker before closing an orphan position. The marker
        # stays active while HL fills propagate (up to ~15s). decider_run checks
        # it here to avoid executing a new signal while guardian is closing the
        # same token — which would result in dual positions on HL.
        if _is_guardian_closing(token):
            log(f'SKIP: {token} — guardian closing in progress (race guard)')
            if sig_id:
                mark_signal_executed(token, direction, 'SKIPPED', signal_id=sig_id)
            skipped += 1
            continue

        # ── Surfing gate: skip if signal hasn't survived enough hot-set cycles ──
        # hot_rounds comes from get_approved_signals() (signal_schema.py line 1012)
        # HOTSET_ENABLED=False bypasses this gate entirely
        if HOTSET_ENABLED:
            sig_survival_rounds = sig.get('hot_rounds', 0)
            if sig_survival_rounds < MIN_SURVIVAL_ROUNDS:
                log(f'SKIP SURF: {token} {direction} — survival_rounds={sig_survival_rounds} < {MIN_SURVIVAL_ROUNDS} (wave still building)')
                skipped += 1
                continue

        # ── OC Signal Block (2026-04-23) ──────────────────────────────────────────
        # oc_pending signals must survive signal_compactor hot-set compaction.
        # They are NOT auto-approved here — they go through the same survival
        # rounds check as all other signals. This prevents OC from bypassing
        # the hot-set discipline by writing directly to the signal DB.
        # Leave as PENDING so they continue competing in compaction cycles.
        # HOTSET_ENABLED=False bypasses OC block — any signal can execute
        sig_type = sig.get('signal_type', '') or ''
        if HOTSET_ENABLED and sig_type == 'oc_pending':
            log(f'  🚫 [EXEC-BLOCK] {token} {direction} blocked: oc_pending signal (must survive hot-set compaction)')
            skipped += 1
            continue

        # ── Counter-trend trap guard — DISABLED 2026-05-11 ─────────────────
        # 1m LR regime is too noisy for execution gating (100-candle window too volatile).
        # Was causing false SHORT_BIAS → blocking LONG signals incorrectly.
        # _exec_regime, _exec_regime_conf = _get_regime_1m(token)
        # trap_blocked, trap_reason = _check_counter_trend_trap(token, direction, _exec_regime, _exec_regime_conf)
        # if trap_blocked:
        #     log(f'  🧊 [EXEC-BLOCK] {token} {direction}: {trap_reason}')
        #     if sig_id:
        #         mark_signal_executed(token, direction, 'SKIPPED', signal_id=sig_id)
        #     skipped += 1
        #     continue

        # ── Regime filter for approved signals — DISABLED 2026-05-11 ───────────
        # 1m LR (100 candles) is too noisy — produces false SHORT_BIAS during neutral
        # markets, blocks valid LONG signals. Regime check was adding confusion on top
        # of the WR gate. Hot-set signals are already vetted by signal_compactor.
        # Disabling entirely to let WR gate do its job cleanly.
        # try:
        #     if is_delisted(token):
        #         log(f'  🧊 [EXEC-BLOCK] {token} {direction} blocked: not tradeable on Hyperliquid')
        #         if sig_id:
        #             mark_signal_executed(token, direction, 'SKIPPED', signal_id=sig_id)
        #         skipped += 1
        #         continue
        #     regime, regime_conf = _get_regime_1m(token)
        #     if regime is None or regime == 'NOT_IN_JSON':
        #         log(f'  🧊 [EXEC-BLOCK] {token} {direction} blocked: regime blindspot')
        #         if sig_id:
        #             mark_signal_executed(token, direction, 'SKIPPED', signal_id=sig_id)
        #         skipped += 1
        #         continue
        #     if regime == 'NEUTRAL' and regime_conf > 60:
        #         log(f'  📉 [DEESC] {token} {direction} de-escalated: NEUTRAL regime ({regime_conf:.0f}%)')
        #         skipped += 1
        #         continue
        #     if (regime == 'LONG_BIAS' and direction == 'SHORT') or \
        #        (regime == 'SHORT_BIAS' and direction == 'LONG'):
        #         penalty = min(int(regime_conf * 0.15), 15)
        #         confidence -= penalty
        #         if confidence < MIN_EXEC_CONFIDENCE:
        #             log(f'  📉 [DEESC] {token} {direction} counter-regime penalized {penalty}pts below exec threshold ({confidence:.0f}% < {MIN_EXEC_CONFIDENCE}%)')
        #             skipped += 1
        #             continue
        #         log(f'  📉 [DEESC] {token} {direction} penalized {penalty}pts for counter-regime (conf now {confidence:.0f}%)')
        # except Exception as e:
        #     log(f'  ⚠️ [EXEC-BLOCK] {token} regime check error: {e}')

        # conf-1s = single-source, too weak — hard ban. conf-2s+ are real confluence.
        # NOTE: hzscore and hmacd- also end in 's' but pass through because the
        # inner check only blocks conf-1s variants. This is intentional.
        sig_src = sig.get('source', '') or ''
        if CONFLUENCE_REQUIRED and (sig_src.startswith('conf-') or sig_src.endswith('s')):
            # It's a confluence source (conf-1s, conf-2s, fallback-conf-3s, etc.)
            if sig_src == 'conf-1s' or sig_src.startswith('conf-1s'):
                log(f'  🚫 [EXEC-BLOCK] {token} {direction} blocked: {sig_src} (single-source, min 2 required)')
                if sig_id:
                    mark_signal_executed(token, direction, 'SKIPPED', signal_id=sig_id)
                skipped += 1
                continue
        elif not CONFLUENCE_REQUIRED and (sig_src.startswith('conf-') or sig_src.endswith('s')):
            if sig_src == 'conf-1s' or sig_src.startswith('conf-1s'):
                log(f'  ➡️  [EXEC-ALLOW] {token} {direction} single-source allowed (CONFLUENCE_REQUIRED=False): {sig_src}')

        # ── Dead-Hours Entry Filter ─────────────────────────────────────
        # Block entries during low-liquidity hours (whitewater, no wave).
        # Surfing principle: "You can't force a wave — you read it, position yourself."
        # Data: inv-accel signals have ~17% WR during dead hours vs ~35% active.
        # accel-300- performs fine during dead hours (50% WR) — not blocked.
        if DEAD_HOURS_ENABLED:
            import datetime as _dt
            _utc_hour = _dt.datetime.utcnow().hour
            if DEAD_HOURS_START <= _utc_hour < DEAD_HOURS_END:
                # Check if this signal is in the dead-hours block list
                _should_block = DEAD_HOURS_DEFAULT  # default behavior
                for prefix in DEAD_HOURS_SIGNALS:
                    if source.startswith(prefix):
                        _should_block = False  # allowlisted signal — don't block
                        break
                if _should_block:
                    log(f'  🚫 [DEAD-HOURS] {token} {direction} blocked: {_utc_hour:02d}:XX UTC (signal={source}, dead hours {DEAD_HOURS_START:02d}-{DEAD_HOURS_END:02d})')
                    if sig_id:
                        mark_signal_executed(token, direction, 'SKIPPED', signal_id=sig_id)
                    skipped += 1
                    continue

        # ── Copy Trader Bad-Hours Filter ─────────────────────────────────
        # Block copy signals during hours with historically poor WR.
        # Data: 14/18/20 UTC have 25-40% WR on copy trades (deep-dive analysis).
        if COPY_BAD_HOURS_ENABLED and source and 'hl_copy' in source:
            import datetime as _dt
            _utc_hour = _dt.datetime.utcnow().hour
            if _utc_hour in COPY_BAD_HOURS:
                log(f'  ⏰ [COPY-BAD-HOUR] {token} {direction} blocked: {_utc_hour:02d}:XX UTC (copy signal, bad hour)')
                if sig_id:
                    mark_signal_executed(token, direction, 'SKIPPED', signal_id=sig_id)
                skipped += 1
                continue

        # FIX (2026-04-05): speed=0% = stale token — hard ban
        sp_exec = speed_tracker_dr.get_token_speed(token) if speed_tracker_dr else None
        sp_exec_val = sp_exec.get('speed_percentile', 50.0) if sp_exec else 50.0
        if sp_exec_val == 0:
            log(f'  🚫 [EXEC-BLOCK] {token} {direction} blocked: speed=0% (stale token)')
            if sig_id:
                mark_signal_executed(token, direction, 'SKIPPED', signal_id=sig_id)
            skipped += 1
            continue

        # Check loss cooldown — block same direction after a loss
        # FIX (2026-04-23): Use _is_loss_cooldown_active from signal_schema (JSON-only)
        # instead of position_manager.is_loss_cooldown_active (which also checks PostgreSQL
        # signal_cooldowns). The PostgreSQL table has 188 rows including expired cooldowns
        # that never get cleaned up, causing ALL hot-set signals to be blocked every cycle.
        # signal_compactor.py already uses the JSON-only variant — decider_run must match.
        if _is_loss_cooldown_active(token, direction):
            log(f'SKIP: {token} {direction} in loss cooldown')
            skipped += 1
            continue

        # Back-to-back execution-failure cooldown (FIX, 2026-10-13).
        # _run_hot_set() is READ-ONLY and its cooldown check is cosmetic —
        # same gap as BTC-CRASH (BANANA 09-08). BUG-049 records failures in
        # the trade-failed branch so this check can engage; without it here,
        # brain.py RSI rejections retry every cycle (CAKE SHORT: 5 fails/4min).
        _hf_blocked, _hf_reason = _check_hotset_cooldown(token, direction, failures)
        if _hf_blocked:
            log(f'SKIP: {token} {direction} in hotset failure cooldown — {_hf_reason}')
            if sig_id:
                mark_signal_executed(token, direction, 'SKIPPED', signal_id=sig_id)
            skipped += 1
            continue

        # ── Wrong-Side Learning ───────────────────────────────────
        # Softened 2026-08-03: penalty -15→-10, skip threshold 55→50.
        # Was blocking too many hot-set candidates. MIN_EXEC_CONFIDENCE=50
        # handles the final cutoff; this gate just adds a softer penalty.
        is_risky, risk_reason = is_wrong_side_risky(token, direction, confidence)
        if is_risky:
            adjusted_conf = confidence - WRONG_SIDE_PENALTY
            if adjusted_conf < WRONG_SIDE_SKIP_THRESHOLD:
                log(f'SKIP: {token} {direction} {risk_reason} (conf {confidence:.0f}% -> {adjusted_conf:.0f}%)')
                skipped += 1
                continue
            log(f'WARN: {token} {direction} {risk_reason} (conf {confidence:.0f}% -> {adjusted_conf:.0f}%)')
            confidence = adjusted_conf

        # ── Direction Awareness ───────────────────────────────────
        # Skip LONG/SHORT if it has < TOKEN_WR_THRESHOLD% win rate in recent history (min TOKEN_WR_MIN_SAMPLE trades)
        wr, wr_count = _get_direction_wr(token, direction)
        if wr < TOKEN_WR_THRESHOLD and wr_count >= TOKEN_WR_MIN_SAMPLE:
            log(f'SKIP: {token} {direction} WR={wr:.0f}% ({wr_count} trades) — direction paused')
            skipped += 1
            continue

        # Per-token regime check is handled by ai-decider.get_regime()
        # which reads from PostgreSQL momentum_cache — per-token regime filter only.
        # No aggregate market-wide block here.

        # Check position limit
        # Reserved slot logic: pump-chain gets its own slot, other signals share the rest
        from position_manager import get_pump_chain_position_count
        pump_chain_count = get_pump_chain_position_count()
        is_pump_chain = 'pump-chain' in (source or '')

        # FIX (2026-09-03): Also check TOTAL position count to prevent exceeding MAX_POS.
        # Previous logic only checked non-pump-chain count vs available slots, which allowed
        # positions to exceed MAX_POS when pump-chain positions consumed slots.
        if open_count >= MAX_POS:
            log(f'SKIP: Max total positions reached ({open_count}/{MAX_POS})')
            continue

        # Cap B (CEO 2026-10-09): max SAME_DIR_30MIN_MAX same-direction opens per 30min rolling window.
        # 30d backtest net +$1.02; 4th+ same-dir opens in 30min = -$1.16/30d. Aggregate edge only —
        # does NOT block the Oct-8 cluster pattern (max-3 allows it).
        from hermes_constants import SAME_DIR_30MIN_MAX
        try:
            # leak fix (2026-11-04 working-brake side-finding 1): close cursor
            # + connection in finally — previously an execute/fetchone exception
            # left the connection open (Cap C's audit note admitted this). No
            # behavior change: same queries, same skip, same fail-open warn.
            _cap_conn = None
            _cap_cur = None
            try:
                _cap_conn = psycopg2.connect(host='/var/run/postgresql', dbname='brain', user='postgres')
                _cap_cur = _cap_conn.cursor()
                # paper=false: Cap B protects live capital, so only count trades with capital
                # at risk. Paper continuum_engine BTC churn (8 opens in 50min on 2026-10-11,
                # no SL/TP, NOT_HOTSET quick-closes) was polluting the cap and squatting
                # alt-LONG slots. 24h counterfactual: 8/10 over-cap LONG opens were paper
                # continuum; live-only count drops over-cap alt opens 10→1.
                _cap_cur.execute("""
                    SELECT COUNT(*) FROM trades
                    WHERE direction = %s AND status = 'open'
                      AND open_time > NOW() - INTERVAL '30 minutes'
                      AND paper = false
                """, (direction,))
                _same_dir_open = _cap_cur.fetchone()[0]
                # also count same-dir trades opened (then closed) within the window — they consumed the slot
                _cap_cur.execute("""
                    SELECT COUNT(*) FROM trades
                    WHERE direction = %s AND status = 'closed'
                      AND open_time > NOW() - INTERVAL '30 minutes'
                      AND paper = false
                """, (direction,))
                _same_dir_closed = _cap_cur.fetchone()[0]
            finally:
                try:
                    if _cap_cur is not None:
                        _cap_cur.close()
                finally:
                    if _cap_conn is not None:
                        _cap_conn.close()
            _same_dir_total = _same_dir_open + _same_dir_closed
            if _same_dir_total >= SAME_DIR_30MIN_MAX:
                log(f'SKIP: Cap B — {_same_dir_total} {direction} opens in last 30min (max {SAME_DIR_30MIN_MAX})')
                skipped += 1
                continue
        except Exception as _cap_err:
            log(f'WARN: Cap B check failed ({_cap_err}) — proceeding without cap')

        # ── Cap C (CEO SHIP 2026-11-04, harvest-fix-it verdict): jup_yolo
        # rolling-window FILL cap. jup_yolo_mirrored is ~64-70% of the fill book
        # (33/50 last-50, 58/83 last-48h measured 2026-11-04) while carrying
        # -$0.95/200 and 20 of 33 7d HML hits. A concurrent-open cap cannot reach
        # the <35% target (jup mean hold 1.64h -> even MAX_OPEN=1 leaves ~49%
        # share), so the lever is a rolling-window fill count — same shape as Cap
        # B above, scoped to this one signal family.
        # METRIC: rolling-50 jup share <35% within 48h (registry
        #   harvest-ship-2026-11-04). REVERT: JUP_YOLO_FILL_CAP_ENABLED=False or
        #   JUP_YOLO_MAX_FILLS_PER_WINDOW=999 (constants block JUP YOLO FILL-RATE
        #   CAP in hermes_constants.py). paper=false — live capital only, same
        #   convention as Cap B.
        try:
            from hermes_constants import (
                JUP_YOLO_FILL_CAP_ENABLED, JUP_YOLO_FILL_WINDOW_HOURS,
                JUP_YOLO_MAX_FILLS_PER_WINDOW)
            if JUP_YOLO_FILL_CAP_ENABLED and 'jup_yolo' in (source or ''):
                _jfc_conn = None
                _jfc_cur = None
                try:
                    # try/finally close (audit MINOR 2026-11-04): close both
                    # reliably — Cap B's leak (same pattern) was fixed the same
                    # day (working-brake side-finding 1); a raise here must not
                    # leak the connection either.
                    _jfc_conn = psycopg2.connect(host='/var/run/postgresql', dbname='brain', user='postgres')
                    _jfc_cur = _jfc_conn.cursor()
                    _jfc_cur.execute("""
                        SELECT COUNT(*) FROM trades
                        WHERE paper = false AND signal LIKE %s
                          AND open_time > NOW() - make_interval(hours => %s)
                    """, ('%jup_yolo%', int(JUP_YOLO_FILL_WINDOW_HOURS)))
                    _jfc_n = _jfc_cur.fetchone()[0]
                finally:
                    try:
                        if _jfc_cur is not None:
                            _jfc_cur.close()
                    finally:
                        if _jfc_conn is not None:
                            _jfc_conn.close()
                if _jfc_n >= JUP_YOLO_MAX_FILLS_PER_WINDOW:
                    log(f'SKIP: Cap C — jup_yolo {_jfc_n} fills in last '
                        f'{JUP_YOLO_FILL_WINDOW_HOURS}h (max '
                        f'{JUP_YOLO_MAX_FILLS_PER_WINDOW}) — rolling-50 jup share target <35%')
                    skipped += 1
                    continue
        except Exception as _jfc_err:
            log(f'WARN: Cap C check failed ({_jfc_err}) — proceeding without jup cap')

        # ── DailyFillCap / Cap D (CEO SHIP 2026-11-04, consult 20261104T172347Z
        # "SHIP (a)+(e). REJECT (b),(c),(d)" — standing delegation = go) ──
        # The working capital brake: a global FILL-frequency cap, implemented
        # as the shared helper _daily_fill_cap_block() (module level) so BOTH
        # automated fill paths run it — this exec loop and
        # process_delayed_entries (mirrored the way _long_bypass_short_bias_block
        # is, because delayed entries open via brain.py directly: a loop-only
        # gate would not be a cap on that path).
        # ONE PG read gives (n) live opens in the last 24h and the 24h fee-net
        # of closed fills; block NEW fills only while BOTH n >= DAILY_FILL_CAP_MAX
        # AND fee-net < 0. Release is EMBEDDED in that AND: the first
        # fee-net-green 24h makes the second limb false, so the cap lifts itself
        # — no marker file, hence no BH-SR-1 auto-clear conflict (the rule that
        # killed the 16:34 size-reduce brake at 16:42 cannot touch this one).
        # METRIC: fills <=15/day while the 24h fee-net is red; expected
        #   ≈ +$0.40/day (fees $0.19 + avoided gross $0.24 — CEO math,
        #   consult 20261104T172347Z). REVERT: DAILY_FILL_CAP_ENABLED=False
        #   (constants block DAILY FILL CAP in hermes_constants.py, add-only).
        # STATELESS on the skip path: the helper only logs and returns — NO
        #   mark_signal_executed and no state write (Cap C convention).
        # SCOPE: automated fills only. Manual/CEO trades (manual-trade-override /
        #   ai_trader_precheck) never reach either path, so they bypass by design.
        # ROBUSTNESS: PG failure -> WARN + fail-open INSIDE the helper; it never
        #   raises, so neither fill path can die on a PG outage.
        if _daily_fill_cap_block(token, direction, source):
            skipped += 1
            continue

        if is_pump_chain:
            # Pump-chain: allow if pump_chain_count < PUMP_FLOW_MAX_POSITIONS
            # OR if pump-chain is in confluence with another signal (multiple source types)
            from hermes_constants import PUMP_FLOW_MAX_POSITIONS
            source_parts = [p.strip() for p in (source or '').split(',') if p.strip()]
            is_confluence = len(source_parts) > 1
            if pump_chain_count >= PUMP_FLOW_MAX_POSITIONS and not is_confluence:
                log(f'SKIP: Max pump-chain positions reached ({pump_chain_count}/{PUMP_FLOW_MAX_POSITIONS}) — no confluence')
                continue
            elif pump_chain_count >= PUMP_FLOW_MAX_POSITIONS and is_confluence:
                log(f'  ✅ [PUMP-CHAIN-CONFLUENCE] {token}: {pump_chain_count}/{PUMP_FLOW_MAX_POSITIONS} but confluence ({len(source_parts)} sources) — allowed')
        
        # mtf-regime-trend: max positions check (2026-10-02)
        if 'mtf-regime-trend' in (source or ''):
            from hermes_constants import MTF_REGIME_TREND_MAX_POSITIONS
            try:
                # ponytail: use module-level psycopg2 (line 8). A local `import psycopg2`
                # here made the name function-local for all of run(), breaking the rate-limit
                # check (3043) and losers hard-block (4096) with UnboundLocalError.
                _mtf_conn = psycopg2.connect(host='/var/run/postgresql', dbname='brain', user='postgres')
                _mtf_cur = _mtf_conn.cursor()
                _mtf_cur.execute("""
                    SELECT COUNT(*) FROM trades 
                    WHERE status = 'open' AND signal LIKE '%mtf-regime-trend%'
                """)
                mtf_count = _mtf_cur.fetchone()[0]
                _mtf_conn.close()
            except Exception:
                mtf_count = 0
            if mtf_count >= MTF_REGIME_TREND_MAX_POSITIONS:
                log(f'SKIP: Max mtf-regime-trend positions reached ({mtf_count}/{MTF_REGIME_TREND_MAX_POSITIONS})')
                continue
        else:
            # Other signals: block if non-pump-chain count >= available slots
            from hermes_constants import PUMP_FLOW_RESERVED_SLOTS
            available_slots = max(0, MAX_POS - PUMP_FLOW_RESERVED_SLOTS)
            non_pump_chain_count = open_count - pump_chain_count
            if non_pump_chain_count >= available_slots:
                log(f'SKIP: Max non-pump-chain positions reached ({non_pump_chain_count}/{available_slots})')
                continue

        # BUG-12 fix: validate source against whitelist before routing to A/B params
        # FIX: Use actual source from DB if available (e.g. 'hmacd-,hzscore' from merged signals)
        raw_source = sig.get('source') or f'conf-{sig.get("count", sig.get("num_signals", 1))}s'
        source = validate_source(raw_source)
        if source == 'unknown':
            log(f'SKIP: {token} — unknown source "{raw_source}" (not in whitelist)')
            skipped += 1
            continue

        # ── Epsilon-greedy A/B variant selection ──────────────────
        ab = get_ab_params_for_trade(direction)
        sl_pct = ab['sl_pct']
        trailing_activation = ab['trailing_activation']
        trailing_distance  = ab['trailing_distance']
        trailing_phase2    = ab.get('trailing_phase2_dist')
        experiment = ab['experiment']
        sl_variant = ab.get('sl_variant', '')
        ts_variant = ab.get('ts_variant', '')

        # A/B TEST DISABLED (2026-04-17) — ATR-based SL/TP managed by position_manager.
        # ATR populates within 1 min of entry via _collect_atr_updates().
        sl = 0
        tp = 0

        # Recalculate speed_pctl for logging (sp was from _exec_score scope)
        sig_spd = speed_tracker_dr.get_token_speed(token) if speed_tracker_dr else None
        sp_now = sig_spd.get('speed_percentile', 50.0) if sig_spd else 50.0
        # NOTE: sl=0/tp=0 here is CORRECT — ATR-based SL/TP is set by
        # position_manager._collect_atr_updates() within 1 min of entry.
        # The trail= values below are the REAL trailing config passed to brain.py.
        log(f'EXEC: {token} {direction} @ ${price:.6f} conf={confidence:.0f}% '
            f'SL=ATR TP=ATR [{source}] '
            f'[sl_pct={sl_pct:.1f}% trail={trailing_activation*100:.2f}%/{trailing_distance*100:.2f}%]'
            f'[spd={sp_now:.0f}%]')

        # ── Signal Inversion (static + dynamic, BEFORE context gate) ─────
        _pre_inv_direction = direction  # for the fade post-flip crash shadow
        direction, _flipped = _apply_inversion(direction, source, token)
        flipped_direction = direction if _flipped else None
        # OFFENSE (CEO 20261029): mark this candidate as a contrarian fade entry
        # (re-set every iteration — _FADE_CTX can never leak across candidates)
        _FADE_CTX['on'] = bool(_flipped and _contrarian_live_hit(source))
        # ── FADE POST-FLIP CRASH SHADOW (LOG-ONLY, CEO hail-mary item 7) ───────
        # This candidate survived the BTC-CRASH gate on its PRE-flip direction
        # (live verdict = ALLOW, authoritative). Record what the same verdict
        # would be for the FLIPPED direction — an evasion the autopsy counted
        # (9 mirror evasions of the LONG-side block) only becomes visible here.
        # stage=inversion: this fires BEFORE ~30 downstream gates, so the line is
        # NOT proof the entry executed — the 11-06 read joins signals.executed
        # for fill-level counts (bug_hunter MED-2).
        # LOG-ONLY: no gate, counter, file, or return value is touched.
        if _flipped:
            _fade_crash_postflip_shadow(token, source, _pre_inv_direction, 'ALLOW',
                                        _crash_signal, stage='inversion')

        # ── Z-Score Freshness Check (CRITICAL: prevent stale signal execution) ──
        # If z-score direction has flipped since signal generation, skip the trade.
        # This prevents SHORT signals firing when z is rising, and vice versa.
        if sig and isinstance(sig, dict) and sig.get('z_score') is not None:
            sig_z = sig.get('z_score', 0)
            cur_z = _ctx_gate_get_zscore(token)
            if cur_z is not None:
                # Direction flip: signal said SHORT (z<0) but now z>0, or vice versa
                if direction == 'SHORT' and cur_z > 0.5 and sig_z < 0:
                    log(f'  🚫 [Z-FLIP] {token} SHORT blocked: z flipped from {sig_z:+.2f} to {cur_z:+.2f}')
                    if sig_id:
                        mark_signal_executed(token, direction, 'SKIPPED', signal_id=sig_id)
                    skipped += 1
                    continue
                if direction == 'LONG' and cur_z < -0.5 and sig_z > 0:
                    log(f'  🚫 [Z-FLIP] {token} LONG blocked: z flipped from {sig_z:+.2f} to {cur_z:+.2f}')
                    if sig_id:
                        mark_signal_executed(token, direction, 'SKIPPED', signal_id=sig_id)
                    skipped += 1
                    continue

        # ── Accel-300-v2/v3 Staleness Re-check ──────────────────────────────────
        # Re-run detection with fresh prices. If conditions no longer
        # valid, block the trade. Prevents executing stale signals where
        # gap_acceleration, price_velocity, etc. have reversed.
        _is_accel_v2 = 'accel-300-v2-short' in (source or '') and 'inv-' not in (source or '')
        _is_accel_v2_long = 'accel-300-v2-long' in (source or '') and '5m' not in (source or '')
        _is_accel_v2_long_5m = 'accel-300-v2-long-5m' in (source or '')
        _is_accel_v3_short = 'accel-300-v3-short' in (source or '')
        _is_accel_v3_long = 'accel-300-v3-long' in (source or '')
        _is_accel_v4_short = 'accel-300-v4-short' in (source or '')
        if _is_accel_v2 or _is_accel_v2_long or _is_accel_v2_long_5m or _is_accel_v3_short or _is_accel_v3_long or _is_accel_v4_short:
            # ── Maximum staleness check: block signals older than 10 minutes ──
            # Prevents compactor from executing stale combo signals
            _entry_origin = sig.get('entry_origin_ts') or 0
            if not _entry_origin and sig.get('created_at'):
                try:
                    import datetime as _dt
                    _ca = _dt.datetime.strptime(sig['created_at'], '%Y-%m-%d %H:%M:%S')
                    _ca = _ca.replace(tzinfo=_dt.timezone.utc)
                    _entry_origin = _ca.timestamp()
                except Exception:
                    pass
            _hotset_age_min = (time.time() - _entry_origin) / 60.0 if _entry_origin else 0
            if _hotset_age_min > 10:
                log(f'  🚫 [ACCEL-STALE-MAX] {token} {direction} BLOCKED — signal stale ({_hotset_age_min:.1f}min > 10min)')
                if sig_id:
                    mark_signal_executed(token, direction, 'SKIPPED', signal_id=sig_id)
                skipped += 1
                continue
            try:
                if _is_accel_v2_long_5m:
                    from signals.accel_300_v2_long_5m import detect_accel_300_v2_long_5m, _get_5m_candles
                    fresh_candles = _get_5m_candles(token)
                    if not fresh_candles:
                        log(f'  🚫 [ACCEL-V2-LONG-5M-STALE] {token} {direction} blocked: no fresh candle data for staleness check')
                        if sig_id:
                            mark_signal_executed(token, direction, 'SKIPPED', signal_id=sig_id)
                        skipped += 1
                        continue
                    fresh_result = detect_accel_300_v2_long_5m(token, fresh_candles)
                elif _is_accel_v2_long:
                    # LONG staleness: check direction + acceleration
                    # Full detection is too strict, but acceleration check catches reversals
                    from signals.accel_300_v2_long import _get_1m_prices, _ema_series, PERIOD
                    fresh_prices = _get_1m_prices(token)
                    if not fresh_prices:
                        log(f'  🚫 [ACCEL-V2-LONG-STALE] {token} {direction} blocked: no fresh price data')
                        if sig_id:
                            mark_signal_executed(token, direction, 'SKIPPED', signal_id=sig_id)
                        skipped += 1
                        continue
                    fresh_closes = [float(p['price']) for p in fresh_prices]
                    fresh_ema = _ema_series(fresh_closes, PERIOD)
                    fresh_gap = (fresh_closes[-1] - fresh_ema[-1]) / fresh_ema[-1] * 100 if fresh_ema[-1] else 0
                    if fresh_gap <= 0:
                        log(f'  🚫 [ACCEL-V2-LONG-STALE] {token} {direction} blocked: price below EMA300 (gap={fresh_gap:.3f}%)')
                        if sig_id:
                            mark_signal_executed(token, direction, 'SKIPPED', signal_id=sig_id)
                        skipped += 1
                        continue
                    # Check acceleration — only block on SIGNIFICANT reversal
                    # Tiny negative values (-0.1% to -0.3%) are normal 1-bar noise
                    fresh_idx = len(fresh_closes) - 1
                    if fresh_idx >= 10 and fresh_ema[fresh_idx-10]:
                        fresh_accel = fresh_gap - ((fresh_closes[fresh_idx-10] - fresh_ema[fresh_idx-10]) / fresh_ema[fresh_idx-10] * 100)
                        if fresh_accel < -0.5:
                            log(f'  🚫 [ACCEL-V2-LONG-STALE] {token} {direction} blocked: acceleration reversed ({fresh_accel:+.3f}%)')
                            if sig_id:
                                mark_signal_executed(token, direction, 'SKIPPED', signal_id=sig_id)
                            skipped += 1
                            continue
                    fresh_result = {'direction': 'LONG'}  # direction confirmed
                elif _is_accel_v3_short:
                    from signals.accel_300_v3_short import detect_accel_300_v3_short, _get_1m_prices
                    fresh_prices = _get_1m_prices(token)
                    if not fresh_prices:
                        log(f'  🚫 [ACCEL-V3-SHORT-STALE] {token} {direction} blocked: no fresh price data for staleness check')
                        if sig_id:
                            mark_signal_executed(token, direction, 'SKIPPED', signal_id=sig_id)
                        skipped += 1
                        continue
                    fresh_result = detect_accel_300_v3_short(token, fresh_prices)
                    if fresh_result is None:
                        # Debug: log which v3 condition failed
                        try:
                            from signals.accel_300_v3_short import (
                                _ema_series as _v3_ema, PERIOD as _v3_period,
                                V3_SHORT_GAP_ACCEL_WINDOW, V3_SHORT_VELOCITY_WINDOW,
                                V3_SHORT_PERSISTENCE_BARS, V3_SHORT_SLOPE_WINDOW,
                                V3_SHORT_RSI_MIN, V3_SHORT_RSI_MAX,
                                V3_SHORT_MIN_VELOCITY, _rsi as _v3_rsi,
                            )
                            from hermes_constants import ACCEL_300_V3_SHORT_MIN_GAP, ACCEL_300_V3_SHORT_MAX_GAP, ACCEL_300_V3_SHORT_MIN_GAP_ACCEL
                            _fc = [float(p['price']) for p in fresh_prices]
                            _ema = _v3_ema(_fc, _v3_period)
                            _gap_now = (_fc[-1] - _ema[-1]) / _ema[-1] * 100 if _ema[-1] else 0
                            _reasons = []
                            if _gap_now >= 0: _reasons.append(f'gap_above_ema({_gap_now:+.3f}%)')
                            elif abs(_gap_now) < ACCEL_300_V3_SHORT_MIN_GAP: _reasons.append(f'gap_too_small({abs(_gap_now):.3f}%<{ACCEL_300_V3_SHORT_MIN_GAP}%)')
                            elif abs(_gap_now) > ACCEL_300_V3_SHORT_MAX_GAP: _reasons.append(f'gap_too_large({abs(_gap_now):.3f}%>{ACCEL_300_V3_SHORT_MAX_GAP}%)')
                            _vel = _fc[-1] - _fc[-1 - V3_SHORT_VELOCITY_WINDOW] if len(_fc) > V3_SHORT_VELOCITY_WINDOW else 0
                            if _vel >= 0: _reasons.append(f'vel_positive({_vel:+.6f})')
                            _rsi_val = _v3_rsi(_fc, 14)
                            if _rsi_val and _rsi_val < V3_SHORT_RSI_MIN: _reasons.append(f'rsi_oversold({_rsi_val:.1f}<{V3_SHORT_RSI_MIN})')
                            if _rsi_val and _rsi_val > V3_SHORT_RSI_MAX: _reasons.append(f'rsi_overbought({_rsi_val:.1f}>{V3_SHORT_RSI_MAX})')
                            if _reasons:
                                log(f'  🚫 [ACCEL-V3-SHORT-DEBUG] {token}: {" | ".join(_reasons)}')
                        except Exception as _dbg_err:
                            log(f'  [WARN] v3 debug logging failed: {_dbg_err}', 'WARN')
                    # ── Price move check: block stale entries ──
                    # If price moved > threshold from signal price, the entry is stale
                    # Catches ENA (+0.4%), CRV (+0.76%), W (+0.64%) — all lost due to staleness
                    try:
                        from hermes_constants import (
                            ACCEL_300_V3_SHORT_MAX_ENTRY_MOVE,
                            ACCEL_300_V3_SHORT_EXEC_RSI_MAX,
                            ACCEL_300_V3_SHORT_EXEC_Z_MAX,
                        )
                        _signal_price = sig.get('price', 0) or 0
                        _current_price = float(fresh_prices[-1]['price']) if fresh_prices else 0
                        if _signal_price > 0 and _current_price > 0:
                            _entry_move_pct = abs(_current_price - _signal_price) / _signal_price * 100
                            if _entry_move_pct > ACCEL_300_V3_SHORT_MAX_ENTRY_MOVE:
                                log(f'  🚫 [ACCEL-V3-MOVE] {token} {direction} BLOCKED — price moved {_entry_move_pct:.2f}% from signal (max={ACCEL_300_V3_SHORT_MAX_ENTRY_MOVE}%)')
                                if sig_id:
                                    mark_signal_executed(token, direction, 'SKIPPED', signal_id=sig_id)
                                skipped += 1
                                continue
                    except Exception as e:
                        log(f'  [WARN] price move check failed: {e}', 'WARN')
                    # ── RSI > 50 filter: block SHORT if RSI too high ──
                    # Verified: RSI<=50 = 95.7% WR, RSI>50 = 31.2% WR (64.5pt gap)
                    if _is_accel_v3_short and direction == 'SHORT':
                        try:
                            from signals.accel_300_v3_short import _rsi as _wilder_rsi
                            _fresh_closes = [float(p['price']) for p in fresh_prices]
                            _exec_rsi = _wilder_rsi(_fresh_closes, 14)
                            if _exec_rsi and _exec_rsi > ACCEL_300_V3_SHORT_EXEC_RSI_MAX:
                                log(f'  🚫 [ACCEL-V3-RSI] {token} {direction} BLOCKED — RSI={_exec_rsi:.1f} > {ACCEL_300_V3_SHORT_EXEC_RSI_MAX}')
                                if sig_id:
                                    mark_signal_executed(token, direction, 'SKIPPED', signal_id=sig_id)
                                skipped += 1
                                continue
                        except Exception as e:
                            log(f'  [WARN] RSI check failed: {e}', 'WARN')
                    # ── z_score > 0 filter: block SHORT if price above EMA300 ──
                    # Verified: z<=0 in HIGH = 95.8% WR (23W/1L)
                    if _is_accel_v3_short and direction == 'SHORT':
                        try:
                            from signals.accel_300_v3_short import _ema_series as _ema300
                            _fresh_closes = [float(p['price']) for p in fresh_prices]
                            if len(_fresh_closes) >= 300:
                                _ema = _ema300(_fresh_closes, 300)
                                if _ema and _ema[-1] and _ema[-1] > 0:
                                    _exec_z = (_fresh_closes[-1] - _ema[-1]) / _ema[-1] * 100
                                    _regime = sig.get('regime', '')
                                    if _regime == 'HIGH' and _exec_z > ACCEL_300_V3_SHORT_EXEC_Z_MAX:
                                        log(f'  🚫 [ACCEL-V3-Z] {token} {direction} BLOCKED — z={_exec_z:.4f} > {ACCEL_300_V3_SHORT_EXEC_Z_MAX} in HIGH regime')
                                        if sig_id:
                                            mark_signal_executed(token, direction, 'SKIPPED', signal_id=sig_id)
                                        skipped += 1
                                        continue
                        except Exception as e:
                            log(f'  [WARN] z_score check failed: {e}', 'WARN')
                elif _is_accel_v3_long:
                    from signals.accel_300_v3_long import detect_accel_300_v3_long, _get_1m_prices
                    fresh_prices = _get_1m_prices(token)
                    if not fresh_prices:
                        log(f'  🚫 [ACCEL-V3-LONG-STALE] {token} {direction} blocked: no fresh price data')
                        if sig_id:
                            mark_signal_executed(token, direction, 'SKIPPED', signal_id=sig_id)
                        skipped += 1
                        continue
                    fresh_result = detect_accel_300_v3_long(token, fresh_prices)
                    # ── RSI < 50 filter: block LONG if RSI too low ──
                    # Verified: RSI>=50 = 75% WR, RSI<50 = 4% WR
                    if direction == 'LONG':
                        try:
                            from signals.accel_300_v3_short import _rsi as _wilder_rsi
                            from hermes_constants import ACCEL_300_V3_LONG_EXEC_RSI_MIN
                            _fresh_closes = [float(p['price']) for p in fresh_prices]
                            _exec_rsi = _wilder_rsi(_fresh_closes, 14)
                            if _exec_rsi and _exec_rsi < ACCEL_300_V3_LONG_EXEC_RSI_MIN:
                                log(f'  🚫 [ACCEL-V3-LONG-RSI] {token} {direction} BLOCKED — RSI={_exec_rsi:.1f} < {ACCEL_300_V3_LONG_EXEC_RSI_MIN}')
                                if sig_id:
                                    mark_signal_executed(token, direction, 'SKIPPED', signal_id=sig_id)
                                skipped += 1
                                continue
                        except Exception as e:
                            log(f'  [WARN] RSI check failed: {e}', 'WARN')
                    # ── pre15 < 0 filter: block LONG if price was falling ──
                    # Verified: pre15>=0 = 72% WR, pre15<0 = 7% WR
                    if direction == 'LONG' and len(fresh_prices) >= 16:
                        try:
                            from hermes_constants import ACCEL_300_V3_LONG_EXEC_PRE15_MIN
                            _fresh_closes = [float(p['price']) for p in fresh_prices]
                            _pre15 = (_fresh_closes[-1] - _fresh_closes[-16]) / _fresh_closes[-16] * 100
                            if _pre15 < ACCEL_300_V3_LONG_EXEC_PRE15_MIN:
                                log(f'  🚫 [ACCEL-V3-LONG-PRE15] {token} {direction} BLOCKED — pre15={_pre15:.4f}% < {ACCEL_300_V3_LONG_EXEC_PRE15_MIN}%')
                                if sig_id:
                                    mark_signal_executed(token, direction, 'SKIPPED', signal_id=sig_id)
                                skipped += 1
                                continue
                        except Exception as e:
                            log(f'  [WARN] pre15 check failed: {e}', 'WARN')
                elif _is_accel_v4_short:
                    # ── V4 SHORT execution-time filters ──────────────────────
                    # Same as V3: re-validate conditions at execution time
                    from signals.accel_300_v4_short import detect_accel_300_v4_short, _get_1m_prices
                    fresh_prices = _get_1m_prices(token)
                    if not fresh_prices:
                        log(f'  🚫 [ACCEL-V4-SHORT-STALE] {token} {direction} blocked: no fresh price data')
                        if sig_id:
                            mark_signal_executed(token, direction, 'SKIPPED', signal_id=sig_id)
                        skipped += 1
                        continue

                    # ── Gap re-validation: must still be >= 2.0% below EMA300 ──
                    try:
                        from signals.accel_300_v4_short import _ema_series as _v4_ema, PERIOD as _v4_period
                        from hermes_constants import ACCEL_300_V4_SHORT_MIN_GAP, ACCEL_300_V4_SHORT_MAX_GAP
                        _fc = [float(p['price']) for p in fresh_prices]
                        _ema = _v4_ema(_fc, _v4_period)
                        if _ema and _ema[-1] and _ema[-1] > 0:
                            _gap_now = (_fc[-1] - _ema[-1]) / _ema[-1] * 100
                            if _gap_now >= 0:
                                log(f'  🚫 [ACCEL-V4-GAP] {token} {direction} BLOCKED — gap_above_ema({_gap_now:+.3f}%)')
                                if sig_id:
                                    mark_signal_executed(token, direction, 'SKIPPED', signal_id=sig_id)
                                skipped += 1
                                continue
                            if abs(_gap_now) < ACCEL_300_V4_SHORT_MIN_GAP:
                                log(f'  🚫 [ACCEL-V4-GAP] {token} {direction} BLOCKED — gap_too_small({abs(_gap_now):.3f}%<{ACCEL_300_V4_SHORT_MIN_GAP}%)')
                                if sig_id:
                                    mark_signal_executed(token, direction, 'SKIPPED', signal_id=sig_id)
                                skipped += 1
                                continue
                            if abs(_gap_now) > ACCEL_300_V4_SHORT_MAX_GAP:
                                log(f'  🚫 [ACCEL-V4-GAP] {token} {direction} BLOCKED — gap_too_large({abs(_gap_now):.3f}%>{ACCEL_300_V4_SHORT_MAX_GAP}%)')
                                if sig_id:
                                    mark_signal_executed(token, direction, 'SKIPPED', signal_id=sig_id)
                                skipped += 1
                                continue
                    except Exception as e:
                        log(f'  [WARN] V4 gap check failed: {e}', 'WARN')

                    # ── Price move check: block stale entries ─────────────────
                    try:
                        from hermes_constants import ACCEL_300_V4_SHORT_MAX_ENTRY_MOVE
                        _signal_price = sig.get('price', 0) or 0
                        _current_price = float(fresh_prices[-1]['price']) if fresh_prices else 0
                        if _signal_price > 0 and _current_price > 0:
                            _entry_move_pct = abs(_current_price - _signal_price) / _signal_price * 100
                            if _entry_move_pct > ACCEL_300_V4_SHORT_MAX_ENTRY_MOVE:
                                log(f'  🚫 [ACCEL-V4-MOVE] {token} {direction} BLOCKED — price moved {_entry_move_pct:.2f}% from signal (max={ACCEL_300_V4_SHORT_MAX_ENTRY_MOVE}%)')
                                if sig_id:
                                    mark_signal_executed(token, direction, 'SKIPPED', signal_id=sig_id)
                                skipped += 1
                                continue
                    except Exception as e:
                        log(f'  [WARN] V4 price move check failed: {e}', 'WARN')

                    # ── Velocity check: block if price moving UP ─────────────
                    try:
                        from hermes_constants import ACCEL_300_V4_SHORT_VELOCITY_WINDOW
                        _fc = [float(p['price']) for p in fresh_prices]
                        if len(_fc) > ACCEL_300_V4_SHORT_VELOCITY_WINDOW:
                            _vel = _fc[-1] - _fc[-1 - ACCEL_300_V4_SHORT_VELOCITY_WINDOW]
                            if _vel >= 0:
                                log(f'  🚫 [ACCEL-V4-VEL] {token} {direction} BLOCKED — velocity_positive({_vel:+.6f})')
                                if sig_id:
                                    mark_signal_executed(token, direction, 'SKIPPED', signal_id=sig_id)
                                skipped += 1
                                continue
                    except Exception as e:
                        log(f'  [WARN] V4 velocity check failed: {e}', 'WARN')

                    # ── z_score + wave_phase filter: block oversold + falling ──
                    # Data: z < -2.5 + falling = 0% WR (0W/3L). Price already oversold,
                    # momentum fading — guaranteed bounce. Blocks ZEN (-5.57%), NEAR (-5.05%), SYRUP (-3.71%)
                    try:
                        _fc = [float(p['price']) for p in fresh_prices]
                        if len(_fc) >= 20:
                            _mean_20 = sum(_fc[-20:]) / 20
                            _std_20 = (sum((p - _mean_20) ** 2 for p in _fc[-20:]) / 20) ** 0.5
                            if _std_20 > 0:
                                _exec_z = (_fc[-1] - _mean_20) / _std_20
                                # Check wave phase from signal metadata
                                _meta = sig.get('signal_metadata') or '{}'
                                if isinstance(_meta, str):
                                    import json as _json
                                    _meta = _json.loads(_meta)
                                _wave_phase = _meta.get('wave_phase', '')
                                if _exec_z < -2.5 and _wave_phase == 'falling':
                                    log(f'  🚫 [ACCEL-V4-ZPHASE] {token} {direction} BLOCKED — z={_exec_z:.2f} + wave=falling (oversold bounce risk)')
                                    if sig_id:
                                        mark_signal_executed(token, direction, 'SKIPPED', signal_id=sig_id)
                                    skipped += 1
                                    continue
                    except Exception as e:
                        log(f'  [WARN] V4 z_score+wave_phase check failed: {e}', 'WARN')

                    fresh_result = detect_accel_300_v4_short(token, fresh_prices)
                else:
                    from signals.accel_300_v2_short import detect_accel_300_v2_short, _get_1m_prices
                    fresh_prices = _get_1m_prices(token)
                    if not fresh_prices:
                        log(f'  🚫 [ACCEL-V2-SHORT-STALE] {token} {direction} blocked: no fresh price data for staleness check')
                        if sig_id:
                            mark_signal_executed(token, direction, 'SKIPPED', signal_id=sig_id)
                        skipped += 1
                        continue
                    fresh_result = detect_accel_300_v2_short(token, fresh_prices)
                if fresh_result is None or fresh_result.get('direction') != direction:
                    _stale_tag = 'V4-SHORT' if _is_accel_v4_short else 'V3-SHORT' if _is_accel_v3_short else 'V3-LONG' if _is_accel_v3_long else 'V2-SHORT' if _is_accel_v2 else 'V2-LONG' if _is_accel_v2_long else 'V2'
                    log(f'  🚫 [ACCEL-{_stale_tag}-STALE] {token} {direction} blocked: conditions no longer valid at execution time')
                    if sig_id:
                        mark_signal_executed(token, direction, 'SKIPPED', signal_id=sig_id)
                    skipped += 1
                    continue
            except Exception as e:
                log(f'  [WARN] accel-v2 re-check failed: {e}', 'WARN')

        # ── Context Gate (last gate before execution) ────────────
        # Rule-based handles ~80% (free). LLM only for ambiguous (5-10 calls/hr).
        # Rule-based = hard block (SKIP) or FLIP (direction change). LLM/similar setup = soft advisory (WARN → confidence penalty).
        ctx_verdict, ctx_reason, ctx_penalty = context_gate(token, direction, source, sig)
        if ctx_verdict == 'SKIP':
            log(f'  🚫 [CTX-GATE] {token} {direction} blocked: {ctx_reason}')
            if sig_id:
                mark_signal_executed(token, direction, 'SKIPPED', signal_id=sig_id)
            skipped += 1
            continue
        if ctx_verdict == 'FLIP':
            new_dir = ctx_reason.get('new_dir', direction)
            flip_reason = ctx_reason.get('reason', 'phase flip')
            log(f'  🔄 [CTX-GATE] {token} {direction} → {new_dir}: {flip_reason}')
            direction = new_dir
        elif ctx_verdict == 'WARN' and ctx_penalty:
            confidence = max(confidence - ctx_penalty, 0)
            log(f'  ⚠️ [CTX-GATE] {token} {direction} WARN: {ctx_reason} (conf → {confidence:.0f}%)')
        elif ctx_verdict == 'GO' and ctx_penalty:
            confidence = max(min(confidence + ctx_penalty, 100), 0)
            log(f'  ✅ [CTX-GATE] {token} {direction} GO (hebbian adj {ctx_penalty:+d}): {ctx_reason} (conf → {confidence:.0f}%)')
        else:
            log(f'  ✅ [CTX-GATE] {token} {direction} passed: {ctx_reason or "rule-based GO"}')

        # Hard block: coins with WR < 40% are completely blocked
        from hermes_constants import LOSERS_HARD_BLOCK_WR
        if LOSERS and token.upper() in LOSERS:
            # Check 7d WR for this token — fail CLOSED (block on error)
            _conn = None
            try:
                _conn = psycopg2.connect(**BRAIN_DB_DICT)
                _cur = _conn.cursor()
                _cur.execute("""
                    SELECT ROUND(100.0 * SUM(CASE WHEN pnl_pct > 0 THEN 1 ELSE 0 END) / COUNT(*), 1)
                    FROM trades WHERE token = %s AND server = 'Hermes' AND status = 'closed'
                      AND close_time > NOW() - INTERVAL '7 days'
                """, (token,))
                _row = _cur.fetchone()
                _wr = _row[0] if _row else None
                if _wr is not None and _wr < LOSERS_HARD_BLOCK_WR:
                    log(f'  🚫 [HARD-BLOCK] {token} {direction}: WR={_wr}% < {LOSERS_HARD_BLOCK_WR}% — BLOCKED')
                    skipped += 1
                    continue
                elif _wr is None:
                    # No trades data — fail closed (block)
                    log(f'  🚫 [HARD-BLOCK] {token} {direction}: no trade data — BLOCKED (fail-closed)')
                    skipped += 1
                    continue
            except Exception as e:
                # DB error — fail closed (block trade)
                log(f'  🚫 [HARD-BLOCK] {token} {direction}: DB error ({e}) — BLOCKED (fail-closed)')
                skipped += 1
                continue
            finally:
                if _conn:
                    try: _conn.close()
                    except Exception: pass

        # Losers confidence penalty — heavy penalty, block if still below threshold
        if LOSERS and token.upper() in LOSERS:
            from hermes_constants import LOSERS_CONF_PENALTY
            confidence = max(confidence + LOSERS_CONF_PENALTY, 0)
            log(f'  🗑️ [LOSERS] {token} {direction}: confidence penalty {LOSERS_CONF_PENALTY} → {confidence:.0f}%')
            # Block losers with low confidence after penalty
            if confidence < 50:
                log(f'  🗑️ [LOSERS-BLOCK] {token} {direction} BLOCKED — confidence {confidence:.0f}% < 50% — SKIP')
                skipped += 1
                continue

        # ── EMA300 STABLE CONDITION CHECK for SHORT trades ────────────────────
        # Re-validates only STABLE conditions at execution time.
        # Detection conditions (C2 trend, C4 dist, C5 RSI, C6 red candle) are
        # fragile — they shift in minutes between detection and execution.
        # Stable conditions (C1 price<EMA, C3 slope<0, C7 consec below) don't
        # change quickly and reliably block losers (all 9 losers had C1/C3/C7 fail).
        if direction.upper() == 'SHORT' and 'ema300-dip-short' in (source or ''):
            from hermes_constants import (
                EMA300_DIP_SHORT_EMA_PERIOD,
                EMA300_DIP_SHORT_MIN_CONSEC_BELOW,
                EMA300_DIP_SHORT_MAX_EMA_SLOPE,
                CANDLES_STALENESS_SEC,
            )
            log(f'  🔍 [EMA300-CHECK] {token} {direction} — re-validating stable conditions...')
            _conn_ema = None
            try:
                _conn_ema = sqlite3.connect(HERMES_DATA + '/signals_hermes.db', timeout=5)
                _ema_rows = _conn_ema.execute(
                    "SELECT price, timestamp FROM price_history WHERE token=? ORDER BY timestamp DESC LIMIT 700",
                    (token.upper(),)
                ).fetchall()
                if not _ema_rows or len(_ema_rows) < 500:
                    log(f'  🚫 [EMA300-CHECK] {token} — not enough data ({len(_ema_rows) if _ema_rows else 0} rows)')
                    skipped += 1; continue

                # Staleness check — reject if latest candle is too old
                _latest_ts = _ema_rows[0][1]
                if (time.time() - _latest_ts) > CANDLES_STALENESS_SEC:
                    log(f'  🚫 [EMA300-CHECK] {token} — stale price data ({int((time.time() - _latest_ts)/60)}min old)')
                    skipped += 1; continue

                _prices = [r[0] for r in reversed(_ema_rows)]

                # Compute EMA300 using imported period constant
                _ema_vals = []
                _ema_v = _prices[0]
                _k2 = 2.0 / (EMA300_DIP_SHORT_EMA_PERIOD + 1)
                for _p in _prices:
                    _ema_v = _p * _k2 + _ema_v * (1 - _k2)
                    _ema_vals.append(_ema_v)
                _current_price = _prices[-1]
                _current_ema = _ema_vals[-1]
                _dist = (_current_price - _current_ema) / _current_ema * 100
                _ema_slope = (_ema_vals[-1] - _ema_vals[-20]) / _ema_vals[-20] * 100 if len(_ema_vals) >= 20 else 0

                # C1: Price below EMA300 (ALL 9 losers had price ABOVE at execution)
                if _dist > 0:
                    log(f'  🚫 [EMA300-CHECK] {token} FAIL C1: price above EMA300 (dist={_dist:+.4f}%)')
                    skipped += 1; continue

                # C3: EMA300 slope < MAX_EMA_SLOPE (ALL 9 losers had POSITIVE slope)
                if _ema_slope >= EMA300_DIP_SHORT_MAX_EMA_SLOPE:
                    log(f'  🚫 [EMA300-CHECK] {token} FAIL C3: EMA rising ({_ema_slope:+.4f}%)')
                    skipped += 1; continue

                # C7: Sustained downtrend — price below EMA300 for N+ consecutive candles
                _consec = 0
                for _ci in range(len(_prices)-1, -1, -1):
                    if _prices[_ci] < _ema_vals[_ci]:
                        _consec += 1
                    else:
                        break
                if _consec < EMA300_DIP_SHORT_MIN_CONSEC_BELOW:
                    log(f'  🚫 [EMA300-CHECK] {token} FAIL C7: not sustained ({_consec} consec below EMA < {EMA300_DIP_SHORT_MIN_CONSEC_BELOW})')
                    skipped += 1; continue

                log(f'  ✅ [EMA300-CHECK] {token} — stable conditions PASS (slope={_ema_slope:+.3f}% consec={_consec})')
            except Exception as _e:
                log(f'  🚫 [EMA300-CHECK] {token} — ERROR: {_e} — BLOCKED (fail-closed)')
                skipped += 1; continue
            finally:
                if _conn_ema:
                    _conn_ema.close()

        if dry_run:
            log(f'  → [DRY-RUN] Would enter {token} {direction}')
            # Don't mark executed in dry-run — nothing is real
            entered += 1
            # Don't increment open_count in dry-run — no real position opened
            continue

        # Get per-token leverage from Hyperliquid
        lev = get_max_leverage(token)
        lev = min(lev, 5)   # hard cap at 5x (safer for all directions)
        # linreg-fade: pin to LINREG_FADE_LEVERAGE — the validated V8 exit
        # structure only survives the hard_max_loss floor at lev1 (V11 vs V10:
        # WR 52.8% vs 25-32% — brain/linreg-fade-research.md). Guardrail stays
        # fully intact; leverage adapts to it instead of exempting it.
        if 'linreg-fade' in (source or '') or 'linreg_fade' in (source or ''):
            try:
                from hermes_constants import LINREG_FADE_LEVERAGE
                lev = LINREG_FADE_LEVERAGE
                log(f'  [LINREG-FADE] {token} {direction} — leverage pinned to {lev}x (HML floor -4% price, V11)')
            except ImportError:
                # FAIL LOUDLY (bug_hunter LOW-2): degrading to lev5 puts the
                # hard_max_loss floor at -0.8% price = the V10 regime where the
                # edge is dead (WR 25-32%). Pin lev1 as the safe fallback.
                lev = 1
                log(f'  [LINREG-FADE][ERROR] {token} {direction} — LINREG_FADE_LEVERAGE missing from hermes_constants; FALLBACK lev=1 (was lev5 = V10 dead-edge regime)', 'ERROR')

        # BUG-26 fix: claim signal atomically BEFORE brain.py call.
        # This prevents double-execution when multiple scripts run same minute.
        # Use signal_id if available, else fall back to legacy token+direction match.
        log(f'  → mark_signal_executed(token={token}, direction={direction}, signal_id={sig_id}) — atomic claim')
        claimed = mark_signal_executed(token, direction, signal_id=sig_id)
        log(f'  ← mark_signal_executed returned: {claimed} (0=failed/already-claimed, 1=success)')
        if sig_id is not None and claimed == 0:
            # Signal already claimed by another process — skip this one
            log(f'SKIP: {token} {direction} — signal {sig_id} already claimed (executed by another runner) [executed=1 in DB]')
            skipped += 1
            continue

        elif sig_id is None:
            # Legacy hot-set format (no signal_id): fallback claim via token+direction.
            # Two cases:
            #   claimed=1: this process won the fallback race, proceed to brain.py
            #   claimed=0: another process already claimed via a valid sig_id — skip
            # BUG-FIX (2026-05-20): Without this check, sig_id=None + claimed=0 proceeds
            # to brain.py anyway, opening an HL position with no valid signal claim.
            # This creates phantom orphans — HL position opened, DB INSERT fails (already
            # claimed by another process), HL rollback succeeds but signal is stuck.
            if claimed == 0:
                log(f'SKIP: {token} {direction} — sig_id=None but claimed=0, another process with valid sig_id already owns this token+direction slot')
                skipped += 1
                continue
            log(f'  ⚠️ sig_id=None for {token} {direction} — legacy hot-set format, proceeding via token+direction fallback claim')
        
        # ── STALENESS CHECK: Don't execute expired signals ─────────────────
        # Check if signal is still valid (not expired) before executing
        if sig_id:
            try:
                _conn_check = sqlite3.connect(RUNTIME_DB, timeout=5)
                _cur_check = _conn_check.cursor()
                _cur_check.execute('''
                    SELECT decision, created_at FROM signals WHERE id=?
                ''', (sig_id,))
                _sig_row = _cur_check.fetchone()
                _conn_check.close()
                if _sig_row:
                    _sig_decision, _sig_created = _sig_row
                    if _sig_decision == 'EXPIRED':
                        log(f'SKIP: {token} {direction} — signal {sig_id} is EXPIRED (created={_sig_created}), not executing stale trade')
                        skipped += 1
                        # FIX (BUG-051, 2026-10-11): release the claim taken at line 4549.
                        # Without this the row stays decision='EXECUTED'/executed=1 with no
                        # trade — it can never be retried AND it pollutes executed-vs-traded
                        # winrate analytics. SKIPPED is the correct terminal state for a
                        # considered-but-not-traded signal.
                        # FIX (BUG-051b, 2026-10-11 CEO): was mark_signal_executed('SKIPPED')
                        # — silent no-op, that UPDATE is guarded WHERE executed=0 and the
                        # claim already set executed=1. release_signal_claim clears the claim.
                        release_signal_claim(sig_id, 'SKIPPED',
                                             reason='claim-before-validate: signal EXPIRED at execution time')
                        continue
                    # Check age: if signal is older than 15 minutes, skip
                    if _sig_created:
                        try:
                            _sig_age_min = (time.time() - time.mktime(time.strptime(_sig_created, '%Y-%m-%d %H:%M:%S'))) / 60
                            if _sig_age_min > 15:
                                log(f'SKIP: {token} {direction} — signal {sig_id} is {_sig_age_min:.0f}min old (>15min), too stale to execute')
                                skipped += 1
                                # FIX (BUG-051b): release claim — was leaking EXECUTED rows.
                                release_signal_claim(sig_id, 'SKIPPED',
                                                     reason=f'claim-before-validate: stale signal {_sig_age_min:.0f}min old at execution')
                                continue
                        except Exception:
                            pass
                else:
                    # Signal doesn't exist — block trade
                    log(f'SKIP: {token} {direction} — signal {sig_id} does not exist in DB, blocking stale trade')
                    skipped += 1
                    # FIX (BUG-051b): release claim — was leaking EXECUTED rows.
                    release_signal_claim(sig_id, 'SKIPPED',
                                         reason='claim-before-validate: signal missing from DB at execution')
                    continue
            except Exception as _e:
                log(f'  WARN: staleness check failed for {token}: {_e}')

        # ── RSI DRIFT DETECTION (2026-09-22) ──────────────────────────────
        # If stored RSI differs from live 1m RSI by >15 points, reject.
        # This catches entries where the signal was created during an extreme
        # but the extreme reversed before execution.
        try:
            _stored_rsi = sig.get('rsi') or sig.get('rsi_14') if isinstance(sig, dict) else None
            if _stored_rsi is not None:
                _live_rsi = None
                _rsi_conn = None
                try:
                    _rsi_conn = sqlite3.connect(CANDLES_DB, timeout=5)
                    _rsi_cur = _rsi_conn.cursor()
                    _rsi_cur.execute("SELECT close FROM candles_1m WHERE token=? AND is_closed=1 ORDER BY ts DESC LIMIT 15", (token.upper(),))
                    _rsi_closes = [r[0] for r in _rsi_cur.fetchall()]
                    if len(_rsi_closes) >= 14:
                        # DESC order: index 0 = most recent. Reverse for correct delta direction.
                        _rsi_closes.reverse()
                        _deltas = [_rsi_closes[i] - _rsi_closes[i-1] for i in range(1, len(_rsi_closes))]
                        _gains = [d if d > 0 else 0 for d in _deltas[-14:]]
                        _losses = [-d if d < 0 else 0 for d in _deltas[-14:]]
                        _ag = sum(_gains) / 14
                        _al = sum(_losses) / 14
                        if _al > 0:
                            _live_rsi = 100 - (100 / (1 + _ag / _al))
                except Exception:
                    pass
                finally:
                    if _rsi_conn:
                        try: _rsi_conn.close()
                        except: pass
                
                if _live_rsi is not None:
                    _drift = abs(_stored_rsi - _live_rsi)
                    if _drift > 15:
                        log(f'  🚫 [RSI-DRIFT] {token} {direction}: stored RSI={_stored_rsi:.1f} vs live={_live_rsi:.1f} (drift={_drift:.1f} > 15) — extreme reversed, blocking')
                        if sig_id:
                            release_signal_claim(sig_id, 'SKIPPED', reason='post-claim block: RSI-DRIFT extreme reversed at execution')
                        skipped += 1
                        continue
        except Exception as _e:
            log(f'  WARN: RSI drift check failed for {token}: {_e}')

        # ── pump-chain+ stale block (brain_auditor 2026-09-16) ─────────
        # pump-chain+ STALE: 0% WR, 5 trades, -$0.73/7d. Fresh: 50% WR +$0.45.
        # Block pump-chain+ signals older than PUMP_CHAIN_STALE_BLOCK_AGE_MIN.
        try:
            if sig_id and source and 'pump-chain+' in source:
                from hermes_constants import PUMP_CHAIN_STALE_BLOCK_AGE_MIN
                _conn_pcb = sqlite3.connect(RUNTIME_DB, timeout=5)
                _cur_pcb = _conn_pcb.cursor()
                _cur_pcb.execute('SELECT created_at FROM signals WHERE id=?', (sig_id,))
                _pcb_row = _cur_pcb.fetchone()
                _conn_pcb.close()
                if _pcb_row and _pcb_row[0]:
                    try:
                        _pcb_ts = time.mktime(time.strptime(_pcb_row[0], '%Y-%m-%d %H:%M:%S'))
                        _pcb_age_min = (time.time() - _pcb_ts) / 60
                        if _pcb_age_min > PUMP_CHAIN_STALE_BLOCK_AGE_MIN:
                            log(f'  🚫 [PUMP-CHAIN-STALE] {token} {direction}: signal {sig_id} is {_pcb_age_min:.0f}min old (> {PUMP_CHAIN_STALE_BLOCK_AGE_MIN}min) — 0% WR when stale, blocking')
                            release_signal_claim(sig_id, 'SKIPPED', reason='post-claim block: PUMP-CHAIN-STALE signal too old at execution')
                            skipped += 1
                            continue
                    except Exception:
                        pass
        except Exception as _e:
            log(f'  WARN: pump-chain+ stale check failed for {token}: {_e}')

        # ── Trade pending checkpoint ───────────────────────────────────
        try:
            checkpoint_write('trade_pending', {'token': token, 'direction': direction, 'original_direction': flipped_direction})
        except Exception:
            pass

        # ── Compute gap_at_entry for _signal_metadata ─────────────────
        # CEO 2026-09-23: Fallback to shorter EMA (100/50) for tokens with <300 candles.
        # Chase filter was blind to gap for mover+, volume-breakout-long+ (NULL gap).
        try:
            from signal_schema import get_price_history
            _candles = get_price_history(token, lookback_minutes=1550)  # 310 candles × 5m
            if _candles:
                _closes = [float(c[1]) for c in _candles]
                _ema_period = None
                if len(_closes) >= 300:
                    _ema_period = 300
                elif len(_closes) >= 100:
                    _ema_period = 100
                elif len(_closes) >= 50:
                    _ema_period = 50
                if _ema_period and _ema_period <= len(_closes):
                    _ema_val = _closes[0]
                    _mult = 2 / (_ema_period + 1)
                    for _p in _closes[1:]:
                        _ema_val = _p * _mult + _ema_val * (1 - _mult)
                    if _ema_val > 0:
                        _gap_at_entry = round((price - _ema_val) / _ema_val * 100, 4)
        except Exception:
            pass

        # ── Inject staleness + gap into signal_metadata ───────────────
        _exec_meta = None
        if sig.get('signal_metadata'):
            try:
                _exec_meta = json.loads(sig['signal_metadata']) if isinstance(sig['signal_metadata'], str) else dict(sig['signal_metadata'])
            except Exception:
                _exec_meta = {}
        else:
            _exec_meta = {}
        if _gap_at_entry is not None:
            _exec_meta['gap_at_entry'] = _gap_at_entry
        if _staleness_min is not None:
            _exec_meta['staleness_minutes'] = _staleness_min
        # ponytail: inject RSI for post-trade analysis (was 100% NULL 350/350)
        try:
            _meta_rsi = sig.get('rsi') or sig.get('rsi_14') if isinstance(sig, dict) else None
            if _meta_rsi is not None:
                _exec_meta['rsi'] = round(float(_meta_rsi), 2)
        except Exception:
            pass
        # ponytail: inject volume_spike — hotset first, crash_signal fallback
        _vs = sig.get('volume_spike')
        if _vs is None and _crash_signal is not None:
            _vs = getattr(_crash_signal, 'volume_spike', None)
        if _vs is not None:
            _exec_meta['volume_spike'] = round(float(_vs), 2)
        # ponytail: inject final_confidence for post-trade analysis (was 100% NULL)
        if sig.get('final_confidence') is not None:
            _exec_meta['final_confidence'] = sig['final_confidence']
        # brain_auditor #33: stamp coin-level regime for SQL-native analysis.
        # Watchdog thesis: "coin regime at entry is the discriminator" — but
        # coin_regime was never written to _signal_metadata (only btc_regime).
        # Zero-behavior: read-only from _hotset_regime (already in scope).
        try:
            _cr, _crc = _hotset_regime.get(token, ('NEUTRAL', 0))
            _exec_meta['coin_regime'] = _cr
            _exec_meta['coin_regime_conf'] = _crc
        except Exception:
            pass
        # brain_auditor #60: stamp detect->exec RSI drift (zero-behavior).
        # AGENTS.md CFX class: detect RSI 44.6 passed gates, exec RSI 31.28 by
        # fill — drift magnitude was never SQL-verifiable. rsi (detect) is
        # already stamped above; live RSI here = _ctx_gate_get_rsi = rsi_utils
        # 1m (matches the :1189 safety floor, NOT the :2113 exec hard floor
        # which is rsi_utils 5m, NOT the compactor approval floor which is an
        # inline 5m simple-avg). #80 measured: the three sources straddle the
        # <45 decision 17-34% of obs (brain/analysis/rsi_source_disagreement_
        # 2026-10-22.out) — do not treat rsi_exec as "the gate's view".
        # Enables: does |drift| predict losses (pre-registered n>=30).
        try:
            _drift_detect = _exec_meta.get('rsi_14') if _exec_meta.get('rsi_14') is not None else _exec_meta.get('rsi')
            _drift_live = _ctx_gate_get_rsi(token)
            if _drift_detect is not None and _drift_live is not None:
                _exec_meta['rsi_detect'] = round(float(_drift_detect), 2)
                _exec_meta['rsi_exec'] = round(float(_drift_live), 2)
                _exec_meta['rsi_drift'] = round(abs(float(_drift_live) - float(_drift_detect)), 2)
        except Exception:
            pass
        # brain_auditor #141: stamp component-level co-signal source (zero-behavior).
        # Closes #138's "compactor co-signal stamp in flight": trades only carried
        # signal names (trades.signal), never the confluence string the COSIG-GATE
        # sees (e.g. 'bb_bounce+,ma100-cross+'), so solo-vs-confluence outcomes for
        # the STANDALONE_BYPASS cohort (bb-bounce etc.) were unmeasurable.
        # Same pattern as coin_regime/rsi_drift stamps above; read-only, no gate.
        try:
            _cs_src = sig.get('source')
            if _cs_src:
                _exec_meta['source'] = _cs_src
        except Exception:
            pass
        # brain_auditor #191: stamp BTC tape state at exec (zero-behavior).
        # Run #191 census: 14 detect-stamped fields all FAIL to separate
        # armed(MFE>=0.40) from unarmed (best p=0.119, all fk>29%); yet every
        # live steer runs on "1m above/below EMA300" — the one variable the
        # audit trail never recorded. Read-only from continuum.db (same row
        # the CHASE composite already reads). Enables the tape-state arm
        # census once n accumulates; no gate reads these keys.
        try:
            _btc_tape_conn = sqlite3.connect(
                os.path.join(HERMES_DATA, 'continuum.db'), timeout=3)
            try:
                _btc_tape_row = _btc_tape_conn.execute(
                    "SELECT price, ema300, ema300_position, ema300_duration, "
                    "consecutive_above, consecutive_below, trend_quality, ts "
                    "FROM continuum_states WHERE token='BTC' AND timeframe='1m' "
                    "ORDER BY ts DESC LIMIT 1"
                ).fetchone()
            finally:
                _btc_tape_conn.close()
            if _btc_tape_row and _btc_tape_row[7] and (time.time() - _btc_tape_row[7]) < 600:
                _bt_price, _bt_ema = _btc_tape_row[0], _btc_tape_row[1]
                if _bt_ema and _bt_price is not None:
                    _exec_meta['btc_ema300_dist_pct'] = round(
                        (float(_bt_price) - float(_bt_ema)) / float(_bt_ema) * 100, 4)
                _exec_meta['btc_ema300_position'] = _btc_tape_row[2]
                _exec_meta['btc_ema300_duration'] = _btc_tape_row[3]
                # streak only meaningful while strictly ABOVE/BELOW; 'AT' is the
                # dominant live state and would otherwise record below=0 as a streak.
                if _btc_tape_row[2] == 'ABOVE':
                    _exec_meta['btc_ema300_streak'] = _btc_tape_row[4]
                elif _btc_tape_row[2] == 'BELOW':
                    _exec_meta['btc_ema300_streak'] = _btc_tape_row[5]
                _exec_meta['btc_trend_quality'] = _btc_tape_row[6]
        except Exception:
            pass

        # ── CHASE COMPOSITE filter: block LONG chasing extended moves ─────
        # 7d: z>2.5 OR gap>1.0% LONG = 15T 20%WR -$1.25. Non-chase: 96T 53.1%WR +$1.28.
        try:
            from hermes_constants import CHASE_FILTER_ENABLED, CHASE_ZSCORE_MAX, CHASE_GAP_MAX_PCT
        except ImportError:
            CHASE_FILTER_ENABLED = False
        if CHASE_FILTER_ENABLED and direction.upper() == 'LONG':
            _sig_z = sig.get('z_score')
            if _sig_z is None:
                _sig_z = _ctx_gate_get_zscore(token)
            _is_chase = False
            _chase_reason = ''
            # FIX 2026-10-11: bull structure override — gap relaxed to 3.0% in bull.
            _chase_gap_limit = CHASE_GAP_MAX_PCT
            try:
                _chg_conn = sqlite3.connect(os.path.join(HERMES_DATA, 'continuum.db'), timeout=3)
                try:
                    _chg_row = _chg_conn.execute(
                        "SELECT state_score, zscore_tier, ts FROM continuum_states "
                        "WHERE token='BTC' ORDER BY ts DESC LIMIT 1"
                    ).fetchone()
                finally:
                    _chg_conn.close()
                if _chg_row and _chg_row[2] and (time.time() - _chg_row[2]) < 600:
                    if _chg_row[0] is not None and _chg_row[0] > 80 and _chg_row[1] == 'STRONG_POS':
                        _chase_gap_limit = 3.0
            except Exception:
                pass
            # FIX 2026-10-12 CEO: quality-tiered exemption — high-conf proven setups
            # get wider gap limit. Historical gap>2% losers conf 71-102; GRASS conf 193
            # setup WR 75% blocked at 4.66% and ran +29%. Only widens GAP branch.
            try:
                from hermes_constants import (CHASE_EXEMPT_MIN_CONF, CHASE_EXEMPT_MIN_SETUP_N,
                                               CHASE_EXEMPT_MIN_SETUP_WR, CHASE_EXEMPT_GAP_MAX)
                _exc_conf = sig.get('final_confidence') or 0
                if _exc_conf >= CHASE_EXEMPT_MIN_CONF and _gap_at_entry is not None:
                    _exc_setup = similar_setup_lookup(token, source, direction)
                    if (_exc_setup and _exc_setup.n >= CHASE_EXEMPT_MIN_SETUP_N
                            and _exc_setup.win_rate * 100 >= CHASE_EXEMPT_MIN_SETUP_WR):
                        _chase_gap_limit = CHASE_EXEMPT_GAP_MAX
                        log(f'  [CHASE-EXEMPT] {token} {direction}: conf={_exc_conf:.0f} '
                            f'setup n={_exc_setup.n} WR={_exc_setup.win_rate*100:.0f}% '
                            f'→ gap limit relaxed to {_chase_gap_limit}%')
            except Exception:
                pass
            if _sig_z is not None and float(_sig_z) > CHASE_ZSCORE_MAX:
                _is_chase = True
                _chase_reason = f'z={_sig_z}>{CHASE_ZSCORE_MAX}'
            elif _gap_at_entry is not None and _gap_at_entry > _chase_gap_limit:
                _is_chase = True
                _chase_reason = f'gap={_gap_at_entry:.2f}%>{_chase_gap_limit}%'
            if _is_chase:
                log(f'  🎯 [CHASE-BLOCK] {token} {direction} BLOCKED — {_chase_reason}')
                if sig_id:
                    release_signal_claim(sig_id, 'SKIPPED', reason='post-claim block: CHASE-BLOCK entry chasing at execution')
                skipped += 1
                continue

        # ── CHASE-RATIO shadow gate (brain_auditor 2026-10-13) ────────────
        # Block when most of the 15m direction-signed move happened in the last
        # 5m (chasing the candle). Shadow logs only until soak review Oct 15.
        try:
            from hermes_constants import CHASE_RATIO_SHADOW, CHASE_RATIO_MIN_MOVE15, CHASE_RATIO_MAX
            _cr_now = time.time()
            _cr_conn = sqlite3.connect(CANDLES_DB, timeout=5)
            try:
                # k-tokens stored lowercase (kSHIB etc.) — exact match first,
                # .upper() fallback only if fresh rows missing (reviewer bug fix)
                _cr_rows = _cr_conn.execute(
                    "SELECT ts, close FROM candles_1m WHERE token=? AND is_closed=1 AND ts>? ORDER BY ts",
                    (token, int(_cr_now) - 900)).fetchall()
                if len(_cr_rows) < 6:
                    _cr_rows = _cr_conn.execute(
                        "SELECT ts, close FROM candles_1m WHERE token=? AND is_closed=1 AND ts>? ORDER BY ts",
                        (token.upper(), int(_cr_now) - 900)).fetchall()
            finally:
                _cr_conn.close()
            if len(_cr_rows) >= 6:
                _cr_sgn = 1 if direction.upper() == 'LONG' else -1
                _cr_m5 = _cr_sgn * (_cr_rows[-1][1] - _cr_rows[-6][1]) / _cr_rows[-6][1] * 100
                _cr_m15 = _cr_sgn * (_cr_rows[-1][1] - _cr_rows[0][1]) / _cr_rows[0][1] * 100
                if abs(_cr_m15) >= CHASE_RATIO_MIN_MOVE15:
                    _cr_ratio = abs(_cr_m5) / abs(_cr_m15)
                    if _cr_ratio > CHASE_RATIO_MAX:
                        # CHASE-RATIO KILLED (registry default executed 2026-10-31, audit
                        # 9e6368df): enforce counterfactual COSTS $1.27/17d — n=38 joined,
                        # 18 trail-winner blocks vs bar=0, both split-halves negative
                        # (+$0.21 / +$1.06) — matches #188's own revert on 46% larger n.
                        # Gate inert: NO log, NO block. (Flag left True as history;
                        # flipping it would ENFORCE — the BUG-068 inversion class.)
                        pass
        except Exception as _cr_e:
            log(f'  [CHASE-RATIO] err {token}: {_cr_e}')

        # ── CHASE-MOVE shadow gate (brain_auditor 2026-10-27, run #188) ────
        # Direction-signed % price has already travelled past the last completed
        # 5m close BEFORE we enter. >0.3% = the move happened before we arrived
        # (30d 60T 23.3%WR -$3.31, z=-3.49; 4.3% of winners; novel vs SPIKE +
        # CHASE_RATIO). Log-only until soak review 2026-11-10 (CEO D2).
        try:
            from hermes_constants import CHASE_MOVE_SHADOW, CHASE_MOVE_MAX_PCT
            _cm_now = int(time.time())
            _cm_conn = sqlite3.connect(CANDLES_DB, timeout=5)
            try:
                _cm_last5 = _cm_conn.execute(
                    "SELECT close FROM candles_5m WHERE token=? AND is_closed=1 AND ts<? "
                    "ORDER BY ts DESC LIMIT 1", (token, _cm_now)).fetchone()
                if _cm_last5 is None:
                    _cm_last5 = _cm_conn.execute(
                        "SELECT close FROM candles_5m WHERE token=? AND is_closed=1 AND ts<? "
                        "ORDER BY ts DESC LIMIT 1", (token.upper(), _cm_now)).fetchone()
                _cm_px = _cm_conn.execute(
                    "SELECT close FROM candles_1m WHERE token=? AND is_closed=1 "
                    "ORDER BY ts DESC LIMIT 1", (token,)).fetchone()
                if _cm_px is None:
                    _cm_px = _cm_conn.execute(
                        "SELECT close FROM candles_1m WHERE token=? AND is_closed=1 "
                        "ORDER BY ts DESC LIMIT 1", (token.upper(),)).fetchone()
            finally:
                _cm_conn.close()
            # live price preferred: a chase move completes inside one 1m bar, so a
            # stale 1m close under-reads it. get_current_price is cached.
            try:
                _cm_live = get_current_price(token)
                if _cm_live:
                    _cm_px = (_cm_live,)
            except Exception:
                pass
            if _cm_last5 and _cm_px and float(_cm_last5[0]) > 0:
                _cm_sgn = 1 if direction.upper() == 'LONG' else -1
                _cm_move = _cm_sgn * (float(_cm_px[0]) - float(_cm_last5[0])) / float(_cm_last5[0]) * 100
                if _cm_move >= CHASE_MOVE_MAX_PCT:
                    # CHASE-MOVE KILLED (registry entry created with this execution,
                    # 2026-10-31; audit 9e6368df): enforce counterfactual COSTS $0.41 —
                    # n=15, 9 trail-winner blocks (bar=0 = revert trip). KEY INSIGHT: the
                    # 30d signal-time edge (-$3.31, z=-3.49) does NOT transfer to exec-time
                    # — exec shadows only see trades that survived every upstream gate, so
                    # the blocked set is winners (signal-time edge != exec-time edge).
                    # Gate inert: NO log, NO block. (Flag stays True as history; flipping
                    # it would BLOCK — the BUG-068 inversion class.)
                    pass
        except Exception as _cm_e:
            log(f'  [CHASE-MOVE] err {token}: {_cm_e}')

        # ── pump-chain+ MAX_ENTRY_GAP filter: block chasing entries ──────────
        # 14d: gap>1.5% pump-chain+ LONG = 6T 33.3%WR -$0.43. Blocks 4 losers,2 marginal winners.
        # FIX 2026-10-11: bull structure override — gap relaxed to 3.0% when BTC score>80+STRONG_POS.
        # Pump-chain fires AFTER the pump, so gap is naturally >1.5%. In a bull, entering
        # with wider gap is profitable; the 1.5% cap made pump-chain+ unexecutable during pumps.
        try:
            from hermes_constants import PUMP_CHAIN_LONG_MAX_ENTRY_GAP
            _pc_st = f"{sig.get('signal_type') or ''} {source or ''}"
            if ('pump-chain' in _pc_st or 'pump_chain' in _pc_st) and direction.upper() == 'LONG':
                _pc_gap_limit = PUMP_CHAIN_LONG_MAX_ENTRY_GAP
                # Bull structure override
                try:
                    _pcg_conn = sqlite3.connect(os.path.join(HERMES_DATA, 'continuum.db'), timeout=3)
                    try:
                        _pcg_row = _pcg_conn.execute(
                            "SELECT state_score, zscore_tier, ts FROM continuum_states "
                            "WHERE token='BTC' ORDER BY ts DESC LIMIT 1"
                        ).fetchone()
                    finally:
                        _pcg_conn.close()
                    if _pcg_row and _pcg_row[2] and (time.time() - _pcg_row[2]) < 600:
                        if _pcg_row[0] is not None and _pcg_row[0] > 80 and _pcg_row[1] == 'STRONG_POS':
                            _pc_gap_limit = 3.0
                except Exception:
                    pass
                if _gap_at_entry is not None and _gap_at_entry > _pc_gap_limit:
                    log(f'  🎯 [PUMP-CHAIN-GAP-BLOCK] {token} LONG BLOCKED — gap={_gap_at_entry:.2f}%>{_pc_gap_limit}%')
                    if sig_id:
                        release_signal_claim(sig_id, 'SKIPPED', reason='post-claim block: PUMP-CHAIN-GAP-BLOCK price gap too wide at execution')
                    skipped += 1
                    continue
        except ImportError:
            pass

        # ── pump-chain- SHORT dead-gap band: block gap in [-0.5, 0.2) ────────
        # brain_auditor 2026-10-16. 30d: band 27T 22.2%WR -$1.50 (chop aftermath —
        # pump already faded, price near/below EMA, shorting into bounce magnet).
        # Kept: gap>=0.2 31T 45.2% +$0.92; gap<-0.5 55T 43.6% -$0.39.
        # Blocks 6 winners (+$0.58), 21 losers (-$2.08), net +$1.50/30d.
        # Mirror of PUMP_CHAIN_LONG_MAX_ENTRY_GAP (chase-up block) — this is chase-down.
        try:
            from hermes_constants import (
                PUMP_CHAIN_SHORT_DEAD_GAP_BLOCK_ENABLED,
                PUMP_CHAIN_SHORT_DEAD_GAP_MIN,
                PUMP_CHAIN_SHORT_DEAD_GAP_MAX,
            )
            _pcsg_st = f"{sig.get('signal_type') or ''} {source or ''}"
            if (PUMP_CHAIN_SHORT_DEAD_GAP_BLOCK_ENABLED
                    and 'pump-chain' in _pcsg_st and direction.upper() == 'SHORT'
                    and _gap_at_entry is not None
                    and PUMP_CHAIN_SHORT_DEAD_GAP_MIN <= _gap_at_entry < PUMP_CHAIN_SHORT_DEAD_GAP_MAX):
                log(f'  🎯 [PUMP-CHAIN-SHORT-DEAD-GAP] {token} SHORT BLOCKED — gap={_gap_at_entry:.2f}% in [{PUMP_CHAIN_SHORT_DEAD_GAP_MIN},{PUMP_CHAIN_SHORT_DEAD_GAP_MAX}) death band (30d 27T 22.2%WR -$1.50)')
                if sig_id:
                    release_signal_claim(sig_id, 'SKIPPED', reason='post-claim block: PUMP-CHAIN-SHORT-DEAD-GAP pump faded, bounce magnet')
                skipped += 1
                continue
        except ImportError:
            pass

        # ── pump-chain+ LONG dead-gap: block gap < -0.3% (falling knife) ─────
        # brain_auditor 2026-10-17. gap_at_entry < -0.3 = price already below
        # EMA = dump, not a pump. 30d: 25T 32%WR -$0.70; 14d OOS -$0.43.
        # Kept gap>=0.8 44T +$3.12 best band. Blocks 8/46 winners (17.4%),
        # net +$0.70/30d. Mirror of PUMP-CHAIN-SHORT-DEAD-GAP.
        try:
            from hermes_constants import (
                PUMP_CHAIN_LONG_DEAD_GAP_BLOCK_ENABLED,
                PUMP_CHAIN_LONG_DEAD_GAP_MAX,
            )
            _pclg_st = f"{sig.get('signal_type') or ''} {source or ''}"
            if (PUMP_CHAIN_LONG_DEAD_GAP_BLOCK_ENABLED
                    and 'pump-chain' in _pclg_st and direction.upper() == 'LONG'
                    and _gap_at_entry is not None
                    and _gap_at_entry < PUMP_CHAIN_LONG_DEAD_GAP_MAX):
                log(f'  🎯 [PUMP-CHAIN-LONG-DEAD-GAP] {token} LONG BLOCKED — gap={_gap_at_entry:.2f}% < {PUMP_CHAIN_LONG_DEAD_GAP_MAX}% (falling knife, 30d 25T 32%WR -$0.70)')
                if sig_id:
                    release_signal_claim(sig_id, 'SKIPPED', reason='post-claim block: PUMP-CHAIN-LONG-DEAD-GAP price below EMA, not a pump')
                skipped += 1
                continue
        except ImportError:
            pass

        # ── exec-time GAP-FLOOR shadow gate (MoE panel #3, CEO 2026-12-25) ──
        # Trades since 2026-11-19 with |gap_at_entry| < 1.0% at exec = 375T
        # net-of-fee -$9.79 of the total -$11.50 bleed. Shadow: every would-block
        # counterfactual appends to gap_floor_shadow.jsonl. NEVER blocks while
        # EXEC_GAP_FLOOR_ENFORCE=False (BUG-068 gate-inversion class: shipping a
        # gate that blocks when it should only log is the known failure — do not
        # repeat it). Revert: ENFORCE stays False; no constant needs flipping to
        # disable logging (EXEC_GAP_FLOOR_SHADOW=False).
        try:
            from hermes_constants import (
                EXEC_GAP_FLOOR_MIN_PCT,
                EXEC_GAP_FLOOR_SHADOW,
                EXEC_GAP_FLOOR_ENFORCE,
            )
            if _gap_at_entry is not None and abs(_gap_at_entry) < EXEC_GAP_FLOOR_MIN_PCT:
                # volatility regime: signal-time stamp first (sig['volatility_regime']
                # set by vol-gate v2), else live reclass (same pattern as winner-cell).
                _gfd_regime = sig.get('volatility_regime')
                if not _gfd_regime:
                    try:
                        from volatility_gate_v2 import get_atr_pct as _gfd_get_atr, classify_volatility as _gfd_cls
                        _gfd_regime = _gfd_cls(_gfd_get_atr(token))
                    except Exception:
                        _gfd_regime = None
                _gfd = _gap_floor_decision(
                    _gap_at_entry, direction, _gfd_regime,
                    EXEC_GAP_FLOOR_ENFORCE, EXEC_GAP_FLOOR_SHADOW,
                    EXEC_GAP_FLOOR_MIN_PCT,
                )
                if _gfd['should_log']:
                    # Shadow log must NEVER block or crash a real fill — catch
                    # everything around the write (requirement: fail-silent).
                    try:
                        _gfd_rec = {
                            'ts': time.time(),
                            'token': token,
                            'signal_type': sig.get('signal_type'),
                            'source': source,
                            'direction': direction,
                            'gap_at_entry': _gap_at_entry,
                            'volatility_regime': _gfd_regime,
                            'would_block_full': _gfd['would_block_full'],
                            'would_block_cell': _gfd['would_block_cell'],
                            'enforced': EXEC_GAP_FLOOR_ENFORCE,
                        }
                        with open(os.path.join(HERMES_DATA, 'gap_floor_shadow.jsonl'), 'a') as _gfd_f:
                            _gfd_f.write(json.dumps(_gfd_rec) + '\n')
                            _gfd_f.flush()
                    except Exception as _gfd_e:
                        log(f'  [GAP-FLOOR-SHADOW] err {token}: {_gfd_e}')
                if _gfd['blocked']:
                    log(f'  🎯 [GAP-FLOOR-BLOCK] {token} {direction} BLOCKED — |gap|={abs(_gap_at_entry):.2f}%<{EXEC_GAP_FLOOR_MIN_PCT}% (375T -$9.79 since 2026-11-19)')
                    if sig_id:
                        release_signal_claim(sig_id, 'SKIPPED', reason='post-claim block: GAP-FLOOR |gap_at_entry| below floor at execution')
                    skipped += 1
                    continue
        except ImportError:
            pass

        # ── atr-trend wrong-side regime block (brain_auditor #316, 2026-11-29) ──
        # Block atr-trend- SHORT against low-conf LONG_BIAS coin regime. Watchdog
        # pattern: LDO #17156 conf16 / APT #17157 conf45 hard_max_loss shorts while
        # coin regime printed LONG_BIAS — winning side was LONG. 14d: blocked 19T
        # 5W -$0.94 vs kept 25T 72%WR +$0.04 (fisher p=0.005); 30d same-sign
        # (p=0.024). conf>=60 opposite-regime is profitable (+$0.09/75%) and stays
        # open. LONG mirror (atr-trend+ vs SHORT_BIAS): n=8-9T < 20 bar → LOG-ONLY
        # shadow, does not block. Fail-open if coin_regime stamp missing.
        # Revert: ATR_TREND_WRONG_SIDE_BLOCK_ENABLED=False in constants.
        try:
            from hermes_constants import (
                ATR_TREND_WRONG_SIDE_BLOCK_ENABLED,
                ATR_TREND_WRONG_SIDE_REGIME_CONF_MAX,
            )
        except ImportError:
            ATR_TREND_WRONG_SIDE_BLOCK_ENABLED = False
        if ATR_TREND_WRONG_SIDE_BLOCK_ENABLED:
            _atrws_st = f"{sig.get('signal_type') or ''} {source or ''}"
            _atrws_dir = direction.upper()
            if ('atr-trend' in _atrws_st or 'atr_trend' in _atrws_st) and _atrws_dir in ('SHORT', 'LONG'):
                _atrws_cr = (_exec_meta or {}).get('coin_regime')
                _atrws_crc = (_exec_meta or {}).get('coin_regime_conf')
                _atrws_wrong = (
                    (_atrws_dir == 'SHORT' and _atrws_cr == 'LONG_BIAS') or
                    (_atrws_dir == 'LONG' and _atrws_cr == 'SHORT_BIAS')
                )
                try:
                    _atrws_crc_f = float(_atrws_crc) if _atrws_crc is not None else None
                except (TypeError, ValueError):
                    _atrws_crc_f = None
                if (_atrws_wrong and _atrws_crc_f is not None
                        and _atrws_crc_f < ATR_TREND_WRONG_SIDE_REGIME_CONF_MAX):
                    if _atrws_dir == 'SHORT':
                        log(f'  🚫 [ATR-TREND-WRONG-SIDE] {token} {_atrws_dir} BLOCKED — coin_regime={_atrws_cr} conf={_atrws_crc_f:.0f} < {ATR_TREND_WRONG_SIDE_REGIME_CONF_MAX} (fading own regime; 14d blocked 19T -$0.94)')
                        if sig_id:
                            release_signal_claim(sig_id, 'SKIPPED', reason='post-claim block: ATR-TREND-WRONG-SIDE low-conf opposite coin_regime')
                        skipped += 1
                        continue
                    # LONG mirror: n=8-9T < 20 sample bar — log-only shadow
                    log(f'  👁️ [ATR-TREND-WRONG-SIDE-SHADOW] {token} {_atrws_dir} WOULD-BLOCK — coin_regime={_atrws_cr} conf={_atrws_crc_f:.0f} (mirror n<20, not enforced)')

        success, msg = execute_trade(
            token, direction, price, confidence, source,
            signal_type=sig.get('signal_type', ''),
            leverage=lev, paper=paper, sl_pct=sl_pct,
            trailing_activation=trailing_activation, trailing_distance=trailing_distance,
            trailing_phase2_dist=trailing_phase2,
            experiment=experiment, variant_id=ab.get('sl_variant', ''), test_name='sl-distance-test',
            live_trading=not paper, flipped=bool(flipped_direction), regime=_regime,
            vol_regime=sig.get('volatility_regime'),  # winner-cell match basis (#205)
            # Signal indicator fields — hotset top-level first, then _exec_meta
            # (signal_metadata) fallback. DRIFT-009: dedicated columns were 100% NULL
            # because sig dict lacks top-level rsi/z_score keys; data lives in metadata.
            signal_z_score=sig.get('z_score') or (_exec_meta or {}).get('z_score'),
            signal_rsi_14=sig.get('rsi') or sig.get('rsi_14') or (_exec_meta or {}).get('rsi_14') or (_exec_meta or {}).get('rsi'),
            signal_macd_hist=sig.get('macd_hist') or (_exec_meta or {}).get('macd_hist'),
            signal_momentum_state=sig.get('momentum_state') or (_exec_meta or {}).get('momentum_state'),
            signal_z_score_tier=sig.get('z_score_tier') or (_exec_meta or {}).get('z_score_tier'),
            signal_decision=sig.get('decision') or (_exec_meta or {}).get('decision'),
            # A/B test variant tags
            test_sl_variant=ab.get('sl_variant'),
            test_timing_variant=ab.get('entry_variant'),
            test_trailing_variant=ab.get('ts_variant'),
            # JSONB catch-all: all signal indicator values at entry time
            # sig.get() returns a JSON string from hotset.json — deserialize to dict
            # before passing to execute_trade() which will re-serialize via json.dumps()
            signal_metadata=_exec_meta if _exec_meta else None,
        )

        if success:
            log(f'  → ENTERED: {token} {direction} ({msg})')
            # ── POST-TRADE SL CORRECTION ────────────────────────────────────────
            # If fill price differs from signal price (slippage, context gate flip),
            # the INIT-SL may be on the wrong side. Correct it using actual fill.
            try:
                from hermes_constants import ATR_SL_MIN_INIT
                from psycopg2 import connect as _pg_fix
                _pg = _pg_fix(host='/var/run/postgresql', database='brain', user='postgres')
                _cur = _pg.cursor()
                _cur.execute(
                    "SELECT id, entry_price, hl_entry_price, stop_loss, direction FROM trades "
                    "WHERE token=%s AND direction=%s AND status='open' ORDER BY id DESC LIMIT 1",
                    (token.upper(), direction.upper()))
                _row = _cur.fetchone()
                if _row:
                    _tid, _entry, _hl_entry, _sl, _dir = _row
                    _actual = float(_hl_entry or _entry)
                    _sl_val = float(_sl or 0)
                    if _actual > 0 and _sl_val > 0:
                        if _dir == 'LONG' and _sl_val > _actual:
                            # SL above entry for LONG — wrong side, fix it
                            # FIX (2026-10-16): changed >= to > — breakeven (SL==entry) is LEGAL
                            # and should not be reset (bug_hunter BUG-3)
                            _new_sl = round(_actual * (1 - ATR_SL_MIN_INIT), 8)
                            # STOP-TIGHTEN (exec-time re-placement, Lane-2):
                            # clamp check at the replacement point. ENFORCE=True
                            # since 2026-11-04 => returns the clamped _new_sl
                            # when the cap binds; ENFORCE=False => log-only,
                            # returns _new_sl unchanged. Guarded.
                            try:
                                from tpsl_utils import stop_tighten_sl as _st_hook
                                _new_sl, _st_payload = _st_hook(
                                    source, _actual, _new_sl, current_sl=_sl_val,
                                    token=token, direction=_dir, trade_id=_tid,
                                    site='decider_slfix')
                            except Exception as _st_e:
                                log(f'  [STOP-TIGHTEN-SHADOW] hook error {token}: {type(_st_e).__name__}: {_st_e}')
                            _cur.execute("UPDATE trades SET stop_loss=%s WHERE id=%s", (_new_sl, _tid))
                            _pg.commit()
                            log(f'  [SL-FIX] {token} LONG: SL was {_sl_val:.6f} (above entry {_actual:.6f}), fixed to {_new_sl:.6f}')
                        elif _dir == 'SHORT' and _sl_val < _actual:
                            # SL below entry for SHORT — wrong side, fix it
                            # FIX (2026-10-16): changed <= to < — breakeven (SL==entry) is LEGAL
                            _new_sl = round(_actual * (1 + ATR_SL_MIN_INIT), 8)
                            # STOP-TIGHTEN (exec-time re-placement, Lane-2):
                            # clamp check at the replacement point. ENFORCE=True
                            # since 2026-11-04 => returns the clamped _new_sl
                            # when the cap binds; ENFORCE=False => log-only,
                            # returns _new_sl unchanged. Guarded.
                            try:
                                from tpsl_utils import stop_tighten_sl as _st_hook
                                _new_sl, _st_payload = _st_hook(
                                    source, _actual, _new_sl, current_sl=_sl_val,
                                    token=token, direction=_dir, trade_id=_tid,
                                    site='decider_slfix')
                            except Exception as _st_e:
                                log(f'  [STOP-TIGHTEN-SHADOW] hook error {token}: {type(_st_e).__name__}: {_st_e}')
                            _cur.execute("UPDATE trades SET stop_loss=%s WHERE id=%s", (_new_sl, _tid))
                            _pg.commit()
                            log(f'  [SL-FIX] {token} SHORT: SL was {_sl_val:.6f} (below entry {_actual:.6f}), fixed to {_new_sl:.6f}')
                _cur.close(); _pg.close()
            except Exception as sl_fix_err:
                log(f'  [SL-FIX] Post-trade SL correction failed for {token}: {sl_fix_err}')
            # BUG-26 fix: mark_signal_executed was already called atomically above (before brain.py).
            # Record in ab_results — all three experiments
            _record_ab_trade_opened(token, direction, experiment, ab.get('sl_variant', ''), 'sl-distance-test')
            _record_ab_trade_opened(token, direction, experiment, ab.get('entry_variant', ''), 'entry-timing-test')
            _record_ab_trade_opened(token, direction, experiment, ab.get('ts_variant', ''), 'trailing-stop-test')
            entered += 1
            open_count += 1
            # ── Trade entered event ─────────────────────────────────────
            try:
                log_event(EVENT_TRADE_ENTERED, {'token': token, 'direction': direction, 'price': price, 'confidence': confidence})
            except Exception:
                pass
        else:
            # maker-miss is NOT a brain failure: the ALO order was placed and
            # cancelled with no DB row written (HL-first). Release the claim so
            # the still-valid signal can retry next cycle — bounded by the
            # 10-min signal expiry, so this cannot become the unbounded
            # phantom-trade loop the 2026-09-08 ruling protects against.
            # FIX (audit2 Issue 2): msg is the TAIL of brain's stdout
            # ("...mirror_open FAILED for X: maker_not_filled: ...") — a
            # startswith test was dead code. Match anywhere in msg.
            if sig_id and 'maker_' in str(msg or ''):
                try:
                    # FIX (audit2 Issue 3): 'RETRY' is a dead status — every
                    # hotset/approval query selects decision IN
                    # ('PENDING','APPROVED') AND executed=0, and the stale
                    # sweeper only purges EXPIRED/SKIPPED, so a RETRY row
                    # stranded invisible forever. PENDING re-enters the normal
                    # approval path (combo_key includes the source and the
                    # 9h emission cooldown prevents a sibling PENDING).
                    release_signal_claim(sig_id, 'PENDING', reason=str(msg))
                    log(f'  ⏳ MAKER-MISS: {token} {direction} — {msg}; claim released for retry')
                except Exception as _mm_e:
                    log(f'  ⚠️ maker-miss release failed for {sig_id}: {_mm_e}', 'WARN')
            # BUG-26 fix: rollback the atomic claim since trade failed.
            # Revert executed=0 so the signal can be picked up on next run.
            # BUG-FIX (2026-09-08): Do NOT rollback when brain.py fails — this creates
            # phantom trade loops. brain.py opens HL, DB INSERT fails, HL rollback,
            # sys.exit(1). Signal rollback lets it retry next cycle → same result → loop.
            # Keep signal as "executed" so it doesn't retry. Fresh signals from next
            # pipeline cycle will re-approve if conditions still warrant.
            # FIX (audit2 Issue 3): elif — a maker miss must skip the ENTIRE
            # failure tail (mark_signal_failed would no-op after the PENDING
            # release, but _record_hotset_failure would still credit the
            # 2-fails->1h cooldown for a benign no-fill).
            elif sig_id:
                log(f'  ⚠️ TRADE FAILED: {token} {direction} — signal NOT rolled back (prevents retry loop)')
                # FIX (BUG-052, 2026-10-11 CEO): transition claim → FAILED terminal state.
                # executed=1 stays set (never re-claimed — preserves the 2026-09-08
                # no-retry-loop ruling) but decision='FAILED' tells analytics no trade
                # opened. Before this, failed executions left decision='EXECUTED',
                # polluting executed-vs-traded winrate stats (20 false CFX/NEO rows
                # on 2026-10-11, all SHORT RSI-hard-floor rejections).
                try:
                    if mark_signal_failed(sig_id, reason=f'trade failed at execution: {msg}'):
                        log(f'  🏷️ signal {sig_id} marked FAILED (executed=1, no trade opened) — analytics-safe terminal state')
                    else:
                        log(f'  ⚠️ mark_signal_failed no-op for signal {sig_id} (not in EXECUTED state?)', 'WARN')
                except Exception as _mf_e:
                    log(f'  ⚠️ mark_signal_failed error for signal {sig_id}: {_mf_e}', 'WARN')
                # FIX (BUG-049, 2026-10-11): record the execution failure so the
                # 2-fails→1h cooldown (_check_hotset_cooldown) can engage. Previously
                # _record_hotset_failure was ONLY called at approval-filter time, never
                # in the trade-failed branch — so a token that failed brain.py execution
                # 10x in a row was retried every cycle with no cooldown. This is the
                # mechanism that turns "signal NOT rolled back" into an actual backstop
                # instead of an unbounded retry (see BLUR 2026-10-08, 64 failures/4d).
                # COO-APPROVED-TO-FLIP 2026-10-29 (CEO consult 20261029T0300 + T sign-off):
                # exec-POLICY refusals no longer credit that cooldown (flag
                # HOTSET_FAIL_COUNT_POLICY_REFUSALS=False) — they clear with conditions and
                # were poisoning the cooldown mid-dump (WLFI/BTC/STX/BABY knife cases).
                # Infra failures still record (BUG-049 backstop intact). Revert: flag True.
                _is_pol_refusal = False
                try:
                    from hermes_constants import HOTSET_FAIL_COUNT_POLICY_REFUSALS
                    _is_pol_refusal = (not HOTSET_FAIL_COUNT_POLICY_REFUSALS) and _is_policy_refusal(msg)
                except Exception:
                    _is_pol_refusal = False  # flag/import problem -> legacy behavior (counts)
                if _is_pol_refusal:
                    log(f'  ℹ️ hotset failure NOT recorded (exec-policy refusal, no cooldown): '
                        f'{token} {direction} — {msg}')
                else:
                    try:
                        _record_hotset_failure(token, direction, failures)
                        log(f'  📉 hotset failure recorded: {token} {direction} '
                            f'(count={failures.get(token, {}).get(direction, {}).get("count", "?")})')
                    except Exception as _hf_e:
                        log(f'  ⚠️ failed to record hotset failure for {token} {direction}: {_hf_e}', 'WARN')
            else:
                # [FIX-BUG1] sig_id=None (legacy hot-set without signal_id):
                # Try token+direction fallback rollback so signal isn't stuck permanently.
                # Log CRITICAL since this is a gap that could orphan HL positions.
                log(f'  ⚠️ sig_id=None for {token} {direction} — attempting token+direction fallback rollback', 'WARN')
                try:
                    from signal_schema import rollback_signal_executed
                    rolled = rollback_signal_executed(token, direction, signal_id=None)
                    if rolled:
                        log(f'  🔁 SIGNAL ROLLED BACK (token+direction fallback): {token} {direction} — stays in hot-set for retry')
                    else:
                        log(f'  ⚠️ FALLBACK ROLLBACK FAILED: {token} {direction} — signal may be stuck, manual check needed', 'FAIL')
                except Exception as rb_e:
                    log(f'  ⚠️ FALLBACK ROLLBACK ERROR for {token} {direction}: {rb_e}', 'FAIL')
            log(f'  → FAILED: {msg}')
            # ── Trade failed event ───────────────────────────────────────
            try:
                log_event(EVENT_TRADE_FAILED, {'token': token, 'reason': str(msg)[:200]})
            except Exception:
                pass

    log(f'=== Decider Done: {entered} entered | {skipped} skipped '
        f'| {de_exec} delayed exec | {de_exp} delayed expired '
        f'(open: {open_count}/{MAX_POS})')

    # ── Pipeline heartbeat ─────────────────────────────────────────────────────
    _update_decider_heartbeat()

    return entered, skipped


def _gap_floor_decision(gap, direction, regime, enforce, shadow, min_pct):
    """Pure exec-time gap-floor decision (MoE panel #3, CEO 2026-12-25).

    would_block_full: gap is not None and |gap| < min_pct.
    would_block_cell: full hit AND regime=='HIGH' AND direction LONG —
                      counterfactual dimension recorded in the shadow log.
    should_log:       full hit and (shadow or enforce) — writes the jsonl line.
    blocked:          enforce AND full hit — shadow mode (enforce=False) NEVER
                      blocks (BUG-068 gate-inversion class: a gate that blocks
                      when it should only log is the known failure).
    """
    full = gap is not None and abs(float(gap)) < min_pct
    return {
        'would_block_full': full,
        'would_block_cell': full and regime == 'HIGH' and str(direction or '').upper() == 'LONG',
        'should_log': full and bool(shadow or enforce),
        'blocked': bool(enforce) and full,
    }


if __name__ == '__main__':
    dry = '--dry-run' in sys.argv
    run(dry_run=dry)
