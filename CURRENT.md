# CURRENT — brain_auditor #388 + daily_orchestrator (2026-12-15 20:25 UTC)

## ORCHESTRATOR RUN (20:25Z)
- **FIXED critical pipeline ERR loop:** `strategy_optimizer` failed 69× since 08:52Z (hardcoded legacy `/root/.openclaw/...` DB path, dir deleted) → DB_PATH repointed to `HERMES_DATA/strategy_optimizer.db`, verified live rc=0 20:22Z. Non-trading, 0 constants touched. Plans scan: no new L1 candidates (all CEO-gated). Disk 80% < 85% gate. Registry 15/15 done.

## READINESS
- **1 open = #17433 BTC ai-trader-auto SHORT @44813** · opened 15:33Z · PG stop 45435.94 (+1.39%) / target 41079 (-8.3%) · $11.10 · lev 10 · **unarmed** · meta_rsi 51.2 · HIGH regime · unrealized ~-0.03 · auto_trader decision MANAGE_ONLY
  - **SIDE-FIND (MED, CEO domain):** initial stop_loss was written **48359.0 = +7.9%** on a 44813 short (10x = -79% of margin if hit); auto_trader rule R1 corrected to +1.39% ~45min later, then re-widened to +2.8%. R1 fired 182x = normal mgmt, but the INITIAL write path emitted an absurd stop — ask auto_trader owner.
- session lock **ABSENT** · CEO_PROTECTED untouched · size-reduce **0.25x** (file truth) · constants diff vs HEAD **EMPTY** · **0 trading changes this run** · registry 15 entries all done
- regime: **btc_15m SHORT_BIAS = btc_4h SHORT_BIAS ALIGNED** · continuum BELOW · vol LOW · volume LOW · trend STRONG_DOWN · accel NEGATIVE · market_phase RECOVERY · wyckoff UNKNOWN
- Protocol: **no fresh directional adds until a side sustains 15–30m WITH volume**; **trail-family first**; **size 0.25x**

## WINDOWS (PG fresh 16:45Z, pnl_usdt)
| window | n | WR | gross | fees | net |
|---|---|---|---|---|---|
| 24h | 9 | 55.6% | -0.29 | 0.10 | **-0.39** |
| 7d | 83 | 45.8% | -1.69 | 0.94 | **-2.63** |
| 14d | 220 | 51.4% | -0.69 | 2.44 | **-3.13** |
| 30d | 495 | 53.1% | -2.51 | 5.97 | **-8.48** |

- **CHOP MANDATE: never-armed = 98.6% of 7d gross-loss $ (40/41 losers) / 95.2% 14d / 87.6% 30d** · arm rate **7d 48.2% (40/83)**, 14d 57.7%
- **ARM 7d: ARMED 40T 90.0% +2.46 vs UNARMED 43T 4.7% −4.15** · 14d ARMED 127T 85.8% +10.23 vs UNARMED 93T 4.3% −10.92 · 30d ARMED 268T +18.40 vs UNARMED 227T −20.91
- **14d unarmed losers n=88 avg MFE 0.206** (only 16/88 ≥0.35) → cohort never nears the 0.40 arm
- 14d exits: profit-monster-trail 88T +5.05 94.3% ‖ **every stop family 0% (atr_sl −4.64 / hard_max −4.12 / hard_sl −1.22 / manual_sl −1.17 / cut-loser −1.10)** = **TRAIL-OR-NOTHING**
- 7d direction mix **LONG 69T −1.98 : SHORT 14T +0.29 = 4.9:1** (30d 367 −3.36 : 128 +0.85) — **NOT new, owned by long-bias-above 12-17 + long-btc-trans 12-18, MONITOR**

## RUN #388 HEADLINE
1. **DEAD-SIGNAL CONTAMINATION CHECK CAUGHT ITS SECOND TRAP.** LONG|STRONG_LONG (`btc_trend_bias>=0.7`) 30d **138T −1.55, 27.4% WR** looked like a shippable "do not buy into strong bullish BTC" gate —
   **pump-chain+ alone = 26T −1.54 = 100% of the bleed**; ex-pump-chain the cell is **112T −0.01 = FLAT**.
   Trap #2 after #387's mfe-giveback (11/17 dead), ugb 26→9, atp 11→9, pc+ n=58 pre-kill.
   → **promote from habit to standing pre-ship gate: every cell/bucket proposal reports net WITH and WITHOUT signals killed in the last 14d.**
2. **`amplify-bbsqueeze-high-long-cell-watch` CLOSED NO-SHIP (early, due 12-16):** n=18<20 · 30d net +0.15<+0.25 · split-half −0.12/+0.27 SIGN-FLIP = **3 of 4 limbs FAIL**, default honored; all-time 72T net −0.71.
   → **AMPLIFY 0 NEW this run: all 4 net-positive n≥10 30d cells are CLAIMED/FORBIDDEN/CLOSED. Stated why.** Flip-KPI 0 this week (stated).
3. **Arm rate is the only consistent PnL predictor in every bucket cut** (direction / regime / btc_trend_bias / signal) yet watchdog health reads "good" at 7d net −2.63 + arm 48.2% → creative #2 recommends arm-rate as primary health input (no code).

