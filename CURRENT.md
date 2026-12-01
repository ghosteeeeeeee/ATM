# CURRENT — brain_auditor run #329 (2026-12-01 20:45 UTC)

## READINESS
- **0 open, 0 steers, portfolio good** (20:41Z watchdog)
- **Regime**: 15m SHORT_BIAS vs 4h LONG_BIAS **DISAGREE** · continuum BELOW · vol LOW · zscore STRONG_NEG · velocity SLOW · accel NEGATIVE · trend STRONG_DOWN · wyckoff DISTRIBUTION → **CHOP PIN**: no fresh counter-trend entries, no LONGs until pair agrees, SHORTs only with tape alignment, trail-family first, **size 0.25x** (r2_tier file truth).
- **24h (gross PG / fee-net auto_1hr)**: 30T 63.3% gross +0.23 / **NET -0.06** | 7d gross -0.30 (net -1.60) | 14d gross -1.20 (net -4.38) | 30d gross -4.15 (net -11.48)

## RUN #329 OUTCOMES
- **0 config changes** (session lock absent; hermes_constants EMPTY diff; kill screen EMPTY; HIGH re-raise gate FAILS net -0.93; HIGH LONG block FAILS fk 44%; nothing passed bars)
- **1 disposition registered**: `watch-pcplus-extreme-long-readd` (deadline 12-15, zero behavior — RE-ADD bar 30d>=+0.50 n>=40 unmet at n=23 -0.01; 7d +0.56 / 14d +0.51 recovering)
- **REJECTED-WITH-DATA**: HIGH LONG block (fk 47/107=44% >> 20%); do not re-propose
- **vb- HIGH SHORT flow-dead flag** (0 fills 14d)
- autopsy 48h: n=13 = 2/10/1 → **wrong-side REFUTED 76th**
- contrarian join re-ran 20:31Z (mandate): overall flip 47.4% n=3691 = demote holds
- **AMPLIFY weekly: 0 NEW** — all 7 n>=10 cells claimed/in-flight; #328 already emitted atp-watch today; Flip-KPI 0 (stated)

## CHOP MANDATE (fresh)
- **7d bleed 97.6% (41/41 losers never armed)** — spike, same class, no new gate (#261 predictors refuted)
- 14d armed 137T 87.6% **+6.59** vs never 100T 13.0% **-7.99**
- exits 14d: pm_trail 102T 96.1% **+5.14** ‖ atr_sl 28T 0% -3.30 ‖ hard_max 24T 0% -2.41 ‖ manual_sl 14T 0% -1.98
- **HIGH regime 14d arm 52.1% net -1.96 = WORST**; REGIME_CONF_HIGH_MULT stays 0.50 (re-raise needs net>0)

## LAST-RUN VERIFY #328
ALL PASS: 3 early dispositions done · atp-watch open · MFE_CUT False · CONTRARIAN False · SIZE_MULT 1.0 · PREARM shadow True / enforce False (intentional CEO 11-22 redesign) 152 lines · recovery+gate_leak+shadow_disp selfchecks PASS · constants EMPTY · size-reduce 0.25x · checkpoint only kill-line 12-03 · 0 Tracebacks · rider boost 1.3 present

## NEXT DEADLINES
**12-03** kill-line ENFORCE review (checkpoint pending — only item due) · **12-05** batch of 7 (jup-short-walk / bb-reband / structure-flip / longbypass / rr-engine / +2) · **12-06** atr-trend-accel + be-arm-peak + winner-side (5) · **12-07** vbo + formal weekly AMPLIFY · **12-08** mfe-giveback + hotset CEO · **12-09** pcfade · **12-10** extreme-cell + pc-weight-2 · **12-11** grind-exempt (Flip-KPI) · **12-12** prearm-20m (Flip-KPI) · **12-14** rider-clonehunt · **12-15** pc+ re-add re-measure + atp watch + maker fill%

## CEO OWED
hotset-pin trial-flip (since 11-24) · fee/size decision for fee-negative cells · jup Option-D
