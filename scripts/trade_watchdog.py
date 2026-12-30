#!/usr/bin/env python3
"""
Trade Watchdog — Autonomous trade monitor and steer engine.
Runs every 30 minutes. Checks open trades against market conditions.
Produces steers: profit locks, regime alerts, stale trade flags, opportunity gaps.
Phase 1: Recommendation only. Phase 2: Auto-execution.

Usage:
    python3 scripts/trade_watchdog.py              # Full run (collect + analyze + output)
    python3 scripts/trade_watchdog.py --collect     # Collect data only
    python3 scripts/trade_watchdog.py --analyze     # Analyze collected data
    python3 scripts/trade_watchdog.py --dry-run     # Analyze but don't write outputs
"""

import sys
import os
import json
import time
import math
import subprocess
from datetime import datetime, timezone, timedelta
from pathlib import Path

# Add scripts dir to path
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from paths import *

# --- Configuration ---
STEER_OUTPUT = os.path.join(WWW_DATA, "watchdog.json")
ACTIONS_LOG = os.path.join(WWW_DATA, "watchdog_actions.json")
RECOMMEND_OUTPUT = os.path.join(HERMES_DATA, "watchdog_recommendations.json")
SCRIPTS_DIR = os.path.dirname(os.path.abspath(__file__))
DATA_DIR = HERMES_DATA
LOGS_DIR = HERMES_LOG_DIR

# Price alerts — levels in JSON config (CEO-editable, no code change needed).
# Fires once per crossing; re-arms when price returns past the rearm level.
PRICE_ALERT_CONFIG = os.path.join(HERMES_DATA, "watchdog_price_alerts.json")
PRICE_ALERT_STATE = os.path.join(HERMES_DATA, "watchdog_price_alerts_state.json")

# Pending (conditional) entries — internal stop-limit simulation. The watchdog
# monitors trigger_price each cycle; on cross it alerts (steer) AND executes
# via brain.py trade add (regular path, NO --manual → vacation pause still
# gates). One-shot: fires once, never re-arms. CEO-editable JSON.
PENDING_ORDERS_CONFIG = os.path.join(HERMES_DATA, "pending_orders.json")
PENDING_ORDERS_STATE = os.path.join(HERMES_DATA, "pending_orders_state.json")
# Execution context — set in main() before analyze_all. False in recommend mode
# or --dry-run: triggers still emit steers (visibility) but do NOT persist
# 'triggered' state, so the order stays armed for when autopilot can execute
# (bug_hunter: recommend/dry-run used to burn one-shot orders silently).
PENDING_ORDERS_CAN_PERSIST = True

# Thresholds
PROFIT_LOCK_BREAKEVEN_PCT = 2.0    # Move stop to breakeven at +2%
PROFIT_LOCK_TRAIL_PCT = 5.0        # Trail stop at +5%
PROFIT_LOCK_TRAIL_DISTANCE = 3.0   # Trail 3% below current price
STALE_TRADE_WARNING_HOURS = 4      # Warn after 4 hours
STALE_TRADE_CRITICAL_HOURS = 8     # Critical after 8 hours
CLUSTER_WINDOW_MINUTES = 30        # Trades within 30 min = cluster
MAX_SAME_COIN_TRADES = 2           # Max trades on same coin
MAX_SAME_DIRECTION = 3             # Max trades in same direction
MFE_GIVEBACK_URGENT_PCT = 5.0      # Gave back 5%+ of MFE = urgent
MFE_GIVEBACK_WARNING_PCT = 3.0     # Gave back 3%+ of MFE = warning
# brain_auditor #289: losing-streak self-diagnosis (steer-001). mfe_pct is in
# PERCENT units in PG (0.40 = 0.40%), matching the pm trail-activation band.
STEER_ARMED_MFE_PCT = 0.40         # >= this at exit = trade armed (trail band)
STEER_NEVER_ARMED_SHARE = 0.60     # majority of losses below arm = chop cohort
# brain_auditor #416 (idea from #414, never shipped): equity-floor breach steer.
# Monitoring only — keep/pause/kill-switch is T's decision, never auto-exec.
STEER_EQUITY_FLOOR_USD = 10.0      # goal-metric floor; breach = CEO escalation
# brain_auditor #417: direction split in arm-KPI detail — only shown when the
# LONG/SHORT mfe-reach gap is at least this wide (avoids noise on thin books).
STEER_ARM_DIR_SPREAD_PP = 10.0
# brain_auditor #418: low-reach cohort list in arm-KPI detail — names WHERE the
# arm gap lives (signal x direction) instead of only which side. Display-only,
# same steer, never auto-exec. Cohorts must be big enough to matter and bad
# enough to be chop-entry cells; list capped so the detail stays readable.
STEER_ARM_LOW_REACH_N = 8          # min trades in the cohort to list it
STEER_ARM_LOW_REACH_PCT = 55.0     # mfe-reach below this = low-reach cohort
STEER_ARM_LOW_REACH_MAX = 4        # max cohorts appended to the detail
# brain_auditor #420: 24h chop flag — the auto_1hr "unarmed >70%" tripwire
# folded out of LLM prose (recent_changes.log only; fired 7 straight hours
# 01:50-07:50Z 2026-12-23 with no steer) into the deterministic watchdog.
# Unarmed = trailing_activated IS NOT TRUE (auto_1hr's exact definition).
# Display-only, never auto-exec; the arm/stall stack owns any fix.
STEER_CHOP_FLAG_PCT = 70.0         # 24h trailing-unarmed share above this = flag
STEER_CHOP_FLAG_MIN_N = 10         # min 24h closes to mean anything
# brain_auditor #424: fire-window entry census (carried creative #423). When
# the flag is firing, count trades OPENED since the fire started — the close-
# time flag undercounts the bleed because still-open entries aren't closes yet
# (2026-12-23: flag fired 13h, 8 entries still opened inside the window ->
# 37.5% WR -0.48, invisible to the close-time tripwire). State file tracks
# firing_since; display-only, never auto-exec.
STEER_CHOP_FLAG_STATE = os.path.join(HERMES_DATA, "chop_flag_state.json")

# Mode: "recommend" or "autopilot"
# Auto-switches after DEPLOY_TIME + AUTOPILOT_DELAY_HOURS
AUTOPILOT_DELAY_HOURS = 48
DEPLOY_TIME_FILE = os.path.join(HERMES_DATA, "watchdog_deploy_time.json")

# ponytail: killed-signal steer filter (DRIFT-W1) — historical closes from
# disabled signals still emit false "losing streak" steers. Map trade signal
# names → live hermes_constants flags. Extend when new kills land.
_SIGNAL_FLAG_MAP = (
    ('trend-ride', 'TREND_RIDE_LONG_ENABLED'),
    ('trend_ride', 'TREND_RIDE_LONG_ENABLED'),
    ('mover+', 'MOVER_PLUS_ENABLED'),
    ('mover-', 'MOVER_MINUS_ENABLED'),
    ('mtf-regime-trend+', 'MTF_REGIME_TREND_PLUS_ENABLED'),
    ('mtf-regime-trend-', 'MTF_REGIME_TREND_MINUS_ENABLED'),
    ('mtf_regime_trend+', 'MTF_REGIME_TREND_PLUS_ENABLED'),
    ('mtf_regime_trend-', 'MTF_REGIME_TREND_MINUS_ENABLED'),
    ('accel-300+', 'ACCEL_300_PLUS_ENABLED'),
    ('accel-300-', 'ACCEL_300_MINUS_ENABLED'),
    ('accel_300+', 'ACCEL_300_PLUS_ENABLED'),
    ('accel_300-', 'ACCEL_300_MINUS_ENABLED'),
    ('wave-catcher', 'WAVE_CATCHER_ENABLED'),
    ('wave_catcher', 'WAVE_CATCHER_ENABLED'),
    ('coin-tracker-hot', 'COIN_TRACKER_HOT_ENABLED'),
    ('coin_tracker_hot', 'COIN_TRACKER_HOT_ENABLED'),
    ('vel-hermes', 'VEL_HERMES_ENABLED'),
    ('vel_hermes', 'VEL_HERMES_ENABLED'),
    ('pump-catcher', 'PUMP_CATCHER_ENABLED'),
    ('pump_catcher', 'PUMP_CATCHER_ENABLED'),
    ('pattern-wolf', 'PATTERN_WOLF_ENABLED'),
    ('pattern_wolf', 'PATTERN_WOLF_ENABLED'),
    # Killed Oct 2026 — kept in map so historical closes stop emitting steers
    ('doji-bottom-long', 'DOJI_BOTTOM_ENABLED'),
    ('volume-buildup+', 'VOLUME_BUILDUP_PLUS_ENABLED'),
    ('volume-breakout-long', 'VOLUME_BREAKOUT_PLUS_ENABLED'),
    ('volume-breakout-short', 'VOLUME_BREAKOUT_MINUS_ENABLED'),
    ('oversold-bounce', 'OVERSOLD_BOUNCE_ENABLED'),
    ('hmacd_mtf-+', 'HMACD_MTF_MINUS_ENABLED'),
    ('hmacd_mtf+', 'HMACD_MTF_PLUS_ENABLED'),
    ('hmacd_mtf-', 'HMACD_MTF_MINUS_ENABLED'),
    ('pump-chain-v5', 'PUMP_CHAIN_V5_ENABLED'),
    ('trend-purity', 'TREND_PURITY_ENABLED'),
    ('trend_purity', 'TREND_PURITY_ENABLED'),
)

# ponytail: non-signal markers that land in trades.signal but are NOT a signal
# family, so "consider disabling / is cold" steers on them are meaningless.
# guardian_orphan = hl-sync-guardian.py:1416 orphan paper-trade created when an
# Hyperliquid position has no DB record (micro-shorts, ~$0.01 each, 5 trades in
# 30d). Watchdog steer-001 kept misfiring on it (#365/#383/#385). Same class as
# the -hedge exclusion below. Extend here when another marker is found.
_NON_SIGNAL_MARKERS = frozenset({'guardian_orphan'})


def _is_actionable_signal(sig: str) -> bool:
    """False for killed-signal names, hedge twins, and non-signal markers.

    Hedge twins (#346) are insurance legs — they LOSE when their hedge_of parent
    wins (24h: parents +1.64, hedges -0.14), so pair-level PnL is the only
    valid reading of them.
    """
    if not sig:
        return False
    if _signal_is_disabled(sig):
        return False
    if sig.lower() in _NON_SIGNAL_MARKERS:
        return False
    if sig.endswith('-hedge'):
        return False
    return True


def _signal_is_disabled(sig: str) -> bool:
    """True when trade signal name maps to a False *_ENABLED flag in constants."""
    if not sig:
        return False
    s = sig.lower()
    try:
        import hermes_constants as hc
        for frag, flag in _SIGNAL_FLAG_MAP:
            if frag in s:
                if getattr(hc, flag, True) is False:
                    return True
        return False
    except Exception:
        return False
AUTO_EXECUTABLE_CATEGORIES = {"profit_lock", "pending_order"}  # Only these actions auto-execute


def get_watchdog_mode():
    """Determine current mode: recommend for first 48h, then autopilot.
    Env var WATCHDOG_MODE overrides (for emergency manual control).
    """
    # Env var override takes precedence
    env_mode = os.environ.get("WATCHDOG_MODE")
    if env_mode in ("recommend", "autopilot"):
        log(f"Mode override from env: {env_mode}")
        return env_mode, datetime.now(timezone.utc), 0

    now_utc = datetime.now(timezone.utc)

    # Check/create deploy time marker
    if os.path.exists(DEPLOY_TIME_FILE):
        try:
            with open(DEPLOY_TIME_FILE) as f:
                data = json.load(f)
            deploy_str = data.get("deploy_time")
            if deploy_str:
                deploy_time = datetime.fromisoformat(deploy_str.replace("Z", "+00:00"))
                elapsed = (now_utc - deploy_time).total_seconds() / 3600
                if elapsed >= AUTOPILOT_DELAY_HOURS:
                    return "autopilot", deploy_time, elapsed
                return "recommend", deploy_time, elapsed
        except Exception:
            pass

    # First run — record deploy time
    deploy_time = now_utc
    try:
        atomic_write_json(DEPLOY_TIME_FILE, {
            "deploy_time": deploy_time.isoformat(),
            "note": f"Autopilot engages after {AUTOPILOT_DELAY_HOURS}h"
        })
    except Exception:
        pass
    return "recommend", deploy_time, 0

# ============================================================
# HELPERS
# ============================================================

def default_serial(obj):
    """Handle Decimal, datetime, etc for JSON serialization."""
    from decimal import Decimal
    if isinstance(obj, Decimal):
        return float(obj)
    if isinstance(obj, datetime):
        return obj.isoformat()
    return str(obj)


now = datetime.now(timezone.utc)


def log(msg, level="INFO"):
    ts = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S")
    print(f"[{ts}] [{level}] {msg}")


def atomic_write_json(path, data):
    """Write JSON atomically — write to .tmp then rename."""
    tmp_path = path + ".tmp"
    with open(tmp_path, "w") as f:
        json.dump(data, f, indent=2, default=default_serial)
    os.rename(tmp_path, path)


# ============================================================
# DATA COLLECTION
# ============================================================

def get_db():
    """Get PostgreSQL connection via psql."""
    import psycopg2
    try:
        from _secrets import BRAIN_DB_DICT
        conn = psycopg2.connect(**BRAIN_DB_DICT)
        return conn
    except Exception as e:
        log(f"PostgreSQL connection failed: {e}", "ERROR")
        return None


def collect_open_trades():
    """Get all currently open trades from PostgreSQL."""
    conn = get_db()
    if not conn:
        return []

    try:
        cur = conn.cursor()
        # Get trades that are OPEN (no close_time or exit_price)
        cur.execute("""
            SELECT id, token, direction, entry_price, open_time,
                   amount_usdt, signal, _signal_metadata,
                   pnl_usdt, leverage, stop_loss, target,
                   regime, close_time, exit_price,
                   current_price, mfe_pct, mae_pct,
                   highest_price, lowest_price
            FROM trades
            WHERE close_time IS NULL
              AND (exit_price IS NULL OR exit_price = 0)
            ORDER BY open_time DESC
        """)
        rows = cur.fetchall()
        cols = [d[0] for d in cur.description]

        trades = []
        for row in rows:
            trade = dict(zip(cols, row))
            # Parse signal_metadata if JSON string
            if trade.get('_signal_metadata') and isinstance(trade['_signal_metadata'], str):
                try:
                    trade['_signal_metadata'] = json.loads(trade['_signal_metadata'])
                except:
                    pass
            # DRIFT-E: entry_rsi_14 column is late/wrong-TF — meta.rsi_14 is signal-time truth
            meta = trade.get('_signal_metadata')
            if isinstance(meta, dict):
                trade['meta_rsi'] = meta.get('rsi_14')
            # Normalize field names for consistency
            trade['coin'] = trade.get('token', '?')
            trade['entry_time'] = trade.get('open_time')
            trade['signal_name'] = trade.get('signal', '?')
            trade['take_profit'] = trade.get('target')
            trade['volatility_regime'] = trade.get('regime')
            trades.append(trade)

        # HL stack adds write one PG row per add with byte-identical
        # (coin, direction, entry_price) — ONE exchange position, not N.
        # Without this, every stack fires a false urgent "Over-exposed"
        # steer (17372/17375 BTC SHORT 48361.8, brain_auditor #365).
        # Ceiling: two genuinely separate fills at the exact same float
        # would merge — rare, and the undercount is the cheaper error.
        _seen, _deduped = set(), []
        for t in trades:
            _key = (t.get('coin'), (t.get('direction') or '').lower(), t.get('entry_price'))
            if _key not in _seen:
                _seen.add(_key)
                _deduped.append(t)
            else:
                # keep the OLDEST row of the stack (the leader) so stale/age
                # steers report true position age, not the latest add
                _i = next(i for i, x in enumerate(_deduped)
                          if (x.get('coin'), (x.get('direction') or '').lower(),
                              x.get('entry_price')) == _key)
                _old, _new = _deduped[_i].get('entry_time'), t.get('entry_time')
                if _old is None or (_new is not None and _new < _old):
                    _deduped[_i] = t
        trades = _deduped

        log(f"Found {len(trades)} open trades")
        return trades
    except Exception as e:
        log(f"Error collecting open trades: {e}", "ERROR")
        return []
    finally:
        conn.close()


def collect_recent_closed(limit=20):
    """Get last N closed trades."""
    conn = get_db()
    if not conn:
        return []

    try:
        cur = conn.cursor()
        cur.execute("""
            SELECT id, token, direction, entry_price, exit_price,
                   open_time, close_time, pnl_usdt, pnl_pct, signal,
                   _signal_metadata, regime,
                   amount_usdt, leverage, exit_reason, mfe_pct
            FROM trades
            WHERE close_time IS NOT NULL
              AND exit_price IS NOT NULL AND exit_price != 0
            ORDER BY close_time DESC, id DESC
            LIMIT %s
        """, (limit,))
        rows = cur.fetchall()
        cols = [d[0] for d in cur.description]

        trades = []
        for row in rows:
            trade = dict(zip(cols, row))
            if trade.get('_signal_metadata') and isinstance(trade['_signal_metadata'], str):
                try:
                    trade['_signal_metadata'] = json.loads(trade['_signal_metadata'])
                except:
                    pass
            meta = trade.get('_signal_metadata')
            if isinstance(meta, dict):
                trade['meta_rsi'] = meta.get('rsi_14')
            # Normalize
            trade['coin'] = trade.get('token', '?')
            trade['entry_time'] = trade.get('open_time')
            trade['exit_time'] = trade.get('close_time')
            trade['signal_name'] = trade.get('signal', '?')
            trade['volatility_regime'] = trade.get('regime')
            trades.append(trade)

        log(f"Collected {len(trades)} recent closed trades")
        return trades
    except Exception as e:
        log(f"Error collecting recent trades: {e}", "ERROR")
        return []
    finally:
        conn.close()


def _merge_intervals(ivs):
    """Merge overlapping (start, end) datetime intervals. Input not mutated."""
    if not ivs:
        return []
    items = sorted((s, e) for s, e in ivs if e > s)
    if not items:
        return []
    merged = [list(items[0])]
    for s, e in items[1:]:
        if s <= merged[-1][1]:
            merged[-1][1] = max(merged[-1][1], e)
        else:
            merged.append([s, e])
    return [(s, e) for s, e in merged]


def collect_exposure(hours=24):
    """Fraction of the last `hours` with >=1 position open (CEO exposure KPI).

    CEO must-have (session 2026-10-02 'can you use the watch (1)' + 2026-11-08
    youtube watch): "we're flying blind on how much time we're actually
    in-market". Zero-behaviour — reporting only.
    """
    conn = get_db()
    if conn is None:
        return None
    try:
        cur = conn.cursor()
        end = datetime.now(timezone.utc)
        start = end - timedelta(hours=hours)
        cur.execute("""
            SELECT open_time, COALESCE(close_time, %s)
            FROM trades
            WHERE open_time < %s
              AND COALESCE(close_time, %s) > %s
        """, (end, end, end, start))
        ivs = []
        for opened, closed in cur.fetchall():
            if opened is None or closed is None:
                continue
            if opened.tzinfo is None:
                opened = opened.replace(tzinfo=timezone.utc)
            if closed.tzinfo is None:
                closed = closed.replace(tzinfo=timezone.utc)
            if closed > opened:
                ivs.append((max(opened, start), min(closed, end)))
        if not ivs:
            return {"hours": hours, "in_market_pct": 0.0, "trades": 0}
        merged = _merge_intervals(ivs)
        covered = sum((e - s).total_seconds() for s, e in merged)
        pct = 100.0 * covered / (hours * 3600.0)
        return {"hours": hours, "in_market_pct": round(min(pct, 100.0), 1),
                "trades": len(ivs)}
    except Exception as e:
        log(f"Error collecting exposure: {e}", "ERROR")
        return None
    finally:
        conn.close()


def collect_btc_regime():
    """Read current BTC regime from multiple sources."""
    regime = {
        "btc_15m": None,
        "btc_4h": None,
        "continuum": None,
        "volatility": None
    }

    # BTC regime from regime_5m.json (scanner renamed output file)
    regime_15m_path = os.path.join(WWW_DATA, "regime_5m.json")
    if os.path.exists(regime_15m_path):
        try:
            with open(regime_15m_path) as f:
                data = json.load(f)
                agg = data.get("aggregate", {})
                regime["btc_15m"] = agg.get("overall", "unknown")
        except Exception:
            pass

    # BTC 4h regime from /var/www/html/regime_4h.json
    regime_4h_path = "/var/www/html/regime_4h.json"
    if os.path.exists(regime_4h_path):
        try:
            with open(regime_4h_path) as f:
                data = json.load(f)
                agg = data.get("aggregate", {})
                regime["btc_4h"] = agg.get("overall", "unknown")
        except Exception:
            pass

    # Continuum oscillator (main regime source — rich data)
    continuum_path = os.path.join(WWW_DATA, "continuum_data.json")
    if os.path.exists(continuum_path):
        try:
            with open(continuum_path) as f:
                data = json.load(f)
                current = data.get("current", {})
                regime["continuum"] = current.get("ema300_position", "unknown")
                regime["zscore_tier"] = current.get("zscore_tier", "unknown")
                regime["velocity_state"] = current.get("velocity_state", "unknown")
                regime["acceleration_state"] = current.get("acceleration_state", "unknown")
                regime["volume_regime"] = current.get("volume_regime", "unknown")
                regime["linreg_alignment"] = current.get("linreg_alignment", 0)
                regime["wyckoff_phase"] = current.get("wyckoff_phase", "unknown")
                regime["market_phase"] = current.get("market_phase", "unknown")
                regime["trend_quality"] = current.get("trend_quality", "unknown")
                # Volatility from volume_regime (no separate gate JSON)
                regime["volatility"] = current.get("volume_regime", "unknown")
        except Exception:
            pass

    # Override volatility with gate if available
    vol_path = os.path.join(HERMES_DATA, "volatility_gate_v2.json")
    if os.path.exists(vol_path):
        try:
            with open(vol_path) as f:
                data = json.load(f)
                regime["volatility"] = data.get("current_phase", "unknown")
        except Exception:
            pass

    log(f"BTC regime: 15m={regime['btc_15m']}, 4h={regime['btc_4h']}, "
        f"continuum={regime['continuum']}, vol={regime['volatility']}")
    return regime


def collect_coin_tracker():
    """Read coin tracker data for per-coin stats."""
    # Try JSON first
    ct_json_path = os.path.join(WWW_DATA, "coin_tracker_data.json")
    if os.path.exists(ct_json_path):
        try:
            with open(ct_json_path) as f:
                data = json.load(f)
                if isinstance(data, dict):
                    return data
                elif isinstance(data, list):
                    return {item.get("coin", item.get("symbol", "")): item for item in data}
        except Exception:
            pass

    # Fall back to SQLite
    ct_db_path = os.path.join(HERMES_DATA, "coin_tracker.db")
    if os.path.exists(ct_db_path):
        conn = None
        try:
            import sqlite3
            conn = sqlite3.connect(ct_db_path)
            conn.row_factory = sqlite3.Row
            cur = conn.cursor()
            # Get table names first
            cur.execute("SELECT name FROM sqlite_master WHERE type='table'")
            tables = [r[0] for r in cur.fetchall()]

            coins = {}
            for table in tables:
                # Validate table name to prevent injection
                if not table.isidentifier():
                    continue
                try:
                    cur.execute(f"SELECT * FROM [{table}] ORDER BY rowid DESC LIMIT 1")
                    row = cur.fetchone()
                    if row:
                        coins[table] = dict(row)
                except Exception:
                    pass
            if coins:
                log(f"Coin tracker: loaded {len(coins)} coins from SQLite")
            return coins
        except Exception as e:
            log(f"Error reading coin tracker DB: {e}", "WARN")
        finally:
            if conn:
                conn.close()

    return {}


def collect_pipeline_status():
    """Check if pipeline is running and when it last ran."""
    status = {
        "running": False,
        "last_run": None,
        "signals_enabled": True
    }

    # Check lock file
    lock_path = "/tmp/hermes-pipeline.lock"
    if os.path.exists(lock_path):
        try:
            lock_age = time.time() - os.path.getmtime(lock_path)
            status["running"] = lock_age < 300  # Running if lock < 5 min old
        except Exception:
            pass

    # Check last pipeline log entry
    log_path = os.path.join(LOGS_DIR, "pipeline.log")
    if os.path.exists(log_path):
        try:
            # flock never updates the lock file's mtime, so lock_age alone reads
            # constant-false once the lock file exists (mtime frozen 2026-10-18).
            # Log freshness is the real liveness signal — pipeline logs every cycle.
            if time.time() - os.path.getmtime(log_path) < 300:
                status["running"] = True
            result = subprocess.run(
                ["tail", "-1", log_path],
                capture_output=True, text=True, timeout=5
            )
            if result.stdout:
                status["last_run"] = result.stdout.strip()[:100]
        except Exception:
            pass

    return status


def collect_signal_performance():
    """Get per-signal performance from recent trades.

    Arm split (brain_auditor #428): mfe_pct >= STEER_ARMED_MFE_PCT — the SAME
    basis collect_arm_kpi uses. trailing_activated is an exit-reason flag
    (PG trigger ILIKE '%trail%', see profit_monster #162): it files
    trail_arm_timeout stall-cuts as ARMED (26/26 at 30d, 0 pm_armed_at) and
    misses armed-but-stopped trades — bb-squeeze+ 14d read 14T armed on the
    exit-reason basis vs 8T on the momentum basis. NULL mfe = unarmed.
    """
    conn = get_db()
    if not conn:
        return {}

    try:
        cur = conn.cursor()
        cur.execute("""
            SELECT signal,
                   COUNT(*) as total,
                   SUM(CASE WHEN pnl_usdt > 0 THEN 1 ELSE 0 END) as wins,
                   SUM(pnl_usdt) as total_pnl,
                   AVG(pnl_usdt) as avg_pnl,
                   COUNT(*) FILTER (WHERE mfe_pct >= %s) as armed_n,
                   COALESCE(SUM(pnl_usdt) FILTER (WHERE mfe_pct >= %s), 0)
                       as armed_pnl,
                   COUNT(*) FILTER (WHERE NOT COALESCE(mfe_pct >= %s, false))
                       as unarmed_n,
                   COALESCE(SUM(pnl_usdt)
                            FILTER (WHERE NOT COALESCE(mfe_pct >= %s, false)), 0)
                       as unarmed_pnl
            FROM trades
            WHERE close_time IS NOT NULL
              AND close_time > NOW() - INTERVAL '14 days'
            GROUP BY signal
            ORDER BY total_pnl DESC
        """, (STEER_ARMED_MFE_PCT,) * 4)
        rows = cur.fetchall()

        perf = {}
        for row in rows:
            (sig, total, wins, total_pnl, avg_pnl,
             armed_n, armed_pnl, unarmed_n, unarmed_pnl) = row
            if sig:
                perf[sig] = {
                    "total": total,
                    "wins": wins or 0,
                    "wr": round((wins / total * 100) if total > 0 else 0, 1),
                    "total_pnl": round(float(total_pnl or 0), 2),
                    "avg_pnl": round(float(avg_pnl or 0), 2),
                    "armed_n": int(armed_n or 0),
                    "armed_pnl": round(float(armed_pnl or 0), 2),
                    "unarmed_n": int(unarmed_n or 0),
                    "unarmed_pnl": round(float(unarmed_pnl or 0), 2),
                }

        log(f"Collected performance for {len(perf)} signals")
        return perf
    except Exception as e:
        log(f"Error collecting signal performance: {e}", "ERROR")
        return {}
    finally:
        conn.close()


