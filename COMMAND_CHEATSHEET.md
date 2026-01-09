# LAUREN AI - Command Cheatsheet

Quick reference for all commands and common operations.

---

## CLI Commands

### Chat

```bash
# Interactive mode
ai-agent chat --interactive
ai-agent chat -i

# Single message
ai-agent chat "your question here"

# With project context
ai-agent chat "explain the code" --project ~/code/myapp

# Specify model
ai-agent chat "complex task" --model llama3:70b

# Auto-approve operations
ai-agent chat "create test.txt" --yes

# Verbose logging (for debugging)
ai-agent chat "test" --verbose
ai-agent chat "test" -v
```

### Edit

```bash
# Edit with instructions
ai-agent edit server.py "Add error handling"
ai-agent edit utils.py "Extract validation into separate function"
ai-agent edit app.py "Fix type hints"

# With specific model
ai-agent edit file.py "add docstring" --model deepseek-coder:33b

# Auto-approve
ai-agent edit file.py "changes" --yes
```

### Search

```bash
# Basic search
ai-agent search "pattern" --pattern "*.py"

# Search with path
ai-agent search "TODO|FIXME" --path src/

# Regex patterns
ai-agent search "class.*Repository" --pattern "*.py"
ai-agent search "async def.*fetch" --pattern "*.py"
```

### System Commands

```bash
# Check system status
ai-agent doctor

# Show version
ai-agent version

# Show help
ai-agent --help
```

---

## Interactive Mode Commands

```
/help           Show help
/project        Show current project info
/clear          Clear conversation history
/memory         Show memory stats
/model [name]   Switch model
/tools          List available tools
/exit           Exit (or just type: exit)
```

---

## File Operations

```bash
# Read file
ai-agent chat "Read the README.md file"

# Create file
ai-agent chat "Create test.txt with content 'Hello World'"

# Edit file
ai-agent chat "Edit config.py and add logging"

# List directory
ai-agent chat "List files in src/tools"

# Find files
ai-agent chat "Find all .py files in src/"

# Search content
ai-agent chat "Search for 'database' in all Python files"

# Delete file (requires confirmation)
ai-agent chat "Delete old_file.py"
```

---

## Memory Operations

### Save Decisions

```bash
# Save to project memory
ai-agent chat "Save: Using React + TypeScript" --project ~/code/app --yes

# Save to global profile
ai-agent chat "Save: Mi nombre es Carlos" --yes
```

### Recall Memory

```bash
# Show project decisions
ai-agent chat "Show project decisions" --project ~/code/app --yes

# Show personal info
ai-agent chat "que sabes sobre mi?" --yes

# Search memory
ai-agent chat "Search memory for 'database'" --project ~/code/app
```

### Delete Memory

```bash
# Delete from project (requires confirmation)
ai-agent chat "olvida las decisiones" --project ~/code/app --yes

# Delete from global profile
ai-agent chat "olvida mi info personal" --yes
```

---

## Trading Operations

### Data Fetching

```bash
# Fetch market data
ai-agent chat "Fetch BTC/USDT from Binance, last 7 days, 1h"
ai-agent chat "Get ETH/USDT from Bybit, 90 days, 4h"
ai-agent chat "Fetch BTC/USD from Coinbase, 30 days, 1d"

# Different timeframes
ai-agent chat "Fetch BTC/USDT 1m data"   # 1 minute
ai-agent chat "Fetch BTC/USDT 1h data"   # 1 hour
ai-agent chat "Fetch BTC/USDT 4h data"   # 4 hours
ai-agent chat "Fetch BTC/USDT 1d data"   # 1 day
```

### Technical Indicators

```bash
# Single indicator
ai-agent chat "Calculate RSI with period 14 on BTC data"

# Multiple indicators
ai-agent chat "Add SMA 20, SMA 50, and MACD to the data"

# Bollinger Bands
ai-agent chat "Add Bollinger Bands with period 20 and 2 std dev"
```

### Strategy Generation

