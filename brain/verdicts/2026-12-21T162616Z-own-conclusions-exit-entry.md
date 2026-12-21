# Independent audit — entry discriminators / trail-floor counterfactual / exit shadows / shadow scope

Auditor: own-conclusions-exit-entry (fresh read, no priming). All SQL re-run against
PostgreSQL `brain`, all candles re-read from `/root/.hermes/data/candles.db`, all code
read at the cited lines, all log scans run over `logs/*.log` **and** `logs/archive/*.log`
**and** `logs/*.gz` **and** `logs/archive/*.gz` (gz matters — see Claim 3/4 notes).

Run time: 2026-12-21T16:26Z. Scripts kept in `/tmp/audit/c1*.py c2*.py c3*.py c4.py`.

---

=== INDEPENDENT VERDICT ===
Claim: **CLAIM 1 — entry discriminators.** `fc_swing_lo_pct` / `fc_extreme_pct` from
`_signal_metadata` separate `manual_trail_hit` (rides, net +) from `manual_sl_hit`
(stops, net −): rides ≈ −1.4% / +1.9%, stops ≈ +1.2% / +0.5%; MAE does not
discriminate, MFE does; n=13/12; pnl_pct is a mixed basis (some margin-return @
leverage, some unleveraged notional %).
Verdict: **PARTIAL**
Evidence:
- Reproduced twice, identical: 26 rows (`close_time > '2026-11-24'`), **13
  manual_trail_hit / 13 manual_sl_hit** (claim says n=13/12 — the stop side is 13, not 12).
- **4 duplicate close-events** exist (same entry, close times 6–13 s apart, identical
  exits): (17081,17083), (17274,17276), (17372,17375), (17426,17428). Unique trades =
  **22 → 10 rides / 12 stops**. Claim's n counts rows, not trades.
- **fc keys exist in only 21 of 26 rows** (12 rides / 9 stops; 9/9 after dedup). The 5
  missing rows have NO `fc_*` keys at all — `_stamp_fill_context` (trade_watchdog.py:2618)
  shipped 2026-12-04, so the earliest trades are unstamped, and **4 of the 5 missing are
  stops** (17081, 17083, 17237, 17259; the 5th is ride 17227). The claimed n=13/12 for
  the fc comparison is really **12/9** — a selected subset.
- Means reproduce (rows basis): rides fc_swing_lo **−1.287** (claim −1.4), fc_extreme
  **+1.858** (claim +1.9); stops fc_swing_lo **+1.196** (claim +1.2), fc_extreme
  **+0.522** (claim +0.5). Sign + magnitude AGREE.
- MAE: rides 1.446 vs stops 1.329, permutation **p=0.41** → does NOT discriminate ✓.
  MFE: 4.821 vs 0.593, **p<1e-5** ✓ (but MFE is outcome-contingent by construction —
  it is a *consequence* of the ride, not an entry discriminator).
- Permutation tests (one-sided, 200–300k draws): fc_swing_lo p=**0.026** (all 21 rows),
  **0.055** (deduped 9/9), **0.078** (SHORT-only), **0.095** (deduped SHORT-only).
  fc_extreme p=**0.106** (rows) → **0.14** — **not significant**; its mean is carried by
  two outliers (7.38, 8.95); medians 0.62 vs 0.39 barely differ.
- Direction-by-direction: fc_swing_lo separates in both directions nominally (SHORT
  −2.13 vs −0.58, n=10/5; LONG +2.95 vs +3.41, n=2/4) but **both LONG rides are ABOVE
  the swing (+2.95)**, so the "entry below prior swing = structure break" mechanism is a
  SHORT-only story; fc_extreme separates only among SHORTs (LONG 0.65 vs 0.58).
  Threshold-0 classifier accuracy: 14/21 = 67%.
