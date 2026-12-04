#!/usr/bin/env python3
"""Round-2 auditor replay: B2 ratchet + S1 anti-bounce gate over all trades
since 2026-11-24. Independent implementation - own numbers only."""
import json, sqlite3, sys
from datetime import datetime, timezone
sys.path.insert(0, '/root/.hermes/scripts')
from brain import get_db_connection

CAND = "file:/root/.hermes/data/candles.db?mode=ro"


def load_trades():
    conn = get_db_connection()
    cur = conn.cursor()
    cur.execute("""
        SELECT id, open_time, close_time, token, direction, signal, pnl_usdt, fees,
               mfe_pct, mae_pct, entry_price, exit_price, amount_usdt, exit_reason,
               extract(epoch from open_time) AS ots, extract(epoch from close_time) AS cts
        FROM trades WHERE open_time >= '2026-11-24' ORDER BY open_time""")
    cols = [d[0] for d in cur.description]
    out = [dict(zip(cols, r)) for r in cur.fetchall()]
    cur.close(); conn.close()
    for r in out:
        f = r['fees']; ft = 0.0
        if f:
            try: ft = float(json.loads(f).get('fee_total') or 0)
            except Exception: ft = 0.0
        r['fee'] = ft
        r['net'] = float(r['pnl_usdt']) - ft
        r['gross'] = float(r['pnl_usdt'])
        r['ots'] = float(r['ots']); r['cts'] = float(r['cts']) if r['cts'] else None
        r['hold_h'] = (r['cts'] - r['ots']) / 3600.0 if r['cts'] else 0
        for k in ('mfe_pct','mae_pct','entry_price','exit_price','amount_usdt'):
            r[k] = float(r[k]) if r[k] is not None else None
        r['cls'] = classify(r)
    return out


def classify(r):
    pnl = r['gross']; mfe = float(r['mfe_pct'] or 0); mae = float(r['mae_pct'] or 0); h = r['hold_h']
    if pnl > 0 and h >= 1 and mfe >= 0.75: return 'RIDE'
    if pnl <= 0 and mae >= 0.6 and mfe <= 0.8 * mae and h <= 4: return 'WICK'
    if pnl < 0 and mfe >= 0.75 and mfe > mae: return 'FADE-BACK'
    return 'SCRATCH'


def bars(tok, t0, t1):
    c = sqlite3.connect(CAND, uri=True)
    rows = c.execute(
        "SELECT ts,open,high,low,close FROM candles_1m WHERE token=? AND is_closed=1 "
        "AND ts>=? AND ts<? ORDER BY ts", (tok, int(t0) - 60, int(t1) + 60)).fetchall()
    c.close()
    return rows


def b2_sim(r, thr=1.5):
    """Ratchet-to-entry once favorable excursion >= thr%."""
    b = bars(r['token'], r['ots'], r['cts'])
    if not b: return None, 'no-candles'
    e = float(r['entry_price']); d = r['direction']
    armed = None; touch = None; same_bar_amb = False
    for i, (ts, o, hi, lo, cl) in enumerate(b):
        if d == 'SHORT':
            fav = (e - lo) / e * 100.0
            if armed is None and fav >= thr:
                armed = i
                if hi >= e: same_bar_amb = True
            elif armed is not None and hi >= e:
                touch = i; break
        else:
            fav = (hi - e) / e * 100.0
            if armed is None and fav >= thr:
                armed = i
                if lo <= e: same_bar_amb = True
            elif armed is not None and lo <= e:
                touch = i; break
    if armed is None:
        return r['gross'], 'no-arm'
    if touch is None and same_bar_amb:
        # arming bar itself already crossed back: ambiguous order within bar
        return r['gross'], 'amb-same-bar'
    if touch is None:
        return r['gross'], 'armed-never-touched'
    # converted: exit at entry -> gross 0, fees still paid
    return 0.0, 'ratcheted'


def ema(closes, n=300):
    k = 2.0 / (n + 1)
    e = closes[0]
    for x in closes[1:]:
        e = x * k + e * (1 - k)
    return e


def s1_gate(r, retr=1.0):
    """Anti-bounce gate at entry.
    SHORT blocked if: price already >=1.0% ABOVE the 60-min extreme LOW
                       AND 1m close > 1m EMA300.
    LONG (mirror) blocked if: price already >=1.0% BELOW the 60-min extreme HIGH
                       AND 1m close < 1m EMA300.
    Returns dict of the two components (closed-bar variant is primary)."""
    T = int(r['ots'])
    c = sqlite3.connect(CAND, uri=True)
    # closed bars strictly before entry (ts+60 <= T)
    hist = c.execute("SELECT ts,high,low,close FROM candles_1m WHERE token=? AND is_closed=1 "
                     "AND ts+60<=? AND ts>? ORDER BY ts",
                     (r['token'], T, T - 60 * 2100)).fetchall()
    win = [h for h in hist if h[0] > T - 3600]
    c.close()
    if len(hist) < 300 or not win:
        return None
    # EMA300 seeded over up to 2100 bars (>=7 warmup periods) to kill seed error
    closes = [h[3] for h in hist][-2000:]
    e300 = ema(closes, 300)
    last_close = closes[-1]
    px = float(r['entry_price'])
    if r['direction'] == 'SHORT':
        low60 = min(w[1 + 1] for w in win)          # low
        pct = (px - low60) / low60 * 100.0
        retraced = pct >= retr
        above = last_close > e300
        return dict(pct=pct, e300=e300, last_close=last_close, retraced=retraced,
                    ema_side='above', ema_cond=above,
                    blocked=retraced and above,
                    blocked_px=(retraced and px > e300))
    else:
        high60 = max(w[1] for w in win)             # high
        pct = (high60 - px) / high60 * 100.0
        retraced = pct >= retr
        below = last_close < e300
        return dict(pct=pct, e300=e300, last_close=last_close, retraced=retraced,
                    ema_side='below', ema_cond=below,
                    blocked=retraced and below,
                    blocked_px=(retraced and px < e300))


