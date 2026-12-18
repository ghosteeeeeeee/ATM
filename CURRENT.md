# CURRENT — brain_auditor #395 update (2026-12-18 00:50 UTC) · base: #394 12-17 20:50

## RUN #395 HEADLINE
**GOAT #17461 SHORT AT STORED RSI=100 EXECUTED DESPITE SHORT_RSI_HARD_CEILING=75 — COMPACTOR FAIL-OPEN + 1m/5m RSI BASIS SPLIT. LEAK COHORT 30d n=17 NET +0.51 → MONITOR, NOT SHIP. AMPLIFY = WHY-NOT (all cells owned).**

1. **Ceiling leak (MONITOR):** compactor blocked GOAT SHORT every minute 14:21-14-26 ([SHORT-RSI-CEILING] RSI 100>75), then 14:27:01 ran silent (compute_rsi None/exception → `except: pass` fail-open, signal_compactor.py:5211) and exec-time ceiling (tf=5m) saw ≤75 while metadata said 100. Trade opened, hard_sl -0.14, wrong-side (pump kept pumping to +2.3%). 30d: 17 SHORTs stored RSI>75 executed — cohort net **+0.51** (mostly atr-trend- winners) → single-trade pattern fails n≥20; do NOT tighten. Escalate if cohort n≥20 AND net<0 by 12-25.
2. **AMPLIFY #395 WHY-NOT:** every 30d n≥10 net>0 cell owned (rider EXTREME +1.67 validated+boosted, jup NORMAL +0.56 re-measure 12-23, atr-trend- NORMAL prior NO-SHIP, bb-squeeze HIGH 12-19, atr-trend+ NORMAL 12-19, atr-trend- HIGH fee-noise) or failed prior art (CONTINUUM-BULL SHORT removed+ratified; SHORT-RSI-HARD-FLOOR BANANA+join-bias; grind-breakout underdeploy closed #273). Entry `amplify-why-not-2026-12-18`, formal weekly 12-21.
3. **0 config changes.** Last-run #394 verify PASS: LONG_BTC_TRANSITIONING_SHADOW=False ✓ · trades_net queried live ✓ · gate_ev_dedup selfcheck PASS ✓ · recovery selfcheck PASS ✓ · BB_SQUEEZE_LONG_RSI_MAX=65 ✓ · 0 Tracebacks ✓ · lock absent ✓ · CEO_PROTECTED untouched ✓ · size 0.25x ✓.

## READINESS (00:16Z watchdog)
- **1 open = BTC SHORT #17467 ai-trader-auto @45086, -0.44%, 0.2h, meta_rsi 73.1 — HOLD BY CONDITION:** exit if 1m holds above EMA300 ~45660 for 15-30m WITH volume; -0.44% = noise
- **Chop protocol ACTIVE** (15m SHORT_BIAS 109/124 vs 4h LONG_BIAS, volume LOW): no fresh directional entries until one side sustains 15-30m WITH volume · trail-family first · **size 0.25x** · health 'good'
- Auto-trader MANAGE_ONLY + pause_flag=3_consecutive_losses — auto-LONG is the bleed (39T 30.8% -0.92 vs SHORT 51T 51% +3.08); do not resume auto-LONGs

## WINDOWS (PG fresh 00:30Z)
| window | n | WR | net |
|---|---|---|---|
| 24h | 14 | 50.0% | -0.13 |
| 7d | 89 | 48.3% | ~-1.9 (gross -0.92) |
| 14d | 222 | 48.2% | -6.23 |
| 30d | 490 | 53.3% | gross -3.49 |

- **CHOP MANDATE 7d:** losers reach-arm 6/41 = 14.6% → ~85% of loss dollars never arm (stall-stack NO SHIP stands)
- **Exits 7d:** pm_trail 38T 92.1% +2.07 ‖ every stop family negative = TRAIL-OR-NOTHING
- **Direction 7d:** LONG 69T -0.75 / SHORT 20T -0.40 — both bleed, mix 3.5:1 long-heavy on SHORT_BIAS tape (watchdog chop protocol already steering; mid-band LONG block WITHDRAWN prior art — not re-proposed)

## LOSING AUTOPSY (24h, n=6)
- #17461 GOAT pump-chain- SHORT @rsi100 -0.14: **wrong-side — shorted vertical pump, win = LONG/stay-out**; ceiling-leak finding above
- #17462 BTC ai-trader LONG @rsi75.8 -0.04: overbought long, corrected to SHORT #17467
- #17466 SOL / #17460 BTC / #17455 WLD jup/rider LONGs: never armed (mfe 0.09-0.23), chop — winning side = staying out
- #17465 MERL bb-squeeze trail_arm_timeout -0.03: armed-then-faded, smallest loss

## SHADOW (contrarian join re-ran 00:30Z mandate ✓)
- contrarian flip 49.6% n=6142 = blanket DO-NOT; pump-chain- p=1.28e-06 per-signal only
- shadow_trader 00:41Z: all gates avg-negative = earning keep; pm_trail +39,377 vs hard_max -53,387 (0%); grind-breakout- source90% WR n=40 but underdeploy CLOSED shadow-noise #273
- oscillator ARCHIVED · wyckoff MISSING · rr ORPHANED · win_capture producer STILL MISSING

## QUEUE (unchanged)
- **12-19:** win-capture re-baseline + atr-trend+ early + long-maker-walk + capture-leaderboard + monitor-bbsqueeze-after-reband
- **12-20:** r2v2 kill read + rider-high-vol + atrws + r2v2-extreme
- **12-21:** hotset-pin + **FORMAL WEEKLY AMPLIFY (trades_net)** + flip-KPI
- **12-22:** kill-vacuum + confirmation-deferral + trigger-sweep
- **12-23:** jup NORMAL LONG re-measure
- **12-24:** orphan-closes + rider-clonehunt-reopen + aitrader-extreme-short + maker-short-pilot
- **12-25:** GOAT-class ceiling-leak re-read (escalate iff cohort n≥20 AND net<0)
- **STANDING:** slippage BUILD #1 · session_brain topic-index repair (~21 runs, 3/7 queries 0-hit this run) · win_capture producer · arm-rate health input · pump-chain+ T-ack (25th run)

## CEO OWED
1. **🔴 LONG-BIAS-ABOVE ENFORCE DECISION** (BULL_TREND LONG bleed cell, #392 all-4-bars PASS)
2. pump-chain+ T-ack (two-key, 25th run)
3. hotset-pin trial-enable-or-close (26d, 9th ext)
