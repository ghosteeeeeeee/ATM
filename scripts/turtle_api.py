#!/usr/bin/env python3
"""turtle_api.py — the Turtle SOL dashboard feed.

Emits /var/www/hermes/data/turtle.json:
  price/age     live SOL from prices.json (the collector, ~5s fresh)
  state         flat | long | short + the open trade row (PG source of truth)
  levels        both-side bands from session_bars via turtle_core (20d
                entry lines, 10d exit lines, ATR), session bookkeeping
  candles[]     last 240 CLOSED 1h SOL bars (the chart)
  trades/stats  closed turtle trades from PostgreSQL + aggregates
  last_event    last turtle_trader line from pipeline.log

Refresh: hermes-turtle-api.timer (15s); the page polls every 15s.
Stdlib + local DB only (the local-data-first SOP).
"""
import json
import os
import sqlite3
import sys
import time


sys.path.insert(0, '/root/.hermes/scripts')
from paths import HERMES_DATA, CANDLES_DB  # noqa: E402

OUT = '/var/www/hermes/data/turtle.json'
BACKTEST = {  # reference facts (backtest_turtle.py, 6y SOL, net of 0.19% RT)
    'long': {'trades': 47, 'wr': 44.7, 'payoff': 5.41, 'exp_pct': 19.749},
    'short': {'trades': 46, 'wr': 37.0, 'payoff': 1.69, 'exp_pct': -0.048},
}


def live_price():
    try:
        d = json.load(open(os.path.join(HERMES_DATA, 'prices.json')))
        p = d.get('prices', {}).get('SOL')
        age = time.time() - float(d.get('updated') or 0)
        return (float(p) if p else None), age
    except Exception:
        return None, None