```bash
# Simple strategies
ai-agent chat "Create RSI strategy: buy when RSI < 30, sell when RSI > 70"

# Complex strategies
ai-agent chat "Create MACD crossover strategy with Bollinger Bands confirmation. Buy when MACD crosses above signal and price near lower band. Use 2% stop loss."

# With specific indicators
ai-agent chat "Create strategy using RSI, MACD, and EMA 200"
```

### Backtesting

```bash
# Basic backtest
ai-agent chat "Backtest RSI strategy on BTC/USDT, 180 days"

# Custom parameters
ai-agent chat "Backtest with initial capital 50000, commission 0.075%"

# Specific exchange/timeframe
ai-agent chat "Backtest on Binance, 6 months, 1h timeframe"
```

### Optimization

```bash
# Grid Search
ai-agent chat "Optimize rsi_period from 10 to 20 with step 2 using Grid Search"

# Random Search
ai-agent chat "Optimize using Random Search with 30 iterations"

# Bayesian (recommended)
ai-agent chat "Optimize rsi_period 10-20 using Bayesian, 50 iterations"

# Genetic Algorithm
ai-agent chat "Optimize using Genetic Algorithm, 40 iterations"

# Multiple parameters
ai-agent chat "Optimize rsi_period (10-20) and oversold (20-35) using Bayesian"
```

### Visualization

```bash
# Equity curve
ai-agent chat "Show equity curve for latest backtest"

# Drawdown analysis
ai-agent chat "Generate drawdown chart"

# Returns distribution
ai-agent chat "Show returns distribution"

# Trade analysis
ai-agent chat "Show trade analysis"
```

### Query Results

```bash
# Best backtests
ai-agent chat "Show best 5 backtests by Sharpe ratio"

# Strategy history
ai-agent chat "Show history for RSIMeanReversionStrategy"

# Compare strategies
ai-agent chat "Compare BTC strategies performance"
```

### Complete Workflow (One Command)

```bash
ai-agent chat "Create Bollinger Bands mean reversion strategy for BTC/USDT, backtest on 6 months Binance data, optimize period using Bayesian, show equity curve"
```

---

## Model Selection

```bash
# Fast model (general queries)
ai-agent chat "simple question" --model llama3:8b

# Code specialist
ai-agent chat "refactor code" --model deepseek-coder:33b

# Best reasoning (slower)
ai-agent chat "complex analysis" --model llama3:70b
```

---

## Useful Aliases

Add to `~/.zshrc` or `~/.bashrc`:

```bash
alias ai='ai-agent chat'
alias aiedit='ai-agent edit'
alias aisearch='ai-agent search'
alias ai-strategy='ai-agent chat "Generate trading strategy:"'
alias ai-backtest='ai-agent chat "Backtest strategy:"'
```

---

## Debug & Troubleshooting

```bash
# Verbose output
ai-agent chat "test" --verbose

# Check logs
tail -f ~/.ai-agent/logs/agent.log

# Check Ollama
ollama list
curl http://localhost:11434/api/tags

# GPU usage
watch -n 1 nvidia-smi

# Memory usage
free -h

# Database check
sqlite3 ~/.ai-agent/memory.db "SELECT * FROM decisions LIMIT 5;"
```

---

## Supported Exchanges

**Tier 1**: Binance, Coinbase Pro, Kraken, Bitfinex, Bitstamp
**Tier 2**: Bybit, OKX, KuCoin, Gate.io, Huobi, Bitget, MEXC
**Futures**: Binance Futures, Bybit, OKX, Deribit, BitMEX

```bash
ai-agent chat "List all available exchanges"
```

---

## Technical Indicators Reference

| Indicator | Parameters | Range |
|-----------|------------|-------|
| SMA | period (default: 20) | - |
| EMA | period (default: 20) | - |
| RSI | period (default: 14) | 0-100 |
| MACD | fast(12), slow(26), signal(9) | - |
| Bollinger | period(20), std_dev(2) | - |
| ATR | period (default: 14) | - |
| Stochastic | k_period(14), d_period(3) | 0-100 |
