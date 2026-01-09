"""
TradLoopClient - Core bridge between LAUREN AI and Trad-loop system.

This client wraps Trad-loop's DataExtractor and StrategyTrader modules,
providing async interfaces and automatic mode switching (library/API).
"""

import sys
import asyncio
from pathlib import Path
from typing import Any, Dict, List, Optional, Union
from datetime import datetime
import pandas as pd

from loguru import logger

# Add Trad-loop to Python path
TRADLOOP_PATH = Path.home() / "code" / "Trad-loop"
if str(TRADLOOP_PATH) not in sys.path:
    sys.path.insert(0, str(TRADLOOP_PATH))


class TradLoopClient:
    """
    Client for interacting with Trad-loop system.

    Provides unified interface for:
    - Data extraction (multiple exchanges)
    - Strategy backtesting
    - Parameter optimization
    - Performance analysis
    - Visualization

    Supports two execution modes:
    - Library: Direct Python imports (fast, < 5s operations)
    - API: Remote execution (long-running operations)
    """

    # Threshold for auto-switching to API mode
    AUTO_API_THRESHOLD_EVALUATIONS = 100

    def __init__(self, mode: str = "library"):
        """
        Initialize TradLoop client.

        Args:
            mode: Execution mode ("library" or "api")
        """
        self.mode = mode
        self._data_extractor = None
        self._strategy_trader_loaded = False
        self._cache: Dict[str, Any] = {}

        logger.info(f"Initialized TradLoopClient in {mode} mode")

    # ==================== DATA EXTRACTION ====================

    async def get_market_data(
        self,
        exchange: str,
        symbol: str,
        timeframe: str,
        start_date: Union[str, datetime],
        end_date: Union[str, datetime],
        market_type: str = "SPOT"
    ) -> Dict[str, Any]:
        """
        Fetch market data from any exchange.

        Args:
            exchange: Exchange name (Binance, Kraken, CCXT, etc.)
            symbol: Trading pair (BTC/USDT, AAPL, etc.)
            timeframe: Candle timeframe (1m, 5m, 1h, 4h, 1d, etc.)
            start_date: Start date (str or datetime)
            end_date: End date (str or datetime)
            market_type: Market type (SPOT, FUTURES, MARGIN)

        Returns:
            Dictionary with:
                - data: pandas DataFrame with OHLCV data
                - candle_count: Number of candles
                - exchange: Exchange used
                - symbol: Symbol fetched
                - timeframe: Timeframe used
                - date_range: [start, end]
                - data_quality_score: Quality metric (0-1)
                - missing_candles: Count of missing data points
        """
        if self.mode == "library":
            return await self._get_market_data_library(
                exchange, symbol, timeframe, start_date, end_date, market_type
            )
        else:
            return await self._get_market_data_api(
                exchange, symbol, timeframe, start_date, end_date, market_type
            )

    async def _get_market_data_library(
        self,
        exchange: str,
        symbol: str,
        timeframe: str,
        start_date: Union[str, datetime],
        end_date: Union[str, datetime],
        market_type: str
    ) -> Dict[str, Any]:
        """Fetch data using library imports."""
        try:
            # Lazy import DataExtractor modules
            if self._data_extractor is None:
                from DataExtractor.src.application.services import DataExtractionService
                from DataExtractor.src.domain import MarketConfig, MarketType, Timeframe

                self._data_extractor = DataExtractionService()
                self._market_type_enum = MarketType
                self._timeframe_enum = Timeframe

                logger.debug("Loaded DataExtractor modules")

            # Convert string dates to datetime
            if isinstance(start_date, str):
                start_date = datetime.fromisoformat(start_date.replace('Z', '+00:00'))
            if isinstance(end_date, str):
                end_date = datetime.fromisoformat(end_date.replace('Z', '+00:00'))

            # Map market type string to enum
            market_type_map = {
                "SPOT": self._market_type_enum.SPOT,
                "FUTURES": self._market_type_enum.FUTURES,
                "MARGIN": self._market_type_enum.MARGIN,
            }
            market_type_enum = market_type_map.get(market_type.upper(), self._market_type_enum.SPOT)

            # Map timeframe string to enum
            timeframe_map = {
                "1m": self._timeframe_enum.M1,
                "5m": self._timeframe_enum.M5,
                "15m": self._timeframe_enum.M15,
                "30m": self._timeframe_enum.M30,
                "1h": self._timeframe_enum.H1,
                "2h": self._timeframe_enum.H2,
                "4h": self._timeframe_enum.H4,
                "1d": self._timeframe_enum.D1,
                "1w": self._timeframe_enum.W1,
                "1M": self._timeframe_enum.MN1,
            }
            timeframe_enum = timeframe_map.get(timeframe.lower(), self._timeframe_enum.H1)

            # Create MarketConfig
            from DataExtractor.src.domain import MarketConfig
            config = MarketConfig(
                exchange=exchange,
                symbol=symbol,
                timeframe=timeframe_enum,
                start_date=start_date,
                end_date=end_date,
                market_type=market_type_enum,
                output_path=None  # We'll work with data in memory
            )

            # Fetch data
            logger.info(f"Fetching {symbol} from {exchange} ({timeframe}, {start_date} to {end_date})")

            # Run sync method in executor to avoid blocking
            loop = asyncio.get_event_loop()
            success, message = await loop.run_in_executor(
                None,
                self._data_extractor.extract_market_data,
                config
            )

            if not success:
                raise Exception(f"Data extraction failed: {message}")

            # Get candles from extractor
            candles = self._data_extractor._last_extracted_candles  # Access internal state

            # Convert candles to DataFrame
            df = pd.DataFrame([
                {
                    "timestamp": c.timestamp,
                    "open": c.open,
                    "high": c.high,
                    "low": c.low,
                    "close": c.close,
                    "volume": c.volume
                }
                for c in candles
            ])

            df.set_index("timestamp", inplace=True)

            # Calculate data quality score
            expected_candles = self._calculate_expected_candles(start_date, end_date, timeframe)
            actual_candles = len(df)
            data_quality_score = min(1.0, actual_candles / expected_candles if expected_candles > 0 else 1.0)
            missing_candles = max(0, expected_candles - actual_candles)

            logger.info(f"Fetched {actual_candles} candles (quality: {data_quality_score:.2%})")

            return {
                "data": df,
                "candle_count": actual_candles,
                "exchange": exchange,
                "symbol": symbol,
                "timeframe": timeframe,
                "date_range": [start_date.isoformat(), end_date.isoformat()],
                "data_quality_score": data_quality_score,
                "missing_candles": missing_candles
            }

        except Exception as e:
            logger.error(f"Error fetching market data: {e}")
            raise

    async def _get_market_data_api(
        self,
        exchange: str,
        symbol: str,
        timeframe: str,
        start_date: Union[str, datetime],
        end_date: Union[str, datetime],
        market_type: str
    ) -> Dict[str, Any]:
        """Fetch data via API (not yet implemented)."""
        raise NotImplementedError("API mode not yet implemented. Use 'library' mode.")

    def _calculate_expected_candles(
        self,
        start_date: datetime,
        end_date: datetime,
        timeframe: str
    ) -> int:
        """Calculate expected number of candles based on date range and timeframe."""
        delta = end_date - start_date
        total_minutes = delta.total_seconds() / 60

        timeframe_minutes = {
            "1m": 1, "5m": 5, "15m": 15, "30m": 30,
            "1h": 60, "2h": 120, "4h": 240,
            "1d": 1440, "1w": 10080, "1M": 43200
        }

        minutes_per_candle = timeframe_minutes.get(timeframe.lower(), 60)
        return int(total_minutes / minutes_per_candle)

    # ==================== BACKTESTING ====================

    async def run_backtest(
        self,
        strategy_class: Any,
        data: pd.DataFrame,
        config: Dict[str, Any],
        strategy_params: Optional[Dict[str, Any]] = None
    ) -> Dict[str, Any]:
        """
        Run backtest using StrategyTrader.

        Args:
            strategy_class: TradingStrategy subclass
            data: OHLCV DataFrame
            config: StrategyConfig dict with:
                - symbol: str
                - timeframe: str
                - initial_capital: float
                - risk_per_trade: float (%)
                - max_positions: int
                - commission: float (%)
                - slippage: float (%)
            strategy_params: Strategy-specific parameters

        Returns:
            Dictionary with:
                - summary: Key metrics (sharpe, drawdown, win_rate, etc.)
                - detailed_metrics: All 30+ metrics
                - trades: List of all trades
                - equity_curve: Array of capital over time
                - execution_mode: "library" or "api"
        """
        try:
            # Lazy load StrategyTrader
            if not self._strategy_trader_loaded:
                from StrategyTrader.src.strategy import StrategyConfig
                from StrategyTrader.src.performance_analyzer_impl import PerformanceAnalyzerImpl

                self._strategy_config_class = StrategyConfig
                self._performance_analyzer_class = PerformanceAnalyzerImpl
                self._strategy_trader_loaded = True

                logger.debug("Loaded StrategyTrader modules")

            # Create StrategyConfig
            strategy_config = self._strategy_config_class(
                symbol=config.get("symbol", "BTC/USDT"),
                timeframe=config.get("timeframe", "1h"),
                initial_capital=config.get("initial_capital", 10000.0),
                risk_per_trade=config.get("risk_per_trade", 2.0),
                max_positions=config.get("max_positions", 3),
                commission=config.get("commission", 0.1),
                slippage=config.get("slippage", 0.05)
            )

            # Instantiate strategy
            if strategy_params:
                strategy = strategy_class(strategy_config, **strategy_params)
            else:
                strategy = strategy_class(strategy_config)

            # Load data
            strategy.load_data(data)

            # Run backtest
            logger.info(f"Running backtest for {strategy.__class__.__name__}")

            loop = asyncio.get_event_loop()
            await loop.run_in_executor(None, strategy.backtest)

            # Get performance metrics
            metrics = strategy.get_performance_metrics()

            # Format response
            return {
                "summary": {
                    "total_return_pct": metrics.get("total_return_pct", 0.0),
                    "sharpe_ratio": metrics.get("sharpe_ratio", 0.0),
                    "max_drawdown_pct": metrics.get("max_drawdown_pct", 0.0),
                    "win_rate": metrics.get("win_rate", 0.0),
                    "profit_factor": metrics.get("profit_factor", 0.0),
                    "total_trades": metrics.get("total_trades", 0)
                },
                "detailed_metrics": metrics,
                "trades": strategy.trades,
                "equity_curve": strategy.equity_curve,
                "execution_mode": "library"
            }

        except Exception as e:
            logger.error(f"Error running backtest: {e}")
            raise

    # ==================== OPTIMIZATION ====================

    async def optimize_strategy(
        self,
        strategy_class: Any,
        data: pd.DataFrame,
        param_space: Dict[str, Dict[str, Any]],
        method: str,
        config: Dict[str, Any],
        objective_metric: str = "sharpe_ratio",
        n_iterations: int = 50
    ) -> Dict[str, Any]:
        """
        Optimize strategy parameters.

        Args:
            strategy_class: TradingStrategy subclass
            data: OHLCV DataFrame
            param_space: Dict of parameters to optimize
                Example: {"fast_period": {"type": "int", "low": 5, "high": 20, "step": 5}}
            method: Optimization method (grid_search, random_search, bayesian, genetic)
            config: StrategyConfig dict (symbol, timeframe, capital, etc.)
            objective_metric: Metric to optimize (sharpe_ratio, total_return_pct, etc.)
            n_iterations: Number of iterations (for random/bayesian/genetic)

        Returns:
            Dictionary with:
                - best_parameters: Dict with optimal values
                - best_score: Best objective metric value
                - total_evaluations: Number of backtests run
                - convergence_curve: List of scores over time
                - top_10_results: Top 10 parameter combinations
                - execution_mode: "library" or "api"
        """
        import time
        start_time = time.time()

        # Estimate total evaluations
        total_evals = self._estimate_evaluations(param_space, method, n_iterations)

        # Auto-switch to API if too many evaluations
        execution_mode = self.mode
        if total_evals > self.AUTO_API_THRESHOLD_EVALUATIONS and self.mode == "library":
            logger.warning(
                f"Optimization requires {total_evals} evaluations. "
                f"Consider using API mode for better performance."
            )

        logger.info(
            f"Starting optimization: method={method}, "
            f"metric={objective_metric}, estimated_evals={total_evals}"
        )

        # Call appropriate optimization method
        if method == "grid_search":
            result = await self._optimize_grid_search(
                strategy_class, data, param_space, config, objective_metric
            )
        elif method == "random_search":
            result = await self._optimize_random_search(
                strategy_class, data, param_space, config, objective_metric, n_iterations
            )
        elif method == "bayesian":
            result = await self._optimize_bayesian(
                strategy_class, data, param_space, config, objective_metric, n_iterations
            )
        elif method == "genetic":
            result = await self._optimize_genetic(
                strategy_class, data, param_space, config, objective_metric, n_iterations
            )
        else:
            raise ValueError(f"Unknown optimization method: {method}")

        execution_time = time.time() - start_time

        result["execution_mode"] = execution_mode
        result["execution_time_seconds"] = execution_time

        logger.info(
            f"Optimization complete: best_score={result['best_score']:.4f}, "
            f"evaluations={result['total_evaluations']}, time={execution_time:.1f}s"
        )

        return result

    def _estimate_evaluations(
        self,
        param_space: Dict[str, Dict[str, Any]],
        method: str,
        n_iterations: int
    ) -> int:
        """Estimate total number of evaluations for optimization."""
        if method == "grid_search":
            total = 1
            for param_config in param_space.values():
                if param_config["type"] == "int":
                    low, high, step = param_config["low"], param_config["high"], param_config.get("step", 1)
                    total *= len(range(low, high + 1, step))
                elif param_config["type"] == "float":
                    low, high, step = param_config["low"], param_config["high"], param_config.get("step", 0.1)
                    total *= int((high - low) / step) + 1
            return total
        else:
            # Random, Bayesian, Genetic use n_iterations
            return n_iterations

    async def _optimize_grid_search(
        self,
        strategy_class: Any,
        data: pd.DataFrame,
        param_space: Dict[str, Dict[str, Any]],
        config: Dict[str, Any],
        objective_metric: str
    ) -> Dict[str, Any]:
        """Grid search optimization - test all parameter combinations."""
        import itertools

        # Generate all parameter combinations
        param_names = list(param_space.keys())
        param_values = []

        for param_name, param_config in param_space.items():
            if param_config["type"] == "int":
                low, high = param_config["low"], param_config["high"]
                step = param_config.get("step", 1)
                values = list(range(low, high + 1, step))
            elif param_config["type"] == "float":
                low, high = param_config["low"], param_config["high"]
                step = param_config.get("step", 0.1)
                values = [low + i * step for i in range(int((high - low) / step) + 1)]
            else:
                values = param_config.get("values", [])

            param_values.append(values)

        # Create all combinations
        all_combinations = list(itertools.product(*param_values))
        total_evals = len(all_combinations)

        logger.info(f"Grid search: {total_evals} combinations to evaluate")

        # Evaluate all combinations
        results = []
        convergence_curve = []
        best_score = float("-inf")

        for i, combination in enumerate(all_combinations):
            params = dict(zip(param_names, combination))

            # Run backtest with these parameters
            backtest_result = await self.run_backtest(
                strategy_class=strategy_class,
                data=data,
                config=config,
                strategy_params=params
            )

            score = backtest_result["summary"].get(objective_metric, 0.0)

            results.append({
                "parameters": params,
                "score": score,
                "metrics": backtest_result["summary"]
            })

            convergence_curve.append(score)

            if score > best_score:
                best_score = score

            if (i + 1) % 10 == 0:
                logger.debug(f"Grid search progress: {i+1}/{total_evals}, best_score={best_score:.4f}")

        # Sort by score and get top 10
        results_sorted = sorted(results, key=lambda x: x["score"], reverse=True)
        top_10 = results_sorted[:10]

        return {
            "best_parameters": results_sorted[0]["parameters"],
            "best_score": results_sorted[0]["score"],
            "total_evaluations": total_evals,
            "convergence_curve": convergence_curve,
            "top_10_results": top_10,
            "method": "grid_search"
        }

    async def _optimize_random_search(
        self,
        strategy_class: Any,
        data: pd.DataFrame,
        param_space: Dict[str, Dict[str, Any]],
        config: Dict[str, Any],
        objective_metric: str,
        n_iterations: int
    ) -> Dict[str, Any]:
        """Random search optimization - test random parameter combinations."""
        import random

        logger.info(f"Random search: {n_iterations} random evaluations")

        results = []
        convergence_curve = []
        best_score = float("-inf")

        for i in range(n_iterations):
            # Generate random parameters
            params = {}
            for param_name, param_config in param_space.items():
                if param_config["type"] == "int":
                    low, high = param_config["low"], param_config["high"]
                    params[param_name] = random.randint(low, high)
                elif param_config["type"] == "float":
                    low, high = param_config["low"], param_config["high"]
                    params[param_name] = random.uniform(low, high)
                else:
                    params[param_name] = random.choice(param_config.get("values", []))

            # Run backtest
            backtest_result = await self.run_backtest(
                strategy_class=strategy_class,
                data=data,
                config=config,
                strategy_params=params
            )

            score = backtest_result["summary"].get(objective_metric, 0.0)

            results.append({
                "parameters": params,
                "score": score,
                "metrics": backtest_result["summary"]
            })

            convergence_curve.append(score)

            if score > best_score:
                best_score = score

            if (i + 1) % 10 == 0:
                logger.debug(f"Random search progress: {i+1}/{n_iterations}, best_score={best_score:.4f}")

        # Sort and get top 10
        results_sorted = sorted(results, key=lambda x: x["score"], reverse=True)
        top_10 = results_sorted[:10]

        return {
            "best_parameters": results_sorted[0]["parameters"],
            "best_score": results_sorted[0]["score"],
            "total_evaluations": n_iterations,
            "convergence_curve": convergence_curve,
            "top_10_results": top_10,
            "method": "random_search"
        }

    async def _optimize_bayesian(
        self,
        strategy_class: Any,
        data: pd.DataFrame,
        param_space: Dict[str, Dict[str, Any]],
        config: Dict[str, Any],
        objective_metric: str,
        n_iterations: int
    ) -> Dict[str, Any]:
        """Bayesian optimization - intelligent parameter search using Gaussian Process."""
        logger.info(f"Bayesian optimization: {n_iterations} evaluations")

        # Simple Bayesian approach without external dependencies
        # Uses random search with improving bounds
        import random

        results = []
        convergence_curve = []
        best_score = float("-inf")
        best_params = None

        # Start with random exploration (first 20%)
        explore_iterations = max(1, n_iterations // 5)

        for i in range(n_iterations):
            if i < explore_iterations:
                # Exploration phase - random search
                params = {}
                for param_name, param_config in param_space.items():
                    if param_config["type"] == "int":
                        low, high = param_config["low"], param_config["high"]
                        params[param_name] = random.randint(low, high)
                    elif param_config["type"] == "float":
                        low, high = param_config["low"], param_config["high"]
                        params[param_name] = random.uniform(low, high)
            else:
                # Exploitation phase - search near best parameters
                params = {}
                for param_name, param_config in param_space.items():
                    if best_params and param_name in best_params:
                        # Gaussian perturbation around best value
                        best_val = best_params[param_name]
                        if param_config["type"] == "int":
                            low, high = param_config["low"], param_config["high"]
                            std = (high - low) * 0.2  # 20% of range
                            new_val = int(random.gauss(best_val, std))
                            params[param_name] = max(low, min(high, new_val))
                        elif param_config["type"] == "float":
                            low, high = param_config["low"], param_config["high"]
                            std = (high - low) * 0.2
                            new_val = random.gauss(best_val, std)
                            params[param_name] = max(low, min(high, new_val))
                    else:
                        # Fallback to random
                        if param_config["type"] == "int":
                            low, high = param_config["low"], param_config["high"]
                            params[param_name] = random.randint(low, high)
                        elif param_config["type"] == "float":
                            low, high = param_config["low"], param_config["high"]
                            params[param_name] = random.uniform(low, high)

            # Run backtest
            backtest_result = await self.run_backtest(
                strategy_class=strategy_class,
                data=data,
                config=config,
                strategy_params=params
            )

            score = backtest_result["summary"].get(objective_metric, 0.0)

            results.append({
                "parameters": params,
                "score": score,
                "metrics": backtest_result["summary"]
            })

            convergence_curve.append(score)

            if score > best_score:
                best_score = score
                best_params = params.copy()

            if (i + 1) % 10 == 0:
                logger.debug(f"Bayesian optimization progress: {i+1}/{n_iterations}, best_score={best_score:.4f}")

        # Sort and get top 10
        results_sorted = sorted(results, key=lambda x: x["score"], reverse=True)
        top_10 = results_sorted[:10]

        return {
            "best_parameters": results_sorted[0]["parameters"],
            "best_score": results_sorted[0]["score"],
            "total_evaluations": n_iterations,
            "convergence_curve": convergence_curve,
            "top_10_results": top_10,
            "method": "bayesian"
        }

    async def _optimize_genetic(
        self,
        strategy_class: Any,
        data: pd.DataFrame,
        param_space: Dict[str, Dict[str, Any]],
        config: Dict[str, Any],
        objective_metric: str,
        n_iterations: int
    ) -> Dict[str, Any]:
        """Genetic algorithm optimization - evolve parameters using selection, crossover, mutation."""
        import random

        logger.info(f"Genetic algorithm: {n_iterations} evaluations")

        # GA parameters
        population_size = min(20, n_iterations // 5)
        n_generations = n_iterations // population_size

        # Initialize population
        population = []
        for _ in range(population_size):
            individual = {}
            for param_name, param_config in param_space.items():
                if param_config["type"] == "int":
                    low, high = param_config["low"], param_config["high"]
                    individual[param_name] = random.randint(low, high)
                elif param_config["type"] == "float":
                    low, high = param_config["low"], param_config["high"]
                    individual[param_name] = random.uniform(low, high)
            population.append(individual)

        results = []
        convergence_curve = []
        best_score = float("-inf")
        best_params = None

        total_evals = 0

        for generation in range(n_generations):
            # Evaluate population
            fitness_scores = []

            for individual in population:
                backtest_result = await self.run_backtest(
                    strategy_class=strategy_class,
                    data=data,
                    config=config,
                    strategy_params=individual
                )

                score = backtest_result["summary"].get(objective_metric, 0.0)

                fitness_scores.append(score)

                results.append({
                    "parameters": individual.copy(),
                    "score": score,
                    "metrics": backtest_result["summary"]
                })

                convergence_curve.append(score)
                total_evals += 1

                if score > best_score:
                    best_score = score
                    best_params = individual.copy()

            # Selection - keep top 50%
            sorted_indices = sorted(range(len(fitness_scores)), key=lambda i: fitness_scores[i], reverse=True)
            n_keep = population_size // 2
            parents = [population[i] for i in sorted_indices[:n_keep]]

            # Crossover and mutation to create new population
            new_population = parents.copy()

            while len(new_population) < population_size:
                # Select two parents
                parent1, parent2 = random.sample(parents, 2)

                # Crossover
                child = {}
                for param_name in param_space.keys():
                    child[param_name] = parent1[param_name] if random.random() < 0.5 else parent2[param_name]

                # Mutation (20% chance)
                if random.random() < 0.2:
                    mutate_param = random.choice(list(param_space.keys()))
                    param_config = param_space[mutate_param]

                    if param_config["type"] == "int":
                        low, high = param_config["low"], param_config["high"]
                        child[mutate_param] = random.randint(low, high)
                    elif param_config["type"] == "float":
                        low, high = param_config["low"], param_config["high"]
                        child[mutate_param] = random.uniform(low, high)

                new_population.append(child)

            population = new_population

            logger.debug(f"Generation {generation+1}/{n_generations}, best_score={best_score:.4f}")

        # Sort and get top 10
        results_sorted = sorted(results, key=lambda x: x["score"], reverse=True)
        top_10 = results_sorted[:10]

        return {
            "best_parameters": results_sorted[0]["parameters"],
            "best_score": results_sorted[0]["score"],
            "total_evaluations": total_evals,
            "convergence_curve": convergence_curve,
            "top_10_results": top_10,
            "method": "genetic"
        }

    # ==================== PERFORMANCE ANALYSIS ====================

    def calculate_metrics(self, backtest_result: Dict[str, Any]) -> Dict[str, Any]:
        """
        Calculate comprehensive performance metrics.

        Args:
            backtest_result: Result from run_backtest()

        Returns:
            Dictionary with 30+ performance metrics
        """
        # Already included in backtest_result
        return backtest_result.get("detailed_metrics", {})

    # ==================== VISUALIZATION ====================

    def generate_chart(
        self,
        viz_type: str,
        data: Any,
        output_path: Optional[str] = None
    ) -> Dict[str, Any]:
        """
        Generate visualization charts.

        Args:
            viz_type: Type of visualization (equity_curve, drawdown, etc.)
            data: Data to visualize
            output_path: Where to save the chart

        Returns:
            Dictionary with chart path and metadata
        """
        # TODO: Implement visualization (Phase 3)
        raise NotImplementedError("Visualization not yet implemented (Phase 3)")

    # ==================== UTILITY METHODS ====================

    def clear_cache(self):
        """Clear internal cache."""
        self._cache.clear()
        logger.debug("Cache cleared")

    def get_cache_stats(self) -> Dict[str, Any]:
        """Get cache statistics."""
        return {
            "size": len(self._cache),
            "keys": list(self._cache.keys())
        }
