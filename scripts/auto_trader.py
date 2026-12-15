#!/usr/bin/env python3
"""
auto_trader — orchestrator for the autonomous BTC loop (spec v2, phase 0).

run_cycle(): ANALYZE → DECIDE → JOURNAL → TRACK HYPOTHETICALS →
ATTRIBUTE RESOLUTIONS → SELF-TUNE LOG → PAUSE CHECKS.

Phase 0 (shadow): everything writes to auto_trader.db. Orders are NOT
placed — hypotheticals are paper-tracked against real price. Zero live
effect. Live phases reuse this same cycle with mode != shadow.

Called from trade_watchdog after analyze, gated by config.enabled.
"""
import os
import sys
import json
import time
import sqlite3

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from paths import HERMES_DATA
import auto_trader_db as DB
import auto_analysis as AA

CONFIG_PATH = os.path.join(HERMES_DATA, 'auto_trader_config.json')


def load_config():
    try:
        with open(CONFIG_PATH) as f:
            return json.load(f)
    except Exception:
        return {'enabled': False, 'mode': 'shadow', 'coin_whitelist': ['BTC']}


def get_open_btc():
    """Open BTC positions from brain PostgreSQL (empty on failure)."""
    try:
        import psycopg2
        from _secrets import BRAIN_PASSWORD, BRAIN_HOST
        conn = psycopg2.connect(host=BRAIN_HOST, dbname='brain', user='postgres',
                                password=BRAIN_PASSWORD, connect_timeout=5)
        cur = conn.cursor()
        cur.execute("SELECT id, token, direction, entry_price, current_price, "
                    "stop_loss, target, pnl_pct, signal, "
                    "lowest_price, highest_price FROM trades "
                    "WHERE status='open' AND token='BTC'")
        rows = [{'id': r[0], 'token': r[1], 'direction': r[2],
                 'entry_price': r[3], 'current_price': r[4], 'stop_loss': r[5],
                 'target': r[6], 'pnl_pct': r[7], 'signal': r[8],
                 'lowest_price': r[9], 'highest_price': r[10]}
                for r in cur.fetchall()]
        cur.close()
        conn.close()
        return rows
    except Exception:
        return None  # DB failure — caller decides (fail-safe: no decision)


from hermes_constants import PM_TRAIL_ACTIVATE_PCT, BE_ARM_PEAK_PCT

# ROUND-ANCHOR shadow dedup — one WOULD-RATCHET line per (pid, round level)
# per process (same pattern as position_manager's *_shadow_logged sets).
_round_shadow_logged = set()


def _be_armed(entry, price, side, hi=None, lo=None):
    """BE-cap arm check — CEO D2.2 ruling 2026-11-21, peak-gate updated by
    CEO fold-in A 2026-11-22 (major-break redesign): arm ONLY when in
    profit AND peak favorable since entry >= BE_ARM_PEAK_PCT (2.5%).
    Peak-gate 2.5% separates the retest-kill class (peaks <=1.28%) from the
    V-reversal class that must still arm; in-profit requirement unchanged.
    Wick-level in-profit no longer arms (#17026 class). Peak unknown/zero/
    uncoercible -> False (fail-safe: structure-only). REVERT = set
    BE_ARM_PEAK_PCT back to 0.004."""
    if not entry or not price:
        return False
    if side == 'SHORT':
        if not price < entry:
            return False
        peak = lo
    else:
        if not price > entry:
            return False
        peak = hi
    try:
        peak = float(peak)
    except (TypeError, ValueError):
        return False
    if peak <= 0:
        return False
    return (entry - peak) / entry >= BE_ARM_PEAK_PCT if side == 'SHORT' \
        else (peak - entry) / entry >= BE_ARM_PEAK_PCT


def track_hypotheticals(cfg, size):
    """Advance shadow hypotheticals: armed → hit → stopped/tp/expired."""
    events = []
    price = None
    try:
        ind = AA.tf_indicators('BTC', '1m')
        price = ind['price'] if ind else None
    except Exception:
        return events
    if not price:
        return events

    now = time.time()
    for h in DB.get_hypotheticals('armed'):
        # HIT: price crossed the trigger — direction from trigger_dir (which
        # side price must cross). Legacy rows (armed before the §12 mapping
        # flip) were fade-style: long fired below / short above; migration
        # backfills those, this fallback covers anything older.
        tdir = h['trigger_dir'] or ('below' if h['direction'] == 'long' else 'above')
        hit = (price <= h['trigger']) if tdir == 'below' \
            else (price >= h['trigger'])
        if hit:
            # BUG A fix: NO attribution at hit — one row per resolution only
            # (trade_id UNIQUE; the zero-pnl hit row diluted the scorecard
            # and tripped pause after 2 losses).
            DB.update_hypothetical(h['order_id'], status='hit',
                                   ts_hit=now,
                                   exit_price=h['trigger'],
                                   regime_at_entry=h['regime_at_entry'])
            events.append(f"{h['order_id']} shadow HIT at trigger {h['trigger']}")
        elif now - h['ts_armed'] > 48 * 3600:
            DB.update_hypothetical(h['order_id'], status='expired',
                                   ts_closed=now, exit_price=price)
            events.append(f"{h['order_id']} expired (48h)")
    for h in DB.get_hypotheticals('hit'):
        direction = h['direction']
        sl_hit = (price <= h['sl']) if direction == 'long' else (price >= h['sl'])
        tp_hit = (price >= h['tp']) if direction == 'long' else (price <= h['tp'])
        if sl_hit or tp_hit:
            # conservative: if ambiguous same-evaluation, SL wins
            exit_px, won = (h['sl'], 0) if sl_hit else (h['tp'], 1)
            move = ((exit_px - h['trigger']) / h['trigger'] * 100
                    if direction == 'long' else
                    (h['trigger'] - exit_px) / h['trigger'] * 100)
            pnl_usd = move / 100 * h['size']
            exit_reason = 'shadow_sl' if sl_hit else 'shadow_tp'
            # R:R: planned from armed levels; real with the skill's slip buffer
            # = max(0.12% of trigger, 150pt floor — the skill's BTC chop floor,
            # bug_hunter parity fix; ~97pt at 81k was below the 150-250 range).
            if direction == 'long':
                reward, risk = h['tp'] - h['trigger'], h['trigger'] - h['sl']
            else:
                reward, risk = h['trigger'] - h['tp'], h['sl'] - h['trigger']
            slip = max(h['trigger'] * 0.0012, 150.0)
            planned_rr = round(reward / risk, 2) if risk > 0 else None
            real_rr = round(reward / (risk + slip), 2) if risk > 0 else None
            # Attribution BEFORE the status flip (crash-between protection:
            # INSERT OR IGNORE dedupes if we crash after this and the next
            # cycle re-resolves from 'hit'; the old order lost the row).
            DB.record_attribution({
                'trade_id': f"shadow:{h['order_id']}",
                'direction': direction, 'regime_at_entry': h['regime_at_entry'],
                'entry_quality': 'shadow_triggered',
                'planned_rr': planned_rr, 'real_rr': real_rr,
                'pnl_pct': round(move, 4), 'pnl_usdt': round(pnl_usd, 4),
                'exit_reason': exit_reason, 'won': won,
                'lesson_tags': ['shadow', exit_reason]})
            DB.update_hypothetical(h['order_id'], status='stopped' if sl_hit else 'tp',
                                   ts_closed=time.time(), exit_price=exit_px,
                                   pnl_pct=round(move, 4),
                                   pnl_usdt=round(pnl_usd, 4))
            events.append(f"{h['order_id']} shadow {'TP' if won else 'SL'} "
                          f"({move:+.2f}%)")
    return events


def live_attribution(cfg):
    """Phase 1+: attribute real closed ai-trader-auto% trades (no-op in shadow
    unless real trades exist from live phases)."""
    try:
        import psycopg2
        from _secrets import BRAIN_PASSWORD, BRAIN_HOST
        conn = psycopg2.connect(host=BRAIN_HOST, dbname='brain', user='postgres',
                                password=BRAIN_PASSWORD, connect_timeout=5)
        cur = conn.cursor()
        cur.execute(
            "SELECT id, direction, pnl_pct, pnl_usdt, exit_reason, signal "
            "FROM trades WHERE status='closed' AND signal LIKE 'ai-trader-auto%' "
            "AND close_time > NOW() - INTERVAL '2 hours' ORDER BY close_time DESC")
        rows = cur.fetchall()
        cur.close()
        conn.close()
    except Exception:
        return []
    done = [r[0] for r in DB._exec(
        "SELECT trade_id FROM attribution WHERE trade_id LIKE 'trade:%'",
        fetch='all')]
    out = []
    for r in rows:
        tid = f"trade:{r[0]}"
        if tid in done:
            continue
        pnl_pct = float(r[2] or 0)
        DB.record_attribution({
            'trade_id': tid, 'direction': r[1].lower(),
            'regime_at_entry': 'unknown', 'entry_quality': 'live',
            'pnl_pct': pnl_pct, 'pnl_usdt': float(r[3] or 0),
            'exit_reason': r[4], 'won': 1 if pnl_pct > 0 else 0,
            'lesson_tags': ['live', r[4] or '']})
        out.append(tid)
    return out


def bounded_self_tune(cfg):
    """Shadow-safe: compute size multiplier from scorecard, LOG only + apply
    to future hypothetical sizes. Never touches leverage/SL/caps/skills."""
    sc = DB.get_scorecard()
    if not sc or sc.get('n', 0) < 10:
        return None
    bounds = cfg.get('self_tuning_bounds', {'min': 0.5, 'max': 1.0})
    # BUG C fix: wr=0.0 is falsy — `or 50` made a 0% scorecard look like 50%
    wr = 50 if sc.get('wr') is None else sc['wr']
    # size mult: WR 40% → 0.5, WR 60% → 1.0 (linear within bounds)
    mult = round(max(bounds.get('min', 0.5),
                     min(bounds.get('max', 1.0), 0.5 + (wr - 40) * 0.025)), 2)
    prev = DB._exec("SELECT new_value FROM self_tuning "
                    "WHERE parameter='size_mult' ORDER BY ts DESC LIMIT 1",
                    fetch='one')
    old = prev['new_value'] if prev else 1.0
    if abs(old - mult) >= 0.05:
        DB.record_self_tune('size_mult', old, mult, json.dumps(bounds),
                            f"scorecard wr={wr}% n={sc.get('n')}")
        return {'old': old, 'new': mult, 'wr': wr}
    return None


