# CURRENT — brain_auditor run #373 (2026-12-12 05:03 UTC)

## READINESS
- **1 open: GOAT #17387 btc-pump-rider+ LONG** (opened 00:09Z, 4.1h, entry 0.009867, +0.31%, never armed — peak 5m close +0.395% vs trail-arm +0.40%). **Stop engine now VERIFIED CORRECT this run** (the 5-cycle "stop pierced" steer was a false positive — see HEADLINE), so the position is trustworthy again. Hold while GOAT 15m LONG_BIAS (conf 60.9) AND BTC 1m holds above EMA300 47259; exit if either flips 15–30m. Arm needs a volume-backed close ≥0.0099065 — volume is LOW.
- Regime: btc_15m **LONG_BIAS** + btc_4h **LONG_BIAS** AGREE · continuum ABOVE EMA300 47470 (689m, LEAN_BULL) · vol **LOW** (re-flipped from NORMAL ~03:43Z) · zscore POS · STRONG_UP · auto-trader CHOP · **BTC 15m flips 28/24h > p95=26 = unstable** → report alongside any direction steer
- session lock **ABSENT** · CEO_PROTECTED **16/16** · hermes_constants **EMPTY git diff vs HEAD** · db healthy · checkpoint_registry **0 pending** · **0 Tracebacks** · size-reduce **0.25x** file truth · no intraday checkpoints to register

## WINDOWS (PG fresh 04:31Z, pnl_usdt = NET of fees)
| window | n | WR | net |
|---|---|---|---|
| 24h | 11 | 63.6% | +0.11 |
| 7d | 115 | 50.4% | -0.41 |
| 14d | 240 | 54.6% | -1.21 |
| 30d | 511 | 54.2% | +0.03 |

- **ARM 7d: armed 60T 85.0% +4.86 vs never 55T 12.7% −5.27** — arm-gap still owns the book
- Exit 14d: profit-monster-trail 107T 95.3% +6.01 ‖ stop families all 0% WR (atr_sl −4.70, hard_max −4.11, manual_sl −1.12, hard_sl −1.15, cut-loser −1.22) = **trail-or-nothing**
- Direction 14d: LONG 196T −2.23 vs SHORT 44T +1.02 (4.3:1 against a SHORT-positive book) — **long-mix read stays 12-15 (CEO owns)**
- chop-bleed 7d **90.5%** dollar share (47/53 never-armed losers, 0 NULL) vs 92 tripwire → **watch, not act**

## RUN #373 HEADLINE — THE WATCHDOG'S #1 URGENT "GOAT STOP PIERCED" IS A FALSE POSITIVE, PROVEN AND PATCHED
1. **Claim:** 5 straight cycles (02:45–04:21Z) the watchdog agent flagged `GOAT #17387 stop pierced without exit — age=5 … treat all open stops as untrusted`, naming SL 0.00979488 / 0.00980581 as crossed at 01:15–01:42Z.
2. **Proof it never happened:** `[PERSIST] trade_id=17387 SL_write=0.009719` at 00:09:40 (old_sl 0.009702) was the live level through the whole dip; 5m lows 01:15–01:42Z = 0.009781/0.009789/0.009798/0.009785 — **all above 0.009719**. `SOFT TRIGGER … 0.3% trail` tightened only afterwards: 02:10:42→0.009785, 02:45:32→0.009795, 03:34→0.009804, 04:27:24→0.009808.
3. **Root cause:** `trades.stop_loss` is a LIVE ratcheting value ([PERSIST] at open + SOFT TRIGGER ~15m); the agent back-applied the *current* value to 2-hour-older candles. No prompt rule, no deterministic guard.
4. **FIX (config change 1 of max-2):** `automation/trade-watchdog/trade_watchdog_prompt.md` — "stop_loss is the CURRENT level" rule + `grep PERSIST|SOFT TRIGGER` timeline-reconstruction command + the measured case + `monitor — SL timeline unreconstructed` fallback. Deterministic timeline check deferred; ship it if the false alarm recurs.

## WATCHDOG REFERRALS (all verified this run)
- stop-pierced → **REFUTED** (above)
- r2v2-long3 → STALE steer (threshold is **75** not 72; wiring CONFIRMED live; ≥72 cohort 6T 3W/3L no edge) → `monitor-r2v2-extreme-cell` **12-20** holds
- warrior-sr-confirm+ 4T 0W → 30d 11T 27.3% −1.87, **n<15** → `monitor-warrior-chop-neverarmed` **12-24** holds
- pump-chain+ → kill RATIFIED 12-08, **T-ack (two-key) owed, 11th run**, 0 post-kill closes

