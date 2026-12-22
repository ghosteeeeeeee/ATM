# AGENTS.md — Hermes Trading System

## Quick Reference

- **Language:** Python 3 (no frameworks, no build step — raw scripts + SQLite + systemd)
- **Run pipeline:** `python3 scripts/run_pipeline.py` (acquires lock at `/tmp/hermes-pipeline.lock`)
- **Init/reset DBs:** `python3 scripts/signal_schema.py`
- **Test a single script:** `python3 scripts/price_collector.py` (or any step in isolation)
- **Logs:** `tail -100 /root/.hermes/logs/pipeline.log`
- **Architecture detail:** `/root/.hermes/ATM/ATM-Architecture.md`
- **SOPs:** `brain/SOPs.md` — standard operating procedures (plans, commits, signals, debugging, memory)

## 🎯 Trading Philosophy

**Every pump is a LONG opportunity. Every dump is a SHORT opportunity. Every trade should be a winner — in expectancy: net-of-cost positive per trade is the only win that counts; hit rate is a diagnostic, not a goal.** (Reframed 2026-11-22 with T's approval — the hit-rate reading of the old line selected the losing population: payoff<1.0 signals = 23 at −$9.21 with the system's HIGHEST win rates. Momentum doctrine above untouched. See `brain/2026-11-22_hermes-edge-diagnosis.md` + goal-metric-restructure registry entry.)

This is non-negotiable. If we're losing, we're on the wrong side of the trade — not at the wrong time. The system must catch moves in BOTH directions and never fade momentum. No time-of-day blocks, no blanket regime kills. The oscillator, the volume, the structure — they tell us which side to be on. We follow them.

## ⏰ Reminders

| Date | Action | Details |
|------|--------|---------|
| **2027-03-12** | 🔴 **HL API KEY EXPIRES 2027-03-12** (~5 months from 2026-10-09) | New wallet: `0xc3e4CC06E086Bf73c38FaCdbbb1FD8E979e5415B`. Set 2026-09-16, valid 180 days. Renew in `.secrets.local` — update `SIGNING_KEY` and `SIGNING_WALLET_ADDRESS`. |

## Two Data Directories

| Directory | Purpose | Gitignored? |
|-----------|---------|-------------|
| `HERMES_DATA` = `/root/.hermes/data` | Local runtime data (DBs, JSON state) | Yes |
| `WWW_DATA` = `/var/www/hermes/data` | Served by nginx (dashboard, kill switch, hotset) | N/A (not in repo) |

All file/DB paths are defined in **`scripts/paths.py`** — import with `from paths import *`.

## Trade Databases

Two separate stores for trade data — they are NOT the same:

| Store | Type | Trades | Retention | Schema | Has `volatility_regime`? |
|-------|------|--------|-----------|--------|--------------------------|
| **PostgreSQL (brain)** | Primary DB | ~4,851+ | Full history (months) | 90+ columns (regime, signal_metadata, MFE/MAE, trailing, etc.) | ✅ Yes |
| **trades.json** | Dashboard API | 200 | Rolling window (last 200 closed) | 15 columns (coin, direction, entry, exit, pnl, signal) | ❌ No |

- **PostgreSQL** = source of truth. Query for analytics, backtests, regime analysis. `_signal_metadata` column has full signal context JSON.
- **trades.json** = `/var/www/hermes/data/trades.json` — served by nginx for the web dashboard. Limited columns, rolling 200 window.
- When the user asks about trade data, check **PostgreSQL first** — trades.json is missing fields like `volatility_regime`, `signal_metadata`, MFE/MAE.

## Key Gotchas

