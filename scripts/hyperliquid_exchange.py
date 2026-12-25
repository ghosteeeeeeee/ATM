"""
Hyperliquid Exchange Module for Hermes
Uses hyperliquid-python-sdk (0.22.0) + eth_account
Credentials sourced from /root/.hermes/.secrets.local

Rate limit strategy:
  /exchange endpoint (trading):  use SDK with built-in rate limiting + 5s gap
  /info    endpoint (read-only):  use curl directly with 1s gap (separate pool)
"""

from eth_account import Account
from hyperliquid.exchange import Exchange
import hyperliquid.utils.signing as signing
import pathlib, time, json, os, os as _os, math, sys, urllib.request, urllib.error, subprocess
from decimal import Decimal, ROUND_UP

from paths import *
from hermes_constants import LIVE_TRADING_ENABLED
# ─── Wallet Credentials ──────────────────────────────────────────────────────
_SECRETS = pathlib.Path(__file__).parent.parent / ".secrets.local"
if _SECRETS.exists():
    for line in _SECRETS.read_text().splitlines():
        k, _, v = line.strip().partition("=")
        if k and v and k not in ("MAIN_ACCOUNT_ADDRESS",):
            globals()[k] = v.strip('"')

_SIGNING_KEY            = globals().get("SIGNING_KEY", "")
SIGNING_WALLET_ADDRESS  = globals().get("SIGNING_WALLET_ADDRESS", "")  # loaded from .secrets.local above

# MAIN_ACCOUNT_ADDRESS = trading account (separate from signing wallet)
# .secrets.local has it but it's filtered above, so hardcode here
# Both wallets are loaded from .secrets.local but /info queries use this address
try:
    _SECRETS2 = pathlib.Path(__file__).parent.parent / ".secrets.local"
    for line in _SECRETS2.read_text().splitlines():
        k, _, v = line.strip().partition("=")
        if k == "MAIN_ACCOUNT_ADDRESS":
            MAIN_ACCOUNT_ADDRESS = v.strip('"')
            break
    else:
        MAIN_ACCOUNT_ADDRESS = "0x324a9713603863FE3A678E83d7a81E20186126E7"
except Exception:
    MAIN_ACCOUNT_ADDRESS = "0x324a9713603863FE3A678E83d7a81E20186126E7"
BASE_URL                = "https://api.hyperliquid.xyz"
_INFO_ENDPOINT          = BASE_URL + "/info"
_EXCHANGE_ENDPOINT      = BASE_URL + "/exchange"

# Cached SDK instances
_wallet   = None
_exchange = None

# ─── Cached HL meta (coin info, expires every 6h) ───────────────────────────
_META_CACHE        = {"data": None, "ts": 0}
_META_CACHE_TTL    = 21600  # 6 hours
# FIX (BUG-046, 2026-10-11): disk-persisted meta cache. The in-memory cache above is
# useless for short-lived per-minute processes (signal_compactor imports is_delisted
# → _get_meta → HL /info through the 2s-gated info_rate FileLock EVERY cycle).
# Evidence: signal-compactor.err.log grew to 5.8MB with 55,312 [LOCK-WAIT] info_rate
# lines (55% of file). With a disk cache, fresh processes skip the network entirely.
_HL_META_FILE      = '/root/.hermes/data/hl_meta_cache.json'

def _get_meta() -> dict:
    """Fetch full HL coin meta, cached in-memory (6h) and on disk (shared TTL).

    Disk cache is the cross-process layer: any consumer refreshes it at most once
    per _META_CACHE_TTL; everyone else (compactor, watchdog, guardian, decider)
    reads the file and never touches /info.
    """
    now = time.time()
    if _META_CACHE["data"] is not None and now - _META_CACHE["ts"] < _META_CACHE_TTL:
        return _META_CACHE["data"]
    # Disk layer: fresh file written by any process (including this one earlier)
    try:
        with open(_HL_META_FILE) as f:
            disk = json.load(f)
        if disk.get("meta") and now - disk.get("ts", 0) < _META_CACHE_TTL:
            _META_CACHE["data"] = disk["meta"]
            _META_CACHE["ts"]   = disk.get("ts", 0)
            return disk["meta"]
    except (FileNotFoundError, json.JSONDecodeError, OSError):
        pass
    try:
        result = _hl_info({"type": "meta"})
        if result:
            _META_CACHE["data"] = result
            _META_CACHE["ts"]   = now
            try:
                _os.makedirs(_os.path.dirname(_HL_META_FILE), exist_ok=True)
                with open(_HL_META_FILE, "w") as f:
                    json.dump({"ts": now, "meta": result}, f)
            except OSError as e:
                print(f"[_get_meta] disk cache write failed: {e}")
            return result
    except Exception as e:
        print(f"[_get_meta] fetch failed: {e}")
    # Fallback: return stale cache even if expired (better than nothing)
    if _META_CACHE["data"] is not None:
        print(f"[_get_meta] using stale cache (age: {now - _META_CACHE['ts']:.0f}s)")
        return _META_CACHE["data"]
    # Last resort: stale DISK cache (a sibling process may have fetched it)
    try:
        with open(_HL_META_FILE) as f:
            disk = json.load(f)
        if disk.get("meta"):
            print(f"[_get_meta] using stale DISK cache (age: {now - disk.get('ts', 0):.0f}s)")
            _META_CACHE["data"] = disk["meta"]
            _META_CACHE["ts"]   = disk.get("ts", 0)
            return disk["meta"]
    except (FileNotFoundError, json.JSONDecodeError, OSError):
        pass
    raise RuntimeError(f"[_get_meta] Cannot fetch HL meta and no cache available")

def _sz_decimals(token: str) -> int:
    """Return szDecimals for a coin from cached meta, default 4."""
    try:
        for coin in _get_meta().get("universe", []):
            if coin.get("name", "").upper() == token.upper():
                return int(coin.get("szDecimals", 4))
        return 4
    except Exception:
        return 4


def _round_position_sz(szi_raw, token: str) -> float:
    """
    Parse position size from HL 'szi' field and round to token's szDecimals.
    Uses Decimal to avoid float precision issues (e.g. 99.9 vs 100.0 for DYDX).

    szi_raw: the raw szi value from HL (can be string, float, int, or None)
    token:   token symbol to look up szDecimals
    Returns: rounded absolute size as float
    """
    try:
        decimals = _sz_decimals(token)
        # Parse as Decimal to avoid float precision issues
        if szi_raw is None:
            sz = Decimal("0")
        elif isinstance(szi_raw, (int, float)):
            sz = Decimal(str(szi_raw))
        else:
            sz = Decimal(str(szi_raw))
        # Round to token's szDecimals using ROUND_HALF_UP (standard rounding)
        if decimals > 0:
            quantizer = Decimal(f"0.{'0' * decimals}")
            sz = sz.quantize(quantizer, rounding=ROUND_UP)
        else:
            sz = sz.to_integral_value(rounding=ROUND_UP)
        return abs(float(sz))
    except Exception:
        # Fallback: parse as float directly
        try:
            return abs(float(szi_raw or 0))
        except Exception:
            return 0.0


# Tokens known to be non-tradable on Hyperliquid (returns 500/not in universe).
# These generate signals but can never be filled — hard block to prevent noise.
_HL_BLOCKLIST = {
    # K-tokens: meme coin forks. In HL universe but regime blindspots — pollute
    # the signals queue and block legitimate tokens. Added 2026-04-06.
    'KPEPE', 'KSHIB', 'KLUNC', 'KSHIBA', 'KLOKI', 'KNEIRO', 'KFLOKI', 'KBONK',
}

def is_delisted(token: str) -> bool:
    """Return True if token is delisted/halted on Hyperliquid (no new positions)."""
    # Hard blocklist first — tokens that cause 500 errors or are otherwise untradeable
    if token.upper() in _HL_BLOCKLIST:
        return True
    try:
        for coin in _get_meta().get("universe", []):
            if coin.get("name", "").upper() == token.upper():
                return bool(coin.get("isDelisted", False))
        # Token not found in HL universe — treat as delisted (non-tradeable)
        return True
    except Exception:
        return True  # On error, assume delisted to be safe


def is_tradeable(token: str) -> bool:
    """Return True if token can be traded on Hyperliquid."""
    return not is_delisted(token)


def get_tradeable_tokens() -> set:
    """Return set of tradeable (non-delisted) token names from HL meta."""
    try:
        return {
            c["name"] for c in _get_meta().get("universe", [])
            if not c.get("isDelisted", False)
        }
    except Exception:
        return set()


# Asset ID cache: populated from meta marginTableId (unique per coin, stable)
_ASSET_ID_CACHE = {}

def _asset_id(token: str) -> int:
    """Return asset ID for a coin from cached meta."""
    if token in _ASSET_ID_CACHE:
        return _ASSET_ID_CACHE[token]
    try:
        for coin in _get_meta().get("universe", []):
            if coin.get("name", "").upper() == token.upper():
                aid = int(coin.get("marginTableId", 0))
                _ASSET_ID_CACHE[token] = aid
                return aid
        return 0
    except Exception:
        return 0


_LEVERAGE_CACHE = {}   # {coin: max_leverage}

def _coin_max_leverage(token: str) -> int:
    """Get max leverage for a coin from cached HL meta (auto-populated)."""
    if token in _LEVERAGE_CACHE:
        return _LEVERAGE_CACHE[token]
    try:
        for coin in _get_meta().get("universe", []):
            if coin.get("name", "").upper() == token.upper():
                lev = int(coin.get("maxLeverage", 10))
                _LEVERAGE_CACHE[token] = lev
                return lev
        _LEVERAGE_CACHE[token] = 10
        return 10
    except Exception:
        _LEVERAGE_CACHE[token] = 10
        return 10


def _round_tick(token: str, price: float) -> float:
    """
    Round a price to HL's tick size for a coin.
    Uses the same formula as Exchange._slippage_price:
      perpetuals (asset_id < 10000): round to (6 - sz_decimals) dp
      spot (asset_id >= 10000):      round to (8 - sz_decimals) dp
    """
    try:
        decimals = _sz_decimals(token)
        asset_id = _asset_id(token)
        if asset_id < 10000:   # perpetual
            dp = max(0, 6 - decimals)
        else:                   # spot
            dp = max(0, 8 - decimals)
        return round(price, dp)
    except Exception:
        return round(price, 4)  # safe fallback

# Export flag so callers can check mirroring availability
HYPE_AVAILABLE = True

# ─── Kill Switch ──────────────────────────────────────────────────────────────
# Stored in a file so it survives restarts and can be set by cron/CLI.
_KILL_FILE = LIVESWITCH_FILE


def _load_flags() -> dict:
    try:
        with open(_KILL_FILE) as f:
            return json.load(f)
    except (FileNotFoundError, json.JSONDecodeError):
        return {"live_trading": False}


def _save_flags(flags: dict):
    _os.makedirs(_os.path.dirname(_KILL_FILE), exist_ok=True)
    with open(_KILL_FILE, "w") as f:
        json.dump(flags, f, indent=2)


def is_live_trading_enabled(is_manual: bool = False) -> bool:
    """
    Final kill-switch for live trading on Hyperliquid.

    Controlled by hermes_constants.LIVE_TRADING_ENABLED. Additionally, when the
    vacation-guardrail pause marker exists, live mode is forced OFF (paper)
    regardless of the constant — so a pause survives any timer restart
    (health_monitor, smoke_test, manual). hype_live_trading.json is NOT
    consulted (ghost-trades history); the pause marker is the runtime gate.
    Clear vacation_pause.json to resume live trading.

    is_manual=True bypasses the vacation pause marker — direct CEO commands
    (brain.py trade add --real) always go through. The guardrail still blocks
    automated signal execution.
    """
    if not LIVE_TRADING_ENABLED:
        return False
    # manual CEO trades bypass the vacation pause — only the constant gates them
    if is_manual:
        return True
    # vacation pause marker → force paper until human clears the marker
    _pause_marker = os.path.join(HERMES_DATA, 'vacation_pause.json')
    if os.path.exists(_pause_marker):
        return False
    return True


def enable_live_trading() -> dict:
    """
    Enable live trading mirroring. Closes all existing real positions first,
    then enables mirroring for future paper trades.
    """
    # Close all open positions before enabling
    positions = get_open_hype_positions_curl()
    closed = []
    errors = []
    for coin, pos in positions.items():
        r = close_position(coin)
        if r.get("success"):
            closed.append(coin)
        else:
            errors.append(f"{coin}: {r.get('error', 'unknown')}")
    _save_flags({"live_trading": True, "reason": "enabled", "ts": time.time()})
    result = {"live_trading": True, "closed_positions": closed}
    if errors:
        result["close_errors"] = errors
    return result


