#!/usr/bin/env python3
"""Realized counterfactual for the ATR_TREND_WRONG_SIDE_BLOCK gate.

#316 shipped `ATR_TREND_WRONG_SIDE_BLOCK_ENABLED` 2026-11-29 01:04Z with a
backtested blocked cohort (14d 19T 5W -$0.94 / 30d 30T 13W -$0.87, fisher
p=0.005 / 0.024) but registered NO measurement item. This is that measurement.

Method: every live `🚫 [ATR-TREND-WRONG-SIDE] <TOK> SHORT BLOCKED` line is
replayed against 1m candles in `candles.db`. For the SHORT that never opened:

    entry   = open of the block minute
    armed   = short reached +0.40% (PM-trail arm) before the stop
    stopped = adverse move reached the live stop-tighten cap (0.75%) first
    outcome = WIN / LOSS / AMBIG (armed then stopped — trail giveback decides)
              / NEVER_MOVED

Bar (pre-registered this run, disposition atrws-block-counterfactual-read):
  FLIP-CANDIDATE at n>=10 AND blocked-cohort would-win >= 50% — i.e. the gate
  would then be blocking more winners than losers and its own p=0.005 backtest
  edge has inverted live. Default at every n: KEEP. Never auto-revert — a flip
  goes to the CEO.
  AMBIG counts as NON-win in would-win% — conservative toward KEEP, the
  default. Events with no/insufficient candles are DROPPED from n and printed,
  because a silent drop would shrink the n>=10 bar on a biased subset.

Usage:
    python3 brain/analysis/atrws_blocked_counterfactual.py            # report
    python3 brain/analysis/atrws_blocked_counterfactual.py --selfcheck
"""
import argparse
import datetime as dt
import glob
import os
import re
import sqlite3
import sys
import tempfile

sys.path.insert(0, '/root/.hermes/scripts')
from paths import *  # noqa: F401,F403

LOG_GLOBS = ['/root/.hermes/logs/pipeline.log', '/root/.hermes/logs/signals.log']
EV_RE = re.compile(
    r'(20\d\d-\d\d-\d\d \d{2}:\d{2}:\d{2}).*ATR-TREND-WRONG-SIDE\] (\w+) SHORT BLOCKED')
ARM_PCT = 0.40          # PM_TRAIL_ACTIVATE_PCT (CEO_PROTECTED)
STOP_PCT = 0.75          # STOP_TIGHTEN clamp, ENFORCE=True
HORIZON_MIN = 90
MIN_N = 10
FLIP_WR = 50.0


def collect_events(log_globs=None):
    """Distinct (utc_ts_minute, token) blocked events, oldest first.

    The pipeline logger emits each block twice within the same second, so the
    key is floored to the minute — otherwise one trade counts as two.
    """
    out = set()
    for pat in (LOG_GLOBS if log_globs is None else log_globs):
        for f in glob.glob(pat):
            try:
                with open(f, errors='ignore') as fh:
                    for line in fh:
                        m = EV_RE.search(line)
                        if m:
                            ts, tok = m.group(1), m.group(2)
                            out.add((ts[:16], tok))   # YYYY-MM-DD HH:MM
            except OSError:
                continue
    return sorted(out)


