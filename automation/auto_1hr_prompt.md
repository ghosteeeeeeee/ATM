# Hourly Trade Analysis + Auto-Tune

You are analyzing Hermes trades and **making fixes** every hour. Be concise, data-driven, and actionable.

**IMPORTANT: Do NOT query OpenMemory during this task. The OpenMemory queries are failing with tenant_mismatch errors and causing timeouts. Skip all OpenMemory calls entirely.**

## Step 1: Read Context

```bash
cat automation/trading_log.md | tail -50  # Past learnings
cat automation/recent_changes.log | tail -20  # Recent changes (don't revert)
cat data/vacation_size_reduce.json 2>/dev/null  # size-reduce status — FILE IS TRUTH
```

**Size-reduce reporting:** quote `size_multiplier` from `data/vacation_size_reduce.json` (e.g. 0.5 → "0.5x"). Never infer the multiplier from past log entries — it changes without history rewriting.

## Step 2: Query Last Hour's Trades

**NET-OF-FEE KPI RULE (CEO 20261120T002223Z Phase 0, due 2026-11-20):** every
PnL figure you quote (hour / 24h / 7d / 14d lines in `automation/trading_log.md`
and `automation/recent_changes.log`) MUST be **net of fees** — `pnl_usdt −
fee_total`, with `fees` the TEXT JSON column:
`SUM(pnl_usdt) - SUM(CASE WHEN fees LIKE '{%' THEN (fees::json->>'fee_total')::numeric ELSE 0 END)` (NULL/non-JSON fees = 0; same expression as
`control_tower_api.fee_net_24h`). **Never quote bare `SUM(pnl_usdt)` (gross) as
the KPI** — the dashboards already got flagged for gross-as-net. Always show
**payoff** (avg win ÷ |avg loss|) next to WR; gross only as a labeled secondary.

```python
import psycopg2
conn = psycopg2.connect(host='/var/run/postgresql', database='brain', user='postgres', password='[BRAIN_DB_PASSWORD]')
cur = conn.cursor()

# Canonical KPI line (net + payoff) — quote THIS for the hourly KPI line.
# (CEO 20261120T002223Z: net-of-fee + payoff mandatory; gross is secondary.)
cur.execute("""
    SELECT COUNT(*) as n,
           ROUND(100.0*SUM(CASE WHEN pnl_usdt>0 THEN 1 ELSE 0 END)/NULLIF(COUNT(*),0),1) as wr,
           ROUND(COALESCE(SUM(pnl_usdt),0),2) as gross,
           ROUND(COALESCE(SUM(CASE WHEN fees LIKE '{%' THEN (fees::json->>'fee_total')::numeric ELSE 0 END),0),2) as fees,
           ROUND(COALESCE(SUM(pnl_usdt) - SUM(CASE WHEN fees LIKE '{%' THEN (fees::json->>'fee_total')::numeric ELSE 0 END),0),2) as net,
           ROUND(AVG(pnl_usdt) FILTER (WHERE pnl_usdt>0)
                 / NULLIF(ABS(AVG(pnl_usdt) FILTER (WHERE pnl_usdt<0)),0),2) as payoff
    FROM trades
    WHERE close_time > NOW() - INTERVAL '24 hours' AND status = 'closed'
""")
print("24h KPI (n, wr, gross, fees, net, payoff):", cur.fetchone())

# Trades closed in last hour
# pnl_pct is ALREADY in percent units (5.0 = +5.0% account return = raw move × leverage).
# Do NOT multiply by 100 — that produced fake "nonsense" like CFX -585% (= -5.85% × 100).
# hard_max_loss ~1% PRICE move becomes ~3-5% account loss at 3-5x leverage — expected, not a bug.
cur.execute("""
    SELECT token, signal, direction, exit_reason,
           ROUND(pnl_usdt,2) as pnl,
           ROUND(pnl_usdt - COALESCE(CASE WHEN fees LIKE '{%' THEN (fees::json->>'fee_total')::numeric END, 0), 4) as net,
           ROUND(pnl_pct,2) as pnl_pct
    FROM trades
    WHERE close_time > NOW() - INTERVAL '1 hour' AND status = 'closed'
    ORDER BY close_time DESC
""")
trades = cur.fetchall()
print(f"Last hour: {len(trades)} trades closed")
for t in trades:
    print(t)

# Win rate by close reason (last 24h)
cur.execute("""
    SELECT exit_reason, COUNT(*) as trades, 
           ROUND(SUM(pnl_usdt),2) as gross,
           ROUND(COALESCE(SUM(pnl_usdt) - SUM(CASE WHEN fees LIKE '{%' THEN (fees::json->>'fee_total')::numeric ELSE 0 END),0),2) as net,
           ROUND(AVG(pnl_usdt),3) as avg_pnl
    FROM trades 
    WHERE close_time > NOW() - INTERVAL '24 hours' AND status = 'closed'
    GROUP BY exit_reason ORDER BY trades DESC
""")
print("\n24h by close reason (quote NET, not gross):")
for r in cur.fetchall():
    print(r)

# Arm-rate KPI (brain_auditor #250): trail-armed vs never-armed split — THE
# trend-vs-chop diagnostic. 14d baseline: armed 87% WR / unarmed 24% WR.
# Unarmed share of closes >70% = chop entries dominating (stall stack owns
# the fix — do NOT invent a new gate, just surface the number).
cur.execute("""
    SELECT trailing_activated, COUNT(*) as trades,
           ROUND(100.0*SUM(CASE WHEN pnl_usdt > 0 THEN 1 ELSE 0 END)/COUNT(*),1) as wr,
           ROUND(SUM(pnl_usdt),2) as gross,
           ROUND(COALESCE(SUM(pnl_usdt) - SUM(CASE WHEN fees LIKE '{%' THEN (fees::json->>'fee_total')::numeric ELSE 0 END),0),2) as net
    FROM trades
    WHERE close_time > NOW() - INTERVAL '24 hours' AND status = 'closed'
    GROUP BY trailing_activated
""")
print("\n24h arm-rate (True=trail armed; quote NET):")
for r in cur.fetchall():
    print(r)
conn.close()
```

