#!/usr/bin/env python3
"""Trendline-break signal — the SHADOW build (CEO 2026-12-09, the spec
brain/2026-12-09_trendline-break-spec.md; the CEO's windows are UTC-5 → +5h).

On each run (every minute, on the last CLOSED 15m bar):
  * knit the PEAK line (trailing TRENDLINE_PEAK_LOOKBACK_H) and the BOTTOM
    line (from the last peak-line break — the CEO's "knit the bottoms from
    the break" rule), both fitters (OLS + the chartist touch-max line);
  * break_check each fit: close ≥0.1·ATR15 beyond the line → the LONG/SHORT
    break. TRENDLINE_SHADOW=True (the shipped default) logs
    `TRENDLINE-SHADOW <dir> would-fire [...]` for BOTH fitters and emits
    NOTHING; flipping the shadow off emits via add_signal (the standard
    confluence/cooldown/merge machinery);
  * the wiggle: after a fired break, a close back through the line by
    >0.3·ATR15 within 4 bars is the fake-out → the shadow logs
    `would-cancel` and clears the state (a fresh re-break is a new signal).
    The live path's stop sits at the line + the wiggle band (phase 2).

The shadow state lives in data/trendline_shadow_state.json (per-direction:
the fired ts + the knit, so a later cycle can evaluate the cancellation).
"""
import json
import os
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'))

import trendlines as TL
from paths import HERMES_DATA

SIGNAL_LOG = '/var/www/hermes/logs/signals.log'
STATE_PATH = os.path.join(HERMES_DATA, 'trendline_shadow_state.json')
SOURCE = 'trendline_break'


def _log(msg):
    print(msg)
    try:
        with open(SIGNAL_LOG, 'a') as f:
            f.write(msg + '\n')
    except OSError:
        pass


def _load_state():
    try:
        with open(STATE_PATH) as f:
            return json.load(f)
    except Exception:
        return {}


def _save_state(state):
    try:
        tmp = STATE_PATH + '.tmp'
        with open(tmp, 'w') as f:
            json.dump(state, f)
        os.replace(tmp, STATE_PATH)
    except OSError as e:
        _log(f"[trendline] state save failed (non-blocking): {e}")


def _last_closed_15m():
    import sqlite3
    con = sqlite3.connect(
        f"file:{os.path.join(HERMES_DATA, 'candles.db')}?mode=ro", uri=True)
    try:
        cur = con.cursor()
        cur.execute(
            "SELECT ts, close FROM candles_15m WHERE token='BTC' AND is_closed=1 "
            "ORDER BY ts DESC LIMIT 1")
        return cur.fetchone()
    finally:
        con.close()


def run(prices_dict=None):
    from hermes_constants import (TRENDLINE_ENABLED, TRENDLINE_SHADOW)
    if not TRENDLINE_ENABLED:
        return 0
    bar = _last_closed_15m()
    if not bar:
        return 0
    ts, close = bar
    atr15 = TL._atr15()
    if not atr15:
        return 0

    live = TL.live_knits(now_ts=ts)
    if not live or '_error' in live:
        _log(f"[trendline] knit error (non-blocking): {live.get('_error') if live else 'none'}")
        return 0

    state = _load_state()
    emitted = 0
    for direction, side in (('long', +1), ('short', -1)):
        # the LONG = the peak line only; the SHORT = the post-break bottom
        # line AND the CEO's dictated channel floor (line A's lower rail —
        # "if that trendline had been broken we would go short")
        if direction == 'long':
            entries = [live.get('peak') or {}]
        else:
            entries = [live.get('bottom') or {}, live.get('floor') or {}]
        fits = []
        for entry in entries:
            prim = entry.get('touch') or entry.get('ols')
            for f in (prim, entry.get('ols'), entry.get('touch')):
                if f is not None and not any(f is g for g in fits):
                    fits.append(f)          # the primary fit first, then the others
        if not fits:
            continue

        # ── the wiggle: a fired break re-crossed inside the window = the fake-out
        # (evaluated against the knit that ACTUALLY fired — stored in the state)
        st = state.get(direction)
        if st and (ts - int(st.get('fired_ts', 0))) / 60.0 > TL.WIGGLE_BARS * 15:
            # the wiggle window expired: the event is settled — clear the stale
            # state (the lines roll as the windows advance; a stale state would
            # otherwise suppress the NEXT break's event forever)
            state.pop(direction, None)
            _save_state(state)
            st = None
        st_knit = {'a': st['a'], 'b': st['b'], 't0': st['t0']} if st else None
        if st and TL.wiggle_cancelled(st_knit, close, atr15, ts,
                                      int(st.get('fired_ts', 0)), direction):
            _log(f"TRENDLINE-SHADOW {direction.upper()} would-CANCEL (wiggle): "
                 f"close {close:,.0f} re-crossed the knit "
                 f"{TL.line_value(st_knit, ts):,.0f} within "
                 f"{TL.WIGGLE_BARS} bars — the fake-out, state cleared")
            state.pop(direction, None)
            _save_state(state)
            st = None

        # ── an ACTIVE break is an event, not a state: while the state holds,
        # the price staying beyond the line must NOT re-fire every cycle (the
        # first shadow run spammed the LONG 2×/cycle). The wiggle-cancel above
        # clears the state → the re-break below is the fresh event (the
        # thrownumber). The primary fit (the touch line) is evaluated first.
        if st:
            continue
        primary = entry.get('touch') or entry.get('ols')
        fits = ([primary] if primary else []) + [f for f in fits if f is not primary]
        fired = False
        for fit in fits:
            sign, line = TL.break_check(fit, close, atr15, ts)
            if sign != side or line is None:
                continue
            touches = fit.get('touches', TL.touch_count(fit, [], atr15))
            r2 = fit.get('r2')
            head = (f"TRENDLINE-SHADOW {direction.upper()} would-fire "
                    f"[{fit['method']}] close {close:,.0f} vs knit {line:,.0f} "
                    f"(+{abs(close - line):,.0f}pts, n={fit.get('n')} "
                    f"touches={touches} pierces={fit.get('pierces', '—')}"
                    f"{', R²=%.2f' % r2 if r2 is not None else ''})")
            if TRENDLINE_SHADOW:
                _log(head)
                if not fired:       # the first fit owns the wiggle state
                    state[direction] = {'fired_ts': ts, 'method': fit['method'],
                                        'a': fit['a'], 'b': fit['b'], 't0': fit['t0']}
                    _save_state(state)
                    fired = True
                emitted += 1
            else:
                # live: ONE emission per event (the primary fit), the standard
                # merge-by-direction machinery dedups any later re-breaks
                try:
                    from signal_schema import add_signal
                    add_signal('BTC', direction.upper(), SOURCE, SOURCE,
                               confidence=65, price=close, timeframe='15m')
                    _log(f"[trendline] LIVE {direction.upper()} emitted at {close:,.0f} "
                         f"(knit {line:,.0f}, {fit['method']}, touches={touches})")
                    state[direction] = {'fired_ts': ts, 'method': fit['method'],
                                        'a': fit['a'], 'b': fit['b'], 't0': fit['t0']}
                    _save_state(state)
                    emitted += 1
                    break
                except Exception as e:
                    _log(f"[trendline] LIVE emit failed (non-blocking): {e}")
                    break
    return emitted


if __name__ == '__main__':
    n = run()
    print(f"[trendline] run complete: {n} {'shadow events' if True else ''}")
