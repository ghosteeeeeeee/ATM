"""Dedupe-aware re-ranking of the shadow_trader source stream.

The published report counts every signal fire as an independent observation, so a
single token-event that fires N times is counted N times (same token, same day,
identical simulated net_pnl_pct). This script recomputes the ranking after
collapsing those duplicates and prints raw-vs-deduped for every source with n>=5.

COHORT NOTE (audit #415, 2026-12-21): this script reads ALL closed rows
(gate_blocked 0 and 1 pooled), while shadow_trader --report now publishes two
separate tables (TRADED = gate_blocked=0, BLOCKED STREAM = gate_blocked=1).
Its "raw (published)" column therefore no longer matches a single published
table — compare it against the SUM of the two, or re-run with a gate filter.
"""
import sqlite3, datetime, sys
from math import comb

DB = '/root/.hermes/brain/shadow_trades.db'


def fisher_binom(w, n):
    if n <= 0:
        return 1.0
    return sum(comb(n, k) for k in range(w, n + 1)) / 2 ** n


def run(days=30):
    c = sqlite3.connect(DB)
    cur = c.cursor()
    since = (datetime.datetime.now(datetime.timezone.utc) - datetime.timedelta(days=days)).isoformat()
    cur.execute("""SELECT source, created_at, token, net_pnl_pct FROM shadow_trades
                   WHERE closed=1 AND created_at>=?""", (since,))
    raw, dedup = {}, {}
    for src, ts, tok, pct in cur.fetchall():
        if pct is None:
            continue
        raw.setdefault(src, []).append(pct)
        dedup.setdefault(src, {})[_dedupe_key(ts, tok, pct)] = pct
    c.close()

    rows = []
    for src, vals in raw.items():
        if len(vals) < 5:
            continue
        dv = list(dedup[src].values())
        rw = sum(1 for v in vals if v > 0)
        dw = sum(1 for v in dv if v > 0)
        rows.append((src, len(vals), rw, sum(vals), len(dv), dw, sum(dv)))
    rows.sort(key=lambda r: -r[6] / max(r[4], 1))  # rank by deduped avg
    out = []
    out.append(f'SHADOW SOURCE RANKING — raw (pooled gate_blocked 0+1) vs deduped (independent events), {days}d')
    out.append(f'{"source":32} {"raw_n":>6} {"rawWR":>6} {"raw_avg":>8} | {"ded_n":>6} {"dedWR":>6} {"ded_avg":>8} {"ded_sum":>8}')
    for src, rn, rw, rs, dn, dw, ds in rows:
        out.append(f'{src[:32]:32} {rn:6d} {rw/rn*100:5.1f}% {rs/rn:+8.2f} | {dn:6d} {dw/max(dn,1)*100:5.1f}% {ds/max(dn,1):+8.2f} {ds:+8.2f}')
    return out


def _dedupe_key(ts, tok, pct):
    """One independent observation per (token, UTC-day, identical simulated pnl)."""
    return (tok, ts[:10], round(pct, 3))


def selfcheck():
    # Logic test on a synthetic fixture. The original checks asserted against a
    # live data slice (grind UNKNOWN rows + the duplicated CRV pair inside a
    # rolling 14d window); both aged out / were relabeled by audit #232, so
    # --selfcheck went permanently red on data, not on logic (#415).
    raw_rows = [
        ('2026-12-21 10:00:00', 'CRV', 9.267),
        ('2026-12-21 10:00:01', 'CRV', 9.267),   # same token-event, fires again
        ('2026-12-21 10:00:02', 'CRV', 9.267),
        ('2026-12-21 11:00:00', 'PUMP', 1.254),  # distinct event
        ('2026-12-22 10:00:00', 'CRV', 9.267),   # same pnl, NEXT day -> distinct
    ]
    d = {}
    for ts, tok, pct in raw_rows:
        d[_dedupe_key(ts, tok, pct)] = pct
    assert len(d) == 3, f'expected 3 independent events (day boundary must split), got {len(d)}'
    assert len(d) < len(raw_rows), 'dedupe must collapse repeated fires'
    vals = list(d.values())
    # all-win tiny set must not clear a significance bar
    assert fisher_binom(sum(1 for v in vals if v > 0), len(vals)) > 0.05

    # Data probe (reported, never asserted — it is a fact about the current DB,
    # not a property of the dedupe logic, and it will keep aging).
    c = sqlite3.connect(DB)
    since = (datetime.datetime.now(datetime.timezone.utc) - datetime.timedelta(days=14)).isoformat()
    live = c.execute("""SELECT COUNT(*) FROM shadow_trades
                        WHERE signal_type='grind_breakout_short' AND gate_blocked=1
                          AND created_at>=? AND closed=1""", (since,)).fetchone()[0]
    c.close()
    print(f'SELFCHECK PASS (synthetic raw={len(raw_rows)} dedup={len(d)}) '
          f'probe: grind_breakout_short blocked 14d n={live}')
    return True


if __name__ == '__main__':
    if '--selfcheck' in sys.argv:
        selfcheck()
        sys.exit(0)
    days = 30
    for a in sys.argv[1:]:
        if a.isdigit():
            days = int(a)
    print('\n'.join(run(days)))
