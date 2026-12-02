# CURRENT — brain_auditor run #333 (2026-12-02 16:49 UTC)

## READINESS
- **1 open**: ALT SHORT atr-trend- #17215 (16:08Z, entry 0.00436, SL 0.00440018, TP 0.0042946, conf 49, NORMAL) — aligned with btc_15m + btc_4h BOTH SHORT_BIAS → HOLD, trail-family first
- **Regime**: btc_15m SHORT_BIAS + btc_4h SHORT_BIAS agree · continuum AT · vol LOW · volume LOW · market DECLINING · trend_quality STRONG_UP (disagrees) · auto_trader CHOP → aligned SHORTs OK, no counter-trend LONG, size 0.25x (r2_tier file truth, floors to $11 HL min)
- **0 steers**, portfolio good, db healthy
- **Windows (gross / fees / net)**: 24h 2T 100% +0.09 / ~0.03 / **+0.06** | 7d 113T 61.9% -0.16 / 1.21 / **-1.37** | 14d 233T -1.15 gross | 30d 492T -3.38 gross / 6.89 fees / **~-10.3 net — fees are the whole 30d loss**

## RUN #333 HEADLINE — HIEXT-LONG FILTER REJECTED (fk 62.6%); DEAD-MONEY TAX QUANTIFIED FOR EXITSTACK LEG2