def disable_live_trading(exclude_coins=None) -> dict:
    """
    Disable live trading mirroring. Closes all open real positions immediately,
    then disables mirroring for future paper trades.

    exclude_coins: list of coin names to KEEP open (e.g. manual CEO trades).
    FIX (2026-10-17): vacation guardrail pause was force-closing manual CEO
    trades (trade #16257 BTC SHORT closed at +0.76% by pause_trading without
    CEO intent). Manual trades are now exempt from guardrail closes.
    """
    exclude = {c.upper() for c in (exclude_coins or [])}
    positions = get_open_hype_positions_curl()
    closed = []
    skipped = []
    errors = []
    for coin, pos in positions.items():
        if coin.upper() in exclude:
            skipped.append(coin)
            continue
        r = close_position(coin)
        if r.get("success"):
            closed.append(coin)
        else:
            errors.append(f"{coin}: {r.get('error', 'unknown')}")
    _save_flags({"live_trading": False, "reason": "disabled", "ts": time.time()})
    result = {"live_trading": False, "closed_positions": closed, "kept_open": skipped}
    if errors:
        result["close_errors"] = errors
    return result


def trading_status() -> dict:
    """Return full trading status: flag + open positions + account value."""
    flags = _load_flags()
    live = flags.get("live_trading", False)
    positions = get_open_hype_positions_curl()
    acct = get_account_value_curl()
    return {
        "live_trading": live,
        "flag_reason": flags.get("reason", "unknown"),
        "flag_ts": flags.get("ts"),
        "open_positions": positions,
        "account_value": acct.get("account_value"),
        "withdrawable": acct.get("withdrawable"),
    }


# ─── SDK Instances ────────────────────────────────────────────────────────────
def get_wallet():
    global _wallet
    if _wallet is None:
        _wallet = Account.from_key(_SIGNING_KEY)
        assert _wallet.address.lower() == SIGNING_WALLET_ADDRESS.lower(), \
            f"Wallet mismatch: {_wallet.address} != {SIGNING_WALLET_ADDRESS}"
    return _wallet


def get_exchange():
    """
    Get or create cached Exchange instance.
    Handles rate-limit errors at init time with retry + backoff.
    """
    global _exchange
    if _exchange is not None:
        return _exchange

    import time as _time
    for attempt in range(5):
        try:
            _exchange = Exchange(
                get_wallet(),
                base_url=BASE_URL,
                account_address=MAIN_ACCOUNT_ADDRESS,
            )
            return _exchange
        except Exception as e:
            err_str = str(e)
            if "429" in err_str or "rate limit" in err_str.lower() or "null" in err_str:
                delay = (attempt + 1) * 5
                sys.stderr.write(f"[HYPE] Exchange init rate-limited, retrying in {delay}s...\n"); sys.stderr.flush()
                _time.sleep(delay)
            else:
                raise
    # Final attempt
    _exchange = Exchange(get_wallet(), base_url=BASE_URL, account_address=MAIN_ACCOUNT_ADDRESS)
    return _exchange


# ─── Rate Limiters ───────────────────────────────────────────────────────────
# /exchange: tracked via SDK-internal + file-backed gap
_EXCHANGE_RATE_FILE = "/var/www/hermes/data/hype_exchange_rate.json"


def _exchange_rate_limit():
    """Block until 10s have passed since last exchange call (HL rate limit: 10s between /exchange calls).
    Uses FileLock to prevent concurrent processes from racing and all hitting HL at once.
    Uses interval=0.1s for fast lock acquisition."""
    from hermes_file_lock import FileLock
    _os.makedirs(_os.path.dirname(_EXCHANGE_RATE_FILE), exist_ok=True)
    with FileLock('exchange_rate', interval=0.1):
        try:
            with open(_EXCHANGE_RATE_FILE) as f:
                data = json.load(f)
        except (FileNotFoundError, json.JSONDecodeError):
            data = {"last_call": 0}
        elapsed = time.time() - data.get("last_call", 0)
        if elapsed < 10:
            time.sleep(10 - elapsed)
        with open(_EXCHANGE_RATE_FILE, "w") as f:
            json.dump({"last_call": time.time()}, f)


# /info: separate rate limit pool — use curl directly with 1s gap
_INFO_RATE_FILE = "/var/www/hermes/data/hype_info_rate.json"


def _info_rate_limit():
    """Block until 2s has passed since last /info API call.
    CloudFront CDN returns 429 at ~1 req/s per IP — 2s gap is safe.
    Uses FileLock to prevent concurrent processes from racing and all hitting HL at once.
    Uses interval=0.1s for fast lock acquisition (default 60s is too slow for rate limiting).
    """
    from hermes_file_lock import FileLock
    _os.makedirs(_os.path.dirname(_INFO_RATE_FILE), exist_ok=True)
    with FileLock('info_rate', interval=0.1):
        try:
            with open(_INFO_RATE_FILE) as f:
                data = json.load(f)
        except (FileNotFoundError, json.JSONDecodeError):
            data = {"last_call": 0}
        elapsed = time.time() - data.get("last_call", 0)
        if elapsed < 2.0:
            time.sleep(2.0 - elapsed)
        with open(_INFO_RATE_FILE, "w") as f:
            json.dump({"last_call": time.time()}, f)


def _http_post(endpoint: str, payload: dict, timeout: int = 10) -> dict:
    """Make an HTTP POST request with exponential backoff retry on rate-limiting."""
    data = json.dumps(payload).encode()
    headers = {
        "Content-Type": "application/json",
        "User-Agent": "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36",
    }
    req = urllib.request.Request(endpoint, data=data, headers=headers, method="POST")

    for attempt in range(8):
        try:
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                result = json.loads(resp.read().decode())
                if result is None or (isinstance(result, str) and result.strip() in ("rate limited", "null")):
                    raise Exception("Rate limited")
                return result
        except urllib.error.HTTPError as e:
            body = e.read().decode() if e.fp else ""
            if e.code == 429 or "rate limited" in body.lower() or body.strip() in ("rate limited", "null"):
                wait = min(4 ** attempt, 10)  # cap at 10s instead of 64s
                sys.stderr.write(f"[_http_post] 429 rate-limited, attempt {attempt+1}/8, waiting {wait}s...\n"); sys.stderr.flush()
                time.sleep(wait)
                continue
            raise Exception(f"HTTP {e.code}: {body}")
        except Exception as e:
            if "429" in str(e) or "rate limited" in str(e).lower():
                wait = min(4 ** attempt, 10)  # cap at 10s instead of 64s
                sys.stderr.write(f"[_http_post] rate-limited (try {attempt+1}/8), waiting {wait}s...\n"); sys.stderr.flush()
                time.sleep(wait)
                continue
            raise
    raise RuntimeError("[_http_post] All 8 attempts rate-limited — HL is overloaded")


# ─── /info endpoint (read-only, separate rate limit pool) ────────────────────
def _hl_info(payload: dict) -> dict:
    """Call the /info endpoint with rate limiting."""
    _info_rate_limit()
    return _http_post(_INFO_ENDPOINT, payload)


def get_prices_curl(tokens=None):
    """Get mid prices via curl to /info (bypasses SDK rate limit).

    Returns {} if HL returns empty (rate-limited) — callers must handle this.
    """
    result = _hl_info({"type": "allMids"})
    if not result:  # HL returns {} when rate-limited
        return {}
    if tokens:
        return {t: float(result[t]) for t in tokens if t in result}
    return {t: float(v) for t, v in result.items() if v}


def get_account_value_curl():
    """Get account value via curl to /info (separate rate limit pool)."""
    try:
        result = _hl_info({
            "type": "clearinghouseState",
            "user": MAIN_ACCOUNT_ADDRESS,
        })
        # HL nests the values: clearinghouseState top keys are
        # marginSummary/crossMarginSummary — a top-level accountValue
        # does NOT exist (bug_hunter deep-rulings 2026-11-21 BLOCKER:
        # the old result.get("accountValue") returned None always →
        # every heat-gated fill deferred = dark ladder). Read the nested
        # path with a top-level fallback; coerce numeric strings (HL
        # returns strings) so callers can do arithmetic directly.
        _ms = result.get("marginSummary") or {}
        def _num(v):
            if v is None:
                return None
            try:
                return float(v)
            except (TypeError, ValueError):
                return None
        return {
            "account_value": _num(_ms.get("accountValue")
                                  if _ms.get("accountValue") is not None
                                  else result.get("accountValue")),
            "withdrawable": _num(result.get("withdrawable")
                                 if result.get("withdrawable") is not None
                                 else _ms.get("withdrawable")),
            "positions_raw": result.get("assetPositions", []),
        }
    except Exception:
        return {}


def get_open_hype_positions_curl():
    """Get open positions from Hyperliquid using SDK user_state (uses MAIN_ACCOUNT_ADDRESS).
    SDK's user_state() is more reliable than raw curl for this account.
    
    FALLBACK (2026-05-30): Exchange.__init__ crashes with IndexError on HL API schema change.
    Uses direct REST /info endpoint with clearinghouseState to bypass broken SDK path.
    """
    try:
        _exchange = get_exchange()
        state = _exchange.info.user_state(MAIN_ACCOUNT_ADDRESS)
    except Exception as _e:
        # Fallback: direct REST call bypassing broken Exchange SDK path
        # HL SDK Exchange() crashes at Info.__init__ due to API schema change
        # Use requests directly with the same clearinghouseState endpoint
        import requests as _req
        _resp = _req.post(
            'https://api.hyperliquid.xyz/info',
            json={'type': 'clearinghouseState', 'user': MAIN_ACCOUNT_ADDRESS},
            timeout=10
        )
        if _resp.status_code != 200:
            raise RuntimeError(f"HL API error: {_resp.status_code} {_resp.text[:100]}")
        state = _resp.json()
    
    aps = state.get("assetPositions", [])
    out = {}
    for p in aps:
        pos = p.get("position", {})
        coin = pos.get("coin", "")
        szi_raw = pos.get("szi")
        try:
            raw_sz = float(szi_raw or 0)
        except Exception:
            raw_sz = 0
        sz = _round_position_sz(szi_raw, coin)
        if sz == 0 and raw_sz == 0:
            continue
        # BUG FIX (2026-04-02): extract leverage before dict literal
        # HL returns leverage as dict {'type': 'cross', 'value': 5}, extract numeric value
        lev_data = pos.get("leverage", {})
        if isinstance(lev_data, dict):
            lev = float(lev_data.get("value", 1)) or 1
        elif isinstance(lev_data, (int, float)):
            lev = float(lev_data)
        else:
            lev = 1
        raw_entry = pos.get("entryPx", 0) or 0
        # FATAL ERROR FIX (2026-04-19): HL returns entryPx=null for some positions.
        # float(None or 0) = 0.0 — overwriting real entry prices with 0 corrupts PnL.
        # If entryPx is null/0, leave entry_px as None so caller can fall back to
        # trade history or preserve existing DB value. Never write 0 as a sentinel.
        entry_px = float(raw_entry) if raw_entry not in (None, 0, "0") else None
        out[coin] = {
            "size": sz,
            "direction": "LONG" if raw_sz > 0 else "SHORT",
            "entry_px": entry_px,
            "unrealized_pnl": float(pos.get("unrealizedPnl", 0) or 0),
            "leverage": lev,
        }
    return out


# ─── /exchange endpoint (trading, uses SDK) ──────────────────────────────────
def _exchange_retry(fn, max_attempts=5, base_delay=5):
    """Retry fn() with exponential backoff on rate-limit errors."""
    for attempt in range(max_attempts):
        try:
            return fn()
        except Exception as e:
            err_str = str(e)
            if "429" in err_str or "rate limited" in err_str.lower():
                delay = base_delay * (2 ** attempt)
                print(f"[HYPE Exchange] Rate limited (attempt {attempt+1}/{max_attempts}) — sleeping {delay}s")
                time.sleep(delay)
            else:
                raise
    raise RuntimeError(f"All {max_attempts} attempts failed for {fn.__name__}")


