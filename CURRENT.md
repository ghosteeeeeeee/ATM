# CURRENT — brain_auditor #387 (2026-12-15 12:52 UTC)

## READINESS
- **1 open = #17431 MNT LONG btc-pump-rider+ @0.22385** · EXTREME · conf 100 · rsi_exec 57.83 · btc_ema300 ABOVE · opened 12:44:57Z · SL 0.22063 (-1.44%) / TP 0.22959 (+2.56%) · $11.10 · unarmed
  - rider|EXTREME|LONG = **validated winner cell** (30d 50T net-of-fee +1.04) → **HOLD bracketed, trail-family first, do NOT add**
  - context flag: LONG|btc_ema300=ABOVE is the worst LONG tape cell at 30d — this one works or stops out, no adds
- session lock **ABSENT** · CEO_PROTECTED intact · size-reduce **0.25x** (file truth) · constants diff vs HEAD **EMPTY** · **1 change this run (zero trading behavior)** · registry 1 pending mine (kill-vacuum-kpi)
- regime: **btc_15m LONG_BIAS vs btc_4h SHORT_BIAS DISAGREE = chop protocol** · continuum ABOVE · vol LOW · volume LOW · trend STRONG_UP vs market DECLINING
- Protocol: **no fresh directional adds until one side sustains 15–30m WITH volume**; **trail-family first**; **size 0.25x**

## WINDOWS (PG fresh 12:47Z, pnl_usdt)
| window | n | WR | gross | fees | net |
|---|---|---|---|---|---|
| 24h | 8 | 62.5% | -0.11 | 0.10 | **-0.21** |
| 7d | 83 | 45.8% | -1.64 | 0.94 | **-2.58** |
| 14d | 225 | 50.2% | -2.27 | 2.49 | **-4.76** |
| 30d | 497 | 52.9% | -2.57 | 5.99 | **-8.56** |

- **ARM 7d: ARMED 35T 97.1% +2.46 vs UNARMED 48T 8.3% −4.10** · 14d ARMED 124T 83.1% +9.33 vs UNARMED 101T 9.9% −11.60
- **chop-bleed dollar share: 7d 99.8% (40/41 losers never armed) / 14d 91.4% / 30d 91.7%** — 7d back **over** the 92% gate
- **arm-rate 7d 41.9% (35/84)**
- 14d exits: profit-monster-trail 88T **+5.05** 94.3% ‖ manual_trail_hit 10T +3.04 ‖ atr_trail_hit 10T +1.78 ‖ **atr_sl_hit 29T −4.64 0% ‖ hard_max_loss 30T −4.12 0% ‖ hard_sl 9T −1.22 0% ‖ manual_sl_hit 11T −1.17 0% ‖ cut-loser 6T −1.10 0%** = **TRAIL-OR-NOTHING**

## RUN #387 HEADLINE
1. **ALL SEVEN 12-15 DISPOSITIONS SERVED — AND THE ONE THAT WOULD HAVE FIRED WAS STOPPED BY ITS OWN DATA.**
   `long-mix-recheck`: trigger FIRED (4.53:1 ratio + long-ex-pc+ −$1.87/7d) but the prescribed **EXTREME-long dampen is refuted** —
   LONG|EXTREME 30d **174T +$0.31** (sign reverses vs 7d −$1.03/16T), n=16<20, **winner-kill 93/174 = 53.4%**.
   The real bleed **LONG|HIGH 30d 119T −$3.80, 6/6 negative weeks** decomposes into rider 27T −0.93 (owned by RIDER-HIGH-LONG-SHADOW)
   + warrior 8T −1.52 + r2v2 3T −0.33 (**both killed 12-14**) = residual 81T −$1.02 = **−$0.0126/trade = fee-noise**.
   → direction question **CLOSED permanently**, no gate, no shadow.
   Others: **mfe-giveback CLOSED n-starved** (loss-engine n=8<15; any-exit n=17 but 11/17 = killed pump-chain+, cf_net +0.87 < +1.00) ·
   **feevictim NO SHIP** (7d/14d net-of-fee negative, n=19<20) · **ugb-bypass NO SHIP** (bypass families = 9T) ·
   **linreg-fade-storm CLOSED** (7 countable token-days < 10 close-trigger; 6/9 lines knife-dead) ·
   **atp NORMAL LONG CLOSED** (all 3 kill conditions) · **pc+ EXTREME LONG NO RE-ADD** (30d −0.60, signal killed).
2. **[PG-NETTED] GUARD CAUGHT A LIVE PAIR AND THE DOUBLE-COUNT STILL LANDED.** 17426+17428 (BTC ai-trader-auto SHORT,
   entry 44864.60 identical, pnl_pct 1.1501 both, closes 0.08s apart 09:32Z) — guard logged it 06:20:23/06:22:07, pair then booked **+$0.03 twice**.
   Signature now **8 pairs/60d** (was 7), all ai-trader. **SHIPPED change 1: [PG-NETTED] watch rule in `automation/auto_1hr_prompt.md`** (zero behavior).
   Accounting fix still due **12-16**, money path, bug_hunter.
