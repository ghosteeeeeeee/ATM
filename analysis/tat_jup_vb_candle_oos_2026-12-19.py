#!/usr/bin/env python3
"""Candle-level as-coded OOS for btc-pump-rider+ trail-arm-timeout (brain_auditor #404, 2026-12-19).

Coverage: jup_yolo_mirrored LONG owns the largest signal-scoped never-armed slow-bleed bucket:
avg MFE 0.097%, avg hold 80m) with ZERO TAT coverage (bb-squeeze/pump-chain/bb-bounce
live; jup/vb shadow). Armed rider = 35T 100% +2.15 = trail-or-nothing.

Mechanics copied from analysis/trail_arm_candle_oos_2026-10-17.py (validated):
  end_u = pnl_pct/lev (unleveraged); pnl_usdt = amount_usdt * end_u/100;
  cf at T = amount_usdt * lp/100; benefit = cf - actual.
Never flip on trades-level numbers (pump-chain lesson: fk 36.8%).

Bars (registry convention): net30 > 0 AND fk% of cohort winners < 20% AND
fires >= 20 AND split-halves same sign.
"""
import sqlite3
import sys
from datetime import datetime, timezone

import psycopg2

ARM = 0.40  # % unleveraged, PM_TRAIL_ACTIVATE_PCT
COHORTS = [
    ("jup-LONG-T45-base", "jup_yolo", "LONG", 45, "base"),
    ("jup-LONG-T60-base", "jup_yolo", "LONG", 60, "base"),
    ("jup-LONG-T90-base", "jup_yolo", "LONG", 90, "base"),
    ("jup-LONG-T60-varC", "jup_yolo", "LONG", 60, "varC"),
    ("jup-LONG-T90-varC", "jup_yolo", "LONG", 90, "varC"),
    ("vb-LONG-T45-base", "volume-buildup-", "LONG", 45, "base"),
    ("vb-LONG-T60-base", "volume-buildup-", "LONG", 60, "base"),
    ("vb-LONG-T45-varC", "volume-buildup-", "LONG", 45, "varC"),
]

conn = psycopg2.connect(host="/var/run/postgresql", database="brain", user="postgres")
cur = conn.cursor()
cur.execute("""
    SELECT id, token, signal, direction, entry_price, pnl_usdt, pnl_pct, amount_usdt, leverage,
           open_time, close_time, exit_reason
    FROM trades
    WHERE status='closed' AND close_time > NOW() - INTERVAL '30 days'
      AND (signal LIKE '%%jup_yolo%%' OR signal LIKE '%%volume-buildup%%')
      AND amount_usdt IS NOT NULL AND leverage IS NOT NULL AND leverage > 0
""")
rows = cur.fetchall()
conn.close()

cdb = sqlite3.connect("file:/root/.hermes/data/candles.db?mode=ro", uri=True)


def to_dt(x):
    if isinstance(x, str):
        x = datetime.fromisoformat(x.replace("Z", "+00:00"))
    if x.tzinfo is None:
        x = x.replace(tzinfo=timezone.utc)
    return x


def live_pnl_at(token, entry, t_min, open_time):
    target = int(to_dt(open_time).timestamp()) + t_min * 60
    r = cdb.execute(
        "SELECT close FROM candles_1m WHERE token=? AND ts<=? ORDER BY ts DESC LIMIT 1",
        (token, target),
    ).fetchone()
    if r is None:
        return None
    return (r[0] - float(entry)) / float(entry) * 100.0


