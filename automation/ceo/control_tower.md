# CONTROL TOWER — shadows, trials, decision calendar
generated 2026-11-30T00:54:25.893511+00:00 by scripts/shadow_disposition.py (daily 08:15 + on any registry change via hermes-shadow-disposition.path) — REGENERATED FILE, do not hand-edit (edit data/shadow_disposition.json)
40 open / 133 done / 173 registry entries

## 🟠 DUE ≤24h (8)
- 2026-12-01 [T-1] `linreg-fade-storm-admission-shadow` (owner: CEO)
  - bar: pre-registered band for linreg-fade- (a SHORT family whose RSI runs 25-50 in dumps — floor kills it at <45): shadow w...
  - progress: —
  - if silent: stay blocked (floor holds)
- 2026-12-01 [T-1] `jup-atrsl-shadow-parity` (owner: T fix + CEO shadow-first order honored (11-02 order: shadow → OOS → widen))
  - bar: CORRECTED (#315): FIRST line per distinct trade_id vs expected_placement_sl = min(fix_sl, STOP_TIGHTEN_MAX_PRICE_PCT=...
  - progress: —
  - if silent: KEEP SHADOW (parity monitor) → auto-KILL on 14d zero-diff
- 2026-12-01 [T-1] `win-side-capture-shadow` (owner: CEO)
  - bar: MFE_EXIT_GIVEBACK_PCT 0.30→0.20 and/or PM_TRAIL_DISTANCE_PCT 0.002→0.003 SHADOW: prove no ATR-SL race first — constan...
  - progress: —
  - if silent: no change (winners capture 56.7% of MFE price today)
- 2026-12-01 [T-1] `hotset-pin-approved-shadow` (owner: CEO)
  - bar: baseline fell-out=42/day longs; after pin enable: fell-out longs <10/24h AND long APPROVED→EXECUTED >=8/day (vs 2-3 n...
  - progress: —
  - if silent: stay pinned-off
- 2026-12-01 [T-1] `amplify-capture-leaderboard-giveback` (owner: brain_auditor #287 AMPLIFY (weekly emit))
  - bar: BLOCKED until win-side-capture-shadow reaches its 11-25 read bar (n>=40 distinct trade_ids AND pace >= +$0.10/day AND...
  - progress: —
  - if silent: NO CHANGE — global win-capture still collecting; this entry cannot fire before 11-25
- 2026-12-01 [T-1] `prearm-band-lower-candle-oos` (owner: brain_auditor)
  - bar: candle-OOS net >= +1.00/14d in pnl_usdt UNITS (guard #193 landmine) AND fk<20% AND 30d same-sign; default NO SHIP
  - progress: —
  - if silent: NO SHIP if bar unmet at 12-01 read
- 2026-12-01 [T-1] `amplify-stale-block-bleed5` (owner: brain_auditor #295 weekly AMPLIFY emit)
  - bar: SHADOW first: log [STALE-BLOCK-SHADOW] would-block lines (zero behavior) at detect for the 5 signals when is_stale=tr...
  - progress: —
  - if silent: —
- 2026-12-01 [T-1] `amplify-atrtrend-short-tat-shadow` (owner: ?)
  - bar: CF bar if ever enforcing: n>=15 fires, net save >= +$1.00/14d, fk <20% of armed winners, both halves same-sign. Defau...
  - progress: —
  - if silent: —

## 🟡 DUE ≤7d (20)
- 2026-12-02 [T-2] `watch-contrarian-live` (owner: main-session)
  - bar: >= 1 REAL fade trade (pc- LONG open since started) + Z-FLIP conversion check at the 11-03 dispo
  - progress: 38 vs >=1 real fade trades (pc- LONG opens since started) — OK
  - if silent: report-only: if still 0 real trades at deadline, either extend watch 7d with evidence or disable CONTRARIAN_LIVE_PREF...
- 2026-12-02 [T-2] `amplify-pcfade-windowfix-repromote-review` (owner: brain_auditor weekly AMPLIFY + CEO/T sign-off (CONTRARIAN_LIVE is a live flag))
  - bar: ALL bars before ANY live action: (i) corrected pc- overall flip-WR >=58 at the 11-18 read AND both halves same-sign; ...
  - progress: —
  - if silent: —
- 2026-12-02 [T-2] `amplify-pumpchain-normal-short-early` (owner: brain_auditor weekly AMPLIFY run #274)
  - bar: SHIP only if ALL: (i) PG cell n>=10 decided AND net pnl_usdt > 0 (units guard); (ii) 7d/14d/30d same-sign; (iii) fk <...
  - progress: —
  - if silent: NO CHANGE — early monitor only; log why-not at deadline if n stays <10
- 2026-12-03 [T-3] `amplify-linregfade-volgate-admit` (owner: brain_auditor weekly AMPLIFY run #253)
  - bar: ENFORCE admit 'linreg-fade-','linreg_fade_short' to REGIME_SIGNALS['NORMAL'] ONLY IF at read time: (i) killed-EXEC 30...
  - progress: —
  - if silent: NO SHIP — current read fails (i) n=26<40 and (ii) ~+$0.56<$1.00
- 2026-12-03 [T-3] `kill-line-shadow-enforce` (owner: CEO)
  - bar: ENFORCE (auto-disable of ONE signal source) ONLY if ALL: (a) actual kill line CROSS (pct_consumed >=1.00 in data/kill...
  - progress: —
  - if silent: KEEP SHADOW log-only — no disable, no trading-path change; re-derive lines only via committed --derive refresh if a b...
- 2026-12-04 [T-4] `eval-long-z-midband-1-2` (owner: ?)
  - bar: —
  - progress: —
  - if silent: NO CHANGE this run — monitor. Ship only after (a) own-conclusions independent re-derivation, (b) re-read at deadline ...
- 2026-12-04 [T-4] `peak-source-divergence-neverarmed` (owner: brain_auditor #310)
  - bar: Report at 12-04: (1) reproduce 44/293 and 30-reverse on a fresh 30d window (same query, same n>=600); (2) if either d...
  - progress: —
  - if silent: NO CHANGE — measurement only. Do not touch the trail arm path, trades.mfe_pct writer, or PREARM_* constants (ENFORCE ...
- 2026-12-05 [T-5] `amplify-jup-short-walk` (owner: brain_auditor weekly AMPLIFY run)
  - bar: walk first-fire-per-token with the live exit engine, units guard (pnl_usdt = price_move% x notional; never compare ra...
  - progress: —
  - if silent: NO SHIP — counterfactual walk stays analysis-only, no code; re-register when OOS days exist past ~2026-11-13 (status ...
- 2026-12-05 [T-5] `amplify-bbsqueeze-module-rsi-reband` (owner: brain_auditor)
  - bar: PARAM-WIDEN counterfactual BB_SQUEEZE_LONG_RSI_MAX 65->70 on validated cell bb-squeeze+|NORMAL|LONG. MANDATORY: use M...
  - progress: —
  - if silent: NO CHANGE (BB_SQUEEZE_LONG_RSI_MAX stays 65)
- 2026-12-05 [T-5] `amplify-structure-flip-early-exit` (owner: brain_auditor)
  - bar: SHIP only if 14d 1m-candle walk on never-armed losers: n>=30 decided AND net delta >= +$2.00 pnl_usdt (UNITS GUARD — ...
  - progress: —
  - if silent: NO SHIP (default) — log-only shadow first, zero behavior
- 2026-12-05 [T-5] `amplify-longbypass-dual-basis-reconcile` (owner: brain_auditor #284 AMPLIFY (weekly-adjacent emit; formal weekly = 11-23))
  - bar: Reconcile FIRST: (1) run both bases on the SAME cohort and SAME window (fwd_4h PRIMARY vs the 11-17 joinable realized...
  - progress: —
  - if silent: NO CHANGE — measurement only; do not relax a CEO SHIP-LIVE gate on a single-basis read
- 2026-12-05 [T-5] `rr-engine-short-relax-remeasure` (owner: brain_auditor #306)
  - bar: SHIP a scoped RR-ENGINE SHORT relax proposal only if ALL: (i) TWO reads >=3 days apart both PASS the four written bar...
  - progress: —
  - if silent: NO CHANGE — RR-ENGINE stays live; collect to the 12-05 read
- 2026-12-05 [T-5] `zscore-long-gate-deadcode` (owner: brain_auditor #312)
  - bar: RE-MEASURE the would-block cell (z_score_tier='high' AND direction='LONG') at 12-05 on a fresh 30d PG window. Limb (a...
  - progress: —
  - if silent: NO CHANGE (block already inert — default is status quo; do not activate)
- 2026-12-05 [T-5] `eval-manualsl-giveback-census` (owner: ?)
  - bar: —
  - progress: —
  - if silent: —
- 2026-12-06 [T-6] `atr-trend-accel-shadow` (owner: CEO)
  - bar: KEEP at deadline (2026-12-06) requires n >= 30 AND WR >= 52% AND net PnL >= $0; any limb unmet -> KILL. PnL limb is a...
  - progress: —
  - if silent: KILL: set ATR_TREND_ACCEL_ENABLED=False (PLUS/MINUS too) — any limb unmet; 24h CEO clock on the kanban packet
- 2026-12-06 [T-6] `winner-side-protection-review` (owner: auto_1hr/weights)
  - bar: Protect, don't cut: pc- 30d payoff 2.13, ai-trader-pending 30d payoff 1.65 (only live positive-payoff carriers); any ...
  - progress: —
  - if silent: no weight change (protection = do not cut, do not reweight upward without bar)
- 2026-12-06 [T-6] `be-arm-peak-structural-read` (owner: brain_auditor #306 (gap-fill: registry had zero entries mentioning BE_ARM_PEAK_PCT))
  - bar: READ at day-7 (2026-11-29) and day-14 (2026-12-06). TRIGGER a revert review (BE_ARM_PEAK_PCT 0.025 -> 0.004, the code...
  - progress: —
  - if silent: NO CHANGE — monitor. Reverting a CEO 4-day-old ruling on n=6 would repeat the small-n pattern this prompt bans.
- 2026-12-06 [T-6] `amplify-gatesearm-profile-clonehunt` (owner: ?)
  - bar: SHIP candidate only if ALL: (i) n>=20 decided token|direction walks; (ii) arm-rate >=50%; (iii) pm_trail net-of-fee >...
  - progress: —
  - if silent: —
- 2026-12-06 [T-6] `atrws-block-counterfactual-read` (owner: ?)
  - bar: —
  - progress: —
  - if silent: —
- 2026-12-07 [T-7] `amplify-vbo-short-killreview` (owner: brain_auditor #293 weekly AMPLIFY)
  - bar: SHIP re-enable review only if ALL: (i) restart shadow detection for the source and collect >=60 deduped rows over 14d...
  - progress: —
  - if silent: —

## 📅 DUE 8–14d (9)
- 2026-12-08 [T-8] `amplify-mfe-giveback-armed-lossers-scope` (owner: brain_auditor #296)
  - bar: SHIP only if: (i) n>=15 distinct armed losers in scope; (ii) candle-OOS walk on the wider armed population: fk<20% (a...
  - progress: —
  - if silent: NO-SHIP until bars met (n=10 < 15)
- 2026-12-09 [T-9] `double-fire-concurrent-cap-shadow` (owner: brain_auditor #299)
  - bar: Promote to enforce only if shadow n>=20 double-fire events AND blocked cohort would-be net saved >= +$1.00 AND Fisher...
  - progress: —
  - if silent: —
- 2026-12-10 [T-10] `atr-trend-minus-extreme-cell-read` (owner: brain_auditor #302)
  - bar: n>=15 closed 30d AND net<0 AND fk<20% of atr-trend- winners -> propose EXTREME admission block via review queue; else...
  - progress: —
  - if silent: —
- 2026-12-10 [T-10] `pc-plus-weight-monitor-2` (owner: brain_auditor)
  - bar: 14d BOTH-regimes-negative with n>=40 -> kill 1.4 weight; else KEEP with rationale. Cell-scoped: 30d EXTREME net<=0 tw...
  - progress: —
  - if silent: KEEP weight (INSUFFICIENT sample)
- 2026-12-10 [T-10] `jup-trail-atr-arm-shadow` (owner: brain_auditor)
  - bar: Eval at JUP_YOLO_SHADOW_EVAL_N=40 DISTINCT trade_ids on [JUP-SHADOW-TRAIL] lines: would-arm rate, and counterfactual ...
  - progress: —
  - if silent: NO CHANGE — PM_TRAIL_ACTIVATE_PCT stays 0.40% (CEO_PROTECTED_FLAGS, 'MUST BE 0.40% — DO NOT CHANGE').
- 2026-12-11 [T-11] `amplify-grindbreakout-short-knife-exempt` (owner: ?)
  - bar: —
  - progress: —
  - if silent: —
- 2026-12-12 [T-12] `amplify-maker-entry-short-only-pilot` (owner: ?)
  - bar: SHIP (enforce) only if ALL: (i) shadow leg >=30 decided SHORT ALO would-fills with 3m fill >=80%; (ii) fee save >= +$...
  - progress: —
  - if silent: —
- 2026-12-12 [T-12] `amplify-prearm-deadline-20m-shadow` (owner: brain_auditor weekly AMPLIFY)
  - bar: SHIP (enforce) only if ALL: (i) >=30 decided shadow would-cut events pooled across the NAMED signals; (ii) joined del...
  - progress: —
  - if silent: —
- 2026-12-14 [T-14] `amplify-rider-extreme-clonehunt` (owner: brain_auditor #321 AMPLIFY (weekly emit))
  - bar: SHIP only if ALL: (i) rider-scoped blocked-LONG cohort reaches tok_n>=50 on PRIMARY fwd_4h basis (NOT would_win/would...
  - progress: —
  - if silent: NO SHIP — collection only; re-measure at deadline 12-14

## LATER (>14d) (3)
- 2026-12-15 [T-15] `amplify-ugb-bypass-hole` (owner: brain_auditor weekly AMPLIFY run #222)
  - bar: SHIP only if DISTINCT trade ids >=20 in the widened cohort AND cf net delta >= +$0.15/30d AND killed-winners = 0 AND ...
  - progress: —
  - if silent: NO SHIP — keep the 2026-10-31 bypass skip; monitor only
- 2026-12-15 [T-15] `amplify-feevictim-maker-rescore` (owner: brain_auditor #306 AMPLIFY (weekly-adjacent emit; formal weekly Mon 11-30))
  - bar: SHIP any cell only if ALL: (i) maker/ALO path is LIVE for that cell's direction AND fill>=80%; (ii) cell net30 at mak...
  - progress: —
  - if silent: NO CHANGE — today's best maker-basis cell is +$0.09 (below the +$0.25 bar), so this entry exists to make the re-run m...
- 2026-12-20 [T-20] `monitor-r2v2-extreme-cell` (owner: ?)
  - bar: n=15 < 20-trade bar TODAY -> INSUFFICIENT, monitor only. Block EXTREME for r2v2-long3 only if 30d n>=20 AND all three...
  - progress: —
  - if silent: —

## ⚗️ RUNNING TRIALS (1)
- `watch-contrarian-live` — due 2026-12-02 | owner: main-session
  - bar: >= 1 REAL fade trade (pc- LONG open since started) + Z-FLIP conversion check at the 11-03 dispo
  - progress: 38 vs >=1 real fade trades (pc- LONG opens since started) — OK

## 📅 CALENDAR — every dated open item, date-ordered
- 2026-12-01 [T-1]: linreg-fade-storm-admission-shadow, jup-atrsl-shadow-parity, win-side-capture-shadow, hotset-pin-approved-shadow, amplify-capture-leaderboard-giveback, prearm-band-lower-candle-oos, amplify-stale-block-bleed5, amplify-atrtrend-short-tat-shadow
- 2026-12-02 [T-2]: watch-contrarian-live, amplify-pcfade-windowfix-repromote-review, amplify-pumpchain-normal-short-early
- 2026-12-03 [T-3]: amplify-linregfade-volgate-admit, kill-line-shadow-enforce
- 2026-12-04 [T-4]: eval-long-z-midband-1-2, peak-source-divergence-neverarmed
- 2026-12-05 [T-5]: amplify-jup-short-walk, amplify-bbsqueeze-module-rsi-reband, amplify-structure-flip-early-exit, amplify-longbypass-dual-basis-reconcile, rr-engine-short-relax-remeasure, zscore-long-gate-deadcode, eval-manualsl-giveback-census
- 2026-12-06 [T-6]: atr-trend-accel-shadow, winner-side-protection-review, be-arm-peak-structural-read, amplify-gatesearm-profile-clonehunt, atrws-block-counterfactual-read
- 2026-12-07 [T-7]: amplify-vbo-short-killreview
- 2026-12-08 [T-8]: amplify-mfe-giveback-armed-lossers-scope
- 2026-12-09 [T-9]: double-fire-concurrent-cap-shadow
- 2026-12-10 [T-10]: atr-trend-minus-extreme-cell-read, pc-plus-weight-monitor-2, jup-trail-atr-arm-shadow
- 2026-12-11 [T-11]: amplify-grindbreakout-short-knife-exempt
- 2026-12-12 [T-12]: amplify-maker-entry-short-only-pilot, amplify-prearm-deadline-20m-shadow
- 2026-12-14 [T-14]: amplify-rider-extreme-clonehunt
- 2026-12-15 [T-15]: amplify-ugb-bypass-hole, amplify-feevictim-maker-rescore
- 2026-12-20 [T-20]: monitor-r2v2-extreme-cell

## ✅ DONE / REVERTED (133)
flip-contrarian-pc, trial-coupled-cutsloser-sl, eval-midband-long-4564, gate-shadow, shadow-trader-bypass, expiry-t5-shadow, mfe-cut-arm-be, relative-regime, rr-engine-shadow, chase-ratio, ichimoku-dampen-flooradmit, volmom-volbreak, tc-temporal-confluence, mom-filter-shadow, acceleration-threshold, wyckoff-shadow, ai-trader-extreme-shadow, oscillator-shadow, bb-tat-shadow, db-mirror-0byte, escalation-17, ugb-pt-045, disposition-cadence-revert, fade-ctx-exempt, winner-cell-size-125, bb-squeeze-hml-entry-profile, amplify-weekly-mandate, fade-volgate-split-analysis, fade-btc-crash-postflip, storm-confl-waiver, storm-readiness-packet, signal-zombie-purge, momentum-cache-regime-coverage, pump-detect-ceiling-mismatch, override-vs-ceiling-contradiction, ichimoku-short-solo-counterfactual, jup-yolo-regime-review, amplify-winner-cell-mult-150, atrtrail-clip-12, reentry-study, chase-move-shadow, conf-filter-parity-split, ichimoku-bypass-lowjoin-ticket, stop-asymmetry-highwr, short-relax-shadow-study, pump-chain-plus-weight-kill-review, trial-wider-sl, trial-extended-time, gate-shadow-capture-coverage-fix, candle-collector-coverage-audit, stop-tighten-enforce-eval, amplify-grind-breakout-deploy, amplify-pc-fade-cell-split, amplify-stop-tighten-probe-080, jup-hml-shadow-065-050, jup-trail-shadow-1xatr, short-regime-exempt-shadow, flip1-bear-override-reshadow, ichimoku-short-pause, rsi-ceiling-75-live, bear-single-source-shadow, volgate-short-exempt-shadow, maxxed-short-exempt-shadow, gate-shadow-dedup-convention, long-bypass-regime-shadow, short-shadow-join-builder, timer-cadence-recheck, harvest-ship-2026-11-04, amplify-xmirror-giveback, daily-fill-cap-brake, amplify-vb-high-short-clonehunt, amplify-jup-short-high-cell, amplify-ema300-underdeploy, amplify-bbsqueeze-chop-exempt, jup-cluster-gate, jup-anti-chase, jup-pro-selection, btc-standalone-deny-shadow, setup-recall-shadow, linreg-fade-fill-funnel, amplify-bbsqueeze-warrior-uninert, amplify-bbsqueeze-neutral-exempt, amplify-prearm-breakeven-lock, amplify-cell-conf-tilt-floorproof, dailyfillcap-identity-verify, amplify-stoptighten-scope-widen, amplify-winner-cell-drop-pcplus, stop-tighten-slippage-column, hml-vol-atr-mult-shadow, amplify-atr-trend-short-cell-watch, amplify-tat-neverarmed-age-widen, amplify-atr-trend-short-clonehunt, amplify-ugb-bypass-armgap, amplify-jup-long-flat-cell, amplify-grind-breakout-underdeploy, pc-plus-weight-monitor, compaction-stale-trend-band-eval, exitstack-day-kpi-1114, amplify-vb-high-short-underdeploy, amplify-warrior-sr-normal-long, watch-pc-flip-demote-55, amplify-slope-jup-short-exempt, amplify-r2v2-long3-clonehunt, amplify-pcv6-extreme-short-cell, amplify-short-rsi-hard-ceiling-85-walk, floor-admit-same-sign-verdict, amplify-ai-trader-pending-normal-short-btc-cell, tape-at-long-remeasure-1129, long-rsi-floor30-shadow, hl-copy-plus-shadow, amplify-rider-fade-threshold-walk, amplify-jup-long-blocked-clonehunt, stop-family-entry-filter-shadow, ai-trader-pending-tag-split, gate-interaction-cross-tab, brake-counterfactual-shadow, other-gate-short-withhold-review, regime-gate-tension-check, amplify-maker-entry-fill-walk, amplify-ema300-breakthrough-underdeploy, prearm-enforce-day7-read, tp-vs-trail-shadow, goal-metric-restructure, post822-payoff-regrouping, kpi-framework-formal, r2-drawdown-tier-wiring, arm-rate-control-tower, amplify-rider-extreme-long-cell, amplify-atp-short-normal-cell, entry-hl-entry-invariant, regime-conf-extreme-revert-read, regime-conf-high-first-read, high-long-displacement-read

---
freshness: FRESH | registry mtime: 2026-11-30T00:54:25+00:00 | prev tower render: 2026-11-29T20:59:37+00:00 | last run: 9 packet(s), 0 entry error(s)
