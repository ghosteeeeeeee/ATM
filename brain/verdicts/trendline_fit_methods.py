#!/usr/bin/env python3
"""Part 2: fitting-method comparison on line A, LOO stability, episode scan.

Protocol (all parameters stated, all numbers from queries):
- swings: slice-based strict +/-2-bar local extrema (the reproduction that
  matched the requester's C1 exactly) AND structure_analysis zigzag (0.6xATR14)
  as the second vocabulary.
- band = 0.25 * ATR15(window end); break buffer = 0.1 * ATR15.
- break conventions: S-cross = first below->above close cross inside window
  (causal-ish, works for every method); S-last = first close-above after the
  last swing in the fit set (this is the convention that reproduces the
  requester's 05:30 for OLS).
- methods: ols, twopt (pts0->pts1), anchlast (pts0->pts_last),
  touchmax (pair search, slope<0, no piercings, max touches),
  l1 (Theil-Sen: median pairwise slope + median intercept).
"""
import sys, itertools, json
sys.path.insert(0, '/root/.hermes/brain/verdicts')
from trendline_fit_audit import (load, atr_at, atr_series, local_extremes, zigzag,
                                 ols, theil_sen, line_val, fmt_ts, idx_at, utc, DB)
import sqlite3

BAND_MULT, BUF_MULT = 0.25, 0.10


def slice_extremes(candles, i0, i1, k=2):
    peaks, troughs = [], []
    for i in range(i0 + k, i1 - k + 1):
        h = candles[i]['h']
        if all(h > candles[j]['h'] for j in range(i - k, i + k + 1) if j != i):
            peaks.append(i)
        l = candles[i]['l']
        if all(l < candles[j]['l'] for j in range(i - k, i + k + 1) if j != i):
            troughs.append(i)
    return peaks, troughs


def win_idx(candles, lo_ts, hi_ts):
    i0 = idx_at(candles, lo_ts)
    i1 = max(i for i, c in enumerate(candles) if c['ts'] <= hi_ts)
    return i0, i1


def zigzag_pts(candles, i0, i1, kind):
    a = atr_at(candles, i1)
    sw = zigzag(candles, a * 0.6)
    tag = 'H' if kind == 'peaks' else 'L'
    return sorted((s[1], s[2]) for s in sw if s[0] == tag and i0 <= s[1] <= i1)


# ---------------- fit methods ----------------

def fit(method, pts):
    """Return (a, b, t0) with value = a + b*(idx - t0)*0.25 (t0 = pts[0][0])."""
    t0 = pts[0][0]
    xs = [(p[0] - t0) * 0.25 for p in pts]
    ys = [p[1] for p in pts]
    if method == 'ols':
        a, b, _ = ols(xs, ys)
    elif method == 'twopt':
        a, b = ys[0], (ys[1] - ys[0]) / (xs[1] - xs[0])
    elif method == 'anchlast':
        a, b = ys[0], (ys[-1] - ys[0]) / (xs[-1] - xs[0])
    elif method == 'l1':
        a, b = theil_sen(xs, ys)
    return a, b, t0


def touchmax(pts, band, side='long'):
    """Max-touch line: direction-correct (long: descending; short: ascending),
    no swing pierces beyond line+band (unbroken), max #swings within +/-band.
    Tie-break: min total |dev|, then earliest 2nd anchor."""
    best = None
    n = len(pts)
    for i, j in itertools.combinations(range(n), 2):
        xi, yi = pts[i]
        xj, yj = pts[j]
        if xj == xi:
            continue
        if side == 'long' and yj >= yi:      # require descending (strict)
            continue
        if side == 'short' and yj <= yi:     # require ascending (strict)
            continue
        b = (yj - yi) / ((xj - xi) * 0.25)
        a = yi
        t0 = xi
        ok = True
        touches, dev = 0, 0.0
        for (x, y) in pts:
            v = a + b * (x - t0) * 0.25
            d = y - v
            # pierce: swing beyond the line on the break side
            if (side == 'long' and d > band) or (side == 'short' and d < -band):
                ok = False
                break
            if abs(d) <= band:
                touches += 1
            dev += abs(d)
        if not ok:
            continue
        key = (-touches, dev, xj)
        if best is None or key < best[0]:
            best = (key, a, b, t0, touches)
    if best is None:
        return None
    return best[1], best[2], best[3], best[4]


