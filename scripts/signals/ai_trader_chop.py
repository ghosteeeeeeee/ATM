#!/usr/bin/env python3
"""ai-trader-chop — catch the INTERNAL BOUNCES between established
support/resistance (CEO 2026-12-04: "our previous analysis showed it
takes 4+ taps to break them; ai-trader-chop should catch the four
internal bounces before the eventual break").

THESIS (differs from the dead range family on purpose — see lineage):
  - Range-finder (KILLED 2026-08-16) entered at BOLLINGER bands and
    "never captured gains" (R:R 0.12:1). Range-reversion (KILLED
    2026-09-02) sold the upper band in compression. THIS signal uses
    STRUCTURAL levels (5m/15m zigzag swings + round numbers), waits
    for the level's REJECTION to confirm (never buys the touch —
    the wick-in lesson), and takes TP at the OPPOSITE chop level with
    a trailing stop so the bulk of the internal bounce is captured.
  - It NEVER rides breaks: a level retires when a 1m close passes it
    by >0.5×ATR15 — riding breaks is ai-trader-auto's re-test machine.

SCOPE / TRACKING: BTC only, signals path only (no pending_orders,
no keeper — cannot stack with a ladder position: brain's dup gate).
Tags: 'ai-trader-chop+' (LONG) / 'ai-trader-chop-' (SHORT) — own
cohort: WHERE signal LIKE 'ai-trader-chop%'.

GATES: spike_state must be NONE (the in-between — an active leg is
the ladder's territory) · ≥2 taps in the 24h lookback (established)
· box ≥0.4% (the TP must be worth the trip) · rejection-confirmed
(close pulled ≥0.08% back off the level while still within the
arrival window) · zone-claim guard (skip the level if any armed
ladder rung sits within 0.5% of it) · open-position + recent-trade
+ cooldown guards.

Usage: runs as a FAST signal via the registry; `python3
signals/ai_trader_chop.py` prints the live levels + decision.
"""
import os
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from paths import HERMES_DATA

TOKEN = 'BTC'
LOOKBACK_1M = 1440              # 24h of 1m bars: taps + break window
SWING_BARS_5M, SWING_BARS_15M = 300, 300
MIN_TAPS = 2                    # "established" — the taps before the break
BREAK_ATR_MULT = 0.5            # a 1m close beyond by >0.5×ATR15 = the
                                 # break happened → retire (auto's business)
MAX_LEVEL_PCT = 2.5             # only levels within ±2.5% of price
ROUND_GRID = 500                # 50,000 / 49,500-class psychological lines
TOUCH_TOL_PCT = 0.10            # tap tolerance: a tap is a ZONE touch, not a tick.
                                # Calibration evidence (2026-12-08 live diagnosis,
                                # 16 samples across the cascade): 10/16 died at
                                # no-levels with the old ±0.05% — at 50k that is
                                # ±25pts, so re-taps of the exact swing price
                                # almost never registered.
EPS_ATR = 0.30                  # arrival window = max(0.15%, 0.30×ATR15%)
EPS_PCT_MIN = 0.15              # arrival-window floor — stays ≥ the tap band
                                # (a level you can tap but never arrive at
                                # would be incoherent).
BOUNCE_PCT = 0.08               # rejection-confirmed: close pulled back
MIN_TP_PCT = 0.4                # the opposite level must be ≥0.4% away
ZONE_CLAIM_PCT = 0.5            # a ladder rung within 0.5% = zone taken
COOLDOWN_HOURS = 0.5

SIGNAL_TYPE_LONG = 'ai-trader-chop+'
SIGNAL_TYPE_SHORT = 'ai-trader-chop-'
SOURCE_LONG = 'ai-trader-chop+'
SOURCE_SHORT = 'ai-trader-chop-'


def _log(msg):
    print(f"[ai-trader-chop] {msg}", flush=True)


# ── pure core (driven by analysis/test_ai_trader_chop.py) ──────────────────

def _bucket_key(level, price):
    return int(round(level / max(price * 0.0005, 1.0)))


