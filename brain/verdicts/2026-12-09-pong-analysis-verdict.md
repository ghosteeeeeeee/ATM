# Independent Verdict — Pong Predictive Logic Analysis (2026-12-09)

**Auditor:** pong-auditor (fresh-eyes, no priming). **Date:** 2026-12-10.
**Method:** Read the analysis + all three probe scripts + context research + integration-target code. Wrote three of my own verification scripts (`/tmp/audit1_reproduce.py`, `/tmp/audit2_robust.py`, `/tmp/audit3_deep.py`, plus a bucket check) with independent implementations, different sampling steps, cooldowns, time splits, momentum-strata controls, cluster bootstrap, and alternative definitions. Did NOT execute their scripts. All numbers below come from my own runs against `candles.db`.

**Data caveat:** `candles.db` is a LIVE database (price_collector was writing during my audit — mtime changes minute to minute; +46 to +568 rows between my own runs minutes apart). Exact reproduction of their counts is impossible; run-to-run drift on this DB is real (measured: probe-A-style samples drift, bounce-event n drifted 10,740 → 11,308 in ~10 min). Small count/rate deltas vs the claims are explained by this.

---

=== INDEPENDENT VERDICT ===

**Claim 1:** Naive OLS-slope trajectory extrapolation loses to persistence at 30/60/120/240 bars, MAE lift −72% → −282%, direction accuracy 46–49%.

**Verdict: AGREE**
**Evidence:**
- My reproduction (pooled w={10,20,60}, step 60, same definitions): pers MAE 0.600/0.829/1.185/1.706% vs claimed 0.59/0.84/1.19/1.71; vel MAE 1.023/1.854/3.492/6.648 vs 1.02/1.83/3.42/6.53; lift **−70.7/−123.7/−194.6/−289.7%** vs −72/−118/−188/−282; dir acc **47.1/47.1/47.3/48.7%** vs 46.2/47.4/47.7/48.8. Reproduced within rounding/data-drift.
- Adversarial variants all confirm: single window w=20 → lift −78/−128/−203/−306%; sparse step 600 (decorrelated) → −78/−137/−200/−265%, dir acc 46.0–48.7%; early/late time split (cutoff 2026-11-25) → −204.5% / −191.4% at h=120 (same sign both halves); token-cluster bootstrap at h=120: lift mean −202.8%, **95% CI [−205.5, −200.0]**.
- Strongest adversarial attempt: does ANY slope window beat persistence? No. w=120: −30.1% (h60) / −92.6% (h240); w=240: **−16.5% / −54.3%** — still worse than persistence at every horizon, though long windows shrink toward it.
**Confidence: HIGH**
**Notes:** Their n (~375k/horizon) is inflated by pooling 3 slope windows over step-60 samples with horizons up to 240 (up to 4× overlapping windows) — irrelevant to the conclusion since magnitudes are huge. No lookahead (slope from past, target future). TL;DR's "n=7.6M bars" is loose phrasing — probe A uses ~375k sample points/horizon.

---

**Claim 2:** At upper-wall touch (prior 4h high, touch ≤0.2%), fast approach (|10-bar ret| ≥0.15%) breaks up within 60 bars 39.0% vs 32.4% slow (n=19,152 / 4,868; z≈8.7).

**Verdict: AGREE** (on the statistic — it reproduces and survives every decorrelation/split test; the causal reading needs the caveat below, which the analysis itself only partially states)

