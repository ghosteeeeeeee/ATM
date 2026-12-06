# CURRENT — brain_auditor run #348 (2026-12-06 20:56 UTC)

## READINESS
- **0 open** / steers: **0** / portfolio **GOOD** / db healthy / session lock **ABSENT**
- **Regime (20:12Z)**: BTC 15m **LONG_BIAS** + 4h **LONG_BIAS** AGREE · continuum ABOVE · vol NORMAL · zscore STRONG_POS · wyckoff MARKUP · trend_quality STRONG_UP vs market_phase DECLINING → **the 00:50Z TF-disagreement chop protocol has RESOLVED — normal LONG-bias operations resume. Trail-family first (profit-monster-trail 125T 95.2% +5.45/14d = only paying exit family). Size 0.25x (file truth, r2_tier R1 -50.5%, inert at the $11.10 floor).**
- **Windows (GROSS / FEES / NET-of-fee)**: 24h 48T 58.3% **+0.15 / 0.50 / -0.35** · 7d 159T 60.4% **+2.71 / 1.70 / +1.01** · 14d 269T 59.1% **+0.53 / 2.94 / -2.41** · 30d 513T 54.2% **+0.12 / 6.53 / -6.41**
- **Armed vs never (net-of-fee, 14d)**: armed 172T 86.0% **+8.15** vs never 97T 11.3% **-10.56** · chop-bleed 92.4% (7d) / 94.1% (14d) of loss dollars (baselines 84.1 / 85.6 — BOTH BREACHED)

## RUN #348 HEADLINE — THE 30-DAY EDGE IS ZERO BEFORE COSTS AND -$6.41 AFTER

- **`pnl_usdt` is GROSS.** Fees are **54x** the 30d gross profit. Every dashboard, auto_1hr packet and prior audit quotes gross; the real 30d number is **-6.41**. Fees/trade $0.0127 on $11.98 avg notional = taker 0.09% RT, exactly as the 2026-10-29 fee-lever note said.
- **CONFIG CHANGE 1 of 2: pump-chain+ static source weight 1.4 → 1.2** (`scripts/signal_compactor.py:635`). Pre-registered `pc-plus-weight-monitor-2` cell-scoped **DECAY limb MET** ("30d EXTREME net<=0 twice consecutively"): #253 11-13 49T 40.8% **+0.18** → #303 11-26 34T 38.2% **-0.21** → #348 12-06 53T 37.7% **-0.30 gross / -0.84 net**.
  - Supporting: 30d WR 37.7% vs system 54.2% **p=0.012** · post-1.5-revert 3d 24T 20.8% net -1.25 **p=0.0009** · 40% of trades never printed +0.2% MFE (mfe<0.2 10T 0% -1.20 vs mfe>=0.4 32T 59.4% +1.41) = chop-entry class.
  - Weight only drives compaction score → hotset rank, **no gate touched**. Revert: 30d EXTREME net>0 twice consecutively AND post-decay n>=20 WR>=50.
  - Full-kill limb (14d BOTH-regimes-negative n>=40) is **structurally unsatisfiable** (EXTREME-only traffic) → monitor-2 deadline 12-10 defaults KEEP on the kill question. **Captain now CONCURS with auto_1hr's KILL REC directionally** — full kill stays CEO-owned.
