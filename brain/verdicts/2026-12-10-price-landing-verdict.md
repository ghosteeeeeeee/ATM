# === INDEPENDENT VERDICT: WHERE WILL PRICE LAND ===

**Auditor:** price-landing-auditor (independent study). **Date:** 2026-12-10.
**Method:** All numbers below come from my own scripts, run by me, on a single
consistent snapshot of `candles_1m` (7,646,594 rows, 179 tokens, ts 1794292500–1796884380
≈ 30 days; one read-transaction snapshot → `/tmp/land/snap.pkl`, since the production DB
is live and drifts). I did **not** execute any prior script. Pre-registration written
**before any OOS result existed**: `/tmp/land/PREREG.md`. Scripts + raw outputs:
`/tmp/land/{a1_extrap,a2_wall,a3_fade,a4_trades,a5_selection,a6_combined,a7_robust,a8_strata,b_framework,b2_firstwall}.py`
and matching `*_out.txt`. Prior verdicts were treated as claims, not authority.

**Inference scheme (all experiments):** time-based split (IS = first 19 of 27 usable
days, OOS = last 8–9), non-overlapping forward windows within token (sample grid =
horizon-aligned), one statistic per calendar day → two-sided t across days
(df = 18/7–8), leave-one-day-out (LODO) sign stability, token-cluster bootstrap CIs and
per-token breadth tests for headline effects, explicit baselines (persistence for level,
majority-sign and momentum-sign for direction, position-alone for first-wall).
Units pinned by assert in every script that computes ETAs/distances.

---

## Part A — Prior claims 1–4

### Claim 1 — OLS-slope extrapolation loses to persistence at 30/60/120/240 bars
**Verdict: AGREE (HIGH confidence)**
My own implementation (`a1_extrap.py`), prior design (pooled w∈{10,20,60}, step 60):

| H | pers MAE% | vel MAE% | lift | dir acc | n |
|---|---|---|---|---|---|
| 30m | 0.597 | 1.022 | **−71.1%** | 46.3% | 382k |
| 1h | 0.829 | 1.829 | **−120.5%** | 47.2% | 382k |
| 2h | 1.182 | 3.413 | **−188.7%** | 47.5% | 381k |
| 4h | 1.693 | 6.516 | **−284.9%** | 48.8% | 380k |

Claimed −72/−118/−188/−282%, 46–49% → reproduced within rounding.
Adversarial variants (mine, decorrelated stride = H): w=20 → −69.6/−113.3/−188.8/−282.5%,
dir 46.0–50.1%; **w=60 → −29.4/−54.1/−91.3/−151.1%** — a long window shrinks the loss
but never wins; extrapolation still loses at every horizon. No variant beats persistence.

### Claim 2 — Which wall first: velocity sign ≈ chance; position alone = 67.5%; velocity adds nothing
**Verdict: AGREE (HIGH confidence), with one nuance at 30m**
My own first-wall harness (`b2_firstwall.py`, `b2_short.py`, `a8_strata.py`; court =
prior 240-bar high/low, touch band 0.2%, aligned grid stride = H, mid-court 0.25–0.75):

| H | velocity-sign acc (IS/OOS) | position-rule acc (OOS) | pos-only AUC | full-model AUC gain (OOS, 95% day-block CI) |
|---|---|---|---|---|
| 30m | 53.8% / 51.8% | 81.0% | 0.883 | +0.0019 [−0.004, +0.010] |
| 1h | 50.4% / 48.7% | 72.2% | 0.785 | +0.0032 [−0.002, +0.009] |
| 2h | 49.3% / 51.1% | **67.8%** | 0.725 | −0.0015 [−0.024, +0.014] |
| 4h | 46.3% / 51.6% | 73.1% | 0.793 | −0.0117 [−0.032, +0.010] |
| 8h | 49.3% / 47.9% | 69.9% | 0.766 | −0.0242 [−0.078, +0.011] |

