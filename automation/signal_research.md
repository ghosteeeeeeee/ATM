# Signal Research — 2026-11-30 20:18 UTC

## Hypotheses Tested

| Pattern | Tokens | Trades | WR | Avg PnL | Verdict |
|---------|--------|--------|-----|---------|--------|
| bollinger_squeeze | 20 | 977 | 68.8% | +0.7168% | ✅ PASS |
| volume_breakout | 20 | 314 | 0.0% | +0.0000% | ❌ FAIL |
| consecutive_3_candles | 16 | 63 | 0.0% | +0.0000% | ❌ FAIL |

## Candidates Generated

- `bollinger_squeeze_short_candidate.py` — bollinger_squeeze SHORT (WR=79.2%, 567 trades)

## Next Steps

1. Review candidate files in `scripts/signals/_candidates/`
2. Implement real-time detection logic in `run_signal()`
3. Run paper trading for 48h before enabling
4. If profitable, move to `scripts/signals/` and register
