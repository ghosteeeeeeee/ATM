#!/usr/bin/env python3
"""turtle_core.py — pure Turtle/Donchian breakout engine (no I/O).

Port of TradingView "Turtle Breakout - Revelio" (Pine v6) POSITION MODE:
day-trading schedule removed per CEO directive 2026-12-21 — "crypto doesn't
sleep, shouldn't skip any sessions". Trading 24/7, no 16:30 close, no
weekend flat, no re-entry windows.

Rules (defaults from the source):
  - Session day = 17:00 New York -> 17:00 New York; weekend sessions count.
  - Entry: breakout above highest high of last N COMPLETED sessions.
  - Stop: fixed  max(entryLevel, fill) - atr_mult * ATR(Wilder, atrLen days).
  - Exit:  low < max(fixed stop, lowest low of last M sessions).
  - Warmup: no events until entryLevel AND exitLevel AND atr are all set
    (= max(N, M, atrLen) completed sessions + the skipped first partial).
  - First fed session is discarded (partial data start) and never seeds
    prevClose: first retained session's TR = H - L only.

Single source of truth for backtest AND live trading.
Self-check: python3 turtle_core.py
"""
from collections import deque

# ── Signal tag (shared with position_manager / manual_exit_manager guards) ──
TURTLE_SIGNAL_TAG = 'turtle-'


def is_turtle_signal(signal) -> bool:
    """True when this trade belongs to the Turtle system."""
    return TURTLE_SIGNAL_TAG in str(signal or '')


class TurtleState:
    def __init__(self, n=20, m=10, atr_len=20, atr_mult=2.0):
        self.n = n
        self.m = m
        self.atr_len = atr_len
        self.atr_mult = atr_mult
        self.highs = deque(maxlen=n)   # last N completed session highs
        self.lows = deque(maxlen=m)    # last M completed session lows
        self.atr = None
        self._atr_seed = 0.0
        self._atr_count = 0
        self.prev_close = None
        self.skip_first = True
        self.long = False
        self.stop = None               # fixed stop while long
        self.last_entry_price = None

    # ── levels ──────────────────────────────────────────────────────────
    @property
    def entry_level(self):
        return max(self.highs) if len(self.highs) == self.n else None

    @property
    def exit_level(self):
        return min(self.lows) if len(self.lows) == self.m else None

    @property
    def ready(self):
        """Warmup gate: all three inputs non-na (Pine: not na(entryLevel)
        and not na(exitLevel) and not na(atr))."""
        return self.entry_level is not None and self.exit_level is not None \
            and self.atr is not None

    @property
    def active_exit(self):
        """Exit line while long: higher of fixed stop and 10-day low.
        None when flat (nothing to trail)."""
        if not self.long or self.stop is None:
            return None
        el = self.exit_level
        return max(self.stop, el) if el is not None else self.stop

    # ── completed session feed (chronological) ──────────────────────────
    def on_session(self, high, low, close):
        """Feed ONE completed session (17:00 NY -> 17:00 NY OHLC).
        First fed session is discarded (partial start, mirrors Pine
        skipFirst and never seeds prevClose)."""
        if self.skip_first:
            self.skip_first = False
            return False
        tr = (high - low) if self.prev_close is None else max(
            high - low, abs(high - self.prev_close), abs(low - self.prev_close))
        self.highs.append(high)
        self.lows.append(low)
        if self.atr is None:
            self._atr_seed += tr
            self._atr_count += 1
            if self._atr_count == self.atr_len:
                self.atr = self._atr_seed / self.atr_len
        else:
            self.atr = (self.atr * (self.atr_len - 1) + tr) / self.atr_len
        self.prev_close = close
        return True

    # ── intrabar event detection (closed-bar semantics) ─────────────────
    def on_bar(self, open_, high, low):
        """Process one confirmed intrabar. Returns list of events:
        ('ENTRY', fill_price) and/or ('EXIT', fill_price).
        Position mode: entries only via breakout; exit = higher of the
        fixed stop and the M-day low; breakout bar checks its own low."""
        events = []
        if not self.ready:
            return events
        was_long = self.long
        breakout = (not was_long) and high > self.entry_level
        exit_event = False
        if breakout:
            self.stop = max(self.entry_level, open_) - self.atr_mult * self.atr
            self.long = True
            self.last_entry_price = max(self.entry_level, open_)
            events.append(('ENTRY', self.last_entry_price))
            exit_event = low < self.stop        # same-bar stop-out
        elif was_long:
            exit_event = low < max(self.stop, self.exit_level)
        if exit_event:
            fill = (min(open_, max(self.stop, self.exit_level))
                    if was_long else self.stop)
            self.long = False
            self.stop = None
            self.last_entry_price = None
            events.append(('EXIT', fill))
        return events

    # ── live helpers (poll-based, no bar stream) ────────────────────────
    def live_entry_stop(self, price):
        """Fixed stop for a live entry at `price` (max(level, fill) - k*ATR)."""
        if not self.ready:
            return None
        return max(self.entry_level, price) - self.atr_mult * self.atr

    def live_should_exit(self, price):
        """True when a live LONG must exit at `price` (Pine exit rule:
        strict <, matching on_bar's `low < line`)."""
        if not self.long:
            return False
        el = self.exit_level
        line = max(self.stop, el) if el is not None else self.stop
        return price < line


