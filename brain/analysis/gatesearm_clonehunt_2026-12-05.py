#!/usr/bin/env python3
"""gatesearm profile clone-hunt (amplify-gatesearm-profile-clonehunt, due 2026-12-06).

Pre-registered measurement (shadow_disposition entry #316):
  Cohort: closed gate_shadow events, gate IN (CONFLUENCE-GATE-BLOCK, CTX-GATE),
  blocked_at >= now-30d. entry = OPEN of first closed 5m candle >= blocked_at.
  Arm test: walk 30x5m — WIN if +0.40% favorable before -0.40% adverse.
  For arm winners: pm_trail exit rules on 1m (shadow_trader._simulate_pm_trail,
  default tiers, no FLAT override, no source-bypass — source is unknown in
  gate_shadow events; both assumptions documented). Arm losers price at the
  -0.40% adverse stop.
  pnl_usdt = price_move% * NOTIONAL / 100, NOTIONAL=11.10 (UNITS GUARD #193).
  net-of-fee: subtract FEE=0.01247 per trade.
  Independent unit = token|direction (first event per pair = primary population);
  event-level arm rates reported beside it (pseudo-replication warning).

Bars (ALL must pass to ship):
  (i)   n_decided token|direction >= 20
  (ii)  arm-rate >= 50%
  (iii) pm_trail net-of-fee > 0
  (iv)  7d/14d/30d net same sign (all nonzero, equal)
  (v)   fk <= 20% of live winners — fk=0 by construction (admit-only: the
        relaxation adds fills, never touches an open/live trade)

Usage:
    python3 brain/analysis/gatesearm_clonehunt_2026-12-05.py [--selfcheck]
    python3 brain/analysis/gatesearm_clonehunt_2026-12-05.py [--days 30]
"""
import math
import os
import sqlite3
import sys
from collections import Counter, defaultdict
from datetime import datetime, timedelta, timezone

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)),
                                '..', '..', 'scripts'))
from paths import CANDLES_DB  # noqa: E402

GATE_DB = '/root/.hermes/brain/gate_shadow.db'
GATES = ('CONFLUENCE-GATE-BLOCK', 'CTX-GATE')
ARM = 0.40          # % favorable arm test + pm_trail activate
ADV = 0.40          # % adverse arm-test stop
HOLD_5M = 30        # arm-test walk length (5m candles)
HOLD_1M = 1440      # pm_trail window (minutes, shadow_trader 24h convention)
NOTIONAL = 11.10
FEE = 0.01247
PM_TRAIL_TIERS = [(0.0, 0.20), (1.5, 0.50), (3.0, 0.80), (5.0, 1.20)]
PM_TRAIL_MIN_HOLD = 2


def load_events(days=30):
    since = (datetime.now(timezone.utc) - timedelta(days=days)).strftime(
        '%Y-%m-%d %H:%M:%S')
    con = sqlite3.connect(f'file:{GATE_DB}?mode=ro', uri=True)
    try:
        rows = con.execute(
            f"""SELECT gate, token, direction, blocked_at FROM events
                WHERE gate IN ({','.join('?' * len(GATES))})
                  AND closed=1 AND blocked_at >= ?
                ORDER BY blocked_at""",
            (*GATES, since)).fetchall()
    finally:
        con.close()
    out = []
    for gate, tok, direc, blocked in rows:
        ts = datetime.strptime(blocked[:19], '%Y-%m-%d %H:%M:%S').replace(
            tzinfo=timezone.utc).timestamp()
        out.append((gate, tok.upper(), direc.upper(), ts))
    return out


def dedup_token_direction(events):
    """First event per (token, direction) — the independent unit."""
    seen, out = set(), []
    for e in sorted(events, key=lambda x: x[3]):
        key = (e[1], e[2])
        if key in seen:
            continue
        seen.add(key)
        out.append(e)
    return out


def entry_5m(token, ts):
    """OPEN of first closed 5m candle with ts >= blocked_at -> (epoch, open)."""
    con = sqlite3.connect(CANDLES_DB, timeout=10)
    try:
        row = con.execute(
            "SELECT ts, open FROM candles_5m WHERE token=? AND ts>=? "
            "ORDER BY ts ASC LIMIT 1", (token, int(math.ceil(ts / 300) * 300)
                                        if ts % 300 else int(ts))).fetchone()
        if not row:
            return None, None
        # closed = candle fully elapsed at read time
        if row[0] + 300 > datetime.now(timezone.utc).timestamp():
            return None, None
        return float(row[0]), float(row[1])
    finally:
        con.close()


