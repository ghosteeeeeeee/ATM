# Bee-Tracking Feedback Control → Hermes (2026-12-10)

**TL;DR:** The bee-tracking robot ([Hackster/Jeremy Fielding](https://www.hackster.io/news/high-speed-camera-robot-can-track-a-bee-in-real-time-f8cc477ac408),
retrieved via r.jina.ai after Cloudflare block; [video](https://youtu.be/enNRvZ5BhjM))
is the answer to the question Pong couldn't answer: **when the target is
unpredictable, stop predicting and close a feedback loop** — cheap detection,
error-vs-setpoint correction, damped gains, loop faster than the target.
Inventory result: **Hermes already runs ~80% of this architecture** (execution-time
re-validation is extensive, deterministic compactor replaced the LLM decider,
trailing = proportional controller, thesis frozen at entry). The two genuinely
real findings: (1) the system's "fancy AI" prediction layer — `candle_predictor`
+ `candle_tuner` — is **dead code** (services inactive/disabled, no timers,
reads the removed `signal_gen`) — the Fielding principle already won by neglect;
(2) the one axis never varied is **loop rate**: management runs at exactly 1
frame per market candle, so intra-minute wicks (where stop hunts live) are
invisible to the trail. Exit-loop changes are CEO-gated (sailboat verdict +
`tp_vs_trail_sim` pre-registration) — so loop rate is a *diagnostic question*,
not a change to make today.

---

## 1. The evolution: Pong → Bee

| | Pong ball | Bee |
|---|---|---|
| Target | Deterministic physics — constant velocity, clean reflections | Fast, erratic, **fundamentally unpredictable** |
| Winning strategy | **Predict** the intercept (trajectory extrapolation) | **Don't predict** — sense cheaply, measure error to a setpoint, correct proportionally |
| Tuning | — | Gain tuning to damp overshoot/oscillation ("similar to PID tuning") |
| Failure mode | Wrong prediction = missed paddle | **Switched which bee it tracked mid-shot** (identity drift) |

Fielding explicitly rejected "fancy modern AI stuff" for speed: two stereo
cameras for depth (focus = the critical axis), yellow-pixels-on-black detection
(much faster than identifying a bee), then pure error correction — *if the bee is
left of center, slide left*. No trajectory math anywhere.

This is the capstone to the Pong thread: four independent refutations showed
raw slope forecasts nothing on market data (and its only validated use is
*fading extremes* — `brain/linreg-fade-research.md`). The bee says the budget
that prediction was getting should go to **sensing speed, correction, and gain
damping** instead.

## 2. Inventory — Fielding's components vs what Hermes already runs

(Searched before building; grep evidence in parentheses.)

| Bee component | Hermes status | Evidence |
|---|---|---|
| No prediction, error feedback | ✅ built | Trailing stops = proportional controller on price error (TRAILING_DISTANCE_PCT / activation, profit-monster trail) |
| **Re-sense every frame** (not detect-once) | ✅ **extensively built** | `decider_run.py`: EXEC-RSI floors/ceilings, EXEC-RSI-HARD-FLOOR, z-score freshness, EMA300 re-validation, per-source EXEC constants (`ACCEL_300_V3_*_EXEC_*` in hermes_constants), signal age/expiry gates; `signal_compactor.py`: HOTSET-FINAL-REVALIDATE, staleness decay. The AGENTS.md "v2 filters don't re-validate at execution" gotcha is **partially outdated** — many sources do re-validate; the v2 family (BB/bounce/momentum) may still lag |
| Cheap bright-feature detection over fancy AI | ✅ already won | `signal_compactor.py` (deterministic) replaced `ai_decider.py` (LLM, DEFUNCT); **and** `candle_predictor`/`candle_tuner` are dead code — see §3 |
| Stereo depth / focus = second axis | ✅ built | Confluence gate (2+ source types), MTF, liquidation map + price |
| Identity freeze — don't switch bees mid-shot | ✅ mostly | `signal_metadata` frozen at entry (DRIFT-E fix: signal-time RSI, not live); watchdog reads stored `meta_rsi`. ⚠️ Known dead identity field: `trades.regime` 576/576 NEUTRAL (brain_auditor side-find, already flagged) |
| Gain tuning (anti-oscillation) | ✅ done empirically | TRAILING_DISTANCE_PCT 1.0%→0.20% saga (breakeven-lock bug → fixed) is textbook PID gain tuning |
| **Loop rate > target speed** | ⚠️ **the one open axis** | See §4 |

## 3. Side-find (severity: low, cleanup): the "fancy AI" predictor is dead code

- `hermes-candle-predictor.service`: **inactive (dead)**, static, no timer anywhere.
- `hermes-candle-tuner.service`: **inactive (dead), disabled**, no timer.
- Both scripts still reference `signal_gen` (`candle_predictor.py:581` "Data
  fetching (from signal_gen)") — **removed 2026-05-06** per run_pipeline header.
- `/var/log/candle-predictor.log`: empty.

The LLM 4h-direction predictor (qwen2.5:1.5b + inversion hacks + token overrides)
was the one remaining "fancy identification" layer. It hasn't run in ~7 months.
Fielding's principle — fast simple sensing beats complex identification — is
already the live architecture; this is just unbuilt scaffolding left behind.
**Suggested fix:** delete both services + `candle_predictor.py`/`candle_tuner.py`.
Verified: **no imports anywhere** (grep clean); only reference is
`smoke_test.py:45` listing `candle_predictor.py` in its log-expectation map —
that entry goes with the cleanup. Awaiting CEO word; not touching per
"don't break anything" without confirmation.

## 4. The open axis: loop rate ("camera frame rate")

Verified cadence (run_pipeline.py header + timers):

| Loop | Rate |
|---|---|
| `position_manager` (trail/exit levels, open-position care) | **every 1 min** (STEPS_EVERY_MIN) |
| `pending_order_monitor` (armed conditional orders) | every 1 min (CEO directive: fill THIS cycle) |
| `price_collector` | every 1 min (standalone timer) |
| `trade_watchdog` | every 30 min |
| Hard SL/TP on Hyperliquid | **server-side** (`hl_sl_order_id`, `hl_tp_order_id`) — protected between loops |

**The math:** the camera takes exactly 1 frame per market candle. A 1m candle's
wick — the stop-hunt weapon — is *invisible* between frames: the trail cannot
react inside the bar. Hard stops are safe (server-side); **trail levels and
management decisions have an intra-minute blind spot**, and that blind spot is
precisely where wick stop-hunts live (BANANA / stop-hunt lessons).

Fielding's lesson applies directly: when you can't predict the bee, raise the
frame rate or accept the blur. But — **exit/loop research is occupied ground**:
`tp_vs_trail_sim.py` is CEO-approved and pre-registered (arms A2–A5), the
sailboat control-theory verdict stands (Phase 1 YES: safety limits with
calibration; Phase 2–5 MODIFY, blocked on signal starvation; Phase 6 DEFER),
and trail-level *history* isn't stored (only final `trailing_stop_price`), so a
giveback-between-frames audit isn't measurable from current data without
instrumentation.

**Recommendation:** do NOT change loop rates now. If pursued later: (1)
instrument trail-level changes in shadow (pattern: `exit_optimizer_shadow`),
(2) measure MFE→exit giveback vs frame interval, (3) route the result into the
`tp_vs_trail_sim` context as a pre-registration addendum — CEO decides.

## 5. What to take from this article (summary)

1. **Validation, not novelty:** the feedback architecture is already ~80% built;
   the four Pong refutations + this article agree — stop investing in
   prediction, invest in sensing/correction.
2. **One cleanup:** dead `candle_predictor`/`candle_tuner` stack (§3) — one-line
   confirmation from CEO, then delete.
3. **One never-varied axis:** loop rate vs intra-bar wicks (§4) — measurement
   question, CEO-gated, route through existing pre-registered study.
4. **One recurring failure mode to keep watching:** identity drift ("switched
   bees") — DRIFT-E fixed the feature recorder; `trades.regime` still dead
   (known); audit any new metadata reads for live-vs-frozen drift.
5. The original question — *"where will the ball land?"* — closes here: **you
   don't ask; you track, correct, and damp.** The bee never predicts where the
   bee will be either.

### Sources
- Article: https://www.hackster.io/news/high-speed-camera-robot-can-track-a-bee-in-real-time-f8cc477ac408 (via r.jina.ai)
- Project video: https://youtu.be/enNRvZ5BhjM
- Prior: `brain/2026-12-09_pong-predictive-logic-analysis.md` (Pong thread, §6 verdicts)
