#!/usr/bin/env python3
"""Self-Learning System — automatically detect signal decay and adjust parameters.

Runs daily via systemd timer. Analyzes signal_outcomes, identifies underperforming
signals, adjusts parameters using scientific method (one variable at a time).

Flow:
1. Check if any pending adjustment has matured enough to evaluate
2. If yes: measure before/after, revert if no improvement
3. Analyze performance per signal type (rolling 30 trades)
4. Check goals (WR > 40%, PnL > 0)
5. If failing: identify weakest parameter
6. Adjust ONE parameter (5% step)
7. Log change with baseline snapshot for future evaluation
"""
import json
import os
import re
import sys
import time
import fcntl
import sqlite3
import tempfile
from datetime import datetime, timezone

sys.path.insert(0, os.path.dirname(__file__))
from paths import RUNTIME_DB

# ── Config ──────────────────────────────────────────────────────────────
LOG_FILE = '/root/.hermes/automation/self_learning_log.json'
HERMES_CONSTANTS = '/root/.hermes/scripts/hermes_constants.py'
LOCK_FILE = '/tmp/self-learner.lock'

# Import constants from hermes_constants (single source of truth)
try:
    from hermes_constants import (
        SELF_LEARNER_WR_THRESHOLD as MIN_WR,
        SELF_LEARNER_WR_TARGET as GOAL_WR,
        SELF_LEARNER_MAX_ADJUSTMENTS as MAX_ADJUSTMENTS_PER_DAY,
        SELF_LEARNER_MIN_BETWEEN as MIN_TRADES_BETWEEN,
        CEO_PROTECTED_FLAGS,
        RESEARCH_FLAGS,
    )
except ImportError:
    MIN_WR = 0.30
    GOAL_WR = 0.40
    MAX_ADJUSTMENTS_PER_DAY = 3
    MIN_TRADES_BETWEEN = 15
    CEO_PROTECTED_FLAGS = set()
    RESEARCH_FLAGS = set()

CRITICAL_WR = 0.25  # Below this = emergency disable
GOAL_PROGRESS_FILE = '/root/.hermes/data/goal_progress.json'

# ── Kill threshold config ──────────────────────────────────────────────
KILL_PNL_50 = -2.0    # 50-trade PnL below this → disable
KILL_MAX_CONSEC = 10  # consecutive losses at or above this → disable
KILL_MIN_TRADES = 50  # need at least this many trades to evaluate

# ── Feedback loop config ──────────────────────────────────────────────
FEEDBACK_FILE = '/root/.hermes/data/pending_adjustments.json'
FEEDBACK_MIN_TRADES = 15   # trades needed before evaluating an adjustment
FEEDBACK_IMPROVE_WR = 0.02 # WR must improve by at least 2% to keep adjustment
FEEDBACK_IMPROVE_PNL = 0.0 # PnL must not worsen by more than $0

# ── Combo weight tuning ────────────────────────────────────────────────
COMBO_WEIGHTS_FILE = '/root/.hermes/data/combo_weights.json'
COMBO_MIN_TRADES = 5        # minimum trades to adjust a combo
COMBO_WINDOW_DAYS = 7       # lookback window
COMBO_BOOST_WR = 0.60       # WR above this → boost
COMBO_SUPPRESS_WR = 0.40    # WR below this → suppress
COMBO_SUPPRESS_PNL = -0.10  # avg PnL below this with 10+ trades → suppress
COMBO_BOOST_MAX = 1.3
COMBO_SUPPRESS_MIN = 0.5

# Parameter config: name -> {min, max, step, tighten_dir}
# Only params that exist in hermes_constants.py
# CEO_PROTECTED params are checked at adjustment time — skipped if protected
PARAM_CONFIG = {
    # ── Signal Entry Filters ─────────────────────────────────────────────
    'TREND_FILTER_NEUTRAL_PCT': {'min': 0.20, 'max': 0.60, 'step': 0.05, 'tighten': 'down'},
    'SPEED_MIN_THRESHOLD': {'min': 20, 'max': 60, 'step': 5, 'tighten': 'up'},
    'SIGNAL_FILTER_RSI_MAX': {'min': 60, 'max': 85, 'step': 5, 'tighten': 'down'},
    'SIGNAL_FILTER_RSI_MIN': {'min': 20, 'max': 40, 'step': 5, 'tighten': 'up'},
    'SIGNAL_FILTER_SPEED_MIN': {'min': 30, 'max': 60, 'step': 5, 'tighten': 'up'},
    
    # ── R2 Trend Long ────────────────────────────────────────────────────
    'R2_TREND_LONG_MIN_R2': {'min': 0.50, 'max': 0.85, 'step': 0.05, 'tighten': 'up'},
    'R2_TREND_LONG_MIN_SLOPE': {'min': 0.001, 'max': 0.008, 'step': 0.001, 'tighten': 'up'},
    'R2_TREND_LONG_MAX_RSI': {'min': 60, 'max': 85, 'step': 5, 'tighten': 'down'},
    'R2_TREND_LONG_MIN_SPEED': {'min': 20, 'max': 50, 'step': 5, 'tighten': 'up'},
    'R2_TREND_LONG_MAX_BB_POS': {'min': 0.70, 'max': 0.95, 'step': 0.05, 'tighten': 'down'},
    'R2_TREND_LONG_MIN_PRE_MOVE': {'min': 0.1, 'max': 0.5, 'step': 0.05, 'tighten': 'up'},
    'R2_TREND_LONG_MAX_ACCEL': {'min': 0.003, 'max': 0.010, 'step': 0.001, 'tighten': 'down'},
    
    # ── Coin Tracker Hot ─────────────────────────────────────────────────
    'COIN_TRACKER_HOT_MIN_COMPOSITE': {'min': 50, 'max': 75, 'step': 2, 'tighten': 'up'},
    'COIN_TRACKER_HOT_RECENCY_MIN': {'min': 0.20, 'max': 0.50, 'step': 0.05, 'tighten': 'down'},
    'COIN_TRACKER_HOT_CLUSTER_MIN': {'min': 0.5, 'max': 2.0, 'step': 0.5, 'tighten': 'up'},
    
    # ── Exit Parameters (global — affect all signals) ────────────────────
    'ATR_SL_MIN': {'min': 0.008, 'max': 0.025, 'step': 0.002, 'tighten': 'down'},
    'ATR_SL_MAX': {'min': 0.008, 'max': 0.050, 'step': 0.005, 'tighten': 'up'},
    'ATR_TP_MIN': {'min': 0.005, 'max': 0.015, 'step': 0.001, 'tighten': 'up'},
    'ATR_TP_MAX': {'min': 0.015, 'max': 0.040, 'step': 0.005, 'tighten': 'up'},
    'PM_TRAIL_ACTIVATE_PCT': {'min': 0.003, 'max': 0.008, 'step': 0.001, 'tighten': 'down'},
    'PM_TRAIL_DISTANCE_PCT': {'min': 0.001, 'max': 0.005, 'step': 0.001, 'tighten': 'up'},
    
    # ── BB Bounce V2 ─────────────────────────────────────────────────────
    'BB_BOUNCE_V2_BB_TOUCH_PCT': {'min': 0.10, 'max': 0.25, 'step': 0.02, 'tighten': 'down'},
    'BB_BOUNCE_V2_BB_WIDTH_MAX': {'min': 1.5, 'max': 3.5, 'step': 0.25, 'tighten': 'down'},
    'BB_BOUNCE_V2_RSI_MIN': {'min': 25, 'max': 45, 'step': 5, 'tighten': 'up'},
    'BB_BOUNCE_V2_BOUNCE_MIN_PCT': {'min': 0.05, 'max': 0.20, 'step': 0.02, 'tighten': 'up'},
    
    # ── Coiled Spring ────────────────────────────────────────────────────
    'COILED_SPRING_MIN_IMPULSE_PCT': {'min': 1.0, 'max': 2.5, 'step': 0.25, 'tighten': 'up'},
    'COILED_SPRING_RSI_MIN': {'min': 25, 'max': 40, 'step': 5, 'tighten': 'up'},
    'COILED_SPRING_RSI_MAX': {'min': 40, 'max': 60, 'step': 5, 'tighten': 'down'},
    'COILED_SPRING_COIL_VOL_RATIO_MAX': {'min': 0.50, 'max': 0.75, 'step': 0.05, 'tighten': 'down'},
    'COILED_SPRING_TRIGGER_VOL_RATIO': {'min': 1.5, 'max': 3.0, 'step': 0.25, 'tighten': 'up'},
    
    # ── Chain Fire ───────────────────────────────────────────────────────
    'CHAIN_FIRE_MIN_LIFT': {'min': 1.2, 'max': 2.5, 'step': 0.1, 'tighten': 'up'},
    'CHAIN_FIRE_MIN_CONFIDENCE': {'min': 0.50, 'max': 0.80, 'step': 0.05, 'tighten': 'up'},
    'CHAIN_FIRE_MIN_CO_FIRES': {'min': 3, 'max': 8, 'step': 1, 'tighten': 'up'},
    
    # ── Accel 300 V3 ────────────────────────────────────────────────────
    'ACCEL_300_V3_LONG_MIN_GAP': {'min': 1.0, 'max': 3.0, 'step': 0.25, 'tighten': 'up'},
    'ACCEL_300_V3_LONG_MIN_PULLBACK': {'min': 0.20, 'max': 0.50, 'step': 0.05, 'tighten': 'up'},
    'ACCEL_300_V3_LONG_RSI_MAX': {'min': 60, 'max': 75, 'step': 5, 'tighten': 'down'},
    'ACCEL_300_V3_LONG_CHASE_MOVE_MAX': {'min': 1.5, 'max': 3.0, 'step': 0.25, 'tighten': 'down'},
    'ACCEL_300_V3_SHORT_MIN_GAP': {'min': 0.5, 'max': 2.0, 'step': 0.25, 'tighten': 'up'},
    
    # ── Volume Breakout ──────────────────────────────────────────────────
    'VOLUME_BREAKOUT_SPIKE_MULT': {'min': 1.5, 'max': 3.0, 'step': 0.25, 'tighten': 'up'},
    
    # ── Ichimoku ─────────────────────────────────────────────────────────
    'ICHIMOKU_TENKAN_PERIOD': {'min': 7, 'max': 12, 'step': 1, 'tighten': 'down'},
    'ICHIMOKU_KIJUN_PERIOD': {'min': 20, 'max': 32, 'step': 2, 'tighten': 'up'},
    
    # ── Macro / Kill Thresholds ──────────────────────────────────────────
    'MACRO_HIGH_VOL_THRESHOLD': {'min': 0.03, 'max': 0.08, 'step': 0.05, 'tighten': 'down'},
    'MACRO_LOW_WR_THRESHOLD': {'min': 20, 'max': 40, 'step': 0.05, 'tighten': 'up'},
}


