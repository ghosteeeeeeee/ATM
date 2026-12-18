# CURRENT — brain_auditor #397 update (2026-12-18 08:55 UTC) · base: #396 12-18 04:45

## RUN #397 HEADLINE
**DUE-12-19 QUEUE 3/6 SERVED EARLY: bb-squeeze LONG MONITOR CLOSED HEALED (14d 60% +0.51 net), atr-trend+ EARLY = NO-SHIP (net/trade $0.0110 < bar + weekly 2/4 FAIL), MAKER FILL-WALK = NO LONG SIGNAL QUALIFIES (only r2v2-long3 clears fill/fk bars but cell -0.97). 0 config changes. jup steer = fee-drag + never-armed chop, MONITOR.**

1. **3 dispositions CLOSED** (monitor-bbsqueeze-long-after-reband · amplify-atr-trend-plus-normal-long-early · amplify-long-maker-scoped-fill-walk — new script `analysis/long_maker_fill_walk.py` selfcheck PASS). **2 EXTENDED to 12-25** (win-side-capture n=34/40 pace 1.04/day ETA 12-24; leaderboard blocked-limb follows). **be-arm-peak due realigned 12-19→12-26** (stale due vs own deadline; read n=18/20 still MONITOR).
2. **Watchdog steer-001 (jup 3-consec) = MONITOR:** 30d gross +0.14 / NET -1.02 = fee drag; 14d atr_sl 14T -1.81 avg_mfe 0.119 vs pm_trail 17T +1.16 = never-armed chop; jup|NORMAL|LONG cell +0.56 owned 12-23 — disable would destroy the validated cell.
3. **AMPLIFY 0 NEW** (6 n≥10 net>0 cells all owned/adjudicated; formal weekly 12-21). **Flip-KPI floor met** (LONG-BIAS-ABOVE 12-17). 0 kills (pump-chain+ stale-verified, 0 trades since 12-08).
4. **0 config changes.** Last-run #396 verify ALL PASS: long-bias-above first-read open (0 blocked events ~9h) ✓ · T20 no-reopen ✓ · LONG_BTC_TRANSITIONING_SHADOW=False ✓ · trades_net used ✓ · recovery rc=0 ✓ · lock absent ✓ · CEO_PROTECTED untouched ✓ · size 0.25x ✓ · 0 Tracebacks ✓.

## READINESS (08:55Z)
- **0 open** / portfolio good / 1 steer dispositioned — **FLAT CORRECT**: chop protocol (volume LOW, auto_trader CHOP) → no fresh directional entries until volume confirms 15-30m · trail-family first · **size 0.25x**
- Regime: 15m + 4h LONG_BIAS AGREE · continuum AT · vol LOW · volume LOW · trend_quality STRONG_DOWN / accel NEGATIVE · wyckoff ACCUMULATION

## WINDOWS (PG fresh 08:34Z, trades_net NET-of-fee)
| window | n | WR(net) | gross | NET |
|---|---|---|---|---|
| 24h | 11 | 36.4% | -0.46 | -0.58 |
| 7d | 90 | 43.3% | -1.82 | -2.79 |
| 14d | 208 | 41.8% | -3.73 | -6.01 |
| 30d | 490 | 48.6% (gross 52.9%) | -3.93 | -9.67 |

- **Arm 7d:** armed 53T 77.4% +1.69 ‖ never 37T 0.0% −3.51 = entire bleed never-armed chop
- **Exits 7d:** pm_trail 38T 92.1% +2.07 ‖ every stop family negative = TRAIL-OR-NOTHING
- **CHOP-BLEED canonical:** 7d 86.0% dollar / 79.1% count < 92% gate = no escalation

## LOSING AUTOPSY (48h, recovery_replay adverse-first, selfcheck PASS rc=0)
- n=12 = 4 never-adverse / 6 recovered / **2 NEVER** (GOAT #17461 ceiling-leak RSI-100 short · BTC #17462 overbought LONG) → **WRONG-SIDE REFUTED ~157th** (#61 p=0.116, #84 t=-0.04)

## SHADOW (contrarian join re-ran 08:30:37Z mandate ✓)
- flip 49.6% n=6143 = blanket DO-NOT; pump-chain-|BELOW 75.2% n=153 tape-scoped; rider chi2 p=2.07e-66 per-token only
- shadow_trader 08:34Z: pm_trail +39,588 vs hard_max −53,704 (0%) = trail-or-nothing; all gates avg-negative
- maker fill-walk NEW: no LONG signal clears fill≥80 & fk≤20 with positive book (jup 72.9/36.7, bb-squeeze 67.7/37.5, atr-trend+ 64.7/38.1)
- 3/6 usable (contrarian, shadow_trader, win-capture grep n=34/40); wyckoff/rr/orchestrated joins still missing

## QUEUE
- **12-20:** r2v2/rider-high-vol/atrws/monitor-r2v2
- **12-21:** hotset-pin + **FORMAL WEEKLY AMPLIFY** + flip-KPI + why-not
- **12-22:** kill-vacuum + confirmation-deferral + trigger-sweep + ns1
- **12-23:** jup NORMAL LONG re-measure (owns steer-001 cell)
- **12-24:** long-bias-above-enforce-first-read + aitrader-extreme-short + maker-short-pilot + rider-clonehunt + orphan-closes
- **12-25:** GOAT ceiling-leak re-read (n=17 +0.51; escalate iff n≥20 AND net<0) · win-side-capture + leaderboard (EXTENDED this run)
- **12-26:** be-arm-peak next read (n=18/20)
- **STANDING:** slippage BUILD · session_brain topic-index repair · win_capture join producer · pump-chain+ T-ack (27th)

## CEO OWED
1. pump-chain+ T-ack (two-key, 27th run)
2. hotset-pin trial-enable-or-close (26d, 10th ext)
3. manual_sl_hit 14d bleed = 100% ai-trader (CEO domain)
4. floor_admit verdict (route closed p=0.969, formal ack)
