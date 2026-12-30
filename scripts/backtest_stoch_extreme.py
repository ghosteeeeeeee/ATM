#!/usr/bin/env python3
"""
backtest_stoch_extreme.py — grid backtest for the stoch-extreme signal.

Grid (per spec: brain/2026-12-30_stoch-extreme-spec.md):
  param sets (K,D)  : (300,30), (250,20), (500,50)
  dwell             : 1, 2, 3, 5, 10 bars spent past 15/90 before firing
  timeframes        : 1m, 15m, 1h
  exit systems      : pm (profit-monster), trail (brain/HL trailing), atr (ATR SL/TP)
  universe          : top 10 coins by 14d quote volume in candles.db (computed)
  window            : last 14 days of data
  fees              : 0.045%/side HL taker (0.09% round trip), netted per trade

Outputs (audit artifacts) in brain/backtests/2026-12-30_stoch-extreme/:
  run_meta.json, results.json, results.csv, report.md

Exit-model approximations (bar-granular vs live ~30-60s wakes) are documented
in run_meta.json — read it before quoting any number.
"""
import csv
import hashlib
import json
import os
import sqlite3
import subprocess
import sys
from datetime import datetime, timezone

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from paths import HERMES_DATA  # noqa: E402

CANDLES_DB = os.path.join(HERMES_DATA, 'candles.db')

# ── Grid ─────────────────────────────────────────────────────────────────────
PARAM_SETS = [(300, 30), (250, 20), (500, 50)]   # (K length, D smoothing)
DWELLS = [1, 2, 3, 5, 10]
TIMEFRAMES = ['1m', '15m', '1h']
EXIT_SYSTEMS = ['pm', 'trail', 'atr']
LONG_THRESHOLD = 15.0
SHORT_THRESHOLD = 90.0
WINDOW_DAYS = 14
N_COINS = 10

# ── Exit constants (hermes_constants.py values — kept local so the backtest
#    is a fixed, auditable snapshot; update alongside constants) ──────────────
FEE_SIDE_PCT = 0.045            # HL taker per side
MAX_HOLD_HOURS = 24             # thesis-invalidating time exit (all systems)

PM_T1_MIN, PM_T1_MAX = 0.65, 2.0     # PM_TIER1_MIN_PCT / PM_TIER1_MAX_PCT
PM_T2_MIN, PM_T2_MAX = 2.0, 5.0      # PM_TIER2_MIN_PCT / PM_TIER2_MAX_PCT
PM_TRAIL_ACT = 0.40                  # PM_TRAIL_ACTIVATE_PCT
PM_TRAIL_TIERS = [(1.5, 0.20), (3.0, 0.50), (5.0, 0.80), (float('inf'), 1.20)]

TRAIL_HARD_SL = 1.5                  # STOP_LOSS_DEFAULT
TRAIL_ACT = 0.40                     # TRAILING_ACTIVATION_PCT
TRAIL_DIST = 1.20                     # TRAILING_DISTANCE_PCT

ATR_SL_MIN, ATR_SL_MAX = 1.5, 2.5    # ATR_SL_MIN / ATR_SL_MAX
ATR_TP_MIN, ATR_TP_MAX = 1.5, 2.0    # ATR_TP_MIN / ATR_TP_MAX
ATR_TP_K = 2.0                       # ATR_TP_K_MULT
ATR_ACCEL_FLOOR = 0.30               # ATR_SL_MIN_ACCEL (profit-lock trail floor)
ATR_ACCEL_CAP = 1.20                 # TRAILING_DISTANCE_PCT cap on profit-lock trail
ATR_K_LOW, ATR_K_NORMAL, ATR_K_HIGH = 0.8, 1.0, 1.5
ATR_K_LOW_THRESH, ATR_K_HIGH_THRESH = 1.0, 1.5   # % ATR

HOLD_BARS = {'1m': 1440, '15m': 96, '1h': 24}    # MAX_HOLD_HOURS per TF
TF_SEC = {'1m': 60, '15m': 900, '1h': 3600}


def clamp(x, lo, hi):
    return max(lo, min(hi, x))


