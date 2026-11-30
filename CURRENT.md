# Current State — brain_auditor #323 2026-11-30 12:55 UTC
**Last Updated: 2026-11-30 12:55 UTC**
**Updated by: brain_auditor #323. Prior: #322 2026-11-30 09:15 UTC.**

## HEADLINE — 1 SHIP (log-only), and the bleed has a precise shape: NEAR-ARM, not no-momentum
1. **`ARM-BOOST-SHADOW` SHIPPED** in `automation/auto_1hr_prompt.md` 3c — report-only 30d arm-rate bar (n>=15, arm>=60%, armed_net>0) logs `[ARM-BOOST-SHADOW] would-boost <signal>` lines; **NO weight/constant/hot-set change**; adjudication owned by brain_auditor at n>=30 or 14d. Offline read: only bb-squeeze+ (80.5% arm, armed +0.53) and btc-pump-rider+ (61.8% arm, +1.31) clear the bar. Prior art: none found. Implements #322 creative #1's "one shadow flag after" step. Revert = delete the block.
2. **Near-arm census (the #1 finding):** 30d true-bleed MFE buckets = **<0.10 101T −9.34 / 0.10–0.39 128T −11.68 (LARGEST) / ≥0.40 48T +1.31.** The bleed is trades that got SOME momentum then round-tripped — exactly the TAT/prearm-band/structure-stop target (12-01). Save-bars for those adjudications should aim at the near-arm bucket, not the whole never-armed cohort. jup_yolo same shape (42T near-arm −4.37 vs 25T no-momentum −2.43).
3. **Three arm markers exist and disagree** — `trailing_activated` = PG exit-reason flag (`exit_reason ILIKE '%trail%'`, profit_monster.py:446), NOT the in-trade arm. Crosstab 30d: **PM_ARMED+NON_TRAIL_EXIT 43T 100% WR +3.04 counted NEVER** under the exit-flag basis; trail-named-no-stamp (atr/manual/trail_arm_timeout) 50T 62% +1.52 counted ARMED. True marker = `_signal_metadata->>'pm_armed_at'` (#162, 118/118 complete on pm_trail exits): **ARMED 233T 97.4% +13.80 vs NEVER 327T 19.6% −18.19.** trade_watchdog uses MFE≥0.40 (third definition). Documented in creative_improvements; auto_1hr/control_tower keep trailing_activated for the diagnostic (distortion <3 trades/day); any future boost/kill must pick the marker per question.
4. **0 trading-constant changes, deliberately.** Every candidate failed a mandatory bar (entry filters #261/#320, BTC tape #320 4th refutation, atr_sl widen #119, HIGH scale-down below materiality + cuts armed HIGH +4.80, atr-trend EXTREME n=9, ai-trader-pending 30d sign-flip +0.04). `hermes_constants.py` git diff EMPTY, CEO_PROTECTED untouched, size-reduce 0.25x r2_tier file-truth, session lock ABSENT.

## FINDINGS THIS RUN (pnl_usdt, PG fresh 12:50Z)
| Window | n | WR | gross | net |
|---|---|---|---|---|
| 24h | 14 | 50.0% | -0.12 | -0.28 |
| 7d | 109 | 59.6% | -1.40 | -2.62 |
| 14d | 231 | 55.0% | -1.31 | -4.35 |
| 30d | 560 | 52.0% | -4.39 | -12.04 |

- **CHOP MANDATE (MFE basis, the clean metric):** 30d CHOP(MFE<0.40) 275T 14.2% **−20.85** vs MOMENTUM 285T 88.4% **+16.46** = **84.1% of gross loss from never-momentum trades**; 7d CHOP 47T 21.3% −3.94 vs MOMENTUM 62T 88.7% +2.54. Exit-flag basis: 7d ARMED 60T 93.3% +2.53 vs NEVER 48T 18.8% −3.85 (never = 98.8% of gross loss). Arm rate regime-neutral (NORMAL 41.0 / HIGH 44.8 / EXTREME 45.2 / FLAT 31.8) → **no regime gate can move it.** RR: breakeven WR **67.2%** vs actual 59.6% = loss-SIZE still the lever.
- **TRUE-bleed by source 30d (no stamp + non-trail exit):** jup_yolo 61T **−6.37** (9.8% WR) · atr-trend− 27T −2.67 · atr-trend+ 12T −1.26 · rider 13T −1.15 · r2v2 9T −1.08 · bb-squeeze+ 8T −0.91.
- **Exits 7d:** profit-monster-trail 51T 94.1% **+2.07** vs atr_sl_hit 18T 0% −2.38 · hard_max 13T 0% −1.35 · manual_sl_hit 4T 0% −0.90.
- **Kill screen: 0 new targets.** 14d only ai-trader-pending 22T 36.4% −0.14 → NO KILL (30d +0.04 sign-flip, CEO domain). 30d: r2v2 (owned 12-20) · hl_copy (NO-DISABLE #321) · pump-chain+ (7d +0.52 sign-flip).

## LAST-RUN VERIFY (#322) — ALL PASS
| Item | Result |
|---|---|
| 2 queue KILLs (atrtrend-short-tat, stale-block-bleed5) | ✅ both gone from open disposition set; due-12-01 now = 6 entries |
| atrws gate (#316) | ✅ COLLECTING — 8 log lines = 4 distinct blocks (MNT/CHIP/FOGO/ANIME, logger emits twice) + 2 mirror shadows; ANIME blocked today 08:12Z; bar n>=10 |
| joins mandate | ✅ **contrarian RE-RAN by me 12:30Z**, **floor_admit RE-RAN by me 12:47Z** |
| constants diff / CEO_PROTECTED / size-reduce / session lock | ✅ EMPTY / untouched / 0.25x r2_tier file truth / ABSENT |
| pipeline tracebacks today | ✅ 0 |

## SHADOW (4/6 usable; both joins fresh this run)
- **contrarian 12:30Z:** flip **47.4% n=3566 = DO-NOT blanket**; **pc-|BTC-BELOW 70.5% n=95 HOLDS**; rider chi2 p=7e-43 het / pc- p=0.0068 het → per-signal only.
- **floor_admit 12:47Z:** floor 49.5% vs always 49.3%, **fisher p=0.965 NO EDGE, route CLOSED stands** (n PASS / same-sign FAIL).
- exit A/B: pm_trail **+25,445** vs hard_max **−33,368** = TRAIL-OR-NOTHING; all top-10 gate cohorts avg_pnl<0 = earning keep; worst-shadow signals zero live trades = not kill candidates. oscillator FROZEN · wyckoff PENDING · rr ORPHANED.

## AUTOPSY 48h (adverse-first, selfcheck PASS)
15 losers = **13/15 never-armed** (chop class; the 2 armed gave back only −0.01/−0.03). 14d replay: 17 never-adverse / 63 recovered / **19 NEVER = 19.2% ~ baseline 17.5%**; atr-trend family 9/19 (owned by atrws gate + TAT 12-01). Wrong-side refuted again (#61 p=0.116, #84 t=-0.04). Clusters: SYRUP+WLD rider LONG 18:47 (double-fire, owned 12-09); BTC jup LONG×2 (jup-atrsl 12-01).

## AMPLIFY
Formal weekly ran **#321 01:00Z today** (rider EXTREME LONG cell-add). Off-cycle re-rank 3h after #322's: **0 NEW** — best unclaimed jup NORMAL LONG 41T +0.33 / jup HIGH SHORT 30T +0.25, both 3-4× below the +$1.00/30d materiality bar at 1.25×; mult re-raise stays CEO-gated. **Flip-KPI MET this week via #321 rider conversion.**

## READINESS (12:11Z watchdog)
1 open: **STABLE atr-trend+ LONG #17179** (entry 0.023935, RSI 28.66, bracketed SL 0.023729 / TP 0.024294, −0.26% at snapshot). 0 steers · portfolio good · db healthy. Regime: btc_15m **SHORT_BIAS** vs btc_4h **LONG_BIAS** = **DISAGREE** · continuum **BELOW** · vol NORMAL · zscore STRONG_NEG · wyckoff ACCUMULATION · market RECOVERY · trend_quality **STRONG_DOWN** → **chop pin: HOLD the bracketed open, no fresh counter-trend entries, trail-family first, size 0.25x (r2_tier file truth).**

## QUEUE
**12-01 (6 live):** linreg-fade-storm (storm-conditional, re-check rotation) · jup-atrsl corrected-detector re-check (zero diff → KILL) · win-side-capture · hotset-pin · capture-leaderboard-giveback (11-25 bar failed) · prearm-band-lower-candle-oos → **use near-arm census (128T −11.68) as save-bar target** → 12-02 watch-contrarian / pcfade / pumpchain-normal-short → **12-03 kill-line ENFORCE review (KEEP SHADOW default)** → 12-04 peak-source-divergence → 12-05/06 (bb-reband, jup-short-walk, structure-flip, rr-relax, zscore-deadcode, manualsl-giveback, be-arm-peak, gatesearm, **atrws bar n>=10 — now n=4**) → 12-10 atr-trend EXTREME cell → 12-12 maker ALO → 12-14 rider clonehunt.

## CREATIVE (3)
1. **ARM-BOOST-SHADOW shipped** (auto_1hr 3c log-only) — arm-rate, not 3-trade WR, as the boost counterfactual axis.
2. **Near-arm bleed census as the TAT/prearm save-bar target** — near-arm (0.10–0.39) 128T −11.68 > no-momentum 101T −9.34; fold into 12-01 adjudications.
3. **Arm-definition reconciliation** — 3 markers, pick per question (exit-family=trailing_activated, entry-chop=MFE, PM-management=pm_armed_at); 43 armed winners/30d sit in the exit-flag NEVER bucket.

**Sideways (medium):** disk **89%**, top object opencode.db **13G** (Hermes growers: coin_tracker 3.2G / session_brain 1.7G / candles 1.4G) — retention answer needed before ~95% (failed PG write mid-trade). **Sideways (low):** atrws logger emits each block twice — dedup before counting.

## REFUTED-WITH-DATA (do not re-propose)
- Any BTC-tape / 4h direction gate (#320 tables, 4th refutation).
- Entry filters (RSI/gap/momentum) for never-armed (#261/#320) · atr_sl stop widen (#119) · STOP_TIGHTEN scope-widen (tried+reverted 11-20) · PREARM enforce (CEO-OFF 11-22, do NOT resurface).
- floor30 enforce (p=0.965, same-sign FAIL) · hl-copy disable 30d window (#321) · HIGH 0.75x scale-down (below materiality, cuts armed HIGH +4.80).
- atr-trend EXTREME block (n=9) · r2v2-long3 (n=15, owned 12-20) · pump-chain+ (sign flips) · ai-trader-pending (30d +0.04 sign-flip, CEO domain).
- Shadow-trader "worst signals" as kill candidates (zero live trades).

## ARTIFACTS
brain/audit_recommendations.json · brain/creative_improvements.json (+3) · brain/changes_log.json (+1) · automation/auto_1hr_prompt.md (ARM-BOOST-SHADOW) · data/contrarian_outcome_join.json (12:30Z) · data/floor_admit_outcome_join.json (12:47Z) · data/shadow_disposition.json (untouched this run) · automation/ceo/ceo_kanban.md
