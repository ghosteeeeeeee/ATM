# Plan: Pong/Bee audit recommendations (2026-12-10)

**Source:** own-conclusions audits of the Pong analysis
(`brain/verdicts/2026-12-09-pong-analysis-verdict.md`) and the bee
feedback-control analysis (`brain/verdicts/2026-12-10-bee-analysis-verdict.md`).
All items below came out of those two audits. Analyses:
`brain/2026-12-09_pong-predictive-logic-analysis.md`,
`brain/2026-12-10_bee-feedback-control-analysis.md`.

**Core question — "where will the ball/bee/price land" — is tracked separately**
and is under its own independent audit at time of writing (own-conclusions run
on the prediction question itself, not on process claims).

---

## Items

### 1. v2 execution re-validation gap — HIGH severity, live correctness
`bb-bounce-v2` family checks BB width, RSI 35–60, bounce, volatility,
min-age **at detection only**. The `V2 EXECUTION-TIME RE-VALIDATION` block
(decider_run.py:3542) matches **only `bb-bounce-v2-long`**, re-checks **only
velocity + momentum**, and is **fail-open**; **v2 SHORT gets nothing**. The
AGENTS.md documented staleness example (RSI 44.6 at detection → 31.28 at
execution) **still passes today** because the global exec LONG floor is
`LONG_RSI_FLOOR=20`, not v2's 35.
- Fix shape: re-check the full v2 condition set at `execute_trade()` for both
  v2 directions, fail-closed; align or supersede the global floor for v2
  sources; constants in `hermes_constants.py`.
- Gate: independent backtest → shadow rollout (`automatic-implementation`) →
  CEO. Not before.
- Status: **OPEN**

### 2. No exchange-side stops exist — HIGH severity, architecture
`hl_sl_order_id`/`hl_tp_order_id` = **0/6,955 rows**, no code writes them,
live HL `openOrders` = `[]`, `ATR_HL_ORDERS_ENABLED = False`
(position_manager:263), `place_tp_sl_batch()` zero live callers,
`reconcile_tp_sl()` deprecated, `trailing_stop_price` 0/6,955 NULL.
**All exits are software-side at a sampled mid price** (measured avg 73.5s,
max 203s gaps) — a wick between frames blows through the software stop with
slippage; MFE/trail accounting is also mid-only (wicks invisible). No recorded
rationale for the flag being off found in OpenMemory.
- Next: **CEO decision.** If pursued: instrument first (item 3), then a new
  pre-registration covering exchange-side orders (see item 5 gate).
- Status: **OPEN — CEO**

### 3. Wick-through / loop-rate instrumentation — MED
Trail-level and stop decisions store no history (nothing does), so giveback
vs frame interval is unmeasurable today.
- Next: shadow instrumentation (pattern: `exit_optimizer_shadow`) → measure
  wick-through giveback vs frame interval → data for item 2/5.
- Status: **OPEN**

### 4. candle_predictor / candle_tuner cleanup — LOW, dead by scheduling
Both services inactive (tuner disabled); 3 timer units exist but all
disabled/inactive (tuner `OnCalendar=0 * * * *` invalid, ignored); scripts run
fine when invoked but nothing invokes them; last real run 2026-05-09.
- Delete: 2 service files + 2 timer files + `candle_predictor.py` +
  `candle_tuner.py` + references at `smoke_test.py:45`,
  `stage-trading.py`, skill `candle-predictor-tuner`, skill
  `agent-diagnostic`. (No code imports them — AST-verified.)
- Gate: CEO word (deletion).
- Status: **PENDING CEO**

### 5. 9 dead signal files importing deleted `signal_gen` — LOW
`phase_accel, pump_catcher, ma_cross_5m, macd_1m, ema20_50,
range_finder_short, ema9_sma20, gap_300, momentum_leaderboard` —
function-local `from signal_gen import …` (module deleted 2026-08-27),
**none registered in `signals/__init__.py`**, never in recent pipeline logs →
dead files, ImportError only if a dead path executes.
- Delete the 9 files (their signal-type strings in signal_compactor's
  multiplier map are harmless but can go too).
- Gate: CEO word (deletion).
- Status: **PENDING CEO**

### 6. `trades.regime` dead — LOW, known
All-time **0 rows ever non-NEUTRAL**; 30d = 517 (445 NEUTRAL + 72 NULL ≈14%).
`volatility_regime` and `entry_regime_4h` are healthy.
- Decide: populate at entry (cheap) or drop the column from dashboards/analytics
  so nobody queries it as real.
- Status: **OPEN**

### 7. Doc/comment drift — INFO
- `position_manager:2798` comment claims guardian is a "60s cycle"; timer is
  **300s**. Fix comment.
- AGENTS.md "v2 filters don't re-validate at execution" gotcha: keep — it is
  still accurate (item 1 proves it); optionally sharpen with the
  LONG_RSI_FLOOR=20 vs 35 detail once item 1 ships.
- Status: **NOTED**

---

## Priority order
**1 → 2 → 3** are the substantive chain (fix the known live gap; decide the
stop architecture; instrument either way). **4 → 5** are one-shot cleanups
awaiting a single CEO yes. **6 → 7** trivial.

Nothing here ships without its gate. Item 1 is the only one that is a plain
bug fix; even that goes through backtest + shadow per house rules.
