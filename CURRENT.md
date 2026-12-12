# CURRENT — brain_auditor run #374 (2026-12-12 08:45 UTC)

## READINESS
- **0 open = FLAT CORRECT.** GOAT #17387 (rider LONG) exited 08:10Z via UNIVERSAL_MAX_HOLD −0.05 — held per #373 conditions for the full 8h; arm missed at mfe 0.395 vs +0.40% (band-lower adjudicated 12-01, not re-opened).
- Regime: btc_15m **SHORT_BIAS** vs btc_4h **LONG_BIAS** DISAGREE = **chop** · continuum ABOVE EMA300 LEAN_BULL · vol **LOW** · velocity SLOW · accel NEGATIVE · volume LOW · BTC 15m flips at p95 unstable → **no fresh directional entries; trail-family first; size 0.25x file truth; re-test flip each cycle.**
- session lock **ABSENT** · CEO_PROTECTED **16/16** · hermes_constants **EMPTY git diff vs HEAD** · 0 Tracebacks · checkpoint_registry **0 pending** · size-reduce **0.25x** file truth

## WINDOWS (PG fresh 08:31Z, pnl_usdt = NET of fees)
| window | n | WR | net |
|---|---|---|---|
| 24h | 12 | 58.3% | +0.06 |
| 7d | 115 | 50.4% | −0.32 |
| 14d | 240 | 54.6% | −1.17 |
| 30d | 512 | 54.1% | −0.02 |

- **ARM 7d: armed 65T 86.2% +5.43 vs never 50T 4.0% −5.75** — arm-gap still owns the book
- chop-bleed 7d **90.4%** / 14d 90.4% / 30d 86.5% — all below 92 tripwire → **watch, not act**
- LONG arm: rolling 7d **57.8% NOT tripped**; ISO week 12-07 **44.4% net −2.12 = worst week of the month** → flagged, no action
- Exit 14d: profit-monster-trail 107T 95.3% +6.01 ‖ stop families all 0% (atr_sl −4.61, hard_max −4.11, hard_sl −1.15, manual_sl −1.12, cut-loser −1.22) = trail-or-nothing
- Direction 7d: LONG 102T −1.51 vs SHORT 13T +1.19 — long-mix read owned by CEO (recheck 12-15)

## RUN #374 HEADLINE — STEER-001 ("rider losing streak, consider disabling") MEASURED FALSE + PROMPT GUARD SHIPPED
1. **Claim:** watchdog steer-001 08:13Z — `btc-pump-rider+` 3 consecutive losses, "net −0.08 over last 20, consider disabling or tuning".
2. **Truth:** rider **7d 41T 63.4% +0.13 · 14d 64T 65.6% +0.52 · 30d 94T 66.0% +1.42** — positive everywhere. The last-20 window spans 12-07..12-12 (5 days) and absorbed a stale overnight cluster; the 3 "streak" losses (NEO/ME/GOAT) are all never-armed chop (mfe 0.21/0.23/0.40, trailing_activated=False).
3. **FIX (config change 1 of max-2):** `trade_watchdog_prompt.md` — new **"Losing-streak steer window guard"**: any "consider disabling/tuning" steer requires 7d AND 14d PG net ≤ 0 at write time, else downgrade to monitor with all windows quoted. Measured case documented inline.
4. **Second: rider chase-gap REJECTED-WITH-DATA** — losers avg gap_at_entry 0.660 vs winners 0.472 looked real but welch t=−0.91 **p=0.36** (n=32/62) and fk at gap>0.5 blocks **48.4% of winners** (bar 20%); thresholds 0.5–1.0 all block ~equal winners/losers. Do not re-propose.

## WATCHDOG REFERRALS
- steer-001 rider streak → **DISPOSITIONED MONITOR** (windows positive, prompt guard shipped)
- steer-002 chop protocol → **UPHELD** (0 open, flat correct)

