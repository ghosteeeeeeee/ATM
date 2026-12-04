#!/usr/bin/env python3
"""win-capture shadow outcome join — the PRODUCER that has been flagged missing 7x.

Registry: shadow_disposition.json / win-side-capture-shadow (owner CEO, due 2026-12-19).
Read protocol (rotation-safe, supersedes bare-grep): logs/pipeline.log PLUS
logs/archive/pipeline.log*.gz — a bare current-file grep reads ZERO lines right
after rotation and has produced the "collector is dead" false alarm before.

WHAT IT ANSWERS (zero behaviour — reads logs + PG, writes one JSON):
  1. For every [WIN-CAPTURE-SHADOW] trade: would the tighter what-if giveback have
     exited at a BETTER price than the live exit actually did?
  2. Do winners capture >= 0.70 of their peak MFE (baseline 0.567, bar 0.70)?
  3. Do the four ship bars clear: n>=40, capture>=0.70, net30>=+$0.10/day, fk<20%.

⚠️ TWO-INTERVENTION LANDMINE (found 2026-12-04, run #341). The log line prints the
   LIVE and WHAT-IF giveback it used at log time, and both values changed on
   2026-11-25 (commit fc000481 / b0ca5632, both CEO directives):
       before: live 30%  what-if 20%   (tighten 30->20)
       after : live 50%  what-if 30%   (tighten 50->30)  <- current
   These are DIFFERENT treatments. Summing both cohorts into one net32 number
   is invalid. This script groups by (live, whatif) and only the CURRENT pair
   is eligible for the ship bars; the pre-11-25 pair is reported as HISTORICAL.

UNITS GUARD: every money number is price-move percentage points applied to
  amount_usdt (unleveraged notional) — the same basis as trades.pnl_usdt.
  NEVER use trades.pnl_pct here: it is LEVERAGED %.

COUNTERFACTUAL (documented approximation): the log prints peak_mfe at the moment
  of the giveback touch, not the trade's final peak. whatif_exit_pp = peak_mfe x
  (1 - whatif_giveback). Actual exit_pp is read from PG entry/exit price with
  direction sign. delta = amount x (whatif_pp - actual_pp) / 100. Negative delta
  = the tighter giveback would have been WORSE (it locks a smaller winner or a
  loser before the trail can work) — those count into fk.

Usage: python3 analysis/win_capture_join.py [--selfcheck]
"""
import glob
import gzip
import json
import os
import re
import sys
from datetime import datetime, timedelta, timezone

LOG_CURRENT = "/root/.hermes/logs/pipeline.log"
LOG_GLOB = "/root/.hermes/logs/archive/pipeline.log*.gz"
OUT = "/root/.hermes/data/win_capture_join.json"
PG_DSN = "host=/var/run/postgresql dbname=brain user=postgres"

LINE_RE = re.compile(
    r"(?P<token>\S+)\s+(?P<direction>LONG|SHORT)\s+(?P<tid>\d+):\s*"
    r"peak_mfe=(?P<peak>[\d.]+)%\s+giveback=(?P<live>\d+)%\s+"
    r"\(what-if (?P<whatif>\d+)%\)\s*.\s*would-capture=(?P<cap>YES|NO)"
)

# Live pair after 2026-11-25 (commit fc000481 + b0ca5632). Anything else is historical.
CURRENT_PAIR = (50, 30)
BAR_N = 40
BAR_CAPTURE = 0.70
BASELINE_CAPTURE = 0.567
BAR_NET30_PER_DAY = 0.10
BAR_FK = 0.20


def collect_lines(paths):
    """Rotation-safe read. Returns raw matching lines (duplicates included)."""
    out = []
    for p in paths:
        try:
            if p.endswith(".gz"):
                with gzip.open(p, "rt", errors="replace") as fh:
                    out.extend(l for l in fh if "[WIN-CAPTURE-SHADOW]" in l)
            else:
                with open(p, errors="replace") as fh:
                    out.extend(l for l in fh if "[WIN-CAPTURE-SHADOW]" in l)
        except OSError:
            continue
    return out