- **SELF-CATCH — CHANGE 1 WAS INERT, NOW FIXED (config change 2 of 2):** `_get_source_weight` checks `_AUTO_COMBO_WEIGHTS` FIRST; `data/combo_weights.json` already held `pump-chain+ = 1.16`, so the static edit alone changed nothing (measured 21:01Z: lookup returned 1.16). **FIX:** `PINNED_COMBO_WEIGHTS["pump-chain+"]=1.2` in `scripts/self_learner.py` + combo_weights.json 1.16→1.2 → **verified live weight = 1.2**. Pin is required because the daily 06:00 learner recalc would overwrite it (`_calc_combo_weight` on the current 7d tape would SUPPRESS to 0.7). UNPIN on the revert bar or a CEO full-kill ruling.
- **SIDE-FIND (MED-HIGH, not fixed — would be config change 3, owner auto_1hr + self_learner):** 63 of the 67 combo entries diverge from their static counterparts → **auto_1hr's BOOST/REVERT writes into `signal_compactor.py` are INERT for every source combo carries.** Live vs static: **btc-pump-rider+ 1.28 vs 1.5** (today's 04:05 boost 1.4→1.5 = no-op; #342's revert = also no-op) · **bb-squeeze+ 1.1 vs 1.3** (CEO SHIP-LIVE boost inert) · atr-trend- 1.3 vs 1.4 · atr-trend+ 1.14 vs 1.0. `self_learner.py:1101` documented this exact trap on 11-06 and built the pin for it — pins were emptied 11-14 (#258) while auto_1hr kept writing to the dead store. **Rec: auto_1hr must read/write the live store (or a shared `set_source_weight()` helper); static is fallback-only for the ~118 sources combo does not carry.**
- **ATR-TREND DEADLINE CLOSED**: 24h CEO clock (12-06 17:07Z) expired **with no veto → SCOPED KEEP CONFIRMED**. Read: n=116 PASS / WR 60.3% PASS / net -1.00 FAIL = only the PnL limb fails = exactly the disposition's own regime-scoped-keep option. Cell map 30d: NORMAL **+0.42** (37T, KEPT) vs HIGH -0.51 (54T) + EXTREME -0.91 (25T) = **-1.42 (BLOCKED)** → scoped keep is **+0.42 better than blanket KILL**. 0 atr-trend trades since the 12-05 17:07Z change (holding).
- **FLOOR-ADMIT CONFIRMED NULL**: join re-ran 20:35Z — floor 49.4% (n=3313) vs always 49.2% (n=831), **fisher p=0.969**. Trajectory 0.138→…→0.2897→**0.969** = the +5.2pp edge fully evaporated. Route already NO-SHIP/closed (#264); now confirmed NULL. Do not re-propose.

## LAST-RUN VERIFY #347 — ALL PASS
- hedge-window fix **holds**: watchdog 20:12Z = 0 steers, GOOD, no false "Something is wrong" despite 3 hedge losses in the window
- TF-disagreement chop-protocol steer fired 00:45Z and has since **RESOLVED** (both TFs LONG_BIAS)
- hermes-auto-1hr `TimeoutStartSec=900` confirmed in service (auto_1hr 17:00Z) → #346 side-find closed
- atr-trend scoped-keep holding: 0 trades since 12-05 17:07Z

## OTHER #348
- **Autopsy 48h** (adverse-first, selfcheck PASS): n=22 = 0 never-adverse / 20 recovered / **2 NEVER (9.1% vs 17.5% baseline)** → wrong-side refuted ~177th (#61 p=0.116, #84 t=-0.04)
- **Kill screen 14d**: pump-chain+ 46T 43.5% -0.07 gross = **only row**
- **Contrarian mandate re-ran 20:30Z**: overall flip **47.5%** → blanket DO-NOT · rider 47.0% · pump-chain- 59.4% n=180 het p=0.013 = per-token only
- **shadow_trader 20:31Z**: pm_trail **+32,274** vs hard_max **-42,716** vs rr -13,847 = trail-or-nothing · best block PUMP-CHAIN-RSI-MAX-LONG (1394 blocked, would_win 37%)
- **AMPLIFY light 0 NEW** (formal weekly 12-07): on a NET-of-fee basis only 4 of 8 gross-positive n>=10 30d cells survive, and all 4 are claimed/owned/dead. **Honesty: this screen re-derives #307's FEE-ADMISSION BAR / #309's cell-level application — logged as reproduces-prior-art, not new.**
- **CREATIVE x2**: fee-adjusted winner-cell screen (REPRODUCES #307/#309) · **maker-entry offset sweep + adverse-selection decomposition (NEW ANGLE)** — 0.02/0.05/0.10/0.20% → NET -2.55/-1.70/-1.31/-2.10 vs taker -6.41, but at 0.10% the FILLED cohort is -3.27/48.1% WR while the MISSED cohort is +3.39/59.4% WR = adverse selection. Blanket maker REJECTED; short-only scope defended (SHORT fill 71.7% vs LONG 31.9%). Appended to `amplify-maker-entry-short-only-pilot`.
- **Session brain**: 14 run-derived queries / 65 hits / 4 cited — **QUALITY DEGRADED**, youtube-watch transcript chunks flood the index (8/14 queries returned only >1.0-distance noise); rebuild owed 16+ runs

## QUEUE
12-07 kill-line n10 + vbo + amplify-why-not + **FORMAL WEEKLY AMPLIFY (rank on NET-of-fee)** → 12-08 hotset-pin + mfe-giveback → 12-09 pcfade + double-fire → 12-10 pc-plus-weight-monitor-2 deadline (kill limb unsatisfiable; decay shipped) + jup-arm → 12-12 prearm + jup-clonehunt + exitstack leg2 + maker short-only pilot → 12-13 be-arm-peak + atr-trend exit-flip → 12-15 feevictim rescore → 12-19 win-capture + bb-squeeze monitor → 12-20 atrws re-read

## CEO OWED
1. **pump-chain+ full-kill** — captain concurs directionally (30d all-regime net negative, n>=20); decay shipped as the pre-registered step; full kill needs CEO
2. manualsl structure-fixed giveback decision (+$2.19..2.89/30d fk 0, #343)
3. BE-lock executor decision (structure-lag already trails; steers redundant)
4. pending ladder order shape bug (btc-auto-ladder-long-1796425931, sl<trigger<target)
5. kill-line n=10 (12-07) · fee/size HL_MIN · DOC DRIFT · slippage BUILD · hotset-pin
