# Signal Research — 2026-12-10 08:18 UTC

## Hypotheses Tested

| Pattern | Tokens | Trades | WR | Avg PnL | Verdict |
|---------|--------|--------|-----|---------|--------|
| bollinger_squeeze | 20 | 832 | 70.2% | +0.7577% | ✅ PASS |
| volume_breakout | 20 | 377 | 0.0% | +0.0000% | ❌ FAIL |
| consecutive_3_candles | 20 | 158 | 0.0% | +0.0000% | ❌ FAIL |

## Candidates Generated

- `bollinger_squeeze_long_candidate.py` — bollinger_squeeze LONG (WR=62.3%, 387 trades)
- `bollinger_squeeze_short_candidate.py` — bollinger_squeeze SHORT (WR=77.1%, 445 trades)

## Next Steps

1. Review candidate files in `scripts/signals/_candidates/`
2. Implement real-time detection logic in `run_signal()`
3. Run paper trading for 48h before enabling
4. If profitable, move to `scripts/signals/` and register
