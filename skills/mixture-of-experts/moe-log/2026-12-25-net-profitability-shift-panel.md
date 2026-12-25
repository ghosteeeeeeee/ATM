# MoE Decision Panel #3 — The Real Shift Toward Net Profitability

**Date:** 2026-12-25 ~18:00 UTC
**Question:** "It's been a few weeks, things haven't gotten better. What's working, what isn't? There is plenty of shadow data to audit, the system has been autonomously churning (not for the better). We need a real shift towards profitability."
**Panel:** Full (6/6), dispatched in parallel, independent queries, no shared verdicts.
**Context:** 5 weeks since panel #2 (2026-11-19), 1,277 autonomous commits in between.

---

## Baseline (all 6 experts independently reproduced within ±1 trade)

| Window | n | Gross | Fees | NET | Per trade |
|---|---|---|---|---|---|
| Since panel #2 (11-19→now) | 595 | -$4.78 | $6.72 | **-$11.50** | **-$0.0193** |
| Last 14d | 205 | — | — | -$4.50 | -$0.0220 |
| Last 7d | 105 | — | — | -$2.40 | -$0.0213 |

WR 48.2–48.3%, **payoff 0.64–0.77** (anchor-dependent), avg win $0.0689 / avg loss -$0.1024.
Panel #2 measured -$0.0181/trade → **no improvement; direction inside the panel is worse** (11-19→12-06 -$0.0111 vs 12-07→now -$0.0304, p=0.059).

**⚠️ EMERGENCY (Risk, live clearinghouseState): equity $6.03**, down from $15.51 on 11-19 = **-61% in 36d**, monotonic, no green week in 6 (weekly: -0.68/-2.25/-0.86/-3.46/-2.62/-1.63). Runway **≈11–18 days** to untradeable ($2.20 margin floor at $11 notional @5x, -$0.32/day).
Reconciliation flag: realized -$11.38 vs equity change -$9.48 ≈ **$2 unexplained inflow** — likely guardian_orphans (Code found HL fills with no DB rows), not verified.

---

## Activated Experts

| Expert | Weight | Confidence |
|--------|--------|-----------|
| Signal Analyst | 0.25 | MEDIUM-HIGH (all numbers run twice) |
| Risk Manager | 0.25 | HIGH (live queries + clearinghouseState) |
| Statistician | 0.25 (raised: primary for this question) | MEDIUM (arithmetic HIGH; kill/shadow reads short windows) |
| Code Architect | 0.15 | MEDIUM-HIGH (read/compiled/log-verified) |
| Regime Analyst | 0.15 | MEDIUM (n≥199 core cells; gate fwds simulated) |
| Systems Engineer | 0.05 | HIGH (live system queries) |

---

## Expert Verdicts

### 1. Signal Analyst — what's working / what's bleeding (baseline run twice, identical)

**What's working (the entire list):**
1. **ai-trader-auto: n=35, net +$0.54, payoff 3.01** — positive in both halves (+0.25/14 pre-12-11, +0.29/21 after). WR only 31% [CI 19–48] — payoff carries it. SHORT side n=24 +$0.80.
2. **ai-trader-auto + btc-pump-rider+ combined: n=157, +$0.55 — the only n≥100 positive cohort.** btc-pump-rider+ alone n=122, $0.00 (breakeven, WR 66%).
3. Gap ≥1.0% & EXTREME LONG: n=63, +$0.16 (marginal).
4. Kills land surgically: post-kill trades = 1 (warrior), 1 (pump-chain+), 2 (r2v2 family).

**What's bleeding (net-of-fee, since 11-19):**

| Signal/cell | n | net | status |
|---|---|---|---|
| **HIGH × LONG × \|gap\|<1%** (cross-signal) | 109 | **-$5.67** | live — 50% of all bleed in 18% of trades |
| warrior-sr-confirm+ | 16 | -$2.18 | killed 12-14 ✓ |
| jup_yolo_mirrored | 94 | -$1.42 | **live, worsening** (pre-12-07 -0.24/46 → after -1.18/48) |
| atr-trend− | 51 | -$1.18 | live |
| r2v2-long3 | 15 | -$1.12 | killed 12-14 ✓ |
| pump-chain+ | 57 | -$1.08 | killed 12-08 ✓ |
| bb-squeeze+ | 42 | -$0.72 | live |
| atr-trend+ | 56 | -$0.46 | live |
| ai-trader-pending | 19 | -$0.17 | live, exec-gate never shipped |

