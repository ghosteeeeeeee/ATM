#!/usr/bin/env python3
"""Trendline knitting + break detection — the CEO's trendline-break spec
(brain/2026-12-09_trendline-break-spec.md; the CEO's windows are UTC-5 →
+5h to UTC).

Two fitters ship side by side in SHADOW so the data picks the winner:

  fit_ols   — OLS through the swing set (spec v1; R² REPORTED, never
              gated: line A's winning break was R² 0.25, and own-conclusions
              is auditing whether OLS is even the right question)
  fit_touch — the CHARTIST line: the point-pair whose line carries the most
              swings within ±0.25·ATR15 ("a trendline has at least 3 touches,
              clear breaks take 4-6 — line A broke on the 6th touch")

Swing vocabulary: ±2-bar local extremes on 15m — the reproduction that
matched the CEO's chart timestamps within one bar (spec appendix).

Pure functions + a live-knit helper for the dashboard/signals; no writes,
no state. Fail-open everywhere (returns None/0 rather than raising).
"""
import os
import sqlite3
import time

from paths import HERMES_DATA

TF = '15m'
SWING_LB = 2                 # ±2-bar local extremes (the CEO's chart match)
PEAK_LOOKBACK_H = 48         # the peaks window (the corrected example: ~47h)
BOTTOM_LOOKBACK_H = 24       # the bottoms window (the "since the break" rule
                             # is applied by the caller when it has a break ts)
# The CEO's dictated CHANNEL FLOOR (line A's lower rail): the bottoms from
# 6 Dec 18:00 → 8 Dec 22:00 UTC-5 = 12-06 23:00 → 12-09 03:00 UTC. Not
# broken (the price is ~3,300pts above it) — tracked so a break below = SHORT.
# Dictated window (like the CEO-dictated rungs): the swings that DEFINE the
# line are fixed; the line itself extends with time. REVERT: clear the window.
TRENDLINE_FLOOR_T0 = '2026-12-06 23:00'   # UTC
TRENDLINE_FLOOR_T1 = '2026-12-09 03:00'   # UTC
TOUCH_BAND_ATR = 0.25        # a swing "touches" the line within ±0.25·ATR15
BREAK_BUF_ATR = 0.10         # entry buffer: a close ≥0.1·ATR beyond the line
WIGGLE_ATR = 0.30            # fake-out tolerance: a close back through >0.3·ATR
WIGGLE_BARS = 4              # ...within this many bars cancels the signal


def _db():
    return sqlite3.connect(
        f"file:{os.path.join(HERMES_DATA, 'candles.db')}?mode=ro", uri=True)


def swings_15m(t0, t1):
    """(peaks, lows) as [(ts, price), ...] over [t0, t1] in 15m closes."""
    con = _db()
    try:
        cur = con.cursor()
        cur.execute(
            "SELECT ts, high, low FROM candles_15m WHERE token='BTC' "
            "AND is_closed=1 AND ts BETWEEN ? AND ? ORDER BY ts", (t0, t1))
        rows = cur.fetchall()
    finally:
        con.close()
    if not rows:
        return [], []
    lb = SWING_LB
    highs = [(rows[i][0], rows[i][1]) for i in range(lb, len(rows) - lb)
             if rows[i][1] == max(r[1] for r in rows[i - lb:i + lb + 1])]
    lows = [(rows[i][0], rows[i][2]) for i in range(lb, len(rows) - lb)
            if rows[i][2] == min(r[2] for r in rows[i - lb:i + lb + 1])]
    return highs, lows


def swings_major(t0, t1, k=1.5):
    """The DEEP swings via the codebase's ATR-zigzag (structure_analysis.zigzag,
    thresh = k×ATR15) — the significant troughs/peaks a chartist connects.
    The ±2-bar vocabulary threads the wiggle CROWD instead: the floor's first
    knit ran parallel to the peak line through 47,3xx noise lows while the
    real troughs (45,868 / 46,067 / 46,191) sat 1,000+pts below it (the
    CEO's 2026-12-09 correction: "it doesn't look like it is connecting any
    of the bottoms"). Returns (highs, lows) as [(ts, price)]; falls back to
    the ±2-bar vocabulary if the zigzag is unavailable (fail-open)."""
    try:
        import importlib.util as _ilu
        _spec = _ilu.spec_from_file_location(
            '_tl_sa', os.path.join(os.path.dirname(os.path.abspath(__file__)),
                                   'structure_analysis.py'))
        _sa = _ilu.module_from_spec(_spec)
        _spec.loader.exec_module(_sa)
        con = _db()
        try:
            cur = con.cursor()
            cur.execute(
                "SELECT ts, high, low, close FROM candles_15m WHERE token='BTC' "
                "AND is_closed=1 AND ts BETWEEN ? AND ? ORDER BY ts", (t0, t1))
            rows = cur.fetchall()
        finally:
            con.close()
        if len(rows) < 20:
            return swings_15m(t0, t1)
        trs = [max(rows[i][1] - rows[i][2],
                   abs(rows[i][1] - rows[i - 1][3]),
                   abs(rows[i][2] - rows[i - 1][3])) for i in range(1, len(rows))]
        atr = sum(trs) / len(trs)
        sw = _sa.zigzag(rows, k * atr)
        highs = [(rows[i][0], p) for t, i, p in sw if t == 'H']
        lows = [(rows[i][0], p) for t, i, p in sw if t == 'L']
        if not highs and not lows:
            return swings_15m(t0, t1)
        return highs, lows
    except Exception:
        return swings_15m(t0, t1)


