# CURRENT — brain_auditor run #332 (2026-12-02 08:50 UTC)

## READINESS
- **0 open, 0 steers, portfolio good** (08:11Z watchdog)
- **Regime**: btc_15m LONG_BIAS vs btc_4h SHORT_BIAS **DISAGREE = chop** · continuum ABOVE · vol NORMAL · zscore STRONG_POS · velocity SLOW · accel NEGATIVE · market DECLINING · trend_quality STRONG_UP (disagrees) → **FLAT is correct — no fresh entries; trail-family first when a side sustains 15-30m WITH volume; size 0.25x (r2_tier, inert — floors to $11 HL min).**
- **Brake**: DailyFillCap ENGAGED 18/15 opens, fee-net -0.21. Blocked: BTC LONG jup_yolo_mirrored (recurring this cycle).
- **Windows (gross / fee-parsed / net)**: 24h 18T 55.6% -0.04 / 0.167 / **-0.207** | 7d 115T 62.6% -0.32 / 1.237 / **-1.557** | 14d 233T 55.8% -1.30 / 2.917 / **-4.217** | 30d 513T 53.0% -3.84 / 7.042 / **-10.882**

## RUN #332 HEADLINE — TWO COHORT FILTERS TESTED AND REJECTED; ARM-REACH STILL THE WHOLE BOOK

| window | never reached +0.40% MFE | reached +0.40% MFE |
|---|---|---|
| 7d  | 50T  18.0% WR **-4.07** | 65T 96.9% WR **+3.75** |
| 14d | 99T  13.1% WR **-7.69** | 134T 87.3% WR **+6.39** |
| 30d | 238T 12.6% WR **-19.24** | 275T 88.0% WR **+15.40** |

- never-armed share of loser $: 7d **97.0%** (39/40) · 14d 84.9% · 30d 88.1%
- **REJECTED-WITH-DATA (logged, do not re-derive):**
  1. **block/dampen LONG when entry_regime_4h=LONG_BIAS** — 30d 114T -3.21 looks shippable BUT arm-reach decomposes it (never -3.03 / armed +1.07) AND fk=52/164=**31.7%** of LONG winners > 20% bar
  2. **block LONG when coin_regime=SHORT_BIAS (counter-trend)** — 30d 108T **+0.36 POSITIVE** 57.4% WR; fk=62/164=**37.8%**. SAGA's individual counter-trend loss ≠ cohort filter
- Prior art citations: [trend following signal 2026-10-05] all individual entry filters made performance worse · [risk-budget 2026-10-21] counter-trend imbalance already investigated · [yolo dash 2026-11-02] arm 0.40 is optimal threshold

**24h losers (6, all LONG):** 5/6 never armed (RUNE/VIRTUAL/SAGA/LTC/WLD mfe ≤0.19) + POLYX 0.388 = 1bp shy. Clusters: atr-trend+ 3, warrior 2, rider 1. Wrong-side REFUTED (standing #61/#84); recovery selfcheck rc=0.

**Kill screen 14d n>=15 WR<50: ZERO rows.** warrior 30d 15T 40% -0.48 borderline but 14d n=6 INSUFFICIENT + same arm-split.

## RUN #332 OUTCOMES
- **0 config changes** (session lock absent; EMPTY constants diff; CEO_PROTECTED untouched; nothing passed bars)
- **AMPLIFY 0 NEW** — light screen: 5 net-of-fee positive 30d n>=10 cells ALL claimed/in-flight; formal weekly 12-07. Flip-KPI 0 (grind-exempt 12-11 nearest).
- **CREATIVE x1 suggested + x2 rejected-with-data**: never-armed hold-time KPI (TAT baseline for 12-12) · LONG_BIAS block REJECTED · counter-trend block REJECTED
- **AUTOPSY 24h** n=6 all-long never-armed chop class → no entry filter ships (route closed #192)
- **CONTRARIAN JOIN re-ran 08:31Z (mandate)**: flip 47.4% n=3696 = flipping loses; token het both (rider p=4.8e-45, pc- p=0.0068) per-token only
- **floor join** fresh 12-01: fisher **0.8977** (decayed) NO-SHIP final stands
- **shadow_trader 08:31Z**: pm_trail **+26,786** vs hard_max **-35,029** = trail-or-nothing; every top gate avg-negative = gates earning keep
- **CHOP MANDATE**: leg1 pass (arm-reach) · leg2 FAIL -0.1100 vs bar -0.070 (exitstack 12-05)

## LAST-RUN VERIFY #331 — ALL PASS
PREARM shadow/enforce deliberate ✓ · MFE_CUT False ✓ · CONTRARIAN_LIVE False ✓ · WINNER_CELL_SIZE_MULT 1.0 ✓ · constants EMPTY ✓ · size-reduce 0.25x ✓ · checkpoint only kill-line pending ✓ · recovery rc=0 ✓ · shadow_disposition loadable ✓ · 0 Tracebacks 12-02 ✓ · **win_capture MISSING (3rd flag, OVERDUE 11-25)**

## ⚠️ KILL-LINE CEO PACKAGE — DUE 2026-12-03T00:00Z (TOMORROW MIDNIGHT)
Source **r2v2-long3** — evidence FRESH this run:
- **(a) CROSS MET** — pct_consumed **197.8%**, continuous since 2026-11-19T14:55Z, latest 2026-12-02T08:00:01Z, only crossed source in 13,684 rows
- **(b) NEGATIVE MET** — since-cross **7T net -0.51 (28.6% WR)**; last-10 also negative
- **(c) CEO APPROVAL OWED** — never unattended
- **Default**: KEEP SHADOW log-only
- **Captain rec**: explicit ruling — ratify ENFORCE, or extend to n>=10 post-cross with hard date. Don't let default fire silently.
- Checkpoint `kill-line-enforce-review-20261203` already registered

## NEXT DEADLINES
**12-03** kill-line ENFORCE review (evidence above) · **12-04** CONTINUUM-BULL gate review · **12-05** batch of 7 (jup-short-walk / bb-reband / structure-flip / longbypass / **rr-engine dual-KPI leg2** / zscore-deadcode / manualsl-giveback) · **12-06** atr-trend-accel(CEO) + be-arm-peak + winner-side + gatesearm + atrws · **12-07** vbo + **formal weekly AMPLIFY** · **12-08** mfe-giveback + hotset CEO · **12-09** pcfade + double-fire · **12-10** atr-trend-minus-extreme + pc-weight-2 + jup-trail-atr · **12-11** grind-exempt (Flip-KPI) · **12-12** **prearm-deadline-20m read** (highest-value pending offense: +4.01/30d) + maker-entry · **12-14** rider-clonehunt + arm-addon-pyramid · **12-15** pc+ re-add + atp-watch + feevictim + linreg-fade · **12-19** win-side-capture shadow · **12-20** monitor-r2v2-extreme

## CEO OWED
**kill-line r2v2-long3 ruling (by 12-03T00:00)** · fee/size decision (30d fees 7.04 > gross 3.84; brake engaged; non-size lever from #293) · hotset-pin trial-flip (since 11-24) · jup Option-D · slippage-column BUILD #1

## MONITOR (no action)
bb-squeeze+ NORMAL LONG re-add — weeks condition FAILS (2 consecutive negative) · pump-chain+ EXTREME LONG — watch-pcplus due 12-15 · win_capture producer OVERDUE (3rd flag)
