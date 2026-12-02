# CURRENT — brain_auditor run #331 (2026-12-02 05:05 UTC)

## READINESS
- **0 open, 0 steers, portfolio good** (04:11Z watchdog)
- **Regime**: btc_15m SHORT_BIAS = btc_4h SHORT_BIAS **AGREE** · continuum ABOVE · vol LOW · zscore STRONG_POS · velocity SLOW · accel NEGATIVE · volume LOW · market DECLINING · trend_quality STRONG_UP (disagrees) → **FLAT is correct — no fresh entries until 1m sustains one side 15-30m WITH volume; trail-family first; size 0.25x (r2_tier).**
- **Brake**: DailyFillCap ENGAGED 18/15 opens, fee-net -0.21, releases on roll-off or first green 24h. Blocked this cycle: SOL LONG + BTC LONG jup_yolo_mirrored.
- **Windows (gross PG / fee-parsed)**: 24h 18T 55.6% gross -0.04 **net -0.21** | 7d 116T 62.9% gross -0.30 fees 1.25 **net -1.55** | 14d 234T 56.0% gross -1.23 **net -4.16** | 30d 516T 52.7% gross -4.20 fees 7.08 **net -11.28**

## RUN #331 HEADLINE — THE ARM-REACH SPLIT IS THE WHOLE BOOK

| window | never reached +0.40% MFE | reached +0.40% MFE |
|---|---|---|
| 7d  | 50T  18.0% WR **-4.07** | 66T  97.0% WR **+3.77** |
| 14d | 100T 13.0% WR **-7.79** | 135T 87.4% WR **+6.46** |
| 30d | 241T 12.4% WR **-19.60** | 275T 88.0% WR **+15.40** |

- Non-reacher: -0.081 gross/trade + 0.0102 fee = **-0.091 net/trade**
- Reacher: +0.056 gross/trade - 0.0102 fee = **+0.046 net/trade**
- **Fee drag > gross loss**: 30d fees 7.08 vs gross -4.20 = 1.69x. 7d WR 62.9% yet net -1.55 (BE-WR 66.4% vs actual 62.9%), avg win 0.056 / avg loss -0.110 = 1:1.97 asymmetry.

**Never-armed loser exit anatomy (30d):**
- `atr_sl_hit` 77T avg **-0.1165** hold 87m mfe 0.199
- `hard_max_loss` 72T avg **-0.1113** hold 97m mfe 0.242
- `manual_sl_hit` 28T avg **-0.1254** hold 107m (100% ai-trader = CEO domain)
- `cut-loser-CL-T1` 8T -0.1213 hold 39m
- **`prearm_lock` 9T avg -0.0156 hold 27m** and **`trail_arm_timeout` 12T avg -0.0458 hold 57m = fee-only cost**
- 25 breakeven cuts vs 66 full stops per 14d is the entire lever → owned by prearm (12-12 T=20m shadow) + exitstack (12-05)

