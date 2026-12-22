#!/usr/bin/env python3
"""turtle_trader.py — independent live Turtle system (SOL, long-only, 24/7).

CEO directive 2026-12-21: "independent system like ai-trader-auto trades,
run solely on SOL for now, we want it live. It shouldn't skip any sessions,
crypto doesn't sleep." -> POSITION MODE: no 16:30 close, no weekend flat,
every17:00-NY session updates the bands.

Ownership model (verified 2026-12-21):
  - signal 'turtle-sol' is in manual_exit_manager.MANAGED_TAGS -> the ATR
    engine, RR engine, pump/ride exits, 8h universal max-hold, stale PnL
    clock, AT-target and cut_loser all stand down (structure_governed +
    _ceo_shielded_tokens). dynamic_sl:False bridged at open -> mxm's
    BE-lock/tiered trail stands down too.
  - This loop is the SOLE exit authority: closes at the active exit line
    = max(fixed 2xATR stop, 10-day low). The PG stop_loss holds the FIXED
    2xATR stop (monotone — never loosened; house one-way SL rule intact).
    While this loop is down, the trade rides to the fixed stop (bounded).
  - Entry/exit go through brain.py trade add/close -> kill switch,
    vacation, dup guard, blacklists, validate_levels all stay ON.

Cadence: systemd timer hermes-turtle.timer every 1 minute.

Accepted coupling (documented per review 2026-12-22): brain's dup guard is
token-wide — while any SOL trade is open (any signal), turtle entries are
rejected AND while turtle holds, new pipeline SOL trades are rejected;
profit_monster/cut_loser stand down on SOL too (MANAGED_TAGS token shield).

Run: python3 turtle_trader.py [--dry]
"""
import fcntl
import json
import os
import re
import subprocess
import sys
import time
from datetime import datetime, timezone

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from hermes_log import log
from paths import HERMES_DATA
import backfill_turtle_sessions as bts
from turtle_core import TurtleState, is_turtle_signal

try:
    from hermes_constants import (
        TURTLE_ENABLED, TURTLE_TOKEN, TURTLE_SIGNAL, TURTLE_SIGNAL_SHORT,
        TURTLE_SIZE_USDT,
        TURTLE_LEVERAGE, TURTLE_N, TURTLE_M, TURTLE_ATR_LEN, TURTLE_ATR_MULT,
        TURTLE_TARGET_ATR_MULT, TURTLE_CONFIDENCE,
    )
except ImportError as e:
    log(f'turtle_trader: missing TURTLE_* constants in hermes_constants.py: {e}', 'ERROR')
    sys.exit(1)

SCRIPTS = os.path.dirname(os.path.abspath(__file__))
DRY = '--dry' in sys.argv


# ── price ──────────────────────────────────────────────────────────────────
def live_price():
    """Local prices.json if fresh (<=120s), else Hyperliquid allMids."""
    try:
        with open(os.path.join(HERMES_DATA, 'prices.json')) as f:
            d = json.load(f)
        if time.time() - float(d.get('updated') or 0) <= 120:
            px = float(d.get('prices', {}).get(TURTLE_TOKEN, 0))
            if px > 0:
                return px, 'prices.json'
    except Exception:
        pass
    try:
        from hyperliquid_exchange import get_prices_curl
        px = float(get_prices_curl([TURTLE_TOKEN]).get(TURTLE_TOKEN, 0))
        return (px, 'hl') if px > 0 else (None, None)
    except Exception as e:
        log(f'turtle_trader: price fetch failed: {e}', 'WARN')
        return None, None


# ── engine rebuild (all stored sessions, exact Wilder seed) ────────────────
def build_state():
    """Both sides from the same completed sessions (ATR identical, bands
    swap: long entry=20d-high/exit=10d-low, short the mirror)."""
    rows = bts.read_sessions(TURTLE_TOKEN)
    out = {}
    for side in ('long', 'short'):
        st = TurtleState(n=TURTLE_N, m=TURTLE_M, atr_len=TURTLE_ATR_LEN,
                         atr_mult=TURTLE_ATR_MULT, side=side)
        for _ss, o, h, l, c in rows:
            st.on_session(h, l, c)
        out[side] = st
    return out, rows


def sync_sessions(rows):
    """Finalize any session(s) completed since the last stored one.
    Catches up after downtime — no session is ever skipped as long as
    candles_1h holds the bars (price_collector keeps ~90d).
    The session_start > last filter drops the already-stored last session."""
    if not rows:
        return
    last = rows[-1][0]
    if not bts.is_session_complete(last):
        return
    new = [s for s in bts.incremental(TURTLE_TOKEN, last + 1)
           if s['session_start'] > last]   # drop the already-stored session
    if new:
        bts.write_sessions(TURTLE_TOKEN, new)
        log(f'turtle_trader: finalized {len(new)} session(s), last starts '
            f'{datetime.fromtimestamp(new[-1]["session_start"], timezone.utc):%Y-%m-%d %H:%M} UTC')


