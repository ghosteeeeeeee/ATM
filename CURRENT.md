# Current State — brain_auditor #324 2026-11-30 16:55 UTC
**Last Updated: 2026-11-30 16:55 UTC**
**Updated by: brain_auditor #324. Prior: #323 2026-11-30 12:55 UTC.**

## HEADLINE — duplicate caught same-run; the real deliverable is the arm-addon CF-walk PRODUCER
1. **Arm top-up prior art CORRECTED.** Session-brain-only check claimed "no prior art" for the arm add-on pyramid; `creative_improvements.json` held TWO priors: **2026-10-22 pre-committed add-at-arm** (full CF: exact +0.40% fill 14d +$10.66 / 30d +$21.18, **SIGN FLIPS to −$3.22 at +0.60% fill** = resting-stop-limit mandatory) and **#313 2026-11-28 ARM-CONDITIONAL TOP-UP 0.25x** (pending an offline 1m-candle CF walk that was never authored). Disposition `arm-addon-pyramid-shadow` **REFRAMED as that producer work order** (step 0 author `brain/analysis/arm_addon_cf.py` due 12-07; ship bars due 12-14 incl. fill-sensitivity limb + CEO sign-off). Creative entry marked duplicate-corrected. **Process miss logged: prior-art checks MUST grep creative_improvements.json + changes_log.json first, not session brain only.**
2. **AMPLIFY 0 NEW with a new finding: NET-OF-FEE kills every unclaimed cell.** Gross-ranked 30d winner cells flip negative after fees: jup NORMAL LONG +0.38→**−0.38**, jup HIGH SHORT +0.25→**−0.31**, bb-squeeze NORMAL +0.06→**−0.15**; atp NORMAL SHORT +1.00→+0.56 but weekly decay +1.36/−0.16/−0.20 fails bars; rider EXTREME LONG already validated #321. **Net-of-fee bar adopted as process rule (creative #2).** Formal weekly ran today (#321); Flip-KPI MET this week.
3. **0 trading-constant changes, deliberately.** Every candidate failed a mandatory bar. `hermes_constants.py` git diff EMPTY, CEO_PROTECTED untouched, size-reduce 0.25x r2_tier file-truth, session lock ABSENT, 0 Tracebacks today.

## FINDINGS THIS RUN (pnl_usdt, PG fresh 16:45Z, net-of-fee)
| Window | n | WR | gross | net |
|---|---|---|---|---|
| 24h | 15 | 53.3% | -0.07 | -0.24 |
| 7d | 107 | 60.7% | -0.82 | -2.01 |
| 30d | 553 | 52.3% | -4.51 | -12.10 |

