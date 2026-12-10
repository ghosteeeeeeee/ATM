# Independent verdict — 2026-12-10 bee-feedback-control analysis

Auditor: bee-auditor (fresh-eyes, no priming). Date: 2026-12-10. All commands below were run by me; no other agent's output or scripts were trusted.

---

=== INDEPENDENT VERDICT ===
Claim: (1) Execution-time re-validation is extensively built in Hermes — EXEC-RSI floors/ceilings, z-score freshness, EMA300 re-validation, per-source EXEC constants, HOTSET-FINAL-REVALIDATE — and the AGENTS.md gotcha "v2 filters don't re-validate at execution time" is now PARTIALLY OUTDATED (many sources re-validate; v2 family may still lag).
Verdict: PARTIAL
Evidence:
  * Extensive = TRUE, verified in code (my greps):
    - decider_run.py: `execute_trade()` (line 2890) is the single DECIDER choke point. Global exec-time RSI block at 2984-3176: `[EXEC-RSI]`, `[EXEC-RSI-HARD-FLOOR]`, `[EXEC-RSI-FLOOR]`, `[EXEC-RSI-CEILING]`, `[EXEC-RSI-DETECT-*]`, fail-closed for SHORT when exec RSI unavailable, `compute_rsi(..., max_age_s=900)` with 1m fallback.
    - Z-Score Freshness / Z-FLIP at 5697-5712 (direction-flip block), ACCEL-STALE-MAX hard 10-min age gate at 5729-5743, per-source re-detection (`detect_accel_300_v3_short/long`, `_v4_short`, `_v2_short`, `_v2_long_5m`) at 5757-6031.
    - Per-source EXEC constants exist but ONLY for accel-300-v3: `ACCEL_300_V3_LONG_EXEC_RSI_MIN=50`, `..._LONG_EXEC_PRE15_MIN`, `ACCEL_300_V3_SHORT_EXEC_RSI_MAX=50`, `..._SHORT_EXEC_Z_MAX` (hermes_constants.py:3420-3467) — used at decider_run.py:5833-5901.
    - EMA300 re-validation: `[EMA300-CHECK]` for `ema300-dip-short` at 6116-6178 (C1/C3/C7, fail-closed), gap re-validation "must still be >= 2.0% below EMA300" at 5935, `[ACCEL-V2-LONG-STALE]` price-below-EMA300 at 5773.
    - MAXXED exec backstop `[EXEC-MAXXED-BLOCK]` at ~2960, LONG-BYPASS-SHORT-BIAS exec block, plus a second copy of that block on the other open path `process_delayed_entries` (line 927/1050).
    - signal_compactor: staleness decay `staleness_mult = max(0, 1 - age_m*0.1)` (1526) and expiry at staleness=0; `HOTSET-FINAL-REVALIDATE` exists but is NARROW: my read of signal_compactor.py:5610-5627 shows it re-runs the detection function ONLY for `src == 'ema300-dip-long'`. Same narrowness for PRESERVE-REVALIDATE (5810) and RESCUE-REVALIDATE (6187).
  * "AGENTS.md gotcha is partially outdated" = PARTIALLY true, and the analysis's own hedge ("v2 family may still lag") is *more* true than stated:
    - decider_run.py:3542-3563 has a block literally titled `── V2 EXECUTION-TIME RE-VALIDATION ──`, but it matches ONLY `'bb-bounce-v2-long' in source`, re-checks ONLY velocity (`BB_BOUNCE_V2_VEL_MIN=-0.01`) and momentum (`BB_BOUNCE_V2_MOM_MIN=0.0`), and is **fail-open** (`except → log ... (fail-open)`).
    - NOT re-checked at execution for v2: BB width (`BB_BOUNCE_V2_BB_WIDTH_MAX=2.5`), RSI_MIN=35 / RSI_MAX=60, bounce strength, near-lower-BB touch, volatility, min_age. `grep -i bb_width|bollinger decider_run.py` → 0 hits.
    - `bb-bounce-v2-SHORT` gets NO exec recheck at all (`grep 'bb-bounce-v2' decider_run.py` → only line 3546 v2-long).
    - Decisive adversarial check on the AGENTS.md example itself: the documented failure was "RSI 44.6 at detection (passes RSI_MIN=35) → 31.28 by execution". The global exec LONG floor is `LONG_RSI_FLOOR = 20` (hermes_constants.py:1329), so RSI 31.28 **still passes today**. The v2's own RSI_MIN=35 is never re-applied at execution. So the gotcha's concrete failure mode is NOT fixed — only the extreme tails are.
