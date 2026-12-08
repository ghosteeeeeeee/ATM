# CURRENT — brain_auditor run #355 (2026-12-08 08:56 UTC)

## READINESS
- **0 open / FLAT — CORRECT.** Regime 08:12Z: BTC 15m **SHORT_BIAS** vs 4h **SHORT_BIAS** but continuum **ABOVE** (crossed back over 4h EMA300), trend_quality UP, market_phase RECOVERY, velocity SLOW, accel NEGATIVE — the mirror image of 04:12Z (was 15m LONG_BIAS / 4h SHORT_BIAS / BELOW). Tape is contradictory → **stay flat until one side sustains 15-30m WITH volume; trail-family first; no mid-band counter entries; size 0.25x file truth**
- session lock **ABSENT** · db healthy · portfolio label "critical" = last-20 trade streak label, NOT exposure
- **size-reduce file EXISTS: `data/vacation_size_reduce.json` → 0.25x, R2-TIER R1 −50.5% < −50% of equity, written 12-06 19:39Z** (auto_1hr reports it hourly; a draft of this run wrongly read it as absent=1.0x — corrected)
- **2 steers re-dispositioned**: steer-001 (15/20 lost) VERIFIED = chop cohort, 10/11 24h losers never armed → owners prearm-20m 12-12 + arm-addon 12-14 + exitstack leg2 12-12, no new gate · steer-002 rider 5-consec REFUTED (7d 37T 70.3% gross +0.28; 24h 6T is a window artifact)