def demo():
    """Assert-based self-check: warmup, entry, same-bar stop, trail exit,
    skip-first, ATR seeding. Synthetic sessions with known answers."""
    s = TurtleState(n=3, m=2, atr_len=3, atr_mult=2.0)

    # 1st session discarded (partial start)
    assert s.on_session(100, 90, 95) is False
    assert s.atr is None and not s.highs

    # Sessions 2,3,4: highs 110,120,130 lows 95,100,105 closes 108,118,128
    # TRs (no prev_close on first retained): 15, max(20,|120-108|,|100-108|)=20,
    # max(25,|130-118|,|105-118|)=25 -> seed=60/3=20 after 3rd
    assert s.on_session(110, 95, 108) is True
    assert s.atr is None            # warmup: needs 3 retained sessions
    s.on_session(120, 100, 118)
    assert s.atr is None
    s.on_session(130, 105, 128)
    assert s.atr == 20.0, s.atr     # (15+20+25)/3

    # entry_level = max(110,120,130) = 130; exit_level = min(95,100) = 100
    assert s.entry_level == 130 and s.exit_level == 100
    assert s.ready and s.long is False

    # Breakout bar: open 131, high 135, low 129
    # stop = max(130,131) - 2*20 = 91 ; low 129 > 91 -> stays long
    ev = s.on_bar(131, 135, 129)
    assert ev == [('ENTRY', 131)], ev
    assert s.long and s.stop == 91
    # active exit = max(91, 100) = 100
    assert s.active_exit == 100

    # Quiet bar: no touch
    assert s.on_bar(133, 134, 131) == []

    # Exit bar: open 132, low 99 <= max(91, exit_level=100)=100
    # fill = min(132, 100) = 100
    ev = s.on_bar(132, 133, 99)
    assert ev == [('EXIT', 100)], ev
    assert s.long is False and s.stop is None

    # Same-bar stop-out: breakout then low < stop within one bar
    s.on_session(140, 110, 135)   # highs now 120,130,140 -> entry 140
    # lows: 100,105 -> wait m=2: lows deque = last2 of [95,100,105,110] = 105,110
    assert s.entry_level == 140 and s.exit_level == 105, (s.entry_level, s.exit_level)
    # ATR now Wilder: (20*2 + tr)/3, tr = max(30, |140-128|, |105-128|)=30 -> 70/3
    assert abs(s.atr - 70 / 3) < 1e-9, s.atr
    # entry at open 141: stop = 141 - 2*(70/3) = 141 - 46.67 = 94.33
    ev = s.on_bar(141, 145, 94.0)   # low 94.0 <= 94.33 -> instant stop
    assert ev[0][0] == 'ENTRY' and ev[1][0] == 'EXIT', ev
    assert abs(ev[1][1] - (141 - 2 * 70 / 3)) < 1e-9
    assert s.long is False

    # live helpers
    s.long = True
    s.stop = 94.33
    assert s.live_should_exit(94.3) is True
    assert s.live_should_exit(150.0) is False
    assert is_turtle_signal('turtle-sol') is True
    assert is_turtle_signal('ai-trader-auto') is False
    print("turtle_core demo: all asserts passed")


if __name__ == '__main__':
    demo()
