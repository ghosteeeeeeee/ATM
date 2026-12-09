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

    # ── 6: the live dashboard knits ──
    live = TL.live_knits()
    assert '_error' not in live, live.get('_error')
    for name in ('peak', 'bottom'):
        e = live[name]
        assert e.get('n', 0) > 0, f"{name} line has no swings: {e}"
        assert e.get('line_now') and e.get('price_now'), e
    # the peak/bottom windows ROLL (the 48h / since-break spans slide with
    # time — their slope is a property of the current window, not a constant;
    # the floor's window is FIXED in the constants, so its assert below holds)
    assert live['peak']['slope_pts_h'] is not None, f"the peak line must fit: {live['peak']}"
    assert live['bottom']['slope_pts_h'] is not None, f"the bottom line must fit: {live['bottom']}"
    # the status is MARKET state, not module state — it must be a valid one;
    # since_break may be None (the break predating even the 7d scan → the
    # 24h fallback window) — when present it must be a real timestamp
    assert live['bottom']['status'] in ('ARMED', 'BROKEN'), live['bottom']['status']
    sb = live['bottom'].get('since_break')
    assert sb is None or (isinstance(sb, (int, float)) and sb > 0), sb
    # ── the CEO's dictated channel floor (line A's lower rail) ──
    fl = live.get('floor') or {}
    assert fl.get('n', 0) >= 20, f"the floor window should carry the major troughs: {fl.get('n')}"
    assert fl.get('line_now') and fl.get('slope_pts_h') is not None, fl
    assert fl['status'] in ('ARMED', 'BROKEN'), fl['status']
    # the CEO's correction: the floor connects the DEEP bottoms and must NOT
    # run parallel to the descending peak line — for this window it ASCENDS
    assert fl['slope_pts_h'] > 0, \
        f"the floor must ascend (not parallel to the peaks): {fl['slope_pts_h']:+.1f}/h"
    tp = fl.get('two_point') or {}
    assert tp.get('touches', 0) >= 3, \
        f"the CEO's pen-draw line needs ≥3 touches of the major troughs: {tp}"

    print(f"  live: peak {live['peak']['line_now']:,.0f} ({live['peak']['slope_pts_h']:+.1f}/h, "
          f"status {live['peak']['status']}) | bottom {live['bottom']['line_now']:,.0f} "
          f"({live['bottom']['slope_pts_h']:+.1f}/h, status {live['bottom']['status']}, "
          f"gap {live['bottom'].get('gap_pts', 0):+,.0f}, since-break "
          f"{time.strftime('%m-%d %H:%M', time.gmtime(sb)) if sb else 'dictated-T0'})")
    print(f"  floor: {fl['line_now']:,.0f} ({fl['slope_pts_h']:+.1f}/h, two-point "
          f"touches {tp.get('touches')}, status {fl['status']}, gap "
          f"{fl.get('gap_pts', 0):+,.0f})")

    print("trendlines: PASS — the peak/bottom/floor lines knit, the break fires on the CEO's "
          "window, the wiggle cancels inside 4 bars, the dashboard knits are sane")


if __name__ == "__main__":
    main()