def parse(lines):
    """-> {trade_id: record}; first occurrence wins (PM re-emits across restarts)."""
    recs = {}
    unparsed = 0
    for l in lines:
        m = LINE_RE.search(l)
        if not m:
            unparsed += 1
            continue
        tid = m.group("tid")
        if tid in recs:
            continue
        recs[tid] = {
            "trade_id": int(tid),
            "token": m.group("token"),
            "direction": m.group("direction"),
            "peak_mfe": float(m.group("peak")),
            "live_giveback": int(m.group("live")),
            "whatif_giveback": int(m.group("whatif")),
            "would_capture": m.group("cap"),
        }
    return recs, unparsed


def load_pg(trade_ids):
    if not trade_ids:
        return {}
    import psycopg2
    ids = [int(t) for t in trade_ids]
    conn = psycopg2.connect(PG_DSN)
    try:
        cur = conn.cursor()
        cur.execute(
            "SELECT id, token, signal, direction, entry_price, exit_price, amount_usdt,"
            "       pnl_usdt, exit_reason, status, open_time, close_time, mfe_pct,"
            "       trailing_activated"
            "  FROM trades WHERE id = ANY(%s)",
            (ids,),
        )
        rows = {}
        for r in cur.fetchall():
            rows[r[0]] = {
                "token": r[1], "signal": r[2], "direction": r[3],
                "entry_price": float(r[4]) if r[4] is not None else None,
                "exit_price": float(r[5]) if r[5] is not None else None,
                "amount_usdt": float(r[6]) if r[6] is not None else None,
                "pnl_usdt": float(r[7]) if r[7] is not None else None,
                "exit_reason": r[8], "status": r[9],
                "mfe_pct": float(r[12]) if r[12] is not None else None,
                "trailing_activated": bool(r[13]),
            }
        return rows
    finally:
        conn.close()


def actual_exit_pp(entry, exit_px, direction):
    """Signed favourable price move in % from entry to exit."""
    if not entry or not exit_px or entry == 0:
        return None
    raw = (exit_px - entry) / entry * 100.0
    return raw if direction == "LONG" else -raw


def capture_ratio(windows_days=(14, 30), scope=None):
    """capture = price_move% / mfe_pct over ARMED WINNERS. Both are price-move %."""
    import psycopg2
    conn = psycopg2.connect(PG_DSN)
    try:
        cur = conn.cursor()
        res = {}
        for d in windows_days:
            sql = (
                "SELECT entry_price, exit_price, direction, mfe_pct FROM trades"
                "  WHERE status='closed' AND pnl_usdt > 0"
                "    AND COALESCE(trailing_activated,false)"
                "    AND close_time > NOW() - INTERVAL '%d days'" % d
            )
            args = []
            if scope:
                sql += " AND signal LIKE %s"
                args.append(scope)
            cur.execute(sql, tuple(args))
            res[f"{d}d"] = _agg(cur.fetchall())
        return res
    finally:
        conn.close()


def _agg(rows):
    num = den = 0.0
    n = 0
    for entry, ex, dirc, mfe in rows:
        pm = actual_exit_pp(float(entry) if entry else None,
                             float(ex) if ex else None, dirc)
        m = float(mfe) if mfe is not None else None
        if pm is None or not m or m <= 0:
            continue
        num += pm
        den += m
        n += 1
    return {"n": n, "capture": round(num / den, 4) if den else None}


def capture_by_era(scope=None, days=40, split="2026-11-25 15:26:00"):
    """Split capture around the CEO's 30%->50% giveback change (fc000481).
    CONFOUNDED BY REGIME — this is attribution evidence, not a causal test."""
    import psycopg2
    conn = psycopg2.connect(PG_DSN)
    try:
        cur = conn.cursor()
        sql = ("SELECT CASE WHEN close_time < TIMESTAMP %s THEN 'pre_30pct'"
               "            ELSE 'post_50pct' END, entry_price, exit_price,"
               "       direction, mfe_pct FROM trades"
               "  WHERE status='closed' AND pnl_usdt > 0"
               "    AND COALESCE(trailing_activated,false) AND mfe_pct > 0"
               "    AND close_time > NOW() - INTERVAL '" + str(days) + " days'")
        args = [split]
        if scope:
            sql += " AND signal LIKE %s"
            args.append(scope)
        cur.execute(sql, tuple(args))
        buckets = {}
        for era, entry, ex, dirc, mfe in cur.fetchall():
            buckets.setdefault(era, []).append((entry, ex, dirc, mfe))
        return {k: _agg(v) for k, v in sorted(buckets.items())}
    finally:
        conn.close()


