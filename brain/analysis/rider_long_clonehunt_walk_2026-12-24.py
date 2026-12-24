#!/usr/bin/env python3
"""rider-LONG blocked-cohort clone-hunt walk (amplify-rider-long-clonehunt-reopen,
due 2026-12-24, brain_auditor #424).

Disposition bars (parent amplify-rider-extreme-clonehunt, UNCHANGED):
  (i)   tok_n >= 50 on PRIMARY fwd_4h dedup gate|token|direction|UTC-day
  (ii)  split-half SAME-SIGN (fwd_4h mean, older/newer by closed_at median)
  (iii) 1m candle walk >= +$1.00/30d in pnl_usdt units (#193 units rule)
  (iv)  fk < 20%  -> admit-only relaxation: fk = 0 by construction

Mechanics copied from brain/analysis/gatesearm_clonehunt_2026-12-05.py
(validated): entry = OPEN of first closed 5m candle >= blocked_at; arm test
30x5m +0.40/-0.40; arm winners -> pm_trail on 1m; arm losers priced at -0.40.
pnl_usdt = move% * 11.10 / 100; fee 0.01247/trade. NOT price-move-as-money.

Cohort: gate_shadow events outcome_signal='btc-pump-rider+', direction='LONG',
closed=1, blocked_at >= now-30d.

Usage:
  python3 brain/analysis/rider_long_clonehunt_walk_2026-12-24.py [--selfcheck]
"""
import math
import os
import sqlite3
import sys
from collections import Counter
from datetime import datetime, timedelta, timezone

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)),
                                '..', '..', 'scripts'))
from paths import CANDLES_DB  # noqa: E402

GATE_DB = '/root/.hermes/brain/gate_shadow.db'
# preread cohorts (12-17) + BTC-CRASH named in the parent pre-reg
GATES = ('CONFLUENCE-GATE-BLOCK', 'RR-ENGINE', 'SPIKE-FILTER',
         'LONG-RSI-CEILING', 'PUMP-CHAIN-RSI-MAX', 'BTC-CRASH')
ARM = 0.40
ADV = 0.40
HOLD_5M = 30
HOLD_1M = 1440
NOTIONAL = 11.10
FEE = 0.01247
PM_TRAIL_TIERS = [(0.0, 0.20), (1.5, 0.50), (3.0, 0.80), (5.0, 1.20)]
PM_TRAIL_MIN_HOLD = 2


def load(days=30):
    since = (datetime.now(timezone.utc) - timedelta(days=days)).strftime(
        '%Y-%m-%d %H:%M:%S')
    con = sqlite3.connect(f'file:{GATE_DB}?mode=ro', uri=True)
    try:
        rows = con.execute(
            f"""SELECT gate, token, direction, blocked_at, closed_at, fwd_4h
                FROM events
                WHERE gate IN ({','.join('?' * len(GATES))})
                  AND outcome_signal='btc-pump-rider+' AND direction='LONG'
                  AND closed=1 AND fwd_4h IS NOT NULL AND blocked_at >= ?
                ORDER BY blocked_at""", (*GATES, since)).fetchall()
    finally:
        con.close()
    out = []
    for gate, tok, direc, blocked, closed, fwd in rows:
        ts = datetime.strptime(blocked[:19], '%Y-%m-%d %H:%M:%S').replace(
            tzinfo=timezone.utc).timestamp()
        out.append({'gate': gate, 'token': tok.upper(),
                    'direction': direc.upper(), 'ts': ts,
                    'closed': closed, 'fwd': float(fwd)})
    return out


def bar_i(rows):
    """dedup gate|token|direction|UTC-day on blocked_at day."""
    seen = set()
    for r in sorted(rows, key=lambda x: x['ts']):
        day = datetime.fromtimestamp(r['ts'], timezone.utc).strftime('%Y-%m-%d')
        seen.add((r['gate'], r['token'], r['direction'], day))
    return len(seen)


def bar_ii(rows):
    """split-half same-sign on fwd_4h mean, per gate."""
    out = {}
    for g in GATES:
        gr = sorted([r for r in rows if r['gate'] == g], key=lambda x: x['ts'])
        if len(gr) < 20:
            out[g] = None
            continue
        mid = len(gr) // 2
        halves = []
        for part in (gr[:mid], gr[mid:]):
            if not part:
                halves.append(None)
                continue
            halves.append((len(part), sum(r['fwd'] for r in part) / len(part)))
        out[g] = halves
    return out


def entry_5m(token, ts):
    con = sqlite3.connect(CANDLES_DB, timeout=10)
    try:
        start = int(math.ceil(ts / 300) * 300) if ts % 300 else int(ts)
        row = con.execute(
            "SELECT ts, open FROM candles_5m WHERE token=? AND ts>=? "
            "ORDER BY ts ASC LIMIT 1", (token, start)).fetchone()
        if not row or row[0] + 300 > datetime.now(timezone.utc).timestamp():
            return None, None
        return float(row[0]), float(row[1])
    finally:
        con.close()


def arm_test_5m(token, entry_ts, entry_px):
    con = sqlite3.connect(CANDLES_DB, timeout=10)
    try:
        rows = con.execute(
            "SELECT high, low FROM candles_5m WHERE token=? AND ts>=? "
            "ORDER BY ts ASC LIMIT ?", (token, int(entry_ts), HOLD_5M)
        ).fetchall()
    finally:
        con.close()
    if not rows:
        return 'no_candles'
    for hi, lo in rows:
        fav = (hi / entry_px - 1) * 100
        adv = (1 - lo / entry_px) * 100
        if fav >= ARM:
            return 'WIN'
        if adv >= ADV:
            return 'LOSS'
    return 'LOSS'


