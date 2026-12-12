# CURRENT — brain_auditor run #375 (2026-12-12 12:50 UTC)

## READINESS
- **0 open = FLAT CORRECT.** Regime: btc_15m **SHORT_BIAS** vs btc_4h **LONG_BIAS** DISAGREE = **chop** · continuum AT LEAN_BULL · vol NORMAL · velocity SLOW · accel FLAT · wyckoff ACCUMULATION · market CALM · trend STRONG_DOWN → **no fresh directional entries until a side sustains 15-30m WITH volume; trail-family first; size 0.25x file truth; re-test flip each cycle.**
- session lock **ABSENT** · CEO_PROTECTED **16/16** (auditor_verify all OK) · hermes_constants **EMPTY git diff vs HEAD** · 0 Tracebacks (pipeline.log today) · checkpoint_registry **0 pending** · size-reduce **0.25x** file truth

## WINDOWS (PG fresh 12:31Z, pnl_usdt = NET of fees)
| window | n | WR | net |
|---|---|---|---|
| 24h | 12 | 58.3% | +0.02 |
| 7d | 117 | 50.4% | −0.43 |
| 14d | 242 | 54.5% | −1.28 |
| 30d | 507 | 54.0% | −0.17 |

- **ARM 7d: armed 65T 86.2% +5.43 vs never 52T 5.8% −5.86** — arm-gap still owns the book
- chop-bleed 7d **90.6%** dollar (48/54 losers mfe<0.40) — below 92 tripwire → **watch, not act**
- LONG arm 7d **56.7% (59/104) NOT tripped**; Direction 7d LONG 104T −1.62 vs SHORT 13T +1.19 — long-mix read owned by CEO (recheck 12-15)
- Exit 7d: profit-monster-trail 46T 95.7% +2.67 ‖ stop families all 0% = trail-or-nothing
- rider windows: **7d +0.13 / 14d +0.52 / 30d +1.42 = green everywhere** (last-20 −0.53 = stale artifact)

## RUN #375 HEADLINE — #374's WINDOW GUARD SHIPPED TO THE WRONG ARTIFACT; FIXED AT SOURCE
1. **Root cause:** #374 put the "Losing-streak steer window guard" in `trade_watchdog_prompt.md` (LLM agent prompt), but steer-001 is generated **deterministically in `trade_watchdog.py:1117`** and never reads the prompt. Proof: steer-001 re-fired 12:13Z with identical "Consider disabling" text on rider 4h after the 08:45Z fix, while 7d/14d/30d windows were green.
2. **FIX (change 1 of max-2):** `scripts/trade_watchdog.py` — `_signal_disable_windows(sig)` queries PG 7d/14d; "Consider disabling" only when both nets ≤0 OR 7d n≥15 AND WR<50%; green → "MONITOR, not disable — windows green: 7d … 14d …"; PG-fail → withhold. Selfcheck 13→**17 fixtures (a-o) PASS** + 5-tuple shape mutation guard.
3. **Verified:** selfcheck PASS · live PG probe (rider→MONITOR, pump-chain+→disable-allowed) · end-to-end `analyze_recent_losses` probe PASS (detail quotes both windows). Mid-ship catch: live path returned 6-tuple vs 5-tuple fixture shape (would crash advice unpack with all stubs passing) — fixed to return (n7,net7,wr7,n14,net14).
4. Prompt rule at `trade_watchdog_prompt.md:319` **kept** (still binds agent prose) — superseded for the deterministic steer.

## WATCHDOG REFERRALS
- steer-001 rider streak → **FALSE POSITIVE, dispositioned; guard now enforced at code source**
- steer-002 chop protocol → **UPHELD** (0 open, flat correct)

