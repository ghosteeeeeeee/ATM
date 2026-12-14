# BRIEF: T — post-kill follow-up: "are we net-profitable? which signals still bleed?" (2026-12-14)

## T's words (verbatim intent)
"Follow up with the CEO — look at the last 200 trades, **are we net-profitable? Which signals
are still bleeding P&L.**"
→ Direct questions, data below. The deeper issue for the CEO: the 12-08 verdict projected
NS1 → +$0.010/T and +$0.25/day after the pc+ kill + maker GO — **both shipped, and the numbers
got WORSE. The projection missed; diagnose why and re-rule.**

## Parent's verified data (PG, 2026-12-14 17:1xZ — trust, spot-check)

### Q1: Are we net-profitable? NO.
- **Last 200 (window 12-03 → 12-14): gross −$1.91, fees $2.20, NET −$4.11.** Fees now EXCEED
  the gross loss — the worst window yet.
- **7d post-kill: 86 trades, net −$3.04 → NS1 = −$0.035/trade** (pre-kill was −0.0044; the
  verdict projected **+0.010**). **≈ −$0.43/day actual vs +$0.25/day expected — a ~$0.68/day miss.**
- Direction 7d: **LONG 73 fills −$3.00 · SHORT 13 −$0.04** (ratio 5.6:1 — WORSE than the
  pre-kill 4.07:1; the verdict projected 2.67:1).

### Q2: Which signals still bleed (7d post-kill, net-of-fee)
| signal | n | WR | net | note |
|---|---|---|---|---|
| warrior-sr-confirm+ | 10 | 20% | **−0.80** | n approaching the n≥15 monitor bar |
| r2v2-long3 | 7 | 14% | **−0.77** | its clonehunt CLOSED dead-cell — still trading? |
| btc-pump-rider+ | 19 | 42% | **−0.75** | was 66-75% WR — DEGRADING badly |
| jup-liq+ / bb-bounce+rider combo | 1 each | 0% | −0.43 | one-offs |
| guardian_orphan | 5 | 0% | −0.10 | **NEW signal type, first seen 12-13 12:31 — unknown provenance** |
| (last-200 totals) pump-chain+ | 36 | 28% | −2.07 | **PRE-kill only — kill VERIFIED holding: 0 fills after 12-08 16:45 (37 fills all before)** |
| jup_yolo_mirrored | 31 | 61% | −0.81 | fee-eaten (recurring) |
| volume-buildup− | 4 | 50% | −0.62 | 4 trades, large per-trade loss |
| atr-trend− | 4 | 50% | −0.52 | scoped-keep in HIGH+NORMAL |

### The maker anomaly (needs diagnosis BEFORE the 12-12 read)
- **[MAKER-SHORT]: 112 log lines = 65 attempts, 0 FILLED, 65 MISSED** — the live maker has a
  0% fill rate vs the shadow's measured **93.6%**. Fee save = $0 while it churns claims.
- Miss lines read: `offset=0.05% missed — None, notional_usdt=None, entry_price=None` —
  **the miss log carries NULL fields** (possible defect: order-placement fields not captured,
  or placement itself failing before order id).

### Context
- Kill + maker + direction line all shipped 12-08 (commits 595304fc/5f90f667). pc+ kill held.
- 12-12 batch (prearm/exitstack/maker read) — what did the runner/auditor adjudicate? Parent's
  session does not have the 12-12/12-13 read outcomes — CHECK them (they may already answer
  part of this).

## Questions to rule (decide + implement, per T's standing mandate)
1. **Why did the +$0.25/day projection miss by ~$0.68?** Decompose: (a) pc+ kill worked but
   the bleed RE-ASSIGNED to warrior/r2v2/rider — were those in the verdict's ex-pc+ baseline
   (ex-pc+ longs measured 65.3% WR breakeven pre-kill — post-kill they're 42% WR at −0.75 for
   rider alone — did the regime shift, or did the projection's baseline not generalize?),
   (b) fees ($2.20/200) still exceeding gross, (c) anything the kill UNBLOCKED (hotset slots
   now free for worse signals? — check what replaced pc+ in the long hotset).
2. **Rule each bleeder:** warrior-sr (n=10, at what point does the monitor become a kill?),
   r2v2-long3 (still trading after its cell closed dead — kill line?), btc-pump-rider+ (42% WR
   degradation — bar or hold?), volume-buildup− (4T −0.62), guardian_orphan (IDENTIFY IT —
   what emits this, is it supposed to trade, 0% WR).
3. **The maker 0/65:** diagnose shadow-vs-live divergence (offset too wide for live spread?
   20s window? placement failing — the NULL fields suggest checking whether an order is even
   placed) and rule: fix/adjust offset/revert to taker until the 12-12-style read passes on
   LIVE fills. Money path — decide now.
4. **The net-positive hunt, restated:** NS1 −0.035 (worse than pre-kill). What is the actual
   ranked path now — the verdict's levers clearly under-delivered; re-rank with post-kill data
   (exitstack/prearm pool, the bleeder cuts above, fee line, direction mix 5.6:1 unresolved
   until 12-15 — pull that recheck forward?).
5. Deliver: decision table with what ships now (flags/registry/gates — parent executes
   immediately), each with revert.
Constraints: no blanket kills, protected flags, net-of-fees, token-day dedup, flag polarity,
speed mandate. Read-only consult whose rulings the parent implements — decide.