def collect_arm_kpi(days=14):
    """Momentum-reach census + break-even rate (brain_auditor #415).

    Trail-or-nothing quantified: trades reaching the arm band (mfe_pct >=
    STEER_ARMED_MFE_PCT) win ~85.7% at 14d; stalls (below band) bleed —
    82T -8.06 at 14d. breakeven = |avg_stalled| / (|avg_stalled| +
    avg_reached) = the share of trades that must reach momentum for the book
    to break even AT CURRENT per-trade economics (composition held fixed —
    descriptive KPI, not a forecast). mfe_pct IS NOT NULL only; NULLs counted
    in the returned dict (n_mfe_null). Any failure returns None — never
    blocks the watchdog.
    """
    conn = get_db()
    if not conn:
        return None
    chop_24h = None  # defined before try so failure paths can still carry it
    try:
        cur = conn.cursor()
        # #420: 24h chop flag — auto_1hr's exact tripwire (trailing_activated
        # IS NOT TRUE = unarmed; mfe<0.40 basis reads 66.7% on the same
        # window and would never have fired the 7-hour streak). All closes,
        # winners and losers together. Runs FIRST: must survive even when the
        # 14d census below is degenerate or fails (bug_hunter #420 MEDIUM).
        try:
            cur.execute("""
                SELECT COUNT(*),
                       COUNT(*) FILTER (WHERE trailing_activated IS NOT TRUE),
                       COALESCE(SUM(pnl_usdt)
                                FILTER (WHERE trailing_activated IS NOT TRUE), 0),
                       COALESCE(SUM(pnl_usdt)
                                FILTER (WHERE trailing_activated IS TRUE), 0)
                FROM trades
                WHERE status = 'closed'
                  AND close_time > NOW() - INTERVAL '24 hours'
            """)
            n24, un24, gross_un, gross_ar = cur.fetchone()
            n24, un24 = int(n24 or 0), int(un24 or 0)
            pct24 = (100.0 * un24 / n24) if n24 else None
            if n24 >= STEER_CHOP_FLAG_MIN_N:
                chop_24h = {"n": n24, "unarmed": un24,
                            "unarmed_pct": pct24,  # raw; render rounds
                            "gross_unarmed": round(float(gross_un or 0), 2),
                            "gross_armed": round(float(gross_ar or 0), 2)}
            # #424 fire-window entry census: track when the flag started
            # firing and count entries opened since. Runs whenever the chop
            # query succeeded (not only when the flag is set) so a quiet 24h
            # clears a stale window instead of spanning the gap
            # (bug_hunter #424 LOW-1). Display-only: never fails the KPI.
            try:
                firing = bool(pct24 is not None
                              and n24 >= STEER_CHOP_FLAG_MIN_N
                              and pct24 > STEER_CHOP_FLAG_PCT)
                state = {}
                if os.path.exists(STEER_CHOP_FLAG_STATE):
                    try:
                        with open(STEER_CHOP_FLAG_STATE) as fh:
                            state = json.load(fh) or {}
                    except (json.JSONDecodeError, OSError, ValueError):
                        state = {}  # corrupt file self-heals on the persist
                        log(f"chop-flag state unreadable, resetting: "
                            f"{STEER_CHOP_FLAG_STATE}", "WARN")
                since = state.get("firing_since") if isinstance(
                    state, dict) else None
                if since:  # never let a tampered value reach SQL
                    try:
                        datetime.strptime(since, "%Y-%m-%d %H:%M:%S")
                    except (TypeError, ValueError):
                        log(f"chop-flag firing_since invalid ({since!r}), "
                            f"restamping", "WARN")
                        since = None
                if firing and not since:
                    # UTC wall-clock, no offset — PG timestamp-without-tz
                    # column stores UTC and parses this form unambiguously
                    since = datetime.now(timezone.utc).strftime(
                        "%Y-%m-%d %H:%M:%S")
                elif not firing:
                    since = None
                if firing and since and chop_24h is not None:
                    try:
                        cur.execute("""
                            SELECT COUNT(*),
                                   COUNT(*) FILTER (WHERE status='closed'),
                                   COUNT(*) FILTER (WHERE status='closed'
                                              AND trailing_activated IS TRUE),
                                   COALESCE(SUM(pnl_usdt)
                                    FILTER (WHERE status='closed'), 0)
                            FROM trades WHERE open_time > %s
                        """, (since,))
                        en, ec, ea, ep = cur.fetchone()
                        chop_24h["fire_window"] = {
                            "since": since, "opened": int(en or 0),
                            "closed": int(ec or 0), "armed": int(ea or 0),
                            "net": round(float(ep or 0), 2)}
                    except Exception as e:
                        # a failed SELECT aborts the pg transaction — roll
                        # back or the 14d census below dies too
                        # (bug_hunter #424 MEDIUM-2)
                        try:
                            conn.rollback()
                        except Exception:
                            pass
                        log(f"chop-flag fire-window census skipped: {e}",
                            "WARN")
                atomic_write_json(STEER_CHOP_FLAG_STATE, {
                    "firing_since": since,
                    "updated": datetime.now(timezone.utc).isoformat()})
            except Exception as e:
                log(f"chop-flag fire-window state skipped: {e}", "WARN")
        except Exception:
            chop_24h = None  # display-only; never fail the KPI
        cur.execute("""
            SELECT COUNT(*) FILTER (WHERE mfe_pct >= %s),
                   COUNT(*) FILTER (WHERE mfe_pct < %s),
                   COALESCE(SUM(pnl_usdt) FILTER (WHERE mfe_pct >= %s), 0),
                   COALESCE(SUM(pnl_usdt) FILTER (WHERE mfe_pct < %s), 0),
                   COALESCE(AVG(pnl_usdt) FILTER (WHERE mfe_pct >= %s), 0),
                   COALESCE(AVG(pnl_usdt) FILTER (WHERE mfe_pct < %s), 0),
                   COUNT(*) FILTER (WHERE mfe_pct IS NULL)
            FROM trades
            WHERE status = 'closed'
              AND close_time > NOW() - make_interval(days => %s)
        """, (STEER_ARMED_MFE_PCT,) * 6 + (days,))
        n_r, n_s, net_r, net_s, avg_r, avg_s, n_null = cur.fetchone()
        n_r, n_s, n_null = int(n_r or 0), int(n_s or 0), int(n_null or 0)
        avg_r, avg_s = float(avg_r or 0), float(avg_s or 0)
        total = n_r + n_s
        if total == 0 or avg_r <= 0 or avg_s >= 0:
            # nothing to say on the 14d KPI — but carry the #420 chop flag
            # if it collected (analyze_arm_kpi is silent on a partial dict)
            return {"chop_24h": chop_24h} if chop_24h else None
        breakeven = abs(avg_s) / (abs(avg_s) + avg_r)
        actual = n_r / total
        # #417 direction split — which side drives the reach gap
        by_dir = {}
        try:
            cur.execute("""
                SELECT direction,
                       COUNT(*) FILTER (WHERE mfe_pct >= %s),
                       COUNT(*) FILTER (WHERE mfe_pct IS NOT NULL),
                       ROUND(100.0 * COUNT(*) FILTER (WHERE mfe_pct >= %s)
                             / NULLIF(COUNT(*) FILTER (WHERE mfe_pct IS NOT NULL), 0), 1)
                FROM trades
                WHERE status = 'closed'
                  AND close_time > NOW() - make_interval(days => %s)
                GROUP BY direction
            """, (STEER_ARMED_MFE_PCT, STEER_ARMED_MFE_PCT, days))
            for d, dr, dn, dp in cur.fetchall():
                if dn and int(dn) > 0:
                    by_dir[d] = {"reached": int(dr or 0), "n": int(dn),
                                 "reach_pct": float(dp or 0)}
        except Exception:
            by_dir = {}  # split is display-only; never fail the KPI
        # #418: which signal x direction cells actually drive the reach gap
        low_reach = []
        try:
            cur.execute("""
                SELECT signal, direction,
                       COUNT(*) AS n,
                       ROUND(100.0 * COUNT(*) FILTER (WHERE mfe_pct >= %s)
                             / NULLIF(COUNT(*) FILTER (WHERE mfe_pct IS NOT NULL), 0), 1),
                       ROUND(COALESCE(SUM(pnl_usdt), 0), 2)
                FROM trades
                WHERE status = 'closed'
                  AND close_time > NOW() - make_interval(days => %s)
                  AND mfe_pct IS NOT NULL
                  AND signal IS NOT NULL
                  AND direction IS NOT NULL
                GROUP BY signal, direction
                HAVING COUNT(*) >= %s
                   AND 100.0 * COUNT(*) FILTER (WHERE mfe_pct >= %s)
                       / NULLIF(COUNT(*) FILTER (WHERE mfe_pct IS NOT NULL), 0) < %s
                ORDER BY 5 ASC, 3 DESC, 4 ASC
                LIMIT %s
            """, (STEER_ARMED_MFE_PCT, days, STEER_ARM_LOW_REACH_N,
                  STEER_ARMED_MFE_PCT, STEER_ARM_LOW_REACH_PCT,
                  STEER_ARM_LOW_REACH_MAX))
            for sig, d, n, rp, pnl in cur.fetchall():
                low_reach.append({"signal": sig, "direction": d, "n": int(n),
                                  "reach_pct": float(rp or 0),
                                  "net": float(pnl or 0)})
        except Exception:
            low_reach = []  # display-only; never fail the KPI
        kpi = {
            "days": days,
            "n_reached": n_r,
            "n_stalled": n_s,
            "n_mfe_null": n_null,
            "net_reached": round(float(net_r), 2),
            "net_stalled": round(float(net_s), 2),
            "avg_reached": round(avg_r, 4),
            "avg_stalled": round(avg_s, 4),
            "actual_pct": round(actual * 100, 1),
            "breakeven_pct": round(breakeven * 100, 1),
            "actual_raw": actual,
            "breakeven_raw": breakeven,
            "gap_pp": round((actual - breakeven) * 100, 1),
            "by_direction": by_dir,
            "low_reach": low_reach,
            "chop_24h": chop_24h,
        }
        log(f"Arm KPI {days}d: reached {n_r} ({kpi['actual_pct']}%) vs "
            f"breakeven {kpi['breakeven_pct']}% (gap {kpi['gap_pp']:+.1f}pp, "
            f"{n_null} mfe-null excluded)")
        return kpi
    except Exception as e:
        log(f"Error collecting arm KPI: {e}", "ERROR")
        # carry whatever the #420 chop query already collected (it runs first)
        return {"chop_24h": chop_24h} if chop_24h else None
    finally:
        conn.close()


def collect_equity_floor():
    """Equity vs $10 floor + brake state (brain_auditor #416).

    Reads data/goal_progress.json (canonical verifier snapshot) and
    data/vacation_size_reduce.json (file-truth size multiplier). Any failure
    returns None — never blocks the watchdog.
    """
    try:
        with open(os.path.join(DATA_DIR, "goal_progress.json")) as f:
            g = json.load(f)
        cur = g.get("current") or {}
        equity = cur.get("equity")
        if equity is None:
            return None
        size = {}
        spath = os.path.join(DATA_DIR, "vacation_size_reduce.json")
        if os.path.exists(spath):
            with open(spath) as f:
                size = json.load(f)
        return {
            "equity": float(equity),
            "floor": STEER_EQUITY_FLOOR_USD,
            "breached": float(equity) < STEER_EQUITY_FLOOR_USD,
            "health": f"{cur.get('health_pass')}/{cur.get('health_total')}",
            "r1_dd30d_pct": cur.get("r1_dd30d_pct_of_equity"),
            "ns1_7d": cur.get("ns1_net_per_trade_7d"),
            "size_multiplier": size.get("size_multiplier"),
            "size_reduce": bool(size.get("size_reduce")),
            "updated_at": g.get("updated_at"),
        }
    except Exception as e:
        log(f"Error collecting equity floor: {e}", "ERROR")
        return None


# ============================================================
# ANALYSIS ENGINE
# ============================================================

# #423 vocab cross-check (carried #422 creative 2 / bug_hunter MEDIUM):
# module-level so selfcheck can assert live scanner vocab against the SAME
# tables the detectors use — a scanner rename fails selfcheck, not silently
# as dead code (the #347/#422 dead-detector class).
REGIME_TF_BIAS = ("LONG_BIAS", "SHORT_BIAS")   # scanners' directional `overall`
REGIME_NEUTRAL = ("NEUTRAL", "AT", "UNKNOWN", "NONE")  # "" excluded: blank writer = fail


def norm_regime_side(t):
    """Map a live regime vocab token to 'bull'/'bear'/None (None = neutral)."""
    t = str(t).upper()
    if t in ("ABOVE", "LONG_BIAS", "BULL", "EXPANSION", "RISING"):
        return "bull"
    if t in ("BELOW", "SHORT_BIAS", "BEAR", "CONTRACTION", "FALLING"):
        return "bear"
    return None


def analyze_regime_alignment(open_trades, btc_regime):
    """Check if open trades are aligned with current BTC regime."""
    steers = []

    # #347 creative: BTC timeframe disagreement = chop. The standing readiness
    # rule from audit runs ("no fresh directional entries until a side sustains
    # 15-30m WITH volume; trail-family first") lived only in auditor prose —
    # surface it as a dashboard info-steer whenever15m and 4h biases conflict.
    b15 = str(btc_regime.get("btc_15m") or "").upper()
    b4 = str(btc_regime.get("btc_4h") or "").upper()
    _bias = REGIME_TF_BIAS
    if b15 in _bias and b4 in _bias and b15 != b4:
        steers.append({
            "severity": "info",
            "category": "regime",
            "title": "BTC timeframes disagree — chop protocol",
            "detail": (f"15m={b15} vs 4h={b4}: no fresh directional entries until a "
                       f"side sustains 15-30m WITH volume; trail-family first."),
            "auto_executable": False,
        })

    # #347 side-find fix: the checks below test 'bull'/'bear'/'rising'... but the
    # live sources print ABOVE/BELOW (continuum ema300) or LONG_BIAS/SHORT_BIAS —
    # the misalignment detector never fired (dead code). Normalize first.
    # #422 root-cause: the old `continuum or btc_4h or btc_15m` chain stopped at
    # the FIRST truthy value — continuum="AT" (neutral, common) is truthy, so
    # _side stayed None and the per-trade misalignment check NEVER ran whenever
    # continuum was neutral (live: BTC SHORT #17542 vs 15m/4h both LONG_BIAS
    # surfaced nothing). Fall through: neutral continuum -> use 15m/4h ONLY when
    # they agree; disagreement is already covered by the TF-disagreement steer.
    _norm_side = norm_regime_side  # #423 hoisted to module level (selfcheck)

    btc_trend = btc_regime.get("continuum") or btc_regime.get("btc_4h") or btc_regime.get("btc_15m", "unknown")
    _side = _norm_side(btc_regime.get("continuum"))
    # brain_auditor #455: when the side resolves from continuum POSITION, the
    # rendered "BTC is ABOVE" reads as a trend call while 15m/4h may both say
    # SHORT_BIAS (flagged misleading 3 runs: #448/#454/#455). Append the TF
    # biases so the steer shows both sources instead of one contradicting the
    # dashboard's own regime_summary.
    _side_from_continuum = _side is not None
    if _side is None:
        _s15 = _norm_side(btc_regime.get("btc_15m"))
        _s4 = _norm_side(btc_regime.get("btc_4h"))
        if _s15 is not None and _s15 == _s4:
            _side = _s15
            btc_trend = (f"{btc_regime.get('btc_15m')}/{btc_regime.get('btc_4h')}"
                         f" (continuum {btc_regime.get('continuum') or 'n/a'})")

    if _side is None:
        return steers

    for trade in open_trades:
        direction = (trade.get("direction") or "").lower()
        coin = trade.get("coin", "?")

        # Bull regime + short = misaligned
        if _side == "bull" and direction == "short":
            _tf = (f" (15m/4h {btc_regime.get('btc_15m') or 'n/a'}/{btc_regime.get('btc_4h') or 'n/a'})"
                   if _side_from_continuum else "")
            steers.append({
                "severity": "warning",
                "category": "regime",
                "title": f"{coin} SHORT in bull regime",
                "detail": f"BTC is {btc_trend}{_tf} but we're short {coin}. Consider closing or hedging.",
                "trade_id": trade.get("id"),
                "auto_executable": False  # Direction changes need human
            })

        # Bear regime + long = misaligned
        if _side == "bear" and direction == "long":
            _tf = (f" (15m/4h {btc_regime.get('btc_15m') or 'n/a'}/{btc_regime.get('btc_4h') or 'n/a'})"
                   if _side_from_continuum else "")
            steers.append({
                "severity": "warning",
                "category": "regime",
                "title": f"{coin} LONG in bear regime",
                "detail": f"BTC is {btc_trend}{_tf} but we're long {coin}. Monitor closely.",
                "trade_id": trade.get("id"),
                "auto_executable": False
            })

    return steers


def analyze_profit_lock(open_trades):
    """Check if any trades qualify for profit lock (breakeven or trailing stop)."""
    watchdog_mode = get_watchdog_mode()[0]
    steers = []

    for trade in open_trades:
        entry = float(trade.get("entry_price") or 0)
        current = float(trade.get("current_price") or trade.get("entry_price") or 0)
        direction = (trade.get("direction") or "").lower()
        coin = trade.get("coin", "?")

        if entry <= 0 or current <= 0:
            continue

        # Calculate PnL percentage
        if direction == "long":
            pnl_pct = ((current - entry) / entry) * 100
        else:
            pnl_pct = ((entry - current) / entry) * 100

        # MFE analysis
        mfe = float(trade.get("mfe_pct") or 0)
        giveback = mfe - pnl_pct if mfe > 0 else 0

        current_sl = float(trade.get("stop_loss") or 0)

        # Trade up 5%+ → trail stop
        if pnl_pct >= PROFIT_LOCK_TRAIL_PCT:
            if direction == "long":
                new_stop = current * (1 - PROFIT_LOCK_TRAIL_DISTANCE / 100)
            else:
                new_stop = current * (1 + PROFIT_LOCK_TRAIL_DISTANCE / 100)

            # FIX (BUG-043, 2026-10-08): tighten-check — never propose a stop LOOSER
            # than the current one (e.g. tpsl already trailed tighter; executing this
            # steer would widen the stop and give back profit). LONG: new must be
            # ABOVE current_sl; SHORT: new must be BELOW current_sl.
            if current_sl > 0:
                if (direction == "long" and new_stop <= current_sl) or \
                   (direction == "short" and new_stop >= current_sl):
                    continue

            steers.append({
                "severity": "info",
                "category": "profit_lock",
                "title": f"Trail stop on {coin} — up {pnl_pct:.1f}%",
                "detail": f"MFE was {mfe:.1f}%. Current +{pnl_pct:.1f}%. "
                          f"Move stop from {current_sl:.4f} to {new_stop:.4f} to lock {pnl_pct - PROFIT_LOCK_TRAIL_DISTANCE:.1f}%.",
                "trade_id": trade.get("id"),
                "action": {
                    "type": "move_stop",
                    "symbol": coin,
                    "direction": direction,
                    "new_stop": round(new_stop, 6)
                },
                "auto_executable": watchdog_mode == "autopilot"
            })

        # Trade up 2%+ but < 5% → move to breakeven
        elif pnl_pct >= PROFIT_LOCK_BREAKEVEN_PCT:
            # Only suggest if stop is still below entry
            if direction == "long" and (current_sl < entry or current_sl == 0):
                steers.append({
                    "severity": "info",
                    "category": "profit_lock",
                    "title": f"Move {coin} stop to breakeven — up {pnl_pct:.1f}%",
                    "detail": f"Trade is +{pnl_pct:.1f}%. Lock breakeven at {entry:.4f}.",
                    "trade_id": trade.get("id"),
                    "action": {
                        "type": "move_stop",
                        "symbol": coin,
                        "direction": direction,
                        "new_stop": round(entry, 6)
                    },
                    "auto_executable": watchdog_mode == "autopilot"
                })
            elif direction == "short" and (current_sl > entry or current_sl == 0):
                steers.append({
                    "severity": "info",
                    "category": "profit_lock",
                    "title": f"Move {coin} stop to breakeven — up {pnl_pct:.1f}%",
                    "detail": f"Trade is +{pnl_pct:.1f}%. Lock breakeven at {entry:.4f}.",
                    "trade_id": trade.get("id"),
                    "action": {
                        "type": "move_stop",
                        "symbol": coin,
                        "direction": direction,
                        "new_stop": round(entry, 6)
                    },
                    "auto_executable": watchdog_mode == "autopilot"
                })

        # MFE giveback analysis
        if giveback >= MFE_GIVEBACK_URGENT_PCT:
            steers.append({
                "severity": "urgent",
                "category": "profit_lock",
                "title": f"{coin} gave back {giveback:.1f}% of MFE",
                "detail": f"MFE was {mfe:.1f}%, now +{pnl_pct:.1f}%. "
                          f"We gave back {giveback:.1f}%. Tighten immediately.",
                "trade_id": trade.get("id"),
                "auto_executable": False  # Urgent but human decides
            })
        elif giveback >= MFE_GIVEBACK_WARNING_PCT:
            steers.append({
                "severity": "warning",
                "category": "profit_lock",
                "title": f"{coin} giving back MFE ({giveback:.1f}%)",
                "detail": f"MFE was {mfe:.1f}%, now +{pnl_pct:.1f}%. Consider tightening.",
                "trade_id": trade.get("id"),
                "auto_executable": watchdog_mode == "autopilot"
            })

    return steers


def analyze_stale_trades(open_trades):
    """Flag trades that have been open too long."""
    watchdog_mode = get_watchdog_mode()[0]
    steers = []

    for trade in open_trades:
        entry_time = trade.get("entry_time")
        if not entry_time:
            continue

        if isinstance(entry_time, str):
            try:
                entry_time = datetime.fromisoformat(entry_time.replace("Z", "+00:00"))
            except:
                continue

        # Make naive datetimes timezone-aware (assume UTC)
        if isinstance(entry_time, datetime) and entry_time.tzinfo is None:
            entry_time = entry_time.replace(tzinfo=timezone.utc)

        hours_open = (now - entry_time).total_seconds() / 3600
        coin = trade.get("coin", "?")
        direction = (trade.get("direction") or "?").lower()  # PG stores LONG/SHORT; must lower or PnL sign inverts for LONGs

        # Get current PnL
        entry = float(trade.get("entry_price") or 0)
        current = float(trade.get("current_price") or entry)
        if entry > 0 and current > 0:
            if direction == "long":
                pnl_pct = ((current - entry) / entry) * 100
            else:
                pnl_pct = ((entry - current) / entry) * 100
        else:
            pnl_pct = 0

        if hours_open >= STALE_TRADE_CRITICAL_HOURS:
            # CEO structure doctrine (2026-11-15): structure-governed managed
            # trades (ai-trader-* carrying a structure stop) have NO time
            # clocks — maxhold / stale PnL-stall / at-target are all gated in
            # position_manager.structure_governed. brain_auditor #413 kept the
            # generic "consider freeing capital" push and appended the doctrine
            # after it — the push still leads and contradicts exit-at-structure-
            # break. #414: for _struct trades the doctrine IS the whole message
            # (neutral age report, no close-push, never executable).
            _struct = False
            try:
                from position_manager import structure_governed as _sg
                _struct = bool(_sg(trade.get("signal"), trade.get("stop_loss")))
            except Exception:
                _struct = False
            if _struct:
                steers.append({
                    "severity": "urgent" if pnl_pct <= 0 else "warning",
                    "category": "stale",
                    "title": f"{coin} open {hours_open:.0f}h (structure-governed"
                             f"{', underwater' if pnl_pct <= 0 else ''})",
                    "detail": f"Trade open {hours_open:.0f} hours, {pnl_pct:+.1f}%. "
                              f"CEO doctrine: exit at structure break, no time "
                              f"clock — do not close for age/opportunity cost "
                              f"alone.",
                    "trade_id": trade.get("id"),
                    "auto_executable": False
                })
            elif pnl_pct <= 0:
                steers.append({
                    "severity": "urgent",
                    "category": "stale",
                    "title": f"{coin} open {hours_open:.0f}h, losing {pnl_pct:.1f}%",
                    "detail": f"Trade open {hours_open:.0f} hours and underwater. "
                              f"Thesis may be invalid. Consider cutting.",
                    "trade_id": trade.get("id"),
                    "auto_executable": False
                })
            else:
                steers.append({
                    "severity": "warning",
                    "category": "stale",
                    "title": f"{coin} open {hours_open:.0f}h, barely profitable",
                    "detail": f"Trade open {hours_open:.0f} hours. Only +{pnl_pct:.1f}%. "
                              f"Opportunity cost — consider freeing capital.",
                    "trade_id": trade.get("id"),
                    "auto_executable": (watchdog_mode == "autopilot")
                })

        elif hours_open >= STALE_TRADE_WARNING_HOURS:
            if pnl_pct <= -1:
                steers.append({
                    "severity": "warning",
                    "category": "stale",
                    "title": f"{coin} open {hours_open:.0f}h, losing",
                    "detail": f"Trade open {hours_open:.0f} hours, down {pnl_pct:.1f}%. Monitor closely.",
                    "trade_id": trade.get("id"),
                    "auto_executable": False
                })

    return steers


def analyze_trade_clusters(open_trades):
    """Detect trade clustering (opened close together, same coin, same direction)."""
    steers = []

    if len(open_trades) < 2:
        return steers

    # Sort by entry time
    timed = []
    for t in open_trades:
        et = t.get("entry_time")
        if et:
            if isinstance(et, str):
                try:
                    et = datetime.fromisoformat(et.replace("Z", "+00:00"))
                except:
                    continue
            timed.append((et, t))
    timed.sort(key=lambda x: x[0])

    # Check time clusters
    for i in range(len(timed)):
        for j in range(i+1, len(timed)):
            gap = (timed[j][0] - timed[i][0]).total_seconds() / 60
            if gap > CLUSTER_WINDOW_MINUTES:
                break
            t1, t2 = timed[i][1], timed[j][1]
            steers.append({
                "severity": "warning",
                "category": "cluster",
                "title": f"Trade cluster: {t1.get('coin')} + {t2.get('coin')}",
                "detail": f"Both opened within {gap:.0f} minutes. Correlation risk.",
                "auto_executable": False
            })

    # Check same coin
    coin_counts = {}
    for t in open_trades:
        c = t.get("coin", "?")
        coin_counts[c] = coin_counts.get(c, 0) + 1

    for coin, count in coin_counts.items():
        if count >= MAX_SAME_COIN_TRADES:
            steers.append({
                "severity": "urgent",
                "category": "cluster",
                "title": f"Over-exposed to {coin}: {count} trades",
                "detail": f"{count} open trades on {coin}. Diversify or reduce.",
                "auto_executable": False
            })

    # Check same direction
    long_count = sum(1 for t in open_trades if (t.get("direction") or "").lower() == "long")
    short_count = sum(1 for t in open_trades if (t.get("direction") or "").lower() == "short")

    if long_count >= MAX_SAME_DIRECTION:
        steers.append({
            "severity": "warning",
            "category": "cluster",
            "title": f"Portfolio heavily long ({long_count} trades)",
            "detail": f"{long_count} long positions. One BTC dump hits all of them.",
            "auto_executable": False
        })

    if short_count >= MAX_SAME_DIRECTION:
        steers.append({
            "severity": "warning",
            "category": "cluster",
            "title": f"Portfolio heavily short ({short_count} trades)",
            "detail": f"{short_count} short positions. One BTC pump hits all of them.",
            "auto_executable": False
        })

    return steers