# ── Indicators ───────────────────────────────────────────────────────────────
def stochastic(highs, lows, closes, k_len, d_smooth):
    """Standard stochastic; %K smoothing 1 (raw). Monotonic-deque rolling
    HH/LL -> O(n). Returns (k, d) lists (pct)."""
    from collections import deque
    n = len(closes)
    k = [None] * n
    dqh, dql = deque(), deque()   # index queues, monotonic
    for i in range(n):
        while dqh and highs[i] >= highs[dqh[-1]]:
            dqh.pop()
        dqh.append(i)
        while dql and lows[i] <= lows[dql[-1]]:
            dql.pop()
        dql.append(i)
        if i >= k_len - 1:
            while dqh[0] <= i - k_len:
                dqh.popleft()
            while dql[0] <= i - k_len:
                dql.popleft()
            hh, ll = highs[dqh[0]], lows[dql[0]]
            rng = hh - ll
            k[i] = 100.0 * (closes[i] - ll) / rng if rng > 0 else 50.0
    d = [None] * n
    run = 0.0
    for i in range(n):
        if k[i] is None:
            run = 0.0
            continue
        run += k[i]
        if i >= d_smooth:
            if k[i - d_smooth] is not None:
                run -= k[i - d_smooth]
            else:
                run = sum(v for v in k[i - d_smooth + 1:i + 1] if v is not None)
        if i >= d_smooth - 1 and all(v is not None for v in k[i - d_smooth + 1:i + 1]):
            d[i] = run / d_smooth
    return k, d


def atr_wilder(highs, lows, closes, period=14):
    """Simple ATR: SMA of true range (documented approximation of live ATR)."""
    n = len(closes)
    atr = [None] * n
    trs = [0.0] * n
    for i in range(1, n):
        trs[i] = max(highs[i] - lows[i],
                     abs(highs[i] - closes[i - 1]),
                     abs(lows[i] - closes[i - 1]))
    for i in range(period - 1, n):
        atr[i] = sum(trs[i - period + 1:i + 1]) / period
    return atr


def atr_k_pct(atr_pct):
    if atr_pct < ATR_K_LOW_THRESH:
        return ATR_K_LOW
    if atr_pct > ATR_K_HIGH_THRESH:
        return ATR_K_HIGH
    return ATR_K_NORMAL


# ── Trade simulation (pnl-space, direction-unified) ─────────────────────────
def pm_trail_dist(peak_pnl):
    for peak_max, dist in PM_TRAIL_TIERS:
        if peak_pnl < peak_max:
            return dist
    return PM_TRAIL_TIERS[-1][1]


