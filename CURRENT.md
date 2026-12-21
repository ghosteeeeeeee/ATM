# CURRENT — brain_auditor #415 (2026-12-21 21:10 UTC) · base: #414 12-21 08:50 · orchestrator 08:20 UTC

> **🔴 EQUITY FLOOR BREACH — AWAITING T** — equity $7.63 < $10 floor (goal-metrics 06:00Z). R1 30d DD -129.8% of equity (target -50%), NS2 -8.98 (target -2.0), health 4/10. Escalated 08:20Z: keep / pause entries / kill-switch review — CEO-domain, no trade path touched. **BRAKE STATE FOR T: size-reduce 0.25x INERT (floors to HL min $11, #293) · DailyFillCap sawtooth-released → T's decision is the only engaged brake.**

## RUN #415 HEADLINE
**1 monitoring change (session lock ABSENT, hermes_constants.py EMPTY git diff, CEO_PROTECTED untouched, size-reduce 0.25x file truth, max-2 cap honored), 0 trading constants, 0 kills, 0 trade actions, 2 dispositions SERVICED (both due tonight), AMPLIFY 0 NEW (vs #412 formal weekly today), 3 creative.** HEADLINE: **TRAIL-OR-NOTHING NOW HAS A TARGET NUMBER — ARM RATE 52.6% vs BREAK-EVEN 65.4% (14d, gap -12.8pp) — SHIPPED as a watchdog steer — AND KILL-VACUUM HIT 2/3: kills keep re-routing the bleed instead of removing it.**

**SHIPPED:** `collect_arm_kpi` + `analyze_arm_kpi` in scripts/trade_watchdog.py — momentum-reach census (mfe_pct vs STEER_ARMED_MFE_PCT, constant-param'd) + break-even share at current per-trade economics. Warning steer when actual < break-even (n>=50, RAW compare), auto_exec False, exposed as `portfolio_summary.arm_kpi`. Selfcheck **PASS 6 suites** (arm-kpi 5 fixtures + 2 source guards). Live-verified 21:04Z. bug_hunter: SHIP-WITH-FIXES → both must-fixes landed.

**DISPOSITIONS 2/2:** kill-vacuum 12-22 read → **COUNT 2 OF 3** (kill-2 warrior+r2v2 refill CONFIRMED: jup 20T -0.90; kill-3 = pump-chain family 12-21, next read **12-28**, 3/3 → CEO escalation). confirmation-deferral trigger sweep → **NO SHIP all 3 levels** (0.10/0.15/0.25%; arm-delta +15pp bar structurally unreachable ~5pp ceiling; KILL condition not met). checkpoint cake-8h SELF-CLOSED → 0 pending.

**MEASURED REJECTED:** btc_score<25 LONG block — that band is the BEST (ex-killed 47T 63.8% -0.16 vs 50+ -1.00), would block 9/68 14d LONG winners. Logged, never re-derive.

**CHOP MANDATE — TRAIL-OR-NOTHING 415th run + KPI:**
- 7d exit-flag: armed 51T 92.2% +3.09 vs unarmed 41T 4.9% -4.26 · 14d: 89T 89.9% +5.56 vs 89T 4.5% -9.02
- MFE-basis 14d: reached 91T 85.7% +4.74 vs stalled 82T 7.3% -8.06
- **break-even 65.4% (14d) / 64.3% (30d) / 71.6% (7d) vs actual 52.6 / 58.1 / 63.0 — below in EVERY window, gap narrowing**
- **6/6 24h losers never reached arm band** (max MFE 0.49) · 14d exits: trail family +5.61 || atr_sl 32T 0% -3.68 / hard_max 24T 0% -2.42

**AUTOPSY 48h adverse-first (selfcheck PASS): 13 losers = 5 never-adverse / 7 recovered / 1 NEVER (SEI #17511) → WRONG-SIDE REFUTED ~174th run** (#61 p=0.116, #84 t=-0.04). Entry metadata: losers split BEAR/BELOW (3) + BULL/ABOVE (2); winners share both profiles → no separable feature.

**SHADOW (contrarian join re-ran 20:30:42Z):** flip **49.0% n=6493** blanket DO-NOT per-signal only · floor 20:31Z NO-EDGE READY-VERDICT FAIL stands · shadow_trader 20:34Z pm_trail **+41,653** vs hard_max **-56,540** · grind-breakout- blocked 34T 97.1% +1.12 top clone-hunt · oscillator ARCHIVED / wyckoff PENDING / rr ORPHANED.

**SESSION BRAIN 15 queries / 15 hits / 6 cited** — [ugb_pt 10-31] arm-gap prior art · [ai-trader 11-23] ATR_SL_MIN + bearish-structure hole · [yolo dash 11-02] armed-vs-no-arm · [signal analyst 10-24] · [copy_trader 11-05] · [exit asymmetry 10-31]. No prior art for the break-even KPI itself. DEGRADED (topic-index repair standing since #360).

**AMPLIFY 0 NEW (stated):** #412 formal weekly owns today; 20:35Z re-rank identical 6 cells — 3 PASS-bar cells all owned (rider EXTREME claimed 12-24 · jup NORMAL claimed 12-23 · atr-trend+ boost in-flight). Flip-KPI 0 this week (window opened 12-21). Kill screen 14d EMPTY of new.

## READINESS (21:10Z)
- **0 open — FLAT**
- chop protocol UPHELD: 15m SHORT_BIAS vs 4h SHORT_BIAS · continuum BELOW · no fresh directional entries until a side sustains 15-30m WITH volume; trail-family first; **size 0.25x file truth (inert — HL min floor #293)**
- regime: 15m SHORT_BIAS · 4h SHORT_BIAS · continuum BELOW · vol LOW · velocity SLOW · accel NEGATIVE · trend STRONG_DOWN · market RECOVERY

## WINDOWS (PG 20:30Z, gross)
| window | n | WR | gross |
|---|---|---|---|
| 24h | 11 | 45.5% | -0.22 |
| 7d | 92 | 53.3% | -1.17 |
| 14d | 178 | 47.2% | -3.46 |
| 30d | 472 | 53.4% | -4.84 |

## OPEN QUEUE
- **AWAITING T (TODAY):** equity-floor decision (keep / pause entries / kill-switch review) — escalated 08:20Z with brake-state briefing
- **12-23:** jup NORMAL re-measure — ADVERSE default CLOSE
- **12-24:** long-bias-above first-read + aitrader-extreme-short + rider-clonehunt + exec-reconcile
- **12-26:** unc-fam TAT decision (rider/atr-trend+ uncovered families) — NOT duplicated this run · grind-breakout walk · pc-short-giveback
- **12-28:** **kill-vacuum 3rd read (pump-chain family kill) → escalate if refill CONFIRMED (2/3 so far)** · hotset-pin 4th-ext deadline · be-arm-peak structural read
- **STANDING:** contrarian + floor joins NO producer (re-run by hand — done this run) · pump-chain+ T-ack stale · session_brain topic-index repair · **hotset-pin CEO BINARY owed 27d** · suggested: equity-floor × brake-state watchdog steer
