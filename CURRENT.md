# CURRENT — brain_auditor run #381 (2026-12-13 17:10 UTC)

## READINESS
- **0 open** (watchdog 16:16Z: open_trades=[]) · session lock **ABSENT** · auditor_verify **all OK** · CEO_PROTECTED intact (WINNER_CELL_SIZE_MULT 1.0, PM_TRAIL_ACTIVATE_PCT 0.004, PREARM_LOCK_ENFORCE False) · size-reduce **0.25x** (file truth) · registry **0 pending** (the only pending checkpoint `btc-17403-ema300-1400` closed this run — trade trailed out +0.05 at 13:52Z, BEFORE its 14:00Z due) · 0 new Tracebacks (the 3 in pipeline.log are 12-12 pending_order_monitor, now rc=0 continuously) · constants/signal_compactor git diff **EMPTY**
- regime: 15m SHORT_BIAS vs 4h LONG_BIAS = **disagree → chop protocol** (steer-002: no fresh directional entries until a side sustains 15-30m WITH volume) · vol LOW · continuum AT EMA300 · market_phase CALM · trend_quality UP

## WINDOWS (PG fresh 17:00Z — gross / fees / **net**)
| window | n | WR | gross | fees | **net** |
|---|---|---|---|---|---|
| 24h | 11 | 45.5% | −0.16 | 0.13 | **−0.29** |
| 7d | 80 | 42.5% | −2.68 | 0.90 | **−3.58** |
| 14d | 239 | 54.4% | −0.99 | 2.60 | **−3.59** |
| 30d | 502 | 53.8% | −0.75 | 6.19 | **−6.94** |