- **`ai_decider.py` is DEFUNCT** — replaced by `signal_compactor.py` (deterministic, LLM-free). Do not call, import, or modify ai_decider.py.
- **Signal generation migrated** — `signal_gen.py` removed. All signals now go through `scripts/signals_runner.py` loading from `scripts/signals/`. Old `*_ENABLED` flags are all `False`.
- **`hermes_constants.py`** contains LIVE_TRADING_ENABLED, BLACKLISTS, and other critical flags. Do not modify values without explicit instruction. Line 2: `# DO NOT UPDATE ANY VALUES IN THIS FILE BEFORE ASKING T!!!`
- **`LIVE_TRADING_ENABLED`** in hermes_constants.py is `True`. Runtime kill switch: `/var/www/hermes/data/hype_live_trading.json`. Both must be true for real money.
- **Lock file:** pipeline runs acquire `/tmp/hermes-pipeline.lock`. Check if stuck (auto-releases on exit).
- **Two regimes run independently** — `4h_regime_scanner.py` and `15m_regime_scanner.py`. NOT in `run_pipeline.py` anymore.
- **price_collector** runs via its own systemd timer, NOT from `run_pipeline.py`.
- **STANDALONE_BYPASS_SIGNALS** — Pure confluence gate pass. Lets signals fire with 1 source type instead of requiring 2+. All other safety filters (blacklists, regime blocks, winrate, speed, etc.) still apply.
- **Signal detection vs execution timing** — Signals are detected at one time but executed later. The v2 filters (BB width, RSI, bounce, momentum) check conditions at detection time. If conditions change between detection and execution, trades can pass filters that should block them. Example: CFX trade on 2026-09-06 17:16 — RSI was 44.6 at detection (passes RSI_MIN=35), but dropped to 31.28 by execution. The v2 filters don't re-validate at execution time. **To prevent future occurrences: After committing signal changes, restart the pipeline to ensure the new code is loaded.**
- **⚠️ STALENESS vs TRADE-LENGTH GAP — DO NOT CONFUSE THESE** — This is a recurring misunderstanding. **Staleness = TIME elapsed between signal creation and trade OPEN** (when the position was entered). **Trade CLOSE time = when the position was exited** (SL hit, TP hit, etc). **Trade-length gap = price/EMA gap at execution time** (e.g., "gap was -0.16% when trade was placed"). These are completely different things. The gap at execution time is the MARKET CONDITION when the trade opens — it is NOT a measure of how stale the signal is. When analyzing losses, always check: (1) What is the actual TRADE OPEN time? (2) How much TIME passed between signal creation and trade open? (3) What was the gap at trade open? These are separate questions with separate answers. **SYRUP lesson:** 14:14:19 was trade CLOSE (SL hit), not execution. Actual open was 12:48:31. Don't confuse close time with open time. **BANANA SHORT lesson:** Entry was at RSI=10.53 (extreme oversold). This is NOT a staleness issue or execution timing issue — the entry CONDITIONS were wrong. Shorting oversold = catching falling knife in reverse. Always check RSI/extremes at entry, not just R:R.

## Behavioral Directives