def place_order(name, side, sz, price=None, order_type="Limit", tif="Gtc",
                reduce_only=False):
    """Place an order on Hyperliquid via /exchange."""
    # EMERGENCY GUARD (2026-04-02): Solana tokens are indexed but NOT tradeable on HL.
    # Orders fail silently, guardian opens/closes phantom positions. Block all trades.
    if name.upper() in ('PANDORA', 'JELLY', 'FRIEND', 'FTM', 'CANTO', 'MANTA', 'LOOM',
                         'BONK', 'WIF', 'PYTH', 'JTO', 'RAY', 'SRM', 'MNGO', 'APTOS',
                         'SAGE', 'SAMO', 'DUST', 'HNT'):
        return {"success": False, "error": f"SOLANA_TOKEN_BLOCKED: {name} is not tradeable on Hyperliquid"}
    _exchange_rate_limit()
    exchange = get_exchange()

    def _do():
        try:
            exchange = get_exchange()
        except Exception as _e:
            # SDK Exchange() init crashed (HL API schema change breaking Info.__init__).
            # Use direct REST fallback for trading — build the order action manually and
            # POST to /exchange directly with the wallet signature.
            import requests as _req
            from eth_account import Account
            import json as _json

            wallet = get_wallet()
            coin = name.upper()
            is_buy = (side == "BUY")
            sz_str = f"{sz}"
            limit_px = price or 0

            # Build order action for Hyperliquid /exchange
            order_action = {
                "type": "order",
                "coin": coin,
                "side": "Buy" if is_buy else "Sell",
                "sz": sz_str,
                "limitPx": str(limit_px),
                "orderType": {"limit": {"tif": tif}} if order_type == "Limit" else {"market": {}},
                "reduceOnly": reduce_only,
            }

            # Get nonce from HL
            nonce_resp = _req.post('https://api.hyperliquid.xyz/info',
                                   json={'type': 'nonce'},
                                   timeout=10)
            nonce = int(nonce_resp.json()['nonce'])

            # Sign the action
            from hyperliquid.utils.signing import sign_l1_action
            signature = sign_l1_action(wallet, order_action, nonce)

            # POST to /exchange
            payload = {
                "action": order_action,
                "nonce": nonce,
                "signature": signature,
                "vaultAddress": None,
            }
            resp = _req.post('https://api.hyperliquid.xyz/exchange',
                             json=payload, timeout=10)
            if resp.status_code == 200:
                result = resp.json()
                if result.get('status') == 'err':
                    return {"success": False, "error": result.get('response', 'HL error')}
                # Check statuses
                statuses = result.get('response', {}).get('data', {}).get('statuses', [])
                for s in statuses:
                    if 'error' in s:
                        return {"success": False, "error": s['error']}
                return {"success": True, "result": result}
            else:
                return {"success": False, "error": f"HTTP {resp.status_code}: {resp.text[:100]}"}

        if order_type == "Market":
            return exchange.market_open(
                name=name,
                is_buy=(side == "BUY"),
                sz=sz,
                px=price or 0,
                slippage=0.005,
            )
        else:
            otype = {"limit": {"tif": tif}}
            return exchange.order(
                name=name,
                is_buy=(side == "BUY"),
                sz=sz,
                limit_px=price or 0,
                order_type=otype,
                reduce_only=reduce_only,
            )

    try:
        result = _exchange_retry(_do)
        # Guard: if result is a string (raw error from SDK), handle gracefully
        if not isinstance(result, dict):
            return {"success": False, "error": f"Non-dict response from exchange: {result}"}
        # FIX (audit2 Issue 8): the REST-fallback branch inside _do returns an
        # already-shaped {"success": False, "error": ...} on failure — without
        # this check the outer wrapper re-wrapped it as success=True.
        if result.get("success") is False:
            return result
        # Guard: top-level error status from HL (e.g. rate limit exceeded)
        if result.get("status") == "err":
            err_msg = result.get("response", "Unknown HL error")
            return {"success": False, "error": err_msg}
        # Check for error inside nested statuses
        statuses = (
            result.get("response", {})
            .get("data", {})
            .get("statuses", [])
        )
        for s in statuses:
            if "error" in s:
                return {"success": False, "error": s["error"]}
        return {"success": True, "result": result}
    except Exception as e:
        return {"success": False, "error": str(e)}


def close_position(name, slippage=0.02, direction=None,
                   exclude_trade_id=None, exclude_signal=None):
    """

    Close an open position via /exchange.
    Gets position size from /info (separate pool), then places reduce-only
    GTC limit at current mid price (properly rounded to tick size).

    The sibling-row gate (bug_hunter finding 4, the CEO's add directive):
    multiple DB rows can share ONE merged HL position (the trendline adds)
    and this call flattens 100% of the exchange position — a per-row exit
    would strip the sibling rows' real exposure. Close only when this is
    the LAST open row for this token[+direction] (the last-out closes).
    Returns {"success": False, "deferred": True, ...} when deferred; the
    direction/exclude params exist so a caller's OWN open row never counts
    as its own sibling. The gate is HERE (not in mirror_close) so the
    direct callers — guardian's emergency hard-stops and continuum — are
    covered too.

    Args:
        name: token symbol
        slippage: slippage tolerance. Default 0.02 (2%) — BUG-5 fix.
                  Emergency closes (cut-loser, flip) need wider slippage
                  than normal closes to avoid partial fills in volatile markets.
    """

    # the sibling gate (the choke point — see the docstring)
    _sc = _scu = None
    try:
        from psycopg2 import connect as _pgc
        _sc = _pgc(host='/var/run/postgresql', database='brain', user='postgres')
        _scu = _sc.cursor()
        _q = ("SELECT COUNT(*) FROM trades WHERE token=%s AND status='open' "
              "AND (signal IS NULL OR signal NOT LIKE '%%-hedge')")
        _p = [name.upper()]
        if direction:
            _q += " AND direction=%s"
            _p.append(direction.upper())
        if exclude_trade_id is not None:
            _q += " AND id<>%s"
            _p.append(exclude_trade_id)
        if exclude_signal:
            _q += " AND (signal IS NULL OR signal NOT LIKE '%%' || %s || '%%')"
            _p.append(exclude_signal)
        _scu.execute(_q, tuple(_p))
        _siblings = _scu.fetchone()[0]
    except Exception as _se:
        # fail-open to the old behavior: the single-row case is the norm and
        # a rare DB error must not strand the exchange position
        print(f"[HYPE] sibling check failed ({_se}) — closing as before")
        _siblings = 0
    finally:
        # always release — the except path used to leak the conn/cursor
        # (long-lived callers: hl-sync-guardian loop, position_manager)
        for _c in (_scu, _sc):
            try:
                if _c is not None:
                    _c.close()
            except Exception:
                pass
    if _siblings > 0:
        print(f"[HYPE] DEFERRED close {direction or '?'} {name}: {_siblings} sibling row(s) still open — the merged position stays (the last-out closes it)")
        return {"success": False, "deferred": True,
                "message": f"{_siblings} sibling rows open — HL close deferred"}
    _exchange_rate_limit()

    # Get position size from /info (separate rate-limit pool from /exchange)
    positions = get_open_hype_positions_curl()
    if name not in positions:
        return {"success": False, "message": f"No open position for {name}"}
    pos = positions[name]

    exchange = get_exchange()

    def _do():
        # market_close uses SDK's internal tick rounding (always correct)
        return exchange.market_close(coin=name, sz=None, slippage=slippage)

    try:
        result = _exchange_retry(_do)
        if not isinstance(result, dict):
            return {"success": False, "error": f"Non-dict response from exchange: {result}"}
        if result.get("status") == "err":
            err_msg = result.get("response", "Unknown HL error")
            return {"success": False, "error": err_msg}
        statuses = (
            result.get("response", {})
            .get("data", {})
            .get("statuses", [])
        )
        for s in statuses:
            if "error" in s:
                return {"success": False, "error": s["error"]}
        return {"success": True, "result": result}
    except Exception as e:
        return {"success": False, "error": str(e)}


def close_all_positions():
    """Close ALL open Hyperliquid positions. Returns list of closed coins."""
    positions = get_open_hype_positions_curl()
    closed = []
    for coin in list(positions.keys()):
        r = close_position(coin)
        closed.append({"coin": coin, "success": r.get("success"), "error": r.get("error")})
    return closed


# ─── Legacy SDK-based functions (still available for direct use) ─────────────
def get_prices(tokens=None):
    """Get mid prices via SDK (uses /info pool — prefer get_prices_curl)."""
    from hyperliquid.info import Info
    info = Info(base_url=BASE_URL, skip_ws=True)
    all_mids = info.all_mids()
    if tokens:
        return {t: float(all_mids[t]) for t in tokens if t in all_mids}
    return {t: float(v) for t, v in all_mids.items()}


def get_account_value():
    """Get total account value via SDK (uses /info pool — prefer get_account_value_curl)."""
    from hyperliquid.info import Info
    info = Info(base_url=BASE_URL, skip_ws=True)
    try:
        state = info.user_state(MAIN_ACCOUNT_ADDRESS)
        return {
            "account_value": state.get("accountValue"),
            "margin_used": state.get("marginUsed"),
            "withdrawable": state.get("withdrawable"),
        }
    except Exception:
        return {}


def get_open_hype_positions():
    """Get open positions. Uses subprocess curl to avoid SDK caching issues and
    because clearinghouseState can return empty for some accounts even with correct address."""
    try:
        result = subprocess.run(
            ['curl', '-s', '-X', 'POST', _INFO_ENDPOINT,
             '-H', 'Content-Type: application/json',
             '-d', json.dumps({'type': 'clearinghouseState', 'user': MAIN_ACCOUNT_ADDRESS})],
            capture_output=True, text=True, timeout=15
        )
        data = json.loads(result.stdout)
        positions = data.get("assetPositions", []) or []
        out = {}
        for p in positions:
            pos = p.get("position", {})
            coin = pos.get("coin", "")
            szi_raw = pos.get("szi")
            try:
                raw_sz = float(szi_raw or 0)
            except Exception:
                raw_sz = 0
            sz = _round_position_sz(szi_raw, coin)
            if sz == 0 and raw_sz == 0:
                continue
            out[coin] = {
                "size": sz,
                "direction": "LONG" if raw_sz > 0 else "SHORT",
                "entry_px": float(pos.get("entryPx", 0) or 0),
                "unrealized_pnl": float(pos.get("unrealizedPnl", 0) or 0),
            }
        return out
    except Exception as e:
        print(f"[HYPE] get_open_hype_positions error: {e}")
        return {}


# ─── Mirroring Config ─────────────────────────────────────────────────────────
# Size decimal overrides — MUST match HL live meta (check via /info meta endpoint).
# These override whatever _sz_decimals() returns from the live meta.
# Only needed when _get_meta() cache is cold or the meta endpoint is unavailable.
SZ_DECIMALS = {
    "HYPE": 2, "BTC": 6, "ETH": 4, "SOL": 4,
}

# ─── Mirroring Config ─────────────────────────────────────────────────────────
MARGIN_USAGE_PCT = 0.07    # 7% of withdrawable balance per trade (NOTIONAL, not margin)
MIN_TRADE_USDT   = 11.0    # HL minimum NOTIONAL ($10 + $1 buffer)
                            # At 5x leverage: $11 notional = $2.20 margin risked
                            # At 3x leverage: $11 notional = $3.67 margin risked
MIN_ORDER_BUFFER = 0.10    # extra $ to guarantee we clear HL min ($11.10 vs $11.00)


def _get_trade_size_usdt() -> float:
    """Return NOTIONAL amount to trade (7% of withdrawable, min $11).

    Dynamic sizing: as account balance grows, position sizes grow proportionally.
    This is NOTIONAL (including leverage), not margin (risked amount).
    Example at 5x leverage:
        $150 balance → $10.50 → $11 (min) → $2.20 margin risked
        $300 balance → $21.00 notional → $4.20 margin risked
        $500 balance → $35.00 notional → $7.00 margin risked
    """
    state = get_account_value_curl()
    withdrawable = float(state.get("withdrawable", 0) or 0)
    if withdrawable <= 0:
        withdrawable = float(state.get("account_value", 0) or 0)
    return max(withdrawable * MARGIN_USAGE_PCT, MIN_TRADE_USDT)

# ─── Trade History (for HL ground-truth sync) ─────────────────────────────────

def get_trade_history(start_time_ms: int, end_time_ms: int = None) -> list:
    """
    Fetch user's fill history from Hyperliquid /info endpoint.
    Used to sync brain.py trades with actual HL realized PnL.

    Args:
        start_time_ms: Unix timestamp in milliseconds (e.g. 1709308800000)
        end_time_ms:   Unix timestamp in ms (default: now)

    Returns list of fill dicts, newest first:
        {
            "coin": str,
            "side": str,          # "A" = Open fill, "B" = Close fill (with realized PnL)
            "dir": str,           # "L" (Long) or "S" (Short)
            "px": float,          # fill price
            "sz": float,          # fill size
            "closed_pnl": float,  # realized PnL (only on close fills)
            "hash": str,
            "oid": int,
            "time_ms": int,
        }
    """
    # Retry with exponential backoff for CloudFront / HL rate limits
    for attempt in range(4):
        _info_rate_limit()
        info = get_exchange().info
        if end_time_ms is None:
            end_time_ms = int(time.time() * 1000)
        try:
            raw = info.user_fills_by_time(MAIN_ACCOUNT_ADDRESS, start_time_ms, end_time_ms)
            fills = []
            for f in raw:
                fills.append({
                    "coin":       f["coin"],
                    "side":       f.get("side", ""),
                    "dir":        f.get("dir", ""),
                    "px":         float(f["px"]),
                    "sz":         float(f["sz"]),
                    "closed_pnl": float(f["closedPnl"]) if f.get("closedPnl") else 0.0,
                    "hash":       f.get("hash", ""),
                    "oid":        f.get("oid", 0),
                    "time_ms":    f.get("time", 0),
                })
            fills.sort(key=lambda x: x["time_ms"], reverse=True)
            return fills
        except Exception as e:
            err_str = str(e)
            if "429" in err_str:
                wait = 2 ** attempt + 1
                print(f"[HL get_trade_history] 429 on attempt {attempt+1}, retrying in {wait}s...")
                time.sleep(wait)
                continue
            print(f"[HL get_trade_history] error: {e}")
            return []
    return []


