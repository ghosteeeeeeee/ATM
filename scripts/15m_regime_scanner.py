#!/usr/bin/env python3
"""
5m Regime Scanner
Reads 5m closed candles from local candles.db (primary), falls back to Binance.
Uses is_closed=1 to exclude the current developing candle from slope calculation.
Adds regime bias to signal weight calculation (faster response than 15m).
"""
import requests
import json
import os
import sys
import time
import sqlite3
import psycopg2
from datetime import datetime
sys.path.insert(0, '/root/.hermes/scripts')
from _secrets import BRAIN_DB_DICT

from paths import *
from hermes_log import log
# FIX 2026-10-04 (bug hunter): MOMENTUM_STATE_TREND_THRESHOLD used in main() but was only
# imported inside determine_regime() — function-local imports don't leak. Caused NameError
# every run: "SQLite momentum_cache write error: name 'MOMENTUM_STATE_TREND_THRESHOLD' is
# not defined" — SQLite momentum_cache froze at 14:00 data (BTC chop gate reads stale velocity).
# Also constantize write_to_brain_cache trend threshold (was hardcoded 0.05 after fix 2).
from hermes_constants import (
    MOMENTUM_STATE_TREND_THRESHOLD,
    REGIME_SCANNER_TREND_THRESHOLD,
)
INFO_URL = "https://api.hyperliquid.xyz/info"
OUTPUT_FILE = "/var/www/hermes/data/regime_5m.json"
LOG_FILE = "/root/.hermes/logs/15m_regime.log"
BRAIN_DB = BRAIN_DB_DICT
CANDLE_TF = "5m"
CANDLE_TABLE = "candles_5m"
STALE_THRESHOLD_SECS = 1020  # 17 min — if latest closed candle is older, use Binance
                              # Scanner runs at :00/:15/:30/:45, price_collector closes
                              # 5m window at :07/:37. At scan time, the last closed candle
                              # is from the PREVIOUS 5m window (~15min old). Add 2min buffer
                              # for processing delays. 1020s = 17min.

def fetch_candles_from_db(token, limit=16):
    """Read closed 15m candles from candles.db. Returns list of dicts or None if stale/missing."""
    try:
        conn = sqlite3.connect(CANDLES_DB)
        cur = conn.cursor()
        cur.execute(f"""
            SELECT ts, open, high, low, close, volume
            FROM {CANDLE_TABLE}
            WHERE token = ? AND is_closed = 1
            ORDER BY ts DESC
            LIMIT ?
        """, (token.upper(), limit))
        rows = cur.fetchall()
        conn.close()

        if not rows:
            return None

        # Check if data is stale (latest closed candle too old)
        latest_ts = rows[0][0]
        age = time.time() - latest_ts
        if age > STALE_THRESHOLD_SECS:
            log(f"  {token}: candles.db stale ({age:.0f}s old) — falling back to Binance")
            return None

        # Reverse to chronological order for slope calculation
        candles = []
        for r in reversed(rows):
            candles.append({
                'time': r[0],
                'open': float(r[1]),
                'high': float(r[2]),
                'low': float(r[3]),
                'close': float(r[4]),
                'volume': float(r[5])
            })
        return candles
    except Exception as e:
        log(f"  {token}: candles.db error ({e}) — falling back to Binance")
        return None

def fetch_candles_from_binance(token, limit=16):
    """Fetch 15m candles from Binance as fallback. Always drops developing candle."""
    try:
        symbol = f"{token}USDT"
        url = f"https://api.binance.com/api/v3/klines?symbol={symbol}&interval=5m&limit={limit + 1}"
        r = requests.get(url, timeout=10)
        if r.ok:
            data = r.json()
            # Drop the current developing candle (last entry) — not closed yet
            data = data[:-1]
            candles = []
            for c in data:
                candles.append({
                    'time': c[0] / 1000,
                    'open': float(c[1]),
                    'high': float(c[2]),
                    'low': float(c[3]),
                    'close': float(c[4]),
                    'volume': float(c[5])
                })
            return candles
    except Exception as e:
        log(f"  {token}: Binance error: {e}")
    return None

def fetch_candles(token, limit=16):
    """
    Fetch candles: candles.db primary (closed only), Binance fallback.
    Always excludes the developing candle from slope calculation.
    """
    # Try local DB first
    candles = fetch_candles_from_db(token, limit)
    if candles:
        return candles
    # Fallback to Binance
    return fetch_candles_from_binance(token, limit)