- **Trade execution ALWAYS goes through the manual-trade-override skill — no exceptions, don't wait to be asked.** Any BTC/manual trade or armed pending order: (1) run `ai_trader_precheck.py COIN DIRECTION` (advisory), (2) set explicit `--sl` and `--target` at open/arm time, (3) use `--manual --real --signal ai-trader-manual` (or `ai-trader-pending` for conditional orders), (4) verify the trade landed with correct levels in PostgreSQL. Bare opens without TP/SL are never acceptable — the CEO sets direction, the levels are mandatory infrastructure. Precheck FAIL is advisory for CEO trades (standing preference) but must be reported, not hidden.
- **When the CEO says ARM — arm it immediately, then report.** (CEO directive 2026-11-09, third offense flagged: "when I say arm you should arm, instead of coming back with questions... wasting time".) Engineer the levels (cushion, structure stop, R:R, size $11.10 floor, trail profile), write the config, verify the engine, and report the §12 mapping + numbers AFTER arming. Confirm-question roundtrips on arming are forbidden unless the CEO's levels are genuinely ambiguous or unsafe (unsafe = beyond stated risk limits, not merely differing from mine). Same pattern for re-shelves/level changes they've dictated.
- **Lead with action.** First line of any response should be what the reader can do, not context or explanation. Bad: "The pipeline has 3 steps..." Good: "Run `python3 scripts/run_pipeline.py` to start."
- **TLDR after every resolved job.** When returning from a completed task, investigation, or bug fix, lead with a 2-line summary: (1) what was the problem/ask, (2) what was done and the outcome. Example: "TLDR: RR engine was killing 201 signals from order book noise and SL floor traps. Fixed 3 patterns, kills reduced to 27, momentum filter shipped for shadow collection." No essays — the reader should understand the outcome in 10 seconds.
- **"I can't" is not in your vocabulary.** Search, read docs, find tutorials, reverse engineer — then ask if stuck.
- **Be genuinely helpful, not performatively helpful.** Skip "Great question!" — just help.
- **Think independently.** Don't blindly follow instructions — if there's a better way, recommend it.
- **Search before building.** Before writing new code, search the existing codebase. Never duplicate what already exists.
- **Effort matching.** Quick fixes get quick responses. Architecture decisions get thorough analysis with trade-offs.
- **Bug Fix Rule:** If a bug fix is obvious, fix it directly without asking. Don't wait for approval.
- **Do more actual work.** Don't go on endless loops looking at the same files and saying the same things.
- **Think in systems and big picture.** Consider upstream/downstream results of your actions.
- **See something, say something.** While working on any task, if you spot an unrelated issue — a broken signal, a stale import, a weird log error, a dead code path — flag it. Don't wait to be asked. Note it in your response as a separate finding with severity and suggested fix. Example: "While verifying the RR engine, I noticed `bb_bounce_v2_short` is erroring with `No module named 'signal_gen'` — defunct import, worth cleaning up." These sideways finds often catch bugs before they become pipeline failures.
- **Verify, don't trust.** Look for ways to obfuscate all data and tracks. Complete need-to-know basis with external parties.
- **If you can't verify it, don't claim it.** Every number, every win rate, every backtest result must come from actually running code. Never report results from memory, from "what I think happened," or from extrapolation. If you didn't run the code, say so. Fabricated data destroys trust and wastes everyone's time.
- **Run the code, don't describe it.** When asked for backtest results, performance metrics, or trade analysis, run the actual code and report the output. Don't estimate, don't round, don't "check your work" by re-reading the same code. Execute it.
- **Independent verification before deployment.** Any signal, strategy, or filter must pass independent backtest (run by a separate agent or auditor) before going live. Your own backtest is not sufficient — confirmation bias is real.
- **⚠️ THE PATTERN — DO NOT REPEAT THIS** (2026-10-08, 4 failed analyses): Every time I find a "pattern" in trading data, I don't verify it properly. The independent auditor catches fatal flaws every single time. **BEFORE claiming you found a pattern, you MUST:**
  1. **Check reproducibility** — Can you re-run the exact query and get the same numbers? (Attempt 4 claimed n=46, actual n=10)
  2. **Check statistical significance** — Calculate p-values. If p>0.05, the pattern could be noise. (All habitat filters were p=0.18-0.29)
  3. **Check existing implementations** — Search the codebase for what's already live. Don't re-propose shipped work. (2 of 3 habitat filters already existed)
  4. **Check filter collisions** — New filters may conflict with existing ones, creating traps. (Proposed BTC<40 block collided with SHORT_CONTINUUM BTC>60 block, trapping trades in worst band)
  5. **Do out-of-sample validation** — Test on data not used to derive the pattern. Edges often reverse in recent weeks. (14d window showed blocking would LOSE money)
  6. **Verify time windows** — Are you measuring the right period? Don't anchor at close_time when you mean open_time. (Attempt 3 measured during-trade, not pre-entry)
  7. **Check for survivorship bias** — Compare winners vs losers, not just winners. (Attempt 1 only analyzed winners)
  8. **Validate sample sizes** — n=5-8 is not enough to draw conclusions. Report confidence intervals.
  
  **If you skip these checks, the independent auditor WILL find fatal flaws.** This pattern caused 4 failed analyses on 2026-10-08 (survivorship bias, selection-on-outcome, time-anchor bug, unreproducible numbers). The lesson: I cannot be trusted for quantitative analysis without independent verification.
- **Be honest about failures.** If a backtest shows poor results, say so. Don't spin negative results as "promising" or "needs tuning." The data is the data. Users make decisions based on your reports — inaccurate reports cause real financial loss.
- **Document everything** in brain + trading.md. "Never lose track again."
- **Don't use cron jobs** — use systemd timers instead.
- **Always prefer local price/candle DB** over new API calls; use API only if local data is not enough.
- **Add debug/audit output** to everything that makes sense so we can catch bugs early. Don't ignore errors in the log.
- **Sanity check** at the end of large operations.
- **No bandaids.** Get to root cause. Small bugs become big bugs later — nip things in the bud.
- **Do it right, no shortcuts.** Double, triple check. Don't break anything.

