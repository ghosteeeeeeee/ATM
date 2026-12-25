import sys; sys.path.insert(0,"/root/.hermes/scripts")
from _secrets import BRAIN_DB_DICT
import psycopg2, json, math
import numpy as np
from scipy import stats as ss

def load(since='2026-11-01'):
    conn=psycopg2.connect(**BRAIN_DB_DICT); cur=conn.cursor()
    cur.execute("""select open_time, close_time, pnl_usdt, fees, signal, direction, amount_usdt,
                          volatility_regime, regime, exit_reason, _signal_metadata, experiment, paper
                   from trades where open_time >= %s and status='closed' order by open_time""",(since,))
    rows=cur.fetchall(); conn.close()
    out=[]
    for r in rows:
        ot,ct,g,fees,sig,direc,amt,vr,reg,xr,meta,exp,paper = r
        if g is None: continue
        f = fees if isinstance(fees,dict) else (json.loads(fees) if isinstance(fees,str) and fees else {})
        ft = f.get('fee_total')
        if ft is None: continue
        m = meta if isinstance(meta,dict) else (json.loads(meta) if isinstance(meta,str) and meta else {})
        out.append(dict(ot=ot,ct=ct,gross=float(g),fee=float(ft),net=float(g)-float(ft),
                        sig=sig or '', direc=direc or '', amt=float(amt) if amt is not None else None,
                        vr=vr, reg=reg, xr=xr, meta=m, exp=exp, paper=paper))
    return out

def mean_ci(x, conf=0.95):
    x=np.asarray(x,float); n=len(x)
    m=x.mean(); se=x.std(ddof=1)/math.sqrt(n)
    tc=ss.t.ppf(1-(1-conf)/2, n-1)
    return m, m-tc*se, m+tc*se, se, n

def welch(a,b):
    a=np.asarray(a,float); b=np.asarray(b,float)
    t,p = ss.ttest_ind(a,b,equal_var=False)
    return t,p

def cohens_d(a,b):
    a=np.asarray(a,float); b=np.asarray(b,float)
    sp=math.sqrt(((len(a)-1)*a.var(ddof=1)+(len(b)-1)*b.var(ddof=1))/(len(a)+len(b)-2))
    return (a.mean()-b.mean())/sp if sp else float('nan')

def prop_z(x1,n1,x2,n2):
    p=(x1+x2)/(n1+n2); se=math.sqrt(p*(1-p)*(1/n1+1/n2))
    z=(x1/n1-x2/n2)/se if se else float('nan')
    return z, 2*(1-ss.norm.cdf(abs(z)))

def bh(ps):
    m=len(ps); order=np.argsort(ps); q=np.empty(m); prev=1.0
    for rank,idx in enumerate(order[::-1],1):
        k=m-rank+1
        prev=min(prev, ps[idx]*m/k); q[idx]=prev
    return q
