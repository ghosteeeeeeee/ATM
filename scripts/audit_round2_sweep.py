#!/usr/bin/env python3
"""Round-2 auditor: parameter sweeps for B2 (ratchet thresholds) and S1
(anti-bounce window/threshold + long-side mirror variants). Own numbers."""
import json, sqlite3, sys
from collections import defaultdict
sys.path.insert(0, '/root/.hermes/scripts')
from audit_round2_replay import load_trades, bars, ema, CAND

trades = load_trades()


# ---------------- B2 threshold sweep ----------------
def b2(r, thr):
    b = bars(r['token'], r['ots'], r['cts'])
    if not b: return None, 'no-candles'
    e = r['entry_price']; d = r['direction']
    armed = touch = None; amb = False
    for i, (ts, o, hi, lo, cl) in enumerate(b):
        if d == 'SHORT':
            if armed is None and (e - lo) / e * 100 >= thr:
                armed = i
                if hi >= e: amb = True
            elif armed is not None and hi >= e:
                touch = i; break
        else:
            if armed is None and (hi - e) / e * 100 >= thr:
                armed = i
                if lo <= e: amb = True
            elif armed is not None and lo <= e:
                touch = i; break
    if armed is None: return r['gross'], 'no-arm'
    if touch is None and amb: return r['gross'], 'amb'
    if touch is None: return r['gross'], 'safe'
    return 0.0, 'ratcheted'


