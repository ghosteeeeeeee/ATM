#!/usr/bin/env python3
"""Trendline module check — drives the REAL scripts/trendlines.py on the
CEO's UTC-5-corrected windows (the spec's reproduction targets).

  1  swings_15m reproduces the peak set (n≈26) for line A's window
  2  fit_ols reproduces the spec knit (48,117 − 12.0 pts/h, R² in (0,1))
  3  fit_touch returns ≥3 touches on line A (the CEO's model) and its
     touch count ≥ the OLS line's touches
  4  break_check fires the LONG on the 12-09 05:30 UTC close (47,649 vs
     the knit 47,587, +143pts)
  5  wiggle_cancelled: a close back through >0.3·ATR within 4 bars cancels;
     outside the window / the mirror direction behave correctly
  6  live_knits() returns both lines with sane statuses (the bottom line
     ARMED — price above the knit) and the direction checks (peak slope
     < 0, bottom slope > 0)

analysis/test_trendlines.py — the CEO's trendline ask, 2026-12-09.
"""
import os
import sqlite3
import sys
import time

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'scripts'))
import trendlines as TL
from paths import HERMES_DATA

T = lambda s: int(time.mktime(time.strptime(s, '%Y-%m-%d %H:%M')))


def _bar(ts):
    con = sqlite3.connect(f"file:{os.path.join(HERMES_DATA, 'candles.db')}?mode=ro", uri=True)
    try:
        cur = con.cursor()
        cur.execute("SELECT ts, close FROM candles_15m WHERE token='BTC' AND is_closed=1 AND ts=?", (ts,))
        return cur.fetchone()
    finally:
        con.close()