def simulate(entry_price, bars, atr_at_entry, exit_system, max_hold):
    """Simulate one trade. bars[0] is the entry bar (entered at its open).

    All prices are converted to direction-adjusted pnl% vs entry:
      best_pnl  = most favorable bar price, worst_pnl = most adverse.
    Returns (gross_pnl_pct, hold_bars, exit_reason).
    """
    atr_pct = atr_at_entry / entry_price * 100.0
    k_atr = atr_k_pct(atr_pct)

    # initial levels (pnl space)
    if exit_system == 'atr':
        sl_dist0 = clamp(k_atr * atr_pct, ATR_SL_MIN, ATR_SL_MAX)
        sl_pnl = -sl_dist0
        tp_pnl = clamp(ATR_TP_K * sl_dist0, ATR_TP_MIN, ATR_TP_MAX)
    elif exit_system == 'trail':
        sl_pnl = -TRAIL_HARD_SL
        tp_pnl = None
    else:  # pm: ATR stop on the loss side, PM tiers + PM trail on profit side
        sl_pnl = -clamp(k_atr * atr_pct, ATR_SL_MIN, ATR_SL_MAX)
        tp_pnl = None

    peak_pnl = 0.0
    trail_armed = False
    trail_stop_pnl = None   # pm trail / generic trail stop in pnl space
    profit_lock_dist = clamp(k_atr * atr_pct, ATR_ACCEL_FLOOR, ATR_ACCEL_CAP)

    for hold, bar in enumerate(bars, start=1):
        # direction-adjusted pnl of the four prices
        o, h, l, c = bar['open'], bar['high'], bar['low'], bar['close']
        if bar['dir'] == 'LONG':
            o_p, c_p = (o / entry_price - 1) * 100, (c / entry_price - 1) * 100
            best_p, worst_p = (h / entry_price - 1) * 100, (l / entry_price - 1) * 100
        else:
            o_p, c_p = (1 - o / entry_price) * 100, (1 - c / entry_price) * 100
            best_p, worst_p = (1 - l / entry_price) * 100, (1 - h / entry_price) * 100

        def _exit(pnl, reason):
            return pnl, hold, reason

        if exit_system == 'atr':
            # stops as of bar start, then peak/trail update for next bar
            if worst_p <= sl_pnl:
                return _exit(sl_pnl, 'atr_sl')
            if tp_pnl is not None and best_p >= tp_pnl:
                return _exit(tp_pnl, 'atr_tp')
            # trailing profit-lock: anchor to peak once in profit (tighten only)
            if best_p > peak_pnl:
                peak_pnl = best_p
            if peak_pnl > 0:
                sl_pnl = max(sl_pnl, peak_pnl - profit_lock_dist)

        elif exit_system == 'trail':
            # stops as of bar start, then peak/arm update for next bar
            if trail_armed and worst_p <= trail_stop_pnl:
                return _exit(trail_stop_pnl, 'trail_stop')
            if worst_p <= -TRAIL_HARD_SL:
                return _exit(-TRAIL_HARD_SL, 'hard_sl')
            if best_p > peak_pnl:
                peak_pnl = best_p
            # arm on close (conservative: one-wake-later than live)
            if not trail_armed and c_p >= TRAIL_ACT:
                trail_armed = True
            if trail_armed:
                trail_stop_pnl = peak_pnl - TRAIL_DIST

        else:  # pm
            # 1) tiers fire at open when price opens inside a window
            if PM_T1_MIN <= o_p < PM_T1_MAX:
                return _exit(o_p, 'pm_t1')
            if PM_T2_MIN <= o_p <= PM_T2_MAX:
                return _exit(o_p, 'pm_t2')
            if o_p > PM_T2_MAX:
                # opened above all windows: trail first (tighter, hit first on
                # the way down), then re-entry into T2 window from above
                if trail_armed and trail_stop_pnl is not None and worst_p <= trail_stop_pnl:
                    return _exit(trail_stop_pnl, 'pm_trail')
                if worst_p <= PM_T2_MAX:
                    return _exit(PM_T2_MAX, 'pm_t2')
                peak_pnl = max(peak_pnl, o_p, best_p)
                if hold >= max_hold:
                    return _exit(c_p, 'max_hold')
                continue
            # 2) loss stop (only reachable when opened below the T1 window)
            if worst_p <= sl_pnl:
                return _exit(sl_pnl, 'atr_sl')
            # 3) existing trail stop (checked before T1-traverse: if both are
            #    reachable in one bar the trail stop is the lower price = the
            #    conservative fill)
            if trail_armed and trail_stop_pnl is not None and worst_p <= trail_stop_pnl:
                return _exit(trail_stop_pnl, 'pm_trail')
            # 4) price traversed the T1 window during the bar -> conservative
            #    fill at the window edge
            if best_p >= PM_T1_MIN:
                return _exit(PM_T1_MIN, 'pm_t1')
            # 5) update peak / arm trail (arm on close, conservative)
            if best_p > peak_pnl:
                peak_pnl = best_p
            if not trail_armed and c_p >= PM_TRAIL_ACT:
                trail_armed = True
            if trail_armed:
                trail_stop_pnl = peak_pnl - pm_trail_dist(peak_pnl)

        if hold >= max_hold:
            return _exit(c_p, 'max_hold')

    # data ended before max_hold — exit at last close
    return _exit(c_p, 'data_end')


# ── Entry generation ─────────────────────────────────────────────────────────
def generate_signals(k, start_idx, dwell, first_valid_idx):
    """Yield entry-signal bar indices: first bar of the dwell-th consecutive
    bar past the threshold, once per episode, long side and short side."""
    run_long = run_short = 0
    for i in range(first_valid_idx, len(k)):
        kv = k[i]
        if kv is None:
            run_long = run_short = 0
            continue
        run_long = run_long + 1 if kv < LONG_THRESHOLD else 0
        run_short = run_short + 1 if kv > SHORT_THRESHOLD else 0
        if i < start_idx:
            continue
        if run_long == dwell:
            yield i, 'LONG'
        elif run_short == dwell:
            yield i, 'SHORT'


# ── Data loading ─────────────────────────────────────────────────────────────
def load_top_coins():
    conn = None
    try:
        conn = sqlite3.connect(CANDLES_DB, timeout=10)
        cur = conn.cursor()
        end = cur.execute('SELECT MAX(ts) FROM candles_15m').fetchone()[0]
        start = end - WINDOW_DAYS * 86400
        rows = cur.execute(
            '''SELECT token, SUM(close * volume) AS qv FROM candles_15m
               WHERE ts >= ? AND is_closed = 1 GROUP BY token
               ORDER BY qv DESC LIMIT ?''', (start, N_COINS)).fetchall()
        return [r[0] for r in rows], start, end
    finally:
        if conn:
            conn.close()