# ── brain.py subprocess wrappers (the canonical execution path) ────────────
def brain(args, timeout=120):
    cmd = [sys.executable, os.path.join(SCRIPTS, 'brain.py')] + args
    r = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout,
                       cwd=SCRIPTS)
    out = (r.stdout or '') + (r.stderr or '')
    return r.returncode, out


def open_trade(price, stop, target, side='long'):
    """Market entry via the regular brain add path (kill switch / vacation /
    dup / blacklist / validate_levels all gate — NOT --manual)."""
    signal = TURTLE_SIGNAL if side == 'long' else TURTLE_SIGNAL_SHORT
    if DRY:
        log(f'turtle_trader DRY: would {side.upper()} {TURTLE_TOKEN} @ {price:.6g} '
            f'SL {stop:.6g} TP {target:.6g}')
        return True, 'dry'
    rc, out = brain([
        'trade', 'add', TURTLE_TOKEN, side, f'{TURTLE_SIZE_USDT:.2f}',
        f'{price:.8g}', '--real', '--signal', signal,
        '--strategy', 'turtle', '--confidence', str(TURTLE_CONFIDENCE),
        '--leverage', str(TURTLE_LEVERAGE),
        '--sl', f'{stop:.8g}', '--target', f'{target:.8g}',
    ])
    ok = rc == 0 and '✓ Added trade' in out
    if not ok:
        log(f'turtle_trader: ENTRY REJECTED ({side}) rc={rc}: {out.strip()[-400:]}',
            'WARN')
        return False, out
    m = re.search(r'trade #(\d+)', out)
    tid = m.group(1) if m else None
    log(f'turtle_trader: ✅ ENTRY {side.upper()} {TURTLE_TOKEN} {TURTLE_SIZE_USDT} @ '
        f'{price:.6g}  SL {stop:.6g} (2xATR floor)  TP {target:.6g} '
        f'(backstop)  trade #{tid}')
    if tid:
        bridge_dynamic_sl_off(tid)
    return True, out


def bridge_dynamic_sl_off(trade_id):
    """Hand SL authority to THIS loop: mxm's BE-lock/tiered trail must not
    touch turtle stops (same bridge as trade_watchdog's structure-fixed
    pendings, trade_watchdog.py:3009).

    Refreshed EVERY cycle while the trade is open (review blocker1): mxm's
    _save_state prunes entries older than 72h, and a pruned bridge would
    silently re-enable the tiered trail on a long-held trade — the normal
    case for a 20-day Donchian system. Also self-heals a missed one-shot
    bridge at open. Quiet when already set (ts refresh only)."""
    try:
        import manual_exit_manager as mxm
        with mxm.locked_state():          # BUG-141: serialize RMW vs other writers
            state = mxm._load_state()
            entry = state.get(str(trade_id)) or {}
            fresh = entry.get('dynamic_sl') is False
            entry.update({'dynamic_sl': False, 'ts': time.time()})
            state[str(trade_id)] = entry
            mxm._save_state(state)
        if not fresh:
            log(f'turtle_trader: dynamic_sl=False bridged for trade #{trade_id}')
    except Exception as e:
        log(f'turtle_trader: trail-profile bridge failed: {e}', 'WARN')


def close_trade(trade_id, price, why):
    if DRY:
        log(f'turtle_trader DRY: would CLOSE #{trade_id} @ {price:.6g} ({why})')
        return True
    rc, out = brain([
        'trade', 'close', str(trade_id), f'{price:.8g}',
        '--close-reason', 'turtle-exit', '--exit-conditions', why,
    ])
    ok = rc == 0
    if ok:
        log(f'turtle_trader: ✅ EXIT #{trade_id} @ {price:.6g} ({why})')
    else:
        log(f'turtle_trader: EXIT FAILED rc={rc}: {out.strip()[-400:]}',
            'ERROR')
    return ok


# ── position query (PostgreSQL, source of truth) ───────────────────────────
def open_turtle_trades():
    """All open REAL turtle trades, newest first. [] = flat.
    False = DB failure (fail-safe: must NEVER read as flat — double entry)."""
    try:
        import psycopg2
        from _secrets import BRAIN_PASSWORD, BRAIN_HOST
        conn = psycopg2.connect(host=BRAIN_HOST, dbname='brain', user='postgres',
                                password=BRAIN_PASSWORD, connect_timeout=5)
        cur = conn.cursor()
        cur.execute(
            "SELECT id, entry_price, stop_loss, open_time, direction FROM trades "
            "WHERE status='open' AND paper IS FALSE AND token=%s "
            "AND signal LIKE %s "
            "ORDER BY id DESC",
            (TURTLE_TOKEN, f'%{TURTLE_SIGNAL}%'))
        rows = cur.fetchall()
        cur.close()
        conn.close()
        # signal LIKE '%turtle-sol%' matches BOTH tags ('turtle-sol',
        # 'turtle-sol-short') — one position at a time across directions:
        # HL is a netted book, long+short rows would flip the real position.
        return [{'id': int(r[0]), 'entry': float(r[1]),
                 'stop': float(r[2] or 0), 'direction': str(r[4] or 'LONG').upper()}
                for r in rows]
    except Exception as e:
        log(f'turtle_trader: PG read failed: {e}', 'ERROR')
        return False


