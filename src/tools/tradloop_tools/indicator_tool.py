"""TradLoopIndicatorTool - Calculate technical indicators using Trad-loop."""

import sys
from pathlib import Path
import pandas as pd
from typing import Dict, Any

from loguru import logger

from ..base import BaseTool, ToolParameter, ToolPermission, ToolResult

# Add Trad-loop to path
TRADLOOP_PATH = Path.home() / "code" / "Trad-loop"
if str(TRADLOOP_PATH) not in sys.path:
    sys.path.insert(0, str(TRADLOOP_PATH))


class TradLoopIndicatorTool(BaseTool):
    """
    Calculate technical indicators using Trad-loop's TechnicalIndicators class.

    Supports 7 indicators:
    - SMA (Simple Moving Average)
    - EMA (Exponential Moving Average)
    - RSI (Relative Strength Index)
    - MACD (Moving Average Convergence Divergence)
    - Bollinger Bands
    - ATR (Average True Range)
    - Stochastic Oscillator
    """

    name = "tradloop_indicator"
    description = "Calculate technical indicators (SMA, EMA, RSI, MACD, Bollinger, ATR, Stochastic) using Trad-loop"
    permissions = []
    requires_confirmation = False

    parameters = [
        ToolParameter(
            name="indicator",
            type="string",
            description="Indicator type: sma, ema, rsi, macd, bollinger, atr, stochastic",
            required=True
        ),
        ToolParameter(
            name="data",
            type="object",
            description="OHLCV data (pandas DataFrame or dict). Must have 'close' column (and 'high', 'low' for some indicators)",
            required=True
        ),
        ToolParameter(
            name="period",
            type="integer",
            description="Period for SMA, EMA, RSI, Bollinger, ATR, Stochastic (default: 14)",
            required=False,
            default=14
        ),
        ToolParameter(
            name="fast",
            type="integer",
            description="Fast period for MACD (default: 12)",
            required=False,
            default=12
        ),
        ToolParameter(
            name="slow",
            type="integer",
            description="Slow period for MACD (default: 26)",
            required=False,
            default=26
        ),
        ToolParameter(
            name="signal",
            type="integer",
            description="Signal period for MACD (default: 9)",
            required=False,
            default=9
        ),
        ToolParameter(
            name="std_dev",
            type="number",
            description="Standard deviation for Bollinger Bands (default: 2.0)",
            required=False,
            default=2.0
        )
    ]

    def __init__(self):
        """Initialize indicator tool."""
        super().__init__()
        self._technical_indicators = None

    def validate_params(self, **kwargs) -> tuple[bool, str | None]:
        """Validate parameters."""
        # Indicator validation
        if "indicator" not in kwargs:
            return False, "indicator parameter is required"

        valid_indicators = ["sma", "ema", "rsi", "macd", "bollinger", "atr", "stochastic"]
        indicator = kwargs["indicator"].lower()
        if indicator not in valid_indicators:
            return False, f"indicator must be one of: {', '.join(valid_indicators)}"

        # Data validation
        if "data" not in kwargs:
            return False, "data parameter is required"

        data = kwargs["data"]
        if isinstance(data, dict):
            if "close" not in data:
                return False, "data must contain 'close' prices"
        elif isinstance(data, pd.DataFrame):
            if "close" not in data.columns:
                return False, "DataFrame must have 'close' column"
        else:
            return False, "data must be a pandas DataFrame or dict"

        # ATR and Stochastic require high, low, close
        if indicator in ["atr", "stochastic"]:
            if isinstance(data, dict):
                if not all(k in data for k in ["high", "low", "close"]):
                    return False, f"{indicator} requires 'high', 'low', and 'close' data"
            elif isinstance(data, pd.DataFrame):
                if not all(col in data.columns for col in ["high", "low", "close"]):
                    return False, f"{indicator} requires 'high', 'low', and 'close' columns"

        return True, None

    async def execute(self, **kwargs) -> ToolResult:
        """
        Calculate technical indicator.

        Returns:
            ToolResult with calculated indicator values
        """
        try:
            # Lazy load TechnicalIndicators
            if self._technical_indicators is None:
                from StrategyTrader.src.strategy import TechnicalIndicators
                self._technical_indicators = TechnicalIndicators
                logger.debug("Loaded TechnicalIndicators class")

            indicator = kwargs["indicator"].lower()
            data = kwargs["data"]

            # Convert dict to DataFrame if needed
            if isinstance(data, dict):
                df = pd.DataFrame(data)
            else:
                df = data.copy()

            # Extract required series
            close = df["close"]

            logger.info(f"Calculating {indicator.upper()} indicator")

            # Calculate indicator based on type
            if indicator == "sma":
                period = kwargs.get("period", 14)
                values = self._technical_indicators.sma(close, period)
                result_data = values

            elif indicator == "ema":
                period = kwargs.get("period", 14)
                values = self._technical_indicators.ema(close, period)
                result_data = values

            elif indicator == "rsi":
                period = kwargs.get("period", 14)
                values = self._technical_indicators.rsi(close, period)
                result_data = values

            elif indicator == "macd":
                fast = kwargs.get("fast", 12)
                slow = kwargs.get("slow", 26)
                signal = kwargs.get("signal", 9)
                macd_line, signal_line, histogram = self._technical_indicators.macd(
                    close, fast, slow, signal
                )
                result_data = {
                    "macd": macd_line,
                    "signal": signal_line,
                    "histogram": histogram
                }

            elif indicator == "bollinger":
                period = kwargs.get("period", 20)
                std_dev = kwargs.get("std_dev", 2.0)
                upper, middle, lower = self._technical_indicators.bollinger_bands(
                    close, period, std_dev
                )
                result_data = {
                    "upper": upper,
                    "middle": middle,
                    "lower": lower
                }

            elif indicator == "atr":
                period = kwargs.get("period", 14)
                high = df["high"]
                low = df["low"]
                values = self._technical_indicators.atr(high, low, close, period)
                result_data = values

            elif indicator == "stochastic":
                period = kwargs.get("period", 14)
                high = df["high"]
                low = df["low"]
                k_percent, d_percent = self._technical_indicators.stochastic(
                    high, low, close, period
                )
                result_data = {
                    "k_percent": k_percent,
                    "d_percent": d_percent
                }

            # Add indicator(s) to original DataFrame
            df_with_indicator = df.copy()

            if isinstance(result_data, dict):
                for key, values in result_data.items():
                    df_with_indicator[f"{indicator}_{key}"] = values
            else:
                df_with_indicator[indicator] = result_data

            # Convert to dict format for output
            if isinstance(result_data, pd.Series):
                output_values = result_data.to_list()
            elif isinstance(result_data, dict):
                output_values = {k: v.to_list() if isinstance(v, pd.Series) else v for k, v in result_data.items()}
            else:
                output_values = result_data

            logger.info(f"Successfully calculated {indicator.upper()}")

            return ToolResult(
                success=True,
                output={
                    "indicator": indicator,
                    "values": output_values,
                    "data_with_indicator": df_with_indicator,
                    "params": {
                        k: v for k, v in kwargs.items()
                        if k not in ["data", "indicator"]
                    }
                },
                metadata={
                    "indicator_type": indicator,
                    "data_points": len(close),
                    "source": "Trad-loop TechnicalIndicators"
                }
            )

        except Exception as e:
            logger.error(f"Error calculating indicator: {e}")
            return ToolResult(
                success=False,
                error=f"Failed to calculate {kwargs.get('indicator', 'indicator')}: {str(e)}",
                output=None
            )
