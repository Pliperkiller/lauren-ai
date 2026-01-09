"""TradLoopOptimizeTool - Strategy parameter optimization (Phase 3)."""

import pandas as pd
from pathlib import Path
import importlib.util
from typing import Any

from loguru import logger

from ..base import BaseTool, ToolParameter, ToolPermission, ToolResult
from ...integrations.tradloop_client import TradLoopClient


class TradLoopOptimizeTool(BaseTool):
    """
    Optimize strategy parameters using multiple algorithms.

    Methods:
    - Grid Search: Test all parameter combinations
    - Random Search: Test N random combinations
    - Bayesian Optimization: Intelligent search using Gaussian Process
    - Genetic Algorithm: Evolve parameters using selection, crossover, mutation
    """

    name = "tradloop_optimize"
    description = "Optimize strategy parameters using Grid Search, Random Search, Bayesian, or Genetic algorithms"
    permissions = []
    requires_confirmation = False

    parameters = [
        ToolParameter(
            name="strategy",
            type="string",
            description="Strategy to optimize (class name or file path to .py file)",
            required=True
        ),
        ToolParameter(
            name="data_source",
            type="string",
            description="Data source: 'exchange:symbol:timeframe:days_back' or file path",
            required=True
        ),
        ToolParameter(
            name="parameter_space",
            type="object",
            description="Parameters to optimize with ranges. Example: {'rsi_period': {'type': 'int', 'low': 10, 'high': 20, 'step': 2}}",
            required=True
        ),
        ToolParameter(
            name="optimization_method",
            type="string",
            description="Method: grid_search, random_search, bayesian, genetic",
            required=True
        ),
        ToolParameter(
            name="objective_metric",
            type="string",
            description="Metric to optimize: sharpe_ratio, total_return_pct, profit_factor, etc. (default: sharpe_ratio)",
            required=False,
            default="sharpe_ratio"
        ),
        ToolParameter(
            name="n_iterations",
            type="integer",
            description="Number of iterations for random/bayesian/genetic (default: 50)",
            required=False,
            default=50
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
            description="Risk per trade percentage (default: 2.0)",
            required=False,
            default=2.0
        )
    ]

    def __init__(self, context_manager=None):
        """Initialize optimization tool."""
        super().__init__()
        self.context_manager = context_manager
        self.tradloop_client = TradLoopClient(mode="library")

    def validate_params(self, **kwargs) -> tuple[bool, str | None]:
        """Validate parameters."""
        # Check strategy
        if "strategy" not in kwargs or not kwargs["strategy"]:
            return False, "strategy parameter is required"

        # Check data_source
        if "data_source" not in kwargs or not kwargs["data_source"]:
            return False, "data_source parameter is required"

        # Check parameter_space
        if "parameter_space" not in kwargs or not kwargs["parameter_space"]:
            return False, "parameter_space parameter is required"

        param_space = kwargs["parameter_space"]
        if not isinstance(param_space, dict):
            return False, "parameter_space must be a dict"

        # Validate each parameter definition
        for param_name, param_config in param_space.items():
            if "type" not in param_config:
                return False, f"parameter_space[{param_name}] must have 'type' field"

            if param_config["type"] in ["int", "float"]:
                if "low" not in param_config or "high" not in param_config:
                    return False, f"parameter_space[{param_name}] must have 'low' and 'high' fields"

        # Check optimization_method
        valid_methods = ["grid_search", "random_search", "bayesian", "genetic"]
        method = kwargs.get("optimization_method", "").lower()

        if method not in valid_methods:
            return False, f"optimization_method must be one of: {', '.join(valid_methods)}"

        return True, None

    async def execute(self, **kwargs) -> ToolResult:
        """
        Execute optimization.

        Returns:
            ToolResult with:
                - best_parameters: Dict with optimal values
                - best_score: Best objective metric value
                - total_evaluations: Number of backtests run
                - convergence_curve: List of scores over time
                - top_10_results: Top 10 parameter combinations
        """
        try:
            strategy_identifier = kwargs["strategy"]
            data_source = kwargs["data_source"]
            param_space = kwargs["parameter_space"]
            method = kwargs["optimization_method"].lower()
            objective_metric = kwargs.get("objective_metric", "sharpe_ratio")
            n_iterations = kwargs.get("n_iterations", 50)

            logger.info(
                f"Starting optimization: strategy={strategy_identifier}, "
                f"method={method}, metric={objective_metric}"
            )

            # Load strategy class
            strategy_class = self._load_strategy(strategy_identifier)

            if strategy_class is None:
                return ToolResult(
                    success=False,
                    error=f"Failed to load strategy: {strategy_identifier}",
                    output=None
                )

            # Load data
            data = await self._load_data(data_source)

            if data is None:
                return ToolResult(
                    success=False,
                    error=f"Failed to load data from: {data_source}",
                    output=None
                )

            # Build config
            config = {
                "symbol": self._extract_symbol(data_source),
                "timeframe": self._extract_timeframe(data_source),
                "initial_capital": kwargs.get("initial_capital", 10000),
                "risk_per_trade": kwargs.get("risk_per_trade", 2.0),
                "max_positions": kwargs.get("max_positions", 3),
                "commission": kwargs.get("commission", 0.1),
                "slippage": kwargs.get("slippage", 0.05)
            }

            # Run optimization
            result = await self.tradloop_client.optimize_strategy(
                strategy_class=strategy_class,
                data=data,
                param_space=param_space,
                method=method,
                config=config,
                objective_metric=objective_metric,
                n_iterations=n_iterations
            )

            # Save to database if context manager available
            if self.context_manager and self.context_manager.current_project_db:
                try:
                    db = self.context_manager.current_project_db
                    project_id = self.context_manager.current_project.id if self.context_manager.current_project else 1

                    # Try to find strategy in database
                    strategy_record = None
                    if "/" not in strategy_identifier and "\\" not in strategy_identifier:
                        strategy_record = db.get_strategy_by_name(project_id, strategy_identifier)

                    strategy_id = strategy_record.id if strategy_record else None

                    if strategy_id:
                        # Extract symbol and exchange from data_source
                        parts = data_source.split(":")
                        symbol = parts[1] if len(parts) >= 2 else "UNKNOWN"
                        exchange = parts[0] if len(parts) >= 1 else "UNKNOWN"
                        timeframe = parts[2] if len(parts) >= 3 else "1h"

                        # Save optimization to database
                        db.save_optimization(
                            project_id=project_id,
                            strategy_id=strategy_id,
                            optimization_method=method,
                            objective_metric=objective_metric,
                            parameter_space=param_space,
                            best_parameters=result["best_parameters"],
                            best_score=result["best_score"],
                            total_evaluations=result["total_evaluations"],
                            symbol=symbol,
                            exchange=exchange,
                            timeframe=timeframe,
                            execution_mode=result["execution_mode"],
                            convergence_curve=result.get("convergence_curve"),
                            top_10_results=result.get("top_10_results"),
                            execution_time_seconds=result.get("execution_time_seconds")
                        )
                        logger.info(f"✅ Optimization saved to database (strategy_id={strategy_id})")
                    else:
                        logger.debug("Strategy not found in DB, skipping optimization save")
                except Exception as e:
                    logger.warning(f"Failed to save optimization to database: {e}")

            logger.info(
                f"✅ Optimization complete: best_score={result['best_score']:.4f}, "
                f"evaluations={result['total_evaluations']}, "
                f"time={result['execution_time_seconds']:.1f}s"
            )

            return ToolResult(
                success=True,
                output={
                    "best_parameters": result["best_parameters"],
                    "best_score": result["best_score"],
                    "total_evaluations": result["total_evaluations"],
                    "convergence_curve": result["convergence_curve"],
                    "top_10_results": result["top_10_results"][:5],  # Top 5 for display
                    "execution_time_seconds": result["execution_time_seconds"],
                    "method": method,
                    "objective_metric": objective_metric
                },
                metadata={
                    "strategy": strategy_identifier,
                    "method": method,
                    "metric": objective_metric,
                    "execution_mode": result["execution_mode"]
                }
            )

        except Exception as e:
            logger.error(f"Error running optimization: {e}")
            import traceback
            traceback.print_exc()
            return ToolResult(
                success=False,
                error=f"Optimization failed: {str(e)}",
                output=None
            )

    def _load_strategy(self, strategy_identifier: str) -> Any:
        """Load strategy class from file path or name."""
        try:
            # Check if it's a file path
            if "/" in strategy_identifier or "\\" in strategy_identifier:
                return self._load_strategy_from_file(strategy_identifier)

            # Try to load from Trad-loop examples
            from StrategyTrader.src.strategy import MovingAverageCrossoverStrategy

            strategy_map = {
                "movingaveragecrossover": MovingAverageCrossoverStrategy,
                "macrossover": MovingAverageCrossoverStrategy,
            }

            normalized_name = strategy_identifier.lower().replace("_", "").replace("-", "")
            return strategy_map.get(normalized_name)

        except Exception as e:
            logger.error(f"Failed to load strategy: {e}")
            return None

    def _load_strategy_from_file(self, file_path: str) -> Any:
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

        except Exception as e:
            logger.error(f"Error loading strategy from file: {e}")
            return None

    async def _load_data(self, data_source: str) -> pd.DataFrame:
        """Load data from source."""
        # Parse data source: exchange:symbol:timeframe:days_back
        parts = data_source.split(":")

        if len(parts) == 4:
            exchange, symbol, timeframe, days_back = parts
            from datetime import datetime, timedelta

            end_date = datetime.now()
            start_date = end_date - timedelta(days=int(days_back))

            result = await self.tradloop_client.get_market_data(
                exchange=exchange,
                symbol=symbol,
                timeframe=timeframe,
                start_date=start_date,
                end_date=end_date
            )

            return result["data"]
        else:
            # Try to load from file
            return pd.read_csv(data_source)

    def _extract_symbol(self, data_source: str) -> str:
        """Extract symbol from data source."""
        parts = data_source.split(":")
        return parts[1] if len(parts) >= 2 else "UNKNOWN"

    def _extract_timeframe(self, data_source: str) -> str:
        """Extract timeframe from data source."""
        parts = data_source.split(":")
        return parts[2] if len(parts) >= 3 else "1h"