def pause_checks(cfg, summary):
    """Consecutive LIVE losses (config count) or daily cap → event + pause flag.
    Shadow rows never trip it (they are hypotheticals, not risk taken);
    hardcoded count replaced by config consecutive_loss_pause."""
    sc = DB.get_scorecard()
    need = int(cfg.get('consecutive_loss_pause', 3))
    # Live-prefixed rows only — 'trade:%' (BUG A note: shadow: rows mixed in
    # would trip pause from hypothetical losses)
    live = DB._exec("SELECT won FROM attribution WHERE trade_id LIKE 'trade:%' "
                    "ORDER BY ts_closed DESC LIMIT ?", (need,), fetch='all')
    if len(live) == need and all(r['won'] == 0 for r in live):
        DB.log_event('ESCALATE', f"{need} consecutive LIVE losses — pause "
                                 f"flagged for CEO (config unchanged by system)")
        summary['pause_flag'] = f'{need}_consecutive_losses'
    pnl = (sc.get('pnl_usdt') or 0) if sc else 0
    if sc and pnl <= cfg.get('daily_loss_cap_pct', -3.0):
        DB.log_event('ESCALATE', "daily loss cap reached — shadow pause "
                                 "flagged for CEO")
        summary.setdefault('pause_flag', 'daily_cap')


def _structure_sl(decision, leg):
    """Structure-break stop at BIRTH: just beyond the MAJOR (1h) swing —
    the trade exits when MAJOR structure actually breaks. (CEO 2026-11-10:
    the 15m reference got stop-hunted by the flag's own interior whipsaw —
    #16851/52's 15m stop 74114 was hunted at 74285, then the real drop
    came; #16846's trailed stop 74727 died on the 74,5xx retest. Flags
    hunt their interior — the stop references the PATTERN BOUNDARY.
    15m fallback if the 1h snapshot is missing.)"""
    sd = (decision.get('structure_detail') or {}).get('1h') or {}
    if not (sd.get('sh') and sd.get('sl') and sd.get('atr')):
        sd = (decision.get('structure_detail') or {}).get('15m') or {}
    sh, sl, atr = sd.get('sh'), sd.get('sl'), sd.get('atr')
    if not (sh and sl and atr):
        return None
    if leg == 'long':
        return round(float(sl) - 0.10 * float(atr), 8)
    return round(float(sh) + 0.10 * float(atr), 8)


def _arm_real_leg(order_id, leg, o, size, cfg, atr_1h):
    """mode=live (spec v2 §2): write a GATED bracket leg into the real
    pending-orders config — the 1-minute pipeline monitor
    (pending_order_monitor) executes it. Gates already ran upstream
    (shape checklist, ITM skip, real R:R >= 1.0). Dedupe: skip when an
    unfired same-direction order sits within 0.3x 1h-ATR of this trigger
    (stacking twins from both callers). Returns 'armed'|'covered'|'error'.
    """
    path = os.path.join(HERMES_DATA, 'pending_orders.json')
    # F-9 (bug_hunter 2026-11-13): config RMW under the same EX flock as
    # _ladder_keeper — a manual run_cycle overlapping the timer cycle could
    # lose a bracket arm (keeper-vs-keeper was already fixed; this was the
    # second config writer). Held to function exit (refcount), same file.
    import fcntl as _fcntl
    _lk = open(path + '.lock', 'w')
    _fcntl.flock(_lk, _fcntl.LOCK_EX)
    try:
        with open(path) as f:
            pcfg = json.load(f)
    except Exception:
        pcfg = {}
    orders = pcfg.get('orders') if isinstance(pcfg, dict) else None
    if not isinstance(orders, list):
        orders = []
    # F4 (bug_hunter MED): a CONSUMED order (fired/error in the one-shot
    # state) must not 'cover' a new arm — covering a filled order would
    # leave shadow/live divergence (hypothetical armed, no real order).
    # LOW-3: unreadable state fails CLOSED (refuse to arm — the fire path
    # refuses to trade under the same condition; failing open here would
    # recreate the divergence exactly under corruption).
    try:
        with open(os.path.join(HERMES_DATA, 'pending_orders_state.json')) as f:
            pstate = json.load(f)
        if not isinstance(pstate, dict):
            raise ValueError('state not a dict')
    except Exception as e:
        DB.log_event('WARN', f'arm skipped FAIL-CLOSED — one-shot state '
                             f'unreadable: {e}')
        return 'error:state-unreadable'
    # 0.5x ATR (was 0.3): the engine kept re-arming a same-direction twin
    # ~230pts from the CEO's level — overlapping triggers broke the
    dedupe = 0.5 * (atr_1h or 400)
    for ex in orders:
        if ex.get('direction') != leg:
            continue
        _st = pstate.get(ex.get('id'))
        if not isinstance(_st, dict):       # LOW-2: truthy non-dict guard
            _st = {}
        if _st.get('status') in ('fired', 'error'):
            continue                      # consumed — covers nothing
        if abs(float(ex.get('trigger_price') or 0) - o['trigger']) < dedupe:
            # covered = idempotent skip, but an AUTO-owned order's SL syncs
            # to the structure stop (never CEO-owned orders — those levels
            # are the CEO's). Keeps real order == hypothetical after the
            # structure-at-birth change.
            if (str(ex.get('id', '')).startswith('btc-auto-')
                    and abs(float(ex.get('sl') or 0) - float(o['sl'])) > 1):
                ex['sl'] = float(o['sl'])
                try:
                    tmp = path + '.tmp'
                    with open(tmp, 'w') as f:
                        json.dump({'orders': orders}, f, indent=1)
                    os.replace(tmp, path)
                except Exception:
                    pass
            return 'covered'
    tdir = o.get('trigger_dir') or ('above' if leg == 'long' else 'below')
    new = {
        'id': order_id,
        'coin': 'BTC',
        'direction': leg,
        'trigger': tdir,
        'trigger_price': float(o['trigger']),
        'amount_usdt': round(float(size), 2),
        'leverage': int(cfg.get('leverage_max', 5)),
        'sl': float(o['sl']),
        'target': float(o['tp']),
        'confidence': 60,
        'dynamic_sl': False,
        'note': (f'auto_trader LIVE arm (spec v2 §2, mode=live phase 1, '
                 f'cycle {order_id}). Gates: shape checklist OK, not ITM, '
                 f'real R:R >= 1.0 with 0.12%/150pt slip. Mapping: lower '
                 f'break = SHORT / upper = LONG via trigger_dir={tdir}. '
                 f'dynamic_sl=false — structure-fixed stop: the watchdog '
                 f'full-analysis tweak owns the SL (stop beyond retest per '
                 f'CEO 2026-11-09 #16827 lesson); BE/trail stands down. '
                 f'Shadow evidence: 18d / 54 resolved hypotheticals.'),
    }
    orders.append(new)
    try:
        tmp = path + '.tmp'
        with open(tmp, 'w') as f:
            json.dump({'orders': orders}, f, indent=1)
        os.replace(tmp, path)
        return 'armed'
    except Exception as e:
        return f'error:{e}'