def candles(n=240):
    con = sqlite3.connect(f'file:{CANDLES_DB}?mode=ro', uri=True)
    try:
        cur = con.cursor()
        # never read the forming bar (the ladder F-1 belt)
        cur.execute(
            "SELECT ts, open, high, low, close, volume FROM candles_1h "
            "WHERE token='SOL' AND is_closed=1 AND ts < ? "
            "ORDER BY ts DESC LIMIT ?",
            (int(time.time() // 3600) * 3600, n))
        rows = list(reversed(cur.fetchall()))
    finally:
        con.close()
    return [{'t': int(r[0]), 'o': float(r[1]), 'h': float(r[2]),
             'l': float(r[3]), 'c': float(r[4]), 'v': float(r[5] or 0)}
            for r in rows]


def levels_and_state(price=None):
    """Both-side bands + session bookkeeping + open trade, reusing the
    live trader's own functions (single source of truth)."""
    import turtle_trader as tt
    import backfill_turtle_sessions as bts
    sts, rows = tt.build_state()
    last = rows[-1][0] if rows else None
    now = int(time.time())
    cur_start = bts.session_start_epoch(now)
    from hermes_constants import TURTLE_ATR_MULT
    atr = sts['long'].atr
    le, se = sts['long'].entry_level, sts['short'].entry_level
    # derived chart levels (single source: API computes, page only draws)
    # planned stops   = where the 2xATR stop WOULD sit at each entry
    # ATR channel     = live price +/- 2*ATR — the noise band that follows price
    # mid             = Donchian range midpoint
    lvl = {
        'long_entry': le,
        'short_entry': se,
        'long_exit': sts['long'].exit_level,
        'short_exit': sts['short'].exit_level,
        'atr': atr,
        'atr_mult': TURTLE_ATR_MULT,
        'planned_stop_long': (le - TURTLE_ATR_MULT * atr) if le and atr else None,
        'planned_stop_short': (se + TURTLE_ATR_MULT * atr) if se and atr else None,
        'atr_upper': (price + TURTLE_ATR_MULT * atr) if price and atr else None,
        'atr_lower': (price - TURTLE_ATR_MULT * atr) if price and atr else None,
        'mid': ((le + se) / 2) if le and se else None,
        'sessions': len(rows),
        'last_session': last,
        'current_session': cur_start,
        'current_session_bars': 0,
        # when the CURRENT session completes (gets finalized) — not the
        # last stored session's end, which is already in the past
        'next_rollover': bts.session_end_epoch(cur_start),
        'warmup': not (sts['long'].ready and sts['short'].ready),
    }
    # bars inside the current (in-progress) session — health of the feed
    try:
        con = sqlite3.connect(f'file:{CANDLES_DB}?mode=ro', uri=True)
        lvl['current_session_bars'] = con.execute(
            "SELECT COUNT(*) FROM candles_1h WHERE token='SOL' AND ts>=?",
            (cur_start,)).fetchone()[0]
        con.close()
    except Exception:
        pass
    pos = tt.open_turtle_trades()
    state = {'mode': 'unknown'} if pos is False else (
        {'mode': 'flat', 'trade': None} if not pos else
        {'mode': pos[0]['direction'].lower(), 'trade': pos[0]})
    return lvl, state


def trades_and_stats():
    """Closed turtle trades (PG source of truth) + aggregates."""
    try:
        import psycopg2
        from _secrets import BRAIN_PASSWORD, BRAIN_HOST
        conn = psycopg2.connect(host=BRAIN_HOST, dbname='brain', user='postgres',
                                password=BRAIN_PASSWORD, connect_timeout=5)
        cur = conn.cursor()
        cur.execute(
            "SELECT id, direction, entry_price, exit_price, pnl_usdt, pnl_pct, "
            "open_time, close_time, close_reason FROM trades "
            "WHERE status='closed' AND paper IS FALSE AND signal LIKE %s "
            "ORDER BY id DESC LIMIT 20",
            ('%turtle-sol%',))
        rows = cur.fetchall()
        cur.execute(
            "SELECT COUNT(*), COALESCE(SUM(pnl_usdt),0), "
            "COUNT(*) FILTER (WHERE pnl_usdt > 0), "
            "AVG(pnl_usdt) FILTER (WHERE pnl_usdt > 0), "
            "AVG(pnl_usdt) FILTER (WHERE pnl_usdt <= 0) "
            "FROM trades WHERE status='closed' AND paper IS FALSE "
            "AND signal LIKE %s", ('%turtle-sol%',))
        n, net, wins, aw, al = cur.fetchone()
        cur.close()
        conn.close()
        def _iso(v):
            return v.isoformat() if hasattr(v, 'isoformat') else (str(v) if v else None)
        trades = [{'id': int(r[0]), 'dir': (r[1] or '').upper(),
                   'entry': float(r[2] or 0), 'exit': float(r[3] or 0),
                   'pnl': float(r[4] or 0), 'pnl_pct': float(r[5] or 0),
                   'open': _iso(r[6]), 'close': _iso(r[7]),
                   'reason': str(r[8] or '')} for r in rows]
        n = int(n or 0)
        stats = {'n': n, 'net': float(net or 0), 'wr': (wins / n * 100) if n else None,
                 'avg_win': float(aw) if aw is not None else None,
                 'avg_loss': float(al) if al is not None else None,
                 'exp': (float(net) / n) if n else None}
        return trades, stats
    except Exception as e:
        return [], {'n': 0, 'net': 0.0, 'error': str(e)}


def last_event():
    """Last turtle_trader line from pipeline.log (cheap tail)."""
    try:
        with open('/root/.hermes/logs/pipeline.log', 'rb') as f:
            f.seek(0, 2)
            f.seek(max(0, f.tell() - 262144))
            tail = f.read().decode("utf-8", "replace").splitlines()
        hits = [l for l in tail if 'turtle_trader' in l]
        return hits[-1] if hits else None
    except Exception:
        return None


def main():
    price, age = live_price()
    lvl, state = levels_and_state(price)
    trades, stats = trades_and_stats()
    payload = {
        'updated': time.time(),
        'price': price,
        'price_age': age,
        'state': state,
        'levels': lvl,
        'candles': candles(),
        'trades': trades,
        'stats': stats,
        'last_event': last_event(),
        'backtest': BACKTEST,
    }
    tmp = OUT + '.tmp'
    with open(tmp, 'w') as f:
        json.dump(payload, f)
    os.replace(tmp, OUT)  # atomic — never a half-written feed


if __name__ == '__main__':
    try:
        main()
    except Exception as e:
        print(f'turtle_api: ERROR {e}')
        sys.exit(1)
