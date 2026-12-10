#!/usr/bin/env python3
"""
pong_tp_feasibility_oos.py — OOS validation of the Pong "time-to-target
feasibility" check (brain/2026-12-09_pong-predictive-logic-analysis.md §4.1).

QUESTION: at entry, with a structural TP set at the nearest 4h wall, does
current velocity toward that TP predict whether the TP fills within the
production hold clock (UNIVERSAL_MAX_HOLD_MINUTES = 480), BEYOND what distance
alone already predicts?

Design (parameter-free — the only constant is the production clock):
  walls     : up_i = max(high[i-240:i])  (excludes current bar — no lookahead)
  target    : LONG -> upper wall (TP fills when high[j] >= up)
              SHORT -> lower wall (TP fills when low[j] <= dn)
  velocity  : v10 = 10-bar close-to-close return, % per 10 bars
  ETA       : dist_fraction / per_bar_speed, per_bar_speed = v10/1000
              UNITS (auditor lesson): v10=0.1 %/10bar -> 0.0001 fraction/bar.
              Hand assert below pins this.
  buckets   : AWAY   = v10 <= 0            (moving off the target)
              SLOW   = v10 > 0, ETA > 480  (toward, but clock runs out)
              REACH  = v10 > 0, ETA <= 480 (toward, feasible before clock)
  outcome   : touch within bars (i+1 .. i+480)
  control   : distance bins (<0.5 / 0.5-1 / 1-2 / 2-4 / >4 %) — velocity must
              earn its keep WITHIN a distance bin, not ride on it (Claim-4 lesson)
  split     : IS = first 70% of each token's bars, OOS = last 30%
  sampling  : step 120 (main) + step 480 (non-overlapping robustness)

No tuning, no thresholds derived from data: 480 is the production hold.
"""
import sys, os, sqlite3
import numpy as np

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from paths import HERMES_DATA
from hermes_constants import UNIVERSAL_MAX_HOLD_MINUTES

HOLD = UNIVERSAL_MAX_HOLD_MINUTES          # 480 bars of 1m = the production clock
COURT = 240                                # 4h wall lookback
V10_BARS = 10
STEP_MAIN, STEP_ROBUST = 120, 480
DIST_BINS = [0.005, 0.01, 0.02, 0.04]      # <0.5 / 0.5-1 / 1-2 / 2-4 / >4 %
DIST_LABELS = ['<0.5%', '0.5-1%', '1-2%', '2-4%', '>4%']

# --- units pin (the auditor's 10x bug must not recur) -------------------------
# 2% target, 0.1 %/10bar approach -> ETA must be 200 bars.
_eta_pin = 0.02 / (0.1 / 1000)
assert abs(_eta_pin - 200.0) < 1e-9, f'ETA units wrong: {_eta_pin}'
print(f'UNITS OK: dist=2% v10=0.1%/10bar -> ETA={_eta_pin:.0f} bars '
      f'(hold={HOLD})')


def load():
    conn = sqlite3.connect(os.path.join(HERMES_DATA, 'candles.db'))
    cur = conn.cursor()
    cur.execute('SELECT token, ts, high, low, close FROM candles_1m '
                'WHERE is_closed=1 ORDER BY token, ts')
    rows = cur.fetchall()
    conn.close()
    by = {}
    for tok, ts, h, l, c in rows:
        by.setdefault(tok, []).append((ts, h, l, c))
    return by


