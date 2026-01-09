"""Smart Suggestions System - Provide intelligent next-step recommendations."""

from typing import Dict, List, Any, Optional
from loguru import logger


class SuggestionsEngine:
    """
    Generate smart suggestions based on context and user actions.

    Suggests next steps like:
    - "Try optimizing the strategy parameters"
    - "Backtest on different timeframe for validation"
    - "Similar strategy exists with better performance"
    """

    def __init__(self, db=None):
        """Initialize suggestions engine."""
        self.db = db

    def get_suggestions_after_strategy_generation(
        self,
        strategy_name: str,
        validation_status: str,
        project_id: Optional[int] = None
    ) -> List[str]:
        """Get suggestions after generating a strategy."""
        suggestions = []

        if validation_status == "passed":
            suggestions.append(
                f"✨ Next step: Run a backtest on {strategy_name} to validate performance"
            )
            suggestions.append(
                "💡 Tip: Test on multiple timeframes (1h, 4h, 1d) for robustness"
            )
            suggestions.append(
                "📊 Consider: Optimize parameters after initial backtest"
            )

            # Check if similar strategies exist
            if self.db and project_id:
                try:
                    strategies = self.db.list_strategies(project_id, limit=50)
                    if len(strategies) > 1:
                        suggestions.append(
                            f"📚 Note: You have {len(strategies)} strategies in database - consider comparing performance"
                        )
                except Exception as e:
                    logger.debug(f"Could not check for similar strategies: {e}")
        else:
            suggestions.append(
                "⚠️ Strategy validation failed - try regenerating with simpler description"
            )
            suggestions.append(
                "💡 Tip: Be specific about entry/exit conditions"
            )

        return suggestions

    def get_suggestions_after_backtest(
        self,
        backtest_result: Dict[str, Any],
        strategy_id: Optional[int] = None,
        project_id: Optional[int] = None
    ) -> List[str]:
        """Get suggestions after running a backtest."""
        suggestions = []

        summary = backtest_result.get("summary", {})
        sharpe = summary.get("sharpe_ratio", 0)
        win_rate = summary.get("win_rate", 0)
        total_trades = summary.get("total_trades", 0)
        max_dd = summary.get("max_drawdown_pct", 0)

        # Performance-based suggestions
        if sharpe > 1.5:
            suggestions.append(
                f"🎯 Excellent Sharpe ratio ({sharpe:.2f})! Consider optimizing to push even higher"
            )
        elif sharpe > 0.5:
            suggestions.append(
                f"📈 Decent Sharpe ({sharpe:.2f}) - optimization could improve it significantly"
            )
        else:
            suggestions.append(
                f"⚠️ Low Sharpe ({sharpe:.2f}) - consider revising strategy logic or parameters"
            )

        if win_rate < 40:
            suggestions.append(
                f"⚠️ Low win rate ({win_rate:.1f}%) - strategy may need better entry signals"
            )
        elif win_rate > 60:
            suggestions.append(
                f"✅ High win rate ({win_rate:.1f}%) - good signal quality!"
            )

        if total_trades < 10:
            suggestions.append(
                f"⚠️ Only {total_trades} trades - consider longer backtest period or different timeframe"
            )
        elif total_trades > 100:
            suggestions.append(
                f"✅ {total_trades} trades - good statistical sample"
            )

        if max_dd > 20:
            suggestions.append(
                f"⚠️ High drawdown ({max_dd:.1f}%) - consider tighter risk management"
            )

        # Next step suggestions
        if sharpe > 0.5 and total_trades >= 20:
            suggestions.append(
                "✨ Next step: Run optimization to find best parameter values"
            )
            suggestions.append(
                "📊 Try: Different optimization methods (Bayesian is usually best for < 50 iterations)"
            )

        suggestions.append(
            "💡 Tip: Visualize results with equity_curve or drawdown chart"
        )

        # Check if optimization already exists
        if self.db and strategy_id:
            try:
                optimizations = self.db.get_optimizations_for_strategy(strategy_id, limit=5)
                if optimizations:
                    best_opt = max(optimizations, key=lambda x: x.best_score)
                    suggestions.append(
                        f"📚 Note: Previous optimization found best score {best_opt.best_score:.4f} "
                        f"with {best_opt.optimization_method}"
                    )
            except Exception as e:
                logger.debug(f"Could not check for optimizations: {e}")

        return suggestions

    def get_suggestions_after_optimization(
        self,
        optimization_result: Dict[str, Any],
        strategy_id: Optional[int] = None,
        project_id: Optional[int] = None
    ) -> List[str]:
        """Get suggestions after running optimization."""
        suggestions = []

        best_score = optimization_result.get("best_score", 0)
        best_params = optimization_result.get("best_parameters", {})
        total_evals = optimization_result.get("total_evaluations", 0)
        method = optimization_result.get("method", "unknown")

        suggestions.append(
            f"🎯 Best {optimization_result.get('objective_metric', 'metric')}: {best_score:.4f}"
        )

        suggestions.append(
            f"✅ Optimal parameters: {', '.join(f'{k}={v}' for k, v in best_params.items())}"
        )

        # Method-specific suggestions
        if method == "grid_search" and total_evals > 100:
            suggestions.append(
                f"💡 Note: Grid search ran {total_evals} evaluations - Bayesian would be faster"
            )
        elif method == "random_search":
            suggestions.append(
                "💡 Tip: Bayesian optimization usually finds better results with same iterations"
            )
        elif method == "bayesian":
            suggestions.append(
                "✅ Bayesian optimization used - efficient parameter search!"
            )

        # Next steps
        suggestions.append(
            "✨ Next step: Run backtest with optimized parameters to validate improvement"
        )
        suggestions.append(
            "📊 Consider: Walk-forward analysis on different time periods"
        )
        suggestions.append(
            "💡 Tip: Visualize optimization convergence to see how quickly it found the best"
        )

        # Check if better optimization exists
        if self.db and strategy_id:
            try:
                optimizations = self.db.get_optimizations_for_strategy(strategy_id, limit=10)
                if optimizations:
                    better_opts = [o for o in optimizations if o.best_score > best_score]
                    if better_opts:
                        best_ever = max(better_opts, key=lambda x: x.best_score)
                        suggestions.append(
                            f"📚 Note: Previous optimization achieved {best_ever.best_score:.4f} "
                            f"with {best_ever.optimization_method}"
                        )
            except Exception as e:
                logger.debug(f"Could not check for better optimizations: {e}")

        return suggestions

    def get_general_suggestions(
        self,
        project_id: Optional[int] = None
    ) -> List[str]:
        """Get general suggestions based on project state."""
        suggestions = []

        if not self.db or not project_id:
            suggestions.append("💡 Tip: Start by generating a strategy from natural language")
            suggestions.append("📚 Example: 'Create RSI strategy that buys below 30'")
            return suggestions

        try:
            stats = self.db.get_project_stats(project_id)

            if stats.get("trading_strategies", 0) == 0:
                suggestions.append(
                    "🚀 Getting started: Generate your first trading strategy!"
                )
                suggestions.append(
                    "💡 Example: 'Create a MACD crossover strategy'"
                )
            elif stats.get("backtests", 0) == 0:
                suggestions.append(
                    f"📊 You have {stats['trading_strategies']} strategies - run backtests to evaluate them"
                )
            elif stats.get("optimizations", 0) == 0:
                suggestions.append(
                    f"⚙️ You have {stats['backtests']} backtests - try optimizing for better parameters"
                )
            else:
                suggestions.append(
                    f"✅ Project active: {stats['trading_strategies']} strategies, "
                    f"{stats['backtests']} backtests, {stats['optimizations']} optimizations"
                )
                suggestions.append(
                    "💡 Tip: Compare strategies using get_best_backtests"
                )

        except Exception as e:
            logger.debug(f"Could not get project stats: {e}")

        return suggestions


def format_suggestions(suggestions: List[str], max_suggestions: int = 5) -> str:
    """Format suggestions for display."""
    if not suggestions:
        return ""

    # Take top N suggestions
    top_suggestions = suggestions[:max_suggestions]

    output = ["\n💡 Suggestions:"]
    for i, suggestion in enumerate(top_suggestions, 1):
        output.append(f"  {i}. {suggestion}")

    return "\n".join(output)