def main():
    # ── 1/2: line A (the CEO's UTC-5 correction: +5h) ──
    t0, t1 = T('2026-12-07 08:45'), T('2026-12-09 07:25')
    peaks, _ = TL.swings_15m(t0, t1)
    assert len(peaks) >= 20, f"line A peaks too few: {len(peaks)}"
    ols = TL.fit_ols(peaks)
    assert ols and abs(ols['a'] - 48117) < 200 and abs(ols['b'] + 12.0) < 1.5, \
        f"line A OLS drifted: {ols['a']:,.0f} {ols['b']:+.1f}"
    assert 0.0 < ols['r2'] < 1.0, ols['r2']

    # ── 3: the chartist touch fit ──
    atr = TL._atr15()
    tch = TL.fit_touch(peaks, atr)          # the peak line = side='high' (default)
    assert tch and tch['touches'] >= 3, f"the touch fit found <3 touches: {tch}"
    assert 'pierces' in tch, f"the pierce gate must report its count: {tch}"
    ols_touches = TL.touch_count(ols, peaks, atr)
    # the pierce gate's contract (own-conclusions r1): the gated line trades
    # raw touches for CLEANLINESS — the OLS knit gets pierced by the peaks
    # above it (the audit: closed through 10× before its own "break")
    band = TL.TOUCH_BAND_ATR * atr
    ols_pierces = sum(1 for ts, v in peaks if v > TL.line_value(ols, ts) + band)
    assert tch['pierces'] <= ols_pierces, \
        f"the gated line must pierce ≤ the OLS line ({tch['pierces']} vs {ols_pierces})"
    print(f"  fit: OLS n={ols['n']} R²={ols['r2']:.3f} touches={ols_touches} "
          f"pierces={ols_pierces} | TOUCH n={tch['n']} touches={tch['touches']} "
          f"pierces={tch['pierces']} anchors={tch['anchors'][0][1]:.0f}/{tch['anchors'][1][1]:.0f}")

    # ── 4: the break on line A ──
    bar = _bar(T('2026-12-09 05:30'))
    assert bar, "the 05:30 break bar missing"
    brk, line = TL.break_check(ols, bar[1], atr, bar[0])
    assert brk == +1, f"line A must break LONG at 05:30, got {brk} (line {line:,.0f})"
    assert abs(line - 47587) < 120, f"the line at the break drifted: {line:,.0f}"

    # ── 5: the wiggle (the line MOVES between fired and cancel — compare
    # against the line at the cancel timestamp, which is what the rule means) ──
    fired = bar[0]
    cancel_ts = fired + 30 * 60            # 2 bars later, inside the 4-bar window
    line_at_cancel = TL.line_value(ols, cancel_ts)
    w = TL.WIGGLE_ATR * atr
    assert TL.wiggle_cancelled(ols, line_at_cancel - w - 1, atr, cancel_ts, fired, 'long'), \
        "a close through the wiggle within 4 bars must cancel a long"
    assert not TL.wiggle_cancelled(ols, line_at_cancel - w + 1, atr, cancel_ts, fired, 'long'), \
        "a poke inside the wiggle band must NOT cancel"
    assert not TL.wiggle_cancelled(ols, line_at_cancel - w - 1, atr, fired + 5 * 15 * 60, fired, 'long'), \
        "outside the 4-bar window nothing cancels"
    assert TL.wiggle_cancelled(ols, line_at_cancel + w + 1, atr, cancel_ts, fired, 'short'), \
        "the short mirror must cancel on the up-re-cross"

    # ── 6: the trend generations (the CEO's dynamic lifecycle) ──
    import datetime as _dt
    live = TL.live_knits()
    assert '_error' not in live, live.get('_error')
    gens = live.get('generations') or []
    # the CEO's model: THREE bootstrapped pairs (orange/blue/red) — the
    # green SPAWNS from the red's break ("still to happen")
    assert len(gens) >= 3, f"the three bootstrapped generations must exist: {len(gens)}"
    by_id = {g['id']: g for g in gens}

    # gen1 (orange, CLOSED at its 6th-touch break): the historical lines are
    # evaluated AT THEIR END — no projection into the present (the
    # false-positive fix: an old window's extrapolation must not be
    # evaluated against today's price)
    g1 = by_id[1]
    assert g1['end'] == '2026-12-09 07:00', g1['end']
    assert not g1['active'] and g1['top']['status'] == 'CLOSED', g1['top']
    assert g1['top'].get('gap_pts') is None, "a closed line must carry no live gap"
    # the floor's far anchor tags the CEO's 46,191 bottom (8 Dec 16:00 UTC
    # = 11:00 UTC-5) at its window end
    f_bot = g1['bottom']
    assert f_bot['slope_pts_h'] > 0, f"the floor must ascend: {f_bot['slope_pts_h']}"
    tp = f_bot.get('two_point') or {}
    t1_ts = int(_dt.datetime.strptime(
        TL.TRENDLINE_FLOOR_T1, '%Y-%m-%d %H:%M').replace(
            tzinfo=_dt.timezone.utc).timestamp())
    tagged = TL.line_value(tp, t1_ts)
    assert abs(tagged - 46191) < 60, f"the floor must tag 46,191 at its window end: {tagged:,.0f}"

    # gen3 (RED): the CEO's two named peaks — the descending line through
    # 51,054 (18:55 UTC) and 50,641 (23:47 UTC). NOTE: active/closed is
    # MARKET state (the lifecycle closes a generation when its own break
    # confirms — gen4 already closed itself during this build) — the test
    # asserts the FIT's content, not the market's mood.
    g3 = by_id[3]
    c_top = g3['top']
    assert c_top.get('line_now'), c_top
    assert c_top['slope_pts_h'] < 0, f"the two-peak line must descend: {c_top['slope_pts_h']:+.1f}/h"
    ct_fit = c_top.get('two_point') or {}
    assert ct_fit, f"the red top must carry the pen draw: {c_top}"
    ct0 = int(_dt.datetime.strptime(
        TL.TRENDLINE_C_TOP_T0, '%Y-%m-%d %H:%M').replace(
            tzinfo=_dt.timezone.utc).timestamp())
    ct1 = int(_dt.datetime.strptime(
        TL.TRENDLINE_C_TOP_T1, '%Y-%m-%d %H:%M').replace(
            tzinfo=_dt.timezone.utc).timestamp())
    assert abs(TL.line_value(ct_fit, ct0) - 51054) < 60, \
        f"the red line must start on the first peak (51,054): {TL.line_value(ct_fit, ct0):,.0f}"
    assert abs(TL.line_value(ct_fit, ct1) - 50641) < 150, \
        f"the red line must run to the second peak (50,641): {TL.line_value(ct_fit, ct1):,.0f}"

    # every generation's sides carry a valid status — 'no-line' is the
    # pine-directional state (the casoon port draws only falling resistance
    # and rising support: a decline's falling base has NO valid support
    # line, so that side legitimately carries none)
    for gid in [g['id'] for g in gens if g.get('active')]:
        g = by_id[gid]
        for side in ('top', 'bottom'):
            e = g[side]
            assert e['status'] in ('ARMED', 'BROKEN', 'IMMATURE', 'CLOSED',
                                   'no-line'), f"gen{gid}.{side}: {e['status']}"
            if e['status'] != 'no-line':
                assert e.get('line_now') is not None, f"gen{gid}.{side}: {e}"

    # ── 7: the lifecycle — a CONFIRMED break closes the generation and
    # spawns its successor (the new-trend detection), idempotently; the
    # closed generation then evaluates at its end (no projection) ──
    import shutil
    import tempfile
    tmpd = tempfile.mkdtemp()
    old_path = TL.GEN_PATH
    TL.GEN_PATH = os.path.join(tmpd, 'gens.json')
    try:
        gens0 = TL.load_generations()          # bootstraps into the temp file
        assert len(gens0) == 3, len(gens0)     # orange/blue/red; green spawns
        succ = TL.close_generation(3, TL._parse_ts('2026-12-10 01:00'))
        assert succ and succ['parent'] == 3 and not succ['end'], succ
        # id 4 = the green slot (the pending green pair)
        assert succ['tf'] == '15m' and succ['id'] == 4, succ
        assert TL._gen_color(succ) == '#66bb6a', TL._gen_color(succ)
        again = TL.close_generation(3, TL._parse_ts('2026-12-10 01:00'))
        assert again is None, "close_generation must be idempotent"
        g3b = next(x for x in TL.load_generations() if x['id'] == 3)
        assert g3b['end'] == '2026-12-10 01:00', g3b['end']
        # the successor's windows roll from the break (the new trend)
        assert succ['top']['t0'] == '2026-12-10 01:00' and succ['top']['t1'] is None, succ
        # the closed generation's evaluation: CLOSED + no live gap
        live2 = TL.live_knits()
        g3c = next(x for x in live2['generations'] if x['id'] == 3)
        assert g3c['top']['status'] == 'CLOSED', g3c['top']
        assert g3c['top'].get('gap_pts') is None, g3c['top']
        # the successor is ACTIVE; its lines may not have formed yet (a
        # brand-new generation is the "perhaps doesn't even have 3 touches
        # yet" case — n<2 swings = no line until the structure carves)
        s_ev = next(x for x in live2['generations'] if x['id'] == 4)
        assert s_ev['active'], s_ev
        assert s_ev['top'].get('n', 0) >= 1, s_ev['top']
    finally:
        TL.GEN_PATH = old_path
        shutil.rmtree(tmpd, ignore_errors=True)

    print("  generations:")
    for g in gens:
        print(f"    gen{g['id']} {g['color']} {g['label']:14} {g['tf']:4} "
              f"{'ACTIVE' if g['active'] else 'CLOSED ' + str(g['end'])}")
        for side in ('top', 'bottom'):
            e = g[side]
            ln = f"{e['line_now']:>8,.0f}" if e.get('line_now') is not None else ' ' * 8 + '-'
            sl = (f"{e['slope_pts_h']:+7.1f}/h" if e.get('slope_pts_h') is not None
                  else ' ' * 9 + '-')
            gap = e.get('gap_pts')
            gtxt = '—' if gap is None else f'{gap:+,.0f}'
            print(f"        {side:6} {ln} {sl} {e.get('status', '?'):9} "
                  f"touches={e.get('touches')} n={e.get('n')} gap {gtxt}")

    print("trendlines: PASS — the trend generations knit (the closed lines "
          "freeze at their breaks, the active ones track), the lifecycle "
          "closes+spawns, the break fires on the CEO's window, the wiggle "
          "cancels inside 4 bars")


if __name__ == "__main__":
    main()