def _established_levels(rows_1m, swing_lows, swing_highs, price, atr15):
    """(support, resistance) — the nearest established, un-broken level
    each side. Candidates: 5m/15m zigzag swings (house engine) + the
    round grid; established = ≥2 wick-taps in the lookback; retired =
    any 1m close beyond the level by >0.5×ATR15 (the break → ai-trader-auto)."""
    tol = price * TOUCH_TOL_PCT / 100.0
    brk = atr15 * BREAK_ATR_MULT
    cands = {}
    for L in list(swing_lows) + list(swing_highs) + \
            [k * ROUND_GRID for k in range(int(price // ROUND_GRID) - 5,
                                            int(price // ROUND_GRID) + 6)]:
        if not L or abs(L - price) / price * 100 > MAX_LEVEL_PCT:
            continue
        cands.setdefault(_bucket_key(L, price), L)
    sup, res = None, None
    for L in cands.values():
        taps = sum(1 for _ts, h, lo, _c in rows_1m
                   if lo <= L + tol and h >= L - tol)
        if taps < MIN_TAPS:
            continue
        below = L < price
        broken = any((_c < L - brk) if below else (_c > L + brk)
                     for _ts, _h, _l, _c in rows_1m)
        if broken:
            continue
        if below and (sup is None or L > sup):
            sup = L
        elif not below and (res is None or L < res):
            res = L
    return sup, res


def evaluate(rows_1m, swing_lows, swing_highs, price, atr15,
             spike_active, armed_rungs):
    """The decision. Returns {'direction', 'level', 'tp', 'dist_pct',
    'box_pct', 'taps', 'confidence'} or None. Pure — no IO, no clock."""
    if spike_active or not rows_1m or not atr15 or not price:
        return None                              # an active leg = auto's turf
    sup, res = _established_levels(rows_1m, swing_lows, swing_highs,
                                   price, atr15)
    if sup is None or res is None:
        return None                              # no box to ride
    box_pct = (res - sup) / price * 100.0
    eps = max(EPS_PCT_MIN, EPS_ATR * (atr15 / price * 100.0))
    tol = price * TOUCH_TOL_PCT / 100.0

    def _zone_taken(level):                      # the ladder claimed this line
        return any(abs(rung - level) / price * 100.0 <= ZONE_CLAIM_PCT
                   for rung in armed_rungs)

    tail5 = rows_1m[-5:]

    def _arrived_rejected(level, direction):
        dist = ((price - level) if direction == 'LONG' else (level - price))
        dist_pct = dist / price * 100.0
        if dist_pct > eps or dist < 0:
            return None
        lows = [r[2] for r in tail5]
        highs = [r[1] for r in tail5]
        if direction == 'LONG':
            touch = min(lows)
            if not (touch <= level + tol and touch >= level - atr15 * BREAK_ATR_MULT):
                return None                      # the touch never reached, or crashed through
            if (price - touch) / price * 100.0 < BOUNCE_PCT:
                return None                      # no rejection yet = the wick-in case
            tp_pct = (res - price) / price * 100.0
        else:
            touch = max(highs)
            if not (touch >= level - tol and touch <= level + atr15 * BREAK_ATR_MULT):
                return None
            if (touch - price) / price * 100.0 < BOUNCE_PCT:
                return None
            tp_pct = (price - sup) / price * 100.0
        if tp_pct < MIN_TP_PCT:
            return None                          # the opposite level too thin to pay
        if _zone_taken(level):
            return None                          # an armed rung owns this line
        taps = sum(1 for _ts, h, lo, _c in rows_1m
                   if lo <= level + tol and h >= level - tol)
        conf = min(55 + min(taps, 5) * 2 + (5 if box_pct >= 1.5 else 0), 85)
        return {'direction': direction, 'level': round(level, 1),
                'tp': round(res if direction == 'LONG' else sup, 1),
                'dist_pct': round(dist_pct, 3), 'box_pct': round(box_pct, 3),
                'tp_pct': round(tp_pct, 3), 'taps': taps, 'confidence': conf}

    hit = _arrived_rejected(sup, 'LONG') or _arrived_rejected(res, 'SHORT')
    return hit


# ── IO wrapper (the FAST-signal entry) ───────────────────────────────────────

def _armed_rungs():
    """Unfired BTC rung triggers (the zone-claim guard + no keeper import)."""
    import json
    try:
        with open(os.path.join(HERMES_DATA, 'pending_orders.json')) as f:
            cfg = json.load(f)
        with open(os.path.join(HERMES_DATA, 'pending_orders_state.json')) as f:
            st = json.load(f)
        return [float(o['trigger_price']) for o in cfg.get('orders', [])
                if o.get('coin') == 'BTC' and o.get('trigger_price')
                and (st.get(o.get('id')) or {}).get('status')
                not in ('fired', 'error', 'rejected')]
    except Exception:
        return []


def _live_decision():
    """Fetch the live inputs and run the pure core — shared by emit + __main__."""
    import structure_analysis as SA
    from spike_state import spike_state
    rows_1m = SA.load_candles(TOKEN, '1m', LOOKBACK_1M)
    rows_5m = SA.load_candles(TOKEN, '5m', SWING_BARS_5M)
    rows_15m = SA.load_candles(TOKEN, '15m', SWING_BARS_15M)
    atr15 = SA.atr(rows_15m)
    price = rows_1m[-1][3] if rows_1m else None
    lows, highs = [], []
    for rows in (rows_5m, rows_15m):
        if len(rows) > 30:
            th = SA.atr(rows) * SA.ZIGZAG_ATR_MULT
            for typ, _idx, p in SA.zigzag(rows, th):
                (lows if typ == 'L' else highs).append(p)
    d, why = spike_state(TOKEN)
    sig = evaluate(rows_1m, lows, highs, price, atr15,
                   d is not None, _armed_rungs())
    return sig, price, d, why, len(rows_1m)


def _emit(direction, prices_dict=None):
    from signal_schema import add_signal, price_age_minutes, get_cooldown, set_cooldown
    from position_manager import get_open_positions
    from signals.fast_momentum import recent_trade_exists, MIN_TRADE_INTERVAL_MINUTES
    import hermes_constants as hc

    if direction == 'LONG':
        stype, src = SIGNAL_TYPE_LONG, SOURCE_LONG
        off = not getattr(hc, 'AI_TRADER_CHOP_PLUS_ENABLED', False)
    else:
        stype, src = SIGNAL_TYPE_SHORT, SOURCE_SHORT
        off = not getattr(hc, 'AI_TRADER_CHOP_MINUS_ENABLED', False)
    if off:
        return 0
    if prices_dict and not (prices_dict.get(TOKEN) or {}).get('price'):
        return 0
    if price_age_minutes(TOKEN) > 10:
        return 0
    if TOKEN.upper() in {p['token']: p['direction'] for p in get_open_positions()}:
        return 0                                  # a BTC position (any) = brain's dup gate anyway
    if recent_trade_exists(TOKEN, MIN_TRADE_INTERVAL_MINUTES):
        return 0
    if get_cooldown(TOKEN, direction=direction):
        return 0
    sig, price, spike, why, _n = _live_decision()
    if not sig or sig['direction'] != direction:
        return 0
    tag = '[SHADOW]' if getattr(hc, 'AI_TRADER_CHOP_SHADOW', False) else '[LIVE]'
    _log(f"  {tag} {direction} chop-bounce @ {sig['level']} tp {sig['tp']} "
         f"({sig['dist_pct']}% in, {sig['tp_pct']}% to TP, {sig['taps']} taps, "
         f"box {sig['box_pct']}%) conf={sig['confidence']}% price={price} [{src}]")
    if getattr(hc, 'AI_TRADER_CHOP_SHADOW', False):
        return 1
    try:
        sid = add_signal(token=TOKEN, direction=direction, signal_type=stype,
                         source=src, confidence=sig['confidence'],
                         value=sig['level'], price=price,
                         exchange='hyperliquid', timeframe='15m')
        if sid:
            set_cooldown(TOKEN, direction, hours=COOLDOWN_HOURS)
            return 1
    except Exception as e:
        _log(f"  add_signal error {TOKEN} {direction}: {e}")
    return 0


def scan_ai_trader_chop_long_signals(prices_dict=None) -> int:
    return _emit('LONG', prices_dict)


def scan_ai_trader_chop_short_signals(prices_dict=None) -> int:
    return _emit('SHORT', prices_dict)


def run(prices_dict=None) -> int:
    """Both directions under one registry entry (keeps one flag pair)."""
    return _emit('LONG', prices_dict) + _emit('SHORT', prices_dict)


if __name__ == '__main__':
    sig, price, spike, why, n = _live_decision()
    print(f"{TOKEN} price={price} 1m_bars={n} spike={spike} ({why})")
    print("live decision:", "NONE" if not sig else sig)
