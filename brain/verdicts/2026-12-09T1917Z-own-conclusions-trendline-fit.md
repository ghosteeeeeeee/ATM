# Own-conclusions verdict — trendline fit methods (OLS vs chartist touch model)

**Auditor:** own-conclusions-trendline-fit (independent, no priming; every number below
comes from a query I ran — scripts saved alongside this file: `trendline_fit_audit.py`,
`trendline_fit_methods.py`, `trendline_fit_episodes.py`, `trendline_fit_causal.py`).
**Date:** 2026-12-09 19:17 UTC. **Data:** `candles_15m` BTC closed bars,
2026-09-10 → 2026-12-09 18:30 UTC (live DB, read-only URI).

---

## 0. Facts established first (protocol)

- **ts semantics:** `price_collector` stores Binance kline `t` (ms→s) = bar **OPEN** time.
  Candles exist only at :00/:15/:30/:45 — **no candle exists at :25**, so the CEO's
  "02:25"-style timestamps are eyeballed/approximate (±10–15 min), not candle marks.
- **UTC-5 conversion:** 03:45+5h = 08:45 ✓, 02:25+5h = 07:25 ✓ (arithmetic verified).
  Which TZ the CEO's chart actually uses is **unverifiable from candles**. Note: the spec
  records the CEO's window times *as UTC* (03:45/02:25) while the requester converts them
  (+5h → 08:45/07:25). **Both windows reproduce their own claimed numbers exactly** (§1),
  so the numbers don't disambiguate — the spec's window *labels* are the suspect item.