All \|gap\|<1.0% trades: **n=375, -$9.79** vs \|gap\|≥1.0: n=146, -$2.05.

**Kill audit:** helped on the margin — weekly net/trade -$0.040 (w/c 12-07) → -$0.028 (12-14) → -$0.022 (12-21→now). Removed -$4.4 of identified signal bleed. **No-effect kills:** PUMP_CHAIN_V6 (0 trades since 11-19 — P&L no-op), PUMP_FLOW_MINUS (2T). **Questionable:** PUMP_CHAIN_V5_SHORT killed at breakeven removed EXTREME-SHORT coverage while real short bleeders stayed live.

**Panel #2 follow-through:** hl_copy_trader pruned ✅ · ai-trader-pending exec gate ❌ · mid-band LONG gate ❌ (`rsi_exec` is a read-only stamp — `decider_run.py:6515-6524`, comment literally "no gate"; cell still bleeding n=49 -$0.81, since 12-10 n=22 -$0.58) · losing-shadow promotion halted ⚠️ (v6 kill was no-op) · rsi stamps landed but re-validation didn't ⚠️ · **TRENDLINE n=0 trades ever, TURTLE n=0.**

**Top 3 entry-side levers (flagged for T, no value edits made):**
1. **Exec-time gap floor: block |gap_at_entry| < 1.0%** at fill (next to pump-chain gap blocks, `decider_run.py:~6712`) — addresses -$9.79 of -$11.50 (85%) but blocks 63% of trades → **shadow counterfactual first**
2. **HIGH-regime LONG gate** (HIGH AND LONG AND |gap|<1): sharpest cell -$5.67/109T; exit breakdown atr_sl_hit -$5.04 + hard_max_loss -$2.96
3. **jup_yolo_mirrored exec gate** — biggest live signal bleeder, worsening despite MFE_EXIT

**Key line:** "kills moved the system from signal-level bleeders to a **condition-level bleed no signal kill can reach** — signal selection is no longer the binding constraint; entry-conditioning at exec time is."

### 2. Statistician — the definitive verdicts

**Post-panel improvement: NO.** Pre (11-01→11-19) n=328 mean -$0.0297 vs post n=594 -$0.0193. Welch t=-1.03 **p=0.30**; Mann-Whitney p=0.53; CI on delta [-0.030,+0.009] includes 0. Power: needs **n≈2,468/arm ≈ 6 months** to detect. Trend inside panel: worse (p=0.059).

**Expectancy decomposition (n=594):**
```
-$0.0193/trade = gross -6.6bp (41.5%) − fees 9.25bp (58.5%)
```
Fee = 9.25bp round-trip on $12.22 avg notional. **No fee cut alone can work — gross is already negative.** Single flips: **WR 48.3% → 59.8%**, or **payoff 0.672 → 1.070**, or gross ≥ +9.3bp. **Trade count is not a lever** (rate already fell 18.9→13.4 T/day).

**What's statistically working: nothing.** After BH-FDR (35 tests, Bonferroni α=0.0014): **zero pre-treatment cohorts with n≥20 have a positive CI excluding 0.** Closest: btc-pump-rider+|EXTREME|LONG n=55 +$1.44, p=0.070 (near-miss). Significant *losers* (q<0.01): btc_regime TRANSITIONING (n=150), vol HIGH (n=218), LONG (n=457).

**Armed/unarmed: circular, do not act on** — `pm_armed_at` always after open (median +27.9 min, 100% >0). But it proves **the loss lives entirely in never-arming trades** (stable both halves).

**Kill audit — counterfactual FAILED:**

| Signal | Killed | 30d pre-kill bleed | Post-kill fills | Helped? |
|---|---|---|---|---|
| pump-chain+ | 12-08 | 57T, -$1.04, CI **not sig** | 0 | partially |
| warrior-sr+ | 12-14 | 16T, -$2.17, CI **[-0.257,-0.014] sig** | 0 | **yes** |
| pump-flow− / v6 / v5-short | 12-21 | n/a (already dead) | 0 | **no-op ×3** |

System net/trade pre-kill -$0.0138 vs post-cluster **-$0.0275 (p=0.18)** — **bleed replaced**; kill-vacuum confirmed 2/3 (r2v2, warrior, jup, rider all refill ≤ -$0.50).

