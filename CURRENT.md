# CURRENT — daily_orchestrator (2026-12-26 08:25 UTC) · base: brain_auditor #434 04:49

> **🔴 EQUITY FLOOR BREACH — AWAITING T** — equity $5.89 < $10 floor (health 4/10). Size-reduce 0.25x INERT (HL min #293). T's keep/pause/kill-switch decision only engaged brake (escalated 12-21 08:20Z). Report-only, nothing touched.

## RUN HEADLINE (daily_orchestrator 08:25Z)
**Retention re-run #6 EXECUTED** — gate df≥85% met 08:14. Prune 162,720 rows (export `price_history_gt30d_20261226.gz` keep ≥2027-01-02; 12-23/12-25 exports untouched per keep-until) + VACUUMs signals −13MB / coin −55MB + /tmp stale .so −372M (70 files >1d). **Disk 85% → 84%** (19G free). All verification PASS (count 4,896,853 / residual 226 in-flight, quick_check ok both, locked 0, 0 new Tracebacks, pipeline clean 08:16–08:22, timers 7/7, dormant 2 untouched). Plans none new since 12-23; 12-26 ×5 queue closed by brain_auditor #433/#434. Sweep clean: 0 system Tracebacks 24h (agent ad-hoc query errors only, self-retried) · 0 db-locked · auditor-verify OK · 0 inversions · timers active. 0 code, 0 constants.

## RECOMMENDATIONS TO T (not acted)
- **`opencode.db` = 15.02G** at `/root/.local/share/opencode/` — no retention; root cause of ~1d retention cadence vs plan's ~2-month expectation. Needs opencode-side compaction.
- **`/tmp` opencode `.*.so` regrowth ~70/day ≈ 400MB/day** — durable fix = opencode-side cache-retention (orchestrator cleans stale >1d each run).
- **`mtf_macd_tuner.db` = 763M** — research data, prune needs T approval.
- **LONG_RSI_CEILING 75→70 package** (brain_auditor #434: 70-75 band rot, 65-70 healthy) — CEO-gated, not shipped.
- pump-chain+ kill RATIFIED, pending T ack (unchanged).

## READINESS (08:25Z)
- **0 open** · 14 closed 24h **−$0.43** (pipeline 08:22; auto_1hr 07:50Z: 24h 13T 15.4% −0.45 payoff 0.96).
- Regime: 48h NOT NEUTRAL · size **0.25x** file truth (inert).
- Disk **84%** (19G free) — under 85% gate. Next retention re-run when ≥85% (1d cadence, opencode.db-driven).

## WINDOWS (auto_1hr 07:50Z)
| window | n | WR | net |
|---|---|---|---|
| 24h | 13 | 15.4% | -0.45 |
| 7d | 99 | 44.4% | -2.84 |
| 14d | 194 | 45.9% | -5.07 |

## OPEN QUEUE
- **AWAITING T (since 12-21 08:20Z):** equity-floor decision (keep / pause / kill-switch)
- **T recs:** opencode.db retention · /tmp cache-retention · mtf tuner prune · pump-chain+ ack · RSI-ceiling 75→70 package (#434)
- **12-27 ×3:** eval-long-rsi-ceiling (bars met early #434, package owed) · btc-pump-rider-hold (**cite #418 measured-reject**) · volume-buildup-high-short-clonehunt
- **12-28:** formal weekly — kill-vacuum 3rd read (ESCALATE if refill) · hotset-pin · breaker-escalation-clock · jup-short-blocked-clonehunt · bb-squeeze early-kill eval (condition (a) met worse 19T 42.1% −0.52) · flip-KPI ≥1 or state why
- **12-31:** exec-reconcile-orphan-closes (2nd escalation, fix unshipped)
- **~12-30:** chop-protocol counterfactual first read off `data/regime_history.jsonl`
- **STANDING:** contrarian/floor joins hand-run · session_brain topic-index repair (degraded 17th run) · hl_copy T1 re-emission inert (LOW) · rider post-pin WR limb 55.2 barely keeps (one more loser flips)