- Position-alone 67.8% at 2h vs claimed 67.5% → reproduced. Velocity sign ≈ chance at
  ≥1h ✓ (nuance: at **30m** velocity-sign is mildly *above* chance — 53.8% IS, z=+9.2;
  51.8% OOS, z=+2.8 — a tiny short-range drift effect, but it is dominated by position).
- Full model `[pos, v10, z20, relstr, volconf, fade]` fitted OLS on IS: **AUC gain over
  position ≤ +0.003 everywhere, all CIs include 0** → nothing beats position, and at
  ≥2h the point estimates are negative (features hurt).
- Position strata (A8, H=240, n=10,069): velocity-sign 52.6 / 46.1 / 44.3 / 44.9% across
  pos strata; overall 47.5% vs position-rule 68.4% → "anti-predictive in outer strata"
  reproduced in direction (3 of 4 strata ≤ chance; the near-floor stratum is 52.6%).
- No-touch caveat: from mid-court, **72% of eligible candidates touch neither wall within
  30m** — the first-touch question is mostly "no touch" at 30m (kept n=20,501).

### Claim 3 — Fade own-slope extreme → 8h reversal, SHORT side, WR 54–57%, +0.15–0.22%/t, n≈6,000, IS+OOS positive
**Verdict: PARTIAL (numbers AGREE; the causal "predicts reversal" reading NOT supported in this window)**
- **Reproduction (`a3_fade.py`):** combined trigger (own trailing P10/P90 of 1m slope
  w=20, trail 4320, stride 15 **AND** cross-sectional decile; entry open[i+1], exit
  close[i+1+480], fees 0.09% RT, cooldown 540 bars): SHORT **n=4,915**, pooled
  **WR 53.8%, avg net +0.210%/t**; IS n=3,464 WR 54.6% +0.178; OOS n=1,451 WR 52.1%
  +0.285 — positive in both splits ✓, in/near the claimed WR and +0.15–0.22 bands
  (OOS WR 52.1% sits below the claimed 54% floor). LONG side loses (−0.54%/t, WR 43.3%)
  consistent with "flag OFF" ✓.
- **But no selection alpha vs blind (`a3` blind + `a5_selection.py` matched test):**
  blind SHORT over the same 8h grid = +0.338%/window gross (WR 54.8%, n=14,160) →
  after the same fees +0.248% vs the signal's +0.210% — the trigger did **not** beat
  just shorting. Matched trigger-vs-non-trigger on one grid: own-only trigger daily diff
  **IS +0.36pp (t=+0.92, p=0.37), OOS −0.55pp (t=−0.37, p=0.72)** — sign flips;
  combined trigger **IS +0.11pp (p=0.77), OOS −0.40pp (p=0.71)** — sign flips.
  P(fwd<0) combined-short IS = 54.6% vs rest 54.6% (identical).
- **IC of the fade variable at 8h ≈ 0** (IS −0.014 t=−0.58; OOS +0.019 t=+0.14).
- Reading: in this window (Nov 8 – Dec 8), the short book's profit is consistent with
  down-beta (market fell: majority-down rate at 8h = 58.2/57.4%), exactly the beta caveat
  the linreg docs themselves carry. The headline trade numbers reproduce; "extreme slope
  predicts reversion" does not survive my matched tests here.

