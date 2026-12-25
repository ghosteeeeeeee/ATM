import sys; sys.path.insert(0,"/root/.hermes/scripts")
from _secrets import BRAIN_DB_DICT
import psycopg2, json, statistics as st
conn=psycopg2.connect(**BRAIN_DB_DICT); cur=conn.cursor()

def fetch(where, params=()):
    cur.execute(f"select open_time, close_time, pnl_usdt, fees, status, paper from trades where {where} order by open_time", params)
    return cur.fetchall()

def summ(rows, label):
    rows=[(r[0],r[1],float(r[2]) if r[2] is not None else None,r[3],r[4],r[5]) for r in rows]
    out=[]
    for anchor in ('open','close'):
        pass
    gross=[r[2] for r in rows if r[2] is not None]
    fees=[]
    net=[]
    for r in rows:
        f=r[3]
        if isinstance(f,str): f=json.loads(f)
        if not isinstance(f,dict): f={}
        ft=f.get('fee_total')
        if ft is not None: fees.append(ft)
        np_=f.get('net_pnl')
        if np_ is not None: net.append(np_)
    print(f"--- {label}: n={len(rows)}")
    print(f"  gross={sum(gross):.4f} fees_sum={sum(fees):.4f} (n={len(fees)}) gross-fees={sum(gross)-sum(fees):.4f}")
    print(f"  json_net sum={sum(net):.4f} n={len(net)}")
    if net:
        w=[x for x in net if x>0]; l=[x for x in net if x<0]
        if l and w: print(f"  WR(net)={100*len(w)/len(net):.1f}% payoff={abs(st.mean(w)/st.mean(l)):.3f} aw={st.mean(w):.4f} al={st.mean(l):.4f}")
    g=[x for x in gross if x>0]; gl=[x for x in gross if x<0]
    if g and gl: print(f"  WR(gross)={100*len(g)/len(gross):.1f}% payoff={abs(st.mean(g)/st.mean(gl)):.3f} aw={st.mean(g):.4f} al={st.mean(gl):.4f}")

# variants
summ(fetch("open_time >= '2026-11-19'"), "open>=11-19 all status")
summ(fetch("open_time >= '2026-11-19' and status='closed'"), "open>=11-19 closed")
summ(fetch("close_time >= '2026-11-19' and status='closed'"), "close>=11-19 closed")
summ(fetch("open_time >= '2026-11-19 00:00:00' and paper is not true"), "open>=11-19 not paper")