# brain_auditor #375: steer-001 window guard — CODE-level completion of #374's
# prompt-level rule. The "consider disabling" streak steer is generated HERE
# (deterministic), never read trade_watchdog_prompt.md, so the prompt guard
# could not stop it (steer re-fired 2026-12-12 12:13Z after the 08:45 "fix").
# Disable advice requires PG 7d AND 14d net <= 0 (or 7d n>=15 AND WR<50%);
# green windows -> MONITOR with windows quoted. None = unverifiable -> withhold.
# _WINDOWS_FN injects fixtures for selfcheck.
_WINDOWS_FN = None


def _signal_disable_windows(sig):
    """(n7, net7, wr7, n14, net14) or None when the windows are unverifiable."""
    if _WINDOWS_FN is not None:
        return _WINDOWS_FN(sig)
    conn = get_db()
    if not conn:
        return None
    try:
        cur = conn.cursor()
        out = []
        for iv in ("7 days", "14 days"):
            cur.execute(
                f"""
                SELECT COUNT(*), COALESCE(SUM(pnl_usdt), 0)::float,
                       CASE WHEN COUNT(*) = 0 THEN 0.0 ELSE
                            100.0 * SUM(CASE WHEN pnl_usdt > 0 THEN 1 ELSE 0 END)
                            / COUNT(*) END
                FROM trades
                WHERE status = 'closed'
                  AND close_time > NOW() - INTERVAL '{iv}'
                  AND signal LIKE %s""",
                (f"%{sig}%",))
            n, net, wr = cur.fetchone()
            out.append((int(n), float(net), float(wr)))
        (n7, net7, wr7), (n14, net14, _wr14) = out
        return (n7, net7, wr7, n14, net14)
    except Exception as e:
        log(f"window query failed for {sig}: {e}", "ERROR")
        return None
    finally:
        conn.close()


def analyze_recent_losses(recent_trades):
    """Analyze recent closed trades for patterns.

    Contract (bug-hunter #115): recent_trades must be close_time DESC —
    the per-signal streak walk (line ~897) counts TRAILING losses from index 0.
    Sole caller: analyze_all <- collect_recent_closed (ORDER BY close_time DESC, id DESC).
    """
    steers = []

    if not recent_trades:
        return steers

    losses = [t for t in recent_trades if (t.get("pnl_usdt") or 0) < 0]
    wins = [t for t in recent_trades if (t.get("pnl_usdt") or 0) > 0]

    total = len(recent_trades)
    loss_count = len(losses)
    total_pnl = sum(t.get("pnl_usdt", 0) or 0 for t in recent_trades)

    # Overall performance. #347: diagnose the STREAK on the non-hedge window.
    # Hedge twins are insurance — they lose when their parent wins (#346 fixed
    # the per-signal loops; this overall block was missed). Live 2026-12-06
    # 00:12Z: 3 hedge losses pushed 9/17 (53%, below the 60% bar) to 12/20
    # (60% = fires) and dragged composition to "Something is wrong" — with
    # hedges removed the same window reads 6/9 never-armed = chop cohort.
    # total_pnl stays full-window: hedge cost is real money.
    _is_hedge = lambda t: str(t.get("signal_name") or "").endswith("-hedge")
    _diag = [t for t in recent_trades if not _is_hedge(t)]
    _hedges = [t for t in recent_trades if _is_hedge(t)]
    d_total = len(_diag)
    d_losses = [t for t in _diag if (t.get("pnl_usdt") or 0) < 0]
    d_wins = [t for t in _diag if (t.get("pnl_usdt") or 0) > 0]
    wr = (len(d_wins) / d_total * 100) if d_total > 0 else 0

    if len(d_losses) >= 5 and len(d_losses) >= d_total * 0.6:
        detail = (f"Win rate {wr:.0f}% over last {d_total} trades. "
                  f"Total PnL: {total_pnl:+.2f} USDT.")
        if _hedges:
            _hp = sum(t.get("pnl_usdt", 0) or 0 for t in _hedges)
            detail += (f" ({len(_hedges)} hedge legs PnL {_hp:+.2f} excluded "
                       f"from streak counts — insurance by design)")
        # brain_auditor #289: "Something is wrong" forced every run to re-derive
        # the same chop diagnosis by hand. Say what the window IS: never-armed
        # losses = chop cohort (arm/stall owns the fix), armed-then-gave-back =
        # exit/lock review. Composition only — no advice, no disable/tune.
        mfes = [float(t["mfe_pct"]) for t in d_losses if t.get("mfe_pct") is not None]
        if mfes:
            armed = sum(1 for m in mfes if m >= STEER_ARMED_MFE_PCT)
            never = len(mfes) - armed
            reasons = [t.get("exit_reason") or "?" for t in d_losses]
            mix = ", ".join(f"{r} x{reasons.count(r)}"
                            for r in sorted(set(reasons), key=reasons.count, reverse=True)[:3])
            if never >= len(mfes) * STEER_NEVER_ARMED_SHARE:
                detail += (f" {never}/{len(mfes)} losses never armed "
                           f"(MFE<{STEER_ARMED_MFE_PCT:.2f}%) = chop cohort, not wrong-side; "
                           f"arm-rate/stall stack owns the fix. Exits: {mix}.")
            elif armed >= len(mfes) * STEER_NEVER_ARMED_SHARE:
                detail += (f" {armed}/{len(mfes)} losses armed then gave back "
                           f"= exit/lock review, not entry. Exits: {mix}.")
            else:
                detail += (f" Exit mix: {mix} — neither armed-giveback nor "
                           f"never-armed dominant. Something is wrong.")
        else:
            detail += " Something is wrong."
        steers.append({
            "severity": "urgent",
            "category": "health",
            "title": f"Losing streak: {len(d_losses)}/{d_total} recent trades lost",
            "detail": detail,
            "auto_executable": False
        })

    # Pattern: wrong direction
    # brain_auditor 2026-10-08: was abs(pnl_usdt)/entry_price > 0.02 — unit bug.
    # brain_auditor 2026-10-22: account% threshold was a 2nd unit bug. pnl_pct is
    # account% (price% x leverage), so EVERY designed stop at 5x (HML -4% account
    # = -0.8% price) cleared the 2% bar — detector counted the safety net as
    # wrong-side. Evidence: fired >=3 on 23/30 days; 6 consecutive audit runs
    # refuted it (17/17 24h losers recovered within -0.2% of entry in 30m of
    # 1m candles); 7d account>2% losses avg only 0.53-1.12% PRICE against.
    # Correct: price-term loss > 1.5% = real adverse move. 30d: fires on 10/384
    # losses (vs 234), >=3-cluster on exactly 1 day (Sep 24: 4 pump-chain SHORTs
    # + 1 LONG squeezed 1.5-2.0% = genuine wrong-side day).
    wrong_side = 0
    for t in losses:
        pnl_pct = t.get("pnl_pct")
        if pnl_pct is None:
            pnl = t.get("pnl_usdt", 0) or 0
            amt = float(t.get("amount_usdt") or 0)
            if amt <= 0:
                continue
            pnl_pct = (pnl / amt) * 100
        lev = float(t.get("leverage") or 0)
        if lev <= 0:
            continue  # can't normalize to price terms — skip rather than fall back to account% (the old bug)
        if abs(float(pnl_pct)) / lev > 1.5:
            wrong_side += 1

    if wrong_side >= 3:
        steers.append({
            "severity": "warning",
            "category": "health",
            "title": f"{wrong_side} recent losses moved >1.5% price against us",
            "detail": "Multiple price-term losses >1.5% (leverage-normalized) "
                      "suggest we're fading momentum. Check if signals are "
                      "aligned with trend.",
            "auto_executable": False
        })

    # Pattern: specific signal losing
    # brain_auditor 2026-10-08: only flag when the signal is NET NEGATIVE in the
    # window. Was counting raw losses — pump-chain- "7-loss streak" was actually
    # net +$0.34 over 7d (wins offset losses). Losses alone are normal variance.
    # brain_auditor #115 2026-10-24: title said "streak" but data["count"] was ALL
    # window losses — stale losses re-fired long after the streak ended
    # (volume-buildup- steer-001 emitted stale 17 audit runs). Fire on the
    # TRAILING consecutive losses only: recent_trades is close_time DESC, so walk
    # each signal's trades newest-first and stop at its first non-loss.
    sig_pnl = {}
    sig_tail_streak = {}
    sig_streak_reasons = {}
    _streak_broken = set()
    sig_losses = {}
    # brain_auditor #295: ladder double-fire (same token+entry_price, ~60s apart)
    # was reported as "4 consecutive losses" when only 2 unique setups lost.
    # Streak counts UNIQUE setups; dollar sums still include every fill.
    _streak_loss_keys = {}
    for t in recent_trades:
        sig = t.get("signal_name", "unknown")
        pnl = t.get("pnl_usdt", 0) or 0
        sig_pnl[sig] = sig_pnl.get(sig, 0) + pnl
        # NOTE: any pnl >= 0 breaks the streak — a breakeven prearm_lock exit
        # (+0.00/+0.01, 3 of the 10 live exits) ends it. Pre-existing streak
        # semantics, kept: the guard note is about the streak as measured.
        if sig not in _streak_broken:
            if pnl < 0:
                _tok = t.get("token") or t.get("coin")
                _ep = t.get("entry_price")
                _key = (_tok, str(_ep)) if _tok is not None and _ep is not None else None
                _seen = _streak_loss_keys.setdefault(sig, set())
                if _key is not None and _key in _seen:
                    pass  # duplicate fill of an already-counted setup
                else:
                    if _key is not None:
                        _seen.add(_key)
                    sig_tail_streak[sig] = sig_tail_streak.get(sig, 0) + 1
                    sig_streak_reasons.setdefault(sig, []).append(t.get("exit_reason") or "?")
            else:
                _streak_broken.add(sig)
    for t in losses:
        sig = t.get("signal_name", "unknown")
        if sig not in sig_losses:
            sig_losses[sig] = {"count": 0, "total_loss": 0}
        sig_losses[sig]["count"] += 1
        sig_losses[sig]["total_loss"] += t.get("pnl_usdt", 0) or 0

    for sig, data in sig_losses.items():
        # DRIFT-W1 killed signals · #346 hedge twins · #385 non-signal markers
        if not _is_actionable_signal(sig):
            continue
        streak = sig_tail_streak.get(sig, 0)
        if streak >= 3 and sig_pnl.get(sig, 0) < 0:
            # brain_auditor #288: prearm_lock streaks are the breakeven cap
            # (PREARM_LOCK_ENFORCE live 2026-11-20) doing its job — avg loss is
            # ~$0.01 vs $0.11 for a real stop. "Consider disabling" on that
            # streak is the wrong advice (steer-002 misread, run #288).
            reasons = sig_streak_reasons.get(sig, [])
            pl = sum(1 for r in reasons if r == "prearm_lock")
            if reasons and pl >= (len(reasons) + 1) // 2:
                advice = (f"{pl}/{len(reasons)} streak exits are prearm_lock "
                          f"breakeven caps (guard live 2026-11-20) — cap working, "
                          f"NOT a disable/tune candidate.")
            else:
                # #375 window guard: last-N window can absorb an old losing
                # cluster while live windows are green (rider 12-12: last20
                # -0.53 vs 7d +0.13 / 14d +0.52 / 30d +1.42).
                w = _signal_disable_windows(sig)
                if w is None:
                    advice = ("MONITOR — 7d/14d windows unverifiable (PG query "
                              "failed); disable advice withheld.")
                else:
                    n7, net7, wr7, n14, net14 = w
                    if (net7 <= 0 and net14 <= 0) or (n7 >= 15 and wr7 < 50):
                        advice = "Consider disabling or tuning this signal."
                    else:
                        advice = (f"MONITOR, not disable — windows green: "
                                  f"7d {net7:+.2f} (n={n7}, WR {wr7:.0f}%), "
                                  f"14d {net14:+.2f} (n={n14}). Last-N window "
                                  f"absorbed an old losing cluster.")
            steers.append({
                "severity": "warning",
                "category": "health",
                "title": f"Signal '{sig}' losing streak: {streak} consecutive losses",
                "detail": f"Net {sig_pnl[sig]:+.2f} USDT over last {len(recent_trades)} trades "
                          f"(window losses: {data['total_loss']:+.2f}). "
                          f"{advice}",
                "auto_executable": False
            })

    return steers


def analyze_signal_quality(signal_perf, btc_regime):
    """Check which signals are performing well/poorly right now."""
    steers = []

    btc_trend = btc_regime.get("continuum") or btc_regime.get("btc_4h", "unknown")

    for sig, perf in signal_perf.items():
        # DRIFT-W1 killed signals · #346 hedge twins · #385 non-signal markers
        if not _is_actionable_signal(sig):
            continue
        # Cold signal: lots of trades, negative PnL
        if perf["total"] >= 5 and perf["total_pnl"] < -2:
            steers.append({
                "severity": "warning",
                "category": "health",
                "title": f"Signal '{sig}' is cold: {perf['total_pnl']:+.2f} USDT",
                "detail": f"{perf['total']} trades, {perf['wr']}% WR, "
                          f"{perf['total_pnl']:+.2f} USDT in last 14 days.",
                "auto_executable": False
            })

        # #410 payoff trap (pre-registered #409): WR>=55 but net<0 = avg win
        # smaller than avg loss. Kill screen (WR<50) and cold (<-2 USDT) both
        # miss this class — jup_yolo_mirrored 14d 59.5% WR net -0.54 tripped
        # neither. elif so a cold signal doesn't double-fire.
        elif perf["total"] >= 10 and perf["wr"] >= 55 and perf["total_pnl"] < 0:
            # #421: arm-split decomposition — both live traps (rider, jup) are
            # armed-positive/unarmed-negative across 7/14/30d; "avg win < avg
            # loss" routes to exit ownership, the truth is arm-gap ownership.
            _detail = (f"{perf['total']} trades at {perf['wr']}% WR still net "
                       f"{perf['total_pnl']:+.2f} USDT in last 14 days — avg win "
                       f"< avg loss (payoff < 1). High WR hides it from the "
                       f"kill screen.")
            _an, _un = perf.get("armed_n", 0), perf.get("unarmed_n", 0)
            if _an and _un:
                _ap = perf.get("armed_pnl", 0)
                _up = perf.get("unarmed_pnl", 0)
                _cls = ("arm-gap (unarmed bleed), not exit ownership"
                        if _up < 0 <= _ap else "see arm KPI for ownership")
                _detail += (f" Arm split: armed {_an}T {_ap:+.2f} vs "
                            f"unarmed {_un}T {_up:+.2f} — {_cls} "
                            f"(mfe>={STEER_ARMED_MFE_PCT:g}% basis).")
            steers.append({
                "severity": "warning",
                "category": "health",
                "title": f"Signal '{sig}' payoff trap: {perf['wr']}% WR but "
                         f"{perf['total_pnl']:+.2f} USDT",
                "detail": _detail,
                "auto_executable": False
            })

        # Hot signal: encourage
        if perf["total"] >= 3 and perf["total_pnl"] > 5 and perf["wr"] >= 55:
            steers.append({
                "severity": "info",
                "category": "opportunity",
                "title": f"Signal '{sig}' is hot: {perf['total_pnl']:+.2f} USDT",
                "detail": f"{perf['total']} trades, {perf['wr']}% WR. "
                          f"Good performer in current conditions.",
                "auto_executable": False
            })

    return steers


def analyze_arm_kpi(kpi):
    """#415 arm/momentum break-even steer — monitoring only, never auto-exec.

    Fires when the share of trades reaching the arm band (STEER_ARMED_MFE_PCT)
    is below the break-even share for the window (n>=50). Names the single
    lever the trail-or-nothing data supports: the arm/stall stack, not entry
    filters (#412 btc_score / #413 coin_regime / #414 entry-regime all
    measured-rejected). Silent when None, n<50, stalls not bleeding, or
    at/above BE. Fire/no-fire compares RAW values; *_pct are display-rounded.
    #417 names the side; #418 names the signal x direction cohorts under
    STEER_ARM_LOW_REACH_PCT (both display-only).
    """
    if not kpi:
        return []
    n = int(kpi.get("n_reached") or 0) + int(kpi.get("n_stalled") or 0)
    actual, be = kpi.get("actual_raw"), kpi.get("breakeven_raw")
    if actual is None or be is None:  # pre-#415-shape dicts: fall back to rounded
        actual, be = kpi.get("actual_pct"), kpi.get("breakeven_pct")
    if n < 50 or actual is None or be is None or actual >= be:
        return []
    band = f"{STEER_ARMED_MFE_PCT:g}%"
    # #417: name which side drives the reach gap when the split is wide enough
    dir_note = ""
    bd = kpi.get("by_direction") or {}
    if "LONG" in bd and "SHORT" in bd:
        lp, sp = bd["LONG"].get("reach_pct"), bd["SHORT"].get("reach_pct")
        if lp is not None and sp is not None and abs(lp - sp) >= STEER_ARM_DIR_SPREAD_PP:
            hi, lo = ("LONG", "SHORT") if lp >= sp else ("SHORT", "LONG")
            dir_note = (f" Split: {hi} reach {max(lp, sp):.1f}% vs "
                        f"{lo} {min(lp, sp):.1f}% — the {lo} side drives the gap.")
    # #418: name the cohorts that are actually failing to reach momentum
    lr_note = ""
    lr_raw = kpi.get("low_reach")
    if not isinstance(lr_raw, list):  # never let a bad shape kill the steer
        lr_raw = []
    for c in lr_raw[:STEER_ARM_LOW_REACH_MAX]:
        try:
            if not c.get("signal") or not c.get("direction"):
                continue  # NULL cohort labels render as garbage — skip
            lr_note += (f" {c.get('signal')} {c.get('direction')} reach "
                        f"{float(c.get('reach_pct') or 0):.0f}% "
                        f"(n={int(c.get('n') or 0)}, {float(c.get('net') or 0):+.2f}).")
        except (TypeError, ValueError, AttributeError, OverflowError):
            continue
    if lr_note:
        lr_note = (f" Low-reach cohorts (n>={STEER_ARM_LOW_REACH_N}, "
                   f"reach<{STEER_ARM_LOW_REACH_PCT:g}%):" + lr_note)
    return [{
        "severity": "warning",
        "category": "health",
        "title": (f"Arm rate {kpi.get('actual_pct', actual*100):.1f}% below "
                  f"break-even {kpi.get('breakeven_pct', be*100):.1f}% "
                  f"({kpi.get('days', 14)}d)"),
        "detail": (f"{kpi.get('n_reached', 0)} trades reached +{band} momentum "
                   f"({kpi.get('net_reached', 0):+.2f} USDT) vs "
                   f"{kpi.get('n_stalled', 0)} stalled "
                   f"({kpi.get('net_stalled', 0):+.2f}). At current per-trade "
                   f"economics the book needs "
                   f"{kpi.get('breakeven_pct', be*100):.1f}% of trades to reach "
                   f"momentum; actual {kpi.get('actual_pct', actual*100):.1f}% "
                   f"(gap {kpi.get('gap_pp', (actual-be)*100):+.1f}pp)."
                   f"{dir_note}{lr_note} "
                   f"Trail-or-nothing: the lever is the arm/stall stack — "
                   f"entry-side filters measured-rejected (#412-414), signal "
                   f"kills re-route bleed (kill-vacuum 2/3)."),
        "auto_executable": False,
    }]


def analyze_chop_flag(kpi):
    """#420 24h chop flag — auto_1hr's unarmed>70% tripwire, deterministic.

    The flag fired 7 straight hours (2026-12-23 01:50-07:50Z, 11/15=73.3%
    trailing-unarmed) living only in recent_changes.log LLM prose — the
    watchdog steer feed never saw it. Fires when the share of last-24h closes
    that never armed the trail (trailing_activated IS NOT TRUE — auto_1hr's
    exact definition; the mfe<0.40 basis reads 66.7% on the same window)
    exceeds STEER_CHOP_FLAG_PCT with n >= STEER_CHOP_FLAG_MIN_N.
    Display-only, never auto-exec: it names the same arm/stall lever as the
    14d arm KPI but on the fast window, so a chop day surfaces in hours
    instead of waiting for the 14d census to move. Independent of
    analyze_arm_kpi (different window, can fire alone).
    """
    if not kpi or not isinstance(kpi, dict):
        return []
    c = kpi.get("chop_24h")
    if not isinstance(c, dict):
        return []
    try:
        n = int(c.get("n") or 0)
        un = int(c.get("unarmed") or 0)
        pct = float(c.get("unarmed_pct"))
        gross_un = float(c.get("gross_unarmed") or 0)
        gross_ar = float(c.get("gross_armed") or 0)
    except (TypeError, ValueError, OverflowError):
        return []
    if not math.isfinite(pct) or n < STEER_CHOP_FLAG_MIN_N \
            or pct <= STEER_CHOP_FLAG_PCT:
        return []
    detail = (f"{un}/{n} closes never armed the trail "
              f"(gross {gross_un:+.2f} USDT) vs {n - un} armed "
              f"({gross_ar:+.2f}) — chop entries dominating the fast window "
              f"(bar {STEER_CHOP_FLAG_PCT:g}%). Report-only: the arm/stall "
              f"stack owns the fix, no new gate. Flag source: auto_1hr "
              f"chop flag, folded into steers by brain_auditor #420.")
    fw = c.get("fire_window")
    if isinstance(fw, dict):
        # #424: entries OPENED inside the fire window — the close-time
        # tripwire undercounts while trades are still open
        try:
            opened, closed, armed = int(fw["opened"]), int(fw["closed"]), \
                int(fw["armed"])
            net = float(fw["net"])
            since = str(fw.get("since") or "")
            if not math.isfinite(net) or not since:
                raise ValueError("non-finite net / empty since")
        except (KeyError, TypeError, ValueError, OverflowError):
            opened = -1  # OverflowError: int(float('inf')) — bug_hunter #424 M3
        if opened >= 0:
            detail += (f" Entries opened since fire ({since}Z): {opened}, "
                       f"closed {closed}, armed {armed}, net {net:+.2f} USDT "
                       f"— close-time flag lags live entries "
                       f"(brain_auditor #424).")
    return [{
        "severity": "warning",
        "category": "health",
        "title": (f"Chop flag: {pct:.1f}% of last 24h closes never armed "
                  f"({n} trades)"),
        "detail": detail,
        "auto_executable": False,
    }]


def analyze_equity_floor(ef):
    """#416 equity-floor breach steer — monitoring only, never auto-exec.

    Fires while equity < STEER_EQUITY_FLOOR_USD. The message carries the
    brake state (size-reduce file truth + its known HL-min inertness #293)
    so every watchdog consumer sees what is and isn't actually braking.
    Silent when None or at/above floor.
    """
    if not ef or not ef.get("breached"):
        return []
    mult = ef.get("size_multiplier")
    try:  # coerce numeric strings; garbage/missing -> None (never crash the run)
        mult = float(mult) if mult is not None else None
    except (TypeError, ValueError):
        mult = None
    if ef.get("size_reduce"):
        brake = (f"size-reduce {mult:g}x is INERT (floors to HL min $11, #293)"
                 if mult is not None else
                 "size-reduce engaged but multiplier missing from file "
                 "(trade path applies 0.3 fallback)")
    else:
        brake = "no size-reduce engaged"
    return [{
        "severity": "warning",
        "category": "health",
        "title": (f"Equity ${ef.get('equity', 0):.2f} below "
                  f"${ef.get('floor', STEER_EQUITY_FLOOR_USD):.0f} floor "
                  f"(health {ef.get('health', '?')})"),
        "detail": (f"R1 30d DD {ef.get('r1_dd30d_pct', '?')}% of equity · "
                   f"NS1 7d {ef.get('ns1_7d', '?')} · snapshot "
                   f"{ef.get('updated_at', '?')}. Brake state: {brake} — "
                   f"keep / pause entries / kill-switch is T's decision "
                   f"(escalated 2026-12-21 08:20Z); no trade path touched "
                   f"by this steer."),
        "auto_executable": False,
    }]


def analyze_coin_heat(open_trades, coin_tracker):
    """Check if we're holding coins that are losing momentum."""
    steers = []

    if not coin_tracker:
        return steers

    for trade in open_trades:
        coin = trade.get("coin", "")
        direction = (trade.get("direction") or "").lower()

        # Look up coin in tracker
        ct_data = coin_tracker.get(coin, {})
        if not ct_data:
            continue

        momentum = ct_data.get("momentum", ct_data.get("trend", "unknown"))
        change_24h = ct_data.get("change_24h", ct_data.get("pct_change_24h", 0))

        # Long on a bleeding coin
        if direction == "long" and momentum in ("bearish", "down", "falling"):
            steers.append({
                "severity": "warning",
                "category": "opportunity",
                "title": f"Long {coin} but coin is losing momentum",
                "detail": f"{coin} trend is {momentum}. Consider exit.",
                "trade_id": trade.get("id"),
                "auto_executable": False
            })

        # Short on a pumping coin
        if direction == "short" and momentum in ("bullish", "up", "rising"):
            steers.append({
                "severity": "warning",
                "category": "opportunity",
                "title": f"Short {coin} but coin is gaining momentum",
                "detail": f"{coin} trend is {momentum}. Consider exit.",
                "trade_id": trade.get("id"),
                "auto_executable": False
            })

    return steers


# ============================================================
# MAIN
# ============================================================

def collect_btc_price():
    """Current BTC price from local 1m candles DB (preferred over API per SOP).

    FIX (2026-10-17, bug_hunter): try/finally closes connection on all paths;
    rejects candles older than 5 min (stale price would fire alerts on frozen data).
    """
    import sqlite3
    conn = None
    try:
        db_path = os.path.join(HERMES_DATA, "candles.db")
        conn = sqlite3.connect(db_path)
        cur = conn.cursor()
        cur.execute("SELECT close, ts FROM candles_1m WHERE token='BTC' AND is_closed=1 "
                    "ORDER BY ts DESC LIMIT 1")
        row = cur.fetchone()
        if not row:
            return None
        price = float(row[0])
        # Freshness guard: reject candles older than 5 min (bug_hunter: alerts
        # firing on frozen price when price_collector timer dies)
        ts = row[1]
        try:
            ts_epoch = float(ts)
            if ts_epoch > 1e12:  # milliseconds
                ts_epoch /= 1000.0
            elif ts_epoch < 1e9:  # already too small to be a valid epoch
                ts_epoch = None
        except (TypeError, ValueError):
            ts_epoch = None
        if ts_epoch is not None and (time.time() - ts_epoch) > 300:
            log(f"BTC candle stale ({(time.time()-ts_epoch)/60:.1f}min old) — "
                f"price alerts skip this cycle", "WARN")
            return None
        # Sanity: negative/zero price = corrupt candle
        if price <= 0:
            log(f"BTC candle corrupt (close={price}) — price alerts skip", "WARN")
            return None
        return price
    except Exception as e:
        log(f"BTC price fetch failed: {e}", "WARN")
        return None
    finally:
        try:
            if conn:
                conn.close()
        except Exception:
            pass


