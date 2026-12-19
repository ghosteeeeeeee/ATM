#!/usr/bin/env python3
"""signal_z_score_tier LONG block OOS — brain_auditor #404 2026-12-19.
14d decomposition: z=high LONG never-armed 27T -$2.68 7.4% WR / armed 18T +$0.86;
z=low LONG never 13T -$1.58 / armed 10T +$0.45. Hypothesis: mid-band z (not extreme)
is the chop-entry tier. Bars: net>0 AND fk%<20 AND n>=20 blocked AND split-halves same
sign, at 7d AND 14d AND 30d (all three must pass). Units pnl_usdt.
"""
import sys
from datetime import datetime, timezone
import psycopg2

def to_dt(x):
    if isinstance(x,str): x=datetime.fromisoformat(x.replace('Z','+00:00'))
    if x.tzinfo is None: x=x.replace(tzinfo=timezone.utc)
    return x

def load(days):
    c=psycopg2.connect(host="/var/run/postgresql",database="brain",user='postgres');cur=c.cursor()
    cur.execute("""SELECT id,token,signal,direction,pnl_usdt,pnl_pct,amount_usdt,leverage,
      open_time,close_time,signal_z_score_tier,trailing_activated,exit_reason
      FROM trades WHERE status='closed' AND close_time>NOW()-INTERVAL '%s days'
      AND direction='LONG' AND amount_usdt IS NOT NULL AND leverage>0"""%days)
    r=cur.fetchall();c.close();return r

def run(rows, tiers, label):
    blocked=fk=0;net=0.0;fkl=[];win_n=0
    for (tid,token,signal,direction,pnl_usdt,pnl_pct,amt,lev,ot,ct,tier,ta,xr) in rows:
        end_u=float(pnl_pct)/float(lev)
        if end_u>0: win_n+=1
        if (tier or '') not in tiers: continue
        blocked+=1
        ben=0.0-float(pnl_usdt); net+=ben
        if end_u>0:
            fk+=1; fkl.append((token,(signal or '')[:20],tier,round(ben,2),xr,'ARMED' if ta else 'never'))
    half=sorted(rows,key=lambda r:to_dt(r[8]))
    def hn(sub):
        n=0.0
        for r in sub:
            if (r[10] or '') in tiers: n+=0.0-float(r[4])
        return n
    h1,h2=hn(half[:len(half)//2]),hn(half[len(half)//2:])
    fkp=100.0*fk/max(win_n,1)
    bar=(net>0 and fkp<20 and blocked>=20 and (h1>0)==(h2>0))
    print(f"  {label}: blocked={blocked} net=${net:+.2f} fk={fk}/{win_n}={fkp:.1f}% halves ${h1:+.2f}/${h2:+.2f} -> {'PASS' if bar else 'FAIL'}")
    return dict(net=round(net,2),blocked=blocked,fk=fk,fkp=round(fkp,1),h=[round(h1,2),round(h2,2)],bar=bar,fkl=fkl)

if '--selfcheck' in sys.argv:
    assert load(7); print("selfcheck PASS"); sys.exit(0)

for tiers,label in [( {'high'}, 'block z=high' ),
                    ( {'low'}, 'block z=low' ),
                    ( {'high','low'}, 'block z=high+low' ),
                    ( {'neutral'}, 'block z=neutral' )]:
    print(f"=== {label} ===")
    allpass=True
    for days in (7,14,30):
        rows=load(days)
        r=run(rows,tiers,f"{days}d")
        allpass &= r['bar']
        if days==30 and label=='block z=high':
            print("    FK list (30d):")
            for f in sorted(r['fkl'],key=lambda x:-abs(x[3]))[:12]: print("     ",f)
    print(f"  ALL WINDOWS: {'PASS' if allpass else 'FAIL'}\n")
