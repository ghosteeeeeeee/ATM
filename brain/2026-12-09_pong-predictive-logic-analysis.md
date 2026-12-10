# Pong Predictive Logic → Hermes Integration Analysis (2026-12-09)

> **AUDIT (own-conclusions, 2026-12-10):** Verdict `AGREE/AGREE/AGREE/PARTIAL/PARTIAL`
> on claims 1–5 — full report in `brain/verdicts/2026-12-09-pong-analysis-verdict.md`.
> Core negative result (Pong trajectory math fails) survived adversarial re-testing.
> Corrections applied inline below: Claim 4's z=−3.8 was a sampling-overlap artifact
> (honest framing: indistinguishable from chance), the 91% ETA figure had a 10×
> units bug (true median ≈70%), position-alone baseline is 67.5% not 50%, Claim 2's
> momentum entanglement is ~60% not "partial", the half-court prior is a 4h prior
> that must be re-derived at the 480-bar production hold, and the §2 inventory was
> missing the existing `speed_percentile → _atr_sl_k_scaled` modifier.

**TL;DR:** Pong's core trick — linear trajectory extrapolation to predict where
the ball lands — **fails on market data** (first-wall accuracy 49.6%,
statistically indistinguishable from chance under non-overlapping sampling;
extrapolation MAE 1.7–2.8× worse than persistence, n=7.6M bars, token-bootstrap
95% CI on the 2h lift [−205.5, −200.0]). What DOES transfer from Pong: (1) the
**bounce interaction** — fast approach breaks through a wall 39% vs 32% for slow
(z≈8.3, n=24k; ~60% of the gap is prior-momentum composition, ~1.8–2pp survives
direct standardization), (2) the **landing distribution** after a bounce — at the
4h horizon median travel is ~47–49% of the court, only ~20–24% cross to the
opposite wall (at the 8h production hold: 35% cross, median 67% — re-derive
before use), (3) **time-to-target feasibility** — Pong computes whether the ball
arrives before the clock; we set TPs without ever asking this.
Three concrete integration points below, all requiring OOS validation before any
live use (single-period probes, in-sample, no fees).

---

## 1. What Pong actually does (research: Wikipedia/Pong)

Mechanics that matter for prediction:

| # | Pong mechanic | Detail |
|---|---------------|--------|
| 1 | **Deterministic ball physics** | Ball moves linearly (x,y velocity), reflects off walls/paddles. The AI opponent predicts the intercept point and moves the paddle there — the entire game is solved trajectory math. |
| 2 | **8-segment paddle** | Contact point determines return angle: center segment → 90°, outer segments → sharper angles. Where the ball hits determines where it goes next. (Alcorn's original design.) |
| 3 | **Ball accelerates during a rally** | Speed increases the longer it stays in play; resets on a miss. |
| 4 | **Defect as difficulty** | Paddles can't reach top of screen (circuit defect Alcorn kept) — hard bounds create predictable failure zones. |
| 5 | **Difficulty levels / self-play** | AI difficulty = reaction time + prediction error. Auto mode = two AIs rallying indefinitely — continuous self-play for hours. |

The user's framing: use the game's logic to predict "where the ball will land"
in the trading system — i.e., price trajectory forecasting.

## 2. What we already have (inventory, no duplication)

| Pong concept | Existing Hermes component | File |
|---|---|---|
| The court (walls) | S/R map from candles + liquidation + book | `risk_reward_engine.build_sr_map` |
| Ball velocity | `_compute_velocity_aligned` (5-bar close-to-close velocity vs ATR) | `risk_reward_engine.py:510` |
| Trajectory projection | `_momentum_projected_tp` — projects TP forward from per-candle velocity, extend-only, capped | `risk_reward_engine.py:540` |
| Slope forecast (validated) | `linreg_fade` — 20-bar OLS slope vs own P10/P90 deciles → 8h forward return. The ONLY validated trajectory-style edge (SHORT WR 54.7%, +0.217%/t, n=6138) | `signals/linreg_fade.py` |
| Direction prediction | `candle_predictor` — LLM 4h direction with per-token inversion logic (DOWN predictions measurably anti-correct, 57,550 predictions) | `candle_predictor.py` |
| Wall-break prediction | `predict_stop_hunt`, `predict_cascade` | `coin_tracker_score.py:372,444` |
| Self-play simulation | auto_trader **shadow mode** — hypotheticals advance against real price, zero live effect | `auto_trader.py` |
| Ball acceleration | accel family (`accel_300*`, `atr_trend_accel`, speed_tracker) | `signals/` |
| Speed → SL scaling (auditor add) | `speed_percentile → _atr_sl_k_scaled` — existing speed modifier the new wall modifier must compose with | `tpsl_utils.py:146,441` |

**Key overlap:** `_momentum_projected_tp` already IS ball-trajectory projection
for TP placement. `linreg_fade` already IS the validated version of slope→future
return. Any new "Pong predictor" must not duplicate these.

## 3. Probe results (ran against `candles.db`, 7.6M closed 1m bars, ~30d)

### Probe A — trajectory extrapolation vs persistence (the Pong core)
Forecast price at h ∈ {30,60,120,240} bars using OLS slope extrapolation:

| Horizon | Persistence MAE% | Velocity MAE% | Lift | Direction acc |
|---|---|---|---|---|
| 30m | 0.59 | 1.02 | **−72%** | 46.2% |
| 1h | 0.84 | 1.83 | **−118%** | 47.4% |
| 2h | 1.19 | 3.42 | **−188%** | 47.7% |
| 4h | 1.71 | 6.53 | **−282%** | 48.8% |

**Verdict: naive Pong physics loses to "price stays here" at every horizon, and
direction accuracy is *below* coin-flip.** The market ball has friction, other
players, and news — it is not a frictionless projectile. (Consistent with our own
linreg research: raw slope is a *fade* signal at extremes, not a continuation
signal — `brain/linreg-fade-research.md`.)

### Probe B — the bounce (wall interaction)
Court = prior 4h high/low; touch = within 0.2%:

- **Fast approach (≥0.15%/10bar) breaks the upper wall 39.0% of the time vs 32.4%
  for slow** (n=19,152 vs 4,868; auditor reproduced z=8.3, survives cooldown,
  time-split, and token-day cluster bootstrap CI [3.4, 6.9]pp). **Caveat (auditor,
  stronger than first written): ~60% of the gap is prior-momentum composition** —
  direct standardization over pre-touch 60-bar momentum quintiles cuts the raw
  4.6pp diff to **1.8pp** (within-stratum diffs +4.4/+1.9/+0.6/+3.0/−1.0pp).
  The residual is real but small; needs OOS before use.
- **Post-bounce landing distribution** (bounce off lower wall, n=11,011): 20.1%
  reach the opposite wall, 27.2% stop mid-court, **52.7% fall back to the same
  wall**. Median peak travel = **47% of court**. Auditor reproduction: 21.6/27.3/
  51.1%, median 48.7% (within live-DB drift). **⚠️ Horizon-dependent: at 480 bars
  (= production UNIVERSAL_MAX_HOLD_MINUTES) opposite-wall rate is 35.4% and median
  travel 66.7% — the half-court prior is a 4-hour prior and must be re-derived at
  the actual hold horizon before use in TP placement.**
- Baseline comparison as constructed is confounded (different starting positions,
  max-over-horizon bias) — treat the 47% as the usable number, not the baseline.

### Probe C — first-wall prediction (the actual "where will the ball land")
Mid-court, velocity sign → which wall gets hit first within 4h (n=211,889 hits):

- **Accuracy 49.6% — indistinguishable from chance.** (First draft claimed
  z=−3.8 "significantly worse"; auditor showed that's a sampling-overlap artifact
  — step-13 gives ~18× overlapping 240-bar horizons. Non-overlapping step-240
  gives 50.9%, z=+1.9. Honest claim: velocity sign adds **nothing**.)
- **ETA error: median 91% was a units bug** (divided a 10-bar move as per-bar
  speed → ETA 10× too small). Corrected: **median ≈70%, mean 288%** — still
  worthless for timing, but not 91%.
- **Coin-flip was the wrong baseline:** position alone (nearer wall) predicts
  67.5%. Velocity sign within position strata = 36.7–49.9% — anti-predictive in
  the outer strata, consistent with linreg-fade's fade-at-extremes finding.
  Velocity adds nothing once position is known.
- No speed bucket rescues it (49.0–50.0% across all three).

## 4. Integration proposal (what survives)

### ✅ TP feasibility — "can the ball reach the paddle before the clock?"
Pong's AI doesn't just predict *where* — it checks *when* (intercept before the
ball passes). We set TP prices and never ask whether velocity implies reaching
them inside `UNIVERSAL_MAX_HOLD_MINUTES=480`. **Add a time-to-target check where
TPs are computed** (`tpsl_utils.compute_atr_tp_price` / RR engine): if
dist_to_tp / velocity > max_hold, the TP is unreachable → pull the target in or
let the structural level be the target. This is trajectory math applied where it
survives: a feasibility check on one segment, not a full path forecast.
(Auditor verified genuinely new: `_momentum_projected_tp` only *extends* TP with
no time dimension, `compute_atr_tp_price` is pure ATR-distance, no time-to-target
code exists anywhere. **Caveat: needs velocity-*toward*-TP + an ATR speed floor,
or it degenerates into constant target-pulling** — Probe A undercuts naive
velocity as a level forecast, so the check must gate on feasibility only, never
on projected landing price.)

### ✅ Approach-speed modifier at walls — the 8-segment paddle
Pong: contact point determines return angle. Trading: entry quality depends on
*where in the zone* and *how fast* price arrives. The 39%/32% break signal says:
**don't fade a wall when the ball is fast** (this empirically supports the
standing doctrine "never fade momentum"). Concrete, minimal use: a confidence
modifier in the RR engine when entry is against a wall and approach speed is in
the top tercile — down-weight, don't block (philosophy: never blanket-block).
(Auditor: no approach-speed/touch/wall logic exists in the engine — new ✓; no
double-count with `RR_ENGINE_MOMENTUM_SR_FILTER` because that filter requires
velocity *aligned* with direction while the wall-fade case is *anti-aligned* →
filter inactive by construction. **Missed in first inventory: a third speed
modifier already exists — `speed_percentile → _atr_sl_k_scaled`
(tpsl_utils.py:146/441) — the new modifier must compose with it, not stack
blindly.** Also: post-bounce LONG is the residual interaction case where the
filter extends TP while this modifier pulls in — reconciled only by the
fast-ball exception, which is therefore **load-bearing** and must be coded
explicitly, not left implicit.)

