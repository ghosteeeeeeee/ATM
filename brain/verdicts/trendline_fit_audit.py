#!/usr/bin/env python3
"""Own-conclusions audit: trendline fit methods (OLS vs chartist anchors).

Reads candles_15m read-only. All numbers printed here are query outputs.
Part 1: reproduce line A / line B under both window interpretations (spec's
un-converted 03:45/02:25 vs requester's UTC-5->UTC 08:45/07:25) and both
swing vocabularies (+/-2-bar local extrema vs ATR-zigzag).
"""
import sqlite3
import math
import itertools

DB = 'file:/root/.hermes/data/candles.db?mode=ro'
ATR_LEN = 14
ZIGZAG_MULT = 0.6


def load(token='BTC'):
    conn = sqlite3.connect(DB, uri=True)
    rows = conn.execute(
        "SELECT ts, open, high, low, close, volume FROM candles_15m "
        "WHERE token=? AND is_closed=1 ORDER BY ts", (token,)).fetchall()
    conn.close()
    return [{'ts': r[0], 'o': r[1], 'h': r[2], 'l': r[3], 'c': r[4]} for r in rows]


def atr_at(candles, i, length=ATR_LEN):
    """ATR(length) as of bar i (structure_analysis.atr semantics: last `length` TRs)."""
    trs = []
    for j in range(max(1, i - length + 1), i + 1):
        h, l, pc = candles[j]['h'], candles[j]['l'], candles[j - 1]['c']
        trs.append(max(h - l, abs(h - pc), abs(l - pc)))
    if not trs:
        return 0.0
    return sum(trs) / len(trs)


def atr_series(candles, length=ATR_LEN):
    out = [0.0] * len(candles)
    for i in range(1, len(candles)):
        out[i] = atr_at(candles, i, length)
    return out


def local_extremes(candles, k=2):
    """+/-k-bar local extrema: strict greater/less than both sides."""
    peaks, troughs = [], []
    n = len(candles)
    for i in range(k, n - k):
        h = candles[i]['h']
        if all(h > candles[j]['h'] for j in range(i - k, i + k + 1) if j != i):
            peaks.append(i)
        l = candles[i]['l']
        if all(l < candles[j]['l'] for j in range(i - k, i + k + 1) if j != i):
            troughs.append(i)
    return peaks, troughs


def zigzag(candles, thresh):
    """Copy of structure_analysis.zigzag, returning (type, idx, price, confirm_idx)."""
    swings = []
    direction = None
    ext_i, ext_p = 0, candles[0]['h']
    for i in range(1, len(candles)):
        h, l = candles[i]['h'], candles[i]['l']
        if direction in (None, 'up'):
            if h >= ext_p:
                ext_i, ext_p = i, h
            if ext_p - l >= thresh:
                swings.append(('H', ext_i, ext_p, i))
                direction = 'down'
                ext_i, ext_p = i, l
                continue
        if direction == 'down':
            if l <= ext_p:
                ext_i, ext_p = i, l
            if h - ext_p >= thresh:
                swings.append(('L', ext_i, ext_p, i))
                direction = 'up'
                ext_i, ext_p = i, h
    return swings


def ols(xs, ys):
    n = len(xs)
    mx, my = sum(xs) / n, sum(ys) / n
    sxx = sum((x - mx) ** 2 for x in xs)
    sxy = sum((x - mx) * (y - my) for x, y in zip(xs, ys))
    syy = sum((y - my) ** 2 for y in ys)
    b = sxy / sxx
    a = my - b * mx
    r2 = (sxy ** 2) / (sxx * syy) if syy > 0 else float('nan')
    return a, b, r2