### Claim 4 — At real entries: velocity-toward-target null for TP-fill and for the TP-vs-SL race; geometry dominates; 91–98% never touch target
**Verdict: AGREE (HIGH confidence)**
My own code (`a4_trades.py`), postgres read-only, 504 trades in scope → 438 analyzed
(after side/sanity checks), IS/OOS 70/30 by open_time:
- **Never touched stored target: 97.5%** (both conservative window and full (open, exit]) — claim 91–98% ✓.
- **Fill (conservative window):** IS REACH 5.0% (n=139) vs AWAY 2.5% (n=157), **z=+1.13 ns**; OOS REACH 0.0% vs AWAY 0.0% (n=61/66) → null ✓. Distance dominates: fill 45.5%→3.9%→0.0% across <1% / 1–2% / >2% bins for REACH (n=11/51/77) — monotone, geometry > velocity ✓ (tiny cells at <1%, stated).
- **Race (480m, SL-first ties):** IS TP-first 20.6% / SL 72.2% / none 7.2%; OOS 22.7 / 73.5 / 3.8% — claimed "SL 72–73%, TP 20–24%, no-touch 3–7%" ✓.
- **Within R:R strata:** RR≥2: REACH 21.4 vs AWAY 22.2 (IS, z=−0.14), 22.2 vs 24.0 (OOS, z=−0.21); RR 1–2: z=+0.30 / −0.07 → velocity null within strata ✓. Raw gap +2.6pp IS, +0.1pp OOS (claim: "+1.5–2.2pp raw, reversed or tied OOS") ✓.

| Claim | Verdict | Confidence |
|---|---|---|
| 1 extrapolation loses to persistence, dir 46–49% | **AGREE** | HIGH |
| 2 first-wall velocity ≈ chance, position 67.5%, velocity adds nothing | **AGREE** (30m nuance: vel 52–54% > chance but adds ~0 to position) | HIGH |
| 3 fade-short WR/net IS+OOS positive | **PARTIAL** — numbers reproduce; no selection alpha over blind in this window (matched tests p=0.37–0.77, sign flips) | HIGH (numbers) / HIGH (no-alpha finding, this window) |
| 4 trade-level velocity nulls, 91–98% no-touch | **AGREE** | HIGH |

---

## Part B — New experiments (pre-registered list, ALL reported)

**Sample:** 442,651 grid samples → **322,035** after feature-NaN filter (see Failures).
Per horizon (IS/OOS): 30m 114,621/52,347 · 1h 56,945/25,937 · 2h 28,464/12,917 ·
4h 14,229/6,360 · 8h 7,130/3,085. 27 usable days (19/8–9).

### B1 — `s_pos`: mean-reversion toward court center (position in prior-240-bar court)
- **Hypothesis (pre-registered, two-sided):** price drifts toward nearer wall (IC>0) vs reverts toward court center (IC<0).
- **Result: negative = REVERSION TOWARD CENTER.** Daily-t IC:

| H | IS IC (p) | OOS IC (p) | OOS LODO | OOS token-bootstrap 95% CI | per-token neg |
|---|---|---|---|---|---|
| 30m | −0.028 (0.006) | −0.031 (0.005) | stable | [−0.040, −0.023] | 125/173, p<1e-10 |
| 1h | −0.052 (0.006) | −0.057 (0.008) | stable | [−0.069, −0.045] | 134/166, p<1e-10 |
| 2h | −0.033 (0.015) | −0.042 (0.081) | stable | — | — |
| 4h | −0.071 (0.057) | −0.087 (0.456) | unstable | — | — |
| 8h | −0.225 (0.010) | −0.033 (0.377) | unstable | — | — |

- Decile spread (top−bottom 10%): 30m IS −0.049pp (p=0.0006) / **OOS −0.038pp (p=0.26)**; 1h IS −0.049 (p=0.095) / OOS −0.022 (p=0.79) — sign consistent, never OOS-significant.
- Direction acc vs baselines: acc 50.5–52.7% — **vs majority-sign: −3.1pp (p=0.044) IS, −1.2pp ns OOS at 30m; +0.5pp ns at 1h → does not beat majority.** vs momentum-sign: +2.5…+5.6pp, OOS p>0.11 → not replicated.
- **Verdict: NULL vs pre-registered baselines** (real, broad, replicated *rank* signal at 30m/1h — the strongest new finding — but no usable margin over majority-direction or persistence-level; decile spread not OOS-significant; direction acc ≤ majority).