def get_realized_pnl(token: str, start_time_ms: int, end_time_ms: int = None) -> dict:
    """
    Get realized PnL for a specific token within a time window.
    Returns weighted-avg entry/exit prices and total realized PnL from HL fills.
    """
    fills = get_trade_history(start_time_ms, end_time_ms)
    token_fills = [f for f in fills if f["coin"].upper() == token.upper()]
    if not token_fills:
        return {"realized_pnl": 0.0, "entry_price": 0.0, "exit_price": 0.0,
                "total_size": 0.0, "fills": 0}

    # HL uses side + dir to indicate fill type:
    #   LONG open:  side="B" dir="Open Long"
    #   LONG close: side="A" dir="Close Long"
    #   SHORT open: side="A" dir="Open Short"
    #   SHORT close: side="B" dir="Close Short"
    # Use "dir" field (contains "Open" or "Close") to identify fill direction.
    def is_open_fill(f):
        return "Open" in f.get("dir", "")
    def is_close_fill(f):
        return "Close" in f.get("dir", "")

    open_fills  = [f for f in token_fills if is_open_fill(f)]
    close_fills = [f for f in token_fills if is_close_fill(f)]

    def wavg_price(fills_list):
        if not fills_list:
            return 0.0
        total = sum(f["sz"] for f in fills_list)
        return sum(f["px"] * f["sz"] for f in fills_list) / total if total else 0.0

    return {
        "realized_pnl": sum(f["closed_pnl"] for f in close_fills),
        "entry_price":  wavg_price(open_fills),
        "exit_price":   wavg_price(close_fills),
        "total_size":   sum(f["sz"] for f in token_fills),
        "fills":        len(token_fills),
    }


def mirror_get_entry_fill(token: str, start_time_ms: int, window_ms: int = 300000) -> dict:
    """
    Get actual entry fill price for a position that was just opened.
    Looks up OPEN fills (side=A for LONG, side=B for SHORT) within window_ms
    after start_time_ms. Computes size-weighted average fill price.

    Returns {"success": True, "entry_price": float, "realized_pnl": float}
            or {"success": False} if no entry fill found.
    """
    end_ms = start_time_ms + window_ms
    fills = get_trade_history(start_time_ms, end_ms)
    token_upper = token.upper()
    # Use "dir" field to identify OPEN fills only (not close fills).
    # For LONG opens: side="B" dir="Open Long"
    # For SHORT opens: side="A" dir="Open Short"
    entry_fills = [f for f in fills
                   if f["coin"].upper() == token_upper
                   and "Open" in f.get("dir", "")]
    if not entry_fills:
        return {"success": False}
    total_sz = sum(abs(f["sz"]) for f in entry_fills)
    return {
        "success":      True,
        "entry_price":  sum(f["px"] * abs(f["sz"]) for f in entry_fills) / total_sz,
        "total_sz":     total_sz,
        "fill_count":   len(entry_fills),
    }


def mirror_get_exit_fill(token: str, start_time_ms: int, window_ms: int = 300000) -> dict:
    """
    Get actual exit fill for a recently-closed position.
    Looks up fills within window_ms after start_time_ms (default: 5 min).

    Returns {"success": True, "exit_price": float, "realized_pnl": float}
            or {"success": False} if no exit fill found.
    """
    end_ms = start_time_ms + window_ms
    fills = get_trade_history(start_time_ms, end_ms)
    # Use "dir" field (contains "Close") to identify exit fills, not just "side".
    # For LONG closes: side="A" dir="Close Long"
    # For SHORT closes: side="B" dir="Close Short"
    close_fills = [f for f in fills
                   if f["coin"].upper() == token.upper() and "Close" in f.get("dir", "")]
    if not close_fills:
        return {"success": False}
    total_sz = sum(f["sz"] for f in close_fills)
    return {
        "success":      True,
        "exit_price":   sum(f["px"] * f["sz"] for f in close_fills) / total_sz,
        "realized_pnl": sum(f["closed_pnl"] for f in close_fills),
        "time_ms":      close_fills[0]["time_ms"],
    }


def _extract_limit_oid(place_result) -> int:
    """Pull the resting order's oid out of place_order's nested response.

    FIX (audit2 Issue 7): official HL docs return {"resting": {"oid": ...}}
    for a placed resting order — the old code only read s['order'] (a shape
    no code path in this repo produces), so the targeted cancel never fired
    and cancel_all_open_orders ran every time. Reads 'resting' first, then
    'order' for safety, and unwraps the REST-fallback double-wrap
    (audit2 Issue 8): {success, result: {success, result: {response...}}}.
    """
    try:
        pr = place_result
        for _ in range(3):
            if isinstance(pr, dict) and "response" not in pr and \
                    isinstance(pr.get("result"), dict):
                pr = pr["result"]
            else:
                break
        sts = pr.get("response", {}).get("data", {}).get("statuses", [])
        for s in sts:
            oid = (s.get("resting") or s.get("order") or {}).get("oid")
            if oid is not None:
                return int(oid)
    except Exception:
        pass
    return None


def _cancel_unfilled_limit(token: str, place_result) -> bool:
    """Cancel an ALO order that did not fill within the maker window.

    Returns True when a cancel was CONFIRMED. FIX (audit2 Issue 6.2): failures
    were swallowed while the caller reported 'order cancelled' — now a failed
    targeted cancel falls back to cancel_all_open_orders (in the HL-first flow
    no position exists yet for this token, so the only resting orders are
    leftovers — letting one fill without a DB row is worse than cancelling),
    and a total failure returns False so the caller can report
    maker_cancel_failed instead of falsely claiming no position exists.
    """
    oid = _extract_limit_oid(place_result)
    try:
        if oid is not None:
            r = cancel_bulk_orders([{"coin": token.upper(), "oid": oid}])
            ok = bool(r.get("success"))
            print(f"[maker] cancelled unfilled ALO {token} oid={oid} success={ok}")
            if ok:
                return True
            r2 = cancel_all_open_orders(token.upper())
            ok2 = bool(r2.get("success"))
            print(f"[maker] targeted cancel failed — cancel_all_open_orders "
                  f"fallback for {token}: success={ok2}")
            return ok2
        r = cancel_all_open_orders(token.upper())
        ok = bool(r.get("success"))
        print(f"[maker] WARNING oid parse failed for {token} — "
              f"cancel_all_open_orders fallback: success={ok}")
        return ok
    except Exception as e:
        print(f"[maker] ERROR cancelling unfilled ALO {token}: {e}")
        return False


# ─── Mirror Functions ─────────────────────────────────────────────────────────
# These are the ones called by brain.py and position_manager.py.
# They check the kill switch before doing anything.