def tweak_structure_fixed(decision, open_positions):
    """Structure-lag stop tuning + TP-backstop contract
    (CEO 2026-11-12: "stops only move when new structure is formed — bump
    to the now OLD structure... the SL should catch the move in profit by
    trailing lower as price breaks structure lower... TP should only kick
    in if there's a giant candle between SL updates").

    Runs on EVERY managed open trade (ai-trader-*) on each 30-min watchdog
    cycle. For ladder/structural orders the mxm giveback-trail stands down
    (`dynamic_sl: false`), so THIS is their sole stop authority:
      R1 structure-lag (_lag_stop) — per-trade state remembers the last
         15m zigzag swing (the EXECUTING structure — steps down fast
         enough to trail profit during the move; one swing BEHIND, so a
         retest must exceed the previous swing to hit = real structure
         break only, interior noise can't — #16871). Structure unchanged
         → stop untouched. FAVORABLE new swing (short: LOWER high) →
         bump to the PREVIOUS (now-old) swing ±0.10 ATR. ADVERSE new
         swing (short: HIGHER high — #16882's 72224 bounce) → NEVER
         chase the stop with it: keep it, or at most RAISE it to the
         new structure so a crossing = a break at the real line (the
         old chase dropped the stop 72327→71771 and exited 71789 while
         72500 was never touched). Price-side clamped, ±5% stale cap,
         never un-breaching a breached stop. Birth = RE-ANCHOR (F-1):
         an interior stop moves to the major line; floor-zone/dictated
         stops and stops already at/behind the line are kept.
      TP: NEVER moved by the watchdog — the giant-candle backstop only.
         (The rule-10 TP snap is REMOVED: it fired take-profits mid-move
         — #16873/#16878 booked losses labeled manual_tp_hit, #16879
         exited at 72270 while the void ran on.)
    Returns tweak dicts for the cycle summary.
    """
    tweaks = []
    # R1/TP structure source: 15m (the executing structure — CEO
    # 2026-11-12 trailing-down directive; the 1h source was too slow to
    # step during #16879's move: zero trailing, TP did all the exiting).
    sd = (decision.get('structure_detail') or {}).get('15m') or {}
    sh, sl, atr = sd.get('sh'), sd.get('sl'), sd.get('atr')
    # 1h structure for the lag's MAJOR targets: adverse raises always use
    # it, and the birth re-anchor's line (favorable = 15m always since
    # v3; BE-cap in profit) — CEO 2026-11-13/15 lineage.
    sd_h = (decision.get('structure_detail') or {}).get('1h') or {}
    sh_h, sl_h, atr_h = sd_h.get('sh'), sd_h.get('sl'), sd_h.get('atr')
    if not (sh and sl and atr) or not (sh_h and sl_h and atr_h):
        if open_positions:
            # F-3 (bug_hunter): never freeze silently — a missing snapshot
            # with live trades = stops frozen at armed levels, unlogged.
            DB.log_event('WARN', f"tweak: incomplete structure detail "
                                 f"(15m={bool(sh and sl and atr)}, "
                                 f"1h={bool(sh_h and sl_h and atr_h)}) — "
                                 f"lag frozen at armed stops this cycle")
        return tweaks
    try:
        import psycopg2
        from _secrets import BRAIN_PASSWORD, BRAIN_HOST
        conn = psycopg2.connect(host=BRAIN_HOST, dbname='brain',
                                user='postgres', password=BRAIN_PASSWORD,
                                connect_timeout=5)
    except Exception:
        return tweaks
    try:
        cur = conn.cursor()

        def _apply_stop(new_val, old, pid, rule='R1'):
            """CAS stop write + log. Returns True on rowcount."""
            new_val = round(new_val, 8)
            cur.execute("UPDATE trades SET stop_loss=%s WHERE id=%s "
                        "AND status='open' AND stop_loss=%s",
                        (new_val, pid, old))
            if cur.rowcount:
                conn.commit()
                t = {'trade': pid, 'field': 'stop_loss',
                     'old': old, 'new': new_val, 'rule': rule}
                tweaks.append(t)
                DB.log_event('INFO', f"tweak {t}")
                return True
            return False

        # ── STRUCTURE-LAG TRAILING (CEO 2026-11-12): "stops should only
        # move when new structure is formed — we bump the stop to the now
        # OLD structure, so if that is broken we get taken out."
        # The stop NEVER moves on interior noise (the #16871 lesson: stop
        # sat at the CURRENT structure, a 74121 bounce tagged it, +0.99%
        # taken, direction kept going to 73584). It steps ONLY when the
        # 1h zigzag confirms a new swing, and it steps to the PREVIOUS
        # (now-old) swing — one full structure behind the newest.
        # State: data/tweak_struct_state.json (72h prune on save).
        import os as _os, json as _json
        from paths import HERMES_DATA as _HD
        _st_path = _os.path.join(_HD, 'tweak_struct_state.json')
        try:
            with open(_st_path) as _f:
                _smap = _json.load(_f)
        except Exception:
            _smap = {}
        if not isinstance(_smap, dict):   # F-6: top-level list/str must not
            _smap = {}                    # raise at .get and abort the cycle
        _st_dirty = [False]           # nonlocal-ish for nested helper

        def _lag_stop(pid, side, s15, s1h, price, stop, entry, hi=None, lo=None):
            """Structure-lag v3 (favorable=15m always, adverse=1h always,
            BE-cap in profit) — the three-day evolution:
              - FAVORABLE steps: 15m ALWAYS (CEO 2026-11-15, #16913: the
                old CHOP->1h source never steps during a collapse; steps
                TIGHTEN ONLY (F-6) and never target past breakeven while
                winning (_be).
              - ADVERSE raises: ALWAYS the 1h major line (never interior —
                #16882 chase, #16891/#16896 box kills), capped at _be.
              - BIRTH: re-anchor interior stops to the 1h line (F-1)
                EXCEPT in profit -> BE-LOCK immediately.
            State records BOTH TFs (sh15/sl15/sh1h/sl1h/ts); old rows re-seed
            through the same birth rules. Regime no longer selects anything.
            """
            key = str(pid)
            prev = _smap.get(key)
            # F-1 + format: old 2-key rows -> birth (re-seed; the
            # re-anchor rules apply on that path too)
            if not (isinstance(prev, dict)
                    and isinstance(prev.get('sh15'), (int, float))
                    and isinstance(prev.get('sl15'), (int, float))
                    and isinstance(prev.get('sh1h'), (int, float))
                    and isinstance(prev.get('sl1h'), (int, float))):
                prev = None
            # F-3 breach guard — the hit-check owns that exit
            if side == 'SHORT' and stop <= price:
                return
            if side == 'LONG' and stop >= price:
                return
            # FAVORABLE source = 15m ALWAYS (CEO 2026-11-15: "catch profits
            # with the trailing SL that moves with the structural moves" —
            # the old regime-split CHOP->1h source never steps during a
            # collapse; #16913's stop sat pinned far above the run while
            # only the disaster-TP banked it. Favorable = tighten-only,
            # capped at breakeven in profit; SHAKEOUT protection lives in
            # the adverse branch, which raises only to the 1h major line.)
            sfx = '15'   # state keys: sh15/sl15/sh1h/sl1h (both recorded)
            cur_sh, cur_sl, cur_atr = s15
            fld = 'sh' if side == 'SHORT' else 'sl'
            # BREAKEVEN-CAP when armed — CEO D2.2 ruling 2026-11-21
            # (option i), peak-gate moved by CEO fold-in A 2026-11-22:
            # _be arms ONLY when peak favorable since entry
            # >= BE_ARM_PEAK_PCT (2.5% — NOT PM_TRAIL_ACTIVATE_PCT's 0.40%,
            # which stays protected for the mxm trail) — NOT at birth/instant
            # profit (wick-level no longer arms). #17026/#17013/#17005
            # class fix: entry×0.999 cannot survive the expected level
            # retest; the armed structure stop does. Peak unknown
            # (hi/lo None/0/uncoercible) -> _be = 0 (unarmed, fail-safe
            # toward structure-only). REVERT = set BE_ARM_PEAK_PCT to 0.004
            # (restore 0.40% arm). Once armed, clamps
            # behave as before (CEO 2026-11-15: #16915 'got pummeled
            # waiting for structure to break' — while IN PROFIT the trail
            # never targets past breakeven (+0.1% hair); UNDERWATER
            # trades keep full structure room and trail down from there).
            _be = 0.0
            if _be_armed(entry, price, side, hi, lo):
                _be = entry * 1.001 if side == 'SHORT' else entry * 0.999
            if not (s15[2] and s1h[2]) or not (cur_sh and cur_atr):
                return
            if prev is None:
                # BIRTH: record state AND re-anchor an INTERIOR stop to the
                # MAJOR (1h) line (bug_hunter F-1 — the #16896 class).
                # HONEST replay record (verdict b739a911, real birth-time
                # data): the OLD system died #16896 at 69027 (interior
                # stop, no re-anchor); the first fix round survived it
                # only via the 16:20 1h-step (stop -> 70297, final 69653,
                # STILL OPEN) — with real data its stop sat BELOW the
                # floor-reclaim zone and KEPT; this branch catches the
                # class ABOVE the reclaim zone at birth. The stop must
                # only ever exit on a MAJOR-structure break ("we should
                # have still been in"). A stop already at/behind the line
                # is NEVER touched (supersedes the old seed-only note:
                # #16879's armed 73010 would have re-anchored to the
                # then-line ~73674 — harmless, price never returned).
                _rec = {'sh15': s15[0], 'sl15': s15[1],
                        'sh1h': s1h[0], 'sl1h': s1h[1], 'ts': time.time()}
                # In-profit at birth → BE-LOCK NOW: the raise-only birth
                # path would give the profit back until the first favorable
                # step prints (up to a full cycle — #16915 raised to 65059
                # at 01:20 while winning, the V came at 02:00).
                if _be and ((side == 'SHORT' and stop > _be) or
                            (side == 'LONG' and stop < _be)):
                    if _apply_stop(_be, stop, pid):
                        _smap[key] = _rec; _st_dirty[0] = True
                    return
                if side == 'SHORT':
                    if not (s1h[0] and s1h[1]):
                        _smap[key] = _rec; _st_dirty[0] = True; return
                    # Only MID-BOX interior stops re-anchor: the stop sits
                    # ABOVE the major-floor-reclaim zone (sl1h+0.6·ATR15 =
                    # what a floor-break thesis stop uses — the keeper's own
                    # formula, and your dictated rungs like 67940/SL68300)
                    # but BELOW the ceiling line (sh1h+0.1·ATR1h). A floor-
                    # zone stop IS major structure (keep — dictated rungs
                    # and keeper floor-breaks). Class example: a wiggle-
                    # anchored stop ABOVE the reclaim zone → raise (real
                    # birth-time data put #16896's 68950 BELOW floor_top
                    # → kept; its survival came from the later 1h-step —
                    # verdict b739a911 F-a).
                    floor_top = s1h[1] + 0.60 * s15[2]
                    line = s1h[0] + 0.10 * s1h[2]
                    line = max(line, price * 1.001)   # never at/below price
                    line = min(line, price * 1.05)    # F-4 stale cap
                    if _be and line > _be:
                        line = _be   # N-3: in profit the re-anchor never
                                     # lines past breakeven (fall-through
                                     # case: stop already <= _be skips the
                                     # BE-lock above; verifier-proven
                                     # 64900 -> 65056.66 > _be 64993.93)
                    if floor_top < stop < line - 1:
                        if _apply_stop(line, stop, pid):   # CAS; miss →
                            _smap[key] = _rec; _st_dirty[0] = True   # retry
                        return
                    _smap[key] = _rec; _st_dirty[0] = True; return
                else:
                    if not s1h[0]:
                        _smap[key] = _rec; _st_dirty[0] = True; return
                    # LONG thesis line = ceiling-reclaim (sh1h−0.6·ATR15,
                    # the keeper's own long formula): align the stop to it
                    # (too-tight wiggle stops give room back; too-loose
                    # stops exit at the structure break, not past it).
                    # Skipped when the line is not meaningfully below price
                    # (hand-armed runs with structure near entry keep their
                    # dictated stop — e.g. a line above entry is invalid).
                    line = s1h[0] - 0.60 * s15[2]
                    line = max(line, price * 0.95)    # F-4 floor
                    if _be and line < _be:
                        line = _be   # N-3 mirror: never past breakeven
                    if line < price * 0.999 and abs(stop - line) > 1:
                        if _apply_stop(line, stop, pid):
                            _smap[key] = _rec; _st_dirty[0] = True
                        return
                    _smap[key] = _rec; _st_dirty[0] = True; return
            # ROUND-ANCHOR — SHADOW-ONLY as of 2026-11-21 (D1(c) ruling:
            # break-of-structure-only — rounds are numbers, swings are
            # structure; zero stop writes, WOULD-RATCHET counterfactuals
            # collected for the 7d review 2026-11-28). HISTORY — original
            # CEO spec 2026-11-21: 'when price falls below 55500 the stop
            # for the previous trade is set to the new structural level of
            # 55500': a straight slide re-confirms no 15m swing (no
            # retrace = no zigzag), so the structure trail starves —
            # #17014 sat at the BE-cap 56693 through a fall to 55585 (one
            # tweak ever). Rounds are observable in real time: stop =
            # nearest 500-round AT-OR-ABOVE price for a short (strictly
            # above price → never an instant close; fires on the reclaim
            # = the break failed), tighten-only, BE-capped. Ran EVERY
            # cycle, structure-change-independent.
            _round_hit = False
            # The SHADOW's counterfactual must use the LEGACY BE (the
            # pre-D2.2 in-profit-at-birth formula), not the new
            # peak-gated _be — otherwise the 7d review compares the old
            # ROUND behavior against a different BE state and the
            # 'saved >=$1 -> restore hybrid' decision is biased
            # (agent-5 MEDIUM: one-way OVER-COUNT).
            _be_leg = 0.0
            if entry and price:
                if side == 'SHORT' and price < entry:
                    _be_leg = entry * 1.001
                elif side == 'LONG' and price > entry:
                    _be_leg = entry * 0.999
            if side == 'SHORT':
                import math as _m
                _rt = _m.ceil(price / 500.0) * 500
                _round_hit = (_rt > price and _rt < stop
                              and (not _be_leg or _rt <= _be_leg))
            else:
                _rt = int(price // 500.0) * 500
                _round_hit = (_rt < price and _rt > stop
                              and (not _be_leg or _rt >= _be_leg))
            if _round_hit and (pid, _rt) not in _round_shadow_logged:
                _round_shadow_logged.add((pid, _rt))
                DB.log_event('INFO',
                             f"📊 [ROUND-ANCHOR-SHADOW] WOULD-RATCHET {pid} "
                             f"{side} stop={stop} -> {_rt} price={price} — "
                             f"demoted to shadow 2026-11-21 (D1 structure-only), "
                             f"review 2026-11-28")
            prev_val = prev[f'{fld}{sfx}']
            cur_val = cur_sh if side == 'SHORT' else cur_sl
            if cur_val == prev_val:
                # structure unchanged -> stop untouched (the whole rule)
                return
            def _record():
                _smap[key] = {'sh15': s15[0], 'sl15': s15[1],
                              'sh1h': s1h[0], 'sl1h': s1h[1],
                              'ts': time.time()}
                _st_dirty[0] = True
            favorable = (cur_val < prev_val) if side == 'SHORT' \
                else (cur_val > prev_val)
            if favorable:
                # trail to the now-old structure (one swing behind, src-TF)
                if side == 'SHORT':
                    target = prev_val + 0.10 * cur_atr
                    target = max(target, price * 1.001)   # never <= price
                    target = min(target, price * 1.05)    # F-4 stale cap
                    if _be and target > _be:
                        target = _be                      # BE-cap: in profit
                    if target > stop:
                        target = None     # F-6: favorable = tighten ONLY
                else:
                    target = prev_val - 0.10 * cur_atr
                    if target >= price:
                        target = price * 0.999
                    target = max(target, price * 0.95)    # F-4 cap
                    if _be and target < _be:
                        target = _be                      # BE-cap: in profit
                    if target < stop:
                        target = None     # F-6: favorable = tighten ONLY
            else:
                # ADVERSE (short: higher swing / long: lower swing) ->
                # NEVER chase interior; raise to the MAJOR (1h) invalidation
                # line only (#16882 chase bug; #16891/#16896 = interior
                # raises killed in the box — the 1h ceiling survives those).
                if side == 'SHORT':
                    if not s1h[0]:
                        _record(); return
                    t2 = s1h[0] + 0.10 * s1h[2]
                    t2 = min(max(t2, price * 1.001), price * 1.05)
                    if _be and t2 > _be:
                        t2 = _be        # never give back past BE in profit
                else:
                    if not s1h[1]:
                        _record(); return
                    t2 = s1h[1] - 0.10 * s1h[2]
                    t2 = max(min(t2, price * 0.999), price * 0.95)
                    if _be and t2 < _be:
                        t2 = _be        # never give back past BE in profit
                target = t2 if t2 > stop + 1 else None   # only ever raise
            if target is None:
                _record()   # already at/above the major line — keep stop
            elif abs(stop - target) <= 1 or _apply_stop(target, stop, pid):
                _record()
            # (F-6: a CAS miss records nothing -> the change retries next cycle)

        for pos in open_positions or []:
            # Gate CHANGED 2026-11-10: no longer dynamic_sl-false only —
            # trail (2-min mxm, fluid profile) and this structure-follow
            # (30-min) now coexist on the same trade per CEO synthesis.
            sig = str(pos.get('signal') or '')
            if not any(t in sig for t in ('ai-trader-manual', 'ai-trader-pending',
                                          'ai-trader-auto')):
                continue
            entry = float(pos.get('entry_price') or 0)
            stop = float(pos.get('stop_loss') or 0)
            target = float(pos.get('target') or 0)
            price = float(pos.get('current_price') or 0)
            if not (entry and stop and target and price):
                continue
            d = str(pos.get('direction') or '').upper()
            if d == 'SHORT':
                # STRUCTURE-LAG trailing on the EXECUTING (15m) structure,
                # one swing behind (CEO 2026-11-12: "the SL should catch
                # the move in profit by trailing lower as price continues
                # to break structure lower"). 15m LHs form fast enough to
                # step the stop down during the move; one-behind means a
                # retest must exceed the PREVIOUS swing to hit = a real
                # structure break, interior noise can't (#16871 lesson).
                # TP is NEVER touched by the watchdog — giant-candle
                # backstop only (R2 rule-10 snap REMOVED: it fired
                # take-profits mid-move — #16879 exited at 72270 while
                # the void ran on; "TP should only kick in if there's a
                # giant candle between SL updates").
                _lag_stop(pos['id'], 'SHORT', (sh, sl, atr),
                          (sh_h, sl_h, atr_h), price, stop,
                          float(pos.get('entry_price') or 0),
                          hi=pos.get('highest_price'),
                          lo=pos.get('lowest_price'))
            elif d == 'LONG':
                # STRUCTURE-LAG mirror on 15m, one swing behind; TP =
                # giant-candle backstop only (R2 removed — see SHORT).
                _lag_stop(pos['id'], 'LONG', (sh, sl, atr),
                          (sh_h, sl_h, atr_h), price, stop,
                          float(pos.get('entry_price') or 0),
                          hi=pos.get('highest_price'),
                          lo=pos.get('lowest_price'))
        # persist structure-lag state (72h prune, atomic — mirrors mxm)
        if _st_dirty[0]:
            _now = time.time()
            # bug_hunter LOW-F3: a corrupt ENTRY (list/str, truthy but not a
            # dict) crashed .get here → prune raised → state never saved
            # again. Drop non-dicts instead; ts-less dicts stay (all writes
            # stamp ts, so the set is bounded).
            _smap = {k: v for k, v in _smap.items()
                     if isinstance(v, dict)
                     and float(v.get('ts') or _now) > _now - 72 * 3600}
            _tmp = _st_path + '.tmp'
            with open(_tmp, 'w') as _f:
                _json.dump(_smap, _f)
            _os.replace(_tmp, _st_path)
        cur.close()
    finally:
        conn.close()
    return tweaks


def _band_clamp(price, trig, direction):
    """§17 (CEO 2026-11-23): the closest bracket sits in a
    [BRACKET_MIN_NEAR_PCT, BRACKET_MAX_FAR_PCT]% band from price —
    not too close (the wick class, §16), not too far (never/late
    fills). Snaps to the nearest 250-round INSIDE the band; keeps the
    clamped edge if no round fits (a 1%-band always fits one)."""
    try:
        import hermes_constants as hc
        lo = float(hc.BRACKET_MIN_NEAR_PCT) / 100.0
        hi = float(hc.BRACKET_MAX_FAR_PCT) / 100.0
    except Exception:
        lo, hi = 0.01, 0.02
    if direction == 'short':
        near_edge = price * (1 - lo)   # the nearest acceptable trigger
        far_edge = price * (1 - hi)    # the farthest acceptable trigger
        t = trig
        if t > near_edge:
            t = near_edge              # too close → push out
        elif t < far_edge:
            t = far_edge               # too far → pull in
        lo_b, hi_b = far_edge, near_edge
    else:
        near_edge = price * (1 + lo)
        far_edge = price * (1 + hi)
        t = trig
        if t < near_edge:
            t = near_edge
        elif t > far_edge:
            t = far_edge
        lo_b, hi_b = near_edge, far_edge
    # nearest 250-round INSIDE the band (CEO's picks are 250-rounds;
    # the too-far long edge snaps to 62,250 exactly)
    for cand in (round(t / 250.0) * 250,
                 int(t // 250) * 250,
                 (int(t // 250) + 1) * 250):
        if lo_b <= cand <= hi_b and cand != t:
            if abs(cand - t) <= 250:
                return cand if abs(cand - t) == min(
                    abs(x - t) for x in (round(t / 250.0) * 250,
                                         int(t // 250) * 250,
                                         (int(t // 250) + 1) * 250)
                    if lo_b <= x <= hi_b) else t
    return t


def _twin_sweep_ids(orders, pstate, price):
    """Exact-trigger twin detection (pure — selfcheckable).

    §17 re-level snaps the nearest rung per side into the same 250-bucket
    every cycle; with 2+ unfired rungs on one side they converge to the
    IDENTICAL trigger and both fill on the same cross (live proof
    2026-11-24: #17081/#17083 opened 60s apart @60750; config also held a
    58500x3 unfired triple). The keeper writes pending_orders.json
    directly, bypassing _arm_real_leg's 0.5xATR dedupe, so exact twins
    were never caught.

    Returns ids to REMOVE: keeper/bracket-owned (btc-auto*) unfired
    rungs whose trigger duplicates a nearer-kept rung on the same side.
    CEO dictations (btc-ceo-*) anchor the keep-set (an auto twin of a
    CEO level is still a double-fill) but are never removed themselves.
    Distance bar is <1.0 — identical price only; genuine ladder spacing
    (>=250 apart) is untouched.
    """
    rm = set()
    for side in ('short', 'long'):
        cand = [o for o in orders
                if o.get('coin') == 'BTC'
                and o.get('direction') == side
                and float(o.get('trigger_price') or 0) > 0
                and (pstate.get(o.get('id')) or {}).get('status')
                not in ('fired', 'error')]
        cand.sort(key=lambda o: (0 if not str(o.get('id') or '')
                                 .startswith('btc-auto') else 1,
                                 abs(price - float(o['trigger_price']))))
        kept_t = []
        for o in cand:
            t = float(o['trigger_price'])
            if any(abs(t - kt) < 1.0 for kt in kept_t):
                if str(o.get('id') or '').startswith('btc-auto'):
                    rm.add(o['id'])
                continue
            kept_t.append(t)
    return rm


def _ladder_keeper(decision, summary):
    """Rule-13 AUTO-REPLENISH — BOTH SIDES (CEO 2026-11-13: "figure out why
    the next short was not already ready to fire... you better be ready for
    the longs too, cuz they're coming — might even rebound like a rubberband
    snapping back... we want both sides and we ride the trend till it is
    over. The trend is your friend, till it ends").

    Every watchdog cycle, independently per side (BTC only — a foreign
    coin's rung must never suppress either side, bug_hunter F-1):
      SHORT: no unfired BTC rung WITHIN REACH (≤3·ATR1h) below price →
        derive at the 1h MAJOR floor (trigger sl1h−60, reclaim SL
        sl1h+0.6·ATR15, TP trigger−3·ATR1h disaster depth AT ARM TIME —
        loop-safe: derived must itself be within reach).
      LONG: no unfired BTC rung within reach (≤3·ATR1h above price —
        the stacked 72k+ rungs do NOT count for a snap from 68k) →
        derive at the 1h-major-ceiling reclaim (sh1h+60, SL
        sh1h−0.6·ATR15, TP trigger+3·ATR1h AT ARM TIME), ITM + reach
        guarded.
    Both: serial:true + dynamic_sl:false — exits are STRUCTURE-BREAK ONLY
    (the Nov-11 19:00 → Nov-13 counterfactual: one ride = +37.3% margin
    to the cited low / +39.5% to the span low 68,608; 7 fragmented
    trades = +16.0%). TP depth is SET AT ARM TIME and never moved (F-2:
    ATR drift narrows the multiple, never the distance — see the
    ponytail ceiling). Single-writer: only run_cycle (systemd-serialized);
    config read-modify-write held under flock (F-4). Reads/writes the
    pending config directly (no trade_watchdog import — would be
    circular).
    """
    try:
        import os, fcntl
        from paths import HERMES_DATA
        price = float(decision.get('price') or 0)
        sd = decision.get('structure_detail') or {}
        sh15 = float((sd.get('15m') or {}).get('sh') or 0)
        sl15 = float((sd.get('15m') or {}).get('sl') or 0)
        # F-8/CEO 2026-11-13: anchors are the 1h MAJOR floor/ceiling —
        # 15m wiggle floors sit mid-box and get the rung shaken out
        # (#16896's 15m-anchored entry+stop died inside the base).
        sh1h = float((sd.get('1h') or {}).get('sh') or 0)
        sl1h = float((sd.get('1h') or {}).get('sl') or 0)
        atr15 = float((sd.get('15m') or {}).get('atr') or 0)
        atr1 = float((sd.get('1h') or {}).get('atr') or 0)
        if not (price and atr15 and atr1):
            return
        # MTF SPIKE STATE (CEO 2026-11-23): in a spike the keeper
        # derives BOTH sides at the band's near edge — the closer
        # shorts (the reversal catch) and the pullback-completion longs
        # (+1%, the recovery catch). The FILL still waits for the
        # higher high (the watchdog's RIP-CLIMAX gates): the placement
        # is ready, the fill is gated. Shared detector (no watchdog
        # import — circular).
        try:
            from spike_state import spike_state as _spike_state
            _spk, _spk_why = _spike_state('BTC')
        except Exception:
            _spk, _spk_why = None, ''
        try:
            import hermes_constants as _hc18
            _near_pct = float(_hc18.BRACKET_MIN_NEAR_PCT) / 100.0
        except Exception:
            _near_pct = 0.01
        if _spk:
            DB.log_event('INFO', f"ladder_keeper: SPIKE STATE {_spk} "
                                 f"({_spk_why}) — the near-edge "
                                 f"placement mode ({_near_pct*100:g}% "
                                 f"both sides)")
        p_path = os.path.join(HERMES_DATA, 'pending_orders.json')
        s_path = os.path.join(HERMES_DATA, 'pending_orders_state.json')
        # F-4: config read-modify-write under EX flock — a manual
        # `python3 auto_trader.py` interleaving with the timer cycle must
        # not silently lose an arm (lock released by file close at
        # function exit; prune scripts are outside this lock — a lost
        # arm self-heals on the next cycle's idempotent derivation).
        _lk = open(p_path + '.lock', 'w')
        fcntl.flock(_lk, fcntl.LOCK_EX)
        with open(p_path) as f:
            pcfg = json.load(f)
        try:
            with open(s_path) as f:
                pstate = json.load(f)
        except Exception as _se:
            # F-5: loud, and fail-READY (empty = everything looks
            # unfired = readiness still true → no spurious arm while
            # existing rungs satisfy it, consistent with _arm_real_leg's
            # fail-closed WARN style)
            pstate = {}
            DB.log_event('WARN', f"ladder_keeper: state unreadable ({_se}) "
                                 f"— treating as empty (fail-ready)")

        def _unfired(o):
            # 'rejected' (no-burn) = waiting for its trigger reclaim, NOT
            # a live threat — excluded so the keeper keeps deriving fresh
            # rungs at new floors instead of going dark behind a queue
            # of rejected rungs (the reach-gap's sibling).
            return (pstate.get(o.get('id')) or {}).get('status') \
                not in ('fired', 'error', 'rejected')

        def _side_mult(side):
            """Rung sizing EQUALIZED (CEO 2026-11-23: 'why is short 2x
            position size of long, shouldnt they be the same') — both
            sides derive at the $11.10 base. This RETIRES the 2026-11-13
            add-on-winners double FOR RUNG DERIVATION (the short side
            was at 2x because its last-5 netted positive); the
            add-on-winners doctrine remains for TRADE-level adds (the
            ladder ADD path uses the rung's configured size).
            REVERT: restore the recent_attribution branch (return 2.0 if
            net > 0 else 1.0)."""
            return 1.0

        orders = pcfg.get('orders', [])
        appended = []
        reach_lo = price - 3.0 * atr1
        reach_hi = price + 3.0 * atr1

        # §17 PRE-PASS (CEO 2026-11-23: "not a one-off — you need to
        # do this, as does the keeper and watcher"): the nearest armed
        # rung per side out of the [MIN,MAX]% band → re-level it
        # (trigger snaps to the nearest 250-round inside the band; SL
        # and TP move by the SAME delta — the reclaim offset and the
        # disaster depth are preserved). In-band rungs (incl.
        # CEO-dictated levels) are never touched.
        relevelled = []
        frozen = []
        try:
            import hermes_constants as _hc17
            _bmin = float(_hc17.BRACKET_MIN_NEAR_PCT)
            _bmax = float(_hc17.BRACKET_MAX_FAR_PCT)
            _freeze_on_leg = bool(getattr(_hc17, 'BAND_FREEZE_ON_LEG', True))
        except Exception:
            _bmin, _bmax = 1.0, 2.0
            _freeze_on_leg = True
        for _side in ('short', 'long'):
            _cand = [o for o in orders if o.get('coin') == 'BTC'
                     and o.get('direction') == _side
                     and o.get('trigger_price') and _unfired(o)]
            if not _cand:
                continue

            def _dist(o, _s=_side):
                t = float(o['trigger_price'])
                return (price - t) if _s == 'short' else (t - price)

            _near = min(_cand, key=_dist)   # (dictations carry
            # band_exempt from their config note — see below)
            # CEO dictations under test carry band_exempt (e.g. the
            # 61,750 sub-62k wick experiment) — the band never fights
            # a flagged level; the outcomes adjust the skill at review.
            if _spk and _freeze_on_leg:
                # B1 LEG-FREEZE (own-conclusions r1+r2): inside an
                # active leg the band drags the nearest rung into the
                # counter-bounce zone (#17237: 51000→52750, filled
                # +5.8% off the low) — skip the re-level on BOTH
                # sides; the rung keeps its structure anchor until
                # the spike clears (the NEXT cycle re-evaluates).
                frozen.append((_side, _near.get('id'), _dist(_near)))
                continue
            if _near.get('band_exempt'):
                continue
            _pct = _dist(_near) / price * 100.0
            if _bmin <= _pct <= _bmax:
                continue
            _new = _band_clamp(price, float(_near['trigger_price']), _side)
            _old = float(_near['trigger_price'])
            if _new == _old:
                continue
            _d = _new - _old
            _near['trigger_price'] = _new
            _near['note'] = (str(_near.get('note') or '') +
                             f" | §17 re-level {int(_old)} → {int(_new)} "
                             f"({time.strftime('%Y-%m-%d %H:%M')} UTC, "
                             f"band {_bmin}-{_bmax}%)")
            # TP: always move by the delta (the 3·ATR distance from the
            # trigger is what's preserved). SL: only on a PULL-IN
            # (the trigger moving toward price) — otherwise the reclaim
            # stop would sit too close to the new entry (a 37pt stop);
            # on a PUSH-OUT the SL stays at its structure (the reclaim
            # gap legitimately grows with the deeper entry).
            _tv = _near.get('target')
            if _tv:
                _near['target'] = round(float(_tv) + _d, 2)
            _pull_in = ((_side == 'short' and _d > 0) or
                        (_side == 'long' and _d < 0))
            if _pull_in:
                _sv = _near.get('sl')
                if _sv:
                    _near['sl'] = round(float(_sv) + _d, 2)
            relevelled.append((_side, _old, _new, _near.get('id')))

        if frozen:
            DB.log_event('INFO',
                         f"ladder_keeper: B1 leg-freeze (spike {_spk}) — "
                         f"§17 re-level skipped for "
                         f"{', '.join(f'{s} {i} (+{p:.1f}%)' for s, i, p in frozen)}; "
                         f"structure anchors kept until the leg clears")

        # ── SHORT side: an unfired BTC rung within reach below price = ready
        short_ready = any(
            o.get('coin') == 'BTC' and o.get('direction') == 'short'
            and o.get('trigger') == 'below'
            and _unfired(o)
            and reach_lo <= float(o.get('trigger_price') or 0) < price
            for o in orders)
        if not short_ready:
            # F-6 mirror: derive at the 1h MAJOR floor (the pattern's
            # own floor — 15m wiggle floors sit mid-box and get rungs
            # shaken out, the #16896 class; CEO 2026-11-13) instead of
            # (can sit thousands away after a bounce = the same reach
            # gap the long side bounds). F-7 bonus: no candle-table
            # mixing — price and structure both come from decision.
            # Loop-safe: only derive if the derived trigger lands
            # within reach, else next cycle would duplicate it.
            trig1h = round(sl1h - 60) if sl1h else 0
            trig = trig1h
            # FALLBACK (CEO Q 2026-11-14 'if it drops further is there a
            # short ready'): during a fast slide the 1h zigzag floor lags
            # ABOVE price → the ITM guard blocks the arm and the short
            # side goes DARK (the gap: trig 65742 > price 65637, zero
            # shorts armed). Fallback to the FRESHER low: derive at
            # sl15−60 ONLY when the 1h-derived trigger is not below
            # price — arms at the fresh extreme's edge, fires on the next
            # break. The 1h source stays primary (F-8: 15m mid-box
            # wiggles were the #16896 class); each source carries its
            # OWN reclaim-SL (slX + 0.6·ATR15) so the fallback's stop
            # sits at the level it broke, not the stale one.
            if not (trig and trig < price) and sl15 and atr15:
                trig = round(sl15 - 60)
            # FRESH-AIR (CEO 2026-11-20 'we need to catch these shorts'):
            # in a vertical slide BOTH floors sit stale ABOVE price
            # (sl1h 61320 / sl15 59841 vs price 59520) → every structure
            # trigger is ITM-blocked and the short side goes dark exactly
            # at the catch-it moment. Arm the CONTINUATION leg instead:
            # 0.3% below live price, SL = price×1.006 reclaim — fires on
            # the next down-tick, self-replenishes as price moves.
            fresh_air = False
            if not (trig and trig < price) and sh1h:
                # F2 (agent-2): no sh1h → no structure stop → no arm
                # (classify() returns (None,None) <2 swings → sl≈40 →
                # shape-fail loop + a rung the keeper counts as ready =
                # dark side. No structure, no arm.)
                trig = round(price * 0.997)
                fresh_air = True
            # F1 (agent-8 HIGH): the source capture must happen AFTER
            # every derivation (1h-floor / sl15-fallback / fresh-air) —
            # capturing right after `trig = trig1h` made it a constant
            # True, so fallback/fresh-air arms took the 1h SL source
            # (wrong stop + a self-contradicting note; both classes
            # fire live). Captured here: still BEFORE the clamp, whose
            # identity-breaking is the reason it exists.
            _src1h = (trig == trig1h)
            # F2 (agent-8 HIGH): never clamp a falsy trig — a degenerate
            # structure (classify() <2 swings → trig 0/-20) must stay
            # falsy so the reach/falsy guards reject it (clamping it
            # would arm a doomed rung = permanently unfired = dark
            # short side + WARN spam — the old F2 class).
            if trig:
                trig = _band_clamp(price, trig, 'short')   # §17 band
                if _spk:
                    # the spike-mode: the near edge (the closer short —
                    # the reversal catch; the clamp snaps the round)
                    trig = _band_clamp(price,
                                       price * (1 - _near_pct), 'short')
                    # F-1 (agent-12 HIGH): the SL must travel WITH the
                    # trigger — the structure reclaim stays deep below
                    # the near edge (sl < trigger = the invalid shape
                    # the watchdog shape-skips EVERY cycle → the short
                    # side dark in its primary scenario; the shipped
                    # fixture proved it: trig 60500 / sl 60199). The
                    # spike short's stop = the reclaim above the NEW
                    # trigger (the same 60+0.6·ATR15 distance).
                    _spk_sl = trig + 60 + round(0.60 * atr15)
            if trig and reach_lo <= trig < price:
                # CEO 2026-11-20 (#17004: price×1.006 lost in 3min):
                # fresh-air stops sit at MAJOR STRUCTURE — the 1h swing
                # high + 0.1·ATR1h (the lag's line convention), never an
                # arbitrary percentage: 'have some conviction to hold
                # till (major) resistance is broken'.
                # F-1 MIRROR (long-side twin fixed 2026-12-15): the §17
                # clamp pulls trig UP toward price while these branches
                # anchored sl to the deep structure low → sl < trig =
                # invalid SHORT shape (validator: target < trig < sl;
                # fired 14× live on 1795442993/1796310713). Post-clamp
                # anchor: unclamped trig = slX−60 → trig+60+0.6·ATR15 is
                # the OLD value, so only clamped arms change. fresh-air
                # untouched (stop = swing HIGH above price, valid by
                # construction; #17004 major-structure doctrine).
                sl = (_spk_sl if _spk else
                      (trig + 60 + round(0.60 * atr15) if _src1h
                       else (round(sh1h + 0.10 * atr1) if fresh_air
                             else trig + 60 + round(0.60 * atr15))))
                # ponytail: TP gap fixed at arm time (3·ATR1h THEN, never
                # moved — F-2 restated doctrine) — if ATR1h later grows
                # past ~3.5× the gap the disaster floor erodes; top up by
                # hand (upgrade path: keeper TP-refresh when gap < 2·ATR1h)
                tp = round(trig - 3.0 * atr1)
                oid = f"btc-auto-ladder-{int(time.time())}"
                # F7 (agent-2): the note/event must name the ACTUAL source —
                # the fixed 'sl1h−60' text misattributed sl15-fallback and
                # fresh-air arms (live proof: trigger58736 labeled
                # 'sl1h 61320−60'; one note carried two contradictory SLs).
                if _spk:
                    # F-2 (agent-12 MEDIUM): the spike arm's note must
                    # name the spike and the actual placement (the old
                    # note claimed "sl1h−60 → band-clamped" — the spike
                    # override moved it past the clamp; F7: the source
                    # naming must not lie). _ev rides the same branch.
                    _src = (f"SPIKE MODE ({_spk}): the near-edge "
                            f"reversal catch, trigger {trig} "
                            f"({_near_pct*100:g}% from the price "
                            f"{price:.0f}), SL {sl} = the reclaim above "
                            f"the new trigger (60+0.6·ATR15) — "
                            f"{_spk_why}")
                    _ev = "SPIKE"
                elif fresh_air:
                    _fa = (f"price {price:.0f}×0.997"
                           if trig == round(price * 0.997)
                           else f"price {price:.0f}×0.997 → band-clamped {trig}")
                    _src = (f"FRESH-AIR continuation: trigger {trig} "
                            f"({_fa}), SL {sl} = "
                            f"sh1h+0.1·ATR1h MAJOR structure")
                    _ev = "FRESH-AIR"
                elif _src1h:
                    _src = (f"1h MAJOR-floor break: trigger {trig} "
                            f"(sl1h−60 = {trig1h}"
                            f"{' → band-clamped ' + str(trig) if trig != trig1h else ''}), "
                            f"SL {sl} = "
                            f"sl1h+0.6·ATR15 reclaim (break failed)")
                    _ev = "1h-floor"
                else:
                    _src = (f"15m fresher-low break: trigger {trig} "
                            f"(sl15−60 = {round(sl15 - 60)}"
                            f"{' → band-clamped ' + str(trig) if trig != round(sl15 - 60) else ''}), "
                            f"SL {sl} = "
                            f"sl15+0.6·ATR15 reclaim (break failed)")
                    _ev = "15m-fresh-low"
                orders.append({
                    'id': oid, 'coin': 'BTC', 'direction': 'short',
                    'trigger': 'below', 'trigger_price': trig,
                    'amount_usdt': round(11.1 * _side_mult('SHORT'), 2), 'leverage': 10,   # CEO trial 2026-11-14: next orders at 10x (revert when called)
                    'sl': sl, 'target': tp, 'confidence': 60,
                    'serial': True, 'dynamic_sl': False,
                    'entry_style': ('continuation' if fresh_air else 'retest'),
                    'note': (f"Rule-13 LADDER KEEPER auto-arm ({time.strftime('%Y-%m-%d %H:%M')} "
                             f"UTC): no unfired BTC short rung within reach (≤3·ATR1h) below price "
                             f"{price:.0f}. {_src}, TP {tp} = 3·ATR1h "
                             f"DISASTER depth AT ARM TIME (structure-break-only exits — TP is a "
                             f"circuit breaker, never a take-profit, never moved). "
                             + ("Fills ON CROSS (CONTINUATION — air has nothing to reclaim; "
                                "structure stop = the conviction bound)."
                                if fresh_air else
                                "Fills only on the reclaim+re-cross (multi-touch — "
                                "first break never fills).")
                             + " serial + dynamic_sl:false.")})
                appended.append(('ladder_keeper', oid, f"short @ {trig} ({_ev}, SL {sl}, TP {tp})"))

        # ── LONG side: an unfired BTC rung within reach (≤3·ATR1h) = ready.
        # The rubberband rule (CEO): stacked 72k+ rungs are the FURTHER
        # rungs — a snap from 68k would leave them all behind; the near
        # reclaim rung must exist.
        long_ready = any(
            o.get('coin') == 'BTC' and o.get('direction') == 'long'
            and o.get('trigger') == 'above'
            and _unfired(o)
            and price <= float(o.get('trigger_price') or 0) <= reach_hi
            for o in orders)
        if not long_ready and sh1h:
            trig = _band_clamp(price, round(sh1h + 60), 'long')   # §17 band
            if _spk:
                # the spike-mode: the near edge (+1% — the pullback-
                # completion / recovery catch; the clamp snaps the round)
                trig = _band_clamp(price,
                                   price * (1 + _near_pct), 'long')
            # ITM guard + F-6 reach guard: the derived rung must itself
            # be within reach (else every cycle would duplicate it)
            if price < trig <= reach_hi:
                # Anchor SL to the POST-clamp trigger: _band_clamp can pull
                # trig below sh1h−0.6·ATR15, inverting the shape (validator
                # then rejects the rung every cycle — 1797288407). Unclamped
                # trig = sh1h+60 → identical value to the old formula.
                sl = round(trig - 60 - 0.60 * atr15)
                # ponytail: TP gap fixed at arm time (3·ATR1h then, never
                # moved — F-2): top up by hand if ATR1h outgrows ~3.5×
                tp = round(trig + 3.0 * atr1)
                oid = f"btc-auto-ladder-long-{int(time.time())}"
                orders.append({
                    'id': oid, 'coin': 'BTC', 'direction': 'long',
                    'trigger': 'above', 'trigger_price': trig,
                    'amount_usdt': round(11.1 * _side_mult('LONG'), 2), 'leverage': 10,   # CEO trial 2026-11-14: next orders at 10x (revert when called)
                    'sl': sl, 'target': tp, 'confidence': 60,
                    'serial': True, 'dynamic_sl': False,
                    'note': (f"Rule-13 LADDER KEEPER auto-arm LONG ({time.strftime('%Y-%m-%d %H:%M')} "
                             f"UTC): no long rung within reach (≤3·ATR1h) above price {price:.0f} — "
                             f"rubberband-snap readiness (CEO: 'ready for the longs too, they're "
                             f"coming'). Reclaim of the 1h major ceiling {sh1h:.0f}: trigger {trig} "
                             f"(sh+60), SL {sl} (sh−0.6·ATR15 = reclaim failed = exit), TP {tp} = "
                             f"3·ATR1h DISASTER depth AT ARM TIME (structure-break-only exits — TP "
                             f"never moved). serial + "
                             f"dynamic_sl:false. Trend-is-your-friend ride leg.")})
                appended.append(('ladder_keeper_long', oid, f"long @ {trig} (1h major ceiling {sh1h:.0f}, SL {sl}, TP {tp})"))

        # ── MEDIUM TIER FILL (CEO 2026-12-11: "there should always be
        # at least 3 orders in each direction (near, medium, far)"): the
        # reach rule above covers the NEAR (≤3·ATR1h), the down-leg
        # chains and the November stack cover the FAR (>10%) — but a side
        # can sit with a hole in the middle (the 12-11 audit: longs had
        # near=1, medium=0, far=16 after the slide to 46.8k; the shorts
        # filled organically because each leg down pushed the previous
        # short out of reach). When a side's unfired rungs have NONE in
        # the medium band, derive ONE at the 4h structure level when it
        # sits in that band (no structure → no arm — the F-2 class).
        try:
            import hermes_constants as _hc19
            _med_min = float(getattr(_hc19, 'BRACKET_MED_MIN_PCT', 2.0))
            _med_max = float(getattr(_hc19, 'BRACKET_MED_MAX_PCT', 10.0))
        except Exception:
            _med_min, _med_max = 2.0, 10.0
        for _side in ('long', 'short'):
            _cand = [o for o in orders if o.get('coin') == 'BTC'
                     and o.get('direction') == _side
                     and o.get('trigger_price') and _unfired(o)]

            def _pct_of(t, _s=_side):
                return (((float(t) - price) if _s == 'long'
                         else (price - float(t))) / price * 100.0)

            # the NEAREST rung is the near tier's claimant even when it
            # drifts past 2% (the §17 re-level pulls it back when the
            # spike freeze clears) — it must not masquerade as the
            # medium (the 12-11 boundary case: the 47,750 long at
            # +2.04% as the price slipped made the fill see coverage
            # that didn't exist → no medium derive)
            _near_id = (min(_cand, key=lambda o: _pct_of(
                o['trigger_price'])) or {}).get('id') if _cand else None

            if any(_med_min <= _pct_of(o['trigger_price']) <= _med_max
                   and o.get('id') != _near_id for o in _cand):
                continue   # the medium tier already covered this side
            _sgn = 1 if _side == 'long' else -1
            _lv = float((sd.get('4h') or {}).get(
                'sh' if _side == 'long' else 'sl') or 0)
            if not _lv or not atr1 or not atr15:
                continue   # no 4h structure → no medium arm
            trig = round(_lv + _sgn * 60)
            if not (_med_min <= _pct_of(trig) <= _med_max):
                continue   # the 4h level isn't a medium-tier level now
            sl = round(_lv - _sgn * 0.60 * atr15)   # the reclaim (mirror
            tp = round(trig + _sgn * 3.0 * atr1)    # of the near derives)
            oid = f"btc-auto-ladder-med-{_side}-{int(time.time())}"
            orders.append({
                'id': oid, 'coin': 'BTC', 'direction': _side,
                'trigger': ('above' if _side == 'long' else 'below'),
                'trigger_price': trig,
                'amount_usdt': round(11.1 * _side_mult(_side.upper()), 2),
                'leverage': 10,
                'sl': sl, 'target': tp, 'confidence': 60,
                'serial': True, 'dynamic_sl': False,
                'entry_style': 'retest',
                'note': (f"Rule-13 MEDIUM-TIER fill ({time.strftime('%Y-%m-%d %H:%M')} "
                         f"UTC): the {_side} side had no unfired rung in the "
                         f"{_med_min:g}-{_med_max:g}% band (the CEO's ≥3-per-direction "
                         f"tiers, 2026-12-11) — derived at the 4h major level "
                         f"{_lv:.0f} ({'sh' if _side == 'long' else 'sl'}4h±60 → {trig}), "
                         f"SL {sl} = the reclaim, TP {tp} = 3·ATR1h disaster depth "
                         f"AT ARM TIME (structure-break-only exits — never moved). "
                         f"serial + dynamic_sl:false.")
                })
            appended.append(('ladder_keeper_medium', oid,
                             f"{_side} @ {trig} (4h level {_lv:.0f}, "
                             f"SL {sl}, TP {tp})"))

        # TWIN SWEEP — exact-trigger duplicates removed before write
        # (see _twin_sweep_ids docstring; audit #298 root-cause fix).
        _rm = _twin_sweep_ids(orders, pstate, price)
        if _rm:
            for _oid in sorted(_rm):
                DB.log_event('INFO',
                             f'ladder_keeper: twin-superseded {_oid} '
                             f'(exact-trigger twin; nearer rung kept)')
            orders[:] = [o for o in orders if o.get('id') not in _rm]
            pcfg['orders'] = orders
            tmp = p_path + '.tmp'
            with open(tmp, 'w') as f:
                json.dump(pcfg, f, indent=1)
            os.replace(tmp, p_path)

        if relevelled:
            pcfg['orders'] = orders
            tmp = p_path + '.tmp'
            with open(tmp, 'w') as f:
                json.dump(pcfg, f, indent=1)
            os.replace(tmp, p_path)
            for _side, _old, _new, _oid in relevelled:
                _pull = ((_side == 'short' and _new > _old) or
                         (_side == 'long' and _new < _old))
                DB.log_event('INFO',
                             f"ladder_keeper: §17 re-level {_side} {_oid} "
                             f"trigger {_old} → {_new} (band {_bmin}-"
                             f"{_bmax}% from price {price:.0f}; "
                             + ("TP+SL moved by the delta (pull-in)"
                                if _pull else
                                f"TP moved by the delta, SL kept at the "
                                f"structure (push-out)"))
        if appended:
            pcfg['orders'] = orders
            tmp = p_path + '.tmp'
            with open(tmp, 'w') as f:
                json.dump(pcfg, f, indent=1)
            os.replace(tmp, p_path)
            for key, oid, detail in appended:
                summary[key] = oid
                DB.log_event('INFO', f"{key}: armed {oid} {detail}")
    except Exception as e:
        try:
            DB.log_event('WARN', f"ladder_keeper: {e}")
        except Exception:
            pass


def run_cycle():
    """Main entry. Returns a summary dict for the watchdog output/dashboard."""
    cfg = load_config()
    if not cfg.get('enabled'):
        return {'enabled': False, 'mode': cfg.get('mode', 'shadow')}
    DB.init_db()
    # BUG B fix: uuid suffix — same-second cycles must never collide on
    # order_id (UNIQUE upsert silently swallowed re-arms and reported
    # superseded ids as armed).
    import uuid
    cycle_id = f"{int(time.time())}-{uuid.uuid4().hex[:6]}"
    summary = {'enabled': True, 'mode': cfg.get('mode', 'shadow'),
               'shadow_armed': [], 'live_armed': [], 'tweaks': []}

    open_positions = get_open_btc()
    if open_positions is None:
        DB.log_event('WARN', 'brain DB unreachable — cycle skipped (fail-safe)')
        summary['skipped'] = 'db_unreachable'
        return summary

    # 1-2 ANALYZE + DECIDE
    decision = AA.build_decision(cycle_id, open_positions, cfg)
    did = DB.record_decision(decision)
    summary['decision'] = decision['decision']
    summary['scores'] = {'long': decision['score_long'],
                         'short': decision['score_short'],
                         'regime': decision['regime_state']}
    summary['price'] = decision['price']

    # size: config base × last self-tuned multiplier (bounds-clamped there)
    _mt = DB._exec("SELECT new_value FROM self_tuning WHERE parameter='size_mult' "
                   "ORDER BY ts DESC LIMIT 1", fetch='one')
    size = cfg.get('size_usdt', 11.10) * (_mt['new_value'] if _mt else 1.0)
    # HL MINIMUM NOTIONAL FLOOR (CEO 2026-11-09: "$11 incl. leverage or HL
    # will not place the order"): brain.py trade-add REJECTS amounts below
    # HL_MIN_NOTIONAL_USDT (brain.py:550 — a sub-$11 order burns the
    # one-shot state as an error at fire, never trading). Self-tuning's 0.66
    # multiplier had armed two $7.33 orders that would have died exactly
    # that way. Floor wins over the tuned multiplier; mult may still raise.
    from hermes_constants import HL_MIN_NOTIONAL_USDT
    if size < HL_MIN_NOTIONAL_USDT:
        DB.log_event('WARN', f'size {size:.2f} < HL min {HL_MIN_NOTIONAL_USDT} '
                             f'— floored (tuned mult overridden)')
        size = HL_MIN_NOTIONAL_USDT

    # 3 TRACK existing hypotheticals FIRST (E4 fix: resolve hits before any
    # supersede logic can touch them — a leg crossed this cycle but
    # structure-shifted would have been superseded, losing the fill)
    events = track_hypotheticals(cfg, size)
    summary['hypo_events'] = events
    for e in events:
        DB.log_event('INFO', f"hypothetical: {e}")

    # 3b LIVE TUNE (CEO 2026-11-09): with a position open, tune its TP/SL
    # per full-analysis structure — structure-fixed trades only.
    if cfg.get('mode') == 'live' and open_positions:
        try:
            summary['tweaks'] = tweak_structure_fixed(decision, open_positions)
        except Exception as e:
            DB.log_event('WARN', f'tweak_structure_fixed failed: {e}')

    # 4 JOURNAL + SHADOW-ARM hypotheticals
    if decision.get('decision') == 'BRACKET' and decision.get('bracket'):
        price_now = decision.get('price') or 0
        # Pre-write checklist (E2/spec §2): shape validity + not already ITM
        shape_ok = True
        for leg, o in decision['bracket'].items():
            if leg == 'long' and not (o['sl'] < o['trigger'] < o['tp']):
                shape_ok = False
            if leg == 'short' and not (o['tp'] < o['trigger'] < o['sl']):
                shape_ok = False
        if not shape_ok:
            DB.log_event('WARN', f"cycle {cycle_id}: bracket failed shape "
                                 f"checklist — not armed")
        else:
            # PER-LEG refresh (fix: partial supersede used to clear the whole
            # pair and re-arm both — a kept leg ended up armed alongside a new
            # twin of the same direction; observed live at 14:14). Each leg
            # refreshes independently; a direction is never double-armed.
            h1_atr = (decision.get('structure_detail', {}).get('1h') or {}).get('atr', 400) or 400
            armed_now = DB.get_hypotheticals('armed')
            for leg, o in decision['bracket'].items():
                # structure-break stop from birth (CEO 2026-11-09) — applied
                # BEFORE the gates so the real-R:R check prices the real risk
                _ssl = _structure_sl(decision, leg)
                if _ssl:
                    o = {**o, 'sl': _ssl}
                existing = [h for h in armed_now if h['direction'] == leg]
                keep = False
                for h in existing:
                    age_h = (time.time() - h['ts_armed']) / 3600
                    stale = age_h > 12  # E3: levels stale >12h → refresh
                    shifted = abs(o['trigger'] - h['trigger']) >= h1_atr
                    if stale or shifted:
                        DB.update_hypothetical(h['order_id'], status='superseded',
                                               ts_closed=time.time())
                        DB.log_event('INFO', f"superseded {h['order_id']} "
                                             f"({'stale %.0fh' % age_h if stale else 'ATR shift'})")
                    else:
                        keep = True  # levels fresh — this leg stays as-is
                        if cfg.get('mode') == 'live':
                            # Back-fill gap fix (2026-11-09 02:28): a leg
                            # armed while mode was still 'shadow' has NO real
                            # pending order — keep means the levels stand, so
                            # the REAL order must exist too. Dedupe inside
                            # makes repeat calls 'covered' (idempotent).
                            # Structure-break SL at birth (2026-11-09 17:00):
                            # kept legs also get the 15m-swing stop, with the
                            # shadow hypothetical synced so scoring matches
                            # what the real order carries.
                            _bo = {'trigger': h['trigger'], 'sl': h['sl'],
                                   'tp': h['tp'],
                                   'trigger_dir': (h['trigger_dir']
                                                   if 'trigger_dir' in h.keys()
                                                   else None)}
                            _bssl = _structure_sl(decision, leg)
                            if _bssl and abs(_bssl - float(h['sl'])) > 1:
                                _bo['sl'] = _bssl
                                try:
                                    DB.update_hypothetical(h['order_id'],
                                                           sl=_bssl)
                                except Exception:
                                    pass
                            res = _arm_real_leg(
                                h['order_id'], leg, _bo,
                                size, cfg, h1_atr)
                            summary['live_armed'].append(f'{leg}-kept:{res}')
                            if res == 'armed':
                                DB.log_event('INFO',
                                             f"cycle {cycle_id}: live "
                                             f"back-fill {h['order_id']} → armed "
                                             f"SL={_bo['sl']} (structure)")
                if keep:
                    continue  # fresh armed leg exists for this direction
                # E2 checklist: never arm an already-crossed (ITM) level.
                # Polarity from trigger_dir (continuation mapping: long
                # triggers ABOVE, short BELOW — the old direction-keyed
                # polarity skipped both legs as "crossed" after the flip).
                _tdir = o.get('trigger_dir') or \
                    ('above' if leg == 'long' else 'below')
                already = (price_now >= o['trigger']) if _tdir == 'above' \
                    else (price_now <= o['trigger'])
                if already:
                    DB.log_event('WARN', f"cycle {cycle_id}: {leg} trigger "
                                         f"{o['trigger']} already crossed by "
                                         f"price {price_now} — leg skipped")
                    continue
                # Arming gate (skill rule): a leg must clear ≥1.0 REAL R:R
                # (slip = max(0.12%, 150pt floor)) — never arm negative-R:R
                # geometry just because structure shifted.
                if leg == 'long':
                    _rwd, _rsk = o['tp'] - o['trigger'], o['trigger'] - o['sl']
                else:
                    _rwd, _rsk = o['trigger'] - o['tp'], o['sl'] - o['trigger']
                _slip = max(o['trigger'] * 0.0012, 150.0)
                _real = (_rwd / (_rsk + _slip)) if _rsk > 0 else 0
                if _real < 1.0:
                    DB.log_event('WARN', f"cycle {cycle_id}: {leg} real R:R "
                                         f"{_real:.2f} < 1.0 — leg not armed")
                    continue
                order_id = f"btc-auto-{cycle_id}-{leg}"
                _live = cfg.get('mode') == 'live'
                DB.record_order(did, leg, {**o, 'order_id': order_id},
                                'armed' if _live else 'shadow_armed',
                                size, cfg.get('leverage_max', 5))
                DB.upsert_hypothetical(
                    {'order_id': order_id, 'direction': leg,
                     'trigger': o['trigger'], 'sl': o['sl'], 'tp': o['tp'],
                     'trigger_dir': o.get('trigger_dir') or
                     ('above' if leg == 'long' else 'below')},
                    decision['regime_state'], size)
                if _live:
                    res = _arm_real_leg(order_id, leg, o, size, cfg, h1_atr)
                    summary['live_armed'].append(f'{leg}:{res}')
                    DB.log_event('INFO', f"cycle {cycle_id}: live arm "
                                         f"{order_id} {leg} @ {o['trigger']} "
                                         f"→ {res}")
            # Truthful report: whatever is armed in DB AFTER this cycle
            summary['shadow_armed'] = [h['order_id'] for h in
                                       DB.get_hypotheticals('armed')]
            if summary['shadow_armed']:
                DB.log_event('INFO', f"cycle {cycle_id}: shadow-armed "
                                     f"{summary['shadow_armed']} @ {price_now}")

    # 4b LADDER KEEPER — the ladder must never be empty on the short side
    # (CEO 2026-11-13: "why was the next short not already ready to fire").
    _ladder_keeper(decision, summary)

    # 5 LEARN: live attribution + bounded self-tune
    live_attribution(cfg)
    tuned = bounded_self_tune(cfg)
    if tuned:
        summary['self_tuned'] = tuned
        DB.log_event('INFO', f"self-tune size_mult {tuned['old']}→{tuned['new']}")

    # 6 PAUSE CHECKS
    pause_checks(cfg, summary)

    # Dashboard feed
    summary['stats'] = DB.get_scorecard()
    summary['by_regime'] = DB.get_scorecard_by_regime()
    summary['by_direction'] = DB.get_scorecard_by_direction()
    summary['hypotheticals'] = len(DB.get_hypotheticals('armed')) + \
        len(DB.get_hypotheticals('hit'))
    summary['armed_detail'] = [
        {'order_id': h['order_id'], 'direction': h['direction'],
         'trigger': h['trigger'], 'sl': h['sl'], 'tp': h['tp'],
         'size': h['size'], 'regime': h['regime_at_entry'],
         'age_min': int((time.time() - h['ts_armed']) / 60),
         'dist_pct': (round((decision['price'] - h['trigger']) /
                            h['trigger'] * 100, 3)
                      if decision.get('price') and h['trigger'] else None)}
        for h in DB.get_hypotheticals('armed')]
    summary['recent_decisions'] = [
        {'ts': r['ts'], 'price': r['price'], 'regime': r['regime_state'],
         'score_long': r['score_long'], 'score_short': r['score_short'],
         'decision': r['decision']}
        for r in DB.recent_decisions(6)]
    summary['recent_trades'] = [
        {'ts': r['ts_closed'], 'direction': r['direction'],
         'regime': r['regime_at_entry'], 'pnl_pct': r['pnl_pct'],
         'pnl_usdt': r['pnl_usdt'], 'won': r['won'],
         'exit_reason': r['exit_reason']}
        for r in DB.recent_attribution(8)]
    summary['self_tuning_log'] = [
        {'ts': r['ts'], 'parameter': r['parameter'],
         'old': r['old_value'], 'new': r['new_value'], 'reason': r['reason']}
        for r in DB.recent_self_tuning(5)]
    return summary


if __name__ == '__main__':
    if '--selfcheck' in sys.argv:
        # Twin-sweep selfcheck: exact twins collapse to the nearer rung;
        # CEO orders, fired twins, and genuine ladder spacing survive.
        _pstate = {'a': {'status': 'armed'}, 'b': {'status': 'retested'},
                   'c': {'status': 'nope'}, 'f': {'status': 'fired'},
                   'e': {'status': 'error'}, 'r': {'status': 'rejected'}}
        _os = [
            {'id': 'btc-auto-ladder-a', 'coin': 'BTC', 'direction': 'short',
             'trigger_price': 60750.0},          # auto twin of CEO -> rm
            {'id': 'btc-auto-ladder-b', 'coin': 'BTC', 'direction': 'short',
             'trigger_price': 60750.0},          # exact twin -> rm
            {'id': 'btc-auto-ladder-c', 'coin': 'BTC', 'direction': 'short',
             'trigger_price': 58500.0},          # spacing 2250 -> keep
            {'id': 'btc-ceo-short-60750', 'coin': 'BTC', 'direction': 'short',
             'trigger_price': 60750.0},          # CEO anchor -> never rm
            {'id': 'btc-auto-ladder-f', 'coin': 'BTC', 'direction': 'short',
             'trigger_price': 57000.0},          # fired -> not a candidate
            {'id': 'btc-auto-ladder-r', 'coin': 'BTC', 'direction': 'short',
             'trigger_price': 58500.0},          # rejected twin of c -> rm
            {'id': 'btc-auto-ladder-long-x', 'coin': 'BTC', 'direction': 'long',
             'trigger_price': 63750.0},
            {'id': 'btc-auto-ladder-long-y', 'coin': 'BTC', 'direction': 'long',
             'trigger_price': 63750.0},          # long exact twin -> rm
        ]
        _rm = _twin_sweep_ids(_os, _pstate, 61000.0)
        assert _rm == {'btc-auto-ladder-a', 'btc-auto-ladder-b',
                       'btc-auto-ladder-r',
                       'btc-auto-ladder-long-y'}, _rm
        assert 'btc-ceo-short-60750' not in _rm
        assert 'btc-auto-ladder-f' not in _rm
        assert 'btc-auto-ladder-c' not in _rm
        print('twin-sweep selfcheck PASS', sorted(_rm))
        sys.exit(0)
    s = run_cycle()
    print(json.dumps(s, indent=1, default=str))