- **Arm-reach (3rd consecutive run)**: 7d armed 65T **+3.78** 96.9% WR vs never 48T **-4.09** 14.6% | 14d armed 135T +6.45 vs never 98T -7.60 — never-armed owns the bleed again
- **REJECTED-WITH-DATA (logged, do not re-derive): block LONG when volatility_regime IN (HIGH,EXTREME)** — 30d HIEXT LONG gross -3.02 (never-armed -8.51) looks shippable BUT armed HIEXT LONG **+5.56/105T** AND **fk=102/163=62.6%** of all LONG winners (3x the 20% bar). Same death as #332's two cohort filters. Prior art: [regimes 2026-10-12], [risk-budget 2026-10-21]
- **Dead-money tax (new, feeds 12-05 exitstack leg2)**: never-armed atr_sl_hit med hold **69m** (HIGH 67m -1.75 · NORMAL **235m** -0.44) vs pm_trail winners med **36m** — chop entries ride ~2x longer than winners take to win; 14d bucket -3.20. Differs from killed MFE_CUT (#259, global T+45/MFE<0.20 candle-OOS neg)
- **autopsy 24h**: 0 losers (2T both wins). 14d loser clusters all never-armed: atr-trend- 14/15, rider 12/12, jup 7/7, atr-trend+ 11/12; atr_sl_hit 7d = 19/19 never-armed (avg_mfe 0.08-0.36, sl_dist uniform ~1.5%)
- **Kill screen 14d n>=10 sub-50 WR with net<0**: bb-squeeze+ 14T 42.9% -0.13 (owned by 12-05 reband), ai-trader-pending 19T 36.8% -0.15 (CEO domain, payoff-positive 30d) — no new kills
- **sl_distance does NOT vary by vol regime** (30d avg 0.015-0.016 everywhere, clamp [0.010,0.030]) — token-ATR-scaled, market regime not in path; observation only, no SL change proposed (#119 units lesson)

## RUN #333 OUTCOMES
- **0 config changes** (session lock absent; EMPTY constants diff; CEO_PROTECTED untouched; nothing passed bars)
- **AMPLIFY 0 NEW** — standing `amplify-why-not-2026-12-02` (#331) covers today; all net-of-fee positive cells claimed/validated/adjudicated; formal weekly 12-07. Flip-KPI 0 (grind-exempt 12-11 nearest)
- **CREATIVE x1 suggested + x1 rejected-with-data**: arm-deadline shadow scoped to never-armed atr_sl_hit cohort (shadow only, feeds leg2) · HIEXT-LONG block REJECTED fk 62.6%
- **CONTRARIAN JOIN re-ran 16:30Z (mandate)**: flip **47.6%** n=3750 = flipping loses; rider 1677W/1890L, pump-chain- HETEROGENEOUS p=0.0068 → per-token only
- **shadow_trader 16:31Z**: pm_trail **+26,997** vs hard_max **-35,363** = trail-or-nothing; every top gate avg-negative (COMBO-STALE -0.17, BTC-CRASH -0.17, CONFLUENCE -0.11) = gates earning keep; HML worst ema300-breakthrough+ LONG 12.5% WR n=32
- **CHOP MANDATE**: leg1 pass (arm-reach) · leg2 evidence NOW QUANTIFIED (69m/235m med hold) → exitstack 12-05

## LAST-RUN VERIFY #332 — ALL PASS
constants EMPTY ✓ · PREARM shadow True/ENFORCE False ✓ · MFE_CUT False ✓ · CONTRARIAN_LIVE False ✓ · WINNER_CELL_SIZE_MULT 1.0 ✓ · size-reduce 0.25x file truth ✓ · kill-line checkpoint pending ✓ · recovery selfcheck rc=0 ✓ · shadow_disposition loadable ✓ · win_capture MISSING (3rd flag, OVERDUE 11-25)

## ⚠️ KILL-LINE CEO PACKAGE — DUE 2026-12-03T00:00Z (TONIGHT MIDNIGHT)
Source **r2v2-long3** — evidence FRESH (#332):
- **(a) CROSS MET** — pct_consumed **197.8%**, continuous since 2026-11-19T14:55Z, only crossed source in 13,684 rows
- **(b) NEGATIVE MET** — since-cross 7T net -0.51 (28.6% WR); 30d cell EXTREME LONG n=14 gross -0.67 worst cell in book
- **(c) CEO APPROVAL OWED** — never unattended
- **Default**: KEEP SHADOW log-only
- **Captain rec**: explicit ruling — ratify ENFORCE, or extend to n>=10 post-cross with hard date. Don't let default fire silently.
- Checkpoint `kill-line-enforce-review-20261203` pending (registered)

## NEXT DEADLINES
**12-03** kill-line ENFORCE review (evidence above) · **12-04** CONTINUUM-BULL gate review · **12-05** batch of 7 (jup-short-walk / bb-reband / structure-flip / longbypass / **rr-engine dual-KPI leg2** / zscore-deadcode / manualsl-giveback) — **attach this run's dead-money quantification** · **12-06** atr-trend-accel(CEO) + be-arm-peak + winner-side + gatesearm + atrws · **12-07** vbo + **formal weekly AMPLIFY** · **12-08** mfe-giveback + hotset CEO · **12-09** pcfade + double-fire · **12-10** atr-trend-minus-extreme + pc-weight-2 + jup-trail-atr · **12-11** grind-exempt (Flip-KPI) · **12-12** **prearm-deadline-20m read** (highest-value pending offense: +4.01/30d) + maker-entry · **12-14** rider-clonehunt + arm-addon-pyramid · **12-15** pc+ re-add + atp-watch + feevictim + linreg-fade · **12-19** win-side-capture shadow · **12-20** monitor-r2v2-extreme

## CEO OWED
**kill-line r2v2-long3 ruling (by 12-03T00:00 — TONIGHT)** · fee/size decision (30d fees 6.89 >> gross -3.38; brake DailyFillCap engaged earlier today; non-size lever from #293) · hotset-pin trial-flip (since 11-24) · jup Option-D · slippage-column BUILD #1 · win_capture producer (overdue 11-25, 3rd flag)

## MONITOR (no action)
bb-squeeze+ NORMAL LONG re-add — weeks condition FAILS (2 consecutive negative) · pump-chain+ EXTREME LONG — watch-pcplus due 12-15 · sl_distance vol-regime invariance (observation) · ai-trader-auto 4T 0% -0.90 all-armed losers (n<20)
