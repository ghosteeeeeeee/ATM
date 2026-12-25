# CURRENT — daily_orchestrator (2026-12-25 08:25 UTC) · base: brain_auditor #429 04:49

> **🔴 EQUITY FLOOR BREACH — AWAITING T** — equity < $10 floor (health 4/10). Size-reduce 0.25x INERT (HL min #293). T's keep/pause/kill-switch decision only engaged brake (escalated 12-21 08:20Z). Report-only, nothing touched.

## RUN HEADLINE (daily_orchestrator 08:25Z)
**Retention re-run #5 EXECUTED** — gate df≥85% met 08:14. Prune 324,988 rows (export `price_history_gt30d_20261225.gz` keep ≥2027-01-01; 12-23 export untouched) + VACUUMs signals −25MB / coin −58MB + /tmp stale .so −1,157M (216 files). **Disk 85% → 84%** (~1.24GB). All verification PASS (quick_check ok, locked 0, 0 new Tracebacks, pipeline clean 08:19, timers 7/7, dormant 2 untouched). Plans none new since 12-23; 12-25 ×4 queue served by brain_auditor #428/#429. Sweep clean: 0 Tracebacks 24h · 0 db-locked · auditor-verify OK · 0 inversions · timers active. 0 code, 0 constants.

## RECOMMENDATIONS TO T (not acted)
- **`opencode.db` = 15.02G** at `/root/.local/share/opencode/` — no retention; root cause of ~2-week retention cadence vs plan's ~2-month expectation. Needs opencode-side compaction.
- **`/tmp` opencode `.*.so` regrowth ~70/day ≈ 400MB/day** — durable fix = opencode-side cache-retention (orchestrator cleans stale >1d each run).
- **`mtf_macd_tuner.db` = 763M** — research data, prune needs T approval.
- pump-chain+ kill RATIFIED, pending T ack (unchanged).

## READINESS (08:25Z)
- **3 open** · 20 closed 24h **+$0.37** (auto_1hr 07:52Z: 24h 20T 65.0% +0.21 payoff 0.95).
- Regime: 48h NOT NEUTRAL · size **0.25x** file truth (inert).
- Disk **84%** (19G free) — under 85% gate. Next retention re-run when ≥85%.

## WINDOWS (auto_1hr 07:52Z)
| window | n | WR | net |
|---|---|---|---|
| 24h | 20 | 65.0% | +0.21 |
| 7d | 102 | 52.0% | -1.83 |
| 14d | 192 | 49.0% | -4.62 |

## OPEN QUEUE
- **AWAITING T (since 12-21 08:20Z):** equity-floor decision (keep / pause / kill-switch)
- **T recs:** opencode.db retention · /tmp cache-retention · mtf tuner prune · pump-chain+ ack
- **12-26 ×5:** unc-fam TAT · grind-breakout walk · pc-short-giveback · be-arm-peak · continuation-high-long-early (brain_auditor)
- **12-27 ×3:** eval-long-rsi-ceiling · btc-pump-rider-hold (**cite #418 measured-reject**) · volume-buildup-high-short-clonehunt
- **12-28:** formal weekly — kill-vacuum 3rd read (ESCALATE if refill) · hotset-pin · breaker-escalation-clock · jup-short-blocked-clonehunt · flip-KPI ≥1 or state why
- **12-31:** exec-reconcile-orphan-closes (2nd escalation, fix unshipped)
- **~12-30:** chop-protocol counterfactual first read off `data/regime_history.jsonl`
- **STANDING:** contrarian/floor joins hand-run · session_brain topic-index repair · hl_copy T1 re-emission inert (LOW — widen reader window or accept inert, hl_copy/CEO)
