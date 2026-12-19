#!/usr/bin/env python3
"""Window + decomposition for UNCOVERED-family LONG TAT (no existing TAT coverage).
brain_auditor #404 2026-12-19. varC = fire only when live_pnl < 0 at age>=T
(mirrors enforced bb-bounce/ai-trader+ variant-C). Units pnl_usdt."""
import sqlite3, sys
from datetime import datetime, timezone
import psycopg2
COV=('bb-squeeze','pump-chain','bb-bounce','ai-trader','jup_yolo','volume-buildup')
cdb=sqlite3.connect("file:/root/.hermes/data/candles.db?mode=ro",uri=True)
def to_dt(x):
    if isinstance(x,str): x=datetime.fromisoformat(x.replace('Z','+00:00'))
    if x.tzinfo is None: x=x.replace(tzinfo=timezone.utc)
    return x
def lp_at(token,entry,t,ot):
    r=cdb.execute("SELECT close FROM candles_1m WHERE token=? AND ts<=? ORDER BY ts DESC LIMIT 1",
                  (token,int(to_dt(ot).timestamp())+t*60)).fetchone()
    return None if r is None else (r[0]-float(entry))/float(entry)*100.0
def load(days):
    c=psycopg2.connect(host="/var/run/postgresql",database="brain",user='postgres');cur=c.cursor()
    cur.execute("""SELECT id,token,signal,direction,entry_price,pnl_usdt,pnl_pct,amount_usdt,leverage,
      open_time,close_time,exit_reason,trailing_activated FROM trades
      WHERE status='closed' AND close_time>NOW()-INTERVAL %s AND direction='LONG'
      AND amount_usdt IS NOT NULL AND leverage>0""",(f'{days} days',))
    r=[x for x in cur.fetchall() if not any(c_ in (x[2] or '').lower() for c_ in COV)]
    c.close();return r
def run(rows,T,mode,drop=None):
    fired=fk=0;net=0.0;per={};fkl=[];win_n=0
    for (tid,token,signal,direction,entry,pnl_usdt,pnl_pct,amt,lev,ot,ct,xr,ta) in rows:
        if drop and drop in (signal or ''): continue
        end_u=float(pnl_pct)/float(lev)
        if end_u>0: win_n+=1
        if (to_dt(ct)-to_dt(ot)).total_seconds()/60.0 < T: continue
        lp=lp_at(token,entry,T,ot)
        if lp is None: continue
        ok = (lp<0.0) if mode=='varC' else (lp<0.40)
        if not ok: continue
        fired+=1
        ben=float(amt)*(lp/100.0)-float(pnl_usdt); net+=ben
        sig=(signal or '').split(',')[0]
        per.setdefault(sig,[0,0.0]); per[sig][0]+=1; per[sig][1]+=ben
        if end_u>0:
            fk+=1; fkl.append((token,sig,round(ben,2),xr,'ARMED' if ta else 'never'))
    half=sorted([x for x in rows if not (drop and drop in (x[2] or ''))],key=lambda r:to_dt(r[9]))
    def hn(sub):
        n=0.0
        for (tid,token,signal,direction,entry,pnl_usdt,pnl_pct,amt,lev,ot,ct,xr,ta) in sub:
            if (to_dt(ct)-to_dt(ot)).total_seconds()/60.0<T: continue
            lp=lp_at(token,entry,T,ot)
            if lp is None: continue
            if not ((lp<0.0) if mode=='varC' else (lp<0.40)): continue
            n+=float(amt)*(lp/100.0)-float(pnl_usdt)
        return n
    h1,h2=hn(half[:len(half)//2]),hn(half[len(half)//2:])
    fkp=100.0*fk/max(win_n,1)
    bar=(net>0 and fkp<20 and fired>=20 and (h1>0)==(h2>0))
    return dict(fired=fired,fk=fk,net=round(net,2),fkp=round(fkp,1),h=[round(h1,2),round(h2,2)],
                bar=bar,per=per,fkl=fkl,win_n=win_n)
if '--selfcheck' in sys.argv:
    assert load(7); print('selfcheck PASS'); sys.exit(0)
for T,mode in [(60,'varC'),(75,'base'),(60,'base')]:
    print(f"=== T{T} {mode} ===")
    for days in (7,14,30):
        r=run(load(days),T,mode)
        print(f"  {days}d: fired={r['fired']} net=${r['net']:+.2f} fk={r['fk']}/{r['win_n']}={r['fkp']}% halves ${r['h'][0]:+.2f}/${r['h'][1]:+.2f} -> {'PASS' if r['bar'] else 'FAIL'}")
        if days==30:
            print("   per-signal:", {k:(v[0],round(v[1],2)) for k,v in sorted(r['per'].items(),key=lambda x:x[1][1])})
            print("   LOO:", {s: round(r['net']-r['per'][s][1],2) for s in r['per']})
            print("   FK:", sorted(r['fkl'],key=lambda x:-abs(x[2]))[:8])
    print()
