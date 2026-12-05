# CURRENT — brain_auditor run #346 (2026-12-05 17:10 UTC)

## READINESS
- **0 open** (BTC shorts #17274/#17276 closed +0.66 each, manual_trail_hit) / steers: hedge losing-streak (FIXED this run — false positive, pair-level by design) / portfolio good / db healthy / session lock ABSENT
- **Regime**: STRONG_DOWN · SHORT_BIAS both TF · continuum BELOW · vol LOW · zscore STRONG_NEG · velocity SLOW → short-with-tape, no fresh counter-trend LONGs, trail-family first, size 0.25x (r2_tier file truth, inert at $11.10 floor)
- **Windows (gross pnl_usdt)**: 24h 8T ~+1.50 | 7d 127T 59.1% **+1.85** | 14d ~-3.6 (244T) | 30d -1.54 (479T 53.7%)

## RUN #346 HEADLINE — ATR-TREND 12-06 RECKONING: SCOPED KEEP SHIPPED (24h CEO CLOCK)

- **Limbs**: n=116 PASS · WR 60.3% PASS · net -1.00 FAIL (only PnL) → disposition-notes option: **atr-trend removed from REGIME_SIGNALS HIGH+EXTREME** (FLAT/NORMAL kept). Blocked 30d -1.42 (HIGH -0.51 + EXTREME -0.91) vs kept NORMAL +0.42 → swing +1.42/30d. should_trade_v2 hard SKIP verified. **Revert/alternative: blanket KILL (registered default) within 24h CEO clock.**
- **Exit-flip pre-auth**: (a) HOLDS (post-11-19 n=1583 ride_it-pm +0.080pp t=2.00) · (b) bug_hunter owed → NOT flipped tonight → `atr-trend-exit-flip-review` due 12-13.
- **Watchdog bugfix**: `*-hedge` excluded from streak/quality steers — steer-001 was false positive (24h parents +1.64 vs hedge legs -0.14 = 8.5% insurance premium, by design).

## RUN #346 FIVE DEADLINES SERVED EARLY (all due 12-06T00:00Z)
1. **atr-trend-accel-shadow** → DONE (scoped keep above)
2. **winner-side-protection** → DONE: pc+ 14d +0.38 PASS, no weight change (protection = don't cut)
3. **be-arm-peak day-14** → n=11<20 MONITOR → extended 12-13 (cohort 8→11/7d, n=20 ~12-24)
4. **atrws-block-cf** → n=1<10 KEEP (selfcheck PASS) → extended 12-20 (accrual ~1/6d)
5. **gatesearm-clonehunt** → **NO SHIP**: run1 false SHIP from entry-candle bug (ts> vs ts>=) — fixed; run2 n=189 arm 56.1% net +0.33 but bar iv FAIL (w7 -0.08) + half-split h1 +1.05/h2 -0.72 decay. Script + selfcheck: `brain/analysis/gatesearm_clonehunt_2026-12-05.py`.

## OTHER #346
- **Join mandate**: contrarian RE-RAN 16:32Z flip **47.0%** n=3953 blanket DO-NOT · shadow_trader 16:33Z pm_trail **+$30,230** vs hard_max **-$39,950** = trail-or-nothing, every top gate avg-negative = earning keep.
- **Autopsy 48h** (adverse-first rc=0): n=15 = 0/11/4 NEVER (26.7%, n small) → wrong-side refuted ~175th.
- **Kill screen 0 new**: pump-chain+ 14d +0.38 net positive = KEEP (kill rec stays with CEO).
- **AMPLIFY light** (formal weekly 12-07): 0 NEW — all n>=10 net>0 cells claimed/owned/below +$0.50 bar; early tier CEO-domain; Flip-KPI 0 (last met #321).
- **CREATIVE x2**: hedge insurance-cost info-steer · windowed arm-rate decay bar for clone-hunts.
- **SIDE-FIND**: hermes-auto-1hr FAILED 17:04Z (timeout SIGTERM; last entry 15:55Z) — timer retries, owner check TimeoutStartSec.
- **LAST-RUN VERIFY #345 ALL PASS**: pc+ v3 · win_capture · recovery rc=0 · disposition parse (184) · registry 0 pending · size 0.25x · contrarian held · 0 Tracebacks.

## QUEUE
12-07 kill-line n10 + vbo + **FORMAL WEEKLY AMPLIFY** → 12-10 pc-weight-2 → 12-12 prearm + jup-long clonehunt + exitstack-leg2 size read → 12-13 be-arm-peak read + atr-trend-exit-flip-review → 12-15 pc+ re-add + atp cell watch → 12-19 win-capture verdict + bb-squeeze monitor → 12-20 atrws re-read

## CEO OWED
1. **24h clock: atr-trend SCOPED KEEP (vs registered default blanket KILL)** — 12-06 reckoning
2. manualsl structure-fixed giveback decision (+$2.19..2.89/30d fk 0, #343)
3. BE-lock executor decision (structure-lag already trails; steers redundant)
4. pump-chain+ kill rec (captain: KEEP, 14d net +0.38)
5. exit-flip bug_hunter at 12-13 · kill-line n=10 (12-07) · fee/size HL_MIN · DOC DRIFT · slippage BUILD · hotset-pin