def _log(msg):
    print(f"[self-learner] {msg}", flush=True)


def _load_log():
    """Load self-learning log."""
    if os.path.exists(LOG_FILE):
        try:
            with open(LOG_FILE) as f:
                return json.load(f)
        except Exception:
            pass
    return {'changes': [], 'daily_count': 0, 'last_reset': 0}


def _save_log(data):
    """Save self-learning log atomically."""
    try:
        fd, tmp = tempfile.mkstemp(dir=os.path.dirname(LOG_FILE), suffix='.tmp')
        try:
            with os.fdopen(fd, 'w') as f:
                json.dump(data, f, indent=2)
            os.replace(tmp, LOG_FILE)
        except Exception:
            os.unlink(tmp)
            raise
    except Exception as e:
        _log(f"Error saving log: {e}")


# ── Feedback Loop: Track & Evaluate Adjustments ──────────────────────────

def _load_pending():
    """Load pending adjustments awaiting evaluation."""
    if os.path.exists(FEEDBACK_FILE):
        try:
            with open(FEEDBACK_FILE) as f:
                return json.load(f)
        except Exception:
            pass
    return {'pending': [], 'evaluated': []}


def _save_pending(data):
    """Save pending adjustments atomically."""
    try:
        fd, tmp = tempfile.mkstemp(dir=os.path.dirname(FEEDBACK_FILE), suffix='.tmp')
        try:
            with os.fdopen(fd, 'w') as f:
                json.dump(data, f, indent=2)
            os.replace(tmp, FEEDBACK_FILE)
        except Exception:
            os.unlink(tmp)
            raise
    except Exception as e:
        _log(f"Error saving pending adjustments: {e}")


def _record_baseline(signal_type, param, old_value, new_value, wr_before):
    """Record a baseline snapshot before adjustment for future evaluation."""
    # Get current PnL baseline
    trades = _get_recent_trades(signal_type, limit=30)
    pnl_before = _calculate_pnl(trades) if trades else 0
    trade_count_before = len(trades) if trades else 0

    pending = _load_pending()
    pending['pending'].append({
        'timestamp': datetime.now(timezone.utc).isoformat(),
        'signal_type': signal_type,
        'parameter': param,
        'old_value': old_value,
        'new_value': new_value,
        'wr_before': wr_before,
        'pnl_before': pnl_before,
        'trade_count_before': trade_count_before,
    })
    _save_pending(pending)
    _log(f"  RECORDED BASELINE: {signal_type} WR={wr_before:.1%} PnL=${pnl_before:+.2f} trades={trade_count_before}")


def _evaluate_pending():
    """Evaluate pending adjustments: did they help? Revert if not."""
    pending = _load_pending()
    if not pending['pending']:
        return 0

    _log("--- Evaluating pending adjustments ---")
    reverts = 0
    still_pending = []

    for adj in pending['pending']:
        signal_type = adj['signal_type']
        param = adj['parameter']
        old_value = adj['old_value']
        new_value = adj['new_value']
        wr_before = adj['wr_before']
        pnl_before = adj['pnl_before']
        trade_count_before = adj['trade_count_before']
        adj_time = datetime.fromisoformat(adj['timestamp'])

        # Check if enough trades have happened since adjustment
        trades_after = _get_recent_trades(signal_type, limit=50)
        # Filter to trades after the adjustment timestamp
        trades_since = [t for t in trades_after if t.get('created_at', '') > adj['timestamp']]
        n_since = len(trades_since)

        if n_since < FEEDBACK_MIN_TRADES:
            _log(f"  {signal_type}: {n_since}/{FEEDBACK_MIN_TRADES} trades since adjustment — waiting")
            still_pending.append(adj)
            continue

        # Measure outcome
        wr_after = _calculate_wr(trades_since)
        pnl_after = _calculate_pnl(trades_since)
        wr_delta = wr_after - wr_before

        _log(f"  {signal_type} {param}: WR {wr_before:.1%} → {wr_after:.1%} (delta={wr_delta:+.1%}), "
             f"PnL ${pnl_before:+.2f} → ${pnl_after:+.2f}")

        # Decision: keep or revert?
        if wr_delta >= FEEDBACK_IMPROVE_WR:
            # Improvement! Keep the adjustment.
            _log(f"  ✅ KEPT: {param} {old_value} → {new_value} (WR improved {wr_delta:+.1%})")
            pending['evaluated'].append({
                **adj, 'outcome': 'kept', 'wr_after': wr_after,
                'pnl_after': pnl_after, 'evaluated_at': datetime.now(timezone.utc).isoformat()
            })
        else:
            # No improvement — revert to old value
            _log(f"  🔄 REVERTING: {param} {new_value} → {old_value} (WR delta {wr_delta:+.1%}, no improvement)")
            current = _get_current_value(param)
            if current is not None and abs(current - new_value) < 0.01:
                _set_param_value(param, old_value)
                reverts += 1
            pending['evaluated'].append({
                **adj, 'outcome': 'reverted', 'wr_after': wr_after,
                'pnl_after': pnl_after, 'evaluated_at': datetime.now(timezone.utc).isoformat()
            })

    pending['pending'] = still_pending
    # Keep only last 50 evaluated for history
    pending['evaluated'] = pending['evaluated'][-50:]
    _save_pending(pending)
    return reverts


