# CURRENT — brain_auditor run #380 (2026-12-13 12:55 UTC)

## READINESS
- **1 open — BTC #17403 jup_yolo LONG** entry 47728, never armed, 1.2h, SL 47370 / TP 48445. Fights the 1m tape (below continuum EMA300 395min at 12:16Z). **HOLD with registered exit clock** — checkpoint `btc-17403-ema300-1400` due 14:00Z (exit if 1m stays below EMA300; retract on a 15-30m reclaim).
- session lock **ABSENT** · auditor_verify **all OK** · CEO_PROTECTED intact (WINNER_CELL_SIZE_MULT 1.0, PM_TRAIL_ACTIVATE_PCT 0.004, PREARM_LOCK_ENFORCE False) · size-reduce **0.25x** · registry **1 pending** (new this run) · 0 new Tracebacks · signal-compactor timer exits 0 every minute since the edit

## WINDOWS (PG fresh 12:40Z — gross / fees / **net**)
| window | n | WR | gross | fees | **net** |
|---|---|---|---|---|---|
| 24h | 10 | 40.0% | −0.27 | 0.12 | **−0.39** |
| 7d | 88 | 39.8% | −3.01 | 0.98 | **−3.99** |
| 14d | 236 | 54.2% | −1.03 | 2.57 | **−3.60** |
| 30d | 503 | 53.7% | −0.68 | 6.21 | **−6.89** |

- **ARM 7d: armed 37T 89.2% +2.66 vs never 51T 3.9% −5.67** (arm rate 42.0%) — arm-gap owns the book
- **chop-bleed 7d = 98.8% dollar (−5.78/−5.85) / 96.0% count (48/50) — 4th consecutive ≥92%** (#377 92.0 → #378 93.1 → #379 98.3 → #380 98.8)
- 7d direction mix LONG 78T −3.03 : SHORT 10T +0.02 = 7.8:1

## RUN #380 HEADLINE — PREARM-20M ESCALATION WITHDRAWN (cohort was hindsight-selected)
1. **Bar (ii) FAILS on the rule's own decidable cohort.** #369/#371/#377 measured the **never-armed** population (n=50-53, delta **+4.25**, "all 6 bars clear → ESCALATE CEO GO") — identifiable only after the trade ends. The registered rule decides at **open+20m from peak-within-20m**, which selects a different cohort (n=90) that includes slow-starters who arm later and win.
   - Decidable T20 14d: **n=90 actual −1.88 cf −2.38 delta −0.50**, halves −1.35/+0.86 NOT same-sign
   - **T-sweep: 10m −1.05 / 15m −1.01 / 20m −0.50 / 30m −1.42 / 45m −1.60 / 60m −1.76 = negative at EVERY T**
   - Decidable 30d: n=192 delta **−2.74**, both halves negative
   - Hindsight T20: n=63 delta **+6.83** (the packet's number)
   - Decomposition: A(never-armed)=63 vs B(peak20<0.40)=90; **B\A = 43 slow-starters actual +4.17** → save 6.83 − forfeit 7.33 = **−0.50**
   - Units VERIFIED 12/12 · reproducible (2 code paths, 14d+30d, full T-sweep) · **NO PRIOR ART FOUND**
2. **1 CONFIG CHANGE — rider HIGH-vol SHADOW SHIPPED (log-only, zero deny):** `RIDER_HIGH_VOL_SHADOW=True` + `[RIDER-HIGH-SHADOW]` branch in signal_compactor. 30d rider|HIGH n=27 25tok 44.4% **NET −1.21** vs other-regime **+1.06** (flips rider overall −0.15 → +1.06); 4/4 neg weeks; Fisher p=0.0145; fk 21.1% + ~64-cell scan → **shadow first**. Self-check 4/4 PASS.
3. **Watchdog rec #3 (direction gating on LONG emitters) REFUTED-WITH-DATA in that form** — LONG in token-4h SHORT_BIAS = 14d 4T all-winners +0.40 / 30d 13T +1.03. The real losing cell is LONG in LONG_BIAS (already shadowed, due 12-17). Direction mix stays CEO-owned (`long-mix-recheck` 12-15).
4. **DUE TODAY SERVED:** `be-arm-peak-structural-read` n=14 <20 → MONITOR-ONLY, next read 12-19.

## LOSING AUTOPSY
- 48h recovery_replay adverse-first, selfcheck PASS rc=0: n=9 = 2 never-adverse / 4 recovered / 3 NEVER (NEO, ME, GOAT — all rider never-armed chop) → **WRONG-SIDE REFUTED 172nd consecutive** (#61 p=0.116, #84 t=−0.04)
- 24h 5 losers = **ALL LONG, ALL never-armed, meta_rsi 45.5-59.5**, exits atr_sl 3 / hard_sl 1 / hard_max_loss 1

## KILL SCREEN
- 14d sub-50 n≥15 net<0: **only pump-chain+ 44T 36.4% −0.83** (killed 12-08, **T-ack 17th run**)
- 30d adds **r2v2-long3 19T 31.6% −1.19 — n=19, 1 short of bar**, held for 12-20 WHOLE-SIGNAL KILL eval

## SHADOW (3/6, both joins re-ran 12:32:17Z unconditionally)
- **contrarian:** overall flip **48.0% n=5443** = blanket DO-NOT · rider chi2 p=6e-56 token-level
- **floor:** floor_only 49.3% n=3736 vs always_admit 49.8% n=977 = **edge ZERO**, 30d same-sign FAIL → READY-VERDICT (CEO owes)
- **shadow_trader:** pm_trail +36,597 (100%) vs hard_max −49,715 (0%) = TRAIL-OR-NOTHING; all gates avg-neg = earning keep
- oscillator ARCHIVED / wyckoff RETIRED / rr ORPHANED

## LAST-RUN VERIFY (#379) — ALL PASS
monitor-r2v2 open 12-20 (mid-flight #380 appended) ✓ · rider preread-378 open ✓ · joins re-ran ✓ · recovery rc=0 ✓ · window guard LIVE ✓ · constants EMPTY before this run's edit ✓ · size 0.25x ✓ · 0 new Tracebacks ✓ · W #17402 resolved correct ✓

## QUEUE
- **12-14 FORMAL WEEKLY:** prearm-20m = **CORRECTION, NOT escalation** + rider-clonehunt preread (bar (i) FAIL expected) + hotset-pin + arm-addon + pg-netted reconcile + why-not + flip-KPI
- **12-15:** long-mix-recheck (CEO) + feevictim + maker pilot
- **12-17:** long-bias-above FIRST READ · **12-19:** be-arm-peak next read
- **12-20:** r2v2 WHOLE-SIGNAL KILL eval + **rider-high-vol enforce read**
- **12-24:** warrior monitor — **RE-BASE the 14d n≥20 bar (structurally unreachable at 0.43 T/day)**
- **STANDING:** pump-chain+ T-ack (17th) · floor_admit verdict (edge zero) · static boost INERT · slippage BUILD #1 · session_brain topic-index repair (18th) · win_capture join producer

## CEO OWED
prearm-20m **WITHDRAWN (see correction)** · pump-chain+ T-ack · floor_admit verdict (READY-FAIL) · static boost INERT · slippage BUILD #1 · session_brain repair