# ---------------- break scans ----------------

def scan_cross(a, b, t0, candles, i0, i1, side, atr, bufm=BUF_MULT):
    """First below->above (or above->below) close cross within [i0,i1]."""
    below_seen = False
    for i in range(i0, i1 + 1):
        v = a + b * (i - t0) * 0.25
        c = candles[i]['c']
        if side == 'above':
            if c < v - bufm * atr:
                below_seen = True
            elif below_seen and c > v + bufm * atr:
                return i
        else:
            if c > v + bufm * atr:
                below_seen = True
            elif below_seen and c < v - bufm * atr:
                return i
    return None


def scan_last(a, b, t0, candles, start, i1, side, atr, bufm=BUF_MULT):
    """First close beyond line+buf starting at `start` (requester's 05:30 rule)."""
    for i in range(start, i1 + 1):
        v = a + b * (i - t0) * 0.25
        c = candles[i]['c']
        if side == 'above' and c > v + bufm * atr:
            return i
        if side == 'below' and c < v - bufm * atr:
            return i
    return None


def touches(pts, a, b, t0, band):
    return sum(1 for (i, p) in pts if abs(p - (a + b * (i - t0) * 0.25)) <= band)


def pierces(pts, a, b, t0, band):
    return sum(1 for (i, p) in pts if p - (a + b * (i - t0) * 0.25) > band)


# ---------------- 1h / 4h structure exits ----------------

def structure_exits():
    """Precompute zigzag swings for 1h and 4h with confirmation bar index."""
    out = {}
    for tf in ('1h', '4h'):
        conn = sqlite3.connect(DB, uri=True)
        rows = conn.execute(f"SELECT ts, high, low, close FROM candles_{tf} "
                            "WHERE token='BTC' AND is_closed=1 ORDER BY ts").fetchall()
        conn.close()
        c = [{'ts': r[0], 'h': r[1], 'l': r[2], 'c': r[3]} for r in rows]
        # ATR
        trs = [0.0]
        for i in range(1, len(c)):
            trs.append(max(c[i]['h'] - c[i]['l'],
                           abs(c[i]['h'] - c[i-1]['c']), abs(c[i]['l'] - c[i-1]['c'])))
        atr = sum(trs[-14:]) / 14
        out[tf] = (c, zigzag(c, atr * 0.6))
    return out


def exit_struct(entry_ts, side, struct, tf='1h'):
    """LONG: first confirmed H swing after entry (confirmation bar close).
    SHORT: first confirmed L. Returns (exit_ts, exit_price) or None."""
    c, sw = struct[tf]
    want = 'H' if side == 'long' else 'L'
    for (t, i, p, conf) in sw:
        if t == want and c[conf]['ts'] > entry_ts:
            return c[conf]['ts'], c[conf]['c']
    return None