def _get_recent_trades(signal_type, limit=30):
    """Get recent trades for a signal type."""
    try:
        conn = sqlite3.connect(RUNTIME_DB, timeout=5)
        cur = conn.cursor()
        cur.execute("""
            SELECT token, direction, is_win, pnl_pct, pnl_usdt, created_at
            FROM signal_outcomes
            WHERE signal_type LIKE ? AND trade_id IS NOT NULL
            ORDER BY created_at DESC
            LIMIT ?
        """, (f'%{signal_type}%', limit))
        rows = cur.fetchall()
        conn.close()
        return [{'token': r[0], 'direction': r[1], 'win': r[2], 
                 'pnl_pct': r[3], 'pnl_usdt': r[4], 'created_at': r[5]} 
                for r in rows]
    except Exception:
        return []


def _calculate_wr(trades):
    """Calculate win rate from trades list."""
    if not trades:
        return 0
    wins = sum(1 for t in trades if t['win'] == 1)
    return wins / len(trades)


def _calculate_pnl(trades):
    """Calculate total PnL from trades list."""
    return sum(t['pnl_usdt'] or 0 for t in trades)


def _detect_decay(trades):
    """Detect if signal is decaying (WR dropping over time)."""
    if len(trades) < 10:
        return False
    half = len(trades) // 2
    first_wr = _calculate_wr(trades[:half])
    second_wr = _calculate_wr(trades[half:])
    return first_wr - second_wr > 0.15


def _max_consecutive_losses(trades):
    """Compute max consecutive losses in a trades list."""
    max_streak = 0
    current = 0
    for t in trades:
        if t['win'] == 0:
            current += 1
            max_streak = max(max_streak, current)
        else:
            current = 0
    return max_streak


def _get_all_active_signal_types():
    """Get distinct base signal types from recent signal_outcomes.
    
    Filters out combo types (contains ',' or '+') to return only base signals.
    """
    try:
        conn = sqlite3.connect(RUNTIME_DB, timeout=5)
        cur = conn.cursor()
        cur.execute("""
            SELECT DISTINCT signal_type FROM signal_outcomes
            WHERE trade_id IS NOT NULL
            AND created_at > datetime('now', '-30 days')
        """)
        rows = cur.fetchall()
        conn.close()
        # Filter to base signal types only (no combos)
        seen = set()
        result = []
        for r in rows:
            st = r[0]
            # Skip combos (contain comma or plus as separator)
            if ',' in st:
                continue
            # Normalize to base: strip +/- direction suffixes
            base = st.rstrip('+-')
            if base not in seen:
                seen.add(base)
                result.append(base)
        return result
    except Exception:
        return []


def _get_trades_exact(signal_type, limit=50):
    """Get recent trades for exact signal_type match (no LIKE)."""
    try:
        conn = sqlite3.connect(RUNTIME_DB, timeout=5)
        cur = conn.cursor()
        cur.execute("""
            SELECT token, direction, is_win, pnl_pct, pnl_usdt, created_at
            FROM signal_outcomes
            WHERE signal_type = ? AND trade_id IS NOT NULL
            ORDER BY created_at DESC
            LIMIT ?
        """, (signal_type, limit))
        rows = cur.fetchall()
        conn.close()
        return [{'token': r[0], 'direction': r[1], 'win': r[2],
                 'pnl_pct': r[3], 'pnl_usdt': r[4], 'created_at': r[5]}
                for r in rows]
    except Exception:
        return []


def _kill_underperformers():
    """Auto-disable signals with negative 50-trade PnL or 10+ consecutive losses.
    
    REGIME-AWARE: Before killing, checks if signal has winning regimes.
    If a signal wins in at least one regime, it stays alive (species with habitat).
    Only kills if losing in ALL regimes or has no regime data.
    
    Respects CEO_PROTECTED_FLAGS — won't touch protected signals.
    Returns number of signals disabled.
    """
    kills = 0
    signal_types = _get_all_active_signal_types()
    
    # Import regime memory for habitat check
    try:
        from regime_memory import RegimeMemory
        rm = RegimeMemory()
        has_regime_memory = True
    except Exception:
        has_regime_memory = False
    
    for signal_type in signal_types:
        # Skip already-disabled signals
        if _is_signal_disabled(signal_type):
            continue
        
        # Skip CEO-protected signals
        norm = signal_type.upper()
        norm = re.sub(r'\+$', '_PLUS', norm)
        norm = re.sub(r'-$', '_MINUS', norm)
        norm = norm.replace('-', '_')
        flag_name = f'{norm}_ENABLED'
        if flag_name in CEO_PROTECTED_FLAGS:
            _log(f"  KILL CHECK {signal_type}: PROTECTED, skipping")
            continue
        
        trades = _get_trades_exact(signal_type, limit=KILL_MIN_TRADES)
        if len(trades) < KILL_MIN_TRADES:
            continue
        
        pnl = _calculate_pnl(trades)
        max_consec = _max_consecutive_losses(trades)
        
        kill_reason = None
        if pnl < KILL_PNL_50:
            kill_reason = f"50T PnL=${pnl:+.2f} < {KILL_PNL_50}"
        elif max_consec >= KILL_MAX_CONSEC:
            kill_reason = f"{max_consec} consecutive losses >= {KILL_MAX_CONSEC}"
        
        if kill_reason:
            # REGIME-AWARE CHECK: Does this signal have a winning habitat?
            if has_regime_memory:
                winning = rm.get_winning_regimes(signal_type)
                if winning:
                    _log(f"  KILL BLOCKED {signal_type}: {kill_reason} — but has winning regimes: {winning}")
                    _log(f"    → Keeping alive in habitat: {', '.join(winning)}")
                    continue  # Species has a habitat — don't kill it
            
            _log(f"  KILL {signal_type}: {kill_reason}")
            _disable_signal(signal_type)
            kills += 1
    
    return kills