Confidence: HIGH
Notes: "Extensively built" is accurate for RSI/ATR/vol/age/staleness and for accel-300-v3 specifically. The word "extensively" hides that coverage is per-source and uneven: one source gets full re-detection, one gets a fail-open 2-of-8-condition recheck, most get none. The analysis's phrasing is defensible as written (it flags the v2 family), but a reader will over-estimate coverage. AGENTS.md is better described as "still correct for v2's own thresholds, outdated for global RSI floors".

=== INDEPENDENT VERDICT ===
Claim: (2) candle_predictor.py / candle_tuner.py are DEAD CODE — services inactive (tuner disabled), no timers anywhere, both reference the removed signal_gen module (removed 2026-05-06), /var/log/candle-predictor.log empty, no code imports them (only smoke_test.py:45), hasn't run in ~7 months.
Verdict: PARTIAL (conclusion right, three supporting facts wrong)
Evidence:
  * Services: TRUE. `systemctl status hermes-candle-predictor.service` → `static`, `inactive (dead)`; `hermes-candle-tuner.service` → `disabled`, `inactive (dead)`.
  * "No timers anywhere": FALSE as written — **three timer unit files exist**: `/etc/systemd/system/candle-predictor.timer`, `hermes-candle-predictor.timer`, `hermes-candle-tuner.timer`. All three are `disabled` + `inactive (dead)` and none appear in `systemctl list-timers --all`. Bonus: `hermes-candle-tuner.timer` has a *broken* spec — systemd logs `Failed to parse calendar specification, ignoring: 0 * * * *` (invalid OnCalendar; correct form would be `OnCalendar=*-*-* 00:00:00`). And `candle-predictor.timer` points at a non-existent `candle-predictor.service`. Net effect = nothing scheduled, so the substance holds; the absolute "no timer anywhere" does not.
  * "References the removed signal_gen module": FALSE as a breakage reason. AST scan of candle_predictor.py/candle_tuner.py → imports: `paths, sqlite3, json, time, os, sys, subprocess, statistics, argparse, collections, wandb, hermes_log` — **no `signal_gen` import**. signal_gen appears only at lines 5 (docstring), 581 (section header comment), 584 (docstring). automation/error_alerts.md:510 already records this as a false positive ("only comments mention signal_gen").
  * It is not even broken: I ran `python3 candle_predictor.py --help` (it ignores --help) and it **launched a real run** — fetched HL market data for 9 tokens, printed "Predicting 131 tokens (base=30, watched=101)" before I killed it at 60s. `candle_tuner.py` also runs (exited cleanly: "ANALYSIS: n=0 overall_acc=0.0% … Not enough predictions yet"). I made no file changes (`git status --porcelain` clean; both files still mtime Jul 28).
  * Empty log: TRUE. `ls -la /var/log/candle-predictor.log` → 0 bytes, mtime Sep 7 14:40 (journalctl for the units: "No entries"). `candle-tuner.log`/`.err.log` (the tuner's declared log targets) don't exist.
  * No code imports them: TRUE. AST sweep of /root/.hermes/scripts/**/*.py → `candle_predictor -> NONE`, `candle_tuner -> NONE`, `ai_decider -> NONE`. Other *non-import* references the analysis missed: `scripts/skills/productivity/update-git/scripts/stage-trading.py:31`, the whole `skills/trading/candle-predictor-tuner/` skill ("Runs as a cron job every hour"), `skills/devops/hermes-agent-diagnostic/SKILL.md:232`, `.skills_prompt_snapshot.json`, `automation/error_alerts.md`, `pipeline_health_report_2026-04-17.txt`. Plus `smoke_test.py:45` (confirmed).
  * "Hasn't run in ~7 months": TRUE, independently confirmed by wandb forensics. `ls /root/.hermes/scripts/wandb/offline-run-*` = 1563 dirs: **1561 in 2026-04, 1 on 2026-05-09, then none until mine today (2026-12-10)**. Last real run ≈ 2026-05-09 → 6.9 months. Corollary date check: `git log --diff-filter=D -- scripts/signal_gen.py` → deleted in commit **437b3f07, Thu Aug 27 2026** (the run_pipeline comment "signal_gen removed 2026-05-06" = when it left the *pipeline*, per skills/trading/hermes-pipeline-debug/SKILL.md:60; ai_decider.py was deleted in the same Aug 27 commit). So "~7 months since last run" is right for the wrong-ish stated reason.
  * Side-find: `data/predictions.db` table `predictions` = **0 rows** (mtime touched only by my run). The tuner's `n=0` isn't just "not scheduled" — there is nothing to tune.
Confidence: HIGH
Notes: The recommendation (delete) is still right — it's unscheduled, unused, unloved. But "reads the removed signal_gen" and "no timer anywhere" are both factually wrong and both were checkable. Also worth flagging: 9 files in `scripts/signals/` (phase_accel, pump_catcher, ma_cross_5m, macd_1m, ema20_50, range_finder_short, ema9_sma20, gap_300, momentum_leaderboard) carry **function-local `from signal_gen import ...`** statements that will raise ImportError if those paths execute — same cleanup class, and none of them are covered by the analysis.

=== INDEPENDENT VERDICT ===
Claim: (3) Management cadence = exactly 1 frame per market candle (position_manager / pending_order_monitor / signal steps every 1 min via STEPS_EVERY_MIN, price_collector 1-min standalone timer, trade_watchdog 30 min, hard SL/TP server-side on Hyperliquid via hl_sl_order_id/hl_tp_order_id), and THE CRITICAL SUB-CLAIM: intra-minute wicks are invisible to the trail — the trail cannot react inside the bar.
Verdict: PARTIAL — blind-spot sub-claim AGREE (and it is worse than stated); cadence and "server-side" facts DISAGREE
Evidence:
  * Cadence, my checks:
    - `hermes-pipeline.timer` = `OnCalendar=*:0/1:00` (every minute) ✓. STEPS_EVERY_MIN = `['pending_order_monitor','signal_analyst','breakout_engine','signals_runner','decider_run','position_manager','hermes-trades-api']` ✓ (run_pipeline.py:38).
    - **Measured, not assumed**: 60 `Running position_manager` lines in the last 60 min → avg interval **73.5 s, max 203 s** (last 30 intervals: 50,150,52,42,57,141,46,43,60,124,59,61,72,147,49,41,51,134,41,78,58,142,58,49,53,152,52,47,50 s). So it is *≈1.2 frames per 1m candle with periodic 2–3 bar gaps*, not "exactly 1".
    - `hermes-price-collector.timer` = **`OnUnitActiveSec=30s`**, description "every 30s"; journal shows runs finishing 05:41:31 / 05:42:09 / 05:42:21… i.e. ~38 s wall-clock cycles. Analysis says "every 1 min" — wrong (it's 30 s).
    - `hermes-trade-watchdog.timer` = `OnUnitActiveSec=30min` ✓ (starts 05:13:09 and 05:43:09).
    - The analysis also *undercounts* the management loops: `profit-monster.timer` (every 1 min, and it is the single largest exit source: 55/… of last-7d closes are `profit-monster-trail`), `cut-loser.timer` (every 1 min), `hermes-hl-sync-guardian.timer` (**5 min**, not the "60s cycle" position_manager.py:2798 claims). All sample a single instant.
  * **ADVERSARIAL TEST — does position_manager read candle high/low?** No. I read `check_atr_tp_sl_hits` (577-750): every decision is `cur = float(pos['current_price']); if cur <= sl` / `cur >= tp` — one sampled mid. `refresh_current_prices()` (2785+) sources price from `hc.get_allMids()` (line 2849) — a single snapshot. Peak tracking is `new_high = max(existing_high, cur_price)` (3143) — peak is built from *samples*, not candle highs, so wicks also never enter `highest_price`/`lowest_price` and therefore never enter the trail level or MFE. `grep -n "candles_1m" position_manager.py` → **0 hits**; the only candle reads are 1h/5m for ATR and exit-momentum. Exit reasons last 7d are all software closes (`profit-monster-trail 55, atr_sl_hit 20, hard_max_loss 18, …`) with no wick-aware path anywhere: I grepped cut_loser, profit_monster, hl-sync-guardian, trade_watchdog — trade_watchdog reads `candles_1m` but only **closed** `is_closed=1` closes for confirmation, never high/low against a stop. → **The blind-spot claim survives: AGREE, HIGH confidence.** And it is understated: the trail level itself is computed from a ~73.5 s-spaced sample chain, so both (a) reacting to a wick and (b) noticing a wick happened (peak/MFE) are impossible inside the bar.
  * **"Hard SL/TP on Hyperliquid are server-side (hl_sl_order_id/hl_tp_order_id)" — DISAGREE, HIGH confidence.** Three independent lines of proof:
    1. DB: `SELECT count(*) FILTER (WHERE hl_sl_order_id IS NOT NULL), … FROM trades` → **0 / 0 of 6,955 rows**. The columns exist but no code writes them (`grep -rn "hl_sl_order_id" scripts/` → 0 hits; repo-wide only skill docs/logs).
    2. Live exchange: `hyperliquid_exchange._get_cached_open_orders()` → `[]`; independent second path `_hl_info({"type":"openOrders","user":"0x324a…26E7"})` → `[]`, while `get_open_hype_positions()` returns the live BTC SHORT — so the account/address is right and there are **zero resting trigger orders**.
    3. Code: `ATR_HL_ORDERS_ENABLED = False` (position_manager.py:263) — "Kill switch: disables pushing SL/TP orders to Hyperliquid… Hermes self-closes on ATR hits internally"; `_execute_atr_bulk_updates` is never called (only referenced behind that flag, plus `globals().get(...)` at 3422). `place_tp_sl_batch()` has **zero live callers** (grep: only the def, plus commented-out refs in cascade_flip.py:461-464 and pump_hunter.py:663-669); `replace_sl()` has exactly one live caller, trade_watchdog.py:3184, and it can only *modify* an existing order — there is none to modify. `reconcile_tp_sl()` is DEPRECATED/disabled (hl-sync-guardian.py:4422). `trailing_stop_price` is likewise **0/6,955 non-null** — never written by any script.
    → So the analysis's stated *mitigant* ("hard stops are safe, server-side, protected between loops") is false, and the evidence it cites (the two order-id columns) is dead. The correct conclusion is stronger than the analysis's: **there is no server-side protection at all; every exit path is software-side at ~30 s–73.5 s sampling, and an exchange-side trigger order would in fact have covered the intra-bar gap the analysis is worried about.**
Confidence: HIGH
Notes: Two more code-level inaccuracies found while checking: position_manager.py:2798 says guardian runs a "60s cycle" (timer is 300 s), and position_manager.py:718 asserts "no stale trigger orders exist" while also claiming BUG-8 pushed trailing SLs to HL (it doesn't — the push is behind the False kill switch). Methodological flaw in the analysis: it derived cadence from the *timer declarations* and never measured actual execution intervals or checked for a second/authoritative exit path (the exchange).

=== INDEPENDENT VERDICT ===
Claim: (4) signal_compactor (deterministic) replaced ai_decider (LLM, DEFUNCT), so the "yellow-pixel cheap detection" principle already won; the remaining "fancy AI" layer is candle_predictor (qwen2.5:1.5b).
Verdict: AGREE (with one omitted live LLM)
Evidence:
  * ai_decider defunct: `ls scripts/ai_decider.py` → No such file; deleted in commit 437b3f07 (2026-08-27); `ai-decider.timer`/`.service` = disabled; AST sweep over all scripts → `ai_decider -> NONE`; run_pipeline.py header documents removal 2026-04-16 and that brain.py's import is "for backward compat only" (there is no file to import).
  * signal_compactor deterministic: file header line 3 "Deterministic hot-set compactor (LLM-free)"; my grep for `requests|openai|httpx|urllib|ollama|11434|chat/completions|subprocess.run|Popen|call` in signal_compactor.py → **zero hits**. Runs via `hermes-signal-compactor.timer` every minute (observed firing 05:29:00).
  * candle_predictor is an LLM: `MODEL = 'qwen2.5:1.5b'`, `OLLAMA_URL = 'http://127.0.0.1:11434/api/generate'`, plus `MINIMAX_MODEL = 'MiniMax-Text-01'` (candle_predictor.py:32-33, 1084).
  * Omission: **brain.py is also a live qwen2.5:1.5b caller** — `call_ollama()` (brain.py:100-133) is invoked at brain.py:202 inside `extract_and_store()` for thought/metadata extraction, and wasp.py POSTs to `/api/generate` as a health probe. Neither is a *trade-decision* layer, so the claim survives on its intended meaning, but "the remaining fancy AI layer is candle_predictor" is not literally exhaustive.
Confidence: HIGH
Notes: The mapping "cheap deterministic sensing beat fancy identification" is fair: compactor is scoring/arithmetic, and the one identification-grade model in the trading path is the unscheduled predictor.

=== INDEPENDENT VERDICT ===
Claim: (5) Aggregate — "Hermes already runs ~80% of the feedback architecture": trailing stops = proportional controller on price error; signal_metadata frozen at entry (DRIFT-E); confluence gate = second axis (2+ source types).
Verdict: PARTIAL (two of three mappings solid, the P-controller one is loose)
Evidence:
  * signal_metadata frozen at entry: **AGREE**. decider_run passes `--signal-metadata-json` built from the hotset at entry (3479-3481); 7d closed trades: `count(*) FILTER (WHERE _signal_metadata NOT IN ('{}','null'))` → **146/146 populated**; open trade 17372 carries `rsi_14, size_mult, meta_source, btc_ema300_dist_pct, …`; trade_watchdog reads `meta['rsi_14']` into `trade['meta_rsi']` (lines 250-252, 300-302) rather than live RSI. DRIFT-E fix files exist (`brain/verdicts/bug-hunter-drift-e-fix.md`).
  * Confluence = second axis: **AGREE**. `CONFLUENCE_REQUIRED = True` (hermes_constants.py:4280, "DO NOT DISABLE"); enforcement `if CONFLUENCE_REQUIRED and len(src_parts) < 2` → block at signal_compactor.py:5636 (hotset final), 6350/6376 (pending→approve), plus decider_run confluence handling. Caveats the analysis doesn't mention: `CONFLUENCE_NEUTRAL_RELAX = True` (4281) and the `STANDALONE_BYPASS_SIGNALS` list (3694) both deliberately admit single-type signals — i.e. the "second axis" has two documented exemptions.
  * Trailing = proportional controller on price error: **PARTIAL / loose**. The actual law is `trail = peak × (1 − TRAILING_DISTANCE_PCT)` (current 1.20%, hermes_constants.py:836), tighten-only, activated at `PM_TRAIL_ACTIVATE_PCT = 0.40%` with `PM_TRAIL_TIERS` (0/1.5/3/5% → 0.2/0.5/0.8/1.2%). Gain is applied to *favorable excursion from peak*, and only in one direction — error (price − stop) is the *output*, not the input. There is no integral term and no error-driven correction in the control-theory sense. Calling it "a proportional controller on price error" is an analogy that would mislead anyone designing from it; "deadband ratchet with fixed gain on peak excursion" is what the code does.
  * The "~80%" number: unverifiable by construction (it's a rhetorical inventory, not a measurement). Component-wise I'd score it lower than 80% mainly because Claim 3's mitigant (server-side stops) is missing entirely — that's a whole Fielding-class function (fast protective reaction) that does *not* exist.
Confidence: MEDIUM-HIGH

=== INDEPENDENT VERDICT ===
Claim: (6) Sailboat control-theory verdict accurately recalled (Phase 1 YES: safety limits with calibration; Phase 2-5 MODIFY blocked on signal starvation; Phase 6 DEFER), and tp_vs_trail_sim.py is CEO-approved/pre-registered with zero live effect (registry entry with arms A0-A6, bar n>=30).
Verdict: AGREE
Evidence:
  * Sailboat: OpenMemory query returned the memory verbatim — `id a7ad49fc…`, procedural, salience 0.9999: *"CEO reviewed trading autopilot improvements plan (sailboat control theory → trading). Verdict: Phase 1 YES (safety limits with calibration), Phase 2-5 MODIFY (deploy after signal starvation fixed), Phase 6 DEFER. Files: /root/.hermes/automation/ceo/ceo_report.md"*. Also echoed in `logs/ceo/consult-20261106T035547Z.jsonl`. Exact match to the analysis's recall.
  * Registry: `data/shadow_disposition.json` → `entries[137]` (mirrored at `items[137]`): `id: tp-vs-trail-shadow`, `kind: shadow`, `started: 2026-11-22`, `owner: "CEO consult 20261122T044623Z (build: bug_hunter, log-only)"`, `threshold:` … *"Plus n >= 30 token-day-deduped trades … else UNDER-POWERED → extend, no verdict. A2/A4/A5/A6 are DIAGNOSTIC ONLY — only A3 can pass this study; a secondary arm requires a NEW pre-registration (no bar-shopping)"*, arms listed **A0 actual DB net, A1 trail-replay, A2 pure fixed TP 1.0%, A3 PRIMARY hybrid, A4 1.5%, A5 ATR-scaled, A6 rr2 known-loser control** → A0-A6 ✓, n>=30 ✓, `default_action: "NO CHANGE — zero live effect regardless"` ✓, `action_taken: "built scripts/tp_vs_trail_sim.py (commit 752ee24a, LOG-ONLY, zero edits to jup_exit_sim)"` ✓.
  * Two corrections: (a) the study is **already closed** — `status: done`, `done_at: 2026-11-22`, `disposition: NO SHIP (early close … n=142 deduped >=30 … bar FAIL i/iii)` — so §4's framing of it as a live pre-registration to "route results into" is stale; (b) §4 says "arms A2–A5" while the registry's primary is A3 with A0-A6 defined (matches the task's phrasing, not the analysis's §4). Also §4 says trail history "isn't stored (only final `trailing_stop_price`)" — `trailing_stop_price` is **0/6,955 non-null**, i.e. nothing trail-related is stored at all; the final level lives in `stop_loss`.
Confidence: HIGH

=== INDEPENDENT VERDICT ===
Claim: (7) trades.regime is dead — 30d closed trades are 576/576 NEUTRAL.
Verdict: PARTIAL (substance AGREE, numbers do not reproduce)
Evidence:
  * My query: `SELECT regime, count(*) FROM trades WHERE status='closed' AND close_time > now() - interval '30 days' GROUP BY 1` → **NEUTRAL 445, NULL/'' 72** (total 517). Non-null share = 445/445 = 100% NEUTRAL.
  * All-time: `SELECT regime, count(*) … GROUP BY 1` → NEUTRAL 3482, NULL 3463, **other 8** (all NULL/empty variants: the `regime IS NOT NULL AND regime<>'NEUTRAL'` query returns **0 rows** — there has literally never been a non-NEUTRAL value).
  * Window sweep I ran to try to reproduce 576: 30d→517, 31d→534, 32d→548, 33d→555, 34d→569, **35d→575**, 36d→592, 45d→921. So 576 corresponds to ~35 days, not 30 (or an older snapshot); open-time window gives 515, calendar-since-2026-11-10 gives 521. I cannot reproduce 576 under any 30-day definition.
  * Composition caveat: it is not "576/576 NEUTRAL" — ~14% of 30d rows have NULL regime. The correct statement is "100% of non-null regimes are NEUTRAL, and 14% are null".
  * Not dead, contrary to a blanket reading: `volatility_regime` (30d: EXTREME 218 / HIGH 178 / NORMAL 120 / FLAT 2) and `entry_regime_4h` (NEUTRAL 271 / LONG_BIAS 122 / SHORT_BIAS 117) are both healthy — only the bare `regime` column is dead.
Confidence: HIGH on substance, MEDIUM on the disputed number (I can't know which window the original used).

=== INDEPENDENT VERDICT ===
Claim: Bee-robot facts the analysis maps from (conventional CV not AI, yellow-pixel detection, stereo depth for focus, error-driven correction, PID-like anti-overshoot tuning, identity-switch failure mode).
Verdict: AGREE
Evidence: Fetched https://r.jina.ai/https://www.hackster.io/news/high-speed-camera-robot-can-track-a-bee-in-real-time-f8cc477ac408 (HTTP 200). Verbatim support:
  * "there wasn't room for any fancy modern AI stuff. Instead, it is all conventional computer vision."
  * "They can also find the bee by simply looking for yellow pixels on the black background. That is much, much faster than attempting to actually identify a bee."
  * "Two cameras, separate from the main camera … act in unison to provide stereo vision. Together, they can calculate depth — necessary for focus."
  * "If the yellow pixels are left of that desired point, the camera slides left until they match. The same is true for every other direction."
  * "There is some fine-tuning required to prevent overshooting and oscillations, similar to PID tuning, but that all comes down to adjusting a handful of parameters."
  * "the system changing which bee it tracks mid-shot."
Confidence: HIGH
Notes: One nuance: the article lists "calculating subject movement between frames, motion planning" among the *general* difficulties ("Consider everything that goes into that"), not as things Fielding's system omits. The analysis's "No trajectory math anywhere" is a reasonable inference from "the calculations are simple (and therefore fast)", but it is an inference, not a quote. Also, the article never discusses frame rate / "loop faster than the target" — that's the analysis's own extension, presented as if from the source.

---

## Summary table

| # | Claim | Verdict | Confidence |
|---|-------|---------|-----------|
| 1 | Exec-time re-validation extensive; AGENTS.md gotcha partially outdated | **PARTIAL** | HIGH |
| 2 | candle_predictor/tuner dead code, signal_gen ref, no timers, no imports, ~7 months | **PARTIAL** (conclusion yes; 3 facts no) | HIGH |
| 3 | 1-frame-per-candle cadence + intra-bar wick blind spot + server-side hard SL/TP | **PARTIAL** (blind spot AGREE & understated; server-side DISAGREE; price_collector 30s not 1min; avg interval 73.5s) | HIGH |
| 4 | signal_compactor deterministic replaced ai_decider; candle_predictor = last fancy AI | **AGREE** | HIGH |
| 5 | ~80% of feedback architecture; P-controller / frozen metadata / confluence axis | **PARTIAL** (metadata ✓, confluence ✓ with 2 exemptions, P-controller analogy loose) | MEDIUM-HIGH |
| 6 | Sailboat verdict recall + tp_vs_trail pre-registration (A0-A6, n>=30, zero live effect) | **AGREE** (study already closed NO SHIP; trailing_stop_price never populated) | HIGH |
| 7 | trades.regime 576/576 NEUTRAL in 30d | **PARTIAL** (substance ✓; I get 445 NEUTRAL + 72 NULL = 517) | HIGH / MEDIUM on number |
| Bee | Article facts | **AGREE** | HIGH |

## Top issues the analysis got wrong (severity order)

1. **HIGH — "Hard SL/TP on Hyperliquid are server-side" is false.** Zero resting trigger orders on the live account (two independent API paths), `hl_sl_order_id`/`hl_tp_order_id` 0/6,955 non-null, `ATR_HL_ORDERS_ENABLED = False`, `place_tp_sl_batch()` never called. The analysis used dead columns as its evidence for the one thing that would have covered the intra-bar gap it identified. Fix: state the gap is *unmitigated*, and treat "place exchange-side trigger orders" as the actual cheap win.
2. **MEDIUM — "No timer anywhere" / "reads the removed signal_gen module" are both wrong.** Three disabled timer units exist (one with an invalid `OnCalendar`), and candle_predictor has no signal_gen import — it runs fine today (I ran it). The dead-code conclusion still stands on unscheduled-ness + 0 predictions + no importers.
3. **MEDIUM — v2 re-validation is narrower than "may still lag" implies.** Only `bb-bounce-v2-long` gets any exec recheck (velocity + momentum, fail-open); BB width, RSI_MIN/MAX, bounce strength, volatility are never re-checked; v2-short gets nothing; and the exact AGENTS.md example (RSI 31.28) still passes today because the global LONG floor is 20, not 35.
4. **LOW — cadence numbers.** price_collector is a 30 s timer (not 1 min); position_manager averages 73.5 s (max 203 s), not "exactly 1 per candle"; profit-monster and cut-loser (1 min each) are additional management loops the table omits — they strengthen the conclusion.
5. **LOW — trailing_stop_price is entirely NULL**, so "only final trailing_stop_price is stored" is wrong; and the tp-vs-trail study already closed NO SHIP on 2026-11-22.
6. **LOW — regime**: substance right (never a non-NEUTRAL value, ever), number unreproducible (I get 445+72=517 for 30d; 575 at 35d).

## Things I could not verify
- The "~80%" figure (subjective inventory).
- Which exact query/date produced "576/576" (all windows I tried disagree).
- Whether an exchange-side stop ever existed historically (no code path writes the order-id columns, so there is no DB trail).

## Side finds (per "see something, say something")
- `scripts/signals/{phase_accel,pump_catcher,ma_cross_5m,macd_1m,ema20_50,range_finder_short,ema9_sma20,gap_300,momentum_leaderboard}.py` contain function-local `from signal_gen import …` against a module deleted 2026-08-27 — ImportError on those paths. Severity: MEDIUM (same cleanup as the candle stack).
- `hermes-candle-tuner.timer` has an unparseable `OnCalendar=0 * * * *` that systemd ignores every cycle — noise in the journal.
- position_manager.py:2798 claims guardian runs a "60s cycle"; the timer is 300 s.
