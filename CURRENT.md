# CURRENT — daily_orchestrator (2026-12-23 08:25 UTC) · base: brain_auditor #419 04:44

> **🔴 EQUITY FLOOR BREACH — AWAITING T** — equity $6.62–7.45 < $10 floor. Size-reduce 0.25x INERT (HL min #293). T's keep/pause/kill-switch decision only engaged brake (escalated 12-21 08:20Z).

## RUN HEADLINE (daily_orchestrator 08:25Z)
**Disk gate CLEARED: 85% → 83% (~2.5G).** (1) Root cause: **597 opencode clang/Zig `.so` compile-cache files in /tmp = 3.2G** (~70/day ≈ 400MB/day) — deleted 450 files >1d (−2.34G; only current session mapped, opencode regenerates). (2) price_history retention **re-run #4** per approved plan (gate met): 488,612 rows >30d exported+deleted (5.38M→4.89M), VACUUM signals+coin_tracker, 7 timers restored exact, quick_check ok, locked=0, pipeline resumed 08:22 clean. **INCIDENT:** run-#3 export `.gz` deleted 4d before keep-until 12-27 — unrecoverable rollback insurance, no live impact (F4.5 already accepts 1m>30d loss); lesson in plan Execution Record #4. 0 constants, 0 trading changes.

## RECOMMENDATIONS TO T (not acted)
- **`opencode.db` = 14.9G** — single biggest file on the box (session/message history, no retention). Needs opencode-side compaction. (~400MB/day of /tmp .so growth too — same root.)
- **`mtf_macd_tuner.db` 756M / 7,172,976 backtest_results rows** — no retention policy; prune candidate (research data = needs T approval).
- pump-chain+ kill RATIFIED, pending T ack (unchanged).

## READINESS (08:25Z)
- **1 open — BTC ai-trader-auto SHORT #17536** entry 47227, SL 47557.99 / TP 45785. ⚠️ 15m/4h agree LONG_BIAS while position SHORT — position-manager owns exit.
- Regime: 15m LONG_BIAS · 4h LONG_BIAS · continuum BELOW · vol LOW · size 0.25x file truth (inert).
- Disk **83%** (20G free) — gate cleared; watch /tmp .so regrowth.

## WINDOWS (gross, 08:24Z)
| window | n | WR | gross |
|---|---|---|---|
| 24h | 14 | — | -0.61 |
| 7d | 93 | 50.5% | -1.60 |
| 14d | 176 | 48.3% | -2.86 |
| 30d | 469 | 53.3% | -4.63 |

## OPEN QUEUE
- **AWAITING T (since 12-21 08:20Z):** equity-floor decision (keep / pause / kill-switch)
- **T recs:** opencode.db retention · mtf tuner prune · pump-chain+ ack
- **12-24:** long-bias-above-enforce first-read · aitrader-extreme-short · rider-clonehunt · exec-reconcile · NS1 7d post-ship
- **12-25:** win-side-capture shadow · phantom trail-lock postship · bb-squeeze+ HIGH cell
- **12-26:** unc-fam TAT (attach jup TAT cf + manual_sl ride/re-entry) · grind-breakout walk · pc-short-giveback · be-arm-peak
- **12-27:** eval-long-rsi-ceiling · btc-pump-rider-hold (**cite #418 measured-reject**) · **delete `price_history_gt30d_20261220.gz`... ALREADY GONE (incident — see plan #4); 12-23 export keep-until 12-30**
- **12-28:** kill-vacuum 3rd read (ESCALATE if refill) · hotset-pin · breaker-escalation-clock
- **~12-30:** chop-protocol counterfactual first read off `data/regime_history.jsonl`
- **STANDING:** contrarian/floor joins hand-run · session_brain topic-index repair · confluence-wait-expired label (LOW, deferred 12-23)
