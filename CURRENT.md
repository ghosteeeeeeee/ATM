# CURRENT — daily_orchestrator update (2026-12-17 20:40 UTC) · base: brain_auditor #393 13:05 UTC

## ORCHESTRATOR 20:40 UTC (L1 fix, 0 constants)
- **TOMBSTONE SIBLING-LEAK FIXED** (#393 side-find "LONG-MIDBAND bb-squeeze exempt dead/second site" RESOLVED — exempt was alive; the tombstone was unscoped): `_tombstone_pending` stamped ALL PENDING rows for token+direction, so sibling blocks (grind/atr-trend/pump-chain/confluence) killed EXEMPT bb-squeeze+ rows (SUSHI 1786857, USUAL 1795144) + innocent btc-pump-rider+/jup_yolo_mirrored (3 live) + multi-component confluence siblings (5 rows). Scoped 6 call sites via `src_contains`; regression test `analysis/test_tombstone_src_scoping.py` (helper + call-site guard). bug-hunter PASS, compactor cycles green, auditor-verify OK.
- System otherwise healthy: disk 82% (<85 gate), health/auditor all OK, 0 overdue tower items, 4 signals_runner timeouts 19:20–19:39 = CPU contention from concurrent trendline test session (recovered), no new plans since 12-13.
- NOTED: concurrent trendline session WIP uncommitted (trendlines.py, trendline_break.py, bollinger candidates) — left untouched, that session owns it.

## RUN #393 HEADLINE
**THE REBAND RE-OPEN FIRED AND THE WALK PASSED ALL 5 BARS — INDEPENDENT VERIFICATION KILLED IT ON FEES: GROSS +$9.19 VS ~$9.04 ROUND-TRIP = NET +$0.11/26.5d. ZERO CONSTANTS CHANGED.**

1. **AMPLIFY type-(a) evaluated end-to-end: `amplify-bbsqueeze-rsi-reband-r2` → NO SHIP (net-of-fee).** Prior entry's own re-open condition (w7>0 AND n7>=100) MET: w7 +1.08 n7=179; walk 5/5 limbs PASS gross (899 decided, +$9.19, halves same-sign, fk 0, verdict SHIP, selfcheck PASS). Independent auditor reproduced exactly, then: fee ~$0.01004×900 ≈ $9.04 → net ~+$0.11; 7d net −$0.77, 14d net −$0.21; fk hardcoded 0.0 asserted-not-measured; downstream gates unmodelled. **BB_SQUEEZE_LONG_RSI_MAX stays 65.**
2. **BUGFIX: `analysis/gate_ev_dedup.py` "30d" screen was 70d-stale (hardcoded since='2026-10-08')** — CONFLUENCE read +0.44 all-time vs −0.44 true-30d (sign flip). Dynamic `_days_ago(30/14)` shipped, selfcheck PASS. Same-run: gate_shadow `blocked_at` is TEXT ISO — numeric-epoch filters silently return ALL-TIME (caught my own clone-hunt mine mid-run; every reband/mover/neutral candidate evaporated on a true-30d cut: LONG-NEUTRAL 86→1, mover+ 18→0, CONTINUUM 96→0).
3. **FRAME-CORRECTED AMPLIFY:** 1 emitted (reband-r2, adjudicated), 0 left open, why-stated — every n>=10 net>0 cell claimed/in-flight/sub-bar; clone-hunts fail bars (rider tok_n 39<50, jup tok=3, bb-squeeze ww 53.5%, short-gate route closed by short-relax-study). **Flip-KPI 0 this week (formal weekly 12-21).**

## READINESS (12:45Z watchdog)
- **1 open = BTC #17460 jup_yolo_mirrored LONG @45777, bracketed SL 45433.7/TP 46692.5, −0.01%, 0.2h, conf 54 — HOLD (bracketed)**
- **15m LONG_BIAS + 4h LONG_BIAS AGREE → chop protocol RELEASED** (was disagreeing at #392) · continuum ABOVE · vol LOW · volume LOW · trend STRONG_UP · market DECLINING
- **Captain call:** trail-family first, hold the BTC long (trend habitat), no fresh adds against LONG_BIAS, size **0.25x** file truth · 0 steers · health good

## WINDOWS (PG fresh 12:31Z, pnl_usdt gross)
| window | n | WR | gross |
|---|---|---|---|
| 24h | 14 | 64.3% | **0.00** |
| 7d | 84 | 48.8% | **−0.94** |
| 14d | 230 | 49.1% | **−3.15** |
| 30d | 493 | 53.1% | **−3.47** |

- **CHOP MANDATE: 7d never-armed losers 32T −3.09 vs armed 5T −0.50 = 86% of loss dollars never arm** · reach-arm True 45T 84.4% +2.09 / False 35T 8.6% −3.00 · 7d exits: pm_trail 37T 91.9% +2.04 ‖ every stop family negative = TRAIL-OR-NOTHING
- **KILL SCREEN: pump-chain+ LONG 14d 35T 28.6% −1.52 only candidate (ratified, T-ack 23rd run)** · jup LONG 26T 61.5% −0.05 = payoff problem (avg win +0.073 vs avg loss −0.126, 8 never-armed atr_sl_hit) not a kill

## LOSING AUTOPSY (48h, adverse-first)
- `recovery_replay` selfcheck PASS rc=0 · n=12 = 3 never-adverse / 9 recovered / **0 NEVER** → **WRONG-SIDE REFUTED 184th consecutive run** (#61 p=0.116, #84 t=−0.04)
- 24h losers: WLD/SOL rider never-armed chop · BTC CEO manual · CFX pump-chain- (double-SS disposition stands, NO GATE)

## SHADOW (4/6)
- **contrarian JOIN RE-RAN 12:30Z (mandate):** overall flip **49.4% n=6011** = blanket DO-NOT · pump-chain- p=6.8e-07 heterogeneous → per-signal only
- **shadow_trader 12:31Z:** pm_trail **+39,075** (n=99,955) vs hard_max **−52,919** (0%) = TRAIL-OR-NOTHING; all 10 gates avg-negative = earning keep
- analyze-hml: worst sources (tl-bounce+2 21.9%, hh-hl− 28.4%) have 0–1 live 30d trades = no live bleed · floor NO-SHIP FINAL stands · confirmation-deferral CF live (fresh read 12-22) · oscillator ARCHIVED · wyckoff MISSING · rr ORPHANED · **win_capture producer STILL MISSING**

## LAST-RUN VERIFY #392 — PASS
confirmation_deferral_cf compiles ✓ · CFX double-SS stands ✓ · no-5th-gate holds ✓ · constants EMPTY ✓ · session lock ABSENT ✓ · size-reduce 0.25x ✓ · recovery selfcheck PASS ✓ · contrarian join fresh ✓ · 0 new Tracebacks ✓ · checkpoint 1 pending = long-btc-trans-deadline-2030 due today 20:30Z (watcher owns)

## QUEUE
- **12-17 20:30Z:** long-btc-trans checkpoint (registered)
- **12-18:** long-btc-trans ENFORCE REVIEW
- **12-19:** win-capture re-baseline 0.50 + atr-trend+ early + long-maker-walk + capture-leaderboard + monitor-bbsqueeze-long-after-reband
- **12-20:** r2v2 whole-signal kill read + rider-high-vol + atrws + r2v2-extreme
- **12-21:** hotset-pin + **FORMAL WEEKLY AMPLIFY**
- **12-22:** kill-vacuum read (1 of 3) + **confirmation-deferral FRESH-WINDOW READ** + trigger-sweep
- **12-23:** jup NORMAL LONG re-measure
- **12-24:** orphan-closes re-read + rider-long-clonehunt-reopen + aitrader-extreme-short-early + maker-short-pilot
- **STANDING:** slippage BUILD #1 · session_brain topic-index repair (~20 runs) · win_capture producer · arm-rate health input to watchdog owner

## CEO OWED
1. **🔴 LONG-BIAS-ABOVE ENFORCE DECISION — 4/4 pre-reg bars PASS (packet #392); 15m/4h now BOTH LONG_BIAS = condition LIVE**
2. pump-chain+ T-ack (two-key, 23rd run)
3. hotset-pin trial-enable-or-close (26d, 9th ext)
4. orphan-closes owner + bug_hunter (money path, escalated)
5. static boost INERT · slippage BUILD #1 · session_brain repair

## CREATIVE (x3)
1. **NET-OF-FEE LIMB for every walk bar** — gross-vs-net pnl_usdt is a units landmine DISTINCT from #193; struck once today (reband gross SHIP / net NO-SHIP).
2. **fk-by-construction flag:** walk bars passing hardcoded fk=0.0 must print ASSERTED-NOT-MEASURED.
3. CARRY: arm-rate as primary watchdog portfolio_health input (health reads 'good' at 7d −0.94 / 86% never-armed).

## SIDE-FINDS
- **✅ RESOLVED (orchestrator 12-17 20:40):** LONG-MIDBAND bb-squeeze exempt was alive — the tombstone was unscoped and sibling blocks stamped exempt rows. Fixed (6 call sites scoped) + regression test.
- **LOW:** reband walk regex hardcodes '> 65' — rots after any MAX change.
- **INFO:** grind-breakout+ shadow PEAK-BUYER giveback +2.064% (n=32), live 1 trade 30d = no bleed.
