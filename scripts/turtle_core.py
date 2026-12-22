#!/usr/bin/env python3
"""turtle_core.py — pure Turtle/Donchian breakout engine (no I/O).

Port of TradingView "Turtle Breakout - Revelio" (Pine v6) POSITION MODE:
day-trading schedule removed per CEO directive 2026-12-21 — "crypto doesn't
sleep, shouldn't skip any sessions". Trading 24/7, no 16:30 close, no
weekend flat, no re-entry windows.

LONG (the source, verbatim):
  - Entry: breakout above highest high of last N COMPLETED sessions.
  - Stop:  fixed  max(entryLevel, fill) - atr_mult * ATR(Wilder, atrLen days).
  - Exit:  low < max(fixed stop, lowest low of last M sessions).
SHORT (mirror twin, CEO 2026-12-21 "make sure the short version is running
too" — the standard Donchian breakdown side):
  - Entry: breakdown below lowest low of last N sessions.
  - Stop:  fixed  min(entryLevel, fill) + atr_mult * ATR.
  - Exit:  high > min(fixed stop, highest high of last M sessions).

Shared rules:
  - Session day = 17:00 New York -> next 17:00 NY; weekend sessions count.
  - Warmup: no events until entryLevel AND exitLevel AND atr are all set
    (= max(N, M, atrLen) completed sessions + the skipped first partial).
  - First fed session is discarded (partial data start) and never seeds
    prevClose: first retained session's TR = H - L only.
  - ATR is side-identical (true-range based); only the bands swap:
    LONG entry=highs(N)/exit=lows(M), SHORT entry=lows(N)/exit=highs(M).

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
    def __init__(self, n=20, m=10, atr_len=20, atr_mult=2.0, side='long'):
        if side not in ('long', 'short'):
            raise ValueError(f'bad side {side!r}')
        self.side = side
        self.n = n
        self.m = m
        self.atr_len = atr_len
        self.atr_mult = atr_mult
        # band deques sized by ROLE (entry band always n, exit band always m);
        # the raw session high/low goes to the deque the side reads from
        self.highs = deque(maxlen=(n if side == 'long' else m))
        self.lows = deque(maxlen=(m if side == 'long' else n))
        self.atr = None
        self._atr_seed = 0.0
        self._atr_count = 0
        self.prev_close = None
        self.skip_first = True
        self.held = False
        self.stop = None               # fixed stop while held
        self.last_entry_price = None

    # ── levels ──────────────────────────────────────────────────────────
    @property
    def entry_level(self):
        if self.side == 'long':
            return max(self.highs) if len(self.highs) == self.n else None
        return min(self.lows) if len(self.lows) == self.n else None

    @property
    def exit_level(self):
        if self.side == 'long':
            return min(self.lows) if len(self.lows) == self.m else None
        return max(self.highs) if len(self.highs) == self.m else None

    @property
    def ready(self):
        """Warmup gate: all three inputs non-na (Pine: not na(entryLevel)
        and not na(exitLevel) and not na(atr))."""
        return self.entry_level is not None and self.exit_level is not None \
            and self.atr is not None

    @property
    def active_exit(self):
        """Exit line while held: the TIGHTER of the fixed stop and the
        M-day extreme (long = higher of stop/10d-low, short = lower of
        stop/10d-high). None when flat."""
        if not self.held or self.stop is None:
            return None
        el = self.exit_level
        if el is None:
            return self.stop
        return max(self.stop, el) if self.side == 'long' \
            else min(self.stop, el)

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
        Long fill = max(entryLevel, open); short fill = min(entryLevel,
        open). Exit fill closes at the exit line, gap-crosses fill at the
        open (Pine: min(open, line) / max(open, line))."""
        events = []
        if not self.ready:
            return events
        was_held = self.held
        if self.side == 'long':
            breakout = (not was_held) and high > self.entry_level
        else:
            breakout = (not was_held) and low < self.entry_level
        exit_event = False
        if breakout:
            if self.side == 'long':
                self.stop = max(self.entry_level, open_) \
                    - self.atr_mult * self.atr
                fill = max(self.entry_level, open_)
                exit_event = low < self.stop        # same-bar stop-out
            else:
                self.stop = min(self.entry_level, open_) \
                    + self.atr_mult * self.atr
                fill = min(self.entry_level, open_)
                exit_event = high > self.stop       # same-bar stop-out
            self.held = True
            self.last_entry_price = fill
            events.append(('ENTRY', fill))
        elif was_held:
            if self.side == 'long':
                exit_event = low < max(self.stop, self.exit_level)
            else:
                exit_event = high > min(self.stop, self.exit_level)
        if exit_event:
            if not was_held:
                fill = self.stop                    # same-bar stop-out
            elif self.side == 'long':
                fill = min(open_, max(self.stop, self.exit_level))
            else:
                fill = max(open_, min(self.stop, self.exit_level))
            self.held = False
            self.stop = None
            self.last_entry_price = None
            events.append(('EXIT', fill))
        return events

    # ── live helpers (poll-based, no bar stream) ────────────────────────
    def live_entry_stop(self, price):
        """Fixed stop for a live entry at `price`."""
        if not self.ready:
            return None
        if self.side == 'long':
            return max(self.entry_level, price) - self.atr_mult * self.atr
        return min(self.entry_level, price) + self.atr_mult * self.atr

    def live_should_exit(self, price):
        """True when a live held position must exit at `price` (strict
        comparison, matching on_bar: long `low < line`, short `high > line`)."""
        if not self.held:
            return False
        el = self.exit_level
        if self.side == 'long':
            line = max(self.stop, el) if el is not None else self.stop
            return price < line
        line = min(self.stop, el) if el is not None else self.stop
        return price > line