def load_candles(token, tf):
    conn = None
    try:
        conn = sqlite3.connect(CANDLES_DB, timeout=10)
        cur = conn.cursor()
        rows = cur.execute(
            f'''SELECT ts, open, high, low, close FROM candles_{tf}
                WHERE token = ? AND is_closed = 1 ORDER BY ts''',
            (token.upper(),)).fetchall()
        return [{'ts': r[0], 'open': r[1], 'high': r[2], 'low': r[3], 'close': r[4]}
                for r in rows]
    finally:
        if conn:
            conn.close()


# ── Grid runner ──────────────────────────────────────────────────────────────
def run_grid():
    coins, win_start, win_end = load_top_coins()
    print(f'Universe (top {N_COINS} by {WINDOW_DAYS}d quote volume): {coins}')
    print(f'Window: {win_start} -> {win_end} '
          f'({datetime.fromtimestamp(win_start, tz=timezone.utc):%Y-%m-%d %H:%M} UTC -> '
          f'{datetime.fromtimestamp(win_end, tz=timezone.utc):%Y-%m-%d %H:%M} UTC)')

    # preload candles + indicators per (tf, params)
    data = {}   # (tf, token) -> bars
    inds = {}   # (tf, params, token) -> (k, atr)
    for tf in TIMEFRAMES:
        for tok in coins:
            bars = load_candles(tok, tf)
            if not bars:
                print(f'  WARN no {tf} candles for {tok}')
                continue
            data[(tf, tok)] = bars
        for params in PARAM_SETS:
            for tok in coins:
                bars = data.get((tf, tok))
                if not bars:
                    continue
                highs = [b['high'] for b in bars]
                lows = [b['low'] for b in bars]
                closes = [b['close'] for b in bars]
                k, _ = stochastic(highs, lows, closes, params[0], params[1])
                atr = atr_wilder(highs, lows, closes, 14)
                inds[(tf, params, tok)] = (k, atr)

    results = []   # flat cell dicts
    trades_all = []  # per-trade records for audit
    tf_end = {}
    for tf in TIMEFRAMES:
        rows = [b['ts'] for (t, _), bs in data.items() if t == tf for b in bs]
        tf_end[tf] = max(rows) if rows else win_end
        tf_start = tf_end[tf] - WINDOW_DAYS * 86400

        for params in PARAM_SETS:
            for dwell in DWELLS:
                for exit_sys in EXIT_SYSTEMS:
                    cell_trades = []
                    signals_total = 0
                    signals_blocked = 0
                    for tok in coins:
                        bars = data.get((tf, tok))
                        ind = inds.get((tf, params, tok))
                        if not bars or not ind:
                            continue
                        k, atr = ind
                        # first index with full K warmup available
                        first_valid = params[0] - 1
                        # window start index within this token's series
                        start_idx = next((i for i, b in enumerate(bars)
                                          if b['ts'] >= tf_start), len(bars))
                        # effective signal start = later of window and warmup
                        eff_start = max(start_idx, first_valid)
                        last_exit_idx = -1   # flat-only: one position per token
                        for sig_idx, direction in generate_signals(
                                k, eff_start, dwell, first_valid):
                            signals_total += 1
                            entry_idx = sig_idx + 1
                            if entry_idx >= len(bars):
                                signals_blocked += 1   # signal on last bar, no entry bar
                                continue
                            if entry_idx <= last_exit_idx:
                                signals_blocked += 1   # in position (flat-only)
                                continue
                            entry_bar = bars[entry_idx]
                            entry_price = entry_bar['open']
                            a = atr[sig_idx]
                            if a is None or entry_price <= 0:
                                signals_blocked += 1   # missing ATR / bad price
                                continue
                            max_hold = HOLD_BARS[tf]
                            sim_bars = [
                                {'ts': b['ts'], 'open': b['open'], 'high': b['high'],
                                 'low': b['low'], 'close': b['close'], 'dir': direction}
                                for b in bars[entry_idx:entry_idx + max_hold]]
                            gross, hold_bars, reason = simulate(
                                entry_price, sim_bars, a, exit_sys, max_hold)
                            exit_bar = sim_bars[hold_bars - 1]
                            net = gross - 2 * FEE_SIDE_PCT
                            trade = {
                                'tf': tf, 'k_len': params[0], 'd_smooth': params[1],
                                'dwell': dwell, 'exit': exit_sys, 'token': tok,
                                'direction': direction,
                                'entry_ts': entry_bar['ts'], 'exit_ts': exit_bar['ts'],
                                'entry_px': entry_price,
                                'exit_px': _px(entry_price, direction, gross),
                                'gross_pct': round(gross, 4), 'net_pct': round(net, 4),
                                'hold_bars': hold_bars, 'exit_reason': reason,
                            }
                            cell_trades.append(trade)
                            trades_all.append(trade)
                            last_exit_idx = entry_idx + hold_bars - 1
                    results.append(_aggregate(tf, params, dwell, exit_sys,
                                              cell_trades, signals_total,
                                              signals_blocked))
    return results, trades_all, coins, win_start, win_end, tf_end, data


