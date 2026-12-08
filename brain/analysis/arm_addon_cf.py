#!/usr/bin/env python3
"""ARM-CONDITIONAL TOP-UP counterfactual walk — producer for disposition
arm-addon-pyramid-shadow STEP 0 (due 2026-12-07, owner brain_auditor #324).

Prior art: creative_improvements 2026-10-22 "pre-committed add-at-arm"
(fill-at-arm CF: 14d +$10.66 / 30d +$21.18, sign flips to -$3.22 at +0.60
fill) + #313 ARM-CONDITIONAL TOP-UP 0.25x. This walk re-derives on the
CURRENT book with OOS windows — not a from-scratch idea.

Add-on: 0.25 x base notional (amount_usdt), held from fill to the trade's
ACTUAL exit price. pnl_usdt UNITS ONLY (#193 leverage landmine):
    LONG  add_pnl = 0.25 * amount_usdt * (exit - fill) / fill
    SHORT add_pnl = 0.25 * amount_usdt * (fill - exit) / fill

Fill levels (first 1m touch in the trade's life — entry-minute bar included,
conditional: no touch = no fill, excluded from that level's cohort):
    +0.40 / +0.50 / +0.60  (entry * (1 +/- lvl))
Note: trades.trailing_activation is the arm THRESHOLD (0.004), not a
price — the arm moment IS the +0.40 first-touch, so no separate
arm-stamp variant exists.

Usage:
  python3 arm_addon_cf.py [--days 30]
  python3 arm_addon_cf.py --selfcheck
"""
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..', 'scripts'))
from paths import *
import psycopg2
import sqlite3

ADDON_MULT = 0.25   # 0.25x base notional (pre-registered #313)
LEVELS = (0.40, 0.50, 0.60)


def add_pnl(amount, fill, exit_px, direction):
    if not amount or not fill:
        return 0.0
    move = (exit_px - fill) / fill
    if direction.upper() == 'SHORT':
        move = -move
    return ADDON_MULT * float(amount) * move


def armed_trades(days):
    conn = psycopg2.connect(host='/var/run/postgresql', database='brain', user='postgres')
    cur = conn.cursor()
    cur.execute("""
        SELECT id, token, direction, entry_price, exit_price, amount_usdt,
               open_time, close_time, trailing_activation, signal
        FROM trades
        WHERE status='closed' AND trailing_activated IS TRUE
          AND close_time > NOW() - INTERVAL '%d days'
        ORDER BY close_time""" % int(days))
    rows = cur.fetchall()
    conn.close()
    return rows


def first_touch(db, token, t0, t1, level, long_):
    """First 1m bar in [t0,t1] that trades through `level`. Returns bar ts or None."""
    cur = db.cursor()
    if long_:
        cur.execute(
            'SELECT ts FROM candles_1m WHERE token=? AND ts>=? AND ts<=? AND is_closed=1 '
            'AND high>=? ORDER BY ts LIMIT 1', (token, t0, t1, level))
    else:
        cur.execute(
            'SELECT ts FROM candles_1m WHERE token=? AND ts>=? AND ts<=? AND is_closed=1 '
            'AND low<=? ORDER BY ts LIMIT 1', (token, t0, t1, level))
    r = cur.fetchone()
    return r[0] if r else None


def walk(rows):
    db = sqlite3.connect(CANDLES_DB)
    out = {lvl: {'filled': [], 'nofill': 0, 'nodata': 0} for lvl in LEVELS}
    for tid, tok, direction, entry, exit_px, amount, ot, ct, tact, sig in rows:
        entry, exit_px = float(entry), float(exit_px)
        long_ = direction.upper() == 'LONG'
        # candle overlaps entry iff ts in (open_time-60, open_time]; integer
        # seconds -> ts >= open_time-59. Without this the entry minute's bar
        # (ts < open_time) is invisible and same-minute arms read as nofill
        # (trailing_activated guarantees the touch happened).
        t0, t1 = int(ot.timestamp()) - 59, int(ct.timestamp())
        # need at least one candle in window, else nodata
        chk = db.cursor()
        chk.execute('SELECT 1 FROM candles_1m WHERE token=? AND ts>=? AND ts<=? AND is_closed=1 LIMIT 1',
                    (tok, t0, t1))
        if not chk.fetchone():
            for k in out:
                out[k]['nodata'] += 1
            continue
        for lvl in LEVELS:
            fill = entry * (1 + lvl / 100.0) if long_ else entry * (1 - lvl / 100.0)
            if first_touch(db, tok, t0, t1, fill, long_) is None:
                out[lvl]['nofill'] += 1
                continue
            out[lvl]['filled'].append((tid, tok, sig, add_pnl(amount, fill, exit_px, direction)))
    db.close()
    return out