def evaluate(token, series, step, out):
    """Vectorized per-token evaluation. Appends rows to `out` lists."""
    n = len(series)
    if n < COURT + V10_BARS + HOLD + 10:
        return
    ts = np.array([s[0] for s in series])
    high = np.array([s[1] for s in series])
    low = np.array([s[2] for s in series])
    close = np.array([s[3] for s in series])

    # walls: up[i] = max(high[i-COURT:i]) excludes current bar
    from numpy.lib.stride_tricks import sliding_window_view
    wmax = sliding_window_view(high, COURT).max(axis=1)   # wmax[j]=max(high[j:j+COURT])
    wmin = sliding_window_view(low, COURT).min(axis=1)
    up = np.full(n, np.nan); dn = np.full(n, np.nan)
    up[COURT:] = wmax[:n - COURT]      # up[i] = max(high[i-COURT:i])  (j=i-COURT)
    dn[COURT:] = wmin[:n - COURT]

    # future touch max/min over next HOLD bars: fmax[i] = max(high[i+1:i+1+HOLD])
    fmax = np.full(n, -np.inf); fmin = np.full(n, np.inf)
    if n - 1 >= HOLD:
        fw = sliding_window_view(high[1:], HOLD).max(axis=1)   # fw[i]=max(high[i+1:i+1+HOLD])
        fmax[:len(fw)] = fw
        fw2 = sliding_window_view(low[1:], HOLD).min(axis=1)
        fmin[:len(fw2)] = fw2

    v10 = np.full(n, np.nan)
    v10[V10_BARS:] = (close[V10_BARS:] - close[:-V10_BARS]) / close[:-V10_BARS] * 100.0

    cut = int(0.7 * n)                  # IS/OOS split by position in token's history
    idx = np.arange(COURT + V10_BARS, n - HOLD, step)
    for i in idx:
        u, d, p, v = up[i], dn[i], close[i], v10[i]
        if not (np.isfinite(u) and np.isfinite(d) and np.isfinite(v)):
            continue
        if not (d < p < u) or p <= 0:   # must be in open court
            continue
        split = 'IS' if i < cut else 'OOS'

        # ---- LONG: target = upper wall ----
        dist = (u - p) / p
        fill = bool(fmax[i] >= u)
        bucket = 'AWAY' if v <= 0 else ('REACH' if (dist / (v / 1000)) <= HOLD else 'SLOW')
        out.append(('LONG', split, bucket, dist, fill, token))

        # ---- SHORT: target = lower wall ----
        dist = (p - d) / p
        fill = bool(fmin[i] <= d)
        bucket = 'AWAY' if v >= 0 else ('REACH' if (dist / (abs(v) / 1000)) <= HOLD else 'SLOW')
        out.append(('SHORT', split, bucket, dist, fill, token))


def table(rows, title):
    print(f'\n=== {title} ===')
    hdr = f"{'bucket':>7} {'n':>7} {'fill%':>7}   " + ' '.join(f'{l:>8}' for l in DIST_LABELS)
    print(hdr)
    for b in ('REACH', 'SLOW', 'AWAY'):
        sel = [r for r in rows if r[2] == b]
        if not sel:
            continue
        n = len(sel); fr = 100.0 * sum(r[4] for r in sel) / n
        cells = []
        for k in range(4):
            lo = 0 if k == 0 else DIST_BINS[k - 1]
            hi = DIST_BINS[k]
            sub = [r for r in sel if lo <= r[3] < hi]
            cells.append(f"{100*sum(r[4] for r in sub)/len(sub):8.1f}" if sub else f"{'-':>8}")
        sub = [r for r in sel if r[3] >= DIST_BINS[3]]
        cells.append(f"{100*sum(r[4] for r in sub)/len(sub):8.1f}" if sub else f"{'-':>8}")
        print(f'{b:>7} {n:>7} {fr:>6.1f}%   ' + ' '.join(cells))


def main():
    by = load()
    print(f'tokens={len(by)}  hold={HOLD}m  court={COURT}  '
          f'split=70/30 per token  (IS/OOS)')

    for step, label in ((STEP_MAIN, 'step120'), (STEP_ROBUST, 'step480-nonoverlap')):
        out = []
        for tok, series in by.items():
            evaluate(tok, series, step, out)
        for split in ('IS', 'OOS'):
            for direction in ('LONG', 'SHORT'):
                rows = [r for r in out if r[1] == split and r[0] == direction]
                table(rows, f'{label} | {split} | {direction} target')

        # headline: velocity lift WITHIN distance bins (REACH - AWAY), OOS only
        rows = [r for r in out if r[1] == 'OOS']
        print(f'\n--- {label} | OOS | velocity lift within distance bins '
              f'(REACH fill% - AWAY fill%, pooled dirs) ---')
        for k in range(5):
            lo = 0 if k == 0 else DIST_BINS[k - 1]
            hi = DIST_BINS[k] if k < 4 else np.inf
            cell = []
            for b in ('REACH', 'AWAY'):
                sub = [r for r in rows if r[2] == b and lo <= r[3] < hi]
                cell.append(100.0 * sum(r[4] for r in sub) / len(sub) if sub else float('nan'))
            n_r = len([r for r in rows if r[2] == 'REACH' and lo <= r[3] < hi])
            n_a = len([r for r in rows if r[2] == 'AWAY' and lo <= r[3] < hi])
            print(f'  {DIST_LABELS[k]:>7}: REACH {cell[0]:5.1f}% (n={n_r:>6})  '
                  f'AWAY {cell[1]:5.1f}% (n={n_a:>6})  lift {cell[0]-cell[1]:+5.1f}pp')


if __name__ == '__main__':
    main()