def mirror_open(token: str, direction: str, entry_price: float, leverage: int = None,
                size_mult: float = 1.0, size_usdt_override: float = None,
                is_manual: bool = False, order_type: str = 'Market',
                limit_px: float = None, maker_window_s: int = None) -> dict:
    """
    Open a real Hyperliquid position mirroring a paper trade.
    BLOCKED if live trading is disabled (kill switch).

    Args:
        token:       Hyperliquid coin name (e.g. 'HYPE')
        direction:   'LONG' or 'SHORT'
        entry_price: Entry price for size calculation
        leverage:    HL leverage to use (default: coin max up to 10x)
        size_mult:   Position size multiplier (e.g. 1.5 for cluster confluence)
        size_usdt_override: Optional pre-computed size (skips _get_trade_size_usdt())
        is_manual:   True for direct CEO commands — bypasses vacation pause marker
        order_type:  'Market' (default, taker) or 'Limit' (maker — ALO post-only
                     at limit_px; waits up to maker_window_s for the fill and
                     CANCELLS + returns maker_not_filled if unfilled). HL-first:
                     a maker miss writes NO DB row, so the signal can retry.
                     Fees: maker 0.015%/side vs taker 0.045%/side — on the
                     linreg-fade edge (+0.03..0.31%/trade) this is +0.06%/trade.
        limit_px:    required when order_type='Limit'
        maker_window_s: how long to wait for the ALO fill before cancelling

    Returns:
        dict with 'success', 'message', 'size', 'entry_price'
        (message 'maker_not_filled: ...' when an ALO order did not fill)
    """
    # FIX (audit2 Issue 9): consume LINREG_FADE_MAKER_WINDOW_S (was a dead
    # constant — the literal default in the signature was the only value used)
    if maker_window_s is None:
        try:
            from hermes_constants import LINREG_FADE_MAKER_WINDOW_S
            maker_window_s = LINREG_FADE_MAKER_WINDOW_S
        except ImportError:
            maker_window_s = 20
    if not is_live_trading_enabled(is_manual=is_manual):
        return {"success": False, "message": "Live trading disabled (kill switch)"}

    if is_delisted(token):
        return {"success": False, "message": f"{token} is delisted on Hyperliquid — cannot open new positions"}

    if size_usdt_override is not None:
        size_usdt = size_usdt_override
        print(f"[mirror_open] {token}: using pre-computed size_usdt=${size_usdt:.2f}")
    else:
        size_usdt = _get_trade_size_usdt()
        # Apply cluster/conviction multiplier (e.g., multiple pro traders = bigger position)
        if size_mult > 1.0:
            size_usdt *= size_mult
            print(f"[mirror_open] {token}: applied size_mult={size_mult:.2f} → ${size_usdt:.2f}")

    # FIX 2026-10-12: epsilon the gate. Size multipliers floored at HL_MIN/base
    # (see decider_run._get_min_notional_floor) compute mathematically-exact $11.00
    # but IEEE float can yield 10.999999999999998 — tripping this strict `<` and
    # reproducing the very "Balance too low" rejection the floor exists to prevent.
    # MIN_ORDER_BUFFER below is added AFTER this check, so it never protected here.
    if size_usdt < MIN_TRADE_USDT - 1e-6:
        return {"success": False, "message": f"Balance too low (${size_usdt:.2f} < ${MIN_TRADE_USDT})"}

    # Apply buffer to guarantee we clear HL's $10 min even with rounding edge cases
    # (e.g. SOPH at 4 decimals: 1111.1112 × $0.009 = $9.999990 — too close)
    size_usdt += MIN_ORDER_BUFFER

    # Always use LIVE HL price for size calculation — signal prices can be stale
    # Fall back to signal entry_price if live price fetch fails (rate limit, etc.)
    try:
        prices = get_prices_curl([token])
        live_price = prices.get(token)
    except Exception as e:
        print(f"[mirror_open] get_prices_curl failed for {token}: {e}")
        live_price = None
    if not live_price or live_price <= 0:
        # Fall back to signal entry_price — don't block the mirror trade
        if entry_price and entry_price > 0:
            print(f"[mirror_open] Using signal price ${entry_price:.4f} for {token} (live fetch failed)")
            live_price = entry_price
        else:
            return {"success": False, "message": f"Cannot fetch price for {token}"}

    # Size in coin units — round UP to szDecimals so we always meet min notional
    # Use live HL meta for szDecimals (VINE=0, most coins=4, BTC=6)
    decimals = _sz_decimals(token)
    raw_sz = size_usdt / live_price
    if decimals > 0:
        sz = float(Decimal(str(raw_sz)).quantize(
            Decimal(f"0.{'0' * decimals}"), rounding=ROUND_UP))
    else:
        sz = math.ceil(raw_sz)
    if sz <= 0:
        return {"success": False, "message": f"Size too small for {token} at ${live_price}"}

    is_buy = direction.upper() == "LONG"

    # FIX (audit2 Issue 5): HL rejects off-tick limit prices ('invalid price')
    # and the SDK does not round. Round to the tick in the maker-favorable
    # direction — LONG DOWN / SHORT UP — so the 0.1% offset can never become
    # market-crossing (post-only rejection).
    # re-GO (b) 2026-12-22: tick comes from the LIVE L2 book (_hl_book_tick),
    # not the 6-szDecimals formula — the formula is too fine for HYPE/BTC/SOL/
    # ETH and the maker-short 0/65 run (12-08..12-14) died on 'divisible by
    # tick size' AFTER formula rounding ran.
    if order_type == "Limit" and limit_px:
        try:
            import decimal as _dec_mod
            _q = _hl_book_tick(token)               # venue tick (L2 min step)
            _d = Decimal(str(limit_px))
            if is_buy:
                _d = (_d / _q).to_integral_value(rounding=_dec_mod.ROUND_DOWN) * _q
            else:
                _d = (_d / _q).to_integral_value(rounding=_dec_mod.ROUND_UP) * _q
            _rounded_px = float(_d)
            if _rounded_px != float(limit_px):
                print(f"[maker] tick-rounded {token} limit {limit_px} -> "
                      f"{_rounded_px} ({'LONG floor' if is_buy else 'SHORT ceil'} "
                      f"tick={_q})")
            limit_px = _rounded_px
        except Exception as _tr_e:
            print(f"[maker] tick-round failed for {token}: {_tr_e} — using raw limit price")

    # Set leverage BEFORE placing the order
    # Use passed leverage, or paper trade's notional ratio, capped at coin max and 10x
    if leverage is None:
        # Derive leverage from paper trade notional: $10 × 3 = $30 notional → 3x on $10
        # Default to 3x if we can't calculate better
        leverage = 3
    leverage = max(1, min(int(leverage), _coin_max_leverage(token), 10))

    def _do():
        exchange = get_exchange()
        _lev_resp = exchange.update_leverage(leverage, token, is_cross=True)
        # 2026-12-11 accuracy fix: the response body was never checked — an
        # API-level rejection is SILENT (HTTP-200 {"status":"err"}) and the
        # position then opens at the venue's default (the 12-10 card: 40x vs
        # the recorded 10). Loud here; the readback below records the FACT.
        if isinstance(_lev_resp, dict) and \
                str(_lev_resp.get('status', '')).lower() not in ('ok', ''):
            print(f"[mirror_open] ⚠️ updateLeverage REJECTED {token}: "
                  f"{_lev_resp} — the position may open at the venue's "
                  f"default leverage")
        return place_order(
            name=token,
            side="BUY" if is_buy else "SELL",
            sz=sz,
            price=(float(limit_px) if order_type == 'Limit' and limit_px else None),
            order_type=order_type,
            tif=('Alo' if order_type == 'Limit' else 'Gtc'),
        )

    try:
        result = _exchange_retry(_do)
        if result.get("success"):
            entry_info = None
            if order_type == "Limit":
                # ── MAKER PATH: fill-or-cancel ─────────────────────────────
                # No DB row exists yet (HL-first) — an unfilled order MUST be
                # cancelled or it could fill later as a ghost position.
                order_time_ms = int(time.time() * 1000)
                waited = 0
                _cancel_ok = False
                # SIGTERM guard: run_pipeline's decider step kills the group
                # with SIGTERM before SIGKILL — cancel the resting order first.
                # (subprocess timeout itself SIGKILLs — decider raises the
                # brain timeout for maker trades to stay clear of that path.)
                import signal as _sig
                def _maker_sigterm(signum, frame):
                    try:
                        _cancel_unfilled_limit(token, result)
                        print(f"[maker] SIGTERM during maker wait — ALO {token} cancelled")
                    finally:
                        raise SystemExit(143)
                _prev_handler = _sig.signal(_sig.SIGTERM, _maker_sigterm)
                try:
                    try:
                        while waited < max(4, maker_window_s):
                            time.sleep(min(4, max(1, maker_window_s - waited)))
                            waited += 4
                            fi = mirror_get_entry_fill(
                                token, order_time_ms - 2000,
                                window_ms=(waited + 5) * 1000)
                            if fi.get("success"):
                                entry_info = fi
                                break
                    finally:
                        # FIX (audit2 Issue 6.1/6.2): ALWAYS attempt cancel
                        # while unfilled — including exception paths — and
                        # keep the result so a failed cancel is reported
                        # instead of swallowed.
                        if entry_info is None:
                            _cancel_ok = _cancel_unfilled_limit(token, result)
                finally:
                    _sig.signal(_sig.SIGTERM, _prev_handler)
                if entry_info is None:
                    # FIX (audit2 Issue 6.3): fill/cancel race — a fill may
                    # land at the cancel moment; re-check before claiming
                    # "no position opened".
                    fi2 = mirror_get_entry_fill(
                        token, order_time_ms - 2000,
                        window_ms=(waited + 15) * 1000)
                    if fi2.get("success"):
                        entry_info = fi2
                    elif not _cancel_ok:
                        return {"success": False,
                                "message": "maker_cancel_failed: ALO unfilled and "
                                           "cancel failed — order may still rest "
                                           "(NO DB row written)"}
                    else:
                        return {"success": False,
                                "message": f"maker_not_filled: no ALO fill in {waited}s "
                                           f"(order cancelled, no position opened)"}
                print(f"[maker] ALO FILLED {token} after ~{waited}s @ "
                      f"${entry_info.get('entry_price', 0)}")
                # FIX (audit2 Issue 6.4): partial fill — cancel the remainder
                try:
                    _tsz = float(entry_info.get("total_sz") or 0)
                    if 0 < _tsz < float(sz) * 0.99:
                        if _cancel_unfilled_limit(token, result):
                            print(f"[maker] partial fill {_tsz}/{sz} — remainder cancelled")
                        else:
                            print(f"[maker] WARNING partial fill {_tsz}/{sz} — "
                                  f"remainder cancel FAILED for {token}")
                except Exception as _pf_e:
                    print(f"[maker] partial-fill handling error {token}: {_pf_e}")
            else:
                # ── Ground truth: poll HL fill history for actual entry price ──
                order_time_ms = int(time.time() * 1000)
                entry_info = mirror_get_entry_fill(token, order_time_ms - 2000, window_ms=10000)

            # ── shared success return for Market AND Limit-filled ──────────
            # FIX (audit2 Issue 1, CRITICAL): the filled-Limit path used to
            # fall off the end of the function -> returned None -> brain
            # crashed on result.get with a REAL position open and no DB row.
            if entry_info is not None and entry_info.get("success"):
                fill_price = entry_info["entry_price"]
                if order_type != "Limit":
                    print(f"[HYPE Mirror] OPEN {direction} {sz} {token} @ signal=${live_price:.6f} "
                          f"→ HL_fill=${fill_price:.6f} ({entry_info.get('fill_count',1)} fills)")
            else:
                # Market only (a filled Limit always has entry_info above):
                # fall back to slippage estimate
                slippage = 0.005
                fill_price = live_price * (1 + slippage) if is_buy else live_price * (1 - slippage)
                decimals = _sz_decimals(token)
                fill_price = round(fill_price, decimals)
                print(f"[HYPE Mirror] OPEN {direction} {sz} {token} @ ${live_price:.6f} "
                      f"(no HL fill data, estimated ${fill_price:.6f})")

            # CONFIRMED leverage (2026-12-11 accuracy fix): the record used
            # to log the REQUESTED value; read the position back so brain
            # records the FACT (the venue can silently use its own — the
            # 12-10 share card: 40x vs the recorded 10).
            # bug_hunter 2026-12-11: the first version asked get_open_hype_positions()
            # for a {'positions': [...]} LIST with leverage dicts — that fn returns a
            # dict KEYED BY COIN with a bare float 'leverage' (brain.py:907 documents
            # the shape), so _pos.get('positions') was always None and conf_lev was
            # ALWAYS None: the readback + MISMATCH warn never fired. Use the _curl
            # variant (coin-keyed AND carries 'leverage'), look the coin up directly.
            conf_lev = None
            try:
                _pos = get_open_hype_positions_curl() or {}
                _lv = (_pos.get(str(token).upper()) or {}).get('leverage')
                conf_lev = int(_lv) if _lv else None
            except Exception as _rb_e:
                print(f"[mirror_open] leverage readback failed {token}: "
                      f"{_rb_e}")
            if conf_lev and int(conf_lev) != int(leverage or 0):
                print(f"[mirror_open] ⚠️ LEVERAGE MISMATCH {token}: requested "
                      f"{leverage}x, venue {conf_lev}x — recording {conf_lev}")
            return {"success": True, "message": f"Opened {direction} {sz} {token}",
                    "leverage_confirmed": conf_lev,
                    "size": sz,
                    "total_sz": entry_info.get("total_sz"),   # actual coin units from HL fills
                    "entry_price": fill_price,                 # actual HL fill price for PnL
                    "hl_entry_price": fill_price,              # alias
                    "notional_usdt": entry_info.get("total_sz", sz) * fill_price,  # actual HL fill notional
                    "mid_price": live_price,
                    "slippage_pct": abs(fill_price - live_price) / live_price if live_price else 0,
                    "side": "BUY" if is_buy else "SELL",
                    "hl_realized_pnl": entry_info.get("realized_pnl", 0),
                    "usdt": size_usdt}
        else:
            # Handle case where result is a string (raw API error) instead of a dict
            err_msg = result.get('error') if isinstance(result, dict) else str(result)
            print(f"[HYPE Mirror] FAILED open {direction} {token}: {err_msg}")
            if order_type == "Limit":
                # every Limit-attempt failure is a benign maker miss (ALO
                # would-cross rejection, rate limit, ...) — prefix so the
                # decider can release the claim for a bounded retry instead
                # of marking the signal terminally FAILED
                return {"success": False,
                        "message": f"maker_rejected: {err_msg or 'limit order failed'}"}
            return {"success": False, "message": err_msg or "Unknown error"}
    except Exception as e:
        print(f"[HYPE Mirror] FAILED open {direction} {token}: {e}")
        return {"success": False, "message": str(e)}


def mirror_open_batch(token_infos: list, prices: dict = None) -> dict:
    """
    Open multiple HL positions in a batch — ONE /exchange API call for all orders.

    Args:
        token_infos: list of dicts, each {
            'token': str,       # HL coin name e.g. 'HYPE'
            'direction': str,   # 'LONG' or 'SHORT'
            'entry_price': float,  # for size calc (can be stale if prices dict provided)
            'leverage': int,    # HL leverage (default 3)
        }
        prices: optional {token: price} dict. If provided, skips per-token price fetch.
                If None, fetches all tokens' prices in ONE /info call.

    Returns: {
        'success': bool,
        'results': [{'token', 'success', 'entry_price', 'size', 'error'}],
        'placed': int,
        'errors': [str],
    }
    """
    if not token_infos:
        return {"success": True, "results": [], "placed": 0, "errors": []}

    if not is_live_trading_enabled():
        return {"success": False, "results": [], "errors": ["live trading disabled"]}

    # ── 1. Fetch ALL prices in ONE /info call ─────────────────────────────────
    if prices is None:
        token_names = [t["token"] for t in token_infos]
        try:
            prices = get_prices_curl(token_names)
        except Exception as e:
            return {"success": False, "results": [], "errors": [f"price fetch failed: {e}"]}

    # ── 2. Build order requests and handle leverage per token ─────────────────
    size_usdt = _get_trade_size_usdt() + MIN_ORDER_BUFFER
    order_reqs = []
    leverage_calls = []  # (token, leverage) pairs for cross-margin setup
    valid_infos = []    # token_infos entries that produced a valid order_reqs entry

    for info in token_infos:
        token = info["token"].upper()
        direction = info["direction"].upper()
        leverage = max(1, min(int(info.get("leverage", 3)), _coin_max_leverage(token), 10))
        is_buy = direction == "LONG"

        # Price: use provided price dict, or live fetch, or entry_price fallback
        live_price = prices.get(token)
        if not live_price or live_price <= 0:
            live_price = info.get("entry_price", 0)
        if not live_price or live_price <= 0:
            continue  # skip — no price

        # Size in coin units (same logic as mirror_open)
        decimals = _sz_decimals(token)
        raw_sz = size_usdt / live_price
        if decimals > 0:
            sz = float(Decimal(str(raw_sz)).quantize(
                Decimal(f"0.{'0' * decimals}"), rounding=ROUND_UP))
        else:
            sz = math.ceil(raw_sz)
        if sz <= 0:
            continue

        leverage_calls.append((token, leverage))
        order_reqs.append(build_order(
            token,
            "BUY" if is_buy else "SELL",
            sz,
            0,  # market order px=0
            "Market",   # plain Market order — NOT a trigger (which fires as TP/SL)
            reduce_only=False,
        ))
        valid_infos.append((info, token, is_buy, sz))

    if not order_reqs:
        return {"success": False, "results": [], "errors": ["no valid orders to place"]}

    # ── 3. Set leverage for each token (cross-margin), then place all orders ───
    results = []
    errors = []

    def _do():
        _exchange_rate_limit()   # HL requires 10s gap between /exchange calls
        exchange = get_exchange()
        # Set leverage for each token (cross-margin = is_cross=True)
        for token, lev in leverage_calls:
            exchange.update_leverage(lev, token, is_cross=True)
        # Place ALL orders in ONE /exchange call
        return exchange.bulk_orders(order_reqs, grouping="na")

    try:
        result = _exchange_retry(_do)
        order_time_ms = int(time.time() * 1000)

        if not isinstance(result, dict):
            return {"success": False, "results": [], "errors": [f"non-dict response: {result}"]}

        if result.get("status") == "err":
            err_msg = result.get("response", "Unknown error")
            return {"success": False, "results": [], "errors": [str(err_msg)]}

        # Parse per-order results from the batch response
        statuses = (
            result.get("response", {})
            .get("data", {})
            .get("statuses", [])
        )

        for i, (info, token, is_buy, sz) in enumerate(valid_infos):
            if i < len(statuses):
                s = statuses[i]
                if "error" in s:
                    results.append({"token": token, "success": False, "error": s["error"]})
                    errors.append(f"{token}: {s['error']}")
                else:
                    # Success — get entry fill price
                    entry_info = mirror_get_entry_fill(
                        token, order_time_ms - 2000, window_ms=15000)
                    if entry_info.get("success"):
                        fill_price = entry_info["entry_price"]
                    else:
                        fill_price = prices.get(token, info.get("entry_price", 0))
                    results.append({
                        "token": token,
                        "success": True,
                        "entry_price": fill_price,
                        "hl_entry_price": fill_price,
                        "size": sz,
                        "total_sz": entry_info.get("total_sz"),
                        "notional_usdt": entry_info.get("total_sz", sz) * fill_price,
                        "side": "BUY" if is_buy else "SELL",
                    })
            else:
                results.append({"token": token, "success": False, "error": "no response for order"})
                errors.append(f"{token}: no response")

        placed = sum(1 for r in results if r["success"])
        return {"success": placed > 0, "results": results, "placed": placed, "errors": errors}

    except Exception as e:
        return {"success": False, "results": [], "errors": [str(e)]}