def main():
    print("=== B2 threshold sweep (MFE>=thr -> stop to entry) ===")
    print(f"{'thr%':>5} {'armed':>6} {'ratcheted':>9} {'safe':>5} {'delta$':>8}  book gross")
    book0 = sum(r['gross'] for r in trades)
    for thr in (1.5, 1.75, 2.0, 2.5, 3.0, 4.0, 5.0):
        conv = []; armed_n = safe_n = 0
        for r in trades:
            if float(r['mfe_pct'] or 0) < thr: continue
            ng, how = b2(r, thr)
            if how == 'no-arm': continue
            armed_n += 1
            if how == 'ratcheted': conv.append(r)
            elif how == 'safe': safe_n += 1
        delta = sum(0.0 - r['gross'] for r in conv)
        ids = ','.join(str(r['id']) for r in conv)
        print(f"{thr:5.2f} {armed_n:6d} {len(conv):9d} {safe_n:5d} {delta:+8.2f}  {book0+delta:+.2f}   [{ids}]")

    print("\n-- B2 detail at 1.5 (the plan's threshold) --")
    for r in trades:
        if float(r['mfe_pct'] or 0) < 1.5: continue
        ng, how = b2(r, 1.5)
        print(f"  {r['id']} {r['token']:8s} {r['direction']:5s} {r['cls']:10s} mfe={float(r['mfe_pct']):5.2f} "
              f"gross={r['gross']:+.2f} -> {ng:+.2f} {how}")


    # ---------------- S1 components ----------------
    def components(r, win_min):
        T = int(r['ots'])
        c = sqlite3.connect(CAND, uri=True)
        hist = c.execute("SELECT ts,high,low,close FROM candles_1m WHERE token=? AND is_closed=1 "
                         "AND ts+60<=? AND ts>? ORDER BY ts", (r['token'], T, T - 60 * 2100)).fetchall()
        c.close()
        if len(hist) < 300: return None
        closes = [h[3] for h in hist][-2000:]
        e300 = ema(closes, 300)
        win = [h for h in hist if h[0] > T - win_min * 60]
        if not win: return None
        px = r['entry_price']
        if r['direction'] == 'SHORT':
            ext = min(w[2] for w in win)                 # extreme LOW
            pct = (px - ext) / ext * 100.0
            ema_cond = closes[-1] > e300                 # close above EMA
            side_up = True
        else:
            ext = max(w[1] for w in win)                 # extreme HIGH
            pct = (ext - px) / ext * 100.0
            ema_cond = closes[-1] < e300                 # close below EMA
            side_up = False
        # alternative LONG mirror ("chase" variant): bounce >= thr off the LOW with close above EMA
        if side_up:
            ext2 = min(w[2] for w in win)
            pct_chase = (px - ext2) / ext2 * 100.0
            chase_cond = closes[-1] > e300
        else:
            ext2 = max(w[1] for w in win)
            pct_chase = (ext2 - px) / ext2 * 100.0
            chase_cond = closes[-1] < e300
        return dict(pct=pct, ema_cond=ema_cond, e300=e300, close=closes[-1],
                    pct_chase=pct_chase, chase_cond=chase_cond)


    print("\n=== S1 sweep: window x threshold (literal mirror for LONG) ===")
    print(f"{'win':>4} {'thr':>5} {'17237':>6} {'17227':>6} | kills: RIDE L/S  WICK L/S  SCR L/S | killed$  book gross  long kills$ short kills$")
    for win in (60, 120, 180, 240):
        for thr in (0.5, 0.75, 1.0, 1.5, 2.0):
            k = defaultdict(int); kg = defaultdict(float)
            key37 = key27 = '?'
            for r in trades:
                cc = components(r, win)
                if cc is None: continue
                blocked = cc['pct'] >= thr and cc['ema_cond']
                if r['id'] == 17237: key37 = 'KILL' if blocked else 'pass'
                if r['id'] == 17227: key27 = 'KILL' if blocked else 'pass'
                if blocked:
                    k[(r['cls'], r['direction'])] += 1
                    kg[r['direction']] += r['gross']
            tot_g = sum(kg.values())
            rl, rs = k[('RIDE', 'LONG')], k[('RIDE', 'SHORT')]
            wl, ws = k[('WICK', 'LONG')], k[('WICK', 'SHORT')]
            cl, cs = k[('SCRATCH', 'LONG')], k[('SCRATCH', 'SHORT')]
            print(f"{win:4d} {thr:5.2f} {key37:>6} {key27:>6} | RIDE {rl}/{rs}  WICK {wl}/{ws}  SCR {cl}/{cs} "
                  f"| {tot_g:+7.2f}  {book0-tot_g:+8.2f}   long {kg['LONG']:+.2f} short {kg['SHORT']:+.2f}")


    print("\n=== S1 long-side variants (60min window) ===")
    for variant in ('literal-mirror (pct off HIGH & close<EMA)', 'chase (pct off LOW & close>EMA)'):
        for thr in (0.5, 1.0, 1.5):
            k = defaultdict(int); kg = 0.0; lst = []
            for r in trades:
                if r['direction'] != 'LONG': continue
                cc = components(r, 60)
                if cc is None: continue
                if variant.startswith('literal'):
                    blocked = cc['pct'] >= thr and cc['ema_cond']
                else:
                    blocked = cc['pct_chase'] >= thr and cc['chase_cond']
                if blocked:
                    k[r['cls']] += 1; kg += r['gross']; lst.append(r['id'])
            print(f"  {variant:40s} thr={thr:4.2f} kills RIDE={k['RIDE']} WICK={k['WICK']} SCRATCH={k['SCRATCH']} "
                  f"FADE={k['FADE-BACK']} gross={kg:+.2f} -> book {book0-kg:+.2f}")


    print("\n=== EMA-alignment-only candidates (no retrace condition) ===")
    for name, side in (('SHORT: block if 1m close>EMA300', 'SHORT'), ('LONG: block if 1m close<EMA300', 'LONG')):
        k = defaultdict(int); kg = 0.0
        for r in trades:
            if r['direction'] != side: continue
            cc = components(r, 60)
            if cc is None: continue
            if cc['ema_cond']:
                k[r['cls']] += 1; kg += r['gross']
        print(f"  {name:34s} kills RIDE={k['RIDE']} WICK={k['WICK']} SCRATCH={k['SCRATCH']} FADE={k['FADE-BACK']} "
              f"gross={kg:+.2f} -> book {book0-kg:+.2f}")

    print("\n=== SHORT-side S1 only (as literally specified for shorts, 60min/1.0%) ===")
    k = defaultdict(int); kg = 0.0; lst = []
    for r in trades:
        if r['direction'] != 'SHORT': continue
        cc = components(r, 60)
        if cc and cc['pct'] >= 1.0 and cc['ema_cond']:
            k[r['cls']] += 1; kg += r['gross']; lst.append((r['id'], r['cls'], r['gross']))
    print(f"  kills {dict(k)} gross={kg:+.2f} -> book {book0-kg:+.2f}")
    print("  ids:", lst)


if __name__ == "__main__":
    main()
