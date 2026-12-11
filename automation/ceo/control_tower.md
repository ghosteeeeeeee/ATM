# CONTROL TOWER — shadows, trials, decision calendar
generated 2026-12-11T12:48:53.697437+00:00 by scripts/shadow_disposition.py (daily 08:15 + on any registry change via hermes-shadow-disposition.path) — REGENERATED FILE, do not hand-edit (edit data/shadow_disposition.json)
34 open / 160 done / 197 registry entries

## 🟠 DUE ≤24h (5)
- 2026-12-12 [T-1] `amplify-maker-entry-short-only-pilot` (owner: ?)
  - bar: SHIP (enforce) only if ALL: (i) shadow leg >=30 decided SHORT ALO would-fills with 3m fill >=80%; (ii) fee save >= +$...
  - progress: —
  - if silent: —
- 2026-12-12 [T-1] `amplify-prearm-deadline-20m-shadow` (owner: brain_auditor weekly AMPLIFY)
  - bar: SHIP (enforce) only if ALL: (i) >=30 decided shadow would-cut events pooled across the NAMED signals; (ii) joined del...
  - progress: —
  - if silent: —
- 2026-12-12 [T-1] `amplify-jup-long-blocked-clonehunt-normal` (owner: brain_auditor #344 AMPLIFY (light screen; FORMAL WEEKLY 12-07))
  - bar: PRE-REGISTERED BAR: token-day dedup walk n>=20 decided AND net pnl_usdt >= +$1.00/30d AND 7d/14d/30d same-sign AND fk...
  - progress: —
  - if silent: NO SHIP (default) - analysis only, no gate touched, no code
- 2026-12-12 [T-1] `exitstack-leg2-loss-size-read` (owner: brain_auditor)
  - bar: trailing-30 avg loser >= -0.070 (magnitude <=0.070) at n>=30 closes after 12-12 prearm read; report origin-share alon...
  - progress: —
  - if silent: NO SHIP; report both legs to CEO with prearm read
- 2026-12-12 [T-1] `eval-long-slope4h-chase-block` (owner: ?)
  - bar: SHIP only if ALL at re-read: (i) fresh 7d (post-12-08) replication: A-cohort net-of-fee still negative AND Fisher p<0...
  - progress: —
  - if silent: NO-SHIP — Step-5c winners-bar VIOLATED (blocks 34.5%/37.8%/38.6% of 7d/14d/30d winners, bar is 20%). Default fires un...

## 🟡 DUE ≤7d (17)
- 2026-12-13 [T-2] `be-arm-peak-structural-read` (owner: brain_auditor #306 (gap-fill: registry had zero entries mentioning BE_ARM_PEAK_PCT))
  - bar: READ at day-7 (2026-11-29) and day-14 (2026-12-06). TRIGGER a revert review (BE_ARM_PEAK_PCT 0.025 -> 0.004, the code...
  - progress: —
  - if silent: NO CHANGE — monitor. Reverting a CEO 4-day-old ruling on n=6 would repeat the small-n pattern this prompt bans.
- 2026-12-13 [T-2] `atr-trend-exit-flip-review` (owner: ?)
  - bar: Flip only if ALL: (a) ride_it-vs-pm_trail edge holds on post-11-19 rows RE-SCOPED to NORMAL/FLAT-admitted cohort (ton...
  - progress: —
  - if silent: —
- 2026-12-14 [T-3] `hotset-pin-approved-shadow` (owner: CEO)
  - bar: baseline fell-out=42/day longs; after pin enable: fell-out longs <10/24h AND long APPROVED→EXECUTED >=8/day (vs 2-3 n...
  - progress: —
  - if silent: stay pinned-off
- 2026-12-14 [T-3] `amplify-rider-extreme-clonehunt` (owner: brain_auditor #321 AMPLIFY (weekly emit))
  - bar: SHIP only if ALL: (i) rider-scoped blocked-LONG cohort reaches tok_n>=50 on PRIMARY fwd_4h basis (NOT would_win/would...
  - progress: —
  - if silent: NO SHIP — collection only; re-measure at deadline 12-14
- 2026-12-14 [T-3] `arm-addon-pyramid-shadow` (owner: brain_auditor #324 (correcting own duplicate; producer owed by #313))
  - bar: STEP 0 (producer, due 2026-12-07): author brain/analysis/arm_addon_cf.py — 1m candle walk from each pm_armed_at (or M...
  - progress: —
  - if silent: —
- 2026-12-14 [T-3] `amplify-weekly-why-not-2026-12-10` (owner: ?)
  - bar: —
  - progress: —
  - if silent: —
- 2026-12-14 [T-3] `pg-netted-position-double-count` (owner: brain_auditor + position_manager/auto_trader owner)
  - bar: SHIP fix only if: (i) root cause confirmed (exchange shows 1 netted position; ladder double-fire is either intended p...
  - progress: —
  - if silent: NO CODE CHANGE this run - live positions open, hot-path edit to position_manager/brain.py write path risky; watchdog ...
- 2026-12-15 [T-4] `linreg-fade-storm-admission-shadow` (owner: CEO)
  - bar: pre-registered band for linreg-fade- (a SHORT family whose RSI runs 25-50 in dumps — floor kills it at <45): shadow w...
  - progress: —
  - if silent: stay blocked (floor holds)
- 2026-12-15 [T-4] `amplify-ugb-bypass-hole` (owner: brain_auditor weekly AMPLIFY run #222)
  - bar: SHIP only if DISTINCT trade ids >=20 in the widened cohort AND cf net delta >= +$0.15/30d AND killed-winners = 0 AND ...
  - progress: —
  - if silent: NO SHIP — keep the 2026-10-31 bypass skip; monitor only
- 2026-12-15 [T-4] `amplify-mfe-giveback-armed-lossers-scope` (owner: brain_auditor #296)
  - bar: SHIP only if: (i) n>=15 distinct armed losers in scope; (ii) candle-OOS walk on the wider armed population: fk<20% (a...
  - progress: —
  - if silent: NO-SHIP until bars met (n=10 < 15)
- 2026-12-15 [T-4] `amplify-feevictim-maker-rescore` (owner: brain_auditor #306 AMPLIFY (weekly-adjacent emit; formal weekly Mon 11-30))
  - bar: SHIP any cell only if ALL: (i) maker/ALO path is LIVE for that cell's direction AND fill>=80%; (ii) cell net30 at mak...
  - progress: —
  - if silent: NO CHANGE — today's best maker-basis cell is +$0.09 (below the +$0.25 bar), so this entry exists to make the re-run m...
- 2026-12-15 [T-4] `amplify-atp-normal-long-cell-watch` (owner: brain_auditor #328 weekly AMPLIFY emit)
  - bar: PROMOTE into WINNER_CELLS_VALIDATED only if ALL at re-read: (i) n>=20; (ii) 30d net-of-fee >= +$0.50; (iii) 2/3 posit...
  - progress: —
  - if silent: NO-SHIP — n=11 and net/trade below materiality; watch only
- 2026-12-15 [T-4] `watch-pcplus-extreme-long-readd` (owner: brain_auditor #329)
  - bar: RE-ADD only if ALL: (i) 30d gross >= +0.50, (ii) n>=40, (iii) 2 consecutive positive ISO weeks, (iv) fk of any size-m...
  - progress: —
  - if silent: NO RE-ADD until bar met — current 30d n=23 net -0.01 (bar: 30d >= +0.50 AND n>=40 AND 2 consecutive positive weeks)
- 2026-12-15 [T-4] `long-mix-recheck` (owner: CEO)
  - bar: At 12-15 (7d post-kill): IF LONG:SHORT fills still >=3:1 AND long-ex-pc+ net < -$0.50/7d -> open a scoped EXTREME-lon...
  - progress: —
  - if silent: no direction gate change before then (CEO 20261208T162241Z: a fill-ratio gate does not exist and will not be built on...
- 2026-12-16 [T-5] `amplify-bbsqueeze-high-long-cell-watch` (owner: brain_auditor #362)
  - bar: VALIDATE to WINNER_CELLS_VALIDATED only if: n>=20 closed 30d AND 30d net>=+0.25 AND split-half SAME-SIGN (both halves...
  - progress: —
  - if silent: —
- 2026-12-17 [T-6] `jup-trail-atr-arm-shadow` (owner: brain_auditor)
  - bar: Eval at JUP_YOLO_SHADOW_EVAL_N=40 DISTINCT trade_ids on [JUP-SHADOW-TRAIL] lines: would-arm rate, and counterfactual ...
  - progress: —
  - if silent: NO CHANGE — PM_TRAIL_ACTIVATE_PCT stays 0.40% (CEO_PROTECTED_FLAGS, 'MUST BE 0.40% — DO NOT CHANGE').
- 2026-12-18 [T-7] `long-btc-trans-shadow` (owner: ?)
  - bar: —
  - progress: —
  - if silent: —

## 📅 DUE 8–14d (9)
- 2026-12-19 [T-8] `win-side-capture-shadow` (owner: CEO)
  - bar: MFE_EXIT_GIVEBACK_PCT 0.30→0.20 and/or PM_TRAIL_DISTANCE_PCT 0.002→0.003 SHADOW: prove no ATR-SL race first — constan...
  - progress: —
  - if silent: no change (winners capture 56.7% of MFE price today)
- 2026-12-19 [T-8] `amplify-capture-leaderboard-giveback` (owner: brain_auditor #287 AMPLIFY (weekly emit))
  - bar: BLOCKED until win-side-capture-shadow reaches its 11-25 read bar (n>=40 distinct trade_ids AND pace >= +$0.10/day AND...
  - progress: —
  - if silent: NO CHANGE — global win-capture still collecting; this entry cannot fire before 11-25
- 2026-12-19 [T-8] `monitor-bbsqueeze-long-after-reband` (owner: brain_auditor)
  - bar: Re-open kill/filter screen iff 14d sub-50 n>=15 AND net<0 at 12-19; else close as monitored
  - progress: —
  - if silent: keep trading; deep-dive only if bar met
- 2026-12-19 [T-8] `amplify-long-maker-scoped-fill-walk` (owner: ?)
  - bar: SHIP any LONG-signal scope only if ALL: (i) per-signal 3m post-only fill >=80% on the walk (not the blended number); ...
  - progress: —
  - if silent: NO-SHIP — shadow/statistical walk only; any live LONG ALO needs CEO money-path sign-off (the blended LONG variant was...
- 2026-12-20 [T-9] `monitor-r2v2-extreme-cell` (owner: ?)
  - bar: n=15 < 20-trade bar TODAY -> INSUFFICIENT, monitor only. Block EXTREME for r2v2-long3 only if 30d n>=20 AND all three...
  - progress: —
  - if silent: —
- 2026-12-20 [T-9] `atrws-block-counterfactual-read` (owner: ?)
  - bar: —
  - progress: —
  - if silent: —
- 2026-12-23 [T-12] `amplify-jup-normal-long-cell-remeasure` (owner: ?)
  - bar: PROMOTE into WINNER_CELLS_VALIDATED only if ALL at re-read: (i) n>=20; (ii) 30d net-of-fee >= +$0.50; (iii) 2/3 posit...
  - progress: —
  - if silent: NO-SHIP — n=13 < 20 promote bar; SOL 69% concentration caveat stands; mult axis inert anyway (WINNER_CELL_SIZE_MULT=1.0)
- 2026-12-24 [T-13] `monitor-warrior-chop-neverarmed` (owner: ?)
  - bar: Re-measure at deadline. Act ONLY if 14d n>=20 AND never-armed share of losses >=80% AND signal arm-rate <30% -> then ...
  - progress: —
  - if silent: —
- 2026-12-24 [T-13] `amplify-aitrader-extreme-short-early` (owner: ?)
  - bar: SHIP only if: (i) n>=15 with net/trade still > $0.0185; (ii) >=1 non-BTC token in cohort with same-sign; (iii) 7d/14d...
  - progress: —
  - if silent: NO SHIP — n=8 < 20 and 8/8 single-token BTC; CEO domain (ai-trader). Default fires unless non-BTC clone evidence arri...

## LATER (>14d) (2)
- 2027-01-20 [T-40] `amplify-structure-flip-early-exit` (owner: brain_auditor)
  - bar: SHIP only if 14d 1m-candle walk on never-armed losers: n>=30 decided AND net delta >= +$2.00 pnl_usdt (UNITS GUARD — ...
  - progress: —
  - if silent: NO SHIP (default) — log-only shadow first, zero behavior
- 2027-01-31 [T-51] `pc-rsi-override-leak` (owner: brain_auditor #353)
  - bar: RE-READ 2027-01-31 (~50d pace to n>=10): disable/narrow the bull override for pump-chain+ LONG ONLY IF ALL: (i) overr...
  - progress: —
  - if silent: NO CHANGE — override stays if any limb unmet at read

## 📅 CALENDAR — every dated open item, date-ordered
- 2026-12-12 [T-1]: amplify-maker-entry-short-only-pilot, amplify-prearm-deadline-20m-shadow, amplify-jup-long-blocked-clonehunt-normal, exitstack-leg2-loss-size-read, eval-long-slope4h-chase-block
- 2026-12-13 [T-2]: be-arm-peak-structural-read, atr-trend-exit-flip-review
- 2026-12-14 [T-3]: hotset-pin-approved-shadow, amplify-rider-extreme-clonehunt, arm-addon-pyramid-shadow, amplify-weekly-why-not-2026-12-10, pg-netted-position-double-count
- 2026-12-15 [T-4]: linreg-fade-storm-admission-shadow, amplify-ugb-bypass-hole, amplify-mfe-giveback-armed-lossers-scope, amplify-feevictim-maker-rescore, amplify-atp-normal-long-cell-watch, watch-pcplus-extreme-long-readd, long-mix-recheck
- 2026-12-16 [T-5]: amplify-bbsqueeze-high-long-cell-watch
- 2026-12-17 [T-6]: jup-trail-atr-arm-shadow
- 2026-12-18 [T-7]: long-btc-trans-shadow
- 2026-12-19 [T-8]: win-side-capture-shadow, amplify-capture-leaderboard-giveback, monitor-bbsqueeze-long-after-reband, amplify-long-maker-scoped-fill-walk
- 2026-12-20 [T-9]: monitor-r2v2-extreme-cell, atrws-block-counterfactual-read
- 2026-12-23 [T-12]: amplify-jup-normal-long-cell-remeasure
- 2026-12-24 [T-13]: monitor-warrior-chop-neverarmed, amplify-aitrader-extreme-short-early
- 2027-01-20 [T-40]: amplify-structure-flip-early-exit
- 2027-01-31 [T-51]: pc-rsi-override-leak

## ⚠️ OPEN WITHOUT DEADLINE (1) — add one or they never fire a packet
- `long-bias-above-shadow` (owner: ?) — —

## ✅ DONE / REVERTED (160)
flip-contrarian-pc, trial-coupled-cutsloser-sl, eval-midband-long-4564, gate-shadow, shadow-trader-bypass, expiry-t5-shadow, mfe-cut-arm-be, relative-regime, rr-engine-shadow, chase-ratio, ichimoku-dampen-flooradmit, volmom-volbreak, tc-temporal-confluence, mom-filter-shadow, acceleration-threshold, wyckoff-shadow, ai-trader-extreme-shadow, oscillator-shadow, bb-tat-shadow, db-mirror-0byte, escalation-17, ugb-pt-045, disposition-cadence-revert, fade-ctx-exempt, winner-cell-size-125, bb-squeeze-hml-entry-profile, amplify-weekly-mandate, fade-volgate-split-analysis, fade-btc-crash-postflip, storm-confl-waiver, storm-readiness-packet, signal-zombie-purge, momentum-cache-regime-coverage, pump-detect-ceiling-mismatch, override-vs-ceiling-contradiction, ichimoku-short-solo-counterfactual, jup-yolo-regime-review, amplify-winner-cell-mult-150, amplify-jup-short-walk, atrtrail-clip-12, reentry-study, chase-move-shadow, conf-filter-parity-split, ichimoku-bypass-lowjoin-ticket, stop-asymmetry-highwr, short-relax-shadow-study, pump-chain-plus-weight-kill-review, trial-wider-sl, trial-extended-time, watch-contrarian-live, gate-shadow-capture-coverage-fix, candle-collector-coverage-audit, stop-tighten-enforce-eval, amplify-grind-breakout-deploy, amplify-pc-fade-cell-split, amplify-stop-tighten-probe-080, jup-hml-shadow-065-050, jup-trail-shadow-1xatr, jup-atrsl-shadow-parity, short-regime-exempt-shadow, flip1-bear-override-reshadow, ichimoku-short-pause, rsi-ceiling-75-live, bear-single-source-shadow, volgate-short-exempt-shadow, maxxed-short-exempt-shadow, gate-shadow-dedup-convention, long-bypass-regime-shadow, short-shadow-join-builder, timer-cadence-recheck, harvest-ship-2026-11-04, amplify-xmirror-giveback, daily-fill-cap-brake, amplify-vb-high-short-clonehunt, amplify-jup-short-high-cell, amplify-ema300-underdeploy, amplify-bbsqueeze-chop-exempt, jup-cluster-gate, jup-anti-chase, jup-pro-selection, btc-standalone-deny-shadow, setup-recall-shadow, linreg-fade-fill-funnel, amplify-bbsqueeze-warrior-uninert, amplify-bbsqueeze-neutral-exempt, atr-trend-accel-shadow, amplify-prearm-breakeven-lock, amplify-cell-conf-tilt-floorproof, dailyfillcap-identity-verify, amplify-bbsqueeze-module-rsi-reband, amplify-stoptighten-scope-widen, amplify-winner-cell-drop-pcplus, stop-tighten-slippage-column, hml-vol-atr-mult-shadow, amplify-atr-trend-short-cell-watch, amplify-tat-neverarmed-age-widen, amplify-atr-trend-short-clonehunt, amplify-ugb-bypass-armgap, amplify-jup-long-flat-cell, amplify-grind-breakout-underdeploy, pc-plus-weight-monitor, amplify-linregfade-volgate-admit, compaction-stale-trend-band-eval, exitstack-day-kpi-1114, amplify-vb-high-short-underdeploy, amplify-warrior-sr-normal-long, watch-pc-flip-demote-55, amplify-slope-jup-short-exempt, amplify-r2v2-long3-clonehunt, amplify-pcv6-extreme-short-cell, amplify-short-rsi-hard-ceiling-85-walk, floor-admit-same-sign-verdict, amplify-ai-trader-pending-normal-short-btc-cell, tape-at-long-remeasure-1129, amplify-pcfade-windowfix-repromote-review, long-rsi-floor30-shadow, hl-copy-plus-shadow, amplify-pumpchain-normal-short-early, kill-line-shadow-enforce, amplify-rider-fade-threshold-walk, amplify-jup-long-blocked-clonehunt, stop-family-entry-filter-shadow, ai-trader-pending-tag-split, gate-interaction-cross-tab, brake-counterfactual-shadow, other-gate-short-withhold-review, regime-gate-tension-check, amplify-longbypass-dual-basis-reconcile, amplify-maker-entry-fill-walk, amplify-ema300-breakthrough-underdeploy, prearm-enforce-day7-read, tp-vs-trail-shadow, prearm-band-lower-candle-oos, goal-metric-restructure, post822-payoff-regrouping, winner-side-protection-review, kpi-framework-formal, r2-drawdown-tier-wiring, arm-rate-control-tower, amplify-rider-extreme-long-cell, amplify-vbo-short-killreview, amplify-atp-short-normal-cell, entry-hl-entry-invariant, regime-conf-extreme-revert-read, regime-conf-high-first-read, atr-trend-minus-extreme-cell-read, pc-plus-weight-monitor-2, high-long-displacement-read, rr-engine-short-relax-remeasure, amplify-grindbreakout-short-knife-exempt, eval-long-z-midband-1-2, peak-source-divergence-neverarmed, zscore-long-gate-deadcode, amplify-gatesearm-profile-clonehunt, eval-manualsl-giveback-census, amplify-why-not-2026-12-02, kill-line-shadow-enforce-n10, round-anchor-7d-review-1128, continuum-removal-ratify-20261204, amplify-rider-high-widen-counterfactual

---
freshness: FRESH | registry mtime: 2026-12-11T12:48:53+00:00 | prev tower render: 2026-12-11T08:44:16+00:00 | last run: 0 packet(s), 0 entry error(s)
