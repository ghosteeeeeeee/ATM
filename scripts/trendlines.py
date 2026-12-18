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
import json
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
TRENDLINE_FLOOR_T1 = '2026-12-08 16:00'   # UTC — ends AT the 46,191 bottom
                                           # (8 Dec 11:00 UTC-5, the CEO's
                                           # tag): the line's far anchor must
                                           # sit on that low, not on the
                                           # window's later un-touch (47,223)
# line A's TOP window (the decline's peak line — the CEO's, UTC-5 → +5h).
# Dictated so the historical line never rolls off the dash (the regression:
# one rolling window tried to be line A, line B, and the live pair at once).
TRENDLINE_A_T0 = '2026-12-07 08:45'        # UTC
TRENDLINE_A_T1 = '2026-12-09 07:25'        # UTC
# line B = the BREAKOUT leg from the orange pair (the CEO, 2026-12-09):
# 9 Dec 02:15 → 14:15 UTC-5 = 07:15 → 19:15 UTC — a bounded window; the
# pair's break (19:15 UTC) starts the post-break pair below.
TRENDLINE_B_T0 = '2026-12-09 03:00'        # UTC — the orange break (8 Dec
TRENDLINE_B_T1 = '2026-12-09 19:00'        # UTC — 22:00 UTC-5); the blue's
                                            # end = the blue break (9 Dec
                                            # 14:00 UTC-5 = 19:00 UTC)
# the C pair (green): the CEO's "bigger trend developing" — the TOP line is
# the descending resistance through their two named peaks (9 Dec 14:00 +
# 18:50 UTC-5 = 19:00 + 23:50 UTC; the first peak's bar is 18:45) — a
# BOUNDED fit window (the pen draw through those two swings); the BOTTOM
# tracks the downtrend that started at the second peak (18:50 UTC-5 =
# 23:50 UTC), rolling to now. The old single T0 (19:15) missed the first
# peak by 15 minutes — "not being tracked at all".
TRENDLINE_R_TOP_T0 = '2026-12-09 19:00'   # UTC — the red pair's FULL span
                                            # (the blue's break) so the pine
                                            # connects every top ("red tops
                                            # are not connected")
TRENDLINE_G_T0 = '2026-12-10 14:00'        # UTC — the green's trend start
                                            # (10 Dec 0900 UTC-5)
TRENDLINE_C_TOP_T0 = '2026-12-09 18:45'   # UTC (the first peak's bar)
TRENDLINE_C_TOP_T1 = '2026-12-09 23:55'   # UTC (past the second peak)
TRENDLINE_C_BOT_T0 = '2026-12-09 23:50'   # UTC (the downtrend's start)
TOUCH_BAND_ATR = 0.25        # a swing "touches" the line within ±0.25·ATR
BREAK_BUF_ATR = 0.10         # entry buffer: a close ≥0.1·ATR beyond the line
WIGGLE_ATR = 0.30            # fake-out tolerance: a close back through >0.3·ATR
WIGGLE_BARS = 4              # ...within this many bars cancels the signal
# the per-timeframe noise scale: the 1m pair's break buffer of 0.10xATR is
# ~2pts (any tick crosses it); the green (1m) gets a wider band + window so
# its breaks mean something — the CEO's "a little bit more wiggle room"
TF_NOISE_SCALE = {'1m': 4.0, '5m': 2.0, '15m': 1.0, '1h': 1.0}


def noise_scale(tf):
    '''The break/wiggle noise multiplier for a timeframe (the CEO's knob).'''
    return TF_NOISE_SCALE.get(tf, 1.0)
# the pair → timeframe map (the CEO, 2026-12-09: "keep looking for trendlines
# on the 15min (orange), 5min (blue), and 1min (green)") — each pair knits on
# ITS timeframe so the lines translate forward correctly.
TF_TABLE = {'1m': 'candles_1m', '5m': 'candles_5m', '15m': 'candles_15m', '1h': 'candles_1h'}
TF_MIN = {'1m': 1, '5m': 5, '15m': 15, '1h': 60}


def _db():
    return sqlite3.connect(
        f"file:{os.path.join(HERMES_DATA, 'candles.db')}?mode=ro", uri=True)


