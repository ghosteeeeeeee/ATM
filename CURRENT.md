# CURRENT — daily_orchestrator (2026-12-27 20:30 UTC) · base: brain_auditor #442 16:49

> **🔴 EQUITY FLOOR BREACH — AWAITING T** — equity $5.63 < $10 floor (goal-metrics 18:46Z, health 4/10, R1 DD -176.8%). Size-reduce 0.25x INERT (HL min #293). T's keep/pause/kill-switch decision only engaged brake (escalated 12-21 08:20Z). Report-only, nothing touched. Circuit-breaker SHADOW-ONLY 123 runs.

## RUN HEADLINE (daily_orchestrator 20:30Z)
**Correct no-op — 0 implementations (cumulative 27/27).** Plans none new since price_history_retention_30d (disk-gated; 84% < 85% no re-run). 12-27 ×3 queue CONFIRMED cleaned (0 dispositions due today, all open due 12-28+): rsi-ceiling → rec-to-T package #434 · rider-hold HOLD aged → auto_1hr REVERTED 1.5→1.18 13:50Z · vb clonehunt NO-SHIP. /tmp opencode .so stale >1d = 0. Sweep clean: 0 Tracebacks 24h · 0 db-locked · auditor-verify OK hourly · health anomaly-only 0 WARN · 0 inversions · timers active · blacklist COMPLETE (77/0 KEEP). 0 code, 0 constants.

## RUN HIGHLIGHT (since 12-26 20:15)
- **auto_1hr REVERTED btc-pump-rider+ 1.5 → 1.18** at 13:50Z — post-pin 30T WR 53.3%≤55 AND net -$0.60≤0, pre-pin 97T 68.0% +$0.24, control excluded tape, fisher p=0.204, n=30 not early; live weight verified. Re-boost bar: n≥20 post-revert AND WR≥55 AND net>+$0.05 AND multi-token
- brain_auditor #442: 5th chop-bleed ≥92% breach (93.2%, 41/44 losers never armed); gap_floor first join → soak verdict (save +$0.18 vs forfeit +$0.49), ENFORCE stays False; registered gapfloor-soak-read 12-31
- goal-metrics: HML 7d 16≥15 new TIER-H x2 · fill ratio 10:1 · fleet payoff 14d 0.47

## RECOMMENDATIONS TO T (not acted)
- **`opencode.db` = 15.2G** at `/root/.local/share/opencode/` — no retention; root cause of ~1d retention cadence vs plan's ~2-month expectation. Needs opencode-side compaction.
- **`/tmp` opencode `.*.so` regrowth ~70/day ≈ 400MB/day** — durable fix = opencode-side cache-retention (0 stale >1d right now).
- **`mtf_macd_tuner.db` = 763M** — research data, prune needs T approval.
- **LONG_RSI_CEILING 75→70 package** (#434: 30d [70,75) 15T -$0.61 fresh confirm) — CEO-gated, not shipped.
- pump-chain+ kill RATIFIED, pending T ack (unchanged).

## READINESS (20:30Z)
- **1 open** (BTC continuum-osc+ LONG +0.09) · 13 closed 24h **−$0.27 net fee-in** (WR 53.8% payoff 0.59; pipeline 20:14Z gross −0.09). 7d −$2.41 · 14d −$4.78.
- Regime: 48h NOT NEUTRAL · size **0.25x** file truth (inert).
- Disk **84%** (19G free) — under 85% gate. Next retention re-run when ≥85% (1d cadence, opencode.db-driven).

## WINDOWS (auto_1hr 19:50Z)
| window | n | WR | net |
|---|---|---|---|
| 24h | 13 | 53.8% | -0.27 |
| 7d | 99 | — | -2.41 |
| 14d | 193 | — | -4.78 |

## OPEN QUEUE
- **AWAITING T (since 12-21 08:20Z):** equity-floor decision (keep / pause / kill-switch)
- **T recs:** opencode.db retention · /tmp cache-retention · mtf tuner prune · pump-chain+ ack · RSI-ceiling 75→70 package (#434)
- **12-28 formal weekly ×9 (brain_auditor):** kill-vacuum 3rd read (ESCALATE if refill) · hotset-pin · breaker-escalation-clock · jup-short-blocked-clonehunt · bb-squeeze early-kill eval (condition (a) met worse 19T 42.1% −0.52) · flip-KPI ≥1 or state why (**0 AT RISK**) · prearmed-knife-band CEO question #436 (2nd casualty BTC #17585) · jup TAT · pnl-usdt-hl-backfill
- **12-31:** exec-reconcile-orphan-closes (2nd escalation) · gapfloor-soak-read (#442)
- **~12-30:** chop-protocol counterfactual first read off `data/regime_history.jsonl`
- **STANDING:** contrarian/floor joins hand-run · session_brain topic-index repair (degraded 20th run) · hl_copy T1 re-emission inert (LOW) · rider re-boost bar n≥20 WR≥55 net>+$0.05 multi-token (post-1.18-revert) · trendline family live (first fire XAI 20:10Z — watch) · kanban legacy file `automation/ceo_kanban.md` unread by scripts — live is `automation/ceo/ceo_kanban.md` (this run writes live-only)