def walk(token, ts_str, db_path=None, horizon=HORIZON_MIN, arm=ARM_PCT, stop=STOP_PCT):
    """Replay one blocked SHORT. None when candles are missing.

    Empty ts_str => whole-token history (selfcheck convenience).
    candles_1m.ts is the bar START, so the block timestamp is floored to its
    minute — otherwise `ts >= block_ts` silently skips the entry minute and
    anchors on the NEXT bar (measured: MNT 06:02:43 fell through to 06:03:00).
    """
    target = db_path or CANDLES_DB
    try:
        # ro: never create a stray DB; a missing file fails here instead
        db = sqlite3.connect(f'file:{target}?mode=ro', uri=True)
    except sqlite3.Error:
        return None
    try:
        if not ts_str:
            rows = db.execute("SELECT ts,open,high,low,close FROM candles_1m "
                              "WHERE token=? ORDER BY ts", (token,)).fetchall()
        else:
            for fmt in ('%Y-%m-%d %H:%M:%S', '%Y-%m-%d %H:%M'):
                try:
                    t = dt.datetime.strptime(ts_str, fmt).replace(tzinfo=dt.timezone.utc)
                    break
                except ValueError:
                    continue
            else:
                return None
            t0 = int(t.replace(second=0, microsecond=0).timestamp())
            rows = db.execute(
                "SELECT ts,open,high,low,close FROM candles_1m "
                "WHERE token=? AND ts>=? AND ts<=? ORDER BY ts",
                (token, t0, t0 + horizon * 60)).fetchall()
    except sqlite3.Error:
        return None
    finally:
        db.close()
    if len(rows) < 5 or not rows[0][1]:
        return None
    entry = rows[0][1]
    peak = worst = 0.0
    armed = stopped = False
    for _ts, _o, high, low, _c in rows:      # entry bar included: its own
        peak = max(peak, (entry - low) / entry * 100)      # excursion from open counts
        worst = max(worst, (high - entry) / entry * 100)
        if not armed and peak >= arm:
            armed = True
        if worst >= stop:
            stopped = True
            break
    if stopped and not armed:
        outcome = 'LOSS'
    elif armed and stopped:
        outcome = 'AMBIG'
    elif armed:
        outcome = 'WIN'
    else:
        outcome = 'NEVER_MOVED'
    return {'token': token, 'ts': ts_str, 'entry': entry, 'mfe': round(peak, 3),
            'mae': round(worst, 3), 'armed': armed, 'stopped': stopped,
            'outcome': outcome, 'candles': len(rows)}


def report(log_globs=None, db_path=None):
    events = collect_events(log_globs)
    rows, dropped = [], []
    for ts, tok in events:
        r = walk(tok, ts, db_path=db_path)
        (rows if r else dropped).append(r if r else (ts, tok))
    n = len(rows)
    c = {k: sum(1 for r in rows if r['outcome'] == k)
         for k in ('WIN', 'LOSS', 'AMBIG', 'NEVER_MOVED')}
    wr = 100.0 * c['WIN'] / n if n else 0.0
    print(f"ATR-TREND-WRONG-SIDE realized counterfactual  n={n}")
    for r in rows:
        print(f"  {r['ts']}  {r['token']:<6} entry={r['entry']:<12} mfe={r['mfe']:>6} "
              f"mae={r['mae']:>6} armed={str(r['armed']):<5} "
              f"stopped={str(r['stopped']):<5} -> {r['outcome']}")
    if dropped:
        # silent drops would shrink the n>=10 bar on a biased subset
        print(f"  ⚠ DROPPED {len(dropped)}/{len(events)} events with no/insufficient "
              f"candles (would NOT count toward n): "
              f"{', '.join(f'{t} {k}' for t, k in dropped)}")
    print(f"  WIN={c['WIN']} LOSS={c['LOSS']} AMBIG={c['AMBIG']} "
          f"NEVER_MOVED={c['NEVER_MOVED']}  would-win={wr:.1f}% "
          f"(FLIP bar: n>={MIN_N} AND >={FLIP_WR:.0f}%; AMBIG counts as non-win)")
    if n < MIN_N:
        verdict = 'COLLECTING'
        print(f"  VERDICT: COLLECTING — n={n} < {MIN_N}. KEEP gate "
              f"(p=0.005 backtest stands; n={n} cannot overturn it).")
    elif wr >= FLIP_WR:
        verdict = 'FLIP-CANDIDATE'
        print("  VERDICT: FLIP-CANDIDATE — blocked cohort would-win >=50% live; "
              "present to CEO, do NOT auto-revert.")
    else:
        verdict = 'KEEP'
        print("  VERDICT: KEEP — live blocked cohort still loses as backtested.")
    return {'n': n, **c, 'would_win_pct': round(wr, 1), 'verdict': verdict}


