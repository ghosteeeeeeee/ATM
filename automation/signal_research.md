# Signal Research — 2026-12-09 08:18 UTC

## Hypotheses Tested

| Pattern | Tokens | Trades | WR | Avg PnL | Verdict |
|---------|--------|--------|-----|---------|--------|
| bollinger_squeeze | 20 | 839 | 70.1% | +0.7541% | ✅ PASS |
| volume_breakout | 20 | 389 | 0.0% | +0.0000% | ❌ FAIL |
| consecutive_3_candles | 20 | 155 | 0.0% | +0.0000% | ❌ FAIL |

## Candidates Generated

- `bollinger_squeeze_long_candidate.py` — bollinger_squeeze LONG (WR=60.7%, 392 trades)
- `bollinger_squeeze_short_candidate.py` — bollinger_squeeze SHORT (WR=78.3%, 447 trades)

## Next Steps

1. Review candidate files in `scripts/signals/_candidates/`
2. Implement real-time detection logic in `run_signal()`
3. Run paper trading for 48h before enabling
4. If profitable, move to `scripts/signals/` and register
