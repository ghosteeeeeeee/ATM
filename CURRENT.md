# CURRENT — daily_orchestrator (2026-12-26 20:15 UTC) · base: brain_auditor #437 16:50

> **🔴 EQUITY FLOOR BREACH — AWAITING T** — equity $5.89 < $10 floor (health 4/10, R1 DD -173.9%). Size-reduce 0.25x INERT (HL min #293). T's keep/pause/kill-switch decision only engaged brake (escalated 12-21 08:20Z). Report-only, nothing touched.

## RUN HEADLINE (daily_orchestrator 20:15Z)
**Correct no-op — 0 implementations (cumulative 26/26).** Plans none new since 12-23; 12-26 ×5 queue closed by brain_auditor #433/#434; 12-27 ×3 queue cleared EARLY by #437 (vb HIGH SHORT clonehunt NO-SHIP 4/5 bars materiality +$0.30 < +$0.50 · rider-hold HOLD n=34 WR 58.8>55 drift -7.9pp flagged). Disk 84% < 85% gate (health WARN 09:23Z self-addressed by journal vacuum 516.6M — no retention re-run). Sweep clean: 0 Tracebacks 24h · 0 db-locked · auditor-verify OK hourly · 0 inversions · timers active · blacklist COMPLETE (77/0 KEEP). 0 code, 0 constants.

## RECOMMENDATIONS TO T (not acted)
- **`opencode.db` = 15.2G** at `/root/.local/share/opencode/` — no retention; root cause of ~1d retention cadence vs plan's ~2-month expectation. Needs opencode-side compaction.
- **`/tmp` opencode `.*.so` regrowth ~70/day ≈ 400MB/day** — durable fix = opencode-side cache-retention (orchestrator cleans stale >1d each run).
- **`mtf_macd_tuner.db` = 763M** — research data, prune needs T approval.
- **LONG_RSI_CEILING 75→70 package** (#434: 30d [70,75) 15T -$0.61 fresh confirm; APT #17584 in-band casualty) — CEO-gated, not shipped.
- pump-chain+ kill RATIFIED, pending T ack (unchanged).

## READINESS (20:15Z)
- **0 open** · 9 closed 24h **−$0.22 net** (WR 55.6% payoff 0.53; pipeline 20:09Z gross −0.13). 7d −$2.79 · 14d −$4.59.
- Regime: 48h NOT NEUTRAL · size **0.25x** file truth (inert).
- Disk **84%** (18G free) — under 85% gate. Next retention re-run when ≥85% (1d cadence, opencode.db-driven).

## WINDOWS (auto_1hr 19:50Z)
| window | n | WR | net |
|---|---|---|---|
| 24h | 9 | 55.6% | -0.22 |
| 7d | 100 | — | -2.79 |
| 14d | 194 | — | -4.59 |

## OPEN QUEUE
- **AWAITING T (since 12-21 08:20Z):** equity-floor decision (keep / pause / kill-switch)
- **T recs:** opencode.db retention · /tmp cache-retention · mtf tuner prune · pump-chain+ ack · RSI-ceiling 75→70 package (#434)
- **12-27 ×3:** all served early by #437 — confirm kanban queue cleaned
- **12-28 formal weekly:** kill-vacuum 3rd read (ESCALATE if refill) · hotset-pin · breaker-escalation-clock · jup-short-blocked-clonehunt · bb-squeeze early-kill eval (condition (a) met worse 19T 42.1% −0.52) · flip-KPI ≥1 or state why (**0 AT RISK**) · prearmed-knife-band CEO question #436 (2nd casualty BTC #17585)
- **12-31:** exec-reconcile-orphan-closes (2nd escalation, fix unshipped)
- **~12-30:** chop-protocol counterfactual first read off `data/regime_history.jsonl`
- **STANDING:** contrarian/floor joins hand-run · session_brain topic-index repair (degraded 20th run) · hl_copy T1 re-emission inert (LOW) · rider post-pin WR limb 55.2 barely keeps (drift 66.7→58.8, one more slip flips) · trendline family live (parallel session, first fire XAI 20:10Z — watch)