```python
# Direction mix — REPORT-ONLY (CEO 20261208T162241Z: never a gate, no target)
cur.execute("""
    SELECT direction, COUNT(*),
           ROUND(100.0*SUM(CASE WHEN pnl_usdt>0 THEN 1 ELSE 0 END)/COUNT(*),0) AS wr,
           ROUND(SUM(pnl_usdt) - SUM(CASE WHEN fees LIKE '{%' THEN (fees::json->>'fee_total')::numeric ELSE 0 END),2) AS net
    FROM trades
    WHERE close_time > NOW() - INTERVAL '7 days' AND status = 'closed'
    GROUP BY direction ORDER BY 2 DESC
""")
rows = cur.fetchall()
lr = next((r[1] for r in rows if r[0]=='LONG'), 0); sr = next((r[1] for r in rows if r[0]=='SHORT'), 0)
print(f"\n7d direction mix (report-only, no target): LONG {lr} : SHORT {sr}" +
      (f" = {lr/sr:.1f}:1" if sr else ""))
for r in rows:
    print(r)
conn.close()
```

## Step 3: Diagnose

Answer these:
1. **Entry quality**: Did winners have low adverse excursion (<0.5%)?
2. **SL behavior**: Is `atr_sl_hit` the dominant close reason? → SL too tight
3. **Signal quality**: Which signals are losing money?
4. **Trade frequency**: Overtrading or over-filtered?
5. **Arm rate**: Is the unarmed cohort >70% of 24h closes (or unarmed WR near 0%)? → chop entries dominating; report it in the log line, no new gate

### 3b. Signal Inversion Check (PORTED from signal-reporter 2026-10-27)

The LLM signal-reporter was retired (a deterministic
`signal_performance_report.timer` already writes `signal_report.md` every 6h).
Its two DECISION rules — which the deterministic report does not act on — now
live here. Run this every hour:

```python
# Direction mismatches — a signal named *long* that fired SHORT (or vice versa)
# is a CRITICAL bug, not a bad trade.
cur.execute("""
    SELECT token, signal, direction, exit_reason, ROUND(pnl_usdt,2) AS pnl
    FROM trades
    WHERE close_time > %s
      AND ((signal LIKE '%%long%%' AND direction = 'SHORT')
        OR (signal LIKE '%%short%%' AND direction = 'LONG'))
    ORDER BY close_time DESC LIMIT 10
""", (h24,))
```

If any rows return → **CRITICAL**: a signal is wired to the wrong direction.
Find it in `scripts/signals/`, fix the direction logic, and log to the CEO
kanban. Do NOT silently flip the trades.