def arm_test_5m(token, entry_ts, entry_px, direction):
    """30x5m walk -> ('WIN'|'LOSS'|'no_candles')."""
    con = sqlite3.connect(CANDLES_DB, timeout=10)
    try:
        # ts >= entry_ts: entry = candle OPEN, so the whole entry candle is
        # post-entry and must be walked (first run used ts> and skipped it).
        rows = con.execute(
            "SELECT high, low FROM candles_5m WHERE token=? AND ts>=? "
            "ORDER BY ts ASC LIMIT ?", (token, int(entry_ts), HOLD_5M)).fetchall()
    finally:
        con.close()
    if not rows:
        return 'no_candles'
    long_side = direction == 'LONG'
    for hi, lo in rows:
        if long_side:
            fav = (hi / entry_px - 1) * 100
            adv = (1 - lo / entry_px) * 100
        else:
            fav = (entry_px - lo) / entry_px * 100
            adv = (hi / entry_px - 1) * 100
        if fav >= ARM:
            return 'WIN'
        if adv >= ADV:
            return 'LOSS'
    return 'LOSS'  # never armed within horizon -> treated as arm-test loser


def pm_trail_1m(token, entry_ts, entry_px, direction):
    """pm_trail rules on 1m (shadow_trader._simulate_pm_trail, defaults)."""
    con = sqlite3.connect(CANDLES_DB, timeout=10)
    try:
        rows = con.execute(
            "SELECT ts, high, low, close FROM candles_1m WHERE token=? AND ts>=? "
            "ORDER BY ts ASC LIMIT ?", (token, int(entry_ts), HOLD_1M)).fetchall()
    finally:
        con.close()
    if not rows:
        return None, 'no_candles'
    long_side = direction == 'LONG'
    peak = entry_px
    active, act_idx = False, None
    for i, (ts, hi, lo, cl) in enumerate(rows):
        if long_side:
            peak = max(peak, hi)
        else:
            peak = min(peak, lo)
        cur = ((cl / entry_px - 1) * 100 if long_side
               else (entry_px / cl - 1) * 100)
        if not active and cur >= ARM:
            active, act_idx = True, i
        if active and (i - act_idx) >= PM_TRAIL_MIN_HOLD:
            peak_profit = ((peak / entry_px - 1) * 100 if long_side
                           else (entry_px / peak - 1) * 100)
            dist = PM_TRAIL_TIERS[0][1]
            for thr, d in PM_TRAIL_TIERS:
                if peak_profit >= thr:
                    dist = d
            if long_side:
                tp = peak * (1 - dist / 100)
                if lo <= tp:
                    return (tp / entry_px - 1) * 100, 'trail'
            else:
                tp = peak * (1 + dist / 100)
                if hi >= tp:
                    return (entry_px / tp - 1) * 100, 'trail'
    last = rows[-1][3]
    move = ((last / entry_px - 1) * 100 if long_side
            else (entry_px / last - 1) * 100)
    return move, 'timeout'


def walk_one(event):
    gate, token, direction, ts = event
    e_ts, e_px = entry_5m(token, ts)
    if e_ts is None:
        return None
    arm = arm_test_5m(token, e_ts, e_px, direction)
    if arm == 'no_candles':
        return None
    if arm == 'WIN':
        move, exit_why = pm_trail_1m(token, e_ts, e_px, direction)
        if move is None:
            return None
    else:
        # adverse stop: price move against entry = -0.40% for both directions
        move, exit_why = -ADV, 'arm_stop'
    pnl = move * NOTIONAL / 100
    return {'gate': gate, 'token': token, 'direction': direction, 'ts': ts,
            'arm': arm, 'move': move, 'pnl': pnl, 'exit': exit_why}


def windows(rows):
    now = datetime.now(timezone.utc).timestamp()
    out = {}
    for d in (7, 14, 30):
        sel = [r for r in rows if r['ts'] >= now - d * 86400]
        out[f'n{d}'] = len(sel)
        out[f'w{d}'] = round(sum(r['pnl'] for r in sel) - FEE * len(sel), 2)
    return out


def verdict(primary):
    if not primary:
        return 'NO DATA'
    n = len(primary)
    armed = sum(1 for r in primary if r['arm'] == 'WIN')
    arm_rate = 100.0 * armed / n
    net = round(sum(r['pnl'] for r in primary) - FEE * n, 2)
    w = windows(primary)
    signs = [(w['w7'] > 0) - (w['w7'] < 0), (w['w14'] > 0) - (w['w14'] < 0),
             (w['w30'] > 0) - (w['w30'] < 0)]
    same = w['n7'] > 0 and w['n14'] > 0 and signs[0] != 0 and signs[0] == signs[1] == signs[2]
    bars = {
        'i_n_ge_20': n >= 20,
        'ii_arm_ge_50': arm_rate >= 50.0,
        'iii_net_pos': net > 0,
        'iv_same_sign': same,
        'v_fk_0': True,  # admit-only
    }
    ship = all(bars.values())
    return {'n': n, 'arm_rate': round(arm_rate, 1), 'net_of_fee': net, **w,
            'bars': bars, 'verdict': 'SHIP CANDIDATE' if ship else 'NO SHIP',
            'exits': dict(Counter(r['exit'] for r in primary))}