def calculate_slope(candles):
    """Calculate linear regression slope of close prices"""
    if not candles or len(candles) < 3:
        return None, 0

    closes = [c['close'] for c in candles]
    n = len(closes)

    x = list(range(n))
    x_mean = (n - 1) / 2
    y_mean = sum(closes) / n

    numerator = sum((x[i] - x_mean) * (closes[i] - y_mean) for i in range(n))
    denominator = sum((x[i] - x_mean) ** 2 for i in range(n))

    if denominator == 0:
        return 0, 0

    slope = numerator / denominator
    slope_pct = (slope / y_mean) * 100  # Normalize as percentage per candle

    return slope, slope_pct

def calculate_r2(candles, slope):
    """Calculate R-squared for confidence"""
    if not candles or len(candles) < 3:
        return 0

    closes = [c['close'] for c in candles]
    n = len(closes)
    y_mean = sum(closes) / n

    x = list(range(n))
    x_mean = (n - 1) / 2

    y_pred = [y_mean + slope * (x[i] - x_mean) for i in range(n)]

    ss_res = sum((closes[i] - y_pred[i]) ** 2 for i in range(n))
    ss_tot = sum((closes[i] - y_mean) ** 2 for i in range(n))

    if ss_tot == 0:
        return 0

    r2 = 1 - (ss_res / ss_tot)
    return max(0, r2)

def determine_regime(slope_pct, r2):
    """Determine regime based on slope and confidence.
    Symmetric thresholds — asset-agnostic.
    FIX 2026-10-03: lowered from 0.35 to 0.05 — 5m candles rarely exceed 0.35%/candle
    (max observed 0.122%). 0.05% per 5m candle = 0.6%/hour, reachable in trending markets.
    Thresholds now in hermes_constants.py.
    """
    from hermes_constants import (
        REGIME_SCANNER_TREND_THRESHOLD, REGIME_SCANNER_NEUTRAL_THRESHOLD,
        REGIME_SCANNER_R2_TREND, REGIME_SCANNER_R2_WEAK,
    )
    if slope_pct > REGIME_SCANNER_TREND_THRESHOLD and r2 > REGIME_SCANNER_R2_TREND:
        return "LONG_BIAS", min(95, 50 + r2 * 45 + slope_pct * 20)
    elif slope_pct < -REGIME_SCANNER_TREND_THRESHOLD and r2 > REGIME_SCANNER_R2_TREND:
        return "SHORT_BIAS", min(95, 50 + r2 * 45 + abs(slope_pct) * 20)
    elif abs(slope_pct) < REGIME_SCANNER_NEUTRAL_THRESHOLD:
        return "NEUTRAL", min(70, 50 + (1 - abs(slope_pct)/REGIME_SCANNER_NEUTRAL_THRESHOLD) * 20)
    elif slope_pct > 0 and r2 > REGIME_SCANNER_R2_WEAK:
        return "LONG_BIAS", 45 + r2 * 20
    elif slope_pct < 0 and r2 > REGIME_SCANNER_R2_WEAK:
        return "SHORT_BIAS", 45 + r2 * 20
    else:
        return "NEUTRAL", 40 + r2 * 15