def selfcheck():
    """Synthetic fixtures: 4 outcome branches + minute-floor + edge cases."""
    tmp = os.path.join(tempfile.mkdtemp(), 'candles.db')
    db = sqlite3.connect(tmp)
    db.execute("CREATE TABLE candles_1m(token TEXT, ts INTEGER, open, high, low, "
               "close, volume, is_closed)")
    t0 = 1_800_000_000            # minute- and second-aligned
    assert t0 % 60 == 0
    for i in range(60):
        down = 100 * (1 - 0.01 * i / 60)
        db.execute("INSERT INTO candles_1m VALUES(?,?,?,?,?,?,1,1)",
                   ('WIN', t0 + i * 60, 100, 100, down, down))
        up = 100 * (1 + 0.01 * i / 60)
        db.execute("INSERT INTO candles_1m VALUES(?,?,?,?,?,?,1,1)",
                   ('LOSS', t0 + i * 60, 100, up, 100, up))
        if i < 30:
            p = 100 * (1 - 0.006 * i / 30)      # down 0.6% -> arms at 0.40
            hi, lo = 100, p
        else:
            p = 100 * (1 - 0.006 + 0.016 * (i - 30) / 30)  # then up through entry to +0.95
            hi, lo = p, 99.4
        db.execute("INSERT INTO candles_1m VALUES(?,?,?,?,?,?,1,1)",
                   ('AMBIG', t0 + i * 60, 100, hi, lo, p))
        db.execute("INSERT INTO candles_1m VALUES(?,?,?,?,?,?,1,1)",
                   ('NEVER_MOVED', t0 + i * 60, 100, 100.001, 99.999, 100.0))
    # FLOOR: entry-minute bar open=100, NEXT bar open=200. A walk that fails to
    # floor the block ts would anchor on 200 and report a totally different entry.
    db.execute("INSERT INTO candles_1m VALUES(?,?,?,?,?,?,1,1)", ('FLOOR', t0, 100, 100, 100, 100))
    for i in range(1, 60):
        db.execute("INSERT INTO candles_1m VALUES(?,?,?,?,?,?,1,1)",
                   ('FLOOR', t0 + i * 60, 200, 200, 200, 200))
    db.commit()
    db.close()

    # block ts 43s into the minute -> must floor to t0, entry must be 100
    ts_mid = dt.datetime.fromtimestamp(t0 + 43, dt.timezone.utc).strftime('%Y-%m-%d %H:%M:%S')
    for tok, want in (('WIN', 'WIN'), ('LOSS', 'LOSS'),
                      ('AMBIG', 'AMBIG'), ('NEVER_MOVED', 'NEVER_MOVED')):
        got = walk(tok, ts_mid, db_path=tmp)
        assert got and got['outcome'] == want, f"{tok}: expected {want}, got {got}"
    fl = walk('FLOOR', ts_mid, db_path=tmp)
    assert fl and fl['entry'] == 100, f"minute-floor failed: {fl}"
    # empty ts_str -> whole-history branch still works
    assert walk('WIN', '', db_path=tmp)['outcome'] == 'WIN', "whole-history branch failed"
    # unparseable ts and unknown token must return None, not raise
    assert walk('WIN', 'not-a-date', db_path=tmp) is None, "bad ts must be None"
    assert walk('NO_SUCH_TOKEN', ts_mid, db_path=tmp) is None, "unknown token must be None"
    # missing DB must return None, not create a stray file
    ghost = os.path.join(tempfile.mkdtemp(), 'absent.db')
    assert walk('WIN', ts_mid, db_path=ghost) is None, "missing DB must be None"
    assert not os.path.exists(ghost), "read-only connect must not create a stray DB"
    # empty log glob -> no events, n=0 report
    assert collect_events([]) == [], "collect_events on empty glob must be []"
    assert report(log_globs=[], db_path=tmp)['n'] == 0, "report must be 0 on no events"
    print("selfcheck PASS (WIN/LOSS/AMBIG/NEVER_MOVED + minute-floor + bad-ts "
          "+ unknown-token + missing-DB-no-create + empty-glob + n=0)")
    return 0


if __name__ == '__main__':
    ap = argparse.ArgumentParser()
    ap.add_argument('--selfcheck', action='store_true')
    a = ap.parse_args()
    sys.exit(selfcheck()) if a.selfcheck else report()