def mirror_close(token: str, direction: str, exit_price: float = None,
                 exclude_signal: str = None) -> dict:
    """
    Close a real Hyperliquid position mirroring a paper close.
    BLOCKED if live trading constant is disabled.
    RAISES RuntimeError on failure (fails loudly, never silently).

    FIX (2026-10-17, bug_hunter HIGH): pause marker no longer gates closes.
    During a vacation pause with real HL positions open, gating closes caused
    DB/HL divergence (DB close commits, HL position stays open, guardian can't
    reconcile because its closes are also gated). A pause should gate opens
    only; protective exits must always mirror to HL.
    """
    _exclude_signal = exclude_signal
    if not LIVE_TRADING_ENABLED:
        raise RuntimeError(f"mirror_close({token}): live trading constant disabled")

    result = close_position(token, direction=direction,
                            exclude_signal=_exclude_signal)

    if isinstance(result, dict) and result.get("deferred"):
        return result   # the sibling gate deferred it — not a failure

    if result.get("success"):
        # BUG-17 fix: poll HL fills up to 3 times with 2s delay (was single query).
        # BUG-22 fix: warn when no fills found instead of silently returning None.
        close_start_ms = int(time.time() * 1000) - 300000  # look back 5min
        exit_info = {"success": False}
        for attempt in range(3):
            time.sleep(2)
            exit_info = mirror_get_exit_fill(token, close_start_ms)
            if exit_info.get("success"):
                break
            print(f"[HYPE Mirror] Fill poll {attempt+1}/3 for {token} — no close fills yet")

        if not exit_info.get("success"):
            print(f"[HYPE Mirror] WARN: no HL close fills found for {token} after 3 polls", file=sys.stderr)

        print(f"[HYPE Mirror] CLOSED {direction} {token} "
              f"(HL exit ${exit_info.get('exit_price', 0):.6f} pnl={exit_info.get('realized_pnl', 0):+.4f})")
        return {"success": True, "message": f"Closed {direction} {token}",
                "hl_exit_price": exit_info.get("exit_price"),
                "hl_realized_pnl": exit_info.get("realized_pnl")}
    else:
        err = result.get("error", "Unknown error")
        raise RuntimeError(f"mirror_close({token}): HL API failed — {err}")


# ─── Token Symbol Mapping ─────────────────────────────────────────────────────
TOKEN_MAP = {
    "HYPE": "HYPE", "BTC": "BTC", "ETH": "ETH", "SOL": "SOL",
}


def hype_coin(paper_token: str) -> str:
    """Convert paper token name to Hyperliquid coin name."""
    return TOKEN_MAP.get(paper_token.upper(), paper_token.upper())


# ─── Order builders ─────────────────────────────────────────────────────────────

def build_order(coin: str, side: str, sz: float, limit_px: float,
                order_type: str = "Limit", tif: str = "Gtc",
                reduce_only: bool = False) -> dict:
    """
    Build a single OrderRequest dict for bulk / individual use.
    Mirrors the signature of place_order() but returns a TypedDict dict.

    Args:
        coin:       HL coin name (e.g. 'HYPE')
        side:       'BUY' or 'SELL'
        sz:         size in coin units
        limit_px:   limit price (0 for market)
        order_type: 'Limit' or 'Market'
        tif:        'Gtc', 'Alo', or 'Ioc'
        reduce_only: True for TP/SL close-only orders
    """
    from hyperliquid.utils.signing import OrderRequest
    if isinstance(order_type, dict):
        # Already a trigger/Limit dict — use it directly
        otype = order_type
    elif order_type == "Market":
        # Market = aggressive Limit IoC (same as SDK's market_open internals)
        otype = {"limit": {"tif": "Ioc"}}
    else:
        otype = {"limit": {"tif": tif}}
    is_buy = side.upper() == "BUY"
    order: dict = {
        "coin": coin.upper(),
        "is_buy": is_buy,
        "sz": float(sz),
        "limit_px": float(limit_px),
        "order_type": otype,
        "reduce_only": reduce_only,
    }
    return order


def place_bulk_orders(orders: list, grouping: str = "na") -> dict:
    """
    Place multiple orders in a single POST /api/v1/batchOrders call.

    Args:
        orders:   list of OrderRequest dicts (from build_order, or raw dicts)
        grouping: 'na' | 'normalTpsl' | 'positionTpsl'  (default 'na')

    Returns:
        {"success": bool, "result": raw_response_or_error}
    """
    _exchange_rate_limit()
    exchange = get_exchange()

    def _do():
        return exchange.bulk_orders(orders, grouping=grouping)

    try:
        result = _exchange_retry(_do)
        if not isinstance(result, dict):
            return {"success": False, "error": f"Non-dict response from exchange: {result}"}
        if result.get("status") == "err":
            err_msg = result.get("response", "Unknown HL error")
            return {"success": False, "error": err_msg, "result": result}
        statuses = (
            result.get("response", {})
            .get("data", {})
            .get("statuses", [])
        )
        errors = [s["error"] for s in statuses if "error" in s]
        if errors:
            return {"success": False, "errors": errors, "result": result}
        return {"success": True, "result": result}
    except Exception as e:
        return {"success": False, "error": str(e)}


def cancel_bulk_orders(requests: list) -> dict:
    """
    Cancel multiple orders in a single POST /api/v1/batchCancels call.

    Args:
        requests: list of CancelRequest dicts, each {"coin": str, "oid": int}
                  OR CancelByCloidRequest dicts {"coin": str, "cloid": Cloid}

    Returns:
        {"success": bool, "result": raw_response_or_error}
    """
    _exchange_rate_limit()
    exchange = get_exchange()

    def _do():
        # Dispatch to the right bulk cancel variant based on key presence
        if requests and "cloid" in requests[0]:
            return exchange.bulk_cancel_by_cloid(requests)
        return exchange.bulk_cancel(requests)

    try:
        result = _exchange_retry(_do)
        if not isinstance(result, dict):
            return {"success": False, "error": f"Non-dict response from exchange: {result}"}
        if result.get("status") == "err":
            err_msg = result.get("response", "Unknown HL error")
            return {"success": False, "error": err_msg, "result": result}
        statuses = (
            result.get("response", {})
            .get("data", {})
            .get("statuses", [])
        )
        errors = [s["error"] for s in statuses if "error" in s]
        if errors:
            return {"success": False, "errors": errors, "result": result}
        return {"success": True, "result": result}
    except Exception as e:
        return {"success": False, "error": str(e)}


# ─── TP / SL Order Placement ───────────────────────────────────────────────────

# HL tick sizes (minimum price increment for TP/SL orders)
    # HL tick sizes (minimum price increment for TP/SL orders)
    # COIN META IS NOW DYNAMIC — see _hl_tick_decimals() above.
    # The old static _HL_TICK_DECIMALS table has been removed.
    # Coin metadata (szDecimals) is fetched from HL /info endpoint and cached
    # locally in /root/.hermes/data/hl_coin_meta.json for 24 hours.


# ─── Coin Meta Cache (szDecimals per coin, refreshed daily) ─────────────────
# szDecimals defines the HL tick size: tick = 10^-szDecimals
# e.g. szDecimals=3 → tick=0.001, szDecimals=0 → tick=1.0
# This replaces the old hardcoded _HL_TICK_DECIMALS table.
# Cache is seeded from HL /info endpoint, refreshed when stale (>24h).
_COIN_META_FILE = '/root/.hermes/data/hl_coin_meta.json'
_COIN_META_TTL = 86400  # 24 hours

def _load_coin_meta() -> dict:
    """Load cached HL coin metadata from local file. Returns {coin: {szDecimals, tick}}."""
    try:
        if os.path.exists(_COIN_META_FILE):
            with open(_COIN_META_FILE) as f:
                data = json.load(f)
            return data.get('coins', {})
    except Exception:
        pass
    return {}

def _save_coin_meta(coins: dict) -> None:
    """Save coin metadata to local cache file."""
    try:
        os.makedirs(os.path.dirname(_COIN_META_FILE), exist_ok=True)
        with open(_COIN_META_FILE, 'w') as f:
            json.dump({'updated_at': time.time(), 'coins': coins}, f, indent=2)
    except Exception:
        pass

def _fetch_and_cache_coin_meta() -> dict:
    """Fetch full HL coin meta, cache locally, return coins dict."""
    meta = _get_meta()
    coins = {}
    for coin in meta.get('universe', []):
        name = coin.get('name', '')
        sz = int(coin.get('szDecimals', 4))
        coins[name] = {
            'szDecimals': sz,
            'tick': 10 ** (-sz) if sz >= 0 else 1.0
        }
    _save_coin_meta(coins)
    return coins

def _get_coin_meta_cached() -> dict:
    """Get coin metadata, refreshing from HL if cache is stale (>24h)."""
    now = time.time()
    cached = _load_coin_meta()
    if cached:
        # Check if cache is fresh
        try:
            with open(_COIN_META_FILE) as f:
                data = json.load(f)
            age = now - data.get('updated_at', 0)
            if age < _COIN_META_TTL:
                return cached
        except Exception:
            pass
    # Cache miss or stale — fetch fresh from HL
    return _fetch_and_cache_coin_meta()

def _hl_tick_decimals(token: str) -> int:
    """Return tick decimals (= szDecimals) for a coin. Live from HL meta."""
    meta = _get_coin_meta_cached()
    token_upper = token.upper()
    if token_upper in meta:
        return meta[token_upper]['szDecimals']
    # Fallback: fetch live from HL meta (shouldn't happen if cache is warm)
    for coin in _get_meta().get('universe', []):
        if coin.get('name', '').upper() == token_upper:
            return int(coin.get('szDecimals', 4))
    return 4  # safe fallback


def _hl_price_decimals(token: str) -> int:
    """Return the correct decimal precision for HL perpetual PRICE (not size).

    For perpetuals: price_tick = 10^-(6 - szDecimals)
    szDecimals=0 → price has 6 decimal places (tick=0.000001)
    szDecimals=1 → price has 5 decimal places (tick=0.00001)
    szDecimals=3 → price has 3 decimal places (tick=0.001)
    szDecimals=6 → price has 0 decimal places (tick=1, integer)

    Use this for rounding prices in place_tp, place_sl, replace_tp, replace_sl.
    Use _hl_tick_decimals (szDecimals) only for rounding SIZE.
    """
    sd = _hl_tick_decimals(token)
    return max(0, 6 - sd)


# coin -> (tick_str, fetched_at) — L2-derived venue tick cache
_BOOK_TICK_CACHE = {}


def _hl_book_tick(token: str, max_age_s: int = 600):
    """Actual venue tick for LIMIT prices: smallest step on the live L2 book.

    re-GO (b) 2026-12-22 (CEO re-GO conditions after the 12-14 maker revert).
    The documented 6-szDecimals formula (_hl_price_decimals) is TOO FINE for
    many assets — live L2 measured 2026-12-22: HYPE formula 0.0001 vs venue
    0.001, BTC 0.1 vs 1, SOL 0.0001 vs 0.001, ETH 0.01 vs 0.1. The maker-short
    0/65 run (12-08..12-14) died on 'Price must be divisible by tick size'
    AFTER formula rounding ran (paired log: tick-rounded HYPE 60.11154075 ->
    60.1116 -> venue reject asset=159). Book levels are always on-tick, so the
    observed min step is a multiple of the real tick — rounding to it is always
    venue-valid (coarser rounding never crosses: LONG floors / SHORT ceils).
    Returns Decimal. Falls back to the formula when the book is unavailable.
    """
    tok = (token or '').upper()
    hit = _BOOK_TICK_CACHE.get(tok)
    if hit and time.time() - hit[1] < max_age_s:
        return Decimal(hit[0])
    tick = None
    try:
        book = _hl_info({"type": "l2Book", "coin": tok})
        pxs = set()
        for side in (book or {}).get('levels', []):
            for lvl in side:
                try:
                    pxs.add(Decimal(str(lvl.get('px'))))
                except Exception:
                    pass
        if len(pxs) >= 2:
            ordered = sorted(pxs)
            steps = [b - a for a, b in zip(ordered, ordered[1:]) if b > a]
            if steps:
                tick = min(steps)
    except Exception:
        tick = None
    if tick is None or tick <= 0:
        tick = Decimal(1).scaleb(-_hl_price_decimals(tok))
    _BOOK_TICK_CACHE[tok] = (str(tick), time.time())
    return tick


