# Signal Research — 2026-12-02 20:18 UTC

## Hypotheses Tested

| Pattern | Tokens | Trades | WR | Avg PnL | Verdict |
|---------|--------|--------|-----|---------|--------|
| bollinger_squeeze | 20 | 956 | 68.8% | +0.7170% | ✅ PASS |
| volume_breakout | 20 | 323 | 0.0% | +0.0000% | ❌ FAIL |
| consecutive_3_candles | 17 | 66 | 0.0% | +0.0000% | ❌ FAIL |

## Candidates Generated

- `bollinger_squeeze_short_candidate.py` — bollinger_squeeze SHORT (WR=80.3%, 528 trades)

## Next Steps

1. Review candidate files in `scripts/signals/_candidates/`
2. Implement real-time detection logic in `run_signal()`
3. Run paper trading for 48h before enabling
4. If profitable, move to `scripts/signals/` and register