def _disable_signal(signal_type):
    """Disable a signal by setting its _ENABLED flag to False in hermes_constants.py.
    
    HARD RULE: Will NOT disable CEO_PROTECTED_FLAGS. This is non-negotiable.
    """
    try:
        with open(HERMES_CONSTANTS) as f:
            content = f.read()
        
        # Normalize: convert trailing +/- FIRST, then hyphens to underscores
        norm = signal_type.upper()
        norm = re.sub(r'\+$', '_PLUS', norm)
        norm = re.sub(r'-$', '_MINUS', norm)
        norm = norm.replace('-', '_')
        # Try matching e.g. BB_BOUNCE_PLUS from bb_bounce+
        candidates = [f'{norm}_ENABLED']
        if not re.search(rf'^{re.escape(norm)}_ENABLED\s*=', content, re.MULTILINE):
            # Try without trailing direction variants
            base = re.sub(r'_(PLUS|MINUS|LONG|SHORT)$', '', norm)
            candidates = [f'{base}_ENABLED']
        
        for flag in candidates:
            # HARD CHECK: Skip CEO-protected flags — non-negotiable
            if flag in CEO_PROTECTED_FLAGS:
                _log(f"  BLOCKED {flag}: CEO_PROTECTED — cannot disable (human approval required)")
                return False
            
            # HARD CHECK: Skip research/testing flags — NOBODY can touch these
            if flag in RESEARCH_FLAGS:
                _log(f"  BLOCKED {flag}: RESEARCH/TESTING — cannot disable (human only)")
                return False
            
            pattern = rf'^({re.escape(flag)}\s*=\s*)(True|False)'
            match = re.search(pattern, content, re.MULTILINE)
            if match and match.group(2) == 'True':
                content = content[:match.start(1)] + f'{flag} = False' + content[match.end(2):]
                fd, tmp = tempfile.mkstemp(dir=os.path.dirname(HERMES_CONSTANTS), suffix='.tmp')
                try:
                    with os.fdopen(fd, 'w') as f:
                        f.write(content)
                    os.replace(tmp, HERMES_CONSTANTS)
                    _log(f"  DISABLED {flag}")
                except Exception:
                    os.unlink(tmp)
                    raise
                return True
        
        _log(f"  {signal_type}: no _ENABLED flag found to disable")
        return False
    except Exception as e:
        _log(f"Error disabling {signal_type}: {e}")
        return False


def _get_current_value(param_name):
    """Get current parameter value from hermes_constants.py."""
    try:
        with open(HERMES_CONSTANTS) as f:
            for line in f:
                if line.strip().startswith(f'{param_name} ='):
                    parts = line.split('=')
                    if len(parts) >= 2:
                        val_str = parts[1].split('#')[0].strip()
                        return float(val_str)
        return None
    except Exception:
        return None


def _set_param_value(param_name, new_value):
    """Update parameter value in hermes_constants.py atomically."""
    try:
        with open(HERMES_CONSTANTS) as f:
            lines = f.readlines()
        
        for i, line in enumerate(lines):
            if line.strip().startswith(f'{param_name} ='):
                parts = line.split('#')
                comment = f' # {parts[1].strip()}' if len(parts) > 1 else ''
                lines[i] = f'{param_name} = {new_value}{comment}\n'
                break
        
        # Atomic write
        fd, tmp = tempfile.mkstemp(dir=os.path.dirname(HERMES_CONSTANTS), suffix='.tmp')
        try:
            with os.fdopen(fd, 'w') as f:
                f.writelines(lines)
            os.replace(tmp, HERMES_CONSTANTS)
        except Exception:
            os.unlink(tmp)
            raise
        
        return True
    except Exception as e:
        _log(f"Error updating {param_name}: {e}")
        return False


def _find_weakest_param(signal_type):
    """Find the parameter most correlated with poor performance.
    
    Expanded to cover all active signals. Each signal maps to its most
    impactful tunable parameters. The first param in the list is tried first.
    """
    param_map = {
        # ── BB Bounce Family ──────────────────────────────────────────────
        'bb_bounce': ['TREND_FILTER_NEUTRAL_PCT', 'SPEED_MIN_THRESHOLD'],
        'bb_bounce_short': ['TREND_FILTER_NEUTRAL_PCT', 'SPEED_MIN_THRESHOLD'],
        'bb_bounce_v2_long': ['BB_BOUNCE_V2_BB_TOUCH_PCT', 'BB_BOUNCE_V2_RSI_MIN', 'BB_BOUNCE_V2_BOUNCE_MIN_PCT'],
        'bb_bounce_v2_short': ['TREND_FILTER_NEUTRAL_PCT', 'SPEED_MIN_THRESHOLD'],
        # ── R2 Trend ─────────────────────────────────────────────────────
        'r2_trend_long': ['R2_TREND_LONG_MIN_R2', 'R2_TREND_LONG_MIN_SLOPE', 'R2_TREND_LONG_MAX_RSI', 'R2_TREND_LONG_MIN_PRE_MOVE'],
        'r2_trend_short': ['R2_TREND_LONG_MIN_R2', 'R2_TREND_LONG_MIN_SLOPE', 'R2_TREND_LONG_MAX_RSI'],
        # ── Accel 300 ────────────────────────────────────────────────────
        'accel_300_v3_long': ['ACCEL_300_V3_LONG_MIN_GAP', 'ACCEL_300_V3_LONG_MIN_PULLBACK', 'ACCEL_300_V3_LONG_RSI_MAX', 'ACCEL_300_V3_LONG_CHASE_MOVE_MAX'],
        'accel_300_v3_short': ['ACCEL_300_V3_SHORT_MIN_GAP', 'SPEED_MIN_THRESHOLD'],
        'accel_300_v2_long': ['SPEED_MIN_THRESHOLD', 'TREND_FILTER_NEUTRAL_PCT'],
        # ── Coin Tracker ─────────────────────────────────────────────────
        'coin_tracker_hot': ['COIN_TRACKER_HOT_MIN_COMPOSITE', 'COIN_TRACKER_HOT_RECENCY_MIN', 'COIN_TRACKER_HOT_CLUSTER_MIN'],
        # ── Coiled Spring ────────────────────────────────────────────────
        'coiled_spring': ['COILED_SPRING_MIN_IMPULSE_PCT', 'COILED_SPRING_RSI_MIN', 'COILED_SPRING_RSI_MAX', 'COILED_SPRING_TRIGGER_VOL_RATIO'],
        # ── Chain Fire ───────────────────────────────────────────────────
        'chain_fire': ['CHAIN_FIRE_MIN_LIFT', 'CHAIN_FIRE_MIN_CONFIDENCE', 'CHAIN_FIRE_MIN_CO_FIRES'],
        # ── Volume Breakout ──────────────────────────────────────────────
        'volume_breakout': ['VOLUME_BREAKOUT_SPIKE_MULT', 'SPEED_MIN_THRESHOLD'],
        # ── Ichimoku ─────────────────────────────────────────────────────
        'ichimoku': ['ICHIMOKU_TENKAN_PERIOD', 'ICHIMOKU_KIJUN_PERIOD', 'TREND_FILTER_NEUTRAL_PCT'],
        # ──通用 Filter Signals ───────────────────────────────────────────
        'hzscore': ['SPEED_MIN_THRESHOLD', 'TREND_FILTER_NEUTRAL_PCT'],
        'rs': ['SPEED_MIN_THRESHOLD', 'TREND_FILTER_NEUTRAL_PCT'],
        'tl_break': ['TREND_FILTER_NEUTRAL_PCT', 'SPEED_MIN_THRESHOLD'],
        'tl_break_short': ['TREND_FILTER_NEUTRAL_PCT', 'SPEED_MIN_THRESHOLD'],
        'stop_hunt_reversal_long': ['SPEED_MIN_THRESHOLD', 'TREND_FILTER_NEUTRAL_PCT'],
        'return_exhaustion': ['SPEED_MIN_THRESHOLD', 'TREND_FILTER_NEUTRAL_PCT'],
        'return_exhaustion_short': ['SPEED_MIN_THRESHOLD', 'TREND_FILTER_NEUTRAL_PCT'],
        'spike_exhaustion_short': ['SPEED_MIN_THRESHOLD', 'TREND_FILTER_NEUTRAL_PCT'],
        'wave_catcher': ['SPEED_MIN_THRESHOLD', 'TREND_FILTER_NEUTRAL_PCT'],
        'continuation': ['SPEED_MIN_THRESHOLD', 'TREND_FILTER_NEUTRAL_PCT'],
        'engulfing': ['SPEED_MIN_THRESHOLD', 'TREND_FILTER_NEUTRAL_PCT'],
        'liquidation_hunt': ['SPEED_MIN_THRESHOLD', 'TREND_FILTER_NEUTRAL_PCT'],
        'pump_flow': ['SPEED_MIN_THRESHOLD', 'TREND_FILTER_NEUTRAL_PCT'],
        'open_skies': ['SPEED_MIN_THRESHOLD', 'TREND_FILTER_NEUTRAL_PCT'],
        'signal_confluence': ['SPEED_MIN_THRESHOLD', 'TREND_FILTER_NEUTRAL_PCT'],
        # ── Global params (applied to all signals) ───────────────────────
        '_global_exit': ['ATR_SL_MIN', 'ATR_SL_MAX', 'PM_TRAIL_ACTIVATE_PCT', 'PM_TRAIL_DISTANCE_PCT'],
        '_global_filter': ['SIGNAL_FILTER_RSI_MAX', 'SIGNAL_FILTER_RSI_MIN', 'SIGNAL_FILTER_SPEED_MIN'],
    }
    params = param_map.get(signal_type, ['SPEED_MIN_THRESHOLD', 'TREND_FILTER_NEUTRAL_PCT'])
    return params[0] if params else None


