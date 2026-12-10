# Bee-Tracking Feedback Control → Hermes (2026-12-10)

> **AUDIT (own-conclusions, 2026-12-10):** Verdict `PARTIAL/AGREE/PARTIAL/AGREE/PARTIAL/AGREE/PARTIAL`
> on claims 1–7 — full report in `brain/verdicts/2026-12-10-bee-analysis-verdict.md`.
> Core architecture mapping survived. **Major correction: hard SL/TP are NOT
> server-side** — every exit in Hermes is software-side at a sampled mid price;
> the intra-bar blind spot is total, not partial (§4). Also corrected: timer
> units DO exist for candle_predictor (disabled), no `signal_gen` import exists
> (docstrings only — my grep was a false positive, already known at
> `automation/error_alerts.md:510`), the script RUNS when invoked, v2 exec
> re-validation is narrower and more fail-open than "may lag", tp_vs_trail_sim
> is already closed NO SHIP, `trades.regime` numbers were off, and the "~80%"
> figure is unverifiable. Bee-article facts all confirmed; "no trajectory math"
> and the frame-rate extension are my inferences, not the article's.

**TL;DR:** The bee-tracking robot ([Hackster/Jeremy Fielding](https://www.hackster.io/news/high-speed-camera-robot-can-track-a-bee-in-real-time-f8cc477ac408),
retrieved via r.jina.ai; [video](https://youtu.be/enNRvZ5BhjM))
is the answer to the question Pong couldn't answer: **when the target is
unpredictable, stop predicting and close a feedback loop** — cheap detection,
error-vs-setpoint correction, damped gains, loop faster than the target.
Inventory: Hermes runs much of this architecture (execution-time re-validation
exists but with a real v2 gap, deterministic compactor replaced the LLM decider,
trailing = tighten-only ratchet controller, thesis frozen at entry). Findings
after audit: (1) **all exits are software-side** — `hl_sl/hl_tp_order_id` are
0/6,955, no open exchange orders, `ATR_HL_ORDERS_ENABLED=False` → **no
protection between frames at all** (auditor escalated my "trail-only blind spot"
to a total one, §4); (2) `candle_predictor`/`candle_tuner` are **never
scheduled** (timer units exist but disabled/invalid; the scripts run fine when
invoked — dead by scheduling, not by breakage); (3) 9 signal files carry
function-local imports of the deleted `signal_gen` — none registered, dead
files (§3b); (4) v2 exec re-validation covers 1 source, 2 of 8 conditions,
fail-open — the AGENTS.md staleness example **still passes today** (§2).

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
left of center, slide left*. (Auditor: article confirms all six mapped facts
verbatim; "no trajectory math anywhere" is my inference — the article does list
"calculating subject movement between frames" as a difficulty — and the
frame-rate framing is my extension; the article never discusses frame rate.)

This is the capstone to the Pong thread: four independent refutations showed
raw slope forecasts nothing on market data (its only validated use is *fading
extremes* — `brain/linreg-fade-research.md`). The bee says that budget goes to
**sensing speed, correction, and gain damping** instead.

## 2. Inventory — Fielding's components vs what Hermes already runs

(Searched before building; auditor independently re-verified each.)

| Bee component | Hermes status | Evidence (post-audit) |
|---|---|---|
| No prediction, error feedback | ⚠️ partial | Trailing = **tighten-only deadband ratchet**: `trail = peak × (1 − 1.20%)`, gain applied to favorable excursion from peak, error is the output not the input, **no integral term**. Closest honest label: P-controller on peak, not on thesis error. No protective-reaction function exists at all |
| **Re-sense every frame** (not detect-once) | ⚠️ **real gap found** | Single decider choke point `execute_trade()` (decider_run.py:2890) carries global EXEC-RSI floors/ceilings + 900s freshness, Z-FLIP freshness, ACCEL-STALE-MAX + full re-detection, EMA300 fail-closed, gap re-validation, per-source EXEC constants. **BUT the `V2 EXECUTION-TIME RE-VALIDATION` block (decider_run.py:3542) matches only `bb-bounce-v2-long`, re-checks only velocity+momentum, and is fail-open** — BB width, RSI_MIN/MAX=35/60, bounce, volatility, min-age never re-checked; **v2 SHORT gets nothing**. The AGENTS.md example (RSI 44.6→31.28) **still passes today**: global exec LONG floor is 20, not v2's 35. Compactor's HOTSET-FINAL-REVALIDATE re-runs detection only for `ema300-dip-long` |
| Cheap bright-feature detection over fancy AI | ✅ already won | `ai_decider.py` deleted (commit 437b3f07), no importers (AST), signal_compactor has zero LLM/network calls. candle_predictor = last fancy layer, never scheduled (§3). Note: `brain.py` also calls qwen2.5:1.5b (`call_ollama`) for thought-metadata — not trade decisions |
| Stereo depth / focus = second axis | ✅ built | Confluence gate (`CONFLUENCE_REQUIRED=True`, `len(src_parts)<2` blocks) — **with two exemptions I missed: `CONFLUENCE_NEUTRAL_RELAX=True` and `STANDALONE_BYPASS_SIGNALS`**; MTF; liquidation map + price |
| Identity freeze — don't switch bees | ✅ mostly | `signal_metadata` frozen at entry (`--signal-metadata-json`; auditor: 146/146 7d rows populated; watchdog reads stored `meta['rsi_14']`). ⚠️ `trades.regime` is dead: **all-time 0 rows ever non-NEUTRAL** (30d = 517: 445 NEUTRAL + 72 NULL ≈14%; the "576/576" figure ≈ a 35-day window — original number unreproducible). `volatility_regime` and `entry_regime_4h` are healthy — only bare `regime` is dead |
| Gain tuning (anti-oscillation) | ✅ done empirically | TRAILING_DISTANCE_PCT 1.0%→0.20% saga = textbook gain tuning |
| **Loop rate > target speed** | 🔺 **the open axis — escalated** | See §4: the blind spot is total, not partial |

## 3. Side-find (severity: low, cleanup): the "fancy AI" predictor is never scheduled

Corrected per audit — conclusion holds, my supporting facts did not:

- Services `hermes-candle-predictor.service` (static) + `hermes-candle-tuner.service`
  (disabled): both **inactive (dead)** ✓
- **"No timer anywhere" was WRONG:** three timer unit files exist
  (`candle-predictor.timer`, `hermes-candle-predictor.timer`,
  `hermes-candle-tuner.timer`) — all disabled+inactive; the tuner's
  `OnCalendar=0 * * * *` is unparseable and ignored by systemd every cycle.
- **"Reads the removed signal_gen" was WRONG:** AST scan shows no import — only
  docstrings (lines 5/581/584); this false positive was already logged at
  `automation/error_alerts.md:510`. **The scripts RUN when invoked** (auditor
  live-tested: fetched HL data, "Predicting 131 tokens", tuner exited n=0 —
  no file changes, git clean).
- Dead by *scheduling*, not breakage. Last real run **2026-05-09** (wandb
  forensics: 1,561 runs in 2026-04, one on 05-09, none since) → "~7 months" ✓.
  (`signal_gen.py` left the pipeline 2026-05-06, was *deleted* 2026-08-27.)
- No code imports either script (AST sweep) — but references live in
  `smoke_test.py:45`, `stage-trading.py`, the `candle-predictor-tuner` skill,
  and the `agent-diagnostic` skill.

**Suggested fix:** delete both services + both scripts + those four references,
after CEO word. (Transparency: the auditor accidentally launched both while
testing — both exited cleanly, nothing modified.)

### 3b. Side-find (severity: low, dead files): 9 signal files import deleted `signal_gen`
Verified myself: `phase_accel, pump_catcher, ma_cross_5m, macd_1m, ema20_50,
range_finder_short, ema9_sma20, gap_300, momentum_leaderboard` each carry a
**function-local** `from signal_gen import …` (so no import-time crash) against
a module deleted 2026-08-27 → ImportError if those paths ever execute.
**None are registered in `signals/__init__.py`** and none appear in recent
pipeline logs → dead files, not active errors. Cleanup candidates alongside §3;
their signal-type strings (`gap-300`, `phase-accel`) still exist in
signal_compactor's multiplier map (harmless).

## 4. The open axis: loop rate — **escalated by audit to total blind spot**

Corrected cadence (verified by auditor incl. measured intervals):

| Loop | Rate |
|---|---|
| `position_manager` (trail/exit checks) | every 1 min scheduled — **measured avg 73.5s, max 203s** |
| `pending_order_monitor`, signal steps | every 1 min |
| `price_collector` | **30s** (not 1min as first written) |
| `profit-monster`, `cut-loser` | 1 min each (omitted from first draft) |
| `guardian` | **5 min** (code comment at position_manager:2798 claims 60s — wrong) |
| `trade_watchdog` | 30 min |

**The escalation — hard SL/TP are NOT server-side (first draft was wrong):**
- DB `hl_sl_order_id` / `hl_tp_order_id`: **0 / 0 of 6,955 rows**; no code writes them.
- Live check: `_get_cached_open_orders()` → `[]` and independent HL `openOrders`
  → `[]` while positions API returns the live BTC SHORT.
- `ATR_HL_ORDERS_ENABLED = False` (position_manager:263) → `place_tp_sl_batch()`
  has zero live callers; `replace_sl()`'s only caller can only modify a
  non-existent order; `reconcile_tp_sl()` DEPRECATED. No recorded rationale in
  OpenMemory for why it's off — **needs CEO input**.
- **Everything is software-side at a sampled mid price:** `check_atr_tp_sl_hits`
  is `cur = float(pos['current_price']); if cur <= sl` (one `get_allMids()`
  sample); trail levels and MFE peaks are `max(existing, cur_price)` — **wicks
  never enter the trail level or MFE either**; `grep candles_1m position_manager.py`
  → 0 hits; last-7d exits all software-side (`profit-monster-trail 55,
  atr_sl_hit 20, hard_max_loss 18…`). `trailing_stop_price`: **0/6,955 NULL**
  (not "only final stored" as first written).

**Implication:** the camera takes ~1 frame per market candle (with 200s worst
gaps), and there is **no shutter-independent protection at all** — a wick
stop-hunt between frames blows through the software stop with slippage; MFE
accounting is blind to wicks too. This is *worse* than the first draft's
"trail-only" framing. It is also not a new regression: the system has exited
software-side for months and survived — but the exposure is real and unmeasured.

**Constraints on any fix (corrected):**
- `tp_vs_trail_sim.py` is **already closed — status `done`, disposition
  NO SHIP, 2026-11-22 (n=142)** — so "route results into it" (first draft) is
  stale. Any loop-rate or exchange-order work needs a **new** pre-registration
  / CEO consult.
- Sailboat control-theory verdict stands: Phase 1 YES (safety limits with
  calibration), Phase 2–5 MODIFY (blocked on signal starvation), Phase 6 DEFER.
- Trail-level *history* isn't stored (nothing is stored — see above), so a
  giveback-vs-frame-rate audit needs shadow instrumentation first
  (pattern: `exit_optimizer_shadow`).

**Recommendation unchanged but sharpened:** do NOT change loop rates or enable
exchange orders today. If pursued: (1) instrument trail/stop decisions in
shadow, (2) measure wick-through giveback vs frame interval, (3) bring a NEW
pre-registration to the CEO covering both frame rate and `ATR_HL_ORDERS_ENABLED`.

## 5. What to take from this article (post-audit summary)

1. **Validation, not novelty:** the feedback architecture is largely built; the
   four Pong refutations + this article agree — stop investing in prediction,
   invest in sensing/correction.
2. **One cleanup (facts corrected):** candle_predictor/candle_tuner are
   never-scheduled (not broken) + 9 dead signal files with `signal_gen`
   imports — one CEO word, then delete (§3, §3b).
3. **One real gap found by the audit:** v2 execution re-validation is 1 source,
   2-of-8 conditions, fail-open — the documented staleness bug still reproduces
   (§2). This is concrete, root-cause, and independent of the bee framing.
4. **One escalated exposure:** total software-side stop blind spot (§4) —
   measure before changing; CEO-gated.
5. **One recurring failure mode:** identity drift ("switched bees") — DRIFT-E
   fixed the recorder; `trades.regime` dead (known); audit new metadata reads
   for live-vs-frozen drift.
6. The original question — *"where will the ball land?"* — closes here: **you
   don't ask; you track, correct, and damp.** The bee never predicts where the
   bee will be either.

### Sources
- Article: https://www.hackster.io/news/high-speed-camera-robot-can-track-a-bee-in-real-time-f8cc477ac408 (via r.jina.ai)
- Project video: https://youtu.be/enNRvZ5BhjM
- Verdict: `brain/verdicts/2026-12-10-bee-analysis-verdict.md`
- Prior: `brain/2026-12-09_pong-predictive-logic-analysis.md` (Pong thread, §6 verdicts)
