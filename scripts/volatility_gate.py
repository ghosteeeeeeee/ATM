#!/usr/bin/env python3
"""
volatility_gate — Surf the right waves with the right signals.

Thesis: Different signals work in different volatility regimes.
        Mean reversion works in FLAT (range-bound).
        Trend following works in NORMAL (steady waves).
        Breakout works in HIGH (big moves).
        Continuation works in EXTREME (ride the storm).

Classification (from 30d ATR distribution across 143 tokens):
  FLAT:    ATR% < 0.48  (P25)  → Mean reversion signals
  NORMAL:  ATR% 0.48-1.0 (P25-P75) → Trend following signals
  HIGH:    ATR% 1.0-1.5 (P75-P90) → Breakout signals
  EXTREME: ATR% > 1.5 (P90)  → Continuation signals (or skip)

Data: candles_1h from candles.db
"""

import sys, os
import re
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from paths import HERMES_DATA
import sqlite3

# Signals that work in each regime (from 30d backtest, 861 trades)
# Source: correlated trade outcomes with volatility regime at entry time
# ONLY signals with positive PnL in that regime are included
# Updated: 2026-08-11 from 30d backtest
REGIME_SIGNALS = {
    'FLAT': {
        # atr-trend: ATR expansion → established-trend acceleration (2026-11-06).
        # ALL 4 regimes: a fresh ATR cross fires from ANY prior regime
        # (quiet→expansion is the common case) — regime-split untested;
        # shadow collection must not be exec-gated (jup_liq lesson).
        'atr-trend', 'atr-trend+', 'atr-trend-',
        # stoch-extreme: %K(300) extreme fade — mean-reversion, admitted ALL 4 regimes
        # (bug_hunter 2026-12-30: was missing entirely -> every entry SKIPped at exec = dead-on-arrival)
        'stoch-extreme', 'stoch-extreme+', 'stoch-extreme-',
        # jup-liq: liquidation-cascade follow — structural, works in all regimes (T 2026-11-05)
        'jup-liq', 'jup-liq+', 'jup-liq-',
        # Mean reversion works in range-bound markets
        'bb_bounce', 'bb_bounce+',
        'bb_bounce+,range_finder+',  # 60.4% WR all-time, star signal
        'trend_momentum_near_sma',
        'hzscore', 'range_finder',  # individual parts for single-source signals
        'accel-300', 'accel-300-',  # SHORT: catches slow grinds down in quiet markets
        'accel-300-v2-short+', 'accel-300-v2-short-', 'accel-300-v3-short+', 'accel-300-v3-short-',  # V2/V3 strong trend momentum SHORT
        'accel-300-v3-long+',  # V3 pullback LONG — works in all regimes (trend-based, not vol-based)
        'slow-grind-',  # slow grinding downtrend — ideal for low-volatility FLAT markets
        'slow-grind+',  # slow grinding uptrend — ideal for low-volatility FLAT markets
        'grind-trend+', 'grind-trend-',  # accumulation grind — low-vol drift, ideal for FLAT
        'grind-accum+', 'grind-accum-',  # enter during accumulation, ride the spike — ideal for FLAT/NORMAL
        'pullback-entry', 'pullback-entry+', 'pullback-entry-',  # post-impulse consolidation — mean-reversion
        'oversold-bounce+',  # oversold bounce LONG — mean-reversion at extreme oversold
        'doji-top-short',  # doji exhaustion at top — mean-reversion (exit LONG / enter SHORT)
        'doji-bottom-long',  # doji exhaustion at bottom — mean-reversion (enter LONG)
        'hl_copy_trader',  # pro trader copy — works in all regimes
        'stop_hunt_reversal_long', 'stop_hunt_reversal_long+',  # stop hunt reversal
        'return_exhaustion_long',  # extreme negative return reversal
        'spike_exhaustion_short', 'spike_exhaustion_short-',  # spike fade SHORT
        'liq-hunt', 'liq-hunt+', 'liq-hunt-',  # liquidation cluster contrarian — structural, regime-agnostic
        'macd-div', 'macd-div+', 'macd-div-',  # MACD divergence — counter-trend, works in range-bound
        'confluence+', 'confluence-',  # meta-signal — persistence + compounding, regime-agnostic
        'range-reversion-long+', 'range-reversion-long',  # mean reversion LONG — buy at range bottom
        'bb-bounce-v2-long', 'bb-v2-short',  # V2 bounce — SHORT added 2026-10-02: asymmetry fix (LONG was whitelisted, SHORT was not)
        'bb-bounce-v3-long',  # V3 LONG bounce — calibrated from v2 losses, 7 new filters
        'continuum+', 'continuum-',  # continuum score extreme signals — contrarian, works in range-bound
        'continuum-mom+', 'continuum-mom-',  # continuum momentum zone-transition — regime-agnostic
        'continuum-osc+', 'continuum-osc-',  # continuum oscillator cadence — regime-agnostic
        'continuum-trend+', 'continuum-trend-',  # continuum trendline alignment — regime-agnostic
        'tl-bounce+',  # trendline bounce LONG — dynamic support, works in low-vol FLAT
        'warrior-sr-confirm+', 'warrior-sr-confirm-',  # Warrior S/R + candlestick — structural, works in all regimes
        'volume-climax+', 'volume-climax-',  # volume rejection reversal — mean-reversion, works in range-bound
        'ai-trader', 'ai-trader+', 'ai-trader-',  # AI-driven signal — context-aware, works in all regimes
    },
    'NORMAL': {
        # atr-trend: ATR expansion → established-trend acceleration (2026-11-06).
        # ALL 4 regimes: a fresh ATR cross fires from ANY prior regime
        # (quiet→expansion is the common case) — regime-split untested;
        # shadow collection must not be exec-gated (jup_liq lesson).
        'atr-trend', 'atr-trend+', 'atr-trend-',
        # stoch-extreme: %K(300) extreme fade — mean-reversion, admitted ALL 4 regimes
        # (bug_hunter 2026-12-30: was missing entirely -> every entry SKIPped at exec = dead-on-arrival)
        'stoch-extreme', 'stoch-extreme+', 'stoch-extreme-',
        # jup-liq: liquidation-cascade follow — structural, works in all regimes (T 2026-11-05)
        'jup-liq', 'jup-liq+', 'jup-liq-',
        # pump-catcher REMOVED 2026-10-21 — ENABLED=False since 2026-08-27 CEO kill (NEVER_REENABLE). Dead allowlist entry.
        'pump-chain', 'pump-chain+', 'pump-chain-',  # chain correlation momentum
        'pump-chain-v5',  # V5 with velocity + continuum oscillator filters
        'pump-chain-v6+', 'pump-chain-v6-',  # V6 — NORMAL is profitable SHORT habitat (spec rev1 §6.3)
        'btc-pump-rider+',  # BTC breakout → alt lagging LONG
        'coil-spring', 'coil-spring+', 'coil-spring-',  # compression breakout — works in NORMAL
        # Trend following + mean reversion in steady markets
        'bb_bounce', 'bb_bounce+',  # standalone parts — compound forms already below
        'bb-bounce-long+', 'bb-bounce-long-',  # LONG bounce signal
        'bb-bounce-v2-long', 'bb-v2-short',  # V2 bounce — SHORT added 2026-10-02: asymmetry fix (LONG was whitelisted, SHORT was not)
        'bb-bounce-v3-long',  # V3 LONG bounce — calibrated from v2 losses, 7 new filters
        'accel-300-v2-long',  # V2 LONG momentum
        'accel-300-v3-long+',  # V3 pullback LONG — enters on dip, not spike
        'bb_bounce+,range_finder+', 'bb_bounce+,hzscore+',
        'bb-bounce-short,hzscore-',  # 58.8% WR all-time
        'bb-bounce-short',  # standalone SHORT bounce signal
        'atr-spike+', 'atr-spike-',  # ATR compression spike
        'tl_break', 'tl_break_long', 'tl_break_short',  # trendline breaks
        'tl-bounce+',  # trendline bounce LONG — dynamic support
        'trend_momentum_near_sma',
        'hzscore', 'range_finder', 'range_breakout',  # individual parts
        'rs', 'rs-s', 'rs-r',  # support/resistance — structural
        'accel-300', 'accel-300-',  # SHORT: works in steady markets
        'accel-300-v2-short+', 'accel-300-v2-short-', 'accel-300-v3-short+', 'accel-300-v3-short-', 'accel-300-v4-short-',  # V2/V4 strong trend momentum SHORT
        'accel-300-v2-long-5m+', 'accel-300-v2-long-5m-',  # V2 strong trend momentum LONG 5m
        'range_breakout+', 'range_breakout_short',  # LONG/SHORT breakout
        'r2-trend-short',  # R² downtrend SHORT detector — works in all regimes
        'ema300-dip-long',  # EMA300 dip buyer — trend following
        'trend-ride+',  # established uptrend + RSI 50-70 momentum — T directive 2026-10-05
        'slow-grind-',  # slow grinding downtrend detector
        'slow-grind+',  # slow grinding uptrend detector
        'pullback-entry', 'pullback-entry+', 'pullback-entry-',  # post-impulse consolidation — mean-reversion
        'oversold-bounce+',  # oversold bounce LONG — mean-reversion at extreme oversold
        'wave_catcher', 'wave_catcher+', 'wave_catcher-',  # velocity spike detector
        'mover', 'mover+', 'mover-',  # momentum spike detector
        'ct-hot', 'ct-hot+', 'ct-hot-',  # coin_tracker_hot momentum
        'hl_copy_trader',  # pro trader copy — works in all regimes
        'continuation', 'continuation+',  # re-entry after close
        'stop_hunt_reversal_long', 'stop_hunt_reversal_long+',  # stop hunt reversal
        'return_exhaustion_long',  # extreme negative return reversal
        'spike_exhaustion_short', 'spike_exhaustion_short-',  # spike fade SHORT
        'liq-hunt', 'liq-hunt+', 'liq-hunt-',  # liquidation cluster contrarian — structural, regime-agnostic
        'macd-div', 'macd-div+', 'macd-div-',  # MACD divergence — trend exhaustion detector
        'confluence+', 'confluence-',  # meta-signal — persistence + compounding, regime-agnostic
        'range-reversion-long+', 'range-reversion-long',  # mean reversion LONG — buy at range bottom
        'sma20-dip+',  # SMA20 pullback — works in any uptrend
        'continuum+', 'continuum-',  # continuum score extreme signals — regime-agnostic
        'continuum-osc+', 'continuum-osc-',  # continuum oscillator cadence — regime-agnostic
        'continuum-trend+', 'continuum-trend-',  # continuum trendline alignment — regime-agnostic (added 2026-10-02: was FLAT-only, killed conf=99 SHORT "not suited for NORMAL")
        'volume-breakout-long+', 'volume-breakout-short-',  # volume-confirmed breakout — SHORT added 2026-10-02: asymmetry fix
        'resistance-break+',  # resistance break + pullback — works in trending markets
        'squeeze-reversal+', 'squeeze-reversal-',  # BB squeeze → mean-reversion breakout — works in normal vol
        'bb-squeeze+', 'bb-squeeze-',  # bollinger squeeze breakout — SHORT added 2026-10-02: asymmetry fix
        'hmacd_mtf-+', 'hmacd-mtf',  # multi-timeframe MACD — works in normal vol (2026-10-09)
        'mtf-regime-trend+', 'mtf-regime-trend-',  # multi-timeframe regime trend — SHORT added 2026-10-02: asymmetry fix
        'grind-breakout+', 'grind-breakout-',  # steady grind + late breakout — works in normal vol
        'grind-trend+', 'grind-trend-',  # accumulation grind — steady drift, works in normal vol
        'grind-accum+', 'grind-accum-',  # enter during accumulation, ride the spike — works in normal vol
        'doji-bottom-long', 'doji-top-short',  # doji exhaustion — SHORT added 2026-10-02: asymmetry fix (doji-top-short was only in FLAT)
        'warrior-sr-confirm+', 'warrior-sr-confirm-',  # Warrior S/R + candlestick — structural, works in steady markets
        'breakout-pullback+', 'breakout-pullback-',  # breakout → pullback — trend continuation, works in normal vol
        'volume-climax+', 'volume-climax-',  # volume rejection reversal — works in normal vol
        'hh-hl', 'hh-hl+', 'hh-hl-',  # Structure Sniper — trend-following breakout, best in NORMAL
        'ema300-breakthrough+', 'ema300-breakthrough-',  # EMA300 breakout — 15m, trend continuation/reversal
        'rr-struct', 'rr-struct+', 'rr-struct-',  # structural R:R quality — Grade A/B, R:R ≥ 3.0
        'rr-struct-v2+',  # v2 LONG with falling-knife filter
        'trend-ignition+',  # early-stage breakout — volume spike + compression, catches start of move
        'ai-trader', 'ai-trader+', 'ai-trader-',  # AI-driven signal — context-aware, works in all regimes
    },
    'HIGH': {
        # atr-trend: ATR expansion → established-trend acceleration (2026-11-06).
        # ALL 4 regimes: a fresh ATR cross fires from ANY prior regime
        # (quiet→expansion is the common case) — regime-split untested;
        # shadow collection must not be exec-gated (jup_liq lesson).
        'atr-trend', 'atr-trend+', 'atr-trend-',
        # stoch-extreme: %K(300) extreme fade — mean-reversion, admitted ALL 4 regimes
        # (bug_hunter 2026-12-30: was missing entirely -> every entry SKIPped at exec = dead-on-arrival)
        'stoch-extreme', 'stoch-extreme+', 'stoch-extreme-',
        # jup-liq: liquidation-cascade follow — structural, works in all regimes (T 2026-11-05)
        'jup-liq', 'jup-liq+', 'jup-liq-',
        # Breakout works in big moves
        # pump-catcher REMOVED 2026-10-21 — ENABLED=False since 2026-08-27 CEO kill (NEVER_REENABLE). Dead allowlist entry.
        'pump-chain', 'pump-chain+',  # chain correlation LONG — HIGH edge for +
        # pump-chain- SHORT removed 2026-10-01 — HIGH 48%WR -$0.36 bleed. NORMAL 85.7%WR edge. signal_reporter
        'pump-chain-v5',  # V5 with velocity + continuum oscillator filters — works in high vol
        'pump-chain-v6+',  # V6 LONG only — HIGH kept (gate-applied HIGH kept 14T 57.1% +$0.92); SHORT HIGH is the bleed regime (spec rev1 §6.3)
        'btc-pump-rider+',  # BTC breakout → alt lagging LONG — works in high vol
        'bb_bounce', 'bb_bounce+',  # standalone parts
        'bb-bounce-long+', 'bb-bounce-long-',  # LONG bounce signal
        'bb-bounce-v2-long', 'bb-v2-short',  # V2 bounce — SHORT added 2026-10-02: asymmetry fix (LONG was whitelisted, SHORT was not)
        'bb-bounce-v3-long',  # V3 LONG bounce — calibrated from v2 losses, 7 new filters
        'accel-300-v2-long',  # V2 LONG momentum
        'accel-300-v3-long+',  # V3 pullback LONG — enters on dip, not spike
        'trend-ride+',  # established uptrend + RSI 50-70 momentum — T directive 2026-10-05
        'breakout-long+',  # Volume-confirmed breakout LONG — ATR compression + volume spike
        'bb_bounce+,range_finder+', 'bb_bounce+,hzscore+',
        'tl_break', 'tl_break_long', 'tl_break_short',  # trendline breaks
        'bb-bounce-short',  # standalone SHORT bounce signal
        'accel-300-vel',
        'continuation', 'continuation+',  # re-entry after close
        'hzscore', 'range_finder',  # individual parts
        'rs', 'rs-s', 'rs-r',  # support/resistance — structural
        'accel-300', 'accel-300-',  # SHORT: catches sharp reversals
        'accel-300-v2-short+', 'accel-300-v2-short-', 'accel-300-v3-short+', 'accel-300-v3-short-', 'accel-300-v4-short-',  # V2/V4 strong trend momentum SHORT
        'accel-300-v2-long-5m+', 'accel-300-v2-long-5m-',  # V2 strong trend momentum LONG 5m
        'range_breakout+', 'range_breakout_short',  # LONG/SHORT breakout
        'wave_catcher', 'wave_catcher+', 'wave_catcher-',  # catches velocity spikes in big moves
        'r2-trend-long', 'r2-trend-short', 'tl-bounce+',  # R² trend detectors + trendline bounce
        'ema300-dip-long',  # EMA300 dip buyer — trend following
        'ema300-dip-short',  # EMA300 rally seller — trend following
        'slow-grind-',  # slow grinding downtrend detector
        'slow-grind+',  # slow grinding uptrend detector
        'pullback-entry', 'pullback-entry+', 'pullback-entry-',  # post-impulse consolidation — mean-reversion
        'oversold-bounce+',  # oversold bounce LONG — mean-reversion at extreme oversold
        'mover', 'mover+', 'mover-',  # momentum spike detector
        'ct-hot', 'ct-hot+', 'ct-hot-',  # coin_tracker_hot momentum
        'hl_copy_trader',  # pro trader copy — works in all regimes
        'atr-spike+', 'atr-spike-',  # ATR compression spike
        'stop_hunt_reversal_long', 'stop_hunt_reversal_long+',  # stop hunt reversal
        'return_exhaustion_long',  # extreme negative return reversal
        'spike_exhaustion_short', 'spike_exhaustion_short-',  # spike fade SHORT
        'liq-hunt', 'liq-hunt+', 'liq-hunt-',  # liquidation cluster contrarian — structural, regime-agnostic
        'confluence+', 'confluence-',  # meta-signal — persistence + compounding, regime-agnostic
        'macd-div', 'macd-div+', 'macd-div-',  # MACD divergence — counter-trend
        'range-reversion-long+', 'range-reversion-long',  # mean reversion LONG — buy at range bottom
        'sma20-dip+',  # SMA20 pullback — works in any uptrend
        'continuum+', 'continuum-',  # continuum score extreme signals — regime-agnostic
        'continuum-osc+', 'continuum-osc-',  # continuum oscillator cadence — regime-agnostic
        'continuum-trend+', 'continuum-trend-',  # continuum trendline alignment — regime-agnostic (added 2026-10-02: was FLAT-only, killed conf=99 SHORT "not suited for NORMAL")
        'coil-spring+', 'coil-spring', 'coil-spring-',  # coiled spring breakout — volatility compression release
        'resistance-break+',  # resistance break + pullback — works in volatile breakouts
        'open-skies+',  # open skies breakout — structural, regime-agnostic
        'squeeze-reversal+', 'squeeze-reversal-',  # BB squeeze → mean-reversion breakout — works in high vol
        'bb-squeeze+', 'bb-squeeze-',  # bollinger squeeze breakout — works in high vol (SHORT added 2026-10-02: asymmetry fix)
        'hmacd_mtf-+', 'hmacd-mtf',  # multi-timeframe MACD — works in high vol (2026-10-09)
        'volume-breakout-long+', 'volume-breakout-short-',  # volume-confirmed breakout — LONG added 2026-10-02 (reverse asymmetry fix: SHORT was added but LONG was never in HIGH)
        'mtf-regime-trend+', 'mtf-regime-trend-',  # multi-timeframe regime trend — works in high vol (SHORT added 2026-10-02: asymmetry fix, LONG was whitelisted but SHORT was not)
        'btc-pump-rider+',  # BTC breakout → alt lagging LONG — works in high vol (2026-10-09)
        'grind-breakout+', 'grind-breakout-',  # steady grind + late breakout — works in high vol
        'grind-trend+', 'grind-trend-',  # accumulation grind — steady drift, works in high vol
        # trend_purity REMOVED 2026-10-21 — ENABLED=False since 2026-09-23 emergency fix (NEVER_REENABLE). Dead allowlist entry.
        'doji-bottom-long', 'doji-top-short',  # doji exhaustion — SHORT added 2026-10-02: asymmetry fix (doji-top-short was only in FLAT)
        'warrior-sr-confirm+', 'warrior-sr-confirm-',  # Warrior S/R + candlestick — structural, works in high vol
        'breakout-pullback+', 'breakout-pullback-',  # breakout → pullback — trend continuation, works in high vol
        'volume-climax+', 'volume-climax-',  # volume rejection reversal — works in high vol
        'hh-hl', 'hh-hl+', 'hh-hl-',  # Structure Sniper — trend-following breakout, works in HIGH
        'ema300-breakthrough+', 'ema300-breakthrough-',  # EMA300 breakout — strong moves confirm through EMA
        'rr-struct', 'rr-struct+', 'rr-struct-',  # structural R:R quality — Grade A/B, R:R ≥ 3.0
        'rr-struct-v2+',  # v2 LONG with falling-knife filter
        'trend-ignition+',  # early-stage breakout — volume spike + compression, catches start of move
        'ai-trader', 'ai-trader+', 'ai-trader-',  # AI-driven signal — context-aware, works in all regimes
    },
    'EXTREME': {
        # atr-trend: ATR expansion → established-trend acceleration (2026-11-06).
        # ALL 4 regimes: a fresh ATR cross fires from ANY prior regime
        # (quiet→expansion is the common case) — regime-split untested;
        # shadow collection must not be exec-gated (jup_liq lesson).
        'atr-trend', 'atr-trend+', 'atr-trend-',
        # stoch-extreme: %K(300) extreme fade — mean-reversion, admitted ALL 4 regimes
        # (bug_hunter 2026-12-30: was missing entirely -> every entry SKIPped at exec = dead-on-arrival)
        'stoch-extreme', 'stoch-extreme+', 'stoch-extreme-',
        # jup-liq: liquidation-cascade follow — structural, works in all regimes (T 2026-11-05)
        'jup-liq', 'jup-liq+', 'jup-liq-',
        # Continuation works in storms
        'continuation+,hzscore+', 'hzscore+,mover+',
        'mover+', 'mover-',  # momentum spike detector
        'bb_bounce',
        'bb-bounce-long+', 'bb-bounce-long-',  # LONG bounce signal
        'accel-300-v2-long',  # V2 LONG momentum
        'accel-300-v3-long+',  # V3 pullback LONG — enters on dip, not spike
        'trend-ride+',  # established uptrend + RSI 50-70 momentum — T directive 2026-10-05 (best regime: 58.6% WR)
        'breakout-long+',  # Volume-confirmed breakout LONG — continuation in storms
        'volume-breakout-long+', 'volume-breakout-short-',  # volume-confirmed breakout — works in extreme vol (SHORT added 2026-10-02: asymmetry fix)
        'r2-trend-short',  # R² downtrend SHORT — works in all regimes
        'wave_catcher', 'wave_catcher+', 'wave_catcher-',  # catches violent spikes in extreme vol
        'ct-hot', 'ct-hot+', 'ct-hot-',  # coin_tracker_hot — EXTREME only (stormy)
        'hl_copy_trader',  # pro trader copy — works in all regimes
        'liq-hunt', 'liq-hunt+', 'liq-hunt-',  # liquidation cluster contrarian — structural, regime-agnostic
        'tl_break', 'tl_break_long', 'tl_break_short',  # trendline breaks — structural
        'bb-bounce-short',  # standalone SHORT bounce signal
        'confluence+', 'confluence-',  # meta-signal — persistence + compounding, regime-agnostic
        'macd-div', 'macd-div+', 'macd-div-',  # MACD divergence — counter-trend
        # pump-catcher REMOVED 2026-10-21 — ENABLED=False since 2026-08-27 CEO kill (NEVER_REENABLE). Dead allowlist entry.
        'pump-chain', 'pump-chain+',  # chain correlation LONG — EXTREME edge (57% WR)
        # pump-chain- SHORT removed 2026-10-01 — EXTREME Pump_Flow=0.0 hard block; REGIME_SIGNALS was stale dead path
        'pump-chain-v5',  # V5 — LONG killed, SHORT regime-routed via VOL_PHASE_MULTS
        'pump-chain-v6+', 'pump-chain-v6-',  # V6 — EXTREME carries the PnL (spec rev1 §6.3)
        'coil-spring', 'coil-spring+', 'coil-spring-',  # compression breakout — works in HIGH vol
        'slow-grind-',  # slow grinding downtrend detector
        'pullback-entry', 'pullback-entry+', 'pullback-entry-',  # post-impulse consolidation — mean-reversion
        'oversold-bounce+',  # oversold bounce LONG — mean-reversion at extreme oversold
        'atr-spike+', 'atr-spike-',  # ATR compression spike
        # trend_purity REMOVED 2026-10-21 — ENABLED=False since 2026-09-23 emergency fix (NEVER_REENABLE). Dead allowlist entry.
        'rs', 'rs-s', 'rs-r',  # support/resistance — structural
        'accel-300', 'accel-300-', 'accel-300-v2-short+', 'accel-300-v2-short-', 'accel-300-v3-short+', 'accel-300-v3-short-', 'accel-300-v4-short-', 'accel-300-breakout',  # trend momentum + ATR breakout
        'open-skies+',  # open skies breakout — structural, regime-agnostic
        'sma20-dip+',  # SMA20 pullback — works in any uptrend
        'continuum+', 'continuum-',  # continuum score extreme signals — regime-agnostic
        'continuum-trend+', 'continuum-trend-',  # continuum trendline alignment — regime-agnostic (added 2026-10-02: was FLAT-only, killed conf=99 SHORT "not suited for NORMAL")
        'resistance-break+',  # resistance break + pullback — works in extreme vol
        'squeeze-reversal+', 'squeeze-reversal-',  # BB squeeze → mean-reversion breakout — works in extreme vol
        'hmacd_mtf-+', 'hmacd-mtf',  # multi-timeframe MACD — works in extreme vol (2026-10-09)
        # bb-squeeze+ LONG removed from EXTREME 2026-10-02 — 12T 50%WR -$0.15 (hard_sl/hard_max_loss). HIGH 63.6%WR +$0.14 edge kept. signal_reporter
        'bb-squeeze-',  # SHORT disabled (BOLLINGER_SQUEEZE_MINUS_ENABLED=False) — keep out of EXTREME too
        'squeeze-reversal+', 'squeeze-reversal-',  # BB squeeze → mean-reversion breakout — works in extreme vol
        'mtf-regime-trend+', 'mtf-regime-trend-',  # multi-timeframe regime trend — works in extreme vol (SHORT added 2026-10-02: asymmetry fix)
        'grind-breakout+', 'grind-breakout-',  # steady grind + late breakout — works in extreme vol
        'warrior-sr-confirm+', 'warrior-sr-confirm-',  # Warrior S/R + candlestick — structural, works in extreme vol
        'breakout-pullback+', 'breakout-pullback-',  # breakout → pullback — trend continuation, works in extreme vol
        'ema300-breakthrough+', 'ema300-breakthrough-',  # EMA300 breakout — strong momentum confirms through EMA
        'ai-trader', 'ai-trader+', 'ai-trader-',  # AI-driven signal — context-aware, works in all regimes
    },
}