- **pnl_pct basis sub-claim DISAGREE**: no row is unleveraged. Recorded pnl_pct ≈
  price_move × leverage on 20/26 rows (e.g. 17485: 2.1969×10 = 21.9685 exact;
  17372: 2.1893×40 = 87.6 vs 84.5); the deviating rows (17081 −3.53 vs −1.76,
  17426 2.32 vs 1.15, 17350 sign flip) derive from the fee-inclusive, rounded
  `pnl_usdt`. All are margin returns at recorded leverage — none is an "unleveraged
  notional %".
- Wins/losses classification **survives on pnl_usdt**: rides +$3.10 (unique +$2.86),
  stops −$1.45; per-row sign flips on only 1 of 13 (17350: pnl_pct −0.40, pnl_usdt +0.01).
  Note "rides net positive" is aggregate: 17475 (−2.15%) and 17350 (−0.40%) are rides
  that lost, and 3 rides have pnl_usdt = 0.00 (duplicate rows).
- Confound not in the claim: fc_swing_lo proxies *trend alignment* — the three most
  negative rides (−4.6/−5.3/−3.8) are the 12-04→12-05 crash shorts; the most positive
  stops (+6.5 LONG, +3.7 LONG) are longs into that downtrend.
Confidence: **MEDIUM** on the numbers (fully reproducible), **LOW** that this is a
durable pattern: effective unique n=9/9, fc_swing_lo p=0.03–0.095 depending on dedup and
direction, fc_extreme not significant, time-based missingness (4/5 unstamped rows are
stops), regime confound, and a mechanism that inverts for LONGs. n=13/12 as stated is
overstated; even10/12 is not enough to ship a gate off this.
Notes: MFE "discriminating" should not be sold as an entry signal — it is the outcome.

---

=== INDEPENDENT VERDICT ===
Claim: **CLAIM 2 — trail-floor counterfactual, trade #17505.** low 44,900.0 @11:34;
bounce peak 45,363.9 @14:02 (low+1.03%); structure stop 45,341 hit at the apex; floor
low×1.012 = 45,439 not hit (missed ~75 pts) → trade survives → second leg to 44,673
@~14:45 → capture ~3.65% vs actual 2.21%; mechanism = structure/zigzag trail vs the
percentage trail with trailing_distance; "the tighter system preempts the wider one".
Verdict: **PARTIAL**
Evidence (candles_1m, 2026-12-20/21):
- Entry 46,365 @14:32:25, exit 45,341 @14:02:49, `manual_trail_hit`, mfe_pct 3.0508 /
  mfe_price 44950.5, trailing 0.004/0.012/0.02 — **all DB values AGREE**.
- In-trade low **44,900.01 at 2026-12-21 11:34** ✓; bounce peak within the trade
  **45,363.89 at 14:02** ✓ = low × 1.01033 ✓ (14:01 high 45,315 < stop, so the stop was
  first touched in the 14:02 bar ✓; caveat: post-exit bar 14:04 printed 45,367.35, 3.5 pts
  higher — "apex" is right to within ~4 pts, not exact).
- Floor 44,900.01 × 1.012 = **45,438.81** ✓; miss vs 45,363.89 = **74.92 pts** ✓.
- Second leg low **44,673.05 at 14:46** (14:44 = 44,678.0, 14:45 = 44,704.8) — claim's
  "~14:45" ✓ within 1–2 min.
- Actual capture (46365−45341)/46365 = **2.2086%** ✓; "3.65%" = (46365−44673.05)/46365 =
  **3.6492%** ✓ arithmetically.
