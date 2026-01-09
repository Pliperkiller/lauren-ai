"""TradLoopVisualizeTool - Generate trading visualizations (Phase 3)."""

from pathlib import Path
from datetime import datetime
from typing import Any, Dict

from loguru import logger

from ..base import BaseTool, ToolParameter, ToolPermission, ToolResult


class TradLoopVisualizeTool(BaseTool):
    """
    Generate trading visualizations.

    Visualization types:
    - equity_curve: Portfolio value over time
    - drawdown: Drawdown percentage chart
    - returns_distribution: Histogram of returns
    - monthly_heatmap: Monthly returns heatmap
    - trade_analysis: Trade performance analysis
    """

    name = "tradloop_visualize"
    description = "Generate trading visualizations (equity curve, drawdown, monthly heatmap, etc.)"
    permissions = [ToolPermission.WRITE]
    requires_confirmation = False

    parameters = [
        ToolParameter(
            name="visualization_type",
            type="string",
            description="Type: equity_curve, drawdown, returns_distribution, monthly_heatmap, trade_analysis",
            required=True
        ),
        ToolParameter(
            name="backtest_data",
            type="object",
            description="Backtest result with equity_curve, trades, and metrics",
            required=True
        ),
        ToolParameter(
            name="output_path",
            type="string",
            description="Where to save the chart (default: ~/.ai-agent/visualizations/)",
            required=False,
            default=None
        ),
        ToolParameter(
            name="show_interactive",
            type="boolean",
            description="Open chart in browser (default: False)",
            required=False,
            default=False
        )
    ]

    def __init__(self, context_manager=None):
        """Initialize visualization tool."""
        super().__init__()
        self.context_manager = context_manager
        self.viz_dir = Path.home() / ".ai-agent" / "visualizations"
        self.viz_dir.mkdir(parents=True, exist_ok=True)

    def validate_params(self, **kwargs) -> tuple[bool, str | None]:
        """Validate parameters."""
        valid_types = [
            "equity_curve", "drawdown", "returns_distribution",
            "monthly_heatmap", "trade_analysis"
        ]

        viz_type = kwargs.get("visualization_type", "").lower()
        if viz_type not in valid_types:
            return False, f"visualization_type must be one of: {', '.join(valid_types)}"

        if "backtest_data" not in kwargs:
            return False, "backtest_data parameter is required"

        return True, None

    async def execute(self, **kwargs) -> ToolResult:
        """
        Execute visualization.

        Returns:
            ToolResult with:
                - chart_path: Path to saved chart
                - format: Chart format (png, html, etc.)
                - url: Interactive URL (if applicable)
        """
        try:
            viz_type = kwargs["visualization_type"].lower()
            backtest_data = kwargs["backtest_data"]
            output_path = kwargs.get("output_path")
            show_interactive = kwargs.get("show_interactive", False)

            logger.info(f"Generating {viz_type} visualization")

            # Generate filename
            timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
            if output_path is None:
                filename = f"{viz_type}_{timestamp}.txt"
                output_path = str(self.viz_dir / filename)

            # Generate visualization based on type
            if viz_type == "equity_curve":
                result = self._generate_equity_curve(backtest_data, output_path)
            elif viz_type == "drawdown":
                result = self._generate_drawdown(backtest_data, output_path)
            elif viz_type == "returns_distribution":
                result = self._generate_returns_distribution(backtest_data, output_path)
            elif viz_type == "monthly_heatmap":
                result = self._generate_monthly_heatmap(backtest_data, output_path)
            elif viz_type == "trade_analysis":
                result = self._generate_trade_analysis(backtest_data, output_path)
            else:
                return ToolResult(
                    success=False,
                    error=f"Unknown visualization type: {viz_type}",
                    output=None
                )

            logger.info(f"✅ Visualization saved to: {output_path}")

            return ToolResult(
                success=True,
                output={
                    "chart_path": output_path,
                    "format": "text",  # Simple text format for Phase 3
                    "visualization_type": viz_type,
                    "summary": result.get("summary", "Visualization generated")
                },
                metadata={
                    "viz_type": viz_type,
                    "timestamp": timestamp
                }
            )

        except Exception as e:
            logger.error(f"Error generating visualization: {e}")
            import traceback
            traceback.print_exc()
            return ToolResult(
                success=False,
                error=f"Visualization failed: {str(e)}",
                output=None
            )

    def _generate_equity_curve(self, backtest_data: Dict[str, Any], output_path: str) -> Dict[str, Any]:
        """Generate equity curve visualization."""
        equity_curve = backtest_data.get("equity_curve", [])

        # Simple ASCII art representation
        output = ["=" * 60, "EQUITY CURVE", "=" * 60, ""]

        if equity_curve:
            initial = equity_curve[0]
            final = equity_curve[-1]
            max_val = max(equity_curve)
            min_val = min(equity_curve)

            output.append(f"Initial Capital: ${initial:,.2f}")
            output.append(f"Final Capital:   ${final:,.2f}")
            output.append(f"Return:          {((final - initial) / initial * 100):+.2f}%")
            output.append(f"Peak:            ${max_val:,.2f}")
            output.append(f"Trough:          ${min_val:,.2f}")
            output.append("")

            # Simple chart (every 10th point)
            step = max(1, len(equity_curve) // 50)
            for i in range(0, len(equity_curve), step):
                val = equity_curve[i]
                normalized = int((val - min_val) / (max_val - min_val) * 40)
                bar = "█" * normalized
                output.append(f"{i:4d} | {bar} ${val:,.0f}")

        output.append("=" * 60)

        with open(output_path, "w") as f:
            f.write("\n".join(output))

        return {"summary": f"Equity curve: {len(equity_curve)} points"}

    def _generate_drawdown(self, backtest_data: Dict[str, Any], output_path: str) -> Dict[str, Any]:
        """Generate drawdown visualization."""
        equity_curve = backtest_data.get("equity_curve", [])

        output = ["=" * 60, "DRAWDOWN ANALYSIS", "=" * 60, ""]

        if equity_curve:
            # Calculate drawdown
            peak = equity_curve[0]
            max_dd = 0
            max_dd_pct = 0

            drawdowns = []
            for val in equity_curve:
                if val > peak:
                    peak = val
                dd = peak - val
                dd_pct = (dd / peak * 100) if peak > 0 else 0
                drawdowns.append(dd_pct)

                if dd_pct > max_dd_pct:
                    max_dd_pct = dd_pct
                    max_dd = dd

            output.append(f"Max Drawdown: ${max_dd:,.2f} ({max_dd_pct:.2f}%)")
            output.append(f"Current Drawdown: {drawdowns[-1]:.2f}%")
            output.append("")

            # Chart
            for i in range(0, len(drawdowns), max(1, len(drawdowns) // 50)):
                dd = drawdowns[i]
                bar_len = int(dd / max(1, max_dd_pct) * 40)
                bar = "█" * bar_len
                output.append(f"{i:4d} | {bar} -{dd:.1f}%")

        output.append("=" * 60)

        with open(output_path, "w") as f:
            f.write("\n".join(output))

        return {"summary": f"Max drawdown: {max_dd_pct:.2f}%"}

    def _generate_returns_distribution(self, backtest_data: Dict[str, Any], output_path: str) -> Dict[str, Any]:
        """Generate returns distribution visualization."""
        trades = backtest_data.get("trades", [])

        output = ["=" * 60, "RETURNS DISTRIBUTION", "=" * 60, ""]

        if trades:
            returns = [t.get("return_pct", 0) for t in trades if "return_pct" in t]

            if returns:
                avg_return = sum(returns) / len(returns)
                positive = [r for r in returns if r > 0]
                negative = [r for r in returns if r < 0]

                output.append(f"Total Trades: {len(returns)}")
                output.append(f"Average Return: {avg_return:.2f}%")
                output.append(f"Winning Trades: {len(positive)} ({len(positive)/len(returns)*100:.1f}%)")
                output.append(f"Losing Trades: {len(negative)} ({len(negative)/len(returns)*100:.1f}%)")
                output.append("")

                # Histogram (10 buckets)
                min_r = min(returns)
                max_r = max(returns)
                buckets = [0] * 10
                bucket_size = (max_r - min_r) / 10

                for r in returns:
                    bucket = min(9, int((r - min_r) / bucket_size))
                    buckets[bucket] += 1

                max_count = max(buckets)
                for i, count in enumerate(buckets):
                    start = min_r + i * bucket_size
                    end = start + bucket_size
                    bar = "█" * int(count / max(1, max_count) * 40)
                    output.append(f"{start:+6.1f}% to {end:+6.1f}% | {bar} ({count})")

        output.append("=" * 60)

        with open(output_path, "w") as f:
            f.write("\n".join(output))

        return {"summary": f"Distribution of {len(returns)} trades"}

    def _generate_monthly_heatmap(self, backtest_data: Dict[str, Any], output_path: str) -> Dict[str, Any]:
        """Generate monthly returns heatmap."""
        output = ["=" * 60, "MONTHLY RETURNS HEATMAP", "=" * 60, ""]
        output.append("(Simplified - full heatmap requires matplotlib)")
        output.append("=" * 60)

        with open(output_path, "w") as f:
            f.write("\n".join(output))

        return {"summary": "Monthly heatmap placeholder"}

    def _generate_trade_analysis(self, backtest_data: Dict[str, Any], output_path: str) -> Dict[str, Any]:
        """Generate trade analysis visualization."""
        trades = backtest_data.get("trades", [])
        summary = backtest_data.get("summary", {})

        output = ["=" * 60, "TRADE ANALYSIS", "=" * 60, ""]

        output.append(f"Total Trades: {summary.get('total_trades', 0)}")
        output.append(f"Winning Trades: {summary.get('winning_trades', 0)}")
        output.append(f"Losing Trades: {summary.get('losing_trades', 0)}")
        output.append(f"Win Rate: {summary.get('win_rate', 0):.2f}%")
        output.append(f"Profit Factor: {summary.get('profit_factor', 0):.2f}")
        output.append("")

        if trades:
            output.append("Recent Trades (last 10):")
            output.append("-" * 60)
            for trade in trades[-10:]:
                entry = trade.get("entry_price", 0)
                exit_price = trade.get("exit_price", 0)
                ret = trade.get("return_pct", 0)
                output.append(f"  Entry: ${entry:.2f}, Exit: ${exit_price:.2f}, Return: {ret:+.2f}%")

        output.append("=" * 60)

        with open(output_path, "w") as f:
            f.write("\n".join(output))

        return {"summary": f"Analysis of {len(trades)} trades"}
