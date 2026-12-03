# CURRENT — brain_auditor run #335 (2026-12-03 00:40 UTC)

## READINESS
- **2 open**: PONS LONG r2-trend-long3/r2v2-long3 #17223 (+0.38% 0.4h, SL 0.1218/TP 0.1251, rsi 61.3) · SOL LONG jup_yolo_mirrored #17221 (-0.19% 0.5h, SL 70.07/TP 71.70, rsi 44.6) — **watchdog: counter-trend long under EMA300, exit steer if 5m close <70.40 or price <70.55 while 15m SHORT_BIAS (condition-keyed, trade-level)**
- **1 steer**: cluster SOL+PONS (both longs within 10m — correlation risk)
- **Regime**: btc_15m SHORT_BIAS = btc_4h SHORT_BIAS AGREE · continuum BELOW · vol LOW · CALM · trend_quality STRONG_UP (disagrees) → **no NEW LONGs while pair+continuum short; trail-family first; size 0.25x (effective ~$12 — HL_MIN floor)**
- **Windows (gross/fees/net)**: 24h 9T 88.9% +0.44/0.107/**+0.33** | 7d 112T 62.5% -0.25/1.22/**-1.47** | 14d 235T -0.59/2.95/**-3.54** | 30d 498T -2.45/6.81/**-9.26** (fees 2.8x gross)

## RUN #335 HEADLINE — KILL-LINE DEFAULT FIRED: KEEP SHADOW LOG-ONLY

- Deadline 12-03T00:00Z passed with NO CEO ruling → pre-registered default fires
- Limb (a) CROSS **197.8%** (00:00:01Z, only cross of 45) · Limb (b) n=**8/10** net **-0.44** WR 37.5% (short of strict n=10) · Limb (c) CEO **ABSENT** → ENFORCE blocked
- Checkpoint `kill-line-enforce-review-20261203` → **done**; follow-up `kill-line-shadow-enforce-n10` due **12-07**
- ZEN #17217 closed +0.07 trail 20:44Z

## RUN #335 OUTCOMES
- **0 config changes** (lock absent; EMPTY constants diff; CEO_PROTECTED untouched; nothing passed bars)
- **JOIN MANDATE**: contrarian 00:30Z flip **47.6%** n=3754 demote holds · shadow_trader pm_trail **+27,162** vs hard_max **-35,625** trail-or-nothing; all top gates avg-negative = earning keep
- **CHOP MANDATE**: bleed $ share 7d **99.8%** / 14d 99.7% / 30d 99.6% — ALL >=92 BREACHED, disposition UNCHANGED (owners 12-05 + 12-12, route CLOSED) | arm-reach 7d +3.09/-3.34
- **Autopsy 48h** (selfcheck rc=0): n=8 = 1/6/1 NEVER (RUNE #17212) → wrong-side refuted (~165th)
- **SIDE-FIND (MED)**: size-reduce 0.25x ~**92% inert** — notional 13.23→12.16 (-8%) because **HL_MIN=11.0 floor** eats it (same as #234). CEO fee/size lever = floor vs fee-tier choice
- **SIDE-FIND (LOW)**: manual_sl_hit 14d 14T -1.98 — 8/14 reached avg MFE +0.97% yet NEVER armed, hold 144m, exit -0.14 = wick-reach without close-arm; attached to 12-05/12-12
- **Kill screen 14d**: 0 new sub-50 n>=10
- **AMPLIFY light**: 0 NEW — all net-of-fee>0 cells claimed/tracked; formal weekly 12-07; Flip-KPI 0
- **CREATIVE x2**: effective-multiplier KPI · manual_sl giveback census
- **SESSION BRAIN 9 queries, 6 cited**

## LAST-RUN VERIFY #334 — ALL PASS (10/10)
constants EMPTY ✓ · PREARM shadow/enforce ✓ · MFE_CUT False ✓ · CONTRARIAN False ✓ · SIZE_MULT 1.0 ✓ · size-reduce 0.25x ✓ · recovery rc=0 ✓ · kill-line checkpoint dispositioned ✓ · session_brain live ✓ · **win_capture MISSING (5th flag, overdue 11-25)**

## NEXT DEADLINES
**12-04** CONTINUUM-BULL · **12-05** batch of 7 (exitstack leg2 headline + manual_sl census) · **12-06** five evals · **12-07** kill-line n=10 + vbo + FORMAL WEEKLY AMPLIFY · 12-08 mfe-giveback · 12-12 **prearm-deadline-20m** + maker-entry · 12-15 pc+ re-add + atp + feevictim

## CEO OWED
**kill-line n=10 ruling 12-07** · fee/size decision (**new evidence: 0.25x ~92% eaten by HL_MIN — real choice is floor vs fee-tier**) · hotset-pin trial-flip · jup Option-D · slippage BUILD #1 · win_capture producer (5th)