def _adjust_param(param_name, direction):
    """Adjust parameter by 5% in given direction. Respects tighten direction."""
    config = PARAM_CONFIG.get(param_name)
    if not config:
        return None
    
    current = _get_current_value(param_name)
    if current is None:
        return None
    
    step = config['step']
    min_val = config['min']
    max_val = config['max']
    tighten_dir = config.get('tighten', 'up')
    
    # Apply direction based on tighten config
    if direction == 'tighten':
        if tighten_dir == 'down':
            new_value = current * (1 - step)  # Tighten = decrease
        else:
            new_value = current * (1 + step)  # Tighten = increase
    else:  # loosen
        if tighten_dir == 'down':
            new_value = current * (1 + step)  # Loosen = increase
        else:
            new_value = current * (1 - step)  # Loosen = decrease
    
    new_value = max(min_val, min(max_val, new_value))
    new_value = round(new_value, 4)
    
    if new_value == current:
        return None
    
    return new_value


def _log_change(signal_type, param, old_value, new_value, reason, wr_before):
    """Log parameter change to file and record baseline for feedback evaluation."""
    log_data = _load_log()

    change = {
        'timestamp': datetime.now(timezone.utc).isoformat(),
        'signal_type': signal_type,
        'parameter': param,
        'old_value': old_value,
        'new_value': new_value,
        'reason': reason,
        'wr_before': wr_before,
    }

    log_data['changes'].append(change)
    log_data['daily_count'] = log_data.get('daily_count', 0) + 1
    _save_log(log_data)

    # Record baseline for feedback loop evaluation
    _record_baseline(signal_type, param, old_value, new_value, wr_before)


def _check_daily_limit():
    """Check if we've hit daily adjustment limit."""
    log_data = _load_log()
    now = datetime.now(timezone.utc)
    last_reset = log_data.get('last_reset', 0)
    
    if last_reset == 0 or now.date() != datetime.fromtimestamp(last_reset, tz=timezone.utc).date():
        log_data['daily_count'] = 0
        log_data['last_reset'] = now.timestamp()
        _save_log(log_data)
    
    return log_data.get('daily_count', 0) >= MAX_ADJUSTMENTS_PER_DAY


def _formal_kpi_snapshot():
    """Formal KPI values (NS1/NS2/R1 + Tier-H health pass-count) for
    goal_progress.json — computed from PG through the canonical verifier
    brain/analysis/goal_metrics_check.py (verdict 20261122T221140Z: ONE canonical
    compute, so the dashboard can never drift from the verifier).

    Returns None on any failure — the daily write must survive a PG/API hiccup;
    the dashboard then shows N/A instead of a stale number.
    """
    try:
        sys.path.insert(0, '/root/.hermes/brain/analysis')
        from goal_metrics_check import collect
        r = collect()
        return {
            'ns1_net_per_trade_7d': round(r['ns1'], 4),
            'ns2_net_30d': round(r['ns2'], 2),
            'r1_dd30d_usd': round(r['r1_dd_usd'], 2),
            'r1_dd30d_pct_of_equity': (round(r['r1_dd_pct'], 1)
                                       if r['r1_dd_pct'] is not None else None),
            'equity': round(r['equity'], 2) if r['equity'] is not None else None,
            'health_pass': r['health_pass'],
            'health_total': r['health_total'],
        }
    except Exception as e:
        _log(f"formal KPI snapshot failed (diagnostics only this run): {e}")
        return None


