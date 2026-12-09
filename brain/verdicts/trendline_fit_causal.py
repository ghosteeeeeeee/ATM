#!/usr/bin/env python3
"""Part 4: CAUSAL per-method scan over the last 30 days.

At every 15m bar t: fit each method on the TRAILING 48h window's swings
(extremes trimmed 2 bars so every swing is confirmable at t — no future info).
Fire on a FRESH close-cross (prev close not beyond, this close beyond by
0.1*ATR) with the direction check. Dedupe: 24h skip after a fire per method+side.

Post-hoc gates evaluated on each recorded fire (reported separately):
  G1 = >=3 touches (swings within +-0.25*ATR of the line, before the break)
  G2 = survives the spec's wiggle (no close back through by >0.3*ATR within 4 bars)
Counterfactual: entry at break close; exits = +24h, next 1h structure, next 4h structure.
"""
import sys, sqlite3
from collections import defaultdict
sys.path.insert(0, '/root/.hermes/brain/verdicts')
from trendline_fit_audit import load, atr_at, zigzag, ols, fmt_ts, utc, DB
from trendline_fit_methods import fit, touchmax, touches

H48 = 48 * 4
SKIP = 24 * 4
METHODS = ('ols', 'twopt', 'anchlast', 'l1', 'touchmax')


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
    return None, None


def exit24(candles, i):
    target = candles[i]['ts'] + 24 * 3600
    for j in range(i, len(candles)):
        if candles[j]['ts'] >= target:
            return candles[j]['ts'], candles[j]['c']
    return None, None


def wiggle_survives(candles, brk, side, a, b, t0, atr):
    """True if no close back through the line by >0.3*ATR within 4 bars after brk."""
    for k in range(1, 5):
        i = brk + k
        if i >= len(candles):
            return True
        v = a + b * (i - t0) * 0.25
        c, ai = candles[i]['c'], atr_at(candles, i)
        if side == 'long' and c < v - 0.3 * ai:
            return False
        if side == 'short' and c > v + 0.3 * ai:
            return False
    return True


