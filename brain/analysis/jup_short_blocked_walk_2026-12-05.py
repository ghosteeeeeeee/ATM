#!/usr/bin/env python3
"""jup_yolo SHORT gate-blocked counterfactual walk (amplify-jup-short-walk, due 2026-12-05).

Cohort: signals.signal_type='jup_yolo_short' rows whose decision_reason starts
'blocked@approval:' (a live GATE rejected them — compaction_stale/expired are a
different class and are NOT in the cohort). Two dedup reads, reported side by side:

  token      = FIRST FIRE PER TOKEN (the literal pre-registered bar). jup_yolo_short
               only ever fires on 4 markets (SOL/HYPE/BTC/ETH), so this cohort is
               structurally capped at n=4 -> bar not evaluable as written.
  token-day  = first fire per token per UTC day (the house dedup convention used by
               every gate_shadow walk, #280). Amendment candidate — NOT a silent
               redefinition: the literal read is printed first and governs the verdict.

Exit engine = live trail family: arm fav>=0.40 (PM_TRAIL_ACTIVATE_PCT), trail at
peak-0.20 (PM_TRAIL_DISTANCE_PCT), hard stop 0.75% adverse (STOP_TIGHTEN live cap,
ENFORCE=True), max hold 120m. Sensitivity run at stop 0.85 (bbsqueeze convention).
pnl_usdt = price_move% x NOTIONAL / 100, NOTIONAL=11.10 (UNITS GUARD #193).
fk = 0 by construction (admit-only: no live trade is touched by the analysis).

Usage:
    python3 brain/analysis/jup_short_blocked_walk_2026-12-05.py [--selfcheck]
    python3 brain/analysis/jup_short_blocked_walk_2026-12-05.py [--days 30]
"""
import os
import sqlite3
import sys
from datetime import datetime, timezone

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)),
                                '..', '..', 'scripts'))
from paths import CANDLES_DB  # noqa: E402

RUNTIME_DB = '/root/.hermes/data/signals_hermes_runtime.db'
SIGNAL_TYPE = 'jup_yolo_short'
BLOCK_PREFIX = 'blocked@approval:'
ARM = 0.40
TRAIL = 0.20
HOLD = 120
NOTIONAL = 11.10
SL_PRIMARY = 0.75
SL_SENS = 0.85


def load(days=30, signal_type=SIGNAL_TYPE):
    """-> [(token, epoch, price_hint, reason)] earliest first."""
    con = sqlite3.connect(f'file:{RUNTIME_DB}?mode=ro', uri=True)
    rows = con.execute(
        f"""SELECT token, created_at, price, decision_reason FROM signals
            WHERE signal_type=? AND decision_reason LIKE '{BLOCK_PREFIX}%'
              AND created_at >= datetime('now', ?)
            ORDER BY created_at""",
        (signal_type, f'-{days} days')).fetchall()
    con.close()
    out = []
    for tok, created, px, reason in rows:
        ts = datetime.strptime(created, '%Y-%m-%d %H:%M:%S').replace(
            tzinfo=timezone.utc).timestamp()
        out.append((tok.upper(), ts, px, reason.split('|')[0].strip()
                    .replace(BLOCK_PREFIX, '')))
    return out


