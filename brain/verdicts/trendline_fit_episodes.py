#!/usr/bin/env python3
"""Part 3: 4-6 historical peak/bottom line episodes in the last 30 days.

Episode selection (stated up front to expose selection bias):
- Rule A (trigger='ols'): trailing 48h window, >=5 +/-2-bar peaks, OLS slope<0,
  FRESH close-above (close crossed above line+0.1*ATR at this bar, wasn't above
  at prev bar). Bottom-line variant: >=5 troughs, slope>0, fresh close-below.
- Rule B (trigger='twopt'): same window, >=4 peaks, first two peaks descending,
  >=1 touch within 0.25*ATR before the fresh close-above.
Episodes within 24h of a previous one are skipped (dedupe), first trigger wins.
=> Selection favors whichever rule fires first; both rules are reported.

For each episode window (48h ending at the trigger break) all 5 methods are fit
and evaluated with the SAME conventions as line A: S-cross (first below->above
close cross in window) and S-last (first close-above after the last swing).
Counterfactual: entry at break close; exits = +24h close, next 1h structure
(zigzag 0.6xATR confirm), next 4h structure.
"""
import sys, sqlite3
sys.path.insert(0, '/root/.hermes/brain/verdicts')
from trendline_fit_audit import (load, atr_at, zigzag, ols, fmt_ts, idx_at, utc, DB)
from trendline_fit_methods import (slice_extremes, fit, scan_cross, scan_last,
                                   touches, pierces, touchmax, zigzag_pts, win_idx)

H48 = 48 * 4          # bars in 48h of 15m
STEP_SKIP = 24 * 4    # 24h dedupe


def structure_exits():
    out = {}
    for tf in ('1h', '4h'):
        conn = sqlite3.connect(DB, uri=True)
        rows = conn.execute(f"SELECT ts, high, low, close FROM candles_{tf} "
                            "WHERE token='BTC' AND is_closed=1 ORDER BY ts").fetchall()
        conn.close()
        c = [{'ts': r[0], 'h': r[1], 'l': r[2], 'c': r[3]} for r in rows]
        trs = [0.0]
        for i in range(1, len(c)):
            trs.append(max(c[i]['h'] - c[i]['l'],
                           abs(c[i]['h'] - c[i-1]['c']), abs(c[i]['l'] - c[i-1]['c'])))
        atr = sum(trs[-14:]) / 14
        out[tf] = (c, zigzag(c, atr * 0.6))
    return out


def exit_struct(entry_ts, side, struct, tf):
    c, sw = struct[tf]
    want = 'H' if side == 'long' else 'L'
    for (t, i, p, conf) in sw:
        if t == want and c[conf]['ts'] > entry_ts:
            return c[conf]['ts'], c[conf]['c']
    return None


def exit_plus24h(candles, entry_i):
    target = candles[entry_i]['ts'] + 24 * 3600
    for i in range(entry_i, len(candles)):
        if candles[i]['ts'] >= target:
            return candles[i]['ts'], candles[i]['c']
    return None, None


def detect(candles, all_peaks, all_troughs):
    """Return list of episodes: dict(trigger, side, break_i, i0, i1)."""
    eps = []
    last_end = -10**9
    n = len(candles)
    for t in range(H48, n):
        if t - last_end < STEP_SKIP:
            continue
        i0 = t - H48
        # trim 2 bars each side for slice-confirm semantics
        pk = [i for i in all_peaks if i0 + 2 <= i <= t - 2]
        tr = [i for i in all_troughs if i0 + 2 <= i <= t - 2]
        atr = atr_at(candles, t)
        # --- rule A: OLS peak line ---
        if len(pk) >= 5:
            xs = [(i - pk[0]) * 0.25 for i in pk]
            ys = [candles[i]['h'] for i in pk]
            a, b, r2 = ols(xs, ys)
            if b < 0:
                v = a + b * (t - pk[0]) * 0.25
                vp = a + b * (t - 1 - pk[0]) * 0.25
                if candles[t]['c'] > v + 0.1 * atr and candles[t-1]['c'] <= vp + 0.1 * atr_at(candles, t-1):
                    eps.append(dict(trigger='ols', side='long', break_i=t, i0=i0, i1=t))
                    last_end = t
                    continue
        # --- rule B: two-point peak line ---
        if len(pk) >= 4:
            xs = [(i - pk[0]) * 0.25 for i in pk]
            ys = [candles[i]['h'] for i in pk]
            if ys[1] < ys[0]:
                b = (ys[1] - ys[0]) / (xs[1] - xs[0])
                a = ys[0]
                t0 = pk[0]
                band = 0.25 * atr
                prior_touch = any(
                    i < t and abs(candles[i]['h'] - (a + b * (i - t0) * 0.25)) <= band
                    for i in pk[2:])
                if prior_touch:
                    v = a + b * (t - t0) * 0.25
                    vp = a + b * (t - 1 - t0) * 0.25
                    if (candles[t]['c'] > v + 0.1 * atr and
                            candles[t-1]['c'] <= vp + 0.1 * atr_at(candles, t-1) and
                            pk[1] < t):
                        eps.append(dict(trigger='twopt', side='long', break_i=t, i0=i0, i1=t))
                        last_end = t
                        continue
        # --- rule A-bottom: OLS trough line ---
        if len(tr) >= 5:
            xs = [(i - tr[0]) * 0.25 for i in tr]
            ys = [candles[i]['l'] for i in tr]
            a, b, r2 = ols(xs, ys)
            if b > 0:
                v = a + b * (t - tr[0]) * 0.25
                vp = a + b * (t - 1 - tr[0]) * 0.25
                if candles[t]['c'] < v - 0.1 * atr and candles[t-1]['c'] >= vp - 0.1 * atr_at(candles, t-1):
                    eps.append(dict(trigger='ols', side='short', break_i=t, i0=i0, i1=t))
                    last_end = t
                    continue
    return eps


