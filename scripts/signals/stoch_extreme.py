#!/usr/bin/env python3
"""
stoch_extreme.py — Stochastic %K extreme fade signal.

LONG  when %K(K_LENGTH, smoothing K_SMOOTH) spends DWELL consecutive closed
      candles below LONG_THRESHOLD (15)  — fires ONCE per episode, at bar == DWELL
SHORT when %K spends DWELL consecutive candles above SHORT_THRESHOLD (90)

Spec:    brain/2026-12-30_stoch-extreme-spec.md
Backtest: brain/backtests/2026-12-30_stoch-extreme/ (report.md + results.json)
"""

import os
import sqlite3
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'))
from signal_schema import add_signal, get_cooldown, price_age_minutes, set_cooldown
from paths import CANDLES_DB

from hermes_constants import (
    STOCH_EXTREME_ENABLED,
    STOCH_EXTREME_PLUS_ENABLED,
    STOCH_EXTREME_MINUS_ENABLED,
    STOCH_EXTREME_K_LENGTH,
    STOCH_EXTREME_K_SMOOTH,
    STOCH_EXTREME_LONG_THRESHOLD,
    STOCH_EXTREME_SHORT_THRESHOLD,
    STOCH_EXTREME_DWELL_BARS,
    STOCH_EXTREME_TIMEFRAME,
    STOCH_EXTREME_COOLDOWN_HOURS,
    STOCH_EXTREME_STALENESS_SEC,
    STOCH_EXTREME_CONF_BASE,
    STOCH_EXTREME_CONF_CAP,
    LONG_BLACKLIST,
    SHORT_BLACKLIST,
)

SIGNAL_TYPE_LONG = 'stoch_extreme_long'
SIGNAL_TYPE_SHORT = 'stoch_extreme_short'
SOURCE_LONG = 'stoch-extreme+'
SOURCE_SHORT = 'stoch-extreme-'

# candles needed: full K window + dwell run + smoothing margin
_LOOKBACK_PAD = 5


# ── Data ─────────────────────────────────────────────────────────────────────

def _get_candles(token, table, limit):
    """Oldest-first [(ts, high, low, close), ...]. Empty list on any error."""
    conn = None
    try:
        conn = sqlite3.connect(CANDLES_DB, timeout=10)
        cur = conn.cursor()
        cur.execute(f"""
            SELECT ts, high, low, close FROM (
                SELECT ts, high, low, close FROM {table}
                WHERE token = ? AND is_closed = 1
                ORDER BY ts DESC LIMIT ?
            ) sub ORDER BY ts ASC
        """, (token.upper(), limit))
        return cur.fetchall()
    except Exception:
        return []
    finally:
        if conn:
            conn.close()


def _get_tokens(table):
    conn = None
    try:
        conn = sqlite3.connect(CANDLES_DB, timeout=10)
        cur = conn.cursor()
        cur.execute(f'SELECT DISTINCT token FROM {table}')
        return [r[0] for r in cur.fetchall()]
    except Exception:
        return []
    finally:
        if conn:
            conn.close()


# ── Detection ────────────────────────────────────────────────────────────────

def _raw_k(candles, i, k_len):
    """Raw %K at bar i over the k_len window ending at i."""
    hh = -1e18
    ll = 1e18
    for j in range(i - k_len + 1, i + 1):
        h = candles[j][1]
        l = candles[j][2]
        if h > hh:
            hh = h
        if l < ll:
            ll = l
    rng = hh - ll
    if rng <= 0:
        return 50.0
    return 100.0 * (candles[i][3] - ll) / rng


def detect(candles):
    """Return (direction, k_value) when the last candle completes a dwell run
    exactly (fires once per episode), else None."""
    k_len = STOCH_EXTREME_K_LENGTH
    k_smooth = max(1, STOCH_EXTREME_K_SMOOTH)
    dwell = STOCH_EXTREME_DWELL_BARS
    need = dwell + k_smooth          # raw-K bars required (dwell + smoothing)
    if len(candles) < k_len + need - 1:
        return None

    # raw K for the last `need` bars (each over its own k_len window)
    first = len(candles) - need
    raws = [_raw_k(candles, i, k_len) for i in range(first, len(candles))]

    # SMA smooth (K_SMOOTH=1 -> raw)
    if k_smooth > 1:
        ks = []
        for t in range(k_smooth - 1, len(raws)):
            ks.append(sum(raws[t - k_smooth + 1:t + 1]) / k_smooth)
    else:
        ks = raws

    # ks[-1] is the last closed candle; run length from the end must be
    # exactly dwell (and the bar before the run must NOT be past threshold,
    # otherwise this episode already passed its dwell bar)
    long_th = STOCH_EXTREME_LONG_THRESHOLD
    short_th = STOCH_EXTREME_SHORT_THRESHOLD
    if ks[-1] < long_th:
        run = sum(1 for v in reversed(ks) if v < long_th)
        before = len(ks) - 1 - run
        if run == dwell and (before < 0 or ks[before] >= long_th):
            return 'LONG', ks[-1]
    elif ks[-1] > short_th:
        run = sum(1 for v in reversed(ks) if v > short_th)
        before = len(ks) - 1 - run
        if run == dwell and (before < 0 or ks[before] <= short_th):
            return 'SHORT', ks[-1]
    return None