def build():
    paths = [LOG_CURRENT] + sorted(glob.glob(LOG_GLOB))
    lines = collect_lines(paths)
    recs, unparsed = parse(lines)

    pg = load_pg(recs.keys())

    # group by intervention pair
    pairs = {}
    for tid, r in recs.items():
        key = f"{r['live_giveback']}->{r['whatif_giveback']}"
        pairs.setdefault(key, []).append(r)

    pair_reports = {}
    for key, rows in sorted(pairs.items()):
        live, whatif = (int(x) for x in key.split("->"))
        deltas, missing_pg, unresolved = [], 0, 0
        for r in rows:
            p = pg.get(r["trade_id"])
            if not p or p["status"] != "closed" or p["amount_usdt"] is None:
                missing_pg += 1
                continue
            whatif_pp = r["peak_mfe"] * (1.0 - whatif / 100.0)
            app = actual_exit_pp(p["entry_price"], p["exit_price"], p["direction"])
            if app is None:
                unresolved += 1
                continue
            delta = p["amount_usdt"] * (whatif_pp - app) / 100.0
            deltas.append({
                "trade_id": r["trade_id"], "token": p["token"],
                "signal": p["signal"], "exit_reason": p["exit_reason"],
                "peak_mfe": r["peak_mfe"], "whatif_pp": round(whatif_pp, 4),
                "actual_pp": round(app, 4),
                "delta_usdt": round(delta, 6),
                "would_capture": r["would_capture"],
            })
        net = sum(d["delta_usdt"] for d in deltas)
        fk = (sum(1 for d in deltas if d["delta_usdt"] < 0) / len(deltas)) if deltas else None
        # span = 30d window of the log, capped at the data we actually have
        pair_reports[key] = {
            "n_logged": len(rows),
            "n_decided": len(deltas),
            "missing_pg": missing_pg,
            "unresolved": unresolved,
            "n_yes": sum(1 for r in rows if r["would_capture"] == "YES"),
            "net_delta_usdt": round(net, 4),
            "fk_negative_share": round(fk, 4) if fk is not None else None,
            "delta_examples": deltas[:5],
        }

    cap_all = capture_ratio()
    cap_jup = capture_ratio(scope="%jup_yolo%")
    era_all = capture_by_era()
    era_jup = capture_by_era(scope="%jup_yolo%")

    cur = pair_reports.get(f"{CURRENT_PAIR[0]}->{CURRENT_PAIR[1]}", {})
    net = cur.get("net_delta_usdt")
    # net30: scale the current-pair net over the span those trades actually spanned
    span_days = None
    net30 = None
    if net is not None and cur.get("n_logged"):
        # open_time is a datetime in PG; re-read cheaply
        import psycopg2
        conn = psycopg2.connect(PG_DSN)
        try:
            cur2 = conn.cursor()
            ids = [r["trade_id"] for r in recs.values()
                   if (r["live_giveback"], r["whatif_giveback"]) == CURRENT_PAIR]
            cur2.execute("SELECT MIN(open_time), MAX(open_time) FROM trades WHERE id = ANY(%s)",
                         (ids,))
            lo, hi = cur2.fetchone()
            if lo and hi and hi > lo:
                span_days = max((hi - lo).total_seconds() / 86400.0, 1.0)
                net30 = net * 30.0 / span_days
        finally:
            conn.close()

    bars = {}
    if cur:
        cap30 = (cap_all.get("30d") or {}).get("capture")
        bars["n_ge_40"] = (cur.get("n_decided") or 0) >= BAR_N
        bars["capture_ge_070_30d"] = (cap30 is not None and cap30 >= BAR_CAPTURE)
        bars["net30_ge_0.10_per_day"] = (net30 is not None and net30 >= BAR_NET30_PER_DAY)
        bars["fk_lt_20pct"] = (cur.get("fk_negative_share") is not None
                               and cur["fk_negative_share"] < BAR_FK)
        bars["ALL_BARS_PASS"] = all(bars.values())

    report = {
        "generated_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "log_files": [os.path.basename(p) for p in paths],
        "lines_found": len(lines),
        "unparsed_lines": unparsed,
        "distinct_trades": len(recs),
        "two_intervention_note": (
            "groups by (live,whatif) pair; 30->20 = pre-2026-11-25 HISTORICAL, "
            "50->30 = current A/B (fc000481/b0ca5632, CEO). Never sum across pairs."
        ),
        "current_pair": f"{CURRENT_PAIR[0]}->{CURRENT_PAIR[1]}",
        "pairs": pair_reports,
        "net30_current_pair": round(net30, 4) if net30 is not None else None,
        "span_days_current_pair": round(span_days, 2) if span_days else None,
        "capture_all_armed_winners": cap_all,
        "capture_jup_scope": cap_jup,
        "capture_by_giveback_era_all": era_all,
        "capture_by_giveback_era_jup": era_jup,
        "capture_by_era_note": (
            "split at 2026-11-25 15:26Z (fc000481 30%->50%); REGIME-CONFOUNDED, "
            "attribution evidence only"
        ),
        "baseline_capture": BASELINE_CAPTURE,
        "bars": bars,
        "eligible_for_verdict": bool(bars.get("ALL_BARS_PASS")),
    }
    return report