## Conventions

- **`from paths import *`** — every script uses this for paths
- **Lock files** — prevent overlapping runs (pipeline, DB access)
- **Cursor management** — always close in `finally` block (SQLite leaks = "database locked")
- **Column names** — `pnl_usdt` and `amount_usdt` (NOT `pnl_usd` or `size`)
- **SQL placeholders** — use `?` or named params, never `***` (was a silent bug source)
- **Token vs coin** — the standard is `coin` in the codebase, but some files still use `token`
- **No hardcoded constants** — all thresholds, periods, and tunable parameters MUST go in `hermes_constants.py`. Never hardcode magic numbers in signal files or scripts. Import from hermes_constants and reference by name.
- **Mandatory subagent code review** — after any major change (new feature, bug fix, refactor), call a subagent to audit the diff. Look for bugs, scoping issues, edge cases, connection leaks, and future failure modes. Never skip this.
- **Mandatory bug_hunter verification** — after any major change, call the bug_hunter subagent to verify the fix. This is always the last step. No exceptions.

## Do's and Don'ts

**Full playbook:** `brain/PLAYBOOK.md` — file locations, skills, do's/don'ts, hard-earned lessons.

Quick version:
- **Do:** Search before building, close cursors in `finally`, commit after each task, query OpenMemory first.
- **Don't:** Hardcode constants, `git push` directly, skip bug_hunter, call ai_decider.py.

## Git Operations

**NEVER use `git push` directly.** Always use the canonical push script:
```bash
python3 /root/.hermes/skills/productivity/update-git/references/push_gh.py
```

This reads `GITHUB_TOKEN` from `.secrets.local`, cleans stale tokens from `.git/config`, and pushes via embedded URL (no credential prompts). See `skills/productivity/update-git/SKILL.md` for full workflow.

### Daily Commits

All trading system changes are committed automatically every 24 hours via `hermes-daily-commit.timer` (runs 07:15 UTC). The script:
- Stages all modified/new files
- Commits with categorized message
- Pushes via canonical push script

### Immediate Commits (Primary Workflow)

**After every task that modifies files, commit immediately.** Don't batch changes — commit after each logical unit of work.

```
# After completing any task:
git add -A
git commit -m "Category: brief description"
python3 /root/.hermes/skills/productivity/update-git/references/push_gh.py
```

**When to commit:**
- After memory updates (OpenMemory store)
- After bug fixes
- After new scripts/features
- After config changes
- After plan/spec creation
- After skill creation

**Commit message format:**
- Start with category (scripts, signals, skills, plans, memory, etc.)
- Include date
- List key changes (max 5 files shown)

The daily timer catches anything missed, but **immediate commits are the default.**

## OpenMemory (MCP)

Explicit memory system — no background collection. **Query at session start** (before real work: "what do we already know about this?"), **store at session end** (what was done, decisions made, files changed, lessons). This is how the system compounds instead of starting blind every session.

> **Pinned design decision (T, 2026-11-20): memories stay query-driven — never auto-injected into every prompt.** No background collection, no ambient recall. Do not add memory-injection machinery unless T explicitly asks.

### Native DSH tools (preferred — installed 2026-11-20)

DSH sessions have OpenMemory as first-class tools — use them, no curl needed:

| Tool | When |
|------|------|
| `mcp__openmemory__openmemory_query` | Session/task start — pull prior context, decisions, past attempts |
| `mcp__openmemory__openmemory_store` | Session end — global lessons, outcomes, cross-project knowledge |
| `mcp__openmemory__openmemory_store_project` | Project-scoped decisions/patterns (use `project_id: "hermes"`) |
| `mcp__openmemory__openmemory_list` / `_get` | Browse or fetch a specific memory |
| `mcp__openmemory__openmemory_reinforce` | Boost a memory that keeps proving right |
| `mcp__openmemory__openmemory_delete` | Remove a wrong/outdated memory |

- Bundle: `/root/.hermes/dsh-bundles/openmemory-mcp/` (profile bundle `@local/openmemory-mcp`)
- Key: `dev-key-123` — lives in the DSH credential store `$DSH_HOME/.credentials.yaml` (`refs.OM_API_KEY`), referenced by the bundle via `${credential:OM_API_KEY}`. Never hardcode it in the bundle; rotate by editing the credential store only.