def _hl_tick_round(px: float, decimals: int) -> float:
    """Round price to HL tick size. Returns a CLEAN FLOAT.

    Key insight: HL's API requires prices EXACTLY on tick boundaries. The old
    approach of float(Decimal(str(round(...))).normalize()) introduced tiny IEEE
    754 errors (e.g. 1.437442 → 1.4374420000000001) which HL rejects as 'invalid
    price'.

    Fix: quantize with Decimal ROUND_HALF_UP then convert to float. This is exact
    for most decimal prices because ROUND_HALF_UP produces a value whose binary
    representation is exact for the given precision.

    For coins with very precise requirements (CAKE ~$1.4, TRB ~$14), test before using.
    """
    import decimal
    quantize_str = "0." + "0" * decimals if decimals > 0 else "1"
    d = decimal.Decimal(str(round(px, decimals)))
    rounded = d.quantize(decimal.Decimal(quantize_str), rounding=decimal.ROUND_HALF_UP)
    return float(rounded)  # Decimal → float is exact for these small decimal values


def place_tp(coin: str, direction: str, tp_price: float, size: float) -> dict:
    """Place a take-profit order on Hyperliquid. Sells if LONG, buys if SHORT.
    Uses market trigger (isMarket=True) so it executes immediately when triggered.

    Key rules learned from HL API:
    - TP must be on correct side of current price (above for LONG, below for SHORT)
    - Price must be rounded to HL tick size (coin-specific)
    - Pass limit_px = triggerPx (works for both LONG and SHORT)
    - BTC needs integer prices, ETH needs 1-decimal, SOL/STX need 2-decimal, etc."""
    exchange = get_exchange()
    is_buy = direction.upper() == "SHORT"

    # Use _hl_price_decimals (6 - szDecimals) for price rounding, NOT szDecimals directly
    price_decimals = _hl_price_decimals(coin)
    tp_rounded = _hl_tick_round(tp_price, price_decimals)

    order_type = signing.TriggerOrderType(trigger={
        "triggerPx": tp_rounded,
        "isMarket": True,
        "tpsl": "tp",
    })
    # Retry with backoff on rate-limit errors (429)
    import time
    last_error = None
    for attempt in range(3):
        try:
            result = exchange.order(coin, is_buy, float(size), tp_rounded, order_type, reduce_only=True)
            # Guard: HL sometimes returns a String error instead of dict
            if not isinstance(result, dict):
                last_error = str(result)
                if attempt < 2 and '429' in str(result):
                    time.sleep(2 ** attempt)
                    continue
                return {"success": False, "error": last_error, "coin": coin, "type": "TP"}
            # Guard: top-level error status (e.g. rate limit exceeded)
            if result.get("status") == "err":
                err_msg = result.get("response", "Unknown HL error")
                last_error = err_msg
                if attempt < 2 and '429' in str(err_msg):
                    time.sleep(2 ** attempt)
                    continue
                return {"success": False, "error": err_msg, "coin": coin, "type": "TP",
                        "hint": "Check: price on correct side of current? price rounded to tick size?"}
            statuses = result.get("response", {}).get("data", {}).get("statuses", [])
            for s in statuses:
                if "error" in s:
                    err = s["error"]
                    last_error = err
                    # Retry on rate limit
                    if attempt < 2 and ('429' in str(err) or 'rate limit' in str(err).lower()):
                        time.sleep(2 ** attempt)
                        continue
                    return {"success": False, "error": err, "coin": coin, "type": "TP",
                            "hint": "Check: price on correct side of current? price rounded to tick size?"}
                if "ok" in s:
                    oid = s["ok"].get("oid") if isinstance(s["ok"], dict) else None
                    return {"success": True, "coin": coin, "type": "TP", "price": tp_rounded, "size": size, "order_id": oid}
            return {"success": True, "coin": coin, "type": "TP", "price": tp_rounded, "size": size}
        except Exception as e:
            last_error = str(e)
            if attempt < 2 and ('429' in str(e) or 'rate limit' in str(e).lower()):
                time.sleep(2 ** attempt)
                continue
            return {"success": False, "error": str(e), "coin": coin, "type": "TP"}

    return {"success": False, "error": last_error, "coin": coin, "type": "TP"}


def place_sl(coin: str, direction: str, sl_price: float, size: float) -> dict:
    """Place a stop-loss order on Hyperliquid. Sells if LONG → triggers below entry,
    buys if SHORT → triggers above current price."""
    exchange = get_exchange()
    is_buy = direction.upper() == "SHORT"

    # Use _hl_price_decimals (6 - szDecimals) for price rounding, NOT szDecimals directly
    price_decimals = _hl_price_decimals(coin)
    sl_rounded = _hl_tick_round(sl_price, price_decimals)

    order_type = signing.TriggerOrderType(trigger={
        "triggerPx": sl_rounded,
        "isMarket": True,
        "tpsl": "sl",
    })
    try:
        result = exchange.order(coin, is_buy, float(size), sl_rounded, order_type, reduce_only=True)
        # Guard: HL sometimes returns a String error instead of dict
        if not isinstance(result, dict):
            return {"success": False, "error": f"Non-dict response from exchange: {result}", "coin": coin, "type": "SL"}
        # Guard: top-level error status (e.g. rate limit exceeded)
        if result.get("status") == "err":
            err_msg = result.get("response", "Unknown HL error")
            return {"success": False, "error": err_msg, "coin": coin, "type": "SL",
                    "hint": "Check: price on correct side of current? price rounded to tick size?"}
        statuses = result.get("response", {}).get("data", {}).get("statuses", [])
        for s in statuses:
            if "error" in s:
                return {"success": False, "error": s["error"], "coin": coin, "type": "SL",
                        "hint": "Check: price on correct side of current? price rounded to tick size?"}
            if "ok" in s:
                oid = s["ok"].get("oid") if isinstance(s["ok"], dict) else None
                return {"success": True, "coin": coin, "type": "SL", "price": sl_rounded, "size": size, "order_id": oid}
        return {"success": True, "coin": coin, "type": "SL", "price": sl_rounded, "size": size}
    except Exception as e:
        return {"success": False, "error": str(e), "coin": coin, "type": "SL"}


def place_tp_sl_batch(coin: str, direction: str, sl_price: float, tp_price: float, size: float) -> dict:
    """
    Place TP + SL for a coin in a SINGLE atomic API call using normalTpsl grouping.
    This replaces existing TP/SL and places new ones atomically — no race window.

    Args:
        coin: token symbol
        direction: 'LONG' or 'SHORT'
        sl_price: stop loss price (will be rounded to tick size)
        tp_price: take profit price (will be rounded to tick size)
        size: order size in coin units

    Returns: {"success": bool, "errors": [...]}
    """
    _exchange_rate_limit()
    exchange = get_exchange()

    coin_upper = coin.upper()
    is_buy_sl = direction.upper() == "SHORT"  # SL triggers on opposite side
    is_buy_tp = direction.upper() == "SHORT"  # TP triggers on opposite side

    price_decimals = _hl_price_decimals(coin_upper)
    sl_px = _hl_tick_round(sl_price, price_decimals)
    tp_px = _hl_tick_round(tp_price, price_decimals)

    sz = float(size)

    # Build SL order using SDK's OrderRequest structure
    sl_trigger = signing.TriggerOrderType(trigger={
        "triggerPx": sl_px,
        "isMarket": True,
        "tpsl": "sl",
    })
    sl_order = signing.OrderRequest(
        coin=coin_upper,
        is_buy=is_buy_sl,
        sz=sz,
        limit_px=sl_px,
        order_type=sl_trigger,
        reduce_only=True,
    )

    # Build TP order using SDK's OrderRequest structure
    tp_trigger = signing.TriggerOrderType(trigger={
        "triggerPx": tp_px,
        "isMarket": True,
        "tpsl": "tp",
    })
    tp_order = signing.OrderRequest(
        coin=coin_upper,
        is_buy=is_buy_tp,
        sz=sz,
        limit_px=tp_px,
        order_type=tp_trigger,
        reduce_only=True,
    )

    return place_bulk_orders([sl_order, tp_order], grouping="normalTpsl")


# ── Cached open_orders to avoid N+1 HL API calls per cycle ──────────────────
# HL rate-limits /info endpoints aggressively. Step10 calls _find_open_trigger_order
# for each token (9 tokens × 2 = 18 calls/cycle), each doing open_orders + N query_by_oid.
# Cache open_orders for 55s so all token lookups share ONE API call.
_OPEN_ORDERS_CACHE: dict = {"orders": [], "expires_at": 0.0}
_CACHE_TTL_SEC = 55.0


def _get_cached_open_orders() -> list:
    """Return cached open orders list, fetching from HL only if cache expired."""
    import time
    now = time.monotonic()
    if now < _OPEN_ORDERS_CACHE["expires_at"]:
        return _OPEN_ORDERS_CACHE["orders"]
    exchange = get_exchange()
    try:
        resp = exchange.info.open_orders(MAIN_ACCOUNT_ADDRESS)
        orders = resp if isinstance(resp, list) else resp.get("orders", [])
        _OPEN_ORDERS_CACHE["orders"] = orders
        _OPEN_ORDERS_CACHE["expires_at"] = now + _CACHE_TTL_SEC
        return orders
    except Exception:
        # On failure, return cached if available, else empty
        return _OPEN_ORDERS_CACHE.get("orders", [])


def _find_open_trigger_order(coin: str, tpsl_type: str) -> tuple:
    """
    Find an open TP or SL order for a given coin.

    Args:
        coin:      HL coin name (e.g. 'HYPE')
        tpsl_type: "tp" or "sl"

    Returns:
        (oid: int, cloid: Cloid, sz: float, trigger_px: float) or (None, None, None, None) if not found.
    """
    global _exchange
    _exchange = get_exchange()
    # Use cached open_orders (1 API call per 55s for ALL token checks)
    orders = _get_cached_open_orders()

    coin_upper = coin.upper()
    tpsl_type_lower = tpsl_type.lower()

    # Determine which orderType string to match based on tpsl_type
    if tpsl_type_lower == "tp":
        # Take Profit: orderType = "Take Profit Market" or triggerCondition contains "below"
        tp_order_types = {"take profit market", "tp"}
    else:
        # Stop Loss: orderType = "Stop Market" or triggerCondition contains "above"
        tp_order_types = {"stop market", "sl"}

    for o in orders:
        if o.get("coin", "").upper() != coin_upper:
            continue

        # Use query_order_by_oid for full order details (open_orders doesn't return isTrigger/orderType)
        oid = o.get("oid")
        if oid is None:
            continue

        # Retry on rate-limit / transient errors (max 3 attempts with backoff)
        full_order = None
        for attempt in range(3):
            try:
                full_order = _exchange.info.query_order_by_oid(MAIN_ACCOUNT_ADDRESS, oid)
                break
            except Exception as e:
                if attempt < 2:
                    import time
                    time.sleep(2 ** attempt)  # exponential backoff: 1s, 2s
                    continue
                else:
                    # Log but don't crash — skip this order, don't silently lose it
                    import logging
                    logging.getLogger("hyperliquid").warning(
                        f"query_order_by_oid({coin}, oid={oid}) failed after 3 attempts: {e}"
                    )
                    break

        if full_order is None:
            continue

        order_data = full_order.get("order", {})
        order_info = order_data.get("order", {}) if isinstance(order_data, dict) else {}

        is_trigger = order_info.get("isTrigger", False)
        if not is_trigger:
            continue

        order_type_str = order_info.get("orderType", "").lower()
        trigger_condition = order_info.get("triggerCondition", "").lower()

        # Match by orderType string
        if order_type_str in tp_order_types:
            return (
                oid,
                order_info.get("cloid"),
                float(order_info.get("sz", 0)),
                float(order_info.get("triggerPx", 0)),
            )

        # Fallback: match by triggerCondition keywords
        if tpsl_type_lower == "tp" and "below" in trigger_condition:
            return (
                oid,
                order_info.get("cloid"),
                float(order_info.get("sz", 0)),
                float(order_info.get("triggerPx", 0)),
            )
        if tpsl_type_lower == "sl" and "above" in trigger_condition:
            return (
                oid,
                order_info.get("cloid"),
                float(order_info.get("sz", 0)),
                float(order_info.get("triggerPx", 0)),
            )

    return None, None, None, None


