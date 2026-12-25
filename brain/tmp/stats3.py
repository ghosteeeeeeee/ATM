import sys; sys.path.insert(0,"/root/.hermes/scripts")
from _secrets import BRAIN_DB_DICT
import psycopg2, json, statistics as st
conn=psycopg2.connect(**BRAIN_DB_DICT); cur=conn.cursor()
cur.execute("select open_time, close_time, pnl_usdt, fees from trades where close_time >= '2026-11-19' order by close_time")
rows=cur.fetchall()
defs={}
def acc(name, vals):
    vals=[v for v in vals if v is not None]
    w=[x for x in vals if x>0]; l=[x for x in vals if x<0]
    if not w or not l: print(name,"degenerate"); return
    print(f"{name}: n={len(vals)} net={sum(vals):.4f} per={sum(vals)/len(vals):.5f} WR={100*len(w)/len(vals):.2f}% payoff={abs(st.mean(w)/st.mean(l)):.3f} aw={st.mean(w):.4f} al={st.mean(l):.4f}")

g=[];jn=[];gf=[]
for r in rows:
    f=r[3]
    if isinstance(f,str): f=json.loads(f)
    if not isinstance(f,dict): f={}
    g.append(float(r[2]) if r[2] is not None else None)
    jn.append(f.get('net_pnl'))
    ft=f.get('fee_total')
    gf.append((float(r[2])-ft) if (r[2] is not None and ft is not None) else None)
acc("pnl_usdt(gross)", g)
acc("json net_pnl", jn)
acc("gross-fee_total", gf)
# also open_time anchor
cur.execute("select open_time, pnl_usdt, fees from trades where open_time >= '2026-11-19' order by open_time")
rows=cur.fetchall()
g=[];jn=[];gf=[]
for r in rows:
    f=r[2]
    if isinstance(f,str): f=json.loads(f)
    if not isinstance(f,dict): f={}
    g.append(float(r[1]) if r[1] is not None else None)
    jn.append(f.get('net_pnl'))
    ft=f.get('fee_total')
    gf.append((float(r[1])-ft) if (r[1] is not None and ft is not None) else None)
print("-- open_time anchor --")
acc("pnl_usdt(gross)", g); acc("json net_pnl", jn); acc("gross-fee_total", gf)
# fee component of json net
cur.execute("select fees from trades where open_time >= '2026-11-19'")
tot={'entry_fee':0,'exit_fee':0,'fee_total':0,'net_pnl':0}; n=0
for (fs,) in cur.fetchall():
    f=fs if isinstance(fs,dict) else (json.loads(fs) if isinstance(fs,str) else {})
    for k in tot:
        if k in f and f[k] is not None: tot[k]+=f[k]; 
    n+=1
print("fees json totals:", {k:round(v,4) for k,v in tot.items()}, "n",n)