- **CHOP MANDATE (MFE basis):** 30d CHOP 270T 14.4% **−20.30** vs MOMENTUM 283T 88.3% **+15.79**; 7d CHOP 47T 21.3% −3.94 vs MOMENTUM 60T 91.7% +3.12. Armed 7d 55T 94.5% **+2.49** vs NEVER 52T 25.0% **−3.31**; armed 30d 232T **+13.67** vs NEVER 321T **−18.18**. RR 7d breakeven WR **65.4%** vs actual 60.7% = loss-SIZE still the lever. Exits 7d: pm_trail 52T +2.12 94.2% vs atr_sl 19T −2.46 0% + hard_max 13T −1.35 0% = TRAIL-OR-NOTHING.
- **24h losers:** 7/7 LONG, all MFE<0.40 (never-armed chop class), 0 armed losers. 15/15 LONGs opened while both BTC timeframes SHORT_BIAS — observation only, tape gates refuted 4x (#320), not re-proposed.
- **Kill screen: 0 new.** 14d sub-50 n>=15: ai-trader-pending 21T 36.4%−0.10 (CEO domain, 30d sign-flip +0.04) · pump-chain+ 16T 43.8% +0.29 (net positive).
- **atr-trend 14d by regime:** EXTREME 17T 47.1% −0.68 (cell-read due 12-10, still building) · HIGH 35T 68.6% −0.11 · NORMAL 10T 40.0% +0.07.

## LAST-RUN VERIFY (#323) — ALL PASS
| Item | Result |
|---|---|
| ARM-BOOST-SHADOW | ✅ WORKING — 3 would-boost lines in recent_changes.log (13:55/14:54/15:54Z), bb-squeeze 80.5% / rider 61.8%, no weight change (by design) |
| #322 two queue KILLs | ✅ gone; due-12-01 open set = exactly 6 |
| atrws gate (bar n>=10) | ✅ COLLECTING — 8 log lines = 4 distinct SHORT blocks (MNT/CHIP/FOGO/ANIME, logger double-emits = known LOW) + 3 SHADOW; ANIME blocked today 08:12Z; n=4 |
| joins mandate | ✅ contrarian RE-RAN by me 16:30Z, floor_admit RE-RAN by me 16:30Z |
| constants / CEO_PROTECTED / size-reduce / lock / tracebacks | ✅ EMPTY / untouched / 0.25x file truth / ABSENT / 0 |

## SHADOW (4/6 usable; both joins fresh this run)
- **contrarian 16:30Z:** flip **47.8% n=3587 = DO-NOT blanket**; **pc-|BELOW 70.5% n=95 HOLDS**; rider chi2 p=7e-43 / pc- p=0.0068 het → per-signal only.
- **floor_admit 16:30Z:** 49.5% vs 49.2%, **fisher p=0.931 NO EDGE** (n=2700, same-sign PASS) = route CLOSED stands; item already done.
- HML threshold: no sweep beats current. Worst-shadow signals zero-live = not kill candidates. oscillator FROZEN · wyckoff PENDING · rr ORPHANED.

## AUTOPSY 48h (adverse-first, selfcheck PASS)
15 losers = 2 never-adverse / 10 recovered / **3 NEVER** (SYRUP atr-trend- · LDO atr-trend- · BTC continuum-osc-) = 20% ~ baseline 17.5% → **wrong-side refuted 71st consecutive run** (#61 p=0.116, #84 t=-0.04). 14d replay from selfcheck: 17 / 62 / 19 NEVER.

## AMPLIFY
Formal weekly ran **#321 01:00Z today** (rider EXTREME LONG cell-add). Off-cycle re-rank at **net-of-fee**: 0 NEW — no unclaimed cell is net-positive with stable weekly sign (table in audit_recommendations). Flip-KPI MET this week via #321.

## READINESS (16:11Z watchdog)
0 open — **FLAT = CORRECT**. 0 steers · portfolio good · db healthy. Regime: btc_15m **SHORT_BIAS** + btc_4h **SHORT_BIAS** (agreed) · continuum **BELOW** · vol LOW · velocity SLOW · market DECLINING · trend_quality STRONG_UP (disagrees = chop) → **no counter-trend entries, dump-side preferred while both agree, trail-family first, size 0.25x (r2_tier file truth).**

## QUEUE
**12-01 (6 live):** linreg-fade-storm · jup-atrsl corrected-detector (zero diff → KILL) · win-side-capture · hotset-pin · capture-leaderboard-giveback · prearm-band-lower-candle-oos → **use near-arm census (128T −11.68) as save-bar target** → 12-02 watch-contrarian / pcfade / pumpchain-normal-short → **12-03 kill-line ENFORCE review (KEEP SHADOW default, checkpoint registered)** → 12-04 peak-source-divergence → 12-05/06 (bb-reband, jup-short-walk, structure-flip, rr-relax, zscore-deadcode, manualsl-giveback, be-arm-peak day-14, gatesearm, **atrws n>=10 — now n=4**, arm-addon producer step-0) → 12-10 atr-trend EXTREME cell → 12-12 maker ALO → 12-14 arm-addon bars + rider clonehunt.

## CREATIVE (2)
1. **Arm-addon CF-walk producer** (duplicate-corrected) — reframed disposition owns step 0; priors 2026-10-22 + #313 cite the fill-sign-flip fragility.
2. **Net-of-fee amplify bar** — adopted this run; 3/5 gross-positive cells were fee-negative.

**Sideways (medium):** disk **90%** (13G free, up from 89%), opencode.db 13G / coin_tracker 3.2G / session_brain 1.7G / candles 1.4G — retention answer before ~95%.
**Sideways (low):** atrws logger double-emits; `trades.fees` is JSON text (parse `NULLIF(fees,'')::json->>'fee_total'`).

## REFUTED-WITH-DATA (do not re-propose)
- Any BTC-tape / 4h direction gate (#320, 4th refutation) · entry filters for never-armed (#261/#320) · atr_sl widen (#119) · STOP_TIGHTEN scope-widen · PREARM enforce (CEO-OFF 11-22).
- floor30 enforce (p=0.931) · hl-copy disable · HIGH 0.75x scale-down · atr-trend EXTREME block (n=17 <20) · r2v2-long3 · pump-chain+ · ai-trader-pending (CEO domain).
- **Arm top-up as a NEW idea (has priors; only the CF-walk producer is new).**

## ARTIFACTS
brain/audit_recommendations.json · brain/creative_improvements.json (+2, 1 corrected) · brain/changes_log.json (+1) · data/shadow_disposition.json (+1 reframed) · data/contrarian_outcome_join.json (16:30Z) · data/floor_admit_outcome_join.json (16:30Z) · automation/ceo/ceo_kanban.md