- **Mechanism AGREE, with the exact owners**: `/root/.hermes/data/manual_trail_state.json`
  → `17505: {'dynamic_sl': False, 'ts': <open time>}`. Therefore
  `manual_exit_manager.py:197  if st.get('dynamic_sl') is False: return False` — the
  BE-lock and tiered peak trail **stand down entirely** (comment: "the watchdog's
  full-analysis tweak owns this SL"), and
  `position_manager.py:2441  if _mxm_atr.is_managed_signal(_sig_chk): continue` skips the
  ATR/percentage trail for ai-trader-auto. The stop owner is
  `auto_trader.tweak_structure_fixed` (auto_trader.py:371+): R1 structure-lag = previous
  **15m zigzag swing ± 0.10 ATR**, one swing behind. So "the structure trail produced
  45,341" ✓ — it is a swing-lag trail, **not** the manual tiered trail and **not** a
  trailing_distance percentage trail.
- **Does the structure trail respect trailing_distance as a floor? NO.** It never reads
  `trailing_distance`; nothing on this path does (the manual trail would use
  MANUAL_TRAIL_TIERS or per-order giveback_pct, not trailing_distance — and it is disabled
  here anyway). `trailing_distance=0.012` on the row is dead metadata for this trade.
- "Tighter preempts wider": true **at that instant** (45,341 < 45,438.8 → price hit the
  lower stop first). But the rule is time-dependent, and the claim's "the trade survives"
  is **false if the 1.2%-off-low floor is applied as a rule for the whole trade**: with
  activation honored (MFE ≥ 0.4%, reached 14:50), running-low 45,980.00 (14:52) × 1.012
  = 46,531.8 was hit at **2026-12-20 16:09 → exit at −0.36%**, ~22 h before the ride.
  (Simulated low_first and high_first within-bar: identical result.)
- **Capture 3.65% is not executable.** (a) Strict floor from the 11:34 low: it ratchets
  down with the second leg (44,673.05 × 1.012 = 45,209.1) and is first touched at
  **15:00 (bar high 45,232.05) → exit ≈ 45,209 → capture 2.49%**, not 3.65%. (b) Floor
  fixed at 45,438.81: never hit through end of data (max post-exit high 45,367.35) → no
  exit; a later exit at 45,438.81 would be 1.997%, i.e. *worse* than actual. 3.65% is the
  move-to-the-bottom, only reachable by exiting at the exact low.
- Bonus the claim missed: had the manual tiered trail been active, peak 3.1597% − 1.00%
  tier (MANUAL_TRAIL_TIERS ≥3.0%) → SL 45,363.7, which the same bounce hit by 0.2 pts →
  capture 2.16% ≈ actual 2.21%. The structure stop actually captured *more* than the
  manual trail would have.
- Data inconsistency worth flagging: DB `lowest_price` = 44,940.5 and `mfe_price` =
  44,950.5 disagree with the 1m candle low 44,900.01 → recorded MFE understates the true
  1m MFE (3.05% vs 3.16%) by ~0.11pp. The claim quotes both numbers without noticing.
Confidence: **HIGH** on every candle number and the code mechanism; **HIGH** that the
3.65% capture and "survives" are wrong as stated.
Notes: counterfactual weaknesses confirmed and *strengthened* — n=1, hindsight on leg 2,
and the re-trail question the claim raises is already answered: the floor would have fired
earlier and negatively, or exited at ≈+2.49%, never at the bottom.

---

=== INDEPENDENT VERDICT ===
Claim: **CLAIM 3 — exit-shadow verdicts.** ARM-BE: 6 trades, all red at would-fire, 4
went on to win, final pnl_pct sum ≈ +67.4% → BE net ≈ −67.4% → BE stays off.
STRUCT-FLIP: 12 trades, shadow exit sum ≈ +2.7% vs actual ≈ +62.7% → early exit loses
≈ −60pp → stays off. Joins must be deduped (lines appear twice).
Verdict: **PARTIAL**
Evidence:
- **ARM-BE**: scanning all logs+archives = 2,806 raw `ARM-BE would-fire` lines →
  **13 unique trade_ids**, all joined to final outcomes (13/13). The claim's "6" is
  exactly the set in the **non-rotated** logs (pipeline.log ∪ trade-watchdog.log =
  {17066, 17116, 17227, 17426, 17475, 17505}); the **.gz archives hold 7 more**
  (17067, 17133, 17344, 17375, 17437, 17449 + overlap) — a scope/survivorship error:
  it drops the +85.98 winner (17375) and the −19.04 loser (17344).
- "All red at the would-fire moment" ✓ — code enforces it
  (`position_manager.py:4993  if _abe_fav >= _abe_arm_pct and live_pnl <= 0`); max
  observed `live` per id: −0.00 … −1.43, none positive.
- "4 went on to win" ✓ for their 6 (17116 +1.12, 17227 +82.94, 17426 +2.32,
  17505 +22.09).
- **"sum ≈ +67.4%" DISAGREE**: their own 6 sum to **+88.5022**; all 13 sum to
  **+124.8481** (5 wins). No subset of the 6 reproduces 67.4 (closest: 66.42 with 17505
  dropped, which then has only 3 winners). In **pnl_usdt** the same sets are **+$1.05**
  (6) and **+$0.75** (13) — the pp figure is inflated by the 40x row (17375: +85.98pp =
  $0.24).
- Mechanism of the verdict is right but the claim's arithmetic is one-sided: a BE that
  exits at ~0 nets **−Σ(final pnl) over every fired trade** (winners zeroed *and* reds
  saved): −88.5pp / −$1.05 on their 6, −124.85pp / −$0.75 on all 13. Direction (BE stays
  off) holds under every reading; magnitude does not.
- **STRUCT-FLIP: numbers do not reproduce.** All logs+archives = 5,239 raw lines →
  **94 unique trade_ids** (94/94 join). Non-archived logs alone → **15** ids (not 12);
  trade-watchdog.log alone → 10; pipeline.log alone → 7; `armed=1` filter → still 15.
  Natural joins:
  - top-level 15: actual **+81.51**, shadow-exit (first logged pnl) **+1.48**, last
    **+4.39** (incl. one still-OPEN trade 17515, pnl −0.149 — using it as a "final
    outcome" would be an error);
  - ai-trader-auto 16: actual **+164.86**, shadow **−1.38** (first) / **−1.60** (last);
  - all 94: actual **−2.33**, shadow **−18.75** (first) / **−32.48** (last).
  I brute-forced every n=12 subset of the 15 and of the 16: many hit actual≈62.7 but
  **none** pairs it with shadow≈+2.7 in any principled rule (best coincidence:
  actual 62.54 / shadow_last 2.79 on an arbitrary 12-of-15 that excludes 17505, 17475,
  17397 and includes the open 17515). "12 / +2.7 / +62.7" is **not reproducible**.
- Join quality: ids are parsed from explicit `trade=` / `#id` fields and joined by
  primary key — sound. Dedup by id handles the doubled lines; note per-process dedup
  means line counts are pseudo-replication (code comments themselves warn: 8,548 lines =
  65 ids). pnl_pct bases are mixed-leverage (10x and 40x) so pp sums are not
  economically comparable — dollar sums are trivial either way.
- **Direction of both verdicts AGREE**: under every join I could construct, cutting BE at
  ~0 or exiting on the ema300 flip would destroy value relative to actual (ARM-BE:
  −88 to −125pp / −$0.75…−$1.05; STRUCT-FLIP: −60 to −166pp on the ai-trader cohort).
  Both should stay off.
Confidence: **MEDIUM-HIGH** on my recomputed numbers and on the direction; **HIGH** that
the specific figures (6 / +67.4 / 12 / +2.7 / +62.7) are wrong or unreproducible.
Notes: the claim's biggest real error is scanning only live log files for ARM-BE (misses
7 archived ids) and an unreproducible STRUCT-FLIP set; conclusions survive anyway.

---

=== INDEPENDENT VERDICT ===
Claim: **CLAIM 4 — shadow-scope gap.** WIN-CAPTURE-SHADOW block sits inside
`any(_s in _mfe_sig_l for _s in MFE_EXIT_SIGNALS)` with MFE_EXIT_SIGNALS=('jup_yolo',)
→ shadow (and live MFE giveback) never runs for 'ai-trader-auto' → n=1 joined; count
runtime `would-capture=` lines; and check whether any other shadow covers ai-trader-auto.
Verdict: **PARTIAL**
Evidence — code scope:
- `MFE_EXIT_SIGNALS = ('jup_yolo',)` ✓ (hermes_constants.py:2241) and the LIVE giveback
  is still scoped to it (`_mfe_live`, position_manager.py:5158) — that half of the claim
  is correct.
- **But the shadow no longer sits under that condition.** position_manager.py:5159-5161:
  `_mfe_shadow_scope = any(_s in _mfe_sig_l for _s in WIN_CAPTURE_SHADOW_SIGNALS)` /
  `if _mfe_live or _mfe_shadow_scope:` / (5184) `if WIN_CAPTURE_SHADOW and
  _mfe_shadow_scope:` — and
  `WIN_CAPTURE_SHADOW_SIGNALS = ('jup_yolo', 'ai-trader')` (hermes_constants.py:2265),
  added by commit **4e60a661, 2026-12-21** ("WIN-CAPTURE gets its own signal scope… the
  what-if had n=1 on our fills"). The claim describes the *pre-2026-12-21* code.
- **The claimed consequence still holds — for a different, still-live reason**: the whole
  block is wrapped in `position_manager.py:5151  if MFE_EXIT_ENABLED and not is_ceo_trade
  and not is_linreg_fade_pos:` with `is_ceo_trade = _mxm.is_managed_signal(signal)`
  (line 3692) and `MANAGED_TAGS = ('ai-trader-manual','ai-trader-pending','ai-trader-auto')`
  (manual_exit_manager.py:67). So **ai-trader-auto never reaches the shadow**, and the
  2026-12-21 widening (whose commit message asserts "ai-trader-auto shadow=ON live=OFF")
  is **dead code** — flag as a bug: either hoist the shadow out of the `not is_ceo_trade`
  gate or the shadow will keep collecting nothing on our fills.
Evidence — runtime counts (all logs + archives + .gz):
- `[WIN-CAPTURE-SHADOW] … would-capture=` : **131 raw lines → 39 unique trade_ids**
  (30 `jup_yolo_mirrored`, 7 jup_yolo-containing hybrids, **2 `ai-trader-pending`**
  — 17007 and 17013, logged 11-20/11-21, i.e. around/before the 11-21 is_ceo_trade
  gate — and **0 `ai-trader-auto`**). In the *current* top-level logs only: 6 raw lines
  / 3 events / 1 trade (17498, jup_yolo_mirrored).
- So "n=1 joined" is close but not exact: **n=0 for ai-trader-auto, n=2 for the
  ai-trader family (both pending)**. "Essentially no data on our trades" ✓ for
  ai-trader-auto.
- `WIN_CAPTURE_SHADOW = True`, `WIN_CAPTURE_SHADOW_GIVEBACK = 0.30` ✓ (constants
  2253-2254); live giveback printed in lines is 50% (MFE_EXIT_GIVEBACK_PCT=0.50) —
  older archive lines show 30%/what-if 20%, i.e. constants moved during the window.
Evidence — other shadows vs ai-trader-auto (unique ids, gz included):
| shadow | unique ids | ai-trader-auto | scope (code) |
|---|---|---|---|
| ARM-BE would-fire | 13 | **10** | excludes 'volume-' + EXTREME regime (pm:4979-4995) |
| UGB-BE would-fire | 39 | **18** | BE sub-branch not bypass-gated (pm:5113) |
| STRUCT-FLIP-SHADOW | 94 | **16** | no signal scope (pm:3543-3576) |
| PREARM-LOCK would-fire | 69 | **5** | no signal scope (pm:5014+) |
| HML-SHADOW | 520 | **36** (joined by id) | no signal scope (pm:4635-4645) |
| UGB-PT would-fire | 9 | 0 | ai-trader is in PROFIT_MONSTER_BYPASS_SIGNALS (:2517) → skipped |
| TAT would-fire | 24 | 0 | 'jup_yolo' / 'volume-buildup-' only (pm:4895-4899) |
| TRAIL-ARM would-fire | 0 | 0 | 'bb-bounce' or literal 'ai-trader+' (pm:4849) — 'ai-trader-auto' does not contain 'ai-trader+'; LONG only |
| MFE-CUT would-fire | 0 | 0 | MFE_CUT_SHADOW_ENABLED = False since 2026-11-14 |
| WIN-CAPTURE-SHADOW | 39 | 0 | see above |
Confidence: **HIGH** on code lines, counts and the dead-widening finding.
Notes: answer to the sub-question — **yes**, four shadows already cover ai-trader-auto
generously (ARM-BE, UGB-BE, STRUCT-FLIP, HML-SHADOW, plus PREARM-LOCK); the gap is real
but narrow and specific to WIN-CAPTURE, and it persists despite today's fix attempt.

---

## Summary of my own findings that contradict or refine the claims
1. Claim 1 n is overstated: 13/13 rows (not 13/12), 4 of them duplicate close-events →
   22 unique trades; the fc comparison only has 12/9 rows (9/9 unique) because the
   fc_* stamp shipped 2026-12-04 and 4 of the 5 unstamped rows are stops.
2. fc_extreme_pct does **not** discriminate (p≈0.11–0.14, mean carried by 2 outliers);
   fc_swing_lo is borderline (p=0.026 raw → 0.055–0.095 after dedup/direction control)
   and its mechanism inverts for LONGs. Regime/trend is an uncontrolled confound.
3. The "mixed unleveraged pnl_pct basis" premise is wrong — every row is
   leverage-scaled; the real inconsistency is price-move-derived vs fee-inclusive
   pnl_usdt-derived, with one sign flip (17350). The rides/stops classification survives
   on pnl_usdt (+$3.10 / −$1.45).
4. Claim 2's candle arithmetic all checks out, but the counterfactual does not: a
   1.2%-off-running-low floor would have exited the trade at **−0.36% on 12-20 16:09**
   (before the ride), or if scoped to start at the 11:34 low, exited ≈**45,209 at 15:00
   (+2.49%)** — never at the bottom for 3.65%. Also: had the manual tiered trail been
   live it would have stopped at 45,363.7 and captured 2.16% ≈ actual.
5. Claim 2 mechanism owner identified precisely: `dynamic_sl: False` in
   manual_trail_state.json → manual trail stands down (manual_exit_manager.py:197) →
   `auto_trader.tweak_structure_fixed` 15m-zigzag lag stop wrote 45,341. The structure
   trail does **not** consult trailing_distance; that column is dead for this trade.
6. Claim 3: ARM-BE n=6 = live-logs-only (7 archived ids missed, incl. the +85.98
   winner); sum is +88.50 (their 6) / +124.85 (all 13), not +67.4 — and in dollars the
   whole question is worth $0.75–$1.05. STRUCT-FLIP's 12 / +2.7 / +62.7 reproduces under
   no join rule I could construct (natural sets: 15 ids/+81.5 actual/+1.5 shadow; 16
   ai-trader ids/+164.9/−1.4; 94 ids/−2.3/−18.8). Both verdict directions still hold.
7. Claim 4: the stated code condition is stale (shadow was re-scoped 2026-12-21,
   commit 4e60a661, to include 'ai-trader'), but the consequence survives because of the
   `not is_ceo_trade` gate at position_manager.py:5151 — i.e. **today's widening is dead
   code** and the shadow will still never log ai-trader-auto. Runtime: 131 lines / 39
   trades / 0 ai-trader-auto / 2 ai-trader-pending (pre-gate).
