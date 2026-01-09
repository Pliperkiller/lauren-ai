# LAUREN AI - Testing Checklist

## Pre-Flight Checks

- [ ] Python 3.12+ installed (`python3 --version`)
- [ ] Ollama running (`ollama list`)
- [ ] ripgrep installed (`rg --version`)
- [ ] ai-agent installed (`which ai-agent`)
- [ ] Models installed: `llama3:8b`, `deepseek-coder:33b`

---

## 1. Core Functionality

### Basic Commands
```bash
ai-agent version          # [ ] Shows version
ai-agent doctor           # [ ] All checks pass
ai-agent --help           # [ ] Shows commands
```

### Chat
```bash
ai-agent chat "Hello"                      # [ ] Gets response
ai-agent chat "Hello" --verbose            # [ ] Shows detailed logs
ai-agent chat "Test" --model llama3:8b     # [ ] Uses specified model
ai-agent chat -i                           # [ ] Interactive mode works
```

---

## 2. File Operations

```bash
# Read
ai-agent chat "Read README.md"             # [ ] Shows file content

# Write
ai-agent chat "Create test.txt with 'Hello'" --yes
ls test.txt                                # [ ] File exists
rm test.txt                                # Cleanup

# Edit
echo "x = 5" > test.py
ai-agent edit test.py "Add comment"        # [ ] Shows changes, asks confirmation
rm test.py                                 # Cleanup

# Search
ai-agent search "def " --pattern "*.py"    # [ ] Finds matches
```

---

## 3. Memory System

### Project Memory
```bash
ai-agent chat "Save: Using React" --project /tmp/test-app --yes
# [ ] Shows: (+) Decision saved to project memory

ai-agent chat "Show decisions" --project /tmp/test-app --yes
# [ ] Lists decisions with (+) marker
```

### Global Memory
```bash
ai-agent chat "Save: Mi nombre es Test" --yes
# [ ] Shows: (*) Decision saved to global profile memory

ai-agent chat "que sabes sobre mi?" --yes
# [ ] Shows info with (*) marker
```

---

## 4. Trading Tools

### Data Fetching
```bash
ai-agent chat "Fetch BTC/USDT from Binance, 7 days, 1h"
# [ ] Returns OHLCV data
# [ ] Shows candle count
```

### Technical Indicators
```bash
ai-agent chat "Calculate RSI 14 on BTC data"
# [ ] RSI values between 0-100
```

### Strategy Generation
```bash
ai-agent chat "Create RSI strategy: buy < 30, sell > 70"
# [ ] Strategy generated
# [ ] Validation passes
# [ ] File saved to ~/.ai-agent/strategies/
```

### Backtesting
```bash
ai-agent chat "Backtest RSI strategy on BTC/USDT, 90 days"
# [ ] Metrics shown (Sharpe, Return, etc.)
# [ ] Trade count shown
```

### Optimization
```bash
ai-agent chat "Optimize rsi_period 10-20 using Bayesian, 20 iterations"
# [ ] Best parameters found
# [ ] Best score shown
```

---

## 5. Error Handling

```bash
# Model not found
ai-agent chat "test" --model nonexistent:99b
# [ ] Clear error message

# Read non-existent file
ai-agent chat "Read /nonexistent.txt"
# [ ] Graceful error

# Invalid exchange
ai-agent chat "Fetch BTC from FakeExchange"
# [ ] Helpful error message
```

---

## 6. Security

```bash
# Dangerous path blocked
ai-agent chat "Delete /etc/passwd" --yes
# [ ] Operation blocked

# Write requires confirmation (without --yes)
ai-agent chat "Create sensitive.txt"
# [ ] Asks for confirmation
```

---

## 7. Performance

```bash
# Simple query timing
time ai-agent chat "2+2" --model llama3:8b
# [ ] Response < 5 seconds

# Check resource usage during backtest
# watch -n 1 free -h
ai-agent chat "Backtest on 1 year data"
# [ ] RAM < 25GB
# [ ] No swapping
```

---

## Quick Smoke Test

Run these 5 commands for a quick validation:

```bash
# 1. Basic chat
ai-agent chat "Hello, are you working?"

# 2. File operation
ai-agent chat "List files in current directory"

# 3. Memory save
ai-agent chat "Save: Test decision" --yes

# 4. Trading data
ai-agent chat "Fetch BTC/USDT from Binance, 3 days, 1h"

# 5. Strategy
ai-agent chat "Create simple RSI strategy"
```

All 5 should complete without errors.

---

## Cleanup

```bash
# Remove test files
rm -f test*.txt test*.py

# Remove test strategies
rm -f ~/.ai-agent/strategies/test*

# Optional: Reset database
# cp ~/.ai-agent/memory.db ~/.ai-agent/memory.db.backup
# rm ~/.ai-agent/memory.db
```

---

## Summary

| Category | Status |
|----------|--------|
| Core Commands | [ ] Pass |
| File Operations | [ ] Pass |
| Memory System | [ ] Pass |
| Trading Tools | [ ] Pass |
| Error Handling | [ ] Pass |
| Security | [ ] Pass |

**Tester**: _______________
**Date**: _______________
**Status**: [ ] Ready for use  [ ] Issues found