**Evidence:**
- My reproduction: **39.0% (7,357/18,843) vs 32.7% (1,654/5,060), z=8.3** — matches 39.0/32.4, z≈8.7 within drift. A later independent run (live DB had changed): 37.9% vs 32.8%, z=6.5 (n=19,368/4,761). Counts within ±3% of claimed.
- Wall definition does NOT leak: `max(highs[i-240:i])` excludes the current bar; velocity uses closes ≤ i; outcome after i. No lookahead found.
- Decorrelation: cooldown 120 bars between events → 38.5% vs 33.9%, **z=4.7** (survives). Token-day cluster bootstrap (4,874 clusters): diff **5.1pp, 95% CI [3.4, 6.9]** (excludes 0).
- Time split: early 4.9pp (z=4.5), late 5.2pp (z=4.6) — stable both halves.
- Momentum-continuation control (the adversarial test): immediate-crossing events (close[i+1]>wall) are **24.1% fast vs 9.7% slow** — fast approach mechanically crosses at bar 1 far more often. Excluding them: 35.1% vs 30.7%, diff 4.3pp, z=5.3 (effect survives, attenuated).
- **Stronger control:** stratifying on pre-touch 60-bar return quintiles and directly standardizing: **raw diff 4.6pp → standardized diff 1.8pp** (fast 36.0% vs slow 34.2%). Within-stratum diffs: +4.4, +1.9, +0.6, +3.0, −1.0pp (only the lowest-momentum stratum is clearly significant). Slow approaches concentrate in low-momentum strata where break rates are structurally lower. **~60% of the headline gap is pre-touch momentum composition, not approach speed per se.**
- Threshold sweep: diff 7.0pp (th=0.05) → 4.6pp (0.15) → 3.0–4.0pp (0.30–0.50), all z≥4.7 — direction robust to threshold choice.
**Confidence: HIGH** on the statistic reproducing and being robust; **MEDIUM** on "approach speed" as the causal driver.
**Notes:** The analysis's caveat "partially entangled with plain momentum continuation" understates it — my measurement says **mostly entangled (~60%)**. Residual independent speed effect ≈ +1.8pp standardized. Sample clustering is real (consecutive bars in the touch band all sample as events); the raw z≈8.7 overstates effective significance ~2×, but cluster-bootstrap and cooldown tests still clear the bar. This is a momentum-continuation edge restated at a wall, not a wall-physics edge — consistent with the standing "never fade momentum" doctrine, which is exactly how the analysis proposes to use it (confidence modifier), so the integration use remains defensible.

---

**Claim 3:** After bounce off lower wall (n=11,011): 20.1% reach opposite wall ≤240 bars, 27.2% mid-court (50–90%), 52.7% fall back (<50%); median peak travel 47.2% of court.