def demo():
    """Assert-based self-check: warmup, entry, same-bar stop, trail exit,
    skip-first, ATR seeding — BOTH sides. Synthetic known-answer series."""
    # ── LONG ──
    s = TurtleState(n=3, m=2, atr_len=3, atr_mult=2.0)

    # 1st session discarded (partial start)
    assert s.on_session(100, 90, 95) is False
    assert s.atr is None and not s.highs

    # Sessions 2,3,4: highs 110,120,130 lows 95,100,105 closes 108,118,128
    # TRs (no prev_close on first retained): 15, max(20,|120-108|,|100-108|)=20,
    # max(25,|130-118|,|105-128|)=25 -> seed=60/3=20 after 3rd
    assert s.on_session(110, 95, 108) is True
    assert s.atr is None            # warmup: needs 3 retained sessions
    s.on_session(120, 100, 118)
    assert s.atr is None
    s.on_session(130, 105, 128)
    assert s.atr == 20.0, s.atr     # (15+20+25)/3

    # entry_level = max(110,120,130) = 130; exit_level = min(95,100) = 100
    assert s.entry_level == 130 and s.exit_level == 100
    assert s.ready and s.held is False

    # Breakout bar: open 131, high 135, low 129
    # stop = max(130,131) - 2*20 = 91 ; low 129 > 91 -> stays long
    ev = s.on_bar(131, 135, 129)
    assert ev == [('ENTRY', 131)], ev
    assert s.held and s.stop == 91
    # active exit = max(91, 100) = 100
    assert s.active_exit == 100

    # Quiet bar: no touch
    assert s.on_bar(133, 134, 131) == []

    # Exit bar: open 132, low 99 <= max(91, exit_level=100)=100
    # fill = min(132, 100) = 100
    ev = s.on_bar(132, 133, 99)
    assert ev == [('EXIT', 100)], ev
    assert s.held is False and s.stop is None

    # Same-bar stop-out: breakout then low < stop within one bar
    s.on_session(140, 110, 135)   # highs now 120,130,140 -> entry 140
    # lows m=2: last2 of [95,100,105,110] = 105,110
    assert s.entry_level == 140 and s.exit_level == 105, (s.entry_level, s.exit_level)
    # ATR now Wilder: (20*2 + tr)/3, tr = max(30, |140-128|, |105-128|)=30 -> 70/3
    assert abs(s.atr - 70 / 3) < 1e-9, s.atr
    # entry at open 141: stop = 141 - 2*(70/3) = 141 - 46.67 = 94.33
    ev = s.on_bar(141, 145, 94.0)   # low 94.0 <= 94.33 -> instant stop
    assert ev[0][0] == 'ENTRY' and ev[1][0] == 'EXIT', ev
    assert abs(ev[1][1] - (141 - 2 * 70 / 3)) < 1e-9
    assert s.held is False

    # live helpers
    s.held = True
    s.stop = 94.33
    assert s.live_should_exit(94.3) is True
    assert s.live_should_exit(150.0) is False
    assert is_turtle_signal('turtle-sol') is True
    assert is_turtle_signal('ai-trader-auto') is False

    # ── SHORT (mirror) ──
    t = TurtleState(n=3, m=2, atr_len=3, atr_mult=2.0, side='short')
    assert t.on_session(100, 90, 95) is False          # skip first
    t.on_session(110, 95, 108)                          # lows: 95
    t.on_session(120, 100, 118)                         # lows: 95,100
    t.on_session(130, 105, 128)                         # lows: 100,105 (m=2)
    assert t.atr == 20.0                                # ATR identical
    # SHORT entry band = min of last n=3 lows = min(95,100,105) = 95
    # SHORT exit band  = max of last m=2 highs = max(120,130) = 130
    assert t.entry_level == 95 and t.exit_level == 130, (t.entry_level, t.exit_level)
    assert t.ready and t.held is False

    # Breakdown bar: open 94, low 90, high 96
    # stop = min(95,94) + 2*20 = 134 ; high 96 <= 134 -> stays short
    ev = t.on_bar(94, 96, 90)
    assert ev == [('ENTRY', 94)], ev
    assert t.held and t.stop == 134
    assert t.active_exit == 130                        # min(134, 130)

    # Quiet bar
    assert t.on_bar(93, 95, 92) == []

    # Cover bar: open 94, high 131 > min(134, exit_level=130) = 130
    # fill = max(94, 130) = 130
    ev = t.on_bar(94, 131, 93)
    assert ev == [('EXIT', 130)], ev
    assert t.held is False and t.stop is None

    # Same-bar stop-out on the breakdown bar
    t.on_session(120, 85, 90)      # lows now 100,105,85 -> entry = 85
    assert t.entry_level == 85, t.entry_level
    # highs m=2: [130, 120]... wait highs deque maxlen=m=2: after
    # sessions highs were 110,120,130 -> last2 = 120,130; +120 -> 130,120
    assert t.exit_level == 130, t.exit_level
    # ATR: Wilder (20*2 + tr)/3, tr = max(120-85, |120-128|, |85-128|) = 43
    # -> (40+43)/3 = 83/3
    assert abs(t.atr - 83 / 3) < 1e-9, t.atr
    # entry open 84: stop = min(85,84) + 2*(83/3) = 84 + 55.33 = 139.33
    # high 140 > 139.33 -> instant stop at stop
    ev = t.on_bar(84, 140, 83)
    assert ev[0][0] == 'ENTRY' and ev[1][0] == 'EXIT', ev
    assert abs(ev[0][1] - 84) < 1e-9
    assert abs(ev[1][1] - (84 + 2 * 83 / 3)) < 1e-9
    assert t.held is False

    # live helpers (short)
    t.held = True
    t.stop = 139.33
    assert t.live_should_exit(140.0) is True
    assert t.live_should_exit(120.0) is False
    assert t.live_entry_stop(84) is not None
    print("turtle_core demo: all asserts passed (long + short)")


if __name__ == '__main__':
    demo()
