#!/usr/bin/env python3
# DO NOT UPDATE ANY VALUES IN THIS FILE BEFORE ASKING T!!!
# ── DISABLED SIGNALS (65 total) ───────────────────────────────────────────────
# pct_hermes, vel_hermes, hzscore, hmacd, mtf_momentum, momentum, phase_accel,
# fast_momentum, ema_angle, rs, gap_300, ma_cross, ma_cross_5m, hh_hl, guppy,
# macd_accel, trend_purity, ema9_sma20, r2_rev, r2_trend, exhaustion,
# counter_flip, squeeze_cross, zscore_pump, mtp_zscore, ema20_50+, volume_hl+,
# ma300_candle+, ma_cross_5m+/-, gap_300+/-, ema9_sma20+/-, exhaust+/-, guppy+/-,
# ma_cross+/-, r2_rev+/-, r2_trend+/-, trend_purity+/-, ema20_50-/-, fast_mom-,
# momentum+/-, mtf_momentum+/-, oc_*, pump_hunter, hl_copy_trader
# All set to False. See each section below for individual flags.

import os

# ── Base directories (mirrored from paths.py — single source for path constants) ──
HERMES_DATA = os.environ.get(
    'HERMES_DATA_DIR',
    os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'data')
)
WWW_DATA = os.environ.get('WWW_DATA_DIR', '/var/www/hermes/data')

# ── Derived: DB paths ─────────────────────────────────────────────────────────
RUNTIME_DB     = os.path.join(HERMES_DATA, 'signals_hermes_runtime.db')

# ── Derived: JSON / state files ──────────────────────────────────────────────
LOSS_COOLDOWN_FILE   = os.path.join(HERMES_DATA, 'loss_cooldowns.json')
FLIP_COUNTS_FILE     = os.path.join(WWW_DATA, 'flip_counts.json')

# ── Live Trading Toggle ───────────────────────────────────────────────────────
# Master kill switch — True = live trading enabled, False = paper only.
# DO NOT OUCH - If it is set to false then disable all real-money execution across the entire system - there is probably a critical bug.
# If this is set to false then DO NOT re-anble it, ask T, don't change any related flag unless T says so.
LIVE_TRADING_ENABLED = True

SHORT_BLACKLIST = {
    # High-volatility / inverse-beta tokens (shorting meme coins = lottery)
    'GRIFFAIN','BRETT','XLM','SNX','NIL','IP','TRB','ETHFI','EIGEN','S','VVV','SUI','LAYER','BERA','DYM','MAVIA','MEME','INIT','SOPH','XAI','ZEC','GAS','BLAST','MELANIA','ZETA','SPX','ARK','RUNE','AR',
    # TST, NXPC, CELO, ACE, YZY, ZEREBRO, WLFI, HBAR, MEGA removed 2026-08-07 — no specific block reason
    # TRUMP added 2026-08-08 — political meme coin, high volatility
    # Historical 0% SHORT win rate (2026-04-01 analysis):
    'SOL','MEW',        # avg SHORT pnl: deeply negative, bull market leader
    # HYPE re-added 2026-11-03 — T directive: 'add HYPE to the blacklists,
    # it's losing much more than it's winning'. Batch-5 trial (removed
    # 2026-08-03) is over: mirror HYPE SHORT 6T -$0.02, system HYPE SHORT
    # 24T 48%WR -$0.47 (verified 2026-11-03). NOTE: jup_yolo_mirrored stays
    # exempt on SHORT via directional_block (Option D) — mirror HYPE SHORT
    # still trades until that exemption is revoked.
    'HYPE',
    # HYPE, YGG removed for Batch 5 trial 2026-08-03
    # 0% SHORT win rate — add fresh
    # SYRUP removed for Batch 5 trial 2026-08-03
    # Additional high-beta / recent pumps (shorting pumps = catching knives)
    'POPCAT',  # meme pump history
    'VIRTUAL', 'MELANIA', 'FARTCOIN',  # meme coins
    'CASHCAT',  # brain_auditor 2026-09-29 — 2 consecutive pump-chain- SHORT hard_sl losses (-$0.68 24h), 0 winning SHORT trades 14d, low-cap meme with high reversibility
    # 2026-04-01: tokens with negative avg SHORT returns
    'RENDER', 'PORT3',
    # 2026-04-01: sketchy volume and price action
    'BOME',
    # 2026-04-01: persistent losses on both sides
    'USTC',   # both sides losing: avg LONG=-4.5%, avg SHORT=-0.3%
    'RSR',    # both sides losing: avg LONG=-3.5%, avg SHORT=-1.1%
    # Solana chain tokens — indexed on HL but NOT tradeable (orders fail silently,
    # guardian opens/closes phantom positions). Block both directions.
    'PANDORA', 'JELLY', 'FRIEND', 'FTM', 'CANTO', 'MANTA', 'LOOM',
    'BONK', 'WIF', 'PYTH', 'JTO', 'RAY', 'SRM', 'MNGO', 'APTOS',
    'SAGE', 'SAMO', 'DUST', 'HNT',
    # 2026-04-02: phantom orders — tokens generating guardian_missing closes via
    # openclaw systemd timers firing. Add to both SHORT and LONG blacklists.
    'OX', 'ORBS', 'LAUNCHCOIN', 'NEIROETH', 'NFTI', 'OMNI',
    # 2026-04-02: persistent losing SHORT directions (loss cooldown streak)
    'MINA',   # SHORT: streak=2, 4h cooldown, persistent losses
    # 2026-04-02: phantom positions — guardian_missing loop (all +0.00%)
    # AI16Z, BADGER, BLZ, FXS, HPOS removed for Batch 3 trial 2026-08-02
    'RLB', 'RNDR', 'SHIA',
    'MATIC', 'UNIBOT', 'MKR', 'MYRO',
    # 2026-04-04: systematic SHORT losses (net<=$-2.50, phantom trades excluded)
    # ENA re-added to SHORT_BLACKLIST 2026-09-15 — 11T/7d, 36.4% WR, -$0.56
    'ENA',
    'PENGU',   # SHORT net: -$4.36 (1 loss: conf-1s -$4.36)
    # 2026-04-10: CFX removed for Batch 3 trial 2026-08-02
    # 2026-04-19: STABLE — block both directions. Stablecoin pairs have no directional
    # thesis and generate phantom trades via guardian_missing closes.
    'STABLE',
    # 2026-04-19: PAXG — block SHORT. TP/SL rejected by HL (asset=187), guardian
    # self-closes on regime breach. No HL SL protection for SHORT entries.
    'PAXG',
    # 2026-04-22: APE — block both directions
    'APE',
    # 2026-04-22: PENDLE, POLYX — block both directions
    'PENDLE', 'POLYX',
    # 2026-04-22: BIO — block both directions
    'BIO',
    # 2026-04-24: REZ, HMSTR, BNB — block both directions (DOGE SHORT immediate ATR
    # self-close issue — tokens with near-zero ATR getting SL=0 from ATR engine, causing
    # instant HARD_SL_CLOSE failures. Blocking both directions until root cause fixed.)
    'REZ', 'HMSTR', 'BNB',
    # 2026-07-21: 48h/72h signal quality analysis — worst performing tokens
    # BANANA, GRASS removed for Batch 3 trial 2026-08-02
    # KNEIRO, KPEPE, PUMP, NOT removed for Batch 5 trial 2026-08-03
    # 2026-08-02: Batch 1 trial RE-BLACKLISTED (48h trial: 0% WR, minimal execution)
    # BABY, STBL: re-blacklisted 2026-08-01 (pre-trial data)
    # MOVE removed for Batch 5 trial 2026-08-03
    # UNI, LINEA, TIA, TURBO, BLUR, FET: re-blacklisted 2026-08-02 (pre-trial data)
    # ORDI, PEOPLE, AIXBT, ZK, CAKE: re-blacklisted 2026-08-02 (no execution during trial)
    # REMOVED 2026-08-12: INSUFFICIENT batch tokens — auto-re-blacklist via token_performance_monitor
    # 'BABY', 'STBL', 'UNI', 'LINEA', 'TIA', 'TURBO', 'BLUR', 'FET',
    # 'ORDI', 'PEOPLE', 'AIXBT', 'ZK', 'CAKE',
    # 2026-08-02: Batch 2 trial — OP kept (4T, 0% WR), rest removed
    'OP',
    # 'COMP', 'CRV', 'IMX', 'SAND', 'NEAR', 'DOT', 'ICP',
    # 'ATOM', 'INJ', 'FIL', 'ETC', 'ARB', 'LDO', 'APT',
    # 'SEI', 'MET', 'DASH', 'WLD',
    # 'ADA', (removed — defunct signals)
    # Batch 3/4/5 INSUFFICIENT — removed 2026-08-12
    # '2Z', 'AI16Z', 'BADGER', 'BANANA', 'BIGTIME', 'BLZ', 'CASHCAT', 'CFX',
    # 'CHIP', 'DOOD', 'ENA', 'FOGO', 'FTT', 'FXS', 'GMT', 'GRAM',
    # 'GRASS', 'HPOS', 'ONDO',
    # 'ALT', 'APEX', 'IO', 'MERL', 'MON', 'NEO', 'POL', 'PURR', 'SKR', 'STX',
    # 'SUSHI', 'USUAL', 'XPL', 'ZEN', 'ZORA', 'ZRO',
    # 'HYPE', 'KNEIRO', 'KPEPE', 'MOVE', 'NOT', 'PUMP', 'SYRUP', 'YGG',
    # 2026-08-05: Trash tokens — consistently lose, fire signals but never profit
    'GALA', 'STRK',
    # 2026-08-06: Worst switch offenders — signals flip direction, both sides lose
    'TAO', 'UMA', 'MOODENG', 'XMR', '0G',
    # 2026-08-07: 5 SL hits in 48h, -$0.28 total — both directions lose
    'KAITO',
    # 2026-08-07: HIP-3 asset, hl_copy SHORT signal — user requested block
    '@107',
    # 2026-08-07: Consistent losers — 48h + all-time net negative
    'TNSR',  # 18T all-time, 28% WR, -$0.22. 48h: 5T, 20% WR, -$0.30
    'VINE',  # 16T all-time, 19% WR, -$0.40. 48h: 5T, 40% WR, -$0.19
    # 2026-08-09: Worst performers (7d) — both directions bleed
    'AAVE',  # 17T 29.4% WR -$0.41
    'SKY',   # 13T 30.8% WR -$0.16
    'PNUT',  # 15T 33.3% WR -$0.13
    # 2026-08-08: Political meme coin, high volatility
    'TRUMP',
    # 2026-08-11: 5 trades, 0% WR, -$0.23 — low-price noise coin, all ATR SL hits
    'MEGA',
    # AUTO-BLACKLISTED 2026-08-12 — 35% WR threshold (5+ trades, 7d)
    'AXS', 'XRP',
    # 2026-08-15: both-direction losers (30d, min 3 trades each side)
    'MOVE',   # 15T 0% WR SHORT, 21T 24% WR LONG — -$1.72
    'PEOPLE', # 22T 18% WR SHORT, 10T 30% WR LONG — -$1.51
    'APEX',   # 24T 25% WR SHORT, 18T 22% WR LONG — -$1.48
    'TIA',    # 12T 33% WR SHORT, 16T 12% WR LONG — -$1.35
    'STBL',   # 9T 11% WR SHORT, 23T 26% WR LONG — -$1.34
    'UNI',    # 16T 6% WR SHORT, 9T 22% WR LONG — -$1.33
    'LINEA',  # 19T 26% WR SHORT, 11T 0% WR LONG — -$1.20
    'FET',    # 14T 7% WR SHORT, 12T 25% WR LONG — -$1.19
    'MORPHO', # 20T 25% WR SHORT, 30T 33% WR LONG — -$1.19
    'ZK',     # 11T 18% WR SHORT, 12T 25% WR LONG — -$1.12
    'ORDI',   # 22T 36% WR SHORT, 21T 24% WR LONG — -$1.07
    'SKR',    # 15T 33% WR SHORT, 15T 33% WR LONG — -$1.08
    # 2026-08-15: 96h both-direction loser
    '2Z',     # 3T 33% WR SHORT, 7T 29% WR LONG — -$0.28
    # 2026-08-24: tl_break SHORT losers — selling the bottom after sharp drops
    'BSV',    # 5T 20% WR, -$0.12. ext=4.4x, entered at bottom of -2.7% drop
    'DASH',   # 4T 25% WR, -$0.02. ext=5.4-5.8x, entered at bottom of -4.6% drop
    # 2026-08-24: extra fees — eats into margins
    'GRAM', 'ASTER',
    # 2026-09-10: ICP — persistent SHORT losses, all entries at local peaks
    # REMOVED from SHORT_BLACKLIST 2026-10-06 — ICP LONG now profitable (5T 100%WR +$0.23)
    # 'ICP',
    # 2026-09-21: NOT — 30d WR=30.8% LONG, -$1.10 total PnL, 18 trades, 2 wins last 10
    'NOT',
    # 2026-09-22: HEMI — 7T all-time, 0% WR LONG (-$0.44), 50% WR SHORT (-$0.09), $0.006 micro-price noise
    'HEMI',
    # 2026-09-27: pump-chain v5 evidence — 0% WR, consistent losers
    # REMOVED 2026-10-06 — GRASS SHORT now profitable (3T 33%WR +$1.29)
    # 'GRASS',
    'AZTEC',   # 3T pump-chain, 0% WR, -$3.63
    # REMOVED 2026-10-06 — BCH SHORT now profitable (3T 67%WR +$0.14)
    # 'BCH',
    # REMOVED 2026-10-06 — ATOM SHORT now profitable (6T 83%WR +$0.15)
    # 'ATOM',
    'W',  # brain_auditor 2026-10-10 — chop token: 4 hmacd_mtf-- SHORT trades 24h, 1W/3L net -$0.21. Oscillating both directions, signal re-fires into same chop. 30d: 9T 44.4% -$0.12. Watchdog verified. Remove when W trends.
}
LONG_BLACKLIST = {
    # HYPE added 2026-11-03 — T directive. Evidence: jup_yolo mirror HYPE LONG
    # 48T 59%WR net -$0.82 (the book's biggest bleed — losses ride 2x wins);
    # system-wide HYPE LONG 89T net -$0.05 (flat, no edge). Side effect: also
    # stops non-mirror HYPE LONG (41T +$0.77) — reversible here if T wants the
    # mirror-scoped alternative (drop HYPE from jup TRADEABLE_MARKETS instead).
    'HYPE',
    # 2026-04-22: BIO — block both directions
    'GRIFFAIN','BRETT','XLM','SNX','NIL','IP','TRB','ETHFI','EIGEN','S','VVV','SUI','LAYER','BERA','DYM','MAVIA','MEME','INIT','ZEC','GAS','BLAST','MELANIA','YZY','ZETA','BIO','MEW','PROVE',
    # TST, KAS removed 2026-08-07 — no specific block reason
    # ACE removed from LONG_BLACKLIST 2026-08-24 — re-enabled for longs
    # ACE re-blacklisted 2026-10-03 — 7d 3T 0W -$0.55 (bb-squeeze+ x2, pump-chain+), 14d 3W/8T 37.5% -$0.78 across 5 signals. Watchdog URGENT: coin-level bleed, not signal logic. Aug 24 removal was premature.
    # REMOVED 2026-10-08 — T directive: ACE had +6.3% bounce while BTC flat, 0 signals fired because blacklisted. 90d ACE LONG = 23T 60.9%WR +$0.04 (breakeven).
    # 'ACE',
    # TRUMP added 2026-08-08 — political meme coin, high volatility
    # PROVE re-blacklisted 2026-08-10 — 25% WR, -0.25% avg PnL, -$0.22 total
    'BOME', 'USTC', 'RSR',
    # 2026-04-24: REZ, HMSTR, BNB — block both directions
    'REZ', 'HMSTR', 'BNB',
    # 2026-07-21: 48h/72h signal quality analysis — worst performing tokens
    # BANANA, GRASS removed for Batch 3 trial 2026-08-02
    # KNEIRO, KPEPE, PUMP, NOT removed for Batch 5 trial 2026-08-03
    # 2026-08-02: Batch 1 trial RE-BLACKLISTED (48h trial: 0% WR, minimal execution)
    # BABY, STBL: re-blacklisted 2026-08-01 (pre-trial data)
    # MOVE removed for Batch 5 trial 2026-08-03
    # UNI, LINEA, TIA, TURBO, BLUR, FET: re-blacklisted 2026-08-02 (pre-trial data)
    # ORDI, PEOPLE, AIXBT, ZK, CAKE: re-blacklisted 2026-08-02 (no execution during trial)
    # REMOVED 2026-08-12: INSUFFICIENT batch tokens — see SHORT_BLACKLIST comment
    # 'BABY', 'STBL', 'UNI', 'LINEA', 'TIA', 'TURBO', 'BLUR', 'FET',
    # 'ORDI', 'PEOPLE', 'AIXBT', 'ZK', 'CAKE',
    # 2026-08-02: Batch 2 trial — OP kept, rest removed
    'OP',
    # 'COMP', 'CRV', 'IMX', 'SAND', 'NEAR', 'DOT', 'ICP',
    # 'ATOM', 'INJ', 'FIL', 'ETC', 'ARB', 'LDO', 'APT',
    # 'SEI', 'MET', 'DASH', 'WLD',
    'PANDORA', 'JELLY', 'FRIEND', 'FTM', 'CANTO', 'MANTA', 'LOOM',
    'BONK', 'WIF', 'PYTH', 'JTO', 'RAY', 'SRM', 'MNGO', 'APTOS',
    # 2026-04-02: phantom orders via openclaw systemd timers
    'OX', 'ORBS', 'LAUNCHCOIN', 'NEIROETH', 'NFTI', 'OMNI',
    # 2026-04-02: persistent losing LONG directions (loss cooldown streaks)
    'AERO', 'CHILLGUY', 'LIT', 'ANIME',  # LONG streaks
    # Batch 3/4/5 INSUFFICIENT — removed 2026-08-12
    # 'ADA', '2Z', 'AI16Z', 'BADGER', 'BANANA', 'BIGTIME', 'BLZ', 'CASHCAT', 'CFX',
    # NOT re-blacklisted 2026-09-21 — 30d WR=27.3% LONG, -$0.91 PnL, bypassed Hall of Shame (not in leaderboard)
    'NOT',
    # 'CHIP', 'DOOD', 'ENA', 'FOGO', 'FTT', 'FXS', 'GMT', 'GRAM',
    # 'GRASS', 'HPOS', 'ONDO',
    # 'ALT', 'APEX', 'IO', 'MERL', 'MON', 'NEO', 'POL', 'PURR', 'SKR', 'STX',
    # 'SUSHI', 'USUAL', 'XPL', 'ZEN', 'ZORA', 'ZRO',
    # 'HYPE', 'KNEIRO', 'KPEPE', 'MOVE', 'NOT', 'PUMP', 'SYRUP', 'YGG',
    # 2026-08-05: Trash tokens — consistently lose, fire signals but never profit
    'GALA', 'STRK',
    # 2026-08-06: Worst switch offenders — signals flip direction, both sides lose
    'TAO', 'UMA', 'MOODENG', 'XMR', '0G',
    # 2026-08-07: 5 SL hits in 48h, -$0.28 total — both directions lose
    'KAITO',
    # 2026-08-07: HIP-3 asset, hl_copy signal — user requested block
    '@107',
    # 2026-08-07: Consistent losers — 48h + all-time net negative
    'TNSR',  # 18T all-time, 28% WR, -$0.22. 48h: 5T, 20% WR, -$0.30
    'VINE',  # 16T all-time, 19% WR, -$0.40. 48h: 5T, 40% WR, -$0.19
    # 2026-08-09: Worst performers (7d) — both directions bleed
    'AAVE',  # 17T 29.4% WR -$0.41
    'SKY',   # 13T 30.8% WR -$0.16
    'PNUT',  # 15T 33.3% WR -$0.13
    # 2026-08-10: 48h loss clustering — consistently losing
    'AXS',   # 5T 0% WR -$0.19 — all losses
    'LINK',  # 5T 20% WR -$0.18 — mostly losses
    'CELO',  # 4T 50% WR -$0.05 — losses > wins
    # 2026-08-08: Political meme coin, high volatility
    'TRUMP',
    # 2026-08-11: 5 trades, 0% WR, -$0.23 — low-price noise coin, all ATR SL hits
    'MEGA',
    # AUTO-BLACKLISTED 2026-08-12 — 35% WR threshold (5+ trades, 7d)
    'XRP',
    # 2026-08-15: both-direction losers (30d, min 3 trades each side)
    'MOVE',   # 21T 24% WR LONG, 15T 0% WR SHORT — -$1.72
    'PEOPLE', # 10T 30% WR LONG, 22T 18% WR SHORT — -$1.51
    'APEX',   # 18T 22% WR LONG, 24T 25% WR SHORT — -$1.48
    'TIA',    # 16T 12% WR LONG, 12T 33% WR SHORT — -$1.35
    'STBL',   # 23T 26% WR LONG, 9T 11% WR SHORT — -$1.34
    'UNI',    # 9T 22% WR LONG, 16T 6% WR SHORT — -$1.33
    'LINEA',  # 11T 0% WR LONG, 19T 26% WR SHORT — -$1.20
    'FET',    # 12T 25% WR LONG, 14T 7% WR SHORT — -$1.19
    'MORPHO', # 30T 33% WR LONG, 20T 25% WR SHORT — -$1.19
    'ZK',     # 12T 25% WR LONG, 11T 18% WR SHORT — -$1.12
    'ORDI',   # 21T 24% WR LONG, 22T 36% WR SHORT — -$1.07
    'SKR',    # 15T 33% WR LONG, 15T 33% WR SHORT — -$1.08
    # 2026-08-15: 96h both-direction loser
    '2Z',     # 7T 29% WR LONG, 3T 33% WR SHORT — -$0.28
    # 2026-08-24: tl_break losers — block both directions
    'BSV',    # 5T 20% WR, -$0.12
    'DASH',   # 4T 25% WR, -$0.02
    # 2026-08-24: extra fees — eats into margins
    'GRAM', 'ASTER',
    # 2026-09-08: grind_breakout backtest — 10% WR LONG, -2.742% avg PnL (tight params)
    # trend_momentum backtest — 12% WR, -2.07% (listed as top underperformer)
    'AVNT',
    # 2026-09-22: HEMI — 7T all-time, 0% WR LONG (-$0.44), $0.006 micro-price noise, both sides lose
    'HEMI',
    # 2026-09-27: pump-chain v5 evidence — 0% WR, consistent losers
    # REMOVED 2026-10-06 — GRASS LONG now profitable (2T 50%WR +$1.43 pump_chain)
    # 'GRASS',
    'AZTEC',   # 3T pump-chain, 0% WR, -$3.63
    'BCH',     # 2T pump-chain, 0% WR, -$2.59 (LONG still losing)
    'ATOM',    # 2T pump-chain, 0% WR, -$2.56 (LONG still losing)
}
BROAD_MARKET_TOKENS = {'SOL', 'BTC', 'ETH', 'DOGE', 'XRP', 'ADA', 'AVAX', 'DOT', 'LINK', 'MATIC', 'UNI', 'ATOM'}

# ── Favorites ─────────────────────────────────────────────────────────────────
# Proven performers — high WR + profitable + decent sample.
# Cross-check: no token in SHORT_BLACKLIST or LONG_BLACKLIST.
# AUTO-UPDATED daily by favorites_updater.py.
FAVORITES_LONG = {
    'ADA',
    'DOT'
}
FAVORITES_SHORT = {
    'CC', 'BANANA', 'SAND', 'AVNT', 'PUMP'
}
# Legacy combined set for backwards compatibility
FAVORITES = FAVORITES_LONG | FAVORITES_SHORT

FAVORITES_MULT = 1.2          # Score multiplier in signal_compactor _score_signal()
FAVORITES_SIZE_MULT = 1.5     # Position size multiplier in decider_run ($11 → $16.50)
FAVORITES_RESIDENCY_DECAY = 0.12  # Staleness decay rate for favorites (default 0.2 → 5min, 0.12 → ~8.3min)

# Penalty list — consistent underperformers get deprioritized (not blacklisted).
# Blacklist = never trade. Penalty = tradeable but low priority.
# Note: Tokens in FAVORITES should NOT be in PENALTY_TOKENS (causes conflicting multipliers)
PENALTY_TOKENS = {'ALT','CASHCAT','COMP','ENS','ETH','MERL','MET','MON','NEO'}
PENALTY_MULT = 0.7              # 30% score penalty in signal_compactor _score_signal()

# ── Losers List — underperformers get deprioritized ──────────────────────────
# AUTO-UPDATED daily by losers_tracker.py (direction-specific)
# Note: Tokens should NOT be in both FAVORITES and LOSERS for same direction
LOSERS_LONG = {
    'BTC',  # MOVED from LOSERS 2026-10-24 — CEO UNCLOG-2 #1 (consult 20261024T154339Z, T directive 15:40): BTC's losers-bleed is LONG/manual (7d BTC LONG 17T 41.2% incl. one -21.37% ai-trader-manual cut; 7d BTC SHORT 9T 44.4% flat -$0.05). decider's legacy-LOSERS HARD-BLOCK/conf-penalty is direction-blind — it zeroed BTC SHORT conf (88%→0%) and blocked the only 2 actionable BTC SHORTs of the 10-24 dump. Size path (decider _get_dynamic_position_size) + compactor penalty already honor LOSERS_LONG directionally.
    'BIGTIME', 'ETC', 'GMT', 'HBAR', 'IO', 'NOT', 'SUSHI', 'WLFI'
}
LOSERS_SHORT = {
    'DOT', 'ZRO'
}
# Legacy combined set — DIRECTION-BLIND in decider (HARD-BLOCK + conf penalty).
# BTC removed 2026-10-24 → LOSERS_LONG (see above). ME/PUMP left per CEO scope.
LOSERS = set()
















































































# Promotion criteria (add to losers)
LOSERS_MIN_TRADES = 5              # Minimum trades in 7d to evaluate
LOSERS_ADD_WR_THRESHOLD = 50.0     # Below this WR → add (coins with 50%+ WR should not be losers)
LOSERS_ADD_PNL_THRESHOLD = -0.50   # Below this PnL → add
LOSERS_ADD_CONSECUTIVE_LOSSES = 5  # This many losses in a row → add
LOSERS_ADD_WR_COLLAPSE = 20.0      # Dropped this much from 30d avg → add
LOSERS_AUTO_DISABLE_WR = 30.0      # Below this WR with 10+ trades → permanent disable
LOSERS_AUTO_DISABLE_MIN_TRADES = 10

# Demotion criteria (remove from losers)
LOSERS_REMOVE_WR_THRESHOLD = 50.0  # Must be above this to exit (50%+ WR = not a loser)
LOSERS_REMOVE_PNL_THRESHOLD = 0.0  # Must be profitable to exit
LOSERS_COOLDOWN_DAYS = 3           # Must be out for 3 days before re-adding

# Multipliers
LOSERS_MULT = 0.3                  # 70% score penalty in signal_compactor (tightened from 0.5, 2026-09-16 — losers like AIXBT/KAS still trading despite penalty)
LOSERS_SIZE_MULT = 0.5            # 50% position size reduction
LOSERS_CONF_PENALTY = -50         # Confidence point penalty (tightened from -30, 2026-09-16 — need heavier hand to suppress losers)

# Hard block — coins with WR below this are completely blocked from trading
LOSERS_HARD_BLOCK_WR = 40.0       # Below this WR = no trading at all

# Signal source blocklist — block ENTIRE signal sources that are broken/baselined
# Blocked sources will be filtered out at the signal_schema.py level before hotset
# Deliberate PREFIX blacklist — NOT substring (the exact-match discipline
# below stays: 'vel-hermes' must not block 'vel-hermes+'). For signals whose
# name is family-stamped with a numeric suffix.
# 'r2v2-long' added 2026-12-14 (CEO 20261214T171942Z Q2 kill line, COMPLETED):
# the signal emits f'r2v2-long{bars_since}' for ANY bars_since >= 3
# (r2_trend_v2_long.py:183), so the exact entry 'r2v2-long3' blocked only ONE
# suffix — r2v2-long6 traded 12-11 straight through the "killed" family. The
# CEO's kill targets the signal family; this prefix completes it.
# Revert = remove the prefix entry.
SIGNAL_SOURCE_BLACKLIST_PREFIX = ('r2v2-long',)
SIGNAL_SOURCE_BLACKLIST = {
    # COMMENTED OUT 2026-05-05 — Redundant with Layer 2 kill-switches in signal_schema.py add_signal().
    # Kept for reference during testing.
    # NOTE (2026-04-18): 'hzscore' removed from blacklist — compute_score never generates
    # it solo (always 'momentum'). Only hzscore+/hzscore- are written via _run_mtf_macd_signals
    # as directional sub-sources in merged signals, which are not in the blacklist.
    # 'hzscore' was blocking hzscore+,hzscore- combos that historically had 58% WR.
    # 'rsi-confluence',  # 0% WR across 7+ trades — suppress entirely
    # 'rsi_confluence',  # same source, underscore variant (signal_type field)
    # 2026-04-18: BLOCK rsi as a component — it adds no predictive value (mtf-momentum,rsi
    # has 56.7% rejection rate). It contaminates good signals and hurts win rate.
    # 'rsi',
    # 2026-04-13: Solo sources with no independent confirmation — block at trade entry.
    # pct-hermes,vel-hermes combo is tracked in SCORING_TABLE for boost purposes.
    # Both pct-hermes and vel-hermes are individually BLOCKED in SIGNAL_SOURCE_BLACKLIST
    # (solo sources with no independent confirmation). The combo survives because the
    # blacklist only matches individual entries, not compound source strings.
    # BUG FIX (2026-04-13): bare pct-hermes = combo-only, never solo. Block it here so it
    # can't slip through the hot-set preservation filter (ai_decider.py line 1742).
    # 2026-04-19: BLOCKED — solo source with no independent confirmation (overturned 2026-05-05)
    # vel-hermes- unblocked for re-test: 45% WR, +0.404% avg PnL — our best avg SHORT signal.
    # vel-hermes+ stays blocked: WR=31%, avg=-0.127%, negative total PnL.
    # NOTE: 'vel-hermes' bare sentinel removed — vel-hermes+/vel-hermes- now handled individually.
    # 'vel-hermes+',  # kept blocked: 31% WR, -0.127% avg, negative total PnL
    # vel-hermes- intentionally NOT here — test re-enabled 2026-05-05
    # FIX (2026-04-18): hwave removed — compute_score never generates bare hwave.
    # Only hwave+/hwave- are written as directional sub-sources in merged signals.
    # hwave was blocking hwave+,hwave- combos that historically had good WR.
    # 'rsi-hermes',
    # 'hmacd_bare+-',  # bare MTF disagreement — both + and - present (merge artifact)
    # 'hmacd_bare-+',  # bare MTF disagreement — both - and + present (merge artifact)
    # NOTE: hzscore+,hzscore- merge artifacts are now IMPOSSIBLE because
    # _run_mtf_macd_signals generates directional suffixes (+/-) per direction.
    # Both + and - for same token+direction can't coexist to merge.
    # 2026-04-20: support_resistance blocked — underperforming in backtest
    #'support_resistance',
    # 'conf-1s',
    # 2026-04-19: BLOCK hzscore- and bare hzscore — losing signal, blocks itself out
    # 2026-04-20: hzscore+ UNBLOCKED — directional variant with independent confirmation
    # 2026-04-20: hzscore+ BLOCKED again — combining with ma_fast produces wrong direction
    #'hzscore-',   # hzscore-/vel-hermes- and all combos — bad WR
    #'hzscore+',   # wrong direction when combined with ma_fast SHORT
    # 'hzscore',    # bare hzscore (no directional suffix)
    # 2026-04-19: BLOCK pattern_scanner — too many false positives, kills win rate
    # 'pattern_scanner',
    # 2026-04-20: BLOCK pct-hermes- directional variant — solo source, no independent confirmation
    # pct-hermes- fires SHORT at price near BOTTOM of range (catches falling knives). Block it.
    # pct-hermes+ is CONTROLLED BY FLAG (PCT_HERMES_PLUS_ENABLED=True) — 100% WR, +$2.31.
    # Also add exact-match entries so they block even in multi-signal combos
    # (e.g. 'hzscore+,pct-hermes-' would bypass without this).
    # 'pct-hermes-',
    # 'pct-hermes+' REMOVED from blacklist 2026-05-05 — Layer 2 flag PCT_HERMES_PLUS_ENABLED controls it
    # 'pct-hermes',   # bare — combo-only; controlled by PCT_HERMES_ENABLED
    # 2026-04-20: BLOCK ma_cross — longs catastrophic (-1800 to -4000% net), shorts marginal.
    # Golden/death cross too lagging. Confirmed via 163-token backtest: 8/50 SHORT >> 10/200.
    #'ma-cross',
    # 2026-04-22: BLOCK r2_rev — losing signal source, removed from active trading
    # 'r2_rev',
    # 2026-04-26: BLOCK oc-zscore-v9 +/- variants — external signal at minimum threshold
    # (val=2.0 = exactly the threshold, barely above floor), conf=81%, cannot verify
    # OC's internal z-score calc (lookback unknown, data source unknown). Being
    # conflated by the compactor with valid signals to hit 99% confidence, masking
    # mediocre signal strength. Blocks all directional variants.
    # 'oc-zscore-v9+',
    # 'oc-zscore-v9-',
    # 'oc-zscore-v9',
    # 2026-04-27: BLOCK oc-mtf-rsi — underperforming signal, no edge in backtest
    # 'oc-mtf-rsi',
    # 'oc-mtf-rsi+',
    # 'oc-mtf-rsi-',
    # 'oc-mtf-macd+',
    # 2026-05-05: BLOCK gap-300- — 14.3% WR, -1.52% PnL across 7 trades. Worst active loser.
    # 'gap-300-',
    # 'gap300-5m+',
    # 'gap300-5m-',
    # 'gap-300+',
    # 2026-05-05: BLOCK fast-momentum- — losing signal (controlled by FAST_MOMENTUM_ENABLED flag)
    # 'fast-momentum-',
    # 2026-05-05: BLOCK ma-cross-5m+ — WR=19%, avg=-0.185%, total=-$3.88 across 21 trades.
    # ma-cross-5m- (SHORT) has WR=56% avg=+0.68% so only block LONG variant.
    # 'ma-cross-5m+',
    # 2026-05-05: BLOCK hhh-long4/hhh-long5 — WR=22-33%, negative total PnL across 15 trades.
    # hhh-short4/5 remain unblocked (proven SHORT combos).
    # 'hhh-long4',
    # 'hhh-long5',
    # 2026-05-05: BLOCK vel-hermes+ — WR=31%, avg=-0.127%, negative total PnL.
    # vel-hermes- is already blocked via bare 'vel-hermes' base match.
    # 'vel-hermes+',
    # 2026-05-05: pct-hermes+ REMOVED from blacklist — 100% WR, +$2.31 on 3 trades.
    # Controlled by PCT_HERMES_PLUS_ENABLED flag. pct-hermes- remains blocked (catches knives).
    # 2026-05-05: pct-hermes bare sentinel REMOVED — now controlled by *_ENABLED flags.
    # pct-hermes+ unblocked above, pct-hermes- remains blocked via line below.
    # 'pct-hermes-',
    # 'pct-hermes',   # bare — combo-only, no standalone value; blocked via *_ENABLED
    # 2026-08-03: BLOCK pattern_scanner — 0% WR (0/6), -$0.55 in 24h. No flag mapping
    # in decay detector, blocking at source level is the only kill mechanism.
    'pattern_scanner',
    # bb_bounce re-enabled 2026-08-05 by T — WR=50% after data corruption fix
    # 2026-08-05: BLOCK pattern_wolf — 0% WR (10 trades 7d), -$1.38. No edge found.
    # All variants: pattern_wolf, pattern_wolf_wave_bull, pattern_wolf_wave_bear.
    'pattern_wolf',
    # 2026-08-05: BLOCK accel-300 — 0% WR over 48h, no edge. All variants dead.
    # Covers: accel-300+, accel-300-, accel-300-vel+, accel-300-vel-.
    # NOTE: validate_source() does exact match — 'accel-300' does NOT match longer names.
    # Added 2026-09-28: accel-300-breakout 28.6% WR, -$0.12 (7d), 11 trades since Aug 5.
    # Added 2026-09-28: accel-300-v4-short- 20% WR, -$0.26 (30d), slipped through exact match.
    'accel-300',
    'accel-300-breakout',
    # r2v2-long3 added 2026-12-14 (CEO 20261214T171942Z Q2 kill line): 7d 14T 14.3% WR net -$0.77, all
    # 12-08->12-10; dead NORMAL cell by own registry (#312) + clonehunt CLOSED, yet still passing
    # confluence 12-13 (SYRUP). Soft kill line (not ENABLED=False — CEO chose 'can re-fire').
    # Revert = remove this entry.
    'r2v2-long3',
    'accel-300-v4-short-',
    # 2026-08-12: BLOCK hzscore+ standalone — 13T -$0.20 38.5% WR (7d), 6T -$0.09 33% WR (24h).
    # Combos unaffected: hzscore+,return_exhaustion_long 58.3%, hzscore+,mover+ 80%,
    # bb_bounce+,hzscore+ 50%. validate_source() only blocks exact match for single-signal.
    'hzscore+',
    # CEO 2026-08-15: BLOCK return_exhaustion- SHORT — ALL SL hits are losses (0% WR).
    # Affected combos: hzscore-,return_exhaustion- 5T -$0.42, ma100-cross,return_exhaustion- 4T -$0.39,
    # return_exhaustion- 2T -$0.23, return_exhaustion-,tl_break_short 1T -$0.12,
    # return_exhaustion-,vortex_break_short 1T -$0.09. Total: 13T -$1.25.
    # validate_source() blocks combos containing this as component.
    'return_exhaustion-',
}
SERVER_NAME = 'Hermes'
MAX_OPEN_POSITIONS = 6   # max open paper positions

# ── Scanner Position Limits ─────────────────────────────────────────────────────
# Unified limits for scanner slot allocation (unified_scanner.py)
# These prevent over-concentration in any single category
MAX_HYPE_POSITIONS = 5   # max open positions in top-hype tokens
MAX_SOL_POSITIONS  = 5   # max open positions in SOL-tier tokens
MAX_TOTAL_POSITIONS = 10  # max total open positions across all tokens

# ── Speed Tracker Constants ──────────────────────────────────────────────────────
# Centralized speed/momentum thresholds — used by signal_gen.py, decider_run.py,
# position_manager.py, and speed_tracker.py.
# SPEED FEATURE: filters slow/stale tokens from signal generation and hot-set.
SPEED_MIN_THRESHOLD   = 30    # pctl < 30 → token blocked from signal generation (lowered from 35 — critical starvation at 0.33/hr, need accel-300+ entries)
SPEED_MIN_THRESHOLD_LONG = 50  # LONG needs faster momentum — speed<60 LONG = -$2.82/7d (61T). 50 filters the slowest losers. profitability-fix-plan 2026-09-15
SPEED_BOOST_THRESHOLD = 70    # pctl >= 70 → entry threshold lowered 5% (easier entry)
SPEED_BOOST_FACTOR   = 0.95  # multiply entry threshold by this (lower = easier)
SPEED_HOTSET_WEIGHT  = 0.25  # 25% weight for speed in hot-set effective_conf calculation
                              # Formula: speed_pts = (speed_pctl - 50) / 100 × SPEED_HOTSET_WEIGHT × sig_conf
SPEED_HOTSET_THRESHOLD = 80   # pctl >= 80 → qualifies for speed-based hot-set boost
SPEED_ABS_MIN_THRESHOLD = 2.5  # % — absolute speed floor per 5m bar. Tokens with
                              # abs_speed < this are blocked regardless of percentile.
                              # Derived from retrospective: abs_speed >= 2.5% turns the
                              # system profitable (58 trades, 41% WR, +11.86% net).
                              # The percentile gate (SPEED_MIN_THRESHOLD=20) and the abs
                              # gate are BOTH applied — token must pass BOTH checks.
SPEED_HOTSET_BONUS   = 0.15  # +15% score boost for pctl >= 80 (legacy, used in compaction)
# ── Velocity Window Params (speed_tracker.py) ──────────────────────────────────
# Windowed avg replaces single-point vel_5m to avoid noise from one ref candle.
# vel_5m is now the MEAN of the last VEL_5M_WINDOW candle returns (per-candle %).
# STALE threshold is also per-candle, so it needs to be much smaller than the
# old 0.2% single-point value (which measured total move over 5 candles).
VEL_5M_WINDOW  = 5    # candles to average for 5m velocity  (5 = 5 min for 1m data)
VEL_15M_WINDOW = 15   # candles to average for 15m velocity (15 = 15 min for 1m data)
VEL_30M_WINDOW = 6    # candles to average for 30m velocity (6 × 5m candle = 30 min)
                        # NOTE: speed_tracker reads candles_5m, so 6 candles = 30min correctly.
                        # Do NOT change to 30 — that would make it 150min on 5m data.
VEL_STALE_THRESHOLD_PCT = 0.05  # % per candle — below this = "flat" for stale detection
                                        # 0.05%/candle × 5 candles ≈ 0.25% total = old 0.2% feel
                                        # but smooths micro-noise from single ref candles
OVEREXTENDED_THRESHOLD  = 3.0  # % — vel must exceed this to be "overextended" (per-candle windowed)
MOMENTUM_EXHAUSTION_THRESHOLD = 0.5  # % — if price moved this much in 30m, don't enter (catches tops)
STALE_WINNER_TIMEOUT_MINUTES = 120  # close winners flat for 120+ min (was 60 — BABY flat 60min then broke out to +12% account; stale_exit stole it from trailing stop)
STALE_LOSER_TIMEOUT_MINUTES = 8   # cut losers flat for 8+ min (was 10)
STALE_WINNER_MIN_PROFIT = 0.6    # % profit required to be a "winner" (was 0.8%)
STALE_LOSER_MAX_LOSS   = -1.0   # % loss required to be a "loser" (was -0.6, widened 2026-10-01 to match CL_TIER1_MIN_PCT=-1.00. -0.6 was cutting stalled trades before they could reach trail activation +0.40% and recover.)

# ── Cascade Flip Constants ──────────────────────────────────────────────────────
# Used by cascade_flip.py and position_manager.py
CASCADE_FLIP_ENABLED = False  # DISABLED 2026-09-04 — see brain/plans/cascade_flip_v3.md
CASCADE_FLIP_MAX     = 3      # max flips per token before permanent lockout

# ── Cascade Flip v2 Constants ──────────────────────────────────────────────────
# v2: unified scoring engine with directional momentum + adaptive thresholds
# DISABLED 2026-09-04 — v2 flips on lagging indicators (MTF/MACD), catches waves too late
CASCADE_FLIP_V2_ENABLED = False

# Scoring weights (sum = 100 max)
CFV2_MTF_MAX_PTS       = 30   # MTF alignment component
CFV2_CASCADE_MAX_PTS   = 25   # cascade active component
CFV2_MACD_MAX_PTS      = 20   # MACD exit signal component
CFV2_MOMENTUM_MAX_PTS  = 25   # momentum confirmation component

# Momentum thresholds
CFV2_VEL_STRONG        = 1.0  # velocity magnitude for full momentum pts
CFV2_VEL_MODERATE      = 0.5  # velocity magnitude for moderate pts

# Post-flip protection
CFV2_POST_FLIP_MIN_CYCLES  = 3     # pipeline cycles before re-evaluation
CFV2_POST_FLIP_COOLDOWN_M  = 15    # minutes between flips on same token

# Flip budget thresholds (adaptive based on win rate)
CFV2_BUDGET_WIN_RATE_HIGH  = 0.60  # above this → budget=5
CFV2_BUDGET_WIN_RATE_LOW   = 0.40  # below this → budget=1
CFV2_BUDGET_DEFAULT        = 3     # default when insufficient data
CFV2_BUDGET_MIN_TRADES     = 3     # minimum trades before adaptive budget kicks in

# ── Trade Sizing Constants ──────────────────────────────────────────────────────
DEFAULT_TRADE_SIZE_USDT = 11.0  # FALLBACK only — actual sizing uses _get_trade_size_usdt()
                                 # (7% of withdrawable balance, scales with account growth).
                                 # This is NOTIONAL (including leverage), not margin.
                                 # At 5x: $11 notional = $2.20 margin risked.
                                 # NOTE: do NOT use this for PnL calculations — use
                                 # hl_notional_usdt (actual HL notional) or
                                 # hype_realized_pnl_usdt (HL ground-truth) instead.
HL_MIN_NOTIONAL_USDT     = 11.0 # HL minimum NOTIONAL ($10 + $1 buffer)

# ── Kelly Criterion Sizing (from Trading Books) ──────────────────────────────
KELLY_ENABLED = False           # Disabled until 50+ trades per signal
KELLY_FRACTION = 0.25          # Quarter-Kelly (conservative: 50% growth, 12% drawdown)
KELLY_MAX_POSITION_PCT = 0.05  # Max 5% of bankroll per trade
KELLY_MIN_POSITION_USDT = 11.0 # HL minimum notional ($10 + $1 buffer)
KELLY_MAX_POSITION_USDT = 20.0 # Maximum $20 per trade (hard cap)
KELLY_MIN_TRADES = 50          # Minimum trades before Kelly activates
KELLY_DRAWDOWN_CIRCUIT_BREAKER = 0.10  # Stop Kelly at 10% drawdown

# ── Signal Quality Gate ───────────────────────────────────────────────────────
SIGNAL_QUALITY_ENABLED = True
SIGNAL_QUALITY_MIN_GRADE = 'C'  # Only trade C or better (A, B, C)
SIGNAL_QUALITY_MIN_SHARPE = 1.0
SIGNAL_QUALITY_MIN_PROFIT_FACTOR = 1.5

# ── Regime Detection ──────────────────────────────────────────────────────────
REGIME_ENABLED = True
REGIME_SIZE_ADJUST = True      # Adjust size based on regime

# ── Phase 1 Extensions (from Position Sizing Spec) ────────────────────────────

# Signal Weighting
SIGNAL_WEIGHT_ENABLED = True
SIGNAL_WEIGHT_A = 1.5          # Grade A: strong edge
SIGNAL_WEIGHT_B = 1.2          # Grade B: good edge
SIGNAL_WEIGHT_C = 1.0          # Grade C: moderate edge
SIGNAL_WEIGHT_D = 0.8          # Grade D: weak edge
SIGNAL_WEIGHT_F = 0.5          # Grade F: no edge

# Drawdown-Responsive Sizing
DRAWDOWN_ENABLED = True
DRAWDOWN_TIER_1_PCT = 0.05     # 5% drawdown → 0.5x size
DRAWDOWN_TIER_1_MULT = 0.5
DRAWDOWN_TIER_2_PCT = 0.10     # 10% drawdown → 0.25x size
DRAWDOWN_TIER_2_MULT = 0.25

# Portfolio Heat Limit
PORTFOLIO_HEAT_ENABLED = True
MAX_PORTFOLIO_HEAT = 0.15      # Max 15% total risk
DEFAULT_STOP_DISTANCE = 0.02   # Default 2% stop distance for heat calc

# Conservative Mode
CONSERVATIVE_MODE_ENABLED = False
CONSERVATIVE_MODE_MULTIPLIER = 0.5

# ── Support & Resistance Signal Constants ─────────────────────────────────────
# Used by rs_signals.py (top-level) and signals/rs.py (signals/ scanner)
# NOTE: signals/rs.py had hardcoded values that diverged from this file.
#       All RS constants are now centralized here.
RS_SIGNAL_TYPE       = 'support_resistance'
RS_LOOKBACK_CANDLES  = 4700   # candles to analyze (~3+ days of 1m)
RS_LEVEL_LOOKBACK    = 300     # swing high/low detection window
RS_ATR_PERIOD         = 30     # ATR lookback for proximity normalization
RS_CLUSTER_ATR       = 1.0   # cluster levels within 1.0 * ATR of each other
RS_PROXIMITY_K       = 4.0    # fire if price within 4.0 * ATR of a level (was 3.0 — ASTER setup needed K=3.47; 4.0 gives breathing room for low-vol tokens)
RS_MIN_TOUCHES       = 30       # minimum touches for valid level (was 120 — only 4 tokens passed; 30 lets 85% qualify including ASTER)
RS_DECIDER_MIN_TOUCHES = 30    # minimum touches for decider to approve (synced with RS_MIN_TOUCHES)
RS_TOUCH_HARD_CAP       = 200  # block signals when touch_count >= 200 — (was 120 which was blocking the best-performing SHORT bucket at 151-200 tc: 66.7% WR avg +2.0% PnL; 201-300 zone is the natural ceiling at 17.4% WR)
RS_LEVEL_BROKEN_LOOKBACK = 200  # candles to check for level-invalidation (was hardcoded 20) — ~8hrs on 1m; catches support/resistance flips
RS_DECIDER_ZBONUS_TOUCHES = 20  # relaxed threshold (20 vs 30) when |z_score| > 2.5 — strong momentum offsets weak level
RS_DECIDER_ZBONUS_ZSCORE = 2.5  # z-score threshold for relaxed touch requirement
RS_DECIDER_CONF_PENALTY = 15   # confidence point deduction when touches below threshold
RS_DECIDER_CONF_FLOOR  = 60   # effective confidence below this → trade is blocked (was 55)
RS_BROKEN_SHORT_ENABLED = False  # DISABLED 2026-07-21 — broken support SHORT = 26.5% WR (53/200), massive drag
RS_BROKEN_RESISTANCE_LONG_ENABLED = False  # DISABLED — broken resistance LONG fires when price breaks through resistance, expecting bounce, but momentum is bearish and price continues down (BLUR/BRETT loss pattern)
RS_COOLDOWN_HOURS    = 10    # cooldown between RS signals per token+direction (was 8h)
RS_MIN_CONFIDENCE    = 88     # minimum confidence (was 85 — stronger signals)
RS_MAX_CONFIDENCE    = 88     # R&S is structural — cap below momentum signals

# Recency weighting — fresh levels outperform ancient ones
RS_RECENCY_WINDOW    = 100    # lookback for recency-weighted touch count
RS_RECENCY_BOOST_K   = 3.0   # multiplier: each recent touch counts as K ancient touches

# Bounce confirmation — what counts as a "touch" off a level
RS_BOUNCE_LOOKBACK   = 200     # was 6, candles to check for bounce confirmation
RS_BOUNCE_THRESH_ATR = 0.33  # touch: price came within 0.33 * ATR(14) of the level (was 1.0 — touch gate was 0.2ATR but bounce required 3x that to confirm, structurally impossible; 0.33 makes touch=0.067ATR and bounce follow-through achievable at 0.025% absolute)
RS_ATR_DIST_FALLBACK   = 999  # fallback value for atr_dist when atr_pct is 0 (degenerate) — used in signal dict
RS_SOURCE_PREFIX     = 'rs'  # signal source prefix for logging

# ── ATR TP/SL Constants ────────────────────────────────────────────────────────
# Used by position_manager.py and self_close_watcher.py for ATR-based SL/TP
#
# Trailing SL / TP — _collect_atr_updates / tpsl_utils.compute_atr_sl_tp
# TUNED 2026-07-28: trailing SL with breakeven floor is the real profit protector
# Analysis: SL width barely matters when trailing+breakeven is active.
# Best combo: SL=0.8%, TP=1.5%, trail_act=0.25%, trail_dist=0.20% → +11.25% PnL, 57% WR
ATR_SL_MIN             = 0.015   # 1.5% floor — CEO Oct 16: widened from 1.3%. WLD SL was -0.30% from entry (way below min).
ATR_SL_MAX             = 0.025  # 2.5% cap — REVERTED 2026-10-31 brain_auditor #208 from the 2026-10-27 coupled trial (4.0). Trigger: pre-registered guard in data/shadow_disposition.json fired — single HML exit −7.10% acct < −6.5% limit (MON #16586). Leg evidence is thin on its own: only 1/142 trial trades had an SL wider than 2.5% (CRV #16532, a winner) so this leg is near-inert; it reverts because the trial was authorized as a pair. MUST match ATR_SL_MAX_INIT. CEO override window 24h from the kanban ticket. Prior trial: 4.0% (2026-10-27), before that 2.5% (widened from 2.0 Oct 16).
ATR_SL_MIN_EXTREME     = 0.015  # 1.5% floor for EXTREME regime — matches ATR_SL_MIN
ATR_TP_MIN             = 0.015   # 1.5% floor — match ATR_SL_MIN
ATR_TP_MAX             = 0.020   # 2.00% cap — widened 2026-08-07 (was 1.5%) to maintain R:R with wider SL (SL cap back to 2.5% after the 2026-10-31 trial revert — R:R at cap ~0.8:1). PM_TRAIL handles profit-taking.
ATR_TP_K_MULT          = 2.0    # TP = 2.0x SL — CEO 2026-09-29: widened from 1.5x. SHORT R:R 0.59:1 (avg_win $0.088 vs avg_loss $0.149). Only 0.9% of 7d trades hit TP — unreachable at 1.5x. 2.0x gives SHORT winners room to reach 4% TP before PM_TRAIL. PM_TRAIL handles most exits.
# Only push SL/TP to HL when delta exceeds this threshold
ATR_UPDATE_THRESHOLD   = 0.0015  # 0.15% — delta gate for HL order updates

# ── STOP-TIGHTEN GATE (registry: data/shadow_disposition.json → stop-asymmetry-highwr) ──
# ADD-ONLY block (2026-10-31) — no existing value changed; new inert constants
# added under the established STORM_*/CHASE_* block pattern (the header rule
# covers EXISTING values; adding a new block is the sanctioned pattern).
# Study (2026-10-31): on the two highest-WR signals (jup_yolo_mirrored 58.5%,
# volume-buildup- 60.7%) the inverted 2:1 R:R lives on the STOP SIDE. A
# backstop stop at 1.0% price from entry, clamped at EVERY ATR SL
# placement/replacement, recovers +$2.74/30d (jup) and +$0.84/30d (vb-) with
# gross WR exactly unchanged (zero winners touch 1.0%; at X=1.0% every
# would-stopped trade was a loser).
# ── LIVE FLIP 2026-11-04 (CEO consult 20261104, SHIP-LIVE; T speed override
# "running out of time", standing delegation = CEO label = go) ───────────────
# Two values moved together: MAX_PRICE_PCT 1.0 -> 0.75 AND ENFORCE False -> True.
# RATIONALE: HML (CUT_LOSER) fires at -4% ACCOUNT @ lev 5.0 = -0.80% PRICE, so
# the old 1.0% cap never bound — measured 0/35 log-joined trades reached it,
# delta $0.00 (read-1 of stop-tighten-enforce-eval, 2026-11-02). 0.75% beats
# the HML price equivalent by 0.25% account. Evidence: 0/49 jup winners touch
# 0.80% adverse, 23/32 losers would stop at 0.75 (probe 11-02); HML 7d 33 hits
# = -$4.29 (46% of the 30d losses class); the stop-tighten scope covers 24/33
# of 7d HML = -$3.46.
# THIS PHASE IS LIVE — the clamp is WRITTEN at every ATR SL placement and
# replacement (helper: tpsl_utils.stop_tighten_sl, called at each site —
# Lane-2 node rule, EXEC-TIME, NOT signal-time).
# POLARITY: ENFORCE=False => log-only shadow (inert); True => clamp live
#   (bar-gated, CEO label required). SHADOW=True => shadow collector running.
#   NEVER make SHADOW=False the shadow state.
# BAR (pre-registered — this bar now governs KEEP-vs-REVERT of the ENFORCE=True
#   state at the 2026-11-14 read of registry stop-tighten-enforce-eval): 14d
#   shadow-joined n>=20 per signal AND net delta >= +$0.15/30d @$13.40 AND
#   gross WR not down vs live.
# REVERT (either leg, independent): STOP_TIGHTEN_MAX_PRICE_PCT = 2.5
#   (== ATR_SL_MAX) restores status-quo behavior for the scoped sources — the cap
#   becomes a no-op; and/or STOP_TIGHTEN_ENFORCE = False returns the helper to
#   log-only shadow (zero live effect).
STOP_TIGHTEN_MAX_PRICE_PCT = 0.75  # % price distance from entry — backstop cap (was 1.0; CEO 2026-11-04: 1.0 never bound against the -0.80% price HML, 0/35 binds); enforce phase clamps abs(SL-entry)/entry*100 <= this
STOP_TIGHTEN_SOURCES = ('jup_yolo_mirrored', 'volume-buildup-')  # scope: SUBSTRING membership — any name contained in the source string (N2 precedent, CEO consult 20261108T180116Z; catches combo sources the old exact match missed, e.g. 'continuum+,jup_yolo_mirrored'). First two entries UNCHANGED by the 2026-11-04 flip. SCOPE-WIDEN 2026-11-08 appended top-6 out-of-scope sources; REVERTED 2026-11-20 (brain_auditor #282) per the pre-registered clause in registry amplify-stoptighten-scope-widen — owed 1m candle-walk brain/analysis/stop_tighten_scope_walk_2026-11-20.py ran 2026-11-20: limb (i) FAIL (walk net +$0.29/30d vs +$1.00 bar; fk 1.1% PASS, n=45 PASS, 5/5wk PASS). Blind-spot correction (ENFORCE-log + no-clamp replay of the 9 post-widen clamp-bound losers): realized clamp value straddles -$0.55..+$0.56 over the 12d live window — 6 of 9 stopped trades were on recovery paths (4 recovered to entry, 3 r2v2 trail-armed to would-be wins), 3 died deeper anyway; no corrected variant robustly clears $1.00/30d. REVERT = re-append the 6 entries (pump-chain+, pump-chain-, bb-squeeze+, volume-breakout-long+, bb-bounce-v2-long+, r2v2-long3).
STOP_TIGHTEN_SHADOW = True         # shadow collector on (log lines only)
# polarity: ENFORCE=False => log-only shadow; True => clamp live (bar-gated, CEO label required)
STOP_TIGHTEN_ENFORCE = True        # LIVE since 2026-11-04 (CEO T-override): clamp writes reach the SL. Revert = False (shadow-only/inert, no live effect)
# ── CAP-0.50 counterfactual SHADOW (CEO consult 20261108T180116Z, payoff-fix item 4) ──
# POLARITY: True => log-only [STOP-TIGHTEN-CAP050-SHADOW] lines when ENFORCE=True
#   (the live clamp regime) sees 0.50 < dist_prop <= live cap — counterfactual only;
#   this flag NEVER changes the SL the helper returns. False => no CAP050 lines
#   (collector off). This is NOT the flip: the ACTUAL 0.75 -> 0.50 cap change
#   happens only at the bar, with a CEO label.
# BAR (pre-registered — this text is recorded in the NOTES of registry
#   stop-tighten-enforce-eval, which the 2026-11-14 read uses; that entry's own
#   `threshold` field is the SEPARATE enforce bar for the 0.75 cap, do not
#   conflate the two): n>=30 log-joined DISTINCT trades AND fk<=20% AND 30d
#   ceiling >= +$1.00/30d AND 30d weekly same-sign. SITE COVERAGE: reachable
#   mainly from pm_collect_atr — guardian_selfclose/scw_open pre-gate on
#   dist>cap before calling the helper and decider_open/slfix place at >=1.00%,
#   so they never invoke the helper inside the 0.50..0.75 window (bar feed
#   proxy: 93 distinct in-scope trades/14d had a stored stop_loss in
#   (0.50,0.75) >> n>=30 — do not read zero lines at other sites as no events).
# REVERT = this stays shadow either way; the only revert of this flag (False)
#   just stops the counterfactual lines (zero live effect in any state) — BUT
#   the guardian daemon binds this flag at IMPORT time, so a flag change (or
#   this ship) only reaches site=guardian_selfclose after
#   `systemctl restart hermes-hl-sync-guardian` (same failure class as the
#   2026-11-04 audit #219 incident).
STOP_TIGHTEN_CAP050_SHADOW = True

# ── Price sanity (brain_auditor 2026-10-21) ─────────────────────────────────
# A single bad HL mid poll used to become a PERMANENT peak: it feeds
# highest_price -> peak_price -> trail arm -> SL ratchet, so the fabricated
# number is never re-checked. WLD #16341 stored highest_price=0.600000 while
# no 1m print in the trade window exceeded 0.5792 (+4.2% phantom) -> false
# +0.40% trail arm -> atr_trail_hit 41 seconds after open. Census vs 1m
# candles, 14d: 6/356 trades with peaks unsupported by any candle (WLD +4.22,
# IMX +14.55, LDO +3.63, ZRO +1.83, BLUR x2); 4/6 exited as atr_trail_hit and
# all 6 wrote fabricated mfe_pct (WLD recorded MFE 4.31% on a trade whose
# candle high was +0.09%) — which contaminates the trailing_activated /
# wealth-gap metric every audit decision uses.
# Guard: HL unrealized_pnl is an independent price source already in hand.
# If mids disagrees with the HL-implied price beyond this tolerance, the mid
# tick is the liar — use the HL price for peak tracking, PnL and DB.
# 0.5% chosen because the smallest observed false peak was +0.72% while
# normal mid-vs-mark divergence is well under 0.1%. Log line
# "[PriceSanity]" doubles as the ongoing census.
PRICE_SANITY_MAX_DRIFT_PCT = 0.5   # Revert: set to a very large number (e.g. 1e9).

# Acceleration-phase trailing — _collect_atr_updates (first candle against us, we're out)
ATR_SL_MIN_ACCEL   = 0.003  # 0.30% floor — allow trailing to lock in profits. CEO directive: do NOT change
# Was 0.5% — too wide, prevented trailing from locking in profits
# Lower than TRAILING_DISTANCE_PCT (0.20%) so trailing takes over
ATR_TP_MIN_ACCEL   = 0.005   # 0.50% floor — still capture quick wins

# Initial entry SL/TP — get_trade_params (fallback when no ATR available)
ATR_SL_MIN_INIT    = 0.015  # 1.5% — CEO Oct 16: MUST match ATR_SL_MIN
ATR_SL_MAX_INIT    = 0.025  # 2.5% — REVERTED 2026-10-31 with ATR_SL_MAX (brain_auditor #208, coupled-trial default_action; see ATR_SL_MAX comment)
SL_PCT_FALLBACK    = 0.015  # 1.5% if ATR unavailable (matched to ATR_SL_MIN) — the '~1.9:1' note applied only to the 2026-10-27..2026-10-31 4.0% trial window
TP_PCT_FALLBACK    = 0.075  # 7.5% fallback target (was 3:1 with 2.5% SL; since the 2026-10-27 4.0% cap it is ~1.9:1 — PM_TRAIL/ATR_TP paths govern real exits)
STOP_LOSS_DEFAULT  = 0.015  # 1.5% hard fallback (matched to ATR_SL_MIN)
SL_PCT_MIN        = 0.015  # 1.5% minimum SL for any trade (hard floor, matched to ATR_SL_MIN)
CUT_LOSER_PNL     = -4.00  # close trade at -4.00% ACCOUNT PnL — REVERTED 2026-10-31 brain_auditor #208 from the 2026-10-27 coupled trial (−6.00). Executes the pre-registered default_action in data/shadow_disposition.json (trial-coupled-cutsloser-sl): guard fired on the HML clause (MON #16586 −7.10% acct < −6.5% limit) AND the attributable PnL clause is negative — 4d/142 closes actual −$0.59 vs simulated old-params +$0.05..+$0.47 (slippage band; central −$0.64), 26 dipped trades vs only ~$0.30 of speculative rescue benefit. Prior trial −6.00 (2026-10-27, CEO consult 20261027T024741Z + T sign-off); before that −4.00 (CEO Oct 15, −3→−4). CEO override window 24h from the kanban ticket.
HML_VOL_ATR_MULT  = 0.5   # brain_auditor 2026-10-08 — HML price-threshold = -0.5×ATR when ATR provides more room than CUT_LOSER_PNL/lev. Trail arms at +0.40% (PM_TRAIL_ACTIVATE) but HML killed at -0.30% price @lev5 — trail never got room in EXTREME. 7d HML 66T -$8.72 #1 bleed, 56/66 had MFE>0, median hold 61min. Example: EXTREME ATR 1.5% → thresh -0.75% price (-3.75% acct @lev5) vs old -0.30%. NORMAL/FLAT ATR low → account threshold unchanged. HML only fires on losers — cannot block winners.
HML_STRUCT_FLOOR_ACCT = -8.0  # RETIRED 2026-11-14 (no live references — position_manager.hml_threshold no longer reads it; #16909: at 10x the floor pre-empted structure). Value kept for history. CEO 2026-11-13 — managed STRUCTURAL trades hold to structure ("we should have still been in the previous trade, not gotten shaken out"): position_manager.hml_threshold widens the HML price-threshold to the structure-stop distance for ai-trader-* trades, FLOORED here at -8.00% ACCOUNT (2× the CUT_LOSER -4.00 baseline = catastrophic backstop; at lev5 = -1.60% price). Non-managed trades and tighter structures keep CUT_LOSER_PNL unchanged.
HML_TRAIL_MIN_GAP_PCT = 0.20  # UNUSED as of CEO 2026-10-12 — D3 trail-floor block REMOVED from position_manager (only fired at lev>=4 and widened HML past CUT_LOSER account limit; same bug class as vol floor capped Oct 10). Value kept for history. DO NOT re-add a trail floor that exceeds CUT_LOSER_PNL/lev.

# ── Trailing Activation — brain.py / decider_run.py
# CEO 2026-08-05: widened from 0.10% — trades killed on first pullback noise
# 2026-08-14: widened per r2_trend_long trailing SL plan — 30-trade multi-token validation
#   activation: 0.40%→0.80% (wait for trend to establish before trailing)
#   distance: 0.80%→2.00% (survives 1.88% max drawdown observed in 2Z wave analysis)
#   R:R improved from 0.39:1 to ~1.25:1 on trailing exits
TRAILING_ACTIVATION_PCT = 0.0040  # 0.40% — CEO Oct 1: was 0.60%. Governs brain/HL trailing (passed via --trailing-threshold, stored per-trade, enforced by position_manager/HL guardian). NOTE: profit-monster-trail path uses PM_TRAIL_ACTIVATE_PCT (separate constant, already 0.40% before this change). This change affects new trades' brain/HL trailing activation. Trail distance (1.20%) unchanged.
TRAILING_DISTANCE_PCT   = 0.0120  # 1.20% — CEO Aug 27: tighter trail caused too many premature exits. 1.2% gives trades room to breathe while still locking profits.

# ── Loss Cooldown Constants
# Incremental: streak=1 → 10min, streak=2 → 20min, streak=3 → 40min, ...
# Formula: hours = min(LOSS_COOLDOWN_BASE * 2^(streak-1), LOSS_COOLDOWN_MAX)
# Synced: hl-sync-guardian.py, position_manager.py, cascade_flip.py, signal_schema.py
LOSS_COOLDOWN_BASE     = 20 / 60   # 20 min for 1st consecutive loss (was 15 min)
LOSS_COOLDOWN_MAX      = 90 / 60   # cap at 90 min after 3+ consecutive losses (was 60 min)
WIN_COOLDOWN_MINUTES   = 3         # block same direction for 3 min after a win (was 5)

# ── ATR k Multiplier Constants ────────────────────────────────────────────────
# Base k: _atr_multiplier(atr_pct) — volatility-driven SL/TP scaling
# atr_pct = ATR / entry_price
#   < 1%  → k=0.8  (low volatility — tight stops)
#   > 1.5% → k=1.5  (high volatility — wide stops to survive spikes)
#   1–1.5% → k=1.0  (normal — balanced stops)
ATR_K_INITIAL      = 1.2   # initial SL only (reverted to original)
ATR_K_LOW_VOL      = 0.8   # trailing/accel SL — atr_pct < 1% (was 0.5 — effective SL=0.4%, noise-level. 0.8 gives min 0.96% SL)
ATR_K_NORMAL_VOL   = 1.0   # trailing/accel SL — 1.0% <= atr_pct <= 1.5%
ATR_K_HIGH_VOL     = 1.5   # trailing/accel SL — atr_pct > 1.5% (HIGH VOL — wider SL to survive spikes)
# ── R:R-based k overrides (2026-09-23) ────────────────────────────────────────
# Trade watchdog: Grade A (R:R>4) gets wider SL to let winners run.
# Grade C/D (R:R<2) gets tighter SL to exit bad trades quickly.
RR_K_GRADE_A       = 1.5   # R:R > 4.0 — wide SL, let winners run
RR_K_GRADE_B       = 1.0   # R:R 2.0-4.0 — standard SL
RR_K_GRADE_C       = 0.7   # R:R 1.5-2.0 — tighter SL, quick exit
RR_K_GRADE_D       = 0.5   # R:R < 1.5 — very tight SL, immediate exit
RR_THRESHOLD_A     = 4.0   # R:R above this = Grade A
RR_THRESHOLD_B     = 2.0   # R:R above this = Grade B
RR_THRESHOLD_C     = 1.5   # R:R above this = Grade C (below = Grade D)
ATR_PCT_LOW_THRESH = 0.01  # 1%
ATR_PCT_HIGH_THRESH= 0.015  # 1.5% — matches EXTREME regime threshold

# ── MAXXED volatility tier (2026-10-12, T directive) ──────────────────────────
# ATR% >= MAXXED_ATR_PCT_THRESH = "maxxed out" — the explosive top tier above EXTREME.
# COMPLEMENTARY, NOT A RELABEL: classify_volatility() still returns 'EXTREME' for these
# so all existing EXTREME restrictions keep firing (structurally cannot unblock anything
# — CEO 2026-10-12 hard constraint: a naive 'MAXXED' relabel would silently unblock the
# 36 existing == 'EXTREME' string comparisons). MAXXED only ever ADDS blocks on top.
# Evidence (brain/regime-recalibration-backtest-2026-10-12.md, CEO-independent-repro CONFIRMED):
#   >=4.0% ATR bad BOTH directions — LONG 44.4% WR -$1.48 (n=54), SHORT 24.0% WR -$1.16 (n=25).
# Worst case of blocking = a missed trade, never a loss. Instant revert: MAXXED_BLOCK_ENABLED=False.
MAXXED_ATR_PCT_THRESH = 6.0  # ATR% at/above which a token is "maxxed out" — CEO 2026-10-13 RECALIBRATION: 4.0→6.0. At 4.0, BLUR blocked every cycle (ATR 5.99-6.04%). Market routinely 5-6% ATR now.
PENALTY_MULT_FLOOR = 0.5     # CEO 2026-10-13 RECALIBRATION: 0.3→0.5. Multiplier products were 0.03-0.24, floored to 0.3, still below hotset threshold. 0.5 lets signals score high enough to compete.
MAXXED_BLOCK_ENABLED  = True  # kill-switch for the MAXXED approval+exec block
MAXXED_REGIME_LOG     = True  # shadow-log every MAXXED sighting (measure counterfactual)

# ── ATR Fallback ───────────────────────────────────────────────────────────────
# Used when real ATR cannot be fetched (e.g., unprotectable coins first-seen).
# Represents a mid-range ATR assumption — NORMAL_VOL tier.
ATR_PCT_FALLBACK    = 0.03  # 2% assumed ATR — fallback when atr_cache returns None

# ── Trend Purity Signal ───────────────────────────────────────────────────────
# trend_purity_signals.py — tighter params = fires sooner
TP_MIN_GAP_PCT           = 0.30  # was 0.15 — price must be clearly above EMA (0.30%+)
TP_PURITY_THRESH         = 0.65  # was 0.45 — 65% of bars above EMA = clean trend
TP_LOOKBACK              = 20    # was 15   — full 20-bar window for trend quality
TP_SHORT_CRASH_THRESH     = -1.50 # was -0.75 — only genuine crashes, not small dips
TP_SHORT_UPTREND_PURITY   = 0.80  # was 0.60 — prior uptrend must be very strong before crash SHORT

# trend_purity confidence formula parameters
TP_CONF_BASE              = 65    # base confidence for a clean trend signal
TP_CONF_GAP_BONUS         = 25    # gap multiplier: extra confidence per 0.1% above MIN_GAP_PCT
TP_CONF_PURITY_BONUS      = 50    # purity multiplier for LONG confidence
TP_CONF_SHORT_PUR_BASE    = 0.65  # baseline purity for SHORT confidence bonus
TP_CONF_SHORT_PUR_MULT    = 60    # purity multiplier for SHORT confidence
TP_CONF_SHORT_CRASH_MULT  = 15    # crash severity multiplier for SHORT confidence

# Candle staleness threshold for signal generators (seconds)
# Both volume_1m and volume_hl must use the same value to ensure consistent
# signal quality filtering across all volume-based signals.
CANDLES_STALENESS_SEC = 120   # 2 minutes — candles older than this are skipped

# Phase tiers for _atr_sl_k_scaled (string phase → numeric tier)
PHASE_TIER_NEUTRAL      = 0
PHASE_TIER_BUILDING     = 1
PHASE_TIER_ACCELERATING = 2
PHASE_TIER_EXHAUSTION   = 3
PHASE_TIER_EXTREME      = 4

# Phase-to-k multipliers applied on top of base k from _atr_multiplier
# ACCELERATING phase: mult < 1.0 — first candle against us, we're out
# 2026-06-25 retune: raised from 0.04-0.06 to 0.4-0.6 (10x) — old values were clobbered
# by ATR_SL_MIN_ACCEL floor / ATR_SL_MAX cap (see Bug #3 in tpsl-profit-capture plan).
# New values produce k in 0.2-0.3 range after multiplying by base_k (0.5-1.0).
K_PHASE_ACCEL_STALL     = 0.6    # stalling + accelerating = momentum fading, snap out (was 0.06)
K_PHASE_ACCEL_FAST      = 0.5    # fast momentum (pctl>=70) but first reversal = out (was 0.05)
K_PHASE_ACCEL_SLOW      = 0.4    # low speed = no room needed, stay tight (was 0.04)
# EXHAUSTION phase: 1.25–1.5× (old) → 0.3-0.5 (new — tighter trailing, locks profit)
K_PHASE_EXH_STALL       = 0.5    # stalling exhaustion = snap out faster (was 0.02)
K_PHASE_EXH_FAST        = 0.4    # fast momentum (was 0.03)
K_PHASE_EXH_SLOW        = 0.3    # slow momentum (was 0.02)
# EXTREME phase: 1.5× max (old) → 0.2-0.3 (new — tightest trailing)
K_PHASE_EXT_STALL       = 0.3    # stalling extreme (was 0.01)
K_PHASE_EXT_FAST        = 0.2    # fast extreme (was 0.02)

# Phase percentile thresholds — ONE source for phase classification
# Used by signal_gen.detect_phase() and tpsl_utils._phase_from_pct()
# Must be consistent across both — change once, system-wide effect
PHASE_BUILDING     = 60    # percentile ≥60 → momentum starting
PHASE_ACCELERATING  = 70   # percentile ≥75 → strong momentum
PHASE_EXHAUSTION    = 88   # percentile ≥88 → late phase, watch for exit
PHASE_EXTREME       = 95   # percentile ≥95 → exhaustion/mean-reversion territory
PHASE_NEUTRAL       = 50   # percentile ≥50 → neutral (no strong direction)
PHASE_VEL_STALL_THRESH = 0.0  # velocity ≤ 0 = stalling (negative velocity at accel+ phase)
PHASE_ACCEL_FAST_THRESH = 70  # speed_percentile ≥70 → fast momentum branch in _atr_sl_k_scaled

# ── Phase Entry Filter ────────────────────────────────────────────────────────
# Blocks signal entries during inappropriate market phases.
# Based on surfing.md: "Don't chase exhausted waves, don't enter whitewater."
# Data: 2572 PostgreSQL trades analyzed 2026-07-28
#
# accel_300 (momentum): block during exhaustion/extreme (move already done)
# inv_accel_300 (reversion): block during quiet/building (move not exhausted yet)
PHASE_ENTRY_FILTER_ENABLED = False  # DISABLED 2026-08-04 — phase data often unknown, blocking valid signals

# accel_300: which phases are ALLOWED (momentum entry)
# Block: exhaustion, extreme
ACCEL_300_ALLOWED_PHASES = {'quiet', 'building', 'accelerating'}

# inv_accel_300: which phases are ALLOWED (mean reversion entry)
# Block: quiet, building
INVERSE_ACCEL_300_ALLOWED_PHASES = {'decelerating', 'bottoming', 'falling', 'accelerating'}  # FIX: match speed_tracker phases (was 'exhaustion','extreme' — never matched)
INVERSE_ACCEL_300_CAUTION_PHASES = set()  # all phases allowed

# ── Context Gate ───────────────────────────────────────────────────────────────
# Two-layer gate before trade execution: rule-based (free) → LLM-based (quota).
# Only fires when signal has passed ALL other filters (dead-hours, phase, position).
# ── LLM model: SINGLE SOURCE OF TRUTH ──────────────────────────────────────────
# T directive 2026-10-29: mimo-v2.5 was deprecated (HTTP 410 ModelDeprecated) and
# the whole automation fleet started failing. Centralized so the model is set in
# exactly ONE place:
#
#     /root/.config/opencode/opencode.jsonc   "model": "<provider>/<model>"
#
# That file is opencode's default-model config. Every bare `opencode run` in the
# fleet already inherits it (watchdog, orchestrator, ceo×4, brain-auditor,
# auto-1hr, blacklist-tester, health-monitor, ...) — verified: injecting the key
# there flipped all bare runs from mimo-v2.5 → mimo-v2.6-flash with no other
# change. CONTEXT_GATE_LLM_MODEL below DERIVES from the same key so the context
# gate's explicit `-m` flag can never drift from the fleet default again.
#
# TO CHANGE THE MODEL FLEET-WIDE: edit the "model" key in that jsonc. Nothing
# else needs changing. The hardcoded value here is a LAST-RESORT fallback for
# when that file is missing/unreadable — it is NOT the primary source, so do not
# edit it when switching models.
_OP_ENCODE_MODEL_FILE = '/root/.config/opencode/opencode.jsonc'
_OP_ENCODE_MODEL_FALLBACK = 'opencode-go/mimo-v2.6-flash'


def _load_fleet_llm_model():
    """Read the canonical model id from opencode's config (single source of truth).

    Never raises — always returns a usable provider/model string. Three layers,
    each strictly safer than a regex-only parse:

      1. strict JSON parse (handles a well-formed config, any indent),
      2. JSONC sanitize then parse — strip full-line // comments and trailing
         commas, then json.loads. json.loads is INDENT-INDEPENDENT (so a
         4-space/tab reformat can't silently break us — bug_hunter #2) and
         root.get('model') reads only the TOP-LEVEL key (so a nested
         provider-level "model" can't be mistaken for the fleet default),
      3. fallback constant, WITH a one-line stderr warning so a broken/missing
         config is VISIBLE rather than silently drifting the gate (bug_hunter
         #2/#3: drift matters because the context gate is fail-open).

    The returned value is format-validated as provider/model on the parse paths;
    anything malformed falls through to the fallback (bug_hunter #3).
    """
    import json as _json
    import re as _re
    # provider/model — letters, digits, dot, dash, underscore on each side.
    _FMT = _re.compile(r'^[A-Za-z0-9][A-Za-z0-9._-]*/[A-Za-z0-9][A-Za-z0-9._-]*$')

    def _sanitize(s):
        # Full-line // comments only (a URL like http:// is mid-string, not ^//).
        s = _re.sub(r'^\s*//.*$', '', s, flags=_re.MULTILINE)
        # Trailing commas before } or ]. Safe: a comma inside a string literal is
        # always followed by a quote, not a brace/bracket.
        s = _re.sub(r',(\s*[}\]])', r'\1', s)
        return s

    def _try(s):
        try:
            v = _json.loads(s).get('model')
        except Exception:
            return None
        if isinstance(v, str) and _FMT.match(v):
            return v
        # present-but-malformed (whitespace-only / provider-less) → None → fallback
        return None

    try:
        with open(_OP_ENCODE_MODEL_FILE, 'r', encoding='utf-8') as _f:
            _raw = _f.read()
    except Exception:
        import sys as _sys
        print(f'[hermes_constants] LLM model config unreadable ({_OP_ENCODE_MODEL_FILE}) '
              f'— using fallback {_OP_ENCODE_MODEL_FALLBACK}', file=_sys.stderr)
        return _OP_ENCODE_MODEL_FALLBACK

    v = _try(_raw)
    if v is None:
        v = _try(_sanitize(_raw))
    if v is None:
        import sys as _sys
        print(f'[hermes_constants] no valid top-level "model" in {_OP_ENCODE_MODEL_FILE} '
              f'— using fallback {_OP_ENCODE_MODEL_FALLBACK} (fix the config so the '
              f'gate does not silently drift)', file=_sys.stderr)
        return _OP_ENCODE_MODEL_FALLBACK
    return v


CONTEXT_GATE_ENABLED = True          # master switch
CONTEXT_GATE_LLM_ENABLED = True      # LLM fallback (rule-based always runs first)
CONTEXT_GATE_LLM_MODEL = _load_fleet_llm_model()  # derived from opencode config (single source) — mimo-v2.5 deprecated 410, was hardcoded here
CONTEXT_GATE_SPEED_MIN = 20          # below this → SKIP (no wave)
CONTEXT_GATE_Z_COUNTER_TREND = 1.5   # z-score contradicting signal + low speed → SKIP
CONTEXT_GATE_Z_RANGING = 0.5         # |z| below this = ranging
CONTEXT_GATE_RANGING_SPEED = 25      # ranging + low speed → SKIP
CONTEXT_GATE_SPEED_CONFIRM = 70      # z + speed both strong → GO (no LLM needed)
CONTEXT_GATE_CACHE_TTL = 300         # seconds to cache LLM decision for same token+signal
CONTEXT_GATE_LLM_TIMEOUT = 35        # seconds before LLM call times out
CONTEXT_GATE_FAIL_OPEN = True        # if LLM fails, allow trade (don't block good setups)

# ── Context Gate: deterministic rules replacing the LLM (SHADOW FIRST) ────────
# CEO 2026-10-27 item 4: llm_context_gate() spawns a full `opencode run` agent
# SYNCHRONOUSLY in the trade hot-path (timeout=35s) just to return one word.
# All-time verdicts: 75 NAY / 5 WARN / 0 GO (FLIP disabled 2026-08-01). Every
# criterion in its prompt (speed %, z-score, live RSI, hebbian WR) is already
# computed by the rule gate, so the LLM is an expensive if-statement in the
# money path.
# SHADOW-FIRST (automatic-implementation skill): the deterministic rules run
# BESIDE the LLM, log their verdict as CTX-RULES-SHADOW, and change NOTHING.
# The LLM still decides. After >=7 days we measure verdict agreement, then CEO
# decides enforce/relax/reject. NEVER flip to enforcement without that data.
# CONTEXT_GATE_RULES_ENFORCED stays True=shadow; set False ONLY with CEO sign-off
# + >=7d agreement data (see brain/ctx_gate_shadow.db --report).
CONTEXT_GATE_RULES_ENABLED = True    # deterministic rules module active
CONTEXT_GATE_RULES_SHADOW = True     # SHADOW: log-only. False = rules decide (CEO ONLY)
CONTEXT_GATE_RULES_MIN_HEB_N = 5     # mirror of HEBBIAN_AUTO_MIN_N — skip when hebbian too thin

# ── Global Signal Filters (FIX 2026-07-31) ────────────────────────────────────
# Applied to ALL signals at context gate. Based on winning trade analysis:
# Winners: speed>50%, momentum>25, RSI 30-70, z-score neutral
# BUT: Best trades had EXTREME z when speed confirmed direction
# Key insight: Extreme z + high speed = reversal (win), Extreme z + low speed = chasing (lose)
SIGNAL_FILTER_ENABLED = True         # master switch for all filters below
SIGNAL_FILTER_SPEED_MIN = 40  # CEO 2026-08-16: RAISED from 30. ATR_SL 37T/48h 2.7% WR -$2.45 dominates. Higher speed min = fewer but better entries. NEUTRAL override at15 unchanged.
SIGNAL_FILTER_NEUTRAL_SPEED_MIN = 15  # CEO 2026-08-15 — STARVATION FIX: relaxed speed filter in NEUTRAL regime (102/104 tokens flat). 30 still blocks most NEUTRAL signals. 15 lets low-momentum signals through when regime is flat.
SIGNAL_FILTER_MOMENTUM_MIN = 25      # block signals when momentum < this (winners avg 29)
SIGNAL_FILTER_RSI_MIN = 42           # block SHORT when RSI < this (oversold = bounce risk) — raised from 30: RSI<40 SHORT = 0%WR, -$1.67 (2026-09-22 audit)
SIGNAL_FILTER_RSI_MAX = 75           # block LONG when RSI > this (overbought) — brain_auditor 2026-10-12: 72→75 align with CEO-verified LONG_RSI_CEILING (70-75 band 30d +$0.24 keep-open). Exec-time check hardened AMBIGUOUS→SKIP in decider_run.py:1101 — STANDALONE_BYPASS signals (pump-chain+, volume-buildup+) skipped compactor ceiling, gate was toothless (AMBIGUOUS treated as pass by caller).
SIGNAL_FILTER_Z_MIN = -1.5           # block LONG when z < this AND speed < 50% (chasing)
SIGNAL_FILTER_Z_MAX = 1.5            # block SHORT when z > this AND speed < 50% (chasing)

# ── Chase Filter (cross-signal) ─────────────────────────────────────────────
# Block entries chasing extended moves. Data (7d LONG): z>2.5 12.5%WR -$1.01,
# gap>1.0% 25%WR -$0.40. Non-chase: 53.1%WR +$1.28. Net +$1.25/7d if blocked.
CHASE_FILTER_ENABLED = True
CHASE_GAP_MAX_PCT = 2.0              # brain_auditor 2026-09-25: tightened 3.0→2.0. Gap>2.0% = 8T/14d 25%WR -$1.10. Only 2 winners ($0.23). Blocks BABY(1.687), ACE(2.56), ADA(1.95) chases.
CHASE_ZSCORE_MAX = 2.5               # max z-score for LONG (blocks chasing extended moves)
# Quality-tiered chase exemption (CEO 2026-10-12): high-confidence proven setups get
# a wider gap limit. Evidence: historical gap>2% losers were ALL conf 71-102 (25%WR -$1.10);
# GRASS ai-trader+ conf=193 setup WR=75% n=8 was blocked at gap 4.66% and token ran +29%.
# Exemption only widens the GAP branch — z-score block stays intact. Revert trigger:
# exempt cohort (conf>=150 + gap>2%) n>=5 with WR<40% or PnL<-$1 over 14d.
CHASE_EXEMPT_MIN_CONF = 150          # final_confidence threshold for exemption
CHASE_EXEMPT_MIN_SETUP_N = 8         # min similar-setup sample size
CHASE_EXEMPT_MIN_SETUP_WR = 60       # min similar-setup WR %
CHASE_EXEMPT_GAP_MAX = 8.0           # gap limit when exemption applies (was 2.0/3.0)

# ── Chase-Ratio Shadow Gate (brain_auditor 2026-10-13) ─────────────────────
# Orthogonal to CHASE gap/z and SPIKE single-candle: blocks when ≥70% of the
# direction-signed 15m move happened in the last 5m (chasing the candle, not
# riding an established move). 14d backtest vs trail winners: |m15|>=0.3% AND
# ratio>0.7 blocks 19/118 hard_max_loss (−$2.01) and 0/28 trail winners.
# Both 7d and d8-14 halves: 0 winners blocked. SHADOW=True logs only.
# REVIEW DATE CORRECTED brain_auditor 2026-10-16: original comment said "flip
# after 48h soak (review Oct 15)" — violates CEO D2 (2026-10-12) gate-registry
# ruling: shadow-first 14d for NEW gates. Ship was Oct 13 → earliest flip
# review Oct 27 (CEO may override earlier). 48h soak data as of Oct 16: 28
# shadow fires, executed subset all losers (IO/MERL), 0 winners in logs —
# direction agrees with backtest but window too short vs standard.
# Flip criteria: ≥14d shadow + 0 trail-winner blocks + net counterfactual
# positive. Revert if any trail winner appears in shadow logs.
# REVERTED 2026-10-27 brain_auditor run #188 — all three criteria failed on the
# full shadow window (opens >= 2026-10-13, n=26 counterfactual blocks): 9
# TRAIL-WINNER blocks (revert trip, incl. 5 profit-monster-trail + 2
# atr_trail_hit) and net counterfactual NEGATIVE (blocked set net +$0.29 →
# enforcing would COST $0.29). Only the ≥14d leg passed. Zero behavior change:
# the gate was log-only the whole time. Re-arm as shadow only if redefined.
# ⚠️ INVERTED-FLIP FIX 2026-10-27 21:55 (main session, BUG-068): #188 set this
# flag to False believing it preserved log-only — but decider_run:5320 treats
# False as LIVE BLOCK (`tag = 'BLOCK' if not CHASE_RATIO_SHADOW`). The "revert"
# silently switched the gate ON: 10 live [CHASE-RATIO-BLOCK] kills of FOGO LONG
# (conf 133, setup n=170 WR=44%) 19:50→21:55 and 0 fills system-wide since
# 19:50. Restored to True = the log-only state #188's own analysis concluded
# ("enforcing would COST $0.29"). Semantics: True=SHADOW(log), False=BLOCK.
CHASE_RATIO_SHADOW = True  # KILLED 2026-10-31 at consumption (decider: inert, no log/no block) — enforce counterfactual COSTS $1.27/17d (audit 9e6368df); flag kept True as history, do NOT flip (False = ENFORCE)
CHASE_RATIO_MIN_MOVE15 = 0.30        # % direction-signed 15m move must reach this
CHASE_RATIO_MAX = 0.70               # block if |move5m| / |move15m| > this

# ── Cooldown recording of EXEC-POLICY refusals (CEO consult 20261029T0300, T sign-off) ──
# COO-APPROVED-TO-FLIP 2026-10-29: exec-precheck refusals (knife/hard/floor/midband/
# ceiling/MAXXED/stale-failclosed — the decider :2393-2571 return-False family, plus
# brain-side BANANA/extreme-oversold rejects) are DETERMINISTIC local checks that clear
# when conditions change. Counting them fed the 2-fails→1h hotset cooldown and locked
# tokens out exactly when RSI recovered: 2026-10-29 WLFI refused at RSI 28.7 (knife)
# then SKIPPED 18min while admissible at 46.1; BTC SHORT took 2 knife refusals
# 02:59-03:02 (detect 83.6 → exec 31.6 post-crash) and locked from 03:02; STX/BABY
# likewise. Genuine infrastructure failures (brain/HL API, notional, position-exists,
# timeout) MUST still count — that is the BUG-049 backstop (BLUR-class retry loops).
# Semantics: False = policy refusals NOT recorded (cooldown immune to them).
# Revert: set True (records them as before). Waiver line: vacation_mode.json
# rules.unclog_waiver.scope. Classifier: decider_run._is_policy_refusal().
HOTSET_FAIL_COUNT_POLICY_REFUSALS = False

# ── OFFENSE (CEO consult 20261029T173906Z "offense stall", T sign-off 2026-10-29
# "Do what you need to... proceed") ─────────────────────────────────────────────
# Contrarian-fade gate exemption: kill-table of all 39 unique fade flips since
# 10-27 → CTX-GATE z/accel-misalignment 19 (49%) + LONG knife floor 13 (33%) =
# 82% die to the two gates that are STRUCTURALLY anti-fade (the dump that fires
# pump-chain- is exactly what makes the faded LONG look "collapsing"). Fade OOS
# 64.6% (226/350 shadow outcome-join). SHADOW FIRST: decider._fade_exempt_allowed()
# logs WOULD-FILL while ENFORCE=False (zero behavior change). Flip ENFORCE=True
# only after the PRE-REGISTERED bar: >=15 fade fills AND fade net >= +$1.00 over
# 7d (deadline 2026-11-10 — must land BEFORE the pump-chain- family disposition).
# knife<35 doctrine stays GLOBAL: the knife leg is HALF-SIZE only
# (FADE_EXEMPT_KNIFE_SIZE_MULT, CONTRARIAN_ZONE_POSITION_SIZE_MULT precedent),
# never a band bypass. Revert: ENFORCE=False (logging resumes, zero behavior).
CONTRARIAN_CTX_EXEMPT_SHADOW = True
CONTRARIAN_CTX_EXEMPT_ENFORCE = False
FADE_EXEMPT_KNIFE_SIZE_MULT = 0.5    # enforce-phase half-size for RSI<35 fades

# Winner-cell notional (same consult; T sign-off "proceed" — money sizing was the
# one item explicitly requiring him): validated cells only, from 14d PG cells with
# n>=5 and positive net (CEO re-verified): bb-squeeze+ NORMAL 29T 69.0% +$0.63 |
# volume-buildout- HIGH 14T 71.4% +$0.21 | r2v2-long3 NORMAL 5T 80% +$0.19 |
# pump-chain+ EXTREME 34T 41.2% +$0.02. 1.25x notional, hard cap 1.5x; measurement:
# 14d tagged-cell net delta >= +$1.00 (deadline 2026-11-10); revert:
# WINNER_CELL_SIZE_MULT = 1.0. Units guard (audit #193 landmine): the multiplier
# applies to notional AFTER dynamic sizing and BEFORE the HL_MIN_NOTIONAL floor —
# a size can never be pushed below minimum.
WINNER_CELL_SIZE_MULT = 1.0   # REVERT1.25->1.0 FIRED 2026-11-13 (registered default, packet fired11-10 08:15, 92h overdue; CEO 20261113T040327Z 'fire the size-125 REVERT'; adjudicated FAIL on all3 readings (#234) — root cause69.5% of fills floored at HL_MIN so the1.25 never bit winners anyway). REVERT=1.25 only on fresh winner-cell evidence.
WINNER_CELL_SIZE_MULT_CAP = 1.5
# (signal, volatility_regime, direction) — DIRECTION-AWARE since brain_auditor
# run #241 (2026-11-08). The old 2-tuple key matched only signal+regime while
# decider_run._get_winner_cell_size_mult already received `direction` and never
# used it, so a cell would size up BOTH legs. Harmless while every cell was
# direction-pure (bb-squeeze+ NORMAL / r2v2-long3 NORMAL are LONG-only,
# volume-buildup- HIGH is SHORT-only in the 30d validation window;
# pump-chain+ EXTREME dropped 2026-11-14 #259) — but the pending
# amplify-jup-short-high-cell proposal to add
# ('jup_yolo_mirrored','HIGH') would have 1.25x'd jup HIGH LONG 34T/41T
# '-0.75' alongside the winning SHORT leg 15T 73.3% '+0.40'.
# Cells were VALIDATED on one direction's trades, so sizing must match it.
# Structural guard: a 2-tuple slipping back in raises at import.
WINNER_CELLS_VALIDATED = {
    ('volume-buildup-', 'HIGH', 'SHORT'),   # bug_hunter 2026-10-29: was 'volume-buildout-' (transcription typo — 0 rows ever; real signal + exact cell stats 14T/71.4%/+$0.21 confirmed on 'volume-buildup-'). STILL VALID 2026-11-28 #312: 30d 7T +0.32 net-of-fee +0.23, 100% WR, arm 7/7.
    ('btc-pump-rider+', 'EXTREME', 'LONG'),  # ADDED 2026-11-30 brain_auditor #321 (pre-reg amplify-rider-extreme-long-cell, all bars met at 11-30 read): exact-signal 7d 8T 87.5% +0.19 / 14d 17T 82.4% +0.58 / 30d 21T 71.4% +0.54 (+LIKE-basis 24T +1.06), 16 tokens, weekly +0.48/+0.39/+0.19 (3 consecutive positive), net-of-fee/trade $0.0292 >= $0.0186 bar, sibling EXTREME SHORT n=0. Zero behavior while WINNER_CELL_SIZE_MULT=1.0; mult re-raise stays CEO-gated (1.25x expected delta ~+$0.19/30d = below +$1.00 materiality bar).
    # ('bb-squeeze+', 'NORMAL', 'LONG') DROPPED 2026-11-28 brain_auditor #312 — same bar as the
    #   pump-chain+ drop below: 30d 24T gross -0.04 / net-of-fee -0.34 <= 0 (14d 0.00, 7d -0.04;
    #   weekly +0.32/+0.34/+0.16/+0.04/-0.04 = decayed to flat-negative). All-time 69T +1.01 is
    #   history, not current evidence. RE-ADD: 30d gross >= +0.50 AND 2 consecutive positive weeks
    #   AND n>=25. Zero behavior while WINNER_CELL_SIZE_MULT=1.0; corrected BEFORE the 11-30
    #   rider/atp cell reads so a mult re-raise cannot land on a stale list.
    # ('r2v2-long3', 'NORMAL', 'LONG') DROPPED 2026-11-28 brain_auditor #312 — DEAD CELL: 30d n=0,
    #   14d n=0, 7d n=0 (all-time 6T +0.78, last fill ~2026-11-01). A cell with zero current trades
    #   cannot be validated on ANY window; r2v2-long3 now fires ONLY in EXTREME (15T -0.78/30d,
    #   same-sign 7/14/30d = its LOSING regime, not this one). RE-ADD: n>=25 AND gross >= +0.50 in 30d.
    # ('pump-chain+', 'EXTREME', 'LONG') DROPPED 2026-11-14 #259 — bar met: 30d 49T net -0.18 WR 40.8% <= 0
    # (pre-reg amplify-winner-cell-drop-pcplus; inert while mult=1.0). RE-ADD: 30d >= +0.50 AND 2 consecutive positive weeks AND n>=40.
}
assert all(len(c) == 3 and c[2] in ('LONG', 'SHORT') for c in WINNER_CELLS_VALIDATED), \
    'WINNER_CELLS_VALIDATED must be (signal, regime, direction) 3-tuples'

# ── STORM CONFLUENCE WAIVER (CEO consult 20261029T2130Z "storm-starvation", T
# proceed 2026-10-29) — SHADOW FIRST ─────────────────────────────────────────
# Gate-interaction starvation proven on the 10-29 dump: family blocks ban the
# second sources, confluence then starves single-type shorts in exactly the
# storms where those families cannot fire. CEO replay (honest RSI>=35 cohort,
# first-fire-per-token, walk-to-21:06 at $11 notional): 13 blocked shorts =
# +$8.31 (12W1L), 13/13 touched +0.40% (CONFL 7/+$5.72, HIGH 5/+$2.59) —
# material vs -$/31 24h PnL. The 25 RSI<35 siblings were correctly knife-killed
# at exec and are NOT counted (no double-count).
# Waiver: single-type SHORT passes confluence only when ALL of (i)-(iii):
#   (i)  BTC 1h move <= STORM_BTC_1H_MOVE_PCT (storm regime, regime-scoped);
#   (ii) token RSI(14,5m) >= STORM_MIN_RSI (knife<35 doctrine stays GLOBAL);
#   (iii) same-token+direction sibling carried an approval-gate block within
#        STORM_SIBLING_WINDOW_MIN (the banned family signal IS the second source).
# SHADOW default: log [STORM-CONFL-WAIVER-SHADOW] would-pass, still blocks.
# Enforce flip: ENFORCE=True + bar >=3 consecutive storms with live evidence
# from the auto_1hr storm-readiness packets (deadline 2026-11-12).
# Revert: SHADOW=False (logging stops, zero behavior). HIGH-block carve-out
# REJECTED by CEO (14d 20%WR data beats one dump; revisit at >=3 storm-packets).
STORM_CONFLUENCE_WAIVER_SHADOW = True
STORM_CONFLUENCE_WAIVER_ENFORCE = False
STORM_BTC_1H_MOVE_PCT = -1.5
STORM_MIN_RSI = 35
STORM_SIBLING_WINDOW_MIN = 30
# RULING (CEO 20261108T230547Z, storm-latch package): floor stays 45 and the
# waiver's registered RSI>=35 clause was corrected to >=45 in
# data/shadow_disposition.json (storm-confl-waiver threshold) — 35-45 died at
# short-rsi-hard-floor <1s later, so that leg was dead text. STORM_MIN_RSI
# value UNCHANGED this run (constants stay ADD-only); ENFORCE=NO-CONVERT so
# limb (ii) can never admit regardless. One-line STORM_MIN_RSI=45 edit is
# available if CEO wants code parity with the registered clause.

# ── linreg-fade storm-admission SHADOW (CEO 20261108T230547Z) ───────────────
# Log-only counterfactual at the SHORT-RSI-HARD-FLOOR approval site
# (signal_compactor._linreg_fade_storm_shadow): a linreg-fade- SHORT sitting
# in the storm band while the BTC storm limb holds would be the real
# storm-short spring for the 489-block class — the floor STILL blocks it
# (identity outcome preserved; this flag never admits anything).
# polarity: True => emit [LINREG-FADE-STORM-SHADOW] lines (zero behavior
# change, ENFORCE=False — NO enforce flag exists; enforcement would be a
# future registered flip, not this one); False => no lines.
# Bar: enforce flip at 11-12 ONLY IF auto-flip policy applies (gate admission
# with registered default) AND token-day dedup n>=20 AND net >= +$1.00 AND
# 2/3 positive days; deadline 2026-11-12; registry ref:
# data/shadow_disposition.json id linreg-fade-storm-admission-shadow.
# revert: LINREG_FADE_STORM_SHADOW = False (logging off, zero behavior).
LINREG_FADE_STORM_SHADOW = True

# ── Chase-Move Shadow Gate (brain_auditor 2026-10-27, run #188) ─────────────
# The CHASE gap/z gate is LONG-only and gap-anchored (2.0%); CHASE_RATIO above
# failed its revert bar. This is a third, orthogonal measure: how far price has
# ALREADY travelled in the trade direction since the last completed 5m close,
# at decision time. "The move already happened before we arrived."
# 30d (n=728, script brain/analysis/pre_entry_momentum_2026-10-27.py, selfcheck PASS):
#   a5>0.3% = 60T 23.3%WR -$3.31 vs rest 46.7% -$0.18 (z=-3.49, p<0.001)
#   14d 23T 21.7% z=-2.09 | 7d 9T 44.4% same sign (n=9, weak)
#   winners blocked 14/326 = 4.3% (<20% bar)
#   confounders controlled: within-EXTREME z=-2.62, within-NORMAL z=-2.37,
#   excl pump-chain- z=-2.50 → NOT a regime or signal-mix artifact
#   threshold stable 0.2→0.5% (save 3.36/3.31/2.31/1.57, winner-block 10.4/4.3/2.1/0.9)
#   NOVEL after removing SPIKE+CHASE_RATIO overlap: 33T 24.2% -$1.56, 8/326=2.5% winners
# SHADOW first per CEO D2 (new gates: 14d shadow before enforce). Earliest
# flip review 2026-11-10. Flip criteria: ≥14d shadow ∧ 0 trail-winner blocks ∧
# net counterfactual positive. Revert if any trail winner appears.
CHASE_MOVE_SHADOW = True  # KILLED 2026-10-31 at consumption (decider: inert) — enforce COSTS $0.41, 9 trail-winner bars tripped; signal-time edge does not survive exec-time conditioning (audit 9e6368df). Do NOT flip (False = BLOCK)
CHASE_MOVE_MAX_PCT = 0.30            # % direction-signed move past last 5m close

# ── Global Spike Filter ────────────────────────────────────────────────────
# Block SHORT entries after recent bullish 5m candle (spike → consolidation → bad SHORT)
# Backtested: spike>0.3% + RSI<30 blocks 2x more losers than winners (0.5x ratio)
SPIKE_FILTER_ENABLED = True
SPIKE_FILTER_5M_THRESHOLD = 0.5      # % — block LONG/SHORT if last 3 5m candles had candle > this (CEO: raised from 0.3 2026-09-06 — 0.3% was false positive factory)
SPIKE_FILTER_RSI_THRESHOLD = 30      # block SHORT when RSI < this (oversold = bounce risk)

# ── SHORT RSI Floor (2026-09-12 brain_auditor) ──────────────────────────────
# Block ALL SHORT entries when RSI < floor (extreme oversold = bounce imminent).
# Differs from SPIKE_FILTER_RSI_THRESHOLD: spike filter runs at detection time only.
# This runs at execution time too — catches stale signals where RSI recovered then dipped again.
# Backtest 48h: RSI<35 blocks 4 losers ($-0.87), 1 tiny winner ($+0.05). Net: +$0.82/48h.
SHORT_RSI_FLOOR = 45           # REVERTED 35→45 2026-10-18 brain_auditor: pre-registered trigger HIT — 7d RSI 35-45 SHORT band = 29T 10W 16L, gross losses $1.08 > $1.00 trigger (excl copy/manual still $1.02). Oct 13 recalibration 45→35 opened the known worst band (14d 32T 31.3% −$0.94); aging thesis failed (Oct 14-18 added −$0.40 more). Prior: CEO 2026-10-13, BTC SHORT RSI 16.1 blocked in bear dump. Re-lower to 35 only with fresh ≥20T band data showing net positive.
# own-conclusions 2026-10-12: pump-chain SHORT 40-45 band = 19T 63.2%WR +$0.48 (30d: 18T 61.1%WR +$0.44).
# REVERTED 2026-10-21 brain_auditor: pre-registered revert trigger HIT (7d n=5 WR 20% < 45% bar; 14d n=17 WR 23.5% net +$0.04; 30d decayed to 41.2% WR +$0.29). Band edge gone — carve-out lifted, pump-chain aligned to standard floor 45.
SHORT_RSI_FLOOR_PUMP_CHAIN = 45  # REVERTED 40→45 2026-10-21 (trigger hit; was auditor-approved 2026-10-12)
SHORT_RSI_CEILING = 75         # RAISED 65→75 (CEO 2026-11-03, consult 20261103T064755Z, T "FIX IT" escalation under standing delegation). The soft ceiling had blocked the 65-75 band that SHORT_RSI_HARD_CEILING (:1206) already permits and whose own comment says bear-structure should trade it. Evidence: token-day-dedup fwd +0.376% n=88, event +0.221%, leaked 65-75 cohort realized 17T 70% WR +$0.29/30d. REVERT RULE: back to 65 if 14d 65-75 realized n>=15 with WR<50% or net<0 (registry rsi-ceiling-75-live, deadline 2026-11-10). Prior: 65 (CEO 2026-09-29, 14d 65+ SHORT 9T 33.3%WR -$0.66), 70 before that.
SHORT_RSI_HARD_CEILING = 75    # CEO Fix5 2026-10-02: RSI>75 SHORT always blocked — NO bear exemption. RSI 65-75 SHORT: bear-structure-gated exemption only (overbought+pump in bear = short per philosophy). DYDX RSI=75.3 blocked by this.
# Loss-prevention guardrail (NOT a tunable signal-quality filter). Completes OVERSOLD_SHORT_RSI_MAX hole:
# STANDALONE_BYPASS skips signal_compactor (where OVERSOLD_SHORT_RSI_MAX lives), and both compactor
# and decider bearish-structure overrides allowed RSI<25 SHORT through. 14d: RSI<25 SHORT = 12T 25%WR
# -$0.89; 0 real winners (3 scratches +$0.01 each). BANANA lesson: oversold = bounce risk even in downtrend.
SHORT_RSI_HARD_FLOOR = 45      # REVERTED 35→45 2026-10-18 brain_auditor: pre-registered trigger HIT (same as SHORT_RSI_FLOOR) — 7d band 29T 16L gross $1.08 > $1.00. Aligns with SHORT_RSI_FLOOR=45. RSI<45 SHORT blocked (BANANA lesson: oversold = bounce). Prior: CEO 2026-10-13 RECALIBRATION 45→35.
# CEO 2026-10-30 Option D: source-scoped carve-out — jup_yolo_mirrored SHORT uses
# floor 35 (same shape as SHORT_RSI_HARD_FLOOR_PUMP_CHAIN). Late-mirror timing means
# detection-RSI is already <45 by the time we enter a dump — floor 45 blocked 35/109
# SHORT mirror deaths at approval. OVERSOLD_SHORT_RSI_MAX=35 knife guard stays GLOBAL
# (BANANA lesson unchanged): jup_yolo SHORTs below 35 are still dead.
SHORT_RSI_HARD_FLOOR_JUP_YOLO = 35  # CEO Option D 2026-10-30 — jup_yolo_mirrored source only
# CEO verdict 2026-10-31 (trust-tiers day-1 consult): the SOFT floor had no
# giant branch — the exact approval→exec contradiction Option D exists to
# prevent, inverted: hard floor let RSI 35-45 through, soft floor re-killed
# it (#1699082 T2 BTC SHORT RSI 42.1). Carve soft floor for giants too.
# Knife <35 (OVERSOLD_SHORT_RSI_MAX) stays GLOBAL ahead of this band.
SHORT_RSI_FLOOR_JUP_YOLO = 35        # giants namespace (jup_yolo/hl_copy)
# own-conclusions 2026-10-12: pump-chain SHORT 40-45 band = 19T 63.2%WR +$0.48 (30d: 18T 61.1%WR +$0.44).
# Blanket 45 floor cuts off this band. Pump-chain gets a lower floor. Revert if 7d n>=5 WR<45% or PnL<-$0.50.
# REVERTED 2026-10-21 brain_auditor: trigger HIT — 7d n=5 w=1 (20% WR) | 14d n=17 w=4 (23.5%) net +$0.04 | 30d 41.2% WR +$0.29.
# GRANT-CONDITION (63.2% WR) decayed across all three windows. Winner-kill check: 14d block 4W +$0.75 vs save 13L −$0.71 ≈ wash; 7d +$0.13 saved.
SHORT_RSI_HARD_FLOOR_PUMP_CHAIN = 45  # REVERTED 40→45 2026-10-21 brain_auditor (pre-registered trigger hit; aligns w/ SHORT_RSI_HARD_FLOOR)

# ── Oversold SHORT guard: prevent BANANA-repeat entries ──────────────────────
# When SHORT_RSI_FLOOR is 40, RSI <40 is blocked. Extra guard for extreme oversold.
OVERSOLD_SHORT_RSI_MAX = 35     # reject SHORT when RSI < 35 (extreme oversold = move already happened)

# ── LONG RSI floor: block LONG entries when RSI is extremely oversold ────
# 14d: RSI<25 LONG = 5T 80%WR +$0.15 (BEST — oversold bounces work!). RSI 25-35 = 16T 50%WR +$0.05.
# RSI 35-45 LONG = 18T 44.4%WR -$0.30 (dead zone).
# Floor at 20 allows the 80% WR oversold bounce band while blocking extreme crash entries.
LONG_RSI_FLOOR = 20            # LOWERED 30→20 (CEO 2026-09-29). 14d: RSI <25 LONG = 5T 80%WR +$0.15 (BEST). Allows oversold bounces.
# POLARITY (CEO 20261116T153048Z, registry long-rsi-floor30-shadow): True => log-only
# [LONG-FLOOR30-SHADOW] WOULD-BLOCK lines for rsi in [LONG_RSI_FLOOR, 30) (ENFORCE=False —
# zero behavior). False = no shadow lines. The floor itself STAYS 20; do NOT flip this to
# enforce — enforce = raise LONG_RSI_FLOOR to 30 only at the registered bar with CEO label.
LONG_RSI_FLOOR_SHADOW30 = True
LONG_RSI_CEILING = 75            # CEO 2026-10-09: lowered 85→75. Meta-RSI (DRIFT-E ground truth) 30d LONG: 70-75=38T 47.4%WR +$0.24 (keep), 75-80=36T 44.4% -$0.45 + 80-85=4T -$0.14 (block). Post-Oct-7 raise cohort (70-85 band, n=7) 28.6% -$0.26 — 85 didn't pay rent. Matches PUMP_CHAIN_LONG_RSI_MAX=75 + watchdog 2x rec. NOT 70: would block the positive 70-75 band. NOT 65: 65-70=+0.09/47T flat, no edge to cut. Grade A still gets 80 (dynamic tier signal_compactor:3881); BTC-bullish override still bypasses.
VOLUME_BREAKOUT_LONG_RSI_CEILING = 85  # brain_auditor 2026-10-10: lowered 95→85. Meta-RSI fine bands all-time: 70-75=3T 100%WR +$0.94, 75-80=2T 100%WR +$0.51 (BEST), 80-85=1T 0% -$0.17, 85+=4T 50% -$0.22 (exhausted zone). 95 let BABY@81.82 through → hard_max_loss -$0.17 (2026-10-10). 85 blocks only the exhausted zone; 70-80 profit band stays open. Prior 95 rationale (RSI>95: 2L -$0.32) was too conservative — bleed starts at 80. Sample thin (5T 80+); monitor 7d, revert to 95 if 80-85 band proves profitable.

# ── Contrarian zone: flip blocked signals at strong SL zones ──────────────
# When SL zone blocks a signal, check if zone is strong enough to flip direction.
# Zone mechanic: 84% hold rate at structural levels. If price is near a strong
# support zone and system wants SHORT → flip to LONG (zone will hold and reverse).
CONTRARIAN_ZONE_ENABLED = True             # enable contrarian direction flip at strong zones
CONTRARIAN_ZONE_MIN_STRENGTH = 0.5         # minimum zone strength to trigger flip
CONTRARIAN_ZONE_MIN_HITS = 3               # minimum hit count for zone validity
CONTRARIAN_ZONE_MAX_DISTANCE_PCT = 0.5     # max distance from zone center to trigger flip (%)
CONTRARIAN_ZONE_POSITION_SIZE_MULT = 0.5   # position size multiplier (marginal edge — half size)

# ── LONG RSI sweet-spot: boost confidence when RSI is in best band ──────
# brain_auditor 2026-10-16: MIN 40→55 — 40-55 window is wash/bleed, not sweet.
# brain_auditor 2026-10-24 #122: BOOST 10→0 — pre-reg revert trigger HIT (14d 55-60
# PnL '-0.26' < 0 AND WR 45.5% < 48%). Post-10-16 (boost active on 55-60 only):
# 19T 42.1% '-0.86' vs pre-10-16 14T 50.0% '+0.60' — edge decayed after concentration.
# Pre-reg said restore MIN=40, but 40-55 has since become clear bleed (14d 73T 34.2%
# '-2.56' / 30d 146T 45.2% '-1.40') — restoring MIN=40 would amplify a bleed band.
# BOOST=0 stops amplifying the decayed 55-60 without reopening 40-55. Blocks nothing.
# Re-boost trigger: 14d 55-60 PnL > +$0.50 AND WR > 50% AND Fisher p<0.05 vs 30-45.
LONG_RSI_SWEET_SPOT_MIN = 55  # kept — window bounds unused while BOOST=0
LONG_RSI_SWEET_SPOT_MAX = 60
LONG_RSI_SWEET_SPOT_BOOST = 0  # was 10 — band decayed (see 2026-10-24 comment)

# ── LONG mid-band chop block: skip LONG when RSI 60-70 outside EXTREME ──────
# Death zone (meta-RSI): breakout signals (volume-breakout, pump-chain, r2v2)
# fire into 60-70 by construction — by fill time mean-reversion eats the entry
# and trail never arms. 30d non-EXTREME (NORMAL/HIGH/FLAT): 96T 39.6%WR -$4.56.
# EXTREME 60-70 is the WINNING habitat: 53T 56.6%WR +$2.31 — kept open.
# 30d impact: blocks 38/248 winners (15.3%), saves $7.06 losers, net +$4.56.
# 7d: 30T 50%WR -$1.05 | 14d: 55T 47.3% -$1.70 — consistent across windows.
LONG_MIDBAND_RSI_MIN = 60
LONG_MIDBAND_RSI_MAX = 70
LONG_MIDBAND_NON_EXTREME_BLOCK = True  # brain_auditor 2026-10-11 — EXTREME exempt. bb-squeeze exempt 2026-10-12 (module RSI 60-65 window = 14d 8T 100%WR +$0.74; midband was dead-habitat collision)

# ── SHORT mid-band death band: block SHORT when meta RSI 45-55 (non-pump-chain) ──
# Meta-RSI sourced (DRIFT-E-safe), live fallback — mirrors LONG_MIDBAND pattern.
# Non-pump-chain 45-55: 14d 9T 0W -$0.89 | 7d 8T 0W -$0.76 | 48h 0W (watchdog pattern alert).
# pump-chain exempt (own PUMP_CHAIN_SHORT_RSI_MIN governs). RE-MEASURED 2026-10-25 run #134: 45-55 pump-chain SHORT now 14d 20T 4W -0.71 / 30d 40T 15W +0.64 — OOS sign flip, p=0.39-0.83, exemption NOT removed (no significant edge either way). The old '16T 4W +0.42' figure is STALE — do not cite it.
# Zero winners killed in blocked cohort across all three windows. Deployed at exec-time choke
# point (decider_run.py) so STANDALONE_BYPASS signals (grind-breakout- etc.) are covered too.
SHORT_MIDBAND_RSI_MIN = 45
SHORT_MIDBAND_RSI_MAX = 55
SHORT_MIDBAND_BLOCK_ENABLED = True  # brain_auditor 2026-10-16. Revert: set False.

# ── HIGH-regime overbought LONG block: RSI >70 in HIGH vol = exhaustion chase ──
# Complements midband (60-70 non-EXTREME). HIGH 70+ = bad-RR tail (avg win $0.09 vs avg loss $0.16).
# 30d: 40T 45%WR -$1.44 | 14d: 20T 50% -$0.48 | 7d: 10T 40% -$0.54 — consistent bleed.
# Blocks 18 winners (+$1.68) / saves 20 losers (-$3.12) → net +$1.44/30d.
# Midband already covers RSI<=70; this catches 70+ that midband misses. NORMAL 70-75 stays open (+$0.16/30d).
LONG_HIGH_OVERBOUGHT_RSI_MIN = 70
LONG_HIGH_OVERBOUGHT_BLOCK = True  # brain_auditor 2026-10-11

# ── rider LONG in HIGH vol SHADOW (brain_auditor #364 2026-12-10) ─────────────
# LOG-ONLY. Zero behavior. Fires beside the LONG gates above; ENFORCE=False.
# Evidence (PG, pnl_usdt GROSS, volatility_regime set at trade OPEN — brain.py:595
# via signal_schema._get_volatility_regime, candles_1h ATR% 0.48/1.0/1.5 thresholds
# IDENTICAL to volatility_gate_v2.classify_volatility used at this gate = same basis):
#   30d btc-pump-rider+|HIGH|LONG  n=24 gross -$0.79 net-of-fee -$1.05 WR 45.8% arm 8/24=33.3%
#       vs |EXTREME|LONG          n=51 gross +$1.34 net-of-fee +$0.70 WR 76.5% arm 35/51=68.6%
#       Fisher HIGH-vs-EXTREME p=0.0168 · 4/4 ISO weeks negative (-0.15/-0.16/-0.13/-0.35)
#       7d 9T -$0.34 WR44.4% · 14d 18T -$0.55 WR50.0%  = same-sign all three windows
#       token concentration MAX 2 trades/token (AVAX, FIL) = not a single-token artifact
#       not a fee artifact (gross negative) · no RSI split (W 54.2 vs L 49.9)
#       no existing gate covers it: midband 60-70 non-EXTREME + HIGH-70 both miss RSI<60
#   fk (winners blocked): 7d 4/28 = 14.3% PASS on the mandated 7d basis;
#       14d 9/36 = 25.0% and 30d 11/53 = 20.8% are OVER the 20% bar — this is WHY it
#       ships shadow-first (automatic-implementation) instead of as a block.
# Prior art: session brain 0 hits for a rider-HIGH block. Registry entry
#   amplify-rider-high-widen-counterfactual (2026-12-09, REJECTED same-run) is the
#   OPPOSITE direction (widen/offense) on the same cell — cite it, do not conflate.
# ENFORCE bar (pre-registered): 14d shadow-joined n>=20 token-day-dedup, same-sign,
#   fk<=20% measured on the 30d window, CEO label. Join builder OWE (log lines only
#   until a shadow_tag_join-style fwd_4h join is added for this tag).
# Revert: BTC_PUMP_RIDER_LONG_HIGH_SHADOW = False (logging stops, zero behavior).
BTC_PUMP_RIDER_LONG_HIGH_SHADOW = True

# ── SHORT BB dead zone: block SHORT at mid-upper band (noise zone) ──────
# 0.70-0.85 BB = not extreme enough for mean-reversion, not low enough for trend.
# 7d: 17T 41.2%WR -$1.05. All other zones: 162T 57.8%WR +$3.77.
# Blocks 7 losers (-$0.94), 7 winners (+$0.42). Net: +$0.52/7d.
SHORT_BB_DEAD_ZONE_MIN = 0.70
SHORT_BB_DEAD_ZONE_MAX = 0.85
# Second dead zone: 0.35-0.55 BB = chop zone, no edge.
# 7d: 25T 44%WR -$0.99. Blocks 14 losers (-$2.26), 11 winners (+$1.27). Net: +$0.99/7d.
SHORT_BB_DEAD_ZONE2_MIN = 0.35
SHORT_BB_DEAD_ZONE2_MAX = 0.55

# ── CHASE COMPOSITE filter: block LONG entries chasing extended moves ────
# z>2.5 OR gap>1.0% (EMA300) = chasing. 7d: 15T 20%WR -$1.25 vs non-chase 96T 53.1%WR +$1.28.
# Blocks 3 small winners ($0.23 total). Net: +$1.32/7d.
CHASE_ZSCORE_MAX = 2.5            # block LONG if z_score > this (overextended)
CHASE_GAP_MAX_PCT = 2.0           # brain_auditor 2026-09-25: tightened 3.0→2.0. Gap>2.0% = 8T/14d 25%WR -$1.10.

# ── SHORT-in-NORMAL regime penalty ──────────────────────────────────────
# SHORT struggles in NORMAL: 30T/7d 44%WR -$0.79. EXTREME 11T 81.8%WR +$1.74.
# 15% confidence penalty reduces false SHORT entries in flat/NORMAL markets.
# REMOVED CEO Sep 16 — monitoring expired. SHORT NORMAL 7d: 34T 61.8%WR +$0.59 (profitable).
# Penalty was blocking good entries. Expected impact: +$0.26/7d from unblocked entries.
SHORT_NORMAL_PENALTY = 0.85  # brain_auditor Sep 21 — ALL SHORT signals in NORMAL are losers 7d (18T 38.9%WR -$0.78). EXTREME is only profitable SHORT regime (56.5%WR +$3.44). 15% penalty reduces false entries. Was 1.0 (removed Sep 16 when SHORT NORMAL was profitable — data shifted).

# ── Regime Confidence Multiplier ──────────────────────────────────────────────
# CEO Sep 24 — 7th suggestion from brain_auditor, data confirmed across 14d:
# EXTREME 179T 49.7%WR -$0.39 (best), NORMAL 90T 46.7%WR -$1.38 (worst).
# Boosts confidence for EXTREME trades, reduces for NORMAL. No trades blocked.
REGIME_CONF_MULTIPLIER_ENABLED = True
# brain_auditor 2026-10-17: 1.15→0.85. Sep 24 data (EXTREME best 49.7%WR) INVERTED.
# 7d EXTREME: 120T 26.7%WR -$1.99 (worst regime, 54% of all trades).
# 14d conf<67.6 band (blocked at 0.85x): 76T 19.7%WR -$2.96 | conf>=67.6 (pass): 90T 37.8%WR +$1.79.
# Net save $2.96/14d. Big winners safe: pump-chain+ EXTREME avg conf 102 → 75.6 at 0.85x.
# Matches NORMAL penalty symmetry. CONDITION REWRITTEN 2026-11-25 (brain_auditor #300, disposition
# regime-conf-extreme-revert-read): old condition "Revert to 1.15 if 7d EXTREME WR >=45%" FAILED the
# 30d limb — 7d 51T 56.9% +0.45 and 14d 79T 50.6% +0.32 both positive BUT 30d 172T 51.2% -0.37
# net-negative. Ship 0.85->1.15 ONLY if 7d AND 14d AND 30d ALL net>0 AND no other regime-mult
# change in the same run (one-variable rule). Else KEEP 0.85.
REGIME_CONF_EXTREME_MULT = 0.85   # -15% confidence penalty in EXTREME vol (was +15% boost — stale Sep 24 data)
REGIME_CONF_NORMAL_MULT  = 0.85   # -15% confidence penalty in NORMAL vol
REGIME_CONF_HIGH_MULT    = 0.50   # -50% confidence penalty in HIGH vol — REVERTED 2026-11-25 (brain_auditor #299): pre-registered CEO condition fired — 7d HIGH 43T 41.9%WR <45% (net -1.04; 14d 83T 45.8% -1.82; 30d 197T 49.2% -4.56, every n>=8 signal net-negative in HIGH). Was 0.70 (CEO Oct 10). Counterfactual at adj<40: blocks 12/25 losers (-0.90 saved) vs 10/18 winners (+0.56 foregone) = net +$0.34/7d; high-conf jup HIGH SHORT (avg 99) survives, low-conf atr-trend- HIGH (avg 55) mostly blocked. Re-raise to 0.70 if 7d HIGH WR >=50% AND net >0.
REGIME_CONF_FLAT_MULT    = 1.0    # no adjustment for FLAT (too few trades)

# ── Z-Score + Acceleration Alignment (surfing.md quadrants) ───────────────
# Hard block trades where z-score and acceleration disagree with direction.
# CEO backtested: misaligned = 23.8% WR, aligned = 76.4% WR (52pt gap).
ZSCORE_ACCEL_ENABLED = True
ZSCORE_ACCEL_Z_THRESHOLD = 0.5       # z-score threshold for alignment check
ZSCORE_ACCEL_ACCEL_THRESHOLD = 0.005 # acceleration threshold (0.5% hourly)
ZSCORE_ACCEL_PENALTY = 0.7           # used if soft penalty mode enabled

# ── Short Velocity Filter (global) ───────────────────────────────────────
# Block SHORT when price is rising or last 3 candles are green.
# Backtested: vel>0.1% OR last3_green>=3 → 12% WR (losers), kept → 89% WR.
# SHORT-only filter — does NOT apply to LONG.
SHORT_VEL_FILTER_ENABLED = True
SHORT_VEL_FILTER_VEL_THRESHOLD = 0.3   # % — block SHORT if 5h velocity > this (raised from 0.1% — was blocking SHORTs on noise)
SHORT_VEL_FILTER_GREEN_THRESHOLD = 5   # CEO 2026-08-16 — STARVATION FIX: 3 green candles blocked BCH SHORT (vel=-0.056%, last3g=3). 5 green candles = stronger signal SHORT is counter-trend. Monitor: SHORT WR (should stay ≥50%), daily trades (must ↑).

# ── Directional Cap (2026-09-05) ──────────────────────────────────────────────
# Prevents regime-transition bleed by capping how many open positions can be
# in one direction. When cap is hit, new entries in that direction are blocked.
# Forces diversification and prevents monoculture (e.g., 84% LONG concentration).
# CEO recommendation: highest-impact mechanical fix for regime-transition giveback.
DIRECTIONAL_CAP_ENABLED = True
DIRECTIONAL_CAP_MAX_PCT = 80               # % — max open positions in one direction (80% = 4 out of 5). Only blocks at extreme concentration (5L/0S). Conservative — lets system ride winners.

# ── Chop Detector (2026-09-05) ───────────────────────────────────────────────
# Detects chop/transitions by combining 4 inputs:
#   1. Directional outcome WR degradation
#   2. BTC momentum (flat = chop)
#   3. Volatility regime (FLAT = chop)
#   4. Market phase (defensive/range = chop)
# When CHOP detected: blocks momentum signals, allows mean-reversion.
# Preserves momentum signal winrates for the next trend.
CHOP_DETECTOR_ENABLED = True
CHOP_DETECTOR_WR_THRESHOLD = 50            # % — directional outcome WR below this = chop vote
CHOP_DETECTOR_BTC_MOM_THRESHOLD = 0.15     # % — BTC 30m momentum below this = flat = chop vote
CHOP_DETECTOR_CACHE_TTL = 120              # seconds — regime cache lifetime
# ── Chop V2 score multipliers (plans/chop-v2-spec.md) ────────────────────
# CHOP 14d: MEAN-REV LONG only profitable family (+$82, 53.3%WR); MOMENTUM SHORT -$12 (37.9%WR).
# should_trade_signal already routes by trend score (block <30, allow >=31); these multipliers
# apply the missing confidence penalty/boost for weak-trend scores (31-59).
CHOP_SCORE_MULT_ENABLED = True
CHOP_MOMENTUM_PENALTY_MULT = 0.3           # weak-trend momentum in CHOP → confidence 0.3x
CHOP_MEANREV_BOOST_MULT = 1.2              # weak-trend mean-rev in CHOP → confidence 1.2x
CHOP_SCORE_MOMENTUM_PENALIZE = 60          # score < this → momentum penalized (>=61 = full access)
CHOP_SCORE_MEANREV_BOOST = 60              # score < this → mean-rev boosted

# ── Weather Vane: Directional Outcome Tracker ─────────────────────────────
# Detects regime shifts by monitoring trade outcomes per direction.
# Fires when 3+ of last 5 trades in same direction are losses within 30min.
# Faster than regime scanners (leading indicator vs lagging slope).
DIRECTIONAL_OUTCOME_ENABLED = True
DIRECTIONAL_OUTCOME_WINDOW = 5            # last N trades per direction
DIRECTIONAL_OUTCOME_TIME_WINDOW = 15      # minutes (rolling window — tightened from 30 for faster detection)
DIRECTIONAL_OUTCOME_LOSS_THRESHOLD = 3    # N losses in window to trigger
DIRECTIONAL_OUTCOME_WR_THRESHOLD = 40     # backup: WR below this also triggers
DIRECTIONAL_OUTCOME_PENALTY = 0.5         # score multiplier (tightened from 0.7 — regime-transition-smoothing plan: AIXBT-type patterns caught earlier)
DIRECTIONAL_OUTCOME_MIN_TRADES = 3        # minimum trades before activating
DIRECTIONAL_OUTCOME_RECOVERY_WR = 45      # hysteresis: WR% required to deactivate suppression
# Velocity tiers: tiered penalty based on loss_velocity (losses/total).
# Higher velocity = faster deterioration = stronger penalty.
DIRECTIONAL_OUTCOME_VELOCITY_ENABLED = True
DIRECTIONAL_OUTCOME_VELOCITY_TIERS = {
    0.6: 0.0,   # severe (3+/5 losses) → hard block (upgraded from 0.5x penalty — regime-transition-analysis-2026-08-24)
    0.4: 0.5,   # moderate (2/5) → strong penalty (upgraded from 0.7x)
}
# Integral: long-window catch for slow bleeds that don't hit short-window threshold.
DIRECTIONAL_OUTCOME_INTEGRAL_ENABLED = True
DIRECTIONAL_OUTCOME_INTEGRAL_WINDOW = 240     # minutes (4 hours)
DIRECTIONAL_OUTCOME_INTEGRAL_THRESHOLD = 5    # losses in long window to trigger
DIRECTIONAL_OUTCOME_INTEGRAL_PENALTY = 0.8    # milder than short-window penalty
# Direction Lock: after severe loss (3+/5), lock direction for N minutes.
# Prevents re-entry during clear bad streaks — no unsuppression during lock.
DIRECTIONAL_OUTCOME_LOCK_ENABLED = True
DIRECTIONAL_OUTCOME_LOCK_MINUTES = 10         # lock duration after severe failure (lowered from 20 2026-09-08 — too slow to recover after a win)
DIRECTIONAL_OUTCOME_LOCK_VELOCITY = 0.5       # loss_velocity threshold for lock activation (tightened from 0.6 — catches 2.5/5 losses instead of 3/5)

# ── Position Shield (Weather Vane Component 2) ─────────────────────────────
# Tighten trailing stops on counter-regime LOSING positions when Weather Vane fires.
# Winners left alone — trailing already protecting them.
WEATHER_VANE_SHIELD_ENABLED = True
WEATHER_VANE_SHIELD_TRAILING_PCT = 0.0030   # 0.30% tightened from default 2.00%
WEATHER_VANE_SHIELD_MAX_HOLD_MIN = 30       # force-close if still open after this
WEATHER_VANE_SHIELD_LOSING_ONLY = True      # only shield positions with pnl < 0

# ── Universal MAX HOLD — Safety Net ────────────────────────────────────────
# Force-close any position held longer than this, regardless of signal or regime.
# Prevents stale positions from locking up capital (e.g. WLFI 678min, SEI 1161min).
# Winners already in profit at this age stay profitable when closed.
UNIVERSAL_MAX_HOLD_MINUTES = 480            # 8 hours — hard close all positions

# ── Directional Bias (Regime Transition Smoothing Layer 2) ──────────────────
# Use BTC momentum_state from momentum_cache to bias signal scoring.
# Reduces counter-trend signals during regime shifts (biggest value in transition zones).
DIRECTIONAL_BIAS_ENABLED = True
DIRECTIONAL_BIAS_COUNTER_TREND_PENALTY = 0.4  # multiplier — HEAVY penalty for counter-trend (was 0.6, SHORT 14% WR when BTC bullish)
DIRECTIONAL_BIAS_PRO_TREND_BOOST = 1.35       # multiplier — strong boost for pro-trend (was 1.15, SHORT 78% WR when BTC bearish)

# ── Alt-BTC Divergence (Regime Transition Smoothing Layer 4) ────────────────
# Block LONG when alt is falling but BTC is flat/rising (divergent bearish).
# Catches alt bleed before it hits the stop.
ALT_BTC_DIVERGENCE_ENABLED = True
ALT_BTC_DIVERGENCE_THRESHOLD = -0.30      # % — alt must be below this
ALT_BTC_DIVERGENCE_BTC_MIN = -0.10        # % — BTC must be above this
ALT_BTC_DIVERGENCE_LONG_PENALTY = 0.5     # multiplier

# ── Chop Regime Signal Gating (2026-09-11) ────────────────────────────────
# Prevents trend signals from firing in flat/chop markets.
# Layer A: Hard BTC momentum gate — block MOMENTUM signals when BTC flat.
# Layer B: Gate STANDALONE_BYPASS — prevent bypass when BTC flat.
BTC_CHOP_GATE_ENABLED = True
BTC_CHOP_GATE_THRESHOLD = 0.20            # % — |BTC 30m| below this = CHOP (raised from 0.15 2026-09-11 — too many false entries in tight range)
                                         # CEO 2026-10-04 17:5x: REVERTED b5006cd8 freeze-violation 0.05→0.20.
                                         # Rationale mismatch: comment claimed 5m scale but signal_compactor.py:1181 compares _btc_30m.
                                         # 0.05 on 30m metric ≈ gate OFF. Post-freeze: bug_hunter measure gate hit-rate 0.20 vs 0.05 on 30m data before any re-tune.
BTC_CHOP_GATE_3H_PCT = 0.50              # % — |BTC 3h momentum| from _get_btc_momentum() >= this = NOT flat (T override 2026-10-04).
                                         # OR check with velocity: either moving = not chop. BTC_CHOP_GATE_THRESHOLD value unchanged.
CHOP_GATE_LOG_ONLY = False                # Activated 2026-09-21 — was log-only since 2026-09-11, 10 days clean logs

# ── BTC Regime Alignment — LONG-side only (CEO-approved 2026-10-08, plans/align-with-btc-regime.md) ──
# Bullish BTC continuum (BULL_TREND/RANGING_BULL, score>=60) bypasses the LONG-NEUTRAL block.
# Bearish/NULL regimes: no change. Does NOT loosen SHORT filters, RSI ceiling, RR engine,
# confluence gate, or blacklists. Default OFF — shadow-log counterfactual, 7d review before enable.
# brain_auditor 2026-10-22 (7d review, DONE — result: KEEP OFF): trigger class BULL_TREND/RANGING_BULL
# LONG since plan date 2026-10-08 = 117T 37.6%WR -$2.02 vs other regimes 131T 38.9% -$1.71
# (Fisher p=0.90 — no edge in the class this would loosen). 30d cell map: BULL_TREND LONG is the
# WORST cell (173T -$2.55); the only profitable BTC habitat is RANGING/RANGING_BULL
# (30d 163T 56.4%WR +$1.68, beats rest all 5 weeks, Fisher p=0.0001). Shadow has logged 5081
# would-allow lines (outcome-less). Do NOT enable without OOS evidence of edge in the bypassed set.
BTC_REGIME_ALIGN_ENABLED = False
BTC_REGIME_ALIGN_MIN_SCORE = 60           # btc continuum score floor (CEO-mod: score >= 60)

# ── BTC Timing Guard — Per-Signal-Type Momentum Filter (2026-09-11) ────────
# Blocks signals when BTC has already moved significantly in the trade direction.
# Prevents chasing: pump-chain+ loses 70% when BTC > +0.3%, pump-chain- loses 60% when BTC < -0.3%.
BTC_TIMING_GUARD_ENABLED = True
BTC_TIMING_GUARD_LOG_ONLY = False         # Enabled 2026-09-16 — blocks signals when BTC already moved (chase prevention)
# Per-signal-type BTC 30m momentum thresholds (%)
BTC_TIMING_GUARD_PUMP_CHAIN_LONG = 1.00   # block pump-chain+ if BTC > this (raised from 0.30 — was blocking during pumps)
BTC_TIMING_GUARD_PUMP_CHAIN_SHORT = -0.30 # block pump-chain- if BTC < this
BTC_TIMING_GUARD_PULLBACK_LONG = 0.20     # block pullback-entry+ if BTC > this
BTC_TIMING_GUARD_PULLBACK_SHORT = -0.20   # block pullback-entry- if BTC < this
BTC_TIMING_GUARD_OPEN_SKIES_LONG = 1.00   # open-skies+ is aggressive, allow higher
BTC_TIMING_GUARD_ACCEL_SHORT = -0.15      # accel-300-v4-short- is very sensitive

# ── Volatility Gate: ATR Ratio + BTC Trend Boost (2026-09-11) ────────────
# Boosts direction-aligned trades in expansion regime (83% WR for SHORT in falling expansion).
VOL_GATE_ATR_RATIO_EXPANSION = 1.5        # ATR ratio threshold for expansion
VOL_GATE_ATR_RATIO_COMPRESSION = 0.7      # ATR ratio threshold for compression
VOL_GATE_ATR_AVG_WINDOW = 500             # bars for average ATR (~8h on 1m candles)
VOL_GATE_EXPANSION_SHORT_FALLING_BOOST = 1.2   # boost SHORT in falling expansion (83% WR setup)
VOL_GATE_EXPANSION_LONG_RISING_BOOST = 1.1     # mild boost LONG in rising expansion
VOL_GATE_COMPRESSION_MOMENTUM_PENALTY = 0.7    # penalize momentum signals in compression
VOL_GATE_COMPRESSION_MEANREV_BOOST = 1.2       # boost mean-reversion in compression

# ── Sniper Exit Strategy ──────────────────────────────────────────────────
# Proactive position closing on regime shifts. Closes wrong-side positions
# when trend changes, lets right-side positions ride.
SNIPER_ENABLED = True
SNIPER_CHECK_INTERVAL = 180          # seconds between checks (3 min)
SNIPER_MAX_CLOSES_PER_CYCLE = 2      # max positions closed per cycle
SNIPER_MAX_CYCLES = 6                # max cycles before reassessment (18 min)
SNIPER_COOLDOWN = 600                # seconds cooldown after full cycle (10 min)
SNIPER_MIN_LOSS_THRESHOLD = -0.5     # % — minimum loss for Tier 2 LIFO close
SNIPER_BTC_VELOCITY_THRESHOLD = 0.15 # % — BTC velocity to trigger shift signal
SNIPER_SIGNALS_FOR_L1 = 1           # signals needed for Level 1 (Caution)
SNIPER_SIGNALS_FOR_L2 = 2           # signals needed for Level 2 (Alert)
SNIPER_SIGNALS_FOR_L3 = 3           # signals needed for Level 3 (Emergency)
SNIPER_HYSTERESIS_LONG = 55         # continuum score above this = bullish trend intact, suppress BEARISH exits (close LONGs)
SNIPER_HYSTERESIS_SHORT = 45        # continuum score below this = bearish trend intact, suppress BULLISH exits (close SHORTs)

# ── HL Reconciliation Post-Mortem ──────────────────────────────────────────
# Automated PnL reconciliation: compare DB trades against HL fills every N hours.
# Auto-corrects divergences > threshold. Catches calc_notional bugs, fee errors,
# and any other PnL discrepancies between local DB and HL ground truth.
HL_RECONCILIATION_ENABLED = True
HL_RECONCILIATION_INTERVAL_HOURS = 4        # how often to run
HL_RECONCILIATION_DIVERGENCE_THRESHOLD = 5.0  # % divergence to auto-fix
HL_RECONCILIATION_LOOKBACK_HOURS = 6        # DB trade window to check
HL_RECONCILIATION_MATCH_WINDOW_MINUTES = 5  # HL fill matching tolerance

# ── Tide Detection (Weather Vane v4) ───────────────────────────────────────
# BTC 3h momentum as fastest lagging indicator for regime shift detection.
# Bearish tide: BTC 3h falling + SHORT WR > 55% → suppress LONG
# Bullish tide: BTC 3h rising + SHORT WR < 45% → suppress SHORT
TIDE_ENABLED = True
TIDE_PENALTY = 0.7
TIDE_BOOST = 1.2                 # boost for aligned direction in favorable tide (2026-09-10)
TIDE_BTC_MOM_WINDOW = 3          # hours for BTC momentum
TIDE_BTC_MOM_FALLING = -0.1      # % — below this = falling
TIDE_BTC_MOM_RISING = 0.1        # % — above this = rising
TIDE_SHORT_WR_WINDOW = 10        # trades for confirmation
TIDE_SHORT_WR_THRESHOLD_HIGH = 55
TIDE_SHORT_WR_THRESHOLD_LOW = 45

# ── BTC Wave Detector (2026-09-04) ───────────────────────────────────────────
# Detects the "wave pattern": BTC crosses above EMA300, holds for N minutes,
# and volume begins accelerating. High-conviction LONG setup.
# Plan: plans/2026-09-04_btc-wave-pattern-surfer.md
# Backtest: 193 crossings, 52.9% base WR, 69.2% filtered (duration>120min + vol>5x)
BTC_WAVE_DETECTOR_ENABLED = False   # start disabled, paper trade first
BTC_WAVE_EMA_PERIOD = 300           # EMA period for crossover detection
BTC_WAVE_HOLD_BARS = 60             # consecutive 1m bars above EMA300 (60 min)
BTC_WAVE_VOLUME_MULT = 1.5          # 5m volume avg must be >= 1.5x of 1h avg
BTC_WAVE_COOLDOWN_HOURS = 4         # hours between signals
BTC_WAVE_MIN_CANDLES = 400          # minimum 1m candles needed (EMA300 + buffer)
BTC_WAVE_ZSCORE_MAX = 2.0           # don't enter if z-score > 2.0 (overbought)
BTC_WAVE_EMA_SLOPE_MIN = -0.2       # min EMA300 slope % at cross time (-0.2 = slightly down OK)
BTC_WAVE_PRICE_AGE_MAX = 5          # max minutes since last price update
BTC_WAVE_STALENESS_MAX = 180        # max seconds since most recent candle
BTC_WAVE_VOL_SHORT = 5              # short volume window (5m)
BTC_WAVE_VOL_LONG = 60              # long volume window (1h)
BTC_WAVE_CONF_BASE = 70             # base confidence
BTC_WAVE_CONF_CAP = 88              # max confidence (system ceiling)
BTC_WAVE_CONF_BONUS_SLOPE = 0.01    # EMA300 slope % for confidence bonus

# ── BTC Pump Rider (2026-09-08) ──────────────────────────────────────────────
# Catches BTC breakouts and rides the pump to correlated alts.
# When BTC breaks resistance with volume, alts follow within 1-5 minutes.
# Fires LONG on lagging alts that haven't moved yet.
BTC_PUMP_RIDER_ENABLED = True
BTC_PUMP_RIDER_BREAKOUT_VOL_MULT = 3.0    # volume must be 3x avg on breakout candle
BTC_PUMP_RIDER_BREAKOUT_VOL_WINDOW = 20   # bars for average volume
BTC_PUMP_RIDER_BREAKOUT_VEL_MIN = 0.15    # min % price move in breakout candle
BTC_PUMP_RIDER_BREAKOUT_FOLLOWUP = 2      # min candles continuing upward after breakout
BTC_PUMP_RIDER_ALT_MAX_LAG_PCT = 0.3      # alt must be within 0.3% of price 5min ago
BTC_PUMP_RIDER_ALT_MIN_BETA = 0.5         # minimum correlation with BTC (0-1)
BTC_PUMP_RIDER_ALT_RSI_MAX = 75           # don't buy overbought alts
BTC_PUMP_RIDER_ALT_RSI_MIN = 30           # don't buy deeply oversold
BTC_PUMP_RIDER_ALT_VOLUME_MIN = 100       # minimum volume to be tradeable
BTC_PUMP_RIDER_CONF_BASE = 75             # base confidence
BTC_PUMP_RIDER_CONF_VOLUME_BOOST = 5      # extra conf per 1x above volume threshold
BTC_PUMP_RIDER_CONF_CAP = 92              # max confidence (system ceiling)
BTC_PUMP_RIDER_CONF_BETA_BOOST = 3        # extra conf per 0.1 beta above minimum
BTC_PUMP_RIDER_COOLDOWN_MINUTES = 15      # cooldown between signals per token

# ── BTC Pump Rider — Fade-Entry Guard (audit #280, 2026-11-19) ───────────────
# LONG entries while the alt is flat/falling in the 15m BEFORE entry lose:
# shadow n=1392 pre15>+0.10% WR 62.0% avg_net +0.034% vs <=+0.10 WR 54.6%
# avg_net -0.132% (Fisher p=0.008, blocked-cohort t=-6.08); APPROVED/EXECUTED
# n=83: 55.2% vs 29.6% p=0.033; OOS split-halves same-sign both populations;
# live 10T filter blocks 6, 0 winners (all 4 winners pre15>+0.10).
# MODE: 'off' | 'shadow' (log-only, signals fire normally) | 'enforce' (skip).
# Enforce flip bar (shadow_first rule): >=15 live would-blocks logged AND
# blocked-cohort net stays negative AND 0 would-blocked live winners AND
# review-queue sign-off. FK note: blocked cohort holds 61% of shadow winners
# (base WR ~55%) but its NET is negative every window — net-EV governs, fk
# reported not gating (same rationale as cohort-net judgments #141/#194).
BTC_PUMP_RIDER_FADE_BLOCK_MODE = 'shadow'
BTC_PUMP_RIDER_FADE_MIN_DRIFT_PCT = 0.10   # min pre-entry 15m drift % for LONG

# ── BTC Pump Rider — Gradual Rally Mode (2026-09-11) ────────────────────────
# Detects slow, steady BTC rallies (vs explosive breakouts).
# Catches alts that lag BTC by 5-10 minutes during gradual moves.
BTC_PUMP_RIDER_GRADUAL_ENABLED = True
BTC_PUMP_RIDER_GRADUAL_MIN_CHANGE_30M = 0.5   # % — min BTC rise in 30min
BTC_PUMP_RIDER_GRADUAL_MIN_UP_CANDLES = 3     # consecutive up candles in 15min
BTC_PUMP_RIDER_GRADUAL_VOL_MIN_RATIO = 1.0    # volume must be above average
BTC_PUMP_RIDER_GRADUAL_ALT_MAX_CHANGE = 0.3   # % — alt must not have moved yet
BTC_PUMP_RIDER_GRADUAL_ALT_MIN_BETA = 0.5     # min correlation with BTC
BTC_PUMP_RIDER_GRADUAL_ALT_RSI_MAX = 70       # don't buy overbought alts
BTC_PUMP_RIDER_GRADUAL_MAX_ALTS = 5           # max alt signals per rally

# ── BTC Grind + Volume Spike Signal (2026-09-18) ─────────────────────────────
# Catches BTC accumulation grind → first volume spike pattern.
# Pattern: low ATR compression + gradual upward slope + volume spike breakout.
# Fires LONG on BTC directly at the first spike, before continuation.
# Module: signals/btc_grind_spike.py
BTC_GRIND_SPIKE_ENABLED = True

# ── Grind Accumulator Signal (2026-09-21) ─────────────────────────────────
# Enter DURING the accumulation grind, BEFORE the spike.
# The spike becomes exit, not entry. Solves "buying tops" problem.
# Pattern: compression (low ATR, tight range) + proximity to MA180 + positive drift + volume contraction
# Module: signals/grind_accumulator.py
GRIND_ACCUM_ENABLED = True           # master kill-switch
GRIND_ACCUM_PLUS_ENABLED = True      # LONG direction
GRIND_ACCUM_MINUS_ENABLED = False    # SHORT (not applicable — grind is bullish setup)
GRIND_ACCUM_COOLDOWN_HOURS = 0.25      # per token+direction cooldown (15 min — designed to run when BTC flat, 2026-10-09)
GRIND_ACCUM_LOOKBACK = 180           # 1m candles to analyze (3 hours)
GRIND_ACCUM_MA_PERIOD = 180          # MA period (3 hours)
GRIND_ACCUM_ATR_PERIOD = 14          # ATR period
GRIND_ACCUM_ATR_PCT_MAX = 0.15       # max ATR% to qualify as compressed
GRIND_ACCUM_RANGE_PCT_MAX = 0.5      # max range% over lookback
GRIND_ACCUM_SLOPE_MIN = 0.001        # min upward slope (positive = grinding up)
GRIND_ACCUM_SLOPE_MAX = 0.02         # max slope (too steep = already pumped)
GRIND_ACCUM_VOL_RATIO_MAX = 0.8      # max recent/avg volume ratio (must be contracting)
GRIND_ACCUM_VOL_WINDOW = 20          # recent volume window (bars)
GRIND_ACCUM_VOL_AVG_WINDOW = 30      # average volume window (bars)
GRIND_ACCUM_PROXIMITY_PCT = 0.3      # max distance from MA180 as %
GRIND_ACCUM_CONF_BASE = 72           # base confidence
GRIND_ACCUM_CONF_FLOOR = 55          # min confidence
GRIND_ACCUM_CONF_CAP = 88            # max confidence (system ceiling)
GRIND_ACCUM_PRICE_AGE_MAX = 10       # max price staleness in minutes

# ── BTC Flash Crash Filter v2 (2026-08-22, overhaul 2026-08-24) ──────────────
# Multi-layer crash detection using leading indicators:
#   Layer 1: Dynamic price crash (ATR-scaled, not fixed %)
#   Layer 2: Volume spike detection (selling pressure before price breaks)
#   Layer 3: Multi-asset contagion (ETH/SOL leading BTC down)
#   Layer 4: Price acceleration (velocity increasing downward)
#   Layer 5: Position protection (ATR-aware MAE guard for existing LONGs)
# Module: btc_crash_filter.py
BTC_CRASH_BLOCK_ENABLED = True

# Layer 1: Dynamic price threshold (ATR-scaled)
BTC_CRASH_BLOCK_BASE_THRESHOLD = -1.5   # % — base threshold at baseline ATR
BTC_CRASH_BLOCK_BASELINE_ATR = 0.8      # % — ATR% at which base threshold applies
BTC_CRASH_BLOCK_MIN_THRESHOLD = -1.0    # % — tightest threshold (low vol, crashes hurt more)
BTC_CRASH_BLOCK_MAX_THRESHOLD = -2.5    # % — widest threshold (high vol, normal swings)


# Layer 2: Volume spike detection
BTC_CRASH_VOL_SPIKE_ENABLED = True
BTC_CRASH_VOL_SPIKE_THRESHOLD = 3.0     # x — current volume must be 3x+ of 20-bar average

# Layer 3: Multi-asset contagion
BTC_CRASH_CONTAGION_ENABLED = True
BTC_CRASH_CONTAGION_THRESHOLD = 0.30    # % — ETH must fall 0.30%+ more than BTC in 5m

# Layer 4: Acceleration detection
BTC_ACCEL_ENABLED = True
BTC_ACCEL_VEL_THRESHOLD = -0.15         # % — min velocity per 1m candle to trigger
BTC_ACCEL_WINDOW = 2                    # bars to compare acceleration (vel_now < vel_prev)
BTC_ACCEL_BLOCK_DURATION = 5            # minutes to block entries after trigger

# Layer 5: Position protection (ATR-aware MAE guard)
# NOTE: CL_MAE_GUARD_ENABLED is defined below with the legacy MAE guard constants.
# CL_MAE_GUARD_BASE_THRESHOLD scales with ATR (replaces fixed CL_MAE_GUARD_THRESHOLD).
CL_MAE_GUARD_BASE_THRESHOLD = 0.030     # 3.0% base — scales with ATR (widened from 2.0%)
                                         # UPDATED 2026-08-26 — atr-sl-widen backtest showed:
                                         # 1.5% = -$5.43/wk, 2.0% = -$2.82/wk, 3.0% = -$2.69/wk
                                         # Only catches true crashes (WLFI/MET/BIGTIME). Monitor 7d.
CL_MAE_GUARD_BTC_CRASH_MULTIPLIER = 0.6 # Tighten threshold by 40% when BTC is crashing (cut faster)

# Layer 6: Multi-Alt Divergence (cascade early warning)
# Detects alt-specific weakness before BTC cascades.
# When 3+ alts diverge >0.3% below BTC in 5 minutes, block new LONG entries.
# Backtested 7d: 10 triggers (1.43/day), net +$1.92 improvement.
MULTI_ALT_DIVERGENCE_ENABLED = True
MULTI_ALT_BTC_5M_THRESHOLD = -0.5     # % — BTC must be falling to activate check
MULTI_ALT_DIVERGENCE_THRESHOLD = -0.3  # % — alt must underperform BTC by this much
MULTI_ALT_MIN_WEAK_ALTS = 3           # number of weak alts to trigger signal
MULTI_ALT_BLOCK_DURATION_MIN = 10     # minutes to block LONG entries after trigger
MULTI_ALT_REFERENCE_ALTS = ['ETH', 'SOL', 'XRP', 'DOGE', 'AVAX', 'DOT', 'LINK', 'UNI']

# Layer 7: BTC 30m Momentum Filter (regime-transition-analysis-2026-08-24)
# Blocks entries when BTC 30m momentum is rising (SHORT) or falling (LONG).
# Catches V-reversals that TIDE (3h window) misses entirely.
# Would have prevented 3/6 losing SHORT entries in Aug 24 incident.
BTC_MOMENTUM_FILTER_ENABLED = True
BTC_MOMENTUM_WINDOW = 30                    # minutes — momentum lookback
BTC_MOMENTUM_RISING_THRESHOLD = 0.12        # % — block SHORT if BTC 30m momentum > this (tightened from 0.15 per crash-protection plan)
BTC_MOMENTUM_FALLING_THRESHOLD = -0.30      # % — block LONG if BTC 30m momentum < this (widened from -0.12, 2026-10-07 — -0.15% isn't a crash)
BTC_MOMENTUM_BLOCK_DURATION_MIN = 10        # minutes to block entries after trigger

# ── BTC Level Filter (Layer 8) ───────────────────────────────────────────────
# Block entries when BTC is at session extremes (mean reversion risk).
# Prevents SHORT entries at session lows (bounce risk) and LONG at highs (pullback risk).
# Would have prevented all 6 losing SHORT entries in Aug 24 incident (-$34.78 saved).
BTC_LEVEL_FILTER_ENABLED = True
BTC_LEVEL_LOOKBACK_MIN = 60            # minutes — how far back to find session high/low
BTC_LEVEL_BLOCK_DURATION_MIN = 10      # minutes to block entries after trigger
BTC_LEVEL_MIN_RANGE_PCT = 0.3          # % — skip filter if session range < this (too small for levels)
BTC_LEVEL_BOTTOM_BLOCK_PCT = 0.30      # relative position (0-1) — block SHORT in bottom 30% of range
BTC_LEVEL_TOP_BLOCK_PCT = 0.70         # relative position (0-1) — block LONG in top 30% of range

# ── Volatility Floor Filter ───────────────────────────────────────────────────
# Block low-volatility entries — no energy = no trade.
# Backtested 14d: SHORT vol<0.30% → blocks 78T (41% WR), keeps 47T (74% WR), net +$1.79.
VOL_FLOOR_ENABLED = True
VOL_FLOOR_THRESHOLD = 0.15             # CEO 2026-08-16 — STARVATION FIX: 0.30% killed every signal in NEUTRAL regime (102/104 tokens, low vol). 0.15% keeps safety net but unblocks signal flow. Monitor: daily trades (must ↑ from 0), vol-floor blocks (should ↓).

# ── Confidence Filter ────────────────────────────────────────────────────────
# Block trades with confidence >= threshold. 90+ trades are the worst performers
# (48.7% WR, -$1.45 PnL over 7d). The signal fires on extended moves — by the
# time confidence reaches 90+, the easy move is done and you're buying the top.
# Plan: conf-filter-plan.md (2026-08-19)
CONF_FILTER_ENABLED = True
CONF_FILTER_MAX = 95                    # block if confidence >= this value (lowered 92→95 2026-10-09 — 92-94 bucket profitable: 32T 71.9%WR +$1.35. 95+ still losing: 515T 50.1%WR -$2.52. Allow profitable 92-94 band.)
CONF_FILTER_MIN = 70                    # FIX 2026-09-30: lowered 90→70. CONF_FILTER_MIN=90 blocked ALL signals (67/hour, 0 passed). 89.8 bucket only had 11T — not enough data to justify blocking everything below 90. 70 is natural floor for our signals.

# ── Continuum Oscillator Multipliers (SHADOW MODE) ──────────────────────────
# btc_score zones: LOW (<30), MID (30-70), HIGH (>70)
# wave_phase: falling, accelerating, bottoming, decelerating, neutral
# NOTE: btc_score data only available since Sep 12 (~10 days, 282 trades)
# Coverage: 8.5% of all trades — matrix affects <9% of total
# Shadow mode: log what WOULD have been applied, don't affect scores
OSCILLATOR_MULT_ENABLED = True   # ENABLED 2026-10-01 — shadow validated: 1035 joined trades, penalized zones -$8.61/33.3%WR, boosted +$9.87/50.9%WR
OSCILLATOR_SHADOW_LOG = '/root/.hermes/data/oscillator_shadow.json'
OSCILLATOR_MULTS = {
    ('LOW', 'falling'): 0.6,       # 35T, 22.9%WR, -$3.16 — KILLER ZONE
    ('LOW', 'accelerating'): 0.9,  # 81T, 42.0%WR, -$0.94 — WAS 1.1 (old 36T sample profitable). Zone flipped — stop boosting losers (45d join 2026-10-02)
    ('LOW', 'bottoming'): 1.3,     # 17T, 70.6%WR, +$1.11 — profitable
    ('LOW', 'decelerating'): 0.95, # 13T, 46.2%WR, -$0.10 — near breakeven
    ('MID', 'falling'): 0.7,       # 62T, 40.3%WR, -$1.25 — WAS 1.0 (old 36T sample profitable). Losing zone, penalize (45d join 2026-10-02)
    ('MID', 'accelerating'): 1.1,  # 54T, 55.6%WR, +$2.49 — BEST ZONE
    ('MID', 'bottoming'): 0.8,     # 9T, 66.7%WR, -$0.29 — losing
    ('MID', 'decelerating'): 0.95, # 7T, avg PnL% negative, barely +$0.27
    ('HIGH', 'falling'): 0.8,      # 43T, 48.8%WR, -$0.01 — near breakeven
    ('HIGH', 'accelerating'): 1.2, # 34T, 61.8%WR, +$1.30 — 2ND BEST
    ('HIGH', 'bottoming'): 1.3,    # 9T, 77.8%WR, +$0.82 — small sample
    ('HIGH', 'decelerating'): 1.1, # 5T, 60%WR, +$0.20 — small sample
}

# ── Time-of-Day Block ────────────────────────────────────────────────────────
# Penalty during 01:00-09:00 UTC (Asian session close, low-liquidity pre-market).
# Extended 3→1 (2026-09-20) — hours 1-2 bleed $1.62/7d (pump-chain+ LONG 0%WR).
# Extended from 05:00-07:00 to 03:00-07:00 (2026-09-12) — 30d: Hour 3 is -$1.77 (3rd worst).
# Changed from hard block to 0.7x penalty (2026-08-22) — hard block was too aggressive.
TIME_BLOCK_ENABLED = False              # DISABLED 2026-09-30 — T: "pumps and dumps happen at all times, we need to dial in entry conditions"
TIME_BLOCK_START = 0                    # UTC hour (inclusive) — kept for reference
TIME_BLOCK_END = 9                      # UTC hour (exclusive) — kept for reference
TIME_BLOCK_PENALTY = 0.7                # Score multiplier during dead zone — disabled

# ── pump-chain+ Entry Quality (replaced dead hours) ─────────────────────────
# T philosophy: "Every pump is a LONG opportunity. Every dump is a SHORT opportunity."
# Fix entry conditions, not the clock.
PUMP_CHAIN_LONG_DEAD_HOURS = []         # DISABLED 2026-09-30 — use entry quality filters instead
PUMP_CHAIN_LONG_MAX_ENTRY_GAP = 1.5  # 14d: gap>1.5% = 6T 33.3%WR -$0.43. Blocks chasing entries.
PUMP_CHAIN_LONG_RSI_MAX = 70          # brain_auditor 2026-10-13: lowered 75→70 — 70-75 band is dead zone, not keep-open. meta_rsi fine bands: 14d 70-75=10T 30%WR -$0.36, 30d 70-75=16T 31.3%WR -$0.01 (WR ~31% both windows = no edge). 65-70 stays open: 14d 7T 71.4% +$0.15, 30d 13T 61.5% +$0.47. Confounder clean: EXTREME-only RSI<70=59.1% +$2.20 vs RSI 70+=30% -$0.53 (same regime). Impact 7d: blocks 12T -$0.76 losers, 3 winners +$0.28 (17.6% < 20% threshold), net +$0.48. Bull override to 85 preserved (score>80 STRONG_POS). Code comment at signal_compactor:3224 already flagged "RSI>=70 = 17T 23.5%WR dead zone".
PUMP_CHAIN_LONG_RSI_MIN = 35          # 14d: RSI<35 = 8T 0%WR -$0.67 (ALL losers). Oversold LONG = catching falling knife.
PUMP_CHAIN_LONG_DEAD_GAP_MAX = -0.3   # brain_auditor 2026-10-17: falling-knife LONG block. gap_at_entry < -0.3% (price already below EMA) = not a pump, a dump. 30d: 25T 32%WR -$0.70 (17L -$2.27 / 8W +$1.57); 14d OOS: 11T 27.3%WR -$0.43 (same direction). Kept: gap>=-0.3 30d +$1.05, incl gap>=0.8 44T +$3.12 best band. Blocks 8/46 winners (17.4% < 20% threshold), net +$0.70/30d. Mirror of PUMP_CHAIN_SHORT_DEAD_GAP (chase-down for SHORT = bounce magnet; this is chase-down for LONG = falling knife).
PUMP_CHAIN_LONG_DEAD_GAP_BLOCK_ENABLED = True  # Revert: set False. Exec-time in decider_run.py.

# pump-chain- SHORT entry quality (replaced dead hours)
PUMP_CHAIN_SHORT_DEAD_HOURS = []      # DISABLED 2026-09-30 — use entry quality filters instead
PUMP_CHAIN_SHORT_RSI_MIN = 45        # CEO/T 2026-10-06: raised 40→45, align SHORT_RSI_FLOOR. 30d EXTREME pump-chain- meta-RSI: 40-45=15T -$0.35 53.3%WR (neg PnL); 45-50=7T +$0.13 57.1%; 55-65=7T +$0.76 71.4% (best). Old "40-45=75%WR" was stale 14d. Blocks confirmed 40-45 bleed, keeps 45+ edge. NOTE 2026-10-16: watchdog suggested 45→50 — REJECTED. 14d 45-50 band = +$0.71 best PnL cell; 50-55 = 0%WR -$0.46. Raising min would kill the profit band.
PUMP_CHAIN_SHORT_DEAD_GAP_MIN = -0.5 # brain_auditor 2026-10-16: death-gap band. gap_at_entry (price vs EMA) -0.5..0.2 = pump already faded, shorting aftermath = bounce magnet. 30d: band 27T 22.2%WR -$1.50 (atr_sl 11, hard_max_loss 6, hard_sl 4). Kept cohorts: gap>=0.2 31T 45.2% +$0.92; gap<-0.5 55T 43.6% -$0.39. Would block 6 winners (+$0.58), 21 losers (-$2.08), net +$1.50/30d. 14d: band 5T 0%WR -$0.50 (same direction).
PUMP_CHAIN_SHORT_DEAD_GAP_MAX = 0.2
PUMP_CHAIN_SHORT_DEAD_GAP_BLOCK_ENABLED = True  # Revert: set False. Exec-time in decider_run.py (mirror of PUMP_CHAIN_LONG_MAX_ENTRY_GAP).

# ── exec-time GAP-FLOOR (MoE panel #3) ──────────────────────────────────────
# CEO 2026-12-25: trades since 2026-11-19 with |gap_at_entry| < 1.0% at exec =
# 375T net-of-fee -$9.79 of the total -$11.50 bleed (MoE panel #3 evidence).
# Exec-time in decider_run.py (beside PUMP-CHAIN-GAP-BLOCK hooks). Shadow first:
# logs would-block counterfactuals to gap_floor_shadow.jsonl; ENFORCE must stay
# False until soak review — flipping it ON is a CEO call (BUG-068 inversion class).
EXEC_GAP_FLOOR_MIN_PCT = 1.0        # CEO 2026-12-25: block |gap_at_entry| < 1.0% at exec (MoE panel #3, -$9.79/375T)
EXEC_GAP_FLOOR_SHADOW = True        # log would-block counterfactual to gap_floor_shadow.jsonl
EXEC_GAP_FLOOR_ENFORCE = False      # MUST stay False — shadow only (BUG-068 gate-inversion class)

# ── SHORT Continuum Phase Filter ─────────────────────────────────────────────
# plans/continuum-filter-analysis.md 2026-10-01 — 338T/14d
# SHORT by continuum state: extreme bearish (score<5, z=STRONG_NEG) 27T 48.1% (best);
# neutral (score 10-30, z=NEUTRAL) 22T 40.9% -$0.61 (worst); other 88T 38.6% -$3.91.
# Block SHORT when score>10 AND z!=STRONG_NEG — only allow SHORT in extreme bearish / low score.
SHORT_CONTINUUM_FILTER_ENABLED = True  # plan recommendation 2026-10-01
SHORT_CONTINUUM_SCORE_MAX = 60         # CEO 2026-10-06: raised 40→60 — every dump is a SHORT opportunity. Allows SHORTs in neutral zones.
SHORT_CONTINUUM_ALLOW_Z = ('STRONG_NEG',)  # zscore_tier values that permit SHORT regardless of score
SHORT_CONTINUUM_TOKEN_Z_ENABLED = False  # DISABLED 2026-10-01 — avg_z has no live writer, reads 4-month-old stale data (bug_hunter HIGH)
# short-drought-dump-day-2026-10-05 Fix 2: only BLOCK when score has been >SCORE_MAX
# for this many consecutive minutes. Brief bounces (score 61 for 2min) do not close
# the SHORT window. Fail-open: insufficient history → shorts pass.
SHORT_CONTINUUM_HYSTERESIS_MIN = 30    # minutes of sustained score>MAX before filter blocks

# pullback-entry- SHORT entry quality (replaced dead hours)
PULLBACK_ENTRY_SHORT_DEAD_HOURS = []  # DISABLED 2026-09-30 — use entry quality filters instead
PULLBACK_ENTRY_SHORT_NORMAL_BLOCK = True  # 14d NORMAL: 8T 12.5%WR -$1.13 (worst regime). EXTREME: 53.8%WR. Signal only works in volatile markets.

# ── Per-Token WR Filter ──────────────────────────────────────────────────────
# Block tokens with WR below this threshold AND >= MIN_SAMPLE trades.
# Used by signal_compactor (HOTSET-FILTER) and decider_run (direction WR).
# Lower = more permissive (more trades, but more losers).
TOKEN_WR_THRESHOLD = 30               # min WR% to allow (LOWERED from 40 — reduce trade starvation, 2026-08-02)
TOKEN_WR_MIN_SAMPLE = 10              # min trades before filter applies (was 5, raised 2026-08-03 — 5 trades is statistically meaningless)

# ── Wrong-Side Learning Gate ─────────────────────────────────────────────────
# Penalty and skip threshold for tokens with wrong-side entry history.
# Softened 2026-08-03: was -15 penalty / 55 skip threshold — too aggressive,
# blocking ~80% of hot-set candidates. Now -10 / 50 (matches MIN_EXEC_CONFIDENCE).
WRONG_SIDE_PENALTY = 10               # confidence penalty when wrong-side detected
WRONG_SIDE_SKIP_THRESHOLD = 50        # skip if adjusted conf below this (= MIN_EXEC_CONFIDENCE)

# ── Similar Setup Lookup (Historical Trade Recall) ───────────────────────────
# Queries PostgreSQL for past trades with same signal+direction+market conditions.
# WR < hard_block → SKIP, WR 30-49% → confidence penalty (advisory).
SIMILAR_SETUP_LOOKUP_ENABLED = True
SIMILAR_SETUP_MIN_SAMPLE = 3          # need >= 3 similar trades to act
SIMILAR_SETUP_HARD_BLOCK_WR = 30      # <30% WR with >=5 similar → hard SKIP
SIMILAR_SETUP_HARD_BLOCK_MIN_N = 5    # minimum n for hard block
SIMILAR_SETUP_PENALTY_40 = 20         # WR 40-49% → -20 confidence (was -10, too lenient for losing setups)
SIMILAR_SETUP_PENALTY_30 = 25         # WR 30-39% → -25 confidence (was -15, low WR needs stronger suppression)
SIMILAR_SETUP_RSI_BAND = 15           # RSI ± this for "similar"
SIMILAR_SETUP_CACHE_TTL = 300         # 5 min cache per token+source+direction+tier

# ── Hard vs Soft Guardrails ──────────────────────────────────────────────────
# Rule-based gate = hard block (SKIP = real skip, trade blocked)
# LLM gate = soft advisory (WARN = confidence penalty, not block)
LLM_CONFIDENCE_PENALTY = 15           # penalty applied when LLM returns WARN

# ── Hebbian WR Estimate ──────────────────────────────────────────────────────
# Uses brain.db (token ↔ signal) Hebbian weight to estimate historical WR.
# Soft advisory: adjusts confidence, never blocks. Pass on low data.
HEBBIAN_BOOST_WR = 0.60               # est WR >= 60% with n>=3 → +5 confidence
HEBBIAN_BOOST_AMOUNT = 5              # confidence bonus when boost triggers
HEBBIAN_BOOST_MIN_N = 3               # minimum co-occurrences to trust boost
HEBBIAN_PENALTY_WR = 0.30             # est WR <= 30% with n>=5 → -10 confidence
HEBBIAN_PENALTY_AMOUNT = 10           # confidence penalty when penalty triggers
HEBBIAN_PENALTY_MIN_N = 5             # minimum co-occurrences to trust penalty
HEBBIAN_CACHE_TTL = 600               # 10 min — Hebbian changes only on close

# ── Phase 3a: Token Sentiment ────────────────────────────────────────────────
TOKEN_SENTIMENT_ENABLED = True         # enabled 2026-08-02 — 10.2% of historical trades on chronic loser tokens (BSV, STBL, etc.)
TOKEN_SENTIMENT_K = 20                 # top-K recall concepts to evaluate
TOKEN_SENTIMENT_SKIP_THRESHOLD = -0.7  # sentiment <= this → SKIP (chronic loser)
TOKEN_SENTIMENT_HARD_SKIP_THRESHOLD = -0.85  # sentiment <= this → hard skip (very strong negative)
TOKEN_SENTIMENT_BOOST_THRESHOLD = 0.7  # sentiment >= this → +3 confidence boost
TOKEN_SENTIMENT_BOOST_AMOUNT = 3       # confidence boost on positive sentiment

# ── Wrong-side stall detection ────────────────────────────────────────────────
WRONG_SIDE_AVG_PCT_THRESH = 1.0   # wrong-side trigger: avg counter move >= 1.5%

# ── Pause switches ─────────────────────────────────────────────────────────────
# Flip to True to disable without restarting anything. Flip back to False to re-enable.
MACD_EXIT_PAUSED = True   # Disable macd_rules.py exit signals (ATR TP/SL handles closes)
REGIME_BULL_FLIP_ENABLED = False  # Disable regime_bull_flip exit (fires too often on short timeframe)

# ── HH_HL Signal v2 (Structure Sniper) ─────────────────────────────────────────
# hh_hl.py — Multi-confluence market structure signal (5m OHLCV + 1H trend)
# Fires ONLY when 7+ confluence factors align. Quality over quantity.
# Uses 5m OHLCV candles for proper swing detection (real H/L data, not close-only).
# Structure: HH/HL = uptrend (LONG), LH/LL = downtrend (SHORT).
#
# Confluence gates:
#   1. Structure clarity — clear 4+ swing pattern (H-L-H-L or L-H-L-H)
#   2. Higher TF trend — 1H EMA20 vs EMA50 alignment
#   3. Volume confirmation — breakout candle > avg_vol_mult × 20-period average
#   4. Momentum — RSI in favorable zone (not overbought for LONG, not oversold for SHORT)
#   5. EMA alignment — price vs 5m EMA20 + EMA20 vs EMA50
#   6. Volatility — ATR% between vol_floor_pct and vol_cap_pct (not dead, not extreme)
#   7. Freshness — breakout within max_bars_since bars on 5m
#
# Data sources:
#   Primary: candles_5m (OHLCV, proper H/L for swing detection)
#   Higher TF: candles_1h (EMA20/50 trend confirmation)
#   Fallback: price_history (close-only, lower quality)

# ── Structure Detection ────────────────────────────────────────────────────────
HH_HL_LOOKBACK          = 200   # 5m candles for swing detection (~16.7 hours)
HH_HL_SWING_WINDOW      = 5     # half-width for swing high/low detection on 5m
HH_HL_MIN_SEP           = 4     # minimum candle separation between consecutive swings
HH_HL_MIN_SWINGS        = 4     # minimum swing points for valid structure (H-L-H-L)
HH_HL_BREAKOUT_THRESHOLD = 0.002  # price must exceed prior swing by 0.2% (0.002 fraction)

# ── Entry Filters ──────────────────────────────────────────────────────────────
HH_HL_MAX_BARS_SINCE    = 10    # breakout must be within last N bars on 5m (50 min)
HH_HL_SL_ATR_MULT       = 1.5   # SL = entry +/- SL_ATR_MULT * ATR
HH_HL_TP_ATR_MULT       = 3.0   # TP = entry + TP_ATR_MULT * ATR
HH_HL_COOLDOWN_HOURS    = 3     # per-token+direction cooldown
HH_HL_SHORT_RANGE_TOP_ATR = 0.5 # SHORT blocked if price > 20-bar high - ATR * this
HH_HL_LONG_RANGE_BOTTOM_ATR = 0.5  # LONG blocked if price < 20-bar low + ATR * this

# ── Confluence Gate: Volume ────────────────────────────────────────────────────
HH_HL_AVG_VOL_MULT      = 1.5   # breakout candle volume must be > avg * this
HH_HL_VOL_LOOKBACK      = 20    # period for average volume calculation

# ── Confluence Gate: RSI ───────────────────────────────────────────────────────
HH_HL_RSI_PERIOD        = 14
HH_HL_RSI_LONG_MIN      = 40    # LONG RSI must be >= this (not oversold against trend)
HH_HL_RSI_LONG_MAX      = 68    # LONG RSI must be <= this (not overbought at top)
HH_HL_RSI_SHORT_MIN     = 32    # SHORT RSI must be >= this (not oversold at bottom)
HH_HL_RSI_SHORT_MAX     = 60    # SHORT RSI must be <= this (not overbought against trend)

# ── Confluence Gate: EMA ───────────────────────────────────────────────────────
HH_HL_EMA_FAST          = 20    # fast EMA on 5m
HH_HL_EMA_SLOW          = 50    # slow EMA on 5m (trend direction)
HH_HL_HTF_EMA_FAST      = 20    # fast EMA on 1H (higher timeframe)
HH_HL_HTF_EMA_SLOW      = 50    # slow EMA on 1H (higher timeframe trend)

# ── Confluence Gate: Volatility ────────────────────────────────────────────────
HH_HL_VOL_FLOOR_PCT     = 0.3   # minimum ATR% — skip dead tokens
HH_HL_VOL_CAP_PCT       = 1.5   # maximum ATR% — skip panic/extreme tokens

# ── Data Staleness ─────────────────────────────────────────────────────────────
HH_HL_STALE_5M_SEC      = 900   # 5m candles max age (15 min — current candle not yet closed)
HH_HL_STALE_1H_SEC      = 5400  # 1h candles max age (90 min = 1.5 candles)

# ── Structural Minimums ────────────────────────────────────────────────────────
HH_HL_MIN_CANDLES_5M    = 60    # minimum 5m candles for valid analysis
HH_HL_MIN_CANDLES_1H    = 50    # minimum 1H candles for EMA calculation
HH_HL_STRUCT_MIN_SWINGS = 6     # deep structure bonus threshold (6+ swings)
HH_HL_MAX_EXTENSION_ATR = 3.0   # max breakout extension as ATR multiple (late entry filter)
HH_HL_HTF_STRONG_SPREAD = 0.3   # 1H EMA spread% for "strong disagreement" block
HH_HL_HTF_BONUS_SPREAD  = 0.2   # 1H EMA spread% for bonus
HH_HL_RSI_SWEET_LONG_LOW  = 50  # LONG RSI sweet spot lower bound
HH_HL_RSI_SWEET_LONG_HIGH = 60  # LONG RSI sweet spot upper bound
HH_HL_RSI_SWEET_SHORT_LOW  = 40 # SHORT RSI sweet spot lower bound
HH_HL_RSI_SWEET_SHORT_HIGH = 50 # SHORT RSI sweet spot upper bound
HH_HL_VOL_STRONG_MULT   = 2.0   # volume ratio for "strong volume" bonus
HH_HL_BACKUP_ATR_PCT    = 0.01  # fallback ATR as % of price when ATR calc fails

# ── Confidence Scoring ─────────────────────────────────────────────────────────
HH_HL_CONF_BASE         = 75    # base confidence (all gates pass = minimum score)
HH_HL_CONF_FLOOR        = 50    # min confidence to emit signal
HH_HL_CONF_CAP          = 88    # system ceiling
HH_HL_CONF_STRUCT_BONUS = 5     # bonus: deep structure (6+ swings vs minimum 4)
HH_HL_CONF_VOLUME_BONUS = 4     # bonus: strong volume confirmation (>2x avg)
HH_HL_CONF_HTF_BONUS    = 3     # bonus: 1H trend strongly aligned (EMA spread > 0.2%)
HH_HL_CONF_MOMENTUM_BONUS = 3   # bonus: RSI in sweet spot (50-60 for LONG, 40-50 for SHORT)

# ── Pullback Entry Mode ────────────────────────────────────────────────────────
# Instead of entering on breakout (at the peak), wait for pullback to HL/LH level.
# LONG: HH/HL structure → wait for price to dip to the last higher low → enter
# SHORT: LH/LL structure → wait for price to rally to the last lower high → enter
HH_HL_PB_ENABLED         = True    # master switch for pullback mode
HH_HL_PB_PROXIMITY_ATR   = 0.8    # price must be within this many ATRs of the HL/LH level
HH_HL_PB_RSI_LONG_MIN    = 30     # pullback LONG RSI floor (can be oversold during pullback)
HH_HL_PB_RSI_LONG_MAX    = 55     # pullback LONG RSI ceiling (not yet recovered)
HH_HL_PB_RSI_SHORT_MIN   = 45     # pullback SHORT RSI floor (not yet recovered)
HH_HL_PB_RSI_SHORT_MAX   = 70     # pullback SHORT RSI ceiling (can be overbought during pullback)
HH_HL_PB_BOUNCE_BODY_PCT = 0.3    # bounce candle body must be > this % of range (buying pressure)
HH_HL_PB_MAX_PULLBACK_PCT = 0.618 # max Fibonacci retracement from swing high to swing low (for LONG)
HH_HL_PB_STRUCT_LOOKBACK  = 3     # how many recent swings to check for HH/HL confirmation
HH_HL_PB_BOUNCE_LOOKBACK  = 3     # check last N candles for bounce confirmation
HH_HL_PB_EMA_RELAXED     = True   # allow price below EMA20 during pullback (uptrend intact)
HH_HL_PB_CONF_BONUS      = 5     # extra confidence for pullback entry (better R:R than breakout)

# ── CHoCH (Change of Character) — kept from v1, separate variant ───────────────
HH_HL_CHOCH_BASE_CONFIDENCE = 70
HH_HL_CHOCH_STRUCT_BONUS_MAX = 10
HH_HL_CHOCH_RECENCY_BONUS_MAX = 6
HH_HL_CHOCH_MAX_BARS_SINCE   = 15

# ── Profit Monster ─────────────────────────────────────────────────────────────
# profit_monster.py — closes medium-profit positions (2-5%) at random intervals.
# Never touches losing positions.
# ── Profit Monster — Two-Tier Take-Profit ──────────────────────────────────────
# Tier 1: Quick scalp — lower profit, fires frequently
PM_TIER1_MIN_PCT    = 0.65   # min profit % to close — raised from 0.5% to let PM_TRAIL (0.40%) activate first
PM_TIER1_MAX_PCT    = 2.0    # max profit % to close
PM_TIER1_MAX_CLOSE  = 2      # max positions to close per wake
PM_TIER1_SKIP_TOP_PCT = 20   # skip top 20% most profitable — let best runners go
PM_TIER1_FIRE_WINDOWS = {"A": (1, 3), "B": (3, 6)}   # minutes between fires

# Tier 2: Runner — higher profit, fires less frequently
PM_TIER2_MIN_PCT    = 2.0    # min profit % to close
PM_TIER2_MAX_PCT    = 5.0    # max profit % to close
PM_TIER2_MAX_CLOSE  = 1      # max positions to close per wake
PM_TIER2_SKIP_TOP_PCT = 0   # don't touch top 20% — let best runners go
PM_TIER2_FIRE_WINDOWS = {"A": (5, 10), "B": (10, 20)}  # minutes between fires

# Tier T: Trailing profit — marks trades in profit, trails peak, exits on weakness
PM_TRAIL_ENABLED     = True   # act 0.40%, dist 0.20%. Floor = +0.20%. DO NOT WIDEN — ATR SL beats wider trails.
# ⚠️ DO NOT CHANGE THESE — CEO keeps widening, ATR SL always catches exits first.
# ATR SL trails at ~0.15% from peak. Trail MUST be tighter (0.20%) to exit before ATR SL.
# Widening trail = ATR SL wins the race = trail never fires = system broken.
PM_TRAIL_ACTIVATE_PCT = 0.004  # 0.40% — activate sooner so trail catches profit before ATR SL
PM_TRAIL_DISTANCE_PCT = 0.002  # 0.20% — tight trail, exits before ATR SL (which trails at ~0.15%)
# Breakeven lock for CEO trades (ai-trader-manual/pending/auto) — CEO-approved
# 2026-10-23 after the two max-hold exits (#16353 -1.53%, #16358 -1.03%).
# At +0.10% favorable the SL moves to ENTRY (ratchet-only, CAS), then the
# 0.40/0.20 trail takes over from +0.40% as before (values above UNTOUCHED).
# 3-trade backtest: net +4.65% vs +2.09% current — tight-trailing instead
# (+0.33%) was rejected: it amputates the runner (+4.65→+1.80).
PM_BREAKEVEN_LOCK_PCT = 0.001  # 0.10% — SL→entry for CEO trades (manual_exit_manager only)
# Trail-arm timeout (bb-squeeze LONG stall pre-emption) — brain_auditor 2026-10-12.
# Verdict PASS: plans/2026-10-12_bb-squeeze-trail-arm-timeout-verdict.md — 30d counterfactual +$1.48
# (20/21 >=60m never-armed stalls pre-empted; $1.75 saved on losers / $0.24 forgone winners).
# ENABLED 2026-10-12 brain_auditor: independent audit PASSED (captain-run).
# PG cohort exact-match (<60m 51T 72.5% +$1.17 / >=60m 21T 28.6% −$1.42) + 7/7 candle
# spot-check at T+60m (incl SEI 15870 u60=+0.99% PASS-through winner; 6/7 stalls <0.40%).
# CANDLE-LEVEL AS-CODED OOS 2026-10-17 (analysis/trail_arm_candle_oos_2026-10-17.py):
# CONFIRMED +$1.02/30d, fk 11.1% of winners (20 fires). brain/verdicts/2026-10-17_trail-arm-candle-oos.md.
# Revert: set False (one line).
BB_SQUEEZE_TRAIL_ARM_TIMEOUT_ENABLED = True
BB_SQUEEZE_TRAIL_ARM_TIMEOUT_MIN = 60  # minutes hold before stall check; fires when live_pnl < PM_TRAIL_ACTIVATE_PCT
# Trail-arm timeout vehicle extended to pump-chain+ LONG (brain_auditor 2026-10-12 15:40Z).
# Same mechanic as bb-squeeze: LONG hold >=MIN that never arms PM_TRAIL is a stall, not a grind.
# PG 30d trades-level counterfactual: pump-chain+ LONG >=45m never-armed = 13T 0%WR -$1.75.
# ⚠️ CANDLE-LEVEL AS-CODED OOS 2026-10-17: NET ≈ −$0.13/30d (saves $3.18 ≈ costs $3.31),
# fk 36.8% of cohort winners. Prior "structurally immune via live_pnl < arm guard" claim
# was selection-on-outcome: FOGO/AVAX/ADA/JUP all <0.40% at T=45m yet ended +4-6% unleveraged
# (slow grinders that spike AFTER the check). Mechanism is a wash, not a $1.75 edge — kept
# live (net≈0, saves fund costs; churn risk > edge). brain/verdicts/2026-10-17_trail-arm-candle-oos.md.
# Revert: set False (one line). Monitor: trail_arm_timeout exits on pump-chain cohort.
PUMP_CHAIN_TRAIL_ARM_TIMEOUT_ENABLED = True
PUMP_CHAIN_TRAIL_ARM_TIMEOUT_MIN = 45  # pump-chain grinds shorter than bb-squeeze before spike
# Trail-arm-timeout SHADOW — bb-bounce + ai-trader+ LONG (brain_auditor 2026-10-16 22:30Z / 2026-10-17 00:40Z).
# Zero behavior — logs would-fires only. ai-trader+ added: 7d 12T SL exits -$0.92, long-hold losers INJ 65m/ME 94m catchable;
# armed winners (KAS 80m, NEAR 58m, CRV 47m) structurally immune via live_pnl < arm guard.
# bb-bounce: chop 10T -$0.79 vs trail 10T +$0.38. Losers past T=55m: RUNE 80m HML, BABY 102m/ETC 131m/GMX 145m atr_sl.
# Winners past T=55m: MNT 424m/+3.57%, BIGTIME 84m/+1.61%, POL 80m/+2.22% (all trail — likely armed; shadow confirms).
# T=55m sits between HML cluster (18-54m, already dead before check) and atr_sl cluster (102-145m, catchable).
# ⚠️ CANDLE-LEVEL AS-CODED OOS 2026-10-17 — BB-BOUNCE FLIP PATH FAILS: net +$0.31/30d but
# fk 41.9% of cohort winners (33 fires, 18 FK) — way over the 20% bar. Bounce winners run
# late (flat at 55m then trail). DO NOT flip T=55 without redesign clearing the fk bar.
# ai-trader: only 3 fires/30d (+$0.26, 0 fk) — insufficient engagement, keep shadow.
# Flip live only with CEO GO + 14d shadow data + candle OOS re-run (HR-kill guard mandatory).
# ── VARIANT-C CANDLE OOS 2026-10-24 (analysis/tat_variant_c_candle_oos_2026-10-24.py,
# --selfcheck PASS) — the mandated re-run on the REDESIGN (fire only when live_pnl < 0):
#   30d, scope bb-bounce + ai-trader+ LONG (manual/pending excluded): 21 fires,
#   net +$0.71/30d (bb-bounce +0.41 / ai-trader+ +0.30), saves +1.02, costs -0.31,
#   fk 5/57 = 8.8% of cohort winners (BAR MET, was 41.9% for BASE),
#   split-halves same sign: early +$0.01 / late +$0.70.
#   TRANSPARENT CAVEAT: fk/fires = 5/21 = 23.8% (bb-bounce alone 27.8%) — over 20% if the
#   bar is read as share-of-cuts instead of share-of-cohort-winners (the units file uses
#   cohort-winners; #66 wrote the bar as "fk<20%" without a denominator). fk/cohorts is
#   the denominator hermes_constants.py:1723 itself quotes.
#   CARRIED RISK: the 5 false-kills are late runners (MNT 424m/498m, HYPE 190m, HYPER 107m)
#   — the exact "bounce winners run late" class the Oct-17 verdict named. Net cost -0.31.
#   CEO: VETO = set BB_BOUNCE_TRAIL_ARM_TIMEOUT_ENABLED False (one flag, zero code).
BB_BOUNCE_TRAIL_ARM_TIMEOUT_ENABLED = True  # variant-C enforcement (age>=55m AND live_pnl<0). Revert: set False.
BB_BOUNCE_TRAIL_ARM_TIMEOUT_SHADOW = True  # Revert: set False.
BB_BOUNCE_TRAIL_ARM_TIMEOUT_MIN = 55
# TAT SHADOW — jup_yolo + volume-buildup- (brain_auditor #214 2026-11-01).
# Coverage gap: these two families own ~50% of the 7d never-armed bleed
# (jup_yolo 24T -$2.23 avg_hold 110m / vb- 17T -$2.05 avg_hold 63m, 0 TAT exits)
# with ZERO trail-arm-timeout coverage (only bb-squeeze/pump-chain/bb-bounce have it).
# 45m catches 20 vb- never-armed losers -$2.66; 90m for jup (armed avg hold 59m,
# 45m would fire on many eventual winners — 90m sits between arm-avg and the
# 99-237m loser cluster). Shadow only — logs would-fires for candle OOS before
# any enforce (pump-chain TAT OOS lesson: trades-level overstates, fk was 36.8%).
# Revert: set both False.
JUP_TRAIL_ARM_TIMEOUT_SHADOW = True   # Revert: set False.
JUP_TRAIL_ARM_TIMEOUT_MIN = 90        # jup armed winners avg hold 59m; losers bleed to 237m
VB_TRAIL_ARM_TIMEOUT_SHADOW = True    # Revert: set False.
VB_TRAIL_ARM_TIMEOUT_MIN = 45         # vb- armed winners avg hold 34m; catches DOT 152m/IO 141m/KAS 128m
# MFE-CUT SHADOW — cut-if-stall progressive exit (brain_auditor 2026-10-17).
# ⚠️ CANDLE-LEVEL OOS VERDICT 2026-10-17 ~11:00 UTC: FLIP PATH BLOCKED.
# Prior trades-level counterfactual (54T avoid -$7.46, fk 3T) was selection-on-outcome:
# conditioned on FINAL MFE<0.20 — by definition excludes winners that armed later.
# Shadow fires on live_pnl at T (different metric). 30d candle OOS (785T, 1m data):
#   live_pnl-based as coded: T=45/0.20 fires 517, false-kills 145 winners (40.2% of
#   all 30d winners), net COST ~$9.90/30d. Every (T 15-60, MFE 0.15-0.40) grid cell
#   net-negative or >=10% fk. MFE-so-far variant (peak-since-entry): also all NO.
#   Per-signal: no family passes (fk<20% AND benefit>$0 AND n>=20).
# Signal-scoped trail-arm-timeout (pump-chain, bb-squeeze pattern) remains the
# proven mechanism — universal time+unrealized-pnl cut does not work on crypto paths.
# Shadow stays zero-behavior (logs would-fires only) for data collection.
# DO NOT flip live. Redesign required: signal-family-scoped timeouts, not universal cut.
MFE_CUT_SHADOW_ENABLED = False  # KILLED 2026-11-14 brain_auditor #259 (default fired #258): candle OOS net-cost ~$9.90/30d, UGB-PT enforced live, no remaining consumer. Revert: set True.
MFE_CUT_SHADOW_MIN = 45        # minutes hold before stall check
MFE_CUT_SHADOW_MFE_MAX = 0.20  # live_pnl % below this at T => would-fire
# ── MULTI-TOUCH STRAIGHT-LINE ESCAPE (CEO takeoff thesis 2026-11-20) ──
# 'when btc takes off from this floor it will prob do so in a straight
# line, all the way back to 70k, 80k and beyond — we need to be ready.'
# The retest-wait fills the ~70% of levels that get retested; this
# escapes the rare STRAIGHT slice: price runs the escape distance past
# the level without ever reclaiming -> fill instead of starving (the
# 58736-class starvation, both directions, both entry styles).
# ADDED VALUE (flagged): new constant, default 0.5% price past trigger.
MULTI_TOUCH_ESCAPE_PCT = 0.5

# ── MFE-GIVEBACK EXIT (T 2026-10-31) ─────────────────────────────────────────
# Close the trade when price gives back MFE_EXIT_GIVEBACK_PCT of its peak
# favorable move (MFE). Proportional sibling of UGB-PT (fixed 0.45% giveback
# since 2026-10-28): threshold_fav = peak_fav × (1 − GIVEBACK), i.e. exit at
# 70% of peak. Works for both directions (peak = highest_price LONG /
# lowest_price SHORT, same tracked extremes the MFE-CUT / ARM-BE / UGB
# shadows use).
# The giveback threshold is always strictly positive, but the FILL is not
# guaranteed to be: on a fast move through the threshold between two 5m bars
# the exit fills at the next bar's open, below entry. Never-positive trades
# are left to the floor exits entirely (peak >= MFE_EXIT_ARM_PCT required).
# Scope: MFE_EXIT_SIGNALS substring match (N2 namespace rule — matches
# 'jup_yolo_mirrored' and merged variants). Ships enabled per T directive
# 2026-10-31 ("make a new exit, mfe-exit"); revert = MFE_EXIT_ENABLED False.
MFE_EXIT_ENABLED = True        # Revert: set False.
MFE_EXIT_GIVEBACK_PCT = 0.50   # 50% giveback — CEO directive 2026-11-25
                               # ("make MFE 50%"). The 30% cut the winners
                               # at the first counter-wiggle: #17098 banked
                               # 171pts of an 1,854pt move (9% capture) —
                               # exit at 50% of peak keeps the trend leg.
                               # Revert: 0.30.
MFE_EXIT_ARM_PCT = 0.004       # ARMED 0.40% price — SHIPPED after the no-arm
                               # run churned (T: "isn't exactly what we were
                               # looking for"): 5 live closes 19:59-20:58 with
                               # holds of 38s-5min, all ±$0.01 and fee-negative
                               # (fees.net_pnl -0.006/-0.018), 3 micro-loss
                               # closes driving repeated loss-cooldown blocks.
                               # Arm = PM_TRAIL_ACTIVATE_PCT: threshold >=
                               # +0.28% price (+1.4% lev @5x) > 0.09% fee round
                               # trip, so blips never engage; trades develop.
                               # Sim frozen-45: no-arm +30.27 / arm +27.10 —
                               # the no-arm edge WAS the churn (floor-hitters
                               # turned scratches), not bigger winners.
                               # Re-measure protocol + p/CI caveats:
                               # brain/verdicts/2026-10-31_mfe-exit-sim-independent-verify.md
MFE_EXIT_SIGNALS = ('jup_yolo',)  # substring scope — mirror book first
# ── WIN-CAPTURE-SHADOW (registry data/shadow_disposition.json entry
# win-side-capture-shadow; CEO verdict 20261118T224556Z "BUILD now or it
# fails-closed") ──────────────────────────────────────────────────────────────
# LOG-ONLY counterfactual: what additional winners would the MFE-giveback exit
# have captured at WIN_CAPTURE_SHADOW_GIVEBACK (0.30) vs live
# MFE_EXIT_GIVEBACK_PCT (0.50)?
# (STALE-TEXT FIX brain_auditor #446 2026-12-28: this block still read
#  "0.20 vs live 0.30" — both numbers predate the CEO's 2026-11-25 directive
#  that raised live giveback to 0.50 and b0ca5632 that moved the shadow what-if
#  0.20 -> 0.30. Comment-only, zero behavior.)
# POLARITY: True = emit [WIN-CAPTURE-SHADOW] log lines ONLY. This flag NEVER
# touches MFE_EXIT_GIVEBACK_PCT (stays 0.50) and NEVER touches PM_TRAIL_*
# (CEO_PROTECTED — PM_TRAIL block "DO NOT WIDEN — ATR SL beats wider trails").
# Ship bar (registry): capture 0.57 -> 0.70, net30 >= +$0.10/day, fk<20%.
# Registry read/deadline: 2026-11-22. Revert: WIN_CAPTURE_SHADOW = False.
WIN_CAPTURE_SHADOW = True          # LOG-ONLY shadow switch. Revert: False.
WIN_CAPTURE_SHADOW_GIVEBACK = 0.30  # ANALYSIS-ONLY what-if giveback — never applied to any live exit.
                                    # 2026-11-25: moved 0.20 -> 0.30 to shadow the OLD live value,
                                    # so the log now compares live 50% (CEO directive) vs the former
                                    # 30% head-to-head on every future close.
# The shadow's OWN signal scope (CEO 2026-12-21: "if the shadow data isn't
# on, we need that on yesterday"). Before this, the whole MFE block — the
# live giveback AND the shadow — sat inside MFE_EXIT_SIGNALS=('jup_yolo',)
# so the what-if never ran on the ai-trader-auto fills (n=1 joined). The
# shadow now also runs on the ai-trader family; the LIVE giveback exit
# stays on MFE_EXIT_SIGNALS (widening THAT needs its own ruling — the
# rides' 58-88% captures suggest the 50% giveback would cut them short).
WIN_CAPTURE_SHADOW_SIGNALS = ('jup_yolo', 'ai-trader')
# ARM-BE-STOP SHADOW — armed-then-breakeven exit collector (brain_auditor 2026-10-18).
# Verdict PASS 2026-10-17 (brain/verdicts/2026-10-17_arm-breakeven-stop.md):
# 30d candle OOS, UNIVERSE fk 16.5% net +$5.94; non-EXTREME fk 9.7% net +$3.46;
# split-sample OOS net positive BOTH halves. Mechanism: once live_pnl >= 0.40%
# (trail armed), if price returns to <= entry (0.00%), counterfactual exit at
# breakeven. Caps give-back at 0 post-arm. Complements TAT (cuts never-armed
# stallers) — this catches armed-then-reversed trades. Scope: non-EXTREME only
# (EXTREME fails fk 26.6% — whipsaw recoveries), exclude volume- family
# (expensive FKs: COMP +8.42% end, SUPER +2.83%). Zero behavior — logs
# would-fires only. Flip live only with CEO GO + v6 exit-stack integration.
ARM_BE_SHADOW_ENABLED = True  # Revert: set False.
# ── major-break redesign constants (CEO 2026-11-22) ──────────────────────────
# §17 (CEO 2026-11-23): the first (closest) bracket sits in this
# distance band from price — not too close (wicks) / not too far
# (never fills). CEO examples: a short at 0.92% = too close, a long at
# 2.04% = too far; his picks 60,250/62,250 ≈ 1.5%/1.8%. The keeper
# clamps derivations into the band and re-levels out-of-band rungs.
# REVERT: git revert the §17 commit (edc9e636+). Setting both to 0 is
# NOT a no-op: the pre-pass would slam the nearest rung to exactly
# price (instant-cross) and derivations would go dark (price==price
# guards reject).
BRACKET_MIN_NEAR_PCT = 1.0   # >=1% from price (not too close)
BRACKET_MAX_FAR_PCT = 2.0    # <=2% from price (not too far)

# B1 LEG-FREEZE (own-conclusions r1+r2 2026-12-04, CEO "clean breaks,
# more of the #17227 class"): while an MTF spike state is active the
# §17 re-level of the NEAREST rung is skipped on BOTH sides — during
# a leg the band drags the rung into the counter-bounce zone (#17237:
# re-level 51000→52500→52750, filled +5.8% off the low; retro-sim of
# the anti-bounce gate: 8 short WICKs −$1.19, 0 RIDEs lost with the
# band frozen). Rungs keep their structure anchors for the leg; the
# add-path (rip-add / D2.3) is untouched. NO persistence: the freeze
# re-evaluates every keeper cycle — when the spike clears, the band
# governs again. REVERT: set False.
BAND_FREEZE_ON_LEG = True

# S1 ANTI-BOUNCE GATE (own-conclusions r2 re-spec — the ORIGINAL S1 was
# DISPROVEN: the 60min/1.0%+EMA version killed 35 trades/+1.02 incl. 4
# long rides and did NOT even catch #17237; this re-spec retro-sims:
# 30 kills, 0 RIDEs lost, 8 short WICKs −$1.19 removed → book +0.24 →
# +1.00). SHORT side only: defer a rung fill when price already
# retraced ≥ RETRACE% off its 60-minute low (the bounce already
# started — the fill would chase it; #17237: 52,750 filled +5.8% off
# the low, its entry-side analysis #17237's retrace was the 0.50%
# knife-edge → 7-day shadow first). SHADOW MODE: S1_ENFORCED=False
# logs would-block/would-let and never blocks; flip to True (with the
# §12 shadow review) no earlier than 2026-12-11.
# NEVER add the long mirror (r2: 4-9 long rides dead, −$0.96..−1.41).
# REVERT: S1_ENFORCED=False (shadow) or S1_SHADOW_LOG=False (silent).
S1_ANTI_BOUNCE_RETRACE_PCT = 0.5  # % off the 60-min low → defer the SHORT fill
S1_ENFORCED = False               # False = SHADOW (log only); True = defer the fill
S1_SHADOW_LOG = True

# TRENDLINE BREAK (CEO 2026-12-09 — brain/2026-12-09_trendline-break-spec.md).
# The peak-line break = LONG, the bottom-line break = SHORT, the wiggle room
# for fake-outs (entry buffer 0.1·ATR15, cancellation re-cross 0.3·ATR15/4
# bars). Both fitters ship side by side in SHADOW (OLS + the chartist
# touch-max line — the CEO's "3+ touches, 4-6 for clear breaks, line A broke
# on the 6th" model); the own-conclusions fit-audit + 7 days of shadow data
# pick the winner. The CEO's windows are UTC-5 (+5h to UTC).
# REVERT: TRENDLINE_ENABLED=False (the detector + dashboard hide).
TRENDLINE_ENABLED = True
TRENDLINE_SHADOW = False          # True = log would-fire, never emit; False = live — FLIPPED LIVE 2026-12-21 (CEO: 'make it live, let's see some real data') after the shadow review (89 episodes, the +24h edge +5,569pts, the fix-era gens green); revert = True
TRENDLINE_PEAK_LOOKBACK_H = 48    # the peaks window (the corrected example ~47h)
TRENDLINE_BOTTOM_LOOKBACK_H = 24  # the bottoms window fallback (since-break auto-detect)
# The bottom line's DICTATED start = the CEO's line-A break (12-09 07:00 UTC,
# the validated 6th-touch close-break; their visual 02:25 UTC-5 = 07:25 UTC).
# The auto since-break fallback can span the V-shape when the rolling peak
# line's flip goes stale (the −114/h nonsense) — the dictated start is the
# honest window. Clear to re-enable the auto rule.
TRENDLINE_BOTTOM_T0 = '2026-12-09 07:00'   # UTC

# AI-TRADER-CHOP (CEO 2026-12-04: "catch the four internal bounces before
# the eventual break" — the in-between chop between the major S/R break
# events). BTC-only signals-path reversal at STRUCTURAL levels (5m/15m
# swings + round numbers), rejection-confirmed, TP at the opposite chop
# level, trailing stop. NEVER rides breaks (retires a level on the close
# beyond 0.5×ATR15 — riding breaks is ai-trader-auto's job). Own cohort:
# signal LIKE 'ai-trader-chop%' (both tags). The dead range family
# (range_finder KILLED 2026-08-16 "never captures gains", range_reversion
# KILLED 2026-09-02) is untouched — different thesis source, different
# flags. REVERT: set both False (or AI_TRADER_CHOP_SHADOW=True for
# log-only while retaining the would-fire lines).
AI_TRADER_CHOP_PLUS_ENABLED = True    # LONG: bounce off established support
AI_TRADER_CHOP_MINUS_ENABLED = True   # SHORT: rejection at established resistance
AI_TRADER_CHOP_SHADOW = False         # True = log-only, never emit

# RIP-CLIMAX GATES (CEO formalized 2026-11-23 — the 64,603 wick
# autopsy: the 1m RSI topped at 92.6 at 13:46, 41min BEFORE the price
# peak 64,603; the adds filled at the top (RSI 63.3 / 48.6); the
# momentum crashed at 64,500 with 65k psychological ahead — the §11
# liquidity-collection before the round number). The gates DEFER a
# ladder rip-fill when the momentum context says CLIMAX, not fresh.
# REVERT: set RIP_RSI_TOP to 0 (the gates no-op).
RIP_RSI_TOP = 90.0        # the recent 1m RSI peak that marks the climax top
RIP_RSI_BELOW = 75.0      # the current RSI below this after the top = the divergence
RIP_RSI_WINDOW = 180      # the 1m bars to look back for the top (3h)
RIP_PEAK_ZONE_ATR = 1.0   # the creek zone: within 1x ATR1h below the recent peak
RIP_Z_TIER_MARK = 'STRONG'  # the continuum tier marker (|z| >= 2)

# MTF SPIKE STATE (CEO 2026-11-23 — the placement rules; the detection
# lives in scripts/spike_state.py, shared by the keeper (the
# placement) and the watchdog gates (the fill deferral)). The keeper's
# spike-mode derives BOTH sides at the band's near edge (the closer
# shorts + the pullback-completion longs); the fill still waits for
# the higher high (the RIP-CLIMAX gates). REVERT: RIP_RSI_TOP=0
# no-ops the state too.
SPIKE_RANGE_PCT = 3.0   # the window's close-range >= 3% = the vertical move

MOMENTUM_ATR_K = 0.5           # E1 displacement: fill requires closed-1m close beyond level >= K x ATR(15m). REVERT via MOMENTUM_CONFIRM_ENABLED.
MOMENTUM_CONFIRM_ENABLED = True  # E1 master switch (trade_watchdog fill gate). False = legacy fill-on-cross, byte-identical. REVERT = False.
BOUNCE_SHADOW_ENABLED = True   # E3 bounce-trigger SHADOW (log-only would-fires at level rejection). False = silent. Flip to live only with CEO approval after 7d data.
# BE-ARM PEAK (CEO fold-in A, 2026-11-22 major-break redesign): _be_armed in
# auto_trader keys on THIS, not PM_TRAIL_ACTIVATE_PCT (protected, stays 0.40
# for the mxm trail). 2.5% separates the retest-kill class (peaks <=1.28%:
# #17005 +0.54 / #17013 +0.61 / #17026 +1.28 — armed at 0.40, died on the
# expected retest) from the V-reversal class that MUST still arm
# (#16915 +9.96). Fraction, not percent. REVERT = set 0.004.
BE_ARM_PEAK_PCT = 0.025
# PRE-ARM BREAKEVEN LOCK SHADOW (brain_auditor #258, 2026-11-14) — zero behavior.
# Gap-fill BELOW the arm: for never-armed trades (peak never reaches
# PM_TRAIL_ACTIVATE_PCT), lock at entry once peak fav >= PREARM_LOCK_THR_PCT
# and price later returns to <= entry. Distinct from UGB-PT/ARM-BE (both own
# the >=0.40 domain) — this covers the [0.25, 0.40) never-armed stall class
# that pays the chop-bleed (7d never-armed losers = the whole gross-loss side).
# Walk brain/analysis/exit_stack_walk_2026_11_14.py --selfcheck (PASS):
#   thr 0.25, 30d unarmed n=369, locked 81, net +$6.69, fk 11/79=13.9%,
#   net14 +$3.17, halves +3.19/+3.50 (same sign) = ALL BARS MET.
# Prior art: #82 unarmed-giveback at thr=0.40 FAILED fk 39.7% (that class is
# UGB-PT's domain now); this is the lower-peak class, not previously tested.
# Enforce path = CEO GO + independent verify (money-path change). Revert: False.
PREARM_LOCK_SHADOW_ENABLED = True
PREARM_LOCK_THR_PCT = 0.25  # PERCENT (not fraction — PM_TRAIL_ACTIVATE_PCT is fraction)
# PREARM ENFORCE — CEO GO (consult 20261120T002223Z, 2026-11-20, "issue PREARM
# enforce GO"): walk A passed ALL bars — n=368 unarmed, net30 +$6.51, fk 13.9%,
# net14 +$3.17, both 7d halves same sign; shadow thr 0.25 already verified live
# (first would-fire SOL #16903, 2026-11-14). POLARITY: True => the pre-arm
# breakeven lock EXITS at entry (close_paper_position "prearm_lock") when peak
# fav in [PREARM_LOCK_THR_PCT, PM_TRAIL_ACTIVATE) then price returns to <= entry
# and the PM trail never armed — the [0.25,0.40) never-armed chop-bleed class.
# False => log-only would-fire shadow (pre-GO behavior). Shadow lines keep
# running either way; PREARM_LOCK_SHADOW_ENABLED=False kills BOTH (kill-switch
# semantics, same as ARM_BE). First read 2026-11-21 (amplify-prearm-breakeven-
# lock). REVERT = set this flag back to False. Money-path change — CEO GO'd.
# ENFORCE OFF — CEO 2026-11-22 (major-break redesign): after BE-arm moved to
# 2.5%, prearm's unique domain (peaks 0.25-0.40 micro-peaks) is exactly the
# class T wants governed by structure stops only; peaks >=2.5% are covered by
# the BE-clamp. Shadow keeps logging would-fires for the 7d counterfactual
# review. REVERT = set True.
PREARM_LOCK_ENFORCE = False
# AI-TRADER+ EXTREME LONG conf-demote SHADOW (brain_auditor 2026-10-18).
# RETIRED 2026-10-19 brain_auditor: signal_reporter hard block b0a2467d (09:41,
# 30d 15T 26.7%WR -$0.71) supersedes — 0 EXTREME trades since, shadow starved.
# Oct-19 re-eval from trade data (n=16): demote counterfactual = wash (would-block
# 1L save $0.10 / 1W kill $0.09). Do NOT re-enable without fresh n>=20 cohort.
AI_TRADER_EXTREME_LONG_SHADOW_ENABLED = False
AI_TRADER_EXTREME_LONG_SHADOW_MULT = 0.7  # confidence multiplier when live
# Tiered trail: loosens as profit grows (2026-09-07 partial-close plan — Option 3)
# Format: list of (min_profit_pct, trail_distance_pct) — LAST match wins (highest
# applicable tier); at a tier boundary the floor intentionally LOOSENS (PM
# semantics: peak 1.50→1.51 widens giveback 0.20→0.50) — bug_hunter F-9 fix.
PM_TRAIL_TIERS = [
    (0.0,  0.002),   # 0%–1.5%: 0.20% trail (scalp zone — tight)
    (0.015, 0.005),  # 1.5%–3.0%: 0.50% trail (move confirmed — give room)
    (0.030, 0.008),  # 3.0%–5.0%: 0.80% trail (trend mode — let it run)
    (0.050, 0.012),  # 5.0%+: 1.20% trail (parabolic — only exit on real reversal)
]
# manual_exit_manager — CEO-trade trail tiers (2026-10-24 CEO directive: "the SL
# trail has to survive slightly bigger pullbacks"). DECOUPLED from PM_TRAIL_TIERS
# (profit-monster pipeline trades untouched): +0.30 giveback cushion per level,
# base sized to ~1.1x 1h ATR — #16381's cascade bounced 0.46% off its 0.60% peak
# before continuing; a 0.50% base survives that class of pullback. Floor never
# below breakeven; the TP stays the giant-candle backstop.
MANUAL_TRAIL_TIERS = [
    (0.0,  0.005),   # <1.5%:  0.50% giveback (bounce survival zone)
    (0.015, 0.007),  # >=1.5%: 0.70%
    (0.030, 0.010),  # >=3.0%: 1.00%
    (0.050, 0.014),  # >=5.0%: 1.40% (parabolic)
]

# full-analysis ADX/ATR trend-lifecycle (CEO rules, 2026-10-27):
#   1. ADX back to ~0 → previous trend ENDED, a new trend is starting
#   2. ADX peaks, then price prints a NEW major extreme after the peak →
#      that extreme is exhaustion (5th-wave) → the move is usually over
#   3. ADX peak + ATR peak together → climaxed move is over; a new
#      extreme after the dual-peak confirms it
ADX_PERIOD = 14               # Wilder smoothing (same as backtest ref impl)
ADX_NEAR_ZERO = 5.0           # below this = trendless — new trend starting
ADX_PEAK_LOOKBACK = 40        # closed bars to hunt for a local ADX/ATR peak
ADX_PEAK_MIN_FALL = 1.0       # ADX must be this far below its peak to call it peaked
ADX_DUAL_PEAK_TOL = 4         # bars — ADX & ATR peaks within this = dual climax
ADX_EXTREME_WINDOW = 20       # bars defining the "major" pre-peak price extreme

PM_TRAIL_MIN_HOLD    = 2      # minimum minutes before trailing activates
PM_TRAIL_FIRE_WINDOWS = {"A": (0.25, 0.5), "B": (0.5, 1)}  # check every 15-30s group A, 30-60s group B

PM_DRY_RUN          = False  # global kill switch
PM_DEFAULT_NOTIONAL  = 11.0  # default margin per trade (USDT) — used when DB amount_usdt unavailable
# Signals bypassed by profit_monster — these trades get regular ATR SL/TP only.
# Matches any signal containing the prefix (e.g. 'atr-spike+,rs-s36' matches 'atr-spike').
# Also used by cut_loser.py to EXCLUDE signals from loss cutting.
# UPDATED 2026-08-26: Removed ct-hot+/ct-hot- (losing signals, PM Trail should help).
# Added bb_bounce+/confluence (proven signals, shouldn't have PM Trail interference).
PROFIT_MONSTER_BYPASS_SIGNALS = (
    # linreg-fade: V8 exit structure = wide 6% SL/TP, NO trailing, ride to the
    # 8h universal close (brain/linreg-fade-research.md). PM trail arms at
    # +0.40% and cut_loser cuts at -1.0% — both measured to destroy this edge
    # (V6/V7/V9: WR 37-44% vs V8 53.9%). This list also excludes the trade
    # from cut_loser.py and the UGB-PT bypass test. bug_hunter 2026-11-05.
    'linreg-fade',
    'atr-spike',           # proven momentum breakout
    'r2-trend-long',       # proven (51-100% WR across variants) — ATR SL, not PM Trail
    # 'bb_bounce+' REMOVED 2026-09-25 — 65% WR LONG in NEUTRAL, pm_trail should book profits
    'hl_copy_trader',      # copy trader exit correlation — handled by hl_fill_monitor
    'hzscore',             # CEO: bypass profit_monster trail — hzscore trades get regular ATR SL/TP only
    'confluence',          # meta-signal, proven — persistence + compounding validation
    'stop_hunt_reversal',  # 50% WR, -0.15% avg — break-even, no PM Trail benefit
    'cascade-reverse-v2',  # v2 cascade flip — all variants managed via ATR SL
    'pump-catcher', 'pump-catcher+', 'pump-catcher-',  # momentum breakout — own TP/SL/trailing
    'accel-300-v2-long',   # LONG momentum — new signal, manage via ATR SL not PM Trail
    'accel-300-v2-short',  # SHORT momentum — proven winner, manage via ATR SL not PM Trail
    'accel-300-v3-short',  # V3 anti-bottom-catch SHORT — manage via ATR SL, not PM Trail
    'accel-300-v4-short',  # V4 proven momentum SHORT — V2 conditions + FLAT block
    'breakout-long',  # Volume-confirmed breakout LONG — manage via ATR SL, not PM Trail
    # 'ema300-dip-long' REMOVED 2026-09-25 — 20% WR, -$0.55 in NEUTRAL, pm_trail should manage
    'ema300-dip-short',    # EMA300 rally seller — structural exit
    # 'pullback-entry+' REMOVED 2026-09-25 — 16.7% WR, -$0.57 in NEUTRAL, pm_trail should manage
    'pullback-entry-',     # pullback entry SHORT — structural exit
    'grind-breakout+',     # grind breakout LONG — RR engine + ATR SL
    'grind-breakout-',     # grind breakout SHORT — RR engine + ATR SL
    # 'trend_purity+' REMOVED 2026-09-25 — 36.4% WR, -$0.90 in NEUTRAL, pm_trail should manage
    'trend_purity-',       # trend purity SHORT — RR engine + ATR SL
    # 'rr-struct+' REMOVED 2026-09-25 — 73.3% WR LONG in NEUTRAL, pm_trail should book profits (was: RR engine + ATR SL)
    # 'rr-struct-' REMOVED 2026-09-25 — pm_trail should manage (was: RR engine + ATR SL)
    'range-reversion-long',  # mean reversion LONG — own TP/SL, no PM Trail benefit
    'btc-wave',              # BTC EMA300 crossover + volume surge — own trailing, no PM Trail benefit
    'neutral-sniper',        # mean-reversion for NEUTRAL — own entry/exit logic, no PM Trail benefit
    # REMOVED: 'coil-spring' — CEO wants PM Trail to manage these trades
    'coil-trigger',          # volume-confirmed breakout — own ATR SL/TP, no PM Trail benefit
    'open-skies',            # open skies breakout — ride ATR SL/TP only, no PM at all
    'resistance-break',      # resistance break + pullback — ATR SL, not PM Trail
    'hh-hl',                 # Structure Sniper — ATR-based SL/TP, not PM Trail
    'ema300-breakthrough',   # EMA300 breakthrough — 15m breakout, manage via ATR SL
    'trend-ignition',        # early-stage breakout — manage via ATR SL, not PM Trail
    'pump-chain', 'pump-chain+', 'pump-chain-',  # pump-exit manages trailing, not PM Trail
    # 'mover+' REMOVED 2026-09-25 — 57.1% WR but -$0.85 in NEUTRAL, pm_trail should book profits
    # 'doji' REMOVED 2026-09-25 — 66.7% WR LONG in NEUTRAL, pm_trail should book profits (was: ATR SL)
    'continuum-osc',      # continuum oscillator — manage via ATR SL, not PM Trail
    'volume-breakout',    # volume breakout — manage via ATR SL, not PM Trail
    'ai-trader+',         # AI-driven signal — rr_engine exit, not PM Trail
    'ai-trader-',         # AI-driven signal — rr_engine exit, not PM Trail
    'ai-trader',          # AI-driven signal — rr_engine exit, not PM Trail
    'volume_breakout',    # underscore variant — cut_loser LIKE doesn't match hyphen form (own-conclusions 2026-10-06)
    'trend-ride', 'trend_ride_long',  # ride_it exit — exempt from PM trail/cut_loser (independent audit 2026-10-05)
    # REMOVED: 'ct-hot+', 'ct-hot-' — losing signals (39% WR, -5.32 PnL).
    # PM Trail + cut_loser should manage these for quick profit/loss exits.
    # REMOVED: 'slow-grind', 'slow-grind+' — moved to PM_TRAIL_BYPASS (T1/T2 still active)
)

# Signals that bypass PM_TRAIL only — still get T1/T2 tier exits.
# These signals have their own ATR SL/TP but benefit from tier profit-taking.
PM_TRAIL_BYPASS_SIGNALS = (
    'slow-grind',   # slow grinding downtrend — own ATR SL, but T1/T2 capture profits
    'slow-grind+',  # slow grinding uptrend — own ATR SL, but T1/T2 capture profits
)

# Signals that bypass T1/T2 tiers — ride ATR SL/TP only, no tier profit-taking.
PM_TIER_BYPASS_SIGNALS = (
    # Add signals here that should bypass T1/T2 but keep trail active
)

# ── Spider-Profit — Regime-Aware Profit Taking ──────────────────────────────
# In NEUTRAL markets, tighten PM thresholds to grab small wins and free capital.
# In trending markets, PM uses normal thresholds to let winners run.
SPIDER_ENABLED = True               # master switch
SPIDER_REGIME = 'NEUTRAL'           # only activate in this regime
SPIDER_CONFIDENCE_MIN = 55          # min regime confidence to activate (0-100)
# Trail params (swapped when NEUTRAL)
SPIDER_TRAIL_ACTIVATE_PCT = 0.003   # 0.30% — lower than PM (0.40%) for faster exits
SPIDER_TRAIL_DISTANCE_PCT = 0.001   # 0.10% — tight trail, grab small wins
# Tier 1 params (swapped when NEUTRAL)
SPIDER_T1_MIN_PCT = 0.30            # T1 closes at 0.30% in flat (vs 0.65% normal)
SPIDER_T1_MAX_PCT = 1.0             # T1 max 1.0% in flat (vs 2.0% normal)
# Timeout — close stuck trades after this many minutes (0 = disabled)
SPIDER_MAX_HOLD_MINUTES = 120

STALE_ROTATION_ENABLED = False  # PAUSED 2026-08-04 — closing trades too aggressively, needs tuning

# ── Signal Exit Configuration ─────────────────────────────────────────────────
# Maps signal sources to their exit systems.
# Options: 'atr', 'pm_trail', 'pm_tiers', 'rr_engine', 'cut_loser'
# Combos: 'atr+pm_tiers', 'rr_engine+pm_tiers', etc.
# Default: 'pm_trail' (current behavior for all signals not listed)
SIGNAL_EXIT_CONFIG = {
    # AI trader: RR engine exit — structural S/R based SL/TP
    'ai-trader+': 'rr_engine',
    'ai-trader-': 'rr_engine',
    'ai-trader': 'rr_engine',
    'ai-trader-manual': 'rr_engine',
    # Open-skies: structural exit (resistance/support) + ATR SL as floor
    'open-skies+': 'rr_engine',
    'open-skies-': 'rr_engine',
    # RS: R:R engine — sets tighter SL for poor setups (POL/SOL lost 9% with default 1.3% SL)
    'rs': 'rr_engine',
    # ATR spike: proven ATR SL
    'atr-spike+': 'atr',
    'atr-spike-': 'atr',
    # R2 trend: ATR SL (proven)
    'r2l-long': 'atr',
    'r2-trend-short': 'atr',
    # Pump catcher: ATR SL (proven)
    'pump-catcher+': 'atr',
    'pump-catcher-': 'atr',
    # Pump chain: SHORT uses rr_engine for tighter SL (CASHCAT lost 6.4% with pump_exit)
    # LONG keeps pump_exit (momentum exit works for LONG)
    'pump-chain+': 'pump_exit',
    'pump-chain-': 'rr_engine',
    'pump_chain+': 'pump_exit',  # underscore variant
    'pump_chain-': 'rr_engine',  # underscore variant — SHORT needs tighter SL
    'pump_chain': 'pump_exit',    # bare variant
    # Pump chain V5/V6 — EXPLICIT entries mandatory (rev1-audit fix #4): _match_exit_config
    # (position_manager, fixed 2026-09-30) rejects raw-prefix matches, so versioned
    # direction forms would silently fall to the default exit path without these keys.
    # CEO 2026-10-09: v5 keys added — 'pump-chain-v5-' matched None (auditor routing bug);
    # bare 'pump-chain-v5' stem-matches pump-chain+ → pump_exit (correct for LONG).
    'pump-chain-v5+': 'pump_exit',   # LONG: momentum exit (same as pump-chain+)
    'pump-chain-v5-': 'rr_engine',   # SHORT: tighter SL (CASHCAT -6.4% with pump_exit lesson)
    'pump_chain_v5+': 'pump_exit',
    'pump_chain_v5-': 'rr_engine',
    'pump-chain-v6+': 'pump_exit',   # LONG: momentum exit (same as pump-chain+)
    'pump-chain-v6-': 'rr_engine',   # SHORT: tighter SL (CASHCAT -6.4% with pump_exit lesson)
    # Mover: ride-it exit — volume spike override catches explosive moves
    # BUG FIX: mover+ REMOVED from ride_it (independent audit 2026-10-05: ride_it hurts mover+,
    # was already removed from PM bypass 2026-09-25 for PM trail to manage). Keep mover- on ride_it.
    'mover-': 'ride_it',
    'mover': 'ride_it',    # bare variant
    # Volume breakout: ride-it exit — designed for delayed spikes
    'volume-breakout+': 'ride_it',
    'volume-breakout-': 'ride_it',
    'volume-breakout-long+': 'ride_it',  # FIX: was matching no exit config (audit 2026-10-05)
    'volume_breakout+': 'ride_it',  # underscore variant
    'volume_breakout-': 'ride_it',  # underscore variant
    'volume_breakout': 'ride_it',   # bare variant
    # Trend ride: ride-it exit — trail activates at 2% (vs 0.4% default), lets trends run
    'trend-ride+': 'ride_it',
    'trend_ride_long': 'ride_it',  # signal_type variant
    # EMA300 dip: structural exit
    'ema300-dip-long': 'rr_engine',
    'ema300-dip-short': 'rr_engine',
    # EMA300 breakthrough: ATR-based exit
    'ema300-breakthrough+': 'atr',
    'ema300-breakthrough-': 'atr',
    # Pullback entry: structural exit
    'pullback-entry+': 'atr',  # Changed from rr_engine — use ATR SL for consistency
    'pullback-entry-': 'atr',  # Changed from rr_engine 2026-09-15 — rr_engine exits SHORT on resistance touch at 38.1% WR vs ATR SL at 69% WR
    # Accel 300 V3 SHORT: structural exit
    'accel-300-v3-short+': 'rr_engine',
    'accel-300-v3-short-': 'rr_engine',
    'accel-300-v3-short': 'rr_engine',
    # Trend purity: RR engine + ATR SL
    'trend_purity+': 'rr_engine',
    'trend_purity-': 'rr_engine',
    # RR structural: RR engine + ATR SL
    'rr-struct+': 'rr_engine',
    'rr-struct-': 'rr_engine',
    # Grind breakout V2: RR engine — structural exit manages SL/TP based on S/R levels
    'grind-breakout-v2+': 'rr_engine',
    'grind-breakout-v2-': 'rr_engine',
    'grind_breakout_v2': 'rr_engine',   # underscore variant
    'grind-breakout+': 'rr_engine',
    'grind-breakout-': 'rr_engine',
    'grind_breakout': 'rr_engine',   # underscore variant
    # HL copy trader: RR engine exits
    'hl_copy_trader+': 'rr_engine',
    'hl_copy_trader-': 'rr_engine',
    'hl_copy_trader': 'rr_engine',
    # Volume buildup: ride-it exit — sustained volume means let the trend run
    'volume-buildup+': 'ride_it',
    'volume-buildup-': 'ride_it',
    'volume_buildup': 'ride_it',   # underscore variant
    # Volatility Momentum (shadow-mined EXTREME continuation, 2026-10-24):
    # SHORT best exit pump_exit (83.1% WR +$0.691 HIGH / 64.7% +$0.538 EXTREME per shadow data);
    # LONG default pm_trail (100% WR +$0.424 EXTREME). EXPLICIT direction keys mandatory so
    # versioned/direction forms never fall through unmatched (pump-chain v5/v6 lesson).
    'vol-momentum+': 'pm_trail',
    'vol-momentum-': 'pump_exit',
    'vol_momentum_long': 'pm_trail',    # underscore/signal_type variant
    'vol_momentum_short': 'pump_exit',  # underscore/signal_type variant
    # Volume Breakout Continuation LONG (shadow-mined 2026-10-24) — pm_trail
    # (100% WR +$0.424 EXTREME LONG per shadow data). Explicit keys per v5/v6 lesson.
    'volbreak-cont+': 'pm_trail',
    'volbreak_cont_long': 'pm_trail',   # underscore/signal_type variant
    # Default: PM trail (current behavior for all signals not listed)
}

# ── Time / Peak Exit Kill Switches ──────────────────────────────────────────────
# position_manager.py — controls time-based and peak-reversal exits.
# Both had 0% WR across 7 trades (2026-08-01 analysis). Disabling to let
# ATR SL/TP and trailing handle exits instead.
TIME_EXIT_ENABLED = False   # DISABLED 2026-08-01 — 0% WR (0/4), closing positions at small losses
PEAK_EXIT_ENABLED = False   # DISABLED 2026-08-01 — 0% WR (0/3), locking in losses on reversals

# ── RR Engine Exit System ────────────────────────────────────────────────────
# Structural exit management using the RR engine.
# Re-evaluates structural levels periodically during open trades.
RR_EXIT_ENABLED = True

# Re-evaluation frequency (seconds)
RR_EXIT_FREQ_FLAT = 600         # 10 min — low volatility
RR_EXIT_FREQ_NORMAL = 300       # 5 min — standard
RR_EXIT_FREQ_HIGH = 180         # 3 min — fast moves
RR_EXIT_FREQ_EXTREME = 60       # 1 min — cascade risk

# Exit thresholds
RR_EXIT_RESISTANCE_DIST = 0.003   # within 0.3% of resistance = take profit
RR_EXIT_SUPPORT_BREAK_BUFFER = 0.002   # 0.2% buffer for structural break detection
RR_EXIT_LIQUIDATION_DIST = 0.005  # within 0.5% of cluster = exit
RR_EXIT_RR_MIN = 1.0             # R:R below 1:1 = deterioration exit
RR_EXIT_MIN_BREAK_DIST = 0.005  # 0.5% minimum distance from entry for support/resistance break to fire

# Trail logic
RR_EXIT_TRAIL_ENABLED = True
RR_EXIT_TRAIL_BUFFER = 0.002      # 0.2% below support for SL placement

# ── Cut Loser v2 ──────────────────────────────────────────────────────────────
# cut_loser.py — Two-tier loss cutting + trailing loss. Mirror of profit_monster.
# Hard Stop: immediate cut at -3.0% (runs every wake, no fire window).
# Tier 1 (Quick Cut): catches small losses fast. Tier 2 (Deep Cut): handles bigger bleeds.
# Trailing Loss: tracks worst point, cuts on recovery failure.
CUT_LOSER_ENABLED      = True   # master switch
CL_HARD_STOP_PCT       = -3.0   # CEO Sep 9: hard stop — cut ANY trade at -3.0% immediately (7d: 39 trades bled past -5%)

# Tier 1: Quick Cut — window [-2.5% .. -1.0%], fires frequently
# CEO Sep 24: widened floor -2.0→-3.0. 14d: 23T 0%WR -$2.70, avg loss -3.92%.
# FIX 2026-10-02 (bug-hunter verified): MIN/MAX were INVERTED since Sep 29 (e5c119d0)
# — filter_by_pnl requires min_pct <= pnl <= max_pct, so -1.00 <= pnl <= -2.5 was
# mathematically empty and T1 fired ZERO trades for 3 days. Corrected: MIN=-2.5 (deep),
# MAX=-1.0 (shallow). Window now contiguous with T2 [-3.0..-2.5] + hard stop -3.0.
CL_TIER1_MIN_PCT      = -2.5    # deep edge — was wrongly -1.00 (inverted); T1 catches -1.0% to -2.5% losses
CL_TIER1_MAX_PCT      = -1.00   # shallow edge — cut trades that reach -1.0% before they slide further. Was wrongly -2.5.
CL_TIER1_MAX_CLOSE    = 2       # max positions to close per wake
CL_TIER1_SKIP_BOTTOM_PCT = 0   # CEO Sep 9: removed skip — was letting worst losers bleed
CL_TIER1_FIRE_WINDOWS = {"A": (2, 4), "B": (2, 4)}  # FIX: tightened — catch losses before they slide to -3%

# Tier 2: Deep Cut — -2.5% to -3.0%, fires less frequently
CL_TIER2_MIN_PCT      = -3.0    # floor (hard stop catches below this)
CL_TIER2_MAX_PCT      = -2.5    # ceiling (T1 handles above this)
CL_TIER2_MAX_CLOSE    = 1       # max positions to close per wake
CL_TIER2_SKIP_BOTTOM_PCT = 0   # CEO Sep 9: removed skip — was letting worst losers bleed
CL_TIER2_FIRE_WINDOWS = {"A": (1, 2), "B": (1, 2)}  # FIX: tighter — T2 is backup for T1 misses

# Trailing Loss — mirror of PM_TRAIL (inverted logic)
CL_TRAIL_ENABLED        = False
CL_TRAIL_ACTIVATE_PCT   = -1.0   # -1.0% — reverted from -0.5% (cut-loser needs room before trailing)
CL_TRAIL_RECOVER_PCT    = 0.15   # cut if recovers 0.15% from worst then drops back
CL_TRAIL_MIN_HOLD       = 2      # minimum minutes before trailing activates
CL_TRAIL_FIRE_WINDOWS   = {"A": (0.5, 1), "B": (1, 2)}

# MAE Guard — cut_loser.py (runs every wake, immediate crash protection)
# If price drops more than MAE_GUARD_THRESHOLD from highest_price, cut immediately.
# Catches mass crashes (WLFI -41%, MET -21%, ETH -13%) before ATR SL triggers.
# Runs BEFORE tiers — highest priority.
CL_MAE_GUARD_ENABLED    = True   # RE-ENABLED 2026-08-23, widened 2026-08-26 to 3.0%
                                 # ATR-aware version scales dynamically. Only catches true crashes.
CL_MAE_GUARD_THRESHOLD  = 0.030  # 3.0% — legacy fallback (must match BASE_THRESHOLD for ATR-aware code)


# ── Signal Kill Switches ───────────────────────────────────────────────────────
# Master kill switches for each signal family. True = signal can fire.
# False = signal is blocked at BOTH add_signal() (Layer 2) AND decider_run (Layer 3).
# Individual +/- variants controlled by *_PLUS_ENABLED / *_MINUS_ENABLED flags below.
#
# NEVER_REENABLE_FLAGS: signal_rotator.py checks this set and SKIPS re-enabling
# any flag listed here. Use for signals that have been permanently disabled by
# manual decision (CEO/developer) — prevents the rotator's auto-enable logic
# from overriding a deliberate kill-switch decision.
NEVER_REENABLE_FLAGS = {
    'INVERSE_ACCEL_300_ENABLED',
    'INVERSE_ACCEL_300_PLUS_ENABLED',
    'INVERSE_ACCEL_300_MINUS_ENABLED',
    # ACCEL_300_ENABLED — REMOVED from NEVER_REENABLE 2026-10-08 — re-enabled 2026-09-11 with NORMAL/EXTREME regime (HIGH blocked 0.3x). Flag was live True while listed here (stale entry, signal_reporter 2026-10-07).
    'ACCEL_300_PLUS_ENABLED',      # 0% WR over 48h — permanently dead (self_learner 2026-08-05)
    # ACCEL_300_MINUS_ENABLED — REMOVED from NEVER_REENABLE 2026-09-11 — re-enabled with NORMAL/EXTREME regime (65%/57% WR)
    'ACCEL_300_BREAKOUT_ENABLED',  # 0% WR (0/3) — permanently dead
    'ACCEL_300_VELOCITY_IGNITION_ENABLED',  # 0% WR (10 trades), -$4.97 — permanently dead
    'ACCEL_300_VELOCITY_PLUS_ENABLED',  # permanently dead
    'ACCEL_300_VELOCITY_MINUS_ENABLED', # permanently dead
    'PATTERN_WOLF_ENABLED',       # 0% WR (10 trades 7d), -$1.38 — permanently dead
    'PATTERN_SCANNER',            # CEO 2026-08-04 — 0% WR, no flag mapping, permanently dead
    'VEL_HERMES_ENABLED',         # CEO 2026-08-04 — 0% WR (12 trades 7d), permanently dead
    'VEL_HERMES_PLUS_ENABLED',    # 31% WR, negative PnL, permanently dead
    'VEL_HERMES_MINUS_ENABLED',   # 45% WR but avg PnL marginal — manually killed, rotator must not re-enable
    # TL_BREAK_ENABLED — REMOVED from NEVER_REENABLE 2026-09-11 — re-enabled with NORMAL regime
    # TL_BREAK_PLUS_ENABLED — REMOVED from NEVER_REENABLE 2026-09-11 — re-enabled with NORMAL regime
    # TL_BREAK_MINUS_ENABLED — REMOVED from NEVER_REENABLE 2026-09-09 — re-enabled with NORMAL regime (85.7% WR)
    # TL_BREAK_MINUS_ENABLED — REMOVED from NEVER_REENABLE 2026-09-09 — re-enabled with NORMAL regime (85.7% WR)
    'ZSCORE_RISING_ENABLED',      # CEO 2026-08-07 — 38.6% WR (44 trades 7d), -$1.37. No edge.
    'ZSCORE_RISING_PLUS_ENABLED', # CEO 2026-08-07 — master ZSCORE_RISING killed
    'ZSCORE_RISING_MINUS_ENABLED',# CEO 2026-08-07 — master ZSCORE_RISING killed
    # HZSCORE_MINUS_ENABLED — RE-ENABLED 2026-08-22 by T (signal starvation fix)
    # HZSCORE_PLUS_ENABLED — RE-ENABLED 2026-08-22 by T (signal starvation fix)
    'PCT_HERMES_PLUS_ENABLED',    # CEO 2026-08-07 — historical 100% WR, but combo signals bleeding (-$33.83 standalone)
    'VORTEX_BREAK_PLUS_ENABLED',  # SIGNAL REPORTER 2026-08-09 — vortex_break_long: 22.2% WR (9 trades 24h), -$0.18. Compounds hemorrhaging.
    'WAVE_CATCHER_PLUS_ENABLED',  # SIGNAL REPORTER 2026-08-15 — 33.3% WR, -$0.34 (24h). LONG dead.
    'WAVE_CATCHER_MINUS_ENABLED', # CEO KILLED 2026-08-16 — 25% WR -$0.09. No edge.
    'WAVE_CATCHER_ENABLED',       # CEO KILLED 2026-08-17 — both variants dead. Master switch.
    'MOMENTUM_LEADERBOARD_PLUS_ENABLED',  # SIGNAL REPORTER 2026-08-15 — 28.6% WR, -$0.15 (24h). LONG dead.
    'MOMENTUM_LEADERBOARD_ENABLED',       # SIGNAL REPORTER 2026-08-20 — 28.6% WR, -$0.15 (7d). Both directions dead.
    'MOMENTUM_LEADERBOARD_MINUS_ENABLED', # SIGNAL REPORTER 2026-08-20 — SHORT never produced meaningful trades.
    'RANGE_BREAKOUT_PLUS_ENABLED',  # SIGNAL REPORTER 2026-08-15 — 25% WR, -$0.41 (7d). LONG dead.

    'ACCEL_300_STANDALONE_BYPASS_ENABLED',  # CEO 2026-08-17 — 40T/7d 55% WR -$0.30. Net negative. NEVER_REENABLE.
    'STOP_HUNT_REVERSAL_LONG_ENABLED',      # CEO 2026-08-21 — 10T/7d 60% WR -$0.04 break-even, 48h 50% -$0.10 deteriorating. NEVER_REENABLE.
    'STOP_HUNT_REVERSAL_LONG_PLUS_ENABLED', # CEO 2026-08-21 — same. NEVER_REENABLE.
    'COIN_TRACKER_HOT_ENABLED',         # ORCHESTRATOR 2026-08-25 — 36.4% WR, -$3.65/7d. Without it: system +$1.30/7d. NEVER_REENABLE.
    'COIN_TRACKER_HOT_PLUS_ENABLED',    # SIGNAL REPORTER 2026-08-24 — 28.6% WR, -$0.49 (24h), 14T. NEVER_REENABLE.
    'COIN_TRACKER_HOT_MINUS_ENABLED',   # SIGNAL REPORTER 2026-08-24 — 0% WR (6T), -$0.34. NEVER_REENABLE.
    'HZSCORE_MINUS_ENABLED',  # SIGNAL REPORTER 2026-08-23 — 8T/24h 37.5% WR -$0.35, avg loser 2x avg winner. NEVER_REENABLE.
    # HL_COPY_SIGNAL_PLUS_ENABLED — REMOVED from NEVER_REENABLE 2026-10-08 — CEO re-enabled with quality filter (75%+ WR, $10k+ PnL)
    # BB_BOUNCE KILLED 2026-08-27 (CEO) — 48h 9T/11.1%WR/-$0.74. Degraded after re-enable. NEVER_REENABLE.
    # BB_BOUNCE_PLUS_ENABLED — REMOVED from NEVER_REENABLE 2026-09-09 — re-enabled with EXTREME regime block
    'BB_BOUNCE_ENABLED',       # CEO 2026-08-27 — 48h 9T/11.1%WR/-$0.74. NEVER_REENABLE.
    'PUMP_CATCHER_ENABLED',        # CEO 2026-08-27 — 21T/7d 33.3% WR -$0.39, 76.2% ATR_SL hit rate. Entries after exhausted moves. NEVER_REENABLE without regime filter.
    'ATR_SPIKE_PLUS_ENABLED',     # SIGNAL REPORTER 2026-08-27 — 7T/7d 28.6% WR -$0.15. NEVER_REENABLE.
    'ATR_SPIKE_ENABLED',          # CEO 2026-08-28 — 7T/7d 28.6% WR -$0.15, ALL ATR_SL exits. NEVER_REENABLE.
    'ACCEL_300_V2_PLUS_ENABLED',  # SIGNAL REPORTER 2026-08-27 — 6T/48h 33.3% WR -$0.16. NEVER_REENABLE.
    'MACD_DIVERGENCE_PLUS_ENABLED',   # CEO 2026-08-23 — 4T/7d 25% WR -$0.40. Dead signal. NEVER_REENABLE.
    'MACD_DIVERGENCE_MINUS_ENABLED',  # SIGNAL REPORTER 2026-08-31 — 5T/24h 20% WR -$0.35. 7d negative PnL. NEVER_REENABLE.
    'INVERSE_ACCEL_300_V2_ENABLED',  # CEO 2026-08-29 — 0 trades in 14d, dead. NEVER_REENABLE.
    'ACCEL_300_V2_LONG_5M_ENABLED',  # CEO 2026-08-29 — 0 trades in 14d, dead. NEVER_REENABLE.
    'ACCEL_300_V2_LONG_ENABLED',     # AUTO_1HR 2026-09-01 — 16T/24h 31.3% WR -$0.55. ALL ATR_SL. NEVER_REENABLE.
    'BB_BOUNCE_LONG_ENABLED',        # AUTO_1HR 2026-09-01 — 5T/0%WR/-$0.47 last hour, 26T/24h -$0.10. NEVER_REENABLE.
    'ACCEL_300_V2_ENABLED',         # CEO 2026-09-02 — replaced by v3. 7T/24h 28.6% WR -$0.06. NEVER_REENABLE.
    'ACCEL_300_V2_MINUS_ENABLED',   # CEO 2026-09-02 — replaced by v3. NEVER_REENABLE.
    'RANGE_REVERSION_ENABLED',     # CEO 2026-09-02 — 6T/24h standalone -$0.62, 16.7% WR. ALL ATR_SL in NEUTRAL. NEVER_REENABLE.
    # R2_TREND_LONG_ENABLED — REMOVED from NEVER_REENABLE 2026-09-09 — re-enabled with NORMAL regime block
    'SLOW_GRIND_SHORT_ENABLED',    # CEO 2026-09-04 — 15T/30d 33.3% WR -$0.81. ALL losers. NEVER_REENABLE.
    'SLOW_GRIND_LONG_ENABLED',     # ORCHESTRATOR 2026-09-07 — 10T/24h 10% WR -$1.42. NEVER_REENABLE.
    # EMA300_DIP_LONG_ENABLED — REMOVED from NEVER_REENABLE 2026-09-09 — re-enabled with EXTREME regime block
    # EMA300_DIP_SHORT_ENABLED — REMOVED from NEVER_REENABLE 2026-09-09 — re-enabled with EXTREME regime block
    # ACCEL_300_V3_LONG_ENABLED — REMOVED from NEVER_REENABLE 2026-09-09 — re-enabled with EXTREME regime block
    'ACCEL_300_V3_SHORT_ENABLED',  # ORCHESTRATOR 2026-09-09 — protection expired 05:00 UTC. 2T/48h 50%WR but 7d -4.21%. NEVER_REENABLE.
    'PULLBACK_ENTRY_PLUS_ENABLED',  # CEO 2026-09-10 — 5T/24h 0%WR -$0.61. All LONG in NEUTRAL, volatility_gate_v2 not filtering. NEVER_REENABLE.
    # PUMP_FLOW_MINUS_ENABLED — RE-ENABLED 2026-09-22 (CEO)
    # PUMP_FLOW_PLUS_ENABLED — RE-ENABLED 2026-09-22 (CEO)
    'PUMP_CHAIN_V4_ENABLED',       # SIGNAL REPORTER 2026-09-22 — pump-chain+ LONG 15.4%WR -$1.51 (24h). ALL regimes lose. NEVER_REENABLE.
    'MTF_REGIME_TREND_MINUS_ENABLED',  # SIGNAL REPORTER 2026-10-06 — 24h 3T 0%WR -$0.53, 7d 5T 40%WR -$0.42. ALL regimes 0.0 in vol gate. NEVER_REENABLE.
}
PCT_HERMES_ENABLED       = False  # disabled 2026-05-06 — signals now fire via signals_runner (scripts/signals/)
PCT_HERMES_PLUS_ENABLED  = False   # pct-hermes+ — 100% WR, +$2.31, only good pct variant
PCT_HERMES_MINUS_ENABLED = False  # CEO 2026-08-09 — 25% WR, -$0.15/7d. All SHORT combos negative.
VEL_HERMES_ENABLED       = False  # CEO 2026-08-04 — KILLED. 0% WR (12 trades 7d), -$1.61. No edge.
VEL_HERMES_PLUS_ENABLED  = False  # vel-hermes+ — 31% WR, avg=-0.127%, blocked
VEL_HERMES_MINUS_ENABLED = False  # AUTO-DISABLED by signal_decay_detector   # RE-ENABLED 2026-08-04 — signal diversity, zscore_rising at 0   # vel-hermes- — 45% WR, +0.404% avg, re-test enabled
HZSCORE_ENABLED          = True  # CEO KILLED 2026-08-17 — both directions dead. Plus: 32T ~38% WR -$0.47/7d (standalone + combos). Minus: 35T 54.3% WR -$0.22/7d.
HZSCORE_PLUS_ENABLED     = True   # RE-ENABLED 2026-08-22 by T — signal starvation fix. Was: 32T ~38% WR -$0.47/7d.
HZSCORE_MINUS_ENABLED    = False  # SIGNAL REPORTER 2026-08-23 — 8T/24h 37.5% WR -$0.35, avg loser 2x avg winner. Auto-rotation failed (was re-enabled 2026-08-22). NEVER_REENABLE.
HMACD_ENABLED            = False  # disabled 2026-05-06 — signals now fire via signals_runner (scripts/signals/)
HMACD_PLUS_ENABLED       = True   # hmacd_bare+ and hmacd_mtf+ LONG — kill-switch for LONG direction
HMACD_MINUS_ENABLED      = True   # hmacd_bare- and hmacd_mtf- SHORT — kill-switch for SHORT direction
# ── MTF MACD (extracted from signal_gen.py, fires via signals_runner) ──────────
# hmacd_bare (signals/hmacd.py): pure 15m+1H histogram agreement, no z-score filter
# hmacd_mtf  (signals/mtf_macd.py): z-score threshold + histogram agreement + cascade boosts
# Both use: HMACD_ENABLED / HMACD_PLUS_ENABLED / HMACD_MINUS_ENABLED flags.
# Migrated from signal_gen.py inline — now fire via signals_runner (scripts/signals/).
# Registry scripts removed Layer 1 guards; Layer 2 (add_signal) handles per-source filtering.
# Actual kill-switch for momentum/mtf-momentum is now in the Momentum Killswitches section below.
# NOTE: Lines 373-384 removed 2026-05-06 — were duplicate with inconsistent values.
# See Momentum Killswitches section for current authoritative values.

MIN_GAP_PCT_LONG         = 0.15  # minimum gap above EMA300 to fire LONG (was0.15 — lowered for mid-cap tokens like ZORA/FET max gap ~0.14%)
MIN_GAP_PCT_SHORT        = 0.15  # minimum gap below EMA300 to fire SHORT (was 0.30 → 0.20 for flat market)
# ── Accel-300 Behavioral Params (accel_300_signals.py) ─────────────────────────
ACCEL_300_PERIOD          = 300  # EMA(300) on 1m prices
ACCEL_300_LOOKBACK        = 30   # bars ago when price was on the other side of EMA300 — for LONG (was 100 → tightened 2026-06-08)
ACCEL_300_LOOKBACK_SHORT  = 500  # much longer lookback for SHORT — handles sustained bleeds where cross is far in the past (was 30)
ACCEL_300_PERSISTENCE_BARS = 7    # min bars gap must persist (was 10 — catch moves earlier in weak trends)
ACCEL_300_MIN_GAP_GROWTH = -0.05  # allow gap narrowing up to 0.05% (was 0.005 — too strict for ranging market)
ACCEL_300_MIN_GAP_EXPANSION = 0.01 # price must be this much farther from EMA than at cross bar (gap expansion gate — both directions)
ACCEL_300_MIN_GAP_PCT     = 0.20 # minimum gap above/below EMA300 to fire — was hardcoded in accel_300.py (was 0.15 → tightened 2026-05-11)
ACCEL_300_MIN_GAP_PCT_LONG = 0.35   # min EMA gap % for LONG (was 0.50 — too tight for current low-vol market)
ACCEL_300_MIN_GAP_PCT_SHORT = 0.35  # min EMA gap % for SHORT (was 0.50 — symmetric)
ACCEL_300_MIN_GAP_GROWTH_SHORT = -0.10  # allow slight gap narrowing for SHORT (was 0.06)
ACCEL_300_COOLDOWN_BARS   = 10   # dedup: only fire once per N bars per token+direction (was 12 → tightened 2026-05-11)
ACCEL_300_LOOKBACK_1M     = 700  # 1m prices to fetch per token (warmup + detection window)
ACCEL_300_ENABLED        = True   # RE-ENABLED 2026-09-11 — master switch for SHORT. NORMAL/EXTREME winning, HIGH blocked at 0.3x.
ACCEL_300_COOLDOWN_MIN    = 1    # minutes between signals per token+direction
ACCEL_300_REGIME_SLOPE_PCT = 0.05    # RE-RAISED 2026-08-25 — was 0.01%. SHORT signals blocked at 0.03-0.06% slopes.
ACCEL_300_SLOPE_WINDOW     = 20    # bars over which to compute regime slope (simple linear regression)
ACCEL_300_MIN_ATR_PCT      = 0  # disabled — backtest shows ATR alone can't separate winners from losers (overlap 0.07-0.25%)
ACCEL_300_STALE_BARS = 15   # max bars since EMA cross for LONG (was 25 — fresher signals, catch moves earlier)
ACCEL_300_STALE_BARS_SHORT = 15   # max bars since EMA cross for SHORT (was 25 — fresher signals)
ACCEL_300_STALE_LOOKBACK   = 400  # detection bar must be within N bars of latest bar — older = stale, skip
ACCEL_300_MARGINAL_ACCEL_BARS = 3   # bars_since_cross threshold — only enforce marginal acceleration check above this (fire early on breakout)
ACCEL_300_BARS_UNKNOWN      = 999  # sentinel value when cross_bar is unknown (not found)
ACCEL_300_BAR_GAP_THRESH_SEC = 150  # bar-to-bar gap guard: threshold = max(this, mean_gap + 3*std_gap) — skip if data gap exceeds this many seconds
ACCEL_300_STALE_GAP_DECAY_THRESHOLD = 0.50  # newest bar gap must be >= this fraction of signal bar gap (1.0 = no decay allowed, 0.5 = 50% decay allowed)
ACCEL_300_CROSS_LOOKBACK     = 100  # primary cross-bar search window: look this many bars back from signal bar (fallback searches to index 0)
# Token allowlist — only fire accel-300+ on tokens with >=50% historical WR
# (empty set = no filter, fire on all tokens)
ACCEL_300_TOKEN_ALLOWLIST = set()  # (empty set = no filter, fire on all tokens)
# Block accel-300+ if any of these co-signals are already present
ACCEL_300_BLOCK_COSIGS = {'ma-cross-5m+', 'pct-hermes+'}  # 16.7% / 35.7% WR

# ── Inverse Accel-300 (Mean Reversion) ───────────────────────────────────────
# Fires when price is overextended from EMA300 and starting to revert.
# Opposite of accel_300: SHORT when price far above EMA300 and falling,
# LONG when price far below EMA300 and rising.
# TUNED 2026-07-27: enter earlier (smaller gap), block overextended (max_gap),
# require stronger reversion confirmation. 0% WR on gap>=0.15% → cap at 0.8%.
INVERSE_ACCEL_300_MIN_GAP_PCT_LONG = 1.5    # min gap below EMA300 to fire LONG (was 2.0 — low-vol market needs lower threshold)
INVERSE_ACCEL_300_MIN_GAP_PCT_SHORT = 1.5   # min gap above EMA300 to fire SHORT (was 2.0 — same rationale)
# NOTE: inv-accel-300- is DISABLED (INVERSE_ACCEL_300_MINUS_ENABLED=False ) but still executing
# due to kill switch bypass bug (25th consecutive analysis). Gap raised to 5.0%
# as defense-in-depth — if signal fires despite kill switch, at least filter marginal entries.
INVERSE_ACCEL_300_REVERSION_BARS = 2          # min bars of gap narrowing (was 3 — reduce starvation, let signal fire sooner)
INVERSE_ACCEL_300_REVERSION_THRESHOLD = 0.05 # min gap narrowing % to confirm reversion (was 0.08 — lower threshold for more entries)
INVERSE_ACCEL_300_COOLDOWN_BARS = 15         # cooldown between signals per token+direction
INVERSE_ACCEL_300_LOOKBACK_1M = 700          # 1m prices to fetch per token
INVERSE_ACCEL_300_MAX_GAP_PCT = 5.0          # don't fire if gap is too extreme (RAISED to 5.0 — match MIN_GAP defense-in-depth)
# 1h trend filter: skip if price moved >0.5% against reversion direction in last hour
INVERSE_ACCEL_300_TREND_FILTER_PCT = 0.30    # max 1h move against reversion direction (was 0.50 — too lenient)
# ── Accel-300 Chop Filter (signals/accel_300.py) ─────────────────────────────────
# Suppress signals in choppy/ranging markets — all 3 conditions must be true to block
ACCEL_300_CHOP_CROSS_GAP_PCT   = 0.10  # gap at cross bar must be >= this
ACCEL_300_CHOP_EMA_ANGLE_PCT   = 0.04  # 50-bar EMA angle must be >= this
ACCEL_300_CHOP_AVG_GAP_PCT     = 0.50  # avg gap magnitude over 50 bars must be >= this
ACCEL_300_CHOP_LOOKBACK        = 50   # bars used for EMA angle and avg-gap chop checks

# ── Accel-300 Ultra-Fast Breakout (signals/accel_300.py) ──────────────────────
# Fires on high-velocity breakouts BEFORE persistence confirms the trend.
# Backtested: 78% WR, +1.60% avg PnL on STX (11 signals in 3 days).
ACCEL_300_BREAKOUT_ENABLED     = False  # SIGNAL REPORTER 2026-09-23 — 28.6% WR, -$0.12 (24h), ALL EXTREME. In NEVER_REENABLE.
ACCEL_300_BREAKOUT_VELOCITY    = 1.0    # min price move % in 5 bars (1.0% = fast breakout)
ACCEL_300_BREAKOUT_GAP_MIN     = 0.5    # min gap % from EMA60 (was 1.0 — too restrictive)
ACCEL_300_BREAKOUT_TREND_EMA   = 200    # LONG only above this EMA, SHORT only below
ACCEL_300_BREAKOUT_VOL_MULT    = 1.5    # volume must be > N * 20-bar average
ACCEL_300_BREAKOUT_COOLDOWN    = 8      # bars between signals per token (40min = 8 * 5m)
ACCEL_300_BREAKOUT_CONFIDENCE  = 80     # base confidence for breakout signals

# ── Velocity Ignition (FIX 2026-07-31) ────────────────────────────────────────
# Catches the FIRST strong momentum bar after EMA300 cross — enters 15-20 min
# earlier than persistence mode. Key for moves like MOVE 2026-07-31.
ACCEL_300_VELOCITY_IGNITION_ENABLED   = False  # DISABLED 2026-08-01 — 0% WR (10 trades), -$4.97 total. Fires on first bar spike that reverses.
ACCEL_300_VELOCITY_PLUS_ENABLED      = False # RE-ENABLED 2026-08-04 — signal diversity
ACCEL_300_VELOCITY_MINUS_ENABLED     = False # RE-ENABLED 2026-08-04 — signal diversity
ACCEL_300_VELOCITY_IGNITION_THRESHOLD = 1.5    # last bar must be > N x average bar change
ACCEL_300_VELOCITY_IGNITION_MIN_GAP   = 0.30   # min gap % from EMA300 (lower than persistence 0.50)
ACCEL_300_VELOCITY_IGNITION_MIN_GAP_GROWTH = 0.02  # gap must grow over 3 bars (positive = widening)
ACCEL_300_VELOCITY_IGNITION_MAX_CROSS_AGE  = 15    # cross must be within N bars (fresh move)

GAP_300_ENABLED          = False  # gap-300+ — 14.3% WR, -$1.52, worst active loser
GAP_300_PLUS_ENABLED      = False
GAP_300_MINUS_ENABLED     = False

# ── Pattern Scanner Toggles (pattern_scanner.py) ─────────────────────────────
PATTERN_FLAG_ENABLED       = False  # CEO 2026-08-04 — 0% WR, no edge, permanently disabled
PATTERN_MICRO_FLAG_ENABLED = False   # DISABLED 2026-08-02 — matches master flag
PATTERN_TRIANGLE_ENABLED   = False  # CEO 2026-08-04 — 0% WR, no edge, permanently disabled
PATTERN_WOLF_ENABLED       = False  # CEO 2026-08-05 — 0% WR (10 trades 7d), -$1.38. No edge found.
PATTERN_CHANNEL_ENABLED    = False   # DISABLED 2026-08-02 — matches master flag
MA_CROSS_ENABLED         = False   # ma_cross (short only historically)
MA_CROSS_PLUS_ENABLED     = False  # ma_cross+ — catastrophic losses
MA_CROSS_MINUS_ENABLED    = False  # CEO 2026-08-09 — all ma100-cross SHORT combos bleeding (-$0.84/7d)
MA_CROSS_5M_ENABLED       = False
MA_CROSS_5M_PLUS_ENABLED   = False  # ma_cross_5m+ — WR=19%, blocked in blacklist
MA_CROSS_5M_MINUS_ENABLED = False
TL_BREAK_ENABLED         = True   # RE-ENABLED 2026-09-11 — master switch for LONG/SHORT. Directional flags control per-regime.
ATR_COMPRESSION_ENABLED  = False  # CEO 2026-08-05 — 0% WR (48h). DISABLED.
# ── Coiled Spring (volume contraction pullback in bullish trend) ────────────────
# coiled_spring.py — LONG only. Catches volume dead zones during pullbacks
# in established bullish trends, entries near EMA support.
COILED_SPRING_ENABLED           = False   # KILLED 2026-10-01 — 30d: 21T 42.9%WR -$0.65. Loses in ALL regimes (EXTREME -$0.31, NORMAL -$0.11, HIGH -$0.23).
COILED_SPRING_PLUS_ENABLED      = False   # KILLED 2026-09-06 15:07 UTC — 5T last hour 0%WR -$0.70. Kill criteria met.
COILED_SPRING_MINUS_ENABLED     = False   # SHORT not implemented (pattern is LONG-only)
COILED_SPRING_COOLDOWN_MINUTES  = 15      # per-token cooldown between fires
COILED_SPRING_ALLOWED_REGIMES   = ['NORMAL']  # only trade in NORMAL regime (71% WR in NORMAL, 20-40% in others)
# Detection parameters
COILED_SPRING_LOOKBACK          = 500     # 5m candles to load
COILED_SPRING_MIN_IMPULSE_PCT   = 0.0     # min % move from swing low to confirm impulse — disabled for now
COILED_SPRING_COIL_MIN_BARS     = 4       # min consecutive bars with vol < threshold
COILED_SPRING_COIL_VOL_RATIO_MAX = 0.65   # volume must be below this fraction of 20-bar avg
COILED_SPRING_COIL_ATR_PCT_MAX  = 0.45    # ATR% must be below this (volatility compressed) — tightened from 0.55
COILED_SPRING_RSI_MIN           = 30      # RSI sweet spot lower bound
COILED_SPRING_RSI_MAX           = 50      # RSI sweet spot upper bound
COILED_SPRING_ENTRY_RSI_MAX     = 65      # don't enter if RSI > this at execution time — prevents late entries
COILED_SPRING_MAX_ENTRY_DELAY   = 30      # don't enter if signal is > this many minutes old
COILED_SPRING_RSI_TRIGGER_MIN   = 45      # RSI must be above this in trigger mode
COILED_SPRING_RSI_BONUS_MIN     = 35      # RSI bonus sweet spot lower bound
COILED_SPRING_RSI_BONUS_MAX     = 45      # RSI bonus sweet spot upper bound
COILED_SPRING_MIN_CONDITIONS    = 5       # minimum conditions (of 6) that must pass
COILED_SPRING_MIN_COIL_FALLBACK = 3       # fallback coil bars requirement
COILED_SPRING_TRIGGER_VOL_RATIO = 2.0     # breakout bar volume vs 20-bar avg
COILED_SPRING_TRIGGER_BODY_PCT  = 0.5     # min body % of trigger candle
# Risk management
COILED_SPRING_SL_ATR_MULT       = 1.5     # stop loss = entry - (ATR * multiplier)
COILED_SPRING_TP_ATR_MULT       = 4.0     # take profit = entry + (ATR * multiplier)
# Confidence
COILED_SPRING_CONF_BASE         = 72      # base confidence — competitive with range_breakout(70), engulfing(75)
COILED_SPRING_CONF_FLOOR        = 60      # min confidence (signals below this are dropped)
COILED_SPRING_CONF_CAP          = 88      # max confidence (system ceiling)
COILED_SPRING_CONF_VOL_SPIKE_MAX = 16     # bonus for volume spike magnitude
COILED_SPRING_CONF_RSI_BONUS_MAX = 8      # bonus for ideal RSI zone (35-45)
COILED_SPRING_CONF_STRUCT_MAX   = 8       # bonus for clean HH/HL structure
COILED_SPRING_CONF_DEEP_COIL_MAX = 8      # bonus for sustained coil (5+ bars)
COILED_SPRING_CONF_EMA_ALIGN_BONUS = 4    # bonus for full EMA alignment (9>21>50)
# Additional detection parameters
COILED_SPRING_MIN_BARS          = 60      # minimum candles required for detection
COILED_SPRING_SWING_LOOKBACK    = 100     # max lookback for swing low detection
COILED_SPRING_COIL_SCAN_RANGE   = 8       # bars to scan back for coil detection
COILED_SPRING_ATR_TREND_THRESH  = 0.85    # ATR trend ratio threshold (declining = compressed)
COILED_SPRING_EMA_PROX_ATR_MULT = 1.0     # price within this * ATR of EMA = at support — tightened from 1.5
COILED_SPRING_MAX_PRICE_ABOVE_EMA21 = 0.75  # max % above EMA21 allowed — prevents buying into resistance
COILED_SPRING_VOL_MODE_THRESH   = 1.0     # volume ratio below this = coil mode candidate
COILED_SPRING_VOL_BONUS_MULT    = 5       # volume spike bonus multiplier
COILED_SPRING_DEEP_COIL_BARS    = 5       # bar count for "deep coil" bonus
COILED_SPRING_DEEP_COIL_BONUS   = 10      # confidence bonus for deep coil
COILED_SPRING_STRUCT_BASE       = 5       # structure bonus base
COILED_SPRING_STRUCT_PER_LOW    = 2       # structure bonus per additional swing low
COILED_SPRING_PRICE_AGE_MAX     = 10      # max price age in minutes before skipping
COILED_SPRING_RSI_FALLBACK      = 50      # RSI fallback when None (neutral)
COILED_SPRING_ATR_FALLBACK_PCT  = 0.005   # ATR fallback as fraction of price when None

# ── Coiled Spring Trigger (volume-confirmed variant) ───────────────────────────
# coiled_spring_trigger.py — fires ONLY on volume spike after coil setup
COILED_SPRING_TRIGGER_LONG_ENABLED = False   # SIGNAL REPORTER 2026-09-07 — 13T/24h 38.5% WR -$0.62, 5 consecutive losses. Main coil-spring+ already killed 2026-09-06.
COILED_SPRING_TRIGGER_LONG_PLUS_ENABLED = False  # SIGNAL REPORTER 2026-09-07 — variant of killed coil-spring+. 5 consecutive losses.
COILED_SPRING_TRIGGER_LONG_COOLDOWN_MINUTES = 15
COILED_SPRING_TRIGGER_LONG_CONF_BASE = 80      # higher base — volume confirmation = higher conviction
COILED_SPRING_TRIGGER_LONG_CONF_FLOOR = 70     # floor still high — this is a quality signal
COILED_SPRING_TRIGGER_LONG_CONF_CAP = 92       # can go higher than coil variant
COILED_SPRING_TRIGGER_LONG_RSI_BONUS_MIN = 35  # RSI bonus sweet spot lower bound
COILED_SPRING_TRIGGER_LONG_RSI_BONUS_MAX = 45  # RSI bonus sweet spot upper bound

# ── Per-Direction Signal Killswitches ─────────────────────────────────────────
# For each signal: _PLUS_ENABLED controls LONG, _MINUS_ENABLED controls SHORT.
# Default True so existing signals continue working. Set False to block one direction.
ATR_COMPRESSION_PLUS_ENABLED   = True    # atr_compression+ LONG
ATR_COMPRESSION_MINUS_ENABLED  = True    # atr_compression- SHORT
EMA9_SMA20_ENABLED       = False
EMA9_SMA20_PLUS_ENABLED         = False    # ema9_sma20+ LONG
EMA9_SMA20_MINUS_ENABLED        = True    # ema9_sma20- SHORT
EXHAUSTION_ENABLED       = False
EXHAUSTION_PLUS_ENABLED        = False    # exhaustion+ LONG
EXHAUSTION_MINUS_ENABLED       = True    # exhaustion- SHORT
GUPPY_ENABLED            = False
GUPPY_PLUS_ENABLED             = False   # guppy+ LONG
GUPPY_MINUS_ENABLED            = False   # guppy- SHORT
HH_HL_ENABLED            = True    # HH/HL v2 Structure Sniper — multi-confluence market structure
HH_HL_PLUS_ENABLED            = True    # hh-hl+ LONG (breakout in HH/HL uptrend)
HH_HL_MINUS_ENABLED           = True    # hh-hl- SHORT (breakout in LH/LL downtrend)
HH_HL_CHOCH_ENABLED           = True    # CHoCH reversal signals (separate from breakout/pullback)
HH_HL_CHOCH_PLUS_ENABLED      = True    # choch+ bullish flip (LH_LL→HH_HL)
HH_HL_CHOCH_MINUS_ENABLED     = True    # choch- bearish flip (HH_HL→LH_LL)
MA300_CANDLE_ENABLED     = False
MA300_CANDLE_PLUS_ENABLED     = False    # ma300_candle_confirm+ LONG
MA300_CANDLE_MINUS_ENABLED   = True    # ma300_candle_confirm- SHORT
MACD_ACCEL_ENABLED       = False
MACD_ACCEL_PLUS_ENABLED       = False    # macd_accel+ LONG
MACD_ACCEL_MINUS_ENABLED      = True    # macd_accel- SHORT
# ── MACD Divergence (5m pivot divergence) ─────────────────────────────────────
# macd_divergence.py — detects price/MACD histogram pivot divergence on 5m candles
MACD_DIVERGENCE_ENABLED          = False   # master kill-switch — BOTH DIRECTIONS DEAD (PLUS CEO 2026-08-23, MINUS reporter 2026-08-31)
MACD_DIVERGENCE_PLUS_ENABLED     = False   # CEO KILLED 2026-08-23 — 4T/7d 25% WR -$0.40. Dead signal, no edge.
MACD_DIVERGENCE_MINUS_ENABLED    = False   # KILLED 2026-08-31 signal_reporter — 24h 5T/20%WR/-$0.35. 7d negative PnL despite57% WR (bad R:R).
MACD_DIV_FAST                    = 12      # MACD fast EMA period
MACD_DIV_SLOW                    = 26      # MACD slow EMA period
MACD_DIV_SIGNAL_PERIOD           = 9       # MACD signal line period
MACD_DIV_SWING_LOOKBACK          = 5       # bars on each side to confirm a pivot (5m needs wider window)
MACD_DIV_MIN_PIVOT_DIST          = 10      # minimum bars between two pivots (50min for 5m candles)
MACD_DIV_MIN_PRICE_CHANGE_PCT    = 0.01    # minimum price change between pivots (1%)
MACD_DIV_MIN_HIST_SLOPE          = 0.0     # minimum histogram slope for confirmation
MACD_DIV_LOOKBACK_BARS           = 100     # 5m candles to fetch (~8h of data)
MACD_DIV_CONF_BASE               = 72      # base confidence (counter-trend = lower base)
MACD_DIV_CONF_FLOOR              = 60      # min confidence
MACD_DIV_CONF_CAP                = 88      # max confidence (system ceiling)
MACD_DIV_STRONG_PRICE_PCT        = 0.03    # strong divergence: >3% price change
MACD_DIV_STRONG_HIST_RATIO       = 0.5     # strong divergence: >50% hist recovery/decline
MACD_DIV_MEDIUM_PRICE_PCT        = 0.015   # medium divergence: >1.5% price change
MACD_DIV_MEDIUM_HIST_RATIO       = 0.3     # medium divergence: >30% hist recovery/decline
MACD_DIV_RSI_FLOOR               = 40      # don't SHORT when RSI 5m < 40 (oversold = bounce risk)
R2_REV_ENABLED           = False  # r2_rev — blocked in blacklist
R2_REV_PLUS_ENABLED           = False   # r2_rev+ LONG
R2_REV_MINUS_ENABLED          = False   # r2_rev- SHORT
R2_TREND_ENABLED         = True   # master kill switch for r2_trend SHORT
R2_TREND_SHORT_ENABLED   = True   # RE-ENABLED 2026-08-20 — RSI inversion fix + MIN_SLOPE enforcement + threshold tightening. CEO_PROTECTED
R2_TREND_SHORT_MIN_SLOPE    = -0.003  # maximum slope % (negative = downtrend) — LEGACY, now overridden by normalized check
R2_TREND_SHORT_MIN_SLOPE_PCT = 0.0001  # minimum slope magnitude as % of price per candle (0.01%) — normalized, fair across all price levels
R2_TREND_SHORT_MIN_R2       = 0.70    # minimum R² threshold (raised from 0.60 — match LONG, filter weak trends)
R2_TREND_SHORT_MIN_RSI      = 30      # min RSI — don't short when oversold (bounce risk). FIXED: was MAX_RSI=65 (inverted, blocked best short setups)
R2_TREND_SHORT_MIN_SPEED    = 30      # min speed percentile — require downward momentum
R2_TREND_SHORT_MIN_BB_POS   = 0.15    # min BB position — don't short at band bottom (bounce risk)
R2_TREND_SHORT_BLOCK_STALE  = True    # block signals on stale tokens
R2_TREND_SHORT_MAX_ACCEL    = 0.005   # block SHORT when price_acceleration > this (overextended)
R2_TREND_SHORT_MIN_PRE_MOVE = 0.0     # min pre-entry move % — block SHORT when price rising before entry
R2_TREND_SHORT_MIN_BARS     = 3       # min bars since trend started — raised from 2, match LONG (2 = fading moves)
SHORT_NEUTRAL_BLOCK_ENABLED = True    # CEO 2026-08-22 — block SHORT in NEUTRAL regime (0% WR, -1.12/7d). No SHORT edge in flat market.
LONG_NEUTRAL_BLOCK_ENABLED  = True    # CEO 2026-09-02 — block LONG in NEUTRAL regime (399T/7d -$2.33, ALL LONG signals bleed). No LONG edge in flat chop.
# ── LONG-BIAS-ABOVE SHADOW (brain_auditor #364, 2026-12-10) ──────────────────
# LOG-ONLY counterfactual: LONG when token 4h = LONG_BIAS AND BTC ema300_position
# = ABOVE. 30d cohort 60T net -2.33 WR 38.3%, 5/5 consecutive negative ISO weeks
# (binom p=0.031), blocks only 12.7% of 30d LONG winners; full LONG_BIAS LONG
# cohort 107T -3.57 (6/6 neg wks, Fisher p=0.035 vs other LONG). BELOW subset
# won (51.7% WR) so it is NOT a blanket long block. Crash-month confounder not
# ruled out -> SHADOW ONLY (BTC_REGIME_ALIGN pattern). True = log WOULD-BLOCK
# lines in signal_compactor, ZERO deny. Flip to enforce ONLY via CEO after 7d
# shadow review with same-sign hold. Revert: set False (log line disappears).
LONG_BIAS_ABOVE_SHADOW = True
# ── LONG-BIAS-ABOVE ENFORCE (CEO GO, consult 20261217T232917Z, 2026-12-17) ────
# DENY (block the LONG at signal_compactor's approval layer) when token 4h
# regime = LONG_BIAS AND BTC continuum ema300_position = ABOVE. Same shape as
# the sibling blocked@approval gates at that layer: 🚫 log + tombstone
# ('long-bias-above') + continue. LONG only — SHORT untouched.
# CEO decision-table row 1 (P&L status verdict 20261217T232917Z): "CEO:
# LONG-BIAS-ABOVE ENFORCE (4/4 bars), biggest lever ~=+$0.32/day, ships with
# one decision." Bars = brain_auditor packet #392 (2026-12-17 00:46Z), 4/4
# PRE-REG PASS: (a) 1385 WOULD-BLOCK lines >=30; (b) same-sign negative 7d n=7
# -0.32 / 14d n=31 -1.75 / 30d n=61 -3.13; (c) winner-kill 7d 6.7% / 14d 10.6%
# / 30d 11.3% all <=20%; (d) crash-month 5/5 neg ISO weeks + 10d/21d
# sub-windows negative. Ex-dead gate 30d n=39 -1.39 still negative. Expected
# ~+$0.32/day while winner-kill <=20%. NOT a blanket long block (BELOW subset
# won 51.7% WR) — condition is label + mean-position specific.
# Nested UNDER LONG_BIAS_ABOVE_SHADOW: shadow flag False disables log AND
# deny (one-switch fail-safe). Shadow line still logs in both modes.
# REVERT: set this False -> shadow-only WOULD-BLOCK log resumes, zero deny.
LONG_BIAS_ABOVE_ENFORCE = True
# ── LONG in BTC-TRANSITIONING SHADOW (brain_auditor #367, 2026-12-11) ────────
# LOG-ONLY counterfactual: LONG while BTC continuum regime == TRANSITIONING
# (continuum_context.get_btc_regime: |momentum| > 0.6 = BTC score moving fast,
# direction unclear — i.e. BTC whipping, alts get run over).
# Evidence (PG, pnl_usdt GROSS, btc_regime written at signal creation by
# signal_schema.py:2380 from the SAME continuum_context source the gate reads):
#   30d LONG|TRANSITIONING  n=82 gross -$3.87 WR 42.7% arm 43.9% (47 distinct tokens,
#       max 8/token = not a token artifact)
#     vs other LONG         n=241 gross +$2.30 WR 58.1% arm ~55%  Fisher p=0.0206
#   windows all same-sign: 7d -$1.56 (24T, 33.3%) · 14d -$2.16 (49T, 42.9%) · 30d -$3.87
#   split-half same-sign:  d1-15 -$2.65 (58T) · d16-30 -$1.22 (24T) — NOT crash-only
#   5/5 consecutive ISO weeks negative (-0.36/-0.89/-1.00/-1.02/-0.60)
#   robust to the killed signal: ex-pump-chain+ 65T -$2.91 WR 44.6%
#   DIRECTION-SPECIFIC: SHORT|TRANSITIONING 50T -$0.14 WR 58.0% = neutral, so this
#       is a LONG x fast-BTC interaction, not a "TRANSITIONING is bad" main effect
# fk (30d LONG winners blocked): 35/175 = 20.0% (7d 16.7% / 14d 19.6% — both under
#   the 20% bar) -> clears shadow-first, NOT an enforce bar.
# CAVEAT recorded honestly: selected from a 12-cell direction x regime scan, so the
#   unadjusted p=0.021 would NOT survive Bonferroni(12)=0.0042. Mitigations: a-priori
#   mechanism, 5/5 weeks, both split-halves, direction-specific, n=82>=20. Resolved
#   by shipping LOG-ONLY (automatic-implementation shadow->enforce), never by blocking.
# No prior art: 0 hits in hermes_constants / signal_compactor for TRANSITIONING;
#   session brain 5 hits, none about a LONG-TRANSITIONING gate (oldest is the
#   OPPOSITE complaint, risk-budget 2026-10-21 "trend filter blocks LONG in bullish").
# True = log [LONG-BTC-TRANS-SHADOW] WOULD-BLOCK in signal_compactor, ZERO deny,
#   fail-open try/except. Flip to enforce ONLY via CEO after a 7d shadow review
#   with same-sign hold + fk re-measure. Revert: set False (log line disappears).
# KILLED at FORMAL deadline read brain_auditor #394 2026-12-17: pre-reg rule
#   "KILL if 7d still positive OR fk>25%" — 7d TRANS 13T +0.07 vs OTHER 56T
#   -0.59 (2nd consecutive positive read), fk 7d 19.4% (under bar), post-shadow
#   cohort TRANS 12T +0.04 while BULL_TREND 29T -1.02 bleeds (wrong cell).
#   Log-only ever, zero deny. Reopen = NEW pre-reg entry, not this flag.
LONG_BTC_TRANSITIONING_SHADOW = False
# ── rider HIGH-vol SHADOW (brain_auditor #380, 2026-12-13) ───────────────────
# LOG-ONLY counterfactual: btc-pump-rider+ fires while ATR regime == HIGH.
# Evidence (PG, pnl_usdt GROSS; net-of-fee = gross - fees JSON fee_total):
#   30d rider|HIGH  n=27 25 tokens WR 44.4% gross -0.93 fees 0.28 NET -1.21
#     arm 12/27=44.4% -> armed 12T 100% +0.58 / unarmed 15T 0% -1.51 (bimodal,
#     same arm-fate signature as rider overall)
#     losers: hard_max_loss 11 (-1.06) / cut-loser 2 / stale 1 / atr_sl 1 = chop exits
#   vs rider other-regimes 30d 61T NET +1.06  -> blocking flips rider overall
#     from NET -0.15 (fee victim: gross +0.87 / fees 1.02) to NET +1.06
#   windows all same-sign: 7d -0.70 (9T 22.2%) / 14d -0.92 (20T 45.0%) / 30d -1.21
#   split-half same-sign: older-15d -0.30 (6T) / newer-15d -0.91 (21T)
#   4/4 consecutive ISO weeks negative: -0.18 / -0.12 / -0.22 / -0.70
#   Fisher vs other-rider: 12W15L vs 45W16L, p=0.0145
#   fk (rider 30d winners blocked): 12/57 = 21.1% -> MARGINALLY OVER the 20% bar
#   NO impact on the validated cell: ('btc-pump-rider+','EXTREME','LONG') is a
#     different regime; EXTREME rider 30d 53T 77.4% NET +1.25 untouched.
# CAVEAT recorded honestly: selected from a ~64-cell signal x regime x direction
#   scan, so unadjusted p=0.0145 would NOT survive Bonferroni. Older split-half
#   is only n=6. Absolute materiality +1.21/30d is modest.
# Prior art: amplify-rider-high-widen-counterfactual REJECTED 2026-12-09 #361 —
#   that was the OPPOSITE lever (add HIGH to the validated EXTREME cell); this is
#   the block direction, no prior art found (session brain 0 hits, constants grep
#   0 hits for a rider HIGH gate).
# True = log [RIDER-HIGH-SHADOW] WOULD-BLOCK in signal_compactor, ZERO deny,
#   fail-open try/except. Flip to enforce ONLY via CEO after a 7d shadow review
#   with same-sign hold + fk re-measure <=20%. Revert: set False (log disappears).
RIDER_HIGH_VOL_SHADOW = True
ACCEL_300_V3_SHORT_EXTREME_BLOCK = True  # 2026-09-07 — block v3 SHORT in EXTREME (42% WR, -$0.34). No SHORT edge in extreme volatility.
ACCEL_300_V3_SHORT_FLAT_BLOCK = True     # 2026-09-07 — block v3 SHORT in FLAT (33% WR). No SHORT edge in flat market.
ACCEL_300_V3_LONG_EXTREME_BLOCK = True   # 2026-09-07 — block v3 LONG in EXTREME (42% WR, -$0.96). No LONG edge in extreme volatility.
ACCEL_300_V3_LONG_FLAT_BLOCK = True      # 2026-09-07 — block v3 LONG in FLAT (33% WR). No LONG edge in flat market.
ACCEL_300_MINUS_FLAT_BLOCK = True        # 2026-09-12 — block original SHORT in FLAT (17% WR, 1W/5L). No SHORT edge in flat market.
R2_TREND_LONG_ENABLED        = True    # RE-ENABLED 2026-09-09 — HIGH only (68% WR). EXTREME blocked (trend-following too risky in storms). NORMAL blocked via volatility_gate_v2.
R2_TREND_LONG_MIN_SLOPE     = 0.003   # minimum slope (absolute) to fire — LEGACY, now overridden by normalized check
R2_TREND_LONG_MIN_SLOPE_PCT = 0.0001  # minimum slope as % of price per candle (0.01%) — normalized, fair across all price levels
R2_TREND_LONG_MIN_R2        = 0.70    # minimum R² threshold (raised from 0.60 — filter weaker trends)
R2_TREND_LONG_MAX_RSI       = 75      # max RSI — don't buy overbought (chasing)
R2_TREND_LONG_MIN_RSI       = 20      # min RSI — don't buy when oversold (falling knife risk). Losers avg RSI=27, winners avg RSI=58. RSI>=20 blocks 17/42 losses, 0/77 wins.
R2_TREND_LONG_MIN_SPEED     = 30      # min speed percentile — require some momentum
R2_TREND_LONG_MAX_BB_POS    = 0.85    # max BB position — don't chase at band top
# MIN_BB_POS REMOVED 2026-09-01 — signal's edge is catching pullbacks (low BB entries)
# Last 7 days: MIN_BB=0.10 blocked 5W/2L, hurting WR by 13%. Winners have low BB.
R2_TREND_LONG_BLOCK_STALE   = True    # block signals on stale tokens (no momentum)
R2_TREND_LONG_MAX_ACCEL    = 0.005   # block LONG when price_acceleration > this (overextended, about to reverse)
R2_TREND_LONG_MIN_PRE_MOVE = 0.3     # min pre-entry move % — block LONG when price dropping before entry (dead-cat bounces). RAISED 2026-08-19 from 0.2 — r2-trend-long3 11T/7d ATR_SL avg MFE +0.12% (dead-cat bounces peaking 0.12% then stopping out). Winners peak 0.65%. RAISED 2026-08-18 from 0.1. RAISED 2026-08-15 from 0.0.

# ── R2 Trend V2 LONG (independent copy for separate tuning) ──────────────
# r2_trend_v2_long.py — R² trend confirmation v2, independent from r2_trend_long
R2_TREND_V2_LONG_ENABLED        = True   # master kill-switch
R2_TREND_V2_LONG_MIN_SLOPE_PCT = 0.0001  # minimum slope as % of price per candle (0.01%) — normalized
R2_TREND_V2_LONG_MIN_R2        = 0.70    # minimum R² threshold (confirmed trend)
R2_TREND_V2_LONG_MAX_RSI       = 75      # max RSI — don't buy overbought
R2_TREND_V2_LONG_MIN_RSI       = 20      # min RSI — don't buy when oversold (falling knife risk)
R2_TREND_V2_LONG_MIN_SPEED     = 30      # min speed percentile — require some momentum
R2_TREND_V2_LONG_MAX_BB_POS    = 0.85    # max BB position — don't chase at band top
R2_TREND_V2_LONG_BLOCK_STALE   = True    # block signals on stale tokens
R2_TREND_V2_LONG_MAX_ACCEL     = 0.005   # block LONG when price_acceleration > this
R2_TREND_V2_LONG_MIN_PRE_MOVE  = 0.3     # min pre-entry move % — block LONG when price dropping
R2_TREND_V2_LONG_MAX_GAP300    = 0.50    # max gap from EMA300 (%) — don't LONG when extended
R2_TREND_V2_LONG_MIN_R2_RISE   = 0.05    # min R² rise for transition detector

# ── Trendline Bounce LONG (buys bounces off ascending trendlines) ──────────
# trendline_bounce_long.py — ascending trendline acts as dynamic support
# Thesis: price pulls back to validated trendline, buyers defend, price bounces
# Backtest (BTC 1H Sep 20-Oct 5): 4T/100% WR, R:R=18.57:1, MFE=+1.04%, MAE=-0.06%
TRENDLINE_BOUNCE_LONG_ENABLED = True           # master kill-switch
TRENDLINE_BOUNCE_LONG_MIN_R2 = 0.50            # min R² for valid trendline (linear regression)
TRENDLINE_BOUNCE_LONG_MIN_TOUCHES = 2          # min swing low touches to validate trendline
TRENDLINE_BOUNCE_LONG_MAX_DEVIATION_PCT = 0.3  # max deviation from trendline (%)
TRENDLINE_BOUNCE_LONG_MAX_DEVIATION_ATR_K = 0.5  # max deviation as multiple of ATR%
TRENDLINE_BOUNCE_LONG_MIN_VOLUME_RATIO = 1.0   # min volume/avg volume for bounce confirmation
TRENDLINE_BOUNCE_LONG_SWING_WINDOW = 3         # swing low detection window (candles each side)
TRENDLINE_BOUNCE_LONG_LOOKBACK_CANDLES = 100   # 1h candles to analyze (~4 days)
TRENDLINE_BOUNCE_LONG_MIN_CANDLES = 50         # minimum candles required
TRENDLINE_BOUNCE_LONG_STALENESS_SEC = 5400     # 90 min — 1h candles update hourly

# ── EMA300 Dip LONG (buys dips to EMA300 during confirmed uptrends) ──────────
# ema300_dip_long.py — catches shallow pullbacks in strong uptrends
EMA300_DIP_LONG_ENABLED = False          # DISABLED 2026-09-15 — 20% WR, 5T/7d, -$0.55. Catches falling knives in HIGH volatility.
EMA300_DIP_LONG_EMA_PERIOD = 300          # EMA period
EMA300_DIP_LONG_MAX_DIST_PCT = 0.5        # max distance from EMA300 (%) — tightened from 0.6
EMA300_DIP_LONG_MIN_DIST_PCT = 0.3        # min distance from EMA300 (%) — require meaningful dip, not noise
EMA300_DIP_LONG_MIN_RSI = 15              # min RSI — don't buy crashes
EMA300_DIP_LONG_MAX_RSI = 38              # max RSI — loosened from 35
EMA300_DIP_LONG_MIN_TREND_STRENGTH = 85   # min % of last 100 candles above EMA300 — tightened from 75, R:R was 0.39:1
EMA300_DIP_LONG_MIN_EMA_SLOPE = 0.0       # min EMA300 slope (%) — require positive slope, no falling EMA entries
EMA300_DIP_LONG_MIN_BTC_TREND = 0.5       # min BTC 1h trend (%) — only buy when BTC supporting, not crashing
EMA300_DIP_LONG_COOLDOWN = 15             # cooldown between entries (candles = 15 min)
EMA300_DIP_LONG_TP_PCT = 1.0              # take profit (%)
EMA300_DIP_LONG_SL_PCT = 1.5              # stop loss (%)
# Backtest: 52 trades, 63.5% WR (33W/19L). With MIN_DIST>=0.3% + BTC>0.5%: 75% WR (12W/4L)
# Optimal: TP 1.0% / SL 1.5% on tokens with 70%+ candles above EMA300
# Balanced: loosened from strict (0.5/35/80/60) for more signals, still tighter than original
# ── EMA300 Dip SHORT (sells rallies to EMA300 during confirmed downtrends) ──────────
# ema300_dip_short.py — catches shallow rallies in strong downtrends
EMA300_DIP_SHORT_ENABLED = False      # DISABLED 2026-09-09 — 24T, 41.7% WR, NO winning regime (HIGH 42%, NORMAL 42%). Kill correct.
EMA300_DIP_SHORT_EMA_PERIOD = 300     # EMA period
EMA300_DIP_SHORT_MAX_DIST_PCT = 0.5   # max distance from EMA300 (%) — same as LONG
EMA300_DIP_SHORT_MIN_RSI = 65         # min RSI — must be overbought
EMA300_DIP_SHORT_MAX_RSI = 85         # max RSI — don't short extreme overbought
EMA300_DIP_SHORT_MIN_TREND_STRENGTH = 85  # min % of last 100 candles below EMA300
EMA300_DIP_SHORT_MAX_EMA_SLOPE = 0.0   # max EMA300 slope (%) — must be negative (downtrend). -0.1 killed 5/7 winners.
EMA300_DIP_SHORT_MIN_CONSEC_BELOW = 20  # min candles price stayed below EMA300 — confirms sustained downtrend, not just crossed below
EMA300_DIP_SHORT_COOLDOWN = 15        # cooldown between entries (candles = 15 min)
EMA300_DIP_SHORT_TP_PCT = 1.0         # take profit (%)
EMA300_DIP_SHORT_SL_PCT = 1.5         # stop loss (%)
EMA300_DIP_SHORT_MAX_CROSSINGS = 10   # max EMA crossings in 100 bars — block chop (was unlimited)
EMA300_DIP_SHORT_MIN_DIST_PCT = 0.3   # min distance from EMA300 (%) — require meaningful rally, not noise
EMA300_DIP_SHORT_MIN_BTC_TREND = 0.5  # min BTC 1h trend (%) — only SHORT when BTC supporting downtrend
# Mirror of LONG signal: sell rallies to EMA300 in downtrends
# ── EMA300 Breakthrough (price crashes through EMA300 with momentum) ──────
# ema300_breakthrough.py — 15m timeframe, confirms breakout with strong candle
EMA300_BREAKTHROUGH_ENABLED = True
EMA300_BREAKTHROUGH_PLUS_ENABLED = True      # LONG (reversal through EMA300 upward)
EMA300_BREAKTHROUGH_MINUS_ENABLED = True     # SHORT (trend continuation through EMA300 downward)
EMA300_BREAKTHROUGH_EMA_PERIOD = 300         # EMA period
EMA300_BREAKTHROUGH_MIN_BODY_RATIO = 0.70    # min body / range ratio (strong candle)
EMA300_BREAKTHROUGH_MIN_GAP_PCT = 0.30       # min gap at close after breakout (%)
EMA300_BREAKTHROUGH_PRE_MOVE_WINDOW = 5      # bars to measure pre-move
EMA300_BREAKTHROUGH_PRE_MOVE_SHORT = -2.0    # max pre-move for SHORT (price was falling)
EMA300_BREAKTHROUGH_PRE_MOVE_LONG = -2.0     # max pre-move for LONG (reversal from decline)
EMA300_BREAKTHROUGH_MIN_ATR_PCT = 0.15       # min ATR% (avoid ultra-low-vol noise)
EMA300_BREAKTHROUGH_COOLDOWN = 30            # minutes between signals per token
EMA300_BREAKTHROUGH_CONF_BASE = 75
EMA300_BREAKTHROUGH_CONF_CAP = 88
# Backtest: SHORT 80% WR (15T), LONG 61% WR (54T) with pre_move < -2% + body>70% + gap>0.3%
# ── Slow Grind SHORT (catches gradual downtrends with low volatility) ──────
# slow_grind_short.py — detects grinding declines (GMT, HBAR patterns)
SLOW_GRIND_SHORT_ENABLED = False   # CEO 2026-09-04 — 15T/30d 33.3% WR -$0.81. ALL losers. NEVER_REENABLE.
SLOW_GRIND_SHORT_MIN_R2 = 0.30    # minimum R² threshold (was 0.40, lowered to catch trends even earlier)
SLOW_GRIND_SHORT_MIN_SLOPE_PCT = 0.0005  # minimum slope magnitude as % of price per candle (0.05%, was 0.02%)
SLOW_GRIND_SHORT_MAX_ATR_PCT = 0.8  # max ATR% — grinding = low volatility, not spiking
SLOW_GRIND_SHORT_RSI_MIN = 30      # min RSI — was 35, lowered to catch trends earlier (RSI often oversold in grinds)
SLOW_GRIND_SHORT_RSI_MAX = 45      # max RSI — don't short when momentum fading (was 55, BCH had RSI=62.8 at entry)
SLOW_GRIND_SHORT_MIN_EMA_SEPARATION = 0.2  # min % separation below EMA50 (was 0.1, require stronger bearish alignment)
SLOW_GRIND_SHORT_MAX_PRE_ENTRY_MOVE_PCT = 0.15  # max % price can rise from 10-bar low before entry (block chasing)
SLOW_GRIND_SHORT_REQUIRE_NEGATIVE_5M_VEL = True  # require 5m velocity negative (don't short into strength)
SLOW_GRIND_SHORT_MAX_DECLINE_FROM_HIGH_PCT = 3.0  # max % decline from 60-bar high (was 1.5, raised to catch CHIP/SUSHI-style grinds)
SLOW_GRIND_SHORT_CONF_BASE = 65    # base confidence
SLOW_GRIND_SHORT_CONF_CAP = 88     # max confidence (system ceiling)
SLOW_GRIND_SHORT_COOLDOWN_HOURS = 3  # per token cooldown
SLOW_GRIND_SHORT_R2_BONUS_MAX = 15   # max R² bonus in confidence scoring
SLOW_GRIND_SHORT_SLOPE_BONUS_MAX = 10  # max slope bonus in confidence scoring
SLOW_GRIND_SHORT_SLOPE_NORM = 0.001  # slope normalization factor (0.1%)
SLOW_GRIND_SHORT_EMA_BONUS_MAX = 10  # max EMA separation bonus
SLOW_GRIND_SHORT_EMA_NORM = 0.5    # EMA separation normalization factor (0.5%)
SLOW_GRIND_SHORT_ATR_LOW_THRESHOLD = 0.3  # ATR% below this gets bonus (pure grind)
SLOW_GRIND_SHORT_ATR_LOW_BONUS = 5   # bonus for low ATR
SLOW_GRIND_SHORT_RSI_OVERSOLD_PENALTY_THRESHOLD = 40  # RSI below this gets penalty
SLOW_GRIND_SHORT_RSI_OVERSOLD_PENALTY = 5  # penalty for oversold RSI

# ── slow_grind_long (steady uptrend detector) ──────────────────────────────
# slow_grind_long.py — catches slow, grinding uptrends with low volatility
SLOW_GRIND_LONG_ENABLED = False             # ORCHESTRATOR 2026-09-07 — 10T/24h 10% WR -$1.42. NEVER_REENABLE.
SLOW_GRIND_LONG_MIN_R2 = 0.45              # minimum R² for trend quality
SLOW_GRIND_LONG_MIN_SLOPE_PCT = 0.00025    # minimum slope % per bar (uptrend) — raised from 0.0002
SLOW_GRIND_LONG_MAX_ATR_PCT = 1.0          # maximum ATR% (low vol = grind)
SLOW_GRIND_LONG_RSI_MIN = 45               # RSI floor (not oversold)
SLOW_GRIND_LONG_RSI_MAX = 85               # RSI ceiling (raised to 85 to allow strong trends)
SLOW_GRIND_LONG_MIN_EMA_SEPARATION = 0.1   # minimum % above EMA50
SLOW_GRIND_LONG_CONF_BASE = 72             # base confidence
SLOW_GRIND_LONG_CONF_CAP = 88              # max confidence (system ceiling)
SLOW_GRIND_LONG_COOLDOWN_HOURS = 0.25      # 15min cooldown
SLOW_GRIND_LONG_R2_WINDOW = 20             # bars for R² regression (longer for steady trends)

# ── trend_ride_long (established uptrend + momentum) ──────────────────────
# trend_ride_long.py — rides established uptrends with RSI 50-70 momentum zone
# Backtested 30d (signal-time RSI): RSI 50-70 LONG = 274T 52.9% WR +$2.10
#   EXTREME regime: 99T 58.6% WR +$5.69 (strong edge)
#   HIGH regime: 91T 51.6% WR -$2.38 (no edge)
#   NORMAL regime: 79T 45.6% WR -$1.38 (no edge)
# T directive 2026-10-05: make live + standalone bypass (overrides freeze for this signal)
TREND_RIDE_LONG_ENABLED = False             # SIGNAL REPORTER 2026-10-06 — 24h 5T 20%WR -$0.33, age 25.4h. ALL regimes lose (EXTREME 50% -$0.11, HIGH 33% -$0.01, NORMAL 50% -$0.06). Backtest EXTREME edge (99T 58.6%) did not materialize live.
TREND_RIDE_LONG_PLUS_ENABLED = False        # LONG direction — killed with master
TREND_RIDE_BB_POS_MIN = 0.30                # min BB position — avoid lower-band entries (win avg=0.73, loss avg=0.35)
TREND_RIDE_MOMENTUM_MIN = 20                # min momentum score — avoid weak moves (HBAR loss had momentum=19)
TREND_RIDE_RSI_MIN = 50                     # RSI floor — momentum zone start
TREND_RIDE_RSI_MAX = 65                     # RSI ceiling — tightened 70->65 (backtest: 65-70 loses in NORMAL/HIGH)
TREND_RIDE_VOL_MULT = 1.2                   # volume must be >= 1.2x 20-period average
TREND_RIDE_ATR_MIN = 0.10                   # min ATR% — filter quiet tokens (backtest: ATR>=0.10 helps)
TREND_RIDE_MOM_1H_MIN = 0.0                 # min 1h momentum % — require positive short-term trend
TREND_RIDE_CONF_BASE = 75                   # base confidence
TREND_RIDE_CONF_CAP = 88                    # max confidence (system ceiling)
TREND_RIDE_COOLDOWN_HOURS = 3               # per token cooldown
TREND_RIDE_EMA_FAST = 20                    # fast EMA period (5m)
TREND_RIDE_EMA_SLOW = 50                    # slow EMA period (5m)
TREND_RIDE_RSI_PERIOD = 14                  # RSI lookback period
TREND_RIDE_VOL_PERIOD = 20                  # volume average period
TREND_RIDE_ATR_PERIOD = 24                  # ATR lookback period (5m candles)
TREND_RIDE_MAX_AGE_5M = 600                 # max staleness for 5m candles (seconds)
TREND_RIDE_MAX_AGE_1H = 5400                # max staleness for 1h candles (seconds)
TREND_RIDE_HTF_BONUS = 5                    # confidence bonus for 1h EMA alignment
TREND_RIDE_RSI_SWEET_MIN = 55               # RSI sweet spot lower bound
TREND_RIDE_RSI_SWEET_MAX = 65               # RSI sweet spot upper bound
TREND_RIDE_SWEET_BONUS = 3                  # confidence bonus for RSI in sweet spot

# ── grind_breakout (steady grind + late breakout) ──────────────────────────
# grind_breakout.py — catches grind→breakout patterns with RSI 35-65 quality filter
GRIND_BREAKOUT_ENABLED = True               # master kill-switch
GRIND_BREAKOUT_PLUS_ENABLED = True          # LONG direction
GRIND_BREAKOUT_MINUS_ENABLED = True         # SHORT direction
GRIND_BREAKOUT_COOLDOWN_HOURS = 3           # per token+direction cooldown
# Trend detection
GRIND_BREAKOUT_PURITY_MIN = 0.60            # min % bars above/below EMA20
GRIND_BREAKOUT_SLOPE_MIN = 0.0005           # min normalized regression slope
GRIND_BREAKOUT_EMA_PERIOD = 20              # EMA period
GRIND_BREAKOUT_PURPOSE_LOOKBACK = 30        # bars for purity/slope check
# Acceleration
GRIND_BREAKOUT_ACCEL_MULT = 1.2             # vel_5m must be 1.2x vel_15m
GRIND_BREAKOUT_MIN_VELOCITY = 0.1           # min absolute vel_5m (%)
# Breakout
GRIND_BREAKOUT_BREAKOUT_WINDOW = 20         # bars for range high/low
GRIND_BREAKOUT_BREAKOUT_BUFFER = 0.001      # 0.1% above range high to confirm
# Quality filter (RSI — the key improvement)
GRIND_BREAKOUT_RSI_MAX = 65                 # not overbought
GRIND_BREAKOUT_RSI_MIN = 35                 # not oversold
# Safety
GRIND_BREAKOUT_MAX_CONSEC_GREEN = 3         # don't chase 4+ green candles
GRIND_BREAKOUT_MAX_CONSEC_RED = 3           # SHORT mirror
# Confidence
GRIND_BREAKOUT_CONF_BASE = 75               # base confidence
GRIND_BREAKOUT_CONF_FLOOR = 50              # min confidence
GRIND_BREAKOUT_CONF_CAP = 88                # max confidence (system ceiling)
GRIND_BREAKOUT_CONF_SLOPE_BONUS = 5         # extra for steep slope
GRIND_BREAKOUT_CONF_ACCEL_BONUS = 3         # extra for strong acceleration
GRIND_BREAKOUT_CONF_BREAKOUT_BONUS = 2      # extra for clean breakout
GRIND_BREAKOUT_CONF_PURITY_BONUS = 2        # extra for high purity
GRIND_BREAKOUT_BREAKOUT_BONUS_BUFFER = 0.005  # 0.5% above range for breakout bonus

# ── grind_breakout_v2 (compression → volume breakout) ─────────────────────────
# grind_breakout_v2.py — catches CHIP/CFX-style moves: tight range → volume surge breakout
# Lessons from coiled_spring (killed Oct 1, 40.9%WR): fewer conditions, no trend requirement, no RSI filter
GRIND_BREAKOUT_V2_ENABLED = True           # master kill-switch
GRIND_BREAKOUT_V2_PLUS_ENABLED = True      # LONG direction
GRIND_BREAKOUT_V2_MINUS_ENABLED = True     # SHORT direction
GRIND_BREAKOUT_V2_COOLDOWN_HOURS = 0.25    # 15 min per token+direction cooldown
# Compression precondition (the coiled spring)
GRIND_BREAKOUT_V2_BB_COMPRESS_MAX = 3.0    # BB(20,2.0) width must be below this % before breakout
GRIND_BREAKOUT_V2_COMPRESS_LOOKBACK = 10   # bars to check for compression (10 bars = 50min on 5m)
GRIND_BREAKOUT_V2_COMPRESS_VOL_MAX = 0.5   # volume must be below this × rolling avg during compression (kept for reference, unused in BB-only mode)
GRIND_BREAKOUT_V2_BB_EXPAND_MULT = 2.0     # BB must expand to > Nx min BB in compression window (sweep: 2.0 → 3.4/day, +219% total)
GRIND_BREAKOUT_V2_BB_PERIOD = 20           # BB period
GRIND_BREAKOUT_V2_BB_STDDEV = 2.0          # BB standard deviations
# Breakout conditions
GRIND_BREAKOUT_V2_RESISTANCE_BARS = 20     # lookback for resistance/support
GRIND_BREAKOUT_V2_VOL_SURGE_MULT = 2.5     # volume must be >= Nx average (sweep: 2.5)
GRIND_BREAKOUT_V2_VOL_AVG_PERIOD = 20      # bars for average volume
GRIND_BREAKOUT_V2_ACCEL_MIN = -0.02        # min acceleration (sweep: -0.02 catches CHIP+CFX, 106/day, +234% total)
GRIND_BREAKOUT_V2_MACD_RISE_ENABLED = True # MACD histogram rising (bonus, not hard filter)
GRIND_BREAKOUT_V2_MAX_MOVE_FROM_RANGE = 3.0  # max % move from breakout level (don't chase)
GRIND_BREAKOUT_V2_BREAKOUT_BODY_MIN = 0.6  # min body/range ratio for breakout bar (sweep: 0.6)
# Confidence
GRIND_BREAKOUT_V2_CONF_BASE = 75           # base confidence
GRIND_BREAKOUT_V2_CONF_FLOOR = 50          # min confidence
GRIND_BREAKOUT_V2_CONF_CAP = 88            # max confidence (system ceiling)
GRIND_BREAKOUT_V2_CONF_VOL_BONUS = 5       # +5 if volume >= VOL_BONUS_MULT × avg
GRIND_BREAKOUT_V2_CONF_VOL_BONUS_MULT = 3.0  # volume ratio for full bonus
GRIND_BREAKOUT_V2_CONF_VOL_HALF_MULT = 2.5   # volume ratio for half bonus
GRIND_BREAKOUT_V2_CONF_ACCEL_BONUS = 3     # +3 if |acceleration| > ACCEL_BONUS_MIN
GRIND_BREAKOUT_V2_CONF_ACCEL_BONUS_MIN = 0.01  # acceleration magnitude for bonus
GRIND_BREAKOUT_V2_CONF_MACD_BONUS = 2      # +2 if MACD histogram rising

# ── volume_buildup (sustained volume accumulation → sustained breakout) ────────
# volume_buildup.py — like volume-breakout but requires SUSTAINED volume over N bars
# Catches CHIP (+29%)/CFX (+20%) style: institutional accumulation, not single-bar spike
VOLUME_BUILDUP_ENABLED = True             # master kill-switch
VOLUME_BUILDUP_PLUS_ENABLED = False       # LONG direction — KILLED 2026-10-14 09:15 auto_1hr: 3T 0W last hour all hard_max_loss (ETC −3.86%, MON −4.70%, POL −3.25%), −$0.26 24h. Re-enable after fix.
VOLUME_BUILDUP_MINUS_ENABLED = True       # SHORT direction
VOLUME_BUILDUP_COOLDOWN_MINUTES = 15      # per token+direction cooldown (was 2h — too long for 5m timeframe signal)
VOLUME_BUILDUP_BARS = 4                   # number of consecutive bars that must be above avg volume
VOLUME_BUILDUP_VOL_MULT = 1.2             # avg volume must be >= this × average (lowered from 1.5 — gradual buildup has 1.2-1.3x avg with spikes)
VOLUME_BUILDUP_VOL_AVG_PERIOD = 20        # bars for average volume
VOLUME_BUILDUP_RSI_MAX = 70               # LONG: RSI must be below this (CEO 2026-10-31: lowered 75→70, POL entered at RSI 85 with MFE 0.0%)
VOLUME_BUILDUP_LONG_RSI_MIN = 40          # LONG: RSI must be above this (CEO 2026-10-31: MON entered at RSI 25 = falling knife)
VOLUME_BUILDUP_RSI_MIN = 30               # SHORT: RSI must be above this (not oversold)
VOLUME_BUILDUP_RSI_PERIOD = 14            # RSI period
VOLUME_BUILDUP_MIN_PRICE_CHANGE_PCT = 1.0 # min % price move over N bars to confirm direction (CEO 2026-10-31: raised 0.3→1.0, all 4 losers had MFE < 0.25%)
VOLUME_BUILDUP_CONF_BASE = 75             # base confidence
VOLUME_BUILDUP_CONF_FLOOR = 50            # min confidence
VOLUME_BUILDUP_CONF_CAP = 88              # max confidence (system ceiling)
VOLUME_BUILDUP_CONF_VOL_BONUS = 5         # +5 if avg volume ratio >= 3.0x
VOLUME_BUILDUP_CONF_MOMENTUM_BONUS = 3    # +3 if |price change| >= 3.0%

# ── grind_trend (accumulation grind — steady drift, no breakout needed) ───────
# grind_trend.py — low-volatility accumulation grind signal
GRIND_TREND_ENABLED = True                # master kill-switch
GRIND_TREND_PLUS_ENABLED = False           # CEO KILLED 2026-09-19 — 14T/7d 35.7%WR/-$0.21, all NEUTRAL. Already blocked NORMAL by signal_reporter. Net loser.
GRIND_TREND_MINUS_ENABLED = False          # KILLED signal_reporter 2026-09-19 — 20% WR, -$0.38 (24h), no winning regime. All-time: 5 trades, 20% WR.
GRIND_TREND_COOLDOWN_HOURS = 3            # per token+direction cooldown
# Trend detection
GRIND_TREND_SLOPE_MIN = 0.003             # min linear regression slope (%/bar)
GRIND_TREND_LOOKBACK = 60                 # bars for slope calculation
GRIND_TREND_SMA_PERIOD = 20               # SMA period for trend check (shorter = catches grinds better)
GRIND_TREND_HL_LOOKBACK = 20              # bars for higher-lows check
# Volatility filter
GRIND_TREND_ATR_MAX_PCT = 0.8             # max ATR% — grind = low vol (<0.8%)
# RSI filter
GRIND_TREND_RSI_MIN = 35                  # not oversold
GRIND_TREND_RSI_MAX = 65                  # not overbought
# Confidence
GRIND_TREND_CONF_BASE = 75                # base confidence
GRIND_TREND_CONF_FLOOR = 50               # min confidence
GRIND_TREND_CONF_CAP = 88                 # max confidence (system ceiling)
GRIND_TREND_CONF_SLOPE_BONUS = 5          # extra for strong slope
GRIND_TREND_CONF_ATR_BONUS = 3            # extra for very low volatility
GRIND_TREND_CONF_HL_BONUS = 3             # extra for consistent higher-lows
GRIND_BREAKOUT_PURITY_BONUS_MIN = 0.80      # purity threshold for bonus
# Data
GRIND_BREAKOUT_LOOKBACK_1M = 200            # 1m bars to fetch
GRIND_BREAKOUT_RSI_PERIOD = 14              # RSI period
GRIND_BREAKOUT_MIN_BARS = 70               # min bars needed for detection
GRIND_BREAKOUT_VEL_SHORT_BARS = 6           # bars for short-term velocity (5m proxy)
GRIND_BREAKOUT_VEL_LONG_BARS = 16           # bars for long-term velocity (15m proxy)
GRIND_BREAKOUT_CONSEC_LOOKBACK = 5          # bars for consecutive candle count
GRIND_BREAKOUT_FRESHNESS_SECS = 600         # 10 min freshness window

# ── squeeze_reversal — BB squeeze → mean-reversion breakout ─────────────────
SQUEEZE_REVERSAL_ENABLED = True
SQUEEZE_REVERSAL_PLUS_ENABLED = True       # LONG direction
SQUEEZE_REVERSAL_MINUS_ENABLED = True      # SHORT direction
SQUEEZE_REVERSAL_COOLDOWN_HOURS = 3
# Sell-off detection
SQUEEZE_REVERSAL_SELLOFF_PCT = 2.0         # min % drop in last 2h (creates squeeze)
SQUEEZE_REVERSAL_SELLOFF_WINDOW = 120      # bars to check for sell-off (2h of 1m)
# BB Squeeze
SQUEEZE_REVERSAL_BB_PERIOD = 20            # BB period
SQUEEZE_REVERSAL_BB_MULT = 2.0             # BB standard deviation multiplier

# ── Squeeze Breakout Signal ──────────────────────────────────────────────────
# Consolidation breakout: enters at START of expansion from squeeze
SQUEEZE_BREAKOUT_ENABLED = True
SQUEEZE_BREAKOUT_PLUS_ENABLED = True      # LONG direction
SQUEEZE_BREAKOUT_MINUS_ENABLED = True     # SHORT direction
SQUEEZE_BREAKOUT_BB_SQUEEZE_THRESH = 0.5  # BB width % for squeeze detection
SQUEEZE_BREAKOUT_ATR_SQUEEZE_THRESH = 0.3 # ATR % for compression detection
SQUEEZE_BREAKOUT_VOLUME_PCT = 0.8         # volume must be below this × 20-bar avg
SQUEEZE_BREAKOUT_BB_PERIOD = 20           # BB calculation period
SQUEEZE_BREAKOUT_ATR_PERIOD = 14          # ATR calculation period
SQUEEZE_BREAKOUT_EXPANSION_LOOKBACK = 30  # bars to find minimum BB width
SQUEEZE_BREAKOUT_EXPANSION_MULT = 2.0     # expansion = current > min × this
SQUEEZE_BREAKOUT_COOLDOWN_HOURS = 0.33         # 20 minutes between signals
SQUEEZE_BREAKOUT_CONTINUUM_LONG_THRESH = 50  # score > this = LONG
SQUEEZE_BREAKOUT_CONTINUUM_SHORT_THRESH = 50 # score < this = SHORT
SQUEEZE_BREAKOUT_SQUEEZE_RANGE_BARS = 30  # bars for high/low range
SQUEEZE_REVERSAL_SQUEEZE_THRESH = 0.8      # max BB Width % for squeeze
SQUEEZE_REVERSAL_SQUEEZE_MIN_BARS = 60     # min bars in squeeze (1h)
# Entry
SQUEEZE_REVERSAL_PROXIMITY_PCT = 0.5       # max % from BB band for entry
SQUEEZE_REVERSAL_RSI_MIN = 35              # RSI floor (not oversold)
SQUEEZE_REVERSAL_RSI_MAX = 65              # RSI ceiling (not overbought)
# Confidence
SQUEEZE_REVERSAL_CONF_BASE = 75
SQUEEZE_REVERSAL_CONF_FLOOR = 50
SQUEEZE_REVERSAL_CONF_CAP = 88
SQUEEZE_REVERSAL_CONF_SQUEEZE_BONUS = 5    # extra for long squeeze duration
SQUEEZE_REVERSAL_CONF_SELLOFF_BONUS = 3    # extra for large sell-off
SQUEEZE_REVERSAL_CONF_PROXIMITY_BONUS = 2  # extra for very close to BB band
# Data
SQUEEZE_REVERSAL_LOOKBACK_1M = 300         # 1m bars to fetch (5h)
SQUEEZE_REVERSAL_RSI_PERIOD = 14
SQUEEZE_REVERSAL_MIN_BARS = 150            # need enough data for sell-off + squeeze
SQUEEZE_REVERSAL_FRESHNESS_SECS = 600      # 10 min freshness

TREND_PURITY_ENABLED     = False   # DISABLED 2026-09-23 emergency fix — 14d: trend_purity+ 36.4%WR -$0.90, trend_purity- 55%WR but offset by LONG losses. Net negative. Kill both directions.
TREND_PURITY_PLUS_ENABLED    = False   # DISABLED auto_1hr 2026-09-13 — 8T/24h 12.5%WR -$1.22, all NEUTRAL regime
TREND_PURITY_MINUS_ENABLED   = False   # DISABLED 2026-09-23 emergency fix — SHORT variant underperforms
VOLUME_HL_ENABLED        = False  # CEO 2026-08-05 — 0% WR (48h). DISABLED.
VOLUME_HL_PLUS_ENABLED        = False    # volume_hl+ LONG
VOLUME_HL_MINUS_ENABLED       = True    # volume_hl- SHORT
EMA20_50_PLUS_ENABLED         = False    # ema20_50+ LONG
EMA20_50_MINUS_ENABLED        = False    # ema20_50- SHORT
MACD_1M_PLUS_ENABLED          = True    # macd_1m+ LONG
MACD_1M_MINUS_ENABLED         = True    # macd_1m- SHORT
ACCEL_300_PLUS_ENABLED        = False # self_learner 2026-08-05 — DISABLED. 0% WR over 48h. No edge.
ACCEL_300_MINUS_ENABLED       = False   # auto_1hr KILL 2026-10-01 ~10:50 — 4T 0%WR -$0.31 last hour (CFX/WCT/TURBO/ENS all hard_max_loss SHORT at RSI 25-38, falling-knife). 24h 7T 3W -$0.28. Hourly kill rule 0%WR 3+T/hr.
ACCEL_300_V2_ENABLED          = False   # REPLACED by accel_300_v3_short — anti-bottom-catch SHORT
ACCEL_300_V2_PLUS_ENABLED     = False   # DEFUNCT — LONG moved to accel_300_v2_long.py. Do not re-enable.
ACCEL_300_V2_MINUS_ENABLED    = False   # REPLACED by accel_300_v3_short — v2 had RSI gap (catching bottoms)
ACCEL_300_V2_LONG_ENABLED     = False   # auto_1hr KILLED 2026-09-01 20:05 — 16T/24h 31.3%WR -$0.55, ALL ATR_SL. 14:05 kill attempt FAILED (constant never set False). NEVER_REENABLE.
ACCEL_300_V2_LONG_5M_ENABLED  = False   # CEO 2026-08-29 — 0 trades in 14d, dead signal. NEVER_REENABLE.
# ── accel-300-v2 LONG params (backtested: +4.79% over 7d) ─────────────────
ACCEL_300_V2_LONG_MIN_GAP = 2.0     # LONG: min gap above EMA300 — raised from 1.5 CEO 2026-08-31, matches SHORT fix: 5T/24h 20%WR -$0.19 ALL ATR_SL
ACCEL_300_V2_LONG_MAX_GAP = 6.0     # LONG: max gap — raised from 4.5 to capture strong momentum like FIL (9.3%)
# ── accel-300-v2 LONG 5m params ────────────────────────────────────────────
ACCEL_300_V2_LONG_5M_MIN_GAP = 1.5  # LONG 5m: min gap above EMA300
ACCEL_300_V2_LONG_5M_MAX_GAP = 4.0  # LONG 5m: max gap (wider than 1m — 5m less noisy)
# ── accel-300-v2 SHORT params (NEW: catch moves like CC 16:52) ────────────
ACCEL_300_V2_SHORT_MIN_GAP = 2.0    # SHORT: min gap below EMA300 — raised from 1.0 CEO 2026-08-29, backtest: no loser had gap>2.0%, filters weak entries
ACCEL_300_V2_SHORT_MAX_GAP = 6.0    # SHORT: max gap — raised from 4.5. Gap is #1 predictor of winner magnitude: gap>=2.5% avg +13.1% PnL vs gap<2.5% avg +2.5%. No loser had gap>2.0%.
INVERSE_ACCEL_300_ENABLED     = False    # CEO KILLED 2026-08-04 21:05 — 11% WR combined, -$2.78 in 7d. NEVER_REENABLE.
INVERSE_ACCEL_300_PLUS_ENABLED  = False  # PERMANENT — 0% WR (0/2 dedup), -$0.51. Falling knife catcher.
INVERSE_ACCEL_300_MINUS_ENABLED = False   # CEO KILLED 2026-08-04 21:05 — 11% WR, -$22.91 in 7d. In NEVER_REENABLE.
ACCEL_300_V3_LONG_ENABLED      = False   # brain_auditor 2026-10-03 POST-WINDOW — CEO monitor item. 39T all-time -$1.41 43.6%WR (EXTREME 34T -$1.49 38.2%). Last closed trade Sep 7 (26d). EXTRENE/FLAT blocks never covered active NEUTRAL regime. Do not re-enable without NEUTRAL data.
ACCEL_300_V3_LONG_MIN_GAP     = 2.0     # min gap above EMA300
ACCEL_300_V3_LONG_MAX_GAP     = 6.0     # max gap — avoid extreme overextension
ACCEL_300_V3_LONG_MIN_PULLBACK = 0.35   # min gap narrowing from peak (raised from 0.30: filters BIGTIME at 0.30%)
ACCEL_300_V3_LONG_MAX_PULLBACK = 2.5    # max pullback — don't catch falling knives
ACCEL_300_V3_LONG_REEXPAND_MIN = 0.20   # min gap re-expansion (raised from 0.10: filters weak bounces like ICP at 0.06%)
ACCEL_300_V3_LONG_GAP_PEAK_WINDOW = 20  # bars to find recent gap peak
ACCEL_300_V3_LONG_MIN_PEAK_DISTANCE = 0.05  # min gap % below peak — block entries at local tops (lowered from 10%: SUSHI at 14.5% was good but pending; 5% allows earlier entries while reexp + staleness re-checks protect)
ACCEL_300_V3_LONG_GAP_REEXPAND_WINDOW = 3  # bars to measure re-expansion
ACCEL_300_V3_LONG_GAP_BOTTOM_MIN = 0.30   # min gap narrowing from peak before re-expanding — ensures pullback is complete
ACCEL_300_V3_LONG_MAX_GAP_DECLINE = 1.0   # max gap decline from recent 30-bar peak — blocks dead cat bounces (CASHCAT declined 4.02%, PONS declined 1.90%)
ACCEL_300_V3_LONG_MIN_DATA_LENGTH = 500    # min candles for reliable EMA300 — filters bad data (FIL at 0.98% gap)
ACCEL_300_V3_LONG_MIN_VELOCITY = 0.0002 # min velocity as fraction of price — bounce must have momentum
ACCEL_300_V3_LONG_GREEN_CAP = 3         # max consecutive green candles — don't chase after spike
ACCEL_300_V3_LONG_RSI_MAX = 68          # max RSI — don't enter overbought (lowered from 70: catches SUSHI at 69.0)
ACCEL_300_V3_LONG_RSI_MIN = 35          # min RSI — ensure some momentum exists
ACCEL_300_V3_LONG_CHASE_MOVE_MAX = 2.0  # max 30m price move % — block entries chasing spikes (FIL had +1.58% and won, so 1.5 too tight)
ACCEL_300_V3_LONG_CHASE_RSI_MIN = 65    # RSI must be below this when 30m move exceeds CHASE_MOVE_MAX
ACCEL_300_V3_LONG_COOLDOWN_BARS = 15    # cooldown between signals (15 min — matched SHORT 2026-09-08)
ACCEL_300_V3_LONG_LOOKBACK_1M = 700     # 1m prices to fetch
ACCEL_300_V3_LONG_SLOPE_WINDOW = 20     # bars for linear regression slope
ACCEL_300_V3_LONG_MIN_SLOPE_PCT = 0.0003 # min slope % per bar (positive for LONG)
ACCEL_300_V3_LONG_PERSISTENCE_BARS = 5  # min bars price must stay above EMA
ACCEL_300_V3_LONG_VOLUME_LOOKBACK = 30  # bars for average volume
ACCEL_300_V3_LONG_VOLUME_MULT = 1.1     # volume must be >= 1.1x average on bounce
ACCEL_300_V3_LONG_CONF_BASE = 55        # base confidence (lowered from 72 — all signals were saturating at 88 cap)
ACCEL_300_V3_LONG_CONF_FLOOR = 60       # min confidence
ACCEL_300_V3_LONG_CONF_CAP = 88         # max confidence (system ceiling)
ACCEL_300_V3_LONG_GAP_VELOCITY_THRESH = -0.15  # max gap narrowing per bar (noise tolerance)
ACCEL_300_V3_LONG_VELOCITY_WINDOW = 5   # bars to measure price velocity
ACCEL_300_V3_LONG_GREEN_COUNT_WINDOW = 6  # bars to check for consecutive greens
ACCEL_300_V3_LONG_CONF_PULLBACK_MAX = 10  # max confidence bonus from pullback quality (lowered from 20)
ACCEL_300_V3_LONG_CONF_GAP_MAX = 8      # max confidence bonus from gap strength (lowered from 15)
ACCEL_300_V3_LONG_CONF_REEXPAND_MAX = 8  # max confidence bonus from re-expansion (lowered from 10)
ACCEL_300_V3_LONG_CONF_TREND_BONUS = 4  # confidence bonus for non-NEUTRAL trend (lowered from 5)
ACCEL_300_V3_LONG_CONF_FRESH_BONUS = 5  # confidence bonus for fresh cross (lowered from 8)
ACCEL_300_V3_LONG_CONF_RSI_MIN = 45     # RSI sweet spot lower bound (bonus)
ACCEL_300_V3_LONG_CONF_RSI_MAX = 65     # RSI sweet spot upper bound (bonus)
ACCEL_300_V3_LONG_CONF_RSI_BONUS = 3    # confidence bonus for RSI in sweet spot (lowered from 5)
ACCEL_300_V3_LONG_EXEC_RSI_MIN = 50     # min RSI at execution — block LONG if RSI < 50 (75% WR verified)
ACCEL_300_V3_LONG_EXEC_PRE15_MIN = 0    # min pre15_move — block LONG if price was falling (72% WR verified)

# ── breakout_long.py — Volume-confirmed breakout LONG ─────────────────────────
# Catches breakouts from consolidation: low ATR + volume spike + range breakout
BREAKOUT_LONG_ENABLED = False      # CEO KILLED 2026-09-17 — 4T/7d 25%WR/-$0.35, 48h 3T/0%WR/-$0.60. Fires LONG in NEUTRAL without BTC gate.
BREAKOUT_LONG_PLUS_ENABLED = False      # KILLED 2026-09-16 02:08 UTC — 3T/0%WR/-$0.60 (fires LONG in NEUTRAL, no BTC regime gate)
BREAKOUT_LONG_MINUS_ENABLED = False     # SHORT not implemented yet
BREAKOUT_LONG_ATR_PERIOD = 14           # ATR period (5m candles)
BREAKOUT_LONG_ATR_MAX_PCT = 0.5         # max ATR% for consolidation
BREAKOUT_LONG_RANGE_PERIOD = 60         # bars to find range high (5h)
BREAKOUT_LONG_BREAKOUT_PCT = 0.3        # min % above range high
BREAKOUT_LONG_CLOSE_STRENGTH = 0.997    # candle strength (close > high * this)
BREAKOUT_LONG_VOL_LOOKBACK = 20         # bars for average volume
BREAKOUT_LONG_VOL_MULT = 2.0            # volume must be > 2x average
BREAKOUT_LONG_CONF_BASE = 75            # base confidence
BREAKOUT_LONG_CONF_FLOOR = 60           # min confidence
BREAKOUT_LONG_CONF_CAP = 88             # max confidence
BREAKOUT_LONG_COOLDOWN_HOURS = 0.25     # 15 min cooldown between signals per token

# ── accel-300-v3 SHORT params (anti-bottom-catch) ────────────────────────────
ACCEL_300_V3_SHORT_ENABLED     = False   # ORCHESTRATOR 2026-09-09 — protection expired 05:00 UTC. 2T/48h 50%WR +$1.52 but 7d 4T -4.21%. NEVER_REENABLE.
ACCEL_300_V3_SHORT_MIN_GAP     = 1.0     # min gap below EMA300
ACCEL_300_V3_SHORT_MAX_GAP     = 6.0     # max gap
ACCEL_300_V3_SHORT_MIN_GAP_ACCEL = 0.20  # min gap acceleration
ACCEL_300_V3_SHORT_GAP_ACCEL_WINDOW = 10 # bars for gap acceleration
ACCEL_300_V3_SHORT_VELOCITY_WINDOW = 5   # bars for price velocity
ACCEL_300_V3_SHORT_MIN_VELOCITY = 0.0005 # min velocity as fraction of price (0.05%)
ACCEL_300_V3_SHORT_PERSISTENCE_BARS = 3  # min bars below EMA
ACCEL_300_V3_SHORT_SLOPE_WINDOW = 20     # bars for slope
ACCEL_300_V3_SHORT_MIN_SLOPE_PCT = 0.0005 # min slope magnitude
ACCEL_300_V3_SHORT_RSI_MAX     = 70      # max RSI — don't enter when oversold bounce risk
ACCEL_300_V3_SHORT_RSI_MIN     = 25      # min RSI — below this = oversold, bounce likely (catches JUP 22, ENS 17, NEAR 20)
ACCEL_300_V3_SHORT_CHASE_DROP_MAX = 2.0  # max 30m drop % — don't chase extended moves
ACCEL_300_V3_SHORT_CHASE_RSI_MIN = 30    # RSI must be above this when 30m drop exceeds CHASE_DROP_MAX
ACCEL_300_V3_SHORT_VOLUME_LOOKBACK = 30  # bars for average volume
ACCEL_300_V3_SHORT_VOLUME_MULT = 1.1     # volume must be >= 1.1x average
ACCEL_300_V3_SHORT_COOLDOWN_BARS = 15    # cooldown between signals
ACCEL_300_V3_SHORT_LOOKBACK_1M = 700     # 1m prices to fetch
ACCEL_300_V3_SHORT_FRESH_CROSS_BARS = 8  # max bars since cross
ACCEL_300_V3_SHORT_FRESH_CROSS_MIN_GAP = 0.20 # min gap for fresh cross
ACCEL_300_V3_SHORT_CONF_BASE   = 62      # base confidence
ACCEL_300_V3_SHORT_CONF_FLOOR  = 60      # min confidence
ACCEL_300_V3_SHORT_CONF_CAP    = 88      # max confidence
ACCEL_300_V3_SHORT_Z_TIER_MIN  = 'low'   # min z_score_tier — reject 'neutral' (catches ZORA z=-0.91, CRV z=-0.88)
ACCEL_300_V3_SHORT_MAX_ENTRY_MOVE = 0.5  # max % price can move from signal price before entry — block stale entries (catches ENA +0.4%, CRV +0.76%, W +0.64%)
ACCEL_300_V3_SHORT_EXEC_RSI_MAX = 50     # max RSI at execution — block SHORT if RSI > 50 (catches 30 losses, 95.7% WR verified)
ACCEL_300_V3_SHORT_EXEC_Z_MAX = 0        # max z_score at execution — block SHORT if z > 0 in HIGH regime (95.8% WR verified)

# ── accel-300-v4 SHORT params (proven momentum + regime filter) ───────────────
# v4 = V2 proven conditions (56% WR, +$0.60) + FLAT regime block + confidence trap block
# V2 was the best SHORT variant. V4 keeps what works and blocks what doesn't.
# FLAT regime: 17% WR → block. Confidence 90-94: 33% WR → block.
ACCEL_300_V4_SHORT_ENABLED      = False   # DISABLED 2026-09-11 — replacing with original accel_300_short which has better regime data.
ACCEL_300_V4_SHORT_MIN_GAP      = 2.0     # min gap below EMA300 (V2 proven: no loser had gap>2.0%)
ACCEL_300_V4_SHORT_MAX_GAP      = 6.0     # max gap (V2 proven)
ACCEL_300_V4_SHORT_MIN_GAP_ACCEL = 0.20   # min gap acceleration (V2 proven: 0.10 was too weak)
ACCEL_300_V4_SHORT_GAP_ACCEL_WINDOW = 10  # bars for gap acceleration (V2 proven)
ACCEL_300_V4_SHORT_VELOCITY_WINDOW = 5    # bars for price velocity (V2 proven)
ACCEL_300_V4_SHORT_MIN_VELOCITY = 0.0005  # min velocity as fraction of price (0.05%) — V2 proven
ACCEL_300_V4_SHORT_PERSISTENCE_BARS = 3   # min bars below EMA (V2 proven)
ACCEL_300_V4_SHORT_SLOPE_WINDOW = 20      # bars for linear regression slope (V2 proven)
ACCEL_300_V4_SHORT_MIN_SLOPE_PCT = 0.0005 # min slope % per bar (V2 proven)
ACCEL_300_V4_SHORT_FRESH_CROSS_BARS = 8   # max bars since cross (V2 proven)
ACCEL_300_V4_SHORT_FRESH_CROSS_MIN_GAP = 0.20 # min gap for fresh cross (V2 proven)
ACCEL_300_V4_SHORT_VOLUME_LOOKBACK = 30   # bars for average volume (V2 proven)
ACCEL_300_V4_SHORT_VOLUME_MULT = 1.0      # volume must be >= average (V2 proven: any volume OK)
ACCEL_300_V4_SHORT_COOLDOWN_BARS = 15     # cooldown between signals (V2 proven)
ACCEL_300_V4_SHORT_LOOKBACK_1M = 700      # 1m prices to fetch (V2 proven)
ACCEL_300_V4_SHORT_CONF_BASE    = 62      # base confidence (V2 proven)
ACCEL_300_V4_SHORT_CONF_FLOOR   = 60      # min confidence
ACCEL_300_V4_SHORT_CONF_CAP     = 88      # max confidence (system ceiling)
ACCEL_300_V4_SHORT_MAX_ENTRY_MOVE = 0.5    # max % price can move from signal before entry — block stale entries

INVERSE_ACCEL_300_V2_ENABLED   = False   # CEO 2026-08-29 — 0 trades in 14d, dead signal. NEVER_REENABLE.
# ── inv-accel-300-v2 params (tuned via backtest: +73% over 7d) ─────────────
INVERSE_ACCEL_300_V2_MIN_GAP_PCT = 3.5    # min gap above EMA300 to fire SHORT (backtested optimal)
INVERSE_ACCEL_300_V2_MAX_GAP_PCT = 8.0    # don't fire if gap too extreme (structural, not reversion)
INVERSE_ACCEL_300_V2_REVERSION_BARS = 3   # bars of gap narrowing to confirm
INVERSE_ACCEL_300_V2_REVERSION_THRESHOLD = 0.40  # min gap narrowing % (backtested optimal)
INVERSE_ACCEL_300_V2_GAP_VELOCITY_WINDOW = 5  # bars to measure gap velocity
INVERSE_ACCEL_300_V2_STABILIZATION_WINDOW = 15  # bars to check for turning point
INVERSE_ACCEL_300_V2_STABILIZATION_TOLERANCE = 0.01  # 1% — must be near recent high
INVERSE_ACCEL_300_V2_VOLUME_LOOKBACK = 30  # bars to compute average volume
INVERSE_ACCEL_300_V2_VOLUME_MULT = 1.2    # volume must be 1.2x average (selling pressure)
INVERSE_ACCEL_300_V2_VELOCITY_WINDOW = 5  # bars to measure price velocity
INVERSE_ACCEL_300_V2_TREND_FILTER_PCT = 2.5  # max 1h move — rally IS the setup for mean reversion
INVERSE_ACCEL_300_V2_COOLDOWN_BARS = 10   # cooldown between signals per token (10 min)
INVERSE_ACCEL_300_V2_LOOKBACK_1M = 700    # 1m prices to fetch per token
INVERSE_ACCEL_300_V2_MAX_SLIPPAGE_PCT = 0.30  # max slippage from detection price
INVERSE_ACCEL_300_V2_SLIPPAGE_BARS = 3    # bars to check for slippage
COUNTER_FLIP_PLUS_ENABLED     = True    # counter_flip+ LONG
COUNTER_FLIP_MINUS_ENABLED    = True    # counter_flip- SHORT
HMACD_MTF_PLUS_ENABLED        = False   # SIGNAL REPORTER 2026-10-13 — KILLED: 5T/24h 20%WR -$0.33, lifetime 8T 25%WR -$0.46. ALL regimes <50% WR (EXTREME 33%, HIGH 0%, FLAT 0%, NORMAL 50% but -$0.11). Blanket kill appropriate. brain_auditor watchlist 15:45 acted on.
HMACD_MTF_MINUS_ENABLED       = False   # brain_auditor 2026-10-15 KILL — family fully dead: PLUS killed Oct 13 (8T 25%WR −$0.46), MINUS all-time 4T 25%WR −$0.19, family 30d 12T −$0.65. Same chop-entry failure pattern both directions. Re-enable only with fresh backtest + CEO approval.
RS_ENABLED               = True   # re-enabled 2026-08-06 — RS_MIN_TOUCHES lowered to 30, RS_PROXIMITY_K raised to 4.0
RS_PLUS_ENABLED               = True   # re-enabled 2026-08-06 — support bounce LONG
RS_MINUS_ENABLED              = True   # re-enabled 2026-08-06 — resistance rejection SHORT
TL_BREAK_PLUS_ENABLED         = True    # RE-ENABLED 2026-09-11 — NORMAL only (50% WR, 2T). HIGH/EXTREME blocked via volatility_gate_v2. Need more data.
TL_BREAK_MINUS_ENABLED        = True    # RE-ENABLED 2026-09-09 — 85.7% WR in NORMAL. HIGH/EXTREME blocked via volatility_gate_v2.

# ── Rotator Protection ──────────────────────────────────────────────────────
# Signals in this list are NEVER auto-rotated by signal_rotator.py
# Used for signals we explicitly upgraded/tuned — old cumulative data is stale
ROTATOR_PROTECTED_FLAGS = [
    'BB_BOUNCE_ENABLED',        # confluence signal — 100% WR with hzscore+, standalone WR stale
    'BB_BOUNCE_LONG_ENABLED',   # KILLED 2026-09-02 — 17T/24h 52.9% WR -$0.36. NEVER_REENABLE.
]

# ── CEO Protection ──────────────────────────────────────────────────────────
# Flags the CEO automation CANNOT toggle. Prevents regression when CEO
# independently investigates same issues as human session.
# Format: flag_name -> (reason, date_added)
CEO_PROTECTED_FLAGS = {
    'CONFLUENCE_REQUIRED': ('Core quality gate — CEO toggled this during paralysis, causing regression', '2026-08-06'),
    'LIVE_TRADING_ENABLED': ('Runtime kill switch — only T can change', '2026-08-06'),
    'ROTATOR_PROTECTED_FLAGS': ('Prevents stale data kills on upgraded signals', '2026-08-06'),
    'BB_BOUNCE_ENABLED': ('Confluence signal — CEO keeps killing it, needs to stay on for testing', '2026-08-06'),
    # BB_BOUNCE_LONG_ENABLED — removed from CEO_PROTECTED 2026-09-02 (CEO kill, NEVER_REENABLE conflict)
    'SIGNALS_REGISTRY': ('CEO commented out bb_bounce from signals/__init__.py on 2026-08-05 — signals must only be removed via NEVER_REENABLE_FLAGS', '2026-08-06'),
    'PM_TRAIL_ACTIVATE_PCT': ('MUST BE 0.40% — CEO kept raising, ATR SL catches exits first when trail is wide. DO NOT CHANGE.', '2026-09-06'),
    'PM_TRAIL_DISTANCE_PCT': ('MUST BE 0.20% — CEO kept widening, ATR SL trails at 0.15% from peak, wider trail loses the race. DO NOT CHANGE.', '2026-09-06'),
    'ACCEL_300_MINUS_ENABLED': ('Winning SHORT signal — 13-win streak Aug 12. CEO killed, user re-enabled', '2026-08-17'),
    'RANGE_BREAKOUT_SHORT_ENABLED': ('Winning SHORT signal — 11-win streak Aug 12. CEO killed, user re-enabled', '2026-08-17'),
    'R2_TREND_LONG_ENABLED': ('Winning LONG signal — 8/17 wins in LONG streak. Must stay enabled', '2026-08-17'),
    'BB_BOUNCE_PLUS_ENABLED': ('Winning LONG signal — 5/17 wins in LONG streak. Must stay enabled', '2026-08-17'),
    'R2_TREND_SHORT_ENABLED': ('SHORT signal — CEO killed 2026-08-20 (0% WR). Under review with RSI fix + threshold tightening. Only T can re-enable', '2026-08-20'),
    'TIME_BLOCK_ENABLED': ('Re-enabled 2026-08-22 as penalty (0.7x) — was hard block. CEO_PROTECTED', '2026-08-22'),
    # F6 (bug-hunter mfe-governed 2026-11-20): the WIN-CAPTURE shadow
    # comment claims these are CEO_PROTECTED but they were NOT in the
    # registry — protect them for real (the giveback exit is now live on
    # managed structural trades; values are the audited pair 0.30/0.40).
    'MFE_EXIT_ENABLED': ('Audited peak-giveback exit (2026-10-31) — now live on structure-governed trades; only T changes the switch', '2026-11-20'),
    'MFE_EXIT_GIVEBACK_PCT': ('Audited 30% giveback of peak (sign-p 0.00000) — DO NOT CHANGE without re-backtest', '2026-11-20'),
    'MFE_EXIT_ARM_PCT': ('Audited 0.40% arm (no-arm run churned fee-negative micro-closes) — DO NOT CHANGE', '2026-11-20'),
}

# ── Research/Testing Flags — NOBODY CAN TOUCH ──────────────────────────────
# These flags are in research/testing mode. NO automation can modify them.
# Only human (T) can change these. CEO, signal reporter, self_learner all blocked.
# Format: flag_name -> (reason, date_added)
RESEARCH_FLAGS = {
    'COIN_TRACKER_HOT_ENABLED': ('KILLED 2026-08-25 — 36.4% WR, -$3.65/7d. NEVER_REENABLE.', '2026-08-25'),
    'COIN_TRACKER_HOT_PLUS_ENABLED': ('Research/testing — MACD%, Z-score, BB, speed, accel filters', '2026-08-22'),
    'COIN_TRACKER_HOT_MINUS_ENABLED': ('Research/testing — SHORT enabled with same filters', '2026-08-22'),
    'COIN_TRACKER_HOT_MIN_COMPOSITE': ('Research/testing — composite threshold 57', '2026-08-22'),
    'COIN_TRACKER_HOT_MIN_SPEED_PCT': ('Research/testing — speed filter min 30%', '2026-08-22'),
    'COIN_TRACKER_HOT_MAX_SPEED_PCT': ('Research/testing — speed filter max 85%', '2026-08-22'),
    'COIN_TRACKER_HOT_MIN_ACCEL': ('Research/testing — acceleration filter -0.01', '2026-08-22'),
    'COIN_TRACKER_HOT_CLUSTER_MIN': ('Research/testing — cluster count 1.0', '2026-08-22'),
    'COIN_TRACKER_HOT_RECENCY_MIN': ('Research/testing — recency weight 0.35', '2026-08-22'),
}

# ── Session Lock ────────────────────────────────────────────────────────────
# When this file exists with content "active", CEO skips parameter changes.
# Human session creates it at start, removes at end.
# CEO checks this before modifying hermes_constants.py
SESSION_LOCK_FILE = '/tmp/hermes-session-active.lock'
SESSION_LOCK_TTL = 3600  # lock expires after 1 hour (safety net)

# ── Squeeze Cross Signal ──────────────────────────────────────────────────────
# squeeze_cross.py — EMA(5)×EMA(180) cross + ATR squeeze + widening gap
# Backtested: 71% WR, +2.36% avg PnL on 3-day 1m data
SQUEEZE_CROSS_ENABLED       = False  # DISABLED 2026-07-28: 0% WR on LONG, 40% on SHORT — no edge
SQUEEZE_CROSS_PLUS_ENABLED  = False    # squeeze_cross+ LONG — DISABLED 2026-08-02: matches master flag
SQUEEZE_CROSS_MINUS_ENABLED = False    # squeeze_cross- SHORT — DISABLED 2026-08-02: matches master flag

# ── Bollinger Squeeze Signal ─────────────────────────────────────────────────
# bollinger_squeeze.py — BB squeeze + breakout from price_history ticks
BOLLINGER_SQUEEZE_ENABLED = True   # CEO 2026-10-01 — RE-ENABLED. Research PASS 805T 70.8%WR +0.77% avg. Prior kill (Aug 1) was 4-trade tiny sample (-$2.41). LONG only this run.
BOLLINGER_SQUEEZE_PLUS_ENABLED  = False    # KILL EXECUTED 2026-12-28 brain_auditor #444 (pre-registered mechanical trigger, kill-bbsqueeze-long-remeasure #430/#438): bars (a)+(b) FIRE on BOTH measurement bases — 14d 19T WR 36.8% stored / 42.1% pnl_pct-sign, net -$0.69, n>=15 | 30d 35T 42.9% net -$0.27 | (c) 3rd-neg-week NOT fired (12-14 -0.28, 12-21 -0.50). All tune paths exhausted (reband NO-SHIP #344, clone-hunt NO-SHIP #429, entry filters rejected x4 #412-414, arm-axis p=0.102 #194), weight already 0.6, arm reach 40% = only <55% cohort. REVERT = True (one line) — recheck bar 30d net > +0.50 AND 2 consecutive positive weeks AND n>=25. NOTE: kill-vacuum KPI 3rd read same run CONFIRMED 3/3 (refill bb-squeeze+ -0.50 in kill-3 window) = CEO escalation: kills alone re-route bleed, arm-rate/chop is the systemic lever. This kill stands on its own bars.
BOLLINGER_SQUEEZE_MINUS_ENABLED = False    # bb-squeeze- SHORT — 66.9%WR 369T research. OFF: SHORT side -$1.16/7d, keep off until SHORT R:R fixed.
BOLLINGER_SQUEEZE_PERIOD       = 20       # SMA window for Bollinger Bands
BOLLINGER_SQUEEZE_MULT         = 2.0      # stddev multiplier
BOLLINGER_SQUEEZE_THRESH       = 0.04     # bandwidth < 4% = squeeze
BOLLINGER_SQUEEZE_MIN_BARS     = 6        # min bars in squeeze before breakout valid
BOLLINGER_SQUEEZE_BREAK_PCT    = 0.15     # price must cross band by this % for confirmation
BOLLINGER_SQUEEZE_CANDLE_SEC   = 300      # candle period in seconds (300 = 5m)
BOLLINGER_SQUEEZE_LOOKBACK_H   = 6        # hours to look back for squeeze formation
BOLLINGER_SQUEEZE_COOLDOWN_MIN = 30       # min minutes between signals per token+direction
BB_SQUEEZE_LONG_RSI_MIN = 60              # brain_auditor 2026-10-07 — block low-RSI squeeze LONG entries. 30d: RSI<60=10T 30%WR -$0.44 vs >=60=61T 63.9%WR +$0.18. Winners avg RSI 76. Squeeze-break in weakness = catching knife.
BB_SQUEEZE_LONG_RSI_MAX = 65              # brain_auditor 2026-10-11 — block overbought squeeze LONG entries (chop band). 30d LONG rsi_14: 60-65=9T 100%WR +$0.86 0HML (KEEP) | 65-70=11T 54.5% -$0.42 4HML | 70+=18T 61.1% -$0.14 6HML. Block 65+: saves $1.47 losers, costs $0.91 tiny winners (avg win $0.054 vs avg loss $0.123 — bad-RR tail). 7d: 65+=15T 46.7% -$0.87 8HML vs 55-65=9T 88.9% +$0.58. Squeeze already ran above 65 — we're buying someone else's exhaustion. Paired with MIN=60 → live window 60-65 only.

# bb_bounce.py — mean reversion for ranging markets
BB_BOUNCE_ENABLED = False    # CEO KILLED 2026-08-27 — 48h 9T/11.1%WR/-$0.74. Degraded after re-enable. NEVER_REENABLE.
BB_BOUNCE_PLUS_ENABLED = True   # RE-ENABLED 2026-09-09 — NORMAL 77% WR, EXTREME 62% WR. HIGH blocked via volatility_gate_v2.
BB_BOUNCE_MINUS_ENABLED = True    # RE-ENABLED 2026-09-09 — EXTREME 81% WR, NORMAL 57% WR. HIGH blocked via volatility_gate_v2.
BB_BOUNCE_SHORT_ENABLED = True    # RE-ENABLED 2026-10-13 — regime data: HIGH 64.3% WR (28T), EXTREME 100% WR (6T), NORMAL 65.5% WR (58T). FLAT is only bad regime (40% 5T) → BB_BOUNCE_SHORT_FLAT_BLOCK. Auto-killed 09-03 on bad day, not regime problem.
BB_BOUNCE_SHORT_FLAT_BLOCK = True  # Block bb-bounce-short in FLAT vol regime (40% WR, 5T — only bad regime)
BB_BOUNCE_SHORT_MOM_MAX = 999.0   # V2 2026-08-29 — REVERTED 2026-08-30 by CEO. Filter too aggressive: 61.7% WR (below 65% kill trigger). Live 47T showed momentum filter killing good entries.
BB_BOUNCE_SHORT_KILL_WR = 60.0    # Kill trigger: WR < 60% over 30+ trades → auto-disable. Changed from 65% per T 2026-08-30.

# ── BB Bounce V2 SHORT (improved) ──────────────────────────────────────
BB_BOUNCE_V2_SHORT_ENABLED = True   # V2 short signal — improved velocity, momentum, volatility filters
BB_BOUNCE_V2_SHORT_KILL_WR = 60.0   # Kill trigger: WR < 60% over 30+ trades
BB_BOUNCE_LONG_ENABLED = False    # CEO KILLED 2026-09-02 — 17T/24h 52.9% WR -$0.36. CEO_PROTECTED+NEVER_REENABLE conflict resolved. NEVER_REENABLE.
BB_BOUNCE_V2_LONG_ENABLED = True   # CEO RE-ENABLED 2026-09-22 on '30d 73T 74%WR +$2.08' — THAT BASIS IS DEAD (does not reproduce in any window; #138 2026-10-25 fresh: 30d 56T 28W 50% -$0.56 | 14d 34T -$1.01 | 7d 18T -$0.55, 7d 16/18 in meta_rsi 45-64 = mid-band bleed already covered by the standing steer; NORMAL -$0.50/38T + EXTREME -$0.37/10T vs FLAT+HIGH +$0.31/8T). KILL BARS FAIL (would kill 28/56 = 50% of 30d winners) -> NO disable. IN FLIGHT: compactor co-signal stamp before the bypass-removal lever can be measured. NEVER_REENABLE=False.

# bb_bounce_v2_long parameters (calibrated from SHORT winner patterns)
BB_BOUNCE_V2_BB_PERIOD = 20
BB_BOUNCE_V2_BB_STDDEV = 1.8
BB_BOUNCE_V2_BB_TOUCH_PCT = 0.15    # max distance from lower band
BB_BOUNCE_V2_BB_MIN_BARS = 30
BB_BOUNCE_V2_BB_WIDTH_MAX = 2.5     # max BB width (percentage) — was 0.5 (dead filter, units mismatch)
BB_BOUNCE_V2_RSI_PERIOD = 14
BB_BOUNCE_V2_RSI_MIN = 35           # min RSI (bounce confirmation — price recovering)
BB_BOUNCE_V2_RSI_MAX = 60           # max RSI — 60-70 killing field (7T 28.6%WR -$0.32/14d, 0 winners >60)
BB_BOUNCE_V2_BOUNCE_MIN_PCT = 0.10  # minimum bounce strength
BB_BOUNCE_V2_VEL_MIN = -0.01        # minimum velocity (price not falling hard)
BB_BOUNCE_V2_MOM_MIN = 0.0          # minimum momentum (uptrend required)
BB_BOUNCE_V2_VOL_MAX = 0.5          # max volatility (low vol = less chop)
BB_BOUNCE_V2_MIN_AGE_SEC = 600      # 10 min minimum candle age

# ── BB Bounce V3 LONG (high-winrate filter set) ─────────────────────────────
# v3_long.py — V2 base + 7 new filters from trade analysis.
# Winners: RSI 30-50, BB position 0.2-0.5, negative speed, fresh signals.
# Losers: Extreme RSI (<20 or >60), stale=True, EXTREME regime, BB >0.6.
BB_BOUNCE_V3_LONG_ENABLED = False   # SIGNAL REPORTER 2026-10-10 — 14d 19T -$0.33 52.6%WR -0.30%avg. Slightly negative expectancy. Re-enable only with fresh backtest showing regime-specific edge.
# ── Core BB params (inherited from v2) ──
BB_BOUNCE_V3_BB_PERIOD = 20
BB_BOUNCE_V3_BB_STDDEV = 1.8
BB_BOUNCE_V3_BB_TOUCH_PCT = 0.20   # max distance from lower band (widened from v2 0.15 — losers had tight proximity, allow slightly further)
BB_BOUNCE_V3_BB_MIN_BARS = 30      # min candles for BB computation
BB_BOUNCE_V3_BB_WIDTH_MAX = 2.5    # max BB width % (same as v2)
# ── RSI filters (new in v3) ──
BB_BOUNCE_V3_RSI_PERIOD = 14
BB_BOUNCE_V3_RSI_MIN = 25          # RSI floor — don't buy extreme oversold (falling knife)
BB_BOUNCE_V3_RSI_MAX = 55          # RSI ceiling — don't chase overbought bounces
BB_BOUNCE_V3_RSI_RECOVERY_BARS = 3 # RSI must be higher than N bars ago (recovery confirmed)
# ── Bounce / velocity / momentum ──
BB_BOUNCE_V3_BOUNCE_MIN_PCT = 0.10 # minimum bounce strength %
BB_BOUNCE_V3_VEL_MIN = -0.5        # 15m velocity minimum % — not free-falling (v2 was -0.01)
BB_BOUNCE_V3_MOM_MIN = 0.0         # 30m momentum minimum (uptrend)
# ── BB position band (new in v3) ──
BB_BOUNCE_V3_BB_POS_MIN = 0.10     # minimum BB position — not at extreme bottom
BB_BOUNCE_V3_BB_POS_MAX = 0.65     # maximum BB position — not chasing near top band
# ── Volume confirmation (new in v3) ──
BB_BOUNCE_V3_VOL_RATIO_MIN = 1.2   # volume must be >= 1.2x 20-bar average (bounce confirmed)
BB_BOUNCE_V3_VOL_LOOKBACK = 20     # bars for volume average
# ── Volatility / age ──
BB_BOUNCE_V3_VOLATILITY_MAX = 0.5  # max volatility %
BB_BOUNCE_V3_MIN_AGE_SEC = 600     # min candle age (10 min)
BB_BOUNCE_V3_STALE_MAX_AGE_SEC = 300  # max signal age (5 min) — fresh signals only
# ── Speed filter (new in v3) ──
BB_BOUNCE_V3_SPEED_MIN = -1.0      # absolute speed floor — block free-falling (<-1% in 15m)
# ── Regime-aware confidence ──
BB_BOUNCE_V3_CONF_BASE = 72
BB_BOUNCE_V3_CONF_CAP = 88
BB_BOUNCE_V3_REGIME_NORMAL_MULT = 0.0   # CEO 2026-10-06 post-freeze — NORMAL is WORST habitat (30d 16T 50%WR −$0.39; HIGH 6T 66.7% +$0.09). Was 1.1 (DRIFT-B). conf-clamp root fix shipped with this: bb_bounce_v3_long.py returns conf=0 when regime mult=0.0 so NORMAL never emits. STANDALONE_BYPASS removal (brain_auditor) + vol_gate NORMAL 0.0 already live.
BB_BOUNCE_V3_REGIME_HIGH_MULT = 1.0     # full confidence in HIGH
BB_BOUNCE_V3_REGIME_EXTREME_MULT = 0.7  # penalty in EXTREME (weakest regime)
BB_BOUNCE_V3_REGIME_FLAT_MULT = 0.9     # mild penalty in FLAT (low energy)

# bb_bounce_v2_short parameters (calibrated from SHORT winner patterns)
BB_BOUNCE_V2_SHORT_BB_PERIOD = 20
BB_BOUNCE_V2_SHORT_BB_STDDEV = 1.8
BB_BOUNCE_V2_SHORT_BB_TOUCH_PCT = 0.15    # max distance from upper band
BB_BOUNCE_V2_SHORT_BB_MIN_BARS = 30
BB_BOUNCE_V2_SHORT_RSI_PERIOD = 14
BB_BOUNCE_V2_SHORT_RSI_OVERBOUGHT = 55    # require stronger overbought
BB_BOUNCE_V2_SHORT_BOUNCE_MIN_PCT = 0.08  # minimum bounce strength
BB_BOUNCE_V2_SHORT_VEL_5M_MAX = 0.0       # block if 5m velocity > 0% (price rising)
BB_BOUNCE_V2_SHORT_MOM_MAX = 0.005        # block if momentum > 0.005 (uptrend)
BB_BOUNCE_V2_SHORT_MIN_PRICE_RANGE_PCT = 2.0  # block low-vol tokens (2h range < 2%)
BB_BOUNCE_V2_SHORT_MIN_VOLUME_RATIO = 1.0 # volume confirmation
BB_BOUNCE_V2_SHORT_REQUIRE_2_CANDLE = True # require 2 consecutive overbought candles

# ── Standalone Bypass Signals ──────────────────────────────────────────────
# Signals that can bypass the confluence gate (single-source allowed).
# Backtested and proven edge when firing solo.
# Used in signal_compactor.py at 7 locations (confluence gate + preserve filter).
# CEO 2026-08-12 — removed 'hzscore' (standalone LONG 11T -$0.16 36.4% WR 24h, combos profitable)
# CEO 2026-08-17 — removed 'accel-300' (40T/7d 55% WR -$0.30, net negative), 'wave_catcher' (killed), 'range_breakout_short' (killed)
# CEO 2026-08-25 — removed 'hl_copy_trader' (5T/8h 0% WR -$2.41. Copy delay = enters after move over. Requires confluence to fire.)
STANDALONE_BYPASS_SIGNALS = (
    'pump-chain', 'pump_chain',  # chain correlation — fires when coin is pumping, BTC flat irrelevant (2026-09-12)
    'mover_long', 'mover+', 'mover-',  # momentum breakout — 85.7% WR, works solo (2026-09-12)
    'mtf-regime-trend+', 'mtf-regime-trend-',  # regime alignment + momentum entry — works solo (2026-10-01)
    # open-skies+ KILLED 2026-09-17 (11T/36.4%WR -$0.73, wave_phase=falling, NEVER_REENABLE)
    'stop_hunt_reversal_long',
    'spike_exhaustion_short', 'bb_bounce', 'bb-bounce-short', 'bb-bounce-long', 'bb-bounce-v2-long', 'bb-v2-short',
    # bb-bounce-v3-long REMOVED from bypass 2026-10-06 brain_auditor — DRIFT-A root cause.
    # Vol gate NORMAL 0.0 was already correct but STANDALONE_BYPASS skipped it (bb-bounce-v3-long+
    # source rstrips to bb-bounce-v3-long). NORMAL habitat 14d 15T 46.7%WR -$0.43; HIGH kept via
    # confluence path + ('HIGH','bb-bounce-v3-long')=1.0 override. Zero trades opened after Oct 5
    # so near-term impact ~0; closes the hole for future NORMAL slips.
    'bb-squeeze',  # bollinger squeeze breakout — works solo (2026-10-01)
    # jup-liq: liquidation cascade is a self-contained event — confluence with
    # another signal would just delay entering the forced flow (T 2026-11-05).
    # bare form rstrips +/- at both compactor match sites.
    'jup-liq', 'jup_liq_cascade_long', 'jup_liq_cascade_short',
    # linreg-fade: validated univariate-regression fade (brain/linreg-fade-
    # research.md). Solo entry is the INTENDED observation mode — all other
    # safety filters (blacklists, regime gates, vol gate, speed, winrate)
    # still apply; only the 2-type confluence requirement is waived, same as
    # jup-liq. Without this the signal never approved (0/57, bug_hunter
    # 2026-11-05 CRITICAL) and could never collect the 2-week sample.
    'linreg-fade',
    # atr-trend: single self-contained trigger (ATR cross + 15m/4h trend
    # agreement) — solo entry is the INTENDED shadow-collection mode; confluence
    # would just delay the audited observation. Bare + whole-source forms for
    # the rstrip membership tests at both compactor sites + decider mirror.
    'atr-trend', 'atr-trend+', 'atr-trend-',
    'atr_trend_accel_long', 'atr_trend_accel_short',
    'mtf-regime-trend',  # multi-timeframe regime trend — works solo (2026-10-01)
    'tl-bounce',  # trendline bounce — works solo (2026-10-06)
    'hmacd-mtf', 'hmacd_mtf',  # multi-timeframe MACD — works solo (2026-10-09). Added underscore variant — signal source uses underscores.
    # bb-bounce-v2-long: source for bb_bounce_v2_long.py (signal_type='bb_bounce_v2_long').
    # brain_auditor 2026-10-18 requery: 30d 51T 49.0%WR -$0.36 / all-time 56T 48.2% -$0.81 —
    # the OLD justification "30d 73T 74%WR +$2.08 WINNER" does NOT reproduce in any window
    # (all-time n=56). Borderline keeper, NOT a winner: keep bypass ONLY because TAT shadow
    # (position_manager 7b-shadow, T=55m) needs live fires to its 14d review. Kill/bypass
    # removal decision requires a FRESH backtest — do not cite the dead number.
    'range_breakout', 'range_breakout_short',
    'continuation', 'continuation_long', 'continuation_short',
    'accel-300',
    'accel-30',  # regex-stripped variant of accel-300 (trailing digits removed)
    'accel-300-',  # trailing-dash variant — re-enabled 2026-09-22 (CEO: ZEN SHORT +8.92%)
    'trend-ride', 'trend-ride+',  # established uptrend + RSI 50-70 momentum — T directive 2026-10-05 (bare form for confluence gate matching)
    'accel-300-breakout',  # ATR breakout signal — works solo (2026-09-13)
    'accel-300-v2-short',  # strong trend momentum SHORT — structural breakout signal, works solo
    'accel-300-v2-long',   # strong trend momentum LONG — structural breakout signal, works solo
    'accel-300-v2-long-5m',  # strong trend momentum LONG 5m — 5m timeframe variant
    'accel-300-v3-long',  # V3 pullback LONG — structural breakout signal, works solo
    'accel-300-v3-short',  # V3 anti-bottom-catch SHORT — structural breakout signal, works solo
    # ponytail: accel-300-v4-short removed — killed Sep 11 (5T/20%WR -$0.26)
    'oversold-bounce+', 'oversold-bounce',  # oversold bounce LONG — mean reversion at extreme oversold, works solo
    # breakout-long removed — killed 2026-09-17 (4T/7d 25%WR -$0.35)
    'inv-accel-300-v2',  # mean reversion — structural exhaustion signal, works solo
    'return_exhaustion_short', 'return-exhaustion-short',  # underscore + hyphen variants (2026-09-23: hyphen variant was missing, blocking GOAT SHORT)
    'hzscore', 'return_exhaustion_long',
    'r2l-long', 'r2-trend-long', 'r2-trend-short', 'r2v2-long', 'tl-bounce+',
    # ponytail: ema300-dip-long removed — dead (2T/7d 0%WR -$0.40)
    # ponytail: ema300-dip-short removed — killed Sep 8
    'squeeze-reversal+', 'squeeze-reversal-',  # BB squeeze → mean-reversion breakout — works solo
    'grind-breakout+', 'grind-breakout-',  # steady grind + late breakout — works solo
    'grind-breakout-v2+', 'grind-breakout-v2-', 'grind-breakout-v2', 'grind_breakout_v2',  # compression → volume breakout — works solo (2026-10-10). Bare form needed: _src_stripped strips +/- but keeps digits.
    'volume-buildup+', 'volume-buildup-', 'volume-buildup', 'volume_buildup',  # sustained volume buildup — works solo (2026-10-11). Bare form needed: compactor strips +/- for matching.
    'tl_break_long', 'tl_break_short',
    'atr-spike',
    'ct-hot',
    'liq-hunt',  # liquidation cluster contrarian — structural, regime-agnostic
    'neutral-sniper-short',  # StochRSI+CMF oversold SHORT — mean-reversion, works solo (2026-09-11)
    'macd-div',  # MACD divergence — counter-trend, works solo
    'slow-grind',  # slow grinding downtrend — works solo in low-volatility markets
    'confluence',  # meta-signal — validates persistence + compounding of first-order signals
    'btc-pump-rider',  # BTC breakout → alt lagging LONG — works solo
    'pump-catcher', 'pump-catcher+', 'pump-catcher-',  # momentum breakout — fires on explosive moves, standalone
    'pump-chain-v5',  # V5 with velocity + continuum oscillator filters — works solo (2026-09-10)
    # pump-chain/pump_chain: NOT bypassed — PM Trail + RR Engine both manage (tightest SL wins)
    'range-reversion-long', 'range-reversion-short',  # mean-reversion for flat markets — 88% eventually profitable, standalone bypass
    'btc-wave',  # BTC EMA300 crossover + volume surge — BTC-only, high-conviction wave pattern
    'coil-spring',  # volume contraction pullback in bullish trend — works solo, backtested +3.3R
    'open-skies', 'open-skies+', 'open-skies-',  # re-enabled 2026-09-21 for 48h testing (CEO)
    'grind-accum', 'grind-accum+', 'grind-accum-',  # enter during accumulation, ride the spike — works solo (2026-09-21)
    'resistance-break',  # resistance break + pullback LONG — structural breakout, works solo
    'volume-breakout', 'volume-breakout+', 'volume-breakout-',  # volume-confirmed breakout — works solo, wins in EXTREME (67% WR)
    'volume-breakout-long',  # volume-confirmed breakout LONG — standalone bypass (2026-09-14)
    'volume-breakout-short', 'volume-breakout-short-',  # volume-confirmed breakout SHORT — standalone bypass (2026-09-23)
    'grind-trend', 'grind-trend+', 'grind-trend-',  # accumulation grind — steady drift, works solo (2026-09-19)
    'sma20-dip',  # SMA20 pullback LONG — mean reversion at SMA20, works solo
    'pump-chain', 'pump-chain+', 'pump-chain-',  # chain correlation momentum — standalone bypass (2026-09-13)
    'pump-chain-v6', 'pump-chain-v6+', 'pump-chain-v6-',  # V6 both directions — chain correlation, works solo (spec rev1 §6.2)
    'rr-struct-v2', 'rr-struct-v2-',  # RR structural v2 — support/resistance structure, works solo (2026-09-14). v2+ KILLED CEO 2026-09-15
    'rr-struct-v',  # regex-stripped variant (trailing digits removed: v2 -> v)
    'warrior-sr-confirm', 'warrior-sr-confirm+', 'warrior-sr-confirm-',  # Warrior S/R confirm — support/resistance breakout, works solo (2026-09-14)
    'doji-bottom-long',  # doji exhaustion at bottom — mean-reversion LONG, works solo
    'continuum', 'continuum+', 'continuum-',  # continuum score extremes — structural momentum, works solo (2026-09-08)
    'continuum-osc', 'continuum-osc+', 'continuum-osc-',  # continuum oscillator — structural momentum, works solo (2026-09-13)
    'continuum-trend', 'continuum-trend+', 'continuum-trend-',  # continuum trend — structural trend alignment, works solo (2026-09-21)
    'mover', 'mover+', 'mover-',  # fast mover momentum — volume-confirmed breakout, works solo (2026-09-08)
    'neutral-sniper-long', 'neutral-sniper-short',  # mean-reversion for NEUTRAL regime — StochRSI+CMF, designed for flat markets
    'pullback-entry', 'pullback-entry+', 'pullback-entry-',  # post-impulse consolidation — mean-reversion, works solo
    'squeeze-reversal', 'squeeze-reversal+', 'squeeze-reversal-',  # BB squeeze → mean-reversion breakout — works solo
    'grind-breakout', 'grind-breakout+', 'grind-breakout-',  # steady grind + late breakout — works solo
    'hh-hl',  # Structure Sniper — multi-confluence market structure breakout, works solo
    'ema300-breakthrough',  # EMA300 breakthrough — 15m breakout confirmation, works solo
    'trend_purity',  # EMA30 purity-based LONG/CRASH SHORT — directional momentum, works solo
    'rr-struct',  # structural R:R quality signal — Grade A/B, R:R ≥ 3.0, works solo
    'rr-struct-v2+',  # v2 LONG with falling-knife filter — works solo
    'trend-ignition',  # early-stage breakout — volume spike + compression, works solo
    # rs/rs-r/rs-s REMOVED 2026-09-29 — poor performance, requires confluence (2+ signal types)
    'breakout-pullback', 'breakout-pullback+', 'breakout-pullback-',  # breakout + pullback confirmation — standalone bypass (2026-09-25)
    'ai-trader', 'ai-trader+', 'ai-trader-',  # AI-driven signal from trade-watchdog — full market context, standalone bypass
    # 'hl_copy_trader' / 'hl-copy-trader' REMOVED from bypass 2026-11-20 — CEO
    # 20261120T002223Z Phase 1 item 3 (SPLIT ruling, APPROVED): quality filter
    # measurably failing (30d 22T 22.7%, p=0.017) -> confluence gate (2+ sources)
    # now applies to hl-copy fills. If still bleeding 7d at the read, flip
    # HL_COPY_SIGNAL_PLUS/MINUS_ENABLED=False (owner self_learner, due 11-21);
    # feeds ugb-bypass-hole12-15. HL_COPY_SIGNAL_* flags untouched here.
    # 'ai-trader-trend' added 2026-12-21 with the LIVE flip (CEO: 'make it
    # live'): the trendline breaks carry 89 shadow episodes (the +24h
    # edge +5,569pts, the fix-era gens green) — without the lone-pass the
    # confluence gate would block every single-source trendline signal.
    # Revert = remove the name. (Its first commit, 6a6409fa, claimed this
    # addition but the edit's anchor failed — this commit makes it true.)
    'ai-trader-trend',
    'jup_yolo_long', 'jup_yolo_short', 'jup_yolo_mirrored',  # CEO 2026-10-09: JUP YOLO leaderboard mirror — proven +4000% uPnL conviction
    # 'ichimoku' REMOVED from tuple 2026-10-20 bug_hunter — direction-agnostic membership
    # loosened SHORT too. Now handled by direction-aware gate in signal_compactor.py
    # that consults ICHIMOKU_LONG_BYPASS_ENABLED (so auto-revert actually works).
)

# ── LONG-BYPASS SHORT_BIAS BLOCK (CEO SHIP-LIVE 2026-11-04, consult 20261104) ─
# ADD-ONLY flag — no existing value changed.
# The long-heavy STANDALONE_BYPASS_SIGNALS list above must NOT admit a LONG fill
# when the coin's 4h regime is SHORT_BIAS. Worst cell in the 2026-11-03 harvest
# (brief-long-bias-short-market-2026-11-03): 94T -$0.65/14d for LONG in
# SHORT_BIAS — untouched by fix round 2, which only moved SHORT-side gates and
# the SHORT ceiling. T authorized the LIVE flip ("running out of time").
# POLARITY: True  = BLOCK bypass-admitted LONGs when get_regime_4h() ==
#                   'SHORT_BIAS' (live since 2026-11-04, CEO T-override)
#           False = block off — bypass admits LONGs in SHORT_BIAS again (REVERT)
# SCOPE: the BYPASS PATH ONLY. A multi-source confluence LONG (2+ unique signal
#   types) in SHORT_BIAS is NOT touched, and no SHORT is touched — this flag
#   gates only single-type admissions that rely on STANDALONE_BYPASS membership.
#   (Normal multi-source confluence LONGs in SHORT_BIAS are unaffected.)
# Exec-time hook: decider_run.execute_trade — the single choke point every fill
#   routes through (plus the delayed-entry path) — log tag
#   [LONG-BYPASS-SHORT-BIAS-BLOCK]. Regime read = the established fresh
#   signal_compactor.get_regime_4h() (PG momentum_cache), same read fix-round-2
#   used. Registry: long-bypass-regime-shadow (superseded shadow -> LIVE here).
# METRIC: LONG fills in SHORT_BIAS -50% within 48h.
# BAR / auto-revert: if the 14d net of the blocked cohort > 0, convert back to
#   shadow (set this flag False). Revert = set this flag False.
LONG_BIAS_BYPASS_SHORT_BIAS_BLOCK_ENABLED = True


# ── ichimoku LONG bypass (CEO 2026-10-20) ─────────────────────────────────────
# Regime-conditional loosening: ichimoku LONG gets standalone bypass ONLY while
# ICHIMOKU_LONG_BYPASS_ENABLED is True. ichimoku SHORT is NEVER bypassed.
# Pre-registered kill criteria: if loosened LONG cohort 24h WR < 40%, auto-revert
# (vacation_guardrail.py flips this flag to False — the compactor reads it).
# Shadow logging: every gate that WOULD have blocked a loosened trade logs it.
# CEO KILL 2026-11-04 (hail-mary consult 20261104T161050Z, ticket
# ichimoku-bypass-lowjoin-ticket, due 11-05): bypass shadow join ~0.15% — below
# the registry's own "join_rate below floor -> auto-KILL ticket" rule → ticket
# EXECUTED: True -> False. RE-ENABLE ONLY ON A BACKTEST that justifies the lane
# (same rule as registry entry ichimoku-short-pause). Scope: this value only —
# ICHIMOKU_SHORT_PAUSE_* and ICHIMOKU_LONG_BYPASS_SHADOW are untouched.
ICHIMOKU_LONG_BYPASS_ENABLED = False      # ichimoku LONG standalone bypass — compactor reads this flag; DISABLED 2026-11-04 (CEO hail-mary, ticket ichimoku-bypass-lowjoin-ticket, join 0.15% below floor)
ICHIMOKU_LONG_BYPASS_MIN_WR = 40.0         # auto-revert if loosened cohort WR < this
ICHIMOKU_LONG_BYPASS_MIN_TRADES = 5        # need 5+ trades before evaluating WR
ICHIMOKU_LONG_BYPASS_SHADOW = True         # shadow-log what WOULD have blocked loosened trades

# ── Shadow Bypass Registry (T directive 2026-10-21) ──────────────────────────
# T wants ALL old/disabled signals simulated in shadow mode to collect data.
# CEO approved: shadow-only, staged rollout, zero live-flag changes.
#
# These signals are DISABLED (their *_ENABLED flags are False) but we want
# shadow_trader to simulate what would happen if they fired.
#
# CRITICAL: shadow_bypass fires are tagged 'shadow_bypass=true' in shadow log
# so analysis cleanly separates "passed real gates" from "would have passed".
#
# Do NOT weaken CONFLUENCE_EXPIRY for live — it's the one gate proven helping.
#
# Stage A: signals killed for parameter reasons or with positive WR in some regime
# Stage B: currently gate-blocked signals
# Stage C: structurally-killed signals (knife-catching, momentum-fade) — rarely flip
SHADOW_BYPASS_SIGNALS = {
    # Stage A: parameter-killed or regime-specific winners
    'bb-squeeze-': {
        'reason': 'SHORT side killed (66.9%WR research but -$1.16/7d live)',
        'direction': 'SHORT',
        'stage': 'A',
    },
    'bb-bounce-v3-long': {
        'reason': 'Removed from STANDALONE_BYPASS 2026-10-06 (DRIFT-A)',
        'direction': 'LONG',
        'stage': 'A',
    },
    'volume-breakout-long': {
        'reason': 'KILLED Oct 13 (12T 0%WR) — shadow shows 11.8% WR, flip test shows SHORT would be profitable',
        'direction': 'LONG',
        'stage': 'A',
    },
    'hmacd_mtf-+': {
        'reason': 'HMACD_MTF_PLUS_ENABLED=False (killed Oct 13) — source: hmacd_mtf-+',
        'direction': 'LONG',
        'stage': 'A',
    },
    'doji-bottom-long': {
        'reason': 'Shadow shows 54.3% WR but -$18.4% total — needs different exit',
        'direction': 'LONG',
        'stage': 'A',
    },
    
    # Stage B: gate-blocked signals
    # bug_hunter fix: use actual source values, not signal_type names
    'ichimoku-': {
        'reason': 'Blocked by SHORT-REGIME-GATE in NORMAL/HIGH (source: ichimoku-)',
        'direction': 'SHORT',
        'stage': 'B',
    },
    'ichimoku+': {
        'reason': 'Single-source, blocked by CONFLUENCE-GATE (source: ichimoku+)',
        'direction': 'LONG',
        'stage': 'B',
    },
    'rs-r': {
        'reason': 'Support/resistance LONG — single-source, blocked by CONFLUENCE-GATE',
        'direction': 'LONG',
        'stage': 'B',
    },
    'rs-s': {
        'reason': 'Support/resistance SHORT — single-source, blocked by CONFLUENCE-GATE',
        'direction': 'SHORT',
        'stage': 'B',
    },
    
    # Stage C: structurally-killed signals (rarely flip)
    'open-skies+': {
        'reason': 'KILLED 2026-09-17 (11T/36.4%WR -$0.73, wave_phase=falling, NEVER_REENABLE)',
        'direction': 'LONG',
        'stage': 'C',
    },
    'squeeze-cross+': {
        'reason': 'DISABLED 2026-07-28: 0% WR on LONG',
        'direction': 'LONG',
        'stage': 'C',
    },
    'squeeze-cross-': {
        'reason': 'DISABLED 2026-08-02: 40% on SHORT — no edge',
        'direction': 'SHORT',
        'stage': 'C',
    },
    'rs-broken-short': {
        'reason': 'DISABLED 2026-07-21 — broken support SHORT = 26.5% WR, massive drag',
        'direction': 'SHORT',
        'stage': 'C',
    },
    'rs-broken-resistance-long': {
        'reason': 'DISABLED — broken resistance LONG, momentum is bearish',
        'direction': 'LONG',
        'stage': 'C',
    },
    'vel-hermes+': {
        'reason': 'CEO 2026-08-04 — KILLED. 0% WR (12 trades 7d), -$1.61',
        'direction': 'LONG',
        'stage': 'C',
    },
    'vel-hermes-': {
        'reason': 'AUTO-DISABLED by signal_decay_detector',
        'direction': 'SHORT',
        'stage': 'C',
    },
}

# Shadow bypass master switch
SHADOW_BYPASS_ENABLED = True  # Master switch for shadow bypass registry

# ── Shadow Signals Runner (T directive 2026-10-22) ─────────────────────────────
# Runs disabled signal detectors in shadow mode every 10 minutes via pipeline.
# ZERO impact on live trading — no flags changed, no writes to live signals DB.
# Captures signals to shadow_trader with shadow_bypass=true tag.
SHADOW_SIGNALS_RUNNER_ENABLED = True  # Master switch for shadow signals runner
SHADOW_SIGNALS_RUNNER_STAGES = ('A', 'C')  # Which stages to run (B already fires)

# ── Trade Watchdog LLM gate ───────────────────────────────────────────────────
# run_watchdog.sh runs the deterministic trade_watchdog.py FIRST (always), then
# spawns the opencode deep-analysis agent. That agent was firing UNCONDITIONALLY
# even when there were no open trades to watch — 44% of cycles (78/178) had
# open_count==0, each burning a full session (~69k tokens). CEO 2026-10-27
# approved gating Step 2 on open_count. Deterministic steers still emit every
# cycle regardless; this only skips the LLM prose pass.
# Set to 0 to restore the old always-run behavior.
WATCHDOG_LLM_MIN_OPEN_TRADES = 1     # skip agent when open_count < this
WATCHDOG_LLM_STALE_HOURS = 6         # safety valve: always run if last agent analysis older than this (keeps a flat system under periodic review)

# ── AI Trader Signal ──────────────────────────────────────────────────────────
# The trade-watchdog opencode agent runs every 30 min with full market context.
# Every hour, if < max positions, it picks ONE coin and writes to ai_trader_state.json.
# ai_trader_signal.py reads that file and fires via add_signal().
AI_TRADER_ENABLED = False           # CEO 2026-10-19 — automated picks 30% WR vs manual 45%, disabled per CEO verdict. Manual trades unaffected.
AI_TRADER_MIN_CONFIDENCE = 60       # minimum confidence for AI trader to fire
AI_TRADER_STATE_TTL_MINUTES = 45    # state file older than this = stale, don't fire
AI_TRADER_COOLDOWN_HOURS = 2        # per coin+direction cooldown
AI_TRADER_PRICE_MAX_AGE_MINUTES = 5 # reject if price data older than this
AI_TRADER_RSI_DRIFT_MAX = 15        # brain_auditor 2026-10-17: reject if |fire_rsi - pick_rsi| > this. APT pick 57.1→fill 33.7 (Δ23.4) hard_max_loss; watchdog steer +4 loss pattern. Drift guard only — absolute RSI ceilings kill winners (RSI>=60 14d 4W 3L blocks GRASS+0.07/INJ+0.13). Revert: set 999.

# range_finder.py — range-bound mean reversion (flat BB, multi-touch)
RANGE_FINDER_ENABLED = False  # CEO 2026-08-16: DISABLED. 9T/7d 33.3% WR -$0.14. R:R 0.12:1 (avg win +0.05% vs avg loss -0.43%). Never captures gains. Drags down all combos (hzscore+,range_finder+ and bb_bounce+,range_finder+ both bleeding). Re-enable when R:R >1:1.
RANGE_FINDER_PLUS_ENABLED = False # TESTING 2026-08-15 — re-enabled for testing. Was disabled 2026-08-10 (20T -$0.44). Monitor winrate.
RANGE_FINDER_MINUS_ENABLED = False   # CEO KILLED 2026-08-16 — 3T 0% WR -$0.12 (48h SHORT). Bleeds both directions. Re-enable only in confirmed downtrend.
RANGE_FINDER_SHORT_ENABLED = False   # CEO KILLED 2026-08-16 — range_finder SHORT dead. All range_finder variants disabled.

# range_breakout.py — breakout from tight range with retest confirmation
RANGE_BREAKOUT_ENABLED = False   # CEO KILLED 2026-08-16 — 8T 25% WR -$0.41 (7d). All variants dead.
RANGE_BREAKOUT_PLUS_ENABLED = False   # SIGNAL REPORTER 2026-08-15 — 8T 25% WR -$0.41 (7d). Kill LONG.
RANGE_BREAKOUT_MINUS_ENABLED = False # range_breakout- SHORT — DISABLED, use range_breakout_short instead
RANGE_BREAKOUT_SHORT_ENABLED = False  # AUTO_KILLED 2026-08-17 — 0% WR 3T (0W 3L -$0.17). Below threshold at 2T for 3+ cycles, now 3T confirmed.
RANGE_BREAKOUT_SHORT_EMA_PERIOD = 200  # EMA period for trend filter — block SHORT above this EMA
RANGE_BREAKOUT_BB_PERIOD = 30        # Bollinger Band period
RANGE_BREAKOUT_BB_STDDEV = 1.8       # Band width (1.8σ, matches range_finder)
RANGE_BREAKOUT_BB_WIDTH_MAX = 0.04   # Max band width % to consider range-bound (4%)
RANGE_BREAKOUT_BB_SLOPE_MAX = 0.001  # Max BB middle slope per candle (flat bands)
RANGE_BREAKOUT_LOOKBACK = 100        # 5m candles to analyze (8+ hours)
RANGE_BREAKOUT_TOUCH_MIN = 3         # Min band touches to confirm range
RANGE_BREAKOUT_TOUCH_WINDOW = 50     # Lookback for counting touches
RANGE_BREAKOUT_RETEST_PCT = 0.3      # tightened 2026-08-12 — enter earlier on retest
RANGE_BREAKOUT_BOUNCE_MIN = 0.03     # tightened 2026-08-12 — less bounce required
RANGE_BREAKOUT_BREAKOUT_WINDOW = 15  # tightened 2026-08-12 — look further back for breakout
RANGE_BREAKOUT_INVALIDATION_WINDOW = 5  # Candles to check for invalidation
RANGE_BREAKOUT_COOLDOWN_HOURS = 2    # Cooldown per token+direction
RANGE_BREAKOUT_CONF_BASE = 70        # Base confidence — bumped 2026-08-12 08:27 from 65, range_breakout+ 28.6% WR
RANGE_BREAKOUT_CONF_CAP = 88         # Max confidence (system ceiling)
RANGE_BREAKOUT_RSI_LONG_MAX = 70     # Skip LONG if RSI above this (overextended)
RANGE_BREAKOUT_RSI_SHORT_MIN = 30    # Skip SHORT if RSI below this (overextended)

# Mean-reversion velocity gate — block entries when price still trending against signal
MEAN_REVERSION_VEL_ENABLED = True
MEAN_REVERSION_VEL_THRESHOLD = 0.015  # V2 2026-08-29 — tightened from 0.15. MoE panel: 84.6% WR vs 58.9% baseline. Catches falling/rising knife entries.
MEAN_REVERSION_VEL_THRESHOLD_SHORT = 0.015  # V2 2026-08-29 — tightened from 0.6. Symmetric with LONG threshold.

# Spike exhaustion filter — block entries after sharp 5m moves (likely exhausted)
# Applied to range_breakout, hzscore, bb_bounce to prevent chasing spikes
SPIKE_EXHAUSTION_VEL_5M_THRESHOLD = 0.5  # block if abs(5m velocity) > 0.5% (spike exhaustion)

# Signal staleness — reject trade if price moved too far since signal fired
# Prevents entering after opportunity has passed (e.g., bb_bounce fires near lower BB,
# price rallies to upper BB by execution time)
SIGNAL_STALENESS_PRICE_PCT = 0.25  # block if price moved >0.25% since signal (bb_bounce-specific)
SIGNAL_STALENESS_MAX_AGE_MIN = 5   # V2 2026-08-29 — increased from 3. Code Architect: 3 min too tight for pipeline timing.

# pump-chain+ stale block — 0% WR when stale (5 trades 7d -$0.73). Fresh is 50% WR +$0.45.
# Block pump-chain+ signals older than this threshold.
PUMP_CHAIN_STALE_BLOCK_AGE_MIN = 10  # brain_auditor 2026-09-16 — data: 5 stale trades, 0 wins

# pump-chain+ HIGH regime block — 14T/7d 35.7%WR +$0.19 (noise). EXTREME 57.1%WR +$1.65 (edge).
# Block pump-chain+ LONG in HIGH regime to free slots for proven EXTREME edge.
PUMP_CHAIN_LONG_HIGH_BLOCK_ENABLED = True  # signal_reporter 2026-10-21: HIGH 38T 37%WR -$0.48 (all-time) + 24h HIGH 3T 0W -$0.43. EXTREME 100T 43%WR +$3.89 kept. Prior False from 2026-09-22 CEO re-enable.
PUMP_CHAIN_SHORT_HIGH_BLOCK_ENABLED = True  # brain_auditor 2026-10-07 — HIGH is the bleed regime. 14d HIGH 7T 14.3%WR -$0.66 | NORMAL 7T 71.4% +$0.43. 30d HIGH 27T 44.4%WR -$0.42 | NORMAL 12T 75% +$0.53. Block HIGH, keep NORMAL+EXTREME. ADA 2026-10-07 HIGH RSI 56 SHORT lost — shorted bullish coin. Prior False from Sep 22 re-enable.
PUMP_CHAIN_SHORT_EXTREME_BLOCK_ENABLED = False  # brain_auditor 2026-10-07 20:30 UTC REVERT of signal_reporter a907babd True. CEO re-enabled vol_gate ('EXTREME','pump-chain-'):1.0 same day ("every dump is a SHORT"). 30d meta-RSI EXTREME: >=60 n=18 61.1%WR +$0.37 (PAYS); <45 n=33 42.4% -$1.18 (blocked by SHORT_RSI_HARD_FLOOR=45). Block killed 26/32 14d EXTREME winners incl APT +0.53 trail. HIGH_BLOCK=True + HARD_FLOOR=45 + CUT_LOSER_PNL=-1.50 are the real defenses. signal_reporter 7d -$0.60 was one noisy window.

# bb-squeeze+ LONG EXTREME regime block — 12T 50%WR -$0.15 EXTREME (hard_sl/hard_max_loss).
# HIGH 63.6%WR +$0.14, NORMAL 66.7%WR kept. signal_reporter 2026-10-02.
BB_SQUEEZE_LONG_EXTREME_BLOCK_ENABLED = True

# EMA periods
SQUEEZE_CROSS_EMA_FAST      = 5       # fast EMA period
SQUEEZE_CROSS_EMA_SLOW      = 180     # slow EMA period
SQUEEZE_CROSS_LOOKBACK      = 250     # candle lookback (EMA_SLOW + buffer)
# ATR squeeze
SQUEEZE_CROSS_ATR_PERIOD    = 20      # ATR calculation period
SQUEEZE_CROSS_ATR_RATIO     = 0.9     # ATR < ratio × avg → squeeze
SQUEEZE_CROSS_ATR_AVG_WIN   = 50      # rolling average window for ATR
# Gap widening
SQUEEZE_CROSS_WIDEN_BARS    = 3       # gap must be widening over last N bars
# Cooldown
SQUEEZE_CROSS_COOLDOWN      = 60      # bars between signals per token+direction
# Confidence scoring
SQUEEZE_CROSS_CONF_BASE     = 70      # base confidence
SQUEEZE_CROSS_CONF_SQZ      = 10      # bonus for deep squeeze
SQUEEZE_CROSS_CONF_WIDEN    = 5       # bonus for strong widening
SQUEEZE_CROSS_CONF_MAX      = 90      # confidence cap

COUNTER_FLIP_ENABLED     = False   # controlled by counter_flip_signal.py independently

# ── Wyckoff Accumulation/Distribution Signal ────────────────────────────────
# wyckoff.py — detects Wyckoff accumulation springs (LONG) and distribution
# upthrusts (SHORT) using volume and price structure analysis on 5m candles.
WYCKOFF_ENABLED = False   # CEO 2026-08-05 — 0% WR (48h). DISABLED.
WYCKOFF_PLUS_ENABLED = False    # KILLED 2026-10-31 (registry wyckoff-shadow default: zero tagged lines 14d, Oct-15 co-source premise failed; audit 9e6368df auto-KILL). NOTE: registry text said 'SHADOW_MODE=False' — that would have gone LIVE (wyckoff.py:552 falls to add_signal when shadow off); PLUS/MINUS False kills at :514 BEFORE shadow/live — polarity corrected.
WYCKOFF_MINUS_ENABLED = False   # KILLED 2026-10-31 (see WYCKOFF_PLUS_ENABLED note)
# CEO Sep 9 ruling, formalized 2026-10-13 (daily_orchestrator): co-source pairing
# undelivered past Oct 11 EOD → wyckoff shadow-only until a validated volume/rs
# co-source exists. Fires log to data/wyckoff_shadow.jsonl, never enter the live
# signals table. Bypass REJECT stands (plans/2026-10-09-wyckoff-bypass-verdict.md:
# n=5 ex4h −2.23%). Flip False only with CEO GO + pairing backtest.
WYCKOFF_SHADOW_MODE = True

# ── EMA300 Angle Signal ────────────────────────────────────────────────────────
# ema_angle.py — detects when EMA300 starts lifting from flat (LONG setup)
# or flattening from steep (SHORT setup). Fires when angle crosses steep territory
# with positive momentum. Designed as confluence signal, always pairs with another.
#
# LONG (ema-angle+): flat → steep transition using arctan(Δprice_20 / price) in RADIANS
#   STEEP threshold = 0.5 rad (26.6°)  |  CEILING = 1.0 rad (45°)  |  FLAT_WINDOW = 10 bars
#   NOTE: T specified 0.5-1.0 rad directly as the thresholds
#   was_flat: all angles < 0.5 rad for last FLAT_WINDOW bars
#   is_steep: angle >= 0.5 rad AND < 1.0 rad
#   accelerating: angle_speed > EMA_ANGLE_MIN_SPEED
#
# SHORT (ema-angle-): angle <= p25 (25th percentile) with negative speed — unchanged
#
EMA_ANGLE_LOOKBACK          = 500   # candles for angle history and EMA300
EMA_ANGLE_SLOPE_PERIOD      = 20    # bars for slope calculation
EMA_ANGLE_SPEED_PERIOD      = 10    # bars for angle speed (rolling diff)
EMA_ANGLE_PERCENTILE_LONG   = 75    # p75 for LONG — angle must be this steep (unused, radian threshold used)
EMA_ANGLE_PERCENTILE_SHORT  = 25    # p25 for SHORT — angle must be this flat
EMA_ANGLE_STEEP_THRESHOLD_RAD = 0.5   # 30° — minimum angle for LONG steep territory (radians)
EMA_ANGLE_CEILING_RAD         = 1.0   # 45° — ceiling, don't fire into parabolic (radians)
EMA_ANGLE_FLAT_WINDOW         = 10    # bars to check was_flat before crossing
EMA_ANGLE_MIN_SPEED           = 0.00001  # minimum angle_speed (radians over speed_period) — must be positive for LONG
EMA_ANGLE_MIN_BARS          = 310   # minimum bars needed for EMA300 + angle calc
EMA_ANGLE_COOLDOWN_MIN      = 1    # minutes between signals per token+direction
EMA_ANGLE_ENABLED           = False
EMA_ANGLE_PLUS_ENABLED      = True   # ema-angle+ LONG
EMA_ANGLE_MINUS_ENABLED     = True   # ema-angle- SHORT
EMA_ANGLE_CONFIDENCE_BASE   = 62   # base confidence (structural bonus adds on top)
EMA_ANGLE_STEEP_BONUS_MAX   = 15   # max bonus when angle is in extreme territory
EMA_ANGLE_MOMENTUM_BONUS_MAX = 10   # max bonus when angle_speed is very high
EMA_ANGLE_RECENCY_BONUS_MAX = 8    # max bonus for fresh signals

# ── OpenClaw Signal Killswitches ───────────────────────────────────────────────
# oc_signal_importer.py reads OC workspace files and calls add_signal().
# Set to False to block all OC signal sources from entering the Hermes pipeline.
OC_MTF_MACD_ENABLED    = False  # oc-mtf-macd+, oc-mtf-macd- — BLOCKED
OC_RSI_ENABLED         = False  # oc-rsi+, oc-rsi- — BLOCKED (rsi only, no edge)
OC_MTF_RSI_ENABLED     = False  # oc-mtf-rsi+, oc-mtf-rsi- — BLOCKED in blacklist
OC_PENDING_ENABLED     = False  # oc-pending-breakout, oc-pending-* — BLOCKED

# ── Momentum Killswitches ──────────────────────────────────────────────────────
# NOTE: momentum+/momentum- had NO Layer 2 kill-switch in signal_schema.py add_signal().
# Adding here. Registry scripts (scripts/signals/) removed their Layer 1 guards,
# so Layer 2 is the only gate.
MOMENTUM_ENABLED          = False  # momentum bare — BLOCKED (no independent confirmation)
MOMENTUM_PLUS_ENABLED     = False  # momentum+ — BLOCKED
MOMENTUM_MINUS_ENABLED    = False  # momentum- — BLOCKED

# MTF Momentum: bare blocked, directional variants pass (keep directionality)
MTF_MOMENTUM_ENABLED      = False  # mtf_momentum bare — BLOCKED
MTF_MOMENTUM_PLUS_ENABLED = False  # BLOCKED 2026-05-06 — poison co-signal, 0% WR in combos
MTF_MOMENTUM_MINUS_ENABLED = False  # BLOCKED 2026-05-06 — poison co-signal, 0% WR in combos

# Phase Accel: same situation as momentum — removed Layer 1 guard from registry scripts
PHASE_ACCEL_ENABLED        = False  # phase_accel bare — BLOCKED
PHASE_ACCEL_PLUS_ENABLED   = True   # phase-accel+ — PASS (was not blacklisted)
PHASE_ACCEL_MINUS_ENABLED  = True   # phase-accel- — PASS (was not blacklisted)

# ── Standalone Executor Killswitches ───────────────────────────────────────────
# pump_hunter and zscore_pump are standalone executors — they manage their own
# positions and bypass the signal pipeline. Killswitches here prevent them from
# firing if enabled/disabled state gets out of sync after reboot.
PUMP_HUNTER_ENABLED        = False  # set False to block pump_hunter from firing

# ── Pump Catcher (momentum breakout signal) ────────────────────────────────────
# Catches early-stage momentum breakouts by detecting price acceleration.
# Unlike pump_hunter (reversion/fade), this RIDES the spike via LONG entries.
# Replaces dead volume-based detection with price-based velocity + acceleration.
PUMP_CATCHER_ENABLED        = False  # CEO KILLED 2026-08-27 — 21T/7d 33.3% WR -$0.39, 76.2% ATR_SL hit rate. Entries after exhausted moves. NEVER_REENABLE without regime filter.
PUMP_CATCHER_PLUS_ENABLED   = False # LONG entries
PUMP_CATCHER_MINUS_ENABLED  = False  # SHORT entries — disabled initially (catch pumps only)
# Detection thresholds
PUMP_CATCHER_VELOCITY_MIN   = 0.8    # min % move in 3 bars to qualify as explosive (tightened 0.5→0.8 — 76% ATR_SL hit rate, entries after exhausted moves)
PUMP_CATCHER_VELOCITY_BARS  = 3      # bar window for velocity computation
PUMP_CATCHER_ACCEL_MIN      = 0.0    # min acceleration (current velocity - prior velocity)
PUMP_CATCHER_TREND_EMA      = 20     # EMA period for trend filter (price must be above)
PUMP_CATCHER_RSI_MAX        = 55     # max RSI — skip if overbought (tightened 65→55 — avoid chasing overextended entries, 76% ATR_SL)
PUMP_CATCHER_RSI_MIN        = 30     # min RSI — skip if oversold
PUMP_CATCHER_RSI_PERIOD     = 14     # RSI computation period
PUMP_CATCHER_ZSCORE_MAX     = 2.0    # max z-score — skip if overextended (MERL had 2.31)
PUMP_CATCHER_BB_MAX         = 1.0    # max BB position — skip if above upper band (MERL had 1.08)
PUMP_CATCHER_BB_PERIOD      = 20     # Bollinger Band period
PUMP_CATCHER_BB_STDDEV      = 2.0    # Bollinger Band standard deviation
PUMP_CATCHER_VOL_MAX_5BAR   = 2.0    # max 5-bar price change % — skip if too volatile (CASHCAT had 4.5%)
# TP/SL — asymmetric (ride winners, cut losers)
PUMP_CATCHER_TP_PCT         = 3.0    # take profit at 3% from entry
PUMP_CATCHER_SL_PCT         = 1.0    # stop loss at 1% from entry
PUMP_CATCHER_TRAILING_ACTIVATE = 1.5 # activate trailing stop at +1.5%
PUMP_CATCHER_TRAILING_DISTANCE = 0.8 # trail by 0.8% from peak
# Confidence scoring
PUMP_CATCHER_CONFIDENCE_BASE = 70    # base confidence (boosted for hotset competitiveness)
PUMP_CATCHER_CONFIDENCE_CAP  = 88    # max confidence
# Dedup and risk
PUMP_CATCHER_COOLDOWN_BARS  = 10     # bars between signals per token (~10 min on 1m)
PUMP_CATCHER_MAX_POSITIONS  = 3      # max concurrent pump-catcher positions
PUMP_CATCHER_MIN_PRICE_ROWS = 30     # minimum 1m bars for EMA/RSI computation
PUMP_CATCHER_MAX_STALENESS_MIN = 5   # max minutes hotset entry can be old before blocking execution
PUMP_SL_PCT = 0.015   # 1.5% stop loss for pump catcher (moved from signal_gen.py 2026-08-27)
PUMP_TP_PCT = 0.025   # 2.5% take profit for pump catcher (moved from signal_gen.py 2026-08-27)

# DEPRECATED — zscore_pump_hunter.py is disabled.
# Pipeline-integrated version is signals/zscore_pump.py (uses tpsl_utils via signal_compactor).
ZSCORE_PUMP_ENABLED        = False  # DEAD — standalone removed, use signals/zscore_pump.py instead
# Z-Score Pump (pipeline-integrated signal — migrated from standalone zscore_pump_hunter.py)
ZSCORE_PUMP_NEW_ENABLED    = False   # master kill-switch for signals/zscore_pump.py (new pipeline)
ZSCORE_PUMP_PLUS_ENABLED   = True   # zscore-pump+ LONG — PASS
ZSCORE_PUMP_MINUS_ENABLED  = True   # zscore-pump- SHORT — PASS
ZSCORE_PUMP_LOOKBACK       = 150     # default lookback bars for z-score computation
ZSCORE_PUMP_THRESHOLD           = 3.0    # was 2.2 — structural moves at 100-bar lookback
ZSCORE_PUMP_DIVERGENCE_VEL_THD  = -0.5   # was -0.3 — sharper rejection of tired moves
ZSCORE_PUMP_COOLDOWN_BARS  = 5     # bars before re-fire allowed (~10 min on 1m)
ZSCORE_PUMP_MIN_SIGNALS_FOR_TUNED = 15  # tokens need this many tuned signals before using tuned params
ZSCORE_PUMP_USE_TUNER        = False   # True = use tuned params from zscore_momentum_tuner.db; False = always use hermes_constants defaults

# ── Z-Score Divergence Filter ─────────────────────────────────────────────────
# When z-score is extremely elevated then CRASHING while price still makes marginal
# new highs = negative divergence = imminent reversal trap. These params gate it.
ZSCORE_PUMP_DIVERGENCE_ENABLED = True   # reject signals with negative divergence
ZSCORE_PUMP_DIVERGENCE_LOOKBACK = 30   # short-term lookback for spot momentum check (separate from signal lookback)
ZSCORE_PUMP_DIVERGENCE_EXTREME_Z = 3.5  # z above this = overextended on spot lookback
ZSCORE_PUMP_DIVERGENCE_BARS     = 5     # need this many declining z-velocity bars to confirm

# ── MTP-ZScore (Multi-Timeperiod Z-Score) ───────────────────────────────────────
# Trend-following signal: ALL 3/3 periods (50/100/150-bar) must agree on direction.
# abs(z) used ONLY for bounds check; direction always from sign (z>0=LONG, z<0=SHORT).
MTP_ZSCORE_ENABLED         = False    # master kill-switch
MTP_ZSCORE_PLUS_ENABLED    = True    # LONG
MTP_ZSCORE_MINUS_ENABLED   = True    # SHORT

# Per-period Z-Score bounds
# If |z| is BELOW Z_MIN → reject (not meaningful for this period)
MTP_ZSCORE_LB_SHORT        = 50     # short/structural period (was 14 — too fast, noise)
MTP_ZSCORE_LB_MID          = 100    # medium period (was 50)
MTP_ZSCORE_LB_LONG         = 150    # long/structural period
Z_SHORT_Z_MIN              = 1.5    # was 2.0 — 3x more signals, same/better WR
Z_SHORT_Z_MAX              = 5.0    # was 3.0 — cap only true blow-offs
Z_MID_Z_MIN                = 1.5    # was 2.0
Z_MID_Z_MAX                = 4.5    # was 3.0
Z_LONG_Z_MIN               = 1.5    # was 2.0
Z_LONG_Z_MAX               = 4.0   # was 3.0
MTP_ZSCORE_MIN_AGREE       = 3       # 3/3 — ALL periods must vote same direction
MTP_ZSCORE_BASE_CONF       = 80
MTP_ZSCORE_CONF_BONUS      = 5
MTP_ZSCORE_COOLDOWN_BARS   = 20     # was 5 — prevent signal spam

# ── Z-Score Rising (Momentum Onset Signal) ─────────────────────────────────────
# Fires when z-score CROSSES above threshold AND is rising (velocity > 0).
# Designed to catch pump starts while avoiding noise from persistently elevated z.
# Logic: prev_z < TH <= cur_z AND (cur_z - prev_z) > 0 → rising momentum onset
ZSCORE_RISING_ENABLED     = False  # CEO KILLED 2026-08-07 — 38.6% WR (44 trades 7d), -$1.37. No edge.
ZSCORE_RISING_PLUS_ENABLED = False  # CEO KILLED 2026-08-07 — master ZSCORE_RISING killed
ZSCORE_RISING_MINUS_ENABLED = False # Re-enabled 2026-08-05. WR=41% (17 trades 7d), +$0.03.
ZSCORE_RISING_LOOKBACK     = 20     # bars for z-score computation
ZSCORE_RISING_THRESHOLD    = 2.5    # z must cross this threshold
ZSCORE_RISING_VEL_BARS     = 5      # lookback for z-velocity (cur_z - z_N_bars_ago)
ZSCORE_RISING_COOLDOWN_BARS = 10    # bars before re-fire (~10 min on 1m)
ZSCORE_RISING_MAX_BARS     = 200    # max bars to load per token from DB
ZSCORE_RISING_CONF_MIN     = 50.0  # minimum confidence score
ZSCORE_RISING_CONF_SCALE   = 5.0   # confidence = conf_min + abs(z_curr) * scale
ZSCORE_RISING_CONF_MAX     = 95.0  # maximum confidence score

# ── Hot-Set Gate ────────────────────────────────────────────────────────────────
FAST_MOMENTUM_ENABLED     = False  # fast_momentum bare — BLOCKED
FAST_MOMENTUM_PLUS_ENABLED = True  # fast-momentum+ — PASS (was not blacklisted)
FAST_MOMENTUM_MINUS_ENABLED = True  # Re-enabled 2026-08-10 — backtested: 0.08 accel threshold = 80% WR

# ── Hot-Set Gate ──────────────────────────────────────────────────────────────
# HOTSET_ENABLED=True  → hot-set is the gate (default). Signals must survive
#                         signal_compactor compaction cycles before executing.
# HOTSET_ENABLED=False → hot-set bypass. The next PENDING signal that fires
#                         (after blacklist/cooldown/regime checks) executes
#                         immediately without surviving hot-set cycles.
HOTSET_ENABLED = True
# ── APPROVED hotset PIN (CEO 20261116T153048Z, registry hotset-pin-approved-shadow) ──
# POLARITY: HOTSET_PIN_APPROVED=False (default, ENFORCE) => zero behavior — fell-out
# APPROVED signals expire exactly as before, rotation byte-identical. True (enforce step,
# CEO label ONLY at the registered bar) => keep fell-out APPROVED signals eligible through
# hotset rotation (skip the fell-out expiry + re-add their prev-hotset entry to hotset.json).
HOTSET_PIN_APPROVED = False
# POLARITY: HOTSET_PIN_SHADOW=True (shadow) => log [HOTSET-PIN-SHADOW] WOULD-PIN lines at
# the fell-out site (log-only, ENFORCE still False). False => zero shadow lines (probe).
HOTSET_PIN_SHADOW = True
# HH_HL_ENABLED — see Signal Family Killswitches section (line ~398)

# ── Signal Expiry ─────────────────────────────────────────────────────────────
# How long a PENDING signal can go without being refired before it expires.
# 5min was too aggressive for signals that fire on 5m candles (volume-buildup
# needed the full 20min window to accumulate). 15min gives compactor time to
# process signals that fire on slower timeframes.
SIGNAL_EXPIRY_MINUTES = 15              # minutes without refire before EXPIRED

# ── Confluence Gate ───────────────────────────────────────────────────────────
# When True (default): single-source signals are blocked from hot-set (require 2+ sources).
# When False: single-source signals are allowed to pass through.
CONFLUENCE_REQUIRED = True   # DO NOT DISABLE — paralysis was caused by 5min expiry (now 10min) and dead hours (now fixed)
CONFLUENCE_NEUTRAL_RELAX = True  # CEO 2026-08-16: In NEUTRAL regime (102/104 tokens flat), allow single-type signals through. Addresses signal starvation (21T today, need 30+). Does NOT disable confluence for trending regimes.

# ── Accel-300 Standalone Bypass ──────────────────────────────────────────────
# When a single-source accel-300 has very high confidence, bypass confluence gate.
# Problem: confluence gate blocks pure accel-300 signals (no RS co-signal) even when
# accel-300 is very strong. Strong accel-300 alone should sometimes fire.
ACCEL_300_STANDALONE_BYPASS_ENABLED = False  # CEO KILLED 2026-08-17 — 40T/7d 55% WR -$0.30. Net negative despite PM_TRAIL capturing winners. ATR_SL kills losers. Never reenable without proven edge.
ACCEL_300_STANDALONE_BYPASS_CONFIDENCE = 70  # minimum confidence for standalone bypass

# ── Dead-Hours Entry Filter ───────────────────────────────────────────────────
# Block entries during low-liquidity hours (whitewater, no wave).
# Surfing principle: "You can't force a wave — you read it, position yourself."
#
# Data basis (2572 PostgreSQL trades, 2026-07-28):
# - inv-accel-300-: Dead=17.2% WR vs Active=37.8% WR → block during dead hours
# - inv-accel-300+: Dead=18.8% WR vs Active=31.0% WR → block during dead hours
# - accel-300+:     Dead=16.7% WR vs Active=33.3% WR → block during dead hours
# - accel-300-:     Dead=50.5% WR vs Active=47.8% WR → DO NOT block (performs better)
#
# Config:
#   DEAD_HOURS_ENABLED = master toggle (False = no filtering at all)
#   DEAD_HOURS_START/END = hour range in UTC
#   DEAD_HOURS_SIGNALS = list of signal prefixes to block during dead hours
#   DEAD_HOURS_DEFAULT = True = block ALL signals not in list, False = only block listed signals
DEAD_HOURS_ENABLED = False  # disabled 2026-08-07 — past 24h showed dead hours can be productive
DEAD_HOURS_START = 3   # 03:00 UTC
DEAD_HOURS_END = 8     # 08:00 UTC
DEAD_HOURS_SIGNALS = [
    # ALLOWLIST — only these signals fire during dead hours (DEFAULT=True blocks everything else)
    'accel-300-',       # 50% WR during dead hours
    'zscore-rising',    # 239 signals/hr — primary signal source
    'vel-hermes',       # active signal with wins
    'hzscore',          # added 2026-08-06 — confluence signal, 100% WR (1 trade) during dead hours
    'return_exhaustion', # added 2026-08-06 — was blocked, caused LTC hot-set stall
    'ma100-cross',      # added 2026-08-06 — CC SHORT blocked by dead hours
    'vortex_break',     # added 2026-08-06 — CC SHORT blocked by dead hours
]
DEAD_HOURS_DEFAULT = True  # True = block ALL signals not in allowlist (was False — only blocked 4 signals, dead hours WR=16%)

# ── Targeted Signal Inversion ──────────────────────────────────────────────────
# Invert direction for specific signals that are statistically proven losers.
# Replaces the old _FLIP_SIGNALS global flip (tested 2026-07-28, gave 13.8% WR — worse).
#
# Data basis: 200 closed trades analyzed 2026-07-28.
# inv-accel-300+ LONG:  77 trades, 29% WR, -3.59% total → flip LONG→SHORT
# accel-300+ LONG:       9 trades, 22% WR, -1.53% total → flip LONG→SHORT
#
# WHY NOT INVERT inv-accel-300- SHORT (23% WR, -6.17%)?
# Inverting SHORT→LONG means catching a falling knife (price below EMA300 and falling).
# Only invert after monitoring confirms the inverted direction works.
SIGNAL_INVERSION_ENABLED = False  # Disabled 2026-07-28 — phase-aware entry should handle this
SIGNAL_INVERSION_MAP = {
    'inv-accel-300+': True,    # 77 trades, 29% WR → flip LONG→SHORT
    'accel-300+':     True,    # 9 trades, 22% WR → flip LONG→SHORT
    # KEEP these (do NOT invert):
    # 'accel-300-':  — 16 trades, 62% WR — best signal
    # 'sqx+'        — already disabled via SQUEEZE_CROSS_ENABLED=False
    # 'sqx-'        — 10 trades, 40% WR — borderline, don't invert yet
    # 'inv-accel-300-' — 66 trades, 23% WR — worst signal, but invert→LONG is catching falling knife
}

# ── Contrarian LIVE — SHADOW-RECKONING disposition #1 (CEO consult 20261027T024741Z) ──
# T sign-off 2026-10-27 (session answer to shadow-reckoning go). Scope: prefix fade only.
# Evidence: contrarian shadow 894 events; pump-chain- fade OOS 64.7% n=348 (independent
# auditor + CEO run #170 re-confirmed); contrarian_monitor PROMOTE bar = 55% WR over
# ≥14d span; 30d classification table (contrarian_shadow.py) has pump-chain- as LOSER
# (43.2% WR, −$0.57/111T). Applied inside decider_run._apply_inversion step 0 (same
# call sites + downstream gate validation as the live dynamic-inversion path).
# DO NOT add 'btc-pump-rider+' — its flip cohort measured 28.6% (flipped-WORSE), stays shadow.
# DEMOTED 2026-11-13 brain_auditor #257: pre-reg watch-pc-flip-demote-55 bar breached —
# join reads 12:30Z 56.6% / 16:30Z 52.9% / 16:38Z 53.1% (reproduced) all <55% at n=350,
# monotone decay 64.6%→52.9% since 10-27; live fade cohort 38T 39.5% WR net 0.00.
# Shadow-only again. Re-promote requires flip-WR >=58% + CEO/T sign-off.
CONTRARIAN_LIVE_ENABLED = False
CONTRARIAN_LIVE_PREFIXES = {'pump-chain-'}

# ── Dynamic Signal Inversion (WR-based auto-invert) ────────────────────────────
# Automatically inverts signals whose 24h win-rate drops below threshold.
# Complementary to SIGNAL_INVERSION_MAP (static overrides).
# Queries signal_outcomes DB at trade time — no extra scripts needed.
DYNAMIC_INVERSION_ENABLED = True        # master toggle for auto-inversion
INVERT_WR_THRESHOLD = 30                # auto-invert when WR < this %
INVERT_MIN_TRADES = 5                   # need at least this many trades before inverting
INVERT_LOOKBACK_HOURS = 24              # performance window (hours)
INVERT_CACHE_TTL = 300                  # cache WR lookups for 5 min (seconds)
# Signals to monitor for auto-inversion (signal_type values from signal_outcomes).
# If a signal's WR drops below threshold, its direction is flipped at execution.
INVERT_SIGNALS = [
    'zscore-rising+',       # currently 0% WR — will auto-invert LONG→SHORT
    'zscore-rising-',       # currently 0% WR — will auto-invert SHORT→LONG
    # tl_break_long/short removed 2026-08-06 — 100% WR, dynamic inversion was
    # flipping good signals to wrong direction (31.6% of trades inverted)
    # Add more signal types here as needed:
    # 'velocity+',
    # 'velocity-',
]

# ── Trend Alignment Filter ─────────────────────────────────────────────────
# Block signals that don't align with 1H EMA trend direction.
# Backtest: 275 trades → 74 trades, PnL -$4.05 → +$3.28
TREND_FILTER_ENABLED = True
TREND_FILTER_TIMEFRAME = '15m'
TREND_FILTER_EMA_FAST = 20
TREND_FILTER_EMA_SLOW = 50
TREND_FILTER_NEUTRAL_PCT = 0.6 # EMA spread % for neutral zone — narrowed from 0.5 by self_learner (more restrictive)
TREND_FILTER_CACHE_TTL = 300    # cache EMA values for 5 min

# ── TREND-ALIGN momentum check ─────────────────────────────────────────────
# Minimum velocity % for coin to override BTC trend penalty
# Coin must have velocity > threshold AND be above/below SMA to be considered rising/falling
TREND_ALIGN_VELOCITY_THRESHOLD = 0.5  # 0.5% velocity over 5 candles (15m)

# ── Macro Deployment Gate ─────────────────────────────────────────────────
# Check market conditions before trading. Adjust position sizing.
MACRO_GATE_ENABLED = True
MACRO_HIGH_VOL_THRESHOLD = 0.05  # 5% ATR = high volatility → STOP
MACRO_LOW_WR_THRESHOLD = 30      # WR < 30% → REDUCE
MACRO_REDUCE_SIZE_MULT = 0.5     # 50% sizing when REDUCE

# ── Self-Learning System ─────────────────────────────────────────────────
# Auto-detect signal decay and adjust parameters (scientific method)
SELF_LEARNER_ENABLED = True
SELF_LEARNER_MIN_TRADES = 10    # Need at least 10 trades to judge
SELF_LEARNER_WR_THRESHOLD = 0.30  # Below this = tighten filters
SELF_LEARNER_WR_TARGET = 0.40     # Target win rate
SELF_LEARNER_PARAM_STEP = 0.05    # 5% per iteration
SELF_LEARNER_MAX_ADJUSTMENTS = 3  # Max changes per day
SELF_LEARNER_MIN_BETWEEN = 15    # Min trades between changes

# ── Persistent Decision Log ──────────────────────────────────────────────
# Log every trade decision with reasoning, learn from outcomes
DECISION_LOG_ENABLED = True
DECISION_LOG_PATH = '/root/.hermes/data/decisions.json'
DECISION_LOG_MAX_ENTRIES = 1000
DECISION_LOG_CACHE_TTL = 300

# ── Vortex Break Signal (NEW 2026-08-05) ──────────────────────────────────────
# vortex_break.py — Vortex Indicator + ADX trend confirmation
# Uses true range (high-low) directional movement, not price closes.
# Catches trend inception via VI crossover + ADX strength filter.
VORTEX_BREAK_ENABLED = False   # CEO 2026-08-27 — zombie signal, master on but both directions off, consuming thread pool for zero output. NEVER REENABLE.
VORTEX_BREAK_PLUS_ENABLED = False   # SIGNAL REPORTER 2026-08-09 — vortex_break_long LONG: 22.2% WR (9 trades 24h), -$0.18. 7d: 25 trades, 44% WR, -$0.19. Compounds hemorrhaging. KILLED.
VORTEX_BREAK_MINUS_ENABLED = False   # CEO 2026-08-10 — sub-threshold, cluttering hotset. bb-bounce-short,hzscore- handles SHORT side.
VORTEX_BREAK_MIN_CONFIDENCE = 80    # CEO 2026-08-05 — lowered from 95 for paper testing

# ── Return Exhaustion Signal (NEW 2026-08-05) ────────────────────────────────
# return_exhaustion.py — percentile exhaustion + momentum divergence
# Catches turning points when short-term returns are at statistical extremes
# AND fast/slow momentum diverge (fast turning while slow hasn't caught up).
RETURN_EXHAUSTION_ENABLED = False    # auto_1hr 2026-08-18 — 3T/0%WR -$0.21, auto-kill threshold crossed
RETURN_EXHAUSTION_PLUS_ENABLED = True    # return_exhaustion+ LONG (extreme negative)
RETURN_EXHAUSTION_MINUS_ENABLED = False  # CEO 2026-08-08 — 14 trades, -$0.64 across combos. hemorrhaging like hzscore-.
RETURN_EXHAUSTION_SHORT_ENABLED = False  # CEO 2026-10-13 RECALIBRATION — 1 closed trade ever (0W −$0.11). Fires → PENDING → expires uselessly. Disable to stop wasted compaction cycles.
RETURN_EXHAUSTION_MIN_CONFIDENCE = 90  # raised 2026-08-07 (was 70) — 48h data: <90 conf = 37.5% WR, 90+ = 72% WR

# ── Engulfing Candle Signal ──────────────────────────────────────────────
# engulfing.py — Detect large single-candle moves after tight consolidation
# Migrated to 5m timeframe (2026-09-08) for chart visibility
ENGULFING_ENABLED = True
ENGULFING_PLUS_ENABLED = True           # LONG (bullish engulfing)
ENGULFING_MINUS_ENABLED = True          # SHORT (bearish engulfing)
ENGULFING_MIN_MOVE = 0.25               # min candle move % to qualify (5m)
ENGULFING_PRIOR_RANGE = 0.15            # max prior N-candle range % (tight consolidation, 5m)
ENGULFING_LOOKBACK = 5                  # candles to check for prior range (=25 min on 5m)
ENGULFING_VOLUME_RATIO = 1.5            # volume must be 1.5x average
ENGULFING_CONF_BASE = 75               # base confidence
ENGULFING_CONF_CAP = 88               # max confidence

# ── Volume Breakout Signal ────────────────────────────────────────────────────
# volume_breakout.py — Volume spike + price momentum confirmation
# Family: Volume (pairs with ANY other family for 2-type confluence)
# NEW 2026-08-30 — backbone signal to address signal starvation
VOLUME_BREAKOUT_ENABLED = True         # master toggle
VOLUME_BREAKOUT_PLUS_ENABLED = False   # LONG — KILLED brain_auditor 2026-10-13: post-Oct10-re-enable cohort 12T 0%WR -$1.32 (EXTREME home habitat post-HIGH-block-fix 8T 0% -$0.59). CEO's "regime issue not signal issue" thesis falsified by post-fix data. Re-enable only with fresh backtest + CEO approval.
VOLUME_BREAKOUT_MINUS_ENABLED = False  # SHORT — KILLED brain_auditor 2026-10-15: 0/3 all-time 0%WR −$0.37 (IO/USELESS/PUMP all losses in 48h). In STANDALONE_BYPASS, fires freely. LONG side already killed Oct 13 (12T 0%WR). Re-enable only with fresh backtest + CEO approval.
VOLUME_BREAKOUT_SPIKE_MULT = 2.0       # volume must be >= 2x average
VOLUME_BREAKOUT_AVG_PERIOD = 20        # bars for average volume
VOLUME_BREAKOUT_MOMENTUM_BARS = 3      # bars for price momentum
VOLUME_BREAKOUT_RSI_PERIOD = 14        # RSI period
VOLUME_BREAKOUT_COOLDOWN_MINUTES = 60  # cooldown per token
VOLUME_BREAKOUT_LONG_HIGH_BLOCK_ENABLED = True  # HIGH regime block CEO 2026-10-10 — 30d HIGH 10T 30%WR -$0.79 | EXTREME 19T 68.4% +$3.56 | NORMAL 9T 66.7% +$0.31. Regime specialist: keep EXTREME+NORMAL, block HIGH.
VOLUME_BREAKOUT_LONG_RSI1M_FLOOR = 35  # brain_auditor 2026-10-10 — 1m freefall guard. 5m RSI gate (rsi_val>50) can lag a 1m dump: YGG 2026-10-10 LONG at 5m RSI>50 while 1m RSI 22.2, bb_pos 1.10, HML -$0.14. All-time vol-breakout meta_rsi<40 = 1T 0W; 30d winners below 40 = 0. Blocks knife catches only; mid-band/oversold winners (rsi_1m>=35) untouched.

# ── Volatility Momentum Signal (NEW 2026-10-24, shadow-data mining) ───────────
# vol_momentum.py — EXTREME-vol trend-continuation signal, both directions.
# Thesis (brain/shadow_trades.db, 17,321 shadow signals, brief 2026-10-24):
# in EXTREME volatility, oversold+falling BELOW EMA300 = SHORT continuation
# (not reversal); overbought+rising ABOVE EMA300 = LONG continuation (not
# exhaustion). Mean-reversion at the extremes is the losing pattern to avoid.
# Family: Momentum. Habitat: EXTREME ONLY (ATR% > VOLMOM_ATR_PCT_MIN).
VOLMOM_ENABLED = False            # master toggle — SHADOW MODE (enable after validation, CEO approval)
VOLMOM_PLUS_ENABLED = False       # LONG — overbought (RSI>70) momentum continuation
VOLMOM_MINUS_ENABLED = False      # SHORT — oversold (RSI<35) momentum continuation
VOLMOM_ATR_PCT_MIN = 1.5          # ATR% floor = EXTREME regime (matches volatility_gate_v2.classify_volatility boundary)
VOLMOM_SHORT_RSI_MAX = 35         # SHORT: 5m RSI(14) must be BELOW this (oversold continuation)
# ⚠️ COLLISION (2026-10-24 signal_analyst): VOLMOM_MINUS with RSI<35 SHORT is hard-dead
# at execution time — OVERSOLD_SHORT_RSI_MAX=35 knife guard (BANANA lesson) rejects on EVERY
# path (brain.py, decider_run.py, ai_trader_precheck.py), and SHORT_RSI_HARD_FLOOR=45 blocks
# RSI<45 SHORTs. Shadow-data thesis (oversold SHORT continuation in storms) directly conflicts
# with the BANANA guardrail. Do NOT enable VOLMOM_MINUS_ENABLED without an explicit CEO ruling
# on the guardrail. VOLMOM_PLUS (LONG) has no such collision (RSI 70-75 LONG band is kept open).
VOLMOM_LONG_RSI_MIN = 70          # LONG: 5m RSI(14) must be ABOVE this (overbought continuation)
VOLMOM_EMA_PERIOD = 300           # EMA period for trend confirmation (5m closes)
VOLMOM_EMA_MIN_CANDLES = 350      # EMA warmup + buffer (closed 5m candles)
VOLMOM_VOL_MULT = 1.2             # volume confirmation: last 5m bar >= 1.2x 20-bar avg (price without volume is noise)
VOLMOM_VOL_AVG_PERIOD = 20        # bars for average volume
VOLMOM_COOLDOWN_MINUTES = 60      # per token+direction cooldown
VOLMOM_MAX_PRICE_AGE_MIN = 10     # skip token when latest price older than this
VOLMOM_CONF_BASE = 65             # base confidence
VOLMOM_CONF_FLOOR = 55            # min confidence (above add_signal's 50 floor)
VOLMOM_CONF_CAP = 88              # max confidence
VOLMOM_CONF_EXTREME_BONUS = 5     # +5 when ATR% >= 2x the EXTREME floor (deep storm)
VOLMOM_CONF_RSI_BONUS = 5         # +5 when RSI is 5+ pts beyond the extreme band edge

# ── Volume Breakout Continuation Signal (NEW 2026-10-24, shadow-data mining) ──
# volbreak_cont.py — LONG-only. volume_breakout_short was the best shadow-data
# performer (14T 100% WR +1.70 avg EXTREME; 20T 100% WR +1.63 HIGH); this is the
# LONG mirror: volume spike + 3-bar breakout in EXTREME vol, uptrend-confirmed.
# Family: Volume. Habitat: EXTREME ONLY (ATR% > VOLBREAK_CONT_ATR_PCT_MIN).
VOLBREAK_CONT_ENABLED = False       # master toggle — SHADOW MODE (enable after validation, CEO approval)
VOLBREAK_CONT_PLUS_ENABLED = False  # LONG direction (SHORT side is legacy volume_breakout_short, killed 2026-10-15)
VOLBREAK_CONT_VOL_MULT = 2.0        # volume >= 2x 20-bar average (matches VOLUME_BREAKOUT_SPIKE_MULT)
VOLBREAK_CONT_VOL_AVG_PERIOD = 20   # bars for average volume
VOLBREAK_CONT_ATR_PCT_MIN = 1.5     # ATR% floor = EXTREME regime (matches volatility_gate_v2.classify_volatility boundary)
VOLBREAK_CONT_BREAKOUT_BARS = 3     # close must exceed the HIGH of the previous N bars
VOLBREAK_CONT_EMA_PERIOD = 300      # EMA period for trend confirmation (5m closes)
VOLBREAK_CONT_EMA_MIN_CANDLES = 350 # EMA warmup + buffer (closed 5m candles)
VOLBREAK_CONT_COOLDOWN_MINUTES = 60 # per token cooldown
VOLBREAK_CONT_MAX_PRICE_AGE_MIN = 10 # skip token when latest price older than this
VOLBREAK_CONT_CONF_BASE = 65        # base confidence
VOLBREAK_CONT_CONF_FLOOR = 55       # min confidence (above add_signal's 50 floor)
VOLBREAK_CONT_CONF_CAP = 88         # max confidence
VOLBREAK_CONT_CONF_VOL_BONUS = 5    # +5 when vol ratio >= 2x the spike threshold

# ── Range Reversion Signal ─────────────────────────────────────────────────────
# range_reversion.py — Mean-reversion for flat/ranging markets (NEUTRAL regime)
# Family: Range (pairs with Momentum/Trend for 2-type confluence)
# NEW 2026-08-30 — addresses signal starvation in NEUTRAL regime
RANGE_REVERSION_ENABLED = False           # KILLED 2026-09-02 — 6T/24h 16.7% WR -$0.62. ALL ATR_SL in NEUTRAL. NEVER_REENABLE.
RANGE_REVERSION_PLUS_ENABLED = False      # KILLED 2026-09-02 — part of range_reversion kill
RANGE_REVERSION_MINUS_ENABLED = False    # SHORT DISABLED 2026-09-02 — backtest: 1/5 winners, bleeds in uptrend. Re-enable only in confirmed downtrend.
RANGE_REVERSION_BB_WIDTH_MAX = 0.04      # narrow BB = range confirmed
RANGE_REVERSION_BB_WIDTH_MIN = 0.012     # BB too tight = not enough room for reversion
RANGE_REVERSION_BB_WIDTH_SQUEEZE = 0.025 # tight squeeze = higher confidence
RANGE_REVERSION_TOUCH_ATR_MULT = 0.3    # price within 0.3*ATR of band = touch
RANGE_REVERSION_RSI_OVERSOLD = 42        # LONG: RSI below this (was 35, raised to filter false oversold)
RANGE_REVERSION_RSI_OVERBOUGHT = 65      # SHORT: RSI above this
RANGE_REVERSION_COOLDOWN_MINUTES = 45    # per token cooldown
RANGE_REVERSION_MIN_ATR_PCT = 0.08      # min ATR% to avoid noise

# ── Stoch Extreme Signal ─────────────────────────────────────────────────────
# stoch_extreme.py — fade %K extremes: LONG below 15, SHORT above 90
# Spec: brain/2026-12-30_stoch-extreme-spec.md
# Backtest: brain/backtests/2026-12-30_stoch-extreme/ (135 cells, 14d, top-10 coins)
# SHIPPED OFF 2026-12-30 — flags stay False until CEO approves enable (backtest
# showed the edge is exit-system dependent: trail exit positive, atr/pm negative
# on most cells — independent verification required first per AGENTS.md).
STOCH_EXTREME_ENABLED = False             # master kill-switch
STOCH_EXTREME_PLUS_ENABLED = False        # LONG direction
STOCH_EXTREME_MINUS_ENABLED = False       # SHORT direction
STOCH_EXTREME_K_LENGTH = 300              # %K lookback (chart: 300)
STOCH_EXTREME_K_SMOOTH = 1                # %K smoothing (chart: 1 = raw)
STOCH_EXTREME_LONG_THRESHOLD = 15.0       # fire LONG when %K below this
STOCH_EXTREME_SHORT_THRESHOLD = 90.0      # fire SHORT when %K above this
STOCH_EXTREME_DWELL_BARS = 1              # consecutive closed bars past threshold before firing (fires once per episode)
STOCH_EXTREME_TIMEFRAME = '15m'           # chart timeframe the setup was observed on
STOCH_EXTREME_COOLDOWN_HOURS = 6          # per token+direction cooldown
STOCH_EXTREME_STALENESS_SEC = 2700        # 15m TF + collector-lag headroom (skill default 1800 was too tight for collector cadence)
STOCH_EXTREME_CONF_BASE = 70              # base confidence
STOCH_EXTREME_CONF_CAP = 88               # system ceiling; depth bonus = points past threshold, capped here

# ── Neutral Sniper Signal ───────────────────────────────────────────────────────
# neutral_sniper.py — Mean-reversion confluence for NEUTRAL regime
# Family: MeanReversion (pairs with ANY other family for 2-type confluence)
# NEW 2026-09-05 — addresses signal starvation in NEUTRAL regime
# Uses Stochastic RSI + CMF + ATR range filter (different from BB/RSI signals)
NEUTRAL_SNIPER_ENABLED = False           # DISABLED 2026-09-12 — both directions disabled per T
NEUTRAL_SNIPER_PLUS_ENABLED = False      # DISABLED 2026-09-12 — both directions disabled per T
NEUTRAL_SNIPER_MINUS_ENABLED = False     # DISABLED 2026-09-12 — SHORT has 68% confidence, lowest in queue
NEUTRAL_SNIPER_STOCH_RSI_PERIOD = 14     # RSI period for StochRSI
NEUTRAL_SNIPER_STOCH_RSI_K = 3           # %K smoothing
NEUTRAL_SNIPER_STOCH_RSI_D = 3           # %D smoothing
NEUTRAL_SNIPER_OVERSOLD = 10             # LONG: K below this (widened from 15 — NEUTRAL market needs tighter extremes)
NEUTRAL_SNIPER_OVERBOUGHT = 90           # SHORT: K above this (widened from 85 — NEUTRAL market needs tighter extremes)
NEUTRAL_SNIPER_CMF_PERIOD = 20           # CMF period
NEUTRAL_SNIPER_CMF_LONG_MIN = 0.0        # LONG: CMF must be > 0
NEUTRAL_SNIPER_CMF_SHORT_MAX = 0.0       # SHORT: CMF must be < 0
NEUTRAL_SNIPER_ATR_PERIOD = 14           # ATR period
NEUTRAL_SNIPER_ATR_MAX_PCT = 1.2         # max ATR% (range filter)
NEUTRAL_SNIPER_ATR_MIN_PCT = 0.05        # min ATR% (avoid dead tokens)
NEUTRAL_SNIPER_COOLDOWN_MINUTES = 45     # per token+direction cooldown
NEUTRAL_SNIPER_LOOKBACK_5M = 150         # 5m candles to fetch
NEUTRAL_SNIPER_MIN_BARS = 40             # minimum candles for detection

# ── 100MA Cross Signal ─────────────────────────────────────────────────────
# ma_100_cross.py — Trend reversal at 100-period moving average
# Backtested 14d: SHORT 51.4% WR +0.022%, LONG 46.7% WR +0.010%
# Best on high-ATR tokens (ATR% >= 0.04%)
MA_100_CROSS_ENABLED = False          # DISABLED — replaced by ma_100_cross_long + ma_100_cross_short
MA_100_CROSS_PLUS_ENABLED = False     # CEO 2026-08-10: ma100-cross+,vortex_break_long 5T -$0.14 20% WR (24h), 6T -$0.11 33% WR (7d). bb_bounce+,range_finder+ LONG carries system.
MA_100_CROSS_MINUS_ENABLED = False  # CEO 2026-08-10: all ma100-cross SHORT combos 0% WR in 24h. bb-bounce-short and choch-5 handle SHORT side.     # Re-enabled 2026-08-08 — new ma_100_cross_short.py with tighter params

# ── HL Copy Trading ───────────────────────────────────────────────────────────
# hl_copy_trader.py — Track top Hyperliquid traders and copy their trades
# All HL trades are on-chain and public via API.
HL_COPY_TRADING_ENABLED = False     # Master kill-switch — disabled until tested
HL_COPY_WALLETS = []                # Manual wallet list (populated by leaderboard scan)
HL_COPY_MAX_POSITION_PCT = 0.10    # Max 10% of account per copy trade
HL_COPY_MAX_DRAWDOWN = 0.15        # Stop copying at 15% drawdown
HL_COPY_MIN_SCORE = 70             # Minimum trader score to copy
HL_COPY_POLL_INTERVAL = 30         # Seconds between fill polls
HL_COPY_MAX_DAILY_TRADES = 50      # Daily trade limit
HL_COPY_MAX_MONITORED = 50         # Max traders to actively monitor (CEO 2026-10-08: increased from 20 to capture more qualified traders)
HL_COPY_REPORT_PATH = "/var/www/hermes/data/hl_copy_report.md"
HL_COPY_DASHBOARD_PATH = "/var/www/hermes/dashboard/hl_copy.html"

# ── HL Copy Trading Signal ────────────────────────────────────────────────────
# hl_copy_signal.py — Generates signals from pro trader activity
HL_COPY_SIGNAL_ENABLED = True       # CEO re-enabled 2026-10-08 — cluster filter (2+ traders) added, SHORT enabled, 30min lookback
HL_COPY_SIGNAL_PLUS_ENABLED = True  # CEO re-enabled 2026-10-08 — LONG side was backbone (+$2.07/7d 52.4% WR)
HL_COPY_SIGNAL_MINUS_ENABLED = True # CEO re-enabled 2026-10-08 — 24/7 live, cluster filter protects
# POLARITY (CEO 20261116T153048Z, registry hl-copy-plus-shadow): True => log-only
# [HL-COPY-PLUS-SHADOW] WOULD-SKIP lines when the PLUS LONG lane fires (ENFORCE=False —
# zero behavior; the LONG lane keeps firing). False = no shadow lines. Enforce (disable
# PLUS) happens only at the registered bar with CEO label — never by flipping this flag.
HL_COPY_PLUS_SHADOW = True
HL_COPY_SIGNAL_MIN_SCORE = 70      # Minimum trader score to generate signal
HL_COPY_SIGNAL_MIN_CONFIDENCE = 60 # Minimum confidence for signal
HL_COPY_SIGNAL_MAX_CONFIDENCE = 95 # Maximum confidence for signal
HL_COPY_SIGNAL_LOOKBACK_MINUTES = 360 # How far back to look for trades (6h — qualified traders are position traders, need longer window)
HL_COPY_SIGNAL_MAX_PER_CYCLE = 5   # Max signals per cycle (avoid noise)

# ── Copy Trader Cluster Bonus ────────────────────────────────────────────────
# When multiple pro traders all buy the same coin within the lookback window,
# boost confidence AND position size — it's higher conviction (cluster confluence).
HL_COPY_CLUSTER_ENABLED = True      # master switch for cluster bonus
HL_COPY_CLUSTER_MIN_SIZE = 1        # CEO 2026-10-09: lowered from 2 to 1 — qualified traders (75%+ WR) rarely cluster, single quality signal is enough
HL_COPY_CLUSTER_BONUS_PER_TRADER = 3  # +3 confidence per additional trader in cluster
HL_COPY_CLUSTER_MAX_BONUS = 15       # cap cluster bonus at +15 (prevents overconfidence)
HL_COPY_CLUSTER_SIZE_MULT = 0.25    # +25% position size per additional trader (e.g., 3 traders → 1.5x)

# ── JUP YOLO Mirror Cluster Bonus ─────────────────────────────────────────────
# CEO 2026-10-30: when 2+ tracked leaderboard wallets hold the same
# coin+direction in one check cycle, rank the mirror signal higher.
# Counted on UNIQUE wallets (S1NF bot holding SOL x3 counts once).
JUP_YOLO_CLUSTER_ENABLED = True       # master switch for YOLO cluster bonus
JUP_YOLO_CLUSTER_BONUS_PER_TRADER = 3  # +3 confidence per additional wallet beyond the first
JUP_YOLO_CLUSTER_MAX_BONUS = 15        # cap (matches HL_COPY cap — prevents overconfidence)

# ── Top-Dog Tracker dashboard (T 2026-11-01) ──────────────────────────────────
# /topdogs.html + scripts/topdog_api.py (60s timer): per-coin long/short counts
# of TOP traders, top-trader stats, instant new-position alerts, and same-
# position CLUSTER highlighting (the mirror's 2+ wallets per coin+side).
# Tier = top TOPDOG_TIER_PCT by composite percentile of pnl + winrate +
# volume (size proxy — yolo leaderboard exposes no equity field), among
# wallets with >= TOPDOG_MIN_TRADES trades.
TOPDOG_TIER_PCT = 0.10         # focus on the top 10% (T: "top 5-10%")
TOPDOG_MIN_TRADES = 10         # trades needed to qualify for the tier
TOPDOG_MIN_MARGIN_USD = 50.0   # live-feed noise floor (T 2026-11-02, custom
                               # "$50+ margin" after seeing the event feed):
                               # drops sub-$50-margin dust positions from
                               # counts/clusters/events/tier-holdings. Feed
                               # margins run $5-250 — at $50 only the whales
                               # (~4-8 of ~75) survive; raise/lower freely.
                               # Unparseable margin keeps (fail-open — never
                               # hide data we couldn't measure).
TOPDOG_CLUSTER_MIN = 2         # unique tracked wallets per coin+side = cluster
TOPDOG_EVENT_RETAIN = 500      # new-position events kept in topdogs.json
                                # (feed churns 20+/min — 200 rotated in ~7min)
TOPDOG_STATE_TTL_SEC = 172800  # prune seen-position state after 48h

# ── Watchlist dashboard (T 2026-11-02) — custom addresses to follow ───────────
# /watchlist.html + scripts/watchlist_api.py (60s timer) + scripts/
# watchlist_server.py (127.0.0.1:3463 write API — add/remove from the page).
# Same engine as the topdog tracker (coin boxes, net bias, clusters, events,
# $50 margin floor) scoped to the user's own list in data/watchlist.json.
# Stats join from the leaderboard file — jup exposes NO per-wallet endpoint,
# so a custom address gets pnl/wr/volume only if it sits in a yolo top-100
# window; live positions only when the wallet is in jup's watch feed;
# last-activity fallback comes from the global trades feed.
WATCHLIST_MAX_WALLETS = 50      # hard cap enforced by the write server
WATCHLIST_TRADES_LIMIT = 1000   # single global-trades page for the last-
                                # activity fallback (probed 2026-11-02: the
                                # feed's cursor only accepts `after` — it tails
                                # forward, backward paging 400s — so one big
                                # page: 1000 trades ≈ last ~30min of activity)
WATCHLIST_MIN_MARGIN_USD = 30.0 # T 2026-11-02 "$30" — the watchlist's OWN
                                # floor, split from TOPDOG_MIN_MARGIN_USD(=50,
                                # leaderboard crowd): at $50 it hid ALL FIVE
                                # live positions of T's hand-picked wallets
                                # (5mge $49.93/$49.66 missed by cents), so the
                                # panel showed an empty book. Topdogs stays $50.

# ── JUP YOLO SHORT Guardrail (CEO Option D, amended 2026-10-30) ───────────────
# Original guardrail was half-size SHORTs ($11→$5.50) — INVALID: HL minimum
# notional is $11 (HL_MIN_NOTIONAL_USDT), a $5.50 order never fills, and perp
# PnL is notional-based so leverage changes don't cut risk at fixed notional.
# Amended by T: cap concurrent exposure instead — max 2 open mirrored SHORTs
# until JUP_YOLO_SHORT_LIFT_CLOSED SHORTs have closed, then the cap lifts and
# performance is re-evaluated vs the LONG baseline.
JUP_YOLO_MAX_OPEN_SHORTS = 2      # concurrent open jup_yolo SHORT trades allowed
JUP_YOLO_SHORT_LIFT_CLOSED = 20   # lift the cap after this many SHORTs closed

# ── JUP YOLO FILL-RATE CAP (CEO SHIP-LIVE 2026-11-04, harvest-fix-it verdict) ──
# ADD-ONLY block — no existing value changed.
# PROBLEM: jup_yolo_mirrored is ~64% of the rolling-50 live fill book (107/200
# at the 2026-11-03 consult; re-measured 2026-11-04: 33/50 = 66% of the last-50
# and 58/83 = 70% of the last-48h fills) while carrying -$0.95/200 and 20 of
# the 33 7d HML hits. TARGET: rolling-50 jup share <35% within 48h (registry
# harvest-ship-2026-11-04).
# LEVER CHOICE (the right lever was hunted first, per the verdict):
#   * per-signal concurrent-open cap (the JUP_YOLO_MAX_OPEN_SHORTS /
#     MTF_REGIME_TREND_MAX_POSITIONS / PUMP_FLOW_MAX_POSITIONS pattern) —
#     REJECTED as insufficient: jup mean hold is 1.64h (p50 0.97h, n=131/14d),
#     so even MAX_OPEN=1 still yields ~29 jup fills/48h against ~25 non-jup
#     fills/48h ≈ 49% share, far above the <35% bar. Measured, not assumed.
#   * per-signal size multiplier (incl. the global data/vacation_size_reduce.json
#     0.5x fallback) — REJECTED: the metric is fill COUNT share, sizing cannot
#     move it, and the vacation file sizes ALL trades (not jup-specific).
#   * CHOSEN: rolling-window FILL cap — the only jup-specific lever that can
#     reach the target. Mirrors Cap B (SAME_DIR_30MIN_MAX) at the decider exec
#     loop: count jup_yolo fills (paper=false, open OR closed) inside the
#     rolling window at exec time; skip the next jup fill while at the cap.
#     6h/1 => ~8 jup fills/48h ≈ 24% projected rolling-50 share vs others
#     25/48h (comfortable margin under the <35% bar).
# SCOPE: any fill whose source contains 'jup_yolo' (jup_yolo_mirrored is the
#   only emitter today; merged/confluence sources carrying jup count too, so the
#   measurement matches the PG `signal LIKE '%jup_yolo%'` basis).
# METRIC: rolling-50 share of fills whose signal contains 'jup_yolo' <35% within
#   48h of ship (registry harvest-ship-2026-11-04).
# REVERT: set JUP_YOLO_MAX_FILLS_PER_WINDOW high (e.g. 999) or flip
#   JUP_YOLO_FILL_CAP_ENABLED = False (cap inert, no other behavior).
JUP_YOLO_FILL_CAP_ENABLED = True   # master switch — REVERT: False (cap off)
JUP_YOLO_FILL_WINDOW_HOURS = 6     # rolling window the fill count is taken over
JUP_YOLO_MAX_FILLS_PER_WINDOW = 1  # max jup_yolo fills allowed inside that window


# ── JUP YOLO exit shadows (CEO verdict 2026-10-31, mirror-exit-asymmetry) ───
# Verdict: #1 ship-now REJECTED (counterfactual: -0.50% HML saves ~+$0.69 but
# preempts 5 winners ≈ -$0.79 → net ~-$0.10 against the CURRENT baseline —
# CUT_LOSER reverted -6.00→-4.00 same day, HML already at -0.80% @lev5, so
# the loss side was NOT left unaddressed). SHADOW ONLY: log would-fire for
# source=jup_yolo*, pre-registered eval at JUP_YOLO_SHADOW_EVAL_N=40 closed
# trades, enforce ONLY if counterfactual net-positive vs -4.00 baseline.
# Sample note: -0.65 looked optimal at n=42 (+~$0.43) but ±2 dip events flip
# the sign — not shippable without the eval.
JUP_YOLO_HML_SHADOW_THRESHOLDS = (-0.65, -0.50)  # price-% would-fire marks
# #2 APPROVED (automatic-implementation shadow): trail arm/distance scaled to
# ATR — counters the fixed-arm finding (0.40% arm vs 1.24% HYPE ATR; 0.20%
# distance = 0.16×ATR noise-kicked winners at avg +0.48%). PM_TRAIL_ACTIVATE/
# DISTANCE are CEO_PROTECTED_FLAGS ('DO NOT CHANGE') — these entries are
# shadow-only carve-out data, NOT a trail-param change.
JUP_YOLO_TRAIL_SHADOW_ARM_ATR_MULT = 1.0  # counterfactual arm = 1.0×ATR
JUP_YOLO_TRAIL_SHADOW_DIST_ATR_MULT = 1.0  # counterfactual distance = 1.0×ATR
JUP_YOLO_SHADOW_EVAL_N = 40                # pre-registered eval window

# ── JUP LIQ CASCADE (T 2026-11-05: 'related jup yolo signal — monitor
# liquidations, the faster they stack up we enter IN the liquidation direction')
# Source of truth: yolo-api.jup.ag/trades — kind='liquidate' is a FIRST-CLASS
# event (no inference), carries market/side/leverage/notional/heldFor.
# Opposite thesis of jup_yolo_mirrored (follows live positions): this
# FOLLOWS forced flow — longs liquidated → SHORT, shorts liquidated → LONG.
# Leverage weighting (T): 1000x = little wiggle room, instantly wrong (strongest
# cascade evidence); 500x = more wiggle, still wrong; lower leverage least.
# Measured baseline 2026-11-05: ~87 liqs/5min feed-wide, per-(market,side)
# up to 26.7/5min, median heldFor 14s → trigger is SPIKE-vs-EWMA-baseline,
# never an absolute count.
JUP_LIQ_ENABLED = True                 # master kill-switch
JUP_LIQ_PLUS_ENABLED = True            # LONG (shorts liquidated)
JUP_LIQ_MINUS_ENABLED = True           # SHORT (longs liquidated)
JUP_LIQ_WINDOW_SEC = 300               # rolling cascade window (5 min)
JUP_LIQ_MIN_WEIGHT = 8.0               # absolute floor: weighted units in window
JUP_LIQ_SPIKE_MULT = 2.5               # window score >= 2.5x cell EWMA baseline
JUP_LIQ_BASELINE_ALPHA = 0.10          # EWMA per-window learning rate (lags = fires on spike)
JUP_LIQ_WEIGHT_1000X = 1.0             # T: instantly wrong — strongest
JUP_LIQ_WEIGHT_500X = 0.6              # T: more wiggle room, still wrong
JUP_LIQ_WEIGHT_LOW = 0.3               # <500x
JUP_LIQ_WEIGHT_1000X_MIN = 1000        # leverage >= this → 1.0
JUP_LIQ_WEIGHT_500X_MIN = 500          # leverage >= this → 0.6
JUP_LIQ_MIN_NOTIONAL_USDC = 10         # dust filter (notional is USDC 6-dec)
JUP_LIQ_MIN_FEED_TRADES = 20           # feed sanity: fewer = bad response, skip cycle
JUP_LIQ_COOLDOWN_HOURS = 1             # per token+direction re-fire guard
JUP_LIQ_CONF_BASE = 65                 # confidence at threshold
JUP_LIQ_CONF_PER_RATIO = 8.0           # +per unit of (ratio - SPIKE_MULT), capped
JUP_LIQ_CONF_CAP = 88                  # system ceiling (add_signal also caps)

# ── Linreg Fade (RenTech-style univariate regression fade, 1m candles) ──────
# linreg_fade.py — ONE predictor (1m OLS slope % over last LINREG_FADE_SLOPE_
# WINDOW bars) vs the token's OWN trailing P10/P90 of the previous
# LINREG_FADE_TRAIL_WIN slopes; fade the extreme; target = 8h forward return.
# Research: scripts/analysis/linreg_forecast_research.py + linreg_fade_backtest.py
# Full findings: brain/linreg-fade-research.md
# EXIT STRUCTURE IS PART OF THE EDGE (V8 backtest): wide SL/TP, NO trailing,
# ride to the 8h UNIVERSAL_MAX_HOLD close. Tight ATR stops (V2), 2%+trailing
# production defaults (V6), and wide-SL-with-trailing (V7) ALL LOSE (WR 37-44%
# < breakeven). decider_run.py has a matching 'linreg-fade' branch and
# position_manager.py skips ATR level updates for this source.
LINREG_FADE_ENABLED = True             # master kill-switch
LINREG_FADE_PLUS_ENABLED = False       # LONG — OFF: loses in the current
                                       # down regime (1m Oct-Nov: 44.7% WR,
                                       # -0.318%/trade). Research showed the
                                       # LONG side wins in up-regimes (15m
                                       # Aug-Sep: 53.1% WR, +0.196%/trade).
                                       # Re-enable when regime turns up.
LINREG_FADE_MINUS_ENABLED = True       # SHORT — validated: 1m Oct-Nov 53.9%
                                       # WR, +0.154%/trade, n=6142, positive
                                       # in IS, OOS, and both months (V8);
                                       # 15m Oct-Nov OOS 54.4% WR, +0.232%.
LINREG_FADE_COOLDOWN_HOURS = 9.0       # per token+direction; > 8h hold
LINREG_FADE_SLOPE_WINDOW = 20          # 1m bars for the OLS slope
LINREG_FADE_TRAIL_WIN = 4320           # 1m bars (3 days) for trailing P10/P90
LINREG_FADE_PCT_LOW = 10               # LONG trigger at/below trailing P10
LINREG_FADE_PCT_HIGH = 90              # SHORT trigger at/above trailing P90
LINREG_FADE_MIN_BARS = 4400            # trail window + slope window + buffer
LINREG_FADE_MAX_AGE_MIN = 2            # 1m staleness rule (add-signal #13)
LINREG_FADE_MIN_LIVE_BARS = 10         # >=10 of last 20 bars must trade (dead-token guard)
LINREG_FADE_MIN_HIST_RATIO = 0.9        # trailing window must be >=90% finite (data quality)
# Data cleaning (Patterson: 'should you clean your data?'): pegs carry no
# crypto beta — slope extremes on them are micro-noise (PAXG avg 1m range
# 0.017%). Fired once among the first 78 signals; excluded since 2026-11-06.
LINREG_FADE_EXCLUDE_TOKENS = frozenset({'PAXG', 'STABLE'})
# Dead-token floor: avg (high-low)/close over the last 60 bars below this
# cannot clear the 0.09% round-trip fee — do not trade it.
LINREG_FADE_MIN_AVG_RANGE_PCT = 0.03
# Round-2 combined trigger: fire only when the token is ALSO in the
# cross-sectional decile of the same variable (ranked across ALL scanned
# tokens at the same bar). Research: cross-sectional ICs are regime-free
# (stable sign all 4 months, t=14-100); combined trigger improved SHORT on
# both timeframes (1m +0.270 -> +0.306%/trade WR 57.1; 15m -0.049 -> +0.022).
# Below this many valid slopes there is no reliable cross-section — do not fire.
LINREG_FADE_XSEC_MIN_TOKENS = 40
# Maker entry for linreg-fade (HL fees: maker 0.015%/side vs taker 0.045%):
# ALO post-only limit placed this offset from the live price — better price
# AND 3x lower fee when it fills; unfilled orders are cancelled (bounded
# retry while the signal is <10min old). +0.06%/trade on our +0.03..0.31
# edge is a 20-90% improvement.
LINREG_FADE_MAKER_OFFSET_PCT = 0.001   # 0.1% from live price
LINREG_FADE_MAKER_WINDOW_S = 20        # seconds to wait for the ALO fill

# ── MAKER SHORT-only entry — CEO GO (consult 20261208T162241Z, ruling 2,
# T "decide and implement"; bars met #311, read 12-12, REVERT = False) ──────
# ENFORCE GO — shadow bars met: fill 93.6%>=80, NET_cf +$0.705/30d,
# fk 8.1%<20, LONG/SHORT halves same-sign.
# SCOPE: direction=='SHORT' ONLY — LONG stays taker unconditionally (the
# LONG-only variant was rejected: fill 59.4%, fk 46%).
# Defers to the LINREG_FADE maker path above (its own 0.10% offset) when the
# source is linreg-fade. Revert: set MAKER_SHORT_ENTRY_ENABLED = False.
MAKER_SHORT_ENTRY_ENABLED = False      # REVERTED 2026-12-14 (CEO 20261214T171942Z Q3: shipped BROKEN — 0/65 filled: ~90% maker_rejected AT PLACEMENT (tick-size rejects: HYPE x81, BTC x40, PROVE x20; post-only-would-cross; insufficient-margin), + fresh-fill race lost real positions (brain position-check rollback -> ghost HL positions -> 5 guardian_orphans in 2d, all matched to maker attempts), + miss-log NULL fields (decider:3688 logs _msg fragment not result['message']). Shadow 93.6% was candle-touch sim = blind to tick/post-only/margin rejections. RE-GO ONLY AFTER: (a) miss log prints actual message, (b) tick rounding uses HL pxDecimals from meta not 6-szDecimals, (c) post-fill verify retries with backoff before rollback, (d) live canary n>=10 placements >=80% REST AND RECORDED, then live-fill read. REVERT to GO = True.
# Offset from live price: 0.05%, NOT 0.10% — #348 measured adverse selection
# at 0.10: filled cohort -$3.27 vs missed +$3.39 (the 0.10 offset selects
# against us); 0.05% is half the harm.
MAKER_SHORT_OFFSET_PCT = 0.0005        # 0.05% from live price (SHORT: sell limit ABOVE mark)
# Fill-wait must match the CEO-GO evidence basis (post-only fill@180s = 93.6%).
# Live at 20s (shared LINREG_FADE window) measured 6.2% fill (2/32) — brain_auditor
# #369. Revert: set to 20. Not linreg-fade — that path keeps its own 20s window.
MAKER_SHORT_WINDOW_S = 180             # seconds to wait for the MAKER-SHORT ALO fill
LINREG_FADE_CONF_BASE = 65             # confidence at threshold
LINREG_FADE_CONF_FLOOR = 50            # system floor
LINREG_FADE_CONF_CAP = 88              # system ceiling (add_signal also caps)
LINREG_FADE_CONF_EXTREME_BONUS_MAX = 15  # bonus for slope deep beyond the decile
# Exit structure (V8 — the only configuration that preserves the edge):
LINREG_FADE_SL_PCT = 0.06              # wide 6% SL (V8: only ~6% of exits hit it)
LINREG_FADE_TP_PCT = 0.06              # wide 6% TP (rare upside capture)
LINREG_FADE_TRAILING_ACTIVATION = 9.99  # 999% — never arms; trailing destroys
                                       # the edge (V6/V7: WR 37-44% losers)
# LEVERAGE IS PART OF THE VALIDATED STRUCTURE (bug_hunter Issue 4, V10/V11):
# the hard_max_loss floor is -4% ACCOUNT / leverage in price terms. At lev5
# that floor sits at -0.8% price and cuts 63-74% of fade trades before the
# 8h recovery (V10: WR 25-32% — edge DEAD). At lev1 the floor is -4% price
# and the edge survives (V11: SHORT WR 52.8%, +0.103%/trade, HML ~13% of
# exits). decider_run.py pins linreg-fade trades to this leverage.
LINREG_FADE_LEVERAGE = 1                # keep HML floor at -4% price (V11)

# EVAL RESULT (executed 2026-11-02 by analysis/jup_hml_shadow_eval.py, CEO
# consult item (a), four guardrails: replay fills via audited replay_layers /
# winner-preemption counted / sign-stability / fees in): BOTH thresholds
# REJECT — on the current pm+mfe stack AND the pm-only stack. -0.65: loser
# savings +$0.47 vs winner preemption -$0.78 → net -$0.31 (5 winners →
# non-wins); -0.50: +$0.94 vs -$1.39 → net -$0.45 (10 preempted). Bootstrap
# CI straddles 0; erasing the net needs 0 dip-events (need >=3). Same
# failure mode as the 2026-10-31 trades-level check (+0.69/-0.79) — now
# confirmed by candle replay on n=83/84. PRE-REGISTRATION HONORED: NO
# enforcement. Shadow keeps collecting as drift monitor; re-run only if the
# exit stack changes materially. data/jup_hml_shadow_eval{,_pm_only}.json
# bug_hunter re-run 2026-11-02 (after trade 16703 closed 15:11): verdicts
# REJECT×4 reproduce; cents drift to -$0.30/-$0.42 (pm+mfe, n=84) and
# -$0.27/-$0.38 (pm-only) as new trades + 5m bars land — verdict is stable.
# KILLED by brain_auditor #325 (2026-11-30, pre-registered auto-KILL bar met early):
# 14d corrected detector (first line per trade_id, expected=min(fix_sl,0.75)) =
# 0/11 real diffs (17134..17183, all db=0.75=clamp as designed; raw db-vs-fix
# 11/11 flags the STOP_TIGHTEN clamp, not write-path drift — #315). Question
# answered: write path carries ATR-norm through the clamp. Revert: set True
# if the exit stack changes materially (STOP_TIGHTEN_* or jup ATR norm).
JUP_YOLO_ATRSL_SHADOW_ENABLED = False  # (d) ATR-SL corrected-value shadow. Revert: set True.

# ── atr_trend_accel (ATR expansion → established-trend acceleration) ────────
# signals/atr_trend_accel.py — CEO thesis 2026-11-06. Backtested 30d x 12
# coins: pooled 24h direction-aligned ev vs ATR-state +0.77 (day-block
# p=0.007-0.015), WR 58.8%; verified by audit #2 + own-conclusions (no
# lookahead proven). 1m MACD/RSI direction at the cross was REFUTED — the
# direction comes from the established 15m+4h EMA trend only.
# LIVE = shadow data collection; do NOT size from the backtest — requires
# >=30 forward days with day-blocked CI excluding 0 before any sizing.
ATR_TREND_ACCEL_ENABLED = True            # master kill-switch (LIVE)
ATR_TREND_ACCEL_PLUS_ENABLED = True       # LONG direction
ATR_TREND_ACCEL_MINUS_ENABLED = True      # SHORT direction
ATR_TREND_ACCEL_ATR_PERIOD = 14           # ATR length — chart indicator input (Wilder/RMA)
ATR_TREND_ACCEL_ATR_PCT_THRESHOLD = 0.076  # ATR% of price cross-up (BTC $60 @ ~79k equiv)
ATR_TREND_ACCEL_HYSTERESIS = 0.9          # re-arm only below thr*0.9 — audited decluster
ATR_TREND_ACCEL_TREND_TF_1 = '15m'        # established-trend TF 1 (completed bars)
ATR_TREND_ACCEL_TREND_TF_2 = '4h'         # established-trend TF 2 — BOTH must agree
ATR_TREND_ACCEL_EMA_FAST = 20             # trend EMA fast
ATR_TREND_ACCEL_EMA_SLOW = 50             # trend EMA slow
ATR_TREND_ACCEL_TREND_BARS = 300          # HTF bars fetched — EMA seed transient converged
ATR_TREND_ACCEL_MIN_BARS = 50             # min completed HTF bars or skip token
ATR_TREND_ACCEL_TF1_MAX_AGE_MIN = 30      # newest completed 15m bar max age
ATR_TREND_ACCEL_TF2_MAX_AGE_MIN = 480     # newest completed 4h bar max age
ATR_TREND_ACCEL_BAR_MAX_AGE_MIN = 5       # 1m cross-bar max age (stale-feed guard)
ATR_TREND_ACCEL_FORMING_WINDOW_S = 60     # bar younger than this = current forming minute
ATR_TREND_ACCEL_SCAN_BARS = 1440          # 1m history for ATR + armed-state walk (24h)
ATR_TREND_ACCEL_COOLDOWN_HOURS = 4        # per token+direction (hysteresis is primary)
ATR_TREND_ACCEL_CONF_BASE = 78            # base confidence — raised 70->78 (CEO
# 2026-11-08: make competitive). score = confidence in compactor _score_signal;
# 70 sat exactly on CONF_FILTER_MIN floor while hotset peers ran 78-88 (jup_yolo
# 88, continuum 88, r2v2 82). Evidence: audited 24h WR 58.8% + live 3/3 closed
# winners at launch. Still well under CONF_FILTER_MAX=95; +CONF_BONUS -> 83.
ATR_TREND_ACCEL_CONF_BONUS = 5            # bonus when ATR% >= 1.5x threshold at cross
ATR_TREND_ACCEL_CONF_CAP = 88             # system ceiling
ATR_TREND_ACCEL_CONF_FLOOR = 50           # floor
# bug_hunter 2026-11-06 (BUG-091/094) — NEW constants only, no existing value changed:
# CROSS_LOOKBACK_MIN = how far back detect() scans the 1m window for the cross.
# A cross is a single-bar event and the slow-signal runner scans every 300s, so
# newest-completed-bar-only evaluation exposed each cross for just one 60s window
# in five and silently dropped ~4 of every 5 audited events (measured 12-32%
# capture over 7d of BTC crosses at every scan phase). 10 min >= 2x the cadence,
# so every cross is observed by at least one scan. Set to 2 for the old behaviour.
# CONF_BONUS_MULT = ATR% threshold multiple that earns CONF_BONUS (was a bare 1.5
# literal in the signal script — AGENTS.md: no hardcoded tunables in signal files).
ATR_TREND_ACCEL_CROSS_LOOKBACK_MIN = 10   # minutes of 1m history scanned for the cross
ATR_TREND_ACCEL_CONF_BONUS_MULT = 1.5     # ATR% >= thr*1.5 at the cross earns CONF_BONUS

# ── atr-trend wrong-side regime block (brain_auditor #316, 2026-11-29) ────────
# Block atr-trend- SHORT when the coin's own 15m regime prints LONG_BIAS with
# conf < ATR_TREND_WRONG_SIDE_REGIME_CONF_MAX — low-conf fade of the coin's own
# regime = wrong side (watchdog 2026-11-29: LDO #17156 conf16 / APT #17157 conf45
# both hard_max_loss while coin regime was LONG_BIAS — winning side was LONG).
# 14d: blocked 19T 5W -$0.94 vs kept 25T 72% WR +$0.04 (fisher p=0.005)
# 30d: blocked 30T 13W -$0.87 vs kept 36T 72% WR +$0.04 (p=0.024)
# conf>=60 wrong-side is +$0.09/75% WR — NOT blocked. Within-HIGH split holds
# (blocked -$0.47 vs kept +$0.18) → not a vol-regime confounder. coin_regime is
# stamped read-only from hotset.json (decider_run.py exec-meta stamp) — 0 nulls
# /92 atr-trend rows 30d. Scope: ENFORCE atr-trend- SHORT only (atr-trend+ mirror
# is 8-9T blocked -$0.19..-$0.28/14-30d = under the 20T bar → log-only shadow in
# decider_run). Also matches underscore 'atr_trend' form for position_manager
# parity. Fail-open if stamp missing (hotset empty → all NEUTRAL → inert).
# Revert: set ATR_TREND_WRONG_SIDE_BLOCK_ENABLED = False.
ATR_TREND_WRONG_SIDE_BLOCK_ENABLED = True
ATR_TREND_WRONG_SIDE_REGIME_CONF_MAX = 60

# ── ATR-Trend Exit Trial — ride_it wiring, SHIPPED OFF ─────────────────────────
# Flag sits with its atr_trend_accel family; the conditional wiring block below
# runs AFTER PROFIT_MONSTER_BYPASS_SIGNALS (line 2262) and SIGNAL_EXIT_CONFIG
# (line 2352) — both already defined at this point.
#
# CEO pre-authorization: deep run 20261119T225832Z decision checkpoint
# (automation/ceo/checkpoints/20261119T225832Z-decision.md) pre-authorizes the
# flip to True. Line 2 of this file says ask T before changing values — that
# checkpoint + the run's report are the ask. Flip ONLY at/after the 2026-12-06
# atr-trend reckoning AND only if ALL of:
#   (a) the fresh shadow ride_it-vs-pm_trail edge still holds on post-11-19 rows,
#   (b) bug_hunter ON-path verification passes,
#   (c) T has been notified (this checkpoint/report is the notification).
# If the 12-06 bar KILLs on the ENTRY limbs (n/WR), the flip is moot — exits
# don't fix entries; it matters only when entries pass and the net limb fails.
# False (shipped) = zero behavior change: byte-identical values for every
# existing name; only this flag and the inert conditional block are new.
ATR_TREND_EXIT_TRIAL_ENABLED = False

if ATR_TREND_EXIT_TRIAL_ENABLED:
    # (1) Bypass PM trail + cut_loser for atr-trend. Every reader (profit_monster,
    # cut_loser, position_manager UGB-PT, shadow_trader) imports this tuple from
    # hermes_constants, so this module-load-time append covers them all.
    PROFIT_MONSTER_BYPASS_SIGNALS = PROFIT_MONSTER_BYPASS_SIGNALS + (
        'atr-trend', 'atr-trend+', 'atr-trend-',
        'atr_trend_accel_long', 'atr_trend_accel_short',
    )
    # (2) Map all five variant strings to the ride_it exit engine — EXPLICIT
    # direction keys mandatory (v5/v6 lesson): _match_exit_config does not map
    # 'atr-trend+' from a bare 'atr-trend' key. Mirrors the existing ride_it
    # entries ('trend-ride+', 'trend_ride_long', 'volume-breakout+', bare +
    # underscore variants). use_ride_it (position_manager) keys off
    # _match_exit_config(...) == 'ride_it', so mapping is sufficient.
    SIGNAL_EXIT_CONFIG.update({
        'atr-trend': 'ride_it',
        'atr-trend+': 'ride_it',
        'atr-trend-': 'ride_it',
        'atr_trend_accel_long': 'ride_it',
        'atr_trend_accel_short': 'ride_it',
    })

# ── ATR-SL CORRECTED-VALUE SHADOW (CEO verdict 2026-11-02, item (d)) ─────────
# Root cause (verified by execution 2026-11-01): get_atr_pct returns PERCENT
# but _atr_tier thresholds are FRACTIONS (ATR_PCT_LOW/HIGH = 0.01/0.015) →
# every realistic ATR takes the HIGH tier → k*atr ≥ cap → compute_atr_sl_pct
# returns ATR_SL_MAX (2.50%) for ATR 0.5/1.0/1.24/3.0 alike — the "ATR SL" is
# a de-facto constant SYSTEM-WIDE. Corrected math lives in
# tpsl_utils.compute_atr_{sl,tp}_pct_norm (input normalized to fraction).
# CEO order: one-line fix exists but ship JUP-SCOPED SHADOW FIRST → OOS →
# widen; do NOT change compute_atr_sl_pct itself yet (every signal's stop
# MOVES). SUPERSEDED 2026-11-03 (T: 'fix the problems'): compute_atr_sl/tp_pct
# now delegate to norm — OOS counterfactual n=97 mirror trades: norm -98.9 vs
# broken -155.6 net leveraged %. ATRSL shadow post-fix = db-vs-fix parity
# monitor (act==fix tautological). PRIOR ORDER TEXT FOLLOWS FOR HISTORY:
# moves). Shadow logs ONE LINE PER OPEN JUP TRADE PER MINUTE (position_manager
# is a fresh process each pipeline minute — per-process dedup set resets;
# bug_hunter comment fix 2026-11-02, was "once per trade"): actual vs
# corrected SL/TP — eval on DISTINCT id of `[JUP-SHADOW-ATRSL]` lines,
# FIRST line per id.

# ── JUP exit simulation (T 2026-10-31: "pm-trail vs rr-exits vs atr-sl") ─────
# Replay closed mirror trades on 5m OHLC: which exit style suits pro moves?
# pm-trail shakes out on sideways; analysis (NOT a live change — any exit
# swap ships as shadow first per automatic-implementation).
JUP_EXIT_SIM_MAX_HOLD_H = 12      # horizon if TP/SL never hit (timeout close)
JUP_EXIT_SIM_RR = (2.0, 3.0)      # R:R multiples of the trade's own SL risk
JUP_EXIT_SIM_TIMEFRAME = '5m'     # replay candle size (5m covers every trade)

# ── HL Copy Trader — giants-light expansion (T directive 2026-10-31) ─────────
# Same patterns as the JUP mirror: hl_copy signals were 30/30 EXPIRED in 48h
# (19× compaction_stale churn from per-batch-only dedupe re-emitting the SAME
# fill every 30s poll for up to the 360-min lookback). One emit per fill, ever.
HL_COPY_MAX_FILL_AGE_SEC = 600       # freshness: fill must be ≤10min old at
                                      # detection (30s poll path is ~1min; the
                                      # gate cuts 6h post-downtime backfill)
HL_COPY_MAX_OPEN_SHORTS = 2          # symmetric Option-D guardrail: max
HL_COPY_SHORT_LIFT_CLOSED = 20       # concurrent hl_copy SHORTs until 20 closed
# Guardrail counts closed SHORTs SINCE the expansion — the 21 historical
# closed shorts predate the qualified-trader filter, freshness gate, and
# churn fix; letting them "lift" the cap on day one would make it a no-op
# for exactly the re-opened path it exists to watch.
HL_COPY_SHORT_GUARDRAIL_START = '2026-10-31 00:00:00'
HL_COPY_MAX_EMIT_ATTEMPTS = 5        # bounded retries per fill (jup-style)

# ── HL copy pacing (CEO verdict 2026-10-31 #3 — AUTHORIZED on pace trigger) ───
# Trigger met 2026-11-02: post-restart cycle median 69min (bar 60), max 520min.
# Root cause: bulk scan = ALL 1,333 traders × 2 /info calls × the 2s GLOBAL
# info_rate gate ≈ 89min per cycle (docstring still said 268 traders), hogging
# the cross-process gate for every other service too. Cap the batch; drop the
# redundant 1s delay (the 2s gate already paces) and the positions call (the
# scan file has ZERO consumers — only a progress print reads it).
HL_COPY_BULK_SCAN_MAX_PER_CYCLE = 60   # traders per cycle (~4min gate hog)

# ── Copy Trader TRUST TIERS (T directive 2026-10-31) ─────────────────────────
# "sort of shadow mode the traders, compile our own leaderboard, the top top
# traders we mirror exactly — we have to find traders we trust." Trust comes
# from OUR shadow replay (their fills through OUR rules: sizing, latency,
# market filter), never their self-reported stats (sample claimed-vs-fill gap:
# one wallet claims 75%+ but shows 49% BTC / 48% ETH WR on its actual fills).
COPY_TRUST_TIERS_ENABLED = True     # master switch (False = all T2, old behavior)
T3_SHADOW_ONLY = True               # T3 wallets: no real signals, shadow only
T1_MIN_SHADOW_N = 20                # promote to EXACT MIRROR: min shadow trades
T1_MIN_SHADOW_WR = 0.65             # min shadow win rate (our rules)
T1_MIN_SHADOW_PNL_USD = 5.0         # positive at OUR sizing (11.0 notional)
T1_DEMOTE_BAD_DAYS = 3              # hysteresis: N consecutive failing recalcs
T1_MAX_STALE_DAYS = 14              # demote T1 with no fills for 2 weeks
SHADOW_WINDOW_DAYS = 30             # replay window for leaderboard/trust
SHADOW_LATENCY_SEC = 60             # our realistic entry delay after their fill
SHADOW_ENTRY_MAX_FILLS = 200        # latency-adjusted candle lookups per wallet cap

# ── JUP YOLO Mirror Freshness Gate ────────────────────────────────────────────
# CEO 2026-10-30: "older than 5-10 mins is useless" — mirror only FRESH pro
# entries. Steady-state opens from tracked wallets are caught by the 60s poll
# at age ~1min; the stale paths are (a) wallets newly added to the leaderboard
# mid-hold, (b) state re-seeds, (c) delayed retries. Entering hours after the
# pro is chasing, not copying.
# 600s covers the 10-min leaderboard refresh latency for newly-tracked wallets;
# tighten to 300 (5 min) for stricter entries — one line.
JUP_YOLO_MAX_MIRROR_AGE_SEC = 600     # skip mirrors of positions older than 10 min at emit
JUP_YOLO_REEMIT_AFTER_SEC = 180       # retry a gate-killed signal every 3 min (must fit
                                      # inside the freshness window: 3 retries by 9 min)

# CEO giants-light verdict 2026-10-30 (policy (b)):
# A wallet ALREADY TRACKED when the position opened gets the extended window —
# we were watching them enter and missed it only to OUR pipeline latency
# (poll cadence, scrape refresh, compaction). Newly-tracked wallets first seen
# mid-hold keep JUP_YOLO_MAX_MIRROR_AGE_STRICT below (they're strangers riding
# an old hold — the stale-entry problem the gate was built to kill).
JUP_YOLO_MAX_MIRROR_AGE_TRACKED_SEC = 3600   # tracked-at-open window: 60 min
TRACK_AT_OPEN_TOLERANCE_SEC = 120             # scrape-latency slop: position opened
                                              # ≤120s before first_seen still counts
                                              # as "we were watching"


# ── Copy Trader Exit Correlation & Weighting ─────────────────────────────────
COPY_TRADE_EXIT_ENABLED = True          # master switch for trader exit correlation
COPY_TRADE_EXIT_TIMEOUT_MIN = 120       # fallback to normal exit after 2 hours
COPY_TRADE_MAX_OPEN = 10               # max concurrent copy trades
COPY_TRADE_WEIGHT_MIN = 0.1           # minimum copy weight (heavily penalized traders)
COPY_TRADE_WEIGHT_MAX = 2.0           # maximum copy weight (best performers)
COPY_TRADE_WEIGHT_MIN_TRADES = 5      # minimum trades before weight adjusts
COPY_BAD_HOURS_ENABLED = False          # disabled — we're 24/7 live, improve entries not block hours
COPY_BAD_HOURS = [14, 18, 20]           # UTC hours with poor copy WR (25-40%) — inactive

# ── Copy Trader Quality Filter ────────────────────────────────────────────────
# CEO 2026-10-08: Only copy winning traders. Target: $10k+ PnL, 75%+ WR.
# Blocks trades from traders with poor recent performance.
COPY_TRADE_MIN_WIN_RATE = 0.75         # minimum trader win rate (75%)
COPY_TRADE_MIN_PNL = 10000.0           # minimum trader lifetime PnL ($10k)
COPY_TRADE_MIN_RECENT_WR = 0.60        # minimum recent 100-fill win rate (60%)
COPY_TRADE_MIN_TRADES = 20             # minimum trades for statistical significance

# ── Momentum Leaderboard Signal ─────────────────────────────────────────────
# momentum_leaderboard.py — scans for biggest movers, rides continuation or fades overextension
MOMENTUM_LEADERBOARD_ENABLED = False           # SIGNAL REPORTER 2026-08-20 — 28.6% WR, -$0.15 (7d). Both directions dead. NEVER_REENABLE.
MOMENTUM_LEADERBOARD_PLUS_ENABLED = False      # SIGNAL REPORTER 2026-08-15 — 7T 28.6% WR -$0.15 (24h). LONG dead.
MOMENTUM_LEADERBOARD_MINUS_ENABLED = False     # SIGNAL REPORTER 2026-08-20 — SHORT never produced meaningful trades. Kill with master.
MOMENTUM_LEADERBOARD_TOP_N = 10               # top movers to evaluate
MOMENTUM_LEADERBOARD_MOVE_MIN = 1.0           # min move_score % — lowered from 3.0 (was too strict)
MOMENTUM_LEADERBOARD_COOLDOWN_MIN = 30        # per token+direction cooldown
MOMENTUM_LEADERBOARD_RET_WINDOWS = (6, 5, 12) # candles lookback for 5m/15m/1h (1h widened to 12h)
MOMENTUM_LEADERBOARD_OVEREXTENDED_PCT = 4.0   # % — fade opposing signal when abs(ret_5m) exceeds this (blow-off only)
MOMENTUM_LEADERBOARD_FAST_VEL = 0.3           # % per candle — threshold for "fast" velocity (fade decisions)
MOMENTUM_LEADERBOARD_ELITE_VEL = 0.5          # % per candle — threshold for elite velocity (confidence bonus)
MOMENTUM_LEADERBOARD_CONF_PENALTY_PCT = 2.0   # % — confidence penalty when abs(ret_5m) exceeds this
MOMENTUM_LEADERBOARD_CONF_BASE = 80           # base confidence — higher for high-conviction movers
MOMENTUM_LEADERBOARD_CONF_FLOOR = 60          # minimum confidence
MOMENTUM_LEADERBOARD_CONF_CAP = 90            # maximum confidence (matches system ceiling)

# ── Mover Signal v3 (acceleration-based fast mover detection) ─────────────
# mover.py — catches coins ACCELERATING into moves, not just moving
# Uses velocity acceleration as primary signal (fires at START of move)
MOVER_ENABLED = True                    # master kill-switch
MOVER_PLUS_ENABLED = False              # brain_auditor 2026-10-07 KILL — post Sep22 re-enable 8T LONG −$0.99 25%WR; 30d 23T −$0.89. Dominant exit atr_sl_hit (leverage-aware hard_max_loss fix will NOT help). BLUR SHORT RSI=100 chase. Revisit only with new backtest.
MOVER_MINUS_ENABLED = False             # brain_auditor 2026-10-07 KILL — post Sep22 re-enable 3T SHORT −$0.72 0%WR; 30d 12T −$0.20 58%WR net-negative. Same atr_sl/hard_sl bleed.
MOVER_TOP_N = 20                        # top N candidates to evaluate
MOVER_VELOCITY_MIN = 0.3                # min velocity % (lowered — acceleration is primary)
MOVER_VELOCITY_WINDOW = 12              # candles for velocity calc (=1h on 5m)
MOVER_VOLUME_RATIO = 1.3                # volume must be 1.3x average
MOVER_COOLDOWN_HOURS = 2                # per token+direction cooldown
MOVER_CONF_BASE = 75                    # base confidence
MOVER_CONF_CAP = 88                     # max confidence (system ceiling)
MOVER_ACCEL_MIN = 0.3                   # min acceleration % to qualify (moves must be speeding up)

# ── Continuation V2 (smart re-entry after profitable close) ─────────────
# continuation.py V2 — assess trend state, fire same-dir or fade exhaustion
CONTINUATION_ENABLED = True   # V2 re-enabled 2026-08-25 — smart direction, exhaustion detection
CONTINUATION_PLUS_ENABLED = True   # re-enter LONG after LONG close
CONTINUATION_MINUS_ENABLED = False  # auto_1hr KILLED 2026-08-26 — 3T/0W/0%WR/-$0.37. All SHORT entries hit SL or cut-loser. NEVER_REENABLE without regime filter.
CONTINUATION_MIN_PNL = 0.3                    # % — minimum PnL to trigger re-entry
CONTINUATION_WINDOW_SEC = 2700                # seconds after close to scan (45 min, was 30 min — catches delayed re-entries)
TREND_MOMENTUM_NEAR_SMA_ENABLED = False      # KILLED 2026-08-12 13:05 UTC — 4T 0W 0% WR -$0.37 in 24h. Contrarian flip didn't help.
TREND_MOMENTUM_NEAR_SMA_PLUS_ENABLED = False  # LONG direction — killed with base (2026-08-12 13:05)
TREND_MOMENTUM_NEAR_SMA_MINUS_ENABLED = False # SHORT direction — killed with base (2026-08-12 13:05)
TREND_MOMENTUM_NEAR_SMA_MOMENTUM_THRESHOLD = 0.005  # 0.5% min 5-period momentum
TREND_MOMENTUM_NEAR_SMA_DIST_SMA_MAX = 0.005        # 0.5% max distance from SMA
TREND_MOMENTUM_NEAR_SMA_SMA_PERIOD = 20             # SMA lookback
TREND_MOMENTUM_NEAR_SMA_MOMENTUM_PERIOD = 5         # momentum lookback
TREND_MOMENTUM_NEAR_SMA_CONF_BASE = 70              # base confidence
TREND_MOMENTUM_NEAR_SMA_CONF_STRONG_MOM = 10        # +10 if momentum > 1%
TREND_MOMENTUM_NEAR_SMA_CONF_CLOSE_SMA = 5          # +5 if within 0.2% of SMA
TREND_MOMENTUM_NEAR_SMA_CONF_CAP = 95               # max confidence

# ── stop_hunt_reversal_long — catch violent long after stop hunt ──────────
STOP_HUNT_REVERSAL_LONG_ENABLED = False   # CEO KILLED 2026-08-21 — 10T/7d 60% WR -$0.04 (break-even), 48h deteriorating to 50% -$0.10. Worst ATR_SL offender: 3 hits -$0.38. NEVER_REENABLE.
STOP_HUNT_REVERSAL_LONG_PLUS_ENABLED = False  # CEO KILLED 2026-08-21 — same as master. NEVER_REENABLE.
STOP_HUNT_REVERSAL_LONG_DROP_THRESHOLD = 0.005       # 0.5% min drop to qualify as stop hunt (backtested optimal)
STOP_HUNT_REVERSAL_LONG_DROP_WINDOW = 5              # candles to look for the drop
STOP_HUNT_REVERSAL_LONG_REVERSAL_BODY_MIN = 0.005    # 0.5% min green body for reversal (RAISED from 0.3% — filters weak doji reversals that are noise, not conviction)
STOP_HUNT_REVERSAL_LONG_CONF_BASE = 75               # base confidence
STOP_HUNT_REVERSAL_LONG_CONF_STRONG_REVERSAL = 5     # +5 if reversal body > 1%
STOP_HUNT_REVERSAL_LONG_CONF_CAP = 95                # max confidence

# ── spike_exhaustion_short — SHORT after violent spike exhausts ───────────
SPIKE_EXHAUSTION_SHORT_ENABLED = True
SPIKE_EXHAUSTION_SHORT_MINUS_ENABLED = True
SPIKE_EXHAUSTION_SHORT_SPIKE_THRESHOLD = 0.025       # 2.5% min spike to fade
SPIKE_EXHAUSTION_SHORT_SPIKE_WINDOW = 5              # candles to look for spike
SPIKE_EXHAUSTION_SHORT_STALL_CANDLES = 3             # candles without new high = stall
SPIKE_EXHAUSTION_SHORT_CONF_BASE = 80                # base confidence (high conviction)
SPIKE_EXHAUSTION_SHORT_CONF_CAP = 95                 # max confidence
SPIKE_EXHAUSTION_SHORT_LARGE_SPIKE = 0.03            # >3% spike = extra confidence
SPIKE_EXHAUSTION_SHORT_MIN_LOOKBACK = 3              # min candles to detect spike
SPIKE_EXHAUSTION_SHORT_COOLDOWN_HOURS = 2            # per token+direction cooldown
STOP_HUNT_REVERSAL_LONG_LARGE_HUNT = 0.02            # >2% drop = extra confidence
STOP_HUNT_REVERSAL_LONG_STRONG_REVERSAL = 0.01       # >1% reversal body = extra confidence
STOP_HUNT_REVERSAL_LONG_COOLDOWN_HOURS = 2           # per token+direction cooldown
STOP_HUNT_REVERSAL_LONG_TREND_SLOPE_MIN = 0.0        # min 1m slope over last 30 candles — block LONG when slope < 0 (downtrend)
STOP_HUNT_REVERSAL_LONG_TREND_WINDOW = 30            # candles for linear regression slope check — 30 balances responsiveness vs noise (20 filters valid reversals, 50 too sluggish)

# ── Liquidation Hunt Signal (signals/liquidation_hunt.py) ────────────────────
LIQUIDATION_HUNT_ENABLED              = True    # master kill-switch
LIQUIDATION_HUNT_PLUS_ENABLED         = True    # LONG direction
LIQUIDATION_HUNT_MINUS_ENABLED        = True    # SHORT direction
LIQUIDATION_HUNT_COOLDOWN_HOURS       = 3       # per token+direction cooldown
LIQUIDATION_HUNT_MIN_CLUSTER_USD      = 5000    # minimum cluster notional value ($) to fire
LIQUIDATION_HUNT_MIN_SCORE            = 30      # minimum composite score (0-100) to fire
LIQUIDATION_HUNT_CONF_BASE            = 70      # base confidence
LIQUIDATION_HUNT_CONF_CAP             = 88      # max confidence (system ceiling)
LIQUIDATION_HUNT_STALE_SECONDS        = 900     # data older than this (sec) is stale (15 min)

# ── Liquidation Map Scanner (liquidation_map.py) ────────────────────────────
STOP_HUNT_DISTANCE_PCT = 2.0                 # max distance (%) from price to cluster to trigger signal
STOP_HUNT_MIN_CLUSTER_USD = 5000             # minimum cluster notional value ($) to matter
STOP_HUNT_MIN_SCORE = 30                     # minimum composite score (0-100) to fire signal
LIQ_MAP_SCAN_INTERVAL = 300                  # seconds between full liquidation map scans (5 min)
LIQ_MAP_MAX_WALLETS = 200                    # cap wallet universe to avoid rate limits
LIQ_MAP_BIN_PCT = 0.005                      # liquidation bin size as fraction of price (0.5%)

CONTINUATION_TRIGGER_REASONS = (              # which close reasons trigger scan
    'profit-monster', 'profit-monster-T1', 'profit-monster-trail',
    'profit_monster', 'atr_tp_hit',
)
# V2 trend analysis parameters
CONTINUATION_EMA_PERIOD = 50                  # EMA period for gap calculation (1m candles)
CONTINUATION_SLOPE_PERIOD = 20                # bars for linear regression slope (1m)
CONTINUATION_VELOCITY_PERIOD = 10             # bars for velocity (rate of change, 1m)
CONTINUATION_GAP_THRESHOLD = 0.3              # % — gap above/below EMA to consider "extended"
CONTINUATION_SLOPE_THRESHOLD = 0.01           # % per bar — min slope to consider trend alive
CONTINUATION_VELOCITY_THRESHOLD = 0.005       # % per bar — min velocity to consider momentum alive
# V2 exhaustion detection
CONTINUATION_EXHAUST_RSI_LONG = 70            # RSI > this on 1h = LONG exhaustion → reverse (lowered from 75)
CONTINUATION_EXHAUST_RSI_SHORT = 30           # RSI < this on 1h = SHORT exhaustion → reverse (raised from 25)
CONTINUATION_EXHAUST_ZSCORE = 2.0             # |z| > this on 1h = exhaustion → reverse
CONTINUATION_EXHAUST_GAP_PCT = 1.5            # % — gap above EMA + velocity dying = exhaustion
# V2 peak guard — don't buy at the top
CONTINUATION_PEAK_GUARD_PCT = 0.3             # % — if price within this of 30min high, skip LONG re-entry
# V2 wave control
CONTINUATION_WAVE_COOLDOWN_SEC = 7200         # seconds to count recent continuations (2 hours)
CONTINUATION_WAVE_MAX = 3                     # max continuation signals per token in window
# V2 confidence
CONTINUATION_CONF_BASE = 80
CONTINUATION_CONF_FLOOR = 65
CONTINUATION_CONF_CAP = 90
CONTINUATION_CONF_EXHAUST_BONUS = 5           # +5 for exhaustion fade (high conviction reversal)
CONTINUATION_CONF_TREND_BONUS = 4             # +4 for strong trend continuation
CONTINUATION_CONF_WAVE_PENALTY = 5            # -5 per wave beyond wave 1 (diminishing returns)
CONTINUATION_COOLDOWN_MIN = 30                # per-token cooldown (lowered from 60 — allow faster re-entry)
# V2 additional tunables
CONTINUATION_PULLBACK_THRESHOLD = 1.0         # % — max pullback since close to still fire
CONTINUATION_CONF_ORIG_HIGH = 3               # +conf when original signal conf >= 90
CONTINUATION_CONF_ORIG_MED = 1                # +conf when original signal conf >= 85
CONTINUATION_CONF_1H_ALIGN = 3                # +conf when 1h trend aligned
CONTINUATION_CONF_1H_RET_THRESHOLD = 0.5      # % — 1h return threshold for alignment bonus
# V2 pre-entry move filters (backtested: kills 8/8 losers, 0/2 winners)
CONTINUATION_MAX_MOVE_PCT = 1.0               # % — max move in trade direction in 30m (skip if exceeded)
CONTINUATION_MAX_COUNTER_PCT = 0.8            # % — max move AGAINST trade direction in 30m (skip if exceeded)
CONTINUATION_MIN_AVG_RANGE = 0.045            # % — min avg 1m candle range (skip dead markets)

# ── ATR Spike Signal (atr_spike.py) ─────────────────────────────────────
# Catch staged LONG moves from ATR compression. Quality over quantity.
ATR_SPIKE_ENABLED              = False   # CEO KILLED 2026-08-28 — 7T/7d 28.6% WR -$0.15, ALL ATR_SL exits, avg loss -1.09%. NEVER_REENABLE.
ATR_SPIKE_PLUS_ENABLED         = False   # SIGNAL REPORTER 2026-08-27 — 7T/7d 28.6% WR -$0.15. NEVER_REENABLE.
ATR_SPIKE_COMPRESSION_MAX_PCT  = 0.07    # ATR% threshold for compression (relaxed from 0.05; catches genuinely compressed tokens)
ATR_SPIKE_COMPRESSION_MIN_BARS = 8       # minimum candles in compression (raised from 4 — filters dead-cat bounces)
ATR_SPIKE_BREAKOUT_MIN_PCT     = 0.15    # minimum candle % move to trigger (relaxed from 0.3; ~93rd percentile for BTC)
ATR_SPIKE_TREND_FILTER         = True    # require EMA20 > EMA50 on 1h (changed from 15m — too noisy)
ATR_SPIKE_TREND_TIMEFRAME      = '1h'    # timeframe for trend filter ('1h' or '15m')
ATR_SPIKE_EMA_PROXIMITY_PCT    = 1.0     # max distance from EMA20 (relaxed from 0.5; still selective)
ATR_SPIKE_MOMENTUM_FILTER      = True    # require price > SMA(10) at breakout (filters fading momentum)
ATR_SPIKE_MOMENTUM_BARS        = 10      # bars for momentum SMA check
ATR_SPIKE_SL_PCT               = 0.75    # hard stop-loss %
ATR_SPIKE_CONF_BASE            = 70      # base confidence
ATR_SPIKE_CONF_PCT_BOOST       = 10      # extra conf per 0.1% above breakout threshold
ATR_SPIKE_CONF_CAP             = 88      # max confidence (system ceiling)
ATR_SPIKE_COOLDOWN_MIN         = 60      # minutes between fires per token

# ── Hebbian autonomous gate ─────────────────────────────────────────────
HEBBIAN_GATE_ENABLED = True                   # master switch for autonomous decisions
HEBBIAN_AUTO_APPROVE_WR = 0.60               # WR >= this → auto-approve
HEBBIAN_AUTO_REJECT_WR = 0.30                # WR <= this → auto-reject
HEBBIAN_AUTO_MIN_N = 5                       # standard threshold
HEBBIAN_AUTO_MIN_N_HIGH_CONF = 3             # high-confidence threshold (exit_profit ratio > 10)
HEBBIAN_HIGH_CONF_EXIT_RATIO = 10.0          # exit_profit/SL ratio for high-confidence tier
HEBBIAN_EXIT_PROFIT_BOOST = 5                # +conf when exit_profit dominant
HEBBIAN_EXIT_SL_PENALTY = 8                  # -conf when exit_sl dominant
HEBBIAN_EXIT_SL_AUTO_REJECT_RATIO = 0.2      # profit/SL ratio below this → auto-reject
HEBBIAN_EXIT_SL_AUTO_REJECT_MIN_N = 5        # minimum SL exits for this rule
HEBBIAN_COMBO_PART_BOOST = 3                 # +conf when combo parts both have high WR
HEBBIAN_TOKEN_WR_BOOST = 3                   # ±conf based on token history
HEBBIAN_TOKEN_WR_MIN_N = 5                   # minimum exit events for token-level estimate
HEBBIAN_TOKEN_WR_RATIO_HIGH = 3.0            # profit/SL ratio threshold for boost
HEBBIAN_TOKEN_WR_RATIO_LOW = 0.5             # profit/SL ratio threshold for penalty
HEBBIAN_CIRCUIT_BREAKER_WR = 0.45            # if auto-decision WR drops below, disable gate
HEBBIAN_CIRCUIT_BREAKER_N = 50               # minimum auto-decisions before circuit breaker
HEBBIAN_CIRCUIT_BREAKER_COOLDOWN_SEC = 14400 # 4 hours cooldown when tripped

# ── Combo-First Reputation System (Hall of Fame/Shame v2) ────────────────────
# APPROVED by CEO 2026-10-11. Plan: plans/combo-first-reputation-system.md
# M1: Pin Hebbian DB path — data/ copy is a 0-byte stub
# M2: Filter TEST% tokens from trade_log queries
# M3: Shadow-only for 48h before Phase 2 replaces live logic. Checkpoint 2026-10-13.
REP_DB_PATH = os.path.join(
    os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
    'brain', 'associative_memory.db'
)  # M1: real Hebbian DB, NOT data/associative_memory.db (0-byte stub)

# Master switch — False = disables entirely (returns 1.0, no logging)
REP_ENABLED = True
# M3: shadow mode — True = log multiplier but don't apply to live scoring
# FLIPPED TO LIVE 2026-10-12 — shadow data verified (96% agreement with old system)
REP_SHADOW_MODE = False

# ── COMBO LEVEL (coin+signal+direction, from Hebbian trade_log) ──────────────
# Bonus tiers
REP_COMBO_MIN_TRADES = 3           # minimum trades to consider a combo
REP_COMBO_LEGENDARY_WR = 75.0      # WR >= this + trades >= LEGENDARY_MIN → 2.5x
REP_COMBO_LEGENDARY_MIN = 5
REP_COMBO_LEGENDARY_MULT = 2.5
REP_COMBO_ELITE_WR = 70.0          # WR >= this + trades >= ELITE_MIN → 2.0x
REP_COMBO_ELITE_MIN = 4
REP_COMBO_ELITE_MULT = 2.0
REP_COMBO_STRONG_WR = 65.0         # WR >= this + trades >= STRONG_MIN → 1.5x
REP_COMBO_STRONG_MIN = 4
REP_COMBO_STRONG_MULT = 1.5
REP_COMBO_GOOD_WR = 60.0           # WR >= this + trades >= GOOD_MIN → 1.25x
REP_COMBO_GOOD_MIN = 3
REP_COMBO_GOOD_MULT = 1.25
# Penalty tiers (CEO: aggressive 0.5x/0.3x — n>=5 is sample guard)
REP_COMBO_WEAK_WR = 55.0           # WR < this + trades >= WEAK_MIN → 0.5x
REP_COMBO_WEAK_MIN = 5
REP_COMBO_WEAK_MULT = 0.5
REP_COMBO_BAD_WR = 50.0            # WR < this + trades >= BAD_MIN → 0.3x
REP_COMBO_BAD_MIN = 5
REP_COMBO_BAD_MULT = 0.3

# ── COIN LEVEL (coin+direction, fallback to favorites_leaderboard.json) ──────
REP_COIN_MIN_TRADES = 10           # minimum 30d trades for coin-level reputation
REP_COIN_FAME_WR = 60.0            # WR >= this + trades >= FAME_MIN → 1.15x
REP_COIN_FAME_MIN = 10
REP_COIN_FAME_MULT = 1.15
REP_COIN_STRONG_WR = 55.0          # WR >= this → 1.05x
REP_COIN_STRONG_MULT = 1.05
REP_COIN_SHAME_WR = 50.0           # WR < this + trades >= SHAME_MIN → 0.85x
REP_COIN_SHAME_MIN = 10
REP_COIN_SHAME_MULT = 0.85
REP_COIN_WEAK_WR = 55.0            # WR < this → 0.9x
REP_COIN_WEAK_MULT = 0.9

# ── SIGNAL LEVEL (signal+direction, from Hebbian trade_log) ──────────────────
REP_SIGNAL_MIN_TRADES = 10         # minimum trades for signal-level reputation
REP_SIGNAL_PROVEN_WR = 60.0        # WR >= this → 1.05x
REP_SIGNAL_PROVEN_MULT = 1.05
REP_SIGNAL_WEAK_WR = 50.0          # WR < this → 0.95x
REP_SIGNAL_WEAK_MULT = 0.95

# ── HALL-SHAME block → combo-aware block ─────────────────────────────────────
# CEO: convert hard block to 0.3x multiplier with proven-combo override
REP_HOS_BLOCK_MIN_TRADES = 15      # minimum coin 30d trades to trigger HoS
REP_HOS_BLOCK_WR = 55.0            # coin WR < this → potential block
REP_HOS_OVERRIDE_COMBO_WR = 60.0   # combo WR >= this overrides coin shame
REP_HOS_OVERRIDE_COMBO_MIN = 3     # combo trades >= this for override
REP_HOS_BLOCK_MULT = 0.3           # multiplier when blocked (not hard 0.0)

# ── Cache settings ───────────────────────────────────────────────────────────
REP_CACHE_TTL = 300                # 5 min cache for reputation lookups

# ── Wave Catcher — catch violent spikes in both directions ──────────────────
WAVE_CATCHER_ENABLED            = False   # CEO KILLED 2026-08-17 — both variants dead (+37.5% WR -$0.42, -25% WR -$0.09). Master switch.
WAVE_CATCHER_PLUS_ENABLED       = False   # CEO KILLED 2026-08-14 — 8T -$0.42 37.5% WR LONG. SHORT profitable (+$0.15).
WAVE_CATCHER_MINUS_ENABLED      = False   # CEO KILLED 2026-08-16 — 4T/48h 25% WR -$0.09. No edge.
WAVE_CATCHER_VELOCITY_THRESHOLD = 0.40    # % per bar — minimum velocity to trigger (backtested optimal)
WAVE_CATCHER_VELOCITY_WINDOW    = 3       # bars to measure velocity
WAVE_CATCHER_EMA_PERIOD         = 60      # EMA for trend confirmation
WAVE_CATCHER_MIN_ATR            = 0.05    # % — minimum ATR to trade (lowered from 0.10 — ATR lags spikes)
WAVE_CATCHER_ZSCORE_MAX         = 1.5     # max z-score — don't chase overextended
WAVE_CATCHER_CONF_BASE          = 75      # base confidence
WAVE_CATCHER_CONF_CAP           = 90      # max confidence
WAVE_CATCHER_COOLDOWN_HOURS     = 0.5     # 30 min cooldown
WAVE_CATCHER_TREND_FILTER_BARS  = 30      # bars to check trend direction (30min for 1m candles) — blocks dead-cat bounces

# ── Coin Tracker Hot — signal when coin_tracker detects hot setup ────────────
COIN_TRACKER_HOT_ENABLED            = False   # KILLED 2026-08-25 orchestrator — 36.4% WR, -$3.65/7d. Without it: system +$1.30/7d. NEVER_REENABLE.
COIN_TRACKER_HOT_PLUS_ENABLED       = False   # KILLED 2026-08-24 — 28.6% WR, -$0.49 (24h), 14T. 0% WR -$0.57 (6h).
COIN_TRACKER_HOT_MINUS_ENABLED      = False   # KILLED 2026-08-24 — 0% WR (6T), -$0.34. NEVER_REENABLE.
COIN_TRACKER_HOT_SETUP_THRESHOLD    = 25      # minimum setup_score to fire
COIN_TRACKER_HOT_CLUSTER_MIN        = 1.0     # minimum cluster count for direction (lowered from 3.0 — was blocking valid signals). RESEARCH_FLAGS
COIN_TRACKER_HOT_RECENCY_MIN        = 0.35    # minimum recency weight (0-1) (lowered from 0.6 — was blocking valid signals). RESEARCH_FLAGS
COIN_TRACKER_HOT_CONF_BASE          = 72      # base confidence
COIN_TRACKER_HOT_CONF_CAP           = 88      # max confidence
COIN_TRACKER_HOT_COOLDOWN_HOURS     = 0.167   # per token+direction cooldown (10 minutes)
COIN_TRACKER_HOT_MIN_COMPOSITE      = 63      # net score threshold — raised to 63 (was 57). CEO_PROTECTED
COIN_TRACKER_HOT_MIN_COMPOSITE_SHORT = 55     # SHORT-specific: raised to 55 (was 50). CEO_PROTECTED
# Momentum filters — prevent entries against the trend (added 2026-08-22, scaled 2026-08-22, tightened 2026-08-22)
COIN_TRACKER_HOT_MIN_MACD_PCT      = -0.00005 # MACD histogram as % of price must be > this for LONG (avoids bearish entries)
COIN_TRACKER_HOT_MAX_Z_SCORE        = 1.2      # Z-score must be < this for LONG (avoids overbought entries — tightened from 1.8)
COIN_TRACKER_HOT_MAX_BB_POSITION    = 0.75     # BB position must be < this for LONG (avoids upper band entries — tightened from 0.85)
# Speed & acceleration filters — prevent chasing extremes (added 2026-08-22)
COIN_TRACKER_HOT_MIN_SPEED_PCT      = 20       # Speed percentile must be > this (widened from 30 — was blocking valid signals). RESEARCH_FLAGS
COIN_TRACKER_HOT_MAX_SPEED_PCT      = 95       # Speed percentile must be < this (widened from 85 — was blocking valid signals). RESEARCH_FLAGS
# Extension filters — prevent entries when price already extended (added 2026-08-24)
COIN_TRACKER_HOT_MIN_ZSCORE_LONG    = -0.5     # For LONG: Z-score must be > this (avoid catching falling knives)
COIN_TRACKER_HOT_MAX_ZSCORE_SHORT   = -0.5     # For SHORT: Z-score must be < this (avoid shorting oversold)
COIN_TRACKER_HOT_MIN_BB_LONG        = 0.4      # For LONG: BB position must be > this (avoid lower band entries)
COIN_TRACKER_HOT_MAX_BB_SHORT       = 0.6      # For SHORT: BB position must be < this (avoid upper band entries)
COIN_TRACKER_HOT_MIN_ACCEL          = -0.01    # Price acceleration must be > this (avoid decelerating entries)

# ── Chain Fire — fire on follower tokens when leader tokens pump ─────────────
# chain_fire.py — correlate engine learns which tokens pump together
CHAIN_FIRE_ENABLED = True                # master kill-switch
CHAIN_FIRE_PLUS_ENABLED = True           # LONG direction
CHAIN_FIRE_MINUS_ENABLED = True          # SHORT direction
CHAIN_FIRE_MIN_LIFT = 1.5               # minimum lift ratio (chain must be 50%+ better than base)
CHAIN_FIRE_MIN_CONFIDENCE = 0.60         # minimum Bayesian confidence from correlation engine
CHAIN_FIRE_MIN_CO_FIRES = 5             # minimum historical co-firings to trust the chain
CHAIN_FIRE_MAX_LEADER_AGE_SECS = 1800    # leader must have fired within 30min (1800s)
CHAIN_FIRE_COOLDOWN_HOURS = 4           # per-follower cooldown after chain fire
CHAIN_FIRE_MAX_PER_CYCLE = 3            # max chain signals per pipeline run (prevent flooding)

# ── signal_confluence (meta-signal) ────────────────────────────────────────
# signal_confluence.py — detects persistence + compounding of first-order signals
# over a 30-minute rolling window. Fires every 5 min (slow signal).
SIGNAL_CONFLUENCE_ENABLED              = True   # master kill-switch
SIGNAL_CONFLUENCE_PLUS_ENABLED         = True   # LONG direction
SIGNAL_CONFLUENCE_MINUS_ENABLED        = True   # SHORT direction
SIGNAL_CONFLUENCE_WINDOW_MINUTES       = 30     # rolling lookback window
SIGNAL_CONFLUENCE_PERSISTENCE_MAX_DRAWDOWN = 0.03  # 3% — price reversal kills the signal
SIGNAL_CONFLUENCE_MIN_FAVORABLE_MOVE = 0.02  # 2% — price must move this much in favorable direction to confirm
SIGNAL_CONFLUENCE_MIN_COMPOUND         = 3      # min unique sources to fire (3+ only — 2 sources too noisy)
SIGNAL_CONFLUENCE_CONFIDENCE_THRESHOLD = 45     # min score to fire
SIGNAL_CONFLUENCE_2SRC_CONFIDENCE      = 55     # confidence for 2-source compounding (lower quality)
SIGNAL_CONFLUENCE_3SRC_CONFIDENCE      = 75     # confidence for 3-source compounding (high quality)
SIGNAL_CONFLUENCE_4SRC_CONFIDENCE      = 88     # confidence for 4+ source compounding (max quality)
SIGNAL_CONFLUENCE_RECENCY_WINDOW_MINUTES = 10   # most recent signal must be < N min old for bonus
SIGNAL_CONFLUENCE_COMPOUND_WEIGHT      = 30     # points per unique source (2 sources = 75 conf, 3+ = 88 capped)
SIGNAL_CONFLUENCE_SURVIVED_BONUS       = 10     # points if earliest signal survived
SIGNAL_CONFLUENCE_RECENCY_BONUS        = 5      # points if most recent signal < 10 min old
SIGNAL_CONFLUENCE_COOLDOWN_HOURS       = 1      # per-token+direction cooldown after fire
SIGNAL_CONFLUENCE_MAX_PRICE_AGE        = 10     # skip tokens with price data older than N minutes

# ── Temporal Confluence ─────────────────────────────────────────────────────
# Repetition of the same token+direction signal within a window = confluence.
# Bypasses single-source confluence gate ONLY — all downstream filters still apply
# (RR engine, penalty gate, HALL-SHAME, RSI floors/ceilings, CONTINUUM-BLOCK, etc.).
# Complementary to signal_confluence (which requires 3+ UNIQUE source types).
# Spec: plans/temporal-confluence-spec.md
# Pattern: automatic-implementation (shadow→enforce rollout)
# CEO approved 2026-10-13: shadow mode first, 48h counterfactual, then enforce.
TEMPORAL_CONFLUENCE_ENABLED  = False  # KILLED 2026-10-27 SHADOW-RECKONING #12 (CEO consult 20261027T024741Z): stream never reached its threshold — 9 events / 5 outcomes ALL-TIME (report: "INSUFFICIENT n<15"), soak-forever default. Timer hermes-tc-shadow.timer also disabled 2026-10-27. Re-enable only with a fresh threshold that is actually reachable + CEO label (registry: data/shadow_disposition.json entry tc). Prior: True (module active)
TEMPORAL_CONFLUENCE_SHADOW   = True   # shadow mode: log but don't bypass (flip False to enforce)
TEMPORAL_CONFLUENCE_WINDOW_MIN = 30   # minutes to count fires
TEMPORAL_CONFLUENCE_MIN_FIRES = 3     # fires needed to qualify for bypass

# ── Risk-Reward Engine ─────────────────────────────────────────────────────
# risk_reward_engine.py — structural R:R evaluation gate (replaces basic rr_gate)
# Uses multi-source S/R map + liquidity clusters + volatility width for smarter
# R:R assessment. Shadow mode for initial rollout.
#
# Data sources: volatility_gate.get_atr_pct(), candles.db, liquidation_clusters.json
# Reuses: rs_signals._find_swing_highs_lows(), liquidation_map.get_sr_levels()
RR_ENGINE_ENABLED            = True    # master switch
RR_ENGINE_SHADOW             = True    # True = log only, don't block (validate thresholds)
RR_ENGINE_FORCE              = False   # True = actually block (switch after shadow period)
RR_ENGINE_FAIL_OPEN          = True    # missing data = pass (never kill pipeline)

# R:R minimums (regime-adjusted)
RR_ENGINE_MIN_RATIO_FLAT     = 2.5     # FLAT regime (<0.48% ATR) — low energy, need bigger reward
RR_ENGINE_MIN_RATIO_NORMAL   = 2.0     # NORMAL regime (0.48-1.0% ATR) — standard
RR_ENGINE_MIN_RATIO_HIGH     = 1.3     # HIGH regime (1.0-1.5% ATR) — volatile, wider SL OK
RR_ENGINE_MIN_RATIO_EXTREME  = 2.0     # EXTREME regime (>1.5% ATR) — only specific signals trade here

# SL placement
RR_ENGINE_SL_ATR_MULT        = 1.0     # base SL = 1.0 × ATR
RR_ENGINE_SL_STRUCTURAL_BUFFER = 0.002 # extend SL 0.2% beyond structural level (avoid stop hunts)

# TP placement
RR_ENGINE_TP_MIN_PCT         = 0.005   # 0.5% minimum TP distance
RR_ENGINE_TP_MAX_PCT_NORMAL  = 0.025   # 2.5% max for NORMAL regime
RR_ENGINE_TP_MAX_PCT_FLAT    = 0.030   # 3.0% max for FLAT regime (low vol = wider structural range)
RR_ENGINE_TP_MAX_PCT_HIGH    = 0.020   # 2.0% max for HIGH regime
RR_ENGINE_TP_MAX_PCT_EXTREME = 0.020   # 2.0% max for EXTREME regime
RR_ENGINE_TP_ATR_MULT        = 2.0     # fallback TP = 2.0 × ATR (when no S/R target)
RR_ENGINE_TP_ATR_SCALING     = 1.5     # TP cap scales with ATR: max(regime_cap, ATR × 1.5)
                                       # Prevents R:R < 1 by construction when ATR > 2%
                                       # (SL = ATR × 1.0 scales up, but fixed TP cap doesn't)

# S/R detection (candle swings)
RR_ENGINE_SR_CLUSTER_ATR     = 1.0     # merge levels within 1.0 × ATR of each other
RR_ENGINE_SR_LOOKBACK        = 300     # candles for swing detection (same as RS_LOOKBACK_CANDLES)
RR_ENGINE_SR_MIN_TOUCHES     = 3       # minimum touches for valid level (lower than RS signal's 5 — engine needs richer data)
RR_ENGINE_SR_RECENCY_HALF_LIFE = 100   # candles for exponential recency decay

# Liquidity proximity
RR_ENGINE_LIQ_MAX_DIST       = 2.0     # % — only consider clusters within 2% of price
RR_ENGINE_LIQ_CASCADE_RISK_THRESH = 0.5 # cascade risk above this → widen SL
RR_ENGINE_LIQ_MAGNET_BONUS   = 10      # score bonus for trading toward cluster
RR_ENGINE_LIQ_FIGHT_PENALTY  = -10     # score penalty for fighting cluster flow

# Scoring
RR_ENGINE_MIN_SCORE          = 50      # minimum composite score to pass (C grade)
RR_ENGINE_BLOCK_SCORE        = 28      # hard block below this (grade F) — lowered from 35 (2026-10-12). BTC LONG during pump got score 30.4 → Grade F → killed. 0.98% TP + 1.30% SL floor = R:R 0.75 is legitimate for BTC at $83K.

# Bollinger Band width (for volatility assessment)
RR_ENGINE_BB_PERIOD          = 20
RR_ENGINE_BB_STDDEV          = 1.8     # matches range_finder.py and bb_bounce.py
RR_ENGINE_BB_SQUEEZE_THRESH  = 0.04    # BB width < 4% = squeeze

# Caching
RR_ENGINE_CACHE_TTL          = 300     # 5 min cache for S/R map and vol width per token

# ── Risk-Reward Engine: Confidence Multiplier ──────────────────────────────
# rr_confidence_multiplier() maps R:R quality to a score multiplier for signal_compactor.
# Integrated into _score_signal() final_score formula as rr_mult.
RR_ENGINE_CONF_ENABLED       = True    # master switch for RR confidence adjustment
RR_ENGINE_CONF_SHADOW        = False   # False = actually block bad R:R setups (was shadow mode)
RR_ENGINE_CONF_HARD_BLOCK_RR = 0.55    # R:R below this = hard block (0.0x multiplier) — lowered from 0.70 (2026-10-12 CEO). During dumps, SHORT R:R is bad by construction (price near support, SL far at resistance). 0.55 lets through marginal 0.55-0.69 setups with 0.70x penalty while still blocking garbage (R:R < 0.55). Prior: 0.95→0.70 (2026-09-23).
RR_ENGINE_CONF_HARD_BLOCK_RR_CONFIRMED = 0.35  # CEO 2026-10-13 RECALIBRATION: effective threshold in confirmed structure (LEAN_BULL+ABOVE-EMA300 for LONGs / LEAN_BEAR+BELOW-EMA300 for SHORTs). Regime confirms direction; R:R double-gates. 133 hard blocks in 24h. Revert: 10+ regime-exempted trades lose >$1 in 7d. Log tag: [RR-REGIME-EXEMPT]
RR_ENGINE_CONF_HARD_BLOCK_SCORE = 35   # Score below this = hard block (grade F)
RR_ENGINE_CONF_BOOST_THRESHOLD_RR = 4.0  # R:R above this + Grade A = boost
RR_ENGINE_CONF_BOOST_MULT    = 1.30    # multiplier for exceptional setups (R:R≥4 + Grade A)
RR_ENGINE_CONF_STRONG_MULT   = 1.15    # multiplier for strong setups (R:R≥3 + Grade B+)
RR_ENGINE_CONF_NEUTRAL_MULT  = 1.00    # standard (R:R≥2)
RR_ENGINE_CONF_MEDIOCRE_MULT = 0.85    # mediocre (R:R 1.5-2.0)
RR_ENGINE_CONF_POOR_MULT     = 0.70    # poor (R:R 1.0-1.5)

# ── Risk-Reward Engine: Momentum S/R Filter ─────────────────────────────────
# When price is actively moving in the trade direction (confirmed velocity),
# skip nearby S/R levels for TP — they're being blown through, not holding.
# Loop falls through to ATR-based TP or the next further structural level.
RR_ENGINE_MOMENTUM_SR_FILTER     = True    # master switch (ON for shadow data collection — filter improves R:R, reduces false kills)
RR_ENGINE_MOMENTUM_FILTER_BARS   = 5       # candles for velocity calculation
RR_ENGINE_MOMENTUM_MIN_ATR_VEL   = 0.5     # min velocity as fraction of ATR/candle to activate (ATR-relative, not absolute %)
RR_ENGINE_MOMENTUM_SKIP_ATR_MULT = 1.5     # skip S/R levels closer than this × ATR (they're being blown through)

# ── Risk-Reward Engine: Momentum-Aware TP Projection ────────────────────────
# Upgrade 1 of plans/2026-10-13_rr-engine-smart-upgrades.md. When price is
# actively moving in the trade direction, project TP forward from recent
# velocity instead of anchoring only at the nearest S/R (which sits artificially
# close during dumps/pumps). Extends TP only — never shrinks it; regime tp_max
# cap still applies. Complements (does not replace) MOMENTUM_SR_FILTER.
RR_ENGINE_MOMENTUM_PROJECTION        = True    # master switch
RR_ENGINE_MOMENTUM_PROJ_BARS         = 5       # candles for velocity calculation
RR_ENGINE_MOMENTUM_PROJ_MIN_VEL      = 0.1     # %/candle — minimum aligned velocity to activate
RR_ENGINE_MOMENTUM_PROJ_TP_MAX_EXT   = 0.02    # cap projected TP distance at 2%
RR_ENGINE_MOMENTUM_PROJ_FORWARD_BARS = 3       # project avg velocity forward N candles

# ── RR Structural Signal ────────────────────────────────────────────────────
# rr_structural.py — fire on structurally excellent R:R setups
# Uses risk_reward_engine to evaluate structural quality for every token.
# Fires ONLY when engine scores Grade A/B with R:R ≥ 2.0.
RR_STRUCTURAL_ENABLED         = True   # master kill-switch
RR_STRUCTURAL_PLUS_ENABLED    = False  # LONG direction — DISABLED, replaced by rr-struct-v2+
RR_STRUCTURAL_MINUS_ENABLED   = False  # KILLED 2026-09-14 CEO: 7T/7d 42.9%WR -$0.42, all NEUTRAL, below 50% WR threshold
RR_STRUCTURAL_MIN_SCORE       = 60     # minimum RR engine score (Grade B)
RR_STRUCTURAL_MIN_RR          = 2.0    # minimum R:R ratio
RR_STRUCTURAL_MIN_ATR_PCT     = 0.5    # minimum ATR% (skip flat coins)
RR_STRUCTURAL_MAX_ATR_PCT     = 1.5    # maximum ATR% (skip extreme noise)
RR_STRUCTURAL_REGIMES         = ('NORMAL', 'HIGH')  # allowed regimes
RR_STRUCTURAL_COOLDOWN_HOURS  = 4      # per-token+direction cooldown
RR_STRUCTURAL_CONF_BASE       = 65     # base confidence
RR_STRUCTURAL_CONF_CAP        = 92     # max confidence
RR_STRUCTURAL_OPEN_SKY_BONUS  = 5      # bonus for open skies (no resistance)
RR_STRUCTURAL_LIQ_BONUS       = 5      # bonus for liquidity proximity
RR_STRUCTURAL_RR_CONF_MULT    = 5      # R:R-to-confidence multiplier
RR_STRUCTURAL_RR_CONF_CAP     = 20     # max R:R bonus points
RR_STRUCTURAL_GRADE_A_BONUS   = 10     # Grade A confidence bonus
RR_STRUCTURAL_GRADE_B_BONUS   = 5      # Grade B confidence bonus
RR_STRUCTURAL_MAGNET_THRESH   = 0.5    # magnet score threshold for liquidity bonus
RR_STRUCTURAL_MAX_PRICE_AGE   = 10     # max price age in minutes
RR_STRUCTURAL_RSI_MIN         = 30     # block SHORT when RSI < this (oversold = bounce risk)
RR_STRUCTURAL_RSI_MAX         = 80     # block LONG when RSI > this (overbought = pullback risk)
RR_STRUCTURAL_ACCEL_LOOKBACK  = 10     # number of 1m candles to check for price acceleration
RR_STRUCTURAL_BLOCK_ACCEL     = True   # block trades when price accel is against direction
RR_STRUCTURAL_RANGE_LONG_MAX  = 80     # block LONG when price > this % of 1h range (buying at top)
RR_STRUCTURAL_RANGE_SHORT_MIN = 20     # block SHORT when price < this % of 1h range (selling at bottom)
RR_STRUCTURAL_BB_SHORT_MIN    = 0.1    # block SHORT when bb_position < this (oversold = bounce risk)

# ── RR Structural V2 LONG ───────────────────────────────────────────────────
# rr_structural_v2_long.py — enhanced LONG signal with falling-knife filter
RR_STRUCTURAL_V2_LONG_ENABLED       = False  # CEO KILLED 2026-09-15 — 10T/7d 40%WR -$0.45, all ATR SL/MAE-GUARD exits. Poor LONG entries in NEUTRAL.
RR_STRUCTURAL_V2_MOM_FALLING_Z_MIN  = -2.0   # block LONG when momentum=falling AND z_score < this
RR_STRUCTURAL_V2_MOM_FALLING_BB_MIN = 0.0    # block LONG when momentum=falling AND bb_position < this

# ── Ichimoku Cloud Signal ──────────────────────────────────────────────────────
# ichimoku_cloud.py — Tenkan/Kijun cross + cloud breakout + future cloud bias
# Thesis: Multi-component agreement = institutional trend confirmation.
# Timeframe: 1h (Ichimoku needs 52+ period depth)
ICHIMOKU_ENABLED = True                # RE-ENABLED 2026-09-09 — NORMAL 60% WR. HIGH blocked via volatility_gate_v2.
ICHIMOKU_PLUS_ENABLED = True           # LONG direction
ICHIMOKU_MINUS_ENABLED = True          # SHORT direction
# A3 SHORT PAUSE (CEO consult 2026-11-03, brief-long-bias-short-market-2026-11-03):
# ichimoku- produced 1,541 births / 0 fills / 7d (all-time 36 fills, -$0.35) —
# fill-neutral waste removal. ADD-ONLY: ICHIMOKU_MINUS_ENABLED above was NOT
# touched; this flag rides the same two per-direction check sites (detection in
# signals/ichimoku_cloud.py + add_signal Layer 2 in signal_schema.py).
# polarity: True => ichimoku SHORT detection PAUSED (LONG untouched);
# False => re-enable. Re-enable only after an independent backtest justifies it.
ICHIMOKU_SHORT_PAUSE_ENABLED = True
ICHIMOKU_COOLDOWN_HOURS = 1            # per token+direction cooldown

# Ichimoku periods (standard 9/26/52)
ICHIMOKU_TENKAN_PERIOD = 9             # Tenkan-sen (Conversion Line)
ICHIMOKU_KIJUN_PERIOD = 26             # Kijun-sen (Base Line)
ICHIMOKU_SENKOU_B_PERIOD = 52          # Senkou Span B
ICHIMOKU_CLOUD_SHIFT = 26              # forward shift for Kumo

# Entry filters
ICHIMOKU_MIN_SEPARATION_PCT = 0.002    # 0.2% — min distance from cloud edge (filters noise)
ICHIMOKU_CLOUD_BREAK_THRESHOLD = 0.01  # 1.0% — separation above this = strong breakout bonus
ICHIMOKU_CLOUD_BREAK_BONUS = 5         # +5 conf for strong breakout (>1% above cloud)
ICHIMOKU_TK_CROSS_BONUS = 3            # +3 conf for fresh TK cross (last 3 bars)
ICHIMOKU_FUTURE_CLOUD_BONUS = 2        # +2 conf for cloud color alignment

# Confidence bounds
ICHIMOKU_CONF_BASE = 68                # base confidence
ICHIMOKU_CONF_FLOOR = 55               # min confidence
ICHIMOKU_CONF_CAP = 85                 # max confidence (system ceiling)

# ── Amplitude Classes — wave volatility classification ─────────────────────────
# From amplitude-enhancement-brainstorm.md (2026-08-29)
# Classifies tokens by average wave amplitude for dynamic SL/TP/position sizing.
# Used by: wave_classifier.py, amplitude_cache.py (future), signal_compactor.py

# Amplitude class thresholds (avg amplitude %)
AMP_CLASS_LOW_MAX = 1.5               # <1.5% = LOW_AMP (BTC, ETH)
AMP_CLASS_MED_MAX = 2.5               # 1.5-2.5% = MED_AMP (SOL, LINK, DOGE)
# >2.5% = HIGH_AMP (ZRO, TRUMP, WIF)

# Amplitude-weighted multipliers for signal_compactor confidence
AMPLITUDE_COMPACTOR_MULT = {
    'LOW_AMP':  1.10,   # Boost: stable, signals reliable
    'MED_AMP':  1.00,   # Neutral
    'HIGH_AMP': 0.85,   # Penalty: volatile, signals less reliable
    'CHAOTIC':  0.70,   # Heavy penalty (WIF-like)
}

# Amplitude-weighted position sizing (multiplied against base size)
AMPLITUDE_SIZE_MULT = {
    'LOW_AMP':  1.0,    # Full size (BTC, ETH)
    'MED_AMP':  0.9,    # 10% reduction
    'HIGH_AMP': 0.7,    # 30% reduction
    'CHAOTIC':  0.5,    # 50% reduction
}

# Dynamic stop loss: SL = avg_amp * multiplier
# Calibrated to keep portfolio loss <=5% at 5x leverage
AMPLITUDE_SL_MULT = {
    'LOW_AMP':  1.5,    # 1.0% amp * 1.5 = 1.5% SL
    'MED_AMP':  1.25,   # 2.0% amp * 1.25 = 2.5% SL
    'HIGH_AMP': 1.0,    # 4.0% amp * 1.0 = 4.0% SL
    'CHAOTIC':  0.75,   # 4.4% amp * 0.75 = 3.3% SL (tighter due to chaos)
}

# Max acceptable portfolio loss per trade (leverage-adjusted)
AMPLITUDE_MAX_PORTFOLIO_LOSS = 0.05    # 5% max portfolio loss per trade

# Static token → amplitude class mapping (from 30-day 1h candle analysis, 2026-08-29)
# Reclassify quarterly or when tokens show regime shifts
TOKEN_AMP_CLASS = {
    # LOW_AMP (<1.5%) — stable, signals reliable
    'BTC': 'LOW_AMP', 'ETH': 'LOW_AMP',
    # MED_AMP (1.5-2.5%) — standard volatility
    'SOL': 'MED_AMP', 'LINK': 'MED_AMP', 'HYPE': 'MED_AMP', 'DOGE': 'MED_AMP',
    'AAVE': 'MED_AMP', 'ONDO': 'MED_AMP', 'POPCAT': 'MED_AMP', 'KAS': 'MED_AMP',
    'XRP': 'MED_AMP', 'AVAX': 'MED_AMP', 'DOT': 'MED_AMP', 'DYDX': 'MED_AMP',
    'FIL': 'MED_AMP',
    # HIGH_AMP (>2.5%) — volatile, signals less reliable
    'ENA': 'HIGH_AMP', 'WIF': 'HIGH_AMP', 'ZRO': 'HIGH_AMP', 'TRUMP': 'HIGH_AMP',
    'CRV': 'HIGH_AMP', 'WLD': 'HIGH_AMP', 'TURBO': 'HIGH_AMP', 'SPX': 'HIGH_AMP',
    'SUI': 'HIGH_AMP', 'NEAR': 'HIGH_AMP', 'INJ': 'HIGH_AMP', 'FET': 'HIGH_AMP',
    'UNI': 'HIGH_AMP', 'LDO': 'HIGH_AMP', 'ARB': 'HIGH_AMP',
}

def get_token_amp_class(token):
    """Get amplitude class for a token. Returns 'MED_AMP' for unknown tokens (conservative default)."""
    return TOKEN_AMP_CLASS.get(token.upper(), 'MED_AMP')


# ═══════════════════════════════════════════════════════════════════════════════
# PUMP FLOW CHAIN — Capital Rotation Signal
# ═══════════════════════════════════════════════════════════════════════════════
# Monitors BTC→HYPE→alt capital rotation and fires signals when rotation
# patterns are detected with high confidence.
PUMP_FLOW_ENABLED = True               # master kill-switch
PUMP_FLOW_PLUS_ENABLED = False       # KILL EXECUTED 2026-12-08 (CEO 20261208T162241Z, ratified 143846Z, T 'decide and implement'): kill-screen bars met on ALL windows (14d 49T 38.8% -$1.06 | 7d 38T 28.9% -$1.59 | 30d 58T 36.2% -$1.30; EXTREME-only, n>=20, sub-50% WR); the ENTIRE 7d long deficit is this one signal (long ex-pc+ = 65.3% WR ~breakeven); gates pc+ producers (pump_chain_long:148, pump_flow_signal:276); NOT in CEO_PROTECTED/RESEARCH, commented out of NEVER_REENABLE. Expected: 7d net -$0.60 -> ~+$1.7, NS1 +0.010/T, ratio 4.07:1 -> 2.67:1. REVERT = True (one line). Recheck bar 12-15 (registry long-mix-recheck).        # RE-ENABLED 2026-10-07 CEO — every pump is a LONG opportunity
PUMP_FLOW_MINUS_ENABLED = False       # KILL 2026-12-21 (T directive 'kill pump-chain' — family ack): bare pump-chain- SHORT; 14d 2T -0.19 + v6- combo 3T -0.45 (family 14d -0.64/5T); verdict 20261221T014344Z folded the bare- kill into the T-packet. pump_flow_signal emits ONLY pump-chain+/- (SIGNAL_TYPE both 'pump-chain') so this is surgical. REVERT = True ('every dump is a SHORT opportunity' was the 09-22 rationale — restore with a bar).
PUMP_CHAIN_V4_ENABLED = False          # KILLED 2026-09-22 — pump-chain+ LONG 15.4%WR -$1.51 (24h). ALL regimes lose. NEVER_REENABLE.
PUMP_CHAIN_V5_ENABLED = False         # KILLED 2026-10-08 CEO — 3rd re-enable FAILED. Post-Oct-7 cohort 4T 0W -$0.43 (GOAT/GRASS/BLUR/IOTA all hard_max_loss/stale/pump_exit). 30d 15T 33.3%WR -$0.41; NORMAL+HIGH 0%WR; EXTREME 45.5% barely +$0.11. All-time 68.3% bare form does NOT hold in current regime. Re-enable requires fresh backtest + CEO approval (same friction as V4). V5_SHORT stays True (regime-routed, near breakeven).
PUMP_CHAIN_V5_SHORT_ENABLED = False    # KILL 2026-12-21 (T 'kill pump-chain' — full family): v5-short was the last live pump-chain SHORT leg (30d 88T 54.5%WR -$0.31 breakeven, regime-routed). REVERT = True (its own monitor: revert if 7d WR <50% — that monitor dies with the kill). — CEO: never blanket disable, route via regime. 30d: 88T 54.5%WR -$0.31 (breakeven). EXTREME 50%WR. Regime gate blocks in EXTREME. Monitor: revert if 7d WR < 50%.
PUMP_CHAIN_V5_SHORT_BB_THRESHOLD = 0.4  # BB position threshold for falling+flat+BB filter (0% WR above this)
PUMP_CHAIN_V5_SHORT_RISE_1M_THRESHOLD = 2  # block SHORT when 2+ consecutive rising 1m candles before entry
                                            # Independent audit verified: kills 9 wins, catches 16 losses, net=+$2.09, WR 50.7%→54.9%
                                            # Catches late-entry pattern (price already bouncing before SHORT)

# ── Pump-Chain V6 (double-audited spec: brain/specs/pump_chain_v6_spec.md rev1) ──
# pump_chain_v6.py — both directions, one file. Gates validated on 60d extended family
# (n=304) with time-split robustness screen + permutation tests:
#   LONG  block RSI<40 or flat momentum: 43.7%WR +$2.59 -> 59.7% +$7.26 (Fisher p<0.001,
#         perm p=0.0001). VALIDATED edge.
#   SHORT block RSI<45 or flat momentum: 53.5%WR +$1.40, blocked -$2.05 (perm p~0.05).
#         MONITORING BET — stricter kill criteria (15 trades, not 20).
# RSI/momentum computed by signal_schema._enrich_indicators (exact historical 1m formula).
# Audits: brain/verdicts/2026-10-08-pump-chain-v6-verdict.md (FIX SPEC FIRST, 10 fixes
# applied) + 2026-10-08-pump-chain-v6-rev1-verdict.md (PASS HIGH confidence).
PUMP_CHAIN_V6_ENABLED = False         # KILL 2026-12-21 (T 'kill pump-chain' family ack — reverses the 11-23 short-only VETO): v6- combo traded 3T -0.45 since; the EXTREME-dump leg never earned its keep (0 trades in the first5 days after restore, then 3 losers). pc- payoff-1.72/29-of-top-100 all-time case did not survive contact with live fills. REVERT = True (restore short-only per 20261123T004841Z if a dump coverage question reopens). (CEO consult 20261123T004841Z Q3, T directive 'BTC gearing up, best tracker'): kill's ratify/veto was open — RULED VETO. Bar was structurally unreachable (cell fired 10-09..10-21; by the 11-21 deadline every cell trade aged out of the rolling 30d window -> n=0 guaranteed by AGING, not refutation; early evidence n=8 +$0.35 arm 75%). Attribution: detector alive (250-253 born/day, 1790/7d all EXPIRED) — regime gates 46% + RSI bands 33% own blocks; v6 legs were the ONLY regime-escape hatches (v6+ NORMAL 1.0, v6- EXTREME 1.0 per volatility_gate_v2:398/:402) so the kill owned the TOTALITY (0 v6 born since). RESTORE SHORT-ONLY: v6- = the only pump-chain leg allowed in EXTREME vol (bare pc- is 0.0 there) — pc- 30d payoff 1.72, 29/100 all-time top trades. REVERT = False (kill's registered path). — DISABLED 2026-11-21 brain_auditor #284 per CEO pre-registration (20261120T002223Z "HOLD 24h pending 11-21 cell adjudication; if no-cell -> disable"): amplify-pcv6-extreme-short-cell CLOSED NO-CELL (rolling 30d pump-chain* SHORT EXTREME v6-combo n=0 — cell only fired 10-09..10-21, 30d n>=15 bar unreachable; v6 LONG legs 30d -0.15). ROTATOR: not auto-reenabled (signal_rotator has no v6 reference). REVERT = True (CEO ratify/veto open in kanban).
PUMP_CHAIN_V6_PLUS_ENABLED = False    # LONG leg stays DEAD per CEO 20261123T004841Z Q3: v6+ 30d LONG net -0.29 (forfeited); bare pc+ already trades EXTREME unaided (its edge question = don't AMPLIFY, not don't let trade — post-8/22 fee-net +$0.02 cent-noise). Restore path: flip back True with 14d bar if NORMAL-regime long coverage is wanted.
PUMP_CHAIN_V6_MINUS_ENABLED = True    # SHORT direction
PUMP_CHAIN_V6_LONG_RSI_MIN = 40       # LONG RSI floor — RSI<40 = 15.4%WR -$1.01 (13T)
PUMP_CHAIN_V6_SHORT_RSI_MIN = 45      # SHORT RSI floor — aligned w/ SHORT_RSI_HARD_FLOOR=45
                                      # (rev0's 40 would keep trades the pipeline blocks anyway)
PUMP_CHAIN_V6_BLOCK_FLAT_MOMENTUM = True  # block momentum_state='flat' both directions
                                          # (LONG validated 26.1%WR -$1.75 all terciles; SHORT hygiene)
PUMP_CHAIN_V6_MIN_AGE_MIN = 2         # LONG execution min-age — signals <2min old are SKIPped
                                      # but left PENDING for re-check (decider_run V6-MIN-AGE guard).
                                      # LONG opened <2min: 32.7%WR -$1.86 (55T, Fisher p=0.0099 vs >=2min).
# V6 confidence-bonus tuning (ranking-only; mirrors pump_chain_long formula — bug_hunter M3)
PUMP_CHAIN_V6_VEL_BONUS_CAP = 12      # cap on velocity bonus
PUMP_CHAIN_V6_VEL_BONUS_DIVISOR = 2   # flow_score divisor for velocity bonus
PUMP_CHAIN_V6_CHAIN_BONUS_CAP = 10    # cap on chain-count bonus
PUMP_CHAIN_V6_PHASE_CONF_BONUS = 5    # bonus when phase confidence above threshold
PUMP_CHAIN_V6_PHASE_CONF_THRESHOLD = 0.6  # phase confidence threshold for bonus
PUMP_FLOW_MIN_CONFIDENCE = 65          # minimum confidence to emit signal (0-100)
PUMP_FLOW_MIN_PHASE_CONFIDENCE = 0.40  # minimum phase detection confidence
PUMP_FLOW_MIN_VELOCITY = 0.15          # minimum 15m velocity (%) for flow signal
PUMP_FLOW_MIN_CHAIN_LIFT = 1.3         # minimum chain lift for recommendation
PUMP_FLOW_MIN_CHAIN_CO_FIRES = 5       # minimum historical co-fires for chain
PUMP_FLOW_COOLDOWN_HOURS = 0.25        # per-token cooldown after pump flow signal (15 min)
PUMP_FLOW_MAX_PER_CYCLE = 3            # max pump flow signals per pipeline run
PUMP_FLOW_MAX_PRICE_AGE = 5            # max minutes since last price update
PUMP_CHAIN_VEL_30M_MIN = -0.3          # pump-chain LONG: block when 30m velocity < this (plan: vel>-0.3% → 90%WR)
PUMP_FLOW_RESERVED_SLOTS = 1           # slots reserved exclusively for pump-chain
PUMP_FLOW_MAX_POSITIONS = 4            # max concurrent pump-chain positions
SAME_DIR_30MIN_MAX = 3                 # CEO 2026-10-09 Cap B — max same-direction opens per 30min rolling window (30d backtest: 43 blocked, net +$1.02; independent verify: 4th+ same-dir opens 30d = -$1.16). Does NOT catch the Oct-8 4-cluster (max-3 allows it) — aggregate edge only. Cluster protection would need max-2 or signal-family cap (re-test pending).
PUMP_FLOW_VELOCITY_BONUS = 3           # confidence bonus per 0.1% velocity
PUMP_FLOW_CHAIN_BONUS = 2              # confidence bonus per chain link
PUMP_FLOW_PHASE_BONUS = 5              # confidence bonus for phase-aligned signal
PUMP_FLOW_BTC_FILTER_THRESHOLD = -0.1  # min BTC 1h Δ% to allow LONG signals (peak-pick filter)
                                       # Backtest: 81%→89% WR, +5.28%→+7.04% PnL at -0.1%
PUMP_FLOW_TOKEN_30M_THRESHOLD = 0      # min token 30m Δ% to allow LONG signals (declining token filter)

# ── Pump-Exit Parameters (ATR trailing exit for pump-chain signals) ─────────
PUMP_EXIT_TRAIL_MULT = 3.0           # ATR multiplier for trailing stop
PUMP_EXIT_MOMENTUM_VEL = -0.5        # 5m velocity threshold for momentum exit
PUMP_EXIT_MOMENTUM_CANDLES = 2       # consecutive negative candles required
PUMP_EXIT_TIME_THRESHOLD = 2.0       # min profit % for time exit
PUMP_EXIT_TIME_HOURS = 2.0           # max hold time in hours
                                       # Backtest: 57%→80% WR, +0.5→+3.36 PnL — 93% winners had positive 30m vel

# ── Ride-It Exit System (v3 — post-audit revision) ──────────────────────────
# 2-phase exit system for signals that predict delayed big moves.
# Inspired by pump_exit's 3x ATR trail that survived BABY's +19% spike.
# Phase 1 (Survival): Wide ATR-based SL, no trailing — survive the wait
# Phase 2 (Trail): Tighter trail, momentum exit — lock in gains
# Volume Spike Override: When volume >5x average, switch to tight 0.5% trail
RIDE_IT_ENABLED = True

# Phase 1: Survival (0-2h) — Wide SL to survive volatility while waiting for spike
RIDE_IT_SL_PHASE1_MULT = 2.0        # 2.0x ATR initial SL (auditor: 2.5x too wide)
RIDE_IT_SL_PHASE1_FLOOR = 0.013     # 1.3% floor (matches current ATR SL)
RIDE_IT_SL_PHASE1_CAP = 0.025       # 2.5% cap (tighter than 3.5%)
RIDE_IT_TP_PHASE1_MULT = 3.0        # 3x ATR TP target

# Phase 2: Trail (2h+) — Tighter SL + trailing
RIDE_IT_TRAIL_ACTIVATE = 0.02       # 2% profit to activate trailing
RIDE_IT_TRAIL_DISTANCE = 0.012      # 1.2% trail distance (matches PM_TRAIL)

# Momentum exit (from pump exit) — exits dying trades
RIDE_IT_MOMENTUM_VEL = -0.5         # 5m velocity threshold
RIDE_IT_MOMENTUM_CANDLES = 2        # consecutive negative candles to exit

# Volume Spike Override (any phase) — catches explosive moves
RIDE_IT_SPIKE_VOLUME_MULT = 5.0     # Volume > 5x 20-bar average (auditor: well-calibrated)
RIDE_IT_SPIKE_TRAIL_DISTANCE = 0.005  # 0.5% tight trail during spike
RIDE_IT_SPIKE_MIN_MOVE = 0.03       # Price must move >3% for spike mode

# Safety
RIDE_IT_MAX_HOLD_HOURS = 24         # Maximum hold time
RIDE_IT_PHASE1_TO_PHASE2_TIME = 7200  # 2 hours (seconds) for phase transition
PUMP_FLOW_TOKEN_VEL_THRESHOLD = -0.5   # min token 5m Δ% to allow LONG signals (tightened from -0.2%)
                                       # -0.2% was too aggressive — blocked 13 winning trades
PUMP_FLOW_SHORT_VEL_THRESHOLD = 0      # block SHORT when token 30m vel > 0% (wrong direction)
PUMP_FLOW_MOVE_DONE_THRESHOLD = 3.0   # block when token already moved >3% in 30min — move is over
                                      # SHORT blocked if 30m vel < -3% (already dumped, bounce likely)
                                      # LONG blocked if 30m vel > +3% (already pumped, pullback likely)
                                      # 2026-10-07: winners entered BEFORE the move, losers AFTER

# ── Open Skies Signal (open_skies.py) ─────────────────────────────────────
# LONG-only signal for coins with no resistance overhead (open skies).
# Fires when price breaks through all resistance with strong momentum.
OPEN_SKIES_ENABLED              = False   # CEO 2026-09-22 — 48h test expired. 11T 36.4%WR -$0.73. No edge.
OPEN_SKIES_PLUS_ENABLED         = False   # CEO 2026-09-22 — killed with OPEN_SKIES
OPEN_SKIES_MINUS_ENABLED        = False   # SHORT not applicable (open skies = bullish)

# Trend filters
OPEN_SKIES_SMA_FAST             = 20      # Fast MA period
OPEN_SKIES_SMA_SLOW             = 50      # Slow MA period
OPEN_SKIES_MAX_RSI              = 75      # Don't enter when RSI above this (overbought)

# Momentum
OPEN_SKIES_MIN_RETURN_20        = 1.5     # % — minimum 20-bar return

# Volume
OPEN_SKIES_VOL_SPIKE_RATIO      = 1.5     # Last 5 avg must be 1.5× prev 5 avg

# S/R structure
OPEN_SKIES_MIN_SUPPORT_LEVELS   = 2       # Minimum support levels below price
OPEN_SKIES_MAX_RESISTANCE       = 0       # Must be zero — that's the whole point

# Higher highs
OPEN_SKIES_HH_MIN               = 2       # Minimum higher highs in last N bars
OPEN_SKIES_HH_WINDOW            = 10      # Bars to check for higher highs

# Cooldown
OPEN_SKIES_COOLDOWN_HOURS       = 0.25    # Per-token cooldown after fire (15 min)

# Confidence
OPEN_SKIES_CONF_BASE            = 75      # base confidence
OPEN_SKIES_CONF_CAP             = 88      # max confidence (system ceiling)

# Confidence bonuses
OPEN_SKIES_VOL_SPIKE_STRONG     = 3.0     # volume ratio threshold for strong spike
OPEN_SKIES_VOL_SPIKE_MODERATE   = 2.0     # volume ratio threshold for moderate spike
OPEN_SKIES_BONUS_STRONG         = 5       # confidence bonus for strong volume spike
OPEN_SKIES_BONUS_MODERATE       = 3       # confidence bonus for moderate volume spike
OPEN_SKIES_RET_STRONG           = 3.0     # % — 20-bar return threshold for strong momentum
OPEN_SKIES_RET_MODERATE         = 2.0     # % — 20-bar return threshold for moderate momentum
OPEN_SKIES_SUPPORT_STRONG       = 5       # support levels for strong floor bonus
OPEN_SKIES_SUPPORT_MODERATE     = 3       # support levels for moderate floor bonus
OPEN_SKIES_SMA50_STRONG         = 3.0     # % — distance from SMA50 for strong trend bonus
OPEN_SKIES_SMA50_MODERATE       = 1.5     # % — distance from SMA50 for moderate trend bonus

# ── trend_ignition (early-stage breakout at trend START) ────────────────────
# trend_ignition.py — volume spike + compression breakout + trend alignment
# Backtested: 100% WR (9 signals, 7-day), avg +1.92% return
# Classification: Trend-following (LONG only — catches start of move)
TREND_IGNITION_ENABLED          = False   # DISABLED 2026-09-16 brain_auditor — 0 trades in 3+ days, dead signal, LONG-only impossible in NEUTRAL
TREND_IGNITION_PLUS_ENABLED     = False   # DISABLED 2026-09-16 brain_auditor — 0 trades in 3+ days
TREND_IGNITION_MINUS_ENABLED    = False   # SHORT not applicable

# Volume
TREND_IGNITION_VOL_SPIKE_MIN    = 2.5     # minimum volume spike ratio
TREND_IGNITION_VOL_ELEVATED_RATIO = 2.0   # "elevated" = 2x average
TREND_IGNITION_VOL_SUSTAINED_MIN = 2      # minimum bars with elevated volume (out of last 3)

# Compression
TREND_IGNITION_BB_MIN           = 1.0     # minimum BB width % (compressed but not dead)
TREND_IGNITION_BB_MAX           = 2.0     # maximum BB width % (not already expanded)

# Breakout
TREND_IGNITION_BREAKOUT_PERIOD  = 20      # bars for consolidation high

# Trend
TREND_IGNITION_EMA_PERIOD       = 50      # trend filter EMA
TREND_IGNITION_EMA_MIN_DIST     = 0.5     # minimum % distance from EMA50

# RSI
TREND_IGNITION_RSI_MAX          = 65      # not overbought

# Cooldown
TREND_IGNITION_COOLDOWN_HOURS   = 1       # per-token cooldown

# Confidence
TREND_IGNITION_CONF_BASE        = 75      # base confidence
TREND_IGNITION_CONF_CAP         = 92      # max confidence (system ceiling)

# ── pullback_entry (post-impulse consolidation) ─────────────────────────────
# pullback_entry.py — buy low-volume pullbacks after strong moves, before continuation
# Classification: Mean-reversion (buying the dip = contrarian, allowed in CHOP)
PULLBACK_ENTRY_ENABLED           = True    # master kill-switch
PULLBACK_ENTRY_PLUS_ENABLED      = False   # CEO KILLED 2026-09-10 — 5T/24h 0%WR -$0.61. All LONG in NEUTRAL, volatility_gate_v2 not filtering. NEVER_REENABLE.
PULLBACK_ENTRY_MINUS_ENABLED = False    # SHORT direction (buying rallies)

# Detection parameters
PULLBACK_IMPULSE_MIN_PCT         = 0.4     # min % move for impulse (tightened from 0.3 — backtest: 68.8% WR +6.00%)
PULLBACK_IMPULSE_LOOKBACK        = 10      # candles to look back for impulse
PULLBACK_DIP_MIN_PCT             = 0.15    # min % drop from impulse high/low (tightened from 0.10)
PULLBACK_VOLUME_RATIO            = 0.25    # volume < 25% of 20-period average (tightened from 0.3 — ENA loss had 0.292 vol_ratio)
PULLBACK_BB_WIDTH_MAX            = 0.6     # BB width < 0.6% (reverted from 0.55 — too tight, blocks most signals)
PULLBACK_SUPPORT_PROXIMITY_PCT   = 0.2     # block SHORT when entry < 0.2% above recent 5m low (at support = bounce risk)
PULLBACK_SUPPORT_LOOKBACK        = 20      # candles to look back for support/resistance levels
PULLBACK_RSI_MIN                 = 48      # RSI > 48 (LONG) or < 52 (SHORT) (tightened from 45)
PULLBACK_RSI_MAX                 = 70      # RSI < 70 (LONG) or > 30 (SHORT)
PULLBACK_EMA_PERIOD              = 20      # EMA period for trend check
PULLBACK_MIN_CANDLES             = 20      # min candles required for detection
PULLBACK_VOL_LOOKBACK            = 20      # volume lookback period
PULLBACK_CANDLE_FETCH            = 50      # candles to fetch from DB
PULLBACK_STALENESS_MIN           = 10      # max age in minutes for price data
PULLBACK_RS_PROXIMITY_PCT        = 2.0     # max % distance from support/resistance level

# Risk management
PULLBACK_ENTRY_COOLDOWN_HOURS    = 0.5     # per-token cooldown (30 min)

# Confidence
PULLBACK_CONF_BASE               = 75      # base confidence
PULLBACK_CONF_CAP                = 88      # max confidence (system ceiling)

# Confidence bonuses
PULLBACK_CONF_IMPULSE_STRONG_PCT = 0.5     # impulse % threshold for strong bonus
PULLBACK_CONF_VOL_DRY_THRESHOLD  = 0.15    # volume ratio threshold for dry bonus
PULLBACK_CONF_BB_SQUEEZE_THRESHOLD = 0.2   # BB width threshold for squeeze bonus
PULLBACK_CONF_BONUS_STRONG       = 5       # confidence bonus for strong impulse
PULLBACK_CONF_BONUS_DRY          = 5       # confidence bonus for very low volume
PULLBACK_CONF_BONUS_SQUEEZE      = 5       # confidence bonus for tight BB

# ── oversold_bounce (mean reversion at extreme oversold) ──────────────────────
# oversold_bounce.py — LONG when RSI 15-20 + z-score < -2.0 + BB < -0.5 + vol drying
# Backtest: RSI 15-25 + z < -1.5 + BB < 0 = 85.7% WR, +$0.74 (7 trades)
# Tight golden zone: RSI 15-20 + z < -1.5 + BB < 0 = 100% WR, +$0.35 (3 trades)
# Thesis: Oversold cascades are overreactions, price reverts to mean
OVERSOLD_BOUNCE_ENABLED             = False   # master kill-switch (LONG only) — KILLED 2026-10-13 auto_1hr: 4 consecutive hard_max_loss (XPL/APT/NEAR/PUMP), 0/4 24h −$0.39; bear-flip regime, LONG-only mean-reversion = BANANA reverse. Re-enable only with bear-regime block + CEO approval
OVERSOLD_BOUNCE_RSI_MIN             = 15      # RSI must be above this (not cliff-edge)
OVERSOLD_BOUNCE_RSI_MAX             = 20      # RSI must be below this (golden zone: not too extreme, not too mild)
OVERSOLD_BOUNCE_Z_MAX               = -2.0    # z-score must be below this (deeply extended — golden zone)
OVERSOLD_BOUNCE_BB_MAX              = -0.5    # BB position must be below this (deep in lower band)
OVERSOLD_BOUNCE_VOL_RATIO_MAX       = 0.8     # volume must be < this x avg (seller exhaustion)
OVERSOLD_BOUNCE_MOM_LOOKBACK        = 5       # bars for momentum check
OVERSOLD_BOUNCE_MIN_CANDLES         = 20      # minimum candles needed
OVERSOLD_BOUNCE_CANDLE_FETCH        = 50      # candles to fetch from DB
OVERSOLD_BOUNCE_STALENESS_MIN       = 10      # max age in minutes for price data
OVERSOLD_BOUNCE_COOLDOWN_HOURS      = 2       # per-token cooldown (2 hours)
OVERSOLD_BOUNCE_CONF_BASE           = 75      # base confidence
OVERSOLD_BOUNCE_CONF_CAP            = 88      # max confidence (system ceiling)
OVERSOLD_BOUNCE_RSI_PERIOD          = 14      # RSI lookback period
OVERSOLD_BOUNCE_BB_PERIOD           = 20      # Bollinger Band lookback period
OVERSOLD_BOUNCE_Z_LOOKBACK          = 20      # z-score lookback period
OVERSOLD_BOUNCE_MOM_THRESHOLD       = 0.1     # velocity threshold for rising/falling
OVERSOLD_BOUNCE_CONF_RSI_DEEP       = 18      # RSI threshold for deep oversold bonus
OVERSOLD_BOUNCE_CONF_Z_DEEP         = -2.0    # z-score threshold for deep extension bonus
OVERSOLD_BOUNCE_CONF_BB_DEEP        = -1.0    # BB threshold for deep lower band bonus
OVERSOLD_BOUNCE_CONF_BONUS_RSI      = 5       # confidence bonus for deep oversold RSI
OVERSOLD_BOUNCE_CONF_BONUS_Z        = 5       # confidence bonus for deep z-score extension
OVERSOLD_BOUNCE_CONF_BONUS_BB       = 3       # confidence bonus for deep lower BB position

# ── doji_top (doji exhaustion at tops) ──────────────────────────────────────
# doji_top.py — exit LONG / enter SHORT when doji appears after strong advance
# Backtest: 40.4% reversal rate with RSI > 70 (104 patterns, 7 tokens)
DOJI_TOP_ENABLED              = True    # master kill-switch
DOJI_TOP_PLUS_ENABLED         = True    # LONG direction (not used — doji_top is SHORT-only)
DOJI_TOP_MINUS_ENABLED        = True    # SHORT direction (exit LONG, enter SHORT)
DOJI_BOTTOM_ENABLED           = False   # RE-KILLED 2026-10-16 brain_auditor — pre-committed trigger fired: non-EXTREME cohort since Oct-14 re-enable = 11T 45.5%WR −$0.51 (n≥10, negative). HIGH 9T 33.3% −$0.59 (historical 71.4% win regime degraded), NORMAL 2T +$0.08 too thin to carry. 24h 11T 4W −$0.51 incl 5-loss streak (ZEN RSI 29.5 / WCT 27.8 oversold traps). Watchdog steer-003. Re-enable only with fresh backtest + CEO approval (HIGH-block variant if NORMAL shows durable edge).
DOJI_BODY_MAX_PCT             = 15      # max body % for doji classification (relaxed from 10%)
DOJI_ADVANCE_MIN_PCT          = 0.5     # min % advance before doji (prior move must be meaningful)
DOJI_DECLINE_MIN_PCT          = 0.5     # min % decline for bottom signal (doji_bottom)
DOJI_VOLUME_SPIKE_RATIO       = 1.5     # volume > 1.5x average for top confirmation
DOJI_VOLUME_DRY_RATIO         = 0.5     # volume < 0.5x average for bottom confirmation
DOJI_RSI_OVERBOUGHT           = 70      # RSI > 70 for top (validated: 40.4% reversal rate)
DOJI_RSI_OVERSOLD             = 35      # RSI < 35 for bottom (doji_bottom)
DOJI_LOOKBACK                 = 5       # candles to look back for advance/decline
DOJI_COOLDOWN_HOURS           = 0.25    # 15 min cooldown between entries per token
DOJI_CONF_BASE                = 75      # base confidence
DOJI_CONF_CAP                 = 88      # max confidence (system ceiling)

# ── ema_reclaim_long (EMA20 reclaim after decline) ───────────────────────────
# ema_reclaim_long.py — NEUTRAL diversity signal (CEO 2026-10-02, spec Oct 1).
# Pairs with doji-bottom for 2-type mean-reversion confluence. NOT standalone-bypass
# until shadow/backtest proves edge. LONG only.
EMA_RECLAIM_ENABLED              = True    # master kill-switch (shadow: generates, no solo trade)
EMA_RECLAIM_DECLINE_MIN_PCT      = 0.4     # min prior decline % before reclaim
EMA_RECLAIM_LOOKBACK             = 6       # 5m candles to measure decline
EMA_RECLAIM_VOL_MIN_RATIO        = 0.6     # reclaim vol >= 0.6x avg (confirmation, not dry-up)
EMA_RECLAIM_RSI_MIN              = 35      # mid-band floor (doji uses <35 oversold)
EMA_RECLAIM_RSI_MAX              = 55      # mid-band ceiling
EMA_RECLAIM_CONF_BASE            = 72      # base confidence
EMA_RECLAIM_CONF_CAP             = 85      # max confidence
EMA_RECLAIM_COOLDOWN_HOURS       = 0.5     # 30 min cooldown per token

# ── Continuum Score Signal ───────────────────────────────────────────────────
# continuum_score.py — contrarian + momentum signals from continuum engine
CONTINUUM_SCORE_ENABLED              = True    # master kill-switch
CONTINUUM_SCORE_LONG_ENABLED         = True    # LONG direction
CONTINUUM_SCORE_SHORT_ENABLED        = True    # re-enabled by T 2026-11-23 — new state-transition logic
CONTINUUM_SCORE_LONG_THRESHOLD       = 85      # score >= this → SHORT (contrarian sell greed)  [was 95, widened 2026-09-12]
CONTINUUM_SCORE_SHORT_THRESHOLD      = 15      # score <= this → LONG (contrarian buy fear)    [was 5, widened 2026-09-12]
CONTINUUM_SCORE_COOLDOWN_MIN         = 5       # minutes between signals per direction
CONTINUUM_SCORE_STALENESS_MIN        = 5       # max age of continuum data in minutes
CONTINUUM_SCORE_CONF_BASE            = 82      # base confidence for contrarian scores
# ── Continuum Score Momentum (zone transitions) ─────────────────────────────
# When score crosses above/below 50 → alt-wave momentum signal
CONTINUUM_SCORE_MOMENTUM_ENABLED     = True    # enable zone-transition signals
CONTINUUM_SCORE_MOMENTUM_THRESHOLD   = 5       # score must be past 50 by this much to trigger
CONTINUUM_SCORE_MOMENTUM_CONF        = 75      # base confidence for momentum signals

# ── Continuum Score: State-transition signals (T directive 2026-11-23) ────────
# LONG:  score stayed below 50 for extended period, then FIRST hit of 90+
# SHORT: after a recent 90+ peak, score drops back to 0
CONTINUUM_SCORE_BELOW_THRESHOLD      = 50      # score below this = "bear zone"
CONTINUUM_SCORE_BELOW_MINUTES        = 30      # extended period below 50 required (minutes)
CONTINUUM_SCORE_LONG_TRIGGER         = 90      # first hit of this after prolonged <50 → LONG
CONTINUUM_SCORE_SHORT_TRIGGER        = 0       # drop to this after recent 90+ → SHORT
CONTINUUM_SCORE_SHORT_TOLERANCE      = 1.0     # float-noise tolerance (score≈0 like 2.6e-05 counts)
CONTINUUM_SCORE_SHORT_PEAK_WINDOW    = 240     # minutes to look back for the 90+ peak
CONTINUUM_SCORE_TRANSITION_CONF      = 80      # base confidence for transition signals

# ── Continuum Oscillator Signal (continuum_oscillator.py) ─────────────────
# Thesis: Score oscillates with cadence. Rising score = momentum = LONG.
# Falling score = fading momentum = SHORT.
CONTINUUM_OSC_ENABLED                = True    # master kill-switch
CONTINUUM_OSC_PLUS_ENABLED           = True    # LONG direction
CONTINUUM_OSC_MINUS_ENABLED          = True    # SHORT direction
CONTINUUM_OSC_SCORE_RISING_THRESHOLD = 2.0     # score must rise by this much for LONG [was 3.0, lowered 2026-09-12]
CONTINUUM_OSC_SCORE_FALLING_THRESHOLD= 2.0     # score must fall by this much for SHORT [was 3.0, lowered 2026-09-12]
CONTINUUM_OSC_MIN_SCORE              = 55      # minimum score for LONG entry [was 75, lowered 2026-09-12]
CONTINUUM_OSC_MAX_SCORE              = 60      # maximum score for SHORT entry [was 80, fixed 2026-09-12]
CONTINUUM_OSC_COOLDOWN_HOURS         = 1       # per-token+direction cooldown [was 2h, shortened 2026-09-12]

# ── Continuum Trend Signal (continuum_trend.py) ────────────────────────────
# Fires when multi-TF linreg slopes (trendlines) align strongly.
# This is the most reliable continuum signal — captures structural momentum.
CONTINUUM_TREND_ENABLED              = True    # master kill-switch
CONTINUUM_TREND_ALIGN_ENABLED        = True    # trend alignment signals
CONTINUUM_TREND_REVERSAL_ENABLED     = True    # trend reversal signals
CONTINUUM_TREND_MIN_ALIGNMENT        = 0.75    # 75%+ of TFs must agree
CONTINUUM_TREND_MIN_SLOPE            = 0.02    # at least one slope must exceed this
CONTINUUM_TREND_COOLDOWN_MIN         = 10      # minutes between signals per direction
CONTINUUM_TREND_CONF_BASE            = 80      # base confidence for trend signals

# ── Continuum MA Signal (continuum_ma.py) ─────────────────────────────────
# MA-smoothed continuum score crossover detection.
# When raw score crosses above its MA → momentum building (LONG).
# When raw score crosses below its MA → momentum fading (SHORT).
CONTINUUM_MA_ENABLED                 = True    # master kill-switch
CONTINUUM_MA_LONG_ENABLED            = True    # LONG direction
CONTINUUM_MA_SHORT_ENABLED           = True    # SHORT direction
CONTINUUM_MA_PERIOD                  = 10      # MA lookback (10 records = ~5 min at 30s updates)
CONTINUUM_MA_SCORE_THRESHOLD         = 50      # min score for LONG, max for SHORT
CONTINUUM_MA_MIN_SLOPE               = 0.1     # min MA slope to confirm trend
CONTINUUM_MA_COOLDOWN_RECORDS        = 5       # min records between signals
CONTINUUM_MA_STALENESS_MIN           = 5       # max age of continuum data in minutes
CONTINUUM_MA_CONF_BASE               = 65      # base confidence
CONTINUUM_MA_CONF_SPREAD_MULT        = 2.0     # spread bonus multiplier
CONTINUUM_MA_CONF_SLOPE_MULT         = 50.0    # slope bonus multiplier
CONTINUUM_MA_CONF_ZONE_BONUS         = 10      # bonus for extreme scores (>80 or <20)
CONTINUUM_MA_CONF_CAP                = 95      # max confidence

# ── SMA20 Dip Signal (sma20_dip.py) ───────────────────────────────────────
# Buy pullback to SMA20 in established uptrends.
# Reference: INJ LONG 2026-09-07 +40.57% (5x), entry at SMA20
SMA20_DIP_ENABLED              = False   # KILLED 2026-10-01 — 30d: 19T 42.1%WR -$0.73. Loses in ALL regimes (EXTREME -$0.02, NORMAL -$0.35, HIGH -$0.36).
SMA20_DIP_PLUS_ENABLED         = False   # LONG direction — killed 2026-09-08 12:10 UTC: 0%WR 3T last hour, 47.1%WR all-time, -$0.42 PnL
SMA20_DIP_MINUS_ENABLED        = False   # SHORT not applicable

# Trend filters
SMA20_DIP_SMA_FAST             = 20      # pullback target SMA
SMA20_DIP_SMA_SLOW             = 50      # trend filter SMA
SMA20_DIP_MAX_SMA20_DIST       = 1.0     # % — price must be within this of SMA20

# RSI
SMA20_DIP_RSI_MIN              = 45      # bullish momentum (backtested: 45-65 = 100% WR)
SMA20_DIP_RSI_MAX              = 65      # not extreme (backtested: 45-65 = 100% WR)

# Bollinger Bands
SMA20_DIP_BB_MIN_POSITION      = 0.50    # above BB middle (= above SMA20)

# Volume
SMA20_DIP_MIN_AVG_VOL          = 50      # minimum average volume

# Cooldown
SMA20_DIP_COOLDOWN_HOURS       = 2       # per-token cooldown

# Confidence
SMA20_DIP_CONF_BASE            = 80      # base confidence
SMA20_DIP_CONF_CAP             = 88      # max confidence (matches add_signal cap)

# Confidence bonuses
SMA20_DIP_BONUS_CLOSE          = 5       # bonus for SMA20 dist < 0.3%
SMA20_DIP_BONUS_NEAR           = 3       # bonus for SMA20 dist < 0.5%
SMA20_DIP_BONUS_RSI_SWEET      = 3       # bonus for RSI 65-75
SMA20_DIP_BONUS_BB_STRONG      = 3       # bonus for BB > 0.80
SMA20_DIP_BONUS_VOL_CONFIRM    = 2       # bonus for vol > 1x avg
SMA20_DIP_BONUS_VOL_THRESH     = 1.0     # vol ratio threshold for bonus
SMA20_DIP_BONUS_CLOSE_THRESH   = 0.3     # % — threshold for close bonus
SMA20_DIP_BONUS_NEAR_THRESH    = 0.5     # % — threshold for near bonus
SMA20_DIP_BONUS_RSI_LOW        = 65      # RSI sweet spot low
SMA20_DIP_BONUS_RSI_HIGH       = 75      # RSI sweet spot high
SMA20_DIP_BONUS_BB_THRESH      = 0.80    # BB threshold for strong trend bonus

# Candle fetch
SMA20_DIP_MIN_CANDLES         = 60      # minimum candles for detection
SMA20_DIP_CANDLE_LIMIT        = 100     # candles to fetch from DB
SMA20_DIP_VOL_WINDOW          = 20      # candles for average volume

# ── Resistance Break Signal (resistance_break.py) ───────────────────────────
# Early breakout signal: detects resistance break + pullback retest
RESISTANCE_BREAK_ENABLED        = True
RESISTANCE_BREAK_PLUS_ENABLED   = True   # LONG direction
RESISTANCE_BREAK_MINUS_ENABLED  = False  # SHORT not applicable (breakouts are bullish)

# Detection
RESISTANCE_BREAK_LOOKBACK       = 200    # 1m bars for resistance detection
RESISTANCE_BREAK_MIN_TOUCHES    = 5     # minimum touches at resistance level
RESISTANCE_BREAK_PULLBACK_PCT   = 0.005  # pullback must be within 0.5% of resistance
RESISTANCE_BREAK_PULLBACK_WINDOW = 30    # bars to wait for pullback

# Trend
RESISTANCE_BREAK_EMA_PERIOD     = 50    # EMA for trend filter

# Volume
RESISTANCE_BREAK_VOL_SPIKE_MIN  = 1.5   # minimum volume spike ratio

# Cooldown
RESISTANCE_BREAK_COOLDOWN_HOURS = 0.25   # per token cooldown (15 min)

# Confidence
RESISTANCE_BREAK_CONF_BASE      = 70    # base confidence
RESISTANCE_BREAK_CONF_CAP       = 90    # max confidence

# ── Warrior S/R Confirm Signal (warrior_sr_confirm.py) ──────────────────────
# Warrior Trading: "Enter on confirmed pattern at support/resistance."
# S/R level touch + candlestick pattern (engulfing/hammer) + volume confirmation
# Family: PriceAction (pairs with ANY other family for 2-type confluence)
# NEW 2026-09-12 — Warrior Trading book strategy conversion
WARRIOR_SR_CONFIRM_ENABLED = True
WARRIOR_SR_CONFIRM_PLUS_ENABLED = False  # KILL EXECUTED 2026-12-14 (CEO 20261214T171942Z Q2): 14d 14T 21.4% WR net -$2.26 (HIGH 6T16.7%-1.68 / EXTREME 6T16.7%-0.49), 7d -0.80, steer-001 bar failed twice (#382 n=12<15 — n=15 bar was 1 trade away, waiting costs ~-$0.10 expected); not CEO_PROTECTED. Was ramping from 12-07 (11 fills -0.93) — one of the two bleeders the 12-08 ex-pc+ baseline missed. REVERT = True.
WARRIOR_SR_CONFIRM_MINUS_ENABLED = True    # SHORT (bearish pattern at resistance)

# Detection
WARRIOR_SR_CONFIRM_LOOKBACK = 200          # 5m candles for S/R detection
WARRIOR_SR_CONFIRM_TOUCHES_MIN = 2         # minimum touches to confirm S/R level
WARRIOR_SR_CONFIRM_ATR_PROXIMITY = 4.0     # price within 4×ATR of level = "near"
WARRIOR_SR_CONFIRM_SWING_WINDOW = 5        # swing high/low detection window
WARRIOR_SR_CONFIRM_VOLUME_RATIO = 1.5      # volume must be 1.5× average

# Confidence
WARRIOR_SR_CONFIRM_CONF_BASE = 75          # base confidence
WARRIOR_SR_CONFIRM_CONF_CAP = 88           # max confidence
WARRIOR_SR_CONFIRM_COOLDOWN_HOURS = 0.25    # 15 min per token cooldown

# ── Breakout Pullback Signal (breakout_pullback.py) ─────────────────────────
# Warrior Trading: "Wait for breakout, then enter on the first pullback."
# Breakout → pullback to breakout level → candlestick confirmation
# Family: Momentum (pairs with Trend/Volume for 2-type confluence)
# NEW 2026-09-12 — Warrior Trading book strategy conversion
BREAKOUT_PULLBACK_ENABLED = True
BREAKOUT_PULLBACK_PLUS_ENABLED = True      # LONG (breakout above resistance + pullback)
BREAKOUT_PULLBACK_MINUS_ENABLED = True     # SHORT (breakdown below support + pullback)

# Detection
BREAKOUT_PULLBACK_LOOKBACK = 200           # 5m candles for breakout detection
BREAKOUT_PULLBACK_BREAKOUT_PCT = 0.3       # min breakout magnitude %
BREAKOUT_PULLBACK_PULLBACK_PCT = 0.5       # pullback must be within 0.5% of level
BREAKOUT_PULLBACK_VOLUME_SPIKE = 1.5       # breakout candle volume must be 1.5× avg
BREAKOUT_PULLBACK_VOLUME_RATIO = 1.2       # pullback volume gate (entry_gates)
BREAKOUT_PULLBACK_PULLBACK_WINDOW = 30     # max bars to wait for pullback
BREAKOUT_PULLBACK_SWING_WINDOW = 5         # swing high/low detection window

# Confidence
BREAKOUT_PULLBACK_CONF_BASE = 75           # base confidence
BREAKOUT_PULLBACK_CONF_CAP = 88            # max confidence
BREAKOUT_PULLBACK_COOLDOWN_HOURS = 1       # per token cooldown

# ── Volume Climax Signal (volume_climax.py) ─────────────────────────────────
# Warrior Trading: "Massive volume + rejection candle = institutional exhaustion."
# Extreme volume spike + long wick rejection at price extreme
# Family: Volume (pairs with MeanReversion/Trend for 2-type confluence)
# NEW 2026-09-12 — Warrior Trading book strategy conversion
VOLUME_CLIMAX_ENABLED = True
VOLUME_CLIMAX_PLUS_ENABLED = True          # LONG (bullish rejection at lows)
VOLUME_CLIMAX_MINUS_ENABLED = True         # SHORT (bearish rejection at highs)

# Detection
VOLUME_CLIMAX_LOOKBACK = 100               # 5m candles for analysis
VOLUME_CLIMAX_SPIKE_MULT = 2.5             # volume must be 2.5× average (extreme)
VOLUME_CLIMAX_AVG_PERIOD = 20              # bars for average volume
VOLUME_CLIMAX_WICK_RATIO = 1.5             # wick must be 1.5× body (rejection)
VOLUME_CLIMAX_EXTREME_WINDOW = 30          # bars to define price extreme range

# Confidence
VOLUME_CLIMAX_CONF_BASE = 75               # base confidence
VOLUME_CLIMAX_CONF_CAP = 88                # max confidence
VOLUME_CLIMAX_COOLDOWN_HOURS = 1           # per token cooldown

# ── Wall Street Psychology Cycle Signal (wall_street_cycle.py) ────────────────
# Based on the Wall Street Cheat Sheet (Liberated Stock Trader, 2000 Dotcom Bubble).
# Detects EUPHORIA (top) and CAPITULATION (bottom) phases via multi-indicator
# extremes. Reversal signal — fades emotional extremes.
# Family: MeanReversion (pairs with Trend/Volume for 2-type confluence)
# NEW 2026-09-13
WALL_ST_CYCLE_ENABLED = True
WALL_ST_CYCLE_PLUS_ENABLED = True          # LONG (capitulation — buy the fear)
WALL_ST_CYCLE_MINUS_ENABLED = True         # SHORT (euphoria — sell the greed)

# Euphoria (SHORT) detection — "I am a genius!"
WALL_ST_CYCLE_EUPHORIA_RSI = 80            # 1h RSI > 80 = extreme overbought
WALL_ST_CYCLE_EUPHORIA_EMA_GAP_PCT = 5.0   # price >5% above EMA50 = parabolic
WALL_ST_CYCLE_EUPHORIA_BB_EXPANSION = 5.0  # BB width >5% = volatility expansion
WALL_ST_CYCLE_EUPHORIA_VOLUME_MULT = 1.5   # 5m volume >1.5× avg = last buyers

# Capitulation (LONG) detection — "My retirement is lost!"
WALL_ST_CYCLE_CAPITULATION_RSI = 20        # 1h RSI < 20 = extreme oversold
WALL_ST_CYCLE_CAPITULATION_EMA_GAP_PCT = 5.0  # price >5% below EMA50 = crashed
WALL_ST_CYCLE_CAPITULATION_VOLUME_MULT = 1.5  # 5m volume >1.5× avg = panic sell
WALL_ST_CYCLE_CAPITULATION_WICK_RATIO = 1.5   # lower wick >1.5× body = buyer rejection

# Euphoria confidence tier thresholds (RSI)
WALL_ST_CYCLE_EUPH_RSI_TIER1 = 90         # RSI > 90 → +conf bonus tier 1
WALL_ST_CYCLE_EUPH_RSI_TIER2 = 85         # RSI > 85 → +conf bonus tier 2
WALL_ST_CYCLE_EUPH_RSI_TIER3 = 80         # RSI > 80 → +conf bonus tier 3
WALL_ST_CYCLE_EUPH_RSI_BONUS1 = 8         # bonus for tier 1
WALL_ST_CYCLE_EUPH_RSI_BONUS2 = 5         # bonus for tier 2
WALL_ST_CYCLE_EUPH_RSI_BONUS3 = 3         # bonus for tier 3

# Euphoria confidence tier thresholds (EMA gap)
WALL_ST_CYCLE_EUPH_EMA_TIER1 = 10.0       # EMA gap > 10% → +conf tier 1
WALL_ST_CYCLE_EUPH_EMA_TIER2 = 7.0        # EMA gap > 7% → +conf tier 2
WALL_ST_CYCLE_EUPH_EMA_TIER3 = 5.0        # EMA gap > 5% → +conf tier 3
WALL_ST_CYCLE_EUPH_EMA_BONUS1 = 8
WALL_ST_CYCLE_EUPH_EMA_BONUS2 = 5
WALL_ST_CYCLE_EUPH_EMA_BONUS3 = 3

# Euphoria confidence tier thresholds (volume)
WALL_ST_CYCLE_EUPH_VOL_MULT2 = 2.0        # vol > 2× threshold → bonus
WALL_ST_CYCLE_EUPH_VOL_MULT3 = 3.0        # vol > 3× threshold → bonus
WALL_ST_CYCLE_EUPH_VOL_BONUS2 = 5
WALL_ST_CYCLE_EUPH_VOL_BONUS3 = 8

# Euphoria confidence tier thresholds (BB width)
WALL_ST_CYCLE_EUPH_BB_TIER1 = 8.0         # BB width > 8% → +conf
WALL_ST_CYCLE_EUPH_BB_TIER2 = 6.0         # BB width > 6% → +conf
WALL_ST_CYCLE_EUPH_BB_BONUS1 = 5
WALL_ST_CYCLE_EUPH_BB_BONUS2 = 3

# Capitulation confidence tier thresholds (RSI)
WALL_ST_CYCLE_CAP_RSI_TIER1 = 10          # RSI < 10 → +conf tier 1
WALL_ST_CYCLE_CAP_RSI_TIER2 = 15          # RSI < 15 → +conf tier 2
WALL_ST_CYCLE_CAP_RSI_TIER3 = 20          # RSI < 20 → +conf tier 3
WALL_ST_CYCLE_CAP_RSI_BONUS1 = 8
WALL_ST_CYCLE_CAP_RSI_BONUS2 = 5
WALL_ST_CYCLE_CAP_RSI_BONUS3 = 3

# Capitulation confidence tier thresholds (EMA gap — crash depth)
WALL_ST_CYCLE_CAP_EMA_TIER1 = 10.0        # crash > 10% below EMA → tier 1
WALL_ST_CYCLE_CAP_EMA_TIER2 = 7.0         # crash > 7% below EMA → tier 2
WALL_ST_CYCLE_CAP_EMA_TIER3 = 5.0         # crash > 5% below EMA → tier 3
WALL_ST_CYCLE_CAP_EMA_BONUS1 = 8
WALL_ST_CYCLE_CAP_EMA_BONUS2 = 5
WALL_ST_CYCLE_CAP_EMA_BONUS3 = 3

# Capitulation confidence tier thresholds (volume)
WALL_ST_CYCLE_CAP_VOL_MULT2 = 2.0         # vol > 2× threshold → bonus
WALL_ST_CYCLE_CAP_VOL_MULT3 = 3.0         # vol > 3× threshold → bonus
WALL_ST_CYCLE_CAP_VOL_BONUS2 = 5
WALL_ST_CYCLE_CAP_VOL_BONUS3 = 8

# Capitulation confidence tier thresholds (wick ratio)
WALL_ST_CYCLE_CAP_WICK_TIER1 = 3.0        # wick > 3× body → strong rejection
WALL_ST_CYCLE_CAP_WICK_TIER2 = 2.0        # wick > 2× body → moderate rejection
WALL_ST_CYCLE_CAP_WICK_BONUS1 = 5
WALL_ST_CYCLE_CAP_WICK_BONUS2 = 3

# Common parameters
WALL_ST_CYCLE_LOOKBACK = 100               # 5m candles to fetch
WALL_ST_CYCLE_AVG_PERIOD = 20              # bars for average volume
WALL_ST_CYCLE_EXTREME_WINDOW = 30          # bars to define price extreme range
WALL_ST_CYCLE_EXTREME_PCT_TOP = 0.90       # price in top 10% = at extreme high
WALL_ST_CYCLE_EXTREME_PCT_BOT = 0.10       # price in bottom 10% = at extreme low
WALL_ST_CYCLE_TREND_SPREAD_MIN = 0.1       # EMA20/50 spread < 0.1% = NEUTRAL

# Confidence
WALL_ST_CYCLE_CONF_BASE = 75               # base confidence
WALL_ST_CYCLE_CONF_FLOOR = 50              # min confidence
WALL_ST_CYCLE_CONF_CAP = 88                # max confidence
WALL_ST_CYCLE_COOLDOWN_HOURS = 1           # per token cooldown

# ── Thesis Validation System (TVS) ───────────────────────────────────────────
# Tracks whether signal thesis was validated (price moved in predicted direction).
# Boosts re-entries after validated thesis, overrides cooldowns when setup improves.
# Spec: plans/thesis-validation-system.md
TVS_ENABLED = True
TVS_MFE_THRESHOLD_VALIDATED = 0.0     # MFE > 0 = thesis validated
TVS_MFE_THRESHOLD_STRONG = 2.0        # MFE > 2% = strongly validated
TVS_BOOST_VALIDATED = 1.15            # +15% score boost when >50% thesis validated
TVS_BOOST_STRONG = 1.25               # +25% score boost when >80% validated + avg MFE > 2%
TVS_PENALTY_INVALIDATED = 0.85        # -15% score penalty when >50% thesis invalidated
TVS_COOLDOWN_OVERRIDE = True          # override loss cooldown when thesis validated + setup improved
TVS_COOLDOWN_OVERRIDE_MAX = 1         # max overrides per token:direction per window
TVS_COOLDOWN_OVERRIDE_WINDOW = 14400  # 4 hours (seconds)
TVS_SETUP_IMPROVEMENT_THRESHOLD = 2   # min improvements needed to override cooldown
TVS_LOOKBACK_TRADES = 5               # last N trades to check thesis history
TVS_MIN_CONFIDENCE_FOR_OVERRIDE = 80  # min signal confidence to allow cooldown override

# ── MTF Regime Trend Signal ───────────────────────────────────────────────────
# Cross-timeframe regime alignment signal.
# Thesis: 4h regime + pullback entry = institutional trend following.
# Spec: plans/mtf-regime-trend-signal-spec.md
MTF_REGIME_TREND_ENABLED = True
MTF_REGIME_TREND_PLUS_ENABLED = False  # KILLED auto_1hr 2026-10-02 15:11 — 4T 0%WR -$0.70 last hour (hard_sl/hard_max_loss). 48h 7T 3W -$0.41. Flip from 3W +$0.29 prior hour.
MTF_REGIME_TREND_MINUS_ENABLED = False  # SIGNAL REPORTER 2026-10-06 — 24h 3T 0%WR -$0.53, 7d 5T 40%WR -$0.42. All regimes already 0.0 in vol gate (CEO 2026-10-06). Flag False matches regime blocks. NEVER_REENABLE.

MTF_REGIME_TREND_SLOPE_THRESHOLD = 0.5    # min 4h slope % for trend confirmation
MTF_REGIME_TREND_PULLBACK_PCT = 0.1       # min 1m pullback % from recent high/low (lowered from 0.2)
MTF_REGIME_TREND_VOLUME_MIN = 0.2         # min volume vs 20-bar average (lowered from 1.0 — market is quiet)
MTF_REGIME_TREND_EMA_PERIOD = 300         # EMA period for macro trend
MTF_REGIME_TREND_ATR_PERIOD = 14          # ATR period for stops/trails
MTF_REGIME_TREND_COOLDOWN_MINUTES = 15    # cooldown between signals per token (lowered from 30)
MTF_REGIME_TREND_MAX_POSITIONS = 2        # max concurrent mtf-regime-trend positions (2026-10-02)

MTF_REGIME_TREND_CONF_BASE = 70           # base confidence
MTF_REGIME_TREND_CONF_CAP = 95            # max confidence
MTF_REGIME_TREND_SLOPE_BONUS_MAX = 20     # max bonus from slope
MTF_REGIME_TREND_PULLBACK_BONUS_MAX = 10  # max bonus from pullback quality

# ── 15m Regime Scanner Thresholds ────────────────────────────────────────────
# 5m candle slope thresholds for regime detection.
# FIX 2026-10-03: lowered from 0.35 to 0.05 — 5m candles rarely exceed 0.35%/candle
# (max observed 0.122%). 0.05% per 5m candle = 0.6%/hour, reachable in trending markets.
REGIME_SCANNER_TREND_THRESHOLD = 0.05   # slope_pct threshold for LONG_BIAS/SHORT_BIAS
REGIME_SCANNER_NEUTRAL_THRESHOLD = 0.02  # slope_pct below this = NEUTRAL
REGIME_SCANNER_R2_TREND = 0.5            # min r2 for confident trend
REGIME_SCANNER_R2_WEAK = 0.4             # min r2 for weak trend signal
MOMENTUM_STATE_TREND_THRESHOLD = 0.05    # abs(slope) above this = 'trending' (aligned with regime scale)

# ── SHORT-REGIME-GATE shadow exemption + FLIP1 bear-override re-shadow ──────────
# CEO consult 2026-11-03 — brief-long-bias-short-market-2026-11-03.md, verdict
# delivered, standing delegation (CEO label = go). ADD-ONLY block: no existing
# value in this file was touched. Sites: scripts/signal_compactor.py (A1 at the
# SHORT-REGIME-GATE kill, A2 at the SHORT-RSI-HARD-FLOOR bear override).
# polarity: ENFORCE=False => log-only shadow; True => restore mult for
# SHORT_BIAS+conf>=60 (bar-gated)
SHORT_REGIME_EXEMPT_SHADOW = True     # A1: log [SHORT-REGIME-EXEMPT-SHADOW] WOULD-PASS when the SHORT-REGIME-GATE kill would be exempt (4h SHORT_BIAS, conf>=min)
SHORT_REGIME_EXEMPT_ENFORCE = False   # A1: False => kill stays active, zero behavior change (BUG-068 polarity); True => skip the kill for those signals
SHORT_REGIME_EXEMPT_MIN_CONF = 60     # A1: shadow/exempt only evaluated at conf >= 60 (gate itself unchanged: conf<75 still required for the kill to apply)
# Pre-registered bar (RECORDED, not enforced by code): 14d shadow-joined n>=15,
# net >= +$0.50, >=2/3 positive days — registry short-regime-exempt-shadow,
# deadline 2026-11-17. Same site carries the A4 tombstone 'short-regime-gate'.
# polarity: ENFORCE=False => log-only shadow; True => honor the BTC-bear flip#1
# override regardless of waiver expiry (bar-gated re-arm; that re-arm needs a NEW
# expiry via the existing waiver mechanism — a later CEO act, not this change)
FLIP1_BEAR_OVERRIDE_SHADOW = True     # A2: log [FLIP1-OVERRIDE-SHADOW] WOULD-ALLOW when bear-structure override conditions hold but flip1_active() is False
FLIP1_BEAR_OVERRIDE_ENFORCE = False   # A2: False => fail-closed block stays, zero behavior change (BUG-068 polarity); True => bear override honored past waiver expiry
# Pre-registered bar (RECORDED, not enforced by code): 14d shadow n>=20,
# net >= +$1.00, leave-one-out positive — registry flip1-bear-override-reshadow,
# deadline 2026-11-17.

# ── Fix-round 2 (CEO consult 20261103T064755Z — T "FIX IT" escalation) ─────────
# ADD-ONLY: no existing value touched here (the ONE value change of this round is
# SHORT_RSI_CEILING 65→75 above, CEO-signed). Shared bear-structure read for all
# three shadows below = get_regime_4h() (PG momentum_cache.regime_4h — the same
# read A1 uses); condition written as in ('SHORT_BIAS','BEAR') for spec
# literalness, but that read only ever returns LONG_BIAS/SHORT_BIAS/NEUTRAL.
# polarity: ENFORCE=False => log-only shadow; True => pass_gate for
# single-type SHORT in bear structure (bar-gated; CONFLUENCE_REQUIRED untouched)
BEAR_SINGLE_SOURCE_SHORT_SHADOW = True   # item 2: log [BEAR-SINGLE-SOURCE-SHADOW] WOULD-PASS at the confluence need-2+ block
BEAR_SINGLE_SOURCE_SHORT_ENFORCE = False # item 2: False => single-type SHORT stays blocked (zero behavior change); True => bypass (NOT shipped — bar first)
# Bar (registry bear-single-source-shadow): enforce flip at 2026-11-10 if
# simulated fills n>=20, WR>=55%, net >= +$1.00.
# polarity: ENFORCE=False => log-only shadow; True => exempt SHORT from the
# vol-gate 0.0 override in bear structure (bar-gated)
VOL_GATE_SHORT_EXEMPT_SHADOW = True      # item 3: log [VOLGATE-SHORT-EXEMPT-SHADOW] WOULD-PASS where vol-gate override=0.0 blocks a SHORT source
VOL_GATE_SHORT_EXEMPT_ENFORCE = False    # item 3: False => vol-gate 0.0 block stays (zero behavior change); True => exempt (NOT shipped — bar first)
# Bar (registry volgate-short-exempt-shadow): 14d n>=100 token-day fwd >= +0.15
# & 2/3 positive days, deadline 2026-11-17. Evidence CONFLICT: fwd +0.265 n=129
# dedup vs realized prior 141T 43.3% -$0.42 — hence shadow only.
# polarity: ENFORCE=False => log-only shadow; True => exempt SHORT from the
# MAXXED (ATR%>=MAXXED_ATR_PCT_THRESH=6.0) block in bear structure (bar-gated) [bug_hunter LOW-1 text fix 2026-11-04]
MAXXED_SHORT_EXEMPT_SHADOW = True        # item 4: log [MAXXED-SHORT-EXEMPT-SHADOW] WOULD-PASS at BOTH MAXXED sites (compactor approval + decider exec)
MAXXED_SHORT_EXEMPT_ENFORCE = False      # item 4: False => MAXXED block stays for both directions (zero behavior change); True => SHORT exempt (NOT shipped — bar first)
# Bar (registry maxxed-short-exempt-shadow): n>=20 token-days, deadline
# 2026-11-17 (data-starved today: 12 tok-days).

# ── DAILY FILL CAP (CEO SHIP 2026-11-04, consult 20261104T172347Z, revert=False) ──
# ADD-ONLY block — no existing value changed; CEO_PROTECTED untouched.
# RULING: "SHIP (a)+(e). REJECT (b),(c),(d)" — (a) global frequency cap is the
#   working capital brake, (e) guardrail explicit-release key ships with it.
#   Standing delegation = CEO label = go (brief-working-brake-2026-11-04.md).
# MECHANISM: decider exec loop (DailyFillCap/Cap D block, immediately after Cap
#   C) runs ONE PG read — live (paper=false) opens in the last 24h and the
#   fee-net of closed fills in the last 24h — and blocks NEW fills only while
#   BOTH n >= DAILY_FILL_CAP_MAX AND 24h fee-net < 0. Fail-open on PG error
#   (WARN + fill proceeds; never raises out of the loop). Stateless skip path:
#   no marker, no state write, no mark_signal_executed (Cap C convention).
# RELEASE IS EMBEDDED: the first fee-net-green 24h makes the AND false, so the
#   cap lifts AUTOMATICALLY — no marker file, therefore no BH-SR-1 conflict
#   (the guardrail rule that auto-cleared the 16:34 size-reduce brake at 16:42
#   cannot touch this; vacation_guardrail.py also now honors an explicit
#   release='first_green_24h' key — verdict item (e)).
# METRIC: fills <= 15/day while the 24h fee-net is red; expected ≈ +$0.40/day
#   (fees $0.19 + avoided gross $0.24 per CEO math, consult 20261104T172347Z).
# SCOPE: automated decider fills only — manual/CEO trades run through the
#   manual-trade-override path and never enter this loop, so they bypass the
#   cap by design (not a hole: the metric is the automated fee bleed).
# REVERT: DAILY_FILL_CAP_ENABLED = False (cap inert, no other behavior).
DAILY_FILL_CAP_ENABLED = True   # master switch — REVERT: False (cap off)
DAILY_FILL_CAP_MAX = 15         # max live opens per rolling 24h while 24h fee-net < 0

# ── FLOW RECOVERY shadows (CEO consult 20261106T035547Z, "FLOW RECOVERY PLAN —
# Today 11-06 / This week"; standing delegation = CEO label = go) ─────────────
# ADD-ONLY block appended at EOF — no existing value in this file was touched and
# CEO_PROTECTED is untouched. Two LOG-ONLY counterfactual shadows: they record what
# WOULD happen if a currently-deny gate were relaxed, so the pre-registered bar can
# be read at the deadline (registry: data/shadow_disposition.json, both deadline
# 2026-11-17). Neither flag can change a decision — the deny/SKIP outcomes and their
# own log lines are byte-identical whether the flag is True or False.
#
# polarity: True = log-only counterfactual ([BTC-CHOP-STANDALONE-SHADOW] lines at
#   signal_compactor.py — BOTH legs of the "standalone bypass denied" flat-deny in
#   run_compaction (SHORT-NEUTRAL + LONG-NEUTRAL); line numbers drift, grep the tag);
#   the DENY
#   itself is unchanged — this measures the flat-tape pincer where altcoins move
#   independently of BTC while single-source (standalone) candidates are denied
#   (~1,684 deny lines/2d with no counterfactual before this).
#   False = stop logging; the flat-deny still applies either way.
BTC_CHOP_STANDALONE_SHADOW = True
#
# polarity: True = log-only counterfactual ([SETUP-RECALL-SHADOW] lines at
#   decider_run.py context_gate's similar_setup_lookup hard block — grep the tag);
#   the SKIP return itself
#   is unchanged — this measures the rule-based setup-WR floor (block fires mostly
#   at n=5-8; MIN_N=5 vs the house bar n>=15 is the question).
#   False = stop logging; the hard block still fires either way.
SETUP_RECALL_SHADOW = True

# ─── BTC hedge-account experiment (spec: plans/2026-11-23_btc-hedge-account-spec.md) ───
# When an ai-trader-pending/ai-trader-auto BTC trade opens for real, open a
# 1:1 opposite hedge leg as its own trades row (signal suffix '-hedge'),
# tracked and stopped independently by the existing exit machinery.
# polarity: 'off' = never; 'shadow' = paper hedge rows only (real main legs
#   untouched, zero money, zero impact on real gating);
#   'live' = real account-2 orders — hedge_leg.py REFUSES this until account-2
#   exit routing is built (fail-closed), do not flip before that work lands.
# CEO 2026-12-04: PAUSED back to 'off' — shadow twin closes were muddying the
# headline dashboard P&L (trades.json aggregates now exclude '-hedge' rows).
# Retried later: keep 'shadow' + the dashboard exclusion is already in place.
HEDGE_MODE = 'off'
HEDGE_SIGNALS = ('ai-trader-pending', 'ai-trader-auto')
HEDGE_COINS = ('BTC',)
HEDGE_SIZE_MULT = 1.0     # 1:1 same notional as the main leg (CEO decision 2026-11-23)

# ─── confirmation-entry deferral SHADOW — ADD-only block 2026-12-21 ───────────
# Registry: data/shadow_disposition.json entry `shadow-confirmation-entry-deferral`
#   (brain_auditor #389, due 2026-12-22). CEO cite: 20261221T014344Z Q2
#   (circuit-breaker targeted package — the never-peak class, MFE<0.25 entries that
#   never went favorable, is the ONE untested lever on the 7d never-armed bleed).
# Spec (entry desc): for each signal, record whether price reached +0.25% (LONG) /
#   -0.25% (SHORT) vs signal price within 15m; confirmed = hypothetical entry at
#   trigger, unconfirmed = skip (never-peak).
# polarity: True = log-only counterfactual — signals/conf_deferral.py emits
#   `[CONF-DEFERRAL] {token} {dir} WOULD-DEFER — <no ±0.25% touch within 15m>,
#   never-peak class` once per signal after its 15m window closes. ZERO deny, zero
#   behavior change (double-guarded: registry `enabled` gate + in-run flag check
#   before any DB read; every failure path fails open). ENFORCE = False: no deny
#   path exists in the code and none may be written until the pre-registered 4-bar
#   read passes at the 2026-12-22 fresh-window read (arm delta >= +15pp /
#   net-of-fee delta >= +$1.00 over n>=50 / split-half same sign / winner-skip
#   <= 20%) AND the CEO gives GO. False = producer never runs, log disappears;
#   nothing else changes. Revert = delete this flag (registry lookup defaults
#   False, so the entry silently disables).
CONF_DEFERRAL_SHADOW = True

# ─── TURTLE BREAKOUT (independent system) — ADDED 2026-12-21 ────────────────
# CEO directive 2026-12-21: independent system like ai-trader-auto, SOL only,
# LIVE, position mode — "shouldn't skip any sessions, crypto doesn't sleep"
# (day-trading schedule from the Pine source DROPPED: no 16:30 close, no
# weekend flat, every 17:00-NY session updates the bands).
# Source: TradingView "Turtle Breakout - Revelio" (Pine v6) — spec at
# brain/2026-12-21_turtle-breakout-strategy-spec.md (rev.2, audited).
# Backtest (scripts/backtest_turtle.py, SOL 2020-08->2026-12, 1h bars, net of
# 0.19% RT cost): 47 trades, 44.7% WR, payoff 5.41, expectancy +19.7%/trade
# (+$2.21 @ $11.20), maxDD $6.18. Sweep (N/M) all positive — defaults kept.
# Execution: scripts/turtle_trader.py via hermes-turtle.timer (1 min).
TURTLE_ENABLED = True            # master switch for the turtle loop itself
TURTLE_TOKEN = 'SOL'
TURTLE_SIGNAL = 'turtle-sol'     # in manual_exit_manager.MANAGED_TAGS ('turtle-')
TURTLE_SIZE_USDT = 11.20         # house auto size (ai-trader-auto standard)
TURTLE_LEVERAGE = 1              # unleveraged — the 2xATR daily stop is the risk
TURTLE_N = 20                    # entry: highest high of last N sessions
TURTLE_M = 10                    # exit line: lowest low of last M sessions
TURTLE_ATR_LEN = 20              # Wilder ATR, daily (session) TR
TURTLE_ATR_MULT = 2.0            # fixed stop = 2 ATR below max(entryLevel, fill)
TURTLE_TARGET_ATR_MULT = 10.0    # giant-candle BACKSTOP only — structure_governed
                                 # gates AT-target for managed+structure trades
                                 # (position_manager:670), so this never fires
                                 # in normal operation; it exists because
                                 # validate_levels demands an explicit target.
TURTLE_CONFIDENCE = 60           # house default for auto entries
# TURTLE SHORT twin (CEO 2026-12-21: "make sure the short version is running
# too"). Mirror Donchian breakdown: entry below 20d low, stop 2xATR above
# fill, exit at min(stop, 10d high). Backtest (same 6y/1h/cost basis):
# 46 trades, 37.0% WR, payoff 1.69, expectancy -0.048%/trade (breakeven,
# maxDD $14.52) — works in bears (2022 +$12.30), bleeds in bulls (2021
# -$14.41); sweep straddles zero (no param clearly positive). LIVE per CEO
# directive anyway — both-directions coverage is doctrine; report honestly.
TURTLE_SIGNAL_SHORT = 'turtle-sol-short'