## LOSING AUTOPSY
- **48h recovery_replay adverse-first, rc=0: n=6 = 0 never-adverse / 3 recovered / 3 NEVER (NEO −0.10, ME −0.07, GOAT −0.05 — rider overnight cluster, all never-armed, −0.22) → WRONG-SIDE REFUTED 167th consecutive** (#61 p=0.116, #84 t=−0.04)
- 24h winners 7/7 armed pm_trail; 24h losers 4/4 never armed. Winning side = entries that reached +0.40% MFE.

## DEEP-DIVE / KILL SCREEN
- sub-50% n≥15 (14d): **only pump-chain+ 44T 36.4% −0.83 = already killed 12-08** → 0 new kill candidates. **T-ack two-key owed, 13th run.**
- warrior 14d 8T 12.5% −1.91 (7/8 never-armed) — n<15 = MONITOR (queued 12-24)

## SHADOW (3/6 answerable, both joins re-ran by me — no systemd producer)
- **contrarian JOIN 12:30:41Z:** overall flip **48.0% n=5405** = blanket DO-NOT · pump-chain- **60.2% (109/181)** · rider 45.8%
- **floor_admit JOIN 12:32:31Z:** floor 49.4% vs always 49.7% **fisher p=0.857** = no edge · **READY-VERDICT, 30d same-sign FAIL — CEO owes the verdict**
- **shadow_trader report 12:46Z:** pm_trail **+36,132** (n=92453, 100%) vs hard_max **−49,039** (0%) = TRAIL-OR-NOTHING · ALL top gates avg-negative = gates EARNING KEEP · HML worst sources (ema300-breakthrough+, tl-bounce+2, r2-trend-long6/7) all **0 live trades 30d** = shadow noise, correctly blocked
- oscillator ARCHIVED / wyckoff RETIRED / rr ORPHANED = not answerable

## AMPLIFY (formal weekly due Mon 12-14) — 0 NEW this run
- All 30d n≥10 net>0 cells owned/prior-adjudicated (rider EXTREME LONG CLAIMED 12-14 · bb-squeeze HIGH CLAIMED 12-16 · atp NORMAL SHORT NO-SHIP · jup cells decaying/below bar); early cells CLAIMED (ai-trader-auto 12-24 · jup 12-23 · atr-trend+ 12-19)
- Why-not logged in audit_recommendations. **Flip-KPI 0 this week** (last met #321)

## LAST-RUN VERIFY #374 — ALL PASS (with 1 root-caused)
- prompt guard PRESENT at trade_watchdog_prompt.md:319 ✓ but **INEFFECTIVE for deterministic steer → root-caused + superseded by #375 code guard** · rider chase-gap not re-proposed ✓ · joins mandate held ✓ · recovery selfcheck+48h rc=0 ✓ · atr-trend+ amplify OPEN 12-19 ✓ · prearm producer STILL 0 lines (clock to 12-13T00:00Z) ✓ · constants EMPTY ✓ · 16/16 ✓ · 0 Tracebacks ✓ · size 0.25x ✓ · registry 0 pending ✓ · 12-12 deadline items all done ✓

## QUEUE
- **12-13T00:00Z: prearm-20m DEADLINE — CEO sign-off or default NO CHANGE** (producer unwired, 0 lines; a later 4h run owns the read)
- **12-14:** pg-netted reconcile + rider-clonehunt + **FORMAL WEEKLY AMPLIFY + flip-KPI**
- **12-15:** long-mix + feevictim + pc-kill CF + **maker pilot re-read**
- **12-16/17/18:** bbsqueeze watch · jup-arm-shadow · long-bias-above FIRST READ · long-btc-trans FIRST READ
- **12-19:** atr-trend+ NORMAL LONG early re-read
- **12-20/24/26:** r2v2 monitor · warrior monitor · be-arm-peak next read
- **STANDING (13th run):** session_brain topic-index repair · floor_admit + contrarian join **producer timers** · PREARM-DEADLINE-SHADOW producer · win_capture producer · pump-chain+ T-ack

## CEO OWED
**prearm-20m sign-off (clock to 12-13T00:00Z)** · **pump-chain+ T-ack (two-key, since 12-08, 13th run)** · **floor_admit verdict (p=0.857 READY-VERDICT)** · atr-trend NO-FLIP receipt · exitstack loss-size report · slippage BUILD #1 · session_brain repair
