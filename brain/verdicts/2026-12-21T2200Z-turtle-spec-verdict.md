# Independent Verdict — Turtle Breakout Spec (own-conclusions method)

**Auditor:** turtle-spec-auditor (fresh read, no reliance on others' analysis)
**Date:** 2026-12-21T22:00Z
**Subject:** /root/.hermes/brain/2026-12-21_turtle-breakout-strategy-spec.md
**Method:** read spec + Pine §5 in full; read/queried every cited file; ran own sqlite (read-only) queries, own greps, own Python transcription of the Pine `allowed()` formula; counted files; queried PostgreSQL directly.

---

=== INDEPENDENT VERDICT ===

## Claim A — §1 "Exact semantics" faithfully and completely reflects the archived Pine source

**Verdict: PARTIAL**
**Confidence: HIGH**

**Verified correct (spec line ↔ Pine line, both numbered within the spec file since Pine is archived at §5):**
- Session rollover 17:00 NY via calendar arithmetic (spec §1.1 ↔ Pine:166-184), weekend sessions update bands once complete (Pine:196-220), first loaded day discarded (Pine:194,199-203). ✅
- ATR: TR = max(H−L, |H−prevC|, |L−prevC|) (Pine:205), seed = mean of first 20 TRs (Pine:206-211 `atrSeed/atrLen`), then Wilder `atr=(atr*19+tr)/20` (Pine:212). ✅
- entryLevel = max of last N completed session highs, only when size==N (Pine:203,222); fill ref = max(entryLevel, open) (Pine:270); stop = max(entryLevel, open) − 2.0×ATR, set once at breakout (Pine:250). ✅
- Exit: `low < max(stop, exitLevel)` while long (Pine:254); same-bar stop check on the breakout bar `exitEvent := low < stop` (Pine:252). ✅
- allowed() formula (spec §1.5 ↔ Pine:224): I transcribed it to Python and tested — Fri 16:30+ False, Sat all False, Sun <18:00 False, **Sun 18:00/19:00/23:30 True**, Mon 00:00 True. Formula as printed in §1.5 is faithful. ✅
- Re-entry when still valid `open >= max(stop, exitLevel)`, filled at open (Pine:265-267,270). ✅
- Deadline rolls past weekends to next weekday 16:30 (Pine:169-174). ✅
- All updates gated on `barstate.isconfirmed` (Pine:197,244); 4 alertconditions = entry/re-entry/scheduled close/signal exit (Pine:307-310). ✅

**Disagreements / omissions that could cause a wrong Python port:**

1. **ERROR — "flat Fri 16:30 → Mon 18:00" (spec:28) is wrong.** Pine's allowed() blocks only Saturday-all, Sunday-before-18:00, Friday-at/after-16:30 → **trading resumes Sunday 18:00 NY**, not Monday. My simulation of the exact formula: `Sun 18:00 allowed=True, Sun 19:00 True, Sun 23:30 True`. The spec even contradicts itself: §1.5 says "not Sun before 18:00" (implying Sun ≥18:00 allowed) while the rules table says flat until Mon 18:00. A porter hardcoding the table line skips every Sunday-evening session (crypto's Sunday close is often the week's biggest move). → fix the table to "flat Fri 16:30 → Sun 18:00".
2. **OMISSION — exit fill price never stated.** Pine:256: `signalExit := wasLong ? min(open, max(stop, exitLevel)) : stop` — gap-down exits fill at the OPEN, not at the stop level. Spec §1.4 gives only the trigger condition. Backtest expectancy is directly affected (filling at the level overstates results).
3. **OMISSION — full warmup gate.** Pine:244 requires `entryLevel` AND `exitLevel` AND `atr` all non-na before ANY trade logic runs; spec §1.3 says only "only when N sessions are loaded". At defaults (N=20=atrLen) they coincide, but the mandated sweep includes N=10, where a spec-literal port would enter ~10 sessions earlier than Pine.
4. **OMISSION — first retained day's TR = H−L only.** The skipFirst branch (Pine:199-203) does NOT set `prevClose`, so the first seed TR has no prevClose term. Spec's TR formula gives no na-prevClose handling; a port seeding prevClose from the discarded day changes the ATR seed slightly.
5. **MINOR misstatement — "The active stop only ever tightens" (spec:35).** False: exitLevel = rolling min of 10 lows can FALL, so max(stop, exitLevel) can loosen (bounded below by the fixed stop). The parenthetical formula is correct, so a formula-faithful port is fine.
6. **MINOR ambiguity — breakout during a disallowed window.** Pine marks signalLong + stop even when `allowed` is false (Pine:250-251; entry gated later at 265), so a Fri-evening/Sun-morning breakout is preserved and entered later via the re-entry path (Pine comment:306). Spec never says this explicitly; a porter gating breakout-marking on `allowed` would drop those entries. Similarly, a same-bar stop-out still emits `entryEvent` (entry then held:=false in the same bar) — affects n/stat counting.

---

=== INDEPENDENT VERDICT ===

## Claim B — §2 inventory rows are accurate

**Verdict: PARTIAL** (most rows correct; 2 numeric rows wrong, 1 "nowhere" claim overstated)
**Confidence: HIGH**

**Verified ✅ (with my own evidence):**
- Candle store: own read-only query of candles.db tables = `['candles_15m','candles_1h','candles_1m','candles_4h','candles_5m','tokens']` — **no daily/session table** ✅. 15m/1h min ts = 2026-09-22T23:00Z, 4h = 2026-09-23, max = 2026-12-21T22:50 → **89.99 days** ✅ "~90 days since 2026-09-22". 1m min = 2026-11-21T22:51 → **exactly 30.0 days** ✅. tokens table = **7 rows** (TRB, ETH, BTC, IMX, SKY, AXS, POL) ✅. (Silent gap: 5m = 61.7 days, unmentioned by the row — not a wrong claim, just incomplete.)
- Fetchers: `_fetch_binance_candles` price_collector.py:131, `_fetch_hl_candles` :149 (candleSnapshot) ✅; `scripts/fetch_binance_candles.py` exists ✅; **interval maps lack 1d** ✅ (price_collector.py:152 iv_ms map and :188 table map both only 1m/5m/15m/1h/4h; fetch_binance_candles.py:244,266 maps only 1m/5m).
- `scripts/backfill_candles_5m.py` exists (local 1m→5m aggregation, no API) ✅.
- signals/__init__.py: `SIGNAL_REGISTRY`:543, `register_signal`:702, `get_fast_signals`/`get_slow_signals` :692/:697 with `_SLOW_SIGNALS`:675 ✅; signals_runner in `STEPS_EVERY_MIN` (run_pipeline.py:38) ✅.
- STANDALONE_BYPASS_SIGNALS: defined hermes_constants.py:3830 ("Signals that can bypass the confluence gate (single-source allowed)"), consumed at signal_compactor.py:3414 `unique_signal_types >= 2 or (bare_source in STANDALONE_BYPASS_SIGNALS …)` ✅ — does exactly what the spec/AGENTS.md claim; CONFLUENCE_REQUIRED=True (hermes_constants.py:4423).
- Exit delegation: position_manager.py `_match_exit_config` module-level :56; `import manual_exit_manager` at :212, :235, :668, :2440, :3695, :4452; ride_it delegation :4040-4046 (`_match_exit_config(part) == 'ride_it'` → `manage_ride_it_exit`) ✅; `ride_it_exit.py` exists ✅.
- tpsl canonical trailing: tpsl_utils.py:15 "TRAILING_DISTANCE_PCT (1.20%)"; hermes_constants.py:852 `TRAILING_DISTANCE_PCT = 0.0120` ✅.
- Skills all exist: `/root/.hermes/skills/shared/{manual-trade-override,automatic-implementation,own-conclusions,bug-hunter,signal-backtest}/` (each with SKILL.md). manual-trade-override SKILL.md mandates `--sl`/`--target` ALWAYS (lines 26,45-46,62); own-conclusions SKILL.md:60 saves to `brain/verdicts/<timestamp>-verdict.md` ✅.
- PG schema: 109 columns, includes `_signal_metadata`, `mfe_pct`, `mae_pct`, `volatility_regime` ✅ ("90+ cols incl. signal_metadata, MFE/MAE").
- Regime scanners `scripts/15m_regime_scanner.py` + `4h_regime_scanner.py` exist ✅; nginx site `trading` + web/*.html exist ✅.
- Kill switches: `LIVE_TRADING_ENABLED = True` (hermes_constants.py:33); `/var/www/hermes/data/hype_live_trading.json` exists with `"live_trading": true` ✅.
- Backtest skill + "results in brain" — skill exists ✅ (but see below).

**Disagreements ❌/⚠️:**
1. **❌ "~4,851 trades" (spec:62).** Own query: `SELECT COUNT(*) FROM trades` → **7,101** (7,099 closed, 2 open; earliest 2026-05-20). The number is a stale copy of the AGENTS.md figure.
2. **❌ "~20 × scripts/backtest_*.py" (spec:58).** Actual: **14** files matching `scripts/backtest_*.py` (15 including `scripts/wave_backtest.py`).
3. **⚠️ "results in brain/*.json" (spec:58).** Top-level `brain/*.json` = 6 files, **none are backtest results** (audit_recommendations, changes_log, creative_improvements, hourly_checkins_state, kill_line_registry, pipeline_steps). Backtest results live in `data/*.json` (20 `backtest_*.json` there) and `brain/*.md`.
4. **⚠️ "NY-time / session handling: nowhere" (spec:65) — overstated.** The two sub-claims check out: zero `America/New_York`/`zoneinfo`/`pytz`/UTC-5 offset anywhere in scripts/ (grepped), and auto_trader.py:1471's "17:00" IS incidental — context: `# Structure-break SL at birth (2026-11-09 17:00):` (a comment timestamp, no session logic). **But** `scripts/entry_gates.py:41,317-337` contains a live `session_timing_gate()` — `ENTRY_SESSION_FILTER_ENABLED = True`, blocks `now.weekday()==6 (Sunday)` hours 00:00-06:00 UTC. It's day-of-week session-timing logic in scripts/. It does NOT do NY time / 17:00 rollover / session-day bars, so "build the NY session machinery from scratch" still holds — but the absolute "no session logic exists anywhere" is false.

---

=== INDEPENDENT VERDICT ===

## Claim C — build plan misses no obviously cheaper existing solution

**Verdict: PARTIAL** (core build steps justified; two real cheaper/overlooked items + one wrong pointer)
**Confidence: HIGH**

1. **❌ Biggest miss: deep 1h history already exists locally.** Own query of `data/klines_multiyear.db` (22 MB, table `klines_1h_multiyear(symbol, ts, open, high, low, close)`):
   - BTCUSDT 2017-08-17 → 2026-10-13, 80,140 rows (9 years of 1h)
   - ETHUSDT 2017-08-17 → 2026-10-13, 80,140 rows
   - SOLUSDT 2020-08-11 → 2026-10-13, 54,086; DOGEUSDT 2019-07-05 → 2026-10-13, 63,728
   This is exactly "years of 1h depth for BTC/ETH majors" that Step 1 plans to backfill from Binance. It's documented in `brain/vol-regime-multiyear-audit-2026-10-13.md` and cited by live scripts (`vol_drift_alarm.py:12`, `relative_regime_shadow.py:14`). Needs only: top-up to today (~69 days, trivial with existing fetchers) + copy/aggregate into session_bars. No volume column — irrelevant for Turtle. **Spec's "the one real blocker = must backfill deep 1h" is therefore wrong for the recommended majors universe.**
2. **⚠️ A deep paginated fetcher mostly exists already.** `scripts/fetch_binance_candles.py` supports `--start-date YYYY-MM-DD` historical ranges with a 1000-candle chunk loop (lines 300-397) — `data/binance_historical_fetch.log` proves it ran (Apr 2026: "from 2025-03-01", 132,000 fetched / 118,000 inserted). Caveat: its `MS_PER_CANDLE`/`TARGET_CANDLES` maps (lines 244,266) cover only 1m/5m, so `--interval 1h` would chunk only 1000 *minutes* and hit `if len(candles) < binance_limit: break` (line 385) after ~16 candles. One-line map fix → deep 1h backfill works. So spec's "pagination is trivial" ✅, but it under-credits an existing 90%-done tool.
3. **⚠️ Cost-model pointer wrong.** Spec Step 3: "use the same cost model as existing backtests — check `backtest_composite.py`". Own grep: **backtest_composite.py contains zero fee/slippage/cost/bps hits** — it's a post-hoc bucketing analysis of *real* PG trades (`pnl_pct`), no simulated cost model. Real cost models exist elsewhere: `backtest_retest_fade.py:28,45` (`FEE_RT, SLIP_RT = 0.0009, 0.0010` — 0.09% RT fees + 0.10% slip), `backtest_v4_short.py:35` (`FEE_PCT = 0.035%/side`), trend_momentum v2/v3 fee estimates. Check retest_fade instead.
4. **✅ No session aggregator exists** — grepped scripts/ for session-bar/rollover/NY logic: nothing beyond entry_gates' Sunday block (see B.4).
5. **✅ No session-bar or daily-bar backtest harness exists** — grep of all `scripts/backtest_*.py` + `wave_backtest.py` for `session|17:00|daily|_1d` → zero matches.
6. **✅ Nothing writes a daily/1d candle table** — repo-wide `grep -rn "candles_1d|session_bars" --include=*.py` → zero matches; only `signal_schema.py:4815` (a docstring listing Binance-supported intervals `'1m','5m','15m','1h','4h','1d'` for its fetch helper).
7. **✅ No existing Turtle/Donchian-20-day-high strategy** — repo grep for `turtle|donchian|20.day.high` → only `signals/ichimoku_cloud.py:70 _donchian_mid` (Ichimoku midline helper, unrelated). Wilder-ATR helpers exist (`adx_atr_analysis.py:47`, `backtest_atr60_momentum.py:65` RMA) — reusable patterns, not duplicates of a session-day engine.

---

=== INDEPENDENT VERDICT ===

## Claim D — "local history ≈ 90 days ≈ 63 trading sessions, far too thin"; deeper history elsewhere?

**Verdict: PARTIAL** (depth numbers correct; session arithmetic uses the wrong session definition; deeper history DOES already exist)
**Confidence: HIGH**

- **✅ Depth:** verified by own SQL (see B). 15m/1h/4h ≈ 89.99 days, 1m = 30.0 days, ending 2026-12-21.
- **⚠️ Arithmetic:** 90 × 5/7 = **64.3 ≈ 63** — correct *as a weekday count*. But the strategy's own session definition (spec §1.1, Pine) counts **weekend sessions too** (crypto 24/7, bands update Sat/Sun) → 90 days ≈ **~88-90 sessions**, not 63. The 5/7 haircut is internally inconsistent with the strategy. After the ~21-session warmup (1 discarded + 20 retained, since N=atrLen=20), testable data ≈ **68 sessions, not the claimed ~40**. Conclusion "thin for a time-based OOS split on a majors-only universe" is still defensible; "far too thin" is overstated by ~40%.
- **❌ Deeper history already exists in-repo:** `data/klines_multiyear.db` = **9 years of 1h BTC/ETH** (+6y SOL, +7y DOGE) — see C.1. Additionally `data/binance_historical_fetch.log` shows 132k candles already fetched from 2025-03-01 in Apr 2026 (those rows are no longer in candles.db — its min ts is now 2026-09-22, so the DB was rolled/reset since — but the fetch path is proven).
- **✅ Checked as tasked — no candle depth in the other named DBs:** `coin_tracker.db` = per-coin tick/event tables (`coin_*`: ts, event_type, price, bid, ask, spread, vol_1m, ~30 days), `continuum.db` = `continuum_states` only. Neither holds candles. Also checked: `data/candles/*.json` (387 files) = stale 500-candle snapshots from Feb-Apr 2026 — useless for Turtle; `continuum_replay.db`, `mtf_macd_tuner.db` = replay/results, not price history.

---

## New findings (sideways, not in any claim)

1. **`entry_gates.py` Sunday session gate is live** (`ENTRY_SESSION_FILTER_ENABLED = True`, entry_gates.py:41) — day-of-week session timing already exists in scripts/ (UTC-based, Sunday 00-06). Flagged as see-something: it will also apply to any new Turtle signals unless scoped; worth confirming it doesn't unintentionally block/interact with Sunday-evening Turtle entries.
2. **`backfill_candles_5m.py` docstring is stale**: "uses local candles_1m data (957 days available)" — candles_1m actually has 30 days.
3. **`tokens` table columns are literally named `0`, `1`, `2`** (PRAGMA table_info) — works, but any new code selecting by name should use positional access.
4. **Spec's "results in brain/*.json"** points at the wrong directory (data/*.json holds them) — see B.3.
5. **PG trade count in AGENTS.md is stale too** (~4,851 vs actual 7,101) — same root cause as spec:62's wrong number.

## Bottom line

The spec's build order (session store → pure engine → backtest → signal → exit manager → rollout) is sound and the §2 inventory is mostly accurate, **but**: (A) §1 has one outright error (weekend resume Mon vs Sun 18:00) plus 4 omissions that would each cause a subtly wrong port — fix before any line of turtle_core.py is written; (B) two inventory numbers are wrong (~4,851→7,101 trades; ~20→14 backtest scripts) and "no session logic anywhere" ignores a live Sunday-UTC gate; (C/D) the "one real blocker" claim is materially weakened — 9 years of 1h BTC/ETH klines already sit in `data/klines_multiyear.db`, and a 90%-complete paginated fetcher already exists (`fetch_binance_candles.py`, needs a one-line interval-map fix).
