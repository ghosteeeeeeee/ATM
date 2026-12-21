# CONTROL TOWER — shadows, trials, decision calendar
generated 2026-12-21T15:45:26.835756+00:00 by scripts/shadow_disposition.py (daily 08:15 + on any registry change via hermes-shadow-disposition.path) — REGENERATED FILE, do not hand-edit (edit data/shadow_disposition.json)
26 open / 193 done / 228 registry entries

## 🟠 DUE ≤24h (2)
- 2026-12-22 [T-1] `kill-vacuum-kpi` (owner: brain_auditor)
  - bar: After each signal kill, measure whether ANY other signal's 7d net refill >= -$0.50 in the 7 days post-kill (ex the ki...
  - progress: —
  - if silent: report-only KPI, no behavior
- 2026-12-22 [T-1] `amplify-confirmation-deferral-trigger-sweep` (owner: brain_auditor)
  - bar: Same 4 pre-registered bars as parent shadow-confirmation-entry-deferral, NEVER edited post-data: (i) arm delta >= +15...
  - progress: —
  - if silent: NO SHIP — parent stays open for its 12-22 fresh-window read regardless; sweep outcome does not block it

## 🟡 DUE ≤7d (21)
- 2026-12-23 [T-2] `amplify-jup-normal-long-cell-remeasure` (owner: ?)
  - bar: PROMOTE into WINNER_CELLS_VALIDATED only if ALL at re-read: (i) n>=20; (ii) 30d net-of-fee >= +$0.50; (iii) 2/3 posit...
  - progress: —
  - if silent: NO-SHIP — n=13 < 20 promote bar; SOL 69% concentration caveat stands; mult axis inert anyway (WINNER_CELL_SIZE_MULT=1.0)
- 2026-12-24 [T-3] `amplify-maker-entry-short-only-pilot` (owner: ?)
  - bar: SHIP (enforce) only if ALL: (i) shadow leg >=30 decided SHORT ALO would-fills with 3m fill >=80%; (ii) fee save >= +$...
  - progress: —
  - if silent: —
- 2026-12-24 [T-3] `amplify-aitrader-extreme-short-early` (owner: ?)
  - bar: SHIP only if: (i) n>=15 with net/trade still > $0.0185; (ii) >=1 non-BTC token in cohort with same-sign; (iii) 7d/14d...
  - progress: —
  - if silent: NO SHIP — n=8 < 20 and 8/8 single-token BTC; CEO domain (ai-trader). Default fires unless non-BTC clone evidence arri...