3. **KILL-VACUUM KPI first read CONFIRMED** (pre-registered `kill-vacuum-kpi`, due 12-22): pump-chain+ kill 12-08 →
   **−$2.90 refill across 4 signals in 7d** (r2v2 −0.74, warrior −0.72, rider −0.63, jup −0.81). warrior+r2v2 kills 12-14 = too early.
   **1 of 3 consecutive** needed before escalating "kills are the wrong lever".

## LOSING AUTOPSY (48h, adverse-first, recovery_replay)
- selfcheck **ASSERT PASS** · 14d calibration: 105 losers = 5 never-adverse / 83 recovered / **17 NEVER (16.2% structural vs 17.5% baseline)** → **wrong-side refuted 178th consecutive run** (#61 p=0.116, #84 t=−0.04)

## WATCHDOG STEERS
- **steer-001 losing streak 12/20 → MONITOR.** Root cause = chop cohort (7d 40/41 losers never armed, chop-bleed 99.8%). Not escalated — every entry/time lever measured and failed; signal-level kills are the only lever and CEO pulled 4 this month; **kill-vacuum now pre-registered to test whether kills even work**.
- **steer-002 warrior cold → HISTORICAL** (CEO killed it 12-14; monitor closes 12-17 on pre-kill data).
- **steer-003 BTC timeframes disagree → IN FORCE** (chop protocol).

## SHADOW (3/6 answerable + 3 log-shadows)
- **contrarian 12:30:54Z (mandate re-ran):** overall flip **49.0% n=5595** = blanket DO-NOT · rider 48.4% chi2 p=5.0e-59 · pump-chain- p=2.2e-05 → **per-signal only**
- **shadow_trader 12:40Z** 231,125 signals: pm_trail **+37,773** (n=96,767, 100%) vs hard_max **−51,128** (n=53,655) = **TRAIL-OR-NOTHING**; all 10 top gates avg-negative = **EARNING KEEP**
- floor **NO-SHIP FINAL** (#386) · linreg-fade-storm ALIVE but starved · jup/vb TAT shadow ALIVE (caught live fk #17423)
- oscillator ARCHIVED / wyckoff RETIRED / rr ORPHANED / **win_capture producer STILL MISSING**

## KILL SCREEN
- 0 new. 14d sub-50 n≥15 = only pump-chain+ (killed 12-08, 0 post-kill closes ✓).

## AMPLIFY
- **0 NEW, stated why:** all 4 n≥10 net-of-fee-positive 30d cells claimed/forbidden/sub-bar
  (rider EXTREME LONG +1.04 CLAIMED · jup NORMAL LONG +0.56 CLAIMED 12-23 · atr-trend- NORMAL SHORT +0.26 FORBIDDEN · bb-squeeze HIGH LONG +0.15 CLAIMED 12-16).
- Formal weekly served 12-14 by #384; **next 12-21**. Flip-KPI 0 this week (last met #321).

## QUEUE
- **12-16:** pg-netted **ACCOUNTING FIX (bug_hunter)** + bbsqueeze HIGH LONG watch
- **12-17:** warrior monitor close + **long-bias-above FIRST READ** + jup-trail-atr-arm-shadow + exec-reconcile-orphan-closes + **stall-stack deadline (CEO-forced)**
- **12-18:** long-btc-trans ENFORCE REVIEW
- **12-19:** win-capture (re-baseline 0.50) + atr-trend+ early + long-maker-walk + capture-leaderboard
- **12-20:** r2v2 whole-signal kill read + rider-high-vol + atrws + r2v2-extreme
- **12-21:** hotset-pin + **FORMAL WEEKLY AMPLIFY**
- **12-22:** kill-vacuum-kpi first full read
- **12-23:** jup NORMAL LONG re-measure
- **STANDING:** slippage BUILD #1 · session_brain topic-index repair · win_capture producer

## CREATIVE (x3)
1. **KILL-VACUUM KPI** — first read CONFIRMED refill after 12-08 kill (−$2.90/4 signals/7d); pre-registered, 1/3 toward escalation.
2. **LONG-regime decomposition before any direction gate** — stopped a shadow that would have damped a +$0.31 cell and killed 93 winners.
3. **DEAD-SIGNAL CONTAMINATION CHECK** on every scope-widening proposal — mfe-giveback 11/17 dead, ugb 26→9, atp 11→9, pc+ n=58 pre-kill. Add to Step-5c checklist.

## CEO OWED
pump-chain+ T-ack (two-key, 18th run) · hotset-pin trial-enable-or-close (22d, 5th ext) · **pg-netted accounting-fix GO (now with a live catch)** · static boost INERT · slippage BUILD #1 · session_brain repair
