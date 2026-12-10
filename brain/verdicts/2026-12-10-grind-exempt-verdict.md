# Independent Verdict — `amplify-grindbreakout-short-knife-exempt`

**Auditor:** own-conclusions (independent, no priming) · **Date:** 2026-12-10T00:5xZ
**Subject:** `/root/.hermes/data/shadow_disposition.json` entry `amplify-grindbreakout-short-knife-exempt` (created 2026-11-27, deadline 2026-12-11)
**Question:** ship a source-scoped waiver of `OVERSOLD_SHORT_RSI_MAX=35` (exec-time knife floor) for `grind-breakout-` SHORT?
**Method:** every number below was produced by SQL/Python I ran in this session against `brain/shadow_trades.db`, `data/signals_hermes_runtime.db`, `brain/gate_shadow.db`, `logs/`, and `scripts/hermes_constants.py`. Nothing is taken from the disposition entry on trust.

---

## === INDEPENDENT VERDICT ===

**Claim 1 — Shadow 30d `source='grind-breakout-'` SHORT n=28 closed, WR 96.4%, avg +1.325, sum +37.1 → AGREE (raw reproduces exactly; but it is a pseudo-replicated count)**

Reproduced byte-for-byte on `net_pnl_pct`, window `created_at >= '2026-10-28' AND created_at < '2026-11-27'`:

```sql
SELECT COUNT(*) n, SUM(CASE WHEN net_pnl_pct>0 THEN 1 ELSE 0 END) w,
       ROUND(AVG(net_pnl_pct),3), ROUND(SUM(net_pnl_pct),1)
FROM shadow_trades WHERE source='grind-breakout-' AND direction='SHORT' AND closed=1
  AND created_at>='2026-10-28' AND created_at<'2026-11-27';
-- n=28  w=27  1.325  37.1     (WR 27/28 = 96.4%)   ✓ exact
-- same rows, gross: avg 1.465 / sum 41.0  (net = gross - 0.04 fee - 0.10 slip, shadow_trader.py:1396)
```