def fit_ols(pts):
    """OLS through the swing set. Returns {'method','a','b','r2','n','t0'} —
    value(t) = a + b·(t−t0)/3600 (b in pts/hour). None if degenerate."""
    if len(pts) < 2:
        return None
    t0 = pts[0][0]
    xs = [(ts - t0) / 3600.0 for ts, _ in pts]
    ys = [v for _, v in pts]
    n = len(xs)
    mx, my = sum(xs) / n, sum(ys) / n
    den = sum((x - mx) ** 2 for x in xs)
    if den == 0:
        return None
    b = sum((x - mx) * (y - my) for x, y in zip(xs, ys)) / den
    a = my - b * mx
    ss_res = sum((y - (a + b * x)) ** 2 for x, y in zip(xs, ys))
    ss_tot = sum((y - my) ** 2 for y in ys)
    return {'method': 'ols', 'a': a, 'b': b, 'r2': (1 - ss_res / ss_tot) if ss_tot else 0.0,
            'n': n, 't0': t0}


def fit_two_point(pts):
    """The chartist's literal draw: the line through the window's FIRST and
    LAST swing — 'bottoms connecting from X to Y' (the CEO's floor line).
    The touch count over the full set is the validity metric (the 3+ rule);
    the extension — not the interior threading — is what break detection uses
    (the touch-max fit anchored on a steep interior pair and its extension
    contradicted the CEO's 'this line was not broken' reading)."""
    if len(pts) < 2:
        return None
    (x1, y1), (x2, y2) = pts[0], pts[-1]
    if x2 == x1:
        return None
    b = (y2 - y1) / ((x2 - x1) / 3600.0)
    return {'method': 'two_point', 'a': y1, 'b': b, 'n': len(pts), 't0': x1}


def fit_touch(pts, atr15, side='high'):
    """The chartist line: the swing-pair whose extended line carries the MOST
    swings within ±TOUCH_BAND_ATR·ATR15, gated by the own-conclusions r1
    PIERCE rule — a line price keeps crossing is not a line: swings on the
    WRONG side of the line by more than the band are pierces (side='high':
    peaks — a swing above the resistance; side='low': troughs — below the
    support), and pairs are ranked by (fewest pierces, most touches).
    The ungated methods were all net-negative in the 30-day causal replay
    (OLS −269 median); the gated touch-max: +591 median, 17/22 wins.
    Returns {'method','a','b','touches','pierces','anchors','n','t0'} or None.
    O(n³) — n≈26 ⇒ ~17k ops, trivial."""
    if len(pts) < 3 or not atr15:
        return None
    t0 = pts[0][0]
    band = TOUCH_BAND_ATR * atr15
    best = None
    for i in range(len(pts)):
        for j in range(i + 1, len(pts)):
            (x1, y1), (x2, y2) = pts[i], pts[j]
            if x2 == x1:
                continue
            b = (y2 - y1) / ((x2 - x1) / 3600.0)
            a = y1 - b * ((x1 - t0) / 3600.0)
            touches = pierces = 0
            for ts, v in pts:
                d = v - (a + b * ((ts - t0) / 3600.0))
                if abs(d) <= band:
                    touches += 1
                elif (side == 'high' and d > 0) or (side == 'low' and d < 0):
                    pierces += 1
            if (best is None or pierces < best['pierces']
                    or (pierces == best['pierces'] and touches > best['touches'])):
                best = {'method': 'touch', 'a': a, 'b': b, 'touches': touches,
                        'pierces': pierces, 'anchors': (pts[i], pts[j]),
                        'n': len(pts), 't0': t0}
    return best


def touch_count(knit, pts, atr15):
    """How many of the swings sit within ±TOUCH_BAND_ATR·ATR15 of the line."""
    if not knit or not pts or not atr15:
        return 0
    band = TOUCH_BAND_ATR * atr15
    t0 = knit['t0']
    return sum(1 for ts, v in pts
               if abs(v - (knit['a'] + knit['b'] * ((ts - t0) / 3600.0))) <= band)