def analyze_price_alerts(btc_price):
    """Persistent price-level alerts (CEO-configured via watchdog_price_alerts.json).

    Fires once per crossing; re-arms when price returns past the rearm level.
    Survives session restarts — runs every watchdog cycle.
    Config format: {"alerts": [{"id", "coin", "level", "direction": "above"|"below",
                                "rearm", "severity", "title", "detail"}]}

    FIX (2026-10-17, bug_hunter FAIL): every alert is validated and isolated —
    a malformed entry (non-numeric level, direction typo, rearm on wrong side of
    level, bad format placeholders, non-dict config) logs a WARN and skips that
    entry instead of crashing the whole watchdog cycle (which would kill
    profit-lock steers for open trades too).
    """
    steers = []
    if btc_price is None or not os.path.exists(PRICE_ALERT_CONFIG):
        return steers
    if btc_price <= 0:  # corrupt price — never evaluate alerts against it
        return steers
    try:
        with open(PRICE_ALERT_CONFIG) as f:
            cfg = json.load(f)
    except Exception as e:
        log(f"price alert config unreadable: {e}", "WARN")
        return steers
    # Type-check: config must be a dict with an alerts LIST (bug_hunter: a bare
    # list or string config crashed the cycle)
    if not isinstance(cfg, dict) or not isinstance(cfg.get("alerts"), list):
        log("price alert config malformed: expected {\"alerts\": [...]} — skipping", "WARN")
        return steers
    state = {}
    if os.path.exists(PRICE_ALERT_STATE):
        try:
            with open(PRICE_ALERT_STATE) as f:
                state = json.load(f)
            if not isinstance(state, dict):
                state = {}
        except Exception:
            state = {}
    changed = False
    seen_ids = set()
    for alert in cfg["alerts"]:
        # Per-alert isolation: any error in one entry skips it, never the cycle
        try:
            if not isinstance(alert, dict):
                log(f"price alert entry not a dict — skipping: {alert!r}", "WARN")
                continue
            aid = alert.get("id")
            if not aid or not isinstance(aid, str):
                log(f"price alert entry missing string id — skipping", "WARN")
                continue
            if aid in seen_ids:
                log(f"price alert duplicate id '{aid}' — second entry skipped "
                    f"(state slots must be unique)", "WARN")
                continue
            seen_ids.add(aid)
            coin = alert.get("coin", "BTC")
            if coin != "BTC":
                continue  # only BTC priced from candles_1m for now
            # Validate level: required, numeric, positive (missing level used to
            # default to 0 → 'above' fired at any price)
            level_raw = alert.get("level")
            if level_raw is None:
                log(f"price alert {aid}: missing level — skipped", "WARN")
                continue
            level = float(level_raw)
            if level <= 0:
                log(f"price alert {aid}: level {level} not positive — skipped", "WARN")
                continue
            # Validate direction: exact match only (typos used to silently
            # become 'below')
            direction = alert.get("direction")
            if direction not in ("above", "below"):
                log(f"price alert {aid}: direction {direction!r} not "
                    f"'above'/'below' — skipped", "WARN")
                continue
            # Validate rearm: if set, must be numeric and on the CORRECT side of
            # level (above→rearm<level, below→rearm>level) — inverted rearm made
            # alerts refire every other cycle inside the band
            rearm = alert.get("rearm")
            rearm_level = None
            if rearm is not None:
                try:
                    rearm_level = float(rearm)
                except (TypeError, ValueError):
                    log(f"price alert {aid}: rearm {rearm!r} not numeric — skipped", "WARN")
                    continue
                if direction == "above" and rearm_level >= level:
                    log(f"price alert {aid}: rearm {rearm_level} must be BELOW "
                        f"level {level} for 'above' — skipped", "WARN")
                    continue
                if direction == "below" and rearm_level <= level:
                    log(f"price alert {aid}: rearm {rearm_level} must be ABOVE "
                        f"level {level} for 'below' — skipped", "WARN")
                    continue
            else:
                log(f"price alert {aid}: no rearm — will fire once, never re-arm")

            prev = state.get(aid)
            fired = bool(prev.get("fired")) if isinstance(prev, dict) else False

            if fired:
                # Already alerted — check re-arm (price returned to safe side)
                if rearm_level is not None:
                    safe = (btc_price <= rearm_level) if direction == "above" \
                        else (btc_price >= rearm_level)
                    if safe:
                        state[aid] = {"fired": False, "price": btc_price, "ts": time.time()}
                        changed = True
                        log(f"price alert {aid} re-armed (BTC {btc_price:.0f} "
                            f"back past {rearm_level:.0f})")
                continue

            crossed = (btc_price >= level) if direction == "above" \
                else (btc_price <= level)
            if crossed:
                # Guard .format(): unknown placeholders / positional {} must not
                # crash the cycle — fall back to raw string
                detail_raw = alert.get("detail") or \
                    f"BTC {btc_price:.0f} crossed {direction} {level:.0f}"
                try:
                    detail = detail_raw.format(level=level, price=btc_price)
                except (KeyError, IndexError, ValueError):
                    detail = detail_raw  # bad placeholders — show raw text
                steers.append({
                    "severity": alert.get("severity", "urgent"),
                    "category": "price-alert",
                    "title": str(alert.get("title", f"Price alert {aid}")),
                    "detail": detail,
                    "trade_id": None,
                    "auto_executable": False
                })
                state[aid] = {"fired": True, "price": btc_price, "ts": time.time()}
                changed = True
                log(f"🚨 price alert {aid} FIRED: BTC {btc_price:.0f} "
                    f"crossed {direction} {level:.0f}")
        except Exception as e:
            log(f"price alert entry error (skipped, cycle continues): {e}", "WARN")
            continue

    if changed:
        try:
            atomic_write_json(PRICE_ALERT_STATE, state)
        except Exception as e:
            log(f"price alert state write failed: {e} — alert may refire "
                f"next cycle until state persists", "WARN")
    return steers


def _load_orders_state():
    """Load the one-shot state. FAIL-CLOSED (bug_hunter F1): corrupt or
    non-dict state returns None — never {} — because an empty one-shot
    memory would re-fire EVERY already-crossed order (proven double-fire).
    Callers must abort pending processing on None."""
    state = {}
    if os.path.exists(PENDING_ORDERS_STATE):
        try:
            with open(PENDING_ORDERS_STATE) as f:
                state = json.load(f)
            if not isinstance(state, dict):
                return None
        except Exception:
            return None
    return state


def _status_entry(oid, state, **entry):
    """Full-replacement status write that keeps the A/B z-cool-off clock.

    The status writes below replace the whole entry — dropping
    z_defer_ts restarts the arm's cool-off on every transition (a choppy
    spike re-crosses/claims every few minutes → the clock never reaches
    z_cooloff_min → the v2/v3 bound starves exactly as before). Carry the
    one key; every other key is intentionally dropped (one-shot state)."""
    cool = (state.get(oid) or {}).get('z_defer_ts')
    return {**({'z_defer_ts': cool} if cool else {}), **entry}


# ── Cross-process one-shot lock (bug_hunter F1 CRITICAL) ───────────────────
# The state file is read-modify-written by TWO processes (pipeline
# pending_order_monitor every ~1min + trade_watchdog every ~30min).
# Unlocked, a 5ms stall double-fired 6/6 in tests, and concurrent fixed-tmp
# writes corrupted the file (→ {} → one-shot wipe → re-fire). Every
# state read→write section holds this exclusive lock; the fixed .tmp in
# atomic_write_json is then safe (serialized writers).
import fcntl
_PENDING_STATE_LOCK = PENDING_ORDERS_STATE + ".lock"


def _acquire_pending_lock():
    fd = open(_PENDING_STATE_LOCK, "w")
    try:
        fcntl.flock(fd, fcntl.LOCK_EX)
    except Exception:
        fd.close()
        raise
    return fd


def _release_pending_lock(fd):
    try:
        fcntl.flock(fd, fcntl.LOCK_UN)
    finally:
        fd.close()


# E1 fill-on-confirmed-momentum (CEO ruling 2026-11-22) — helper result
# sentinels (distinct from True/False so legacy paths stay byte-identical).
_MOM_OFF = "off"      # MOMENTUM_CONFIRM_ENABLED=False → legacy behavior, no queries
_MOM_DEFER = "defer"  # ATR/candle data missing → fail-safe defer one cycle


def _momentum_close_confirmed(close, trigger_price, direction, threshold):
    """Pure E1 predicate: is the closed 1m close displaced past the level
    by >= threshold in the break direction? LONG = break-above,
    SHORT = break-below (CEO 2026-11-22)."""
    if direction == "long":
        return bool(close >= trigger_price + threshold)
    return bool(close <= trigger_price - threshold)


def _local_atr15(coin):
    """Result-3 local ATR fallback (deep ruling 2026-11-22): atr_cache's
    only writer runs AFTER a fill, so get_atr returns None while flat —
    E1 would defer every fill forever (circular dependency = dark
    ladder). Compute ATR(15m) = mean True Range of the last 14 CLOSED
    candles_15m bars (local-data-first SOP); newest closed bar older
    than 30min (close-time) → None (stale structure = no confirmation
    basis). Any failure → None (the caller defers, never blind-fills)."""
    try:
        import sqlite3 as _sq
        _c = _sq.connect(f"file:{HERMES_DATA}/candles.db?mode=ro", uri=True)
        try:
            _cur = _c.cursor()
            _cur.execute(
                "SELECT ts, high, low, close FROM candles_15m "
                "WHERE token=? AND is_closed=1 ORDER BY ts DESC LIMIT 15",
                (coin,))
            rows = _cur.fetchall()
        finally:
            _c.close()
        if not rows or len(rows) < 15:
            return None
        # freshness guard: the newest CLOSED 15m bar must have closed
        # within 30min (bar open ts + 15min)
        if (time.time() - (float(rows[0][0]) + 900.0)) > 1800.0:
            return None
        trs = []
        for i in range(14):   # rows are DESC: rows[i+1] = the prior bar
            h, l, pc = (float(rows[i][1]), float(rows[i][2]),
                        float(rows[i + 1][3]))
            trs.append(max(h - l, abs(h - pc), abs(l - pc)))
        atr = sum(trs) / 14.0
        return atr if (math.isfinite(atr) and atr > 0) else None
    except Exception:
        return None


def _rip_climax_defer(coin, price, params=None, z_elapsed_min=None,
                      escape_bypass_ok=False):
    """RIP-CLIMAX GATES (CEO formalized 2026-11-23 after the 64,603
    wick autopsy). Returns (defer, reason): a ladder rip-fill WAITS when
    the momentum context says CLIMAX, not fresh. Three trips (any =
    defer):
      (a) the RSI divergence: the 1m RSI topped >= RIP_RSI_TOP in the
          window and has since collapsed below RIP_RSI_BELOW while the
          price sits near its window high — the momentum crashed into
          the top (the 64,500 case: the 92.6 top at 13:46, then 48.6 at
          the 14:28 fill).
      (b) the creek zone: the price within RIP_PEAK_ZONE_ATR*ATR1h BELOW
          the recent peak (the max 1h high) — the Wyckoff confirmation
          level is ahead; the entry belongs to the close above it
          (leg3), not the interior.
      (c) the continuum z-tier STRONG (|z| >= 2) — the spike context.
    The rung stays armed (no state burn): the fill waits for the
    confirmation (the close above the peak), the fresh breakout (the
    price at new highs), or the cool-off (the window ages out).
    Fail-open on any data problem — the level + precheck + R:R still
    govern every fill."""
    try:
        import hermes_constants as hc
        top = float(getattr(hc, 'RIP_RSI_TOP', 90.0) or 0)
        below = float(getattr(hc, 'RIP_RSI_BELOW', 75.0) or 0)
        win = int(getattr(hc, 'RIP_RSI_WINDOW', 180) or 180)
        zone = float(getattr(hc, 'RIP_PEAK_ZONE_ATR', 1.0) or 0)
        tier_mark = str(getattr(hc, 'RIP_Z_TIER_MARK', 'STRONG') or '')
    except Exception:
        return False, ''
    if not (top and below and zone):
        return False, ''   # REVERT (RIP_RSI_TOP=0) no-ops the gates
    # RUNG-FILL GOVERNOR params (A/B rung_fill_governor, spec §R2 — the
    # 12-09 starvation: the escape-qualified fill deferred for 90+ min by
    # the proximity gate / the z-tier on BOTH directions). Defaults =
    # today's behavior (the v0_control arm = the revert path).
    params = params or {}
    _mode = str(params.get('creek_mode', 'proximity') or 'proximity')
    try:
        _z_cool = int(params.get('z_cooloff_min', 0) or 0)
    except (TypeError, ValueError):
        # the registry is hand-edited config: a bad value must not raise
        # OUT of the gate (the per-order isolation would then skip this
        # rung every cycle = silent starvation). Fail toward control.
        _z_cool = 0
    # R2.2 / BUG-126 narrowed: the escape proof bypasses (b) the creek
    # zone and (z) the z-tier ONLY — the evidenced climax (a) still
    # governs (the spec §7; applied at those two trips below).
    con = None
    try:
        import sqlite3
        from paths import HERMES_DATA
        db = os.path.join(HERMES_DATA, 'candles.db')
        con = sqlite3.connect(f'file:{db}?mode=ro', uri=True)
        cur = con.cursor()
        cur.execute("SELECT close FROM candles_1m WHERE token=? "
                    "AND is_closed=1 ORDER BY ts DESC LIMIT ?",
                    (coin, max(win, 200)))
        closes = [r[0] for r in cur.fetchall()][::-1]
        cur.execute("SELECT high, low, close FROM candles_1h WHERE token=? "
                    "AND is_closed=1 ORDER BY ts DESC LIMIT 30", (coin,))
        h1 = cur.fetchall()
        con.close()
        con = None
    except Exception:
        if con is not None:
            try:
                con.close()
            except Exception:
                pass
        return False, ''   # no data → fail-open
    if len(closes) < 60 or len(h1) < 5:
        return False, ''
    # (a) the RSI divergence
    g, l = [], []
    for i in range(1, len(closes)):
        d = closes[i] - closes[i - 1]
        g.append(max(0.0, d)); l.append(max(0.0, -d))
    p = 14
    if len(g) < p:
        return False, ''
    ag, al = sum(g[:p]) / p, sum(l[:p]) / p
    rsi = [100.0 - 100.0 / (1 + ag / al) if al > 0 else 100.0]
    for i in range(p, len(closes)):
        ag = (ag * (p - 1) + g[i - 1]) / p
        al = (al * (p - 1) + l[i - 1]) / p
        rsi.append(100.0 - 100.0 / (1 + ag / al) if al > 0 else 100.0)
    rmax = max(rsi[-min(win, len(rsi)):])
    rnow = rsi[-1]
    px_hi = max(closes[-min(win, len(closes)):])
    # the collapse signature — the ONE piece of climax evidence (a) and
    # (b)-collapse_only share: the RSI topped >= top and has since
    # fallen below below. Proximity alone is NOT evidence (the 12-09
    # starvation: a fresh takeoff prints a new peak every minute, so
    # "price within 1x ATR of the peak" is always true in a rally).
    _collapse = (rmax >= top and rnow < below)
    # the trip = the price in the near-high band BELOW the window high
    # (the resistance holding at the climax). The price AT/ABOVE the
    # high = the fresh breakout / the leg3 — never deferred here (the
    # test-4 case: after a >=90 top, the breakout with the RSI still
    # recovering must fill).
    if (_collapse
            and px_hi * 0.995 <= price < px_hi):
        return True, (f"RSI divergence: the 1m RSI topped {rmax:.0f} "
                      f"(>= {top:.0f}) and collapsed to {rnow:.0f} "
                      f"(< {below:.0f}) while the price {price:.0f} holds "
                      f"below the window high {px_hi:.0f}")
    # (b) the creek zone (the recent peak = the last hour's 1m closes'
    # high — the closed 1h data can't see the forming bar's wick, which
    # is how 64,603 looked at fill time; the ATR1h = the TR mean of the
    # last 14 bars)
    peak = max(closes[-60:])
    # F-1 (agent-11 MEDIUM): h1 is DESC (newest first) — the
    # chronologically-previous close of h1[i] is h1[i+1] (the OLDER
    # neighbor), and trs is newest-first so the recent 14 = trs[:14].
    # The shipped version paired h1[i-1] (the NEWER bar) and took
    # trs[-14:] (the OLDEST 14 of 30, ~16-30h stale): the live ATR
    # came out 572.3 vs the correct 784.0 = -27%, narrowing the creek
    # zone and UNDER-deferring (failing toward the fill). Measured on
    # candles.db by agent-11; the correct pattern already exists at
    # the _local_atr15 helper (rows[i+1]).
    trs = []
    # mirror _local_atr15 exactly: the NEWEST 14 bars (i=0..13), each
    # paired with its OLDER neighbor's close (rows[i+1] in DESC)
    for i in range(min(14, len(h1) - 1)):
        hi, lo, pc = h1[i][0], h1[i][1], h1[i + 1][2]
        trs.append(max(hi - lo, abs(hi - pc), abs(lo - pc)))
    atr = sum(trs) / len(trs) if trs else 0
    if atr and not escape_bypass_ok and price < peak \
            and (peak - price) <= zone * atr:
        if _mode == 'collapse_only' and not _collapse:
            pass   # proximity without the collapse = the takeoff, not a
                   # climax (the v1/v3 arms; v0_control keeps deferring)
        else:
            return True, (f"creek zone: the price {price:.0f} is within "
                          f"{zone:g}x ATR1h ({atr:.0f}) below the recent peak "
                          f"{peak:.0f} — the confirmation level is ahead")
    # (c) the z-tier STRONG
    try:
        _wp = getattr(sys.modules.get('paths'), 'WWW_DATA',
                      '/var/www/hermes/data')
        with open(os.path.join(_wp, 'continuum_data.json')) as f:
            _tier = str((json.load(f).get('current') or {})
                        .get('zscore_tier', '') or '')
        if tier_mark and tier_mark in _tier.upper() \
                and not escape_bypass_ok:
            if _z_cool and z_elapsed_min is not None \
                    and z_elapsed_min >= _z_cool:
                pass   # the arm's cool-off expired — the spike wait is over
            else:
                return True, (f"z-tier {_tier} (the STRONG tier) — "
                              f"the spike context")
    except Exception:
        pass
    return False, ''


