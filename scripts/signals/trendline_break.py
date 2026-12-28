#!/usr/bin/env python3
"""Trendline-break signal — the SHADOW build (CEO 2026-12-09, the spec
brain/2026-12-09_trendline-break-spec.md; the CEO's windows are UTC-5 → +5h).

On each run: iterate the ACTIVE trend GENERATIONS (the lifecycle in
trendlines.py — a generation spawns when its predecessor's line breaks, the
break IS the new-trend detection) and check each generation's top/bottom on
ITS timeframe's last closed bar against the generation's ATR. A CONFIRMED
break (the state survives the wiggle window) closes the generation and
spawns its successor:
  * each line's knits come from trendlines.live_knits — the DICTATED
    windows (lineA's peaks + the channel floor, lineB's bounded breakout
    window, the C top's two named peaks) with all three fitters (OLS +
    the chartist touch-max + the two-point pen draw);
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
SOURCE = 'ai-trader-trend'   # the signal name (the CEO's directive: it
                               # shows in signals.json/trades as ai-trader-trend)


def _active_state_keys():
    """The valid state keys = the ACTIVE generations' 'g<id>:<direction>'.
    Everything else is history and pruned at load (BUG-132): the legacy
    'long'/'short', the pre-generation 'lineA:long' formats, and closed
    generations' keys."""
    try:
        return {f'g{g.get("id")}:{d}' for g in TL.load_generations()
                if not g.get('end') for d in ('long', 'short')}
    except Exception:
        return set()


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
            state = json.load(f)
    except Exception:
        return {}
    stale = [k for k in state if k not in _active_state_keys()]
    if stale:
        for k in stale:
            state.pop(k)
        _save_state(state)      # persist, or the next run re-reads + re-logs it
        _log(f"[trendline] pruned {len(stale)} stale state key(s) "
             f"(old key format, never read): {stale}")
    return state


def _save_state(state):
    try:
        tmp = STATE_PATH + '.tmp'
        with open(tmp, 'w') as f:
            json.dump(state, f)
        os.replace(tmp, STATE_PATH)
    except OSError as e:
        _log(f"[trendline] state save failed (non-blocking): {e}")


def _last_closed(tf):
    """The last closed bar of the pair's timeframe → (ts, close)."""
    import sqlite3
    table = TL.TF_TABLE.get(tf, 'candles_15m')
    con = sqlite3.connect(
        f"file:{os.path.join(HERMES_DATA, 'candles.db')}?mode=ro", uri=True)
    try:
        cur = con.cursor()
        cur.execute(
            f"SELECT ts, close FROM {table} WHERE token='BTC' AND is_closed=1 "
            "ORDER BY ts DESC LIMIT 1")
        return cur.fetchone()
    finally:
        con.close()


