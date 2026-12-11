#!/usr/bin/env python3
"""jup_yolo LONG blocked@approval counterfactual walk — deadline re-read for
amplify-jup-long-blocked-clonehunt-normal (due 2026-12-12).

Reuses the proven jup_short_blocked_walk_2026-12-05 machinery (load/dedup/walk/
entry_price/windows) via importlib with direction=LONG; adds the per-gate scoped
legs the bar requires (one gate per proposal, >= +$0.50 with own 7d same-sign).

Bars (from the disposition entry):
  (i)   token-day dedup decided n >= 20
  (ii)  net pnl_usdt >= +$1.00/30d (units guard #193, NOTIONAL=11.10)
  (iii) 7d/14d/30d same-sign
  (iv)  per-gate scoped leg >= +$0.50 with its own 7d same-sign
  (v)   fk: admit-only -> no live trade touched (fk=0 by construction)
  (vi)  review sign-off (CEO)

Usage:
    python3 brain/analysis/jup_long_blocked_walk_2026-12-11.py [--selfcheck]
    python3 brain/analysis/jup_long_blocked_walk_2026-12-11.py [--days 30]
"""
import importlib.util
import os
import sys
from collections import Counter, defaultdict
from datetime import datetime, timezone

_HERE = os.path.dirname(os.path.abspath(__file__))
_spec = importlib.util.spec_from_file_location(
    'jup_walk_base', os.path.join(_HERE, 'jup_short_blocked_walk_2026-12-05.py'))
base = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(base)

SIGNAL_TYPE = 'jup_yolo_long'
DIRECTION = 'LONG'
SL_PRIMARY = base.SL_PRIMARY   # 0.75
SL_SENS = base.SL_SENS         # 0.85


def gates(reason):
    """decision_reason 'blocked@approval: long-rsi-ceiling | ...' -> 'long-rsi-ceiling'."""
    r = reason.split('|')[0].strip()
    if r.startswith('blocked@approval:'):
        r = r.replace('blocked@approval:', '', 1).strip()
    return r or 'unknown'


def per_gate(rows, sl, min_n=10):
    """Scoped legs: for ONE gate, its own blocks only, token-day dedup WITHIN the
    gate (an exemption touches only that gate's rows — global dedup would attribute
    each token-day to whichever gate fired first and understate n).
    min_n guard: the registered bar has no per-gate n limb, but an n=1 leg can
    clear +$0.50 trivially — floor at 10 (house cell norm); current legs are n>=27
    so this cannot flip the 12-11 verdict."""
    by = defaultdict(list)
    for tok, ts, px, reason in rows:
        by[gates(reason)].append((tok, ts, px, reason))
    out = {}
    for g, grows in by.items():
        cohort = base.dedup(grows, 'token-day')
        decided, skipped = base.evaluate(cohort, sl, direction=DIRECTION)
        if not decided or len(decided) < min_n:
            out[g] = {'n': len(decided) if decided else 0, 'wr': 0.0, 'net30': 0.0,
                      'net7': 0.0, 'net14': 0.0, 'same_sign_7_14_30': False}
            continue
        w = base.windows(decided)
        wins = sum(1 for x in decided if x['pnl'] > 0)
        sign = lambda v: (v > 0) - (v < 0)
        out[g] = {
            'n': len(decided),
            'wr': round(100.0 * wins / len(decided), 1),
            'net30': round(sum(x['pnl'] for x in decided), 2),
            'net7': w['w7'],
            'net14': w['w14'],
            'same_sign_7_14_30': (w['n7'] > 0 and w['n14'] > 0
                                  and sign(w['w7']) != 0
                                  and sign(w['w7']) == sign(w['w14']) == sign(w['w30'])),
        }
    return out


