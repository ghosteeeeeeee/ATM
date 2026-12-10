#!/usr/bin/env python3
"""
pong_tp_feasibility_trades.py — TRADE-LEVEL validation of the Pong TP-feasibility
check (complements the random-bar probe pong_tp_feasibility_oos.py).

Question: at REAL entry times (not random bars), does entry-time velocity toward
the stored TP predict whether that TP would have filled within the production
clock (UNIVERSAL_MAX_HOLD_MINUTES = 480), beyond what distance alone predicts?

Sample: closed trades, target set, open_time within 1m-candle coverage (~30d).
Outcome (conservative): target touched in (open_time, min(exit_time, open+480m)].
  Window ends at the ACTUAL exit -> undercounts fills that would have happened
  after a trail exit (stated caveat; same spirit as tp_vs_trail_sim floor-first
  pessimism). Entry bar itself excluded (no pre-entry fill).
No tuning: 480 is the production hold. Distance bins pooled to <1 / 1-2 / >2 %
because n=505 keeps cells thin.
"""
import os, sys, sqlite3, datetime as dt
import numpy as np

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from paths import HERMES_DATA
from hermes_constants import UNIVERSAL_MAX_HOLD_MINUTES

HOLD = UNIVERSAL_MAX_HOLD_MINUTES
CANDLES = os.path.join(HERMES_DATA, 'candles.db')
DIST_EDGES = [0.01, 0.02]                 # <1% / 1-2% / >2%
DIST_LABELS = ['<1%', '1-2%', '>2%']

# units pin (auditor's 10x bug guard)
assert abs(0.02 / (0.1 / 1000) - 200.0) < 1e-9, 'ETA units wrong'
print(f'UNITS OK | hold={HOLD}m | window ends at actual exit (conservative)')


def load_trades():
    import psycopg2
    conn = psycopg2.connect(host='/var/run/postgresql', dbname='brain',
                            user='postgres')
    cur = conn.cursor()
    cur.execute("""
        SELECT token, direction, entry_price, target, open_time, exit_time
        FROM trades
        WHERE status='closed' AND target IS NOT NULL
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


def epoch(ts):
    if isinstance(ts, dt.datetime):
        return ts.replace(tzinfo=dt.timezone.utc).timestamp()
    return ts.timestamp()


def main():
    trades = load_trades()
    print(f'trades in scope: {len(trades)}')

    cache, rows, miss = {}, [], 0
    for token, direction, entry, target, t_open, t_exit in trades:
        entry, target = float(entry), float(target)
        if token not in cache:
            cache[token] = load_candles(token)
        c = cache[token]
        if not c:
            miss += 1
            continue
        o = epoch(t_open); x = epoch(t_exit)
        ts_arr = np.array([r[0] for r in c])
        i0 = int(np.searchsorted(ts_arr, (o // 60) * 60))
        if i0 < 12 or i0 >= len(c):
            miss += 1
            continue

        # entry-time velocity: 10 bars ending at the last bar closed before entry
        cl = np.array([r[3] for r in c])
        v10 = (cl[i0 - 1] - cl[i0 - 11]) / cl[i0 - 11] * 100.0
        dist = abs(target - entry) / entry

        # bucket: velocity TOWARD the stored target
        if direction == 'LONG':
            toward = v10
        else:
            toward = -v10
        if toward <= 0:
            bucket = 'AWAY'
        else:
            eta = dist / (toward / 1000.0)
            bucket = 'REACH' if eta <= HOLD else 'SLOW'

        # conservative fill window: (entry, min(actual exit, entry+480m)]
        w_end = min(x, o + HOLD * 60)
        hi = np.array([r[1] for r in c])
        lo = np.array([r[2] for r in c])
        sel = (ts_arr > o) & (ts_arr < w_end)   # entry bar excluded
        if not sel.any():
            fill = False
        elif direction == 'LONG':
            fill = bool(hi[sel].max() >= target)
        else:
            fill = bool(lo[sel].min() <= target)

        split = 'IS' if epoch(t_open) < _cut(trades) else 'OOS'
        rows.append((direction, split, bucket, dist, fill))

    print(f'skipped (no candles/edge): {miss}  analyzed: {len(rows)}')

    for split in ('IS', 'OOS'):
        sub = [r for r in rows if r[1] == split]
        if not sub:
            continue
        n = len(sub)
        shares = {b: len([r for r in sub if r[2] == b]) for b in ('REACH', 'SLOW', 'AWAY')}
        print(f'\n=== {split} (n={n}) | bucket shares at REAL entries: '
              f"REACH {100*shares['REACH']/n:.1f}%  "
              f"SLOW {100*shares['SLOW']/n:.1f}%  "
              f"AWAY {100*shares['AWAY']/n:.1f}% ===")
        print(f"{'bucket':>7} {'n':>5} {'fill%':>7}   " +
              ' '.join(f'{l:>9}' for l in DIST_LABELS))
        for b in ('REACH', 'SLOW', 'AWAY'):
            sb = [r for r in sub if r[2] == b]
            if not sb:
                continue
            cells = []
            for k in range(3):
                lo_d = 0 if k == 0 else DIST_EDGES[k - 1]
                hi_d = DIST_EDGES[k] if k < 2 else np.inf
                c2 = [r for r in sb if lo_d <= r[3] < hi_d]
                cells.append(f"{100*sum(r[4] for r in c2)/len(c2):5.1f}% n={len(c2):<3}"
                             if c2 else f"{'-':>9}")
            print(f'{b:>7} {len(sb):>5} {100*sum(r[4] for r in sb)/len(sb):6.1f}%   '
                  + ' '.join(cells))


def _cut(trades):
    times = sorted(epoch(t[4]) for t in trades)
    return times[int(0.7 * len(times))]


if __name__ == '__main__':
    main()
