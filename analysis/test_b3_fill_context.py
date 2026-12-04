#!/usr/bin/env python3
"""B3 fill-context stamp check — drives the REAL _stamp_fill_context.

Inserts a temp row (id 987654321) into PostgreSQL, runs the stamp with a
fixture rung order (2 recorded re-levels), asserts the jsonb keys/values,
asserts an existing key survives the merge, and DELETES the row in finally.
The jsonb merge semantics (the only risky part) are verified against the
real column.

analysis/test_b3_fill_context.py — CEO 2026-12-04 (own-conclusions r1/r2 B3).
"""
import json, os, sys, time

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'scripts'))
import trade_watchdog as tw

TMP_ID = 987654321
ORDER = {'coin': 'BTC', 'direction': 'short',
         'note': 'x | §17 re-level 51000 → 52500 (2026-12-03 14:11 UTC, band 1-2%)'
                 ' | §17 re-level 52500 → 52750 (2026-12-03 14:41 UTC, band 1-2%)'}


def _meta(cur):
    cur.execute("SELECT _signal_metadata FROM trades WHERE id=%s", (TMP_ID,))
    m = cur.fetchone()[0]
    return json.loads(m) if isinstance(m, str) else m


def main():
    conn = tw.get_db()
    assert conn, "no DB connection"
    cur = conn.cursor()
    # explicit values for what the stamp reads; every other NOT NULL
    # column must have a default or this fixture fails loudly
    vals = {'id': TMP_ID, 'token': 'BTC', 'direction': 'SHORT',
            'entry_price': 58000,   # off the live 60-min range → positive SHORT metric
            'signal': 'b3-test',
            'open_time': time.strftime('%Y-%m-%d %H:%M:%S', time.gmtime())}
    cur.execute(
        "SELECT column_name FROM information_schema.columns "
        "WHERE table_name='trades' AND is_nullable='NO' "
        "AND column_default IS NULL")
    unknown = [c for (c,) in cur.fetchall() if c not in vals]
    assert not unknown, f"required cols missing from the fixture: {unknown}"
    cur.execute(
        f"INSERT INTO trades ({', '.join(vals)}) VALUES "
        f"({', '.join(['%s'] * len(vals))})", list(vals.values()))
    conn.commit()
    try:
        tw._stamp_fill_context(TMP_ID, ORDER)
        meta = _meta(cur)
        assert isinstance(meta, dict) and meta, f"metadata not a dict: {meta!r}"
        assert meta.get('fc_relevels') == 2, f"fc_relevels wrong: {meta}"
        for k in ('fc_extreme_pct', 'fc_swing_hi_pct', 'fc_swing_lo_pct'):
            assert k in meta, f"missing {k}: {meta}"
        assert meta['fc_extreme_pct'] >= 0, f"SHORT bounce metric must be >=0: {meta}"

        # additive merge must not clobber an existing key
        cur.execute(
            "UPDATE trades SET _signal_metadata = "
            "COALESCE(_signal_metadata,'{}'::jsonb) || '{\"rsi_14\": 29.08}'::jsonb "
            "WHERE id=%s", (TMP_ID,))
        conn.commit()
        tw._stamp_fill_context(TMP_ID, dict(ORDER))
        meta2 = _meta(cur)
        assert meta2.get('rsi_14') == 29.08, f"merge clobbered rsi_14: {meta2}"
        assert meta2.get('fc_relevels') == 2, f"second stamp lost: {meta2}"

        # edge 1 — a coin with NO candle rows: fc_relevels only, no crash
        cur.execute("UPDATE trades SET _signal_metadata = NULL WHERE id=%s",
                    (TMP_ID,))
        conn.commit()
        tw._stamp_fill_context(TMP_ID, {'coin': 'ZZZNOCANDLE',
                                        'direction': 'short', 'note': 'x'})
        meta3 = _meta(cur)
        assert meta3 == {'fc_relevels': 0}, \
            f"no-candle coin must collapse to fc_relevels only: {meta3}"

        # edge 2 — entry_price NULL → early return: no stamp, no crash
        cur.execute("UPDATE trades SET _signal_metadata = NULL, entry_price = NULL "
                    "WHERE id=%s", (TMP_ID,))
        conn.commit()
        tw._stamp_fill_context(TMP_ID, ORDER)
        assert _meta(cur) is None, f"NULL entry_price must skip the stamp: {_meta(cur)}"

        # edge 3 — entry_price 0 → count-only stamp (guard taken per the
        # bug-hunter's offered one-liner): no ZeroDivision, fc_relevels
        # still lands, no candle-derived keys
        cur.execute("UPDATE trades SET entry_price = 0 WHERE id=%s", (TMP_ID,))
        conn.commit()
        tw._stamp_fill_context(TMP_ID, ORDER)
        assert _meta(cur) == {'fc_relevels': 2}, \
            f"px=0 must stamp count-only: {_meta(cur)}"

        print("B3 fill-context: PASS —",
              json.dumps({k: v for k, v in meta2.items() if k.startswith('fc_')}))
    finally:
        cur.execute("DELETE FROM trades WHERE id=%s", (TMP_ID,))
        conn.commit()
        conn.close()


if __name__ == "__main__":
    main()