def _px(entry, direction, gross):
    """Reconstruct exit price from gross pnl (direction-adjusted)."""
    if direction == 'LONG':
        return entry * (1 + gross / 100)
    return entry * (1 - gross / 100)


def _aggregate(tf, params, dwell, exit_sys, trades, signals_total, signals_blocked):
    n = len(trades)
    wins = sum(1 for t in trades if t['net_pct'] > 0)
    nets = [t['net_pct'] for t in trades]
    grosses = [t['gross_pct'] for t in trades]
    pnl_pos = sum(x for x in nets if x > 0)
    pnl_neg = -sum(x for x in nets if x < 0)
    # max drawdown on cumulative net (fixed-notional sum — documented)
    cum = peak = mdd = 0.0
    for t in sorted(trades, key=lambda x: x['exit_ts']):
        cum += t['net_pct']
        peak = max(peak, cum)
        mdd = max(mdd, peak - cum)
    reasons = {}
    for t in trades:
        reasons[t['exit_reason']] = reasons.get(t['exit_reason'], 0) + 1
    per_dir = {}
    for d in ('LONG', 'SHORT'):
        dt = [t for t in trades if t['direction'] == d]
        per_dir[d] = {
            'n': len(dt),
            'wr': round(100.0 * sum(1 for t in dt if t['net_pct'] > 0) / len(dt), 1) if dt else None,
            'net': round(sum(t['net_pct'] for t in dt), 3) if dt else None,
        }
    return {
        'tf': tf, 'k_len': params[0], 'd_smooth': params[1], 'dwell': dwell,
        'exit': exit_sys, 'n': n, 'signals': signals_total, 'blocked': signals_blocked,
        'wins': wins,
        'wr': round(100.0 * wins / n, 1) if n else None,
        'gross_total': round(sum(grosses), 3),
        'net_total': round(sum(nets), 3),
        'avg_net': round(sum(nets) / n, 4) if n else None,
        'profit_factor': round(pnl_pos / pnl_neg, 2) if pnl_neg > 0 else (None if pnl_pos == 0 else 'inf'),
        'avg_hold_bars': round(sum(t['hold_bars'] for t in trades) / n, 1) if n else None,
        'max_dd_pct': round(mdd, 3),
        'exit_reasons': reasons,
        'by_direction': per_dir,
        'pass_bar': bool(n >= 20 and n and (100.0 * wins / n) > 52
                         and (sum(nets) / n) > 0.05 and sum(nets) > 0),
    }


