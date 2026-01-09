"""TradLoopBacktestTool - Comprehensive backtesting using Trad-loop StrategyTrader."""

import sys
from pathlib import Path
import pandas as pd
from typing import Any, Dict, Optional
import importlib.util

from loguru import logger

from ..base import BaseTool, ToolParameter, ToolPermission, ToolResult
from ...integrations.tradloop_client import TradLoopClient

# Add Trad-loop to path
TRADLOOP_PATH = Path.home() / "code" / "Trad-loop"
if str(TRADLOOP_PATH) not in sys.path:
    sys.path.insert(0, str(TRADLOOP_PATH))


class TradLoopBacktestTool(BaseTool):
    """
    Run comprehensive backtests using Trad-loop's StrategyTrader.

    Features:
    - Load strategies from file or class
    - Realistic commission & slippage modeling
    - 30+ performance metrics (Sharpe, Sortino, Calmar, etc.)
    - Full trade log
    - Equity curve tracking
    - Drawdown analysis
    """

    name = "tradloop_backtest"
    description = "Run comprehensive backtest of trading strategy with 30+ performance metrics"
    permissions = []
    requires_confirmation = False

    parameters = [
        ToolParameter(
            name="strategy",
            type="string",
            description="Strategy to backtest: class name or file path to .py file",
            required=True
        ),
        ToolParameter(
            name="data",
            type="object",
            description="OHLCV data for backtesting (pandas DataFrame or dict)",
            required=True
        ),
        ToolParameter(
            name="symbol",
            type="string",
            description="Symbol being traded (e.g., BTC/USDT)",
            required=True
        ),
        ToolParameter(
            name="timeframe",
            type="string",
            description="Timeframe (e.g., 1h, 4h, 1d)",
            required=True
        ),
        ToolParameter(
            name="initial_capital",
            type="number",
            description="Starting capital (default: 10000)",
            required=False,
            default=10000
        ),
        ToolParameter(
            name="risk_per_trade",
            type="number",
            description="Risk per trade as percentage of capital (default: 2.0)",
            required=False,
            default=2.0
        ),
        ToolParameter(
            name="max_positions",
            type="integer",
            description="Maximum concurrent positions (default: 3)",
            required=False,
            default=3
        ),
        ToolParameter(
            name="commission",
            type="number",
            description="Commission percentage per trade (default: 0.1)",
            required=False,
            default=0.1
        ),
        ToolParameter(
            name="slippage",
            type="number",
            description="Slippage percentage (default: 0.05)",
            required=False,
            default=0.05
        ),
        ToolParameter(
            name="strategy_params",
            type="object",
            description="Strategy-specific parameters as dict (optional)",
            required=False,
            default=None
        ),
        ToolParameter(
            name="metrics_to_return",
            type="string",
            description="Metrics to return: 'all' for 30+ metrics, or 'summary' for key metrics only (default: all)",
            required=False,
            default="all"
        )
    ]

    def __init__(self, context_manager=None):
        """Initialize with context manager and TradLoop client."""
        super().__init__()
        self.context_manager = context_manager
        self.tradloop_client = TradLoopClient(mode="library")

    def validate_params(self, **kwargs) -> tuple[bool, str | None]:
        """Validate parameters."""
        # Strategy validation
        if "strategy" not in kwargs or not kwargs["strategy"]:
            return False, "strategy parameter is required"

        # Data validation
        if "data" not in kwargs:
            return False, "data parameter is required"

        data = kwargs["data"]
        if isinstance(data, dict):
            required_cols = ["open", "high", "low", "close", "volume"]
            if not all(col in data for col in required_cols):
                return False, f"data must contain: {', '.join(required_cols)}"
        elif isinstance(data, pd.DataFrame):
            required_cols = ["open", "high", "low", "close", "volume"]
            if not all(col in data.columns for col in required_cols):
                return False, f"DataFrame must have columns: {', '.join(required_cols)}"
        else:
            return False, "data must be pandas DataFrame or dict"

        # Symbol and timeframe
        if "symbol" not in kwargs or not kwargs["symbol"]:
            return False, "symbol parameter is required"

        if "timeframe" not in kwargs or not kwargs["timeframe"]:
            return False, "timeframe parameter is required"

        return True, None

    async def execute(self, **kwargs) -> ToolResult:
        """
        Run backtest.

        Returns:
            ToolResult with comprehensive backtest results
        """
        try:
            strategy_identifier = kwargs["strategy"]
            data = kwargs["data"]
            symbol = kwargs["symbol"]
            timeframe = kwargs["timeframe"]

            # Convert dict to DataFrame if needed
            if isinstance(data, dict):
                df = pd.DataFrame(data)
            else:
                df = data.copy()

            logger.info(f"Running backtest for strategy: {strategy_identifier}")

            # Load strategy class
            strategy_class = self._load_strategy(strategy_identifier)

            if strategy_class is None:
                return ToolResult(
                    success=False,
                    error=f"Failed to load strategy: {strategy_identifier}",
                    output=None
                )

            # Build config
            config = {
                "symbol": symbol,
                "timeframe": timeframe,
                "initial_capital": kwargs.get("initial_capital", 10000),
                "risk_per_trade": kwargs.get("risk_per_trade", 2.0),
                "max_positions": kwargs.get("max_positions", 3),
                "commission": kwargs.get("commission", 0.1),
                "slippage": kwargs.get("slippage", 0.05)
            }

            # Get strategy parameters
            strategy_params = kwargs.get("strategy_params")

            # Run backtest via TradLoopClient
            backtest_result = await self.tradloop_client.run_backtest(
                strategy_class=strategy_class,
                data=df,
                config=config,
                strategy_params=strategy_params
            )

            # Format output based on metrics_to_return
            metrics_level = kwargs.get("metrics_to_return", "all")

            if metrics_level == "summary":
                output = {
                    "summary": backtest_result["summary"],
                    "execution_mode": backtest_result["execution_mode"]
                }
            else:  # all
                output = backtest_result

            # Save to database if context manager available
            if self.context_manager and self.context_manager.current_project_db:
                try:
                    db = self.context_manager.current_project_db
                    project_id = self.context_manager.current_project.id if self.context_manager.current_project else 1

                    # Try to find strategy in database
                    strategy_record = None
                    if "/" not in strategy_identifier and "\\" not in strategy_identifier:
                        # It's a class name, try to find in DB
                        strategy_record = db.get_strategy_by_name(project_id, strategy_identifier)

                    strategy_id = strategy_record.id if strategy_record else None

                    # If strategy not found, we can still save the backtest without strategy_id
                    # But let's skip for now if no strategy_id
                    if strategy_id:
                        # Parse dates from data or use current time
                        from datetime import datetime
                        summary = backtest_result["summary"]

                        # Save backtest to database
                        db.save_backtest(
                            project_id=project_id,
                            strategy_id=strategy_id,
                            symbol=symbol,
                            exchange="unknown",  # TODO: extract from data_source
                            timeframe=timeframe,
                            start_date=datetime.now(),  # TODO: extract from data
                            end_date=datetime.now(),
                            initial_capital=config.get("initial_capital", 10000),
                            final_capital=summary.get("final_capital", 10000),
                            total_return_pct=summary.get("total_return_pct", 0),
                            max_drawdown_pct=summary.get("max_drawdown_pct", 0),
                            win_rate=summary.get("win_rate", 0),
                            total_trades=summary.get("total_trades", 0),
                            winning_trades=summary.get("winning_trades", 0),
                            losing_trades=summary.get("losing_trades", 0),
                            detailed_metrics=backtest_result.get("detailed_metrics", {}),
                            trades=backtest_result.get("trades", []),
                            equity_curve=backtest_result.get("equity_curve", []),
                            execution_mode=backtest_result["execution_mode"],
                            config=config,
                            sharpe_ratio=summary.get("sharpe_ratio"),
                            sortino_ratio=summary.get("sortino_ratio"),
                            calmar_ratio=summary.get("calmar_ratio"),
                            profit_factor=summary.get("profit_factor"),
                            avg_win=summary.get("avg_win"),
                            avg_loss=summary.get("avg_loss"),
                            strategy_params=strategy_params
                        )
                        logger.info(f"✅ Backtest saved to database (strategy_id={strategy_id})")
                    else:
                        logger.debug("Strategy not found in DB, skipping backtest save")
                except Exception as e:
                    logger.warning(f"Failed to save backtest to database: {e}")

            logger.info(
                f"Backtest complete: "
                f"Return={backtest_result['summary']['total_return_pct']:.2f}%, "
                f"Sharpe={backtest_result['summary']['sharpe_ratio']:.2f}, "
                f"Trades={backtest_result['summary']['total_trades']}"
            )

            return ToolResult(
                success=True,
                output=output,
                metadata={
                    "strategy": strategy_identifier,
                    "symbol": symbol,
                    "timeframe": timeframe,
                    "execution_mode": backtest_result["execution_mode"],
                    "data_source": "Trad-loop StrategyTrader"
                }
            )

        except Exception as e:
            logger.error(f"Error running backtest: {e}")
            import traceback
            traceback.print_exc()
            return ToolResult(
                success=False,
                error=f"Backtest failed: {str(e)}",
                output=None
            )

    def _load_strategy(self, strategy_identifier: str) -> Optional[Any]:
        """
        Load strategy class from file path or class name.

        Args:
            strategy_identifier: File path or class name

        Returns:
            Strategy class or None if failed
        """
        try:
            # Check if it's a file path
            if "/" in strategy_identifier or "\\" in strategy_identifier:
                return self._load_strategy_from_file(strategy_identifier)

            # Try to load from Trad-loop examples
            return self._load_strategy_from_tradloop(strategy_identifier)

        except Exception as e:
            logger.error(f"Failed to load strategy: {e}")
            return None

    def _load_strategy_from_file(self, file_path: str) -> Optional[Any]:
        """Load strategy from Python file."""
        try:
            path = Path(file_path)
            if not path.exists():
                logger.error(f"Strategy file not found: {file_path}")
                return None

            # Load module from file
            spec = importlib.util.spec_from_file_location("custom_strategy", path)
            if spec and spec.loader:
                module = importlib.util.module_from_spec(spec)
                spec.loader.exec_module(module)

                # Find TradingStrategy subclass
                from StrategyTrader.src.strategy import TradingStrategy

                for attr_name in dir(module):
                    attr = getattr(module, attr_name)
                    if (isinstance(attr, type) and
                        issubclass(attr, TradingStrategy) and
                        attr is not TradingStrategy):
                        logger.info(f"Loaded strategy class: {attr.__name__} from {file_path}")
                        return attr

                logger.error(f"No TradingStrategy subclass found in {file_path}")
                return None

        except Exception as e:
            logger.error(f"Error loading strategy from file: {e}")
            return None

    def _load_strategy_from_tradloop(self, class_name: str) -> Optional[Any]:
        """Load strategy from Trad-loop examples."""
        try:
            # Try to import from StrategyTrader examples
            from StrategyTrader.src.strategy import MovingAverageCrossoverStrategy

            # Map common names to classes
            strategy_map = {
                "movingaveragecrossover": MovingAverageCrossoverStrategy,
                "macrossover": MovingAverageCrossoverStrategy,
                "ma_crossover": MovingAverageCrossoverStrategy,
            }

            normalized_name = class_name.lower().replace("_", "").replace("-", "")
            strategy_class = strategy_map.get(normalized_name)

            if strategy_class:
                logger.info(f"Loaded strategy: {strategy_class.__name__}")
                return strategy_class

            logger.warning(f"Strategy not found: {class_name}. Available: {list(strategy_map.keys())}")
            return None

        except Exception as e:
            logger.error(f"Error loading strategy from Trad-loop: {e}")
            return None
