#!/usr/bin/env python3
"""Detail/decomposition for universal LONG TAT candidates (brain_auditor #404).
Windows 7/14/30d, per-signal split, leave-one-signal-out, fk list. Units pnl_usdt."""
import sqlite3, sys
from datetime import datetime, timezone
import psycopg2

ARM=0.40
cdb=sqlite3.connect("file:/root/.hermes/data/candles.db?mode=ro",uri=True)
def to_dt(x):
    if isinstance(x,str): x=datetime.fromisoformat(x.replace('Z','+00:00'))
    if x.tzinfo is None: x=x.replace(tzinfo=timezone.utc)
    return x
def lp_at(token,entry,t_min,ot):
    tgt=int(to_dt(ot).timestamp())+t_min*60
    r=cdb.execute("SELECT close FROM candles_1m WHERE token=? AND ts<=? ORDER BY ts DESC LIMIT 1",(token,tgt)).fetchone()
    if r is None: return None
    return (r[0]-float(entry))/float(entry)*100.0

def load(days):
    c=psycopg2.connect(host="/var/run/postgresql",database="brain",user='postgres');cur=c.cursor()
    cur.execute("""SELECT id,token,signal,direction,entry_price,pnl_usdt,pnl_pct,amount_usdt,leverage,
      open_time,close_time,exit_reason,trailing_activated FROM trades
      WHERE status='closed' AND close_time>NOW()-INTERVAL '%s days' AND direction='LONG'
      AND amount_usdt IS NOT NULL AND leverage>0"""%days)
    r=cur.fetchall();c.close();return r

def run(rows,T):
    fired=fk=0;net=0.0
    per={}; fkl=[]
    win_n=sum(1 for r in rows if float(r[6])/float(r[8])>0)
    for (tid,token,signal,direction,entry,pnl_usdt,pnl_pct,amt,lev,ot,ct,xr,ta) in rows:
        end_u=float(pnl_pct)/float(lev)
        hm=(to_dt(ct)-to_dt(ot)).total_seconds()/60.0
        if hm<T: continue
        lp=lp_at(token,entry,T,ot)
        if lp is None or not (lp<ARM): continue
        fired+=1
        cf=float(amt)*(lp/100.0); ben=cf-float(pnl_usdt); net+=ben
        sig=(signal or '').split(',')[0]
        d=per.setdefault(sig,[0,0.0]); d[0]+=1; d[1]+=ben
        if end_u>0:
            fk+=1; fkl.append((token,sig,round(ben,2),xr,round(end_u,2),'ARMED' if ta else 'never'))
        else:
            d=per.setdefault(sig,[0,0.0])
    return dict(fired=fired,fk=fk,net=round(net,2),win_n=win_n,
                fk_pct=round(100.0*fk/max(win_n,1),1),per=per,fkl=fkl)

for days in (7,14,30):
    rows=load(days)
    for T in (60,75,90):
        r=run(rows,T)
        print(f"{days}d T{T}: fired={r['fired']} net=${r['net']:+.2f} fk={r['fk']}/{r['win_n']}={r['fk_pct']}%")
        if days==30 and T==60:
            print("  per-signal (fired, net):")
            for s,(n,v) in sorted(r['per'].items(),key=lambda x:x[1][1]):
                print(f"    {s}: n={n} net=${v:+.2f}")
            print("  FK list:")
            for f in sorted(r['fkl'],key=lambda x:-abs(x[2])): print("   ",f)
            # leave-one-out
            print("  leave-one-out net:")
            for s in sorted({k for k in r['per']}):
                tot=r['net']-r['per'][s][1]
                print(f"    without {s}: ${tot:+.2f}")
    print()