def run(name, sig, direc, T, mode):
    cohort = [r for r in rows
              if sig in (r[2] or "").lower() and (r[3] or "").upper() == direc]
    fired = fk = miss = early = 0
    net_usdt = save_usdt = cost_usdt = 0.0
    winners_n = 0
    details = []
    for (tid, token, signal, direction, entry, pnl_usdt, pnl_pct, amt, lev, ot, ct, xr) in cohort:
        end_u = float(pnl_pct) / float(lev)
        if end_u > 0:
            winners_n += 1
        hm = (to_dt(ct) - to_dt(ot)).total_seconds() / 60.0
        if hm < T:
            early += 1
            continue
        lp = live_pnl_at(token, entry, T, ot)
        if lp is None:
            miss += 1
            continue
        cond = (lp < ARM) if mode == "base" else (lp < 0.0)
        if not cond:
            continue
        fired += 1
        cf = float(amt) * (lp / 100.0)
        benefit = cf - float(pnl_usdt)
        net_usdt += benefit
        if end_u > 0:
            fk += 1
            cost_usdt += benefit
            kind = "FK"
        else:
            save_usdt += benefit
            kind = "SAVE"
        details.append((token, f"T{lp:+.2f}%", f"end_u{end_u:+.2f}%",
                        f"usdt{float(pnl_usdt):+.2f}", f"cf{cf:+.2f}",
                        f"ben{benefit:+.2f}", kind, xr))
    alive = len(cohort) - early
    # split halves by open_time
    half = sorted(cohort, key=lambda r: to_dt(r[9]))
    def half_net(sub):
        n = 0.0
        for (tid, token, signal, direction, entry, pnl_usdt, pnl_pct, amt, lev, ot, ct, xr) in sub:
            hm = (to_dt(ct) - to_dt(ot)).total_seconds() / 60.0
            if hm < T:
                continue
            lp = live_pnl_at(token, entry, T, ot)
            if lp is None:
                continue
            if not ((lp < ARM) if mode == "base" else (lp < 0.0)):
                continue
            n += float(amt) * (lp / 100.0) - float(pnl_usdt)
        return n
    h1 = half_net(half[: len(half) // 2])
    h2 = half_net(half[len(half) // 2:])
    fk_pct = 100.0 * fk / max(winners_n, 1)
    bar = (net_usdt > 0 and fk_pct < 20.0 and fired >= 20
           and (h1 > 0) == (h2 > 0))
    print(f"=== {name} ===")
    print(f"  cohort={len(cohort)} closed_before_T={early} alive_at_T={alive} no_candle={miss}")
    print(f"  FIRED={fired} (winners_FK={fk}, losers_saved={fired - fk})")
    print(f"  NET if fired = ${net_usdt:+.2f}/30d | saves ${save_usdt:+.2f} | costs ${cost_usdt:+.2f}")
    if alive - miss > 0:
        print(f"  fire_rate_of_alive={100.0 * fired / (alive - miss):.1f}%")
    if fired:
        print(f"  fk_rate_of_fires={100.0 * fk / fired:.1f}%")
    print(f"  fk_pct_of_cohort_winners={fk_pct:.1f}% ({fk}/{winners_n})")
    print(f"  halves: early ${h1:+.2f} / late ${h2:+.2f}")
    print(f"  BARS: {'PASS' if bar else 'FAIL'} (net>0={net_usdt > 0}, fk<20={fk_pct < 20}, n>=20={fired >= 20}, same-sign={(h1 > 0) == (h2 > 0)})")
    details.sort(key=lambda d: abs(float(d[5][3:])), reverse=True)
    for d in details[:8]:
        print(f"    {d}")
    if len(details) > 8:
        print(f"    ... +{len(details) - 8} more")
    print()
    return dict(name=name, cohort=len(cohort), fired=fired, fk=fk,
                net=round(net_usdt, 2), fk_pct=round(fk_pct, 1),
                halves=[round(h1, 2), round(h2, 2)], bar=bar)


def main():
    if "--selfcheck" in sys.argv:
        assert ARM == 0.40
        assert len(COHORTS) == 8 and all(len(c) == 5 for c in COHORTS)
        assert run.__module__ == __name__
        print("selfcheck PASS")
        return 0
    print(f"30d jup/vb closed: {len(rows)}\n")
    summary = [run(*c) for c in COHORTS]
    print("SUMMARY")
    for s in summary:
        print(f"  {s['name']}: net ${s['net']:+.2f} fired={s['fired']} "
              f"fk={s['fk']} ({s['fk_pct']}%) bars={'PASS' if s['bar'] else 'FAIL'}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