def main():
    candles = load()
    n = len(candles)
    # precompute all +/-2-bar extremes over the whole series
    all_pk, all_tr = [], []
    for i in range(2, n - 2):
        h = candles[i]['h']
        if all(h > candles[j]['h'] for j in (i-2, i-1, i+1, i+2)):
            all_pk.append(i)
        l = candles[i]['l']
        if all(l < candles[j]['l'] for j in (i-2, i-1, i+1, i+2)):
            all_tr.append(i)
    import bisect
    pk_at = lambda lo, hi: [i for i in all_pk[bisect.bisect_left(all_pk, lo):bisect.bisect_right(all_pk, hi)]]
    tr_at = lambda lo, hi: [i for i in all_tr[bisect.bisect_left(all_tr, lo):bisect.bisect_right(all_tr, hi)]]

    s0 = max(H48, next(i for i, c in enumerate(candles) if c['ts'] >= candles[-1]['ts'] - 30*86400))
    struct = structure_exits()
    fires = defaultdict(list)      # (method, side) -> list of fire dicts
    last_fire = defaultdict(lambda: -10**9)

    for t in range(s0, n):
        lo = t - H48 + 2
        hi = t - 2
        pk = pk_at(lo, hi)
        tr = tr_at(lo, hi)
        if len(pk) < 5 and len(tr) < 5:
            continue
        atr = atr_at(candles, t)
        buf = 0.1 * atr
        band = 0.25 * atr
        prev_ok = candles[t-1]['c']
        for side, sw_idx, field in (('long', pk, 'h'), ('short', tr, 'l')):
            if len(sw_idx) < 5:
                continue
            pts = [(i, candles[i][field]) for i in sw_idx]
            for m in METHODS:
                if t - last_fire[(m, side)] < SKIP:
                    continue
                if m == 'touchmax':
                    r = touchmax(pts, band, side=side)
                    if r is None:
                        continue
                    a, b, t0, _tc0 = r
                else:
                    a, b, t0 = fit(m, pts)
                if (side == 'long' and b >= 0) or (side == 'short' and b <= 0):
                    continue
                v = a + b * (t - t0) * 0.25
                vp = a + b * (t - 1 - t0) * 0.25
                if side == 'long':
                    fresh = candles[t]['c'] > v + buf and prev_ok <= vp + buf
                else:
                    fresh = candles[t]['c'] < v - buf and prev_ok >= vp - buf
                if not fresh:
                    continue
                tc = sum(1 for (i, p) in pts if i < t and abs(p - (a + b*(i-t0)*0.25)) <= band)
                surv = wiggle_survives(candles, t, side, a, b, t0, atr)
                entry = candles[t]['c']
                e24 = exit24(candles, t)
                s1 = exit_struct(candles[t]['ts'], side, struct, '1h')
                s4 = exit_struct(candles[t]['ts'], side, struct, '4h')
                def pnl(px):
                    if px is None:
                        return None
                    return (px - entry) if side == 'long' else (entry - px)
                fires[(m, side)].append(dict(
                    ts=candles[t]['ts'], entry=entry, touches=tc, survived=surv,
                    p24=pnl(e24[1]), p1h=pnl(s1[1]), p4h=pnl(s4[1])))
                last_fire[(m, side)] = t

    # ---- report ----
    print('=== CAUSAL scan, last 30 days, per method (fresh close-cross, direction-checked) ===')
    print(f'{"method":9s} {"side":>5s} {"fires":>5s} {"touch>=3":>8} {"survive":>8} {"both":>5}  '
          f'+24h both-gate: med/mean/win   1h both-gate: med/mean/win   4h both-gate')
    allf = defaultdict(list)
    for (m, side) in sorted(fires, key=lambda k: (METHODS.index(k[0]), k[1])):
        fl = fires[(m, side)]
        g_both = [f for f in fl if f['touches'] >= 3 and f['survived']]
        def stat(fs, key):
            v = [f[key] for f in fs if f[key] is not None]
            if not v:
                return 'n/a'
            v.sort()
            return f'{v[len(v)//2]:+.0f}/{sum(v)/len(v):+.0f}/{sum(1 for x in v if x>0)}/{len(v)}'
        print(f'{m:9s} {side:>5s} {len(fl):5d} {sum(1 for f in fl if f["touches"]>=3):8d} '
              f'{sum(1 for f in fl if f["survived"]):8d} {len(g_both):5d}  '
              f'{stat(g_both,"p24"):26s} {stat(g_both,"p1h"):26s} {stat(g_both,"p4h")}')
        for f in fl:
            allf[m].append(f)
    print('\n=== pooled (long+short) per method ===')
    print(f'{"method":9s} {"fires":>5s} {"g1>=3tch":>8} {"g2surv":>7} {"g1&g2":>6}  '
          f'+24h(all) med/mean/win   +24h(g1&g2) med/mean/win   1h(g1&g2)        4h(g1&g2)')
    for m in METHODS:
        fl = allf[m]
        if not fl:
            print(f'{m:9s}     0      -        -       -')
            continue
        g = [f for f in fl if f['touches'] >= 3 and f['survived']]
        def stat(fs, key):
            v = [f[key] for f in fs if f[key] is not None]
            if not v:
                return 'n/a'
            v.sort()
            return f'{v[len(v)//2]:+.0f}/{sum(v)/len(v):+.0f}/{sum(1 for x in v if x>0)}/{len(v)}'
        print(f'{m:9s} {len(fl):5d} {sum(1 for f in fl if f["touches"]>=3):8d} '
              f'{sum(1 for f in fl if f["survived"]):7d} {len(g):6d}  '
              f'{stat(fl,"p24"):24s} {stat(g,"p24"):24s} {stat(g,"p1h"):18s} {stat(g,"p4h")}')

    # detail: fires with >=3 touches (the chartist-valid ones)
    print('\n=== detail: fires with >=3 touches (chartist-valid) ===')
    print(f'{"method":9s} {"side":>5s} {"break":>17s} {"entry":>7s} {"tch":>3} {"surv":>4} '
          f'{"+24h":>7s} {"1h":>7s} {"4h":>7s}')
    for m in METHODS:
        for side in ('long', 'short'):
            for f in fires.get((m, side), []):
                if f['touches'] >= 3:
                    def s(x):
                        return f'{x:+.0f}' if x is not None else '-'
                    print(f'{m:9s} {side:>5s} {fmt_ts(f["ts"]):>17s} {f["entry"]:7.0f} {f["touches"]:3d} '
                          f'{"Y" if f["survived"] else "N":>4} {s(f["p24"]):>7s} {s(f["p1h"]):>7s} {s(f["p4h"]):>7s}')


if __name__ == '__main__':
    main()