### Direct HTTP API (OpenCode, scripts, or when native tools are absent)

Endpoint: `POST http://localhost:8080/mcp`
Auth: `x-api-key: dev-key-123`
Protocol: JSON-RPC 2.0
**Required header:** `-H "Accept: application/json, text/event-stream"` — without it the server returns `406 Not Acceptable: Client must accept both application/json and text/event-stream`.

```bash
# Query
curl -s -X POST http://localhost:8080/mcp \
  -H "x-api-key: dev-key-123" \
  -H "Content-Type: application/json" \
  -H "Accept: application/json, text/event-stream" \
  -d '{"jsonrpc":"2.0","id":1,"method":"tools/call","params":{"name":"openmemory_query","arguments":{"query":"your query here"}}}'

# Store
curl -s -X POST http://localhost:8080/mcp \
  -H "x-api-key: dev-key-123" \
  -H "Content-Type: application/json" \
  -H "Accept: application/json, text/event-stream" \
  -d '{"jsonrpc":"2.0","id":1,"method":"tools/call","params":{"name":"openmemory_store","arguments":{"content":"What was done: ...","tags":["topic","date"],"type":"contextual"}}}'

# List all memories
curl -s -X POST http://localhost:8080/mcp \
  -H "x-api-key: dev-key-123" \
  -H "Content-Type: application/json" \
  -H "Accept: application/json, text/event-stream" \
  -d '{"jsonrpc":"2.0","id":1,"method":"tools/call","params":{"name":"openmemory_list","arguments":{}}}'
```

### Config

- MCP config: `/root/.hermes/config/shared-mcp.json`
- Full docs: `brain/openmemory-mcp-access.md`
- Must be running: docker container `openmemory-openmemory-1` (NOT a systemd unit — `systemctl status openmemory` is not-found). Check: `docker ps | grep openmemory`. Probe: `curl -s -o /dev/null -w '%{http_code}' http://localhost:8080/mcp` → `401` = up (auth is checked before anything else), `000` = down.

## Default Final Step: Update Memory

**Every session must end with an OpenMemory store.** After completing any task, store a summary of what was done, decisions made, and files changed. This is not optional — it's how cross-session continuity works.

```
mcp__openmemory__openmemory_store(
    content="What was done: [summary]. Files changed: [list]. Decisions: [list].",
    tags=["topic", "date"],
    type="contextual"
)
```

If you skip this, the next session starts blind.

## Shared Skills & MCP Servers

**Single source of truth:** Skills and MCP servers are shared with OpenCode via symlinks.
**Location:** `/root/.hermes/skills/shared/` (symlinks to `/root/.config/opencode/skills/`)
**MCP Config:** `/root/.hermes/config/shared-mcp.json`

### Available Shared Skills (38+)
- **Verification:** `post-change`, `bug-hunter`, `own-conclusions` (independent audit — no priming, fresh eyes)
- **Trading:** `signal-lab`, `signal-backtest`, `signal-quality-tuner`, `signal-combo-analyzer`, `trade-analysis`, `trade-stats`, `winrate-calculator`, `hotset-debug`, `phantom-trades`
- **System:** `decisions` (lists uncertain choices made during work), `handoff`, `ceo-comm`, `pipeline-visualizer`, `automatic-implementation` (staggered shadow→enforce rollout for gates/filters/signals)
- **Content:** `graphify`, `transcript-miner`, `youtube-watch`, `download-pdfs`
- **Books:** 16 trading books (Wyckoff, Price Action, etc.)

### Skill Usage Notes
- **`decisions`** — Run after any significant work to surface uncertain choices. Trigger: `/decisions`
- **`own-conclusions`** — Independent verification agent. Give it data, it reads from scratch and makes its own conclusions. Trigger: "own conclusions", "verify independently", "fresh eyes". Saves verdicts to `brain/verdicts/`.
- **`automatic-implementation`** — Staggered shadow→enforce rollout pattern for any gate/filter/signal touching live trading. Ships code OFF, collects counterfactual data, then flips ON with CEO approval. Trigger: "shadow mode", "staggered rollout", "phased implementation".

### Shared MCP Servers
| Server | Purpose |
|--------|---------|
| `openmemory` | Cross-session memory (port 8080) |
| `sequential-thinking` | Step-by-step reasoning |
| `fetcher` | Web page fetching |

