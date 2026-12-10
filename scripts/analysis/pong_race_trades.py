#!/usr/bin/env python3
"""
pong_race_trades.py — the Pong race at REAL entries: which level does price
touch first, TP or SL, within the production clock (480 min)?

Why: pong_tp_feasibility_trades.py showed 91-98% of trades exit without ever
touching their stored target — actual exits (trail/SL) preempt the 480-min
clock, so "TP vs clock" is the wrong race. Production's real race is
TP-vs-SL first touch. Probe C (random bars, court walls) said velocity cannot
call that race (49.6% ~ chance); this tests it at entry times with the trade's
OWN levels.

Design:
  race window : (entry, entry + 480m]  — ignores actual exit (pure clock race)
  tie         : same bar touches both -> SL wins (floor-first pessimistic,
                jup/tp_vs_trail convention)
  predictor   : entry-time 10-bar velocity TOWARD the target -> REACH/SLOW/AWAY
  strata      : R:R = dist_tp / dist_sl  (<1 / 1-2 / >=2) — velocity must beat
                the level geometry, not ride it
  split       : IS/OOS by open_time 70/30
No tuning: 480 is the production hold.
"""
import os, sys, sqlite3, datetime as dt
import numpy as np

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from paths import HERMES_DATA
from hermes_constants import UNIVERSAL_MAX_HOLD_MINUTES

HOLD = UNIVERSAL_MAX_HOLD_MINUTES
CANDLES = os.path.join(HERMES_DATA, 'candles.db')
RR_EDGES = [1.0, 2.0]
RR_LABELS = ['R:R<1', 'R:R1-2', 'R:R>=2']

assert abs(0.02 / (0.1 / 1000) - 200.0) < 1e-9, 'ETA units wrong'
print(f'UNITS OK | hold={HOLD}m | tie -> SL wins')


def epoch(ts):
    if isinstance(ts, dt.datetime):
        return ts.replace(tzinfo=dt.timezone.utc).timestamp()
    return ts.timestamp()


def load_trades():
    import psycopg2
    conn = psycopg2.connect(host='/var/run/postgresql', dbname='brain',
                            user='postgres')
    cur = conn.cursor()
    cur.execute("""
        SELECT token, direction, entry_price, target, stop_loss, open_time
        FROM trades
        WHERE status='closed' AND target IS NOT NULL AND stop_loss IS NOT NULL
          AND open_time >= NOW() - INTERVAL '30 days'
        ORDER BY open_time""")
    rows = cur.fetchall()
    conn.close()
    return rows


def load_candles(token):
    conn = sqlite3.connect(CANDLES)
    cur = conn.cursor()
    cur.execute('SELECT ts, high, low, close FROM candles_1m '
                'WHERE token=? AND is_closed=1 ORDER BY ts', (token,))
    out = cur.fetchall()
    conn.close()
    return out


def main():
    trades = load_trades()
    print(f'trades in scope: {len(trades)}')
    cache, rows, skip = {}, [], 0
    for token, direction, entry, target, stop, t_open in trades:
        entry, target, stop = float(entry), float(target), float(stop)
        if token not in cache:
            cache[token] = load_candles(token)
        c = cache[token]
        if not c:
            skip += 1
            continue
        o = epoch(t_open)
        ts = np.array([r[0] for r in c])
        hi = np.array([r[1] for r in c])
        lo = np.array([r[2] for r in c])
        cl = np.array([r[3] for r in c])
        i0 = int(np.searchsorted(ts, (o // 60) * 60))
        if i0 < 12 or i0 >= len(c):
            skip += 1
            continue

        # sanity: levels on the right sides of entry
        if direction == 'LONG' and not (stop < entry < target):
            skip += 1; continue
        if direction == 'SHORT' and not (target < entry < stop):
            skip += 1; continue

        v10 = (cl[i0 - 1] - cl[i0 - 11]) / cl[i0 - 11] * 100.0
        d_tp = abs(target - entry) / entry
        d_sl = abs(stop - entry) / entry
        if d_sl <= 0 or d_tp <= 0:
            skip += 1; continue
        rr = d_tp / d_sl

        toward = v10 if direction == 'LONG' else -v10
        if toward <= 0:
            bucket = 'AWAY'
        else:
            bucket = 'REACH' if (d_tp / (toward / 1000.0)) <= HOLD else 'SLOW'

        # race: first touch within (entry, entry+480m]; SL checked first per bar
        w_end = o + HOLD * 60
        sel = np.where((ts > o) & (ts < w_end))[0]
        outcome = 'NONE'
        for j in sel:
            sl_hit = (lo[j] <= stop) if direction == 'LONG' else (hi[j] >= stop)
            if sl_hit:
                outcome = 'SL'; break
            tp_hit = (hi[j] >= target) if direction == 'LONG' else (lo[j] <= target)
            if tp_hit:
                outcome = 'TP'; break

        split = 'IS' if epoch(t_open) < _cut(trades) else 'OOS'
        rows.append((direction, split, bucket, rr, outcome))

    print(f'skipped (no candles/sanity): {skip}  analyzed: {len(rows)}')

    for split in ('IS', 'OOS'):
        sub = [r for r in rows if r[1] == split]
        if not sub:
            continue
        n = len(sub)
        dec = {k: len([r for r in sub if r[4] == k]) for k in ('TP', 'SL', 'NONE')}
        print(f"\n=== {split} (n={n}) | race outcome: TP-first {100*dec['TP']/n:.1f}%  "
              f"SL-first {100*dec['SL']/n:.1f}%  no-touch {100*dec['NONE']/n:.1f}% ===")
        print(f"{'bucket':>7} {'n':>5} {'TPfirst%':>9}   " +
              ' '.join(f'{l:>14}' for l in RR_LABELS))
        for b in ('REACH', 'SLOW', 'AWAY'):
            sb = [r for r in sub if r[2] == b]
            if not sb:
                continue
            overall = 100.0 * len([r for r in sb if r[4] == 'TP']) / len(sb)
            cells = []
            for k in range(3):
                lo_r = 0 if k == 0 else RR_EDGES[k - 1]
                hi_r = RR_EDGES[k] if k < 2 else np.inf
                c2 = [r for r in sb if lo_r <= r[3] < hi_r]
                tp = len([r for r in c2 if r[4] == 'TP'])
                cells.append(f"{100*tp/len(c2):5.1f}% n={len(c2):<3}" if c2
                             else f"{'-':>14}")
            print(f'{b:>7} {len(sb):>5} {overall:>8.1f}%   ' + ' '.join(cells))


def _cut(trades):
    times = sorted(epoch(t[5]) for t in trades)
    return times[int(0.7 * len(times))]


if __name__ == '__main__':
    main()