- **Swing vocabularies:**
  - **extrema** = strict ±2-bar local highs/lows **computed on the window slice** (the
    first/last 2 bars of the window can't confirm an extreme). This detail is what makes
    the reproduction exact (dropping the 07:00 peak → n=26).
  - **zigzag** = `structure_analysis.zigzag` with 0.6×ATR(14) (the codebase helper; there
    is no `find_swings` — the helper is `zigzag()`; `hh_hl.py` has its own `_find_swings`).
- **Bands (line A, ATR15 = 232.6 at window end):** touch band ±0.25×ATR = ±58.2 pts;
  break buffer 0.1×ATR = 23.3 pts; wiggle cancel 0.3×ATR ≈ 70 pts / 4 bars.
- **Break conventions tested:** `S-cross` = first below→above close cross in window
  (causal-friendly, works for every method); `S-last` = first close-above after the **last
  swing in the fit set** (this is the convention that reproduces BOTH the spec's 01:45 and
  the requester's 05:30 — see §1).

---

## 1. C1 — reproduce the OLS numbers: **AGREE (exact), with two footnotes**

Reproduction recipe that matches every claimed digit: *slice-based strict ±2-bar extremes,
OLS, origin = first swing, hours on x.*

| Claim | Reproduced | Verdict |
|---|---|---|
| Spec line A: n=25, 48,211 −14.2·h, R²=0.313, break 01:45 close 47,725 vs line 47,582 | n=**25**, a=**48,211.5**, b=**−14.16**, R²=**0.313**, line@01:45=**47,582**, close@01:45=**47,725** | exact ✓ |
| Requester line A: n=26, 48,117 −12.0·h, R²=0.252, break 05:30 close 47,649 vs line 47,587 | n=**26** (window 08:45→**07:15** = last candle ≤ 07:25), a=**48,116.9**, b=**−11.98**, R²=**0.252**, line@05:30=**47,586.7**, close=**47,649** | exact ✓ |
| Spec line B: n=6, 46,742 +228.4·h, R²=0.981 | n=**6**, a=**46,742.3**, b=**+228.43**, R²=**0.981** (window 02:25→15:45) | exact ✓ |
| Requester line B: n=5, 47,465 +246.5·h, R²=0.976 (window "break→16:15") | n=**5** (window **05:30**→16:15 — starts at the 05:30 break, not 07:25), a=**47,464.7**, b=**+246.46**, R²=**0.976** | exact ✓ |
| "price 50,797 vs line 50,299 → armed" | close@**18:15** = **50,796.9**, line@**18:15** = **50,299** ✓ — but line@16:15 = **49,806**, so the quoted pair is the **last candle (18:15)**, not the stated 16:15 window end | numbers exact, time label wrong |
| Line B "ARMED, NOT BROKEN" | A close-below break **did fire at 11:30** (close 48,558 < line 48,635 − 0.1ATR); price then recovered, and the spec's wiggle rule cancels it at **12:30** (49,466 > line+0.3ATR) | true only *with* the wiggle cancellation |
| "matched within one 15m bar (01:45 vs 02:25)" | 01:45→02:25 = 40 min ≈ **2.7 bars** | loose (≈3 bars, not 1) |

**Footnotes:** (1) the two windows (spec vs requester) differ by exactly 5h — both are
internally exact, so one of them mislabels the CEO's chart TZ; unresolvable from data.
(2) Line B's status quote is taken at 18:15 while its swing window ends 16:15.

---

## 2. C2 — "the chartist two-point/touch model reproduces the 6th-touch reading": **PARTIAL**

Line A, extrema vocabulary, band ±58.2. Full table (break times, both conventions):

| method | slope pts/h | touches (±0.25ATR) | piercings* | close-above events** | S-cross (pre) | S-last (pre) | counterfactual (entry → 18:30 close 50,700) |
|---|---|---|---|---|---|---|---|
| ols | −11.98 | **7** (most) | 10 | **10** | 12-07 18:15 (2) | **05:30 (7)** | S-cross +2,568 / S-last +3,051 (wiggle-cancelled → −74, re-break 06:45 → +3,081) |
| twopt (first two peaks) | **−410.40** (nonsense) | 2 | 24 | 1 | 12-07 15:00 (2) | 05:30 (2) | +3,496 (garbage line, crosses once) |
| anchlast (first→last peak) | −24.74 | 3 | 2 | 1 | **07:00 (3)** | **07:00 (3)** | +2,476 |
| l1 (Theil-Sen) | −9.67 | 5 | 11 | 7 | 12-07 18:15 (0) | **07:00 (5)** | +2,568 / +2,476 |
| touchmax (pair search) | −22.77 | 3 | **0** | **1** | **07:00 (3)** | **07:00 (3)** | +2,476 |

\* piercings = swings beyond the line (the line was violated before the break).
\*\* distinct close-above-buffer events inside the window — **the OLS knit is closed above
10 times before its "break"; it is not a resistance line.** anchlast/touchmax = 1 (the
breakout itself).

**The 6th touch, enumerated honestly (all from queries):**
- OLS, individual touches at ±0.25ATR: **7** touches precede both the 05:30 and 07:00 breaks
  → "7th", not 6th.
- OLS, touches counted as **clusters** (adjacent touching peaks): **5 clusters** → the
  surviving break (bar ts **07:00**, close 48,224) **is the 6th touch event** ✓.
- OLS at band **0.20×ATR** (=46.5): exactly **5** touches → break = 6th ✓ (band-sensitive).
- **L1 at ±0.25ATR: exactly 5 touches → its S-last break at 07:00 IS the 6th touch** ✓ —
  no clustering trick needed, and 07:00 is within one bar of the CEO's "right after 07:25"
  (07:00 bar closes 07:15 UTC = 02:15 local; the next bar closes 07:30 = 02:30 local).
- The literal **two-point draw (first two peaks) does NOT reproduce it**: slope −410 pts/h,
  24/26 piercings, 2 touches, and it fires 37 h early (12-07 15:00).

**Break timing vs 07:25:** anchlast / touchmax / l1 break at bar ts **07:00** (closest, one
bar). OLS breaks at 05:30 (S-last) or 18:15 on 12-07 (S-cross) — 115 min / 37 h early.

**Both headline breaks are fake-outs under the spec's own wiggle rule (verified):**
- requester's 05:30 break → **cancelled 06:30** (close 47,480 < line 47,575 − 0.3ATR);
  re-break 06:45, entry 47,619 → +3,081 to data end.
- spec's 01:45 break → **cancelled 02:00** (close 47,472 < line 47,578 − 0.3ATR).
The CEO's own reading (break right after 02:25 local ≈ 07:00–07:30 UTC bar) is the one
that survives. **The chartist/timing reading is right; both reproduced OLS breaks are not.**

---

## 3. C3 — "R² report-only, not a gate": **AGREE**

- The line that matched the requester's window has **R² = 0.252** — a 0.30 floor rejects
  the CEO's own chart line; the spec window's is 0.313 (borderline either way).
- Best-performing fitter in the causal scan (touchmax) has **no R² at all** (anchored pair
  fit); its quality signals are pierce count (=0 by construction) and touch count.
- Caveat (honest): report-only also lets the **zigzag-vocabulary OLS (R² = 0.024)** through
  (§5). R² alone never separated good from bad lines here — **pierce count and touch count
  did.** Ship R² as a log field; gate on touches/pierces/wiggle instead.

---

## 4. Robustness — leave-one-out (line A, value at two horizons, pts)

Dropping ONE swing and refitting; Δ = |line value change|.

| method | interior 12-08 12:00 max / med | horizon 12-09 12:00 max / med | zero-Δ drops (of 26) | reading |
|---|---|---|---|---|
| ols | 26 / 5 | 87 / 6 | 0 | moves a little on **every** point; max 87 = 0.37×ATR, never invalid |
| twopt | 11,557 / **0** | 22,879 / **0** | 24 | perfectly still on non-anchors; drop either anchor → line pivots to garbage (one drop flips it to an *ascending*, invalid line) |
| anchlast | 359 / **0** | 146 / **0** | 24 | same shape: 0 until the last-peak anchor moves |
| l1 | 55 / 26 | 59 / 27 | 0 | like OLS but ~40% smaller deltas |
| touchmax | 16 / **0** | 427 / **0** | 24 | stable while the winning pair survives; a pair-member drop re-selects the line (max 427 = 1.8×ATR) |

**Verdict on the CEO's premise ("the chartist line should be stable; OLS moves with every
point"): directionally true, magnitude misleading.** OLS's per-point movement on this
window is median 6 pts (0.03×ATR) — trivial; the anchored lines' *anchor* drops are
catastrophic (twopt 22,879 at the horizon). Neither dominates: OLS = small moves always,
anchored = zero or huge. **l1 is the stability sweet spot** (max 59/55, no catastrophic
drop, and it's the one that reproduces the 6th-touch + 07:00 break).

---

## 5. The two vocabularies differ — a lot (line A window, same OLS)

| | ±2-bar extrema (slice) | ATR-zigzag (0.6×ATR14) |
|---|---|---|
| peaks in window | **26** | **89** (3.4×) |
| OLS knit | 48,117 − 11.98·h, R² **0.252** | 47,748 − 4.93·h, R² **0.024** |
| piercings / touches | 10 / 7 | **46** / 16 |
| two-point direction | invalid (−410) | **invalid (+124, rising)** |
| matches CEO's chart? | yes (the verified instances) | no |

Line B window: extrema 5 lows vs zigzag 16 L swings. The zigzag's 0.6×ATR ≈ 140-pt
threshold fires ~89 times in 47 h of chop — a *structure-ladder* vocabulary, not a
*trendline* vocabulary. **The spec's "implementation uses the zigzag so structure shares
one swing vocabulary" would ship a line that reproduces none of the verified instances.**

---

## 6. Broader sample — 19 episodes, two designs

### 6a. Paired hindsight design (common 48h windows ending at a detected break; selection
trigger = OLS fresh-cross ×18, two-point ×1 — **selection bias toward OLS, disclosed**):

All 19 episodes, per method, entry at its own S-cross break, exits +24h / next 1h structure
/ next 4h structure (structure = first confirmed 0.6×ATR zigzag opposite swing on that TF):

| method | breaks | +24h med / mean / win | 1h struct med / mean / win | 4h struct |
|---|---|---|---|---|
| ols | 19 | −1,836 / −2,335 / **0/19** | −405 / −440 / 3/19 | −732 / −919 / 3/19 |
| twopt | 12 | −1,407 / −1,477 / 1/12 | −84 / −127 / 5/12 | −159 / −93 / 4/12 |
| anchlast | 17 | −1,332 / −1,755 / 1/17 | −179 / −118 / 6/17 | −732 / −686 / 6/17 |
| l1 | 19 | −2,156 / −2,393 / 0/19 | −405 / −423 / 3/19 | −569 / −689 / 4/19 |
| touchmax | 6 | +527 / −11 / 3/5 | −183 / −111 / 2/6 | +328 / −280 / 3/6 |

**Every method loses at +24h ungated** (30-day sample = violent downtrend 73k→43k with
fake-out rallies; longs get run over, shorts get bounced).

### 6b. **Causal design (the one that ships)** — at every bar, refit on the trailing 48h
(trimmed 2 bars, no future info), fresh close-cross, direction check, 24h dedupe; then two
post-hoc gates: **G1 = ≥3 touches before break**, **G2 = survives the 0.3ATR/4-bar wiggle**:

| method | fires | ≥3 tch | survive | **both** | +24h all (med/mean/win) | **+24h gated** | **1h struct gated** | 4h struct gated |
|---|---|---|---|---|---|---|---|---|
| ols | 24 | 15 | 17 | 10 | −269 / −247 / 10-22 | **+573 / +800 / 6-10** | +132 / +19 / 5-10 | +315 / +82 / 5-10 |
| twopt | 3 | 3 | 1 | 1 | −3,942 / −4,158 / 0-3 | −3,942 / 0-1 | −84 / 0-1 | −1,233 / 0-1 |
| anchlast | 35 | 24 | 23 | 18 | −637 / −192 / 15-33 | +100 / −10 / 9-17 | **+254 / +268 / 14-18** | +100 / −53 / 10-18 |
| l1 | 23 | 17 | 13 | 8 | −153 / −433 / 8-22 | +573 / +794 / 4-8 | +132 / +178 / 6-8 | +610 / +134 / 6-8 |
| **touchmax** | **47** | 31 | 37 | **22** | −153 / +201 / 21-46 | **+591 / +470 / 11-22** | **+284 / +298 / 17-22 (77%)** | +97 / +304 / 12-22 |

Per-side standouts (gated): touchmax **short** 14 trades, +24h med **+1,389** (9/14),
1h-structure **12/14 (86%)**; touchmax long 8 trades, med −681 (bear market). ols long
gated 4 trades med +1,916 (3/4). **Sample sizes are small (gated n = 1–22); one 30-day
regime — confidence: medium.** Full fire-by-fire detail is in the script output
(`trendline_fit_causal.py`, rerun reproduces byte-identical tables).

**Reading:** the gates are worth more than the fitter — every method flips from negative
(ungated) to positive (gated) at +24h. Among fitters, **touchmax produces the most
chartist-valid lines (22 gated trades vs OLS 10) and the best gated counterfactual on all
three exits**; two-point-first-two is unusable (3 fires/30 days); anchlast has the best
1h-structure exit win-rate among the simple fits (14/18).

---

## 7. Recommendation (what to ship)

**Fitter: touch-maximizing anchored line (d) — search point pairs, slope in the required
direction, reject any line a swing pierces by >0.25×ATR (unbroken), maximize touches
within ±0.25×ATR; tie-break by total |deviation| then earliest second anchor.**
Cost is trivial (≤30 swings → ≤435 pairs). It *is* the CEO's model, implemented. On line A
it gives a 0-pierce line that breaks at bar **07:00** (one bar from the CEO's reading).
Fallback/quality report: OLS + R² + pierce count logged alongside (report-only, C3).

**Touch-validity rule:**
- swings: **±2-bar local extremes on the window slice** (NOT the zigzag — §5);
- band **±0.25×ATR15**, min **≥3 touches** before a break counts as valid;
- break: **fresh close** beyond line by **0.1×ATR15** (prev close not beyond);
- wiggle: **cancel if price closes back through by >0.3×ATR within 4 bars; a later fresh
  close-through is a new signal** — this rule killed *both* verified headline breaks
  (05:30→cancelled 06:30; 01:45→cancelled 02:00) and rescued line B's 11:30 false short;
  keep it exactly as specced;
- R²: **report-only** (AGREE C3), but also log pierce count — it, not R², separates the
  resistance lines (0–2 pierces) from the noise lines (10–46).

**Swing vocabulary: ±2-bar extrema** — the zigzag (89 swings, R² 0.024, 46 piercings)
reproduces none of the verified instances and its two-point draw even points the wrong
way; the zigzag stays the vocabulary for structure ladders, not trendlines.

**Killer number:** *touchmax with the ≥3-touch + wiggle gates: 22 trades, +24h median
**+591 pts**, 1h-structure exit **17/22 wins (77%)** — while every method ungated is
negative (OLS −269 med, 0/19 in the paired design); and the OLS knit, un-gated, is closed
above **10 times** before its own "break".*

### Confidence
- C1 reproduction: **high** (exact digit matches, scripts saved, rerun-stable).
- C2 6th-touch: **medium** (reproduces under cluster-counting on OLS or plain L1; the
  literal two-point draw does not; the CEO's counting convention can't be observed).
- C3: **high** on the numbers (0.252 line), **medium** on the policy (zigzag-R² 0.024
  shows report-only needs pierce-count as the real gate).
- Episode PnL: **medium** (n=19 windows / gated n=1–22, single 30-day regime, hindsight
  design biased toward OLS by selection; causal design is method-neutral).
- TZ question: **unresolvable from data**; flagged, not claimed.

### Not tested / limits
- touchmax on the zigzag vocabulary (extrema only) — irrelevant once vocabulary is settled.
- 5m timeframe, and the "enter on retest" wiggle alternative (spec open decision #1).
- Line A counterfactual exits are to data end (18:30), not +24h — no data yet.