def pm_trail_1m(token, entry_ts, entry_px):
    con = sqlite3.connect(CANDLES_DB, timeout=10)
    try:
        rows = con.execute(
            "SELECT ts, high, low, close FROM candles_1m WHERE token=? AND ts>=? "
            "ORDER BY ts ASC LIMIT ?", (token, int(entry_ts), HOLD_1M)
        ).fetchall()
    finally:
        con.close()
    if not rows:
        return None, 'no_candles'
    peak, active, act_idx = entry_px, False, None
    for i, (_ts, hi, lo, cl) in enumerate(rows):
        peak = max(peak, hi)
        cur = (cl / entry_px - 1) * 100
        if not active and cur >= ARM:
            active, act_idx = True, i
        if active and (i - act_idx) >= PM_TRAIL_MIN_HOLD:
            peak_profit = (peak / entry_px - 1) * 100
            dist = PM_TRAIL_TIERS[0][1]
            for thr, d in PM_TRAIL_TIERS:
                if peak_profit >= thr:
                    dist = d
            if lo <= peak * (1 - dist / 100):
                return (peak * (1 - dist / 100) / entry_px - 1) * 100, 'trail'
    last = rows[-1][3]
    return (last / entry_px - 1) * 100, 'timeout'


def walk(ev):
    e_ts, e_px = entry_5m(ev['token'], ev['ts'])
    if e_ts is None:
        return None
    arm = arm_test_5m(ev['token'], e_ts, e_px)
    if arm == 'no_candles':
        return None
    if arm == 'WIN':
        move, why = pm_trail_1m(ev['token'], e_ts, e_px)
        if move is None:
            return None
    else:
        move, why = -ADV, 'arm_stop'
    return {'gate': ev['gate'], 'token': ev['token'], 'ts': ev['ts'],
            'arm': arm, 'move': move, 'pnl': move * NOTIONAL / 100,
            'exit': why}


def windows(rows):
    now = datetime.now(timezone.utc).timestamp()
    out = {}
    for d in (7, 14, 30):
        sel = [r for r in rows if r['ts'] >= now - d * 86400]
        out[f'n{d}'] = len(sel)
        out[f'w{d}'] = round(sum(r['pnl'] for r in sel) - FEE * len(sel), 2)
    return out


def main():
    rows = load()
    print(f"rider-LONG blocked events 30d: {len(rows)}")
    print("\n=== bar (i) tok_n dedup gate|token|dir|day (need >=50) ===")
    clears = []
    for g in GATES:
        gr = [r for r in rows if r['gate'] == g]
        n = bar_i(gr)
        print(f"  {g}: tok_n={n} {'PASS' if n >= 50 else 'fail'}")
        if n >= 50:
            clears.append(g)

    print("\n=== bar (ii) split-half fwd_4h same-sign ===")
    b2 = bar_ii(rows)
    for g, h in b2.items():
        if h is None or h[0] is None or h[1] is None:
            print(f"  {g}: n<20 skip")
            continue
        (n1, m1), (n2, m2) = h
        same = (m1 > 0) == (m2 > 0) and m1 != 0 and m2 != 0
        print(f"  {g}: older n={n1} fwd={m1:+.3f} / newer n={n2} fwd={m2:+.3f} "
              f"-> {'SAME-SIGN' if same else 'FAIL'}")

    print("\n=== bar (iii) 1m/5m candle walk, pnl_usdt units ===")
    # walk the bar-i clearing gate(s); if none, walk all preread gates anyway
    targets = clears or list(GATES)
    ship_any = False
    for g in targets:
        gr = [r for r in rows if r['gate'] == g]
        walked = [w for w in (walk(e) for e in gr) if w]
        if not walked:
            print(f"  {g}: no walked events")
            continue
        w = windows(walked)
        n = len(walked)
        armed = sum(1 for r in walked if r['arm'] == 'WIN')
        net30 = w['w30']
        same = w['n7'] > 0 and w['n14'] > 0 and w['w7'] != 0 and \
            (w['w7'] > 0) == (w['w14'] > 0) == (w['w30'] > 0)
        bars = {
            'i_tok_n>=50': bar_i(gr) >= 50,
            'ii_same_sign': same,
            'iii_net30>=$1.00': net30 >= 1.00,
            'iv_fk<20': True,
        }
        verdict = 'SHIP CANDIDATE' if all(bars.values()) else 'NO SHIP'
        if all(bars.values()):
            ship_any = True
        print(f"  {g}: n={n} arm_rate={100.0*armed/n:.1f}% "
              f"7d {w['n7']}T ${w['w7']:+.2f} / 14d {w['n14']}T ${w['w14']:+.2f} "
              f"/ 30d {w['n30']}T ${w['w30']:+.2f} | exits "
              f"{dict(Counter(r['exit'] for r in walked))}")
        print(f"    bars: {bars} -> {verdict}")
    print(f"\nOVERALL: {'SHIP CANDIDATE' if ship_any else 'NO SHIP (default fires)'}")


def selfcheck():
    assert abs((1.0 * NOTIONAL / 100) - 0.111) < 1e-9
    assert abs((-0.40 * NOTIONAL / 100) - (-0.0444)) < 1e-9
    ev = [{'gate': 'G', 'token': 'AAA', 'direction': 'LONG', 'ts': 100.0,
           'closed': '', 'fwd': 1.0},
          {'gate': 'G', 'token': 'AAA', 'direction': 'LONG', 'ts': 200.0,
           'closed': '', 'fwd': 2.0},
          {'gate': 'G', 'token': 'BBB', 'direction': 'LONG', 'ts': 50.0,
           'closed': '', 'fwd': -1.0}]
    assert bar_i(ev) == 2
    print("selfcheck PASS")


if __name__ == '__main__':
    if '--selfcheck' in sys.argv:
        selfcheck()
    else:
        main()