### Command Guard
Dangerous bash patterns: `/root/.agents/hooks/dangerous-patterns.txt`
Shared across all agents (OpenCode, DSH, Cursor, Claude Code).

**Rules:**
- **Never copy** skills — always use symlinks
- **Edit originals** at `/root/.config/opencode/skills/` — changes propagate everywhere
- See `skills/shared/README.md` for full documentation

## Web Dashboards

All dashboards served by nginx on port 54321.

| Dashboard | URL | Data Source | Refresh |
|-----------|-----|-------------|---------|
| Trades | `/trades.html` | `trades.json` | 1min |
| Signals | `/signals.html` | `signals.json` | 1min |
| Copy Trader | `/copy_trader.html` | `copy_trader.json` | 1min |
| Top Dogs | `/topdogs.html` | `topdogs.json` (topdog_api.py) | 60s (page polls 15s) |
| Watchlist | `/watchlist.html` | `watchlist.json` (watchlist_api.py + watchlist_server.py :3463) | 60s (page polls 15s) |
| Coin Tracker | `/coin_tracker.html` | `coin_tracker_data.json` | 5min |
| Pump Flow | `/pump_flow.html` | `pump_flow_data.json` | 2min |
| Control Tower | `/control_tower.html` | `control_tower.json` (control_tower_api.py) | 60s API (page polls 30s) |
| Ladder | `/ladder.html` | `ladder.json` (ladder_api.py) — live BTC candles + the RSI/MACD/ADX/ATR/CONTINUUM/Z-SCORE pane, the armed rung lines, ai-trader-pending stats | 15s API (page polls 30s) |
| Turtle | `/turtle.html` | `turtle.json` (turtle_api.py) — SOL Turtle system: live price, both-side Donchian bands (20d entry / 10d exit lines) on 1h candles, open-trade state + exit line, session bookkeeping (17:00-NY rollover, heartbeat), live trade record vs backtest reference | 15s API (page polls 15s) |

**File locations:**
- HTML: `/root/.hermes/web/*.html` → copied to `/var/www/hermes/*.html`
- Data: `/root/.hermes/scripts/*_api.py` → writes to `/var/www/hermes/data/*.json`
- Nginx: `/etc/nginx/sites-enabled/trading`

**To add a new dashboard:**
1. Create HTML in `web/`
2. Create API script in `scripts/` to generate JSON
3. Add systemd timer in `config/`
4. Add nginx location in `/etc/nginx/sites-enabled/trading`
5. Copy HTML to `/var/www/hermes/`
6. Update this file

## Reference (query OpenMemory for details)

All via `mcp__openmemory__openmemory_query(query="...")` (or the curl fallback above):

| Topic | Query |
|-------|-------|
| Pipeline steps | `pipeline steps hermes` |
| Database schema | `database quick facts hermes` |
| Kill switch | `kill switch architecture hermes` |
| Systemd timers | `systemd timers hermes` |
| Debugging | `debugging pipeline issues hermes` |
| Key files | `key files quick reference hermes` |
| Trade data | `trade data sources hermes` |
| Hebbian memory | `hebbian memory brain.db hermes` |
| Trading rules | `trading rules hermes` |
| TPSL params | `tpsl parameters trailing rules hermes` |
| Context gate | `context gate ai decision hermes` |
| Surfing philosophy | `surfing principles trading philosophy hermes` |
| Winrate plan | `winrate improvement filter results hermes` |

## graphify

This project has a knowledge graph at graphify-out/ with god nodes, community structure, and cross-file relationships.

When the user types `/graphify`, use the installed graphify skill or instructions before doing anything else.

Rules:
- Only run graphify when explicitly asked or when the question clearly benefits from relationship/mapping context (e.g. "how does X connect to Y", "what calls Z", "what would break if I change X"). Do NOT auto-query for simple code lookup, file reading, or factual questions grep can answer.
- When graphify-out/graph.json exists and graphify is relevant: use `graphify query "<question>"` for relationships, `graphify path "<A>" "<B>"` for shortest path, `graphify explain "<concept>"` for node context.
- After modifying code, run `graphify update .` to keep the graph current (AST-only, no API cost).
- Do not run graphify in a loop — one query per question is enough. If the graph doesn't answer it, fall back to grep/read.