def write(report):
    os.makedirs(os.path.dirname(OUT), exist_ok=True)
    tmp = OUT + ".tmp"
    with open(tmp, "w") as f:
        json.dump(report, f, indent=2, ensure_ascii=False)
    os.replace(tmp, OUT)
    return OUT


def selfcheck():
    sample = ("2026-12-03 06:37:11 [WIN-CAPTURE-SHADOW] SOL LONG 17229: "
              "peak_mfe=0.41% giveback=50% (what-if 30%) — would-capture=YES — "
              "counterfactual only")
    recs, unparsed = parse([sample, sample])  # duplicate must dedup
    assert len(recs) == 1, "dedup failed"
    assert unparsed == 0, "parse failed"
    r = recs["17229"]
    assert (r["live_giveback"], r["whatif_giveback"]) == (50, 30), r
    assert r["would_capture"] == "YES"
    # units: LONG, entry 68.174 -> exit 68.229 = +0.0807% favourable
    app = actual_exit_pp(68.174, 68.229, "LONG")
    assert abs(app - 0.08067) < 1e-3, app
    # SHORT must invert
    assert abs(actual_exit_pp(68.174, 68.229, "SHORT") + app) < 1e-9
    # whatif exit level above peak? peak 0.41 * 0.70 = 0.287 pp
    whatif_pp = r["peak_mfe"] * (1 - 0.30)
    assert abs(whatif_pp - 0.287) < 1e-9
    delta = 19.90 * (whatif_pp - app) / 100.0
    assert delta > 0, delta  # tighter giveback should be better here
    print(f"selfcheck PASS (delta sample {delta:+.5f} USDT on amount 19.90)")
    return 0


if __name__ == "__main__":
    if "--selfcheck" in sys.argv:
        sys.exit(selfcheck())
    rep = build()
    path = write(rep)
    print(f"Written: {path}")
    print(f"lines={rep['lines_found']} distinct={rep['distinct_trades']} "
          f"unparsed={rep['unparsed_lines']}")
    for k, v in rep["pairs"].items():
        mark = " CURRENT" if k == rep["current_pair"] else " historical"
        print(f"  pair {k}{mark}: logged={v['n_logged']} decided={v['n_decided']} "
              f"yes={v['n_yes']} net={v['net_delta_usdt']} fk={v['fk_negative_share']}")
    print(f"capture all: {rep['capture_all_armed_winners']}")
    print(f"capture jup: {rep['capture_jup_scope']}")
    print(f"net30 current pair: {rep['net30_current_pair']} over "
          f"{rep['span_days_current_pair']}d")
    print(f"bars: {rep['bars']}")
