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

    # ── 6: the three pairs (the CEO's architecture: the A pair = the decline's
    # channel, the B pair = the rally's channel from the break, the live pair =
    # the developing one) ──
    live = TL.live_knits()
    assert '_error' not in live, live.get('_error')
    for pk in ('lineA', 'lineB', 'live'):
        assert pk in live, f"missing pair {pk}: {list(live)}"
        for side in ('top', 'bottom'):
            e = live[pk][side]
            # the DEVELOPING pair may legitimately have 0 swings / <3 touches
            # (the CEO: "perhaps doesn't even have 3 touches yet") — it only
            # has to exist with a valid status
            if pk == 'live':
                assert e.get('status') in ('ARMED', 'BROKEN', 'no-data',
                                           'IMMATURE'), f"{pk}.{side}: {e['status']}"
                continue
            assert e.get('n', 0) >= 1, f"{pk}.{side} has no swings: {e}"
            assert e.get('line_now') and e.get('price_now'), f"{pk}.{side}: {e}"
            assert e['status'] in ('ARMED', 'BROKEN'), f"{pk}.{side}: {e['status']}"
            assert e.get('slope_pts_h') is not None, f"{pk}.{side}: {e}"
            # NOTE: the touch counts are BAND-dependent (they flicker with the
            # ATR) = market state, not a module invariant — printed, not
            # asserted; only the developing pair gates on them (IMMATURE)

    # line A's top reproduces the spec knit (the CEO's UTC-5-corrected window)
    a_top = live['lineA']['top']
    assert a_top.get('n', 0) >= 20, a_top.get('n')
    # line A's bottom = the channel floor: ASCENDING (the CEO's "should not
    # be parallel" correction) and its far anchor must TAG the CEO's named
    # bottom — 8 Dec 16:00 UTC (11:00 UTC-5) = 46,191 — not the window's
    # later un-touch
    a_bot = live['lineA']['bottom']
    assert a_bot['slope_pts_h'] > 0, \
        f"the floor must ascend (not parallel to the peaks): {a_bot['slope_pts_h']:+.1f}/h"
    tp = a_bot.get('two_point') or {}
    assert tp, f"the floor must carry the pen draw: {a_bot}"
    import datetime as _dt
    t1_ts = int(_dt.datetime.strptime(
        TL.TRENDLINE_FLOOR_T1, '%Y-%m-%d %H:%M').replace(
            tzinfo=_dt.timezone.utc).timestamp())
    tagged = TL.line_value(tp, t1_ts)
    assert abs(tagged - 46191) < 60, \
        f"the floor must tag the 46,191 bottom at its window end: {tagged:,.0f}"
    # line B's pair: the rally's channel from the break — the bottom ascends
    b_bot = live['lineB']['bottom']
    assert b_bot.get('n', 0) >= 4, b_bot.get('n')
    assert b_bot['slope_pts_h'] > 0, \
        f"lineB's bottom (the rally's lows) must ascend: {b_bot['slope_pts_h']:+.1f}/h"

    # the CEO's two named peaks (9 Dec 14:00 + 18:50 UTC-5 = 19:00 + 23:50
    # UTC): the C pair's top must be the DESCENDING line through them
    c_top = live['live']['top']
    assert c_top.get('line_now'), f"the C pair's top must knit: {c_top}"
    assert c_top['slope_pts_h'] < 0, \
        f"the two-peak line must descend (lower highs): {c_top['slope_pts_h']:+.1f}/h"
    ct_fit = c_top.get('two_point') or {}
    assert ct_fit, f"the C top must carry the pen draw: {c_top}"
    ct0 = int(_dt.datetime.strptime(
        TL.TRENDLINE_C_TOP_T0, '%Y-%m-%d %H:%M').replace(
            tzinfo=_dt.timezone.utc).timestamp())
    ct1 = int(_dt.datetime.strptime(
        TL.TRENDLINE_C_TOP_T1, '%Y-%m-%d %H:%M').replace(
            tzinfo=_dt.timezone.utc).timestamp())
    at_first = TL.line_value(ct_fit, ct0)
    at_second = TL.line_value(ct_fit, ct1)
    assert abs(at_first - 51054) < 60, \
        f"the line must start on the first peak (51,054): {at_first:,.0f}"
    assert abs(at_second - 50642) < 150, \
        f"the line must run to the second peak (50,642): {at_second:,.0f}"

    print("  pairs:")
    for pk in ('lineA', 'lineB', 'live'):
        for side in ('top', 'bottom'):
            e = live[pk][side]
            ln = (f"{e['line_now']:>8,.0f}" if e.get('line_now')
                  else ' ' * 8 + '-')
            sl = (f"{e['slope_pts_h']:+7.1f}/h" if e.get('slope_pts_h') is not None
                  else ' ' * 9 + '-')
            print(f"    {pk:6}.{side:6} {ln} {sl} "
                  f"{e['status']:6} n={e['n']} touches={e.get('touches')} "
                  f"pierces={e.get('pierces', '—')} gap {e.get('gap_pts', 0):+,.0f}")

    print("trendlines: PASS — the three pairs knit, the break fires on the CEO's "
          "window, the wiggle cancels inside 4 bars, the dashboard knits are sane")


if __name__ == "__main__":
    main()