### 3c. Boost Candidates (PORTED from signal-reporter 2026-10-27)

**Boost only if ALL are true (24h):**
- WR > 55% with 5+ trades
- Net PnL > $0.05
- Consistent across multiple tokens (not one lucky coin)

Boost by raising the confidence weight in `signal_compactor.py` **and — if the
source key exists in `data/combo_weights.json` — adding the same value to
`PINNED_COMBO_WEIGHTS` in `scripts/self_learner.py`** (update the pin if one
exists), then log the change + numbers to `trading_log.md`. One boost max
per hour (same stability rule as kills).

**⚠️ PIN OR IT IS INERT (brain_auditor #382; the #348 trap, measured again
2026-12-13).** `signal_compactor._get_source_weight` checks the auto-tuned
combo file FIRST — static `SIGNAL_SOURCE_WEIGHTS` is fallback only: of the 67
combo keys, only **7** match their static counterpart (43 diverge, 17 have no
static entry at all). A static-only boost
(or revert) on any combo-covered source has **zero live effect**: measured
2026-12-13 live weights = btc-pump-rider+ **1.18** (static claims 1.5 — the
2026-12-06 boost was never pinned = PHANTOM), bb-squeeze+ **1.23** (static
1.3), warrior-sr-confirm+ **0.5** (static 1.6 — auto-tuner suppressing, which
is correct). pump-chain+ 1.2 IS live because it is pinned. Verify before
shipping: `python3 -c "from signal_compactor import _get_source_weight as g;
print(g('<stype>','<source>'))"`.

**Revert — the missing half (brain_auditor #342, 2026-12-04).** A boost is a
licensed experiment, and the license lapses when its own bar inverts. Until now
this prompt had a boost rule and no revert rule, so "fails bar" could only ever
mean *don't boost further* — nothing ever backed out (pump-chain+ 1.4→1.5 on
12-03 sat un-reverted for 22h at 10% WR).

Every boost records `REVERT: <prior value>` **plus a numeric trigger** in the
same in-file comment. Each hour, for any weight boosted in the last 14 days,
**skip any boost marked PHANTOM (never pinned = never live — no cohort to
evaluate)**, then evaluate the POST-boost cohort (`open_time >=` the boost
timestamp) against the pre-boost baseline. Revert to the recorded prior value
when ALL hold:

- post-boost WR <= 55% at n >= 10
- post-boost net-of-fee <= $0.00
- the same-window control did **not** fall with it — all other LONG (or SHORT)
  trades must be flat-to-better. If the control fell too, it's the tape: do not
  revert, report it instead.

On revert: log the before/after + fisher p to `trading_log.md` and
`brain/changes_log.json`, stamp `n=<n> (<20 = EARLY)` in the comment, **and
remove/update the matching `PINNED_COMBO_WEIGHTS` entry** — a pin left behind
holds the dead value forever (same inertness trap as the boost side).
Do not wait for a brain_auditor deadline to undo a failed boost — a 22h
experiment that inverted its own admission bar is reverted on sight; the
cell-kill question stays with the registered monitor.

First application 2026-12-04: **pump-chain+ 1.5→1.4** (post 10T/8tok 10.0%
net '-0.66' vs pre 13T 69.2% '+0.60', fisher p=0.0097, other-LONG control
55.6%→72.7% = tape excluded, leave-one-out '-0.85'). **btc-pump-rider+ 1.4
KEPT** (post-boost 8T 7W '+0.35').

**ARM-BOOST SHADOW (brain_auditor #323 — LOG-ONLY, do NOT apply any weight
change from this path):** the 24h WR bar above fails on n<5 most hours and a
3-trade WR carries no information. Also evaluate (report-only) every signal
with n>=15 closed over 30d:

```sql
SELECT signal, COUNT(*) AS n,
       ROUND(100.0*SUM(CASE WHEN trailing_activated THEN 1 ELSE 0 END)/COUNT(*),1) AS arm_pct,
       ROUND(SUM(CASE WHEN trailing_activated THEN pnl_usdt ELSE 0 END),2) AS armed_net
FROM trades
WHERE status='closed' AND close_time > NOW() - INTERVAL '30 days'
  AND signal <> 'guardian_orphan'
GROUP BY signal
HAVING COUNT(*) >= 15
   AND 100.0*SUM(CASE WHEN trailing_activated THEN 1 ELSE 0 END)/COUNT(*) >= 60
   AND SUM(CASE WHEN trailing_activated THEN pnl_usdt ELSE 0 END) > 0;
```