def get_tokens_to_scan():
    """Get tokens from open trades, recent signals, and focus list"""
    tokens = set()

    # Get from open trades
    try:
        conn = psycopg2.connect(**BRAIN_DB_DICT)
        cur = conn.cursor()
        cur.execute("SELECT DISTINCT token FROM trades WHERE status = 'open'")
        for row in cur.fetchall():
            if row[0]:
                tokens.add(row[0])
        conn.close()
    except Exception as e:
        log(f"DB error: {e}")

    # Get from signal files
    for fname in ["/var/www/html/signals.json", "/root/.hermes/data/signals.json"]:
        try:
            with open(fname) as f:
                data = json.load(f)
                if isinstance(data, list):
                    for sig in data:
                        if 'token' in sig:
                            tokens.add(sig['token'])
                        elif 'symbol' in sig:
                            tokens.add(sig['symbol'].replace('USDT', ''))
        except:
            pass

    focus_tokens = [
        'SOL', 'BTC', 'ETH', 'WIF', 'PEPE', 'VIRTUAL', 'FARTCOIN', 'MELANIA', 'POPCAT', 'GOAT',
        'AXS', 'TRB', 'SKY', 'VVV', 'ZORA', 'SAGA', 'GMX', 'ALGO', 'IOTA', 'TRX',
        'HYPE', 'WCT', 'BONK', 'FWOG', 'CHILL', 'MUMU', 'PNUT', 'AERO',
        'AEVO', 'ALT', 'APT', 'ARB', 'ATOM', 'AVAX', 'BLUR', 'BNB', 'CRV', 'DOGE',
        'FIL', 'FTM', 'GRT', 'ICP', 'INJ', 'LDO', 'LINK', 'LTC', 'MATIC', 'NEAR', 'OP',
        'ORDI', 'RENDER', 'RUNE', 'SAND', 'SEI', 'SHIB', 'SUI', 'TIA', 'TON', 'UNI',
        'XRP', 'NIL', 'MOVE', 'IMX', 'ASTER', 'SOPH', 'GALA', 'MEW', 'MON', 'BIGTIME',
    ]
    for t in focus_tokens:
        tokens.add(t)

    # Also pull from live signals SQLite DB
    for sig_db in [RUNTIME_DB,
                   '/root/.hermes/data/signals.db',
                   '/root/.hermes/data/signals_hermes.db']:
        try:
            sc = sqlite3.connect(sig_db)
            cu = sc.cursor()
            cu.execute("SELECT DISTINCT token FROM signals WHERE token NOT LIKE '@%' LIMIT 100")
            for row in cu.fetchall():
                if row[0]:
                    tokens.add(row[0])
            sc.close()
        except Exception:
            pass

    focus_set = set(focus_tokens)
    priority_tokens = list(focus_set) + [t for t in tokens if t not in focus_set]
    return priority_tokens

def scan_token(token):
    """Scan a single token and return regime data"""
    candles = fetch_candles(token, limit=16)
    if not candles:
        return None

    slope, slope_pct = calculate_slope(candles)
    if slope is None:
        return None

    r2 = calculate_r2(candles, slope)
    regime, confidence = determine_regime(slope_pct, r2)

    # Range-bound detection: low slope + low R² = choppy/ranging market
    is_ranging = abs(slope_pct) < 0.02 and r2 < 0.30

    # Use last closed candle for current_price (candles are already closed-only from DB)
    current_price = candles[-1]['close']
    start_price = candles[0]['open']
    total_change = ((current_price - start_price) / start_price) * 100

    return {
        'token': token,
        'regime': regime,
        'confidence': round(confidence, 1),
        'slope_pct': round(slope_pct, 3),
        'r2': round(r2, 3),
        'is_ranging': is_ranging,
        'current_price': current_price,
        'change_16_candles': round(total_change, 2),
        'candles': len(candles)
    }

def write_to_brain_cache(results):
    """Write per-token regime data to PostgreSQL momentum_cache (brain DB)"""
    if not results:
        return
    try:
        conn = psycopg2.connect(**BRAIN_DB)
        cur = conn.cursor()
        now = datetime.now()
        for token, r in results.items():
            regime = r.get('regime', 'NEUTRAL')
            slope_pct = r.get('slope_pct', 0)
            # brain_auditor #107 bugfix: `trend` was written here AND by
            # 4h_regime_scanner.py:289 into the same momentum_cache(token) row, with
            # DIFFERENT thresholds (0.05 here vs 0.10 there) on DIFFERENT timeframes.
            # Whichever scanner ran last won, and the 15m scanner runs ~96x/day so it
            # destroyed the 4h trend continuously. feature_recorder.get_token_intel
            # then stored the result as trades.entry_trend — a coin-flip between the
            # two timeframes. `trend` is now 4h-scanner-owned; this scanner no longer
            # writes it.
            cur.execute("""
                INSERT INTO momentum_cache (token, slope_15m, regime_15m, updated_at)
                VALUES (%s, %s, %s, %s)
                ON CONFLICT (token) DO UPDATE SET
                    slope_15m = EXCLUDED.slope_15m,
                    regime_15m = EXCLUDED.regime_15m,
                    updated_at = EXCLUDED.updated_at
            """, (token, slope_pct, regime, now))
        conn.commit()
        cur.close()
        conn.close()
        log(f"Brain momentum_cache: wrote {len(results)} tokens (5m)")
    except Exception as e:
        log(f"Brain momentum_cache write error: {e}")