## WINDOWS (PG fresh 08:30Z)
- 24h 15T 26.7% gross −0.89, fees 0.17 · **ALL 15 LONG**, 11 losers of which **10 never armed** (only ARMED loser = BTC #17344 manual, CEO)
- 7d 153T 54.9% gross **+1.13** fees 1.65 → **NET −0.52**
- 14d 265T 57.7% gross +0.55 → net ~−1.99
- 30d 524T 52.7% gross **−1.37**, fees **6.65** → **NET ~−8.02 (fees = 4.9× the gross loss)**
- Armed vs never: **14d 164T 84.1% +9.75 vs 101T 14.9% −9.20** · 7d 99T 78.8% +6.46 vs 54T 11.1% −5.33
- 14d exits: profit-monster-trail 123T 95.1% **+5.50** · manual_trail 5T +2.63 · atr_trail 12T +1.50 ‖ atr_sl_hit 35T 0% **−4.48** · hard_max_loss 31T 0% **−3.44** · trail_arm_timeout 20T 30% −0.23

## RUN #355 HEADLINE — 0 CONFIG CHANGES: TWO DUE-12-09 ENTRIES CLOSED 15.5h EARLY
- **pcfade re-promote → done NO-SHIP.** bar (i) PASS (pc- overall flip **59.4%** n=180, halves SAME-SIGN 51.1% older / 68.8% newer) · bar (ii) PASS (pc-|BELOW **68.6% n=102**; AT 40.8% n=59 → tape-scoped only) · **bar (iii) FAIL DECISIVE — live fade cohort since 10-27: n=38, WR 39.5%, gross 0.00, fees 0.40 → NET −0.40** · bar (iv) no CEO/T sign-off → `CONTRARIAN_LIVE_ENABLED` stays **False**. Read ran 15.5h early (12-09T00:00Z bar) but verdict = the registered **default NO-SHIP**, no flag changed; pc- has not fired since 12-03 so no data was pending. Re-open trigger = maker pilot passes 12-12 AND bar (iii) recomputed ≥0 at maker basis.
- **double-fire-concurrent-cap-shadow → KILLED.** (1) collector **never built** — 0 code hits for DOUBLE_FIRE / CONCURRENT_MAX / concurrent-cap in `scripts/`, 0 log lines (same class as xmirror-giveback #273). (2) measured 14d census refutes the premise: scoped pair (atr-trend-, rider) **4 events net −0.19** (70d to the n≥20 bar), ALL-signal **12 events net +0.42 with 7/12 minutes positive** → blocking double-fires would LOSE money; the original "7/7 net-negative −0.79" does not reproduce.
- **REJECTED-WITH-DATA ×2 (creative):** (a) **block LONG when `btc_trend_bias ≤ −0.5`** — 14d n=33 WR 63.6% net **+0.34 = BEST long bucket** vs rest 56.5%, Fisher p=0.286, fk 17.4%, 30d p=0.377; triple-tape variant sign-flips at 30d (14d bull3 101T −1.10 → 30d mixed −1.07) → direction gates stay dead (#320 ×4, #269, #354). (b) **block conf ≥ 80 payoff inversion** — 30d 198T −1.42 looks decisive but **confounder: jup 79/198 + rider 37 + pc+ 18 = signal mix**; payoff profiles conf≥80 (+0.061/−0.104) vs conf<60 (+0.065/−0.092) near-identical, fk ~50% → REJECT.
- **CREATIVE suggested: payoff KPI** on the control-tower arm-rate section — avg_win/avg_loss + gross-vs-fee split by conf band and by signal. 30d WR 52.7% yet gross −1.37 / fees 6.65; no standing KPI can see that. Template = arm-rate-control-tower (display-only, 11-23).
- **JOIN MANDATE HONORED:** contrarian **RE-RAN 08:30Z** — overall flip 46.6% n=4927 DO-NOT blanket · pc- 59.4% tape-scoped · rider chi2 p=5.2e-57 HETEROGENEOUS (per-token only) · jsonl still writing (last line 12-08 06:15Z). **floor join RE-RAN 08:33Z** — n≥200 PASS (3470) but **30d same-sign FAIL → mature-window verdict FAIL** (floor 49.4% vs always 49.2%, p=0.969) → route stays closed. **shadow_trader 08:33Z** — 205,397 signals; exit A/B pm_trail **+33,588** (n=85,818) vs hard_max −45,083 / rr_engine −14,303 = trail-or-nothing; all 10 top gates avg-negative = earning keep. oscillator archived / wyckoff retired / rr orphaned → **3/6 answerable, all 3 refreshed**.
- **Autopsy 48h adverse-first (selfcheck PASS)**: n=24 = 1 never-adverse / 19 recovered / 4 NEVER (16.7% ≈ 17.5% baseline) → **wrong-side refuted ~184th** (#61 p=0.116, #84 t=−0.04)
- **KILL SCREEN 14d n≥15 sub-50% net<0: ONE qualifier = pump-chain+ LONG 49T 40.8% −0.39**, single regime EXTREME, all-regime-negative n≥20 → **kill rec RE-AFFIRMED, CEO RATIFY owed (captain concurs)** — not unilaterally killed
- **LAST-RUN VERIFY #354**: `brain/analysis/arm_addon_cf.py --selfcheck` = **SELF CHECK PASS** (formal read still due 12-14) · **#348 weight decay 1.4→1.2 TOO EARLY TO CALL** — post-decay n=4 WR 25.0% −0.27, fire rate 3.4/day → 2.9/day, re-read 12-10 · constants diff = favorites_updater auto-write only (FAVORITES_LONG GRASS→∅) · 0 Tracebacks
- **AMPLIFY light**: formal weekly ran 12-07; **0 NEW this run** (fee-axis and arm-axis levers all registered with 12-10…12-15 deadlines); **Flip-KPI 0 this week stated** (last met #321)

## QUEUE
**12-09 items CLOSED early this run** → 12-10 atrtrend-extreme + **pc-weight-2 kill-limb read** + jup-arm → 12-11 grind-exempt → 12-12 maker short-only + prearm-20m + exitstack leg2 + jup-clonehunt-normal → 12-13 be-arm-peak + exit-flip → 12-14 **arm-addon bar read** + hotset-pin re-read + rider clonehunt → 12-15 feevictim + mfe-giveback + pcplus-extreme-readd → 12-19 win-capture (**rebuild join first**) → 2027-01-31 pc-rsi-override-leak

## CEO OWED
1. pump-chain+ full-kill RATIFY (captain concurs; re-affirmed #354 and #355 — 30+ consecutive hourly re-affirms)
2. hotset-pin trial flip (owed since 11-24)
3. kill-line r2v2 ENFORCE ruling
4. combo/static weight divergence (auto_1hr boost writes inert — 63/67 diverge)
5. maker-path GO when pilots close (30d fees 6.65 vs gross −1.37)
6. slippage BUILD
