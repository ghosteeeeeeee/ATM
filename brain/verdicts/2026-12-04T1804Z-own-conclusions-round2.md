# Independent verdict, ROUND 2 — own conclusions, full re-reproduction

**Auditor:** own-conclusions-round2 (fresh eyes; prior verdict read only as CLAIMS)
**Run at:** 2026-12-04T1804Z (UTC)
**Confidence key:** HIGH = my own query/replay, reproducible from the scripts below; MEDIUM = derived from code read once; LOW = could not reproduce.
**Scripts I wrote and ran (all in `/root/.hermes/scripts/`):** `audit_round2_replay.py` (F1 classification, B2 ratchet replay, S1 gate replay), `audit_round2_sweep.py` (B2 threshold sweep, S1 window×threshold sweep, long-side variants).

---

## 0. Bottom line

| claim | verdict | key number |
|---|---|---|
| F1 classification (194 trades, 4 buckets) | **AGREE** (counts/P&L exact) + one phrasing correction | 16/+2.20, 47/−5.75, 2/−0.12, 129/+3.91, total +0.24 g / −1.87 n |
| F2 code claims (tweak_structure_fixed / structure_governed / --prearmed) | **AGREE** (with one precision fix on R1's timeframe) | all three verified in source |
| F3 (B2) | **DISAGREE** | B2@1.5% nets **−$0.90** and **kills #17227 (+$0.94 → 0)**; no threshold in the sweep is net-positive |
| F4 (S1) | **DISAGREE** | S1@60min/1.0% does **not** kill #17237 (retrace 0.50%, and 1m was BELOW EMA300 per live continuum); it kills **35** trades worth **+$1.02 gross** (4 RIDE) → book +0.24 → **−0.78** |
| F5 (the plan) | **PARTIAL** | B1 checks out, B3 checks out, B2 wrong (see F3), S1 wrong leg/wrong trade (see F4); **B2 also already exists in code at 2.5%** |

Long side: **the RIDE class exists for LONG — 13 of 16 rides, +$1.15 gross / +$1.01 net**, and the S1 long mirror destroys it.

---

## 1. F1 — reproduction of the classification (HIGH)

Query: `trades WHERE open_time >= '2026-11-24'`, n=194. `net = pnl_usdt − (fees::json->>'fee_total')::numeric`. Rules applied mechanically exactly as stated in F1 (RIDE: pnl>0 ∧ hold≥1h ∧ MFE≥0.75% · WICK: pnl≤0 ∧ MAE≥0.6% ∧ MFE≤0.8·MAE ∧ hold≤4h · FADE: pnl<0 ∧ MFE≥0.75% ∧ MFE>MAE · else SCRATCH).

| class | n (mine / F1) | gross$ (mine / F1) | net$ |
|---|---|---|---|
| RIDE | **16 / 16** ✓ | **+2.20 / +2.20** ✓ | +2.03 |
| WICK | **47 / 47** ✓ | **−5.75 / −5.75** ✓ | −6.26 |
| FADE-BACK | **2 / 2** ✓ | **−0.12 / −0.12** ✓ | −0.14 |
| SCRATCH | **129 / 129** ✓ | **+3.91 / +3.91** ✓ | +2.50 |
| TOTAL | 194 | **+0.24 / +0.24** ✓ | **−1.87 / −1.87** ✓ |

Cross-checks also reproduced: BTC slice n=28 → +0.50 gross / **+0.21 net** ✓ · `ai-trader-*` cohort n=10 → **+0.47 net** ✓.

**One correction to F1's phrasing** (HIGH): "ALL gross P&L comes from rides" is not literally true of its own table — SCRATCH contributes **+$3.91 gross / +$2.50 net**, i.e. the churn class adds *more* than the rides do. What is true: rides are the only *positive setup class*, WICK is the only large negative, and removing rides collapses the book. The verdict's own body says "every dollar of gross comes from the 16 RIDEs" — that line contradicts its own SCRATCH row. Mark PARTIAL on that sentence, AGREE on the buckets.

### 1b. Direction slice of the RIDE class (HIGH)

| direction | RIDE n | RIDE gross | RIDE net | WICK n | WICK gross | book n | book gross | book net |
|---|---|---|---|---|---|---|---|---|
| **LONG** | **13** | **+1.15** | **+1.01** | 36 | −4.22 | 147 | +0.42 | −1.16 |
| **SHORT** | 3 | +1.05 | +1.02 | 11 | −1.53 | 47 | −0.18 | −0.71 |

**Yes — the ride class exists on the long side, and it is 81% of the rides.** The 11-25/11-26 recovery legs are in there, quoted from my query:

```
#17104 11-25 17:07 GMT  pump-chain+       +0.21  MFE 2.74% MAE 0.26% hold 2.83h  pump_exit_dead_money
#17109 11-25 21:29 ME   btc-pump-rider+   +0.10  MFE 1.03% MAE 0.30% hold 1.49h  profit-monster-trail
#17115 11-26 00:59 INJ  pump-chain+       +0.18  MFE 3.41% MAE 0.14% hold 1.91h  atr_trail_hit
#17116 11-26 01:09 BTC  continuum-osc+    +0.04  MFE 0.80% hold 8.02h            UNIVERSAL_MAX_HOLD
#17133 11-27 04:33 BTC  continuum-osc+    +0.01  MFE 1.12% hold 8.00h            UNIVERSAL_MAX_HOLD
#17082 11-24 03:24 BTC  ai-trader-auto-hedge +0.09 MFE 1.43% MAE 0.02% hold 1.58h manual_trail_hit
#17084 11-24 03:25 BTC  ai-trader-auto-hedge +0.07 MFE 1.24% MAE 0.03% hold 1.56h manual_trail_hit
#17080/#17142 BABY, #17171 SOL, #17183 BTC, #17175 GRASS, #17217 ZEN  (all LONG, all +)
```

Short rides are only 3 and one of them is the fab trade: #17087 SUSHI +0.06, #17215 ALT +0.05, #17227 BTC +0.94.

So the replicable process must produce long rides from *pump/continuum/jup* signals and short rides from the *ladder* — the two sides ride different engines. A rule tuned only on the BTC-short ladder pair (as F4's S1 was) has no bearing on 13 long rides.

---

## 2. F2 — code claims (HIGH)

All three verified by reading the source:

1. **`tweak_structure_fixed` exists** — `auto_trader.py:371`, called from `auto_trader.py:1320` on every watchdog cycle; `trade_watchdog.py:4` — "Runs every 30 minutes" ✓ (the 30-min cadence claim). Docstring: "For ladder/structural orders the mxm giveback-trail stands down (`dynamic_sl: false`), so THIS is their sole stop authority" ✓. Stop authority = `_lag_stop`, "one swing behind" (favorable steps to the *previous* swing) ✓.
   **Precision fix:** `_lag_stop` is *not* purely 15m — `auto_trader.py:~470`: "Structure-lag v3 (**favorable = 15m always, adverse = 1h always**)". Favorable trailing (the thing that rode #17227 down) is 15m ✓; adverse raises/breakeven caps use the 1h major line. F2's "15m zigzag, 30-min, one swing behind" is right for the profit-making half.
2. **`structure_governed` suppresses the TP** — `position_manager.py:192` `structure_governed(signal, stop_loss)` → `manual_exit_manager.is_managed_signal(signal)`; `MANAGED_TAGS = ('ai-trader-manual','ai-trader-pending','ai-trader-auto')` (`manual_exit_manager.py:67`) so `ai-trader-auto` qualifies ✓. The suppression itself: `position_manager.py:669` `if hit == 'atr_tp_hit' and structure_governed(...)` → the AT-target clock is skipped ✓. `structure_governed` also disables the 8h `UNIVERSAL_MAX_HOLD` and the stale-exit clocks (docstring), which is consistent with #17227 holding 8h06m.
3. **`--prearmed` skips exactly the knife/floor** — `brain.py:520`: `if direction == 'SHORT' and prearmed:` prints "knife/floor RSI gate skipped", and the entire knife+floor block is under `if direction == 'SHORT' and not prearmed:` (`brain.py:523`) ✓. The prearmed-ADD band (`_prearmed_add_band_ok`) fires only when `prearmed and prearmed_add` (`brain.py:480`), so a plain `--prearmed` first entry skips both `OVERSOLD_SHORT_RSI_MAX=35` and `SHORT_RSI_HARD_FLOOR=45` and nothing else. Constants confirmed at `hermes_constants.py:1301,1322`.
   Exec line verified verbatim at `logs/trade-watchdog.log:996055`: `... --sl 64240 --target 55335 --force --prearmed` (2026-12-03 05:41:53), opened #17227 at 05:42:10 (line 996057) ✓.

---

## 3. F3 / B2 — the ratchet retro-sim (HIGH; full path replay)

Method: for each of the 194 trades I replay the token's own 1m candles (`candles.db`, `is_closed=1`) from `open_time` to `close_time`. Arm = first bar where favorable excursion ≥ threshold; from that bar on, the first bar whose range crosses entry again ⇒ exit at entry ⇒ gross 0 (fees still paid). I ran it two ways (DB-MFE cohort vs pure path-armed, the latter being what a live ratchet would do) — they agree.

**B2 as written (threshold 1.5%), path-armed, all 194 trades:**

| outcome | n | old gross | new gross |
|---|---|---|---|
| armed, never touched entry → unchanged | 17 | +2.09 | +2.09 |
| **ratcheted** | **4** | **+0.90** | **0.00** |
| — #17086 BABY LONG SCRATCH mfe 1.94 | 1 | +0.03 | 0.00 |
| — **#17227 BTC SHORT RIDE mfe 11.3** | 1 | **+0.94** | **0.00** |
| — #17236 FOGO LONG SCRATCH mfe 1.76 | 1 | +0.01 | 0.00 |
| — #17259 BTC SHORT FADE-BACK mfe 2.16 | 1 | −0.08 | 0.00 |
| **NET** | 21 armed | | **delta −$0.90** |

**10-day book: gross +0.24 → −0.66 (net −1.87 → −2.76).**

### The killer test: does B2 hurt a RIDE? — YES, the fab trade itself.

The replay of #17227 (entry 57,331, 05:42:10, short):

```
05:42  entry; first bar already trades to 57,633 (MAE 0.53%)
06:09  low 56,344.56  -> fav = 1.72% >= 1.5%  -> RATCHET ARMS, stop -> 57,331
06:27  high 57,358    -> stop hit  -> trade exits at entry, pnl $0.00
       (06:28 high 57,500, 06:29 57,456 — the bounce continued)
then   price collapses: path low 50,855 (MFE 11.3%), actual exit 52,649 = +$0.94
```

The prior verdict's claim — *"cannot touch the fab class (it never returned to entry after +1.5%)"* — is **false against the candles**: price returned to entry **45 minutes after arming**, then fell 8% more. **DISAGREE.**

### Threshold sweep (why no tuning saves it)

| thr | armed | ratcheted | delta$ | book gross | converted |
|---|---|---|---|---|---|
| 1.50 | 21 | 4 | **−0.90** | −0.66 | 17086, **17227**, 17236, 17259 |
| 1.75 | 16 | 4 | −0.90 | −0.66 | same |
| 2.00 | 13 | 2 | −0.86 | −0.62 | **17227**, 17259 |
| 2.50 | 10 | 0 | 0.00 | +0.24 | — |
| 3.00 | 7 | 0 | 0.00 | +0.24 | — |

There is **no threshold** in this data that saves #17259 (−0.08) without destroying #17227 (+0.94): #17259's peak is 2.16% so it only arms at ≤2.1%, and at every threshold ≤2.1% #17227 has already armed (peak 11.3%) before the 06:27 touch. At ≥2.5% the rule converts **nothing** — it is inert.

### Contradiction with existing code (task 6) — B2 is not "NEEDS BUILDING"

**A ratchet-to-breakeven already exists in R1.** `auto_trader.py:523-551`:

```python
_be = 0.0
if _be_armed(entry, price, side, hi, lo):          # in-profit AND peak >= BE_ARM_PEAK_PCT (2.5%)
    _be = entry * 1.001 if side == 'SHORT' else entry * 0.999
...
if _be and ((side == 'SHORT' and stop > _be) or (side == 'LONG' and stop < _be)):
    if _apply_stop(_be, stop, pid):                 # <- ratchet stop to breakeven
```
with `_be_armed` at `auto_trader.py:67-93` and `BE_ARM_PEAK_PCT = 2.5%` (`hermes_constants.py`, via `from hermes_constants import ... BE_ARM_PEAK_PCT` at `auto_trader.py:60`).

So B2 = *lower an existing constant 2.5 → 1.5*, not five new lines. And the reason #17259 wasn't saved is exactly that its peak (2.07%) never reached 2.5%. Consequence: the plan as written duplicates a live mechanism with a different number in two places, and my retro-sim says changing that number to 1.5 is worth **−$0.90/10d**. Also note the existing `_be` adds a 0.1% hair (`entry*1.001`) — my sim assumed exit exactly at entry, so the real cost would be slightly worse than −0.90.

---

## 4. F4 / S1 — the anti-bounce gate retro-sim (HIGH on replay, MEDIUM on EMA fidelity)

Method: for each trade, at `open_time` I take the token's 1m bars strictly closed before the fill (`ts+60 <= T`), compute the extreme over the trailing 60 minutes, and EMA300 over the last 2000 closes (≥6.7 warmup periods). SHORT blocked ⟺ `(fill − low60)/low60 ≥ 1.0%` **AND** `last 1m close > EMA300`. LONG mirror ⟺ `(high60 − fill)/high60 ≥ 1.0%` **AND** `close < EMA300`.

**EMA fidelity (stated up front):** I could reproduce the live EMA closely. `continuum.db` stores `ema300` per second for BTC/1m; at the three ladder fills:

| trade | live continuum ema300 (at fill) | live `ema300_position` | my ema300 (2000 bars) | my ema300 (400 bars = `_read_candles limit=400`) |
|---|---|---|---|---|
| #17227 05:42 | 58,943 | **BELOW** | 58,983 | 58,960 |
| #17237 14:50 | 53,183 | **BELOW** | 53,105 | 53,009 |
| #17259 07:02 | 52,124 | **BELOW** | 52,076 | 52,069 |

≤0.4% apart and same sign in every case → I treat the EMA leg as reproduced. What I could **not** reproduce: the live hysteresis (5 candles to confirm, `continuum_constants.py:13`) and the 0.15% band (`EMA300_ABOVE_BUFFER`), i.e. near-zero cases could flip; none of the three key trades is near zero.

### Result at F4's own spec (60 min / 1.0% / + EMA), all 194

| class | killed n | killed gross | direction split |
|---|---|---|---|
| RIDE | **4** | **+0.36** | all 4 are **LONG** (17082, 17084, 17171, 17183) |
| WICK | 3 | −0.24 | all 3 SHORT (17091, 17102, 17161) |
| FADE-BACK | 0 | 0.00 | — |
| SCRATCH | 28 | +0.90 | 22 LONG / 6 SHORT |
| **total** | **35** | **+1.02** | → book gross **+0.24 → −0.78** |

(cross-checked: my two independent implementations agree exactly on 35 / +1.02 after I fixed a missing `ORDER BY ts` in the sweep — first run of the sweep was wrong and is discarded.)

### The two headline claims

* **"kills #17237's bad entry" → DOES NOT REPRODUCE (HIGH).** At #17237's fill (52,485, 12-03 14:50:55):
  * retrace off the 60-min extreme low = **+0.50%** (the 50,855 low was ~3 hours old, outside the window) → leg 1 FALSE at 1.0%;
  * 1m close 52,331 vs my EMA300 53,105, and live continuum `ema300_position = BELOW` → leg 2 FALSE too.
  I swept the window (60/120/180/240 min) × threshold (0.5/0.75/1.0/1.5/2.0%) — **in all 20 cells #17237 passes**, because the EMA leg is false at every window (the retrace only exceeds 1.0% at ≥180 min, but the EMA condition never becomes true).
  The verdict's own evidence contradicts its rule: it justified the gate with "+5.8% off the low with 1m above EMA300" — that is a *3-hour-old low* and an EMA state the live continuum records as **BELOW** at fill time. The watchdog's `deep_analysis` (logged 15:47, ~1h after the fill) says "the 1m held ABOVE continuum EMA300" — post-hoc, and contradicted by `continuum.db` at 14:50.
* **"lets #17227 through" → REPRODUCES (HIGH).** #17227: retrace off the 60-min low = **−0.09%** (it was making the low), close below EMA → passes both legs. ✓

### S1 window × threshold sweep (literal mirror for LONG)

| win | thr | #17237 | #17227 | kills RIDE L/S | WICK L/S | SCR L/S | killed$ | book gross |
|---|---|---|---|---|---|---|---|---|
| 60 | 0.50 | pass | pass | 4/0 | 5/5 | 33/16 | +0.74 | −0.50 |
| 60 | 1.00 | pass | pass | 4/0 | 0/3 | 22/6 | +1.02 | −0.78 |
| 60 | 1.50 | pass | pass | 2/0 | 0/0 | 16/3 | +0.41 | −0.17 |
| 60 | 2.00 | pass | pass | 0/0 | 0/0 | 4/1 | +0.06 | +0.18 |
| 120 | 1.00 | pass | pass | 4/0 | 3/4 | 30/11 | +0.80 | −0.56 |
| 180 | 1.00 | pass | pass | 4/0 | 5/5 | 33/12 | +0.47 | −0.23 |
| 240 | 1.00 | pass | pass | 4/0 | 6/5 | 34/13 | +0.48 | −0.24 |

**Short-leg-only view (the half F4 actually specified):** 60 min / 1.0% with EMA → 9 kills (3 WICK, 6 SCRATCH), killed gross −0.18 → book +0.24 → **+0.42** (+0.18). Mildly positive, kills no RIDE — but still not #17237.

**Long-leg view:** 26 kills (4 RIDE + 22 SCRATCH), +1.20 gross removed → **−0.96**. Pure damage.

---

## 5. The LONG-side hole (task 5) — it is real, with numbers (HIGH)

F4 defines the mirror symmetrically but it was tuned on one short pair. Both readings of the mirror are net-negative at every threshold I tested (60-min window, EMA-free unless noted):

| long-side rule | thr | n killed | RIDE killed | WICK killed | killed gross | book |
|---|---|---|---|---|---|---|
| literal mirror: ≥X% below 60-min **high** + close<EMA | 1.0 | 26 | **4** | 0 | +1.20 | **−0.96** |
| literal mirror, EMA-free | 0.5 | 85 | **9** | 12 | +1.65 | **−1.41** |
| literal mirror, EMA-free | 1.0 | 45 | **6** | 2 | +1.32 | **−1.08** |
| "chase" mirror: ≥X% above 60-min **low** + close>EMA | 1.0 | 36 | **1** | 10 | +0.66 | −0.42 |
| block longs wrong-side of EMA300 | — | 70 | 4 | 12 | +0.13 | +0.11 |
| block longs 1m RSI≥70 (mirror of knife) | — | 10 | 2 | 1 | +0.55 | −0.31 |

Why: **36 of the 47 WICKs are LONGs (−$4.22)**, but the long entry features of RIDE vs WICK are indistinguishable in this window — median 1m RSI 55.6 vs 57.5, median chase-off-low 0.49% vs 0.57%, above-EMA300 75% vs 74% (n=13 vs n=36). No entry-shape rule I tested separates them: every long-side gate that removes wick dollars also removes ride dollars, at a worse ratio than it removes them. So the answer to "is there long-side data that the mirror triggers wrongly" is **yes: 4 RIDE longs and 22 profitable scratch longs, +$1.20 of the book's only positive class.** Do not ship the long mirror.

---

## 6. Plan vs actual code (task 6)

**B1 — `band_exempt` short-circuits the re-level at `auto_trader.py:992`: CONFIRMED (HIGH).**
```python
_near = min(_cand, key=_dist)          # auto_trader.py:987
if _near.get('band_exempt'):           # :992
    continue                            # skips the §17 band clamp this cycle
```
The key is read off the order dict in `pending_orders.json` and the flag already has a writer (`trade_watchdog.py:2185 order["band_exempt"] = True`) plus a config-note path. Two things B1 must know:
1. It only defeats the **§17 band clamp** (the `_band_clamp` re-level). The other re-level source — deriving a *fresh* rung at `sl1h−60`/`sl15−60`/fresh-air (`auto_trader.py:1009+`) — only fires when **no** ready rung exists on that side, so during an active leg with a rung armed the band clamp is the only mover. B1's premise holds.
2. `band_exempt` is **polysemous**: on the fill payload it means the rip-add RSI-ceiling exemption. That is deliberately isolated — `trade_watchdog.py:2242-2244`: *"the config's `band_exempt` key is the §17 PLACEMENT exemption (a different meaning) and must not ride along to the fill"* — the rebuilt payload carries `"band_exempt": bool(_escaped)` rather than `order.get('band_exempt')`. **So B1 will not silently open brain's LONG-add ceiling.** Good design, worth stating in the plan so nobody "fixes" the payload later.

**B2 — contradicts existing behavior (see §3).** "NEEDS BUILDING (one clamp inside R1, ~5 lines + constant)" is wrong: the clamp exists at `auto_trader.py:549-551` with `BE_ARM_PEAK_PCT = 2.5%`. The real proposal is a constant change, and it is net-negative.

**B3 — no contradiction (MEDIUM-HIGH).** `_signal_metadata` is already written into `trades` on the exec insert (`trade_watchdog.py:227,281`) and already read back for decisions (`:2796`), so logging fill-time context (1m RSI, % off 60-min extreme, distance to prior swing, recent re-level count) is an extension of an existing dict, not new plumbing. Note the re-level count is available from the order `note` trail (`§17 re-level 51000 → 52500 (…)`) at exec time.

**S1 — the EMA leg fails on its own target trade (§4), and the shadow-first rollout it proposes is the only thing I'd keep about it.**

Also worth flagging (my own side finding, LOW severity): `brain.py:1730 --band-exempt` CLI flag and `auto_trader`'s config key share a name with different semantics; the watchdog's payload comment is the only thing keeping them apart. A rename (`band_exempt_config` vs `rip_exempt`) would remove a future bug, but nothing is broken today.

---

## 7. My own addition (task 7) — one rule, with numbers (HIGH on replay, LOW-MEDIUM on robustness)

**Rule R: block a SHORT fill if price has already retraced ≥0.5% off the 60-minute extreme low — drop the EMA300 leg entirely.**

Retro-sim over all 194 (path replay of entry-time candles):

| threshold | n killed | RIDE | WICK | SCRATCH | killed gross | book gross | #17237 | #17227 |
|---|---|---|---|---|---|---|---|---|
| **0.5%** | **30** | **0** | **8** | 22 | **−0.76** | **+0.24 → +1.00** | **KILLED** | pass |
| 0.75% | 20 | 0 | 6 | 14 | −0.30 | → +0.54 | pass | pass |
| 1.0% | 13 | 0 | 5 | 8 | −0.48 | → +0.72 | pass | pass |
| 1.5% | 6 | 0 | 2 | 4 | −0.42 | → +0.66 | pass | pass |

- Of the 11 SHORT WICKs (−1.53 total) it removes **8 (−$1.19 of losses)** plus 22 scratches (+$0.43) → net −0.76 removed → book **+0.24 → +1.00**; **0 of the 3 short RIDEs**; #17227 passes at every threshold (its retrace off the 60-min low at fill was **−0.09%**); **#17237 is killed at 0.5%** (its retrace is exactly 0.50% — knife-edge, so ship shadow-first and watch that boundary).
- The EMA leg is what broke F4: without it the same rule gets *more* wick kills and never trips on #17237's below-EMA fill.
- Honest limits: in-sample, n=194, one 10-day window, threshold chosen post-hoc (0.5% sits exactly on #17237's value — classic overfit risk); BTC-short ladder fills are n=3. Ship in 7-day shadow (the plan's own `automatic-implementation` path) and require kills ≥ its simulated 8 wicks with ≤1 ride lost before enforce.

If only one change ships this week, it is this — not B2.

---

## 8. Final verdict on the plan

- **Keep:** B1 (verified against `auto_trader.py:992`, polysemy already handled by the payload), B3 (verified against the existing insert), S1's *shadow-first rollout mechanism* and its short-side leg **re-specified as EMA-free @0.5%** (my §7 numbers), and B3's audit-log framing (F1's classification is reproducible — I did it).
- **Drop / re-spec:** **B2** — net −$0.90 over the window, kills the fab winner, and duplicates an existing `BE_ARM_PEAK_PCT` mechanism. If the CEO still wants #17259 protected, the honest options are (a) accept −0.08, or (b) an *asymmetric* ratchet that only arms when the stop is also ≥0.5% *behind* structure — but I did not find a threshold that pays on this data, so (b) needs a fresh sim before anyone writes code.
- **Do not ship:** the S1 LONG mirror (−$0.96 to −$1.41, kills 4–9 long RIDEs), and S1's EMA300 leg as justified (its target trade fails it).
- **F1's directional conclusion stands and strengthens:** rides exist on both sides — 13 LONG (+1.15) vs 3 SHORT (+1.05) — but the **bleed is long-side**: LONG WICK 36 trades −4.22 vs SHORT WICK 11 trades −1.53. The next audit should be about long-entry quality (pump-chain+/btc-pump-rider+ wicks), not the BTC-short ladder pair.

## Limitations (honesty)

- All retro-sims are 1m-candle replays: intra-bar ordering is inferred (a bar that both arms and touches entry is treated as "no touch" and flagged — it occurred 0 times in the converted set; the 3 same-bar ambiguity cases are reported as `amb`/`safe` and do not change any total). Fills/exits are taken at DB `entry_price`/`exit_price`; DB MFE differs from candle MFE by 0.05–0.4pp (#17227: 11.175 DB vs 11.296 candles; #17237: 0.193 vs 0.430), which moves ~5 trades across the 1.5% B2 threshold — I therefore re-ran B2 with path-based arming (live-faithful) and reported that version.
- EMA300 fidelity: within 0.4% of the live continuum value and same sign on every key trade; the live hysteresis/buffer was not reproduced, so near-zero crossings could flip (none among the key trades).
- No fees/slippage modelling beyond keeping the original fee on ratcheted trades; no re-run of the pipeline and no order was placed or modified.
- Log windows: `trade-watchdog.log` current rotation (I read lines 996055/996057 directly); `pipeline.log` rotated 2026-12-04 00:08 (I did not need it for any number here — the C4 gate-count dispute of round 1 was not re-audited in this round).
- Scripts left at `/root/.hermes/scripts/audit_round2_replay.py` and `/root/.hermes/scripts/audit_round2_sweep.py` — re-run to reproduce every number above.