# ── Output ───────────────────────────────────────────────────────────────────
def write_outputs(results, trades, coins, win_start, win_end, tf_end, out_dir):
    os.makedirs(out_dir, exist_ok=True)

    try:
        sha = subprocess.check_output(
            ['git', '-C', '/root/.hermes', 'rev-parse', 'HEAD'],
            stderr=subprocess.DEVNULL).decode().strip()
    except Exception:
        sha = 'unknown'
    try:
        script_sha = hashlib.sha256(open(__file__, 'rb').read()).hexdigest()
    except Exception:
        script_sha = 'unknown'

    meta = {
        'run': 'stoch-extreme grid backtest',
        'generated_utc': datetime.now(timezone.utc).isoformat(timespec='seconds'),
        'git_sha': sha,
        'script_sha256': script_sha,
        'spec': 'brain/2026-12-30_stoch-extreme-spec.md',
        'universe_query': ('SELECT token, SUM(close*volume) FROM candles_15m '
                           f'WHERE ts >= {win_start} GROUP BY token '
                           f'ORDER BY 2 DESC LIMIT {N_COINS}'),
        'universe': coins,
        'window_start_ts': win_start, 'window_end_ts': win_end,
        'window_utc': [datetime.fromtimestamp(win_start, tz=timezone.utc).isoformat(),
                       datetime.fromtimestamp(win_end, tz=timezone.utc).isoformat()],
        'tf_window_end_ts': tf_end,
        'grid': {'param_sets': PARAM_SETS, 'dwells': DWELLS,
                 'timeframes': TIMEFRAMES, 'exit_systems': EXIT_SYSTEMS,
                 'long_threshold': LONG_THRESHOLD, 'short_threshold': SHORT_THRESHOLD},
        'fees': {'per_side_pct': FEE_SIDE_PCT, 'round_trip_pct': 2 * FEE_SIDE_PCT},
        'max_hold_hours': MAX_HOLD_HOURS,
        'exit_models': {
            'pm': ('ATR stop (clamp(k*ATR14,1.5%,2.5%), k by ATR tier 0.8/1.0/1.5) '
                   'on the loss side; PM T1 [0.65,2.0]% / T2 [2.0,5.0]% closes; '
                   'PM trail arms at +0.40% (close-based), tiered giveback '
                   '0.20/0.50/0.80/1.20% by peak. Tiers fill at window edge '
                   '(conservative).'),
            'trail': ('Hard SL 1.5%; trailing stop arms at +0.40% close-based, '
                      'giveback 1.20% from peak; no TP.'),
            'atr': ('SL = clamp(k*ATR14,1.5%,2.5%) from entry, profit-lock trail '
                    'from peak at clamp(k*ATR14,0.30%,1.20%) tighten-only; '
                    'TP = clamp(2*SL0,1.5%,2.0%) fixed at entry anchor.'),
            'common': ('Bar-granular approximation of live ~30-60s wakes; ATR at '
                       'entry held fixed for the trade; same-bar SL-before-TP '
                       '(conservative); arming uses bar close; intrabar tier '
                       'traverse fills at the conservative window edge.'),
        },
        'signal_model': ('one fire per episode; entry at NEXT bar open; '
                         'flat-only (one position per token); full K warmup '
                         'required before first signal'),
    }
    with open(os.path.join(out_dir, 'run_meta.json'), 'w') as f:
        json.dump(meta, f, indent=2)

    with open(os.path.join(out_dir, 'results.json'), 'w') as f:
        json.dump({'meta': meta, 'cells': results, 'trades': trades}, f, indent=2)

    cols = ['tf', 'k_len', 'd_smooth', 'dwell', 'exit', 'n', 'signals', 'blocked', 'wins',
            'wr', 'gross_total', 'net_total', 'avg_net', 'profit_factor',
            'avg_hold_bars', 'max_dd_pct', 'pass_bar']
    with open(os.path.join(out_dir, 'results.csv'), 'w', newline='') as f:
        w = csv.DictWriter(f, fieldnames=cols, extrasaction='ignore')
        w.writeheader()
        for r in results:
            w.writerow(r)

    _write_report(results, trades, meta, out_dir)


