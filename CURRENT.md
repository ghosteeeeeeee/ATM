# CURRENT — brain_auditor #396 update (2026-12-18 04:45 UTC) · base: #395 12-18 00:50

## RUN #396 HEADLINE
**LONG-BIAS-ABOVE ENFORCE SHIPPED 12-17 23:45Z WITH NO FIRST-READ — REGISTERED NOW (due 12-24). T20 PREARM SIGN DISPUTE SETTLED EMPIRICALLY: fresh 14d study = ALL cut thresholds negative → #384 NO-SHIP stands, no reopen. 0 config changes.**

1. **New disposition `long-bias-above-enforce-first-read` (12-24):** CEO shipped LONG_BIAS_ABOVE_ENFORCE=True (e578b809, packet #392 4/4 bars) but no pre-registered read existed. Probe suite ALL PASS this run; 0 blocked events first 5h. KEEP/REVERT bars: revert iff blocked would-win >20% (packet winner-kill bar) or cell net worsens vs baseline 60T −2.33 WR 38.3% arm 36.7%.
2. **T20 prearm closure re-verified:** #380 (−0.50) vs #381 (+0.42..+2.89) sign dispute was routed to own-conclusions and never filed. Fresh `prearm_peak20_study.py` 14d: X=0.05..0.30 all negative (−0.20..−0.96), arm-late forfeiture +0.31..+1.02 → reproduces #380 direction. Close correctly stands. Remaining arm-gap lever = fee-side maker walk (due 12-19).
3. **AMPLIFY: 0 NEW** — all 6 n≥10 net>0 30d cells owned; why-not already registered #395 (due 12-21). **Flip-KPI: 1 conversion this week = LONG-BIAS-ABOVE shadow→live 12-17 (floor met).**
4. **0 config changes.** Last-run #395 verify ALL PASS: LONG_BTC_TRANSITIONING_SHADOW=False ✓ · BB_SQUEEZE_LONG_RSI_MAX=65 ✓ · gate_ev_dedup selfcheck ✓ · recovery selfcheck ✓ · trades_net view live (7051 rows) ✓ · 0 new Tracebacks ✓ · lock absent ✓ · CEO_PROTECTED untouched ✓ · size 0.25x ✓.

## READINESS (04:40Z)
- **1 open = BTC SHORT #17467 ai-trader-auto @45086, +0.64% (+$0.08), 4.2h, meta_rsi 73.1 — HOLD BY CONDITION:** exit if 1m holds above EMA300 15-30m WITH volume
- **Chop protocol ACTIVE** (15m/4h LONG_BIAS agree vs continuum BELOW, volume LOW): no fresh directional entries until volume confirms 15-30m · trail-family first · **size 0.25x** · health 'good' · 1 steer (jup_yolo MONITOR — verified 30d 77T +0.14, 23/24 losers never-armed)

## WINDOWS (PG fresh 04:30Z)
| window | n | WR | net |
|---|---|---|---|
| 24h | 11 | 27.3% | -0.52 |
| 7d | 89 | 44.9% | -1.88 |
| 30d | 491 | 52.7% | -4.02 |

- **Arm 7d:** armed 45T 82.2% +1.60 ‖ never 40T 7.5% −3.45 = entire bleed is never-armed chop entries
- **Exits 7d:** pm_trail 38T 92.1% +2.07 ‖ every stop family negative = TRAIL-OR-NOTHING
- **CHOP-BLEED canonical RAN:** 7d 86.0% dollar / 79.1% count < 92% gate = no escalation (healed from 93.1% 12-13)

## LOSING AUTOPSY (48h, recovery_replay adverse-first, selfcheck PASS)
- n=13 = 4 never-adverse / 7 recovered / **2 NEVER** (GOAT #17461 ceiling-leak wrong-side; BTC #17462 overbought → corrected to winning SHORT) → **WRONG-SIDE REFUTED 156th** (#61 p=0.116, #84 t=-0.04)
- 24h: 5/7 losers never-armed chop; 2 extreme-RSI (27.8/75.8/100); winners 3/3 mid-band trail-armed — n<20, observation only

## SHADOW (contrarian join re-ran 04:30Z mandate ✓)
- flip 49.6% n=6143 = blanket DO-NOT; pump-chain- p=1.28e-06 per-signal only
- shadow_trader 04:31Z: pm_trail +39,489 vs hard_max −53,518 (0%) = trail-or-nothing; all gates avg-negative
- 3/6 usable (contrarian, shadow_trader, floor-join-file); wyckoff/rr/win_capture producers still missing

## QUEUE
- **12-19:** win-side-capture + capture-leaderboard + bbsqueeze-reband + long-maker-walk + atrtrend-plus-early (5 due)
- **12-20:** r2v2/rider-high-vol/atrws/monitor-r2v2
- **12-21:** hotset-pin + **FORMAL WEEKLY AMPLIFY** + flip-KPI + why-not
- **12-22:** kill-vacuum + confirmation-deferral + trigger-sweep + ns1
- **12-23:** jup NORMAL LONG re-measure
- **12-24:** **long-bias-above-enforce-first-read (NEW)** + aitrader-extreme-short + maker-short-pilot + rider-clonehunt + orphan-closes
- **12-25:** GOAT-class ceiling-leak re-read (escalate iff cohort n≥20 AND net<0; now n=17 +0.51)
- **STANDING:** slippage BUILD · session_brain topic-index repair (3/7 zero-hit) · win_capture producer · arm-rate health input · pump-chain+ T-ack (26th run)

## CEO OWED
1. pump-chain+ T-ack (two-key, 26th run)
2. hotset-pin trial-enable-or-close (26d, 9th ext)
3. manual_sl_hit 14d bleed = 100% ai-trader (CEO domain)
