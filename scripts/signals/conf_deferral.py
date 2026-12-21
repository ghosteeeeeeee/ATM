#!/usr/bin/env python3
"""conf_deferral.py — confirmation-entry deferral SHADOW producer (LOG-ONLY).

Registry: data/shadow_disposition.json entry `shadow-confirmation-entry-deferral`
(brain_auditor #389, due 2026-12-22). CEO cite: 20261221T014344Z Q2
(circuit-breaker targeted package — the never-peak class, MFE<0.25, is the one
untested lever on the 7d never-armed loss).

Spec (entry `desc`, verbatim basis): "for each signal, record whether price
reached +0.25% (LONG) / -0.25% (SHORT) vs signal price within 15m; if yes,
hypothetical entry at trigger (else skip)". This is the LIVE leg of that spec:
each run, take the signals whose 15m confirmation window has just closed and —
if the trigger was never touched — emit ONE line:

    [CONF-DEFERRAL] {token} {dir} WOULD-DEFER — <no ±0.25% touch within 15m
    of signal price P>, never-peak class

Confirmed signals emit nothing here (they are the deferred-entry cohort); the
read gets their denominator from the signals table. Companion offline producer
(the bars engine): brain/analysis/confirmation_deferral_cf.py.

polarity (CONF_DEFERRAL_SHADOW in hermes_constants.py):
  True  = log-only counterfactual. ZERO deny, zero behavior change. Double-
          guarded: registry `enabled` gate + in-run flag check before any DB
          read; every failure path fails open (return None).
  ENFORCE does not exist yet — the pre-registered 4-bar read (arm delta
          >= +15pp / net-of-fee delta >= +$1.00 over n>=50 / split-half same
          sign / winner-skip <= 20%) must pass at the 2026-12-22 fresh-window
          read AND get CEO GO before any deny path is even written.
  False = producer never runs, log lines disappear; nothing else changes.
          Revert = delete the flag (registry lookup defaults False).

Read: grep -a CONF-DEFERRAL logs/pipeline.log, dedup by token+direction+minute
(house pattern — same read rule as RIDER-HIGH-SHADOW), join fires to PG trades
by token+window.
"""
import sqlite3
from datetime import datetime, timezone

from paths import RUNTIME_DB, CANDLES_DB
from hermes_log import log

# Pre-registered #389 — must NOT move post-data (same values as
# brain/analysis/confirmation_deferral_cf.py, which owns the bar math).
TRIGGER_PCT = 0.0025   # ±0.25% vs signal price
CONFIRM_S = 900        # 15m confirmation window

# ponytail: 1m-wide due-band assumes >=60s spacing between signals_runner
# cycles. Observed cadence is IRREGULAR (18-67s gaps, verified 2026-12-21):
# a cycle gap >60s can skip a band entirely (that band's signals never get a
# line), and a gap <60s overlaps two bands (same signal fetched by two
# processes -> duplicate line; per-process _seen cannot span processes). Both
# are read-side noise: the read dedups by token+direction+minute (house
# pattern, same rule as RIDER-HIGH-SHADOW). Upgrade path if either shows up
# materially in the 2026-12-22 read: widen the band to [now-45m, now-15m) and
# add a persistent seen-file under data/.
_seen = set()          # per-process dedup (house pattern): signal id -> emitted


def _fetch_due_signals():
    """Signals whose 15m confirmation window closed within the last minute."""
    con = sqlite3.connect(RUNTIME_DB, timeout=5)
    try:
        return con.execute(
            """
            SELECT id, token, direction, price, created_at FROM signals
             WHERE created_at >= datetime('now', '-16 minutes')
               AND created_at <  datetime('now', '-15 minutes')
               AND price > 0
             ORDER BY id
            """).fetchall()
    finally:
        con.close()


def _evaluate(rows, candles_fn, log_fn):
    """Pure-ish core: rows x candle lookups -> log lines. Returns lines emitted.

    candles_fn(token, t0, t1) -> [(ts, high, low), ...]; log_fn(msg) may raise —
    a logging failure never propagates and never stops the loop.
    """
    emitted = 0
    for sid, token, direction, price, created_at in rows:
        if sid in _seen:
            continue
        try:
            sig_ts = (datetime.strptime(str(created_at), '%Y-%m-%d %H:%M:%S')
                      .replace(tzinfo=timezone.utc).timestamp())
            price = float(price)
        except Exception:
            continue
        if price <= 0:
            continue
        is_long = str(direction).upper() == 'LONG'
        trigger = price * (1.0 + (TRIGGER_PCT if is_long else -TRIGGER_PCT))
        # containing 1m candle .. +15m (same window rule as the cf producer)
        win0, win1 = int(sig_ts // 60 * 60), int(sig_ts + CONFIRM_S)
        try:
            cands = candles_fn(token, win0, win1)
        except Exception:
            continue          # no candle read -> never-peak not provable, fail-open
        _seen.add(sid)
        if not cands:
            continue          # no coverage: silence, not a false never-peak
        touched = any((hi >= trigger) if is_long else (lo <= trigger)
                      for _ts, hi, lo in cands)
        if touched:
            continue          # confirmed within 15m -> deferred-entry cohort, no line
        sign = '+' if is_long else '-'
        try:
            log_fn(f"  📊 [CONF-DEFERRAL] {token} {direction} WOULD-DEFER — "
                   f"no {sign}0.25% touch within 15m of signal price {price}, "
                   f"never-peak class (log-only counterfactual, no deny)")
            emitted += 1
        except Exception:
            pass              # logging must never affect the path
    return emitted


def run():
    """Registry entry point (zero-arg). Log-only; always returns None."""
    import hermes_constants as hc
    if not getattr(hc, 'CONF_DEFERRAL_SHADOW', False):
        return None           # flag OFF: no DB read, no log, byte-identical path
    try:
        rows = _fetch_due_signals()
        if not rows:
            return None
        db = sqlite3.connect(CANDLES_DB, timeout=5)
        try:
            def _candles(token, t0, t1):
                return db.execute(
                    "SELECT ts, high, low FROM candles_1m "
                    "WHERE token=? AND ts>=? AND ts<? ORDER BY ts",
                    (token, t0, t1)).fetchall()
            _evaluate(rows, _candles, log)
        finally:
            db.close()
    except Exception:
        return None           # fail-open: the shadow can never affect the pipeline
    return None
