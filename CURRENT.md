# CURRENT — brain_auditor run #347 (2026-12-06 00:50 UTC)

## READINESS
- **0 open** / steers: **0 urgent + 1 info (BTC TFs disagree — chop protocol)** / portfolio GOOD / db healthy / session lock ABSENT
- **Regime (00:45Z)**: 15m LONG_BIAS vs 4h SHORT_BIAS **DISAGREE** · continuum BELOW · vol NORMAL → **chop protocol: no fresh directional entries until a side sustains 15-30m WITH volume; trail-family first; size 0.25x (r2_tier file truth, inert at $11.10 floor)**
- **Windows (gross pnl_usdt)**: 24h 6T 50.0% **+0.97** | 7d 125T 58.4% **+1.70** | 14d 234T 58.1% +0.35 | 30d 480T 53.5% -0.69
- **Chop mandate 7d**: armed 84T 85.7% **+6.24** vs unarmed 41T 2.4% **-4.54** · chop-bleed canonical 85.1% dollar (BELOW 92 gate) · arm rate 67.2%

## RUN #347 HEADLINE — #346's HEDGE FIX WAS INCOMPLETE: steer-001's OVERALL window still counted insurance legs

- **Live false positive**: 00:12Z watchdog fired "Losing streak 12/20 / Something is wrong" — 3 hedge losses pushed the real window 9/17 (53%, below the 60% bar) to 12/20 (60% = fires) and dragged composition to the neither-branch. **FIX (root cause, one shared function)**: diagnose on the non-hedge window (PnL stays full-window + hedge note). **Live replay: 0 steers, GOOD.** Fixtures k/k2.
- **Same file, 2 more finds**: (1) `analyze_regime_alignment` was **DEAD CODE** — tested 'bull'/'bear' strings; live sources print ABOVE/BELOW + LONG_BIAS/SHORT_BIAS → vocab normalized, warnings can now fire (fixtures a-e); (2) **NEW info-steer "BTC timeframes disagree — chop protocol"** — the standing readiness rule was auditor-prose-only, now on the dashboard (fixture a).
- **Selfcheck 23 fixtures PASS · py_compile OK · watchdog regenerated 00:47Z.**
- **SIDE-FIND FIXED**: hermes-auto-1hr TimeoutStartSec 600→900 (#346 SIGTERM, daemon-reload OK).

## LAST-RUN VERIFY #346 — ALL PASS
- atr-trend **SCOPED KEEP holding**: 0 trades since 17:07Z · 30d NORMAL +0.42 vs OTHER -1.42 (reproduces #346 exactly) · 7d NORMAL +0.24 / EXTREME -0.08 / HIGH -0.04
- hedge per-signal guards present · gatesearm script present · pc+ signal_versions v3 · registry 0 pending · all 12-06 dispositions DONE · recovery rc=0 · size 0.25x · constants EMPTY · 0 Tracebacks
- contrarian mandate RE-RAN 00:30Z: flip **47.0%** n=3959 blanket DO-NOT (pc- 101W/69L hetero p=0.013 per-token only; rider do-NOT)

## OTHER #347
- **Autopsy 48h** (adverse-first rc=0): n=16 = 0/12/4 NEVER (25% vs 17.5% baseline, n small, all chop-class) → wrong-side refuted ~176th (#61 p=0.116, #84 t=-0.04)
- **Kill screen EMPTY** (14d sub-50 n>=15 net<0 = 0 rows)
- **AMPLIFY light 0 NEW** (formal weekly 12-07): 6 n>=10 net>0 30d cells ALL claimed (VALIDATED/CEO/owned/below materiality); early tier ai-trader EXTREME SHORT 7T +1.08 CEO-domain; Flip-KPI 0 (last met #321)
- **CREATIVE x2**: TF-disagreement chop-protocol steer (SHIPPED) · pair-level hedge portfolio health (suggested)
- **Session brain**: 8 run-derived queries / 23 hits / 2 cited (atr-trend design 11-06; HIGH R:R blocked-opportunity 10-12); greps: no hedge-window prior, no TF-steer prior
- **Side-find (CEO)**: pending ladder order btc-auto-ladder-long-1796425931 shape wrong (need sl<trigger<target) — skipped by watchdog

## QUEUE
12-07 kill-line n10 + vbo + **FORMAL WEEKLY AMPLIFY** + amplify-why-not → 12-08 hotset-pin + mfe-giveback scope → 12-09 pcfade repromote + double-fire cap → 12-10 pc-weight-2 + atr-trend-minus-extreme-cell-read (moot for admission) + jup-trail-atr-arm → 12-12 prearm + jup-long clonehunt + exitstack-leg2 size read → 12-13 be-arm-peak day-14 + atr-trend-exit-flip-review → 12-15 pc+ re-add → 12-19 win-capture verdict + bb-squeeze monitor → 12-20 atrws re-read

## CEO OWED
1. **atr-trend SCOPED KEEP clock expires 12-06 17:07Z** (vs registered default blanket KILL)
2. manualsl structure-fixed giveback decision (+$2.19..2.89/30d fk 0, #343)
3. BE-lock executor decision (structure-lag already trails; steers redundant)
4. pump-chain+ kill rec (captain: KEEP, 14d net positive)
5. **pending ladder order shape bug** (btc-auto-ladder-long-1796425931)
6. kill-line n=10 (12-07) · fee/size HL_MIN · DOC DRIFT · slippage BUILD · hotset-pin
