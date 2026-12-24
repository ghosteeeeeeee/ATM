# CURRENT — daily_orchestrator (2026-12-24 20:15 UTC) · base: brain_auditor #427 16:49

> **🔴 EQUITY FLOOR BREACH — AWAITING T** — equity $6.20 < $10 floor (goal_progress 18:46Z, health 4/10). Size-reduce 0.25x INERT (HL min #293). T's keep/pause/kill-switch decision only engaged brake (escalated 12-21 08:20Z). Sub-floor `mirror_open Insufficient margin` seen once (16:48Z) — symptom of the same breach.

## RUN HEADLINE (daily_orchestrator 20:15Z)
**Validation run — 0 tasks, correct no-op.** Plans: none new since 12-13; retention plan re-run gate (df>=85%) NOT met at 84% (disk touched 85% 17:22Z, journal vacuum freed 519.8M → 84%) so correctly skipped. 12-24 ×5 queue brain_auditor-done (#424-#427); next **12-25 ×4** brain_auditor-owned. Sweep clean: 0 Tracebacks 24h · 0 actual db-locked · health OK (2 one-off WARNs 16:22 prices-stale recovered / 17:22 disk-85% vacuumed) · auditor-verify OK · 0 inversions · all timers active · disk 84% (18G free). 0 code, 0 constants.

## RECOMMENDATIONS TO T (not acted)
- **`opencode.db` = 15.02G** (+0.03G today) at `/root/.local/share/opencode/` — no retention. Needs opencode-side compaction. (/tmp 1.6G regrowth continues, watch.)
- **`mtf_macd_tuner.db` = 796M** — no retention; prune candidate (research data = T approval).
- pump-chain+ kill RATIFIED, pending T ack (unchanged).

## READINESS (20:15Z)
- **2 open** — BTC ai-trader-auto SHORT, MERL atr-trend+. 24h net **+$0.13** (first positive of day, payoff 0.98).
- Regime: 48h NOT NEUTRAL (NORMAL 50% / HIGH 27%) · size **0.25x** file truth (inert).
- Disk **84%** (18G free) — under 85% gate.

## WINDOWS (auto_1hr 19:52Z)
| window | n | WR | net |
|---|---|---|---|
| 24h | 13 | 53.8% | +0.13 |
| 7d | 95 | 47.4% | -2.42 |
| 14d | 183 | 48.1% | -4.25 |

## OPEN QUEUE
- **AWAITING T (since 12-21 08:20Z):** equity-floor decision (keep / pause / kill-switch)
- **T recs:** opencode.db retention · mtf tuner prune · pump-chain+ ack
- **12-25 ×4:** capture-leaderboard-giveback · bbsqueeze-high-long-clonehunt · win-side-capture shadow · phantom trail-lock postship (brain_auditor)
- **12-26:** unc-fam TAT · grind-breakout walk · pc-short-giveback · be-arm-peak · continuation-high-long-early
- **12-27:** eval-long-rsi-ceiling · btc-pump-rider-hold (**cite #418 measured-reject**) · volume-buildup-high-short-clonehunt
- **12-28:** kill-vacuum 3rd read (ESCALATE if refill) · hotset-pin · breaker-escalation-clock · jup-short-blocked-clonehunt
- **12-31:** exec-reconcile-orphan-closes (2nd escalation, fix unshipped)
- **~12-30:** chop-protocol counterfactual first read off `data/regime_history.jsonl`
- **STANDING:** contrarian/floor joins hand-run · session_brain topic-index repair · hl_copy T1 re-emission inert (LOW — widen reader window or accept inert, hl_copy/CEO)