def _momentum_confirm(oid, coin, direction, trigger_price, memo):
    """E1 momentum confirmation (CEO ruling 2026-11-22).

    A fill requires displacement: latest CLOSED 1m candle close beyond the
    level in the break direction by >= MOMENTUM_ATR_K x ATR(15m) for the
    coin (atr_cache.get_atr, dollars).

    Returns True (confirmed) / False (data present, not displaced) /
    _MOM_OFF (flag off → caller keeps today's behavior, NO queries) /
    _MOM_DEFER (ATR or candle data missing → caller defers one cycle,
    never blind-fills).

    Lazy: at most one query set per oid per cycle (memo), only called when
    a fill is otherwise imminent.
    """
    if oid in memo:
        return memo[oid]
    res = _MOM_DEFER
    try:
        import hermes_constants as hc
        if not getattr(hc, "MOMENTUM_CONFIRM_ENABLED", True):
            res = _MOM_OFF   # legacy path — return before any data query
        else:
            k = float(getattr(hc, "MOMENTUM_ATR_K", 0.5))
            from atr_cache import get_atr
            atr = get_atr(coin, "15m")
            if atr is None or not math.isfinite(float(atr)) or float(atr) <= 0:
                # Result-3 (deep ruling): local-data-first fallback —
                # the cache is write-after-fill, so flat = None = every
                # fill deferred (circular). Compute locally, repair the
                # shared cache (best-effort), defer only if that fails.
                atr = _local_atr15(coin)
                if atr is None:
                    res = _MOM_DEFER
                else:
                    try:
                        from atr_cache import save_atr
                        save_atr(coin, atr, "15m")
                    except Exception:
                        pass   # cache repair is best-effort, never fatal
            # res starts as _MOM_DEFER — the gate must test ATR validity
            # (from either source), not res, or the candle check never runs
            if (atr is not None and math.isfinite(float(atr))
                    and float(atr) > 0):
                # latest CLOSED 1m close — exact pattern of the fallback
                # price block above (read-only local candles DB).
                # (runs only when a valid ATR exists — cache or local)
                import sqlite3 as _sq
                _c = _sq.connect(f"file:{HERMES_DATA}/candles.db?mode=ro",
                                  uri=True)
                try:
                    _cur = _c.cursor()
                    # F-2 (agent-6): the price_collector seeder writes the
                    # CURRENT minute's candle with is_closed=1 (live: 0 rows
                    # with is_closed=0 all-time) — ts < this minute's floor
                    # guarantees only ENDED bars feed the confirmation.
                    _cur.execute("SELECT close FROM candles_1m WHERE token=? "
                                 "AND is_closed=1 AND ts < ? "
                                 "ORDER BY ts DESC LIMIT 1",
                                 (coin, int(time.time() // 60 * 60)))
                    _r = _cur.fetchone()
                finally:
                    _c.close()
                if not _r:
                    res = _MOM_DEFER
                else:
                    res = _momentum_close_confirmed(
                        float(_r[0]), trigger_price, direction,
                        k * float(atr))
    except Exception:
        res = _MOM_DEFER   # any failure = fail-safe defer, never crash
    memo[oid] = res
    return res


def monitor_pending_orders(btc_price):
    """Cross-process-locked wrapper (bug_hunter F1): the pipeline's 1-min
    caller and the watchdog's 30-min caller share this state file — the
    entire read→claim→write section runs under one exclusive flock."""
    try:
        lf = _acquire_pending_lock()
    except OSError as e:
        # LOW-1 (bug_hunter): unusable lock path must degrade like the
        # corrupt-state path (fail-closed, cycle continues) — not raise
        # into the pipeline step / whole watchdog cycle.
        log(f"pending state lock unusable — cycle skipped FAIL-CLOSED: {e}",
            "ERROR")
        return []
    try:
        return _monitor_pending_orders_impl(btc_price)
    finally:
        try:
            _release_pending_lock(lf)
        except OSError:
            pass


def _monitor_pending_orders_impl(btc_price):
    """Internal stop-limit orders: monitor trigger prices, alert + execute.

    Flow: order armed in pending_orders.json → watchdog cycle detects price
    cross → URGENT steer emitted (local alert) with action payload →
    execute_safe_actions (autopilot mode ONLY) places the trade via
    brain.py trade add — the regular path, WITHOUT --manual, so the vacation
    pause still gates execution. One-shot: fires once, never re-arms.

    Config format: {"orders": [{"id", "coin", "direction": "long"|"short",
        "trigger": "above"|"below", "trigger_price", "amount_usdt", "leverage",
        "sl", "target", "confidence", "note"}]}
    """
    steers = []
    if btc_price is None or btc_price <= 0:
        return steers
    if not os.path.exists(PENDING_ORDERS_CONFIG):
        return steers
    try:
        with open(PENDING_ORDERS_CONFIG) as f:
            cfg = json.load(f)
    except Exception as e:
        log(f"pending orders config unreadable: {e}", "WARN")
        return steers
    if not isinstance(cfg, dict) or not isinstance(cfg.get("orders"), list):
        log('pending orders config malformed: expected {"orders": [...]} — skipping', "WARN")
        return steers
    # Local price map for multi-coin orders (spin-off 2026-11-10) —
    # each order compares against its OWN coin's price.
    try:
        with open(os.path.join(HERMES_DATA, 'prices.json')) as f:
            _prices = json.load(f).get('prices', {}) or {}
    except Exception:
        _prices = {}
    state = _load_orders_state()
    if state is None:
        # F1 fail-closed: one-shot memory unreadable — firing now risks
        # re-firing every crossed order. Abort; next healthy cycle recovers.
        log("pending orders state UNREADABLE (corrupt) — skipping cycle "
            "FAIL-CLOSED until a writer repairs it", "ERROR")
        return steers
    changed = False
    # F3 (agent-2): waiting-state hygiene — first_break/retested/rejected
    # never reclaimed age out after 7d and re-qualify from scratch (the
    # CONFIG order persists; only the wait-state is dropped). one-shot
    # guards (fired/error/triggered) are NEVER pruned — double-fire
    # safety stays. 71 entries were live at audit, oldest 2026-10-18.
    # Gated on CAN_PERSIST (agent-1's call): dry-run must not reset a
    # retested rung (a non-authoritative mode deciding entries) nor
    # force changed=True (a write failure then drops that cycle's steers
    # — hiding the very steers dry-run exists to show). N1: the whole
    # prune sits in try/except — a non-numeric ts (the orphan alert
    # invites hand-edits of this file) must never kill the monitor
    # cycle (armed rungs stop firing = the original incident class).
    if PENDING_ORDERS_CAN_PERSIST:
        _now = time.time()
        # N1 refinement: the age check is PER-ENTRY — one corrupt ts
        # (the orphan alert invites hand-edits) skips that entry only,
        # never the whole prune (an all-or-nothing guard would silently
        # disable hygiene after the first bad row). Candidates are
        # materialized first: deleting from state during iteration of a
        # live view would RuntimeError.
        for _pk, _pv in [(k, v) for k, v in state.items()
                         if isinstance(v, dict)
                         and v.get("status") in ("first_break", "retested",
                                                 "rejected")]:
            try:
                if (_now - float(_pv.get("ts") or 0)) <= 7 * 86400:
                    continue
            except (TypeError, ValueError):
                log(f"waiting-state {_pk}: non-numeric ts — kept (not "
                    f"prunable)", "WARN")
                continue
            del state[_pk]
            changed = True
            log(f"pending order {_pk}: waiting-state pruned after 7d "
                f"without reclaim — re-qualifies fresh (config order "
                f"persists)")
    seen_ids = set()
    serial_claimed = False   # one serial-ladder rung fires per cycle
    _mom_memo = {}           # E1: one momentum-confirm query set per oid per cycle
    for order in cfg["orders"]:
        # Per-order isolation: a malformed entry skips itself, never the cycle
        try:
            if not isinstance(order, dict):
                log(f"pending order entry not a dict — skipping: {order!r}", "WARN")
                continue
            oid = order.get("id")
            if not oid or not isinstance(oid, str):
                log("pending order missing string id — skipped", "WARN")
                continue
            if oid in seen_ids:
                log(f"pending order duplicate id '{oid}' — second entry skipped", "WARN")
                continue
            prev = state.get(oid)
            if isinstance(prev, dict) and prev.get("status") in ("triggered", "fired", "error"):
                # One-shot: already handled. But surface ORPHANED triggers —
                # 'triggered' means the emit happened and execution never
                # completed (process died mid-cycle). No staleness recovery
                # automation: a re-fire could double-trade; the CEO decides
                # by deleting the state entry to re-arm.
                if prev.get("status") == "triggered":
                    age_min = (time.time() - float(prev.get("ts") or 0)) / 60
                    if age_min > 15:
                        steers.append({
                            "severity": "urgent",
                            "category": "pending_order",
                            "title": f"ORPHANED ORDER {oid}: triggered {age_min:.0f}min ago, never executed",
                            "detail": (f"Order {oid} triggered but no trade was placed "
                                       f"(watchdog likely died mid-cycle). Delete its entry "
                                       f"in pending_orders_state.json to re-arm it."),
                            "trade_id": None,
                            "auto_executable": False,
                        })
                continue
            coin = order.get("coin", "BTC")
            # Multi-coin support (spin-off 2026-11-10): every order is
            # monitored against ITS OWN coin's local price — never BTC's.
            px = float(_prices.get(coin) or 0)
            if px <= 0:
                # prices.json covers the dashboard universe only (HYPE — the
                # jup mirror's biggest coin — is absent): fall back to the
                # coin's latest CLOSED 1m candle (local DB, data-source rule)
                try:
                    import sqlite3 as _sq
                    _c = _sq.connect(f"file:{HERMES_DATA}/candles.db?mode=ro",
                                      uri=True)
                    _cur = _c.cursor()
                    _cur.execute("SELECT close FROM candles_1m WHERE token=? "
                                 "AND is_closed=1 ORDER BY ts DESC LIMIT 1",
                                 (coin,))
                    _r = _cur.fetchone()
                    _c.close()
                    px = float(_r[0]) if _r else 0.0
                except Exception:
                    px = 0.0
            if px <= 0:
                if coin == "BTC":
                    px = btc_price          # last-resort fallback
                else:
                    log(f"pending order {oid}: no local price for {coin} — skipped", "WARN")
                    continue
            direction = order.get("direction")
            if direction not in ("long", "short"):
                log(f"pending order {oid}: direction {direction!r} not 'long'/'short' — skipped", "WARN")
                continue
            trigger = order.get("trigger")
            if trigger not in ("above", "below"):
                log(f"pending order {oid}: trigger {trigger!r} not 'above'/'below' — skipped", "WARN")
                continue
            try:
                trigger_price = float(order.get("trigger_price"))
                sl = float(order.get("sl"))
                target = float(order.get("target"))
                amount = float(order.get("amount_usdt"))
                leverage = int(order.get("leverage", 1))
                confidence = float(order.get("confidence", 65))
            except (TypeError, ValueError):
                log(f"pending order {oid}: non-numeric price/sl/target/amount/leverage/confidence — skipped", "WARN")
                continue
            # NaN/inf pass plain >0 guards — reject explicitly (bug_hunter GAP-1)
            if not all(math.isfinite(v) for v in (trigger_price, sl, target, amount, confidence)):
                log(f"pending order {oid}: non-finite value (NaN/inf) — skipped", "WARN")
                continue
            if min(trigger_price, sl, target, amount) <= 0:
                log(f"pending order {oid}: all values must be > 0 — skipped", "WARN")
                continue
            if not (1 <= leverage <= 10):
                log(f"pending order {oid}: leverage {leverage} outside 1-10 — skipped", "WARN")
                continue
            # Shape sanity: SL on loss side of trigger, target on profit side
            if direction == "long" and not (sl < trigger_price < target):
                log(f"pending order {oid}: LONG shape wrong (need sl < trigger < target) — skipped", "WARN")
                continue
            if direction == "short" and not (target < trigger_price < sl):
                log(f"pending order {oid}: SHORT shape wrong (need target < trigger < sl) — skipped", "WARN")
                continue
            # ID claimed only after FULL validation — a malformed first copy
            # must not poison a valid duplicate (bug_hunter sideways find)
            seen_ids.add(oid)
            crossed = (px >= trigger_price) if trigger == "above" \
                else (px <= trigger_price)
            # ── MULTI-TOUCH ENTRY + NO-BURN, TWO STYLES (CEO 2026-11-20):
            # RETEST style (structure rungs — the hammered-level theory):
            #   cross#1 -> first_break (NEVER fills) -> reclaim ->
            #   retested -> cross#2 = fill (the failed-retest entry, §11).
            #   rejected (brain veto) -> reclaim -> retested (no burn).
            # CONTINUATION style (fresh-air rungs, entry_style flag):
            #   fills ON CROSS — price x0.997 is AIR, there is no prior
            #   level to reclaim, so the retest-wait starves it in a
            #   rock-fall (58736: first_break 18:45, price 58162, zero
            #   fills — CEO: 'BTC falling like a rock, make this work').
            #   #17004's sin was the arbitrary 0.6% STOP, not the fill —
            #   continuation rungs carry structure stops (conviction).
            _cont = order.get("entry_style") == "continuation"
            _st_prev = state.get(oid)
            _ps = _st_prev.get("status") if isinstance(_st_prev, dict) else None
            # F-1: per-order, before ANY branch — a rung arriving at the
            # retested hook with 'retested' state from a PRIOR cycle never
            # passes the first_break branch, so an in-branch init would
            # NameError there (caught by per-order isolation = silent
            # no-fill, which is how group-1's re-cross broke again).
            _escaped = False
            if _ps == "rejected":
                if crossed:
                    continue
                if PENDING_ORDERS_CAN_PERSIST:   # F4: dry-run never mutates
                    state[oid] = _status_entry(
                        oid, state, status="retested", ts=time.time(),
                        price=trigger_price)
                    changed = True
                log(f"pending order {oid}: rejected rung retested after "
                    f"trigger reclaim (no-burn) — armed for the re-cross")
                continue
            if _ps == "first_break" and not _cont:
                if not crossed:
                    if PENDING_ORDERS_CAN_PERSIST:   # F4
                        state[oid] = _status_entry(
                            oid, state, status="retested", ts=time.time(),
                            price=trigger_price)
                        changed = True
                    log(f"pending order {oid}: level reclaimed after first "
                        f"break — armed for the re-cross (multi-touch)")
                    # E3 BOUNCE SHADOW (deep ruling 2026-11-22 — shadow
                    # only, flip to live only with CEO approval after 7d):
                    # the poke-through never confirmed AND closed back
                    # inside the level = the level REJECTED it = the
                    # bounce candidate (the opposite side at this level).
                    # Log-only; fail-off if the constant is missing.
                    # D1 retest-fade stays parked — this is level
                    # behavior only.
                    try:
                        import hermes_constants as _hc3
                        if getattr(_hc3, "BOUNCE_SHADOW_ENABLED", False):
                            _b_side = ("LONG"
                                       if str(direction).lower() == "short"
                                       else "SHORT")
                            log(f"[BOUNCE-SHADOW] would-fill {_b_side} @ "
                                f"{trigger_price:g} (rung {direction} poke "
                                f"unconfirmed + closed back inside = "
                                f"rejection), stop beyond level, size "
                                f"{order.get('amount_usdt')} USD "
                                f"{order.get('leverage')}x", "INFO")
                    except Exception:
                        pass   # shadow must never affect the fill path
                    continue
                # STRAIGHT-LINE ESCAPE (CEO takeoff thesis 2026-11-20:
                # 'when btc takes off it will prob do so in a straight
                # line, all the way back to 70k, 80k and beyond — be
                # ready'): price ran MULTI_TOUCH_ESCAPE_PCT past the level
                # WITHOUT ever reclaiming = the retest isn't coming (the
                # rare slice the ~70% retest stat leaves out). Qualify the
                # entry (retested) and fill instead of starving — the
                # 58736-class death on a one-way move, both directions.
                # E1 MOMENTUM CONFIRM (CEO 2026-11-22): checked BEFORE the
                # escape — a displaced close qualifies to fill without the
                # full 0.5% distance. Escape keeps working exactly as today
                # with NO confirmation requirement (0.5% ≈ 3.4×ATR15 — it IS
                # displacement) and needs no data, so it still fires when
                # ATR/candle data is missing (defer → escape still checked).
                _mom = _momentum_confirm(oid, coin, direction, trigger_price,
                                         _mom_memo)
                if _mom is True:
                    _ps = "retested"   # confirmed → qualify, fall through → fill
                else:
                    try:
                        import hermes_constants as hc
                        _esc = float(hc.MULTI_TOUCH_ESCAPE_PCT)
                    except Exception:
                        _esc = 0.5
                    if ((direction == "long"
                         and px >= trigger_price * (1 + _esc / 100.0)) or
                            (direction == "short"
                             and px <= trigger_price * (1 - _esc / 100.0))):
                        log(f"pending order {oid}: STRAIGHT-LINE escape "
                            f"({_esc:.2f}% past the level, no retest) — "
                            f"qualifying to fill")
                        _ps = "retested"   # fall through below → the fill
                        # F-1 (agent-6 HIGH): the escape IS the
                        # displacement (0.5% ≈ 3.4xATR15) — Hook 2's
                        # memoized re-confirm must not block it (the memo
                        # returns the same False/DEFER the escape already
                        # routed around → 'qualifying' logged every cycle,
                        # never filled).
                        _escaped = True
                    else:
                        if _mom is _MOM_DEFER:
                            log(f"pending order {oid}: momentum confirm "
                                f"data missing — fill deferred (fail-safe)",
                                "WARN")
                        continue
            if _ps == "first_break" and _cont:
                _ps = None    # legacy continuation rung (armed pre-flag)
            if _ps == "retested":
                if not crossed:
                    continue
                # cross#2 — E1 (CEO 2026-11-22): fill only on confirmed
                # displacement. Crossed but NOT confirmed → stay retested,
                # no burn (a later confirmed close fills). Escape-qualified
                # fills skip the re-confirm (F-1: the escape already proved
                # displacement by distance).
                if not _escaped:
                    _mom = _momentum_confirm(oid, coin, direction,
                                             trigger_price, _mom_memo)
                    if _mom is False:
                        continue
                    if _mom is _MOM_DEFER:
                        log(f"pending order {oid}: momentum confirm "
                            f"data missing — fill deferred (fail-safe)",
                            "WARN")
                        continue
                # True / flag-off / escape — fall through = the fill
            elif crossed:
                _mom = _momentum_confirm(oid, coin, direction, trigger_price,
                                         _mom_memo)
                if not _cont:
                    if _mom is True:
                        pass   # E1 confirmed fresh cross → fill (the
                               # confirmation substitutes for the retest wait)
                    else:
                        # not confirmed / flag off → today's behavior exactly
                        # (first_break, no fill); data missing → defer log
                        # too (treated as not-confirmed, state still advances
                        # so the escape below stays reachable).
                        if _mom is _MOM_DEFER:
                            log(f"pending order {oid}: momentum confirm "
                                f"data missing — fill deferred (fail-safe)",
                                "WARN")
                        if PENDING_ORDERS_CAN_PERSIST:   # F4
                            state[oid] = _status_entry(
                                oid, state, status="first_break",
                                ts=time.time(), price=trigger_price)
                            changed = True
                        log(f"pending order {oid}: FIRST break seen — no fill "
                            f"(multi-touch: wait for reclaim + re-cross)")
                        continue
                else:
                    # continuation + crossed — E1: fill only on confirmed
                    # displacement. Unconfirmed → state first_break (no
                    # burn: falls back to the reclaim → re-cross path; the
                    # legacy first_break→None line above keeps it retrying).
                    if _mom is True or _mom is _MOM_OFF:
                        pass   # confirmed / legacy flag-off → fall through = fill
                    else:
                        if _mom is _MOM_DEFER:
                            log(f"pending order {oid}: momentum confirm "
                                f"data missing — fill deferred (fail-safe)",
                                "WARN")
                        else:
                            log(f"pending order {oid}: continuation cross "
                                f"unconfirmed (displacement < K×ATR) — "
                                f"falls back to retest-wait")
                        if PENDING_ORDERS_CAN_PERSIST:   # F4
                            state[oid] = _status_entry(
                                oid, state, status="first_break",
                                ts=time.time(), price=trigger_price)
                            changed = True
                        continue
                # crossed + confirmed → fall through = the fill
            if crossed and (str(oid).startswith("btc-auto-")
                            or order.get("serial") is True):
                # DIRECTION-AWARE STACKING (CEO 2026-11-21: 'if it fires
                # and another btc trade is open, will it add to the
                # position? it should, same for the long side'). The old
                # stay-until-flat guard (2026-11-10 lesson: two AUTO
                # shorts fired 1min apart → 2× exposure stopped −3.80%×2
                # on one spike) is overridden for SAME-direction adds:
                #   flat            → fire (as always)
                #   same direction  → FIRE AS ADD (the CEO add path)
                #   opposite dir    → still waits (netting would close a
                #                      live trade = violates the stay-in
                #                      doctrine; no accidental flips)
                # RIP-CLIMAX GATES (CEO formalized 2026-11-23): the
                # ladder rip-fill defers when the momentum context says
                # climax — the rung stays armed, the fill waits for the
                # confirmation (the close above the peak = leg3), the
                # fresh breakout, or the cool-off. btc-ceo hand-arms are
                # out of scope (T's explicit orders).
                if str(order.get('id', '')).startswith('btc-auto'):
                    _gv, _gp = {}, {}
                    try:
                        # get_ab_variant(test_name, direction) — the call
                        # shape below. get_cached_ab_variant(token,
                        # direction, test_name) needs a 3rd arg: the
                        # 2-arg call TypeError'd into this except on
                        # EVERY cycle → no arm, control params only, no
                        # stamp (the whole A/B silently inert).
                        from hermes_ab_utils import get_ab_variant as _gav
                        _gv = _gav('rung_fill_governor', direction) or {}
                        _gp = _gv.get('params') or {}
                    except Exception as _gerr:
                        # visible, not silent: the old bare except hid the
                        # TypeError above for the whole first day
                        log(f"pending order {oid}: A/B arm draw failed "
                            f"({type(_gerr).__name__}: {_gerr}) — control "
                            f"params (no arm stamp)", "WARN")
                        _gv, _gp = {}, {}
                    _z0 = (state.get(oid) or {}).get('z_defer_ts')
                    _z_el = ((time.time() - float(_z0)) / 60.0
                             if _z0 else None)
                    _defer, _why = _rip_climax_defer(
                        coin, px, params=_gp, z_elapsed_min=_z_el,
                        escape_bypass_ok=bool(_gp.get('escape_bypass'))
                        and _escaped)
                    if _defer:
                        log(f"pending order {oid}: RIP-CLIMAX defer — "
                            f"{_why}; rung stays armed (the fill waits "
                            f"for the confirmation/cool-off)"
                            + (f" [arm {_gv.get('id')}]"
                               if _gv.get('id') else ""), "INFO")
                        if _why.startswith("z-tier"):
                            # the arm's cool-off clock (v2/v3: 30min) —
                            # stamped ONCE at the FIRST z-defer: a refresh
                            # on every deferred cycle keeps elapsed ≈ one
                            # cycle (60s), so z_cooloff_min could never
                            # expire and the arm's bound was dead. Keeps
                            # the rung's status, adds only the ts.
                            _zst = state.get(oid) or {}
                            if not _zst.get("z_defer_ts"):
                                state[oid] = {**_zst,
                                              "z_defer_ts": time.time()}
                                changed = True
                        continue
                    if _gv.get("id"):
                        order["_ab_arm"] = _gv["id"]   # the deciding
                        # arm rides the order dict into the exec stamp
                # Throttle: serial one-rung-per-cycle below keeps adds to
                # one per cycle even on a straight slice.
                try:
                    import psycopg2
                    from _secrets import BRAIN_PASSWORD, BRAIN_HOST
                    _c = psycopg2.connect(host=BRAIN_HOST, dbname="brain",
                                          user="postgres",
                                          password=BRAIN_PASSWORD,
                                          connect_timeout=5)
                    _cur = _c.cursor()
                    # F-2 (agent-9): LIMIT 1 without ORDER BY sampled a
                    # nondeterministic leg when stacked same-direction
                    # rows exist — the gate could see a winning row and
                    # approve an add to a net-underwater stack. id ASC =
                    # the LEADING row = the original trade (the CEO's
                    # 'we are in a trade and it is winning' question).
                    _cur.execute(
                        "SELECT id, direction, pnl_pct FROM trades WHERE "
                        "token=%s AND status='open' "
                        "AND (signal IS NULL OR signal NOT LIKE '%%-hedge') "
                        "ORDER BY id ASC "
                        "LIMIT 1", (coin,))
                    _open = _cur.fetchone()
                    # F-3 (agent-3): MAX_OPEN_POSITIONS exists but nothing
                    # read it on this path — the keeper self-replenishes
                    # rungs, so the add count was bounded only by margin.
                    # Enforce the constant as the aggregate stack cap.
                    # HEDGE: '-hedge' twins are shadow/invisible to gating.
                    _cur.execute(
                        "SELECT COUNT(*) FROM trades WHERE token=%s AND "
                        "status='open' "
                        "AND (signal IS NULL OR signal NOT LIKE '%%-hedge')", (coin,))
                    _open_count = int(_cur.fetchone()[0] or 0)
                    # D3 heat numerator (all open rows, all coins —
                    # portfolio heat, not per-coin): MARGIN basis as of
                    # 2026-11-22 — amount_usdt IS notional
                    # (hyperliquid_exchange:854), so divide by leverage.
                    # The notional form bound at ONE open position (dark
                    # ladder): heat read 0.70 vs cap 0.15 with a single
                    # 11.10×10 row → HEAT-DEFER on every fill (28×/day
                    # verified). Revert = restore SUM(amount_usdt).
                    _cur.execute(
                        "SELECT COALESCE(SUM(amount_usdt/NULLIF(leverage,0)),0) "
                        "FROM trades WHERE status='open' "
                        "AND (signal IS NULL OR signal NOT LIKE '%-hedge')")
                    _heat_margin = float(_cur.fetchone()[0] or 0)
                    _cur.close()
                    _c.close()
                except Exception as _qerr:
                    # F-1 (agent-3): a DB error must NOT blind-fire. The
                    # widened --force belt turned the old fail-open (dup
                    # REJECT = safe) into a blind add / NETTING fill if
                    # brain's DB is up while ours is down. Defer one
                    # cycle instead — a 60s hiccup costs nothing.
                    log(f"pending order {oid}: open-position query "
                        f"failed ({type(_qerr).__name__}) — deferring one "
                        f"cycle (fail-safe, no blind add)", "WARN")
                    continue
                try:
                    _max_open = int(
                        __import__("hermes_constants").MAX_OPEN_POSITIONS)
                except Exception:
                    _max_open = 6
                if _open_count >= _max_open > 0:
                    log(f"pending order {oid}: {_open_count} {coin} rows "
                        f"open >= MAX_OPEN_POSITIONS({_max_open}) — add "
                        f"deferred (F-3 aggregate cap)", "INFO")
                    continue
                # D3 HEAT GATE (CEO deep-run 2026-11-21 ruling GO; formula
                # re-based to MARGIN 2026-11-22): heat = Σ open
                # (amount_usdt/leverage) / account_value — the notional form
                # bound at ONE open position (dark ladder: 0.70 vs 0.15 cap
                # with a single row), so the numerator is margin now (revert
                # = restore SUM(amount_usdt)). Cap = MAX_PORTFOLIO_HEAT (0.15
                # — unchanged, its FIRST reader). Ladder auto-fills only
                # (btc-auto-*); hand-arms bypass (the DailyFillCap-manual
                # pattern). DEFER on breach AND on any equity-read failure
                # (fail-safe — no blind add). Heat logs every evaluation for
                # calibration (the ruling's metric: calibrate the cap if it
                # binds >2×/day).
                if str(oid).startswith("btc-auto-"):
                    try:
                        from hermes_constants import MAX_PORTFOLIO_HEAT
                        from hyperliquid_exchange import get_account_value_curl
                        _eq = get_account_value_curl()
                        if isinstance(_eq, dict):
                            _eqv = float(_eq.get("account_value") or 0)
                        else:
                            _eqv = float(_eq or 0)
                        _heat = (_heat_margin / _eqv) if _eqv > 0 else None
                        log(f"pending order {oid}: heat="
                            f"{_heat if _heat is None else round(_heat, 4)} "
                            f"(margin={_heat_margin:.2f} equity={_eqv:.2f} "
                            f"cap={MAX_PORTFOLIO_HEAT}) D3 calibration", "INFO")
                        if _heat is None:
                            log(f"pending order {oid}: equity read failed — "
                                f"heat defer (fail-safe, no blind add)", "WARN")
                            continue
                        if _heat > MAX_PORTFOLIO_HEAT:
                            log(f"pending order {oid}: HEAT-DEFER heat="
                                f"{_heat:.4f} cap={MAX_PORTFOLIO_HEAT} — add "
                                f"deferred one cycle (D3)", "INFO")
                            continue
                    except Exception as _herr:
                        log(f"pending order {oid}: heat gate error "
                            f"({type(_herr).__name__}) — deferring one cycle "
                            f"(fail-safe)", "WARN")
                        continue
                if _open:
                    _open_dir = str(_open[1] or "").lower()
                    if _open_dir == str(direction or "").lower():
                        # ADD-TO-WINNERS (CEO 2026-11-23, clarified: "if
                        # we are in a trade and the trade is winning, and
                        # a rung fires — we should be adding. if a trade
                        # is losing then we shouldn't add and double
                        # down"). The open trade must be IN PROFIT
                        # (pnl_pct > 0, the open-row unleveraged
                        # price-%); underwater or unknown → defer: the
                        # rung stays armed (no state burn), fills
                        # normally once flat, or adds once green. The
                        # CEO notes the losing case is rare (a loser
                        # usually stops out before the next rung trips)
                        # — the gate is cheap and absolute.
                        try:
                            _pnl = float(_open[2] or 0)
                        except (TypeError, ValueError, IndexError):
                            _pnl = 0.0   # short/odd row = unknown → defer
                        if _pnl > 0:
                            log(f"pending order {oid}: {coin} #{_open[0]} "
                                f"{_open_dir} open and WINNING "
                                f"(pnl {_pnl:+.2f}%) — firing as ADD "
                                f"(add-to-winners, both sides)", "INFO")
                            # D2.3: the ADD carries the band flag so
                            # brain re-applies the RSI band first-entry
                            # --prearmed skips (explicit flag > implicit
                            # DB check — no race, per the ruling's
                            # evidence #8).
                            order["prearmed_add"] = True
                            # RIP-ADD EXEMPTION (CEO 2026-11-23: "as it
                            # rips through we should be adding" — the
                            # straight-up mode refuted by three band
                            # rejections at RSI 77-91 in one rip): an
                            # ESCAPE-qualified fill (0.5% straight-line =
                            # displacement proven by distance) carries
                            # band_exempt so brain skips the LONG-add
                            # RSI ceiling. The KNIFE (short <35) is never
                            # exempt — BANANA stands. Scope: the escape
                            # cycle only (_escaped is per-cycle; a later
                            # E1-only fill correctly loses the flag).
                            if _escaped:
                                order["band_exempt"] = True
                                log(f"pending order {oid}: rip-add "
                                    f"band exemption attached (escape-"
                                    f"qualified, ceiling skipped)", "INFO")
                            # fall through → steer (exec gets --force)
                        else:
                            log(f"pending order {oid}: {coin} #{_open[0]} "
                                f"{_open_dir} open NOT in profit "
                                f"(pnl {_pnl:+.2f}%) — add deferred, rung "
                                f"stays armed (no double-down on a loser)",
                                "INFO")
                            continue
                    else:
                        log(f"pending order {oid}: {coin} #{_open[0]} "
                            f"opposite {_open_dir} open — stays armed (no "
                            f"netting: stay-in doctrine)", "INFO")
                        continue
            if crossed:
                # S1 ANTI-BOUNCE (bug_hunter): the gate MUST sit here —
                # BEFORE the one-shot 'triggered' burn below. That burn
                # is terminal (the monitor skips 'triggered' forever,
                # then raises a 15-min orphan alert), so a defer after
                # it would kill the rung instead of deferring it. Here
                # state stays untouched → the rung retries next cycle,
                # back at the break. Before the serial claim too: a
                # deferred rung must not consume the one-per-cycle slot.
                if _s1_gate(order) is not None:
                    continue
                if order.get("serial") is True:
                    # ONE serial rung per cycle (ladder integrity: with all
                    # rungs crossed while flat, emission must still be
                    # sequential — else 3 rungs merge into 3x via --force).
                    # The flat-gate above sequences the REMAINING rungs
                    # across cycles (rung-after-rung as each closes).
                    if serial_claimed:
                        log(f"pending order {oid}: serial rung deferred — "
                            f"one rung per cycle", "INFO")
                        continue
                    serial_claimed = True
                note = str(order.get("note", ""))
                steers.append({
                    "severity": "urgent",
                    "category": "pending_order",
                    # :g not :.4g — 4 sig-figs rendered 81025 as '8.102e+04'
                    "title": f"PENDING ORDER {oid}: {coin} {direction.upper()} @ {trigger_price:g}",
                    "detail": (f"Trigger hit: {coin} {px:g} crossed {trigger} "
                               f"{trigger_price:g}. Executing {direction} {amount:.2f} USDT "
                               f"{leverage}x, SL {sl:g}, TP {target:g}. {note}"),
                    "trade_id": None,
                    "auto_executable": True,
                    "action": {"type": "execute_order", "order": {
                        "id": oid, "coin": coin, "direction": direction,
                        "trigger_price": trigger_price, "amount_usdt": amount,
                        "leverage": leverage, "sl": sl, "target": target,
                        "confidence": confidence,
                        "note": note,
                        # F2 (bug_hunter HIGH): the rebuilt payload DROPPED
                        # this key — the dynamic_sl bridge at the fire path
                        # never ran (live #16831 got the premature BE-LOCK).
                        # None when absent (is False check stays correct).
                        "dynamic_sl": order.get("dynamic_sl"),
                        # D2.3 (CEO deep-run 2026-11-21): the band flag —
                        # rebuilt payload must carry it or the ADD loses
                        # the gate (the F2 dropped-key class).
                        "prearmed_add": order.get("prearmed_add"),
                        # F-2 (agent-11 LOW): only the ESCAPE context
                        # exempts brain's ceiling — the config's
                        # band_exempt key is the §17 PLACEMENT
                        # exemption (a different meaning) and must not
                        # ride along to the fill.
                        "band_exempt": bool(_escaped),
                        # Per-order trail profile (CEO 2026-11-09) — same
                        # bridging rule: payload carries them or they're lost.
                        "skip_be_lock": order.get("skip_be_lock"),
                        "giveback_pct": order.get("giveback_pct"),
                        "min_lock_pct": order.get("min_lock_pct"),
                        # F2-class (bug_hunter HIGH): the rebuilt payload
                        # is the ONLY dict the exec ever sees (both callers
                        # pass action["order"]) — without this key the
                        # gate site's _ab_arm died here and NO fill was
                        # ever stamped --experiment / --exp-metadata-json.
                        "_ab_arm": order.get("_ab_arm"),
                    }}
                })
                if PENDING_ORDERS_CAN_PERSIST:
                    state[oid] = {"status": "triggered", "price": px, "ts": time.time()}
                    changed = True
                else:
                    # recommend/--dry-run: steer shown but order NOT burned —
                    # stays armed for autopilot
                    log(f"pending order {oid} trigger seen (recommend/dry-run — "
                        f"not persisted, order stays armed)")
        except Exception as e:
            log(f"pending order entry error (skipped, cycle continues): {e}", "WARN")
            continue
    if changed:
        try:
            atomic_write_json(PENDING_ORDERS_STATE, state)
        except Exception as e:
            # HIGH (bug_hunter): executing an unpersisted trigger = the next
            # cycle re-fires it → double trade. Drop ALL steers; the order
            # stays armed and fires cleanly once state writes work again.
            log(f"pending order state write failed: {e} — dropping "
                f"{len(steers)} steer(s) to prevent double execution", "ERROR")
            return []
    return steers


def _execute_pending_order(order):
    """Cross-process-locked wrapper (bug_hunter F1): claim→fire state
    transitions from both the pipeline and watchdog callers serialize on
    the same flock as the monitor."""
    oid = order.get("id", "?") if isinstance(order, dict) else "?"
    try:
        lf = _acquire_pending_lock()
    except OSError as e:
        # LOW-1: degrade fail-closed, never raise into the cycle
        log(f"AUTO-EXEC {oid}: lock unusable — refusing to trade FAIL-CLOSED: {e}",
            "ERROR")
        return {"type": "pending_order", "order_id": oid,
                "auto_executed": False,
                "hl_result": f"error: lock unusable ({e})"}
    try:
        return _execute_pending_order_impl(order)
    finally:
        try:
            _release_pending_lock(lf)
        except OSError:
            pass


def _sixty_min_extreme(token):
    """(low, high) over the last 60 closed 1m bars — the S1 retrace /
    B3 provenance window. None when no data (fail-open callers guard)."""
    import sqlite3 as _sq
    con = _sq.connect(
        f"file:{os.path.join(HERMES_DATA, 'candles.db')}?mode=ro", uri=True)
    try:
        cur = con.cursor()
        cur.execute(
            "SELECT MIN(low), MAX(high) FROM (SELECT low, high FROM "
            "candles_1m WHERE token=? AND is_closed=1 ORDER BY ts DESC "
            "LIMIT 60)", (token,))
        lo, hi = cur.fetchone()
        return (float(lo), float(hi)) if lo is not None and hi is not None else None
    finally:
        con.close()


def _stamp_fill_context(trade_id, order):
    """B3 FILL-CONTEXT PROVENANCE (own-conclusions r1+r2, 2026-12-04 —
    the #17227 gap: metadata was backfilled thin, so the fab-trade's
    provenance had to be reconstructed from rotated logs by hand).

    Stamps the fill's break-vs-bounce context into _signal_metadata:
      fc_extreme_pct    % price sits off the 60-min extreme (SHORT:
                        above the low, LONG: below the high) — the S1
                        retrace metric, logged for the 7d shadow replay
      fc_swing_hi/lo_pct  distance to the last CONFIRMED 15m swings
                        (both sides, direction-agnostic replay)
      fc_relevels       §17 re-level count carried in the rung's note
                        (the churn the r1 audit measured at ~40)
    The 1m RSI is already present (rsi_14 via brain's candles_1m
    backfill). Additive jsonb merge — no key overwrites, zero
    behavior. Fail-open: any failure logs and returns, never blocks
    the fill state.
    """
    import sqlite3 as _sq
    conn = None
    try:
        conn = get_db()
        if not conn:
            return
        cur = conn.cursor()
        cur.execute("SELECT entry_price FROM trades WHERE id=%s", (trade_id,))
        row = cur.fetchone()
        if not row or row[0] is None:
            return
        px = float(row[0])
        side = str(order.get("direction") or "").lower()
        token = str(order.get("coin") or "BTC")
        fields = {"fc_relevels": str(order.get("note") or "").count("§17 re-level")}
        _ext = _sixty_min_extreme(token)          # shared with the S1 gate
        if _ext and px > 0:                        # px<=0 → count-only stamp, never ZeroDivision
            lo60, hi60 = _ext
            if side == "short":
                fields["fc_extreme_pct"] = round((px - lo60) / lo60 * 100, 4)
            elif side == "long":
                fields["fc_extreme_pct"] = round((hi60 - px) / hi60 * 100, 4)
        con = _sq.connect(
            f"file:{os.path.join(HERMES_DATA, 'candles.db')}?mode=ro", uri=True)
        try:
            c2 = con.cursor()
            c2.execute(
                "SELECT low, high FROM candles_15m WHERE token=? "
                "AND is_closed=1 ORDER BY ts DESC LIMIT 150", (token,))
            rows15 = c2.fetchall()[::-1]          # ascending
            lows = [float(r[0]) for r in rows15]
            highs = [float(r[1]) for r in rows15]

            def _last_confirmed(vals, want_max, lb=3):
                hit = None
                for i in range(lb, len(vals) - lb):
                    w = vals[i - lb:i + lb + 1]
                    if (vals[i] == max(w)) if want_max else (vals[i] == min(w)):
                        hit = vals[i]
                return hit

            sw_hi = _last_confirmed(highs, True)
            sw_lo = _last_confirmed(lows, False)
            if px > 0 and sw_hi:
                fields["fc_swing_hi_pct"] = round((sw_hi - px) / px * 100, 4)
            if px > 0 and sw_lo:
                fields["fc_swing_lo_pct"] = round((px - sw_lo) / px * 100, 4)
        finally:
            con.close()
        cur.execute(
            "UPDATE trades SET _signal_metadata = "
            "COALESCE(_signal_metadata, '{}'::jsonb) || %s::jsonb "
            "WHERE id = %s", (json.dumps(fields, default=str), trade_id))
        conn.commit()
        log(f"FILL-CONTEXT #{trade_id}: {json.dumps(fields)}")
    except Exception as e:
        log(f"FILL-CONTEXT #{trade_id} stamp failed (non-blocking): {e}", "ERROR")
    finally:
        try:
            if conn:
                conn.close()
        except Exception:
            pass


def _s1_gate(order):
    """S1 ANTI-BOUNCE GATE (own-conclusions r2 re-spec; SHADOW first —
    S1_ENFORCED=False logs would-block/would-let and never blocks).

    SHORT side ONLY, EMA-free: price already ≥0.5% off its 60-min low
    = the bounce started and a fill would chase it (#17237 filled
    +5.8% off the low; the r2 replay: 30 kills, 0 RIDEs, 8 short
    WICKs −$1.19). Returns None to proceed, or the DEFER dict when
    S1_ENFORCED and the retrace qualifies (state untouched → the rung
    retries next cycle, back at the break).
    The long mirror is PROVEN harmful (r2: 4-9 long rides dead) —
    never add it. Fail-open: any failure logs and proceeds.
    """
    oid = order.get("id", "?")
    if str(order.get("direction") or "").lower() != "short":
        # silent by design (longs must never spam) — the mirror is banned
        return None
    try:
        import hermes_constants as _s1
        _px = float(order.get("trigger_price") or 0)
        _ext = _sixty_min_extreme(str(order.get("coin") or "BTC")) if _px else None
        if not (_ext and _px):
            # PRODUCTION-PROBE (2026-12-08): 0 S1 lines since the ship while
            # a qualifying short filled (#17344) — every silent path must
            # speak so the next emit reveals which branch runs.
            log(f"S1 gate {oid}: NO-CONTEXT skip (px={_px} ext="
                f"{'none' if not _ext else 'ok'}) — exec proceeds", "WARN")
            return None
        _lo = _ext[0]
        _rt = (_px - _lo) / _lo * 100.0
        _thr = float(getattr(_s1, 'S1_ANTI_BOUNCE_RETRACE_PCT', 0.5))
        _enf = bool(getattr(_s1, 'S1_ENFORCED', False))
        _blk = _rt >= _thr
        if getattr(_s1, 'S1_SHADOW_LOG', True) or _enf:
            log(f"S1 {'WOULD-BLOCK' if _blk else 'pass'} {oid}: retrace "
                f"{_rt:.3f}% off the 60-min low {_lo:.0f} (trigger "
                f"{_px:.0f}) — {'DEFER (enforced)' if _enf and _blk else 'shadow, exec proceeds'}")
        if _blk and _enf:
            return {"type": "pending_order", "order_id": oid,
                    "auto_executed": False,
                    "hl_result": f"s1 defer: retrace {_rt:.2f}% >= {_thr}%"}
        return None
    except Exception as _s1e:
        log(f"S1 gate {oid}: skipped (non-blocking): {_s1e}", "WARN")
        return None


def _execute_pending_order_impl(order):
    """Place a triggered pending order via brain.py trade add — the regular
    execution path WITHOUT --manual, so vacation pause / kill switch still gate.

    One-shot: state marked fired on success, error on failure (no auto-retry —
    double-fire risk; CEO re-arms explicitly)."""
    import subprocess
    import re as _re
    oid = order.get("id", "?")
    # F1 claim recheck (runs under the wrapper's flock): refuse to trade if
    # the one-shot memory is unreadable (fail-closed) or already consumed —
    # this is the belt to the monitor's suspenders against double-fire.
    _pre_state = _load_orders_state()
    if _pre_state is None:
        log(f"AUTO-EXEC {oid}: state unreadable (corrupt) — refusing to "
            f"trade FAIL-CLOSED", "ERROR")
        return {"type": "pending_order", "order_id": oid,
                "auto_executed": False,
                "hl_result": "error: one-shot state corrupt"}
    _prev = _pre_state.get(oid)
    if isinstance(_prev, dict) and _prev.get("status") in (
            "fired", "error", "rejected", "first_break", "retested"):
        log(f"AUTO-EXEC {oid}: already {_prev.get('status')} — one-shot "
            f"re-entry refused", "WARN")
        return {"type": "pending_order", "order_id": oid,
                "auto_executed": False,
                "hl_result": f"skipped: already {_prev.get('status')}"}
    state = _pre_state                    # same lock hold → use for the write
    try:
        # Cmd build INSIDE try — a KeyError on a bad payload must mark the
        # order error, not escape to the caller (bug_hunter LOW).
        # --force scope (2026-11-10 narrow → 2026-11-21 re-widened for
        # ladder ADDS): btc-ceo-* (CEO tranches) AND btc-auto-ladder-*
        # (the CEO add directive: 'if it fires and another btc trade is
        # open, it should add — same for the long side') get it, so
        # brain's dup-guard permits the same-direction second tranche.
        # The 2026-11-10 lesson (two auto shorts 1min apart → −3.80%×2)
        # is handled by the monitor's DIRECTION-AWARE gate above (flat /
        # same-direction add / opposite waits) + serial one-rung-per-
        # cycle — not by refusing the add. One-shot state + orphan
        # steer-only recovery still prevent double-fires; vacation/
        # kill-switch unaffected (--manual still NOT passed).
        # ponytail: direction re-check not repeated here — the steer is
        # emitted and executed within one pipeline step (seconds); a
        # position flip inside that window would net instead of add
        # (bounded: one rung size). Upgrade path: exec-side direction
        # assert if flips ever show in the log.
        # TAG-SPLIT (CEO Phase1 item3, disposition ai-trader-pending-tag-split
        # due 2026-11-24, shipped early by brain_auditor #293): btc-auto-ladder-*
        # fills tag ai-trader-auto so the auto cohort is judged separately from
        # CEO-armed btc-ceo-*/manual pendings (gate ONLY auto if <40% WR n>=30).
        # Consumers already expect the tag: auto_trader live_attribution
        # (LIKE 'ai-trader-auto%'), manual_exit_manager MANAGED_TAGS, position_manager.
        # --force scope and --prearmed behavior unchanged (id-based, not tag-based).
        _sig = ("ai-trader-auto"
                if str(order.get("id", "")).startswith("btc-auto-")
                else "ai-trader-pending")
        cmd = [
            sys.executable, os.path.join(SCRIPTS_DIR, "brain.py"),
            "trade", "add",
            str(order["coin"]), str(order["direction"]),
            f'{float(order["amount_usdt"]):.2f}', f'{float(order["trigger_price"]):.8g}',
            "--real",
            "--signal", _sig,
            "--strategy", "ai-trader",
            "--confidence", f'{float(order.get("confidence", 65)):.0f}',
            "--leverage", str(int(order["leverage"])),
            "--sl", f'{float(order["sl"]):.8g}',
            "--target", f'{float(order["target"]):.8g}',
        ]
        # A/B stamp: the arm that GATED this fill (set at emit on the
        # same order dict) — brain's exp_metadata lands it in
        # _exp_metadata (provenance) and --experiment lands it in the
        # experiment column, which position_manager's close parses
        # (test:variant) into ab_results — the rung_fill_governor loop
        # closer (the ON CONFLICT upsert at position_manager ~1175).
        if order.get("_ab_arm"):
            cmd.append("--exp-metadata-json")
            cmd.append(json.dumps({"rung_fill_governor":
                                   order["_ab_arm"]}))
            cmd.append("--experiment")
            cmd.append(f"rung_fill_governor:{order['_ab_arm']}")
        if str(order.get("id", "")).startswith(("btc-ceo-",
                                                "btc-auto-ladder-")):
            cmd.append("--force")
        # ALL pending orders are pre-armed structure levels (CEO 2026-11-20:
        # 'we need to catch these shorts' — the knife/floor RSI gates veto
        # every rung in a knife; the rung's own SL + serial/stacking +
        # kill-switch remain the risk controls). brain skips ONLY those
        # two RSI gates for --prearmed.
        cmd.append("--prearmed")
        if order.get("prearmed_add"):
            cmd.append("--prearmed-add")
        if order.get("band_exempt"):
            cmd.append("--band-exempt")   # rip-add: skip the ceiling only
        log(f"AUTO-EXEC pending order {oid}: {' '.join(cmd[4:])}")
        r = subprocess.run(cmd, capture_output=True, text=True, timeout=120,
                           cwd=SCRIPTS_DIR)
        out = (r.stdout or "") + (r.stderr or "")
        success = r.returncode == 0 and "✓ Added trade" in out
        trade_ref = None
        m = _re.search(r"trade #(\d+)", out)
        if m:
            trade_ref = f"#{m.group(1)}"
            if success:
                # B3 provenance stamp (fail-open inside) — see helper
                _stamp_fill_context(int(m.group(1)), order)
        # Update state: fired / rejected / error.
        # no-burn (CEO 2026-11-20 — five rungs burned through the 61500
        # break: 62017/62003/61700/61367/61212 all REJECTED by BANANA
        # knife-35/HARD_FLOOR-45 and consumed as terminal 'error'):
        # brain's explicit REJECTED = the entry gate vetoed and NOTHING
        # opened — that is not an execution failure. Status 'rejected'
        # keeps the rung alive; the monitor re-arms it once price
        # reclaims the trigger (the §11 re-cross with RSI recovered).
        # Taxonomy (F6a, intended scope): ALL pre-open brain rejections
        # — RSI knife/floor, blacklist, vacation/live-trading, delisted,
        # HL_MIN, DUPLICATE, STALE ORPHAN (F6b now carries the marker) —
        # are retryable 'rejected': rejection != failure, and each retries
        # only after a level reclaim (throttled by construction). Only
        # non-marker failures (timeout, API error, tracebacks) stay
        # terminal 'error' — no double-fire (open requires rc==0 + the
        # added-trade line; verified unreachable-by-marker).
        # Reuses `state` loaded at claim time — same lock hold, no reload
        # (F1: interleaved reloads were the race window).
        # F1 (agent-2): bare 'REJECTED' in out is demonstrably broad —
        # mirror_open FAILED-lines, tracebacks quoting a brain REJECTED
        # source line, and incidental warnings all matched. Exact marker:
        # only brain's own gate lines make a rejection retryable.
        _rejected = any(ln.startswith("[brain.py] \u274c REJECTED")
                        for ln in out.splitlines())
        state[oid] = {
            "status": ("fired" if success
                       else ("rejected" if _rejected else "error")),
            "price": order.get("trigger_price"),
            "ts": time.time(),
            "trade": trade_ref,
            "output_tail": out[-400:],
        }
        # Structure-fixed stop (CEO directive 2026-11-09, #16827 lesson):
        # orders armed with "dynamic_sl": false hand SL authority to the
        # watchdog full-analysis tweak (stop stays above break-of-structure
        # so retests don't kick the trade out before the real leg) — the
        # BE/trail stack skips these trades entirely. Flag must live in
        # manual_exit_manager's state too (keyed by TRADE id, not order id).
        # Trail-profile bridge (CEO 2026-11-09): order-config keys cross into
        # manual_exit_manager's state (keyed by TRADE id — its file is keyed
        # differently than this order-id state). dynamic_sl:false = structure-
        # fixed (watchdog tweak owns the SL); skip_be_lock/giveback_pct/
        # min_lock_pct = custom trail profile (retest-surviving riders).
        _profile = {k: order.get(k) for k in
                    ("dynamic_sl", "skip_be_lock", "giveback_pct", "min_lock_pct")
                    if order.get(k) is not None}
        if "dynamic_sl" in _profile:
            state[oid]["dynamic_sl"] = order.get("dynamic_sl")
        if _profile and trade_ref and trade_ref.lstrip('#').isdigit():
            try:
                import manual_exit_manager as _mxm_flag
                # locked_state (BUG-141): load->modify->save must be atomic
                # vs position_manager's per-minute update_trail and
                # turtle_trader's per-minute dynamic_sl refresh — an
                # unlocked save here can drop their keys from the file.
                with _mxm_flag.locked_state():
                    _mstate = _mxm_flag._load_state()
                    _entry = _mstate.get(trade_ref.lstrip('#')) or {}
                    _entry.update(_profile)
                    _entry['ts'] = time.time()
                    _mstate[trade_ref.lstrip('#')] = _entry
                    _mxm_flag._save_state(_mstate)
                log(f"AUTO-EXEC {oid}: trail profile bridged {list(_profile)}")
            except Exception as _e:
                log(f"AUTO-EXEC {oid}: trail-profile bridge failed: {_e}",
                    "WARN")
        atomic_write_json(PENDING_ORDERS_STATE, state)
        if success:
            log(f"AUTO-EXEC pending order {oid} ✅ opened {trade_ref}", "INFO")
        else:
            log(f"AUTO-EXEC pending order {oid} ❌ FAILED (rc={r.returncode}): "
                f"{out[-300:]}", "ERROR")
        return {
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "type": "pending_order",
            "order_id": oid,
            "coin": order.get("coin"),
            "direction": order.get("direction"),
            "trigger_price": order.get("trigger_price"),
            "trade": trade_ref,
            "reason": order.get("note", ""),
            "auto_executed": success,
            "hl_result": "success" if success else f"failed rc={r.returncode}",
        }
    except Exception as e:
        log(f"AUTO-EXEC pending order {oid} exception: {e}", "ERROR")
        try:
            if state is not None:          # claim-time load, same lock hold
                state[oid] = {"status": "error", "ts": time.time(), "error": str(e)}
                atomic_write_json(PENDING_ORDERS_STATE, state)
        except Exception:
            pass
        return {
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "type": "pending_order",
            "order_id": oid,
            "auto_executed": False,
            "hl_result": f"exception: {e}",
        }


def collect_all():
    """Collect all data sources."""
    log("=== Data Collection ===")
    db_ok = True

    open_trades = collect_open_trades()
    # If DB returned nothing AND we can connect, there are genuinely no open trades
    # If DB returned nothing because connection failed, flag it
    if not open_trades:
        conn = get_db()
        if conn is None:
            db_ok = False
        else:
            conn.close()

    recent_closed = collect_recent_closed(20)
    signal_performance = collect_signal_performance()

    data = {
        "timestamp": now.isoformat(),
        "db_healthy": db_ok,
        "open_trades": open_trades,
        "recent_closed": recent_closed,
        "btc_regime": collect_btc_regime(),
        "btc_price": collect_btc_price(),
        "coin_tracker": collect_coin_tracker(),
        "pipeline_status": collect_pipeline_status(),
        "signal_performance": signal_performance,
        "arm_kpi": collect_arm_kpi(),
        "equity_floor": collect_equity_floor(),
        "exposure": collect_exposure(24),
    }
    if not db_ok:
        log("⚠ PostgreSQL unreachable — data may be incomplete", "ERROR")
    log(f"Collection complete: {len(data['open_trades'])} open, "
        f"{len(data['recent_closed'])} recent, "
        f"{len(data['signal_performance'])} signals")
    return data


def analyze_all(data):
    """Run all analysis engines."""
    log("=== Analysis ===")
    steers = []

    steers.extend(analyze_regime_alignment(data["open_trades"], data["btc_regime"]))
    steers.extend(analyze_price_alerts(data.get("btc_price")))
    steers.extend(monitor_pending_orders(data.get("btc_price")))
    steers.extend(analyze_profit_lock(data["open_trades"]))
    steers.extend(analyze_stale_trades(data["open_trades"]))
    steers.extend(analyze_trade_clusters(data["open_trades"]))
    steers.extend(analyze_recent_losses(data["recent_closed"]))
    steers.extend(analyze_signal_quality(data["signal_performance"], data["btc_regime"]))
    steers.extend(analyze_arm_kpi(data.get("arm_kpi")))
    steers.extend(analyze_chop_flag(data.get("arm_kpi")))
    steers.extend(analyze_equity_floor(data.get("equity_floor")))
    steers.extend(analyze_coin_heat(data["open_trades"], data["coin_tracker"]))

    # Sort by severity
    severity_order = {"urgent": 0, "warning": 1, "info": 2}
    steers.sort(key=lambda s: severity_order.get(s.get("severity", "info"), 3))

    # Add IDs
    for i, s in enumerate(steers):
        s["id"] = f"steer-{i+1:03d}"

    log(f"Analysis complete: {len(steers)} steers "
        f"({sum(1 for s in steers if s['severity']=='urgent')} urgent, "
        f"{sum(1 for s in steers if s['severity']=='warning')} warning, "
        f"{sum(1 for s in steers if s['severity']=='info')} info)")

    return steers


def build_output(data, steers):
    """Build the final output JSON."""
    # Portfolio summary
    open_trades = data["open_trades"]
    total_unrealized = sum(float(t.get("pnl_usdt") or 0) for t in open_trades)
    long_count = sum(1 for t in open_trades if (t.get("direction") or "").lower() == "long")
    short_count = sum(1 for t in open_trades if (t.get("direction") or "").lower() == "short")

    # Portfolio health score
    urgent_count = sum(1 for s in steers if s["severity"] == "urgent")
    warning_count = sum(1 for s in steers if s["severity"] == "warning")

    if urgent_count > 0:
        health = "critical"
    elif warning_count >= 3:
        health = "warning"
    else:
        health = "good"

    btc = data["btc_regime"]

    # DB error state: if DB is down, force health to "error"
    if not data.get("db_healthy", True):
        health = "error"
        steers.insert(0, {
            "severity": "urgent",
            "category": "health",
            "title": "PostgreSQL unreachable — data may be stale",
            "detail": "Cannot read open trades or recent performance. "
                      "Dashboard may show outdated information.",
            "auto_executable": False,
            "id": "steer-000"
        })

    output = {
        "timestamp": now.isoformat(),
        "mode": "recommend",  # Updated in main() with actual mode
        "portfolio_health": health,
        "db_healthy": data.get("db_healthy", True),
        "open_trades": [],
        "steers": steers,
        "regime_summary": {k: v for k, v in btc.items() if v is not None},
        "portfolio_summary": {
            "total_open": len(open_trades),
            "total_unrealized_pnl": round(total_unrealized, 2),
            "long_count": long_count,
            "short_count": short_count,
            "arm_kpi": data.get("arm_kpi"),
            "equity_floor": data.get("equity_floor"),
        },
        "signal_performance": data.get("signal_performance", {}),
        "exposure": data.get("exposure"),
        "pipeline_status": data.get("pipeline_status", {}),
        # DRIFT-E-safe recent closes for the deep-analysis agent — use meta_rsi,
        # NOT trades.entry_rsi_14 (late/wrong-TF, median |diff| ~13 pts).
        "recent_closed": [
            {
                "id": t.get("id"),
                "coin": t.get("coin"),
                "direction": t.get("direction"),
                "signal": t.get("signal_name"),
                "pnl_usdt": t.get("pnl_usdt"),
                "pnl_pct": t.get("pnl_pct"),
                "meta_rsi": t.get("meta_rsi"),
                "volatility_regime": t.get("volatility_regime"),
                "leverage": t.get("leverage"),
            }
            for t in (data.get("recent_closed") or [])[:20]
        ],
    }

    # Enrich open trades with computed fields
    for trade in open_trades:
        entry = float(trade.get("entry_price") or 0)
        current = float(trade.get("current_price") or entry)
        direction = (trade.get("direction") or "").lower()

        if entry > 0 and current > 0:
            if direction == "long":
                pnl_pct = ((current - entry) / entry) * 100
            else:
                pnl_pct = ((entry - current) / entry) * 100
        else:
            pnl_pct = 0

        entry_time = trade.get("entry_time")
        hours_open = None
        if entry_time:
            if isinstance(entry_time, str):
                try:
                    entry_time = datetime.fromisoformat(entry_time.replace("Z", "+00:00"))
                except:
                    pass
            if isinstance(entry_time, datetime):
                # Make naive datetimes timezone-aware (assume UTC)
                if entry_time.tzinfo is None:
                    entry_time = entry_time.replace(tzinfo=timezone.utc)
                hours_open = round((now - entry_time).total_seconds() / 3600, 1)

        output["open_trades"].append({
            "id": trade.get("id"),
            "coin": trade.get("coin"),
            "direction": direction,
            "entry_price": entry,
            "current_price": current,
            "pnl_pct": round(pnl_pct, 2),
            "pnl_usdt": round(float(trade.get("pnl_usdt") or 0), 2),
            "hours_open": hours_open,
            "signal": trade.get("signal_name"),
            "stop_loss": trade.get("stop_loss"),
            "take_profit": trade.get("take_profit"),
            "leverage": trade.get("leverage"),
            "meta_rsi": trade.get("meta_rsi"),
        })

    return output


def write_outputs(output, steers, dry_run=False):
    """Write output files."""
    if dry_run:
        log("Dry run — not writing outputs")
        print(json.dumps(output, indent=2, default=default_serial))
        return

    # Write main output
    os.makedirs(os.path.dirname(STEER_OUTPUT), exist_ok=True)
    atomic_write_json(STEER_OUTPUT, output)
    log(f"Wrote {STEER_OUTPUT}")

    # Write recommendations (for opencode agent to pick up)
    # Preserve any deep_analysis the agent wrote in previous run
    existing_recs = {}
    if os.path.exists(RECOMMEND_OUTPUT):
        try:
            with open(RECOMMEND_OUTPUT) as f:
                existing_recs = json.load(f)
        except Exception:
            pass

    recs = {
        "timestamp": now.isoformat(),
        "steers": steers,
        "portfolio_health": output["portfolio_health"],
        "regime": output["regime_summary"],
        "open_count": len(output["open_trades"]),
    }
    # Carry forward agent's analysis if it exists and is less than 1 hour old
    if existing_recs.get("deep_analysis") and existing_recs.get("agent_timestamp"):
        try:
            agent_ts = datetime.fromisoformat(existing_recs["agent_timestamp"].replace("Z", "+00:00"))
            if agent_ts.tzinfo is None:
                agent_ts = agent_ts.replace(tzinfo=timezone.utc)
            age_min = (datetime.now(timezone.utc) - agent_ts).total_seconds() / 60
            if age_min < 60:
                recs["deep_analysis"] = existing_recs["deep_analysis"]
                recs["agent_timestamp"] = existing_recs["agent_timestamp"]
                recs["regime_context"] = existing_recs.get("regime_context", "")
                recs["pattern_alerts"] = existing_recs.get("pattern_alerts", "")
                log(f"Preserved agent analysis from {age_min:.0f} min ago")
        except Exception:
            pass

    os.makedirs(os.path.dirname(RECOMMEND_OUTPUT), exist_ok=True)
    atomic_write_json(RECOMMEND_OUTPUT, recs)
    log(f"Wrote {RECOMMEND_OUTPUT}")

    # Append to actions log (if any auto-executed)
    auto_actions = [s for s in steers if s.get("action") and s.get("auto_executable")]
    if auto_actions:
        actions = []
        if os.path.exists(ACTIONS_LOG):
            try:
                with open(ACTIONS_LOG) as f:
                    existing = json.load(f)
                    actions = existing.get("actions", [])[-100:]  # Keep last 100
            except:
                pass

        for s in auto_actions:
            action = s.get("action", {})
            action["timestamp"] = now.isoformat()
            action["reason"] = s.get("detail", "")
            action["auto_executed"] = bool(s.get("auto_executable"))
            actions.append(action)

        atomic_write_json(ACTIONS_LOG, {"actions": actions})
        log(f"Logged {len(auto_actions)} actions to {ACTIONS_LOG}")


def execute_safe_actions(steers, watchdog_mode):
    """Execute auto-executable steers (profit locks only in autopilot mode)."""
    if watchdog_mode != "autopilot":
        return []

    executed = []
    for steer in steers:
        if not steer.get("auto_executable"):
            continue
        if steer.get("category") not in AUTO_EXECUTABLE_CATEGORIES:
            continue

        action = steer.get("action", {})
        if not action:
            continue

        action_type = action.get("type")
        symbol = action.get("symbol")
        new_stop = action.get("new_stop")
        trade_id = steer.get("trade_id")

        if action_type == "move_stop" and symbol and new_stop:
            # CEO trades: manual_exit_manager owns their stops. Moving the HL
            # stop here without the DB counterpart (adjust_stop_loss is
            # paper=TRUE only) = DB/exchange divergence + a third actor on a
            # CEO stop (bug_hunter 2026-10-22 #3). Skip managed signals.
            _skip_ceo_stop = False
            _skip_xmirror = False
            _skip_reason = ''
            if not trade_id:
                # FIX (bug_hunter LOW 5): a steer without trade_id bypassed
                # the entire verification guard and moved HL stops blind —
                # the one remaining fail-open. Can't verify the trade →
                # don't act on it.
                _skip_xmirror = True
                _skip_reason = 'no trade_id — cannot verify trade'
            if trade_id:
                try:
                    import manual_exit_manager as _mxmw
                    _conn_ms = get_db()
                    if not _conn_ms:
                        # FIX (bug_hunter round-5 MED-LOW): get_db() SWALLOWS
                        # connect errors and returns None — the old
                        # `if _conn_ms:` silently skipped verification, letting
                        # the steer proceed to replace_sl BLIND during a PG
                        # outage (their harness F1: replace_sl called 1x).
                        # Raise → routes to the existing fail-closed except
                        # (reason 'verify failed (DB error)').
                        raise RuntimeError('get_db() returned None — PG unreachable')
                    if _conn_ms:
                        _cur_ms = _conn_ms.cursor()
                        _cur_ms.execute("SELECT signal, _signal_metadata FROM trades WHERE id=%s", (trade_id,))
                        _row_ms = _cur_ms.fetchone()
                        _cur_ms.close()
                        _conn_ms.close()
                        if _row_ms and _mxmw.is_managed_signal(_row_ms[0]):
                            _skip_ceo_stop = True
                        # T1 EXACT MIRROR (bug_hunter MED): autopilot must not
                        # place HL stops on a trade whose pro exit governs —
                        # the mirror guard NULLs levels, which made the +2%
                        # breakeven branch fire MORE often (current_sl==0).
                        if _row_ms:
                            try:
                                from trust_tiers import is_exact_mirror_trade as _tw_ixm
                                if _tw_ixm({'signal': _row_ms[0],
                                            '_signal_metadata': _row_ms[1]}):
                                    _skip_xmirror = True
                                    _skip_reason = ("T1 exact mirror — pro exit governs")
                            except Exception:
                                # can't verify tier → don't act on HL (fail-closed)
                                _skip_xmirror = True
                                _skip_reason = 'tier unverifiable (verify error)'
                        else:
                            # no row → can't rule out an exact-mirror trade
                            _skip_xmirror = True
                            _skip_reason = 'trade row missing (cannot verify)'
                except Exception:
                    # DB/verify failure: fail-CLOSED — acting blind with HL
                    # stops is worse than skipping one adjustment (bug_hunter
                    # round-3 LOW: old fail-open could stop a mirror trade)
                    _skip_xmirror = True
                    _skip_reason = 'verify failed (DB error)'
            # FIX (bug_hunter LOW 6): attribution — the CEO branch wins when
            # BOTH flags are set (previously a CEO skip was logged/audited as
            # 'T1 exact mirror'). Outcomes are identical skips; labels now
            # match reality via the precise _skip_reason.
            if not _skip_ceo_stop and _skip_xmirror:
                log(f"AUTO-EXEC: SKIP {symbol} stop move — {_skip_reason}", "INFO")
                executed.append({
                    "timestamp": datetime.now(timezone.utc).isoformat(),
                    "type": "move_stop",
                    "symbol": symbol,
                    "new_stop": new_stop,
                    "reason": f"skipped: {_skip_reason}",
                    "auto_executed": False,
                    "hl_result": "skipped"
                })
                continue
            if _skip_ceo_stop:
                log(f"AUTO-EXEC: SKIP {symbol} stop move — CEO trade "
                    f"(manual_exit_manager owns its stop)", "INFO")
                executed.append({
                    "timestamp": datetime.now(timezone.utc).isoformat(),
                    "type": "move_stop",
                    "symbol": symbol,
                    "new_stop": new_stop,
                    "reason": "skipped: CEO trade, manual exit system owns stop",
                    "auto_executed": False,
                    "hl_result": "skipped"
                })
                continue
            log(f"AUTO-EXEC: Moving {symbol} stop to {new_stop} — {steer.get('detail', '')}")
            try:
                # FIX (BUG-042, 2026-10-08): HL FIRST, DB only on HL success. The old
                # order wrote the brain DB unconditionally BEFORE the HL attempt and
                # never rolled back — every failed HL move left DB and exchange stops
                # diverging (live evidence: CRV 2026-10-08 00:49 & 01:19 both failed
                # with float(None) while the DB had already been updated).
                from hyperliquid_exchange import replace_sl
                direction = action.get("direction", "long")
                result = replace_sl(symbol, direction, float(new_stop))

                if result.get("success"):
                    # DB write AFTER confirmed HL success
                    sys.path.insert(0, SCRIPTS_DIR)
                    from position_manager import adjust_stop_loss
                    if trade_id:
                        adjust_stop_loss(trade_id, new_stop)
                    log(f"AUTO-EXEC: {symbol} stop moved to {new_stop} ✅")
                    executed.append({
                        "timestamp": datetime.now(timezone.utc).isoformat(),
                        "type": "move_stop",
                        "symbol": symbol,
                        "direction": direction,
                        "new_stop": new_stop,
                        "reason": steer.get("detail", ""),
                        "auto_executed": True,
                        "hl_result": "success"
                    })
                else:
                    err = result.get("error", "unknown")
                    log(f"AUTO-EXEC: {symbol} stop move FAILED: {err} ❌", "ERROR")
                    executed.append({
                        "timestamp": datetime.now(timezone.utc).isoformat(),
                        "type": "move_stop",
                        "symbol": symbol,
                        "new_stop": new_stop,
                        "reason": steer.get("detail", ""),
                        "auto_executed": False,
                        "hl_result": f"failed: {err}"
                    })
            except Exception as e:
                log(f"AUTO-EXEC: {symbol} error: {e}", "ERROR")
                executed.append({
                    "timestamp": datetime.now(timezone.utc).isoformat(),
                    "type": "move_stop",
                    "symbol": symbol,
                    "new_stop": new_stop,
                    "reason": steer.get("detail", ""),
                    "auto_executed": False,
                    "hl_result": f"error: {e}"
                })

        elif action_type == "execute_order" and action.get("order"):
            # Pending (conditional) entry — trigger hit, place via brain.py.
            # try/except mirrors move_stop: one bad payload must not abort
            # remaining auto-executions in the batch (bug_hunter LOW).
            try:
                result = _execute_pending_order(action["order"])
                if result:
                    executed.append(result)
            except Exception as e:
                log(f"AUTO-EXEC pending_order error: {e}", "ERROR")
                executed.append({
                    "timestamp": datetime.now(timezone.utc).isoformat(),
                    "type": "pending_order",
                    "order_id": action["order"].get("id", "?"),
                    "auto_executed": False,
                    "hl_result": f"error: {e}",
                })

    return executed


def main():
    import argparse
    parser = argparse.ArgumentParser(description="Trade Watchdog")
    parser.add_argument("--collect", action="store_true", help="Collect data only")
    parser.add_argument("--analyze", action="store_true", help="Analyze only (requires collected data)")
    parser.add_argument("--dry-run", action="store_true", help="Analyze but don't write outputs")
    parser.add_argument("--selfcheck", action="store_true",
                        help="Run interval-merge + streak-advice self-checks and exit (no DB, no writes)")
    args = parser.parse_args()

    if args.selfcheck:
        t0 = datetime(2026, 1, 1, 0, 0, tzinfo=timezone.utc)
        def h(x):
            return t0 + timedelta(hours=x)
        # overlap merges to one 4h block from 0..4
        m = _merge_intervals([(h(0), h(2)), (h(1), h(4))])
        assert m == [(h(0), h(4))], m
        # disjoint stay separate, covered = 2h of 6h window
        m = _merge_intervals([(h(0), h(1)), (h(3), h(4))])
        assert len(m) == 2 and sum((e - s).total_seconds() for s, e in m) == 7200, m
        # empty / zero-length inputs
        assert _merge_intervals([]) == []
        assert _merge_intervals([(h(2), h(2))]) == []
        # abutting intervals (s == prev end) merge — one continuous block
        assert _merge_intervals([(h(0), h(1)), (h(1), h(2))]) == [(h(0), h(2))]
        print("selfcheck PASS: 5 interval-merge cases")
        _selfcheck_streak_advice()
        _selfcheck_regime_alignment()
        _selfcheck_payoff_trap()
        _selfcheck_stale_structure()
        _selfcheck_arm_kpi()
        _selfcheck_chop_flag()
        _selfcheck_equity_floor()
        return

    # Determine mode (recommend → autopilot after 48h)
    watchdog_mode, deploy_time, elapsed_hrs = get_watchdog_mode()
    remaining = max(0, AUTOPILOT_DELAY_HOURS - elapsed_hrs)
    log(f"Trade Watchdog starting... mode={watchdog_mode} "
        f"(deployed {elapsed_hrs:.1f}h ago, autopilot in {remaining:.1f}h)")

    data = collect_all()

    if args.collect:
        # Save raw data for later analysis
        raw_path = os.path.join(DATA_DIR, "watchdog_raw.json")
        with open(raw_path, "w") as f:
            json.dump(data, f, indent=2, default=str)
        log(f"Saved raw data to {raw_path}")
        return

    # Pending orders: only persist one-shot state when execution can actually
    # follow (autopilot, not dry-run) — recommend/dry-run must not burn orders
    global PENDING_ORDERS_CAN_PERSIST
    PENDING_ORDERS_CAN_PERSIST = (watchdog_mode == "autopilot" and not args.dry_run)

    steers = analyze_all(data)

    # Autonomous BTC loop (spec v2, phase 0): shadow cycle journals decisions
    # + tracks hypotheticals — zero live effect. Never breaks the watchdog:
    # any failure logs and continues.
    auto_trader_summary = None
    try:
        from auto_trader import run_cycle as _auto_run_cycle
        auto_trader_summary = _auto_run_cycle()
    except Exception as e:
        log(f"auto_trader cycle failed (watchdog continues): {e}", "WARN")

    output = build_output(data, steers)
    if auto_trader_summary is not None:
        output["auto_trader"] = auto_trader_summary
    output["mode"] = watchdog_mode
    output["deploy_time"] = deploy_time.isoformat()
    output["autopilot_in_hours"] = round(remaining, 1)
    write_outputs(output, steers, dry_run=args.dry_run)

    # Execute safe actions if in autopilot mode
    executed = []
    if watchdog_mode == "autopilot" and not args.dry_run:
        log("=== Auto-Executing Safe Actions ===")
        executed = execute_safe_actions(steers, watchdog_mode)
        if executed:
            # Append to actions log
            existing_actions = []
            if os.path.exists(ACTIONS_LOG):
                try:
                    with open(ACTIONS_LOG) as f:
                        existing_actions = json.load(f).get("actions", [])[-100:]
                except Exception:
                    pass
            existing_actions.extend(executed)
            atomic_write_json(ACTIONS_LOG, {"actions": existing_actions})
            log(f"Executed {len(executed)} actions")

    # Summary
    print("\n" + "=" * 60)
    print(f"Trade Watchdog — {output['portfolio_health'].upper()} [{watchdog_mode.upper()}]")
    print(f"Open: {len(output['open_trades'])} trades | "
          f"Unrealized: {output['portfolio_summary']['total_unrealized_pnl']:+.2f} USDT")
    print(f"Steers: {len(steers)} "
          f"({sum(1 for s in steers if s['severity']=='urgent')} urgent)")
    if executed:
        print(f"Auto-executed: {len(executed)} actions")
    if watchdog_mode == "recommend":
        print(f"⏰ Autopilot in {remaining:.1f} hours")
    print("=" * 60)

    for steer in steers:
        icon = {"urgent": "🔴", "warning": "🟡", "info": "🟢"}.get(steer["severity"], "⚪")
        print(f"  {icon} [{steer['category']}] {steer['title']}")

    print("=" * 60)


def _selfcheck_streak_advice():
    """Fixtures for the prearm_lock streak-advice branch (brain_auditor #288).

    Run: python3 scripts/trade_watchdog.py --selfcheck
    Mutation guards: (d) kills a 'pl >= len (100% prearm)' regression,
    (e) kills counting reasons OUTSIDE the trailing-streak walk.
    """
    import inspect

    # LOW-1 guard: the SELECT must carry exit_reason or live degrades to "?"
    assert "exit_reason" in inspect.getsource(collect_recent_closed)
    # #289: steer-001 composition needs mfe_pct or the chop/giveback branches
    # silently degrade to "Something is wrong"
    assert "mfe_pct" in inspect.getsource(collect_recent_closed)
    # #375: live PG path must return the SAME 5-tuple shape the fixtures use —
    # a 6-tuple (n7,net7,wr7,n14,net14,wr14) blows up the advice unpack at
    # runtime while every stubbed fixture still passes.
    assert "return (n7, net7, wr7, n14, net14)" in inspect.getsource(_signal_disable_windows)

    def _t(sig, pnl, reason, mfe=None, token=None, entry=None):
        d = {"signal_name": sig, "pnl_usdt": pnl, "pnl_pct": pnl, "exit_reason": reason,
             "amount_usdt": 10.0, "leverage": 5, "mfe_pct": mfe}
        if token is not None:
            d["token"] = token
            d["entry_price"] = entry
        return d

    # #375: stub windows so fixtures (a)-(k2) are deterministic regardless of
    # live PG — both nets <= 0 keeps the original disable advice allowed.
    global _WINDOWS_FN
    _WINDOWS_FN = lambda sig: (6, -0.74, 0.0, 12, -1.20)

    # (a) all-prearm streak -> guard note, no disable advice
    prearm = [_t("pump-chain+", -0.01, "prearm_lock") for _ in range(4)]
    prearm.append(_t("other-sig", +0.05, "profit-monster-trail"))
    steers = analyze_recent_losses(prearm)
    sig = [s for s in steers if s["title"].startswith("Signal 'pump-chain+'")]
    assert len(sig) == 1, sig
    assert "prearm_lock breakeven caps" in sig[0]["detail"], sig[0]["detail"]
    assert "Consider disabling" not in sig[0]["detail"], sig[0]["detail"]

    # (b) real stop-loss streak -> original disable advice kept
    stops = [_t("r2v2-long3", -0.10, "hard_max_loss") for _ in range(4)]
    stops.append(_t("other-sig", +0.05, "profit-monster-trail"))
    steers = analyze_recent_losses(stops)
    sig = [s for s in steers if s["title"].startswith("Signal 'r2v2-long3'")]
    assert len(sig) == 1, sig
    assert "Consider disabling or tuning this signal." in sig[0]["detail"], sig[0]["detail"]
    assert "prearm_lock" not in sig[0]["detail"], sig[0]["detail"]

    # (c) mixed streak, minority prearm -> disable advice kept
    mixed = [_t("atr-trend+", -0.08, "atr_sl_hit"),
             _t("atr-trend+", -0.09, "atr_sl_hit"),
             _t("atr-trend+", -0.01, "prearm_lock"),
             _t("other-sig", +0.05, "profit-monster-trail")]
    steers = analyze_recent_losses(mixed)
    sig = [s for s in steers if s["title"].startswith("Signal 'atr-trend+'")]
    assert len(sig) == 1, sig
    assert "Consider disabling" in sig[0]["detail"], sig[0]["detail"]

    # (d) MAJORITY not all: 3 prearm + 1 stop -> guard note (a 100%-prearm
    #     threshold mutation must fail here)
    maj = [_t("bb-squeeze+", -0.01, "prearm_lock"),
           _t("bb-squeeze+", -0.01, "prearm_lock"),
           _t("bb-squeeze+", -0.02, "prearm_lock"),
           _t("bb-squeeze+", -0.11, "hard_max_loss"),
           _t("other-sig", +0.05, "profit-monster-trail")]
    steers = analyze_recent_losses(maj)
    sig = [s for s in steers if s["title"].startswith("Signal 'bb-squeeze+'")]
    assert len(sig) == 1, sig
    assert "prearm_lock breakeven caps" in sig[0]["detail"], sig[0]["detail"]

    # (e) TRAILING-only reasons: 3 newest prearm, then a win, then 5 OLDER
    #     stops — reasons must ignore the pre-win stops (a move of the append
    #     outside the _streak_broken guard must fail here: 3/8 -> disable)
    trail = [_t("jup_yolo_mirrored", -0.01, "prearm_lock"),
             _t("jup_yolo_mirrored", -0.01, "prearm_lock"),
             _t("jup_yolo_mirrored", -0.01, "prearm_lock"),
             _t("jup_yolo_mirrored", +0.05, "profit-monster-trail"),
             ] + [_t("jup_yolo_mirrored", -0.10, "hard_max_loss") for _ in range(5)]
    steers = analyze_recent_losses(trail)
    sig = [s for s in steers if s["title"].startswith("Signal 'jup_yolo_mirrored'")]
    assert len(sig) == 1, sig
    assert "prearm_lock breakeven caps" in sig[0]["detail"], sig[0]["detail"]
    assert "Consider disabling" not in sig[0]["detail"], sig[0]["detail"]

    # (f) #289: never-armed majority -> chop-cohort diagnosis replaces
    #     "Something is wrong" (a deletion of the composition block must fail here)
    chop = [_t("atr-trend-", -0.05, "atr_sl_hit", mfe=0.10) for _ in range(5)] + \
           [_t("atr-trend-", -0.02, "hard_max_loss", mfe=0.15) for _ in range(2)] + \
           [_t("other-sig", +0.05, "profit-monster-trail", mfe=1.2)]
    steers = analyze_recent_losses(chop)
    st = [s for s in steers if s["title"].startswith("Losing streak")]
    assert len(st) == 1, st
    assert "chop cohort, not wrong-side" in st[0]["detail"], st[0]["detail"]
    assert "never armed" in st[0]["detail"], st[0]["detail"]
    assert "Something is wrong" not in st[0]["detail"], st[0]["detail"]

    # (g) armed-giveback majority -> exit/lock review branch
    give = [_t("jup_yolo_mirrored", -0.09, "atr_sl_hit", mfe=0.62) for _ in range(5)] + \
           [_t("jup_yolo_mirrored", -0.07, "hard_max_loss", mfe=0.45) for _ in range(2)] + \
           [_t("other-sig", +0.05, "profit-monster-trail", mfe=1.0)]
    steers = analyze_recent_losses(give)
    st = [s for s in steers if s["title"].startswith("Losing streak")]
    assert len(st) == 1, st
    assert "armed then gave back" in st[0]["detail"], st[0]["detail"]
    assert "exit/lock review" in st[0]["detail"], st[0]["detail"]

    # (h) neither majority (4 never / 4 armed of 8) -> mixed keeps the alarm
    mixm = [_t("x", -0.05, "atr_sl_hit", mfe=0.10) for _ in range(4)] + \
           [_t("x", -0.05, "atr_sl_hit", mfe=0.90) for _ in range(4)] + \
           [_t("y", +0.05, "profit-monster-trail", mfe=1.0) for _ in range(2)]
    steers = analyze_recent_losses(mixm)
    st = [s for s in steers if s["title"].startswith("Losing streak")]
    assert len(st) == 1, st
    assert "Something is wrong" in st[0]["detail"], st[0]["detail"]

    # (i) no mfe data at all -> old behavior preserved verbatim
    nomfe = [_t("z", -0.05, "hard_max_loss") for _ in range(6)] + \
            [_t("z", +0.05, "profit-monster-trail") for _ in range(3)]
    steers = analyze_recent_losses(nomfe)
    st = [s for s in steers if s["title"].startswith("Losing streak")]
    assert len(st) == 1, st
    assert "Something is wrong" in st[0]["detail"], st[0]["detail"]

    # (j) #295: ladder double-fire — 2 unique setups x 2 duplicate fills each
    #     must count as streak=2 (below the >=3 bar -> NO steer), not 4.
    #     A regression that drops the dedup must fail here (steer would fire).
    dup = [_t("ai-trader-auto", -0.04, "manual_sl_hit", token="BTC", entry=59866.5),
           _t("ai-trader-auto", -0.04, "manual_sl_hit", token="BTC", entry=59866.5),
           _t("ai-trader-auto", -0.41, "manual_sl_hit", token="BTC", entry=63604.0),
           _t("ai-trader-auto", -0.41, "manual_sl_hit", token="BTC", entry=63604.0),
           _t("other-sig", +0.05, "profit-monster-trail")]
    steers = analyze_recent_losses(dup)
    sig = [s for s in steers if "ai-trader-auto" in s["title"]]
    assert len(sig) == 0, f"dup fills must not fire streak>=3: {sig}"

    # (j2) 3 UNIQUE losing setups (one with a duplicate fill) -> streak counts
    #      the 3 uniques (fires) and reports 3, not 4.
    dup3 = [_t("ai-trader-auto", -0.04, "manual_sl_hit", token="BTC", entry=59866.5),
            _t("ai-trader-auto", -0.04, "manual_sl_hit", token="BTC", entry=59866.5),
            _t("ai-trader-auto", -0.41, "manual_sl_hit", token="BTC", entry=63604.0),
            _t("ai-trader-auto", -0.10, "manual_sl_hit", token="ETH", entry=3000.0),
            _t("other-sig", +0.05, "profit-monster-trail")]
    steers = analyze_recent_losses(dup3)
    sig = [s for s in steers if "ai-trader-auto" in s["title"]]
    assert len(sig) == 1, sig
    assert "3 consecutive losses" in sig[0]["title"], sig[0]["title"]

    # (k) #347: hedge legs must not inflate the overall streak window.
    #     9/17 non-hedge losses (53%, below the 60% bar) + 3 hedge losses
    #     = 12/20 would fire pre-fix with "Something is wrong"; post-fix no steer.
    hk = ([_t("jup_yolo_mirrored", -0.10, "hard_max_loss", mfe=0.10) for _ in range(9)] +
          [_t("other-sig", +0.05, "profit-monster-trail", mfe=1.0) for _ in range(8)] +
          [_t("ai-trader-auto-hedge", -0.05, "manual_sl_hit", mfe=0.20) for _ in range(3)])
    steers = analyze_recent_losses(hk)
    assert not [s for s in steers if s["title"].startswith("Losing streak")], steers

    # (k2) hedges present + non-hedge crossing bar -> chop cohort + hedge note
    hk2 = ([_t("pump-chain+", -0.05, "hard_max_loss", mfe=0.10) for _ in range(7)] +
           [_t("other-sig", +0.05, "profit-monster-trail", mfe=1.0) for _ in range(4)] +
           [_t("ai-trader-auto-hedge", -0.05, "manual_sl_hit", mfe=0.20) for _ in range(3)])
    steers = analyze_recent_losses(hk2)
    st = [s for s in steers if s["title"].startswith("Losing streak")]
    assert len(st) == 1, st
    assert "Losing streak: 7/11" in st[0]["title"], st[0]["title"]
    assert "hedge legs" in st[0]["detail"], st[0]["detail"]
    assert "chop cohort" in st[0]["detail"], st[0]["detail"]

    # (l) #375: GREEN 7d/14d windows -> MONITOR, disable withheld (the rider
    #     12-12 case: last20 -0.53 but 7d/14d positive). A deletion of the
    #     window check must fail here.
    _WINDOWS_FN = lambda sig: (41, 0.13, 63.4, 64, 0.52)
    green = [_t("btc-pump-rider+", -0.11, "hard_max_loss") for _ in range(4)]
    green.append(_t("other-sig", +0.05, "profit-monster-trail"))
    steers = analyze_recent_losses(green)
    sig = [s for s in steers if s["title"].startswith("Signal 'btc-pump-rider+'")]
    assert len(sig) == 1, sig
    assert "MONITOR, not disable" in sig[0]["detail"], sig[0]["detail"]
    assert "Consider disabling" not in sig[0]["detail"], sig[0]["detail"]
    assert "7d +0.13" in sig[0]["detail"] and "14d +0.52" in sig[0]["detail"], \
        sig[0]["detail"]

    # (m) #375: unverifiable windows (PG down) -> disable withheld
    _WINDOWS_FN = lambda sig: None
    steers = analyze_recent_losses(stops)
    sig = [s for s in steers if s["title"].startswith("Signal 'r2v2-long3'")]
    assert len(sig) == 1, sig
    assert "MONITOR" in sig[0]["detail"] and "Consider disabling" not in sig[0]["detail"], \
        sig[0]["detail"]

    # (n) #375: both windows net <= 0 -> disable advice KEPT (bar is windows
    #     green, not streak length)
    _WINDOWS_FN = lambda sig: (6, -0.74, 0.0, 12, -1.20)
    steers = analyze_recent_losses(stops)
    sig = [s for s in steers if s["title"].startswith("Signal 'r2v2-long3'")]
    assert len(sig) == 1, sig
    assert "Consider disabling or tuning this signal." in sig[0]["detail"], \
        sig[0]["detail"]

    # (o) #375: 7d n>=15 AND WR<50 with positive 14d -> disable still allowed
    #     (genuinely bad live sample overrides a stale-green 14d)
    _WINDOWS_FN = lambda sig: (20, -1.20, 45.0, 64, 0.52)
    steers = analyze_recent_losses(stops)
    sig = [s for s in steers if s["title"].startswith("Signal 'r2v2-long3'")]
    assert len(sig) == 1, sig
    assert "Consider disabling or tuning this signal." in sig[0]["detail"], \
        sig[0]["detail"]

    # (p) #385: guardian_orphan is an HL-sync ORPHAN MARKER (hl-sync-guardian.py:1416),
    #     not a signal family — a 4-loss streak on it must emit NO steer (steer-001
    #     misfired on it in #365/#383/#385; windows are micro -$0.01 closes).
    _WINDOWS_FN = lambda sig: (6, -0.74, 0.0, 12, -1.20)
    orphan = [_t("guardian_orphan", -0.01, "guardian_orphan") for _ in range(4)]
    orphan.append(_t("other-sig", +0.05, "profit-monster-trail"))
    steers = analyze_recent_losses(orphan)
    assert not [s for s in steers if "guardian_orphan" in s["title"]], steers
    # mutation guards: both emission loops must route through the helper
    assert "_is_actionable_signal(sig)" in inspect.getsource(analyze_recent_losses)
    assert "_is_actionable_signal(sig)" in inspect.getsource(analyze_signal_quality)
    assert "guardian_orphan" in _NON_SIGNAL_MARKERS

    _WINDOWS_FN = None
    print("SELFCHECK PASS: interval-merge 5 + streak-advice 18 fixtures (a-p)")


def _selfcheck_regime_alignment():
    """Fixtures for analyze_regime_alignment (#347): TF-disagreement info-steer
    + the vocab-normalization fix (BELOW/LONG_BIAS now map to bear/bull — the
    old 'bull'/'bear' string tests never matched live sources = dead code).
    """
    # (a) TF disagreement -> info steer
    st = analyze_regime_alignment([], {"btc_15m": "LONG_BIAS", "btc_4h": "SHORT_BIAS",
                                       "continuum": "BELOW"})
    d = [s for s in st if "timeframes disagree" in s["title"]]
    assert len(d) == 1 and d[0]["severity"] == "info", st
    assert "chop protocol" in d[0]["title"], d[0]

    # (b) TF agreement -> no disagreement steer
    st = analyze_regime_alignment([], {"btc_15m": "SHORT_BIAS", "btc_4h": "SHORT_BIAS",
                                       "continuum": "BELOW"})
    assert not [s for s in st if "timeframes disagree" in s["title"]], st

    # (c) LONG open + continuum BELOW -> bear warning (vocab fix; pre-fix: no fire)
    trade = [{"direction": "long", "coin": "SOL", "id": 1}]
    st = analyze_regime_alignment(trade, {"btc_15m": "SHORT_BIAS", "btc_4h": "SHORT_BIAS",
                                          "continuum": "BELOW"})
    w = [s for s in st if "LONG in bear regime" in s["title"]]
    assert len(w) == 1, st

    # (d) SHORT open + continuum ABOVE -> bull warning
    trade = [{"direction": "short", "coin": "BTC", "id": 2}]
    st = analyze_regime_alignment(trade, {"btc_15m": "LONG_BIAS", "btc_4h": "LONG_BIAS",
                                          "continuum": "ABOVE"})
    w = [s for s in st if "SHORT in bull regime" in s["title"]]
    assert len(w) == 1, st
    # #455: side resolved from continuum POSITION must render the TF biases too
    # (the recurring "BTC is ABOVE" vs regime_summary SHORT_BIAS confusion)
    assert "15m/4h LONG_BIAS/LONG_BIAS" in w[0]["detail"], st

    # (d2) #455 live conflict: continuum ABOVE but 15m/4h both SHORT_BIAS ->
    # warning still fires (continuum side wins) AND detail shows the conflict
    trade = [{"direction": "short", "coin": "ADA", "id": 6}]
    st = analyze_regime_alignment(trade, {"btc_15m": "SHORT_BIAS", "btc_4h": "SHORT_BIAS",
                                          "continuum": "ABOVE"})
    w = [s for s in st if "SHORT in bull regime" in s["title"]]
    assert len(w) == 1, st
    assert "15m/4h SHORT_BIAS/SHORT_BIAS" in w[0]["detail"], st

    # (e) neutral continuum AT + agreeing biases -> no misalignment warnings
    trade = [{"direction": "long", "coin": "ETH", "id": 3}]
    st = analyze_regime_alignment(trade, {"btc_15m": "NEUTRAL", "btc_4h": "NEUTRAL",
                                          "continuum": "AT"})
    assert not [s for s in st if s["severity"] == "warning"], st

    # (f) #422: neutral continuum AT + BOTH TFs LONG_BIAS + SHORT open ->
    # misalignment warning MUST fire (pre-fix: dead path, no warning)
    trade = [{"direction": "short", "coin": "BTC", "id": 4}]
    st = analyze_regime_alignment(trade, {"btc_15m": "LONG_BIAS", "btc_4h": "LONG_BIAS",
                                          "continuum": "AT"})
    w = [s for s in st if "SHORT in bull regime" in s["title"]]
    assert len(w) == 1, st
    assert "LONG_BIAS/LONG_BIAS" in w[0]["detail"], st

    # (g) #422: neutral continuum + TF DISAGREEMENT + SHORT open ->
    # no misalignment warning (TF-disagreement info steer already covers it)
    trade = [{"direction": "short", "coin": "BTC", "id": 5}]
    st = analyze_regime_alignment(trade, {"btc_15m": "LONG_BIAS", "btc_4h": "SHORT_BIAS",
                                          "continuum": "AT"})
    assert not [s for s in st if s["severity"] == "warning"], st
    assert len([s for s in st if "timeframes disagree" in s["title"]]) == 1, st

    # (h) #423 live-vocab cross-check (carried #422 creative 2 / bug_hunter
    # MEDIUM): every token the live scanners/continuum actually emit must be
    # either a known neutral or map through norm_regime_side — and TF `overall`
    # values must also be in REGIME_TF_BIAS (or neutral), else the TF-disagree
    # and misalignment detectors silently die on a scanner rename.
    # bug_hunter fixes: reuse collect_btc_regime (single path/key truth, its own
    # per-source try) instead of re-reading files; key-rename detection = source
    # file exists but collector saw None/"unknown" (the #347 structural class);
    # history read is per-line so one bad row can't mask the rest. Floor
    # `>0` is deliberate: on a live box 0 sources means paths moved.
    _neutral = set(REGIME_NEUTRAL)
    _reg = collect_btc_regime()
    _live = [  # (label, field_kind, field, source_path)
        ("regime_5m.overall", "tf", "btc_15m", os.path.join(WWW_DATA, "regime_5m.json")),
        ("regime_4h.overall", "tf", "btc_4h", REGIME_4H_FILE),
        ("continuum.ema300_position", "side", "continuum",
         os.path.join(WWW_DATA, "continuum_data.json")),
    ]
    _sources = []
    for _label, _kind, _field, _path in _live:
        if not os.path.exists(_path):
            continue
        _val = _reg.get(_field)
        assert _val not in (None, "unknown"), (
            f"vocab cross-check FAIL: {_path} exists but collect_btc_regime "
            f"got {_field}={_val!r} — key/path rename (dead-detector class)")
        _sources.append((_label, _kind, _val))
    _ph = os.path.join(HERMES_DATA, "regime_history.jsonl")
    if os.path.exists(_ph):
        with open(_ph) as _f:
            for _line in _f:
                if not _line.strip():
                    continue
                try:
                    _r = json.loads(_line)
                except Exception:
                    continue  # one bad row must not mask the other checks
                _sources.append(("hist.btc_15m", "tf", _r.get("btc_15m")))
                _sources.append(("hist.btc_4h", "tf", _r.get("btc_4h")))
                _sources.append(("hist.continuum", "side", _r.get("continuum")))
    _checked = 0
    for _label, _kind, _val in _sources:
        if _val is None:
            continue
        _v = str(_val).upper()
        if _kind == "tf":
            assert (_v in REGIME_TF_BIAS or _v in _neutral), (
                f"vocab cross-check FAIL: {_label}={_val!r} not in "
                f"REGIME_TF_BIAS={REGIME_TF_BIAS} nor neutral={sorted(_neutral)}")
        else:
            assert (_v in _neutral or norm_regime_side(_val) is not None), (
                f"vocab cross-check FAIL: {_label}={_val!r} unmapped by "
                f"norm_regime_side and not neutral")
        _checked += 1
    assert _checked > 0, (
        "vocab cross-check FAIL: 0 live regime sources readable — "
        "collect_btc_regime paths moved? (regime_5m/regime_4h/continuum/regime_history)")

    print(f"SELFCHECK PASS: regime-alignment 9 fixtures (a-d2,e-h, h checked {_checked} live tokens)")


def _selfcheck_payoff_trap():
    """Fixtures for the #410 payoff-trap steer (#409 pre-registered)."""
    # (0) source guard — arm split must stay on the momentum basis (#428);
    #     trailing_activated (exit-reason flag) files stall-cuts as armed
    import inspect as _insp
    _src = _insp.getsource(collect_signal_performance)
    assert "STEER_ARMED_MFE_PCT" in _src, (
        "payoff arm split must use STEER_ARMED_MFE_PCT (momentum basis)")
    assert "FILTER (WHERE trailing_activated)" not in _src, (
        "payoff arm split regressed to trailing_activated exit-reason flag")
    # (a) jup-class: n>=10, WR>=55, net<0 -> fires
    perf = {"jup_yolo_mirrored": {"total": 37, "wins": 22, "wr": 59.5,
                                  "total_pnl": -0.54, "avg_pnl": -0.015}}
    st = analyze_signal_quality(perf, {})
    t = [s for s in st if "payoff trap" in s["title"]]
    assert len(t) == 1 and t[0]["severity"] == "warning", st
    assert "jup_yolo_mirrored" in t[0]["title"], t
    # no arm fields -> detail stays base (back-compat)
    assert "Arm split" not in t[0]["detail"], t[0]["detail"]
    # (a2) #421 arm-split: armed+/unarmed- -> arm-gap classification
    perf = {"rider": {"total": 44, "wins": 28, "wr": 63.6,
                      "total_pnl": -0.22, "avg_pnl": -0.005,
                      "armed_n": 28, "armed_pnl": 1.45,
                      "unarmed_n": 16, "unarmed_pnl": -1.67}}
    st = analyze_signal_quality(perf, {})
    t = [s for s in st if "payoff trap" in s["title"]]
    assert len(t) == 1, st
    d = t[0]["detail"]
    assert "Arm split: armed 28T +1.45 vs unarmed 16T -1.67" in d, d
    assert "arm-gap" in d and "not exit ownership" in d, d
    # (b) cold signal (pnl<-2) does NOT double-fire the trap (elif)
    perf = {"sig-cold": {"total": 20, "wins": 12, "wr": 60.0,
                         "total_pnl": -3.10, "avg_pnl": -0.155}}
    st = analyze_signal_quality(perf, {})
    assert len(st) == 1 and "is cold" in st[0]["title"], st
    # (c) WR<55 or net>=0 or n<10 -> no trap
    for p in ({"total": 37, "wr": 49.0, "total_pnl": -0.54, "avg_pnl": -0.01},
              {"total": 37, "wr": 70.0, "total_pnl": +0.54, "avg_pnl": +0.01},
              {"total": 9, "wr": 80.0, "total_pnl": -0.30, "avg_pnl": -0.03}):
        st = analyze_signal_quality({"sig-x": dict(p, wins=1)}, {})
        assert not [s for s in st if "payoff trap" in s["title"]], (p, st)
    print("SELFCHECK PASS: payoff-trap 5 fixtures (a-a2-c)")


def _selfcheck_arm_kpi():
    """Fixtures for the #415 arm break-even steer."""
    import inspect
    # (0) source guards — the formula + named constant live in collect (a
    #     formula regression that flips sign would otherwise pass green via
    #     hand-built fixture dicts)
    _src = inspect.getsource(collect_arm_kpi)
    assert "abs(avg_s) / (abs(avg_s) + avg_r)" in _src, "breakeven formula drifted"
    assert "STEER_ARMED_MFE_PCT" in _src, "arm band must use the named constant"
    # (a) below break-even, n>=50 -> fires (live 14d shape: 91/82, +0.0521/-0.0983)
    k = {"days": 14, "n_reached": 91, "n_stalled": 82, "n_mfe_null": 4,
         "net_reached": 4.74, "net_stalled": -8.06,
         "avg_reached": 0.0521, "avg_stalled": -0.0983,
         "actual_pct": 52.6, "breakeven_pct": 65.4, "gap_pp": -12.8,
         "actual_raw": 0.5260115606936416, "breakeven_raw": 0.6535904255319149}
    st = analyze_arm_kpi(k)
    assert len(st) == 1 and st[0]["severity"] == "warning", st
    assert "65.4" in st[0]["title"] and "52.6" in st[0]["title"], st
    assert st[0]["auto_executable"] is False, st
    # (b) at/above break-even (raw) -> silent even if rounded display ties
    k2 = dict(k, actual_pct=65.4, breakeven_pct=65.4,
              actual_raw=0.6544, breakeven_raw=0.6535, gap_pp=0.1)
    assert analyze_arm_kpi(k2) == [], k2
    # (b2) raw BELOW breakeven but display rounds equal -> must still fire
    #      (raw comparison, not rounded — false-silent guard)
    k2b = dict(k, actual_pct=65.4, breakeven_pct=65.4,
               actual_raw=0.6536, breakeven_raw=0.6544, gap_pp=-0.1)
    assert len(analyze_arm_kpi(k2b)) == 1, k2b
    # (c) n<50 -> silent (noise guard)
    k3 = dict(k, n_reached=20, n_stalled=15, actual_pct=57.1, actual_raw=0.571)
    assert analyze_arm_kpi(k3) == [], k3
    # (d) None -> silent; missing-raw dicts fall back to rounded _pct
    assert analyze_arm_kpi(None) == []
    k4 = {key: val for key, val in k.items()
          if key not in ("actual_raw", "breakeven_raw")}
    assert len(analyze_arm_kpi(k4)) == 1, k4
    # (e) #417 direction split — wide spread appears in detail; narrow does not
    k5 = dict(k, by_direction={
        "LONG": {"reached": 71, "n": 142, "reach_pct": 50.0},
        "SHORT": {"reached": 23, "n": 39, "reach_pct": 65.7},
    })
    st5 = analyze_arm_kpi(k5)
    assert len(st5) == 1 and "LONG side drives the gap" in st5[0]["detail"], st5
    k6 = dict(k, by_direction={
        "LONG": {"reached": 71, "n": 142, "reach_pct": 55.0},
        "SHORT": {"reached": 23, "n": 39, "reach_pct": 60.0},
    })
    st6 = analyze_arm_kpi(k6)
    assert len(st6) == 1 and "Split:" not in st6[0]["detail"], st6
    # (f) #418 low-reach cohorts — listed when present, absent when empty/garbage
    k7 = dict(k, low_reach=[
        {"signal": "jup_yolo_mirrored", "direction": "LONG",
         "n": 32, "reach_pct": 53.1, "net": -0.60},
        {"signal": "bb-squeeze+", "direction": "LONG",
         "n": 15, "reach_pct": 46.7, "net": 0.00},
    ])
    st7 = analyze_arm_kpi(k7)
    assert len(st7) == 1 and "Low-reach cohorts" in st7[0]["detail"], st7
    assert "jup_yolo_mirrored LONG reach 53% (n=32, -0.60)" in st7[0]["detail"], st7
    assert "bb-squeeze+ LONG reach 47% (n=15, +0.00)" in st7[0]["detail"], st7
    assert "Low-reach cohorts" not in analyze_arm_kpi(k)[0]["detail"]
    # garbage row must be skipped, not crash the steer
    k8 = dict(k, low_reach=[{"signal": "x", "direction": "LONG",
                             "n": "bad", "reach_pct": None, "net": None}])
    st8 = analyze_arm_kpi(k8)
    assert len(st8) == 1 and "Low-reach cohorts" not in st8[0]["detail"], st8
    # non-list / non-dict shapes must degrade to "no note", not raise
    for bad in ({"a": 1}, "jup LONG", 7, (1, 2)):
        st9 = analyze_arm_kpi(dict(k, low_reach=bad))
        assert len(st9) == 1 and "Low-reach cohorts" not in st9[0]["detail"], bad
    # hostile rows: inf n (OverflowError) and NULL labels must be skipped
    for bad_row in ({"signal": "x", "direction": "LONG", "n": float("inf"),
                     "reach_pct": 10.0, "net": -1.0},
                    {"signal": None, "direction": "LONG", "n": 9,
                     "reach_pct": 10.0, "net": -1.0},
                    {"signal": "x", "direction": None, "n": 9,
                     "reach_pct": 10.0, "net": -1.0},
                    "not-a-dict", 7):
        st10 = analyze_arm_kpi(dict(k, low_reach=[bad_row]))
        assert len(st10) == 1 and "Low-reach cohorts" not in st10[0]["detail"], bad_row
    # a bad row must not suppress the good rows around it
    k11 = dict(k, low_reach=[
        {"signal": None, "direction": "LONG", "n": 9,
         "reach_pct": 10.0, "net": -1.0},
        {"signal": "jup_yolo_mirrored", "direction": "LONG",
         "n": 32, "reach_pct": 53.1, "net": -0.60}])
    st11 = analyze_arm_kpi(k11)
    lr_seg = st11[0]["detail"].split("Low-reach")[1].split("Trail")[0]
    assert "jup_yolo_mirrored LONG reach 53%" in lr_seg, st11
    assert "None" not in lr_seg and "reach 10%" not in lr_seg, st11
    # (f2) source guard — cohort thresholds must be named constants
    assert "STEER_ARM_LOW_REACH_N" in _src and "STEER_ARM_LOW_REACH_PCT" in _src, \
        "low-reach thresholds must use the named constants"
    print("SELFCHECK PASS: arm-kpi 20 fixtures (0-f2)")


def _selfcheck_chop_flag():
    """Fixtures for the #420 24h chop-flag steer."""
    import inspect
    _src = inspect.getsource(collect_arm_kpi)
    assert "STEER_CHOP_FLAG_MIN_N" in _src, \
        "chop-flag min-n must use the named constant"
    assert "STEER_CHOP_FLAG_PCT" in inspect.getsource(analyze_chop_flag), \
        "chop-flag bar must use the named constant"
    assert "STEER_ARMED_MFE_PCT" in _src, "arm band must use the named constant"
    # (a) the 07:50Z 2026-12-23 shape: 11/15=73.3% trailing-unarmed -> fires
    k = {"chop_24h": {"n": 15, "unarmed": 11, "unarmed_pct": 73.3,
                      "gross_unarmed": -0.90, "gross_armed": 0.18}}
    st = analyze_chop_flag(k)
    assert len(st) == 1 and st[0]["severity"] == "warning", st
    assert "73.3%" in st[0]["title"] and "11/15" in st[0]["detail"], st
    assert "gross" in st[0]["detail"] and "net " not in st[0]["detail"], st
    assert st[0]["auto_executable"] is False, st
    # (a2) raw fire: 70.04% rounds to 70.0 for display but must still fire
    st_a2 = analyze_chop_flag({"chop_24h": dict(k["chop_24h"],
                                                unarmed_pct=70.04)})
    assert len(st_a2) == 1 and "70.0%" in st_a2[0]["title"], st_a2
    # (b) at the bar exactly -> silent (strictly-greater bar)
    assert analyze_chop_flag({"chop_24h": dict(k["chop_24h"],
                                               unarmed_pct=70.0)}) == []
    # (c) n below min -> silent (noise guard)
    assert analyze_chop_flag({"chop_24h": dict(k["chop_24h"], n=9,
                                               unarmed=8,
                                               unarmed_pct=88.9)}) == []
    # (d) None / missing / hostile shapes -> silent, never raise
    assert analyze_chop_flag(None) == []
    assert analyze_chop_flag({}) == []
    assert analyze_chop_flag({"chop_24h": None}) == []
    assert analyze_chop_flag({"chop_24h": "bad"}) == []
    assert analyze_chop_flag({"chop_24h": {"n": 15, "unarmed": 11,
                                           "unarmed_pct": float("inf"),
                                           "gross_unarmed": 0,
                                           "gross_armed": 0}}) == []
    # (e) fires independently of the 14d arm-KPI steer shape (no other keys)
    assert len(analyze_chop_flag({"chop_24h": k["chop_24h"]})) == 1
    # (g) #424 fire-window census renders when present
    st_g = analyze_chop_flag({"chop_24h": dict(
        k["chop_24h"], fire_window={"since": "2026-12-23 02:00:00",
                                    "opened": 8, "closed": 7,
                                    "armed": 3, "net": -0.48})})
    assert len(st_g) == 1 and "Entries opened since fire" in st_g[0]["detail"], st_g
    assert "opened 8" not in st_g[0]["detail"] and "8," in st_g[0]["detail"], st_g
    assert "-0.48" in st_g[0]["detail"], st_g
    # (h) hostile fire_window -> steer still fires, census line omitted
    for bad in (None, "x", {}, {"since": "t"}, {"opened": "NaN"},
                {"opened": float("inf"), "closed": 1, "armed": 1,
                 "net": 0.0, "since": "2026-12-23 00:00:00"},
                {"opened": 5, "closed": 5, "armed": 5,
                 "net": float("nan"), "since": "2026-12-23 00:00:00"}):
        st_h = analyze_chop_flag({"chop_24h": dict(k["chop_24h"],
                                                   fire_window=bad)})
        assert len(st_h) == 1 and "Entries opened" not in st_h[0]["detail"], \
            (bad, st_h)
    # (f) source guard — collect must run the chop query FIRST so a degenerate
    #     14d census cannot suppress it (bug_hunter #420 MEDIUM)
    assert _src.index("STEER_CHOP_FLAG_MIN_N") < _src.index("make_interval"), \
        "chop query must run before the 14d census"
    # (i) #424 source guard — fire state written through the existing atomic
    #     helper (reused, not reimplemented) and census failure rolls back
    assert "STEER_CHOP_FLAG_STATE" in _src, "fire-window state file required"
    assert "atomic_write_json(STEER_CHOP_FLAG_STATE" in _src, \
        "state write must go through atomic_write_json"
    assert "conn.rollback()" in _src, \
        "census failure must roll back so the 14d census still runs"
    print("SELFCHECK PASS: chop-flag 16 fixtures (0-i)")


def _selfcheck_equity_floor():
    """Fixtures for the #416 equity-floor breach steer."""
    import inspect
    # source guard — the floor must come from the named constant, not a literal
    _src = inspect.getsource(collect_equity_floor)
    assert "STEER_EQUITY_FLOOR_USD" in _src, "floor must use the named constant"
    # (a) breached + size-reduce engaged -> fires with brake state
    ef = {"equity": 7.63, "floor": 10.0, "breached": True, "health": "4/10",
          "r1_dd30d_pct": -129.8, "ns1_7d": -0.0259, "size_multiplier": 0.25,
          "size_reduce": True, "updated_at": "2026-12-21T06:00:03Z"}
    st = analyze_equity_floor(ef)
    assert len(st) == 1 and st[0]["severity"] == "warning", st
    assert "7.63" in st[0]["title"] and "floor" in st[0]["title"], st
    assert "INERT" in st[0]["detail"] and "T's decision" in st[0]["detail"], st
    assert st[0]["auto_executable"] is False, st
    # (b) at/above floor -> silent
    assert analyze_equity_floor(dict(ef, equity=10.0, breached=False)) == []
    # (c) None / missing -> silent
    assert analyze_equity_floor(None) == []
    assert analyze_equity_floor({}) == []
    # (d) breached but no size-reduce -> still fires, brake text falls back
    st2 = analyze_equity_floor(dict(ef, size_reduce=False, size_multiplier=None))
    assert len(st2) == 1 and "no size-reduce" in st2[0]["detail"], st2
    # (e) size_reduce=True but multiplier missing/garbage -> fires with the
    #     fallback text, never crashes on f"{mult:g}" (bug_hunter MEDIUM-1/2)
    st3 = analyze_equity_floor(dict(ef, size_multiplier=None))
    assert len(st3) == 1 and "0.3 fallback" in st3[0]["detail"], st3
    st4 = analyze_equity_floor(dict(ef, size_multiplier="0.25"))
    assert len(st4) == 1 and "0.25x" in st4[0]["detail"], st4
    print("SELFCHECK PASS: equity-floor 6 fixtures (a-e)")


def _selfcheck_stale_structure():
    """Fixtures for structure-governed stale steers (#413 note, #414 push removal)."""
    nine_h_ago = (now - timedelta(hours=9)).isoformat()
    # (a) structure-governed CEO trade, profitable -> doctrine IS the message,
    #     no "freeing capital" push, never executable
    t = [{"direction": "short", "coin": "BTC", "id": 17505,
          "entry_time": nine_h_ago, "entry_price": 46365.0,
          "current_price": 45600.0, "signal": "ai-trader-auto",
          "stop_loss": 46049.58}]
    st = analyze_stale_trades(t)
    w = [s for s in st if "structure-governed" in s["title"]]
    assert len(w) == 1, st
    assert "CEO doctrine" in w[0]["detail"], w
    assert "freeing capital" not in w[0]["detail"], w
    assert w[0]["auto_executable"] is False, w
    assert w[0]["severity"] == "warning", w
    # (b) same trade underwater -> urgent still fires, doctrine cited, no cut-push
    t[0]["current_price"] = 46500.0
    st = analyze_stale_trades(t)
    u = [s for s in st if "structure-governed" in s["title"] and "underwater" in s["title"]]
    assert len(u) == 1, st
    assert "CEO doctrine" in u[0]["detail"] and "Consider cutting" not in u[0]["detail"], st
    assert u[0]["severity"] == "urgent" and u[0]["auto_executable"] is False, u
    # (c) non-managed signal -> generic push unchanged (behavior unchanged)
    t2 = [{"direction": "long", "coin": "SOL", "id": 17509,
           "entry_time": nine_h_ago, "entry_price": 59.066,
           "current_price": 60.0, "signal": "jup_yolo_mirrored",
           "stop_loss": 58.62}]
    st = analyze_stale_trades(t2)
    w2 = [s for s in st if "barely profitable" in s["title"]]
    assert len(w2) == 1 and "structure-governed" not in w2[0]["detail"], st
    assert "freeing capital" in w2[0]["detail"], st
    print("SELFCHECK PASS: stale-structure doctrine 3 fixtures (a-c)")


if __name__ == "__main__":
    main()