def get_atr_pct(token):
    """Get current ATR(14) as percentage of close price for a token."""
    conn = None
    try:
        conn = sqlite3.connect(f'{HERMES_DATA}/candles.db', timeout=10)
        cur = conn.cursor()
        cur.execute("""
            SELECT open, high, low, close
            FROM candles_1h
            WHERE token = ? AND is_closed = 1
            ORDER BY ts DESC
            LIMIT 20
        """, (token.upper(),))
        rows = cur.fetchall()
        if len(rows) < 15:
            return None
    except Exception:
        return None
    finally:
        if conn:
            conn.close()

    # rows are newest-first, reverse for chronological
    candles = list(reversed(rows))

    # Compute true ranges
    trs = []
    for i in range(1, len(candles)):
        h, l, pc = candles[i][1], candles[i][2], candles[i-1][3]
        tr = max(h - l, abs(h - pc), abs(l - pc))
        trs.append(tr)

    if len(trs) < 14:
        return None

    atr14 = sum(trs[-14:]) / 14
    close = candles[-1][3]
    if close <= 0:
        return None

    return (atr14 / close) * 100


def classify_volatility(atr_pct):
    """Classify volatility regime from ATR% (as percentage, e.g. 0.5 = 0.5%)."""
    if atr_pct < 0.48:    # <0.48% — flat
        return 'FLAT'
    elif atr_pct < 1.0:   # 0.48-1.0% — normal
        return 'NORMAL'
    elif atr_pct < 1.5:   # 1.0-1.5% — high
        return 'HIGH'
    else:                  # >1.5% — extreme
        return 'EXTREME'