**Verdict: AGREE**
**Evidence:**
- My reproduction (identical definitions): n=11,151, **21.6% / 27.3% / 51.1%, median 48.7%** vs claimed 20.1/27.2/52.7/47.2. Mid-category matches to 0.1pp; others within 1.5pp. Later runs on the drifting DB: 23.5/27.5/48.9, median 50.7 (n=10,740) and frac≥0.9 = 21.5%, median 48.4 (n=11,308). Claimed values sit at the edge of my observed range — consistent with live-DB drift (their run was a day earlier with less data).
- Robustness: cooldown 240 → 24.0/27.4/48.6, median 51.1 (unchanged). Time split: early 24.0% vs late 23.0% opp (stable). High-based (wick) peak: opp 25.0%, median 53.3 — wicks add ~1.5–2.5pp; ordering unchanged.
- Definitional check: "reaches the opposite wall" is implemented as frac ≥0.9 of court width — I tested the literal touch (close within 0.2% of upper wall ≤240 bars): **22.6% close-touch / 24.0% high-touch vs 21.5% frac≥0.9** — the proxy is fair at this court-width distribution, so the description is not misleading.
- No lookahead: walls from bars i−240..i−1; bounce entry condition uses only close[i+1] (a realizable next-bar-open entry); outcome measured after.
**Confidence: MEDIUM-HIGH** (exact numbers drift ±1.5–3.5pp run-to-run on this live DB; ordering and magnitudes are robust).
**Notes — important for the integration use:**
1. **Horizon sensitivity is large:** at horizon 120 → opp 12.3%, median 38.7%; at horizon **480 (= UNIVERSAL_MAX_HOLD_MINUTES, production's actual max hold)** → opp **35.4% close-touch**, median travel **66.7%** of court. The "median 47% / 20% cross" prior is a **4-hour prior**; at the 8-hour production hold the same distribution says the median travels two-thirds of court and a third cross. A "≤50% court travel" TP prior derived from 240-bar stats would be miscalibrated if trades are held to 8h.
2. The analysis correctly flags the baseline comparison (random mid-court entries) as confounded by starting position and max-over-horizon — I agree: the47% is only meaningful as an absolute, not vs baseline.
3. Bounce definition conditions on close[i+1] > close[i], which mildly guarantees the first outcome bar is up — realizable in practice (enter at i+1 close), so acceptable, but it does inflate travel slightly vs an unconditioned sample.

---

**Claim 4:** From mid-court with non-trivial velocity, velocity-sign predicts first wall ≤240 bars only 49.6% of the time (n=211,889; z=−3.8 vs 50%), and linear-extrapolation ETA median |err|/actual = 91%.

**Verdict: PARTIAL**
**Evidence:**
- **Reproduction: exact.** My independent run: n=211,871 (claimed 211,889), accuracy **49.6%**, **z=−3.8**, ETA (their formula) median **91%**. Speed buckets: 50.0 / 49.5 / 49.6% vs their "49.0–50.0% across all three" — reproduced. So the numbers are honest and reproducible.
- **But the "significantly worse than coin flip" does NOT survive adversarial testing:**
  - Non-overlapping sampling (step 240): **50.9%, z=+1.9 (n=11,866)** — not below chance at all.
  - Cooldown 240 between events: **42.0% (n=24,990, z=−25)** — far below chance.
  - Between my own two runs minutes apart, 0.3pp of data drift moved z from **−3.8 to −0.9** (49.6% → 49.9%).
  - The step-13 sample has ~18× overlapping 240-bar horizons; the claimed z=−3.8 treats 211k correlated events as independent. **True accuracy is somewhere in 42–51% depending on sampling scheme — the honest statement is "indistinguishable from chance, certainly not better," not "significantly below chance."**
- **The ETA number is a units bug.** Their code: `eta = dist / (abs(v)/100 * px)` where `v` is the % change **over 10 bars** — so the denominator is a 10-bar price move used as if it were per-bar speed → ETA is 10× too small → |err|/actual is mechanically pulled toward 90%. My fixed-units computation: **median 70% (mean 288%)**, not 91%. Still terrible — the qualitative "ETA is worthless" holds — but 91% is an artifact, not a measurement.
- **Coin-flip is the wrong baseline.** First-hit base rate: 46.7% up / 53.3% down. A trivial **position-in-court predictor (nearer wall) gets 67.5%** (69.2% cooldown-deduped) — the "where will the ball land" problem is NOT coin-flip-hard; velocity sign is just the wrong variable. Within position strata, velocity sign gets 36.7–49.9% (never beats position; in outer strata 36–37% — i.e., **anti-predictive**, mean-reverting, consistent with the linreg-fade finding). Velocity sign adds nothing once position is known, and a "v-sign if agrees with nearer wall" rule collapses to the position rule (69.2%).
- No lookahead in the implementation; 'up' checked before 'dn' within a bar (tiny bias, immaterial).
**Confidence: HIGH**
**Notes:** Core conclusion — "naive Pong velocity extrapolation has no predictive value for landing position/timing" — **survives** (and is arguably understated: velocity is anti-predictive conditional on position). The three specific quantitative statements that fail: (1) z=−3.8 significance (overlap artifact — non-overlap gives +1.9), (2) 91% ETA (units bug — true ~70%), (3) the 50% baseline framing (ignores the 67% position predictor). Probe C also contains a harmless dead-code bug at line 51 (`abs(v < 0.1)` typo — `bucket` is unused, line 52 recomputes correctly), so it did not affect their printed results.

---

**Claim 5:** The three integration points are sound and non-duplicative: (a) time-to-target feasibility check at TP computation; (b) approach-speed confidence down-weight entering against a wall (never a hard block); (c) half-court TP prior (≤50% court travel unless fast approach says wall breaks). Not duplicative of `_momentum_projected_tp` / `linreg_fade`; approach-speed modifier would not double-count/conflict with `RR_ENGINE_MOMENTUM_SR_FILTER`.

**Verdict: PARTIAL** — (a) AGREE, (b) AGREE, (c) mechanism non-duplicative but evidence base is horizon-miscalibrated; the no-conflict claim is true for the named filter but misses a third existing speed modifier and one real interaction case.

**Evidence (code read, not data):**
- **(a) Time-to-target feasibility — AGREE, genuinely absent.** `_momentum_projected_tp` (risk_reward_engine.py:540) only **extends** TP: 5-bar avg velocity × 3 forward bars, hard-capped at 2% and `tp_max`, `extend only, never shrink` — **no time dimension whatsoever**. `compute_atr_tp_price` (tpsl_utils.py:212) is pure ATR-distance (k × ATR, anchored) — no velocity, no time. Grep across scripts: no `time_to_target`/feasibility code exists anywhere; `UNIVERSAL_MAX_HOLD_MINUTES` is only used as a force-close in position_manager.py:4291 (exit, not TP feasibility) and in simulations. A feasibility check would be new functionality, operating in the opposite direction (shrink vs extend). **Non-duplicative: confirmed.**
  - *Caveat:* claim 1 itself proves velocity extrapolation is a bad forecast. As a feasibility **bound** it's only sound if (i) velocity is measured **toward** the TP, and (ii) the speed estimate is floored (ATR-based), else zero/away velocity makes every TP "unreachable" and the check degenerates into constant target-pulling. Sound as proposed? Roughly — needs those two guards.
- **(b) Approach-speed modifier — AGREE on mechanism.** No approach-speed/touch/wall logic exists in risk_reward_engine or signals (grep: `court|touch|wall` → nothing relevant; `predict_stop_hunt`/`predict_cascade` are liquidation-cluster predictors, unrelated). A confidence down-weight keyed to approach speed at a wall is new.
- **(c) Half-court prior vs `linreg_fade` — AGREE, non-duplicative.** linreg_fade.py is an **entry signal**: 20-bar 1m slope vs own trailing P10/P90 (4320 slopes) + cross-sectional decile, 8h fade, one variable — no court geometry, no TP placement (grep confirms zero court/wall/touch references). No existing code uses court geometry at all. **Confirmed.**
  - *Evidence-base caveat:* the prior is derived at 240 bars (median 47%); at the production 480-bar hold the median travel is 66.7% and cross rate 35% (my claim-3 robustness). The "≤50% court" prior must be re-derived at the hold horizon actually used, or it will systematically reject viable TPs.
- **(c) vs `RR_ENGINE_MOMENTUM_SR_FILTER` — PARTIAL.**
  - The named filter (risk_reward_engine.py:663–680, constants 5474–5477) is active only when 5-bar velocity is **aligned with entry direction** (≥0.5×ATR/candle) and only acts on **TP target selection** (skip levels within 1.5×ATR). The proposed modifier acts on **entry confidence** when entering **against** a wall with fast approach. **In the exact scenario the probe studied (fading a wall with fast approach), velocity points at the wall = against entry → the momentum filter is inactive by construction → no double-count.** Confirmed the no-conflict claim for the main case.
  - *Missed by the analysis:* there is a **third** speed-based modifier already in production — `tpsl_utils.speed_percentile` → `_atr_sl_k_scaled` (tpsl_utils.py:146, used at :441) scales SL/TP k by token speed phase. The analysis's inventory table (§2) omits it. Adding a third speed-driven adjustment means correlated level/confidence changes during fast markets.
  - *Residual interaction case:* a **post-bounce LONG** (fast down-approach at support, velocity already flipped up) can activate both the momentum filter (aligned → extends TP past near resistance) and the new modifier (fast approach → down-weight entry) — they pull in opposite directions on the same fast-move evidence. Not a double-count in one multiplier, but a genuine conflict needing shadow testing; the half-court prior's "fast-ball exception" is what would reconcile them, which makes that exception load-bearing.
  - The analysis already lists filter-collision check + shadow rollout as pre-ship requirements (#5, #6) — appropriate; my findings reinforce that this is the riskiest of the three.
**Confidence: MEDIUM-HIGH** (code-level verification is certain; the interaction-case judgment is analytical, not backtested).

---

## Summary

| Claim | Verdict | Confidence |
|---|---|---|
| 1 — extrapolation loses to persistence, dir acc 46–49% | **AGREE** | HIGH |
| 2 — fast approach breaks wall 39.0% vs 32.4%, z≈8.7 | **AGREE** (statistic robust; ~60% of gap is prior-momentum composition) | HIGH (number) / MEDIUM (cause) |
| 3 — landing 20.1/27.2/52.7, median 47.2% | **AGREE** (within 1.5pp on live-DB drift; horizon-sensitive) | MEDIUM-HIGH |
| 4 — first-wall 49.6%, z=−3.8, ETA 91% | **PARTIAL** — numbers reproduce exactly, but z is an overlap artifact (non-overlap: 50.9%, z=+1.9), ETA 91% is a 10× units bug (true ~70%), coin-flip is the wrong baseline (position alone = 67%) | HIGH |
| 5 — integration sound & non-duplicative | **PARTIAL** — (a) confirmed absent/non-duplicative, (b) confirmed new, (c) linreg_fade non-duplicative confirmed; missed 3rd speed modifier (speed_percentile→k-scaling) + one real TP-direction interaction case; prior is 4h-derived but production holds 8h | MEDIUM-HIGH |

**Overall:** The analysis is unusually honest — it reproduces cleanly, flags its own confounds, and its core negative result (Pong trajectory math fails on market data) is robust to everything I threw at it. The defects I found are: an inflated significance claim and a units bug in Probe C (Claim 4), an understated momentum confound in Claim 2, horizon miscalibration risk (4h-derived prior under an 8h hold) in Claims 3+5, and an incomplete inventory of existing speed modifiers in Claim 5. None of these overturn the conclusions or the "reject full trajectory predictor" decision; all four should be corrected in the document before the three ✅ items go to shadow rollout.

**Files written:** `/tmp/audit1_reproduce.py`, `/tmp/audit2_robust.py`, `/tmp/audit3_deep.py` (outputs: `/tmp/audit1_out.txt`, `/tmp/audit2_out.txt`, `/tmp/audit3_out.txt`, `/tmp/audit4_buckets.txt`).