def line_value(knit, ts):
    """The knit's value at time ts (the live line for the dashboard)."""
    if not knit:
        return None
    return knit['a'] + knit['b'] * ((ts - knit['t0']) / 3600.0)


def break_check(knit, close, atr15, ts):
    """(sign, line) — +1: the close is ≥BREAK_BUF·ATR ABOVE the line (the LONG
    break); −1: below by the buffer (the SHORT break); 0: no break."""
    line = line_value(knit, ts)
    if line is None:
        return 0, None
    buf = BREAK_BUF_ATR * (atr15 or 0)
    if close > line + buf:
        return 1, line
    if close < line - buf:
        return -1, line
    return 0, line


def wiggle_cancelled(knit, close, atr15, ts, fired_ts, direction):
    """The fake-out rule: after a fired LONG, a close back BELOW the line by
    >WIGGLE_ATR·ATR15 within WIGGLE_BARS bars cancels (mirror for SHORT).
    Returns True when the signal is cancelled (the caller logs + re-arms)."""
    if not knit or not fired_ts or not atr15:
        return False
    if (ts - fired_ts) / 60.0 > WIGGLE_BARS * 15:   # 15m bars
        return False
    line = line_value(knit, ts)
    if line is None:
        return False
    w = WIGGLE_ATR * atr15
    if direction == 'long':
        return close < line - w
    return close > line + w


def _last_peak_break(peak_knit, t0, now_ts):
    """The 'from the break' rule: the LAST time the closes flipped from below
    to above the peak line (the LONG break) inside [t0, now]. None if never
    (the caller falls back to the trailing window). NOTE (2026-12-09): a 7d
    scan was tried and REVERTED — the rolling peak line's steep ascents make
    an old flip look current, the window then spans the V-shape, and the
    bottom knit goes nonsense (−114/h through the air). The window-scoped
    scan + the fallback is the honest behavior until the bottom window is
    anchored to the OBSERVED break event instead."""
    if not peak_knit:
        return None
    con = _db()
    try:
        cur = con.cursor()
        cur.execute(
            "SELECT ts, close FROM candles_15m WHERE token='BTC' AND is_closed=1 "
            "AND ts BETWEEN ? AND ? ORDER BY ts", (t0, now_ts))
        rows = cur.fetchall()
    finally:
        con.close()
    break_ts = None
    was_below = None
    for ts, close in rows:
        line = line_value(peak_knit, ts)
        if line is None:
            continue
        above = close > line
        if was_below is True and above:      # the flip up = the break
            break_ts = ts
        was_below = not above
    return break_ts


