#!/usr/bin/env python3
"""CONTINUUM-BLOCK/BULL shadow-first removal review — formal read.

The gate was removed shadow-first 2026-11-20 (standalone-bypass allowed). This
script joins the [CONTINUUM-{BLOCK,BULL}-SHADOW-REMOVAL] WOULD-BLOCK log lines to
PostgreSQL trades that were ADMITTED (i.e. actually opened) for the same
token+direction within 30 minutes AFTER the would-block event, so the removal can
be scored: if admitted trades underperform, the removal was wrong.

Why this file exists: brain_auditor #336 (2026-12-03) ran this join in-session and
the producer script was never persisted, and pipeline.log rotates ~every 6 days, so
the 11-20..11-26 window is unrecoverable (flagged as a side-find). Persisting the
join + a durable jsonl is the fix. See checkpoint `continuum-removal-review-20261204`.

Usage:
    python3 brain/analysis/continuum_removal_review.py --selfcheck
    python3 brain/analysis/continuum_removal_review.py [--log PATH] [--out PATH]

Units guard: pnl is SUM(pnl_usdt) - SUM(fees.fee_total) (fee-net), never pnl_pct.
"""
import json
import os
import re
import sys
from datetime import datetime, timedelta

sys.path.insert(0, '/root/.hermes/scripts')

LOG = '/root/.hermes/logs/pipeline.log'
OUT = '/root/.hermes/data/continuum_removal_review.json'
# dedup key granularity: the gate re-emits the same WOULD-BLOCK every poll cycle,
# so token|dir|event-minute collapses repeats without hiding distinct would-blocks.
RE = re.compile(
    r'^(\d{4}-\d{2}-\d{2} \d{2}:\d{2}:\d{2}).*?\[CONTINUUM-(BLOCK|BULL)-SHADOW-REMOVAL\]'
    r'\s+(\S+)\s+(LONG|SHORT)\s+WOULD-BLOCK'
)
WINDOW_MIN = 30  # admitted-trade join window (minutes after the would-block event)


def parse_log(path):
    """-> list of dicts {ts, kind, token, dir} deduped on token|dir|minute."""
    seen = set()
    rows = []
    with open(path, errors='replace') as f:
        for line in f:
            m = RE.match(line)
            if not m:
                continue
            ts_s, kind, token, direction = m.groups()
            ts = datetime.strptime(ts_s, '%Y-%m-%d %H:%M:%S')
            key = (token, direction, ts.strftime('%Y-%m-%d %H:%M'))
            if key in seen:
                continue
            seen.add(key)
            rows.append({'ts': ts, 'kind': kind, 'token': token, 'dir': direction})
    return rows


def join_trades(events):
    """Admitted trades = PG trade same token+dir opened in [ts, ts+WINDOW_MIN].

    DEDUP BY trade_id (brain_auditor #342): the event stream is already deduped on
    token|dir|minute, but distinct minutes map to the SAME admitted trade (CELO
    06:41..06:45 -> one trade #17258), so without this the summary counted one
    trade 5x (11 rows -> 5 distinct, net 0.39 -> 0.23). Same class as the
    gate-shadow-dedup-convention multi-count.
    """
    import psycopg2
    if not events:
        return []
    conn = psycopg2.connect(host='/var/run/postgresql', database='brain', user='postgres')
    cur = conn.cursor()
    out = []
    for ev in events:
        lo = ev['ts']
        hi = ev['ts'] + timedelta(minutes=WINDOW_MIN)
        cur.execute(
            """SELECT id, signal, pnl_usdt, (fees::json->>'fee_total')::numeric,
                      volatility_regime, open_time, exit_reason, mfe_pct
               FROM trades
               WHERE status='closed' AND token=%s AND direction=%s
                 AND open_time >= %s AND open_time <= %s
               ORDER BY open_time LIMIT 1""",
            (ev['token'], ev['dir'], lo, hi))
        r = cur.fetchone()
        if not r:
            continue
        fee = float(r[3]) if r[3] is not None else 0.0
        out.append({
            'kind': ev['kind'], 'token': ev['token'], 'dir': ev['dir'],
            'event_ts': ev['ts'].isoformat(),
            'trade_id': r[0], 'signal': r[1],
            'pnl_usdt': float(r[2]), 'fee': fee,
            'net': float(r[2]) - fee,
            'regime': r[4], 'open': str(r[5]), 'exit': r[6],
            'mfe': float(r[7]) if r[7] is not None else None,
        })
    conn.close()
    return dedup_trades(out)