def _write_goal_progress():
    """Write the formal KPI snapshot + diagnostic metrics to goal_progress.json.
    
    CEO and self_learner read this file to understand current state.
    """
    conn = None
    try:
        conn = sqlite3.connect(RUNTIME_DB, timeout=5)
        cur = conn.cursor()
        
        # Last 30 days of closed trades
        cur.execute("""
            SELECT is_win, pnl_usdt, pnl_pct
            FROM signal_outcomes
            WHERE trade_id IS NOT NULL
            AND created_at > datetime('now', '-30 days')
        """)
        trades_30d = [{'win': r[0], 'pnl_usdt': r[1], 'pnl_pct': r[2]} for r in cur.fetchall()]
        
        # Last 7 days
        cur.execute("""
            SELECT is_win, pnl_usdt, pnl_pct
            FROM signal_outcomes
            WHERE trade_id IS NOT NULL
            AND created_at > datetime('now', '-7 days')
        """)
        trades_7d = [{'win': r[0], 'pnl_usdt': r[1], 'pnl_pct': r[2]} for r in cur.fetchall()]
        
        # Last 2 days for trend
        cur.execute("""
            SELECT is_win, pnl_usdt
            FROM signal_outcomes
            WHERE trade_id IS NOT NULL
            AND created_at > datetime('now', '-2 days')
        """)
        trades_2d = [{'win': r[0], 'pnl_usdt': r[1]} for r in cur.fetchall()]
        
        conn.close()
        conn = None
        
        # Compute metrics
        wr_30d = _calculate_wr(trades_30d) if trades_30d else 0
        pnl_30d = _calculate_pnl(trades_30d) if trades_30d else 0
        pnl_7d = _calculate_pnl(trades_7d) if trades_7d else 0
        sharpe_30d = None
        if trades_30d and len(trades_30d) >= 10:
            returns = [t['pnl_pct'] for t in trades_30d if t['pnl_pct'] is not None]
            if returns:
                mean_r = sum(returns) / len(returns)
                std_r = (sum((r - mean_r)**2 for r in returns) / len(returns)) ** 0.5
                sharpe_30d = round((mean_r / std_r), 3) if std_r > 0 else 0
        
        # Consecutive losses (from most recent trades)
        recent_30 = _get_all_trades_recent(limit=100)
        consec = _max_consecutive_losses(recent_30[:30]) if recent_30 else 0
        
        # Trend deltas
        wr_2d = _calculate_wr(trades_2d) if trades_2d else 0
        wr_7d = _calculate_wr(trades_7d) if trades_7d else 0
        
        # Formal KPI snapshot from PG via the canonical verifier (CEO verdict
        # 20261122T221140Z, registry kpi-framework-formal). The old
        # targets{win_rate:0.40, daily_pnl:0.05, min_sharpe_30d:1.0} block is the
        # PRE-restructure WR framing T retired on 2026-11-22 and it rendered as a
        # live "WR 30d (target 40%)" card on the CEO dashboard — gone. WR survives
        # only as a diagnostic in `current` (no target, never gated).
        # SELF_LEARNER_WR_TARGET itself is untouched — it still drives the
        # kill-underperformer heuristic (analyze_and_adjust, constants rule).
        kpi = _formal_kpi_snapshot()

        data = {
            'updated_at': datetime.now(timezone.utc).isoformat(),
            'framework': 'formal KPI set — verdict 20261122T221140Z '
                         '(registry kpi-framework-formal); WR = diagnostic, no target',
            'targets': {
                'ns1_net_per_trade_7d': 0.0,        # NS1  >0 sustained
                'ns2_net_30d': -2.00,               # NS2  >= -2.00 (bounded bleed)
                'r1_dd30d_pct_of_equity': -50.0,    # R1   >= -50% of current equity
                # no health target here: the health pass-count is a snapshot
                # (x/10), not a gate — its bar is "all gates pass", rendered
                # from current.health_total in ceo_dashboard.html
            },
            'current': {
                **(kpi or {}),
                'win_rate_30d': round(wr_30d, 4),
                'win_rate_7d': round(wr_7d, 4),
                'daily_pnl_7d': round(pnl_7d / 7, 4) if pnl_7d else 0,
                'pnl_30d': round(pnl_30d, 4),
                'sharpe_30d': sharpe_30d,
                'total_trades_30d': len(trades_30d),
                'consecutive_losses': consec,
            },
            'trend': {
                'win_rate_delta_2d': round(wr_2d - wr_7d, 4) if trades_2d and trades_7d else None,
            },
        }
        
        fd, tmp = tempfile.mkstemp(dir=os.path.dirname(GOAL_PROGRESS_FILE), suffix='.tmp')
        try:
            with os.fdopen(fd, 'w') as f:
                json.dump(data, f, indent=2)
            os.replace(tmp, GOAL_PROGRESS_FILE)
            _log(f"Wrote {GOAL_PROGRESS_FILE} — "
                 f"NS1={data['current'].get('ns1_net_per_trade_7d')} "
                 f"NS2={data['current'].get('ns2_net_30d')} "
                 f"R1={data['current'].get('r1_dd30d_pct_of_equity')}% "
                 f"health={data['current'].get('health_pass')}/"
                 f"{data['current'].get('health_total')} "
                 f"| diagnostic WR30d={wr_30d:.1%} PnL30d=${pnl_30d:+.2f}")
        except Exception:
            os.unlink(tmp)
            raise
    except Exception as e:
        _log(f"Error writing goal progress: {e}")
    finally:
        if conn:
            conn.close()


def _get_all_trades_recent(limit=100):
    """Get most recent trades across all signals."""
    try:
        conn = sqlite3.connect(RUNTIME_DB, timeout=5)
        cur = conn.cursor()
        cur.execute("""
            SELECT is_win, pnl_usdt, pnl_pct
            FROM signal_outcomes
            WHERE trade_id IS NOT NULL
            ORDER BY created_at DESC
            LIMIT ?
        """, (limit,))
        rows = cur.fetchall()
        conn.close()
        return [{'win': r[0], 'pnl_usdt': r[1], 'pnl_pct': r[2]} for r in rows]
    except Exception:
        return []


def analyze_and_adjust():
    """Main analysis and adjustment cycle.
    
    Expanded to cover all active signal families + global exit/filter params.
    """
    log_data = _load_log()
    
    if _check_daily_limit():
        _log("Daily adjustment limit reached")
        return 0
    
    adjustments = 0
    
    # ── Step 1: Tune signal-specific parameters ──────────────────────────
    # All active signal families that have enough trades
    signal_types = [
        'bb_bounce', 'bb_bounce_short',
        'r2_trend_long', 'r2_trend_short',
        'coin_tracker_hot',
        'hzscore', 'tl_break', 'tl_break_short',
        'stop_hunt_reversal_long',
        'return_exhaustion', 'return_exhaustion_short',
        'spike_exhaustion_short',
        'wave_catcher', 'continuation', 'atr_spike',
        'vortex_break', 'engulfing', 'rs',
    ]
    
    for signal_type in signal_types:
        if adjustments >= MAX_ADJUSTMENTS_PER_DAY:
            _log(f"Hit max adjustments ({MAX_ADJUSTMENTS_PER_DAY}), stopping")
            break
        
        trades = _get_recent_trades(signal_type, limit=30)
        
        if len(trades) < MIN_TRADES_BETWEEN:
            continue  # Silent skip — too many signals to log each one
        
        wr = _calculate_wr(trades)
        pnl = _calculate_pnl(trades)
        decay = _detect_decay(trades)
        
        _log(f"  {signal_type}: WR={wr:.1%} PnL=${pnl:+.2f} trades={len(trades)} decay={decay}")
        
        if wr < CRITICAL_WR:
            _log(f"  {signal_type}: CRITICAL — WR {wr:.1%} < {CRITICAL_WR:.0%}")
            continue
        
        if wr <= MIN_WR or decay:
            param = _find_weakest_param(signal_type)
            if param:
                new_value = _adjust_param(param, direction='tighten')
                if new_value:
                    old_value = _get_current_value(param)
                    if _set_param_value(param, new_value):
                        _log_change(signal_type, param, old_value, new_value, 
                                   f'WR={wr:.1%}, decay={decay}', wr)
                        _log(f"  ADJUSTED: {param} {old_value} → {new_value}")
                        adjustments += 1
        
        elif wr > 0.60 and len(trades) >= 20:
            param = _find_weakest_param(signal_type)
            if param:
                new_value = _adjust_param(param, direction='loosen')
                if new_value:
                    old_value = _get_current_value(param)
                    if _set_param_value(param, new_value):
                        _log_change(signal_type, param, old_value, new_value,
                                   f'WR={wr:.1%} (loosening)', wr)
                        _log(f"  ADJUSTED: {param} {old_value} → {new_value}")
                        adjustments += 1
    
    # ── Step 2: Tune global exit parameters (once per day) ───────────────
    # Only if we have enough overall trades and haven't hit limit
    if adjustments < MAX_ADJUSTMENTS_PER_DAY:
        overall_trades = _get_all_trades_recent(limit=100)
        if len(overall_trades) >= 50:
            overall_wr = _calculate_wr(overall_trades)
            overall_pnl = _calculate_pnl(overall_trades)
            
            # If overall WR is below target, try tightening SL (smaller losses)
            if overall_wr < GOAL_WR and overall_pnl < 0:
                param = 'ATR_SL_MIN'
                new_value = _adjust_param(param, direction='tighten')
                if new_value:
                    old_value = _get_current_value(param)
                    if _set_param_value(param, new_value):
                        _log_change('_global', param, old_value, new_value,
                                   f'overall WR={overall_wr:.1%}, PnL=${overall_pnl:.2f}', overall_wr)
                        _log(f"  GLOBAL ADJUSTED: {param} {old_value} → {new_value}")
                        adjustments += 1
            
            # If overall WR is good but PnL is flat, try tightening trail (lock profits faster)
            elif overall_wr > 0.50 and abs(overall_pnl) < 1.0:
                param = 'PM_TRAIL_ACTIVATE_PCT'
                new_value = _adjust_param(param, direction='tighten')
                if new_value:
                    old_value = _get_current_value(param)
                    if _set_param_value(param, new_value):
                        _log_change('_global', param, old_value, new_value,
                                   f'overall WR={overall_wr:.1%}, PnL=${overall_pnl:.2f}', overall_wr)
                        _log(f"  GLOBAL ADJUSTED: {param} {old_value} → {new_value}")
                        adjustments += 1
    
    return adjustments