- 2026-12-24 [T-3] `exec-reconcile-orphan-closes` (owner: decider_run/brain.py execution path + hl-sync-guardian owner (joint))
  - bar: SHIP only if: (i) 7d orphan-closes == 0 after fix; (ii) 0 false-adopts (adopted rows must carry a real signal, not gu...
  - progress: —
  - if silent: NO CHANGE — monitor orphan count daily; escalate if >5/24h again
- 2026-12-24 [T-3] `amplify-rider-long-clonehunt-reopen` (owner: brain_auditor)
  - bar: Parent bars UNCHANGED: (i) tok_n>=50 on PRIMARY fwd_4h dedup gate|token|direction|UTC-day; (ii) split-half SAME-SIGN;...
  - progress: —
  - if silent: —
- 2026-12-24 [T-3] `long-bias-above-enforce-first-read` (owner: brain_auditor #396)
  - bar: Read when post-ship blocked events n>=10 OR at deadline 12-24, whichever first: KEEP enforce if blocked cohort forwar...
  - progress: —
  - if silent: —
- 2026-12-25 [T-4] `win-side-capture-shadow` (owner: CEO)
  - bar: MFE_EXIT_GIVEBACK_PCT 0.30→0.20 and/or PM_TRAIL_DISTANCE_PCT 0.002→0.003 SHADOW: prove no ATR-SL race first — constan...
  - progress: —
  - if silent: no change (winners capture 56.7% of MFE price today)
- 2026-12-25 [T-4] `amplify-capture-leaderboard-giveback` (owner: brain_auditor #287 AMPLIFY (weekly emit))
  - bar: BLOCKED until win-side-capture-shadow reaches its 11-25 read bar (n>=40 distinct trade_ids AND pace >= +$0.10/day AND...
  - progress: —
  - if silent: NO CHANGE — global win-capture still collecting; this entry cannot fire before 11-25
- 2026-12-25 [T-4] `amplify-bbsqueeze-high-long-clonehunt` (owner: ?)
  - bar: SHIP a clone-hunt finding only if: (i) >=20 gate_shadow/compaction-blocked bb-squeeze+ HIGH LONG setups found in 30d;...
  - progress: —
  - if silent: —
- 2026-12-25 [T-4] `phantom-allow-trail-lock-postship` (owner: ?)
  - bar: —
  - progress: —
  - if silent: —
- 2026-12-26 [T-5] `be-arm-peak-structural-read` (owner: brain_auditor #306 (gap-fill: registry had zero entries mentioning BE_ARM_PEAK_PCT))
  - bar: READ at day-7 (2026-11-29) and day-14 (2026-12-06). TRIGGER a revert review (BE_ARM_PEAK_PCT 0.025 -> 0.004, the code...
  - progress: —
  - if silent: NO CHANGE — monitor. Reverting a CEO 4-day-old ruling on n=6 would repeat the small-n pattern this prompt bans.
- 2026-12-26 [T-5] `amplify-grind-breakout-short-midband-walk` (owner: ?)
  - bar: SHIP only if ALL: (i) decided blocked-cohort n>=20 on 1m candle walk; (ii) walk net pnl_usdt >= +$1.00/30d UNITS GUAR...
  - progress: —
  - if silent: NO-SHIP — walk only; SHORT midband block exists for a reason (BANANA SHORT lesson) and shadow rows are mostly Oct-Nov...
- 2026-12-26 [T-5] `amplify-unc-fam-tat-decision` (owner: brain_auditor weekly AMPLIFY)
  - bar: AT DEADLINE 12-26, re-run analysis/tat_unc_fam_detail_2026-12-19.py on a fresh window. SHIP-TO-SHADOW (build one cons...
  - progress: —
  - if silent: NO SHIP (status quo) — no code this run; the entry is the pre-registration
- 2026-12-26 [T-5] `pc-short-giveback-watch` (owner: ?)
  - bar: Act only if ALL: (i) 60d pc- SHORT n>=15; (ii) exit-race telemetry (see creative #1) shows rr_trail should have fired...
  - progress: —
  - if silent: MONITOR / NO CHANGE — n=11 pc- SHORT closes in 60d (bar is n>=15); RSI entry routing prior art exhausted (PUMP_CHAIN_...
- 2026-12-26 [T-5] `amplify-continuation-high-long-early` (owner: brain_auditor weekly AMPLIFY)
  - bar: SHIP only if ALL: (i) clone-hunt blocked-cohort decided n>=15 on 1m candle walk; (ii) walk net pnl_usdt >= +$1.00/30d...
  - progress: —
  - if silent: —
- 2026-12-27 [T-6] `amplify-volume-buildup-high-short-clonehunt` (owner: ?)
  - bar: SHIP a clone-hunt finding only if: (i) >=20 HIGH-regime volume-buildup- blocked setups are walkable on 1m candles wit...
  - progress: —
  - if silent: —
- 2026-12-27 [T-6] `eval-long-rsi-ceiling-70-remeasure` (owner: ?)
  - bar: —
  - progress: —
  - if silent: —
- 2026-12-27 [T-6] `btc-pump-rider-hold` (owner: CEO)
  - bar: HOLD stands: post-12-17 slice 12T -0.28, net-WR 66.7% > 55 => revert clock NOT tripped (net limb ok, control other-LO...
  - progress: —
  - if silent: HOLD (boost 1.5 pin stays)
- 2026-12-28 [T-7] `hotset-pin-approved-shadow` (owner: CEO)
  - bar: baseline fell-out=42/day longs; after pin enable: fell-out longs <10/24h AND long APPROVED→EXECUTED >=8/day (vs 2-3 n...
  - progress: —
  - if silent: stay pinned-off
- 2026-12-28 [T-7] `amplify-jup-short-blocked-clonehunt` (owner: ?)
  - bar: —
  - progress: —
  - if silent: —
- 2026-12-28 [T-7] `breaker-escalation-clock` (owner: CEO+T)
  - bar: If NS1 (7d) still < -0.010 at the 7-day read (2026-12-28) after the targeted package (prearm re-GO, deferral producer...
  - progress: —
  - if silent: continue targeted package until the 7d read

## LATER (>14d) (2)
- 2027-01-20 [T-30] `amplify-structure-flip-early-exit` (owner: brain_auditor)
  - bar: SHIP only if 14d 1m-candle walk on never-armed losers: n>=30 decided AND net delta >= +$2.00 pnl_usdt (UNITS GUARD — ...
  - progress: —
  - if silent: NO SHIP (default) — log-only shadow first, zero behavior
- 2027-01-31 [T-41] `pc-rsi-override-leak` (owner: brain_auditor #353)
  - bar: RE-READ 2027-01-31 (~50d pace to n>=10): disable/narrow the bull override for pump-chain+ LONG ONLY IF ALL: (i) overr...
  - progress: —
  - if silent: NO CHANGE — override stays if any limb unmet at read

## 📅 CALENDAR — every dated open item, date-ordered
- 2026-12-22 [T-1]: kill-vacuum-kpi, amplify-confirmation-deferral-trigger-sweep
- 2026-12-23 [T-2]: amplify-jup-normal-long-cell-remeasure
- 2026-12-24 [T-3]: amplify-maker-entry-short-only-pilot, amplify-aitrader-extreme-short-early, exec-reconcile-orphan-closes, amplify-rider-long-clonehunt-reopen, long-bias-above-enforce-first-read
- 2026-12-25 [T-4]: win-side-capture-shadow, amplify-capture-leaderboard-giveback, amplify-bbsqueeze-high-long-clonehunt, phantom-allow-trail-lock-postship
- 2026-12-26 [T-5]: be-arm-peak-structural-read, amplify-grind-breakout-short-midband-walk, amplify-unc-fam-tat-decision, pc-short-giveback-watch, amplify-continuation-high-long-early
- 2026-12-27 [T-6]: amplify-volume-buildup-high-short-clonehunt, eval-long-rsi-ceiling-70-remeasure, btc-pump-rider-hold
- 2026-12-28 [T-7]: hotset-pin-approved-shadow, amplify-jup-short-blocked-clonehunt, breaker-escalation-clock
- 2027-01-20 [T-30]: amplify-structure-flip-early-exit
- 2027-01-31 [T-41]: pc-rsi-override-leak

## ⚠️ OPEN WITHOUT DEADLINE (1) — add one or they never fire a packet
- `shadow-confirmation-entry-deferral` (owner: ?) — —

## ✅ DONE / REVERTED (193)
flip-contrarian-pc, trial-coupled-cutsloser-sl, eval-midband-long-4564, gate-shadow, shadow-trader-bypass, expiry-t5-shadow, mfe-cut-arm-be, relative-regime, rr-engine-shadow, chase-ratio, ichimoku-dampen-flooradmit, volmom-volbreak, tc-temporal-confluence, mom-filter-shadow, acceleration-threshold, wyckoff-shadow, ai-trader-extreme-shadow, oscillator-shadow, bb-tat-shadow, db-mirror-0byte, escalation-17, ugb-pt-045, disposition-cadence-revert, fade-ctx-exempt, winner-cell-size-125, bb-squeeze-hml-entry-profile, amplify-weekly-mandate, fade-volgate-split-analysis, fade-btc-crash-postflip, storm-confl-waiver, linreg-fade-storm-admission-shadow, storm-readiness-packet, signal-zombie-purge, momentum-cache-regime-coverage, pump-detect-ceiling-mismatch, override-vs-ceiling-contradiction, ichimoku-short-solo-counterfactual, jup-yolo-regime-review, amplify-winner-cell-mult-150, amplify-jup-short-walk, atrtrail-clip-12, reentry-study, chase-move-shadow, conf-filter-parity-split, ichimoku-bypass-lowjoin-ticket, stop-asymmetry-highwr, short-relax-shadow-study, pump-chain-plus-weight-kill-review, trial-wider-sl, trial-extended-time, watch-contrarian-live, gate-shadow-capture-coverage-fix, candle-collector-coverage-audit, stop-tighten-enforce-eval, amplify-grind-breakout-deploy, amplify-pc-fade-cell-split, amplify-stop-tighten-probe-080, jup-hml-shadow-065-050, jup-trail-shadow-1xatr, jup-atrsl-shadow-parity, short-regime-exempt-shadow, flip1-bear-override-reshadow, ichimoku-short-pause, rsi-ceiling-75-live, bear-single-source-shadow, volgate-short-exempt-shadow, maxxed-short-exempt-shadow, gate-shadow-dedup-convention, long-bypass-regime-shadow, short-shadow-join-builder, timer-cadence-recheck, harvest-ship-2026-11-04, amplify-xmirror-giveback, daily-fill-cap-brake, amplify-ugb-bypass-hole, amplify-vb-high-short-clonehunt, amplify-jup-short-high-cell, amplify-ema300-underdeploy, amplify-bbsqueeze-chop-exempt, jup-cluster-gate, jup-anti-chase, jup-pro-selection, btc-standalone-deny-shadow, setup-recall-shadow, linreg-fade-fill-funnel, amplify-bbsqueeze-warrior-uninert, amplify-bbsqueeze-neutral-exempt, atr-trend-accel-shadow, amplify-prearm-breakeven-lock, amplify-cell-conf-tilt-floorproof, dailyfillcap-identity-verify, amplify-bbsqueeze-module-rsi-reband, amplify-stoptighten-scope-widen, amplify-winner-cell-drop-pcplus, stop-tighten-slippage-column, hml-vol-atr-mult-shadow, amplify-atr-trend-short-cell-watch, amplify-tat-neverarmed-age-widen, amplify-atr-trend-short-clonehunt, amplify-ugb-bypass-armgap, amplify-jup-long-flat-cell, amplify-grind-breakout-underdeploy, pc-plus-weight-monitor, amplify-linregfade-volgate-admit, compaction-stale-trend-band-eval, exitstack-day-kpi-1114, amplify-vb-high-short-underdeploy, amplify-warrior-sr-normal-long, watch-pc-flip-demote-55, amplify-slope-jup-short-exempt, amplify-r2v2-long3-clonehunt, amplify-pcv6-extreme-short-cell, amplify-short-rsi-hard-ceiling-85-walk, floor-admit-same-sign-verdict, amplify-ai-trader-pending-normal-short-btc-cell, tape-at-long-remeasure-1129, amplify-pcfade-windowfix-repromote-review, long-rsi-floor30-shadow, hl-copy-plus-shadow, amplify-pumpchain-normal-short-early, kill-line-shadow-enforce, amplify-rider-fade-threshold-walk, amplify-jup-long-blocked-clonehunt, stop-family-entry-filter-shadow, ai-trader-pending-tag-split, gate-interaction-cross-tab, brake-counterfactual-shadow, other-gate-short-withhold-review, regime-gate-tension-check, amplify-longbypass-dual-basis-reconcile, amplify-maker-entry-fill-walk, amplify-ema300-breakthrough-underdeploy, prearm-enforce-day7-read, tp-vs-trail-shadow, prearm-band-lower-candle-oos, goal-metric-restructure, post822-payoff-regrouping, winner-side-protection-review, kpi-framework-formal, r2-drawdown-tier-wiring, arm-rate-control-tower, amplify-rider-extreme-long-cell, amplify-vbo-short-killreview, amplify-atp-short-normal-cell, entry-hl-entry-invariant, amplify-mfe-giveback-armed-lossers-scope, regime-conf-extreme-revert-read, regime-conf-high-first-read, atr-trend-minus-extreme-cell-read, pc-plus-weight-monitor-2, jup-trail-atr-arm-shadow, high-long-displacement-read, amplify-feevictim-maker-rescore, rr-engine-short-relax-remeasure, amplify-grindbreakout-short-knife-exempt, eval-long-z-midband-1-2, peak-source-divergence-neverarmed, zscore-long-gate-deadcode, monitor-r2v2-extreme-cell, amplify-gatesearm-profile-clonehunt, eval-manualsl-giveback-census, atrws-block-counterfactual-read, amplify-atp-normal-long-cell-watch, watch-pcplus-extreme-long-readd, amplify-why-not-2026-12-02, kill-line-shadow-enforce-n10, round-anchor-7d-review-1128, continuum-removal-ratify-20261204, amplify-jup-long-blocked-clonehunt-normal, monitor-bbsqueeze-long-after-reband, exitstack-leg2-loss-size-read, atr-trend-exit-flip-review, long-mix-recheck, eval-long-slope4h-chase-block, amplify-long-maker-scoped-fill-walk, amplify-rider-high-widen-counterfactual, long-bias-above-shadow, monitor-warrior-chop-neverarmed, pg-netted-position-double-count, long-btc-trans-shadow, amplify-atr-trend-plus-normal-long-early, rider-high-vol-shadow, amplify-why-not-2026-12-14, postkill-kill-batch-2026-12-14, stall-stack-deadline-adjudication, amplify-bbsqueeze-rsi-reband-r2, ns1-goal-2026-12, postbatch-bleed-rulings-1217, amplify-why-not-2026-12-18, short-arm-gap-steer-refuted, jup-payoff-exit-economics-answer, amplify-why-not-2026-12-21, pump-chain-family-kill-2026-12-21

---
freshness: FRESH | registry mtime: 2026-12-21T15:45:26+00:00 | prev tower render: 2026-12-21T08:15:00+00:00 | last run: 0 packet(s), 0 entry error(s)
