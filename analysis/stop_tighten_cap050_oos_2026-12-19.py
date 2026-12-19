#!/usr/bin/env python3
"""Candle OOS for STOP_TIGHTEN_MAX_PRICE_PCT 0.75 -> 0.50 (CAP050 shadow adjudication).

brain_auditor #404, 2026-12-19. Shadow [STOP-TIGHTEN-CAP050-SHADOW] has been
log-only since the 2026-11-08 CEO consult (payoff-fix item 4). Pipeline.log
rotation starts 2026-12-12 -> 22 DISTINCT in-scope trades observed (n>=20 bar).

Mechanics (same as analysis/tat_*_candle_oos): end_u = pnl_pct/lev (unleveraged);
pnl_usdt = amount_usdt * end_u/100; cf exit = amount_usdt * cf_price_move/100.
Anchor: FIXED loss-side stop at entry*(1 - 0.50%) LONG / entry*(1 + 0.50%) SHORT,
held from open_time (decider_open proposes >=1.00% so both live 0.75 and cf 0.50
clamp at placement). Ignores later BE/trail ratchets on BOTH sides -> symmetric,
labeled 'fixed-0.50-from-entry'. Never flip on trades-level numbers.
Bars: net>0 AND fk% of cohort winners <20 AND fires>=20 AND split-halves same sign.
"""
import sqlite3, sys
from datetime import datetime, timezone
import psycopg2

CAP = 0.50  # % price
CF = 0.005  # fraction

ids = [l.strip() for l in open('/tmp/cap050_ids.txt') if l.strip()]
conn = psycopg2.connect(host="/var/run/postgresql", database="brain", user="postgres")
cur = conn.cursor()
cur.execute("""
    SELECT id, token, signal, direction, entry_price, pnl_usdt, pnl_pct, amount_usdt,
           leverage, open_time, close_time, exit_reason, trailing_activated
    FROM trades WHERE id::text = ANY(%s) AND status='closed'
""", (ids,))
rows = cur.fetchall()
conn.close()
cdb = sqlite3.connect("file:/root/.hermes/data/candles.db?mode=ro", uri=True)

def to_dt(x):
    if isinstance(x, str):
        x = datetime.fromisoformat(x.replace("Z", "+00:00"))
    if x.tzinfo is None:
        x = x.replace(tzinfo=timezone.utc)
    return x

def cf_exit(token, entry, direction, open_time, close_time):
    lo, hi = to_dt(open_time).timestamp(), to_dt(close_time).timestamp()
    e = float(entry)
    sl = e * (1 - CF) if direction == 'LONG' else e * (1 + CF)
    cmp = (lambda c: c <= sl) if direction == 'LONG' else (lambda c: c >= sl)
    rowsc = cdb.execute(
        "SELECT ts, low, high FROM candles_1m WHERE token=? AND ts>=? AND ts<? ORDER BY ts",
        (token, int(lo), int(hi) + 1)).fetchall()
    for ts, low, high in rowsc:
        if cmp(float(low) if direction == 'LONG' else float(high)):
            return ts, sl
    return None, None

fired = fk = miss = 0
net = save = cost = 0.0
winners_n = 0
details = []
for (tid, token, signal, direction, entry, pnl_usdt, pnl_pct, amt, lev, ot, ct, xr, ta) in rows:
    direction = (direction or '').upper()
    end_u = float(pnl_pct) / float(lev)
    if end_u > 0:
        winners_n += 1
    ts, sl = cf_exit(token, entry, direction, ot, ct)
    if ts is None:
        miss += 1
        continue
    # price move at cf exit (unleveraged %)
    cf_u = (sl - float(entry)) / float(entry) * 100.0 * (1 if direction == 'LONG' else -1)
    # only count if cf exit happens BEFORE actual close
    if ts >= to_dt(ct).timestamp():
        continue
    fired += 1
    cf_usdt = float(amt) * (cf_u / 100.0)
    benefit = cf_usdt - float(pnl_usdt)
    net += benefit
    if end_u > 0:
        fk += 1; cost += benefit; kind = 'FK'
    else:
        save += benefit; kind = 'SAVE'
    details.append((token, signal.split(',')[0][:18], f"cf{cf_u:+.2f}%",
                    f"end_u{end_u:+.2f}%", f"usdt{float(pnl_usdt):+.2f}",
                    f"ben{benefit:+.2f}", kind, xr, 'ARMED' if ta else 'never'))

half = sorted([r for r in rows], key=lambda r: to_dt(r[9]))
def half_net(sub):
    n = 0.0
    for (tid, token, signal, direction, entry, pnl_usdt, pnl_pct, amt, lev, ot, ct, xr, ta) in sub:
        direction = (direction or '').upper()
        ts, sl = cf_exit(token, entry, direction, ot, ct)
        if ts is None or ts >= to_dt(ct).timestamp():
            continue
        cf_u = (sl - float(entry)) / float(entry) * 100.0 * (1 if direction == 'LONG' else -1)
        n += float(amt) * (cf_u / 100.0) - float(pnl_usdt)
    return n
h1, h2 = half_net(half[:len(half)//2]), half_net(half[len(half)//2:])
fk_pct = 100.0 * fk / max(winners_n, 1)
bar = (net > 0 and fk_pct < 20.0 and fired >= 20 and (h1 > 0) == (h2 > 0))
print(f"cohort={len(rows)} no_candle/never-triggered={miss} actual_winners={winners_n}")
print(f"FIRED={fired} (winners_FK={fk}, losers_saved={fired-fk})")
print(f"NET if cap=0.50 = ${net:+.2f}/window | saves ${save:+.2f} | costs ${cost:+.2f}")
if fired: print(f"fk_rate_of_fires={100.0*fk/fired:.1f}%")
print(f"fk_pct_of_cohort_winners={fk_pct:.1f}% ({fk}/{winners_n})")
print(f"halves: early ${h1:+.2f} / late ${h2:+.2f}")
print(f"BARS: {'PASS' if bar else 'FAIL'} (net>0={net>0}, fk<20={fk_pct<20}, n>=20={fired>=20}, same-sign={(h1>0)==(h2>0)})")
details.sort(key=lambda d: abs(float(d[5][3:])), reverse=True)
for d in details:
    print("   ", d)
if "--selfcheck" in sys.argv:
    assert CAP == 0.50 and len(ids) == 22
    print("selfcheck PASS")