def main():
    trades = load_trades()
    print(f"n={len(trades)}")
    # ---------- B2 ----------
    print("\n=== B2 ratchet (MFE>=1.5% -> stop to entry) ===")
    from collections import defaultdict
    rows = []
    for r in trades:
        mfe = float(r['mfe_pct'] or 0)
        if mfe < 1.5:
            continue
        new_g, how = b2_sim(r)
        rows.append((r, new_g, how))
    print(f"trades with MFE>=1.5%: {len(rows)}")
    agg = defaultdict(lambda: [0, 0.0, 0.0])
    for r, ng, how in rows:
        agg[how][0] += 1; agg[how][1] += r['gross']; agg[how][2] += ng
    for k, v in sorted(agg.items()):
        print(f"  {k:22s} n={v[0]:3d} old={v[1]:+.2f} new={v[2]:+.2f} delta={v[2]-v[1]:+.2f}")
    tot_old = sum(r['gross'] for r, _, _ in rows)
    tot_new = sum(ng for _, ng, _ in rows)
    print(f"  MFE>=1.5 cohort: old {tot_old:+.2f} -> new {tot_new:+.2f} (delta {tot_new-tot_old:+.2f})")
    print("  -- affected trades --")
    for r, ng, how in rows:
        if how in ('ratcheted', 'amb-same-bar'):
            print(f"   {r['id']} {str(r['open_time'])[:16]} {r['token']:8s} {r['direction']:5s} "
                  f"{r['cls']:10s} mfe={float(r['mfe_pct']):5.2f} gross={r['gross']:+.2f} -> {ng:+.2f} "
                  f"({how}) exit={r['exit_reason']}")
    # full-book net effect (gross and net)
    full_old_g = sum(r['gross'] for r in trades); full_new_g = full_old_g + (tot_new - tot_old)
    full_old_n = sum(r['net'] for r in trades); full_new_n = full_old_n + (tot_new - tot_old)
    print(f"  BOOK gross {full_old_g:+.2f} -> {full_new_g:+.2f}")
    print(f"  BOOK net   {full_old_n:+.2f} -> {full_new_n:+.2f}")
    # ---------- S1 ----------
    print("\n=== S1 anti-bounce gate at entry ===")
    kills = defaultdict(lambda: [0, 0.0, 0.0])
    details = []
    missing = 0
    for r in trades:
        g = s1_gate(r)
        if g is None:
            missing += 1; continue
        r['g'] = g
        if g['blocked']:
            kills[r['cls']][0] += 1
            kills[r['cls']][1] += r['gross']
            kills[r['cls']][2] += r['net']
            details.append(r)
    print(f"no-history rows: {missing}")
    for k in ['RIDE', 'WICK', 'FADE-BACK', 'SCRATCH']:
        v = kills[k]; print(f"  killed {k:10s} n={v[0]:3d} gross={v[1]:+.2f} net={v[2]:+.2f}")
    tot_kill_n = sum(v[0] for v in kills.values()); tot_kill_g = sum(v[1] for v in kills.values())
    kept_g = full_old_g - tot_kill_g
    print(f"  total killed n={tot_kill_n} gross {tot_kill_g:+.2f}; book gross {full_old_g:+.2f} -> {kept_g:+.2f}")
    # by class x direction
    cd = defaultdict(int)
    for r in details: cd[(r['cls'], r['direction'])] += 1
    print("  kills by class x direction:", dict(cd))
    # px-variant sensitivity
    px_kill = sum(1 for r in trades if r.get('g') and r['g']['blocked_px'])
    print(f"  px-variant (EMA vs fill price) kills: {px_kill}")
    # the two named trades
    for tid in (17227, 17237, 17259):
        r = next((x for x in trades if x['id'] == tid), None)
        if r and r.get('g'):
            g = r['g']
            print(f"  #{tid} {r['direction']} pct_off_ext={g['pct']:+.2f}% close={g['last_close']:.1f} "
                  f"ema300={g['e300']:.1f} retraced={g['retraced']} ema_side={g['ema_side']} "
                  f"ema_cond={g['ema_cond']} -> BLOCKED={g['blocked']}")
    print("\n-- S1 killed trades --")
    for r in sorted(details, key=lambda x: x['cls']):
        g = r['g']
        print(f"   {r['id']} {str(r['open_time'])[:16]} {r['token']:8s} {r['direction']:5s} {r['cls']:10s} "
              f"gross={r['gross']:+.2f} pct_ext={g['pct']:+.2f} close={g['last_close']:.6g} ema={g['e300']:.6g}")
    # dump json for later
    with open('/tmp/round2_replay.json', 'w') as f:
        json.dump([{k: v for k, v in r.items() if k != 'g'} | ({'gate': r['g']} if r.get('g') else {})
                   for r in trades], f, default=str)


if __name__ == '__main__':
    main()
