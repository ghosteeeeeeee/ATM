# CONSULT RUN 20261221T014344Z (UTC)

You are running a BOUNDED, READ-ONLY consult. Base persona/rules follow after this block.

## HARD LIMITS (this run)
- **BUDGET: ~45 minutes (extended consult: CEO_CONSULT_BUDGET=2700s). This is a DEEP consult — work the question thoroughly: read the relevant code (cite file:line) and run the SQL you need to verify every number you cite. Still READ-ONLY — recommend, do not edit. Depth welcome; the ~400-word soft cap below does not apply when the brief demands a detailed answer.**
- **READ-ONLY. Do NOT edit ANY file. Do NOT change params, flags, or blacklists.**
- Do NOT develop signals. Do NOT tune signals. Do NOT dispatch subagents.
- Do NOT write to ceo_report.md or ceo_kanban.md — answer HERE, in this session.
- No session lock is held. If you believe an edit is needed, say so as a recommendation and stop.

## THE QUESTION
Answer the directed brief below. Verify any numbers you cite with a quick query (base prompt SQL rules apply — never trust old reports). Give a clear VERDICT (approve/reject/modify + rationale). If the brief asks for a review, lead with the verdict, then the reasons.

--- BRIEF ---
# BRIEF: T — "more net-negative than ever, what's going on, which signals bleed?" (2026-12-21)

## T's words (verbatim intent)
"We seem **more net-negative than ever**, what's going on? Which signals are still bleeding??"
→ Third consecutive deterioration question (12-14: −4.11, 12-17: −4.89, now −6.60). The CEO
must give the complete diagnosis AND rule what happens now — including the standing
circuit-breaker, which the parent's check suggests has been in breach-state for a long time.

## Parent's verified data (PG + state file, 2026-12-21 01:41Z — trust, spot-check)

### Deterioration
| Window | n | NET | NS1 |
|---|---|---|---|
| last-200 (12-06→12-20) | 200 (gross −4.41, fees 2.19) | **−6.60** | −0.033 |
| 7d | 90 | −2.49 | −0.0277 |
| 48h | 24 | −0.60 | −0.0251 |
| **24h** | 11 | **−0.91** | **−0.0823** |
| since LONG-BIAS enforce (12-17 23:45) | 41 | −0.77 | −0.019 |

**The 12-19 checkpoint (NS1 ≥ −0.010) is MISSED** (−0.0277) — second consecutive missed goal
after 12-17. 24h at −0.0823 is the worst rate yet.

### THE STRUCTURE (parent's check — the real story)
- **7d armed: 48T +$2.40 · 7d unarmed: 42T −$4.89** — armed side is HEALTHY; **100%+ of the
  bleed is unarmed trades** (same structure as the 12-17 post-batch cut: armed +0.79/unarmed
  −2.23). Arm rate ~52% by count but the unarmed cohort owns every loss dollar.
- **Circuit-breaker state file (`brain/analysis/.goal_metrics_state.json`, updated
  12-20 22:46):** `net $/trade 7d` consecutive-fail = **81 runs**, `net 72h` = 80,
  `payoff` = 181. Fresh: **NS1 −0.0277 < −0.010 ✓ AND NS2 (30d) −8.96 < −8.00 ✓ — BOTH
  limbs breached, consec ≫ 3.** Per the 2026-11-22 replacement-fold spec the breaker's
  condition ("both limbs ×3 consecutive runs → CEO recommends shadow-only to T") has been
  MET for a long time — but no shadow-only recommendation appears to have reached T (kanban
  KPI-FAIL lines visible only around 11-22; verify whether --kanban is running at CEO rounds).
- LONG-BIAS-ABOVE enforce: **121 blocks** ✓ live and working (latest 12-20 20:14 ETC) — but
  it can't fix the unarmed bleed (it blocks at birth; unarmed happens at exit management).

### Bleeders (last-200, net-of-fee)
jup_yolo_mirrored **39T −1.27** · **btc-pump-rider+ 54T −1.25 (REGRESSED — was +0.21/85%WR
at the 12-17 post-batch cut; slice post-12-17)** · warrior −0.93 + r2v2 −0.77 + pump-chain+
−0.53 (all pre-kill window) · **pump-chain-v6- combo −0.45 (T NEVER ACKED the short-family
kill — it traded again)** · bb-squeeze+ **flipped negative** (18T −0.24, was +0.51 at 12-14) ·
jup-liq −0.24 · atr-trend− −0.20 · pump-chain- −0.19. POSITIVE: atr-trend+ 8T 75% +0.27 ·
continuation+ 6T 83% +0.07.
**7d direction: LONG 72 −1.20 · SHORT 18 −1.29 — shorts now the WORSE side per-trade.**

## Questions to rule (decide + implement — this is the third deterioration in a row)
1. **The circuit-breaker has fired — rule its consequence NOW.** Its spec: recommend
   shadow-only to T. T's standing posture is "we are here for the volatility, trade" —
   reconcile: (a) present the shadow-only recommendation to T as the CEO's formal rec (with
   the honest number: armed +$2.40/7d proves the edge exists but the unarmed hole owns the
   bleed), (b) or rule the breaker's interpretation wrong (e.g. unarmed ≠ strategy → the
   breaker measures execution failure not edge failure → propose the targeted alternative),
   (c) or fix the alerting gap (81 consecutive fails and T never heard about it — why isn't
   --kanban running each verifier round?). Rule ONE, with T-facing wording.
2. **THE unarmed hole is the whole problem now** (armed +2.40 vs unarmed −4.89/7d):
   diagnose WHY trades exit unarmed (arm tripwire status, prearm enforce effects, trail-arm
   timeouts, chop structure) and rule the fix with bar — this is where every dollar is.
   Note the prior adjudications: stall-stack NO SHIP (#392), prearm-20m escalation
   WITHDRAWN (#380), arm-rate is a Tier-O display KPI — the CEO must find what has NOT been
   tried and can be, or explain why unarmed losses are irreducible at current size.
3. **Bleeder rulings:** rider regression (post-12-17 slice — the HOLD's revert clock),
   bb-squeeze+ flip (its12-19/12-24 monitors), jup (12-23 re-measure status), pump-chain-v6-
   (the owed T-ack — T is reading this: put the kill in front of him AGAIN with the
   post-ack-delay cost), pump-chain- family.
4. **New goal?** 12-19 checkpoint missed, 12-22 NS1≥0 now unreachable (24h at −0.082) —
   re-set with a realistic bar or stop promising dates (rule the policy: dated goals keep
   failing → switch to the checkpoint-only cadence?).
5. Deliver: the T-facing "what's going on" answer (2-3 sentences, honest), decision table
   (ships now + revert), and what T should see in 48h.
Constraints: no blanket kills, protected flags, net-of-fees, token-day dedup, flag polarity,
speed mandate. Read-only consult — rulings the parent executes immediately.
--- END BRIEF ---

## OUTPUT
Print your answer to this session (stdout). Do NOT append to any report file. Max ~400 words unless the brief demands more detail.