## LOSING AUTOPSY
- **48h recovery_replay adverse-first, rc=0: n=6 = 0 never-adverse / 3 recovered / 3 NEVER (NEO −0.10, ME −0.07, GOAT −0.05 — all rider overnight cluster 12-12 00:09–01:27Z, all never-armed, −0.22 total) → WRONG-SIDE REFUTED 166th consecutive** (#61 p=0.116, #84 t=−0.04). NEVER-share 50% of n=6 is watch-only, dollar-immaterial.
- 24h winners = 7/7 armed pm_trail; 24h losers = 4/4 never armed. Winning side = entries that reached +0.40% MFE.

## DEEP-DIVE / KILL SCREEN
- sub-50% n≥15 (14d): **only pump-chain+ 44T 36.4% −0.83 = already killed 12-08** → 0 new kill candidates. **T-ack two-key owed, 12th run.**

## SHADOW (3/6 answerable, both joins re-ran by me — no systemd producer)
- **contrarian JOIN 08:31:02Z:** overall flip **48.0% n=5405 decided** = blanket DO-NOT · pump-chain- **60.2% (109/181)** decaying from 69% · rider 47.5%
- **floor_admit JOIN 08:31:04Z:** floor 49.4% vs always 49.7% **fisher p=0.857** (decay 0.138→0.3655→0.857) = no edge · **READY-VERDICT, 30d same-sign FAIL — CEO owes the verdict**
- **shadow_trader 08:32Z:** pm_trail n=92238 **+36,061** vs hard_max n=51265 **−48,874** = TRAIL-OR-NOTHING · ALL top gates avg-negative = gates EARNING KEEP
- oscillator ARCHIVED / wyckoff RETIRED / rr ORPHANED / win_capture MISSING = not answerable

## AMPLIFY (formal weekly due Mon 12-14) — 0 NEW this run
- All 30d n≥10 net>0 cells owned/prior-adjudicated: rider EXTREME LONG CLAIMED 12-14 · bb-squeeze HIGH CLAIMED 12-16 · atp NORMAL SHORT prior NO-SHIP · jup HIGH LONG decaying (W48 −0.29/W49 −0.08) · jup HIGH SHORT + atr-trend- NORMAL SHORT below bar · jup NORMAL SHORT sign-flip
- Early cells CLAIMED: ai-trader-auto EXTREME SHORT 12-24 · jup NORMAL LONG 12-23 · atr-trend+ NORMAL LONG 12-19 (#373); ai-trader-pending NORMAL LONG per-trade $0.0143 < $0.0186 bar; continuation+/hl_copy below bar
- Why-not logged in audit_recommendations. **Flip-KPI 0 this week** (last met #321)

## LAST-RUN VERIFY #373 — ALL PASS
SL-timeline prompt rule holding (line 94, 0 new stop-pierce alarms) ✓ · atr-trend+ early amplify OPEN 12-19 ✓ · contrarian/floor mandate re-ran ✓ · recovery selfcheck+48h rc=0 ✓ · prearm producer STILL 0 lines (clock to 12-13T00:00Z) ✓ · constants EMPTY ✓ · CEO_PROTECTED 16/16 ✓ · 0 Tracebacks ✓ · size 0.25x ✓ · registry 0 pending ✓ · 12-12 deadline items (jup-clonehunt-normal / exitstack-leg2 / eval-slope4h) all done ✓

## QUEUE
- **12-13T00:00Z: prearm-20m DEADLINE — CEO sign-off or default NO CHANGE** (producer unwired, 0 lines; a later 4h run owns the read)
- **12-14:** pg-netted reconcile + rider-clonehunt + **FORMAL WEEKLY AMPLIFY**
- **12-15:** long-mix + feevictim + pc-kill CF + **maker pilot re-read**
- **12-16/17/18:** bbsqueeze watch · jup-arm-shadow · long-bias-above FIRST READ · long-btc-trans FIRST READ
- **12-19:** atr-trend+ NORMAL LONG early re-read
- **12-20/24/26:** r2v2 monitor · warrior monitor · be-arm-peak next read
- **STANDING (12th run):** session_brain topic-index repair · floor_admit + contrarian join **producer timers** · PREARM-DEADLINE-SHADOW producer · win_capture producer · pump-chain+ T-ack

## CEO OWED
**prearm-20m sign-off (clock to 12-13T00:00Z)** · **pump-chain+ T-ack (two-key, since 12-08, 12th run)** · **floor_admit verdict (p=0.857 READY-VERDICT)** · atr-trend NO-FLIP receipt · exitstack loss-size report · slippage BUILD #1 · session_brain repair