def _write_report(results, trades, meta, out_dir):
    L = []
    L.append('# stoch-extreme backtest — results\n')
    L.append(f'Generated {meta["generated_utc"]} · git `{meta["git_sha"][:12]}` · '
             f'script sha256 `{meta["script_sha256"][:16]}`')
    L.append(f'Universe: {", ".join(meta["universe"])} (top {N_COINS} by 14d quote volume)')
    L.append(f'Window: {meta["window_utc"][0][:16]} → {meta["window_utc"][1][:16]} UTC')
    L.append(f'Fees: {FEE_SIDE_PCT}%/side, net of fees in every number. '
             f'Max hold {MAX_HOLD_HOURS}h.\n')
    L.append('Exit models: see `run_meta.json` → `exit_models` (bar-granular '
             'approximation of live wakes; conservative fill assumptions).\n')

    passing = [r for r in results if r['pass_bar']]
    L.append(f'## Pass bar (signal-lab: n≥20, WR>52%, avg net>0.05%, total>0): '
             f'{len(passing)}/{len(results)} cells\n')

    for tf in TIMEFRAMES:
        L.append(f'\n## {tf}\n')
        for exit_sys in EXIT_SYSTEMS:
            L.append(f'\n### exit = {exit_sys}\n')
            L.append('| K,D | dwell | n | WR% | net tot % | avg net % | PF | MDD% | pass |')
            L.append('|---|---|---|---|---|---|---|---|---|')
            for r in results:
                if r['tf'] != tf or r['exit'] != exit_sys:
                    continue
                L.append(
                    f"| {r['k_len']},{r['d_smooth']} | {r['dwell']} | {r['n']} | "
                    f"{r['wr'] if r['wr'] is not None else '-'} | {r['net_total']} | "
                    f"{r['avg_net'] if r['avg_net'] is not None else '-'} | "
                    f"{r['profit_factor'] if r['profit_factor'] is not None else '-'} | "
                    f"{r['max_dd_pct']} | {'✅' if r['pass_bar'] else ''} |")

    # headline: CEO chart setup (300,30 dwell1, 15m) per exit system, per coin
    L.append('\n## Headline cell: 15m · 300,30 · dwell 1 (CEO chart setup), per coin\n')
    for exit_sys in EXIT_SYSTEMS:
        L.append(f'\n### exit = {exit_sys}\n')
        L.append('| coin | dir | n | WR% | net % |')
        L.append('|---|---|---|---|---|')
        cell = [t for t in trades if t['tf'] == '15m' and t['k_len'] == 300
                and t['d_smooth'] == 30 and t['dwell'] == 1 and t['exit'] == exit_sys]
        for tok in meta['universe']:
            for d in ('LONG', 'SHORT'):
                dt = [t for t in cell if t['token'] == tok and t['direction'] == d]
                if not dt:
                    continue
                wr = 100.0 * sum(1 for t in dt if t['net_pct'] > 0) / len(dt)
                L.append(f"| {tok} | {d} | {len(dt)} | {wr:.0f} | "
                         f"{sum(t['net_pct'] for t in dt):+.2f} |")
        if not cell:
            L.append('| (no trades) | | | | |')

    # direction split summary for the headline cell
    L.append('\n## Direction split — all cells aggregated\n')
    for tf in TIMEFRAMES:
        for exit_sys in EXIT_SYSTEMS:
            sub = [r for r in results if r['tf'] == tf and r['exit'] == exit_sys]
            ln = sum(r['by_direction']['LONG']['n'] for r in sub)
            sn = sum(r['by_direction']['SHORT']['n'] for r in sub)
            L.append(f'- {tf}/{exit_sys}: LONG n={ln}, SHORT n={sn} (cell-summed, '
                     'overlapping entries across dwell counted once per cell)')

    L.append('\n## Caveats\n')
    L.append('- Backtest window is 14 days — single regime window; no OOS split '
             'was possible inside the request (all data used). Independent '
             'verification required before enabling (AGENTS.md).')
    L.append('- Sum-of-% totals assume fixed notional per trade (no compounding).')
    L.append('- One fire per episode + flat-only per token; signals skipped '
             'while in a position are counted in `signals` but not traded.')
    L.append('- 1m warmup: K=300/500 needs 5/8.3h of the first day for warmup; '
             'first-signal time is later than window start on 1m.')

    with open(os.path.join(out_dir, 'report.md'), 'w') as f:
        f.write('\n'.join(L) + '\n')