def run():
    """Entry point for pipeline/systemd."""
    lock_fd = open(LOCK_FILE, 'w')
    try:
        fcntl.flock(lock_fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except IOError:
        _log("Another instance running, exiting")
        return 0
    try:
        _log("=== Self-learning cycle ===")
        # Step 0: Evaluate pending adjustments (close the feedback loop)
        reverts = _evaluate_pending()
        # Step 1: Kill underperformers (unified — replaces decay_detector)
        kills = _kill_underperformers()
        # Step 2: Analyze and adjust parameters
        adjustments = analyze_and_adjust()
        # Step 3: Tune combo weights
        combo_changes = analyze_combo_weights()
        # Step 4: Write goal progress
        _write_goal_progress()
        _log(f"Completed: {reverts} reverts, {kills} kills, {adjustments} param adjustments, {combo_changes} combo weight changes")
        return reverts + kills + adjustments + combo_changes
    finally:
        lock_fd.close()


# ── Combo weight tuning ────────────────────────────────────────────────

def _get_combo_stats():
    """Query signal_outcomes for combo performance (7d window, 3+ trades)."""
    conn = None
    try:
        conn = sqlite3.connect(RUNTIME_DB, timeout=5)
        cur = conn.cursor()
        cur.execute("""
            SELECT signal_type, COUNT(*) as n,
                   SUM(CASE WHEN is_win=1 THEN 1 ELSE 0 END)*1.0/COUNT(*) as wr,
                   SUM(pnl_usdt) as total_pnl,
                   SUM(pnl_usdt)*1.0/COUNT(*) as avg_pnl
            FROM signal_outcomes
            WHERE trade_id IS NOT NULL
            AND created_at > datetime('now', ? || ' days')
            GROUP BY signal_type
            HAVING n >= ?
            ORDER BY total_pnl DESC
        """, (f'-{COMBO_WINDOW_DAYS}', COMBO_MIN_TRADES))
        rows = cur.fetchall()
        return [(r[0], r[1], r[2], r[3], r[4]) for r in rows]
    except Exception as e:
        _log(f"Error querying combo stats: {e}")
        return []
    finally:
        if conn:
            conn.close()


def _calc_combo_weight(wr, avg_pnl, n_trades):
    """Map WR + avg PnL to a weight multiplier."""
    if wr >= COMBO_BOOST_WR and avg_pnl > 0:
        # Boost winning combos: higher WR → higher boost
        boost = 1.0 + (wr - COMBO_BOOST_WR) * 1.5  # 60%→1.0, 80%→1.3
        return min(COMBO_BOOST_MAX, round(boost, 2))
    elif wr < COMBO_SUPPRESS_WR or (avg_pnl < COMBO_SUPPRESS_PNL and n_trades >= 10):
        # Suppress losers
        if wr < 0.25:
            return COMBO_SUPPRESS_MIN  # 0.5 — heavy suppress
        elif wr < 0.35:
            return 0.6
        else:
            return 0.7
    return None  # no change needed


def _load_combo_weights():
    """Load existing combo weights from JSON."""
    if os.path.exists(COMBO_WEIGHTS_FILE):
        try:
            with open(COMBO_WEIGHTS_FILE) as f:
                return json.load(f)
        except Exception:
            pass
    return {}


def _save_combo_weights(weights):
    """Save combo weights atomically.
    
    Args:
        weights: dict of {combo_source: weight} — from signal_outcomes.signal_type
    """
    try:
        fd, tmp = tempfile.mkstemp(dir=os.path.dirname(COMBO_WEIGHTS_FILE), suffix='.tmp')
        try:
            with os.fdopen(fd, 'w') as f:
                json.dump(weights, f, indent=2)
            os.replace(tmp, COMBO_WEIGHTS_FILE)
        except Exception:
            os.unlink(tmp)
            raise
    except Exception as e:
        _log(f"Error saving combo weights: {e}")


def _is_signal_disabled(signal_type):
    """Check if a signal type is disabled via hermes_constants flags."""
    try:
        with open(HERMES_CONSTANTS) as f:
            content = f.read()
        disabled_bases = set()
        disabled_variants = set()
        for match in re.finditer(r'^(\w+)_ENABLED\s*=\s*False', content, re.MULTILINE):
            flag_name = match.group(1)
            if flag_name.endswith(('_PLUS', '_MINUS')):
                disabled_variants.add(flag_name)
            else:
                disabled_bases.add(flag_name)
        # Normalize: convert trailing +/- FIRST, then hyphens to underscores
        norm = signal_type.upper()
        norm = re.sub(r'\+$', '_PLUS', norm)
        norm = re.sub(r'-$', '_MINUS', norm)
        norm = norm.replace('-', '_')
        # Strip _LONG/_SHORT direction suffix for base matching
        norm_base = re.sub(r'_(LONG|SHORT)$', '', norm)
        # Check disabled bases
        for db in disabled_bases:
            if norm_base == db or norm_base.startswith(db + '_'):
                return True
        # Check disabled variants
        for dv in disabled_variants:
            if norm == dv or norm.startswith(dv):
                return True
    except Exception:
        pass
    return False


# CEO-shipped boosts that recalc must NEVER lower (registry harvest-ship-2026-11-04).
# signal_compactor._get_source_weight gives auto combo_weights priority over static
# SIGNAL_SOURCE_WEIGHTS, so a learner recalc silently reverts SHIP-LIVE static boosts
# (measured 2026-11-06: bb-squeeze+ effective 1.1 vs 1.3, warrior-sr-confirm+ 1.04 vs
# 1.6 — ship metric bb+warrior next-100 share stuck at 17% vs 25% target).
# REVERT EXECUTED 2026-11-14 (brain_auditor #258, amplify-bbsqueeze-warrior-uninert
# pre-registered default FIRED): next-100 share collapsed to 11% (7+4 of 100, bar
# >=25%) AND bb-squeeze+ 7d net -0.26 < 0 — both legs failed; combo_weights.json
# restored to bb-squeeze+ 1.1 / warrior-sr-confirm+ 1.04 / warrior-sr-confirm- removed
# (absent pre-pin). Auto-tuning resumes; re-pin needs fresh CEO evidence.
#
# DECAY PIN (brain_auditor #348, 2026-12-06) — opposite direction from the boost
# pins above: this holds a value DOWN, not up. Same mechanism, same semantics
# (recalc must not touch it), different intent.
# WHY A PIN IS REQUIRED AT ALL: without it the #348 decay was INERT. Static
# SIGNAL_SOURCE_WEIGHTS['pump-chain+'] was set to 1.2 but
# signal_compactor._get_source_weight checks _AUTO_COMBO_WEIGHTS FIRST, and
# combo_weights.json already carried 'pump-chain+' = 1.16 — so the live weight
# never moved (measured 2026-12-06 21:01Z: lookup returned 1.16, not 1.2).
# Same trap already documented at 2026-11-06 for the boost direction; 63 of the
# 67 combo entries diverge from their static counterparts, so static is fallback
# only for the ~118 sources combo does not carry.
# EVIDENCE (pre-registered pc-plus-weight-monitor-2 cell-scoped DECAY limb,
# "30d EXTREME net<=0 twice consecutively"): #253 11-13 49T 40.8% +0.18 ->
# #303 11-26 34T 38.2% -0.21 -> #348 12-06 53T 37.7% -0.30 gross / -0.84 net;
# 30d WR 37.7% vs system 54.2% p=0.012; post-1.5-revert 3d 24T 20.8% p=0.0009;
# 40% of 30d trades never printed +0.2% MFE.
# UNPIN when EITHER: (a) 30d EXTREME net>0 for 2 consecutive reads AND post-decay
# n>=20 WR>=50 (the revert bar), or (b) CEO rules the full kill instead — in
# which case delete the combo entry too, not just this pin.
# Without the pin the daily 06:00 learner recalc would overwrite it anyway
# (_calc_combo_weight on the current 7d tape would SUPPRESS to 0.7 — more
# aggressive than 1.2, but 7d-reactive and it flips back on any green week).
PINNED_COMBO_WEIGHTS = {
    'pump-chain+': 1.2,  # brain_auditor #348 DECAY 1.16 -> 1.2 (see block above)
    # btc-pump-rider+ PIN 1.5 REVERTED 2026-12-27 13:50Z auto_1hr (n=30, not
    # EARLY): post-pin (open>=2026-12-17 13:55Z) 30T 53.3% net-of-fee -0.60
    # (both limbs fail: WR<=55, net<=0) vs pre-pin matched 30d 97T 68.0%
    # +0.24, fisher one-sided p=0.140 / two-sided p=0.204; other-LONG control
    # DID NOT fall (pre 127T 40.9% -4.70 -> post 85T 49.4% -1.58) = tape
    # excluded, signal-specific. Restored combo_weights.json 1.5 -> 1.18
    # (prior live) + static signal_compactor 1.5 -> 1.18. Re-boost bar:
    # n>=20 post-revert AND WR>=55 AND net>+$0.05 AND multi-token.
    # auto_1hr boost 2026-12-20 08:55Z: live 1.3 -> 1.4. Admission 24h 5T 80%
    # net +$0.23 across 5 tokens (CAKE/DOT/RUNE/SPX W, CC L). CAVEAT: net
    # RUNE-heavy (leave-one-out 4T 75% -$0.06) — WR spread 4 tokens is the
    # consistency. REVERT: remove this entry + restore combo_weights.json to
    # 1.3 (prior live) + static signal_compactor back to 1.0 when post-boost
    # (open>=2026-12-20 08:55Z) WR<=55% at n>=10 AND net<=0 AND other-LONG
    # control flat-to-better.
    'atr-trend+': 1.4,
}


def analyze_combo_weights():
    """Analyze combo performance and update weights JSON."""
    _log("--- Combo weight analysis ---")
    stats = _get_combo_stats()
    
    if not stats:
        _log("  No combos with enough trades")
        return 0
    
    old_weights = _load_combo_weights()
    new_weights = {}
    changes = 0
    
    for signal_type, n, wr, total_pnl, avg_pnl in stats:
        # Skip disabled signals
        if _is_signal_disabled(signal_type):
            _log(f"  {signal_type}: DISABLED, skipping")
            continue
        
        weight = _calc_combo_weight(wr, avg_pnl, n)
        old_w = old_weights.get(signal_type)
        
        if weight is not None and weight != old_w:
            new_weights[signal_type] = weight
            direction = "BOOST" if weight > 1.0 else "SUPPRESS"
            _log(f"  {signal_type}: {n}T WR={wr:.0%} avg_pnl=${avg_pnl:+.4f} → {direction} {weight}")
            changes += 1
        elif old_w is not None:
            new_weights[signal_type] = old_w  # keep existing
        else:
            _log(f"  {signal_type}: {n}T WR={wr:.0%} avg_pnl=${avg_pnl:+.4f} — no change")
    
    # Preserve old weights for signals that dropped below trade threshold
    for st, w in old_weights.items():
        if st not in new_weights:
            new_weights[st] = w
    
    # Re-assert CEO pins (recalc above may have written a lower learner value)
    for st, w in PINNED_COMBO_WEIGHTS.items():
        if new_weights.get(st) != w:
            if st in new_weights:
                _log(f"  {st}: PINNED {new_weights[st]} -> {w} (CEO harvest-ship boost)")
            else:
                _log(f"  {st}: PINNED add {w} (CEO harvest-ship boost)")
            new_weights[st] = w
            changes += 1
    
    if changes > 0:
        _save_combo_weights(new_weights)
        _log(f"  Wrote {len(new_weights)} weights ({changes} changed) to {COMBO_WEIGHTS_FILE}")
    else:
        _log("  No weight changes needed")
    
    return changes


if __name__ == '__main__':
    if '--dry' in sys.argv:
        _log("DRY RUN — would analyze and adjust")
        for signal_type in ['bb_bounce', 'pattern_wolf', 'accel_300', 'tl_break']:
            trades = _get_recent_trades(signal_type, limit=30)
            if trades:
                wr = _calculate_wr(trades)
                pnl = _calculate_pnl(trades)
                decay = _detect_decay(trades)
                _log(f"  {signal_type}: WR={wr:.1%} PnL=${pnl:+.2f} decay={decay}")
        _log("\n--- Combo analysis (dry) ---")
        stats = _get_combo_stats()
        for signal_type, n, wr, total_pnl, avg_pnl in stats:
            weight = _calc_combo_weight(wr, avg_pnl, n)
            status = f"→ {'BOOST' if weight and weight > 1.0 else 'SUPPRESS' if weight else 'no change'} {weight or ''}"
            _log(f"  {signal_type}: {n}T WR={wr:.0%} avg_pnl=${avg_pnl:+.4f} {status}")
        _log("\n--- Kill threshold check (dry) ---")
        all_signals = _get_all_active_signal_types()
        for signal_type in all_signals:
            if _is_signal_disabled(signal_type):
                continue
            trades = _get_trades_exact(signal_type, limit=KILL_MIN_TRADES)
            if len(trades) < KILL_MIN_TRADES:
                continue
            pnl = _calculate_pnl(trades)
            max_consec = _max_consecutive_losses(trades)
            flag = ""
            if pnl < KILL_PNL_50:
                flag = f"WOULD KILL: PnL=${pnl:+.2f}"
            elif max_consec >= KILL_MAX_CONSEC:
                flag = f"WOULD KILL: {max_consec} consec losses"
            if flag:
                _log(f"  {signal_type}: {flag}")
    else:
        run()
