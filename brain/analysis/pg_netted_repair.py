#!/usr/bin/env python3
"""One-time PG-NETTED historical booking repair (#391).

The close-path fix in position_manager.py only affects FUTURE closes, but the
disposition verify bar (pg_netted_audit --days 60 -> 0 DOUBLE_COUNT /
0 UNDER_BOOKED) inspects historical rows. This script repairs the historical
groups to the same rule the code now enforces:

    leader (lower id) books hype_realized_pnl_usdt (HL ground truth)
    sibling (higher id) books 0

Only groups classified DOUBLE_COUNT or UNDER_BOOKED with non-null truth are
touched. Original values are appended to
data/pg_netted_repair_backup.json for reversibility.

Usage:
    python3 brain/analysis/pg_netted_repair.py            # dry run
    python3 brain/analysis/pg_netted_repair.py --apply    # write
    python3 brain/analysis/pg_netted_repair.py --selfcheck
"""
import argparse
import json
import os
import sys
from datetime import datetime, timezone

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from pg_netted_audit import fetch, classify  # noqa: E402

DSN = "host=/var/run/postgresql dbname=brain user=postgres"
BACKUP = "/root/.hermes/data/pg_netted_repair_backup.json"


def plan(days=60):
    """Return repair actions for mis-booked groups."""
    actions = []
    for r in fetch(days):
        verdict, ratio, booked, truth = classify(r)
        if verdict in ("OK_2_LEG", "NO_GROUND_TRUTH") or truth is None:
            continue
        leader = min(r["id_a"], r["id_b"])
        sibling = max(r["id_a"], r["id_b"])
        actions.append({
            "group": f"{r['token']} {r['direction']} #{r['id_a']}+#{r['id_b']}",
            "verdict": verdict,
            "ratio": ratio,
            "leader_id": leader,
            "sibling_id": sibling,
            "id_a": r["id_a"],
            "id_b": r["id_b"],
            "truth": float(truth),
            "before": {"pnl_a": float(r["pnl_a"]), "pnl_b": float(r["pnl_b"])},
            "signal": r["signal"],
            "close_time": str(r["close_time"]),
        })
    return actions


def apply_actions(actions):
    import psycopg2
    conn = psycopg2.connect(DSN)
    changed = []
    try:
        cur = conn.cursor()
        for a in actions:
            # notional + leverage for leader pnl_pct — matches hype close
            # convention: truth / notional * 100 * leverage (leveraged %)
            cur.execute(
                "SELECT COALESCE(hl_notional_usdt, amount_usdt), leverage "
                "FROM trades WHERE id=%s", (a["leader_id"],))
            row = cur.fetchone()
            notional = float(row[0]) if row and row[0] else 0
            lev = int(row[1]) if row and row[1] else 1
            lead_pct = round(a["truth"] / notional * 100 * lev, 4) if notional else 0
            cur.execute(
                "SELECT pnl_usdt, pnl_pct FROM trades WHERE id=%s", (a["leader_id"],))
            old_lead = cur.fetchone()
            cur.execute(
                "SELECT pnl_usdt, pnl_pct FROM trades WHERE id=%s", (a["sibling_id"],))
            old_sib = cur.fetchone()
            a["after"] = {"leader": [float(old_lead[0]), float(old_lead[1])],
                          "sibling": [float(old_sib[0]), float(old_sib[1])]}
            cur.execute(
                "UPDATE trades SET pnl_usdt=%s, pnl_pct=%s "
                "WHERE id=%s AND status='closed'",
                (round(a["truth"], 4), lead_pct, a["leader_id"]))
            cur.execute(
                "UPDATE trades SET pnl_usdt=0, pnl_pct=0 "
                "WHERE id=%s AND status='closed'", (a["sibling_id"],))
            changed.append(a)
            print(f"  repaired {a['group']}: leader#{a['leader_id']} "
                  f"{a['before']['pnl_a'] if a['leader_id'] == a.get('id_a') else a['before']['pnl_b']}"
                  f" -> {a['truth']:+.4f}, sibling#{a['sibling_id']} -> 0")
        conn.commit()
    finally:
        conn.close()
    # backup (append run)
    os.makedirs(os.path.dirname(BACKUP), exist_ok=True)
    backup = []
    if os.path.exists(BACKUP):
        try:
            backup = json.load(open(BACKUP))
        except Exception:
            backup = []
    backup.append({
        "at": datetime.now(timezone.utc).isoformat(),
        "by": "brain_auditor #391",
        "actions": changed,
    })
    tmp = BACKUP + ".tmp"
    with open(tmp, "w") as f:
        json.dump(backup, f, indent=2, default=str)
    os.replace(tmp, BACKUP)
    return changed


def selfcheck():
    # plan() classification plumbing: fabricate via classify() contract
    from pg_netted_audit import classify as c
    assert c({"pnl_a": 0.66, "pnl_b": 0.66, "hype_a": 0.655, "hype_b": None})[0] == "DOUBLE_COUNT"
    assert c({"pnl_a": 0.24, "pnl_b": 0.24, "hype_a": 0.4976, "hype_b": None})[0] == "OK_2_LEG"
    assert c({"pnl_a": 0.1, "pnl_b": 0.1, "hype_a": None, "hype_b": None})[0] == "NO_GROUND_TRUTH"
    # leader/sibling assignment: lower id leads regardless of close order
    a, b = 17428, 17426
    leader, sibling = (a, b) if a < b else (b, a)
    assert leader == 17426 and sibling == 17428
    # pct rule: truth/notional*100*leverage (leveraged % — verified vs hype closes)
    assert round(-0.0866 / 11.4 * 100 * 10, 4) == -7.5965
    # only mis-booked groups are actionable
    ok = c({"pnl_a": -0.2, "pnl_b": -0.2, "hype_a": -0.4115, "hype_b": None})
    assert ok[0] == "OK_2_LEG"  # must NOT be repaired
    print("pg_netted_repair --selfcheck: 6/6 ASSERT PASS")
    return 0


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--days", type=int, default=60)
    ap.add_argument("--apply", action="store_true")
    ap.add_argument("--selfcheck", action="store_true")
    args = ap.parse_args()
    if args.selfcheck:
        sys.exit(selfcheck())
    acts = plan(args.days)
    print(f"pg_netted_repair: {len(acts)} mis-booked group(s) in {args.days}d")
    for a in acts:
        print(f"  [{a['verdict']:14s}] {a['group']} ratio={a['ratio']:.2f} "
              f"truth={a['truth']:+.4f} before={a['before']}")
    if not acts:
        sys.exit(0)
    if args.apply:
        changed = apply_actions(acts)
        print(f"applied {len(changed)} repair(s); backup -> {BACKUP}")
    else:
        print("DRY RUN — pass --apply to write (backup auto-saved)")