### ✅ Half-court TP prior — the landing distribution
Median bounce travels 47% of the court; only 20% cross fully. When the nearest
S/R target implies a full-court crossing, the fill odds are ~1-in-5. Use the
landing distribution as a prior for TP placement: prefer targets at ≤50% court
travel unless approach speed says the wall breaks (fast-ball exception).
**⚠️ Auditor: this is a 4-hour-horizon prior. At the 8h production hold the
numbers are 35% crossing / 67% median travel — re-derive at the hold horizon
actually used before this informs any TP.**

### 🎮 Self-play / difficulty — already built, extend later
auto_trader shadow mode is the "plays with itself for hours" equivalent.
" increasing difficulty" maps to regime-tiered walk-forward backtests (trend =
easy mode, chop = hard mode) — the signal-backtest skill already runs on
historical tape. No new machinery needed now.

### ❌ Rejected
- **Full trajectory predictor** (predict landing price/time from velocity) —
  refuted by Probes A and C. Would duplicate `_momentum_projected_tp` and
  `linreg_fade` anyway, both of which already exist and (in linreg's case) are
  validated.

## 5. Validation requirements before ANY live use (the PATTERN rules)

These probes are single-period, in-sample, no fees, no OOS split. Before any of
the three ✅ items ships:
1. Reproducibility — rerun scripts, same numbers.
2. p-values / CIs (break-rate z≈8.3 reproduced by auditor with cluster bootstrap,
   but ~60% momentum-composition means the *causal* reading needs the
   standardization result, not just the raw z).
3. OOS split — derive on first 70%, validate on last 30% + last-14d holdout.
4. Out-of-sample on data not used to derive (the 39/32 split especially).
5. Filter-collision check — approach-speed modifier vs existing momentum gates
   (`RR_ENGINE_MOMENTUM_SR_FILTER` already skips nearby levels when velocity
   aligned — the new modifier must not double-count or contradict it).
6. Shadow rollout via `automatic-implementation` skill (off → collect → flip).

## Probe scripts
- `/tmp/pong_probe.py` — trajectory vs persistence
- `/tmp/pong_bounce_probe.py` — break rate by speed + landing distribution
- `/tmp/pong_firstwall_probe.py` — first-wall accuracy + ETA error
- Auditor's independent scripts: `/tmp/audit1_reproduce.py`, `/tmp/audit2_robust.py`,
  `/tmp/audit3_deep.py` (own implementations — cooldowns, time splits, momentum
  standardization, cluster bootstrap, non-overlapping sampling)
