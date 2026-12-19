#!/usr/bin/env python3
"""BTC rollover-at-entry guard OOS — brain_auditor #404 2026-12-19.

Hypothesis (24h autopsy): LONG losers enter while BTC is already rolling over off
a local pump high (SEI/XPL rider 12-18 22:19: BTC -0.4% off its 22:00 top and
falling; SOL jup 19:32: entered 8m before local top, then -1.2%; CC 12-15: BTC
flat, CC bleeding). BTC_TIMING_GUARD covers pump-chain/pullback/open-skies/accel
ONLY — rider/jup/atr-trend have no BTC-momentum entry guard.

Guard under test (LONG only): block when BTC close change over the last N minutes
at open_time is below -X% (BTC already rolling over against the LONG).

Bars (registry convention): net>0 AND fk% of cohort winners <20 AND n>=20 blocked
AND split-halves same sign. Units: pnl_usdt vs pnl_usdt only.
"""
import sqlite3, sys, statistics
from datetime import datetime, timezone
import psycopg2

cdb = sqlite3.connect("file:/root/.hermes/data/candles.db?mode=ro", uri=True)

def to_dt(x):
    if isinstance(x, str):
        x = datetime.fromisoformat(x.replace("Z", "+00:00"))
    if x.tzinfo is None:
        x = x.replace(tzinfo=timezone.utc)
    return x

def btc_chg(open_time, mins):
    t = to_dt(open_time).timestamp()
    r1 = cdb.execute("SELECT close FROM candles_1m WHERE token='BTC' AND ts<=? ORDER BY ts DESC LIMIT 1", (int(t),)).fetchone()
    r0 = cdb.execute("SELECT close FROM candles_1m WHERE token='BTC' AND ts<=? ORDER BY ts DESC LIMIT 1", (int(t)-mins*60,)).fetchone()
    if not r1 or not r0: return None
    return (r1[0]-r0[0])/r0[0]*100.0

def load(days):
    conn = psycopg2.connect(host="/var/run/postgresql", database="brain", user="postgres")
    cur = conn.cursor()
    cur.execute("""
        SELECT id, token, signal, direction, open_time, close_time, pnl_usdt, amount_usdt,
               COALESCE(trailing_activated,false), exit_reason
        FROM trades WHERE status='closed' AND close_time > NOW() - INTERVAL '%s days'
          AND amount_usdt IS NOT NULL AND direction IS NOT NULL
    """ % days)
    rows = cur.fetchall(); conn.close()
    return rows

def evaluate(rows, mins, thr, label):
    blocked = fk = saved = 0
    net = 0.0
    winners_n = sum(1 for r in rows if float(r[6]) > 0)
    details = []
    for (tid, token, signal, direction, ot, ct, pnl, amt, ta, xr) in rows:
        d = (direction or '').upper()
        if d != 'LONG':
            continue
        ch = btc_chg(ot, mins)
        if ch is None or ch >= thr:
            continue
        blocked += 1
        benefit = 0.0 - float(pnl)   # blocked => $0
        net += benefit
        if float(pnl) > 0:
            fk += 1; kind = 'FK'
        else:
            saved += 1; kind = 'SAVE'
        details.append((token, (signal or '')[:20], f"btc{mins}m{ch:+.2f}%", f"pnl{float(pnl):+.2f}", kind, xr, 'ARMED' if ta else 'never'))
    # halves by open_time
    longs = sorted([r for r in rows if (r[3] or '').upper()=='LONG'], key=lambda r: to_dt(r[4]))
    def hnet(sub):
        n=0.0
        for (tid, token, signal, direction, ot, ct, pnl, amt, ta, xr) in sub:
            ch = btc_chg(ot, mins)
            if ch is None or ch >= thr: continue
            n += 0.0 - float(pnl)
        return n
    h1, h2 = hnet(longs[:len(longs)//2]), hnet(longs[len(longs)//2:])
    fk_pct = 100.0*fk/max(winners_n,1)
    bar = (net>0 and fk_pct<20 and blocked>=20 and (h1>0)==(h2>0))
    print(f"=== {label} ===")
    print(f"  blocked={blocked} (winners_FK={fk}, losers_saved={saved})  winners_in_cohort={winners_n}")
    print(f"  NET if blocked = ${net:+.2f} | fk_pct_of_winners={fk_pct:.1f}%")
    print(f"  halves: early ${h1:+.2f} / late ${h2:+.2f}")
    print(f"  BARS: {'PASS' if bar else 'FAIL'} (net>0={net>0}, fk<20={fk_pct<20}, n>=20={blocked>=20}, same-sign={(h1>0)==(h2>0)})")
    details.sort(key=lambda d: abs(float(d[3][3:])), reverse=True)
    for d in details[:10]: print("   ", d)
    if len(details)>10: print(f"    ... +{len(details)-10} more")
    print()
    return dict(label=label, blocked=blocked, fk=fk, net=round(net,2), fk_pct=round(fk_pct,1),
                halves=[round(h1,2), round(h2,2)], bar=bar)

def main():
    if '--selfcheck' in sys.argv:
        assert btc_chg('2026-12-19T12:15:00', 15) is not None
        print('selfcheck PASS'); return 0
    rows14 = load(14); rows30 = load(30)
    print(f"14d rows={len(rows14)}  30d rows={len(rows30)}\n")
    res=[]
    for mins, thr in [(15,-0.15),(15,-0.25),(30,-0.15),(30,-0.30),(60,-0.30)]:
        res.append(evaluate(rows14, mins, thr, f"14d BTC{mins}m < {thr}%"))
    print("SUMMARY (14d)")
    for r in res:
        print(f"  {r['label']}: blocked={r['blocked']} net=${r['net']:+.2f} fk={r['fk_pct']}% bars={'PASS' if r['bar'] else 'FAIL'}")
    # OOS check on 30d for the best 14d candidate
    print()
    best = max([r for r in res if r['blocked']>=10], key=lambda r: r['net'], default=None)
    if best:
        mins = int(best['label'].split('BTC')[1].split('m')[0]); thr = float(best['label'].split('< ')[1].rstrip('%'))
        evaluate(rows30, mins, thr, f"30d OOS BTC{mins}m < {thr}%")
    return 0

if __name__ == '__main__':
    sys.exit(main())