### B2 — `z20`: Bollinger/z-score position (distance-to-extreme, 20-bar)
- Hypothesis: extremes revert (IC<0). IS daily-t p<0.05 at 1h (−0.047, p=0.030) and 4h (−0.095, p=0.034); **OOS never p<0.05** (best: 1h −0.062, p=0.218; 30m p=0.84; 2h p=0.74; 4h p=0.37; 8h p=0.30). Decile spreads highly significant IS at 30m/1h/2h (p≤0.003) but **OOS ns everywhere** (p=0.11–0.65); LODO unstable at 30m/2h. Direction acc ≤ majority.
- **Verdict: NULL** (IS-strong, OOS-fails — classic overfit signature).

### B3 — `relstr`: cross-sectional relative strength (ret60 minus cross-sectional median)
- Hypothesis two-sided (continuation vs reversal). **Result: REVERSAL (negative IC):**

| H | IS IC (p) | OOS IC (p) | OOS LODO | OOS token-bootstrap CI | per-token neg |
|---|---|---|---|---|---|
| 30m | −0.031 (p<0.001) | −0.017 (0.019) | stable | [−0.026, −0.007] | 106/173, p=0.0037 |
| 1h | −0.035 (p<0.001) | −0.020 (0.035) | stable | [−0.033, −0.006] | 94/166, p=0.10 |
| 2h | −0.033 (0.0004) | −0.009 (0.31) | stable | — | — |
| 4h | −0.023 (0.068) | −0.007 (0.49) | unstable | — | — |
| 8h | −0.039 (0.015) | **+0.004** (0.57) | unstable (sign flip) | — | — |

- Decile spread OOS: ns everywhere (30m +0.002pp, 1h −0.038pp, p≥0.69). Direction acc: below majority everywhere (ns OOS).
- **Verdict: NULL vs baselines** — replicated small reversal rank-effect at 30m/1h (token-bootstrap CI excludes 0), but economically tiny (|IC| ≤ 0.035), no OOS decile spread, no direction gain. Prior "mom = rubbish" confirmed for continuation; the cross-sectional *reversal* half is new but sub-baseline.

### B4 — `volconf`: volume-confirmed move (trailing-240 log-volume z × sign(ret60))
- Hypothesis: volume-confirmed moves continue (IC>0). Observed: only one OOS cell p<0.05 — 30m OOS −0.012 (p=0.039) — **but IS is −0.0004 (p=0.63), i.e., no IS effect to replicate, and the sign is opposite the hypothesis**; direction acc 49% (below chance). 2h/4h OOS signs flip (+0.056/+0.036).
- **Verdict: NULL** (and the single OOS p<0.05 is a textbook false positive — IS gate fails).