def dedup(rows, mode):
    if mode == 'token':
        seen, out = set(), []
        for r in rows:
            if r[0] in seen:
                continue
            seen.add(r[0])
            out.append(r)
        return out
    if mode == 'token-day':
        seen, out = set(), []
        for r in rows:
            key = (r[0], int(r[1] // 86400))
            if key in seen:
                continue
            seen.add(key)
            out.append(r)
        return out
    raise ValueError(mode)


def entry_price(token, epoch, hint):
    con = sqlite3.connect(CANDLES_DB, timeout=5)
    try:
        row = con.execute(
            "SELECT close FROM candles_1m WHERE token=? AND ts<=? "
            "ORDER BY ts DESC LIMIT 1", (token, int(epoch))).fetchone()
        return float(row[0]) if row else (float(hint) if hint else None)
    finally:
        con.close()


def walk(token, epoch, entry, direction, sl_pct):
    """-> (exit_price, reason) or (None, 'no_candles') for a SHORT entry."""
    con = sqlite3.connect(CANDLES_DB, timeout=5)
    try:
        rows = con.execute(
            "SELECT high, low, close FROM candles_1m WHERE token=? AND ts>? "
            "ORDER BY ts ASC LIMIT ?", (token, int(epoch), HOLD)).fetchall()
    finally:
        con.close()
    if not rows:
        return None, 'no_candles'
    long_side = direction.upper() == 'LONG'
    armed, peak = False, 0.0
    for hi, lo, cl in rows:
        if long_side:
            fav = (hi / entry - 1) * 100
            adv = (1 - lo / entry) * 100
        else:
            fav = (entry - lo) / entry * 100
            adv = (hi / entry - 1) * 100
        if not armed:
            if fav >= ARM:
                armed, peak = True, fav
            elif adv >= sl_pct:
                px = entry * (1 - sl_pct / 100) if long_side else entry * (1 + sl_pct / 100)
                return px, 'hard_sl'
        else:
            peak = max(peak, fav)
            if fav <= peak - TRAIL:
                off = peak - TRAIL
                px = entry * (1 + off / 100) if long_side else entry * (1 - off / 100)
                return px, 'trail'
    return rows[-1][2], 'timeout'


def evaluate(rows, sl_pct, direction='SHORT'):
    decided, skipped = [], 0
    for tok, ep, hint, reason in rows:
        px = entry_price(tok, ep, hint)
        if not px:
            skipped += 1
            continue
        xp, why = walk(tok, ep, px, direction, sl_pct)
        if xp is None:
            skipped += 1
            continue
        move = (xp / px - 1) * 100
        if direction.upper() == 'SHORT':
            move = -move
        decided.append({'token': tok, 'epoch': ep, 'reason': reason,
                        'move': move, 'pnl': move * NOTIONAL / 100,
                        'exit': why})
    return decided, skipped


def windows(decided, now=None):
    now = now or datetime.now(timezone.utc).timestamp()
    out = {}
    for d in (7, 14, 30):
        sel = [x for x in decided if x['epoch'] >= now - d * 86400]
        out[f'w{d}'] = round(sum(x['pnl'] for x in sel), 2)
        out[f'n{d}'] = len(sel)
    return out


def summarize(decided, skipped, mode, sl):
    net = round(sum(x['pnl'] for x in decided), 2)
    wins = sum(1 for x in decided if x['pnl'] > 0)
    w = windows(decided)
    signs = [(w['w7'] > 0) - (w['w7'] < 0), (w['w14'] > 0) - (w['w14'] < 0),
             (w['w30'] > 0) - (w['w30'] < 0)]
    same = w['n7'] > 0 and w['n14'] > 0 and signs[0] != 0 and signs[0] == signs[1] == signs[2]
    from collections import Counter
    return {
        'mode': mode, 'sl': sl, 'n': len(decided), 'skipped': skipped,
        'wr': round(100.0 * wins / len(decided), 1) if decided else 0.0,
        'net_pnl_usdt': net, **w,
        'same_sign_7_14_30': same,
        'exits': dict(Counter(x['exit'] for x in decided)),
        'bars_literal_n20': len(decided) >= 20,
        'bar_net_pos': net > 0,
        'bar_same_sign': same,
        'bar_fk0_admit': True,
    }


def selfcheck():
    rows = [('AAA', 1000.0, 1.0, 'short-regime-gate'),
            ('AAA', 2000.0, 1.0, 'rr-engine-hard-block'),   # same token-day -> dropped
            ('AAA', 90000.0, 1.0, 'oversold-knife'),        # next UTC day -> kept
            ('BBB', 1500.0, 1.0, 'oversold-knife')]
    assert len(dedup(rows, 'token')) == 2
    assert len(dedup(rows, 'token-day')) == 3
    # units: SHORT +1% favourable at 11.10 = +0.111
    assert abs((1.0 * NOTIONAL / 100) - 0.111) < 1e-9
    print('SELFCHECK PASS')


def main():
    if '--selfcheck' in sys.argv:
        selfcheck()
        return
    days = 30
    if '--days' in sys.argv:
        days = int(sys.argv[sys.argv.index('--days') + 1])
    rows = load(days)
    print(f'raw blocked rows={len(rows)} distinct tokens={len(set(r[0] for r in rows))} '
          f'span={datetime.fromtimestamp(rows[0][1], tz=timezone.utc):%m-%d}..'
          f'{datetime.fromtimestamp(rows[-1][1], tz=timezone.utc):%m-%d}' if rows else 'EMPTY')
    for mode in ('token', 'token-day'):
        cohort = dedup(rows, mode)
        for sl in (SL_PRIMARY, SL_SENS):
            decided, skipped = evaluate(cohort, sl)
            s = summarize(decided, skipped, mode, sl)
            verdict = ('SHIP CANDIDATE' if all([s['bars_literal_n20'], s['bar_net_pos'],
                                                 s['bar_same_sign'], s['bar_fk0_admit']])
                       else 'NO SHIP')
            print(f"\n[{mode} dedup, stop={sl}] {s}")
            print(f"  verdict: {verdict}")


if __name__ == '__main__':
    main()