**Shadow power census (20 open):** decision-ready n≥30: **4** — and of those, win-side-capture **fails its bar** (n=32 vs 40), capture-leaderboard **blocked**, unc-fam-TAT **already NO-SHIP**, breaker-clock reads 12-28. **12 under-powered** (n=5–21), 4 structurally unmeasurable. Matured-but-unshipped: win-side-capture (circular-bar defect), hotset-pin (27d awaiting CEO binary).

**Churn ROI: bought nothing.** 1,277 commits = 655 log-only + 474 substantive + 41 audit-tagged. Weekly substantive commits vs weekly net/trade: **Pearson r=-0.17, p=0.74; Spearman ρ=-0.20, p=0.70**. Halves: 260 vs 214 substantive commits, net went *down* (p=0.059).

**New data-quality finding:** **4.5% of `pnl_usdt` rows corrupt (22/489, |Δ|=$4.92)** — repairing moves 30d net -$9.46 → -$8.58. Note: JSON `net_pnl` ≠ gross−fees; do not use it.

**Top 3 stats-backed levers:** (1) never-arming bleed -$23.82 → entry quality + arm-rate stack, not more kills; (2) payoff 0.672 → 1.070; (3) fee 9.25bp — real but insufficient alone; fix corrupt rows first.

### 3. Risk Manager — EXTREME