def main():
    candles = load()
    last = candles[-1]
    print(f'data end: {fmt_ts(last["ts"])} close={last["c"]:.0f}')

    # ============ LINE A ============
    i0, i1 = win_idx(candles, utc(2026, 12, 7, 8, 45), utc(2026, 12, 9, 7, 25))
    atr = atr_at(candles, i1)
    band, buf = BAND_MULT * atr, BUF_MULT * atr
    pk, tr = slice_extremes(candles, i0, i1)
    pts = [(i, candles[i]['h']) for i in pk]
    zpts = zigzag_pts(candles, i0, i1, 'peaks')
    print(f'\n=== LINE A window {fmt_ts(candles[i0]["ts"])} -> {fmt_ts(candles[i1]["ts"])} '
          f'ATR15={atr:.1f} band=+-{band:.1f} buf={buf:.1f} ===')
    print(f'vocab: extrema peaks n={len(pts)} | zigzag H n={len(zpts)}')

    T_FIX = idx_at(candles, utc(2026, 12, 9, 12, 0))   # fixed future time for LOO
    i_last = idx_at(candles, utc(2026, 12, 9, 7, 25))  # 07:25 -> candle 07:30? use <=
    i_0725 = max(i for i, c in enumerate(candles) if c['ts'] <= utc(2026, 12, 9, 7, 25))

    rows = []
    for vocab, vp in (('extrema', pts), ('zigzag', zpts)):
        for method in ('ols', 'twopt', 'anchlast', 'l1'):
            a, b, t0 = fit(method, vp)
            r2 = float('nan')
            if method == 'ols':
                xs = [(p[0] - t0) * 0.25 for p in vp]
                ys = [p[1] for p in vp]
                r2 = ols(xs, ys)[2]
            tc = touches(vp, a, b, t0, band)
            pi = pierces(vp, a, b, t0, band)
            bc = scan_cross(a, b, t0, candles, i0, i1, 'above', atr)
            bl = scan_last(a, b, t0, candles, vp[-1][0] + 1, i1, 'above', atr)
            pre_c = sum(1 for (i, p) in vp if bc is not None and i < bc and abs(p - (a + b*(i-t0)*0.25)) <= band)
            pre_l = sum(1 for (i, p) in vp if bl is not None and i < bl and abs(p - (a + b*(i-t0)*0.25)) <= band)
            rows.append((vocab, method, a, b, r2, tc, pi, bc, pre_c, bl, pre_l))
        if vocab == 'extrema':
            tm = touchmax(vp, band)
            if tm:
                a, b, t0, tcm = tm
                pi = pierces(vp, a, b, t0, band)
                bc = scan_cross(a, b, t0, candles, i0, i1, 'above', atr)
                bl = scan_last(a, b, t0, candles, vp[-1][0] + 1, i1, 'above', atr)
                pre_c = sum(1 for (i, p) in vp if bc is not None and i < bc and abs(p - (a + b*(i-t0)*0.25)) <= band)
                pre_l = sum(1 for (i, p) in vp if bl is not None and i < bl and abs(p - (a + b*(i-t0)*0.25)) <= band)
                rows.append((vocab, 'touchmax', a, b, float('nan'), tcm, pi, bc, pre_c, bl, pre_l))
            else:
                print('touchmax: no valid line (all pairs pierce)')

    print(f'{"vocab":8s} {"method":9s} {"a@first":>9s} {"b pts/h":>9s} {"r2":>5s} {"tch":>4s} {"pierce":>6s} '
          f'{"S-cross":>17s} {"pre":>4s} {"S-last":>17s} {"pre":>4s}')
    for (vocab, method, a, b, r2, tc, pi, bc, pre_c, bl, pre_l) in rows:
        bcs = fmt_ts(candles[bc]['ts']) if bc is not None else 'NONE'
        bls = fmt_ts(candles[bl]['ts']) if bl is not None else 'NONE'
        r2s = f'{r2:.3f}' if r2 == r2 else '  -  '
        print(f'{vocab:8s} {method:9s} {a:9.0f} {b:+9.2f} {r2s:>5s} {tc:4d} {pi:6d} '
              f'{bcs:>17s} {pre_c:4d} {bls:>17s} {pre_l:4d}')

    # counterfactual line A: entry at break close, exit at data end (18:15; +24h not available)
    print('\nLINE A counterfactual (entry=break close, exit=data end 18:15):')
    for (vocab, method, a, b, r2, tc, pi, bc, pre_c, bl, pre_l) in rows:
        if vocab != 'extrema':
            continue
        for tag, brk in (('S-cross', bc), ('S-last', bl)):
            if brk is None:
                continue
            entry = candles[brk]['c']
            exitc = last['c']
            print(f'  {method:9s} {tag}: entry {fmt_ts(candles[brk]["ts"])} @ {entry:.0f} -> '
                  f'{fmt_ts(last["ts"])} @ {exitc:.0f} = {exitc-entry:+.0f} pts ({(exitc-entry)/entry*100:+.2f}%)')

    # ---- LOO stability: value at fixed time T (12-09 12:00) ----
    print(f'\nLOO stability, line A, value at {fmt_ts(candles[T_FIX]["ts"])} (pts):')
    print(f'{"method":9s} {"base":>9s} {"max|d|":>8s} {"median|d|":>10s}  worst-drop')
    for method in ('ols', 'twopt', 'anchlast', 'l1'):
        a, b, t0 = fit(method, pts)
        base = line_val(a, b, t0, T_FIX)
        deltas = []
        for k in range(len(pts)):
            sub = pts[:k] + pts[k+1:]
            if len(sub) < 2:
                continue
            if method == 'touchmax':
                continue
            aa, bb, tt0 = fit(method, sub)
            deltas.append((abs(line_val(aa, bb, tt0, T_FIX) - base), k))
        deltas.sort()
        mx = deltas[-1]
        med = deltas[len(deltas)//2][0]
        print(f'{method:9s} {base:9.0f} {mx[0]:8.0f} {med:10.0f}  drop {fmt_ts(candles[pts[mx[1]][0]]["ts"])}')
    # touchmax LOO
    tm = touchmax(pts, band)
    if tm:
        a, b, t0, _ = tm
        base = line_val(a, b, t0, T_FIX)
        deltas = []
        for k in range(len(pts)):
            sub = pts[:k] + pts[k+1:]
            r = touchmax(sub, band)
            if r is None:
                deltas.append((float('inf'), k)); continue
            aa, bb, tt0, _ = r
            deltas.append((abs(line_val(aa, bb, tt0, T_FIX) - base), k))
        deltas.sort(key=lambda x: x[0])
        finite = [d for d in deltas if d[0] != float('inf')]
        print(f'touchmax  {base:9.0f} {deltas[-1][0] if deltas[-1][0]!=float("inf") else float("inf"):8.0f} '
              f'{finite[len(finite)//2][0] if finite else float("inf"):10.0f}  '
              f'{"drop " + fmt_ts(candles[pts[deltas[-1][1]][0]]["ts"]) if deltas[-1][0]!=float("inf") else "line disappears"}')

    # ============ LINE B ============
    j0, j1 = win_idx(candles, utc(2026, 12, 9, 5, 30), utc(2026, 12, 9, 16, 15))
    atrB = atr_at(candles, j1)
    _, trb = slice_extremes(candles, j0, j1)
    tpts = [(i, candles[i]['l']) for i in trb]
    zt = zigzag_pts(candles, j0, j1, 'troughs')
    print(f'\n=== LINE B (bottoms since break 05:30 -> 16:15) ATR15={atrB:.1f} ===')
    print(f'vocab: extrema lows n={len(tpts)} | zigzag L n={len(zt)}')
    for vocab, vp in (('extrema', tpts), ('zigzag', zt)):
        if len(vp) < 2:
            continue
        for method in ('ols', 'twopt', 'anchlast', 'l1'):
            a, b, t0 = fit(method, vp)
            tc = touches(vp, a, b, t0, BAND_MULT * atrB)
            bc = scan_cross(a, b, t0, candles, j0, j1, 'below', atrB)
            bcs = fmt_ts(candles[bc]['ts']) if bc is not None else 'NONE'
            print(f'  [{vocab:7s} {method:9s}] a={a:8.0f} b={b:+8.2f} touches={tc} S-cross={bcs}')

    return candles


if __name__ == '__main__':
    main()