def run(days=30, sl=SL_PRIMARY):
    rows = base.load(days, signal_type=SIGNAL_TYPE)
    if not rows:
        print('EMPTY cohort')
        return None
    print(f'raw blocked rows={len(rows)} distinct tokens={len(set(r[0] for r in rows))} '
          f'span={datetime.fromtimestamp(rows[0][1], tz=timezone.utc):%m-%d}..'
          f'{datetime.fromtimestamp(rows[-1][1], tz=timezone.utc):%m-%d}')
    # per-gate scoped legs (within-gate token-day dedup) — bar (iv)
    pg = per_gate(rows, sl)
    legs = {g: v for g, v in pg.items()
            if v['net30'] >= 0.50 and v['same_sign_7_14_30']}
    print(f"\n[per-gate scoped legs, stop={sl}] >= +$0.50 same-sign: {legs or 'NONE'}")
    for g, v in sorted(pg.items(), key=lambda kv: -kv[1]['net30']):
        print(f"    {g}: n={v['n']} wr={v['wr']} net30={v['net30']} "
              f"7/14/30={v['net7']}/{v['net14']}/{v['net30']} same={v['same_sign_7_14_30']}")
    results = {'per_gate': pg, 'legs': legs}
    for mode in ('token', 'token-day'):
        cohort = base.dedup(rows, mode)
        decided, skipped = base.evaluate(cohort, sl, direction=DIRECTION)
        s = base.summarize(decided, skipped, mode, sl)
        results[mode] = s
        print(f"\n[{mode} dedup, stop={sl}] {s}")
    # governing verdict = token-day (disposition bar (i) names token-day dedup)
    g = results['token-day']
    verdict = ('SHIP CANDIDATE' if all([g['bars_literal_n20'], g['bar_net_pos'],
                                         g['bar_same_sign']]) and legs
               else 'NO SHIP')
    results['verdict'] = verdict
    print(f"\n[GOVERNING: token-day] verdict: {verdict}")
    return results


def selfcheck():
    # gates(): raw prefix shape AND the actual base.load() shape (prefix already
    # stripped, leading space artifact from 'blocked@approval: X' -> ' X')
    assert gates('blocked@approval: long-rsi-ceiling | expired>10min') == 'long-rsi-ceiling'
    assert gates('blocked@approval: rr-engine-hard-block | x') == 'rr-engine-hard-block'
    assert gates(' long-rsi-ceiling') == 'long-rsi-ceiling'
    assert gates('rr-engine-hard-block') == 'rr-engine-hard-block'
    rows = [('AAA', 1000.0, 1.0, 'blocked@approval: long-rsi-ceiling | x'),
            ('AAA', 2000.0, 1.0, 'blocked@approval: long-rsi-ceiling | x')]
    assert len(base.dedup(rows, 'token-day')) == 1
    # LONG sign math through the REAL base.evaluate path (monkeypatch walk/price
    # so no candles needed): +1% price exit -> LONG pnl>0, SHORT pnl<0.
    orig_walk, orig_ep = base.walk, base.entry_price
    base.entry_price = lambda tok, ep, hint: 100.0
    base.walk = lambda tok, epoch, entry, direction, sl: (101.0, 'trail')
    try:
        dl, _ = base.evaluate([('AAA', 1.0, 1.0, 'g')], 0.75, direction='LONG')
        ds, _ = base.evaluate([('AAA', 1.0, 1.0, 'g')], 0.75, direction='SHORT')
    finally:
        base.walk, base.entry_price = orig_walk, orig_ep
    assert dl and dl[0]['pnl'] > 0, dl
    assert ds and ds[0]['pnl'] < 0, ds
    assert abs(dl[0]['pnl'] - 0.111) < 1e-9
    print('SELFCHECK PASS')


def main():
    if '--selfcheck' in sys.argv:
        selfcheck()
        return
    days = 30
    if '--days' in sys.argv:
        days = int(sys.argv[sys.argv.index('--days') + 1])
    run(days=days)


if __name__ == '__main__':
    main()
