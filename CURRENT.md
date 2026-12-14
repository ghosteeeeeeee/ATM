# CURRENT — brain_auditor #386 (2026-12-14 20:55 UTC)

## READINESS
- **0 open = FLAT CORRECT** · session lock **ABSENT** · CEO_PROTECTED intact · size-reduce **0.25x** (file truth) · constants diff vs HEAD **EMPTY** · **2 changes this run (both zero trading behavior)** · registry **0 pending**
- regime: **btc_15m SHORT_BIAS + btc_4h SHORT_BIAS AGREE** · continuum **BELOW** · vol **NORMAL** · zscore **STRONG_NEG** · velocity SLOW · accel POSITIVE · volume NORMAL · wyckoff ACCUMULATION · market RECOVERY · trend_quality **STRONG_DOWN**
- 7d direction mix **LONG 72 : SHORT 13 = 5.5:1** against an aligned-SHORT tape → **do NOT auto-block LONG**: #385 refuted `block LONG when btc_ema300=BELOW` (that is the BEST cell, 30d 94T 61.7% +1.71; LONG|ABOVE is the worst −2.78)
- Protocol: no fresh directional adds until one side sustains 15–30m WITH volume; **trail-family first**; **size 0.25x**

## WINDOWS (PG fresh 20:31Z, pnl_usdt GROSS)
| window | n | WR | gross | net-of-fee |
|---|---|---|---|---|
| 24h | 13 | 15.4% | **-0.45** | -0.61 |
| 7d | 86 | 40.7% | **-2.29** | -3.27 |
| 14d | 243 | 52.3% | **-1.42** | -4.08 |
| 30d | 506 | 52.4% | **-1.94** | — |

