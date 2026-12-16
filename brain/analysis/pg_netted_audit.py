#!/usr/bin/env python3
"""PG-NETTED double-count audit — booked vs HL ground truth.

The [PG-NETTED] guard in position_manager.py only LOGS at open-mark time.
This script answers the question the accounting fix actually needs:

    For every netted group (same token+direction, identical entry_price,
    closes within 15s), does SUM(pnl_usdt) match hype_realized_pnl_usdt?

hype_realized_pnl_usdt is backfilled from mirror_close's hl_realized_pnl —
it is the ONE HL position's realized PnL and is stamped identically on every
row of the group. So:

    ratio = sum(pnl_usdt) / hype_realized_pnl_usdt

    ratio ~= 1.0  -> the rows are REAL separate legs (each booked its own
                     share) -> accounting is correct, no fix needed
    ratio ~= 2.0  -> the rows map to ONE HL leg (phantom/superseded twin)
                     -> full double-count, fix is required

This distinction is the design decision the disposition owes: the fix is
NOT "always split by n rows" (that would corrupt the real 2-leg case),
it is "detect the phantom-twin case and book one row only".

Usage:
    python3 brain/analysis/pg_netted_audit.py            # census
    python3 brain/analysis/pg_netted_audit.py --selfcheck
    python3 brain/analysis/pg_netted_audit.py --days 60
"""
import argparse
import sys

import psycopg2

DSN = "host=/var/run/postgresql dbname=brain user=postgres"

# Signature: same token+direction+entry, closes within 15s (audit #386 census).
GROUP_SQL = """
WITH g AS (
    SELECT a.id AS id_a, b.id AS id_b,
           a.token, a.direction, a.entry_price,
           a.pnl_usdt AS pnl_a, b.pnl_usdt AS pnl_b,
           a.hype_realized_pnl_usdt AS hype_a,
           b.hype_realized_pnl_usdt AS hype_b,
           a.close_time, a.signal
    FROM trades a
    JOIN trades b
      ON a.token = b.token
     AND a.direction = b.direction
     AND a.entry_price = b.entry_price
     AND a.id < b.id
     AND ABS(EXTRACT(EPOCH FROM (a.close_time - b.close_time))) < 15
    WHERE a.status = 'closed'
      AND b.status = 'closed'
      AND a.close_time > NOW() - make_interval(days => %(days)s)
      AND a.pnl_usdt IS NOT NULL
      AND b.pnl_usdt IS NOT NULL
)
SELECT DISTINCT ON (token, direction, entry_price, close_time)
       token, direction, entry_price, id_a, id_b, pnl_a, pnl_b,
       hype_a, hype_b, close_time, signal
FROM g
ORDER BY token, direction, entry_price, close_time
"""


def fetch(days):
    conn = psycopg2.connect(DSN)
    try:
        cur = conn.cursor()
        cur.execute(GROUP_SQL, {"days": days})
        cols = [d[0] for d in cur.description]
        return [dict(zip(cols, r)) for r in cur.fetchall()]
    finally:
        conn.close()


def classify(row):
    """Return (verdict, ratio, booked, truth)."""
    booked = float(row["pnl_a"] or 0) + float(row["pnl_b"] or 0)
    truth = row["hype_a"]
    if truth is None:
        # fall back to the sibling's backfill (both rows carry the same value)
        truth = row["hype_b"]
    if truth is None or abs(float(truth)) < 1e-9:
        return "NO_GROUND_TRUTH", None, booked, None
    ratio = booked / float(truth)
    if 0.75 <= ratio <= 1.35:
        return "OK_2_LEG", ratio, booked, float(truth)
    if ratio > 1.35:
        return "DOUBLE_COUNT", ratio, booked, float(truth)
    return "UNDER_BOOKED", ratio, booked, float(truth)


def run(days):
    rows = fetch(days)
    print(f"pg_netted_audit: {len(rows)} netted group(s) in last {days}d")
    totals = {"OK_2_LEG": 0, "DOUBLE_COUNT": 0, "UNDER_BOOKED": 0, "NO_GROUND_TRUTH": 0}
    overstate = 0.0
    for r in rows:
        verdict, ratio, booked, truth = classify(r)
        totals[verdict] += 1
        if verdict == "DOUBLE_COUNT" and truth is not None:
            overstate += booked - truth
        rs = f"{ratio:.2f}x" if ratio is not None else "n/a"
        ts = f"{truth:+.4f}" if truth is not None else "None"
        print(f"  [{verdict:15s}] {r['token']:6s} {r['direction']:5s} "
              f"#{r['id_a']}+#{r['id_b']} booked={booked:+.4f} truth={ts} ratio={rs} "
              f"signal={r['signal']} close={r['close_time']}")
    print(f"\n  tally: {totals}")
    print(f"  overstatement from DOUBLE_COUNT groups: {overstate:+.4f} USDT / {days}d")
    return totals, overstate


def selfcheck():
    # Pure-function checks on classify() — no DB.
    base = {"pnl_a": 0.66, "pnl_b": 0.66, "hype_a": 0.655, "hype_b": 0.655}
    v, r, b, t = classify(base)
    assert v == "DOUBLE_COUNT" and abs(r - 2.015) < 0.01, (v, r)

    two_leg = {"pnl_a": 0.24, "pnl_b": 0.24, "hype_a": 0.4976, "hype_b": 0.4976}
    v, r, b, t = classify(two_leg)
    assert v == "OK_2_LEG" and 0.9 <= r <= 1.0, (v, r)

    neg = {"pnl_a": -0.10, "pnl_b": -0.10, "hype_a": -0.19, "hype_b": -0.19}
    v, r, b, t = classify(neg)
    assert v == "OK_2_LEG", (v, r)

    missing = {"pnl_a": 0.1, "pnl_b": 0.1, "hype_a": None, "hype_b": None}
    v, r, b, t = classify(missing)
    assert v == "NO_GROUND_TRUTH" and t is None, (v, t)

    under = {"pnl_a": 0.10, "pnl_b": 0.10, "hype_a": 0.40, "hype_b": 0.40}
    v, r, b, t = classify(under)
    assert v == "UNDER_BOOKED", (v, r)

    # Branch boundaries (bug_hunter 2026-12-16 LOW: lock the 1.35 / 0.75 edges)
    assert classify({"pnl_a": 0.675, "pnl_b": 0.675, "hype_a": 1.0, "hype_b": 1.0})[0] == "OK_2_LEG"
    assert classify({"pnl_a": 0.676, "pnl_b": 0.675, "hype_a": 1.0, "hype_b": 1.0})[0] == "DOUBLE_COUNT"
    assert classify({"pnl_a": 0.374, "pnl_b": 0.374, "hype_a": 1.0, "hype_b": 1.0})[0] == "UNDER_BOOKED"
    assert classify({"pnl_a": 0.0, "pnl_b": 0.0, "hype_a": 0.0, "hype_b": 0.0})[0] == "NO_GROUND_TRUTH"
    assert classify({"pnl_a": 0.5, "pnl_b": 0.5, "hype_a": -1.0, "hype_b": -1.0})[0] == "UNDER_BOOKED"

    print("pg_netted_audit --selfcheck: 10/10 ASSERT PASS")
    return 0


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--days", type=int, default=30)
    ap.add_argument("--selfcheck", action="store_true")
    args = ap.parse_args()
    if args.selfcheck:
        sys.exit(selfcheck())
    run(args.days)
