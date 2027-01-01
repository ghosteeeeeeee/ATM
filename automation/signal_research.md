# Signal Research — 2027-01-01 19:26 UTC

## Hypotheses Tested

| Pattern | Tokens | Trades | WR | Avg PnL | Verdict |
|---------|--------|--------|-----|---------|--------|
| bollinger_squeeze | 20 | 972 | 71.5% | +0.7853% | ✅ PASS |
| volume_breakout | 20 | 240 | 0.0% | +0.0000% | ❌ FAIL |
| consecutive_3_candles | 19 | 133 | 0.0% | +0.0000% | ❌ FAIL |

## Candidates Generated

- `bollinger_squeeze_long_candidate.py` — bollinger_squeeze LONG (WR=70.3%, 491 trades)
- `bollinger_squeeze_short_candidate.py` — bollinger_squeeze SHORT (WR=72.8%, 481 trades)

## Next Steps

1. Review candidate files in `scripts/signals/_candidates/`
2. Implement real-time detection logic in `run_signal()`
3. Run paper trading for 48h before enabling
4. If profitable, move to `scripts/signals/` and register
