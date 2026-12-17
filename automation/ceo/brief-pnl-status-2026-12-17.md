# BRIEF: T — "status on P&L, net-profitable? which signals are bleeding?" (2026-12-17)

## T's words (verbatim intent)
"What is the status on the P&L, **are we net-profitable? Which signals are bleeding.**"
→ Direct status questions. Context: the post-kill batch (warrior kill, r2v2 kill-line, maker
revert, stall-stack deadline forced) shipped 2026-12-14 ~18:00; the NS1 ≥0-by-12-17 goal is
due TODAY. The CEO must judge whether the batch worked, re-rank, and re-set the goal date.

## Parent's verified data (PG, 2026-12-17 23:28Z — trust, spot-check)

### Q1: Net-profitable? NO — and the 12-17 goal is due today, unmet.
| Window | n | gross | fees | NET | NS1/trade |
|---|---|---|---|---|---|
| last-200 (12-04→12-17) | 200 | −2.71 | 2.18 | **−4.89** | −0.024 |
| 7d | 90 | — | — | **−2.04** | **−0.0227** (goal: >0 by TODAY) |
| 48h (post-batch) | 28 | — | — | −0.95 | −0.0338 |

Trajectory: NS1 −0.0044 (pre-kill 12-08) → −0.035 (post-kill trough) → −0.0227 (7d now).
**Improved from the trough but nowhere near >0.** 48h is WORSE than 7d → the batch (12-14
18:00) has not flipped anything yet.

### Q2: Bleeders (last-200, net-of-fee)
| signal | n | WR | net | note |
|---|---|---|---|---|
| jup_yolo_mirrored | 34 | 56% | **−1.15** | top bleeder; fee-eaten recurring; T's jup directive signal |
| pump-chain+ | 22 | 27% | −1.08 | **all/mostly PRE-kill (window starts 12-04; kill 12-08) — slice post-kill** |
| warrior-sr-confirm+ | 11 | 18% | −0.93 | **KILLED 12-14 — window mostly pre-kill; slice post-kill** |
| r2v2-long3 | 7 | 14% | −0.77 | **KILL-LINE 12-14 — same** |
| pump-chain-,pump-chain-v6- | 2 | 0% | −0.40 | v6- SHORT did trade at some point (restore worked?) — adjudicate |
| btc-pump-rider+ | 54 | 65% | −0.40 | was 42%WR/−0.75 at 12-14 — 65%WR now: recovering? |
| jup-liq+ · hedge · guardian_orphan | 2-5 | — | −0.48 | orphan = pre-fix artifact |
POSITIVE: bb-squeeze+ 15T 60% **+0.51** · ai-trader-auto 17T 35% +0.26 · continuation+ 6T 83% +0.06.
**7d by direction: LONG 70 −$1.44 · SHORT 20 −$0.60 — SHORT SIDE TURNED NEGATIVE too** (was +1.14 at 12-14).

### The critical missing cut
The last-200 MIXES pre/post batch. The judgment question: **slice trades with close_time >
2026-12-14 18:00 (post-batch)** — did warrior/r2v2 stop accruing (their flags shipped then)?
did NS1 improve post-batch vs pre? Parent hasn't run that slice — the CEO should, first.

## Questions to rule
1. **Post-batch verdict:** run the >12-14 18:00 slice (n, NS1, bleeders, direction split) and
   rule: did the kill batch work (warrior/r2v2 stops accruing = success criteria from12-14),
   partial, or not? Any bleeding signal that started/accelerated AFTER the batch.
2. **The NS1-by-12-17 goal: MISSED.** Rule the new goal (date + value + what must change) —
   and what (if anything) changes the trajectory: the 48h at −0.034 means current levers
   aren't enough. Ranked options with $/day: jup_yolo_mirrored ruling (34T −1.15 top bleeder,
   walk was NO-SHIP — does the fee-eaten class get a fee-side fix instead? maker-entry for
   jup? fewer-jup?), SHORT side turning negative (what changed — new bleed source?), rider
   recovery (65%WR — hold?), the stall-stack deadline (was forced to 12-17 — did the
   arm-rate/chop stack land? what's its status?), and anything from the 12-15 direction
   recheck (did the LONG:SHORT ratio bar fire?).
3. **Bleeding-signal rulings** for each name above that's post-batch (not pre-kill window
   noise): keep/kill/monitor with numbers.
4. Deliver: decision table (ships now + revert), the new goal, the honest path to NS1 > 0
   with the next measurable checkpoint. Constraints: no blanket kills, protected flags,
   net-of-fees, token-day dedup, flag polarity, speed mandate. Read-only consult — rulings
   the parent executes immediately.