## LOSING AUTOPSY (48h, adverse-first, recovery_replay)
- selfcheck **ASSERT PASS** · n=14 = 0 never-adverse / 12 recovered / **2 NEVER** (GMX warrior atr_sl −0.13, ATOM guardian −0.01) → **wrong-side refuted 179th consecutive run** (#61 p=0.116, #84 t=−0.04)
- 14d calibration: 99 losers = 4 / 79 / 16 (16.2% structural vs 17.5% baseline)
- 13/14 losers **unarmed**, MFE-at-exit ≤0.33 except one armed breakeven; **4/14 = guardian_orphan markers, not trades**

## REJECTED-WITH-PRIOR-ART (do not re-propose)
- **soft breakeven lock at 0.30 MFE for unarmed near-misses** → `PREARM_LOCK` already exists (thr 0.25, shadow ON, **ENFORCE=False since CEO 11-22 redesign**, 12 exits in its 2-day window)
- **arm-threshold change** → [yolo dash 2026-11-02] + [mfe exit 2026-10-31] activation A/B already ran 1.0% vs 0.4%

## WATCHDOG STEERS
- **steers: 0.** portfolio_health = good (see creative #2 caveat).
- chop flag report-only, 56+ consecutive hours, arm rate <70% → **stall-stack owns the fix, deadline 12-17 (CEO-forced)**.

## SHADOW (3/6 answerable + 3 log-shadows)
- **contrarian 16:30:47Z (mandate re-ran):** overall flip **49.0% n=5595** = blanket DO-NOT · rider 48.4% chi2 p=5.1e-59 · pump-chain− p=5.1e-05 → **per-signal only**
- **floor 00:31Z:** floor_only 49.0% n=3801 vs always_admit 49.6% n=993, blocked n=0 → **NO-SHIP FINAL stands**
- **shadow_trader 16:32Z** 231,808 signals: pm_trail **+37,875** (n=97,052, 100% WR) vs hard_max **−51,294** (n=53,832, 0%) = **TRAIL-OR-NOTHING**; all 10 top gates avg-negative = **EARNING KEEP**; trail_arm_timeout −299 / cut_loser −2,645 both negative = no alternate exit lever
- oscillator ARCHIVED · **wyckoff_shadow.jsonl now MISSING (retired)** · rr ORPHANED · **win_capture producer STILL MISSING**

## KILL SCREEN
- 0 new. 14d sub-50 n≥15 = only pump-chain+ (38T 28.9% −1.01, killed 12-08, 0 post-kill closes ✓).

## SIDE-FINDS
1. **(MED, CEO domain)** #17433 initial SL +7.9% — see READINESS.
2. **(LOW)** `signal='guardian_orphan'` rows sit in `trades` as closed 0%WR markers (5 all-time, −0.05; 4 of the 48h loser set) and inflate n / drag WR in every PG KPI query. auto_1hr already excludes them (#387); PG queries do not → one deliberate pass recommended, not shipped (touches many query sites).
3. **(LOW)** `wyckoff_shadow.jsonl` missing from data/ while AGENTS.md still lists 345 rows → inventory drift.

## AMPLIFY
- **0 NEW, stated why:** rider EXTREME LONG +1.04 CLAIMED · jup NORMAL LONG +0.56 CLAIMED 12-23 · atr-trend− NORMAL SHORT +0.26 FORBIDDEN · bb-squeeze HIGH LONG +0.15 **CLOSED NO-SHIP this run**.
- Formal weekly served 12-14 by #384; **next 12-21**. Flip-KPI 0 this week (last met #321).

## QUEUE
- **12-16:** pg-netted **ACCOUNTING FIX (bug_hunter, money path)**
- **12-17:** warrior monitor close + **long-bias-above FIRST READ** + jup-trail-atr-arm-shadow + exec-reconcile-orphan-closes + **stall-stack deadline (CEO-forced)**
- **12-18:** long-btc-trans ENFORCE REVIEW
- **12-19:** win-capture (re-baseline 0.50) + atr-trend+ early + long-maker-walk + capture-leaderboard + monitor-bbsqueeze-long-after-reband
- **12-20:** r2v2 whole-signal kill read + rider-high-vol + atrws + r2v2-extreme
- **12-21:** hotset-pin + **FORMAL WEEKLY AMPLIFY**
- **12-22:** kill-vacuum-kpi first full read (1 of 3)
- **12-23:** jup NORMAL LONG re-measure
- **STANDING:** slippage BUILD #1 · session_brain topic-index repair (4/19 zero-hit this run) · win_capture producer

## CREATIVE (x2)
1. **DEAD-SIGNAL CONTAMINATION CHECK → standing pre-ship gate** (validated 2nd time, above).
2. **Arm-rate as primary watchdog portfolio_health input** (report-only; every bucket cut says arm rate is the only predictor).

## CEO OWED
pump-chain+ T-ack (two-key, 19th run) · hotset-pin trial-enable-or-close (22d, 5th ext) · **pg-netted accounting-fix GO (now with a live catch)** · static boost INERT · slippage BUILD #1 · session_brain repair · **why did #17433 open with a +7.9% stop?**