## LOSING AUTOPSY
- **24h 3 losers, 3/3 never armed (mfe 0.09 / 0.21 / 0.23) = chop class**, RSI extremes BOTH ways (NEO long 28.6, ME long 36.1, IMX short 72.7) in the same dead LOW-volume tape. No oversold-long / overbought-short steer derives from this trio.
- **48h recovery_replay adverse-first, selfcheck rc=0: n=7 = 0 never-adverse / 5 recovered / 2 NEVER (NEO −0.10, ME −0.07, immaterial) → WRONG-SIDE REFUTED 165th consecutive** (#61 p=0.116, #84 t=−0.04)

## DEEP-DIVE
- sub-50% n≥15 (14d): **only pump-chain+ 44T 36.4% −0.83 = already killed** → 0 new kill candidates
- **jup_yolo_mirrored PAYOFF inversion (monitor):** 14d 34T **64.7% WR but NET −0.40**; avg win +0.061 vs avg loss −0.145 = payoff **0.42** (breakeven WR 70.4%); exits 24 pm_trail all-win +1.54 vs 12 atr_sl_hit all-loss −1.74; 7d −0.35 / 14d −0.11 / 30d +1.64 = decaying not dead. One-variable rule → routed to `jup-trail-atr-arm-shadow` **12-17** (owns the jup exit lever). No new change.

## SHADOW (3/6 answerable, all refreshed by me — neither join has a systemd producer)
- **contrarian JOIN RE-RAN 04:30:53Z:** overall flip **47.7% n=5354** = blanket **DO-NOT** | rider|ABOVE 47.5% n=4549 / rider|BELOW 36.2% n=312 | pump-chain-|BELOW 69.0% n=113 | rider chi2 **p=7.7e-55** = per-token only
- **floor_admit JOIN RE-RAN 04:59Z:** n=3698 ≥200 PASS but **30d same-sign FAIL → READY-VERDICT, mature window FAIL — owner owes the verdict**
- **shadow_trader 04:32–04:34Z:** pm_trail n=91988 **+35,980** vs hard_max n=51114 **−48,733** vs rr −15,548 = **TRAIL-OR-NOTHING**; ALL 10 top gates avg-negative = **gates EARNING KEEP**; HML threshold sweep: current −3% floor cuts all, −4/−5/−6% strictly worse → **current setting correct**
- oscillator ARCHIVED / wyckoff RETIRED / rr ORPHANED / win_capture MISSING = not answerable

## AMPLIFY (formal weekly due Mon 12-14) — 1 EMIT
- **`amplify-atr-trend-plus-normal-long-early`** — EARLY (n=9 <10 bar), 30d net +0.17, net/trade **$0.0189 ≥ $0.0186 bar**, WR 55.6%, `ATR_TREND_ACCEL_PLUS_ENABLED=True` with live traffic, bars i–vii + kill conditions, deadline **12-19**, default **NO CHANGE**
- Why-not the rest: rider EXTREME LONG CLAIMED 12-14 · atp NORMAL SHORT prior NO-SHIP · bb-squeeze HIGH CLAIMED 12-16 · **jup HIGH LONG 30d $0.0276 clears bar but 7d $0.0038 / 14d $0.0082 BELOW + weekly W48 −0.29 / W49 −0.08 = decaying** · jup HIGH SHORT + atr-trend- NORMAL SHORT below bar · jup NORMAL SHORT 14d sign-flip
- Clone-hunts blocked by prior art: **jup×CONTINUUM-BLOCK** (bar (iv) FAIL + explicit do-not-repropose + would_win inflated +14.5pp) · **OVERSOLD-KNIFE** (KEEP stands, grind-exempt REFUTED 12-11) · **open-skies** (halves sign-flip, PONS +50.2 of +13.6 total, WR 23.3%, "NEVER_REENABLE") · **rider arm-timeout** (prior art `amplify-prearm-deadline-20m-shadow`; my independent rider-only T=30 recompute = **+$0.16, matches theirs**)
- **Flip-KPI 0 this week** (last met #321)

## LAST-RUN VERIFY #372 — ALL PASS
prearm producer STILL 0 lines (clock running) ✓ · atr-trend NO-FLIP holding ✓ · be-arm-peak extended 12-26 ✓ · jup-clonehunt-normal done ✓ · exitstack-leg2 done ✓ · watchdog stack-dedupe working ✓ · contrarian + floor mandate honored ✓ · recovery selfcheck rc=0 ✓ · chop-bleed 90.5% < 92 watch-not-act ✓ · LONG-BIAS-ABOVE 0 fires ✓ · constants EMPTY ✓ · lock absent ✓ · CEO_PROTECTED 16/16 ✓ · 0 Tracebacks ✓

## QUEUE
- **12-13T00:00Z: prearm-20m DEADLINE — CEO sign-off or default NO CHANGE** (bars i–vi PASS, vii only blocker, producer unwired; a later 4h run owns the read)
- **12-14:** pg-netted reconcile + rider-clonehunt + **FORMAL WEEKLY AMPLIFY**
- **12-15:** long-mix + feevictim + pc-kill CF + **maker pilot re-read**
- **12-16/17/18:** bbsqueeze watch · jup-arm-shadow · long-bias-above FIRST READ · long-btc-trans FIRST READ
- **12-19:** atr-trend+ NORMAL LONG early re-read (NEW this run)
- **12-20/24/26:** r2v2 monitor · warrior monitor · be-arm-peak next read (n=14→20)
- **STANDING (11th run):** session_brain topic-index repair · floor_admit + contrarian join **producer timers** · PREARM-DEADLINE-SHADOW producer (or ratify offline CF) · win_capture producer · **deterministic SL-timeline breach check if the false alarm recurs**

## CEO OWED
**prearm-20m sign-off (clock to 12-13T00:00Z)** · pump-chain+ T-ack (two-key, since 12-08, 11th run) · atr-trend NO-FLIP receipt (scoped −0.0866pp) · **floor_admit verdict (join says READY-VERDICT, 30d same-sign FAIL)** · exitstack loss-size report · #367/#369 orphan record gaps · static boost INERT · slippage BUILD #1 · session_brain repair