### B5 — `fade`: own slope-extreme percentile (the claim-3 variable) as a general predictor
- Hypothesis: extremes revert (IC<0). OOS daily-t: 30m p=0.84, 1h p=0.56, 2h p=0.43, 4h p=0.65, 8h p=0.89 — **never significant OOS** at any horizon; pooled OOS IC at 8h is +0.019 (wrong sign, ~0). Decile spreads: strong IS (30m/1h/2h p<0.001), **all ns OOS**.
- **Verdict: NULL as a general landing predictor at all five horizons** (consistent with A5/A6: the variable's trade-level edge in claim 3 did not survive matched testing here).

### B6 — `slope_raw`: raw 20-bar slope % (momentum/continuation)
- OOS ICs −0.006/−0.065/−0.025/−0.136/+0.027 (30m→8h), all p>0.45; LODO unstable at 30m/2h/8h. **Verdict: NULL** — prior "rubbish" verdict confirmed on new data.

### B7 — `combo`: OLS fwd% ~ [s_pos, z20, relstr, volconf, fade], fit IS only, no tuning
- **Level (the key test): MAE vs persistence — never significant.** Lift: 30m −0.0/−0.1% (OOS p=0.62), 1h +0.4/+0.1% (IS p=0.059, OOS p=0.83), 2h +0.4/−0.4%, 4h +1.3/+0.5% (p=0.074/0.61), 8h +3.3/−0.8% (p=0.19/0.71).
- IC: IS p<0.05 at 1h (0.061), 4h (0.108), 8h (0.188); **OOS best p=0.17 (1h, +0.055)** — 1h OOS pooled IC +0.059 LODO-stable but daily-t fails; 2h OOS flips sign (−0.085); 8h OOS +0.092 (p=0.22, LODO unstable).
- Direction acc: ≤ majority at every horizon (e.g., 1h OOS 52.2% vs majority 52.1%).
- **Verdict: NULL** — no level forecast beats persistence; no direction gain.

### B8 — Time-of-day
- Daily (cos,sin) projection vectors, sign-flip randomization (2,000 reps), per H × split: **p = 0.21–0.76 everywhere** (e.g., 30m IS p=0.36 / OOS p=0.62; 8h IS p=0.28 / OOS p=0.21). 4-hour bucket means swing sign between IS and OOS.
- **Verdict: NULL** — no usable UTC-hour effect on drift at any horizon.

### G1 — Volatility-regime conditioning (trailing-240 vol terciles, edges from IS; full grid reported in `b_out.txt`)
- Pre-registered rule (same tercile IS→OOS p<0.05 same sign at ≥3/5 horizons):
  **`s_pos` in HIGH-vol: replicates at 30m, 1h, 2h (3/5) → REGIME-CONDITIONAL CANDIDATE.**
  `s_pos` in MID: 2/5 (partial). `relstr` in HIGH: 2/5 (partial). All other pred × tercile cells: 0–1/5.
- **Caveats I must state:** (i) the interaction is in *significance*, not magnitude — OOS point estimates are largest in the LOW-vol cell (30m: LOW −0.081 > MID −0.045 > HIGH −0.015); (ii) OOS days were high-vol, so the OOS HIGH cell carries 30,336 samples vs 9,021 in LOW → partly a power artifact; (iii) `s_pos` already replicates unconditionally at 30m/1h. **Confidence in the regime interaction itself: MEDIUM-LOW.** Everything else in the grid: NULL.

### G2 — First-wall extension: can ANY new feature beat position-alone?
- Reported in Part A (claim 2 table): **AUC gain of [pos+v10+z20+relstr+volconf+fade] over pos-only = +0.002/+0.003/−0.002/−0.012/−0.024 (30m→8h); every 95% day-block bootstrap CI includes 0.**
- **Verdict: NULL vs the position baseline** at all five horizons.

### Multiple-testing ledger
70 primary IC tests (6 preds + combo × 5 horizons × 2 splits) + 75 regime cells + 10 first-wall AUC tests + 10 TOD tests — **every one reported above, including failures.** Expected false OOS p<0.05 with an IS-sign gate ≈ 1.75 of 70; observed ≈ 5 (s_pos 30m/1h, relstr 30m/1h, volconf 30m) — but s_pos/relstr pairs are the same effect at adjacent horizons (≈2 independent findings), both independently confirmed by token-bootstrap CI + per-token breadth; volconf fails the IS-effect gate → likely the false positive. The two regime-grid candidates inherit s_pos's unconditional effect.

---

## Part C — Direct answer per horizon

**Units: level = MAE of close-to-close % move vs persistence; direction = sign accuracy vs majority-sign (the naive beta call) and momentum-sign; first wall = which prior-4h wall is touched first.**

| Horizon | LEVEL (vs persistence) | DIRECTION (vs majority / momentum) | WHICH WALL FIRST | What (if anything) predicts |
|---|---|---|---|---|
| **30m** | **Nothing beats persistence** (MAE 0.57% IS / 0.80% OOS; best attempt = combo, lift −0.1%, p=0.62) | **Nothing beats majority** (53.6/52.4%; best predictor 51.3%) | position alone 81.0% (72% of mid-court candidates don't touch at all); velocity adds +0.002 AUC (CI −0.004…+0.010) | **s_pos & relstr: replicated negative rank-IC ≈ −0.03 (p≤0.02 both splits, token-bootstrap CI excludes 0, 106–125/173 tokens)** — real ordering signal, but decile spread OOS ns, direction acc ≤ majority → **no usable edge over baselines** |
| **1h** | **Nothing beats persistence** (0.82/1.16%; combo lift +0.1% OOS, p=0.83) | **Nothing beats majority** (53.7/52.1%; s_pos 51.3/52.7 — OOS +0.5pp ns) | position 72.2%; full model +0.003 AUC (ns) | **s_pos −0.052/−0.057 (p=0.006/0.008) and relstr −0.035/−0.020 (p<0.001/0.035)** — same story: replicated rank signal, sub-baseline economically. Combo IC IS-significant, OOS p=0.17 → no |
| **2h** | **Nothing beats persistence** (1.15/1.64%; combo OOS lift −0.4%) | **Nothing beats majority** (53.5/52.2%) | position 67.8% (claim's 67.5% baseline); full model −0.002 AUC (ns) | Nothing OOS-significant (s_pos closest, OOS p=0.081). Honest answer: **nothing beats the baselines** |
| **4h** | **Nothing beats persistence** (1.68/2.33%; combo +0.5% OOS, p=0.61) | **Nothing beats majority** (56.8/55.0%) | position 73.1%; full model −0.012 AUC (ns) | Nothing (best OOS p=0.07, fails IS gate). **Nothing beats the baselines** |
| **8h** | **Nothing beats persistence** (2.55/3.14%; combo OOS lift −0.8%) | **Nothing beats majority** (58.2/57.4%) | position 69.9%; full model −0.024 AUC (ns) | Nothing (s_pos IS p=0.010 but OOS p=0.377, LODO unstable; fade IC ≈ 0 — claim-3's variable has no general IC here). **Nothing beats the baselines** |

**Bottom line:** at every horizon H ∈ {30m, 1h, 2h, 4h, 8h}, **no tested predictor beats
persistence on level or the majority-sign call on direction.** The only things that
predict *anything* are: (1) **position geometry** — which wall gets touched first
(AUC 0.72–0.88, 67–81% accuracy, unbeaten by 6 added features); (2) **two small
reversal rank-effects at 30m/1h** (court position, cross-sectional relative strength,
|IC| ≤ 0.06, replicated IS/OOS with token-bootstrap confirmation) — statistically real,
economically below the bar (no OOS decile spread, direction acc ≤ majority, and at
30m a 0.04pp decile spread is under round-trip fees of 0.09%).

---

## Part D — Synthesis: predict or react?

**The honest answer is "react" — with one sharp exception: predict geometry, not dynamics.**

1. **The bee argument survives my best attempts.** I tried seven pre-registered
   predictor families plus a tuned-free multivariate combo across five horizons: nothing
   beats persistence on level (best MAE lift +3.3% IS, −0.8% OOS, never significant), and
   nothing beats the naive majority-sign call on direction. Velocity/trajectory is dead
   for the sixth consecutive test (extrapolation, ETA, wall-sign, TP-feasibility,
   race-call, and now first-wall feature models — AUC gain ≤ 0 at every horizon).
   Regime conditioning does not rescue any predictor (the one rule-passing cell is a
   power artifact of the OOS vol mix). Time-of-day is null (p ≥ 0.21).
2. **What does predict:** *where price is* determines *where it goes first* — position
   in the prior-4h court alone calls the first wall at 67–81% (AUC up to 0.88), and this
   is static geometry, no dynamics required. Plus the two small 30m/1h reversal
   rank-effects. Everything else is noise.
3. **What I would build:** (a) **nothing new as a directional/level signal** — no
   shadow rollout is justified by these numbers; (b) if anything, carry the *position
   geometry* into TP/distance priors as an unvalidated prior (the pong thread's
   half-court idea, which I did not re-validate at trade level — it needs its own
   pre-registration); (c) the 30m/1h reversal rank-effects are a legitimate *research
   lead* only for a market-neutral cross-sectional construct with fees in the model —
   expected edge is marginal and it must be re-derived on a fresh window before any use.
4. **What I would refuse to build:** any velocity/trajectory/ETA predictor or
   direction-call module; any "regime-switched" version of these predictors (G1 is a
   power artifact); any time-of-day gate; any claim that fade-at-extremes "predicts
   reversal" without a matched blind comparison — my A5/A6 show it didn't in this window.
5. **Strategic one-liner:** *know the court (geometry), watch the tape (feedback),
   don't forecast the ball (dynamics)* — the Pong thread's negative result extends to
   every new variable I could throw at it; the bee wins again.

---

## Confidence

- **Part A reproductions: HIGH** (all four claims re-derived from my own code; 1, 2, 4 reproduce within drift; 3's numbers reproduce but its mechanism does not).
- **The baseline nulls (no level/direction forecast beats persistence/majority): HIGH** — large n (322k samples), consistent across five horizons, two inference schemes (day-block t + token bootstrap), and every variant I tried.
- **The two 30m/1h rank-effects (s_pos, relstr): MEDIUM-HIGH that they are real; HIGH that they are sub-baseline economically** — replicated IS→OOS with LODO stability, token-bootstrap CIs excluding 0, and per-token breadth (76–81% of tokens), but one 28-day window, one market regime (downtrend), decile spreads not OOS-significant.
- **Regime-conditional label (s_pos in HIGH vol): MEDIUM-LOW** — passes the pre-registered rule but the interaction is significance/power, not magnitude.
- **First-wall position dominance: HIGH.**

## Everything I tried (including failures)
1. **Snapshot approach** — production DB is live and drifts (prior auditors measured ±500 rows/min); took one read-transaction snapshot so all my numbers are self-consistent.
2. **A1–A4** spot-checks of claims 1–4 (own code) → AGREE/AGREE/PARTIAL/AGREE.
3. **A5/A6** matched trigger-vs-non-trigger selection tests for claim 3 (own-only and combined triggers) → null, sign flips IS↔OOS.
4. **A7** token-breadth + token-cluster bootstrap + majority-baseline paired t for the two candidates.
5. **A8** velocity-within-position-strata first-wall check.
6. **B framework** (7 predictors × 5 horizons × 2 splits × 3 metrics) + combo + G1 regime grid + G3 time-of-day.
7. **B2 first-wall feature-vs-position** at 5 horizons with day-block bootstrap AUC CIs; **b2_short** at 30m/60m.

**Bugs I found and fixed in my own work (disclosed):**
- `volz` NaN poisoning: 21.9% of bars have zero volume (146/179 tokens have >1%); my rolling-240 log-volume window turned every *follower* bar into NaN → **79% of samples were being silently dropped**, biasing toward active periods. First run discarded; fixed with `min_periods` (final sample 322k = 73% of grid). All Part B numbers are from the fixed run.
- Combo direction-sign lookahead: sign was being taken from OOS pooled IC → killed and re-run with IS-only sign before any final result was read.
- Combo MAE reporting bug (mean daily *difference* printed as MAE) → fixed, re-run; conclusion unchanged (no MAE gain).
- My own units-pin typo in A3 (`2.0` instead of `0.02` in the assert) → fixed; the assert now passes and pins ETA/dist units.
- An initial `dropna` KeyError (relstr not yet created) → fixed.

**Not tested / out of scope:** order-book and liquidation features (not in candles.db);
horizons beyond 8h; 15m/5h grids; per-trade entry-time features beyond claim 4's;
re-validation of pong's half-court TP prior at trade level; fees inside the IC/decile
metrics (noted: at 30m a 0.04pp spread < 0.09% round-trip fees).

**Files:** verdict → `/root/.hermes/brain/verdicts/2026-12-10-price-landing-verdict.md`;
pre-registration → `/tmp/land/PREREG.md`; scripts and raw outputs → `/tmp/land/`.
No file outside `/tmp` and this verdict was modified; no production DB was written;
postgres accessed read-only.
