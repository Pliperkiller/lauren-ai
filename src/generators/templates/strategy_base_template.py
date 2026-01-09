"""Base template for trading strategies - DO NOT EDIT.

This template is used by StrategyCodeGenerator to generate new strategies.
"""

import pandas as pd
import numpy as np
from StrategyTrader.src.strategy import TradingStrategy


class BaseStrategyTemplate(TradingStrategy):
    """
    Base trading strategy template.

    Override calculate_indicators() and generate_signals() to implement your strategy.
    """

    def __init__(self, params=None):
        """
        Initialize strategy.

        Args:
            params: Dict with strategy parameters
        """
        super().__init__(params)

        # Extract parameters with defaults
        self.param_1 = params.get("param_1", 14) if params else 14
        self.param_2 = params.get("param_2", 30) if params else 30

    def calculate_indicators(self, data: pd.DataFrame) -> pd.DataFrame:
        """
        Calculate technical indicators.

        Args:
            data: DataFrame with OHLCV data (columns: open, high, low, close, volume)

        Returns:
            DataFrame with indicators added as new columns

        Available indicators via self.indicators:
        - sma(series, period)
        - ema(series, period)
        - rsi(series, period)
        - macd(series, fast_period, slow_period, signal_period)
        - bollinger_bands(series, period, std_dev)
        - atr(high, low, close, period)
        - stochastic(high, low, close, k_period, d_period)
        """
        # Example: Calculate SMA
        data["sma_20"] = self.indicators.sma(data["close"], period=20)

        # Example: Calculate RSI
        data["rsi"] = self.indicators.rsi(data["close"], period=14)

        # Example: Calculate MACD
        macd, signal, histogram = self.indicators.macd(
            data["close"],
            fast_period=12,
            slow_period=26,
            signal_period=9
        )
        data["macd"] = macd
        data["macd_signal"] = signal
        data["macd_histogram"] = histogram

        return data

    def generate_signals(self, data: pd.DataFrame) -> pd.DataFrame:
        """
        Generate trading signals based on indicators.

        Args:
            data: DataFrame with OHLCV data and calculated indicators

        Returns:
            DataFrame with 'signal' column added:
                1  = Buy signal
                -1 = Sell signal
                0  = Hold (no action)

        Notes:
        - Signals are generated for each row (timestamp)
        - The backtester will execute trades based on these signals
        - Make sure to handle NaN values from indicators
        """
        # Initialize signal column
        data["signal"] = 0

        # Example logic: Buy when RSI < 30, Sell when RSI > 70
        data.loc[data["rsi"] < 30, "signal"] = 1   # Buy
        data.loc[data["rsi"] > 70, "signal"] = -1  # Sell

        # Example: Additional filter using MACD
        # Only buy if MACD is also positive
        data.loc[
            (data["rsi"] < 30) & (data["macd"] > data["macd_signal"]),
            "signal"
        ] = 1

        return data


# Example RSI Strategy
class RSIStrategy(TradingStrategy):
    """Simple RSI-based mean reversion strategy."""

    def __init__(self, params=None):
        super().__init__(params)
        self.rsi_period = params.get("rsi_period", 14) if params else 14
        self.oversold = params.get("oversold", 30) if params else 30
        self.overbought = params.get("overbought", 70) if params else 70

    def calculate_indicators(self, data: pd.DataFrame) -> pd.DataFrame:
        """Calculate RSI indicator."""
        data["rsi"] = self.indicators.rsi(data["close"], period=self.rsi_period)
        return data

    def generate_signals(self, data: pd.DataFrame) -> pd.DataFrame:
        """Generate signals: Buy when oversold, Sell when overbought."""
        data["signal"] = 0

        # Buy when RSI crosses below oversold level
        data.loc[data["rsi"] < self.oversold, "signal"] = 1

        # Sell when RSI crosses above overbought level
        data.loc[data["rsi"] > self.overbought, "signal"] = -1

        return data


# Example MACD Strategy
class MACDStrategy(TradingStrategy):
    """MACD crossover strategy."""

    def __init__(self, params=None):
        super().__init__(params)
        self.fast_period = params.get("fast_period", 12) if params else 12
        self.slow_period = params.get("slow_period", 26) if params else 26
        self.signal_period = params.get("signal_period", 9) if params else 9

    def calculate_indicators(self, data: pd.DataFrame) -> pd.DataFrame:
        """Calculate MACD."""
        macd, signal, histogram = self.indicators.macd(
            data["close"],
            fast_period=self.fast_period,
            slow_period=self.slow_period,
            signal_period=self.signal_period
        )
        data["macd"] = macd
        data["macd_signal"] = signal
        data["macd_histogram"] = histogram

        return data

    def generate_signals(self, data: pd.DataFrame) -> pd.DataFrame:
        """Generate signals based on MACD crossovers."""
        data["signal"] = 0

        # Buy when MACD crosses above signal line
        data.loc[
            (data["macd"] > data["macd_signal"]) &
            (data["macd"].shift(1) <= data["macd_signal"].shift(1)),
            "signal"
        ] = 1

        # Sell when MACD crosses below signal line
        data.loc[
            (data["macd"] < data["macd_signal"]) &
            (data["macd"].shift(1) >= data["macd_signal"].shift(1)),
            "signal"
        ] = -1

        return data


# Example Bollinger Bands Strategy
class BollingerBandsStrategy(TradingStrategy):
    """Bollinger Bands mean reversion strategy."""

    def __init__(self, params=None):
        super().__init__(params)
        self.period = params.get("period", 20) if params else 20
        self.std_dev = params.get("std_dev", 2.0) if params else 2.0

    def calculate_indicators(self, data: pd.DataFrame) -> pd.DataFrame:
        """Calculate Bollinger Bands."""
        upper, middle, lower = self.indicators.bollinger_bands(
            data["close"],
            period=self.period,
            std_dev=self.std_dev
        )
        data["bb_upper"] = upper
        data["bb_middle"] = middle
        data["bb_lower"] = lower

        return data

    def generate_signals(self, data: pd.DataFrame) -> pd.DataFrame:
        """Generate signals: Buy at lower band, Sell at upper band."""
        data["signal"] = 0

        # Buy when price touches or crosses below lower band
        data.loc[data["close"] <= data["bb_lower"], "signal"] = 1

        # Sell when price touches or crosses above upper band
        data.loc[data["close"] >= data["bb_upper"], "signal"] = -1

        return data