def cancel_tp(coin: str, direction: str = None) -> dict:
    """
    Cancel the open take-profit order for a given coin.
    Returns {"success": True} on success, {"success": False, "error": ...} on failure.
    """
    _exchange_rate_limit()
    exchange = get_exchange()
    oid, cloid, _, _ = _find_open_trigger_order(coin, "tp")
    if oid is None:
        return {"success": False, "error": f"No open TP found for {coin}"}

    try:
        if cloid:
            result = exchange.cancel_by_cloid(coin, cloid)
        else:
            result = exchange.cancel(coin, oid)
        statuses = result.get("response", {}).get("data", {}).get("statuses", [])
        for s in statuses:
            if "error" in s:
                return {"success": False, "error": s["error"]}
        return {"success": True, "coin": coin, "type": "TP", "oid": oid}
    except Exception as e:
        return {"success": False, "error": str(e), "coin": coin, "type": "TP"}


def cancel_sl(coin: str, direction: str = None) -> dict:
    """
    Cancel the open stop-loss order for a given coin.
    Returns {"success": True} on success, {"success": False, "error": ...} on failure.
    """
    # cancel_sl: add type guard for string error responses
    _exchange_rate_limit()
    exchange = get_exchange()
    oid, cloid, _, _ = _find_open_trigger_order(coin, "sl")
    if oid is None:
        return {"success": False, "error": f"No open SL found for {coin}"}

    import time
    last_error = None
    for attempt in range(3):
        try:
            if cloid:
                result = exchange.cancel_by_cloid(coin, cloid)
            else:
                result = exchange.cancel(coin, oid)
            if not isinstance(result, dict):
                last_error = str(result)
                if attempt < 2 and '429' in str(result):
                    time.sleep(2 ** attempt); continue
                return {"success": False, "error": last_error}
            statuses = result.get("response", {}).get("data", {}).get("statuses", [])
            for s in statuses:
                if "error" in s:
                    err = s["error"]
                    last_error = err
                    if attempt < 2 and ('429' in str(err) or 'rate limit' in str(err).lower()):
                        time.sleep(2 ** attempt); continue
                    return {"success": False, "error": err}
            return {"success": True, "coin": coin, "type": "SL", "oid": oid}
        except Exception as e:
            last_error = str(e)
            if attempt < 2 and ('429' in str(e) or 'rate limit' in str(e).lower()):
                time.sleep(2 ** attempt); continue
            return {"success": False, "error": str(e), "coin": coin, "type": "SL"}
    return {"success": False, "error": last_error, "coin": coin, "type": "SL"}


def cancel_all_open_orders(coin: str) -> dict:
    """
    Cancel ALL open orders (trigger AND non-trigger) for a coin in ONE API call.

    This is more aggressive than clean_all_tpsl_orders which only removes TP/SL trigger orders.
    Use this to clean up stale entry orders, orphaned limit orders, etc.

    Returns {'cancelled': [oids], 'errors': [...]}.
    """
    wallet = MAIN_ACCOUNT_ADDRESS
    url = "https://api.hyperliquid.xyz/info"
    payload = json.dumps({"type": "openOrders", "user": wallet}).encode()
    req = urllib.request.Request(url, data=payload, headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=15) as resp:
        orders = json.loads(resp.read())
    if not isinstance(orders, list):
        orders = orders.get("orders", [])

    coin_upper = coin.upper()
    to_cancel = []
    for o in orders:
        if o.get("coin", "").upper() != coin_upper:
            continue
        oid = o.get("oid")
        if oid is None:
            continue
        cloid = o.get("cloid")
        req = {"coin": coin_upper}
        if cloid:
            req["cloid"] = cloid
        else:
            req["oid"] = oid
        to_cancel.append(req)

    if not to_cancel:
        return {"cancelled": [], "errors": []}

    return cancel_bulk_orders(to_cancel)


def clean_all_tpsl_orders(coin: str) -> dict:
    """
    Cancel ALL open TP and SL trigger orders for a coin.
    Uses FRESH HL API call (bypasses 55s open_orders cache).
    Uses cancel_bulk_orders for a SINGLE API call (no per-order rate limiting).
    Returns {'cancelled': [oids], 'errors': [...]}.
    """
    # Fresh fetch, no cache
    wallet = MAIN_ACCOUNT_ADDRESS
    exchange = get_exchange()  # For query_order_by_oid inside loop
    url = "https://api.hyperliquid.xyz/info"
    payload = json.dumps({"type": "openOrders", "user": wallet}).encode()
    req = urllib.request.Request(url, data=payload, headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=15) as resp:
        orders = json.loads(resp.read())
    if not isinstance(orders, list):
        orders = orders.get("orders", [])

    coin_upper = coin.upper()
    to_cancel = []
    for o in orders:
        if o.get("coin", "").upper() != coin_upper:
            continue
        oid = o.get("oid")
        if oid is None:
            continue
        # Fetch full order to check isTrigger
        try:
            full = exchange.info.query_order_by_oid(wallet, oid)
            order_data = full.get("order", {}) if isinstance(full, dict) else {}
            order_info = order_data.get("order", {}) if isinstance(order_data, dict) else {}
            if not order_info.get("isTrigger", False):
                continue
            tpsl = order_info.get("triggerCondition", "").lower()
            if "below" in tpsl or "above" in tpsl:
                cloid = order_info.get("cloid")
                # Build cancel request in format expected by cancel_bulk_orders:
                # {"coin": str, "oid": int} or {"coin": str, "cloid": Cloid}
                req = {"coin": coin_upper}
                if cloid:
                    req["cloid"] = cloid
                else:
                    req["oid"] = oid
                to_cancel.append(req)
        except Exception:
            continue

    if not to_cancel:
        return {"cancelled": [], "errors": []}

    # BUG-FIX: Use cancel_bulk_orders for ONE API call instead of N calls.
    # cancel_bulk_orders handles both oid-based and cloid-based cancels internally.
    result = cancel_bulk_orders(to_cancel)

    if result.get("success"):
        # All succeeded — return oids we tried to cancel
        cancelled = [item.get("oid") for item in to_cancel if "oid" in item]
        return {"cancelled": cancelled, "errors": []}
    else:
        # Extract error info
        errors = result.get("errors", [])
        error_msg = result.get("error", str(errors))
        cancelled = []
        # Try to determine which succeeded vs failed from statuses
        statuses = (
            result.get("result", {})
            .get("response", {})
            .get("data", {})
            .get("statuses", [])
        )
        for item in to_cancel:
            oid = item.get("oid")
            if oid:
                cancelled.append(oid)
        return {"cancelled": cancelled, "errors": [error_msg] if errors else []}


def replace_tp(coin: str, direction: str, new_price: float, size: float = None) -> dict:
    """
    Replace an existing TP order with a new price (and optionally new size).
    If no existing TP is found, places a NEW TP order (handles entry-time failures).
    Returns {"success": True} on success, {"success": False, "error": ...} on failure.
    """
    _exchange_rate_limit()
    exchange = get_exchange()
    oid, cloid, existing_sz, _ = _find_open_trigger_order(coin, "tp")
    is_buy = direction.upper() == "SHORT"
    sz = float(size) if size is not None else existing_sz
    price_decimals = _hl_price_decimals(coin)
    new_px = _hl_tick_round(new_price, price_decimals)
    order_type = signing.TriggerOrderType(trigger={
        "triggerPx": new_px,
        "isMarket": True,
        "tpsl": "tp",
    })
    # No existing TP found — place a NEW one instead of failing
    if oid is None:
        return place_tp(coin, direction, new_px, sz)
    try:
        result = exchange.modify_order(oid, coin, is_buy, sz, new_px, order_type, reduce_only=True, cloid=cloid)
        if not isinstance(result, dict):
            return {"success": False, "error": f"Non-dict response from exchange: {result}", "coin": coin, "type": "TP"}
        if result.get("status") == "err":
            err_msg = result.get("response", "Unknown HL error")
            return {"success": False, "error": err_msg, "coin": coin, "type": "TP",
                    "hint": "Check: new price on correct side of current price? price rounded to tick size?"}
        statuses = result.get("response", {}).get("data", {}).get("statuses", [])
        for s in statuses:
            if "error" in s:
                return {"success": False, "error": s["error"], "coin": coin, "type": "TP",
                        "hint": "Check: new price on correct side of current price? price rounded to tick size?"}
        return {"success": True, "coin": coin, "type": "TP", "price": new_px, "size": sz, "old_oid": oid}
    except Exception as e:
        return {"success": False, "error": str(e), "coin": coin, "type": "TP"}


def replace_sl(coin: str, direction: str, new_price: float, size: float = None) -> dict:
    """
    Replace an existing SL order with a new price (and optionally new size).
    If no existing SL is found, places a NEW SL order (handles entry-time failures).
    Returns {"success": True} on success, {"success": False, "error": ...} on failure.
    """
    _exchange_rate_limit()
    exchange = get_exchange()
    oid, cloid, existing_sz, _ = _find_open_trigger_order(coin, "sl")
    is_buy = direction.upper() == "SHORT"
    sz = float(size) if size is not None else existing_sz
    # FIX (BUG-041, 2026-10-08): when no size was passed AND no existing SL order was
    # found (oid=None, existing_sz=None), the old code called place_sl(..., None) →
    # float(None) TypeError. Live evidence: watchdog autopilot 0/2 success rate —
    # both CRV attempts failed with "float() argument must be a string or a real
    # number, not 'NoneType'" while the DB had already been written (no rollback).
    # Fetch the live position size as ground truth; fail cleanly if truly flat.
    if sz is None:
        try:
            _pos = get_open_hype_positions().get(coin)
            if _pos and _pos.get("size"):
                sz = float(_pos["size"])
                print(f"[INFO] replace_sl({coin}): no size passed and no existing SL — using live position size {sz}", file=sys.stderr)
        except Exception as _sz_err:
            print(f"[WARN] replace_sl({coin}): live position size fetch failed: {_sz_err}", file=sys.stderr)
    if sz is None:
        return {"success": False, "error": "no size available (no size param, no existing SL order, no open HL position)",
                "coin": coin, "type": "SL"}
    price_decimals = _hl_price_decimals(coin)
    new_px = _hl_tick_round(new_price, price_decimals)
    order_type = signing.TriggerOrderType(trigger={
        "triggerPx": new_px,
        "isMarket": True,
        "tpsl": "sl",
    })
    # No existing SL found — place a NEW one instead of failing
    if oid is None:
        return place_sl(coin, direction, new_px, sz)
    try:
        result = exchange.modify_order(oid, coin, is_buy, sz, new_px, order_type, reduce_only=True, cloid=cloid)
        if not isinstance(result, dict):
            return {"success": False, "error": f"Non-dict response from exchange: {result}", "coin": coin, "type": "SL"}
        if result.get("status") == "err":
            err_msg = result.get("response", "Unknown HL error")
            # FIX (2026-04-14): "Invalid TP/SL price. asset=0" means the existing order
            # is in a bad state on HL (possibly filled, cancelled, or stale OID).
            # Try: delete the bad order, then place a fresh one.
            if "Invalid TP/SL price" in str(err_msg) or "Invalid" in str(err_msg):
                print(f"[WARN] replace_sl({coin}): HL rejected modify with '{err_msg}' — trying delete-and-recreate", file=sys.stderr)
                try:
                    cancel_result = exchange.cancel_order(coin, oid)
                    print(f"[INFO] replace_sl({coin}): cancel result: {cancel_result}", file=sys.stderr)
                    # Place fresh SL
                    return place_sl(coin, direction, new_px, sz)
                except Exception as cancel_err:
                    return {"success": False, "error": f"modify failed ({err_msg}) then cancel also failed ({cancel_err})", "coin": coin, "type": "SL"}
            return {"success": False, "error": err_msg, "coin": coin, "type": "SL",
                    "hint": "Check: new price on correct side of current price? price rounded to tick size?"}
        statuses = result.get("response", {}).get("data", {}).get("statuses", [])
        for s in statuses:
            if "error" in s:
                return {"success": False, "error": s["error"], "coin": coin, "type": "SL",
                        "hint": "Check: new price on correct side of current price? price rounded to tick size?"}
        return {"success": True, "coin": coin, "type": "SL", "price": new_px, "size": sz, "old_oid": oid}
    except Exception as e:
        return {"success": False, "error": str(e), "coin": coin, "type": "SL"}


# ─── CLI Entry Point ──────────────────────────────────────────────────────────
if __name__ == "__main__":
    import argparse
    parser = argparse.ArgumentParser(description="Hyperliquid trading control")
    parser.add_argument("--status", action="store_true", help="Show trading status")
    parser.add_argument("--enable", action="store_true", help="Enable live trading")
    parser.add_argument("--disable", action="store_true", help="Disable live trading (kill switch)")
    args = parser.parse_args()

    if args.status:
        import pprint
        pprint.pprint(trading_status())
    elif args.enable:
        pprint.pprint(enable_live_trading())
    elif args.disable:
        pprint.pprint(disable_live_trading())
    else:
        parser.print_help()