# ── Scanner ──────────────────────────────────────────────────────────────────

def scan_signals():
    if not STOCH_EXTREME_ENABLED:
        return 0

    table = f'candles_{STOCH_EXTREME_TIMEFRAME}'
    limit = STOCH_EXTREME_K_LENGTH + STOCH_EXTREME_DWELL_BARS \
        + max(1, STOCH_EXTREME_K_SMOOTH) + _LOOKBACK_PAD
    added = 0

    for token in _get_tokens(table):
        # Layer 1: price freshness (live price, not candle)
        if price_age_minutes(token) > 10:
            continue

        candles = _get_candles(token, table, limit)
        if not candles:
            continue
        # candle staleness — must match the signal timeframe
        import time as _time
        if _time.time() - candles[-1][0] > STOCH_EXTREME_STALENESS_SEC:
            continue

        sig = detect(candles)
        if sig is None:
            continue
        direction, k_val = sig

        # Layer 1: per-direction kill-switch
        if direction == 'LONG' and not STOCH_EXTREME_PLUS_ENABLED:
            continue
        if direction == 'SHORT' and not STOCH_EXTREME_MINUS_ENABLED:
            continue

        # Layer 1: blacklists
        if direction == 'LONG' and token.upper() in LONG_BLACKLIST:
            continue
        if direction == 'SHORT' and token.upper() in SHORT_BLACKLIST:
            continue

        # Layer 1: cooldown
        if get_cooldown(token, direction=direction):
            continue

        # confidence: base + extension depth (points past the threshold),
        # capped at system ceiling
        th = STOCH_EXTREME_LONG_THRESHOLD if direction == 'LONG' \
            else STOCH_EXTREME_SHORT_THRESHOLD
        depth = (th - k_val) if direction == 'LONG' else (k_val - th)
        conf = int(min(STOCH_EXTREME_CONF_CAP,
                       STOCH_EXTREME_CONF_BASE + max(0.0, depth)))

        sig_type = SIGNAL_TYPE_LONG if direction == 'LONG' else SIGNAL_TYPE_SHORT
        source = SOURCE_LONG if direction == 'LONG' else SOURCE_SHORT

        sid = add_signal(
            token=token.upper(),
            direction=direction,
            signal_type=sig_type,
            source=source,
            confidence=conf,
            value=float(conf),
            price=candles[-1][3],
            exchange='hyperliquid',
            timeframe=STOCH_EXTREME_TIMEFRAME,
            z_score=None,
        )
        if sid:
            added += 1
            set_cooldown(token, direction, hours=STOCH_EXTREME_COOLDOWN_HOURS)
            print(f'  {direction:5s} {token.upper():8s} conf={conf} '
                  f'k={k_val:.1f} th={th} dwell={STOCH_EXTREME_DWELL_BARS} '
                  f'[{source}]')

    return added


def run():
    """Entry point for signals_runner (reads candles directly, no prices)."""
    return scan_signals()


if __name__ == '__main__':
    from signal_schema import init_db
    init_db()
    table = f'candles_{STOCH_EXTREME_TIMEFRAME}'
    tokens = _get_tokens(table)
    print(f'[stoch_extreme] testing detect() on {len(tokens)} tokens '
          f'(tf={STOCH_EXTREME_TIMEFRAME}, k={STOCH_EXTREME_K_LENGTH}, '
          f'dwell={STOCH_EXTREME_DWELL_BARS})...')
    hits = 0
    for tok in tokens:
        c = _get_candles(tok, table, STOCH_EXTREME_K_LENGTH * 2)
        if not c:
            continue
        sig = detect(c)
        if sig:
            hits += 1
            print(f'  {tok}: {sig[0]} k={sig[1]:.1f}')
    print(f'[stoch_extreme] detect hits on latest candle: {hits}')