def append_regime_history():
    """Append one multi-TF regime snapshot to data/regime_history.jsonl (15m cadence).

    ponytail: data collection only — no gate reads this yet. Unblocks the
    chop-protocol (TF-disagreement) gate counterfactual once ~7d accumulates.
    """
    try:
        from trade_watchdog import collect_btc_regime
        r = collect_btc_regime()
        row = {"ts": datetime.now().isoformat()}
        for k in ("btc_15m", "btc_4h", "continuum", "zscore_tier",
                  "velocity_state", "volatility", "trend_quality"):
            row[k] = r.get(k)
        with open(os.path.join(HERMES_DATA, "regime_history.jsonl"), "a") as f:
            f.write(json.dumps(row) + "\n")
        log(f"regime_history: appended {row['ts']}")
    except Exception as e:
        log(f"regime_history append error: {e}")

def main():
    log("=== 15m Regime Scanner Started ===")

    tokens = get_tokens_to_scan()
    log(f"Scanning {len(tokens)} tokens")

    results = {}
    for token in tokens:
        result = scan_token(token)
        if result:
            results[token] = result
            log(f"  {token}: {result['regime']} ({result['confidence']}%) - slope: {result['slope_pct']}%")

    long_count = sum(1 for r in results.values() if r['regime'] == "LONG_BIAS")
    short_count = sum(1 for r in results.values() if r['regime'] == "SHORT_BIAS")
    neutral_count = sum(1 for r in results.values() if r['regime'] == "NEUTRAL")

    aggregate = {
        'long_bias': long_count,
        'short_bias': short_count,
        'neutral': neutral_count,
        'overall': 'LONG_BIAS' if long_count > short_count + 2 else 'SHORT_BIAS' if short_count > long_count + 2 else 'NEUTRAL'
    }

    output = {
        'timestamp': datetime.now().isoformat(),
        'tokens_scanned': len(results),
        'aggregate': aggregate,
        'regimes': results
    }

    # Save to hermes data dir (signal_compactor reads this)
    with open(OUTPUT_FILE, "w") as f:
        json.dump(output, f, indent=2)
    log(f"Wrote {OUTPUT_FILE}")

    # Audit #419: append multi-TF regime snapshot history (data collection only).
    # trades.volatility_regime covers vol-at-entry, but nothing records BTC
    # 15m/4h/continuum state over time — the chop-protocol steer (TF-disagreement)
    # has never been measurable or backtestable. Reuses trade_watchdog's reader
    # so path knowledge stays in one place.
    append_regime_history()

    # Write per-token regime to PostgreSQL brain momentum_cache
    write_to_brain_cache(results)

    # Also update SQLite momentum_cache (signal_compactor reads from here)
    try:
        import sqlite3 as _sqlite3
        from paths import RUNTIME_DB
        _sconn = _sqlite3.connect(RUNTIME_DB, timeout=5)
        _sc = _sconn.cursor()
        _now = str(int(datetime.now().timestamp()))
        for token, r in results.items():
            slope = r.get('slope_pct', 0)
            regime = r.get('regime', 'NEUTRAL')
            _phase = regime
            _vel = slope
            _state = 'trending' if abs(slope) > MOMENTUM_STATE_TREND_THRESHOLD else 'ranging'
            _sc.execute("""
                INSERT INTO momentum_cache (token, velocity, phase, momentum_state, updated_at)
                VALUES (?, ?, ?, ?, ?)
                ON CONFLICT (token) DO UPDATE SET
                    velocity = excluded.velocity,
                    phase = excluded.phase,
                    momentum_state = excluded.momentum_state,
                    updated_at = excluded.updated_at
            """, (token, _vel, _phase, _state, _now))
        _sconn.commit()
        _sc.close()
        _sconn.close()
        log(f"SQLite momentum_cache: wrote {len(results)} tokens")
    except Exception as _e:
        log(f"SQLite momentum_cache write error: {_e}")

    log(f"Overall market bias: {aggregate['overall']} ({long_count}L/{short_count}S/{neutral_count}N)")
    print(json.dumps(output, indent=2))

if __name__ == "__main__":
    main()