def report(days):
    rows = armed_trades(days)
    print(f"armed closed trades last {days}d: {len(rows)}")
    if len(rows) < 100:
        print("WARN: bar (i) needs n>=100 armed decided")
    out = walk(rows)
    for key in LEVELS:
        d = out[key]
        pnls = [p for *_, p in d['filled']]
        net = sum(pnls)
        worst = min(pnls) if pnls else 0.0
        label = f"+{key:.2f}%"
        print(f"  fill {label:>10}: filled={len(pnls):4d} nofill={d['nofill']:4d} "
              f"nodata={d['nodata']:3d} net={net:+.2f} worst={worst:+.2f} "
              f"({'POS' if net > 0 else 'NEG'})")
    # same-sign windows on the +0.40 level (bar ii): recompute per close-window
    conn = psycopg2.connect(host='/var/run/postgresql', database='brain', user='postgres')
    cur = conn.cursor()
    for win in (7, 14, 30):
        if win > days:
            continue
        cur.execute("""
            SELECT id FROM trades
            WHERE status='closed' AND trailing_activated IS TRUE
              AND close_time > NOW() - INTERVAL '%d days'""" % win)
        ids = {r[0] for r in cur.fetchall()}
        for lvl in LEVELS:
            net = sum(p for tid, *_, p in out[lvl]['filled'] if tid in ids)
            n = sum(1 for tid, *_, _ in out[lvl]['filled'] if tid in ids)
            print(f"  window {win:2d}d fill +{lvl:.2f}%: n={n:3d} net={net:+.2f} "
                  f"({'POS' if net > 0 else 'NEG'})")
    conn.close()
    print("\nBAR STATUS (step 1):")
    n30 = len(out[0.40]['filled']) + out[0.40]['nofill']
    print(f"  (i) n>=100 armed decided: {'PASS' if n30 >= 100 else 'FAIL'} ({n30})")
    print("  (ii) net >= +$2.00/30d AND same-sign 7/14/30: see window lines above")
    print("  (iii) fill-sensitivity +0.40/+0.50/+0.60 — sign flip before +0.50 = NO-SHIP")
    print("  (iv) worst single-trade giveback: see worst= lines")
    print("  (v) CEO sign-off before any live sizing change — REQUIRED")


def _selfcheck():
    # units: LONG +4% move on 11.10 base -> 0.25*11.10*0.04
    assert abs(add_pnl(11.10, 100.0, 104.0, 'LONG') - 0.111) < 1e-9, add_pnl(11.10, 100.0, 104.0, 'LONG')
    # SHORT +4% favorable (fill 100 -> exit 96)
    assert abs(add_pnl(11.10, 100.0, 96.0, 'SHORT') - 0.111) < 1e-9
    # losing LONG
    assert add_pnl(11.10, 100.0, 98.0, 'LONG') < 0
    # fill-level math: 0.40 means 0.40% -> entry*(1+0.004)
    assert abs(100.0 * (1 + 0.40 / 100.0) - 100.4) < 1e-9
    assert abs(100.0 * (1 - 0.60 / 100.0) - 99.4) < 1e-9
    # touch finder on synthetic candles
    db = sqlite3.connect(':memory:')
    db.execute('CREATE TABLE candles_1m(token TEXT, ts INTEGER, open REAL, high REAL, low REAL, close REAL, volume REAL, is_closed INTEGER)')
    db.executemany('INSERT INTO candles_1m VALUES (?,?,?,?,?,?,?,1)',
                   [('T', 100, 10, 10.2, 9.9, 10.1, 1),
                    ('T', 160, 10.1, 10.5, 10.0, 10.4, 1),
                    ('T', 220, 10.4, 10.6, 10.3, 10.5, 1)])
    assert first_touch(db, 'T', 100, 300, 10.45, True) == 160
    assert first_touch(db, 'T', 100, 300, 9.95, False) == 100
    assert first_touch(db, 'T', 100, 300, 99.0, True) is None
    db.close()
    print('SELF CHECK PASS')


if __name__ == '__main__':
    if '--selfcheck' in sys.argv:
        _selfcheck()
    else:
        days = 30
        if '--days' in sys.argv:
            days = int(sys.argv[sys.argv.index('--days') + 1])
        report(days)
