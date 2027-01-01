# CONTROL TOWER — shadows, trials, decision calendar
generated 2027-01-01T20:58:43.917043+00:00 by scripts/shadow_disposition.py (daily 08:15 + on any registry change via hermes-shadow-disposition.path) — REGENERATED FILE, do not hand-edit (edit data/shadow_disposition.json)
17 open / 217 done / 245 registry entries

## 🔴 OVERDUE — default packet issued; override needs decision + evidence within 24h (2)
- 2026-12-31 [OVERDUE 1d] `hotset-pin-approved-shadow` (owner: CEO)
  - bar: baseline fell-out=42/day longs; after pin enable: fell-out longs <10/24h AND long APPROVED→EXECUTED >=8/day (vs 2-3 n...
  - progress: —
  - if silent: stay pinned-off
- 2026-12-31 [OVERDUE 1d] `exec-reconcile-orphan-closes` (owner: decider_run/brain.py execution path + hl-sync-guardian owner (joint))
  - bar: SHIP only if: (i) 7d orphan-closes == 0 after fix; (ii) 0 false-adopts (adopted rows must carry a real signal, not gu...
  - progress: —
  - if silent: NO CHANGE — monitor orphan count daily; escalate if >5/24h again

## 🟡 DUE ≤7d (8)
- 2027-01-04 [T-3] `pnl-usdt-hl-backfill-clobber` (owner: ?)
  - bar: —
  - progress: —
  - if silent: —
- 2027-01-04 [T-3] `prearmed-knife-band-ceo-question` (owner: CEO)
  - bar: CEO question only — restore hard knife floor (35) on --prearmed while keeping soft floor (45) skipped? SHIP only if C...
  - progress: —
  - if silent: NO CHANGE — CEO ruling stands unless CEO reopens
- 2027-01-04 [T-3] `kill4-refill-composition` (owner: brain_auditor)
  - bar: READ at 2027-01-04 over post-kill window (>=12-28 04:59Z): (i) 7d-net-negative signal map vs PRE-KILL BASELINE below ...
  - progress: —
  - if silent: NO CHANGE — measurement only; feeds the standing kill-vacuum 3/3 CEO escalation
- 2027-01-04 [T-3] `amplify-atrtrend-long-blocked-clonehunt` (owner: brain_auditor)
  - bar: —
  - progress: —
  - if silent: —
- 2027-01-04 [T-3] `atrtrend-plus-tat-candle-walk` (owner: ?)
  - bar: —
  - progress: —
  - if silent: —
- 2027-01-08 [T-7] `win-side-capture-shadow` (owner: CEO)
  - bar: MFE_EXIT_GIVEBACK_PCT 0.30→0.20 and/or PM_TRAIL_DISTANCE_PCT 0.002→0.003 SHADOW: prove no ATR-SL race first — constan...
  - progress: —
  - if silent: no change (winners capture 56.7% of MFE price today)
- 2027-01-08 [T-7] `amplify-capture-leaderboard-giveback` (owner: brain_auditor #287 AMPLIFY (weekly emit))
  - bar: BLOCKED until win-side-capture-shadow reaches its 11-25 read bar (n>=40 distinct trade_ids AND pace >= +$0.10/day AND...
  - progress: —
  - if silent: NO CHANGE — global win-capture still collecting; this entry cannot fire before 11-25
- 2027-01-08 [T-7] `amplify-continuation-high-long-clonehunt` (owner: brain_auditor)
  - bar: Live proposal ONLY if candle-walk counterfactual clears BOTH: net >= +$1.00/30d AND fk <= 15%, with n>=15 walked setu...
  - progress: —
  - if silent: NO-SHIP unless bars met — conservative default per suggestion-quality rules

## 📅 DUE 8–14d (5)
- 2027-01-10 [T-9] `atrws-long-mirror-n20` (owner: ?)
  - bar: —
  - progress: —
  - if silent: —
- 2027-01-11 [T-10] `jup-long-reach-killwatch` (owner: brain_auditor)
  - bar: RE-MEASURE at n>=40 LONG (14d): KILL-EVAL CANDIDATE only if ALL: (i) reach <50%; (ii) net pnl_usdt < 0; (iii) armed/u...
  - progress: —
  - if silent: MONITOR — no change until n>=40
- 2027-01-11 [T-10] `amplify-jup-normal-long-blocked-clonehunt` (owner: brain_auditor)
  - bar: Live proposal ONLY if candle-walk counterfactual clears BOTH: net >= +$0.50/30d AND fk <= 15%, with n>=15 walked setu...
  - progress: —
  - if silent: NO-SHIP unless bars met — conservative default; materiality bar unmet today
- 2027-01-14 [T-13] `amplify-jup-short-breadth-rerun` (owner: ?)
  - bar: —
  - progress: —
  - if silent: —
- 2027-01-15 [T-14] `arm-be-go-refresh-2027-01` (owner: brain_auditor #472)
  - bar: —
  - progress: —
  - if silent: —

## LATER (>14d) (2)
- 2027-01-20 [T-19] `amplify-structure-flip-early-exit` (owner: brain_auditor)
  - bar: SHIP only if 14d 1m-candle walk on never-armed losers: n>=30 decided AND net delta >= +$2.00 pnl_usdt (UNITS GUARD — ...
  - progress: —
  - if silent: NO SHIP (default) — log-only shadow first, zero behavior
- 2027-01-31 [T-30] `pc-rsi-override-leak` (owner: brain_auditor #353)
  - bar: RE-READ 2027-01-31 (~50d pace to n>=10): disable/narrow the bull override for pump-chain+ LONG ONLY IF ALL: (i) overr...
  - progress: —
  - if silent: NO CHANGE — override stays if any limb unmet at read

## 📅 CALENDAR — every dated open item, date-ordered
- 2026-12-31 [OVERDUE 1d]: hotset-pin-approved-shadow, exec-reconcile-orphan-closes
- 2027-01-04 [T-3]: pnl-usdt-hl-backfill-clobber, prearmed-knife-band-ceo-question, kill4-refill-composition, amplify-atrtrend-long-blocked-clonehunt, atrtrend-plus-tat-candle-walk
- 2027-01-08 [T-7]: win-side-capture-shadow, amplify-capture-leaderboard-giveback, amplify-continuation-high-long-clonehunt
- 2027-01-10 [T-9]: atrws-long-mirror-n20
- 2027-01-11 [T-10]: jup-long-reach-killwatch, amplify-jup-normal-long-blocked-clonehunt
- 2027-01-14 [T-13]: amplify-jup-short-breadth-rerun
- 2027-01-15 [T-14]: arm-be-go-refresh-2027-01
- 2027-01-20 [T-19]: amplify-structure-flip-early-exit
- 2027-01-31 [T-30]: pc-rsi-override-leak

## ✅ DONE / REVERTED (217)
flip-contrarian-pc, trial-coupled-cutsloser-sl, eval-midband-long-4564, gate-shadow, shadow-trader-bypass, expiry-t5-shadow, mfe-cut-arm-be, relative-regime, rr-engine-shadow, chase-ratio, ichimoku-dampen-flooradmit, volmom-volbreak, tc-temporal-confluence, mom-filter-shadow, acceleration-threshold, wyckoff-shadow, ai-trader-extreme-shadow, oscillator-shadow, bb-tat-shadow, db-mirror-0byte, escalation-17, ugb-pt-045, disposition-cadence-revert, fade-ctx-exempt, winner-cell-size-125, bb-squeeze-hml-entry-profile, amplify-weekly-mandate, fade-volgate-split-analysis, fade-btc-crash-postflip, storm-confl-waiver, linreg-fade-storm-admission-shadow, storm-readiness-packet, signal-zombie-purge, momentum-cache-regime-coverage, pump-detect-ceiling-mismatch, override-vs-ceiling-contradiction, ichimoku-short-solo-counterfactual, jup-yolo-regime-review, amplify-winner-cell-mult-150, amplify-jup-short-walk, atrtrail-clip-12, reentry-study, chase-move-shadow, conf-filter-parity-split, ichimoku-bypass-lowjoin-ticket, stop-asymmetry-highwr, short-relax-shadow-study, pump-chain-plus-weight-kill-review, trial-wider-sl, trial-extended-time, watch-contrarian-live, gate-shadow-capture-coverage-fix, candle-collector-coverage-audit, stop-tighten-enforce-eval, amplify-grind-breakout-deploy, amplify-pc-fade-cell-split, amplify-stop-tighten-probe-080, jup-hml-shadow-065-050, jup-trail-shadow-1xatr, jup-atrsl-shadow-parity, short-regime-exempt-shadow, flip1-bear-override-reshadow, ichimoku-short-pause, rsi-ceiling-75-live, bear-single-source-shadow, volgate-short-exempt-shadow, maxxed-short-exempt-shadow, gate-shadow-dedup-convention, long-bypass-regime-shadow, short-shadow-join-builder, timer-cadence-recheck, harvest-ship-2026-11-04, amplify-xmirror-giveback, daily-fill-cap-brake, amplify-ugb-bypass-hole, amplify-vb-high-short-clonehunt, amplify-jup-short-high-cell, amplify-ema300-underdeploy, amplify-bbsqueeze-chop-exempt, jup-cluster-gate, jup-anti-chase, jup-pro-selection, btc-standalone-deny-shadow, setup-recall-shadow, linreg-fade-fill-funnel, amplify-bbsqueeze-warrior-uninert, amplify-bbsqueeze-neutral-exempt, atr-trend-accel-shadow, amplify-prearm-breakeven-lock, amplify-cell-conf-tilt-floorproof, dailyfillcap-identity-verify, amplify-bbsqueeze-module-rsi-reband, amplify-stoptighten-scope-widen, amplify-winner-cell-drop-pcplus, stop-tighten-slippage-column, hml-vol-atr-mult-shadow, amplify-atr-trend-short-cell-watch, amplify-tat-neverarmed-age-widen, amplify-atr-trend-short-clonehunt, amplify-ugb-bypass-armgap, amplify-jup-long-flat-cell, amplify-grind-breakout-underdeploy, pc-plus-weight-monitor, amplify-linregfade-volgate-admit, compaction-stale-trend-band-eval, exitstack-day-kpi-1114, amplify-vb-high-short-underdeploy, amplify-warrior-sr-normal-long, watch-pc-flip-demote-55, amplify-slope-jup-short-exempt, amplify-r2v2-long3-clonehunt, amplify-pcv6-extreme-short-cell, amplify-short-rsi-hard-ceiling-85-walk, floor-admit-same-sign-verdict, amplify-ai-trader-pending-normal-short-btc-cell, tape-at-long-remeasure-1129, amplify-pcfade-windowfix-repromote-review, long-rsi-floor30-shadow, hl-copy-plus-shadow, amplify-pumpchain-normal-short-early, kill-line-shadow-enforce, amplify-rider-fade-threshold-walk, amplify-jup-long-blocked-clonehunt, stop-family-entry-filter-shadow, ai-trader-pending-tag-split, gate-interaction-cross-tab, brake-counterfactual-shadow, other-gate-short-withhold-review, regime-gate-tension-check, amplify-longbypass-dual-basis-reconcile, amplify-maker-entry-fill-walk, amplify-ema300-breakthrough-underdeploy, prearm-enforce-day7-read, tp-vs-trail-shadow, prearm-band-lower-candle-oos, goal-metric-restructure, post822-payoff-regrouping, winner-side-protection-review, kpi-framework-formal, r2-drawdown-tier-wiring, arm-rate-control-tower, amplify-rider-extreme-long-cell, amplify-vbo-short-killreview, amplify-atp-short-normal-cell, entry-hl-entry-invariant, amplify-mfe-giveback-armed-lossers-scope, regime-conf-extreme-revert-read, regime-conf-high-first-read, atr-trend-minus-extreme-cell-read, pc-plus-weight-monitor-2, jup-trail-atr-arm-shadow, high-long-displacement-read, amplify-feevictim-maker-rescore, be-arm-peak-structural-read, rr-engine-short-relax-remeasure, amplify-grindbreakout-short-knife-exempt, eval-long-z-midband-1-2, peak-source-divergence-neverarmed, amplify-maker-entry-short-only-pilot, zscore-long-gate-deadcode, monitor-r2v2-extreme-cell, amplify-gatesearm-profile-clonehunt, eval-manualsl-giveback-census, atrws-block-counterfactual-read, amplify-atp-normal-long-cell-watch, watch-pcplus-extreme-long-readd, amplify-why-not-2026-12-02, kill-line-shadow-enforce-n10, round-anchor-7d-review-1128, continuum-removal-ratify-20261204, amplify-jup-long-blocked-clonehunt-normal, monitor-bbsqueeze-long-after-reband, exitstack-leg2-loss-size-read, atr-trend-exit-flip-review, amplify-jup-normal-long-cell-remeasure, long-mix-recheck, eval-long-slope4h-chase-block, amplify-long-maker-scoped-fill-walk, amplify-rider-high-widen-counterfactual, long-bias-above-shadow, monitor-warrior-chop-neverarmed, pg-netted-position-double-count, long-btc-trans-shadow, amplify-aitrader-extreme-short-early, amplify-atr-trend-plus-normal-long-early, rider-high-vol-shadow, amplify-why-not-2026-12-14, postkill-kill-batch-2026-12-14, kill-vacuum-kpi, shadow-confirmation-entry-deferral, stall-stack-deadline-adjudication, amplify-confirmation-deferral-trigger-sweep, amplify-rider-long-clonehunt-reopen, amplify-bbsqueeze-rsi-reband-r2, ns1-goal-2026-12, postbatch-bleed-rulings-1217, amplify-why-not-2026-12-18, long-bias-above-enforce-first-read, amplify-bbsqueeze-high-long-clonehunt, phantom-allow-trail-lock-postship, amplify-grind-breakout-short-midband-walk, short-arm-gap-steer-refuted, amplify-unc-fam-tat-decision, amplify-continuation-high-long-early, amplify-volume-buildup-high-short-clonehunt, amplify-jup-short-blocked-clonehunt, eval-long-rsi-ceiling-70-remeasure, jup-payoff-exit-economics-answer, amplify-why-not-2026-12-21, breaker-escalation-clock, btc-pump-rider-hold, pump-chain-family-kill-2026-12-21, sol-jup-block-2026-12-21, kill-bbsqueeze-long-remeasure, jup-tat-shadow-oos-read, microtrade-churn-verdict-1228, amplify-weekly-2026-12-28

---
freshness: FRESH | registry mtime: 2027-01-01T20:58:43+00:00 | prev tower render: 2027-01-01T08:15:00+00:00 | last run: 0 packet(s), 0 entry error(s)