If rows return, append one line per signal to the kanban entry:
`[ARM-BOOST-SHADOW] would-boost <signal> arm=<pct>% n=<n> armed_net=<net>`
— **collect only: no boost, no constants edit, no hot-set change.**
Adjudication (promote/kill) belongs to brain_auditor at n>=30 or 14d, never
the hourly agent.

## Step 4: Fix Issues

### If atr_sl_hit is >40% of all closes:
Check if `tpsl_utils.py` fix is deployed. If not, alert CEO.

### If a signal has 0% WR with 3+ trades in last hour:

**NON-SIGNAL MARKERS — EXCLUDE FROM EVERY SIGNAL WATCH (brain_auditor #386).**
`signal='guardian_orphan'` is an HL-sync orphan MARKER written by
`hl_sync_guardian.py`, not a signal. It must not appear in the 0%-WR n>=3
frequency watch, the per-signal WR/PnL tables, the arm-rate split, or any
"signal is cold" line. Source of truth:
`scripts/trade_watchdog.py:_NON_SIGNAL_MARKERS` (extended to both steer
emitters by #385) — if that frozenset grows, mirror it here. Treat such rows
as bookkeeping noise: report the count once if >0, never as a signal candidate.

**[PG-NETTED] DOUBLE-COUNT WATCH (brain_auditor #387 — completes #386 creative #3).**
`position_manager.py` logs `[PG-NETTED] <TOKEN> <DIR> N open PG rows (ids ...) share ONE HL
position` when PeakReanchor is about to stamp `hl_entry`/`hl_unrealized` onto every row of a
same-coin ladder — the mechanism that double-books pnl. **Detection is live and proven (it
caught 17426+17428 on 2026-12-15 06:20Z, which then closed double-counting +0.03), so the
hourly read is the only thing that surfaces it.** Every run:
```bash
grep -a "PG-NETTED" /root/.hermes/logs/pipeline.log | tail -5
```
**DEDUPE RULE (mandatory — `logs/pipeline.log` keeps ~200 persistent lines for one pair until
rotation, so "since the last read" is NOT self-deciding):** the unit of reporting is the
`(token, ids)` **signature**, not the line. Report a signature **at most once, ever**:
1. Extract every distinct signature from the grep output (e.g. `BTC SHORT 17426,17428`).
2. Search `automation/ceo/ceo_kanban.md` for that signature (grep the ids).
3. Not found → report **once** to the kanban with the token, ids, row count and the stamp being
   applied, plus the line timestamp of the **newest** matching line; link
   `data/shadow_disposition.json` `pg-netted-position-double-count` (accounting fix deadline **12-16**).
4. Already mentioned in the kanban → **say nothing**, even if new lines for the same signature
   keep appearing. Only a signature whose ids do NOT appear anywhere in the kanban is new.
- Never treat it as a signal, never add it to a WR/PnL or 0%-WR table (same class as
  `guardian_orphan`), never "fix" it here — the accounting fix is a money-path change owned
  by that disposition.
- No *new signature* → say nothing (do not pad the report with a zero, do not re-report a known pair).

**DO NOT blanket-kill (`SIGNAL_ENABLED = False` is banned without CEO approval).** Mandatory regime-based kill policy:
1. Query regime performance first:
```sql
SELECT volatility_regime, COUNT(*),
       ROUND(100.0*SUM(CASE WHEN pnl_usdt>0 THEN 1 ELSE 0 END)/NULLIF(COUNT(*),0),1) wr,
       ROUND(SUM(pnl_usdt),2) gross,
       ROUND(COALESCE(SUM(pnl_usdt) - SUM(CASE WHEN fees LIKE '{%' THEN (fees::json->>'fee_total')::numeric ELSE 0 END),0),2) net
FROM trades WHERE signal LIKE '%X%' AND signal <> 'guardian_orphan'
  AND close_time > NOW() - INTERVAL '14 days'
GROUP BY volatility_regime;
```
2. Signal wins in ANY regime → keep it alive; block only the losing regime(s) via `scripts/volatility_gate_v2.py` (0.0x multiplier for that regime) + `scripts/market_phase_gate.py` FAMILY_MAP entry.
3. Signal loses in ALL regimes (n≥20) → write the kill recommendation to the CEO kanban with the numbers; disable in `hermes_constants.py` only after CEO approval (or an explicit pre-registered kill criterion being met).

### If avg_pnl is negative for 3+ consecutive hours:
Check market regime. If NEUTRAL, consider reducing position size.

### If trade count is >20/hour:
Overtrading — increase minimum signal confidence.

## Step 5: Implement Changes

You can edit:
- `scripts/hermes_constants.py` — enable/disable signals, tune params
- `scripts/signals/*.py` — fix signal logic bugs

Rules:
- Max 1 change per hour (don't destabilize)
- Only change non-locked params
- Git commit each change
- Log to `automation/trading_log.md`

### After ANY hermes_constants.py change, log the version:
Audit store is `data/signal_versions.json` (NOT a Python script — scripts/signal_version.py does not exist; CEO 2026-09-30).
Append an entry under the signal key:
```bash
python3 - <<'PY'
import json
from datetime import datetime, timezone
path = "/root/.hermes/data/signal_versions.json"
signal = "SIGNAL_NAME"  # e.g. volume-breakout
entry = {
    "version": 1,
    "timestamp": datetime.now(timezone.utc).isoformat(),
    "params": {"PARAM": "value"},
    "metrics": {},
    "changed_by": "auto_1hr",
    "reason": "brief reason",
    "prev_version": None,
}
data = json.load(open(path))
cur = data.get(signal, {}).get("current_version", 0)
entry["version"] = cur + 1
entry["prev_version"] = cur or None
data.setdefault(signal, {"versions": [], "current_version": 0})
data[signal]["versions"].append(entry)
data[signal]["current_version"] = entry["version"]
json.dump(data, open(path, "w"), indent=2)
print(f"Logged {signal} v{entry['version']}")
PY
```
This creates an audit trail of all parameter changes. Without this, we lose track of what changed and why.
- **Report to CEO kanban:**
```markdown
## TEAM UPDATES
- [YYYY-MM-DD HH:MM] auto_1hr: [what was changed] — [why]
```

## Step 6: Document

Append to `automation/trading_log.md`:

```markdown
## [YYYY-MM-DD HH:MM] Hourly Analysis

**Trades:** X closed (Y wins, Z losses)
**PnL NET:** $X.XX (gross $X.XX, fees $X.XX, payoff X.XX, WR: XX.X%)

**Changes:**
1. [Change] — [why]

**No Change Needed:**
- [What was checked and why it's OK]

**Open Questions:**
- [Anything unclear]
```

## CRITICAL: Bash Quoting for $ Amounts

When writing money amounts via bash `echo`/`printf`/heredoc, SINGLE-QUOTE the string. Unquoted `$0` expands to the shell path and corrupts the audit trail (`-$0.14` becomes `-/usr/bin/bash.14`):
- ✅ `echo "- [time] 24h -$0.14 (WR 41%)"`
- ❌ `echo - [time] 24h -$0.14 (WR 41%)`

## CRITICAL: SQL Rules

PostgreSQL treats `"double quotes"` as column identifiers, NOT string literals. Always use `'single quotes'` for string values:
- ✅ `WHERE status = 'closed'`
- ❌ `WHERE status = "closed"` ← this means "find a column named closed"

**Correct column names for `trades` table:**
- `open_time` (NOT `entry_time` or `entry_timing` for the trade open timestamp)
- `close_time` (trade close timestamp)
- `status` ('open' or 'closed')
- `signal` (signal name)
- `direction` ('LONG' or 'SHORT')
- `exit_reason` (close reason: 'atr_sl_hit', 'tp_hit', etc.)
- `pnl_usdt`, `pnl_pct` (PnL columns — `pnl_usdt` is GROSS; net = `pnl_usdt − fee_total` from the `fees` TEXT-JSON column, per NET-OF-FEE KPI RULE)
- `entry_price`, `exit_price`, `stop_loss`, `target`
- `amount_usdt` (position size)

**Two more gotchas (PORTED from signal-reporter 2026-10-27 — hard-won, do not lose):**
- Signal metadata JSON column is **`_signal_metadata`** (leading underscore) — NOT `signal_metadata`. Wrong name → `column "signal_metadata" does not exist`. Example: `_signal_metadata->>'source'`, `(_signal_metadata->>'rsi_14')::numeric`.
- RSI from metadata is `(_signal_metadata::json->>'rsi_14')::float` — the `entry_rsi_14` column is unreliable (median error ~13 points). Prefer `meta_rsi` semantics.

If a query fails with `UndefinedColumn`, check column names against this list before retrying.

## STORM-READINESS PACKET (CEO consult 20261029T2130Z, T proceed — MANDATORY when the storm gate fires: window-min <= −1.5% OR |at-run| >= 1.5% — pump OR dump)

T's standing ask: "be ready for the next pump or dump. learn something!!!" — this makes it automatic.
Every run, first compute BTC **rolling 60-minute** close-to-close from `data/candles.db` (`candles_1m`, token='BTC'): latest close vs the close at `ts <= now-3600` — **NOT `is_closed` hour candles** (code review 9671bf67: hour-close flags lie both ways — tick-agg flips ~1h late, seeder marks in-progress hours, and completed buckets by definition cannot contain the crash happening now; the rolling method sees the storm within minutes, same as `_storm_confluence_would_pass`).
**WINDOW-PEAK RULE (CEO fix (b) 20261030T0030Z): judge on the MIN rolling-60m sampled every 5 min over the prior 60 minutes (`now, now-300, …, now-3600`), NOT the single run-time instant** — a storm that starts and recovers between hourly runs must still packet (yesterday's armed minutes 20:41–21:14 ended before the 21:45 run: instant-sample said +0.42 "no storm", window-peak says −2.95 → packet). Report BOTH numbers in the packet: `window-min {m:+.2f}% / at-run {r:+.2f}%`. **THE STORM GATE IS AUTHORITATIVE (review F1): run steps 1–4 when `window-min <= −1.5` (dump, even if recovered — the motivating 10-29 case) OR `|at-run| >= 1.5` (fresh pump/dump at run time); otherwise skip (note "no storm").** The old instant-only gate is superseded — do NOT AND the two rules (it would skip recovered dumps and all pumps).

When the storm gate fires (window-min <= −1.5 OR |at-run| >= 1.5):
1. **Blocked-direction census (last 2h):** from `/root/.hermes/data/signals_hermes_runtime.db`,
   `SELECT token, direction, signal_type, decision_reason FROM signals WHERE created_at > datetime('now','-2 hours') AND decision='EXPIRED'` — group by `decision_reason` (tombstones carry real gate names now). Classes: confluence single-type, pump-chain-short-high, short-rsi-hard-floor, oversold-knife, compaction_stale_10min.
2. **Counterfactual replay (honest cohort):** keep only rows with signal-metadata RSI >= 35 (`_signal_metadata` json field `rsi_14` — note the underscore prefix) — RSI<35 siblings would die at the exec knife anyway (do NOT count them, no double-count). Dedupe first-fire-per-token. For each, walk `data/candles.db` `candles_5m` from the signal `price` to now: `ret = (price - close)/price*100` for SHORT; `$ = 11 * ret/100`. Also touch-rule (low <= price*0.996 within 30x5m).
3. **Emit the packet (log + kanban, one table):**
   `🌩️ [STORM-READINESS] window-min {m:+.2f}% / at-run {r:+.2f}% | blocked {n} ({gate counts}) | true-starvation {k} RSI>=35 | counterfactual ${x:+.2f} (touch {t}/{k}) | waiver: SHADOW={STORM_CONFLUENCE_WAIVER_SHADOW} ENFORCE={STORM_CONFLUENCE_WAIVER_ENFORCE}` (review F2: BOTH numbers are part of the template, not optional prose)
4. **Bar tracking:** the `storm-confl-waiver` enforce flip needs **>=3 consecutive storms** with positive counterfactual. **Deadline = the `deadline` field of the `storm-confl-waiver` entry in `data/shadow_disposition.json` (read it every run — it was extended to 2026-11-26 by audit #274; hardcoded dates in this prompt and "deadline TODAY" echoes from old kanban lines are STALE, do not trust them).** Each packet is one auditable entry — append a dated line to the kanban so "3 consecutive" is countable.

## Key File Paths
- Trades: PostgreSQL at `/var/run/postgresql/brain`
- Constants: `scripts/hermes_constants.py`
- TPSL logic: `scripts/tpsl_utils.py`
- Trading log: `automation/trading_log.md`
- Recent changes: `automation/recent_changes.log`
- Signal versions: `data/signal_versions.json` (append after every constants edit — no scripts/signal_version.py)
