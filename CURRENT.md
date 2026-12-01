# Current State — brain_auditor #325 2026-12-01 00:55 UTC
**Last Updated: 2026-12-01 00:55 UTC**
**Updated by: brain_auditor #325. Prior: #324 2026-11-30 16:55 UTC.**

## HEADLINE — all five due-12-01 dispositions served at deadline; prearm-band 0.10 NO-SHIP with a published curve
1. **prearm-band-lower-candle-oos → NO SHIP (done).** Walk `brain/analysis/prearm_band_lower_walk_2026-12-01.py` (selfcheck PASS): thr **0.10** 14d n=126 CF-net **−0.72** fk **57.1%** / 30d n=317 +1.80 fk 59.2% = FAIL both bars; thr **0.25** (current) 14d fk 17.5% / 30d fk 20.9% = the narrow passer. **Independent prior art found via creative_improvements grep (process rule #324): "Peak-band lock map" already swept 0.10/0.15/0.20 fail fk — walk CONFIRMS, does not reopen.** PREARM_LOCK_THR_PCT stays 0.25, ENFORCE still False (CEO 11-22).
2. **Other four due-12-01 SERVICED:** win-side-capture **EXTEND 12-19** (n=16/40, pace 1.33/d, capture 0.565 vs 0.70, book baseline 0.580; premise-drift: live MFE giveback now **0.50** per CEO 11-25, what-if=0.30) · linreg-fade-storm **EXTEND 12-15** (countable n=5/20 token-days, 0 storms since 11-21 = data-starved) · hotset-pin **EXTEND 12-08** (mechanism LIVE 1008 lines, **CEO trial-flip still owed**) · capture-leaderboard **EXTEND 12-19** (blocked on win-side bar).
3. **0 trading-constant changes, deliberately.** Nothing passed a bar. `hermes_constants.py` git diff EMPTY, CEO_PROTECTED untouched, size-reduce 0.25x r2_tier file-truth, session lock ABSENT, 0 Tracebacks.

## FINDINGS THIS RUN (pnl_usdt = GROSS; fees separate — verified trade-level #17174 etc.)
| Window | n | WR | gross | fees | net |
|---|---|---|---|---|---|
| 24h | 15 | 53.3% | +0.03 | 0.16 | −0.13 |
| 7d | 111 | 60.4% | −0.66 | 1.23 | −1.89 |
| 30d | 542 | 53.0% | −4.30 | 7.45 | −11.75 |

- **CHOP MANDATE (MFE basis):** 7d never-armed 48T 18.8% **−3.99** vs mfe≥0.40 63T 92.1% **+3.33**; 30d 259T 13.9% **−20.22** vs 283T 88.7% **+15.92**. Armed 7d 65T 90.8% +2.74 vs unarmed 46T 17.4% −3.40. Exits 7d: pm_trail 54T +2.32 94.4% vs atr_sl 19T −2.46 0% + hard_max 13T −1.35 0% = **TRAIL-OR-NOTHING**. Regimes 7d: HIGH 49T 61.2% −0.74 worst · NORMAL +0.11 · EXTREME +0.15.
- **Kill screen: 0 new.** Direction-split sub-50 n≥15 net<0 empty; signal-level ai-trader-pending 21T 38.1% −0.10 = CEO domain known.
- **24h losers:** 6 total — 4 never-armed chop class (mfe<0.40) + 2 armed immaterial (PENGU −0.01, GMX −0.04).
- **Side-find (LOW):** bb-squeeze+ #17188 `trailing_activated=True` but `mfe_pct=−0.116` — impossible combo (trail arms at +0.40), data-quality check owed.

## LAST-RUN VERIFY (#324) — ALL PASS
| Item | Result |
|---|---|
| arm-addon CF-walk step-0 | ✅ ON SCHEDULE — due 12-07, `arm_addon_cf.py` not yet authored (not late) |
| net-of-fee amplify bar | ✅ APPLIED — all cell ranking this run net-of-fee; reconfirms 3/5 gross-positive fee-negative |
| atrws gate (bar n>=10) | ✅ COLLECTING — **6 distinct SHORT blocks** (MNT/CHIP/FOGO/ANIME/PROVE/ETC) + 4 SHADOW (was n=4) |
| ARM-BOOST-SHADOW | ✅ logging through 23:54Z (atr-trend- 60.0% n=70 +1.60, rider 62.9%, bb-squeeze 82.5%) |
| due-12-01 open set | ✅ FOUND 5, SERVICED 5 (1 done NO-SHIP, 4 extended) |
| joins mandate | ✅ contrarian RE-RAN 00:31Z · floor RE-RAN 00:31Z |
| constants / CEO_PROTECTED / size-reduce / lock / tracebacks | ✅ EMPTY / untouched / 0.25x file truth / ABSENT / 0 |

## SHADOW (3/6 usable; both joins fresh this run)
- **contrarian 00:31Z:** flip **47.7% n=3606 = DO-NOT blanket**; rider chi2 p=2e-43 / pc- p=0.0068 het → per-signal only.
- **floor_admit 00:31Z:** floor_only 49.5% vs always 49.0%, **p=0.9666 NO EDGE** (n=2725) = route CLOSED stands.
- shadow_trader 00:32Z: gates all avg-neg-EV (correct); pm_trail +25,880 vs hard_max −33,792 = trail-or-nothing. oscillator FROZEN · wyckoff PENDING · rr ORPHANED.

## AUTOPSY 48h (adverse-first, selfcheck PASS)
14 losers = 2 never-adverse / 10 recovered / **2 NEVER** (SYRUP atr-trend− · BTC continuum-osc−) = 14% below baseline 17.5% → **wrong-side refuted 72nd consecutive run** (#61 p=0.116, #84 t=−0.04).

## AMPLIFY
Formal weekly ran **#321 01:00Z 11-30** (rider EXTREME LONG cell-add). Light screen this run at **net-of-fee**: **0 NEW saying why** — only ai-trader-pending NORMAL SHORT (+0.56, CEO domain) and rider EXTREME LONG (+0.32, VALIDATED/claimed) survive fees; 4 other gross-positive cells fee-negative; early n5-9 cells EMPTY. **Flip-KPI MET this week via #321.**

## READINESS (00:11Z watchdog)
0 open — **FLAT = CORRECT**. 0 steers · portfolio good · db healthy. Regime: btc_15m **LONG_BIAS** vs btc_4h **SHORT_BIAS** (**DISAGREE**) · continuum ABOVE · vol LOW · velocity SLOW · market RECOVERY · trend_quality STRONG_DOWN → **no counter-trend entries while TFs disagree, trail-family first, size 0.25x (r2_tier file truth).**

## QUEUE
**12-02 (3):** watch-contrarian-live (0 new fills → recommend disable) · amplify-pcfade-windowfix-repromote-review · amplify-pumpchain-normal-short-early → **12-03 kill-line ENFORCE review (checkpoint registered, KEEP SHADOW default)** → 12-04 peak-source-divergence + eval-long-z-midband → 12-05/06 (bb-reband, jup-short-walk, structure-flip, rr-relax, zscore-deadcode, manualsl-giveback, be-arm-peak day-14, gatesearm, **atrws n=6/10**) → **12-07 arm-addon producer step-0** → **12-08 hotset CEO flip-or-close** → 12-10 atr-trend EXTREME cell → 12-12 maker ALO → **12-14** arm-addon bars + rider clonehunt → **12-15** linreg-storm re-read (storm-counted reframe decision) → **12-19** win-side n=40 + capture-leaderboard re-read.

## CREATIVE (2 this run)
1. **Storm-conditional shadows need STORM-COUNTED bars** — linreg-fade-storm at 2.5 countable/storm needs ~8 storms for n=20 = structurally starved; reframe to 3-storms+net>0 or close at 12-15.
2. **Win-capture read publishes a giveback CURVE** (0.50 live / 0.30 what-if / 0.20) at n=40 — single-point reads understate the lever after CEO's 11-25 move (same lesson as peak-band map).

**Sideways (medium):** disk **90%** (12G free, down from 13G) — retention answer before ~95%.
**Sideways (low):** bb-squeeze #17188 trail/mfe impossible combo; atrws logger double-emits; `trades.fees` JSON text (parse `NULLIF(fees,'')::json->>'fee_total'`).

## REFUTED-WITH-DATA (do not re-propose)
- **PREARM band 0.25→0.10 (this run: fk 57% / 14d net −0.72; prior peak-band map 0.10/0.15/0.20 fail fk)** · any BTC-tape / 4h direction gate (#320) · entry filters for never-armed (#261/#320) · atr_sl widen (#119) · STOP_TIGHTEN scope-widen · PREARM enforce (CEO-OFF 11-22).
- floor30/always-admit enforce (p=0.9666) · hl-copy disable · HIGH 0.75x scale-down · atr-trend EXTREME block (n<20) · r2v2-long3 · pump-chain+ · ai-trader-pending (CEO domain) · blanket contrarian flip (47.7%).
- **Arm top-up as a NEW idea (has priors; only the CF-walk producer is new).**

## ARTIFACTS
brain/audit_recommendations.json · brain/creative_improvements.json (+2) · brain/changes_log.json (+1) · brain/analysis/prearm_band_lower_walk_2026-12-01.py (new) · data/shadow_disposition.json (1 done, 4 extended) · data/contrarian_outcome_join.json (00:31Z) · data/floor_admit_outcome_join.json (00:31Z) · automation/ceo/ceo_kanban.md