- **Equity $6.03, -61% in 36d, runway 11-18 days.** Weekly nets all negative.
- **Loss anatomy (net-of-fee, since 11-19):** stop-family **208T (35%) = -$28.42** while everything else = **+$16.90**. atr_sl_hit 82T **-$12.03** (now #1), hard_max_loss 66T -$8.32 (was #1 in panel #2), manual_sl_hit 35T -$3.95, hard_sl 14T -$2.22, cut-loser 11T -$1.90. profit-monster-trail 263T **+$11.18 (92.4% WR)**, other trails/mfe 58T +$7.06.
  **The bleed moved WITHIN the stop family — kills didn't bend it:** weekly stop-family -2.6/-5.1/-7.8/-5.1/-5.0/-2.8 straight through 12-08/12-14/12-21 kills.
- **Payoff root cause:** stop-family **MFE 0.219% vs MAE 0.787%** (worse than panel #2's 0.246/0.698) — entries go adverse 3.6× before favorable. Population MFE<0.25%: **60T, 0% WR, -$7.57** (never-favorable). Not target-too-small: trails capture fine (winners MFE 1.00%, MAE 0.30%).
- **Fee math:** fees $6.72 vs gross -$4.67 → **fees = 144% of gross loss**. $0.0113/trade, eats 16% of avg win. Breakeven at WR 48.4% needs payoff **1.06** (have 0.68); at payoff 0.678 needs WR **59.6%**. Maker routing ≈ $0.0038/trade → **saves ~$4.5/cycle = 40% of net loss** (prior MAKER_SHORT_ENTRY attempt broken — engineering item).
- **Never-armed: still open, worse** — unarmed 320T 16.9% WR **-$23.85** vs armed 276T 92.8% **+$12.35**. Caveat: `pm_armed_at` = trail-activation stamp → **entry-quality hole, not an arming bug.** `PREARM_LOCK_ENFORCE=False` verified (CEO 11-22 deliberate).
- **Top 3 structural levers ($/36d):** entry-quality gate on never-favorable class (**+$7**, 30% cut of the 320T/-$23.85 pool) · maker routing (**+$4.5**) · stop/entry alignment (**+$2.8**).
- **Verdict:** cutting count alone only halves the loss (fees scale with count); it wins *only* if the cut population is below-average — true for the never-favorable class. **Fewer-better entries beats adding edges.**

### 4. Code Architect — bigger, not better (with a real core)

**Panel #2 follow-through:**

| # | Finding | Verdict | Evidence |
|---|---|---|---|
| 1 | preserve-upsert double-open (MED→HIGH) | **FIXED** | executed-row check `signal_compactor.py:6165-6186`; guard fires 690× vs 53 UPSERTs; atomic claim `decider_run.py:6290` |
| 2 | ride_it widen / bare `_persist_sl` | **PARTIAL** | widen now deliberate (`ride_it_exit.py:347-359`) but `_persist_sl` still bare UPDATE, no CAS, no `status='open'` (`:234`) |
| 3 | engines not mutually exclusive | **PARTIAL** | exclusions added (`position_manager.py:4116`) but pump/ride/rr still three sequential `if` blocks (`:3898/:4078/:4108`) |
| 4 | grind_breakout_v2 signal_type collision | **NOT FIXED** | both emit `grind_breakout_long`; `signal_decay_detector.py:52` still pools |
| 5 | hardcoded thresholds | **FIXED** | volume_buildup/vol_momentum/grind_breakout_v2 import constants |
| 6 | atr_trend exec-floor rejects | **FIXED/moot** | EXEC lines firing normally |
| 7 | defunct `signal_gen` imports | **NOT FIXED (LOW)** | 9 sites, all unregistered, 0 ModuleNotFoundError |

**Money-costing defects now:**
1. **MED-HIGH** — `ride_it_exit.py:234` bare UPDATE (no CAS, no status guard) → can clobber concurrent SL writers; phase-1 **widens** SL in first 2h overriding ATR persist (`position_manager.py:3693-3700`) same cycle — violates one-way SL rule.
2. **MED** — **`guardian_orphans` still live**: last 2026-12-25 14:37 (ZORA, HL position with no DB record), 1,176 log lines — unmanaged live positions. **Likely explains Risk's $2 equity mystery.**
3. **MED** — combo signals → pump+ride+rr all execute per cycle, competing SL writers, **last wins by ordering not design**.

**New-system wiring:** turtle clean · momentum-confirm clean · MFE-exit clean (15 exits, +$0.76 per Systems) · **trendline correct NOW but shipped broken — 5 fix rounds** (inert guard, gate buried in a docstring, commit admitting prior commit never landed, direction scope, zero-fills).

**Churn verdict:** 1,277 commits — only **21% touch `scripts/*.py`**, **66% log/analysis/automation**, 33 revert-class, 15 test files (genuine). "Monitoring-heavy churn around a small stream of real fixes. **Bigger, not better — with a real core.**"

**Top 3 code levers:** CAS + status guard on `_persist_sl` · root-cause `guardian_orphans` · enforce engine mutual exclusion at the three `if` blocks.

### 5. Regime Analyst — regime explains WHERE, not the worsening

**Current regime:** both scanners today **LONG_BIAS** (4h: 30L/10S/88N of 128; 15m: 41L/7S/72N) — but 88/120 NEUTRAL = low-conviction. Shift: 11-19 56% SHORT → 12-10 **65% SHORT (peak)** → 12-24+ **100% LONG** (last 3 days). **39 bias flips in 37 days (~1/day whipsaw).**

**Regime explains the loss? YES for WHERE, NO for the worsening.**
- 11-19→12-10 (n=391): **all gross loss sits in LONG_BIAS cells (-$6.82)**; SHORT_BIAS cells ≈ breakeven (LONG×SHORT_BIAS +$0.0024, SHORT×SHORT_BIAS -$0.0012). LONG_BIAS×LONG -$0.0389 (n=151), negative in **all 6 weeks**; 4/4 dual-regime LONG signals worse in LONG_BIAS.
- Last 14d: regime edge **vanished** — every cell negative. **The worsening is signal-side degradation inside the previously-good cells**, not the regime mix. Fees are regime-invariant.

**Counter-regime re-test: HOLDS pooled/HOLD for LONG, FLIPPED for SHORT.**
- LONG-in-SHORT_BIAS replicates panel #2: WR 57.8% (n=199, gross +$1.26) vs LONG-in-LONG_BIAS 48.8% (n=240, gross -$5.09); z=1.88, p≈0.06.
- SHORT flipped: aligned SHORT-in-SHORT_BIAS WR 57.9% (n=95) vs counter SHORT-in-LONG_BIAS **30.0% (n=40, -$2.16)**; p≈0.003 — thin n, signal-driven (atr-trend- bleeds both).
- Pooled NS (z=0.42). **Standing recommendation stands: do NOT strengthen regime matching** — blanket match-boost would boost aligned LONGs, the worst cell.

**Gate audit (gate_shadow fwd_4h, post-11-19, excess vs direction baseline):**
- **Blocking winners:** LONG-BYPASS-SHORT-BIAS-BLOCK n=394/82tok **+0.28pp excess** (blocks the only gross-positive cohort); **CTX-GATE LONG side** n=274/84tok **+0.40pp** (panel #2 finding replicates on LONGs only); SHORT-REGIME-GATE +0.10pp (keep shadow running, don't touch).
- **CTX-GATE overall is now NET PROTECTIVE** (SHORT side -0.28pp excess) — panel #2's "CTX blocks winners" no longer holds overall.
- **Admitted losers:** only counter-SHORT cell (n=40, 30% WR). Sideways: SHORT-RSI-HARD-FLOOR fwd +0.759% biggest excess — flag for gate panel.

**Kill audit (regime lens): signal-degradation, not regime.** pump-chain+ bled in BOTH regimes; warrior-sr signal-side. New live signals n=0 closed trades — **bleeding population unchanged since panel #2.**

**Top 3 regime levers (ranked by $, shadow-first):** LONG_BIAS × below-median-confidence LONG score haircut (**~$1.5–3/5wk**; `regime_log.long_mult` already written, consumed in 1 place — extend to hotset score, negative side only) · recalibrate LONG-BYPASS-SHORT-BIAS-BLOCK (**+$0.5–1/5wk**, unblocks only gross-positive cohort) · CTX-GATE LONG-side-only relaxation (**~$0.3–0.6/5wk**).

### 6. Systems Engineer — healthy pipeline, inert features, honest loop

- **Pipeline HEALTHY:** `systemctl --failed` = 1 (`hermes-brain-auditor` start-timeout — only 1 since 12-18, much reduced). Cadence 1,319–1,390 cycles/day (was 836), ~64s. **0 tracebacks in last 3 days.** Lock not stuck. hotset written every cycle.
- **🐛 NEW BUG:** `hermes-signal-compactor.service` failed **2,446× (12-24 19:37 → 12-25 12:03)** — `signal_compactor.py:6615` uses `%s` (psycopg2-style) in sqlite3 execute → `OperationalError: near "%"`. In-pipeline compaction unaffected (redundant standalone path). **One-line fix: `sed -i '6615s/%s/?/'`.**
- **Execution fidelity:** fill lag fine (10/595 >10min, net -$0.19). **MOMENTUM_CONFIRM did NOT reduce drift — worsened it:** mean |rsi_drift| 5.85 → 8.94, >10pts 16% → 33%, max 24.4 → 44.5. No exec-time RSI re-validation exists anywhere. (But drift isn't the loss driver: drift≤10 carries -$5.39.)
- **Never-armed circular:** 319/595 (53.6%) unarmed, net **-$20.00**; arm lag avg 41.2 min, only 2/276 within 2 min → outcome-dependent metric. Unarmed share improved 49%→32% but unarmed WR still 12.5%.
- **Churn audit (100% bot author):** log/bookkeeping 41% · analysis/plans 26% · hourly 11% · scripts/automation 16% · **touched core trade path only 12%** · touched constants 4.8%. **Did it ask "is this improving net"? Yes — hourly computes real NET with pre-registered SHIP/REVERT gates.** "The loop is honest; the churn ROI is not — ~2/3 is bookkeeping, and net didn't move."
- **New systems:** **trendline SILENT-FAIL — 55 signals, 54 executed, 0 trades ever** (blockers: compaction_stale_10min 16, delisted 12, RSI/midband 11, spike-filter 5, rr-engine-hard-block 6). The 12-24 zero-fills fix produced nothing. turtle running, 0 trades (low-freq, no failure evidence). momentum-confirm running. MFE-exit running, 15 exits +$0.76.
- **Measurement integrity: FIXED** — trades.html `totalPnl = sum(net_pnl ?? pnl_usdt)` (CEO Phase 0, 11-20); auto_1hr NET genuinely net (`NET -$0.25 (gross -0.07, fees 0.18)`).

**Top 3 systems levers:** fix the unarmed metric (stamp at fill) then gate · fix or kill trendline (stop burning commits on inert path) · compactor `%s` one-liner + brain-auditor timeout.

---

## Synthesis

### Consensus

| Expert | Verdict | Confidence |
|--------|---------|-----------|
| Signal Analyst | **CONDITION-level bleed** — entry-conditioning at exec time is the binding constraint | MEDIUM-HIGH |
| Statistician | **NO improvement (p=0.30)**, churn bought nothing (r=-0.17), zero working cohorts | MEDIUM |
| Risk Manager | **EXTREME** — equity $6.03, 11-18 day runway; stop-family owns everything | HIGH |
| Code Architect | Bigger not better; 3 money bugs live; new systems clean but trendline inert | MEDIUM-HIGH |
| Regime Analyst | Regime explains WHERE (LONG_BIAS cells) not the worsening; don't strengthen matching | MEDIUM |
| Systems Engineer | Pipeline healthy, loop honest, features inert (trendline 0 fills) | HIGH |

**Weighted Confidence Score: 0.85 / 1.00**

### The one-line diagnosis (all 6 converge)

> **The system bled from signal-level losers into a condition-level class it cannot reach with kills: small-gap entries that never go favorable (|gap|<1% = -$9.79 of -$11.50; MFE<0.25% = 0% WR), stopped out by a stop-family that lost -$28.42 while everything else made +$16.90 — and fees at 58.5% of the loss mean no amount of monitoring, killing, or counting can close it. Only fewer-better entries can.**

### Dissent Notes (NOT suppressed)

1. **Statistician dissents on all improvement claims:** every "helped" is p>0.05; kill counterfactual FAILED (p=0.18, bleed replaced); the only significant kill was warrior-sr+. Direction inside the panel is *worse* (p=0.059).
2. **Statistician + Systems jointly mark armed/unarmed CIRCULAR:** `pm_armed_at` is stamped mid-trade after favorable movement — it is an outcome marker, not a mechanism. Do not build an "arming fix" on it; build an entry-quality gate.
3. **Regime Analyst dissents against intuition:** do NOT strengthen regime alignment — it would boost LONG_BIAS×LONG, the worst cell (6/6 weeks negative). Counter-regime LONG replication HOLDS.
4. **Signal Analyst's one caveat:** the gap floor blocks 63% of trades — cannot ship without shadow counterfactual, even though it addresses 85% of bleed.

### Contradictions resolved by the router

| Conflict | Resolution |
|---|---|
| Signal: "positive hourly logs are gross" vs Systems: "auto_1hr NET verified genuine" | **Systems wins on format** (log line shows `NET -$0.25 (gross -0.07, fees 0.18)` — computed net, Phase 0 fix landed). Both agree current 24h net = **-$0.25**. Earlier "+0.21" readings were genuine net at those timestamps, turned negative with later trades. Measurement layer: FIXED. |
| Signal's HIGH×LONG×gap<1 vs Stat's vol-HIGH loser vs Regime's LONG_BIAS×LONG | **Same cell, three names** — HIGH vol × LONG × small gap is the bleeding condition. Convergent, not conflicting. |
| Risk "never-armed hole" vs Systems/Stat "circular" | **All three converge:** pm_armed_at is trail-activation (mid-trade) → the metric measures *never-went-favorable entries*, which IS the entry-quality hole. Mechanism: entry gate, not arming fix. |
| Regime: LONG_BIAS explains loss vs Stat: regime-invariant worsening | **Both true:** regime locates the bleed (LONG_BIAS cells own -$6.82 gross) but last-14d all cells negative → degradation is signal-side. Regime = where, not why. |
| Signal: MFE_EXIT didn't help jup vs Systems: MFE-exit +$0.76 | Small n both (15 exits). Inconclusive — not a finding either way. |

---

## Recommendation

**EMERGENCY FIRST (equity $6.03, 11-18 day runway), then the structural shift.**

### Phase 0 — Stop the bleeding THIS WEEK (no doctrine change)
1. **Fix the corrupt measurement rows** — 4.5% of `pnl_usdt` corrupt (22/489, |Δ|=$4.92). One audit, one repair. *(Stat)*
2. **One-line compactor fix** — `signal_compactor.py:6615 %s→?` (2,446 failures). *(Systems)*
3. **Root-cause `guardian_orphans`** — HL fills with no DB rows (last one today); unmanaged positions + likely the $2 equity mystery. *(Code)*
4. **Ride_it CAS guard** — `ride_it_exit.py:234` bare UPDATE clobbers concurrent SL writers. *(Code)*

### Phase 1 — The real shift: entry-conditioning at exec time (shadow-first, this week)
This is the one structural move all 6 experts converge on:
1. **Exec-time gap floor (|gap_at_entry| ≥ 1.0%)** — addresses **-$9.79 of -$11.50 (85%)**. Ship via `automatic-implementation` shadow pattern: code OFF, collect counterfactual 7 days, flip with T approval. Blocks 63% of trades — the counterfactual must prove net-positive before enforce. *(Signal lever 1)*
2. **HIGH × LONG × small-gap cell gate** — sharpest version: -$5.67 in 109T (50% of bleed in 18% of trades). Same shadow-first path. *(Signal lever 2)*
3. **jup_yolo_mirrored exec gate** — biggest live signal bleeder, worsening (n=94, -$1.42). *(Signal lever 3)*

**Why this and not something else:** fees (58.5%) + negative gross mean the bar is payoff 1.07 / WR 59.8%. The never-favorable class is 0% WR. Cutting below-average population is the only arithmetic that moves the sign — and it's philosophy-compliant (condition-based, not direction or time-based).

### Phase 2 — Fee economics (parallel engineering, week 1–2)
- **Maker routing rebuild** — 144% of gross loss is fees; ≈$4.5/36d (40% of net loss). The prior attempt shipped broken (tick-size rejects) — this needs the 4-condition re-go path already documented in the maker revert note. *(Risk lever 2)*

### Phase 3 — Stop the churn (immediate policy)
- **Churn ROI is measured negative (r=-0.17, p=0.74).** Redirect: kill/no-op kills and log-only commits → Phase 1 shadow counterfactual. 66% of commits are bookkeeping; only 12% touch the trade path. *(Stat + Code + Systems)*
- **Trendline: fix the 5 blockers or kill it** — 39 commits, 0 fills. An inert path burning attention. *(Systems)*
- **Ship the two stalled panel #2 items:** mid-band LONG gate (still bleeding -$0.81, n=49) and ai-trader-pending exec gate — or formally close them. *(Signal)*

### Explicitly NOT recommended (evidence-based)
- ❌ **More signal kills** — counterfactual failed (p=0.18), bleed replaced 2/3, three kills were no-ops
- ❌ **Strengthening regime matching** — would boost the worst cell (LONG_BIAS×LONG, 6/6 weeks negative)
- ❌ **Arming fix on `pm_armed_at`** — circular metric; fix the entry gate instead
- ❌ **New signals / more monitoring** — trendline+turtle+momentum = 0 fills; churn bought nothing
- ❌ **Sizing changes** — inert (floor-bound), and at negative EV trade count is not a lever
- ❌ **Fee-only fix** — gross is already -6.6bp; fees are 58.5% not 100%

### The single decision for T
**Approve the exec-time gap-floor gate (shadow-first, 7-day counterfactual, auto-enforce on positive net).** It is the only lever that touches 85% of the bleed, it is condition-based (philosophy-compliant), and it is the convergent recommendation of all six experts. Everything else is hygiene around it.

---

## Evidence Summary

- Baseline: n=595, gross -$4.78, fees $6.72, **net -$11.50, -$0.0193/trade** (6 experts, ±1 trade)
- Improvement: **p=0.30** (Welch), CI includes 0; needs n≈2,468/arm; inside-panel trend worse (p=0.059)
- Equity **$6.03** (-61% in 36d), no green week in 6, runway 11–18 days
- Decomposition: gross -6.6bp (41.5%) + fees 9.25bp (58.5%); flip needs WR 59.8% or payoff 1.070
- Stop-family 208T (35%) **-$28.42** vs everything else **+$16.90**; weekly stop bleed unbroken by kills
- |gap|<1%: n=375 **-$9.79** vs |gap|≥1% n=146 -$2.05; HIGH×LONG×gap<1 n=109 **-$5.67** (50% of bleed)
- MFE<0.25% class: 60T **0% WR -$7.57**; stop-family MFE 0.219% vs MAE 0.787%
- Zero cohorts n≥20 with positive CI excluding 0 (BH-FDR, 35 tests)
- Kill counterfactual: pre -$0.0138 vs post -$0.0275, **p=0.18 — bleed replaced**; only warrior-sr kill significant
- Churn: **r=-0.17, p=0.74**; 12% touch trade path, 66% log/analysis; 100% bot author
- Only working: ai-trader-auto n=35 **+$0.54 payoff 3.01**; +btc-pump-rider+ n=157 **+$0.55** (only n≥100 positive)
- Shadow bank: 4/20 open decision-ready, of which 3 already fail/NO-SHIP; 12 under-powered
- MOMENTUM_CONFIRM worsened drift (5.85→8.94 mean, 16%→33% >10pts)
- Trendline: 55 signals, 54 executed, **0 fills**; turtle 0 fills; compactor standalone failed 2,446× (`:6615 %s`)
- 4.5% of pnl_usdt rows corrupt (22/489, |Δ|=$4.92); guardian_orphans live (last 12-25 14:37)
- Measurement: FIXED (trades.html net_pnl, auto_1hr genuine net — panel #2's lever #1 landed)