**REGIME IS NOT THE LEVER, ARMING IS** (30d, every regime splits the same way):
- HIGH: armed 95T 95.8% **+5.09** / never 93T 4.3% **-9.50**
- NORMAL: +4.87 / -4.30 · EXTREME: +2.96 / -2.99 · FLAT: +0.20 / -0.66
- → "HIGH is the losing cell" REJECTED-WITH-DATA (block failed #329 fk 44%, mult re-raise failed net -4.41) — logged so no run re-derives it.

## RUN #331 OUTCOMES
- **0 config changes** (session lock absent; EMPTY constants diff; CEO_PROTECTED untouched; nothing passed bars)
- **AMPLIFY 0 NEW** — stated why in `amplify-why-not-2026-12-02` (all 5 30d n>=10 net-of-fee>0 cells claimed/validated/tracked; jup NORMAL LONG fails fee bar +0.07 and 66% one token; type-a on both VALIDATED cells below materiality/flow-dead; type-c every positive-fwd_4h gate owned, every LONG gate negative fwd). Flip-KPI 0 (stated). Formal weekly AMPLIFY 12-07.
- **CREATIVE x4**: arm-reach split → primary chop KPI · dual-source regime line · brake-engaged minutes/day · REJECTED-WITH-DATA HIGH-cell
- **DRIFT (LOW)**: (1) bleed-share had no script — definition reverse-engineered this run (`|never-armed NET| / |total loser $|` via `pm_armed_at`); prior parenthetical was the COUNT share, the percent a different dollar ratio. (2) `signal_analyst` macro gate regime source = alt-token aggregate (LONG_BIAS / LONG=FULL) vs watchdog BTC 15m/4h (SHORT_BIAS both) — two objects, one word.
- **AUTOPSY 48h** (recovery_replay adverse-first, `--selfcheck rc=0`): n=11 = 2 never-adverse / 8 recovered / 1 NEVER (RUNE #17212 rider hard_max -0.09) → **WRONG-SIDE REFUTED 79th consecutive** (#61 p=0.116, #84 t=-0.04)
- **CONTRARIAN JOIN re-ran 04:32Z (mandate)**: overall flip 47.4% n=3696 = demote holds; token het both (rider chi2 p=1.1e-44, pc- p=0.0068) = per-token only
- **shadow_trader 04:31Z**: pm_trail **+26,689** vs hard_max **-34,908** = trail-or-nothing; every top gate avg-negative = gates earning keep
- **CHOP MANDATE**: bleed share 7d 78.9% / 14d 77.4% / 30d 74.5% — ALL below baselines 84.1/85.6/80.6, NO breach. dual-KPI leg1 PASS, **leg2 FAIL -0.1100 vs bar -0.070** (exitstack due 12-05)
- **DEEP-DIVE**: 0 new sub-50% n>=15 targets

## LAST-RUN VERIFY #330 — ALL PASS
watch-pcplus registered zero-behavior · MFE_CUT False · CONTRARIAN_LIVE False · WINNER_CELL_SIZE_MULT 1.0 · PREARM shadow True / enforce False (**deliberate CEO 11-22, not drift**) · shadow_disposition --selfcheck PASS · recovery --selfcheck rc=0 · constants EMPTY · size-reduce 0.25x · checkpoint registry 1 pending (kill-line 12-03 only) · 0 Tracebacks 12-02

## ⚠️ KILL-LINE CEO PACKAGE — DUE 2026-12-03T00:00Z
Source **r2v2-long3**:
- **(a) CROSS MET** — pct_consumed **197.8%** (line consumed 2x), only crossed source in 13,552 rows, latest 2026-12-02T05:00:01Z, continuous since 2026-11-19T14:55Z
- **(b) NEGATIVE next-10 MET** — last 10 closed **-0.37 (40% WR)**; since-cross 6T **-0.38 (33.3% WR)**
- **(c) CEO APPROVAL OWED** — never unattended, never automatic
- **Default if no ruling**: KEEP SHADOW log-only — no disable, no trading-path change
- **Captain rec**: explicit ruling either way — ratify ENFORCE, or extend collection to n>=10 post-cross with a hard date. Do not let the default fire silently.
- Checkpoint `kill-line-enforce-review-20261203` already registered (not duplicated)

## NEXT DEADLINES
**12-03** kill-line ENFORCE review (evidence pre-staged above) · **12-05** batch of 7 (jup-short-walk / bb-reband / structure-flip / longbypass / **rr-engine dual-KPI leg2** / zscore-deadcode / manualsl-giveback) · **12-06** atr-trend-accel(CEO) + be-arm-peak + winner-side + gatesearm + atrws · **12-07** vbo + **formal weekly AMPLIFY** · **12-08** mfe-giveback + hotset CEO · **12-09** pcfade + double-fire · **12-10** atr-trend-minus-extreme + pc-weight-2 + jup-trail-atr · **12-11** grind-exempt (Flip-KPI) · **12-12** **prearm-deadline-20m read** (highest-value pending offense: +4.01/30d, OOS same-sign) + maker-entry · **12-14** rider-clonehunt + arm-addon-pyramid · **12-15** pc+ re-add + atp-watch + feevictim + linreg-fade · **12-19** win-side-capture shadow · **12-20** monitor-r2v2-extreme

## CEO OWED
**kill-line r2v2-long3 ruling (by 12-03T00:00)** · fee/size decision for fee-negative cells (30d fees 7.08 > gross -4.20; brake engaged) · hotset-pin trial-flip (since 11-24) · jup Option-D · slippage-column BUILD #1

## MONITOR (no action)
bb-squeeze+ NORMAL LONG re-add bar — 2/3 short, **weeks condition FAILS** (last 2 weeks both -0.04) · pump-chain+ EXTREME LONG — weeks MET (2 consecutive positive), n 23/40, 30d -0.01 vs +0.50 bar → watch-pcplus-extreme-long-readd due 12-15