def swings_tf(tf, t0, t1):
    """(peaks, lows) as [(ts, price), ...] over [t0, t1] on the pair's
    timeframe (TF_TABLE)."""
    table = TF_TABLE.get(tf, 'candles_15m')
    con = _db()
    try:
        cur = con.cursor()
        cur.execute(
            f"SELECT ts, high, low FROM {table} WHERE token='BTC' "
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


def swings_15m(t0, t1):
    """Compatibility alias — the 15m pair's vocabulary (line A)."""
    return swings_tf('15m', t0, t1)


def swings_major_tf(tf, t0, t1, k=1.5):
    """The DEEP swings via the codebase's ATR-zigzag (structure_analysis.zigzag,
    thresh = k×ATR of the pair's timeframe) — the significant troughs/peaks a
    chartist connects. The ±2-bar vocabulary threads the wiggle CROWD: on the
    1m pair it captured 5-minute noise wiggles and the touch-max anchored on
    arbitrary noise pairs (the green lines sat ±5,000pts from the price — the
    CEO: "doesn't seem to be tracking at all"). Returns (highs, lows) as
    [(ts, price)]; falls back to the ±2-bar vocabulary if the zigzag is
    unavailable (fail-open)."""
    try:
        import importlib.util as _ilu
        _spec = _ilu.spec_from_file_location(
            '_tl_sa', os.path.join(os.path.dirname(os.path.abspath(__file__)),
                                   'structure_analysis.py'))
        _sa = _ilu.module_from_spec(_spec)
        _spec.loader.exec_module(_sa)
        table = TF_TABLE.get(tf, 'candles_15m')
        con = _db()
        try:
            cur = con.cursor()
            cur.execute(
                f"SELECT ts, high, low, close FROM {table} WHERE token='BTC' "
                "AND is_closed=1 AND ts BETWEEN ? AND ? ORDER BY ts", (t0, t1))
            rows = cur.fetchall()
        finally:
            con.close()
        if len(rows) < 20:
            return swings_tf(tf, t0, t1)
        trs = [max(rows[i][1] - rows[i][2],
                   abs(rows[i][1] - rows[i - 1][3]),
                   abs(rows[i][2] - rows[i - 1][3])) for i in range(1, len(rows))]
        atr = sum(trs) / len(trs)
        sw = _sa.zigzag(rows, k * atr)
        highs = [(rows[i][0], p) for t, i, p in sw if t == 'H']
        lows = [(rows[i][0], p) for t, i, p in sw if t == 'L']
        if not highs and not lows:
            return swings_tf(tf, t0, t1)
        return highs, lows
    except Exception:
        return swings_tf(tf, t0, t1)


def swings_major(t0, t1, k=1.5):
    """Compatibility alias — the 15m pair's deep vocabulary (line A)."""
    return swings_major_tf('15m', t0, t1, k)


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


def fit_two_point(pts, side='high'):
    """The chartist's literal draw: the window's HIGHEST swing (a
    resistance — the CEO's two-peak line anchors on their highest peak) or
    its FIRST swing (a support — the leg's span), connected to the LAST
    swing (the second peak / the leg's end). The extreme-first rule pins
    pins the CEO's dictated lines: the zigzag's first-recorded swing can be
    a wide start bar, not the actual peak (the C pair's line landed 240pts
    off 51,054 until this). Degenerate case (the extreme IS the last swing)
    falls back to the first swing. The touch count over the full set is the
    validity metric (the 3+ rule); the extension — not the interior
    threading — is what break detection uses."""
    if len(pts) < 2:
        return None
    # the anchor rule by side: a RESISTANCE clears the window's HIGHEST peak
    # (max→last — the CEO's two-peak line anchors on 51,054, which the
    # zigzag's first-recorded swing can miss by a wide start bar); a SUPPORT
    # runs FIRST trough → DEEPEST trough (the CEO's red-bottom correction:
    # anchoring on the LAST swing left the line floating above the 01:45
    # trough and piercing its own support; the deepest anchor puts the line's
    # end ON the leg's bottom). Degenerate (the deepest IS the first) falls
    # back to the last swing (the leg's span — the floor's window ends on
    # its tagged 46,191 trough, where the deepest is the first).
    if side == 'high':
        i1 = max(range(len(pts)), key=lambda i: pts[i][1])
        i2 = len(pts) - 1
        if i1 == i2:
            i1 = 0
    else:
        i1 = 0
        # the support rule follows the LEG: a FALLING leg keeps the CEO's
        # deepest-anchor correction (the line's end ON the leg's bottom);
        # a RISING leg draws first→last — the rising lows' line (the
        # recovery support the deepest rule could never produce)
        if len(pts) > 1 and pts[-1][1] >= pts[0][1]:
            i2 = len(pts) - 1
        else:
            i2 = min(range(len(pts)), key=lambda i: pts[i][1])
            if i2 == i1:
                i2 = len(pts) - 1
    (x1, y1), (x2, y2) = pts[i1], pts[i2]
    if x2 == x1:
        return None
    b = (y2 - y1) / ((x2 - x1) / 3600.0)
    return {'method': 'two_point', 'a': y1, 'b': b, 'n': len(pts), 't0': x1,
            'anchors': (pts[i1], pts[i2]),
            'last_touch': max(pts[i1][0], pts[i2][0])}


def fit_deep2(pts, side='low'):
    """The line through the two DEEPEST (side='low') / two HIGHEST (side=
    'high') swings — the only straight support a convex/two-legged decline
    admits: every other anchor leaves the middle troughs piercing below it
    (the green leg's 01:45 slide was steeper than any line from its first
    trough). Falls back to first→last when the set is degenerate."""
    if len(pts) < 2:
        return None
    key = (lambda p: p[1]) if side == 'low' else (lambda p: -p[1])
    order = sorted(range(len(pts)), key=lambda i: key(pts[i]))
    i1, i2 = order[0], order[1]
    if i1 == i2:
        return fit_two_point(pts, side)
    if i1 > i2:
        i1, i2 = i2, i1
    (x1, y1), (x2, y2) = pts[i1], pts[i2]
    if x2 == x1:
        return fit_two_point(pts, side)
    b = (y2 - y1) / ((x2 - x1) / 3600.0)
    return {'method': 'deep2', 'a': y1, 'b': b, 'n': len(pts), 't0': x1,
            'anchors': (pts[i1], pts[i2])}


def fit_touch(pts, atr15, side='high'):
    # O(n^3) scan: cap the input (the audit measured n=1013 -> 167s per
    # side; even at n=150 each fit costs ~1-2s and the test's many live_knits
    # calls stack them past the 300s cap) — past 60 swings the swing-pair
    # draw adds nothing over two_point
    if len(pts) > 60:
        return None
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


def break_check(knit, close, atr15, ts, scale=1.0):
    """(sign, line) — +1: the close is >=BREAK_BUF*ATR*scale ABOVE the line
    (the LONG break); -1: below by the buffer (the SHORT break); 0: no break.
    scale = the timeframe's noise multiplier (the green's 1m breaks need a
    wider band than the 15m's or any tick counts as a break)."""
    line = line_value(knit, ts)
    if line is None:
        return 0, None
    buf = BREAK_BUF_ATR * scale * (atr15 or 0)
    if close > line + buf:
        return 1, line
    if close < line - buf:
        return -1, line
    return 0, line


def wiggle_cancelled(knit, close, atr15, ts, fired_ts, direction, tf_min=15,
                     scale=1.0):
    """The fake-out rule: after a fired LONG, a close back BELOW the line by
    >WIGGLE_ATR*ATR*scale within WIGGLE_BARS*scale bars cancels (mirror for
    SHORT). tf_min = the pair's bar minutes; scale = the timeframe's noise
    multiplier (the 1m's window widens from 4 to 16 minutes).
    Returns True when the signal is cancelled (the caller logs + re-arms)."""
    if not knit or not fired_ts or not atr15:
        return False
    if (ts - fired_ts) / 60.0 > WIGGLE_BARS * scale * tf_min:
        return False
    line = line_value(knit, ts)
    if line is None:
        return False
    w = WIGGLE_ATR * scale * atr15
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


def _parse_ts(s):
    import datetime as _dt
    return int(_dt.datetime.strptime(s, '%Y-%m-%d %H:%M').replace(
        tzinfo=_dt.timezone.utc).timestamp())


def _price():
    """The live BTC price, or 0 when unavailable — fail-open: a missing or
    half-written prices.json must not take the six knits down with it (the
    status loop already skips a falsy price)."""
    import json
    try:
        with open(os.path.join(HERMES_DATA, 'prices.json')) as f:
            return float(json.load(f)['prices'].get('BTC') or 0)
    except Exception:
        return 0


def _line_entry(pts, atr15, side, now_ts, primary='touch'):
    """The fits + the live value + the status for ONE trendline.
    side='high' → the tops (broken when price is ABOVE); side='low' → the
    bottoms (broken when price is BELOW). primary names the displayed fit."""
    out = {'n': len(pts), 'atr15': atr15, 'line_now': None,
           'price_now': None, 'status': 'no-data'}
    if len(pts) < 2:
        return out
    ols = fit_ols(pts)
    if ols:
        ols['touches'] = touch_count(ols, pts, atr15)
        out['ols'] = ols
    tch = fit_touch(pts, atr15, side=side)
    if tch:
        tch['touches'] = touch_count(tch, pts, atr15)
        out['touch'] = tch
    two = fit_two_point(pts, side)   # always computed (the reported pen draw)
    if two:
        two['touches'] = touch_count(two, pts, atr15)
        out['two_point'] = two
    if primary == 'deep2':
        d2 = fit_deep2(pts, 'low' if side == 'low' else 'high')
        if d2:
            d2['touches'] = touch_count(d2, pts, atr15)
            out['deep2'] = d2
    # the float gate (the own-conclusions audit, CALIBRATED): a fit whose
    # swings sit median >5 ATR off its own line is a floating line — the
    # gen5 class (112/78 ATR, anchored max->last 2.1h apart on a 33h
    # window) must not display or fire. The threshold is 5, NOT the audit's
    # suggested 1: the CEO's APPROVED lines measure 1.0-4.1 ATR on this
    # metric (gen1.bottom = 4.14) and a 1-ATR gate would kill them; the
    # float monsters start at 8.3 (gen29.bottom).
    for _k in ('ols', 'touch', 'two_point', 'deep2'):
        _f = out.get(_k)
        if not _f or _f.get('a') is None:
            continue
        _res = sorted(abs(v - (_f['a'] + _f['b'] * ((t - _f['t0']) / 3600.0)))
                      for t, v in pts)
        if _res and _res[len(_res) // 2] > 5.0 * (atr15 or 0):
            out[_k] = None
    # finding 2: the fallback reads the GATED out dict — the pre-gate
    # tch/ols locals could name an flt-killed fit as the primary
    prim = out.get(primary) or out.get('touch') or out.get('ols')
    if prim:
        out['line_now'] = line_value(prim, now_ts)
        out['slope_pts_h'] = prim['b']
        out['method_primary'] = prim['method']
        out['touches'] = prim.get('touches')      # the PRIMARY's counts (the
        out['pierces'] = prim.get('pierces')      # display must not mix fits)
    # every fit carries last_touch (the newest swing): the signal's
    # projection skip and the chart's draw cap both test it — 'ols'/'touch'
    # had none, so an expired side sat on an uncapped line drawn to the
    # chart's right edge (bug-hunter finding 3b)
    for _k, _v in list(out.items()):
        if isinstance(_v, dict) and 'a' in _v and 'last_touch' not in _v and pts:
            _v['last_touch'] = pts[-1][0]
    return out


# ── the trend-generation lifecycle ──────────────────────────────────────
# The CEO's directive (2026-12-10): "as soon as a new trend is detected
# (new peaks and troughs) on each timeframe they show up and are actively
# tracked". A PAIR = one trend generation: it spawns when its predecessor's
# line breaks (the break IS the new-trend detection), lives fitted to its
# own window's swings, and CLOSES at its own break — a closed generation
# does NOT project into the present (the false-positive fix: an old
# window's extrapolation was evaluated against today's price and
# fabricated present-tense gaps/statuses). Colors = the generation slots.
GEN_PATH = os.path.join(HERMES_DATA, 'trendline_generations.json')
COLOR_SLOTS = ['#ffa726', '#42a5f5', '#ef5350', '#66bb6a', '#ab47bc', '#26c6da']  # orange, blue, red, green, purple, cyan


def _bootstrap_generations():
    """The CEO's four dictated generations (the documented narrative):
    1 orange 15m the decline channel (the A windows) — closed at its
                 6th-touch break (12-09 07:00)
    2 blue    5m the breakout leg (the B window) — closed when the price
                 fell out of the channel (12-09 19:15)
    3 red    15m the two-peak trend (the CEO's peaks, the fit bounded to
                 23:55; the bottom = the leg's troughs rolling) — ACTIVE
    4 green   1m the newest leg (from the second peak) — ACTIVE"""
    return [
        {'id': 1, 'tf': '15m', 'parent': None, 'end': '2026-12-09 07:00',
         'label': 'A \u00b7 decline', 'auto': False,   # the CEO's approved
         # lines stay (the orange is correct — no auto refit)
         'top': {'t0': TRENDLINE_A_T0, 't1': TRENDLINE_A_T1,
                 'primary': 'two_point', 'vocab': 'swing2'},
         'bottom': {'t0': TRENDLINE_FLOOR_T0, 't1': TRENDLINE_FLOOR_T1,
                    'primary': 'two_point', 'vocab': 'zigzag'}},
        # the CEO's dictated span: the orange break (8 Dec 22:00 UTC-5 =
        # 12-09 03:00 UTC) -> the blue break (9 Dec 14:00 UTC-5 = 12-09
        # 19:00 UTC). The CHANNEL model: the bottom = the pine-fitted rising
        # support, the top = its PARALLEL rail (the CEO: "blue upper should
        # be more of a channel parallel to the lower line")
        {'id': 2, 'tf': '5m', 'parent': None, 'end': '2026-12-09 19:00',
         'label': 'B \u00b7 breakout',
         'top': {'t0': TRENDLINE_B_T0, 't1': TRENDLINE_B_T1,
                 'primary': 'two_point', 'vocab': 'swing2'},
         # the OLS hug: the endpoint chord cut THROUGH the rally's candles
         # (at 12:45 the line 49,126 vs the candles 48,504-49,900)
         'bottom': {'t0': TRENDLINE_B_T0, 't1': TRENDLINE_B_T1,
                    'primary': 'ols', 'vocab': 'swing2'}},
        # the CHANNEL: the top = the pine-fitted falling resistance over the
        # pair's FULL span (the CEO: "red tops are not connected" — the
        # bounded two-peak window left the later lower-highs off the line),
        # the bottom = its PARALLEL rail
        {'id': 3, 'tf': '15m', 'parent': None, 'end': None,
         'label': 'R \u00b7 two-peak',
         'top': {'t0': TRENDLINE_R_TOP_T0, 't1': None,
                 'primary': 'two_point', 'vocab': 'swing2'},
         'bottom': {'t0': TRENDLINE_C_BOT_T0, 't1': None,
                    'primary': 'two_point', 'vocab': 'swing2'}},
        # the GREEN: the most recent trend (the CEO: "started at 10th Dec
        # 0900 UTC-5" = 12-10 14:00 UTC) — the auto channel: the pine fits
        # whichever side it validates, the other rail derives as its
        # parallel
        {'id': 4, 'tf': '1m', 'parent': None, 'end': None,
         'label': 'G \u00b7 recent',
         'top': {'t0': TRENDLINE_G_T0, 't1': None,
                 'primary': 'two_point', 'vocab': 'swing2'},
         'bottom': {'t0': TRENDLINE_G_T0, 't1': None,
                    'primary': 'two_point', 'vocab': 'swing2'}},
        # the MACRO pair (the CEO: 'the bigger tf trends seem to be missing
        # ... from 13th Dec 0300 UTC-5 to present, all the tops line up, and
        # the bottoms'): the 1h channel over that window — the scale above
        # the 15m chains that were covering only the inner breaks
        {'id': 25, 'tf': '1h', 'parent': None, 'end': None,
         'label': 'M \u00b7 macro', 'color': '#ffca28',
         'top': {'t0': '2026-12-13 08:00', 't1': None,
                 'primary': 'two_point', 'vocab': 'swing2'},
         'bottom': {'t0': '2026-12-13 08:00', 't1': None,
                    'primary': 'two_point', 'vocab': 'swing2'}},
        # NO bootstrapped green: per the CEO's model the green pair SPAWNS
        # from the red's break ("still to happen") — the lifecycle creates
        # it (gen4 = green by the color slot) and the micro-gen4/5/6 history
        # from the old model is cleared with the state reset,
    ]


def _fit_side_once(g, side, now_ts):
    """Fit the side's line ONCE and persist it in the generation — the
    chartist model: a trendline is DRAWN AT A MOMENT, then tracked; a re-fit
    every cycle makes the line drift under review (the swings extend, the
    ATR band breathes — the blue bottom moved 50,885->49,003 in an hour).
    Returns the frozen line or None (no swings yet)."""
    lines = g.get('lines') or {}
    w = g.get(side) or {}
    if side in lines:
        # a config window move invalidates the freeze (the line was fit on
        # the old span — the CEO's dictated windows must refit it)
        if lines[side].get('win') == [w.get('t0'), w.get('t1')]:
            return lines[side]
        lines.pop(side, None)
    entry = _gen_side(g, side, now_ts, _frozen_ok=False)
    prim = entry.get(entry.get('method_primary'))
    if not prim or prim.get('a') is None or prim.get('t0') is None:
        return None
    line = {'a': prim['a'], 'b': prim['b'], 't0': prim['t0'],
            'method': prim['method'],
            'touches': prim.get('touches'),
            'last_touch': prim.get('last_touch'),
            'win': [w.get('t0'), w.get('t1')]}
    lines[side] = line
    g['lines'] = lines
    return line


def load_generations():
    """The persisted generation list (bootstrapped on first load). The
    BOOTSTRAPS' dictated configs (windows, primaries, vocab, label, tf) are
    re-derived from the constants on every load — the file persists only the
    LIFECYCLE (the ends + the spawns), so a constants change (e.g. the
    display primary) reaches the live state without losing the
    close/spawn history."""
    try:
        with open(GEN_PATH) as f:
            gens = json.load(f).get('generations') or []
    except Exception:
        # finding 5: a populated-but-corrupt file is PRESERVED before the
        # bootstrap overwrites it (never lose the recorded ends/spawns)
        try:
            if os.path.exists(GEN_PATH):
                os.replace(GEN_PATH, GEN_PATH + '.corrupt')
        except OSError:
            pass
        gens = []
    if not gens:
        # the file is missing/corrupt/empty: the first run bootstraps
        gens = _bootstrap_generations()
        save_generations(gens)
        return gens
    try:
        boot = {g['id']: g for g in _bootstrap_generations()}
        changed = False
        have = {g.get('id') for g in gens}   # (the macro joins here)
        for gid, bg in boot.items():
            if gid not in have:
                gens.append(dict(bg))
                changed = True
        for g in gens:
            b = boot.get(g.get('id'))
            if b and not g.get('parent'):
                for k in ('tf', 'label', 'auto', 'color'):
                    if k in b:
                        g[k] = b[k]
                for side in ('top', 'bottom'):
                    g[side] = dict(b[side])
            # freeze the drawn lines ONLY for closed generations (the
            # reviewed pairs keep their stability); an ACTIVE pair
            # re-fits every cycle — that is the tracking the CEO wants
            if g.get('end'):
                for side in ('top', 'bottom'):
                    before = (g.get('lines') or {}).get(side)
                    after = _fit_side_once(g, side, int(time.time()))
                    if after is not None and after is not before:
                        changed = True
        if changed:
            save_generations(gens)
        return gens
    except Exception:
        # the sync/freeze failed: KEEP the loaded state — never fall
        # through to fresh bootstraps with a populated file on disk (the
        # 2026-12-17 state-reset incident: a raised exception here used to
        # clobber gen3/gen4's ends and drop gen5/gen21-30 entirely)
        return gens


def save_generations(gens):
    try:
        tmp = GEN_PATH + '.tmp'
        with open(tmp, 'w') as f:
            json.dump({'generations': gens}, f, indent=1)
        os.replace(tmp, GEN_PATH)
    except OSError:
        pass        # fail-open: the old file stays; the next load keeps it


def _gen_color(g):
    if g.get('color'):
        return g['color']       # the bootstraps may carry an explicit color
    return COLOR_SLOTS[(int(g.get('id', 1)) - 1) % len(COLOR_SLOTS)]


def _gen_side(g, side, now_ts, _frozen_ok=True):
    """One generation's side line: the swings in the side's window on the
    generation's TF, fitted with the side's primary. A CLOSED generation is
    evaluated at ITS END (historical line_now, no live gap/status — the
    no-projection rule); an active one at now."""
    import json as _json
    w = g.get(side) or {}
    tf = g.get('tf') or '15m'
    atr = atr_tf(tf)
    t0 = _parse_ts(w['t0'])
    t1 = _parse_ts(w['t1']) if w.get('t1') else None
    end_ts = _parse_ts(g['end']) if g.get('end') else None
    fit_end = t1 or end_ts or now_ts
    if end_ts and not t1:
        # a CLOSED generation's fit gets its break's own wiggle window as
        # confirmation headroom — the break's trough (e.g. the green leg's
        # 48,668 at 04:10, two minutes past the 04:08 break) is part of the
        # structure the line must reach; without it the deep2 anchors picked
        # an adjacent double-bottom and drew a +991/h near-vertical line.
        # The line's VALUE still evaluates at end (the no-projection rule).
        # (The earlier primary-scoping protected against touch-max churn —
        # moot now the lines are FROZEN at fit time.)
        fit_end = end_ts + WIGGLE_BARS * TF_MIN.get(tf, 15) * 60
    # the minimum fit window (BOTH branches), LOOPED until the data exists:
    # the 5/5 pivots need 11 bars and the ±2-bar legacy needs 2 swings — a
    # fixed 22-bar window still yielded gen26.bottom 1 low / 0 pivots
    # ('no-data' flicker -> the signal silently stops break-checking that
    # side). Step the START back until both vocabularies have data (capped
    # at 8 steps) — a window truncated by an early close OR a FRESH pair
    # younger than the pivot confirmation both extend instead of vanishing.
    min_bars = 2 * (AUTO_PIVOT_LEFT + AUTO_PIVOT_RIGHT + 1)
    for _step in range(8):
        if (fit_end - t0) < min_bars * TF_MIN.get(tf, 15) * 60:
            t0 = fit_end - min_bars * TF_MIN.get(tf, 15) * 60
        try:
            _hi, _lo, _prows = pivots_tf(tf, t0, fit_end)
            _n_sw = len(swings_tf(tf, t0, fit_end)[0])
            _n_pv = len(_hi if side == 'top' else _lo)
        except Exception:
            break
        if _n_sw >= 2 and _n_pv >= AUTO_MIN_TOUCHES:
            break
        t0 -= min_bars * TF_MIN.get(tf, 15) * 60
    vocab = w.get('vocab') or 'swing2'
    if vocab == 'zigzag':
        # +4h of zigzag confirmation space, trimmed back to the window
        hi, lo = swings_major_tf(tf, t0, fit_end + 4 * 3600)
        hi = [(ts, v) for ts, v in hi if ts <= fit_end]
        lo = [(ts, v) for ts, v in lo if ts <= fit_end]
    else:
        hi, lo = swings_tf(tf, t0, fit_end)
    pts = hi if side == 'top' else lo
    entry = _line_entry(pts, atr, 'high' if side == 'top' else 'low',
                        now_ts, primary=w.get('primary') or 'two_point')
    # the CEO's trusted pinescript (the casoon port): the auto line is the
    # displayed + break-checked primary when the scan finds one; the legacy
    # fits (ols/touch/two_point) stay as the signal's candidates and the
    # fallback for TOPS too young to yield 3 confirmed pivots. The BOTTOM
    # that EXPECTS the auto but finds none (the scan ran, no rail — the
    # pine-invalid direction, e.g. a falling support in a decline: the pine
    # only draws falling resistance and rising support) carries NO line —
    # its legacy fits are stripped so the signal cannot fire on a line the
    # pine would never draw. The TOP never strips (its legacy fits are the
    # documented candidates/fallback).
    if g.get('auto', True):
        cp = g.get('channel_primary')
        other = 'bottom' if side == 'top' else 'top'
        try:
            piv_hi, piv_lo, prows = pivots_tf(tf, t0, fit_end)
            pivs = piv_hi if side == 'top' else piv_lo
            _pivot_sparse = len(pivs) < AUTO_MIN_TOUCHES
            auto = find_auto_lines(pivs, prows, atr, side == 'top',
                                   tf_min=TF_MIN.get(tf, 15))
        except Exception:
            auto = None
            # a failure is NOT sparsity: the strip (no line) is the safe
            # direction — a possibly pine-invalid legacy rail must not slip
            # through because a read failed
            _pivot_sparse = False
        auto_expired = False
        if auto:
            entry['auto'] = auto     # kept for the record; the signal's
                                     # fits loop selects by method_primary,
                                     # so an expired auto is never iterated
            auto_live = (not auto.get('last_touch')
                         or auto['last_touch'] + PROJECT_BARS * TF_MIN.get(tf, 15) * 60
                         >= fit_end)
            auto_expired = not auto_live
            if auto_live:
                entry['method_primary'] = 'auto'
                entry['line_now'] = line_value(
                    auto, (end_ts if g.get('end') and not t1 else now_ts))
                entry['slope_pts_h'] = auto['b']
                entry['touches'] = auto['touches']
                entry['pierces'] = auto.get('pierces')
            # else: the auto EXPIRED (its last touch is more than
            # PROJECT_BARS before the window's end) — the legacy primary
            # (the config's, e.g. the max->last two_point) carries the side:
            # for a falling top that is the descending line through the
            # extremes, not the flat early-cluster fit that died with the
            # price
        elif side == 'bottom' and auto is None and _pivot_sparse:
            # the scan could not even START (fewer than 3 confirmed pivots —
            # the macro's 1h window: only 2) — the legacy swing-based fit is
            # a legitimate rail here (keep the entry's ols/touch/two_point)
            pass
        # (the no-line STRIP removed: under the unconstrained scan a miss
        # is a DATA limit — no 3-touch line exists — not the pine-invalid
        # direction the strip was built for; the chartist's 2-point legacy
        # is the fallback and the quality gates (flt 5x, n>=5, the touch
        # maturity) guard it. The strip was killing gen29/gen30's bottoms
        # outright.)
    frozen = ((g.get('lines') or {}).get(side)
              if _frozen_ok and g.get('end') else None)
    if frozen and frozen.get('a') is not None:
        # the DRAWN line (persisted at fit time) is the line — the fresh
        # fits stay in the entry as the signal's secondary candidates
        knit = dict(frozen)
        if knit.get('touches') is None:
            knit['touches'] = touch_count(knit, pts, atr)
        entry[frozen.get('method') or 'two_point'] = knit
        entry['method_primary'] = frozen.get('method') or 'two_point'
        if g.get('end'):
            entry['line_now'] = line_value(knit, end_ts or now_ts)
        else:
            entry['line_now'] = line_value(knit, now_ts)
        entry['slope_pts_h'] = knit['b']
        entry['touches'] = knit['touches']
    if g.get('end'):
        # the closed generation: the line's value at ITS END, never at now
        prim = entry.get(entry.get('method_primary')) or entry.get('two_point')
        if prim and end_ts:
            entry['line_now'] = line_value(prim, end_ts)
        entry['status'] = 'CLOSED'
        entry['closed_at'] = g['end']
        entry['gap_pts'] = None
        entry['price_now'] = None
    # finding 2: the maturity gate must count only the POST-break touches —
    # a fresh pair's window was extended back (finding 1) and would
    # otherwise include the PREVIOUS generation's swings (gen26 anchored at
    # 07:30 for an 08:30 break): a spawned pair could arm on the old
    # trend's structure for its first <=22 bars
    since = _parse_ts(w.get('t0')) if w.get('t0') else None
    if since and entry.get('touches') is not None:
        try:
            _fit_for_gate = (entry['auto']
                             if entry.get('method_primary') == 'auto'
                             else entry.get(entry.get('method_primary')))
            if _fit_for_gate and _fit_for_gate.get('a') is not None:
                _a = _fit_for_gate['a']
                _b = _fit_for_gate['b']
                _t0f = _fit_for_gate['t0']
                if entry.get('method_primary') == 'auto':
                    _pool = [(t, v) for _, t, v in
                             (piv_hi if side == 'top' else piv_lo) if t >= since]
                    _tol = (atr or 0) * AUTO_TOL_MULT
                else:
                    _pool = [(t, v) for t, v in pts if t >= since]
                    _tol = (atr or 0) * TOUCH_BAND_ATR
                entry['touches_post'] = sum(
                    1 for t, v in _pool
                    if abs(v - (_a + _b * ((t - _t0f) / 3600.0))) <= _tol)
        except Exception:
            entry.pop('touches_post', None)
    return entry


def close_generation(gen_id, break_ts):
    """A generation's break CONFIRMED (its shadow state survived the wiggle
    window): freeze it at its break and SPAWN its successor — the new
    trend's pair (the same TF, the windows rolling from the break, the pen
    draw, the next color slot). Idempotent; returns the successor or None.
    break_ts = epoch seconds."""
    gens = load_generations()
    g = next((x for x in gens if x.get('id') == gen_id), None)
    if not g or g.get('end'):
        return None
    iso = time.strftime('%Y-%m-%d %H:%M', time.gmtime(int(break_ts)))
    g['end'] = iso
    new_id = max(int(x.get('id', 0)) for x in gens) + 1
    if TF_MIN.get(g.get('tf') or '15m', 15) < 5:
        # a MICRO pair (the 1m) closes WITHOUT spawning: its successor
        # would be another micro trend (the endless gen6+ spam the CEO
        # saw); the >=5m chains are the 'bigger ones' we keep tracking
        save_generations(gens)
        return None
    succ = {'id': new_id, 'tf': g.get('tf'), 'parent': gen_id, 'end': None,
            'label': f'gen {new_id}',
            'top': {'t0': iso, 't1': None, 'primary': 'two_point',
                    'vocab': 'swing2'},
            'bottom': {'t0': iso, 't1': None, 'primary': 'ols',
                       'vocab': 'swing2'}}
    gens.append(succ)
    save_generations(gens)
    return succ



# ── the Auto-Trendlines port (the CEO's trusted pinescript) ──────────────────
# Ported from casoon/pine-scripts auto_trendlines.pine v1.2.0
# (WavesUnchained) — "the pinescript that predicted these multiframe
# trendlines well" (the CEO, 2026-12-10). The pieces my earlier fits lacked:
# the DIRECTIONAL prior (falling-resistance / rising-support anchors only),
# the 1.0xATR tolerance (0.25 was 4x too tight — it threaded noise), the
# extreme-anchor tolerance doubling, the violation-% filter, the relevance
# filter, the composite quality score and the greedy non-overlap selection.
AUTO_MIN_TOUCHES = 3
AUTO_TOL_MULT = 1.0          # x ATR — the pine's default
AUTO_MIN_SPAN_BARS = 15
AUTO_MAX_VIOL_PCT = 20.0
AUTO_MAX_PIVOTS = 30
PROJECT_BARS = 30            # bars past the last touch a line lives (the
                             # pine's projectBars) — beyond it the line is
                             # expired: no break check, no draw (the steep
                             # micro-lines otherwise 'break' trivially the
                             # moment price is above their plunge)
AUTO_PIVOT_LEFT = 5
AUTO_PIVOT_RIGHT = 5


def pivots_tf(tf, t0, t1, left=None, right=None):
    """The pine's ta.pivothigh/pivotlow port: bar i is a pivot HIGH when its
    high dominates `left` bars before and `right` bars after (the pivot's bar
    = i). Returns (highs, lows) as [(bar_idx, ts, price)] — bar_idx is the
    position within the fetched window's bar array."""
    left = AUTO_PIVOT_LEFT if left is None else left
    right = AUTO_PIVOT_RIGHT if right is None else right
    table = TF_TABLE.get(tf, 'candles_15m')
    con = _db()
    try:
        cur = con.cursor()
        cur.execute(
            f"SELECT ts, high, low, close FROM {table} WHERE token='BTC' "
            "AND is_closed=1 AND ts BETWEEN ? AND ? ORDER BY ts", (t0, t1))
        rows = cur.fetchall()
    finally:
        con.close()
    highs, lows = [], []
    n = len(rows)
    for i in range(left, n - right):
        win = rows[i - left:i + right + 1]
        if rows[i][1] == max(r[1] for r in win):
            highs.append((i, rows[i][0], rows[i][1]))
        if rows[i][2] == min(r[2] for r in win):
            lows.append((i, rows[i][0], rows[i][2]))
    return highs, lows, rows


def find_auto_lines(pivots, rows, atr, is_resist, tf_min=15,
                    directional=False):
    """The casoon Directional-scan port (see the block header). pivots =
    [(bar_idx, ts, price)] chronological; rows = the window's bars (the
    closes for the violation filter + the bar-index mapping). Returns the
    selected line as {'a','b','t0','method':'auto','touches','violations',
    'score'} in the a + b*(t-t0)/3600 form (b in pts/hour), or None.
    Greedy non-overlap with max_lines=1 (one drawn line per side — the
    strongest candidate wins).

    The pivot cap (the pine's own maxPivots param, which the port
    never applied): the pair scan is O(pivots^3) with the inlier
    re-count — 130 pivots cost 1.4s per side and a 700-pivot 1m
    window would cost minutes on every load. Keep the most recent
    60 (the pine's buffer holds the recent pivots); every current
    15m/5m/1h window fits under it, so only the long 1m refits are
    affected."""
    try:
        pivots = pivots[-60:]
        n = len(pivots)
        if n < AUTO_MIN_TOUCHES or not atr or atr <= 0 or len(rows) < 2:
            return None
        tol = atr * AUTO_TOL_MULT
        xs = [p[0] for p in pivots]
        ys = [p[2] for p in pivots]
        closes = [r[3] for r in rows]
        last_idx = len(rows) - 1

        # the extreme threshold: the 15th percentile of the pivot prices
        # (the pine's topThresh) — anchors at the extreme earn a 2x
        # tolerance and the score's extreme bonus
        srt = sorted(ys, reverse=is_resist)
        top_idx = max(0, int(n * 0.15) - 1)
        top_thresh = srt[top_idx] if srt else None

        cands = []
        for i in range(n - 1):
            for j in range(i + 1, n):
                xi, yi = xs[i], ys[i]
                xj, yj = xs[j], ys[j]
                if xi == xj:
                    continue
                slope0 = (yj - yi) / (xj - xi)
                # the channel model (the CEO: "assume the trend is a channel
                # unless it actually isn't"): the rails are fitted to their
                # own pivots UNCONSTRAINED — parallel/widening/narrowing all
                # emerge from the data (the pine's Directional prior is kept
                # as an option but it blocked the red's narrowing bottom and
                # an uptrend's rising top)
                if directional and is_resist and slope0 > 0:
                    continue
                if directional and not is_resist and slope0 < 0:
                    continue
                intercept0 = yi - slope0 * xi
                anchor_at_top = top_thresh is not None and (
                    (is_resist and (yi >= top_thresh or yj >= top_thresh))
                    or (not is_resist and (yi <= top_thresh or yj <= top_thresh)))
                eff_tol = tol * 2.0 if anchor_at_top else tol
                # the inliers of the ANCHOR line
                inl = [k for k in range(n)
                       if abs(ys[k] - (slope0 * xs[k] + intercept0)) <= eff_tol]
                if len(inl) < AUTO_MIN_TOUCHES:
                    continue
                # the Combinatorial + Outer (the pine's fitMode default):
                # OLS refit through ALL the inliers, then shift the line to
                # the OUTERMOST inlier (the resistance up to its highest
                # touch / the support down to its lowest) — this is what
                # makes the line sit ON the peaks and troughs instead of
                # merely near them
                sx = sum(xs[k] for k in inl)
                sy = sum(ys[k] for k in inl)
                sxx = sum(xs[k] * xs[k] for k in inl)
                sxy = sum(xs[k] * ys[k] for k in inl)
                m = len(inl)
                denom = m * sxx - sx * sx
                if denom == 0:
                    continue
                slope = (m * sxy - sx * sy) / denom
                intercept = (sy - slope * sx) / m
                # NO Outer shift (the own-conclusions round's diagnosis):
                # the shift to the outermost inlier DISQUALIFIES the rest of
                # a trending sequence — a rising support shifted down to its
                # lowest (earliest) inlier puts every later low outside the
                # re-count band (gen29/gen30's bottoms: no line at all), and
                # the same lift killed the falling-top candidates earlier.
                # The plain OLS through the inliers threads the sequence;
                # the extreme-touch aesthetic (the bounded Outer) can come
                # back if the CEO asks for touch-the-extreme lines.
                # the re-evaluated touches on the shifted line (the pine
                # re-counts with the base tolerance)
                touches, sum_res, old_b, new_b = 0, 0.0, xi, xj
                for k in range(n):
                    expected = slope * xs[k] + intercept
                    resid = abs(ys[k] - expected)
                    if resid <= tol:
                        sum_res += resid
                        old_b = min(old_b, xs[k])
                        new_b = max(new_b, xs[k])
                        touches += 1
                if touches < AUTO_MIN_TOUCHES:
                    continue
                span = new_b - old_b
                if span < AUTO_MIN_SPAN_BARS:
                    continue
                # the projection filter (the pine's projectBars as a
                # CANDIDATE gate): a line whose newest touch is more than
                # PROJECT_BARS before the window's end is a stale cluster
                # hugging the window's start (gen24's flat top: the last
                # touch 54 bars early, then flat through the whole decline)
                # — it must not win the scan
                if last_idx - new_b > PROJECT_BARS:
                    continue
                # the relevance filter (the pine's relevanceATR = 5x): the
                # line must sit near the price at the window's end. At a
                # real break that is automatic (the break IS the crossing);
                # this rejects lines that never came near price — gen29's
                # void bottom (6,000 pts below, ~13xATR at the current
                # volatility — a 15x threshold let it survive). The blue's
                # 10.6-ATR line is FROZEN in the state and never refit, so
                # it is no longer a constraint on this threshold.
                if abs(slope * last_idx + intercept - closes[last_idx]) > 5.0 * atr:
                    continue

                # the violation %: the closes between the anchors that sit
                # beyond the line by more than the tolerance (the pine's
                # violSrc=Close)
                violations = 0
                for ibar in range(int(old_b) + 1, int(new_b)):
                    if 0 <= ibar <= last_idx:
                        line_y = slope * ibar + intercept
                        c = closes[ibar]
                        if (is_resist and c > line_y + tol) or (
                                not is_resist and c < line_y - tol):
                            violations += 1
                viol_pct = 100.0 * violations / max(1, span)
                # the violation filter only rejects DIRECTIONAL lines: a
                # falling support in a decline is "violated" by every new
                # low (that's the trend progressing, not the line failing) —
                # the score's violation penalty still ranks it down fairly
                if directional and viol_pct > AUTO_MAX_VIOL_PCT:
                    continue

                # the composite score: touches * span * extreme * recency *
                # fit * violation (the pine's formula)
                extreme_touches = 0
                if top_thresh is not None:
                    for k in range(n):
                        if abs(ys[k] - (slope * xs[k] + intercept)) <= tol:
                            if ((is_resist and ys[k] >= top_thresh)
                                    or (not is_resist and ys[k] <= top_thresh)):
                                extreme_touches += 1
                recency = last_idx - new_b
                rec_bonus = max(0.2, 1.0 - recency / max(1, AUTO_MAX_PIVOTS * 5))
                avg_res = sum_res / touches if touches else tol
                fit_fact = 1.0 / (1.0 + avg_res / tol)
                viol_pen = 1.0 / (1.0 + viol_pct / 5.0)
                ext_bonus = (0.5 if extreme_touches == 0
                             else min(3.0, 1.0 + extreme_touches * 0.5))
                score = (touches * span * ext_bonus * rec_bonus
                         * fit_fact * viol_pen)
                cands.append({'slope': slope, 'intercept': intercept,
                              'old_b': old_b, 'new_b': new_b,
                              'touches': touches, 'violations': violations,
                              'score': score, 'sum_res': sum_res})

        if not cands:
            return None
        # the greedy non-overlap: the top-scoring candidate first; its
        # inliers are consumed (max_lines = 1 for the drawn line)
        cands.sort(key=lambda c: -c['score'])
        best = cands[0]

        # the display form: the line through the (idx, price) space,
        # re-expressed as a + b*(t - t0)/3600 (b in pts/hour)
        bar_secs = tf_min * 60
        t0_ts = rows[int(best['old_b'])][0]
        a = best['slope'] * best['old_b'] + best['intercept']
        b_per_hour = best['slope'] * 3600.0 / bar_secs
        return {'method': 'auto', 'a': a, 'b': b_per_hour, 't0': t0_ts,
                'touches': best['touches'],
                'violations': best['violations'],
                'pierces': best['violations'],
                'last_touch': rows[int(best['new_b'])][0],
                'score': round(best['score'], 1), 'n': n}
    except Exception:
        return None      # fail-open: the legacy fits stay as the fallback

def live_knits(now_ts=None):
    """The trend generations (the CEO's dynamic lifecycle — see the block
    above): every ACTIVE pair fitted from its own window's swings and
    evaluated against the live price; every CLOSED pair frozen at its own
    break (no projection). Returns {'generations': [...]}; never raises."""
    out = {'generations': []}
    try:
        import json as _json
        now_ts = now_ts or int(time.time())
        price = _price()
        for g in load_generations():
            entry = {'id': g.get('id'), 'tf': g.get('tf'),
                     'color': _gen_color(g),
                     'label': g.get('label') or f"gen {g.get('id')}",
                     'end': g.get('end'), 'active': not g.get('end'),
                     'top': _gen_side(g, 'top', now_ts),
                     'bottom': _gen_side(g, 'bottom', now_ts)}
            if entry['active']:
                for side in ('top', 'bottom'):
                    e = entry[side]
                    if e.get('line_now') and price:
                        gap = price - e['line_now']
                        e['gap_pts'] = gap
                        e['price_now'] = price
                        # the >=3-touch gate applies to SPAWNED generations
                        # only (the auto-detected ones) — the bootstrapped
                        # pairs are the CEO's lines by dictation (their
                        # touch counts are display information, and the band
                        # flickers with the ATR)
                        if g.get('parent') and (e.get('touches') or 0) < 3:
                            e['status'] = 'IMMATURE'
                        else:
                            # the same noise-scaled band the break check
                            # uses: a dash status BROKEN must mean the
                            # signal would fire (no noise statuses on the 1m)
                            _buf = (BREAK_BUF_ATR * noise_scale(g.get('tf') or '15m')
                                    * (e.get('atr15') or 0))
                            e['status'] = ('BROKEN'
                                           if (side == 'top' and gap > _buf)
                                           or (side == 'bottom' and gap < -_buf)
                                           else 'ARMED')
            out['generations'].append(entry)
    except Exception as e:      # fail-open: the dashboard shows what it can
        out['_error'] = str(e)
    return out


def atr_tf(tf):
    """The 14-period ATR on the pair's timeframe (the band arithmetic)."""
    table = TF_TABLE.get(tf, 'candles_15m')
    con = _db()
    try:
        cur = con.cursor()
        cur.execute(
            f"SELECT high, low, close FROM {table} WHERE token='BTC' "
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


def _atr15():
    """Compatibility alias — line A's (15m) ATR."""
    return atr_tf('15m')