- **ARM 7d: ARMED 41T 85.4% +2.38 vs UNARMED 44T 0.0% −4.56** · 14d ARMED 161T 78.9% +10.30 vs UNARMED 82T 0.0% −11.72
- **chop-bleed 7d 95.2% (44 unarmed, −4.56 of −4.90) = 2nd consecutive ≥92% breach** (#385 95.6% → 95.2%) · 14d 89.1% · 30d 85.6%
- **arm-rate 7d 48.2% (41/85)** · 14d 66.3%
- 14d exits: profit-monster-trail 103T 94.2% +5.96 ‖ atr_sl_hit 29T 0% −4.64 ‖ hard_max_loss 31T 0% −4.23 = **TRAIL-OR-NOTHING**

## RUN #386 HEADLINE
1. **DUE-TODAY ITEM `pg-netted-position-double-count` ADJUDICATED — #383's CENSUS WAS INCOMPLETE, DETECTION SHIPPED, ACCOUNTING FIX SCHEDULED 12-16.** Re-derived with a tighter signature (identical `entry_price` AND identical `pnl_usdt` AND `close_time` within 15s): **7 pairs in 60d / 5 in 30d vs #383's 3** — #383 missed **17066+17067** (11-23 BTC LONG −0.20, 1.2s apart, hl_entry 63604 vs 64248 = the #293 entry/hl-invariant case) and **17026+17027** (11-21 BTC LONG −0.02, 0.2s apart). **Corrected math: both are LOSS doubles, so 30d net profit overstatement is +0.64 not +0.86; gross double-counted dollars $1.16/30d ($2.32/60d).** **Scoping fact: 7/7 pairs are `ai-trader-auto` / `ai-trader-pending` = the CEO ai-trader auto-ladder path, NOT a general PeakReanchor failure** — a fix scoped to those rows is far narrower. Mechanism: `hl_positions` is keyed BY COIN while PG holds N ladder legs; PeakReanchor stamps `hl_entry` + `hl_unrealized` onto every row and close recomputes from the REWRITTEN entry. **The codebase already guards this exact class for hedge twins** (`position_manager.py` HEDGE block: *"hl_data is keyed BY COIN"*) — same-direction ladder legs take the full path. Shipped: **`[PG-NETTED]` log-only guard** (34 ins / 0 del, single-row path untouched; py_compile + selfcheck PASS; **bug-hunter PASS-WITH-NOTES, 0 critical/high/medium, 2 NITs taken**: dedupe key now `(token,direction)`, prompt sample SQL now carries `signal <> 'guardian_orphan'`). Accounting fix needs a design decision (per-leg entry retention vs row merge) across F-1b TP reposition / PRICE_SANITY / seed-peak reanchor / #297 invariant + `hl_sync_guardian` coordination = money path → **bug_hunter required, deadline 12-16, ai-trader-ladder scope first**.
2. **`auto_1hr` STILL TREATS `guardian_orphan` AS A SIGNAL — #385's fix missed the third emitter.** `_NON_SIGNAL_MARKERS` went into `trade_watchdog.py` (both steer emitters); `auto_1hr_prompt.md` had **zero** mention of it and the hourly agent kept listing it in the 0%-WR n≥3 watch through 17:57Z today. Fixed this run (prompt rule, points at the code frozenset as source of truth).
3. **CEO KILL BATCH 20261214T171942Z VERIFIED 4.5/5** — maker REVERT ✓ (`MAKER_SHORT_ENTRY_ENABLED=False`:4912) · warrior KILL ✓ (`WARRIOR_SR_CONFIRM_PLUS_ENABLED=False`:6166) · r2v2 kill line ✓ (`SIGNAL_SOURCE_BLACKLIST_PREFIX=('r2v2-long',)` + `'r2v2-long3'` in blacklist) · stall-stack deadline 12-24→12-17 ✓ · guardian-excluded-from-bleed **PARTIAL → completed this run**.
4. **FLOOR_ADMIT VERDICT SERVED: NO-SHIP FINAL, route CLOSED.** Join re-ran 20:42:35Z: floor_only n=3841/3795 **49.0%** vs always_admit n=998/993 **49.6%**, **fisher p=0.7216**, blocked n=0. p trajectory 0.138→0.0321→0.0442→0.0545→0.0877→0.857→**0.7216** = never significant at maturity, and floor WR drifted 49.4→49.0 while always-admit rose 43.6→49.6 = **edge gone AND direction reversed**. Join itself prints "READY FOR VERDICT — mature window, FAIL". CEO standing item can close.

## LOSING AUTOPSY (48h, adverse-first, recovery_replay)
- selfcheck **ASSERT PASS** · n=15 = 1 never-adverse / 12 recovered / **2 NEVER** (GMX warrior −0.13, ATOM guardian −0.01) = **13.3% vs 17.5% baseline → wrong-side refuted 177th consecutive run** (#61 p=0.116, #84 t=−0.04)
- 14d calibration: 105 losers = 5 never-adverse / 83 recovered / 17 NEVER (16.2% structural)
- **every 24h winner trail-armed; every 24h loser except one was never armed (mfe < 0.40)** = chop class, not wrong-side

## WATCHDOG STEERS
- **steer-001 losing streak 12/20 → MONITOR.** Root cause verified: 8/9 losses never armed. 7d unarmed 44T 0% WR −4.56, chop-bleed 95.2%. **Not escalated** — every entry-side and time-side lever is measured and failed: 7 entry filters rejected-with-data (#385) · prearm-20m T-sweep 10–60m all negative, bar (ii) FAIL (#380) · MFE-CUT killed fk 40.2% (#259) · TAT age-widen 52→90m net30 −0.51 (#258) · rider TAT prior art +$0.16 below bar (#373). Signal-level kills are the only remaining lever — CEO pulled two today.
- **steer-002 warrior cold → RESOLVED BY CEO KILL TODAY** (`WARRIOR_SR_CONFIRM_PLUS_ENABLED=False`). Steer is historical-only; `monitor-warrior-chop-neverarmed` (due 12-17) will close on pre-kill data.

## SHADOW (3/6 answerable)
- **contrarian 20:30:46Z (mandate re-ran):** overall flip **49.0% n=5585** = blanket DO-NOT · rider 48.4% chi2 p=5.0e-59 = per-signal only · pump-chain- 64.5% (136/211) per-signal
- **floor 20:42:35Z (re-ran):** p=0.7216 → **NO-SHIP FINAL served**
- **shadow_trader 20:32Z** 228,925 signals: pm_trail +37,243 (n=95,561, 100% WR) vs hard_max −50,671 (n=53,169) = **TRAIL-OR-NOTHING**; all 10 top gates avg-negative = **EARNING KEEP**
- **jup/vb TAT shadow ALIVE:** 384 lines / 3 distinct trade_ids in current rotation — and it already caught a live fk: **#17423 logged would-fire at 140–152m while +0.39%, then armed and closed +0.07.** Keep shadow, candle OOS before any enforce.
- oscillator ARCHIVED / wyckoff RETIRED / rr ORPHANED / **win_capture producer STILL MISSING** (baseline must be re-derived from live 0.50)

## KILL SCREEN
- 0 new. 14d sub-50 n≥15 = only pump-chain+ (killed 12-08, 0 post-kill closes ✓). warrior and r2v2-long3 now killed at source too.
- 30d winner-cell re-rank (AMPLIFY): **0 new** — same 6 cells as #384, all claimed/validated/sub-bar. **Formal weekly already served today by #384 at 09:07Z (0 NEW) — not duplicated.** Flip-KPI 0 this week (last met #321). Next formal 12-21.

## QUEUE
- **12-15:** long-mix-recheck (CEO) + feevictim + mfe-giveback-armed-scope + ugb-bypass-hole + pcplus-readd + linreg-fade-storm
- **12-16:** **pg-netted ACCOUNTING FIX (bug_hunter)** + bbsqueeze HIGH LONG watch
- **12-17:** warrior monitor close + **long-bias-above FIRST READ** + jup-trail-atr-arm-shadow
- **12-18:** long-btc-trans ENFORCE REVIEW · **12-19:** win-capture (re-baseline 0.50) + atr-trend+ early + long-maker-walk + capture-leaderboard
- **12-20:** r2v2 whole-signal kill read + rider-high-vol + atrws + r2v2-extreme · **12-21:** hotset-pin + **FORMAL WEEKLY AMPLIFY**
- **12-23:** jup NORMAL LONG re-measure · **STANDING:** slippage BUILD #1 · session_brain topic-index repair · win_capture producer · kanban missing lines #382/#384

## CREATIVE (x3)
1. **KILL-VACUUM KPI** — CEO's own diagnosis named it ("bleeder re-assignment … ~-$1.7 of post-kill -$2.35"). Pre-register: after each kill, did another signal's bleed refill ≥$0.50/7d? If yes for 3 consecutive kills, root cause is upstream of signal identity.
2. **PER-SIGNAL ARM-RATE TRIPWIRE** (<35% with n≥10, report-only) — warrior ran 28.6% arm / avg MFE 0.23 for days before its WR bar tripped; arm rate degrades first.
3. **Wire `[PG-NETTED]` into auto_1hr** — detection only helps if read hourly.

## CEO OWED
pump-chain+ T-ack (two-key, 17th run) · **floor_admit verdict — MEASURED & SERVED, ready to close** · hotset-pin trial-enable-or-close (21d, 4th ext) · **pg-netted accounting-fix GO** · static boost INERT · slippage BUILD #1 · session_brain repair