# ── Sanity check (ponytail: one runnable check) ──────────────────────────────
def selftest():
    # stochastic on a known series: constant rising closes inside fixed range
    highs = [10.0] * 40
    lows = [0.0] * 40
    closes = list(range(1, 41))          # closes 1..40, HH=10, LL=0 (highs/lows)
    # note: hh/ll come from highs/lows arrays: HH=10, LL=0
    k, d = stochastic(highs, lows, closes, 10, 5)
    # last bar: close=40 -> clamped by hh? formula uses closes vs hh/ll of h/l:
    # k = 100*(40-0)/(10-0) = 400 -> raw value outside 0..100 is possible when
    # close outside high/low range (impossible on real candles) — use real bars:
    highs = [float(i + 1) for i in range(40)]
    lows = [float(i) for i in range(40)]
    closes = [float(i + 0.5) for i in range(40)]
    closes[-1] = 35.0   # window LL=30, HH=40 -> midpoint -> k=50
    k, d = stochastic(highs, lows, closes, 10, 5)
    assert abs(k[-1] - 50.0) < 1e-9, k[-1]   # close mid-range -> 50
    # make last bar pin to the low of its window
    highs2, lows2, closes2 = highs[:], lows[:], closes[:]
    closes2[-1] = lows2[-1] = 0.0
    highs2[-1] = 10.0
    k2, _ = stochastic(highs2, lows2, closes2, 10, 5)
    assert abs(k2[-1] - 0.0) < 1e-9, k2[-1]

    # signal generation: 3 bars below 15 with dwell=3 -> fires exactly once
    kser = [50.0] * 20 + [10.0, 9.0, 8.0, 50.0, 12.0, 11.0, 50.0]
    sigs = list(generate_signals(kser, start_idx=0, dwell=3, first_valid_idx=0))
    assert sigs == [(22, 'LONG')], sigs
    # dwell=1 fires on first bar of every episode
    sigs1 = list(generate_signals(kser, start_idx=0, dwell=1, first_valid_idx=0))
    assert sigs1 == [(20, 'LONG'), (24, 'LONG')], sigs1

    # trade math: LONG entry 100, immediate +2% bar, atr exit hits TP at 1.5 floor
    bars = [{'ts': 0, 'open': 100.0, 'high': 103.0, 'low': 99.5, 'close': 102.0,
             'dir': 'LONG'}]
    # atr_pct = 1.0/100*100 = 1.0% -> k=0.8 -> sl_dist = clamp(0.8,1.5,2.5)=1.5
    # tp = clamp(2*1.5, 1.5, 2.0) = 2.0 -> best_p = +3.0 >= 2.0 -> TP at 2.0
    gross, hold, reason = simulate(100.0, bars, 1.0, 'atr', 96)
    assert reason == 'atr_tp' and abs(gross - 2.0) < 1e-9, (reason, gross)

    # pm: opens inside T1 window -> exit at open pnl
    bars = [{'ts': 0, 'open': 101.0, 'high': 101.5, 'low': 100.8, 'close': 101.2,
             'dir': 'LONG'}]
    gross, hold, reason = simulate(100.0, bars, 1.0, 'pm', 96)
    assert reason == 'pm_t1' and abs(gross - 1.0) < 1e-9, (reason, gross)

    # trail: hard SL hit
    bars = [{'ts': 0, 'open': 100.0, 'high': 100.4, 'low': 98.0, 'close': 98.5,
             'dir': 'LONG'}]
    gross, hold, reason = simulate(100.0, bars, 1.0, 'trail', 96)
    assert reason == 'hard_sl' and abs(gross + 1.5) < 1e-9, (reason, gross)

    # SHORT direction math: entry 100, price drops to 97 -> +3%
    bars = [{'ts': 0, 'open': 99.0, 'high': 99.5, 'low': 96.0, 'close': 97.0,
             'dir': 'SHORT'}]
    gross, hold, reason = simulate(100.0, bars, 1.0, 'atr', 96)
    # atr_pct=1% -> k=0.8 -> sl 1.5, tp 2.0; best (low 96) = +4% -> tp at 2.0
    assert reason == 'atr_tp' and abs(gross - 2.0) < 1e-9, (reason, gross)

    print('SELFTEST PASS')


def main():
    if '--selftest' in sys.argv:
        selftest()
        return
    out_dir = os.path.join('/root/.hermes/brain/backtests',
                           '2026-12-30_stoch-extreme')
    results, trades, coins, win_start, win_end, tf_end, _ = run_grid()
    write_outputs(results, trades, coins, win_start, win_end, tf_end, out_dir)

    # sanity checks
    assert all(abs((t['gross_pct'] - 2 * FEE_SIDE_PCT) - t['net_pct']) < 0.01
               for t in trades), 'fee math mismatch'
    assert all(t['hold_bars'] <= HOLD_BARS[t['tf']] for t in trades), 'hold overflow'
    assert sum(r['n'] for r in results) == len(trades), 'cell/Trade count mismatch'
    passing = [r for r in results if r['pass_bar']]
    print(f'\n{len(results)} cells, {len(trades)} trades, '
          f'{len(passing)} pass-bar cells')
    print(f'Outputs: {out_dir}')
    # top 10 by net
    top = sorted(results, key=lambda r: r['net_total'], reverse=True)[:10]
    print('\nTop 10 cells by net_total (%):')
    for r in top:
        print(f"  {r['tf']:4s} {r['k_len']},{r['d_smooth']} dwell={r['dwell']:<3} "
              f"{r['exit']:6s} n={r['n']:<4} wr={r['wr']} net={r['net_total']:+.2f} "
              f"avg={r['avg_net']} pass={r['pass_bar']}")
    worst = sorted(results, key=lambda r: r['net_total'])[:5]
    print('\nWorst 5 cells:')
    for r in worst:
        print(f"  {r['tf']:4s} {r['k_len']},{r['d_smooth']} dwell={r['dwell']:<3} "
              f"{r['exit']:6s} n={r['n']:<4} wr={r['wr']} net={r['net_total']:+.2f}")


if __name__ == '__main__':
    main()