def live_knits(now_ts=None):
    """The dashboard/shadow helper: both fits of the peak line (trailing
    PEAK_LOOKBACK_H) and the bottom line (from the LAST peak-line break —
    the CEO's 'knit the bottoms from the break' rule; the trailing
    BOTTOM_LOOKBACK_H is the fallback when no break is found yet). Returns a
    dict; never raises."""
    out = {}
    try:
        import hermes_constants as hc
        atr15 = _atr15()
        now_ts = now_ts or int(time.time())
        peak_t0 = now_ts - int(getattr(hc, 'TRENDLINE_PEAK_LOOKBACK_H', PEAK_LOOKBACK_H) * 3600)
        highs, _ = swings_15m(peak_t0, now_ts)
        ols = fit_ols(highs)
        tch = fit_touch(highs, atr15)
        peak_entry = {'n': len(highs), 'atr15': atr15, 'line_now': None,
                      'price_now': None, 'status': 'no-data'}
        if ols:
            ols['touches'] = touch_count(ols, highs, atr15)
            peak_entry['ols'] = ols
        if tch:
            tch['touches'] = touch_count(tch, highs, atr15)
            peak_entry['touch'] = tch
        primary = tch or ols
        if primary:
            peak_entry['line_now'] = line_value(primary, now_ts)
            peak_entry['slope_pts_h'] = primary['b']
            peak_entry['method_primary'] = primary['method']
        out['peak'] = peak_entry

        # the bottom line's window: the CEO's DICTATED start (their line-A
        # break — 12-09 07:00 UTC, the validated 6th-touch close-break; their
        # visual was 02:25 UTC-5 = 07:25 UTC) → now. The auto since-break
        # stays as the fallback when the constant is cleared — NOTE: it can
        # span the V-shape when the rolling peak line's flip goes stale (the
        # −114/h nonsense), hence the dictated start.
        import datetime as _dt
        break_ts = None
        _bstart = getattr(hc, 'TRENDLINE_BOTTOM_T0', None)
        if _bstart:
            bottom_t0 = int(_dt.datetime.strptime(
                _bstart, '%Y-%m-%d %H:%M').replace(
                    tzinfo=_dt.timezone.utc).timestamp())
        else:
            break_ts = _last_peak_break(primary, peak_t0, now_ts)
            if break_ts:
                bottom_t0 = break_ts
            else:
                bottom_t0 = now_ts - int(getattr(hc, 'TRENDLINE_BOTTOM_LOOKBACK_H', BOTTOM_LOOKBACK_H) * 3600)
        _, lows = swings_15m(bottom_t0, now_ts)
        b_ols = fit_ols(lows)
        b_tch = fit_touch(lows, atr15, side='low')
        bottom_entry = {'n': len(lows), 'atr15': atr15, 'line_now': None,
                        'price_now': None, 'status': 'no-data',
                        'since_break': break_ts}
        if b_ols:
            b_ols['touches'] = touch_count(b_ols, lows, atr15)
            bottom_entry['ols'] = b_ols
        if b_tch:
            b_tch['touches'] = touch_count(b_tch, lows, atr15)
            bottom_entry['touch'] = b_tch
        b_primary = b_tch or b_ols
        if b_primary:
            bottom_entry['line_now'] = line_value(b_primary, now_ts)
            bottom_entry['slope_pts_h'] = b_primary['b']
            bottom_entry['method_primary'] = b_primary['method']
        out['bottom'] = bottom_entry

        # the dictated channel floor (line A's lower rail — the CEO's window)
        try:
            import datetime as _dt
            f_t0 = int(_dt.datetime.strptime(TRENDLINE_FLOOR_T0, '%Y-%m-%d %H:%M').replace(
                tzinfo=_dt.timezone.utc).timestamp())
            f_t1 = int(_dt.datetime.strptime(TRENDLINE_FLOOR_T1, '%Y-%m-%d %H:%M').replace(
                tzinfo=_dt.timezone.utc).timestamp())
            _, f_lows = swings_major(f_t0, f_t1)   # the DEEP troughs (the chartist set)
            f_ols = fit_ols(f_lows)
            f_tch = fit_touch(f_lows, atr15, side='low')
            f_two = fit_two_point(f_lows)          # the CEO's literal pen draw
            floor_entry = {'n': len(f_lows), 'atr15': atr15, 'line_now': None,
                           'price_now': None, 'status': 'no-data',
                           'window': (f_t0, f_t1)}
            if f_ols:
                f_ols['touches'] = touch_count(f_ols, f_lows, atr15)
                floor_entry['ols'] = f_ols
            if f_tch:
                f_tch['touches'] = touch_count(f_tch, f_lows, atr15)
                floor_entry['touch'] = f_tch
            if f_two:
                f_two['touches'] = touch_count(f_two, f_lows, atr15)
                floor_entry['two_point'] = f_two
            f_primary = f_two or f_tch or f_ols   # the dictated draw wins
            if f_primary:
                floor_entry['line_now'] = line_value(f_primary, now_ts)
                floor_entry['slope_pts_h'] = f_primary['b']
                floor_entry['method_primary'] = f_primary['method']
            out['floor'] = floor_entry
        except Exception:
            out['floor'] = {'status': 'window-error'}

        # the price for the status
        import json
        with open(os.path.join(HERMES_DATA, 'prices.json')) as f:
            price = float(json.load(f)['prices'].get('BTC') or 0)
        for name, entry in out.items():
            entry['price_now'] = price
            if entry.get('line_now') and price:
                gap = price - entry['line_now']
                entry['gap_pts'] = gap
                # the peak line: broken when price is ABOVE; the bottom/floor
                # lines: broken when price is BELOW (support breaks down)
                entry['status'] = ('BROKEN' if (name == 'peak' and gap > 0)
                                   or (name in ('bottom', 'floor') and gap < 0)
                                   else 'ARMED')
    except Exception as e:      # fail-open: the dashboard shows what it can
        out['_error'] = str(e)
    return out


def _atr15():
    """The 14-period ATR on 15m closes (the codebase's band arithmetic)."""
    con = _db()
    try:
        cur = con.cursor()
        cur.execute(
            "SELECT high, low, close FROM candles_15m WHERE token='BTC' "
            "AND is_closed=1 ORDER BY ts DESC LIMIT 15")
        rows = cur.fetchall()[::-1]
    finally:
        con.close()
    if len(rows) < 2:
        return None
    trs = []
    for i in range(1, len(rows)):
        h, l, pc = rows[i]
        ph, pl, pclose = rows[i - 1]
        trs.append(max(h - l, abs(h - pclose), abs(l - pclose)))
    return sum(trs) / len(trs)