**But the same registry forbids quoting this number raw.** Entry `gate-shadow-dedup-convention` (audit #239): *"rows unique by signal_id but the same signal is re-emitted under multiple signal_ids in the same second, so (source,token,created_at) dedup is required before quoting any per-source n … grind-breakout- 32->11 (2.9x)"*. Applying that exact convention to this cohort:

| basis | n | W | WR | avg net | sum net |
|---|---|---|---|---|---|
| raw rows (claim) | 28 | 27 | 96.4% | +1.325 | +37.1 |
| dedup `(source,token,created_at)` | **11** | 10 | 90.9% | +1.092 | +12.0 |
| dedup `(token, UTC-day)` | **10** | 9 | 90.0% | +1.111 | +11.1 |

Duplicates are literal: MET ×5 same second (+0.203 each), JUP ×5 (+0.329), PONS ×4 (+0.907), CRV ×3 (+9.267), INJ ×4 (+0.287). The claim's own bar **(i) n>=20 FAILS at n=11 deduped.**

**Claim 2 — Population base rates → PARTIAL (rsi-limb reproduces; all-SHORT limb does not; comparison is confounded)**

```sql
-- claim window
SELECT COUNT(*), SUM(CASE WHEN net_pnl_pct>0 THEN 1 ELSE 0 END), AVG(net_pnl_pct)
FROM shadow_trades WHERE direction='SHORT' AND closed=1
  AND created_at>='2026-10-28' AND created_at<'2026-11-27';
-- n=59336  WR(net)=52.8%  avg=-0.0858      [claim: n≈56280, WR 55.6%, avg -0.085]

SELECT COUNT(*), SUM(CASE WHEN net_pnl_pct>0 THEN 1 ELSE 0 END), AVG(net_pnl_pct)
FROM shadow_trades WHERE direction='SHORT' AND closed=1
  AND created_at>='2026-10-28' AND created_at<'2026-11-27'
  AND CAST(json_extract(context,'$.rsi_14') AS REAL) < 35;
-- n=6416  WR(net)=42.1%  avg=-0.1177       [claim: n≈6349, WR 42.4%, avg -0.115]  ✓ close
```

- **rsi<35 limb: reproduces** (n within 1.0%, WR within 0.3pt, avg within 0.003).
- **all-SHORT limb: does not.** No 30d window I scanned yields n≈56,280 (nearest 59,336–60,457). WR on the **net** basis is 52.8%, not 55.6%; on the **gross/first-exit** basis it is 55.1%. The claim pairs a gross-basis WR (55.6%) with a net-basis avg (−0.085) — mixed bases, or window drift.
- **Confound (material):** `rsi_14` is **NULL in 35,083 / 59,336 = 59.1%** of SHORT rows in the window. On the rsi-*available* subset only: n=24,253, WR 43.2%, avg −0.1207 — i.e. essentially the same as the rsi<35 subset (42.1% / −0.1177). Apples-to-apples, rsi<35 is only **−1.1pt** vs the rsi-available population, not **+52.5pt**. The headline "+52.5pt WR vs population" is mostly an rsi-availability/period selection artifact, not the knife gate's discriminative power.
- The "11.0x avg" limb does reproduce: 1.325 / 0.1207 (rsi-avail avg) = 10.98x.

**Claim 3 — Blocked cohort (14 knife / 5 hard-floor / 3 death-band / 3 blocked@approval / 1 BTC-CRASH; 25/25, p≈1.19e-07; 2 converted both won) → PARTIAL (counts and p reproduce; the significance does not survive the repo's own dedup rule, and 2 blocked fires lost)**

Blocked fires are **not** in `gate_shadow.db` (only 10 grind-breakout- SHORT events in window, all `CONFLUENCE/OVERSOLD-SHORT/EXEC-RSI-HARD-FLOOR`, +7.50) and **not** reconstructable from logs (earliest surviving `pipeline.log` archive = 2026-11-15; `signals_hermes_runtime.db` min `created_at` = 2026-11-25). **They ARE reconstructable from `shadow_trades.decision_reason`**, which carries the exec-time block text. Classified programmatically over the same 28 rows:

| class | n | W | sum net | reproduces claim? |
|---|---|---|---|---|
| `trade failed at execution: RSI knife floor: X < 35` | **14** | 14 | +22.82 | ✓ (X spans 29.4–34.7 exactly as claimed) |
| `CTX-GATE … LIVE RSI < 45` (hard floor) | **5** | 5 | +3.92 | ✓ (RSI 37.2 / 42.2 / 44.5 → claim "37.2-44.5") |
| `SHORT mid-band death band … n 45-55` | **3** | 3 | +0.86 | ✓ |
| `blocked@approval: …` | **3** | 2 | −0.40 | ✓ count — but 1 of 3 is **`maxxed-vol` (USELESS, net −2.10)**, not an RSI gate |
| `gate_name='BTC-CRASH'` | **1** | 0 | −1.46 | ✓ exists = **BIGTIME 2026-11-27 00:22:39**, 1 row *outside* my `created_at < '2026-11-27'` window |
| `gate_blocked=0` converted | **2** | 2 | +9.66 | ✓ = **CRV +9.267 (EXECUTED)**, **GMX +0.396 (APPROVED)** — both won |

- **p-value reproduces:** `0.5283**25 = 1.18e-07 ≈ 1.19e-07` → their null was the population **net** WR (52.83%), not 0.5. Confirmed.
- **Off-by-one in the text:** "25 were blocked" but the parenthetical 14+5+3+3+1 = **26**. `gate_blocked=1` count inside the window is exactly **25** (17 EXEC-FAIL + 6 CTX-GATE + 1 OVERSOLD-KNIFE + 1 SHORT-RSI-HARD-FLOOR), 25/25 wins — so the 25/25 is real *for that flag*, and the parenthetical mixes bases.
- **Two blocked fires DID lose**, in the same fire population: BIGTIME (BTC-CRASH) **−1.456** and USELESS (blocked@approval maxxed-vol) **−2.101**. Including them: **25/27, p = 1.0e-05** (still significant, 2 orders weaker). So "blocked fires never lose" is false; "the RSI-gate-blocked subset went 25/25" is true.
- **Dedup (mandatory, #239):** blocked cohort dedups to **10 events, 9 wins, sum +11.62 → p = 0.0167** (vs 0.5283). Knife-only dedups to **5 events, 5 wins, sum +11.42 → p = 0.041** (add the `oversold-knife` approval block = 6/6, p = 0.0217). The claim's p=1.19e-07 **overstates by ~5 orders of magnitude** once pseudo-replication is removed — and the prior audit on this exact signal already recorded the same failure mode: *"#220: grind_breakout_short blocked cohort 34 raw (28W, binom p=0.00010) → 18 deduped (12W, p=0.1189) = NOT significant"*.
- **PnL concentration:** CRV alone = **+27.8 of +37.1 = 74.9%** of the cohort net, and it is **3 duplicate rows of one token-event**. Ex-CRV: 25 rows, sum +9.3; dedup ex-CRV knife: 4 events, sum +2.15.

**Claim 4 — Halves: first 15d 100% n=14, second 15d 92.9% n=14 → PARTIAL (reproduces as ROW-halves, not as 15-day halves)**

```python
rows[:14] -> 14/14 = 100.0%   sum +14.39
rows[14:] -> 13/14 = 92.9%    sum +22.71     ✓ matches the claim exactly
# but by actual day offset from first row:
first 15d -> n=23, 22W = 95.7%, sum +35.55
second 15d -> n=5,  5W = 100.0%, sum +1.54
```

23 of 28 rows land in the first 8 days (10-29 ×13, 10-30 ×4, 11-04 ×1, 11-05 ×5). The "15d halves" are row-halves that cut through a single 2-day cluster (17/28 rows = 60.7% on 2026-10-29+10-30 alone). **Same-sign holds on either reading**, so the bar survives — but the label is wrong and the halves are not independent time periods.

**Claim 5 — Token concentration: top-5 = 75.9%; excl top-2 (MET,JUP) WR 94.4% n=18 → PARTIAL (holdout limb exact; top-5 limb does not reproduce)**

```python
top tokens: MET 5, JUP 5, PONS 5, INJ 4, CRV 3, ALT 2, NEAR/USELESS/WLFI/GMX 1 each
top5 = 22/28 = 78.6%     [claim: 75.9%]  -> does NOT reproduce (75.9% = 22/29, i.e. only if
                                            computed over 29 fires including the unclosed-at-claim
                                            BIGTIME BTC-CRASH row — a basis mismatch with n=28 closed)
excl MET,JUP: n=18, 17W = 94.4%, sum +34.44   ✓ exact
```

Direction of the claim holds (raw concentration >70% → bar (v) FAIL as claimed) but the stated number is off by 2.7pt.

**Claim 6 — Re-measure the shadow book now (rolling 30d to 2026-12-10) → measured myself**

```sql
SELECT COUNT(*), SUM(CASE WHEN net_pnl_pct>0 THEN 1 ELSE 0 END),
       ROUND(AVG(net_pnl_pct),3), ROUND(SUM(net_pnl_pct),1)
FROM shadow_trades WHERE source='grind-breakout-' AND direction='SHORT' AND closed=1
  AND created_at >= datetime('now','-30 days');
-- n=7  w=6 (85.7%)  avg +0.063  sum +0.44
-- dedup (token,created_at): n=4  w=3  sum -0.42   <-- NEGATIVE
```

Window rows: INJ ×4 (hard-floor/death-band blocks, +0.287), GMX (+0.396 converted), BIGTIME (−1.456 BTC-CRASH), DOGE (+0.356 blocked@approval oversold-knife). **Zero `RSI knife floor` blocks in the last 30 days** — the entire 14-row knife cohort lives in the 10-29/10-30 cluster. Deduped rolling-30d book is **negative**.

---

**Verdict: PARTIAL — do NOT ship the waiver on this evidence.**

The disposition's headline numbers reproduce as *raw-row arithmetic*, but every load-bearing inference collapses under the dedup convention the same registry mandated (#239) and under basic concentration checks:

1. **Effective n for the waiver is 5, not 14 and not 28.** The waiver touches only `OVERSOLD_SHORT_RSI_MAX` (knife). Knife-blocked events dedup to **5/5, p=0.041** vs population — marginal, single-digit n, 77% of the PnL one CRV event.
2. **Bar (i) n>=20 fails deduped (n=11).** The entry itself flags bar (v) and (vi) but records (i) as "MET (28)" — that MET is raw-only.
3. **The re-read has already decayed:** rolling 30d = 7 raw / **4 deduped, sum −0.42**, 0 knife blocks. The entry's own substitute bar (vi) — *"staged shadow re-read n>=35 all-positive before ANY ship"* — is nowhere near met (7 vs 35), and on the deduped basis the recent book is negative.
4. **Survivorship/artifact checks:** 2 blocked fires lost (BTC-CRASH −1.46, maxxed-vol −2.10) once you widen past the RSI-gate subset; 60.7% of rows sit on 2 days; 74.9% of net sum is one token triple-counted; the population contrast is confounded by 59% NULL `rsi_14`.
5. **Economics are immaterial either way.** `net_pnl_pct` already deducts fee 0.04% + slippage 0.10% (`shadow_trader.py:1396`). Converted to dollars at $11 notional: raw cohort **$4.08/30d**, deduped blocked **$1.28/30d**, knife-scope deduped **$1.26/30d** (of which **$1.02 is CRV**), knife ex-CRV **$0.24/30d**. At current fire rates the waiver would add ~0 knife trades/30d anyway.

**Confidence: HIGH** — every figure above is from SQL/Python executed in this session; the two claims that failed to reproduce (top-5 75.9%, pop n 56,280 / WR 55.6%) were re-run across four window variants before calling them non-reproducing.

**Notes / what is warranted:**
- **No ship.** Default `NO-SHIP` stands. The entry's blocking requirements are all still unmet: (a) this independent verification says the evidence is dedup-thin; (b) **CEO sign-off is mandatory regardless** — this gate was added 2026-10-31 after the CASHCAT oversold-short loss and the BANANA lesson, and `hermes_constants.py:1323` is explicitly a global last-line-of-defense with a `CEO_PROTECTED`-class history; (c) the 14d staged re-read at n>=35 all-positive has 7 rows after 30d — structurally on pace to miss 12-11.
- **If it is ever revisited,** the bar must be stated deduped: `>=20 INDEPENDENT (token,day) events` (the #220 re-open condition), knife-scope only, with the CRV event reported ex-influence, and the p-value computed against the *rsi-available* population (43.2%), not the 59%-NULL-missing all-SHORT row set.
- **Correction owed to the registry:** entry `amplify-grindbreakout-short-knife-exempt` should not cite raw n=28 / p=1.19e-07 without the #239 dedup alongside — the same file that carries `gate-shadow-dedup-convention` ("every quoted fwd mean must be token-day deduped first … consumers quoted event-level are wrong"). This is the exact defect class that entry was written to prevent.
- **Sideways finds:** (1) `blocked@approval n=3` includes a `maxxed-vol` block — the disposition's phrase "25 blocked by RSI gates" is 24 RSI + 1 vol; (2) the BTC-CRASH row (BIGTIME) sits at `created_at 2026-11-27 00:22`, outside a clean 30d-to-claim window — the claim's breakdown and its n=28 closed count are on two slightly different bases; (3) current `pipeline.log` shows `grind-breakout-v2+` LONGs being killed by `DailyFillCap` and `PRESERVE-MERGE-BLOCK` — unrelated to this entry, but the v2 family's fill path is being throttled and nobody has dispositioned it.

**Bottom line for the CEO:** the signal's raw shadow record is real and impressive-looking, but it is 11 independent events, 5 of which are what this waiver is about, 77% of the money is one CRV print, and the last 30 days produced zero knife blocks and a negative deduped book. Waiving a global oversold defense on that is not warranted. Re-measure after the 14d staged re-read; if the substitute bar n>=35 all-positive is hit *deduped*, reopen.
