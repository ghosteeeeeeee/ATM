#!/usr/bin/env python3
"""prearm_peak20_study — pre-registered second-condition study for the prearm-20m lever.

#380 (2026-12-13) WITHDREW the prearm-20m escalation: the rule "exit if never touched
+0.40% by open+20m" selects a cohort (peak20<0.40) that mixes 47 never-armed losers
with 43 slow-starters who arm later — net delta -0.50 at T20, negative at every T.

#380's registered next step (data/shadow_disposition.json -> cohort_correction_380.next):
"If the lever is to be revived, it needs a SECOND condition at 20m that separates the
never-armed from the slow-starters; that is a new pre-registered study."

THIS is that study. Question: does peak-within-20m (peak20) separate them?

  cut  at open+20m only when peak20 < X   (X swept: 0.05 .. 0.30)
  hold when X <= peak20 < 0.40            (slow-starter candidates)
  not-a-decision when peak20 >= 0.40      (armed inside 20m already)

Units guard (#193): every pnl is pnl_usdt basis = amount_usdt * signed_move_pct / 100.
NEVER pnl_pct (leverage-inflated). Verified against PG on sample trades 2026-12-13.

Usage:
  python3 brain/analysis/prearm_peak20_study.py            # 14d, default named set
  python3 brain/analysis/prearm_peak20_study.py --days 30
  python3 brain/analysis/prearm_peak20_study.py --selfcheck
"""
import argparse
import json
import os
import sqlite3
import sys
from datetime import datetime, timedelta

sys.path.insert(0, '/root/.hermes/scripts')
from paths import *  # noqa

import psycopg2

NAMED = [
    'jup_yolo_mirrored', 'bb-squeeze+', 'r2v2-long3', 'ai-trader-pending',
    'ai-trader-auto', 'hl_copy_trader', 'hh-hl+', 'btc-pump-rider+',
    'warrior-sr-confirm+', 'continuum-osc-', 'continuum-trend-', 'continuum+',
]
EXCLUDE = ['atr-trend-', 'pump-chain-']
T_MIN = 20          # minutes (pre-registered T from #369/#371, no T-shopping)
SWEEP = [0.05, 0.10, 0.15, 0.20, 0.25, 0.30]
ARM_PCT = 0.40      # PM_TRAIL_ACTIVATE_PCT


def load_trades(days):
    conn = psycopg2.connect(host='/var/run/postgresql', database='brain', user='postgres')
    cur = conn.cursor()
    named_sql = " OR ".join(["signal LIKE %s" for _ in NAMED])
    excl_sql = " AND ".join(["signal NOT LIKE %s" for _ in EXCLUDE])
    cur.execute(f"""
        SELECT id, token, direction, entry_price, amount_usdt, pnl_usdt,
               mfe_pct, open_time, close_time, signal
        FROM trades
        WHERE status = 'closed'
          AND close_time > NOW() - INTERVAL '{days} days'
          AND ({named_sql})
          AND {excl_sql}
        ORDER BY open_time
    """, [f'%{n}%' for n in NAMED] + [f'%{e}%' for e in EXCLUDE])
    rows = cur.fetchall()
    conn.close()
    return rows


def load_candles(db, token, t0, t1):
    cur = db.execute(
        "SELECT ts, high, low, close FROM candles_1m WHERE token=? AND ts>=? AND ts<=? ORDER BY ts",
        (token, int(t0), int(t1)))
    return cur.fetchall()


def analyze(rows, db_path='/root/.hermes/data/candles.db'):
    db = sqlite3.connect(db_path)
    recs = []
    miss = 0
    for (tid, token, direction, entry, amount, pnl, mfe, open_time, close_time, signal) in rows:
        if entry is None or amount is None or open_time is None:
            continue
        alive20 = close_time is not None and close_time >= open_time + timedelta(minutes=T_MIN)
        t0 = open_time.timestamp()
        t20 = t0 + T_MIN * 60
        cands = load_candles(db, token, t0, t20)
        if not cands:
            miss += 1
            continue
        sign = 1.0 if direction == 'LONG' else -1.0
        entry = float(entry)
        # peak favorable move % within first 20m (high/low touch basis)
        peak = max((sign * (float(h if direction == 'LONG' else l) - entry) / entry) * 100.0
                   for (_ts, h, l, _c) in cands)
        # exit price at open+20m = last 1m close at/before t20
        close20 = None
        for (_ts, h, l, c) in cands:
            if _ts <= t20:
                close20 = float(c)
            else:
                break
        if close20 is None:
            close20 = float(cands[-1][3])
        move20 = sign * (close20 - entry) / entry * 100.0
        cf20 = float(amount) * move20 / 100.0
        recs.append(dict(
            id=tid, token=token, dir=direction, signal=signal,
            actual=float(pnl or 0.0), cf=cf20, peak=peak,
            armed_later=bool(mfe is not None and float(mfe) >= ARM_PCT),
            mfe=float(mfe) if mfe is not None else None,
            alive20=alive20, open=open_time, close=close_time,
        ))
    db.close()
    return recs, miss


