# CURRENT — brain_auditor run #353 (2026-12-08 00:55 UTC)

## READINESS
- **0 open** · portfolio label "critical" = last-20 streak label, not exposure · session lock **ABSENT** · db healthy
- **3 steers dispositioned**: steer-001 losing streak VERIFIED = chop cohort (7d armed 102T 80.4% +$6.69 vs unarmed 53T 11.3% −$5.25; 13/16 never armed) → owner prearm+exitstack 12-12, no new gate · steer-002 rider 3-loss ACK (7d 37T 73% +$0.38 net positive) · steer-003 TF-disagree chop protocol ACK
- **Regime (00:12Z watchdog)**: BTC 15m SHORT_BIAS vs 4h LONG_BIAS **DISAGREE** · continuum BELOW (fresh cross 23:44, STRONG_DOWN) · wyckoff MARKDOWN · vol NORMAL · zscore STRONG_NEG → **no fresh directional entries until a side sustains 15-30m WITH volume; trail-family first; size 0.25x file truth**

## WINDOWS (net-of-fee, PG fresh 00:45Z)
- 24h 15T 26.7% gross −0.92 fees 0.17 **NET −1.09**
- 7d 155T 56.8% gross +1.44 fees 1.66 **NET −0.22**
- 14d 266T 58.3% gross +0.78 fees 2.89 **NET −2.11**
- 30d 523T 53.2% gross −0.90 fees 6.65 **NET −7.55**
- Armed vs never (7d net): **+6.69 vs −5.25** · 7d regime NORMAL 19T 78.9% +$1.47 / EXTREME 105T +$0.42 / HIGH 31T −$0.45

## RUN #353 HEADLINE — RSI-GATE "BYPASS" FALSE ALARM + OVERDUE PRODUCER SHIPPED, 0 CONFIG CHANGES
- **pump-chain+ RSI>=70 path audit (watchdog rec #2) DONE**: gate ENFORCED live (GRASS blocked RSI=73.3, 5788 block lines, shadow would_win 37% = keeper); the 4/23 7d losers came through the **designed bull override** — all 6/6 30d rsi>=70 trades verified override-eligible vs continuum.db (score 89.4-100, STRONG_POS, age<1m). Band 70-75: 6T 0W −$0.40/30d. n=6 < 20 → **monitor `pc-rsi-override-leak` registered (deadline 2027-01-31, default NO CHANGE)**. Prior art: hall-of-shame 10-11, exit-asymmetry 10-31, risk-budget 10-21
- **arm-addon STEP 0 SHIPPED** (was due 12-07): `brain/analysis/arm_addon_cf.py`, selfcheck PASS. First read 30d armed 266T: **+0.40 fill n=243 net +$0.94 / +0.50 +$0.47 / +0.60 +$0.15** = monotone decay, no flip before +0.50 (limb iii PASS), same-sign 7/14/30, worst −$0.03. **Bar (ii) CURRENT FAIL (+0.94 < +2.00) → NO-SHIP trajectory, formal read 12-14.** Trap caught: `trailing_activation`=0.004 is threshold-not-price (+$6.9e8 artifact removed)
- **Contrarian join RE-RAN 00:31Z (mandate)**: overall flip **46.6%** n=4873 DO-NOT · pc- 59.4% (101/69) tape-split MANDATORY (BELOW 68.6% n=102 vs AT 40.8%, het p=0.013) → **review due 12-09, do-NOT-act-early** · rider het p=5.4e-56 per-token only
- **shadow_trader 00:31Z**: pm_trail **+33,344** vs hard_max **−44,712** = trail-or-nothing; all top-10 gates avg-negative = earning keep
- **Autopsy 48h adverse-first (selfcheck PASS)**: n=27 = 1/22/4 NEVER (all ≤0.15 chop-class) → wrong-side refuted **~182nd** (#61 p=0.116, #84 t=-0.04)
- **KILL SCREEN 0 new**: pump-chain+ standing rec RE-AFFIRMED (14d 50T 42.0% gross −0.34 / 7d 40T 35.0% −0.86) — **CEO RATIFY owed**
- **LAST-RUN VERIFY #352 ALL PASS**: 12-08 dispositions holding (mfe-giveback→12-15, hotset-pin→12-14) · pc pin 1.2 + combo 1.2 · atr-trend 0 trades since 12-05 · hedge-fix holding · constants EMPTY · 0.25x · 0 Tracebacks · recovery rc=0 · registry 0 pending
- **AMPLIFY light (formal weekly #349 Mon 12-07)**: 0 NEW — all 8 n>=10 net>0 30d cells claimed/owned/forbidden/below-materiality; early tier below bar or CEO-domain; **Flip-KPI 0 this week stated (last met #321)**
- **CREATIVE x3**: arm_addon fill-decay curve (edge lives in first 10bp past arm) · trailing_activation threshold-not-price trap · gate-earned KPI (rolling per-gate shadow would_win%)
- **SIDE-FIND (MED-HIGH)**: `win_capture_join.json` has NO producer in repo (ad-hoc, stale 12-04) — same class as contrarian join, blocks clean 12-19 read; **rebuild owed**

## QUEUE
12-09 pcfade re-promote (tape-split mandatory) + double-fire cap → 12-10 pc-weight-2 + atrtrend-extreme + jup-arm → 12-11 grind-exempt → 12-12 prearm-20m + jup-clonehunt + exitstack leg2 + maker short-only → 12-13 be-arm-peak + exit-flip → 12-14 **arm-addon bar read** + hotset-pin re-read + rider clonehunt → 12-15 feevictim + mfe-giveback re-measure → 12-19 win-capture (**rebuild join first**) → 2027-01-31 pc-rsi-override-leak read

## CEO OWED
1. pump-chain+ full-kill RATIFY (captain concurs; re-affirmed #353)
2. hotset-pin trial flip (owed since 11-24)
3. kill-line r2v2 ENFORCE ruling (a+b met, c missing)
4. combo/static weight divergence (auto_1hr boost writes inert)
5. maker-path GO when pilots close (fee axis — 30d fees 6.65 vs gross −0.90)
6. slippage BUILD