def selfcheck():
    # units guard: +1% move at 11.10 = +0.111
    assert abs((1.0 * NOTIONAL / 100) - 0.111) < 1e-9
    # fee guard
    assert abs((0.111 - FEE) - (0.111 - 0.01247)) < 1e-9
    # dedup: first per token|direction by ts
    ev = [('G', 'AAA', 'LONG', 100.0), ('G', 'AAA', 'LONG', 200.0),
          ('G', 'AAA', 'SHORT', 150.0), ('G', 'BBB', 'LONG', 50.0)]
    d = dedup_token_direction(ev)
    assert len(d) == 3 and d[0][3] == 50.0
    # arm-stop pricing: -0.40% at 11.10 = -0.0444
    assert abs((-0.40 * NOTIONAL / 100) - (-0.0444)) < 1e-9
    # window signs logic
    now = datetime.now(timezone.utc).timestamp()
    rows = [{'ts': now - 1000, 'pnl': 0.1, 'arm': 'WIN'}]
    w = windows(rows)
    assert w['n7'] == 1 and w['w7'] == round(0.1 - FEE, 2)
    print('SELFCHECK PASS')


def main():
    if '--selfcheck' in sys.argv:
        selfcheck()
        return
    days = 30
    if '--days' in sys.argv:
        days = int(sys.argv[sys.argv.index('--days') + 1])
    events = load_events(days)
    print(f'cohort: closed events in {days}d = {len(events)} '
          f'({dict(Counter(e[0] for e in events))})')
    if not events:
        print('EMPTY'); return

    # event-level arm test only (cheap) for per-gate rates
    print('\n--- event-level arm test (30x5m, pseudo-replicated — see tok_n) ---')
    per = defaultdict(lambda: {'decided': 0, 'armed': 0, 'skipped': 0})
    for e in events:
        e_ts, e_px = entry_5m(e[1], e[3])
        if e_ts is None:
            per[(e[0], e[2])]['skipped'] += 1
            continue
        arm = arm_test_5m(e[1], e_ts, e_px, e[2])
        if arm == 'no_candles':
            per[(e[0], e[2])]['skipped'] += 1
            continue
        per[(e[0], e[2])]['decided'] += 1
        if arm == 'WIN':
            per[(e[0], e[2])]['armed'] += 1
    for k in sorted(per):
        v = per[k]
        rate = (100.0 * v['armed'] / v['decided']) if v['decided'] else 0.0
        print(f'  {k[0]:24s} {k[1]:5s} decided={v["decided"]:5d} '
              f'armed={v["armed"]:5d} arm_rate={rate:5.1f}% skip={v["skipped"]}')

    # primary: token|direction dedup, full walk (arm + pm_trail)
    primary_events = dedup_token_direction(events)
    print(f'\n--- primary walk: token|direction dedup n={len(primary_events)} ---')
    primary, skipped = [], 0
    for i, e in enumerate(primary_events):
        r = walk_one(e)
        if r is None:
            skipped += 1
            continue
        primary.append(r)
        if (i + 1) % 50 == 0:
            print(f'  ... {i+1}/{len(primary_events)}')
    s = verdict(primary)
    print(f'\nPRIMARY (token|direction): skipped={skipped} {s}')
    print(f'  fk=0 (admit-only) -> bar v PASS by construction')
    # decay check (robustness, not a pre-registered bar): half-splits by ts
    if len(primary) >= 10:
        half = sorted(primary, key=lambda r: r['ts'])
        mid = len(half) // 2
        h1, h2 = half[:mid], half[mid:]
        print(f'  half-split net: h1(n={len(h1)}) '
              f'{round(sum(r["pnl"] for r in h1) - FEE * len(h1), 2)} / '
              f'h2(n={len(h2)}) '
              f'{round(sum(r["pnl"] for r in h2) - FEE * len(h2), 2)}')
    # robustness for bar (iv): window-dedup populations (first event per
    # token|direction WITHIN each window — primary dedup is first-ever, which
    # starves the 7d/14d windows to newly-seen pairs only)
    now = datetime.now(timezone.utc).timestamp()
    for d in (7, 14):
        sel_events = [e for e in events if e[3] >= now - d * 86400]
        wpop = dedup_token_direction(sel_events)
        wrows, wskip = [], 0
        for e in wpop:
            r = walk_one(e)
            if r is None:
                wskip += 1
                continue
            wrows.append(r)
        net = round(sum(r['pnl'] for r in wrows) - FEE * len(wrows), 2)
        armr = (100.0 * sum(1 for r in wrows if r['arm'] == 'WIN') / len(wrows)
                if wrows else 0.0)
        print(f'  window-dedup {d}d: n={len(wrows)} skip={wskip} '
              f'net={net} arm_rate={round(armr, 1)}%')
    print(f'  verdict: {s["verdict"]}')


if __name__ == '__main__':
    main()