def theil_sen(xs, ys):
    """Robust (L1-flavoured) fit: median pairwise slope + median intercept."""
    slopes = [(ys[j] - ys[i]) / (xs[j] - xs[i])
              for i, j in itertools.combinations(range(len(xs)), 2)
              if xs[j] != xs[i]]
    b = sorted(slopes)[len(slopes) // 2]
    inter = sorted(y - b * x for x, y in zip(xs, ys))
    a = inter[len(inter) // 2]
    return a, b


def fit_line(method, pts, brk_idx=None):
    """pts: list of (idx, price). Returns (a, b) with hours since pts[0][0]."""
    t0 = pts[0][0]
    xs = [(p[0] - t0) * 0.25 for p in pts]   # 15m bars -> hours
    ys = [p[1] for p in pts]
    if method == 'ols':
        a, b, _ = ols(xs, ys)
    elif method == 'twopt':
        a = ys[0]
        b = (ys[1] - ys[0]) / (xs[1] - xs[0])
    elif method == 'anchlast':
        a = ys[0]
        b = (ys[-1] - ys[0]) / (xs[-1] - xs[0])
    elif method == 'l1':
        a, b = theil_sen(xs, ys)
    return a, b, t0


def line_val(a, b, t0, bar_idx):
    return a + b * (bar_idx - t0) * 0.25


def count_touches(a, b, t0, pts, band):
    return sum(1 for (i, p) in pts if abs(p - line_val(a, b, t0, i)) <= band)


def find_break(a, b, t0, candles, start_i, atr, side='above', buf_mult=0.1):
    """First closed bar >= start_i whose close is beyond line by buf_mult*ATR (side only)."""
    buf = buf_mult * atr
    for i in range(start_i, len(candles)):
        v = line_val(a, b, t0, i)
        if side == 'above' and candles[i]['c'] > v + buf:
            return i, 'above'
        if side == 'below' and candles[i]['c'] < v - buf:
            return i, 'below'
    return None, None


def fmt_ts(ts):
    import datetime
    return datetime.datetime.utcfromtimestamp(ts).strftime('%Y-%m-%d %H:%M')


def idx_at(candles, ts):
    for i, c in enumerate(candles):
        if c['ts'] >= ts:
            return i
    return None


def utc(y, mo, d, h, mi):
    import datetime
    return int(datetime.datetime(y, mo, d, h, mi, tzinfo=datetime.timezone.utc).timestamp())


def swing_pts(candles, lo, hi, vocab):
    """Swing points (bar_idx, price) of the requested kind inside [lo, hi]."""
    i0, i1 = idx_at(candles, lo), idx_at(candles, hi)
    pts = []
    if vocab == 'extrema':
        peaks, troughs = local_extremes(candles, 2)
        pts = [(i, candles[i]['h']) for i in peaks] + [(i, candles[i]['l']) for i in troughs]
    else:
        a = atr_at(candles, i1)
        sw = zigzag(candles, a * ZIGZAG_MULT)
        pts = [(i, p) for (t, i, p, _c) in sw]
    return sorted(p for p in pts if i0 <= p[0] <= i1), i0, i1


def report_window(candles, lo, hi, kind, label):
    """kind='peaks'|'troughs'. Prints fits + breaks for OLS/2pt/anchlast/l1."""
    i0, i1 = idx_at(candles, lo), idx_at(candles, hi)
    atr = atr_at(candles, i1)
    if kind == 'peaks':
        ext, _ = local_extremes(candles, 2)
        pts = [(i, candles[i]['h']) for i in ext if i0 <= i <= i1]
        zz = [s for s in zigzag(candles, atr * ZIGZAG_MULT) if s[0] == 'H' and i0 <= s[1] <= i1]
        zzpts = [(s[1], s[2]) for s in zz]
    else:
        _, ext = local_extremes(candles, 2)
        pts = [(i, candles[i]['l']) for i in ext if i0 <= i <= i1]
        zz = [s for s in zigzag(candles, atr * ZIGZAG_MULT) if s[0] == 'L' and i0 <= s[1] <= i1]
        zzpts = [(s[1], s[2]) for s in zz]
    print(f'\n=== {label}: {fmt_ts(lo)} -> {fmt_ts(hi)} UTC  kind={kind} ===')
    print(f'ATR15 at window end: {atr:.1f}  band(+/-0.25ATR)={0.25*atr:.1f}  buf(0.1ATR)={0.1*atr:.1f}')
    print(f'swings extrema: n={len(pts)}   swings zigzag: n={len(zzpts)}')
    for vocab, vp in (('extrema', pts), ('zigzag', zzpts)):
        if len(vp) < 2:
            print(f'  [{vocab}] <2 swings, skip')
            continue
        for method in ('ols', 'twopt', 'anchlast', 'l1'):
            a, b, t0 = fit_line(method, vp)
            r2 = float('nan')
            if method in ('ols',):
                xs = [(p[0] - t0) * 0.25 for p in vp]
                ys = [p[1] for p in vp]
                r2 = ols(xs, ys)[2]
            band = 0.25 * atr
            touches = count_touches(a, b, t0, vp, band)
            # break scan: from window start (and separately from 3rd swing onward)
            brk_i, side = find_break(a, b, t0, candles, i0, atr,
                                     side='above' if kind == 'peaks' else 'below')
            pre = 0
            if brk_i is not None:
                pre = sum(1 for (i, p) in vp if i < brk_i and abs(p - line_val(a, b, t0, i)) <= band)
            head = (f'  [{vocab:7s} {method:7s}] a={a:8.1f} b={b:+7.2f} pts/h r2={r2:5.3f} '
                    f'touches={touches} (pre-break={pre})')
            if brk_i is None:
                print(head + ' break=NONE')
            else:
                print(head + f' break={fmt_ts(candles[brk_i]["ts"])} side={side} '
                      f'close={candles[brk_i]["c"]:.0f} line={line_val(a,b,t0,brk_i):.0f}')
    return pts, zzpts, i0, i1, atr


def main():
    candles = load()
    print(f'bars: {len(candles)}  range: {fmt_ts(candles[0]["ts"])} -> {fmt_ts(candles[-1]["ts"])} UTC')

    # --- UTC-5 conversion check: CEO said 03:45 / 02:25 (UTC-5) => +5h ---
    winA_req = (utc(2026, 12, 7, 8, 45), utc(2026, 12, 9, 7, 25))    # converted
    winA_spec = (utc(2026, 12, 7, 3, 45), utc(2026, 12, 9, 2, 25))   # spec's labels
    winB_req = (winA_req[1], utc(2026, 12, 9, 16, 15))
    winB_spec = (winA_spec[1], utc(2026, 12, 9, 15, 45))

    report_window(candles, *winA_req, 'peaks', 'LINE A (requester/converted window)')
    report_window(candles, *winA_spec, 'peaks', 'LINE A (spec window, un-converted)')
    report_window(candles, *winB_req, 'troughs', 'LINE B (requester/converted window)')
    report_window(candles, *winB_spec, 'troughs', 'LINE B (spec window, un-converted)')


if __name__ == '__main__':
    main()