def main():
    candles = load()
    # peaks/troughs over full series (slice semantics handled per window)
    n = len(candles)
    all_pk, all_tr = [], []
    for i in range(2, n - 2):
        h = candles[i]['h']
        if all(h > candles[j]['h'] for j in (i-2, i-1, i+1, i+2)):
            all_pk.append(i)
        l = candles[i]['l']
        if all(l < candles[j]['l'] for j in (i-2, i-1, i+1, i+2)):
            all_tr.append(i)

    start_30d = candles[-1]['ts'] - 30 * 86400
    s0 = idx_at(candles, start_30d)
    # restrict detection to last 30 days (window fully inside)
    all_pk30 = [i for i in all_pk if i >= s0]
    all_tr30 = [i for i in all_tr if i >= s0]
    # run detection on the sub-series for speed/equivalence
    sub = candles[s0:]
    # map indices: detection on sub, then offset
    nsub = len(sub)
    spk = [i - s0 for i in all_pk30]
    str_ = [i - s0 for i in all_tr30]
    # need atr_at to work on sub (it does, generic)
    eps = detect(sub, spk, str_)
    print(f'last-30d detection: {len(eps)} episodes (before manual cap)')
    for e in eps:
        b = sub[e['break_i']]
        print(f"  trigger={e['trigger']:6s} side={e['side']:5s} break={fmt_ts(b['ts'])} close={b['c']:.0f} "
              f"window {fmt_ts(sub[e['i0']]['ts'])} -> {fmt_ts(b['ts'])}")

    struct = structure_exits()
    print('\n=== per-method episode table (window = 48h ending at trigger break) ===')
    hdr = (f'{"ep":>2s} {"trigger":>7s} {"side":>5s} {"break":>16s} {"method":>9s} '
           f'{"S-cross":>16s} {"pre":>3s} {"S-last":>16s} {"tch":>3s} {"pierce":>6s} '
           f'{"entry":>7s} {"+24h":>7s} {"1hstruct":>7s} {"4hstruct":>7s}')
    print(hdr)
    results = []
    for e in eps:
        bi = e['break_i']
        i0 = e['i0']
        i1 = bi
        atr = atr_at(sub, i1)
        band, buf = 0.25 * atr, 0.1 * atr
        side = e['side']
        kind = 'peaks' if side == 'long' else 'troughs'
        # swings: slice semantics inside [i0, i1]
        pk, tr = slice_extremes(sub, i0, i1)
        vp = [(i, sub[i]['h']) for i in pk] if kind == 'peaks' else [(i, sub[i]['l']) for i in tr]
        if len(vp) < 4:
            print(f'  ep: only {len(vp)} swings, skip')
            continue
        dirside = 'above' if side == 'long' else 'below'
        methods = ['ols', 'twopt', 'anchlast', 'l1']
        ep_rows = []
        for m in methods:
            a, b, t0 = fit(m, vp)
            # direction check: peak lines must descend, trough lines ascend
            if (side == 'long' and b >= 0) or (side == 'short' and b <= 0):
                ep_rows.append((m, None, None, None, None, None, None, None, None, None))
                continue
            tc = touches(vp, a, b, t0, band)
            pi = pierces(vp, a, b, t0, band)
            bc = scan_cross(a, b, t0, sub, i0, i1, dirside, atr)
            bl = scan_last(a, b, t0, sub, vp[-1][0] + 1, i1, dirside, atr)
            pre_c = (sum(1 for (i, p) in vp if i < bc and abs(p - (a + b*(i-t0)*0.25)) <= band)
                     if bc is not None else None)
            pre_l = (sum(1 for (i, p) in vp if i < bl and abs(p - (a + b*(i-t0)*0.25)) <= band)
                     if bl is not None else None)
            ep_rows.append((m, bc, pre_c, bl, pre_l, tc, pi, a, b, t0))
        # touchmax for both directions
        r = touchmax(vp, band, side=side)
        if r:
            a, b, t0, tcm = r
            bc = scan_cross(a, b, t0, sub, i0, i1, dirside, atr)
            bl = scan_last(a, b, t0, sub, vp[-1][0] + 1, i1, dirside, atr)
            pre_c = (sum(1 for (i, p) in vp if i < bc and abs(p - (a + b*(i-t0)*0.25)) <= band)
                     if bc is not None else None)
            pre_l = (sum(1 for (i, p) in vp if i < bl and abs(p - (a + b*(i-t0)*0.25)) <= band)
                     if bl is not None else None)
            ep_rows.append(('touchmax', bc, pre_c, bl, pre_l, tcm, 0, a, b, t0))
        else:
            ep_rows.append(('touchmax', None, None, None, None, None, None, None, None, None))
        # counterfactual on S-cross break
        for row in ep_rows:
            (m, bc, pre_c, bl, pre_l, tc, pi, a, b, t0) = row
            if bc is None:
                print(f'  {"":>2s} {e["trigger"]:>7s} {side:>5s} {fmt_ts(sub[bi]["ts"]):>16s} {m:>9s} '
                      f'{"NONE":>16s} {"-":>3s} '
                      f'{fmt_ts(sub[bl]["ts"]) if bl is not None else "NONE":>16s} '
                      f'{str(tc if tc is not None else "-"):>3} {str(pi if pi is not None else "-"):>6s} '
                      f'{"-":>7s} {"-":>7s} {"-":>7s} {"-":>7s}')
                continue
            entry = sub[bc]['c']
            e24 = exit_plus24h(sub, bc)
            s1 = exit_struct(sub[bc]['ts'], side, struct, '1h')
            s4 = exit_struct(sub[bc]['ts'], side, struct, '4h')
            def pnl(px):
                if px is None:
                    return '-'
                d = px - entry if side == 'long' else entry - px
                return f'{d:+.0f}'
            print(f'  {"":>2s} {e["trigger"]:>7s} {side:>5s} {fmt_ts(sub[bi]["ts"]):>16s} {m:>9s} '
                  f'{fmt_ts(sub[bc]["ts"]):>16s} {pre_c if pre_c is not None else "-":>3} '
                  f'{fmt_ts(sub[bl]["ts"]) if bl is not None else "NONE":>16s} '
                  f'{tc:>3} {pi:>6} {entry:>7.0f} {pnl(e24[1]):>7s} {pnl(s1[1]) if s1 else "-":>7s} '
                  f'{pnl(s4[1]) if s4 else "-":>7s}')
            results.append((e['trigger'], side, m, bc, entry,
                            (e24[1]-entry if side=='long' else entry-e24[1]) if e24[1] else None,
                            ((s1[1]-entry) if side=='long' else (entry-s1[1])) if s1 else None,
                            ((s4[1]-entry) if side=='long' else (entry-s4[1])) if s4 else None))
    # summary by method
    print('\n=== summary by method (S-cross breaks; pnl in pts) ===')
    from collections import defaultdict
    agg = defaultdict(lambda: {'n': 0, 'p24': [], 'p1h': [], 'p4h': []})
    for (trig, side, m, bc, entry, p24, p1h, p4h) in results:
        agg[m]['n'] += 1
        if p24 is not None: agg[m]['p24'].append(p24)
        if p1h is not None: agg[m]['p1h'].append(p1h)
        if p4h is not None: agg[m]['p4h'].append(p4h)
    def stat(v):
        if not v: return 'n/a'
        return f'med {sorted(v)[len(v)//2]:+.0f} mean {sum(v)/len(v):+.0f} win {sum(1 for x in v if x>0)}/{len(v)}'
    for m in ('ols', 'twopt', 'anchlast', 'l1', 'touchmax'):
        d = agg[m]
        print(f'  {m:9s} breaks={d["n"]:2d}  +24h: {stat(d["p24"]):40s}  1h: {stat(d["p1h"]):40s}  4h: {stat(d["p4h"])}')


if __name__ == '__main__':
    main()