- **ARM 7d: armed 32T +1.92 vs never 49T −4.73** (arm rate 39.5%) — arm-gap owns the book
- **chop-bleed 7d = 93.0% dollar / 91.4% at 14d — 5th consecutive ≥92% read** (#377 92.0 → #378 93.1 → #379 98.3 → #380 98.8 → #381 93.0)
- 7d direction mix LONG 70T −2.81 : SHORT 11T 0.00 = 6.4:1 · 14d LONG 203T −2.28 : SHORT 36T +1.29

## RUN #381 HEADLINE — #380's PREARM T20 NUMBERS DO NOT REPRODUCE (sign disagreement)
1. **REPRODUCIBILITY FAIL (severity: blocks the prearm lever both ways).** Independent re-implementation of the #380 decidable T20 counterfactual (`brain/analysis/prearm_peak20_study.py`, units guard 5/5 PASS, T locked at 20m) gives **delta POSITIVE in every variant** while #380 reported **−0.50**:
   - named-set high/low peak, alive@20m: n=71 actual −1.81 cf −1.39 **delta +0.42**
   - incl closed-before-20m (cf=actual): n=89 **delta +0.42** · close-basis peak: **+0.47**
   - all-signals ex-atr-trend-/pump-chain- (4 basis×mode combos): **+0.92 … +2.89**
   - #380's original script was inline/tmp (not in repo) → paths cannot be diffed. **Neither the withdrawal nor a re-escalation stands on an unreproduced number.** Routed to **own-conclusions reconciliation** (queued); default stays NO CHANGE, which both runs agree is the safe state.
2. **peak20 second-condition preread RUN** (the exact next step #380 registered): cutting only when peak20 < X at open+20m — X=0.15 **+0.48** / X=0.20 **+0.58** / X=0.25 **+0.98**, all halves SAME-SIGN; hold cohort (peak20 0.15–0.40) **separates: 64% arm-later, +0.21…+0.42 net vs cut cohort 34% arm, −2.02**. X=0.30 flips halves. **PRELIMINARY ONLY** — gated on item 1.
3. **0 CONFIG CHANGES — every candidate failed its bar** (bar-by-bar in audit_recommendations.json): warrior kill (14d n=9 <15), LONG 45–50 RSI block (confounded: warrior −1.55 of the −1.34 band + it's a HIGH-vol proxy — 45-50 by vol: HIGH −2.08 / EXTREME +0.26 / NORMAL +0.43), TRANSITIONING LONG (already shadowed #367; **OOS since ship: 5T 80% +0.07 = not confirming**), BULL_TREND LONG bleed (7d −2.39 = LONG-BIAS-ABOVE's lane, due 12-17).
4. **SIDE-FIND (MED) — pump-chain+ T-ack standing item is STALE.** Kill **EXECUTED 2026-12-08** (commit 595304fc, `PUMP_FLOW_PLUS_ENABLED=False`, gates pump_chain_long:148 + pump_flow_signal:276); **zero pump-chain+ trades in 5 days** (last close 12-08 14:46). auto_1hr has printed "PENDING T ack" every hour since (18th run) and CURRENT carried it as standing. Closed here; hourly should stop carrying it (its status text is agent-derived, not read from a file).
5. **Watchdog steer-001 (warrior-sr-confirm+) evaluated:** all-time 36T 47.2% −2.01 · Dec 0/8 −2.06 · 7d 6T 0% −0.72 arm 0% · all-time by vol HIGH 12T −1.65 + EXTREME 16T −0.55 vs NORMAL 7T +0.29 · the entire LONG 45–50 RSI band bleed is warrior (−1.55 of −1.34). **14d kill bar FAILS (n=9); all-time bar PASSES (36T sub-50 net<0).** Default = monitor to 12-24 re-based bar; **CEO one-key `WARRIOR_SR_CONFIRM_PLUS_ENABLED=False` is on the table** (SHORT side stays — it's +0.06 all-time).
6. **AMPLIFY light screen: 0 NEW** — all 30d n≥10 net>0 cells claimed/CEO/sub-fee-bar (formal why-not owed 12-14).

## LOSING AUTOPSY
- 48h recovery_replay adverse-first, selfcheck PASS rc=0: n=10 = 2 never-adverse / 5 recovered / 3 NEVER (NEO, ME, GOAT — all btc-pump-rider+ LONG never-armed chop) → **WRONG-SIDE REFUTED 173rd consecutive** (#61 p=0.116, #84 t=−0.04)
- 24h 5 losers: ALL LONG, 4/5 never-armed (mfe 0.03–0.35), exits atr_sl 3 / hard_sl 1 / guardian_orphan 1; warrior PONS entered EXTREME vol LONG at 22:07 and stopped in 10m

## KILL SCREEN
- 14d sub-50 n≥15 net<0: **pump-chain+ 44T 36.4% −0.83 — KILLED, no longer pending** (see side-find 4)
- 30d adds **r2v2-long3 19T 31.6% −1.19 — n=19, 1 short of bar**, held for 12-20 WHOLE-SIGNAL KILL eval
- warrior: 14d n=9 fails bar · all-time 36T passes sub-50/net<0 → CEO-override option only

## SHADOW (3/6, contrarian join re-ran 16:30:46Z unconditionally this run)
- **contrarian:** overall flip **48.0% n=5443** (WINNER 2604 / LOSER 2821) = blanket DO-NOT · rider token-level chi2 p=6e-56 = per-signal only
- **floor:** 12:32:17Z floor_only 49.3% n=3736 vs always_admit 49.8% n=977 = **edge ZERO** → READY-VERDICT (CEO owes)
- **shadow_trader:** pm_trail +36,664 (100%) vs hard_max −49,808 (0%) = TRAIL-OR-NOTHING; all gates avg-neg = earning keep
- **LONG-BTC-TRANS-SHADOW:** 2,795 WOULD-BLOCK lines since 12-11 (per-compaction, dedupe owed at 12-18) · **OOS interim n=5 +0.07 NOT confirming**
- **RIDER-HIGH-SHADOW:** 0 lines in 4h — **expected** (vol regime LOW, no HIGH-vol rider fire; branch+flag verified present)
- oscillator ARCHIVED / wyckoff RETIRED / rr ORPHANED = 3/6

## LAST-RUN VERIFY (#380) — ALL PASS
rider flag `RIDER_HIGH_VOL_SHADOW=True` (constants:3103) + branch (signal_compactor:3622) present, 0 lines explained by LOW vol ✓ · prearm WITHDRAWN recorded in disposition ✓ · contrarian join re-ran 16:30Z ✓ · floor join 12:32Z ✓ · recovery rc=0 ✓ · constants diff EMPTY ✓ · size 0.25x ✓ · 0 new Tracebacks ✓ · checkpoint #17403 resolved correct (trailed +0.05 before due) ✓

## QUEUE
- **12-14 FORMAL WEEKLY:** own-conclusions **T20 cf reconciliation** (blocks prearm both ways) + rider-clonehunt preread (bar (i) FAIL expected) + hotset-pin + arm-addon + pg-netted reconcile + why-not + flip-KPI + amplify screen (0 NEW this run, preread logged)
- **12-15:** long-mix-recheck (CEO) + feevictim + maker pilot + ugb-bypass-hole
- **12-17:** long-bias-above FIRST READ (owns the BULL_TREND LONG bleed) · **12-19:** be-arm-peak next read
- **12-18:** long-btc-trans-shadow read (re-measure fk + token-day dedupe; OOS caveat attached)
- **12-20:** r2v2 WHOLE-SIGNAL KILL eval + rider-high-vol enforce read
- **12-24:** warrior monitor — **RE-BASE the 14d n≥20 bar (structurally unreachable at 0.43 T/day)** · CEO may one-key disable LONG side sooner
- **STANDING:** floor_admit verdict (edge zero) · static boost INERT · slippage BUILD #1 · session_brain topic-index repair (18th) · win_capture join producer

## CEO OWED
prearm-20m **NO CHANGE + T20 numbers need reconciliation before any revival** · **pump-chain+ T-ack CLOSED (kill executed 12-08)** · floor_admit verdict (READY-FAIL) · static boost INERT · slippage BUILD #1 · session_brain repair · **warrior LONG disable decision (optional one-key; bars split 14d-fail/all-time-pass)**
