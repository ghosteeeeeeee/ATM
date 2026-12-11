#!/usr/bin/env python3
"""bug_hunter 2026-12-11 — mirror_open leverage truth (dd153ad3) verification.

1. updateLeverage API-level rejection (HTTP-200 {"status":"err"}) must print a
   loud WARN and the fill must STILL proceed (fail-open — never block the trade).
2. The post-fill readback must parse get_open_hype_positions_curl()'s coin-keyed
   dict (the original dd153ad3 readback asked a coin-keyed fn for a
   {'positions': [...]} list — always None, warn never fired) and return
   leverage_confirmed, with a LEVERAGE MISMATCH warn on disagreement.
3. Readback unavailable ({}) → leverage_confirmed None, success unchanged
   (brain falls back to the requested leverage).

Run: python3 analysis/test_mirror_leverage_readback.py
"""
import io
import sys
import os
from contextlib import redirect_stdout

sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', 'scripts'))
import hyperliquid_exchange as HX


class _FakeExchange:
    def __init__(self, lev_resp):
        self._lev_resp = lev_resp
        self.update_leverage_calls = []

    def update_leverage(self, leverage, coin, is_cross=True):
        self.update_leverage_calls.append((leverage, coin, is_cross))
        return self._lev_resp


def _patch(lev_resp, positions):
    """Monkeypatch every network/DB edge of mirror_open. Returns the fake exchange."""
    fake = _FakeExchange(lev_resp)
    HX.is_live_trading_enabled = lambda is_manual=False: True
    HX.is_delisted = lambda token: False
    HX._get_trade_size_usdt = lambda: 11.0
    HX.get_prices_curl = lambda toks: {toks[0]: 50000.0}
    HX._sz_decimals = lambda token: 4
    HX._coin_max_leverage = lambda token: 40
    HX.get_exchange = lambda: fake
    HX.place_order = lambda **kw: {"success": True, "response": {"status": "ok"}}
    HX.mirror_get_entry_fill = lambda *a, **kw: {
        "success": True, "entry_price": 50100.0, "total_sz": 0.0002,
        "fill_count": 1, "realized_pnl": 0.0}
    HX.get_open_hype_positions_curl = lambda: positions
    return fake


def test_err_response_warns_and_fill_proceeds():
    """status:err → WARN printed, trade STILL opens (fail-open)."""
    fake = _patch({"status": "err", "response": "leverage validation failed"},
                  {"BTC": {"size": -0.0002, "direction": "SHORT",
                           "entry_px": 50100.0, "unrealized_pnl": 0.01,
                           "leverage": 40.0}})
    buf = io.StringIO()
    with redirect_stdout(buf):
        res = HX.mirror_open("BTC", "SHORT", 50000.0, leverage=10)
    out = buf.getvalue()

    assert fake.update_leverage_calls, "update_leverage was never called"
    assert res.get("success") is True, f"fill must proceed on status:err, got {res}"
    assert "updateLeverage REJECTED" in out, f"WARN missing from output:\n{out}"
    # readback sees venue 40 vs requested 10 → recorded + loud
    assert res.get("leverage_confirmed") == 40, f"leverage_confirmed={res.get('leverage_confirmed')}"
    assert "LEVERAGE MISMATCH" in out, f"MISMATCH warn missing:\n{out}"
    print("PASS  status:err → WARN printed, fill proceeded, conf=40 recorded")


def test_agreeing_readback_no_mismatch():
    fake = _patch({"status": "ok"},
                  {"BTC": {"size": -0.0002, "direction": "SHORT",
                           "entry_px": 50100.0, "unrealized_pnl": 0.01,
                           "leverage": 10.0}})
    buf = io.StringIO()
    with redirect_stdout(buf):
        res = HX.mirror_open("BTC", "SHORT", 50000.0, leverage=10)
    out = buf.getvalue()
    assert res.get("success") is True
    assert "updateLeverage REJECTED" not in out, "false WARN on status:ok"
    assert res.get("leverage_confirmed") == 10
    assert "LEVERAGE MISMATCH" not in out, "false MISMATCH on agreement"
    print("PASS  status:ok + agreeing venue 10x → conf=10, no warns")


def test_readback_unavailable_fails_open():
    """Positions read fails/empty → leverage_confirmed None, fill untouched."""
    _patch({"status": "ok"}, {})  # clearinghouseState returned nothing
    buf = io.StringIO()
    with redirect_stdout(buf):
        res = HX.mirror_open("BTC", "SHORT", 50000.0, leverage=10)
    assert res.get("success") is True, "readback failure must never fail the fill"
    assert res.get("leverage_confirmed") is None, "expected None → brain falls back"
    print("PASS  empty readback → success=True, leverage_confirmed=None (fail-open)")


def test_readback_exception_fails_open():
    def _boom():
        raise RuntimeError("rate limited")
    _patch({"status": "ok"}, None)
    HX.get_open_hype_positions_curl = _boom
    buf = io.StringIO()
    with redirect_stdout(buf):
        res = HX.mirror_open("BTC", "SHORT", 50000.0, leverage=10)
    out = buf.getvalue()
    assert res.get("success") is True, "readback exception must never fail the fill"
    assert res.get("leverage_confirmed") is None
    assert "leverage readback failed" in out, "exception should be logged"
    print("PASS  readback exception → logged, success=True, conf=None (fail-open)")


if __name__ == "__main__":
    test_err_response_warns_and_fill_proceeds()
    test_agreeing_readback_no_mismatch()
    test_readback_unavailable_fails_open()
    test_readback_exception_fails_open()
    print("ALL PASS")