# ── main cycle ─────────────────────────────────────────────────────────────
def cycle():
    if not TURTLE_ENABLED:
        return
    sync_rows = bts.read_sessions(TURTLE_TOKEN)
    sync_sessions(sync_rows)
    sts, rows = build_state()
    price, src = live_price()
    if not price:
        return  # logged upstream — fail-safe: no decision without a price
    pos_list = open_turtle_trades()
    if pos_list is False:
        return  # DB failure — fail-safe, no decision (never reads as flat)
    now = datetime.now(timezone.utc).strftime('%Y-%m-%d %H:%M')

    if pos_list:
        if len(pos_list) > 1:
            # dup race (manual run vs timer, pre-flock) — manage newest,
            # shout about the orphan so it gets folded in
            log(f'turtle_trader: {len(pos_list)} open turtle trades '
                f'{[p["id"] for p in pos_list]} — managing newest only, '
                f'FOLD IN THE OTHERS', 'ERROR')
        pos = pos_list[0]
        # refresh every cycle — the 72h state-prune would otherwise
        # re-enable mxm's tiered trail on long-held trades (review blocker1)
        bridge_dynamic_sl_off(pos['id'])
        # ── EXIT: active line = tighter of fixed stop and M-day extreme.
        # Runs even when warmup/bands are unavailable (fresh host, wiped
        # session_bars): falls back to the PG fixed 2ATR stop so exit
        # authority is never silently lost (review MED).
        is_long = pos['direction'] != 'SHORT'
        st = sts['long'] if is_long else sts['short']
        if st.exit_level is None:
            active = pos['stop']
        elif is_long:
            active = max(pos['stop'], st.exit_level)
        else:
            active = min(pos['stop'], st.exit_level)
        hit = (price < active) if is_long else (price > active)
        if hit:
            side = 'long' if is_long else 'short'
            why = (f'turtle {side}: exit line {active:.6g} hit (fixed stop '
                   f'{pos["stop"]:.6g} / {TURTLE_M}d '
                   f'{"low" if is_long else "high"} {st.exit_level})')
            close_trade(pos['id'], price, why)
        else:
            lvl = st.entry_level
            log(f'turtle_trader [{now}]: HOLD {pos["direction"]} #{pos["id"]} '
                f'entry {pos["entry"]:.6g} price {price:.6g} '
                f'exit-line {active:.6g} '
                + (f'({"IN" if (price > lvl) == is_long else "under"} '
                   f'breakout {lvl:.6g})' if lvl else '(bands warming up)'))
        return

    # ── FLAT: entry path both directions (warmup-gated) ──────────────────
    if len(rows) < TURTLE_N + 2 or not (sts['long'].ready and sts['short'].ready):
        log(f'turtle_trader [{now}]: warmup {len(rows)}/{TURTLE_N + 2} sessions '
            f'(long entry={sts["long"].entry_level} '
            f'short entry={sts["short"].entry_level} atr={sts["long"].atr})')
        return
    stl, stsht = sts['long'], sts['short']
    if price > stl.entry_level:
        stop = stl.live_entry_stop(price)          # max(level, fill) - 2*ATR
        target = price + TURTLE_TARGET_ATR_MULT * stl.atr
        log(f'turtle_trader [{now}]: BREAKOUT-LONG {TURTLE_TOKEN} {price:.6g} > '
            f'{stl.entry_level:.6g} (ATR {stl.atr:.4g}, src {src})')
        open_trade(price, stop, target, side='long')
    elif price < stsht.entry_level:
        stop = stsht.live_entry_stop(price)        # min(level, fill) + 2*ATR
        target = price - TURTLE_TARGET_ATR_MULT * stsht.atr
        log(f'turtle_trader [{now}]: BREAKOUT-SHORT {TURTLE_TOKEN} {price:.6g} < '
            f'{stsht.entry_level:.6g} (ATR {stsht.atr:.4g}, src {src})')
        open_trade(price, stop, target, side='short')
    else:
        # heartbeat — proves the timer is cycling (dashboard last_event,
        # ops greppability); one line/min is house style (cut_loser logs)
        log(f'turtle_trader [{now}]: FLAT px {price:.6g} — '
            f'long > {stl.entry_level:.6g} / short < {stsht.entry_level:.6g} '
            f'(src {src})')


if __name__ == '__main__':
    # Single-flight lock (house convention): a manual run overlapping the
    # 1-min timer could race the SELECT→brain-add window and double-add.
    _lock = open('/tmp/hermes-turtle.lock', 'w')
    try:
        fcntl.flock(_lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except OSError:
        log('turtle_trader: previous cycle still running — skip', 'WARN')
        sys.exit(0)
    try:
        cycle()
    except Exception as e:
        import traceback
        log(f'turtle_trader: CRASH {e}\n{traceback.format_exc()}', 'ERROR')
        sys.exit(1)
