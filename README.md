# LAUREN AI Agent

> **Local AI Agent powered by Ollama for code editing, system management, and algorithmic trading**

LAUREN AI is a comprehensive AI agent that runs 100% locally, specializing in software development, system automation, and algorithmic trading strategy development.

## Features

- **Natural Language Interface**: Control everything through conversational commands
- **Code Operations**: Edit, analyze, search, and refactor code
- **Trading Integration**: Strategy generation, backtesting, and optimization via Trad-loop
- **Persistent Memory**: Remembers project decisions and user preferences
- **100% Local & Private**: No external API calls

## Quick Start

### Prerequisites

- Python 3.12+
- [Ollama](https://ollama.com/) installed and running
- Git and ripgrep (recommended)

```bash
# Verify Python version
python3 --version

# Install Ollama
curl -fsSL https://ollama.com/install.sh | sh
ollama serve
ollama pull llama3:8b
ollama pull deepseek-coder:33b

# System tools (Ubuntu/Debian)
sudo apt install ripgrep git
```

### Installation

```bash
# Clone the repository
git clone https://github.com/Pliperkiller/lauren-ai.git
cd lauren-ai

# Install in development mode
pip install -e .

# Verify installation
ai-agent doctor
```

### Configuration

Copy the example environment file and adjust as needed:

```bash
cp .env.example .env
```

Edit `.env` with your preferred settings:

```bash
OLLAMA_BASE_URL=http://localhost:11434
DEFAULT_MODEL=llama3:8b
CODE_MODEL=deepseek-coder:33b
STRATEGY_MODEL=deepseek-coder:33b
FAST_MODEL=llama3:8b
LOG_LEVEL=INFO
AUTO_APPROVE=false
MAX_CONTEXT_TOKENS=4096
```

### Basic Usage

```bash
# Interactive chat
ai-agent chat --interactive

# Single command
ai-agent chat "What does main.py do?"

# Edit code
ai-agent edit server.py "Add rate limiting"

# Search code
ai-agent search "class.*Tool" --pattern "*.py"
```

## Available Tools (21)

| Category | Tools |
|----------|-------|
| **File Operations** | file_read, file_write, file_edit, glob, grep, find_and_replace, rename_file, delete_file, list_directory, create_directory, get_file_info |
| **Trading** | tradloop_data, tradloop_indicator, tradloop_backtest, tradloop_optimize, tradloop_visualize, tradloop_strategy_generator |
| **Memory** | save_decision, recall_decisions, search_memory |

## Project Structure

```
lauren-ai/
├── src/
│   ├── cli/main.py              # CLI interface
│   ├── agent/orchestrator.py    # Main orchestrator (ReAct pattern)
│   ├── llm/                     # Ollama integration
│   ├── tools/                   # All 21 tools
│   │   └── tradloop_tools/      # Trading tools suite
│   ├── memory/                  # Database & persistence
│   ├── context/                 # Project context management
│   ├── integrations/            # Trad-loop bridge
│   └── generators/              # Strategy code generation
├── migrations/                  # Database migrations
├── config/                      # Configuration files
├── pyproject.toml              # Project dependencies
├── .env.example                # Environment template
└── docs/
    ├── DEVELOPER_GUIDE.md      # Architecture & development guide
    ├── COMMAND_CHEATSHEET.md   # Quick reference
    └── TESTING_CHECKLIST.md    # Testing procedures
```

## Memory System

LAUREN AI uses visual markers to indicate memory context:

| Marker | Meaning |
|--------|---------|
| `(+)` | Project memory save/show |
| `(*)` | Global profile save/show |
| `(-)` | Project memory delete |
| `(/)` | Global profile delete |
| `(m)` | Response from general memory |
| `(p)` | Response from project memory |

## Trading Capabilities

- **100+ Exchanges** via CCXT (Binance, Bybit, OKX, Coinbase, Kraken, etc.)
- **7 Technical Indicators**: RSI, MACD, SMA, EMA, Bollinger Bands, ATR, Stochastic
- **4 Optimization Algorithms**: Grid Search, Random Search, Bayesian, Genetic
- **30+ Performance Metrics**: Sharpe, Sortino, Max Drawdown, Win Rate, etc.

### Trading Workflow

```bash
# Complete workflow in natural language
ai-agent chat "Create a Bollinger Bands strategy for BTC/USDT, backtest on 6 months of Binance data, optimize using Bayesian"

# Step by step approach
ai-agent chat "Create RSI strategy: buy < 30, sell > 70"
ai-agent chat "Fetch BTC/USDT from Binance, 180 days, 1h"
ai-agent chat "Backtest the strategy"
ai-agent chat "Optimize rsi_period 10-20 using Bayesian"
```

## Documentation

- [Developer Guide](DEVELOPER_GUIDE.md) - Architecture, adding tools, debugging
- [Command Cheatsheet](COMMAND_CHEATSHEET.md) - Quick reference for all commands
- [Testing Checklist](TESTING_CHECKLIST.md) - Comprehensive testing procedures

## Troubleshooting

```bash
# Check Ollama status
curl http://localhost:11434/api/tags
ollama list

# Use verbose mode for debugging
ai-agent chat "test" --verbose

# Check logs
tail -f ~/.ai-agent/logs/agent.log

# Reinitialize database
rm ~/.ai-agent/memory.db
ai-agent chat "Initialize database"
```

## Data Locations

```
~/.ai-agent/
├── logs/agent.log       # Application logs (10MB rotation, 7 days retention)
├── strategies/          # Generated trading strategies
├── visualizations/      # Generated charts
├── vectordb/            # ChromaDB embeddings
└── memory.db            # SQLite database
```

## Requirements

### System Requirements
- Python 3.12 or higher
- 8GB+ RAM (for running local LLMs)
- Ollama with at least one model installed

### Recommended Models
- `llama3:8b` - Fast, general purpose
- `deepseek-coder:33b` - Code generation and analysis
- `qwen2.5:14b-instruct` - Balanced performance

## Contributing

Contributions are welcome! Please feel free to submit a Pull Request.

1. Fork the repository
2. Create your feature branch (`git checkout -b feature/amazing-feature`)
3. Commit your changes (`git commit -m 'Add amazing feature'`)
4. Push to the branch (`git push origin feature/amazing-feature`)
5. Open a Pull Request

## License

This project is licensed under the MIT License - see the [LICENSE](LICENSE) file for details.

---

**Version**: 0.1.0
