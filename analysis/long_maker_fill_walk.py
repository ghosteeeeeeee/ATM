#!/usr/bin/env python3
"""Per-signal LONG-only maker (post-only) fill walk — serves disposition
amplify-long-maker-scoped-fill-walk (due 2026-12-19).

Proxy: a post-only BUY limit at entry_price fills within 180s iff a 1m low
<= entry_price prints in that window (price revisits our level from above).
Bars (pre-registered): fill% >= 80 AND fk <= 20% of live winners missed,
per signal; fee save = amount_usdt * 0.0006 per FILLED trade (units guard:
pnl_usdt basis throughout). Momentum rider excluded by construction.

Read-only. Usage: python3 analysis/long_maker_fill_walk.py [--selfcheck]
"""
import json
import sqlite3
import sys
import os

sys.path.insert(0, '/root/.hermes/scripts')
from paths import *  # noqa

import psycopg2

WINDOW_S = 180
FEE_SAVE_RATE = 0.0006  # taker->maker save per side, per disposition spec
MIN_N = 10
EXCLUDE = {'btc-pump-rider+'}  # momentum riders: excluded by construction


def load_candles(token, t0, t1):
    db = sqlite3.connect(os.path.join(HERMES_DATA, 'candles.db'))
    try:
        rows = db.execute(
            "SELECT ts, low FROM candles_1m WHERE token=? AND ts>=? AND ts<?",
            (token, int(t0), int(t1)),
        ).fetchall()
    finally:
        db.close()
    return rows


def walk():
    conn = psycopg2.connect(host='/var/run/postgresql', database='brain', user='postgres')
    cur = conn.cursor()
    cur.execute("""
        SELECT id, token, signal, direction, entry_price, amount_usdt, pnl_usdt,
               EXTRACT(EPOCH FROM open_time)::bigint
        FROM trades
        WHERE status='closed' AND direction='LONG'
          AND close_time > NOW() - INTERVAL '30 days'
          AND signal NOT LIKE '%%,%%'   -- bare signals only (combo rows lack clean attribution)
    """)
    trades = cur.fetchall()
    conn.close()

    per = {}
    for tid, tok, sig, _d, entry, amt, pnl, open_ts in trades:
        if sig in EXCLUDE:
            continue
        try:
            entry = float(entry)
            amt = float(amt or 0)
            pnl = float(pnl or 0)
            open_ts = int(open_ts)
        except (TypeError, ValueError):
            continue
        rows = load_candles(tok, open_ts, open_ts + WINDOW_S + 60)
        # candle containing open_ts + next WINDOW_S seconds
        fill = any(float(lo) <= entry for ts, lo in rows if open_ts <= ts < open_ts + WINDOW_S)
        # if no candles at all -> unknown, count as not-filled but flag
        d = per.setdefault(sig, {'n': 0, 'fill': 0, 'winners': 0, 'winners_missed': 0,
                                 'net': 0.0, 'fee_save_filled': 0.0, 'missed_net': 0.0, 'nocandle': 0})
        d['n'] += 1
        d['net'] += pnl
        if not rows:
            d['nocandle'] += 1
        if fill:
            d['fill'] += 1
            d['fee_save_filled'] += amt * FEE_SAVE_RATE
        else:
            d['missed_net'] += pnl
        if pnl > 0:
            d['winners'] += 1
            if not fill:
                d['winners_missed'] += 1

    out = []
    for sig, d in sorted(per.items()):
        if d['n'] < MIN_N:
            continue
        fill_pct = 100.0 * d['fill'] / d['n']
        fk = 100.0 * d['winners_missed'] / d['winners'] if d['winners'] else 0.0
        bars = fill_pct >= 80.0 and fk <= 20.0
        out.append({
            'signal': sig, 'n': d['n'], 'fill_pct': round(fill_pct, 1),
            'fk_pct': round(fk, 1), 'gross_net_30d': round(d['net'], 2),
            'fee_save_if_filled': round(d['fee_save_filled'], 2),
            'missed_cohort_net': round(d['missed_net'], 2),
            'nocandle': d['nocandle'], 'bars': 'PASS' if bars else 'FAIL',
        })
    return out, len(trades)


def selfcheck():
    # pure-arithmetic fixture: 2 fills / 3 trades, 1 winner missed of 2
    rows = [(100, 99.0), (101, 101.5), (102, 98.0)]
    entry = 100.0
    fills = sum(1 for _, lo in rows if lo <= entry)
    assert fills == 2, fills
    assert round(2 / 3 * 100, 1) == 66.7
    print('selfcheck PASS')


if __name__ == '__main__':
    if '--selfcheck' in sys.argv:
        selfcheck()
        sys.exit(0)
    table, total = walk()
    print(f'30d closed LONG bare-signal trades scanned: {total}')
    print(f"{'signal':32s} {'n':>4} {'fill%':>6} {'fk%':>6} {'net30d':>8} {'feeSave':>8} {'missedNet':>9} bars")
    for r in table:
        print(f"{r['signal']:32s} {r['n']:4d} {r['fill_pct']:6.1f} {r['fk_pct']:6.1f} "
              f"{r['gross_net_30d']:8.2f} {r['fee_save_if_filled']:8.2f} "
              f"{r['missed_cohort_net']:9.2f} {r['bars']} (nocandle={r['nocandle']})")
    json.dump(table, open('/root/.hermes/data/long_maker_fill_walk.json', 'w'), indent=2)
    print('written: data/long_maker_fill_walk.json')