def dedup_trades(rows):
    """First row per trade_id wins — see join_trades docstring."""
    seen = set()
    out = []
    for r in rows:
        tid = r.get('trade_id')
        if tid in seen:
            continue
        seen.add(tid)
        out.append(r)
    return out


def summarize(rows):
    n = len(rows)
    if not n:
        return {'n': 0}
    wins = sum(1 for r in rows if r['net'] > 0)
    kinds = {}
    for r in rows:
        k = kinds.setdefault(r['kind'], {'n': 0, 'net': 0.0, 'w': 0})
        k['n'] += 1
        k['net'] += r['net']
        k['w'] += 1 if r['net'] > 0 else 0
    for k in kinds.values():
        k['net'] = round(k['net'], 3)
        k['wr'] = round(100.0 * k['w'] / k['n'], 1)
    return {
        'n': n,
        'net': round(sum(r['net'] for r in rows), 3),
        'wr': round(100.0 * wins / n, 1),
        'by_kind': kinds,
        'exit_mix': {e: sum(1 for r in rows if r['exit'] == e)
                     for e in sorted({r['exit'] for r in rows if r['exit']})},
    }


def selfcheck():
    line = ('2026-12-04 00:09:00   \U0001f4ca [CONTINUUM-BLOCK-SHADOW-REMOVAL] PAXG LONG '
            'WOULD-BLOCK (BTC bearish structure) — gate removed shadow-first 2026-11-20, '
            'standalone-bypass allowed; review 2026-12-04\n')
    m = RE.match(line)
    assert m, 'regex must match a real CONTINUUM BLOCK line'
    assert m.group(2) == 'BLOCK' and m.group(3) == 'PAXG' and m.group(4) == 'LONG'
    bull = line.replace('BLOCK-SHADOW', 'BULL-SHADOW')
    m2 = RE.match(bull)
    assert m2 and m2.group(2) == 'BULL', 'BULL variant must parse too'
    assert not RE.match('2026-12-04 00:09:00   [CONTINUUM-OVERRIDE] X LONG ...'), \
        'other continuum tags must not match'
    s = summarize([{'kind': 'BLOCK', 'net': 0.05, 'exit': 'profit-monster-trail'},
                   {'kind': 'BULL', 'net': -0.02, 'exit': 'atr_sl_hit'}])
    assert s['n'] == 2 and s['net'] == 0.03 and s['wr'] == 50.0, s
    # multi-count guard: 5 events -> one trade must summarize as n=1 net=0.01
    dup = dedup_trades([{'trade_id': 17258, 'kind': 'BULL', 'net': 0.01,
                         'exit': 'profit-monster-trail'}] * 5
                       + [{'trade_id': 17261, 'kind': 'BULL', 'net': 0.06,
                           'exit': 'profit-monster-trail'}])
    assert len(dup) == 2, dup
    s2 = summarize(dup)
    assert s2['n'] == 2 and s2['net'] == 0.07, s2
    print('selfcheck PASS')
    return 0


def main(argv):
    if '--selfcheck' in argv:
        return selfcheck()
    log = LOG
    if '--log' in argv:
        log = argv[argv.index('--log') + 1]
    out = OUT
    if '--out' in argv:
        out = argv[argv.index('--out') + 1]
    events = parse_log(log)
    rows = join_trades(events)
    summary = summarize(rows)
    payload = {
        'generated': datetime.utcnow().isoformat() + 'Z',
        'log': log,
        'log_lines_parsed_first': str(events[0]['ts']) if events else None,
        'log_lines_parsed_last': str(events[-1]['ts']) if events else None,
        'would_block_events_dedup': len(events),
        'admitted_join': summary,
        'rows': rows,
        'note': ('window begins at the live pipeline.log rotation point; earlier days are '
                 'lost unless an archive exists. dedup = token|dir|event-minute because the '
                 'gate re-emits every poll cycle.'),
    }
    os.makedirs(os.path.dirname(out), exist_ok=True)
    tmp = out + '.tmp'
    with open(tmp, 'w') as f:
        json.dump(payload, f, indent=2, default=str)
    os.replace(tmp, out)
    print(f"events={len(events)} admitted={summary.get('n')} "
          f"net={summary.get('net')} wr={summary.get('wr')} -> {out}")
    for k, v in (summary.get('by_kind') or {}).items():
        print(f"  {k}: n={v['n']} net={v['net']} wr={v['wr']}")
    return 0


if __name__ == '__main__':
    raise SystemExit(main(sys.argv[1:]))