def should_trade(token, signal=None):
    """Main entry point: should we trade this token based on volatility + signal?
    Returns: ('TRADE', regime) or ('SKIP', reason)
    """
    atr_pct = get_atr_pct(token)
    if atr_pct is None:
        return ('SKIP', 'no_data')

    regime = classify_volatility(atr_pct)

    # If signal is provided, check if it works in this regime
    if signal:
        regime_sigs = REGIME_SIGNALS.get(regime, set())
        # Check full signal string first (e.g., 'bb_bounce+,hzscore+')
        if signal in regime_sigs:
            return ('TRADE', regime)
        # Check individual parts
        sig_parts = signal.split(',')
        works_in_regime = False
        for part in sig_parts:
            part = part.strip()
            if part in regime_sigs:
                works_in_regime = True
                break
            base = part.rstrip('+-')
            if base in regime_sigs:
                works_in_regime = True
                break
            # Direction-preserving suffix match: only check the SAME suffix direction
            # (e.g., volume-breakout-long+ matches volume-breakout-long+ but NOT volume-breakout-long-)
            suffix = part[-1] if part[-1] in '+-' else ''
            if suffix and (base + suffix) in regime_sigs:
                works_in_regime = True
                break
            # Strip trailing numbers (e.g., r2-trend-long0 → r2-trend-long)
            base_no_num = re.sub(r'\d+$', '', base)
            if base_no_num in regime_sigs:
                works_in_regime = True
                break

        if works_in_regime:
            return ('TRADE', regime)
        elif regime == 'EXTREME':
            return ('SKIP', f'storm: ATR={atr_pct:.4f}% > 1.5% (signal not suited)')
        else:
            return ('SKIP', f'{signal} not suited for {regime} (ATR={atr_pct:.4f}%)')

    # No signal-specific filter — use generic regime rules
    if regime == 'EXTREME':
        return ('SKIP', f'storm: ATR={atr_pct:.4f}% > 1.5%')

    return ('TRADE', regime)


def get_sl_multiplier(atr_pct):
    """Return SL multiplier based on volatility (percentage)."""
    if atr_pct < 0.48:
        return 0  # don't trade
    elif atr_pct < 0.8:
        return 1.0  # normal
    elif atr_pct < 1.0:
        return 1.2  # slightly wider
    elif atr_pct < 1.5:
        return 1.5  # wide
    else:
        return 0  # don't trade





if __name__ == '__main__':
    # Test on a few tokens
    test_tokens = ['BTC', 'ETH', 'SOL', 'ALGO', 'CC', 'AVNT']
    for tok in test_tokens:
        result = should_trade(tok)
        atr = get_atr_pct(tok)
        atr_str = f'{atr:.4f}%' if atr is not None else 'N/A'
        print(f'{tok}: ATR={atr_str} → {result}')