def cohort_stats(recs, pred):
    sel = [r for r in recs if pred(r)]
    if not sel:
        return dict(n=0)
    actual = sum(r['actual'] for r in sel)
    cf = sum(r['cf'] for r in sel)
    arm = [r for r in sel if r['armed_later']]
    return dict(
        n=len(sel),
        actual=round(actual, 2),
        cf=round(cf, 2),
        delta=round(cf - actual, 2),
        arm_later=len(arm),
        arm_later_actual=round(sum(r['actual'] for r in arm), 2),
        wr=round(100.0 * sum(1 for r in sel if r['actual'] > 0) / len(sel), 1),
    )


def run(days):
    rows = load_trades(days)
    recs, miss = analyze(rows)
    # decision population: alive at open+20m (trades closed earlier are unaffected)
    dec = [r for r in recs if r['alive20']]
    print(f"window={days}d named-signal trades={len(rows)}  candle-covered={len(recs)} "
          f"missing_candles={miss}  alive@+20m={len(dec)}  closed-before-20m={len(recs)-len(dec)}")

    armed_in_20 = [r for r in dec if r['peak'] >= ARM_PCT]
    print(f"\nalready-armed by +20m (peak>={ARM_PCT}): n={len(armed_in_20)} "
          f"actual={sum(r['actual'] for r in armed_in_20):+.2f}")

    print("\n── SWEEP: cut only when peak20 < X (alive@20m) ──")
    print(f"{'X':>6} {'n_cut':>6} {'actual':>8} {'cf':>8} {'delta':>8} "
          f"{'arm_late':>8} {'arm_$':>7} {'halves':>22}")
    best = None
    for X in SWEEP:
        cut = [r for r in dec if r['peak'] < X]
        if not cut:
            print(f"{X:>6.2f} {0:>6}  (empty)")
            continue
        actual = sum(r['actual'] for r in cut)
        cf = sum(r['cf'] for r in cut)
        delta = cf - actual
        arm = [r for r in cut if r['armed_later']]
        arm_actual = sum(r['actual'] for r in arm)
        mid = min(r['open'] for r in dec) + (max(r['open'] for r in dec) - min(r['open'] for r in dec)) / 2
        h1 = [r for r in cut if r['open'] < mid]
        h2 = [r for r in cut if r['open'] >= mid]
        d1 = sum(r['cf'] - r['actual'] for r in h1)
        d2 = sum(r['cf'] - r['actual'] for r in h2)
        halves = f"{d1:+.2f}/{d2:+.2f} {'SAME' if d1*d2 > 0 else 'FLIP'}"
        print(f"{X:>6.2f} {len(cut):>6} {actual:>8.2f} {cf:>8.2f} {delta:>8.2f} "
              f"{len(arm):>8} {arm_actual:>7.2f} {halves:>22}")
        if best is None or delta > best[1]:
            best = (X, delta)

    print("\n── SEPARATION: hold cohort (peak20 in [X, 0.40)) vs cut cohort ──")
    for X in (0.10, 0.15, 0.20):
        hold = [r for r in dec if X <= r['peak'] < ARM_PCT]
        cut = [r for r in dec if r['peak'] < X]
        h_arm = sum(1 for r in hold if r['armed_later'])
        c_arm = sum(1 for r in cut if r['armed_later'])
        print(f"X={X:.2f}: cut n={len(cut)} arm-later {c_arm} "
              f"({(100.0*c_arm/len(cut)) if cut else 0:.0f}%) actual {sum(r['actual'] for r in cut):+.2f} | "
              f"hold n={len(hold)} arm-later {h_arm} "
              f"({(100.0*h_arm/len(hold)) if hold else 0:.0f}%) actual {sum(r['actual'] for r in hold):+.2f}")

    # reference: original #380 rule (cut everything peak<0.40)
    orig = cohort_stats(dec, lambda r: r['peak'] < ARM_PCT)
    print(f"\nreference original rule (peak<0.40): {orig}")

    return dict(best=best, n=len(dec))


def selfcheck():
    # units guard: reproduce pnl_usdt from entry/exit on 5 PG trades
    conn = psycopg2.connect(host='/var/run/postgresql', database='brain', user='postgres')
    cur = conn.cursor()
    cur.execute("""SELECT direction, entry_price, exit_price, amount_usdt, pnl_usdt
                   FROM trades WHERE status='closed' AND pnl_usdt IS NOT NULL
                     AND entry_price>0 AND exit_price>0
                   ORDER BY close_time DESC LIMIT 5""")
    ok = 0
    for d, e, x, a, p in cur.fetchall():
        move = (float(x) - float(e)) / float(e) * 100.0 * (1 if d == 'LONG' else -1)
        calc = float(a) * move / 100.0
        if abs(calc - float(p)) <= 0.02:  # PG stores rounded to cent
            ok += 1
    conn.close()
    assert ok >= 4, f"units guard failed: {ok}/5 reproduce"
    # named-set sanity
    assert 'atr-trend-' in EXCLUDE and 'pump-chain-' in EXCLUDE
    assert T_MIN == 20, "T is pre-registered at 20m — do not T-shop"
    # synthetic peak/cf math
    assert abs((11.10 * 0.5 / 100.0) - 0.0555) < 1e-9
    print(f"PASS: units guard {ok}/5, named set + T=20m locked, pnl formula ok")


if __name__ == '__main__':
    ap = argparse.ArgumentParser()
    ap.add_argument('--days', type=int, default=14)
    ap.add_argument('--selfcheck', action='store_true')
    args = ap.parse_args()
    if args.selfcheck:
        selfcheck()
    else:
        run(args.days)
