import sys; sys.path.insert(0,"/root/.hermes/scripts")
from _secrets import BRAIN_DB_DICT
import psycopg2, json, math, statistics as st

conn = psycopg2.connect(**BRAIN_DB_DICT)
cur = conn.cursor()
cur.execute("""
select open_time, pnl_usdt, fees, signal, direction, status, paper, experiment, close_time
from trades
where open_time >= '2026-10-25' and status='closed'
order by open_time
""")
rows = cur.fetchall()
print("total rows since 10-25:", len(rows))

def parse(r):
    open_t, gross, fees, sig, direc, status, paper, exp, close_t = r
    f = {}
    if isinstance(fees, str): fees = json.loads(fees)
    if isinstance(fees, dict): f = fees
    fee_total = f.get('fee_total')
    net = f.get('net_pnl')
    return dict(open_t=open_t, gross=gross, fee=fee_total, net=net, sig=sig, direc=direc, paper=paper, exp=exp, close_t=close_t)

D = [parse(r) for r in rows]

def w(t): return t.strftime('%Y-%m-%d')
# baseline verify: since 11-19
b = [d for d in D if d['open_t'].strftime('%Y-%m-%d') >= '2026-11-19']
print("n since 11-19:", len(b))
gross = sum(d['gross'] for d in b)
fees = sum(d['fee'] for d in b if d['fee'] is not None)
nets = [d['net'] for d in b if d['net'] is not None]
print("gross:", round(gross,4), "fees:", round(fees,4), "net(sum):", round(sum(nets),4), "net n:", len(nets))
print("net/trade:", round(sum(nets)/len(nets),5))
wins = [x for x in nets if x>0]; loss=[x for x in nets if x<0]
print("WR:", round(100*len(wins)/len(nets),2), "nwin", len(wins), "nloss", len(loss))
print("avg win", round(st.mean(wins),4), "avg loss", round(st.mean(loss),4), "payoff", round(abs(st.mean(wins)/st.mean(loss)),4))
# last 14d / 7d by open_time
for days,label in ((14,'14d'),(7,'7d')):
    cut = '2026-12-%02d' % (25-days)
    sub=[d for d in D if d['open_t'].strftime('%Y-%m-%d') >= cut]
    ns=[d['net'] for d in sub if d['net'] is not None]
    print(label, "n", len(ns), "net", round(sum(ns),4), "per", round(sum(ns)/len(ns),5))