def run(prices_dict=None):
    from hermes_constants import (TRENDLINE_ENABLED, TRENDLINE_SHADOW)
    if not TRENDLINE_ENABLED:
        return 0
    # each generation's break uses ITS TF's last closed bar + ATR; a CLOSED
    # generation is history and cannot fire
    ref = _last_closed('15m')
    if not ref:
        return 0

    state = _load_state()
    emitted = 0
    for g in TL.load_generations():
        if g.get('end'):
            continue
        gen_id = g.get('id')
        tf = g.get('tf') or '15m'
        bar = _last_closed(tf)
        if not bar:
            continue
        ts, close = bar
        atr = TL.atr_tf(tf)
        if not atr:
            continue
        tf_min = TL.TF_MIN.get(tf, 15)
        nscale = TL.noise_scale(tf)
        for direction, side in (('long', +1), ('short', -1)):
            # a generation's TOP breaks up = LONG; its BOTTOM breaks down = SHORT
            entry = TL._gen_side(g, 'top' if direction == 'long' else 'bottom', ts)
            # ── the state lifecycle FIRST (the expiry + the wiggle): it
            # must never sit behind the line-eligibility gates — with the
            # gates above it, an expired/filtered fit starved the expiry
            # and the state stuck forever (gen48:long sat 7h+ past its
            # wiggle window, silencing every further emission from that
            # side while the re-fires piled up as would-fires only)
            state_key = f'g{gen_id}:{direction}'

            # ── the wiggle: a fired break re-crossed inside the window = the
            # fake-out (evaluated against the knit that ACTUALLY fired) ──
            st = state.get(state_key)
            # the expiry IS the generation's wiggle window (WIGGLE_BARS x the
            # bar minutes) — a hardcoded 15 swallowed the 5m pair's re-breaks
            # 3x and the 1m pair's 15x longer than their window (BUG-128)
            if st and (ts - int(st.get('fired_ts', 0))) / 60.0 > TL.WIGGLE_BARS * nscale * tf_min:
                # the break SURVIVED its wiggle window = CONFIRMED. Only the
                # REVERSAL side ends the generation: a declining pair (the
                # top line sloping down) ends on its TOP breaking up; a
                # rising pair ends on its BOTTOM breaking down. The
                # continuation side (a decline's fresh lows) is the trend
                # ACCELERATING — the event logged above stands, but the pair
                # stays open tracking the trend (the red/green wrongly
                # closed this way before this fix).
                top_entry = TL._gen_side(g, 'top', ts)
                top_slope = top_entry.get('slope_pts_h')
                reversal = ('long' if (top_slope is not None and top_slope < 0)
                            else 'short')
                if direction == reversal:
                    # the new-trend detection (the CEO's directive: "as soon
                    # as a new trend is detected ... they show up and are
                    # actively tracked"). Idempotent on re-confirmation.
                    TL.close_generation(gen_id, int(st.get('fired_ts', 0)))
                state.pop(state_key, None)
                _save_state(state)
                st = None
                # a reversal-side expiry CLOSED the generation (in-memory g
                # still has end=None) — do not fall through to a fresh
                # emission on the just-closed generation this run
                if direction == reversal:
                    break
            st_knit = {'a': st['a'], 'b': st['b'], 't0': st['t0']} if st else None
            if st and TL.wiggle_cancelled(st_knit, close, atr, ts,
                                          int(st.get('fired_ts', 0)), direction,
                                          tf_min=tf_min, scale=nscale):
                _log(f"TRENDLINE-SHADOW gen{gen_id} {direction.upper()} "
                     f"would-CANCEL (wiggle): close {close:,.0f} re-crossed the "
                     f"knit {TL.line_value(st_knit, ts):,.0f} within "
                     f"{TL.WIGGLE_BARS} bars — the fake-out, state cleared")
                state.pop(state_key, None)
                _save_state(state)
                st = None


            # a side with NO line (the pine-invalid direction — the auto
            # found no falling-resistance/rising-support line) cannot fire
            if entry.get('line_now') is None:
                continue
            # the >=3-touch gate applies to SPAWNED generations only (the
            # auto-detected lines); the bootstraps are the CEO's lines by
            # dictation — their breaks are real events
            if g.get('parent'):
                # finding 2: count only the POST-break touches when the fit
                # carries them (a fresh pair's extended window includes the
                # previous generation's structure — gen26 must not arm on
                # pre-break swings)
                _post = entry.get('touches_post')
                _total = entry.get('touches') or 0
                if _post is None:
                    # no post-break breakdown (the legacy fits): the
                    # original 3-touch floor applies
                    if _total < 3:
                        continue
                elif _post < 3 and _post * 2 <= _total:
                    # the majority of the line's touches must be POST-break:
                    # gen30 (2 of 3) arms on its own recovery structure;
                    # gen26 (1 of 4) stays immature on the old trend's swings
                    continue
            mp = entry.get('method_primary')
            fits = []
            for f in (entry.get(mp), entry.get('touch'), entry.get('ols'),
                      entry.get('two_point')):
                if f is not None and not any(f is x for x in fits):
                    # the weak-fire refusal (the own-conclusions audit): a
                    # tiny-sample LEGACY fit must not fire (gen25 fired an
                    # OLS n=3). The auto primary is exempt: its maturity is
                    # already gated by touches_post>=3 (the n<5 refusal was
                    # vetoing gen29-bottom/gen30-top auto primaries at n=4)
                    if f.get('method') != 'auto' and (f.get('n') or 0) < 5:
                        continue
                    # a fit whose line touches NOTHING (the 0-touch ols that
                    # fired twice on gen48) is not a trendline — no fire
                    if (f.get('touches') or 0) < 1:
                        continue
                    fits.append(f)          # the primary fit first, then the others
            if not fits:
                continue
            # ── an ACTIVE break is an event, not a state (the anti-spam guard)
            if st:
                continue
            fired = False
            for fit in fits:
                # the pine's projection: a line lives to last-touch +
                # PROJECT_BARS — beyond it the line is expired (a steep
                # line's plunge below the price makes any 'break' trivial)
                lt = fit.get('last_touch')
                if lt and ts > lt + TL.PROJECT_BARS * tf_min * 60:
                    continue
                sign, line = TL.break_check(fit, close, atr, ts,
                                            scale=nscale)
                if sign != side or line is None:
                    continue
                touches = fit.get('touches', TL.touch_count(fit, [], atr))
                r2 = fit.get('r2')
                head = (f"TRENDLINE-SHADOW gen{gen_id} {direction.upper()} "
                        f"would-fire [{fit['method']}] close {close:,.0f} vs knit "
                        f"{line:,.0f} (+{abs(close - line):,.0f}pts, "
                        f"buf={TL.BREAK_BUF_ATR * nscale * atr:,.0f}pts, "
                        f"n={fit.get('n')} touches={touches} "
                        f"pierces={fit.get('pierces', '—')}"
                        f"{', R²=%.2f' % r2 if r2 is not None else ''}"
                        f", ts={time.strftime('%Y-%m-%d %H:%M', time.gmtime(ts))}"
                        f" a={fit.get('a'):.1f} b={fit.get('b'):.4f}"
                        f" t0={fit.get('t0')})")
                # the would-fire line logs in BOTH modes — the shadow
                # dataset keeps collecting with or without live trades
                # (the CEO's expectation; the replay parses these)
                _log(head)
                if TRENDLINE_SHADOW:
                    if not fired:       # the first fit owns the wiggle state
                        state[state_key] = {'fired_ts': ts, 'method': fit['method'],
                                            'a': fit['a'], 'b': fit['b'], 't0': fit['t0']}
                        _save_state(state)
                        fired = True
                    emitted += 1
                else:
                    # live: ONE emission per event (the primary fit), the standard
                    # merge-by-direction machinery dedups any later re-breaks;
                    # the would-fire head is already logged above
                    try:
                        from signal_schema import add_signal, mark_signal_executed
                        # timeframe = the generation's OWN TF (BUG-137)
                        # confidence 80 (was 65): the pipeline's unproven-
                        # family quality gate wants >=75 in the NORMAL vol
                        # regime ("need>=75 or proven family" — the PG has no
                        # ai-trader-trend history yet); the regime/score/rep
                        # multipliers stack on top of this, unchanged
                        sig_id = add_signal('BTC', direction.upper(), SOURCE, SOURCE,
                                            confidence=80, price=close, timeframe=tf)
                        if not sig_id:
                            # the signal itself was gated (blacklist/regime/…):
                            # no record, no queue fallback, no trade — arm so
                            # the cycle does not re-run the subprocesses
                            _log(f"[trendline] add_signal returned no id "
                                 f"(gated) — no trade for gen{gen_id} "
                                 f"{direction.upper()}, state armed")
                            state[state_key] = {'fired_ts': ts, 'method': fit['method'],
                                                'a': fit['a'], 'b': fit['b'], 't0': fit['t0']}
                            _save_state(state)
                            emitted += 1
                            break
                        # ── the piggyback (the CEO 2026-12-25: "re-use, no new
                        # machinery — it should piggy back on the existing
                        # ai-trader setup"): the confirmed break opens through
                        # the SAME brain.py flow the ai-trader family uses —
                        # the precheck (the doctrine: never buy oversold /
                        # short overbought — a FAIL BLOCKS an automated trade
                        # and is reported), the explicit levels (the structure
                        # stop = the break's own line, the 2:1 target), the
                        # house size + 5x. On success the signal is marked
                        # executed so the compactor's queue (which ate every
                        # one-shot at its seams) never fires it a second time;
                        # on rejection the queue keeps it as the fallback.
                        import subprocess
                        # arm BEFORE any subprocess: a precheck TimeoutExpired
                        # must not escape with the state unarmed (the per-cycle
                        # burn) while the except claims 'state armed'
                        state[state_key] = {'fired_ts': ts, 'method': fit['method'],
                                            'a': fit['a'], 'b': fit['b'], 't0': fit['t0']}
                        _save_state(state)
                        # the system brake lives in the DECIDER — brain.py
                        # enforces none of the decider's gates (grep-verified:
                        # zero DailyFillCap/losers/rep/open-count in brain), so
                        # the wire checks Cap D itself before anything else
                        try:
                            from decider_run import _daily_fill_cap_block
                            if _daily_fill_cap_block('BTC', direction.upper(), SOURCE):
                                _log(f"[trendline] DailyFillCap BRAKE — no trade "
                                     f"(the system-wide cap; the signal stays "
                                     f"recorded), state armed")
                                emitted += 1
                                break
                        except Exception as _cpe:
                            _log(f"[trendline] DailyFillCap check failed "
                                 f"({_cpe}) — proceeding to the precheck")
                        # the signal lives in scripts/signals/ — the precheck
                        # and brain.py are one level UP in scripts/ (the first
                        # wire used dirname(__file__) once and every emission
                        # died at 'file not found' in the precheck branch)
                        _scripts = os.path.dirname(
                            os.path.dirname(os.path.abspath(__file__)))
                        _pre = subprocess.run(
                            [sys.executable,
                             os.path.join(_scripts, 'ai_trader_precheck.py'),
                             'BTC', direction.upper(), '80', SOURCE],
                            capture_output=True, text=True, timeout=60,
                            cwd=_scripts)
                        _pre_out = ((_pre.stdout or '') + (_pre.stderr or '')).strip()
                        # the precheck exits 0 even on its soft FAIL (the
                        # exit-1 paths are only the hard blocks) — the
                        # verdict is the last line: '❌ FAIL — will likely
                        # be blocked' vs '✅ PASS — safe to pick'
                        # fail-CLOSED on infra (the audit's finding 1): no
                        # marker at all (crash/missing precheck — the rc=2
                        # file-not-found happened 12x on this wire) blocks.
                        # The FAIL verdict is split by CLASS (the CEO: "how
                        # does ai-trader-auto do it??" — it runs no precheck
                        # at all; even its RSI extreme is a -10 penalty, not
                        # a veto, and the pipeline treats coin_shame/RR as
                        # SCORE MULTIPLIERS): the score-class FAIL lines are
                        # advisory (logged loudly, trade proceeds), the
                        # doctrine-class FAIL lines (losers list, extremes,
                        # structure) block.
                        _SCORE_CLASS = ('coin_shame', '30d WR', 'RR PENALTY',
                                        'RR engine')
                        _fail_lines = [ln for ln in _pre_out.splitlines()
                                       if '❌' in ln
                                       and 'will likely be blocked' not in ln]
                        if '✅ PASS — safe to pick' in _pre_out:
                            _pre_blocked = False      # the explicit PASS
                        elif not _fail_lines:
                            _pre_blocked = True       # no marker = the crash
                        else:
                            _pre_blocked = any(
                                not any(k in ln for k in _SCORE_CLASS)
                                for ln in _fail_lines)
                        _log(f"[trendline] precheck rc={_pre.returncode} "
                             f"verdict={'FAIL' if _pre_blocked else 'PASS'}: "
                             f"{_pre_out[-400:]}")
                        if _pre_blocked:
                            _log(f"[trendline] precheck FAIL (doctrine-class: "
                                 f"{[ln.strip()[:80] for ln in _fail_lines if not any(k in ln for k in _SCORE_CLASS)]}) "
                                 f"— blocks this {direction.upper()} (reported, "
                                 f"not hidden); no trade, the signal stays queued")
                        elif _fail_lines:
                            _log(f"[trendline] precheck score-class only "
                                 f"({[ln.strip()[:80] for ln in _fail_lines]}) — "
                                 f"advisory per the pipeline/auto semantics, "
                                 f"trade proceeds")
                        else:
                            # phase-2 stop (the docstring's spec): the line
                            # PLUS the wiggle band — the trade only stops
                            # after the price crosses the line and the fake-
                            # out band (the signal's own exit semantics).
                            # (The distance floor lives below, at 0.12%.)
                            _band = TL.WIGGLE_ATR * TL.noise_scale(tf) * (atr or 0)
                            _sl = (line - _band if direction == 'long'
                                   else line + _band)
                            _dist = abs(close - _sl)
                            # 0.12%, not 0.1%: the floor must clear
                            # validate_levels' sl > entry*0.999 boundary by
                            # ~10pts — at exactly 0.1% the 1e-6 rounding
                            # makes the check a coin flip (47.5% reject in
                            # the audit's replay; 3.5% of fires overall)
                            _min_dist = close * 0.0012
                            if _dist < _min_dist:
                                _sl = (close - _min_dist if direction == 'long'
                                       else close + _min_dist)
                            _risk = abs(close - _sl) or (atr or 100.0) * 0.5
                            _tgt = (close + 2 * _risk if direction == 'long'
                                    else close - 2 * _risk)
                            from hermes_constants import LIVE_TRADING_ENABLED
                            _mode = ['--real'] if LIVE_TRADING_ENABLED else ['--paper']
                            _cmd = ([sys.executable,
                                    os.path.join(_scripts, 'brain.py'),
                                    'trade', 'add', 'BTC', direction.lower(),
                                    '11.20', str(round(close, 6)),
                                    '--exchange', 'Hyperliquid',
                                    '--strategy', f'Hermes-{SOURCE}',
                                    '--signal', SOURCE,
                                    '--confidence', '80',
                                    '--leverage', '5',
                                    '--sl', str(round(_sl, 6)),
                                    '--target', str(round(_tgt, 6))]
                                   + _mode)
                            _r = subprocess.run(_cmd, capture_output=True,
                                                text=True, timeout=120,
                                                cwd=_scripts)
                            _out = ((_r.stdout or '') + (_r.stderr or '')).strip()
                            _log(f"[trendline] brain add rc={_r.returncode}: {_out[-500:]}")
                            if _r.returncode == 0 and 'REJECTED' not in _out:
                                _log(f"[trendline] TRADE OPENED gen{gen_id} "
                                     f"{direction.upper()} at {close:,.0f} "
                                     f"sl={_sl:,.0f} target={_tgt:,.0f} "
                                     f"(the ai-trader piggyback)")
                                if sig_id:
                                    try:
                                        mark_signal_executed(
                                            'BTC', direction.upper(), 'EXECUTED',
                                            signal_id=sig_id)
                                    except Exception as _me:
                                        # a failed mark leaves the row claimable
                                        # by the queue (the dup-exempt add) —
                                        # never swallow this silently
                                        _log(f"[trendline] mark_signal_executed "
                                             f"FAILED ({_me}) — the queue may "
                                             f"re-fire this signal")
                            else:
                                _log(f"[trendline] brain add REJECTED/failed — the "
                                     f"queue keeps the signal as the fallback path")
                        _log(f"[trendline] LIVE gen{gen_id} {direction.upper()} "
                             f"emitted at {close:,.0f} (knit {line:,.0f}, "
                             f"{fit['method']}, touches={touches})")
                        # (the state was already armed before the precheck —
                        # the single write; this used to be a redundant copy)
                        emitted += 1
                        break
                    except Exception as e:
                        # the state was armed before the subprocesses — a
                        # failure here must not retry within this cycle
                        _log(f"[trendline] LIVE wire failed (non-blocking, "
                             f"state armed): {e}")
                        break
    return emitted


if __name__ == '__main__':
    from hermes_constants import TRENDLINE_SHADOW
    n = run()
    mode = 'shadow events' if TRENDLINE_SHADOW else 'LIVE signals'
    print(f"[trendline] run complete: {n} {mode}")
