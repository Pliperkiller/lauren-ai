"""Trading and market data tools for algorithmic trading development."""

import json
from datetime import datetime, timedelta
from typing import Any

import httpx
from loguru import logger

from .base import BaseTool, ToolParameter, ToolPermission, ToolResult


class MarketDataTool(BaseTool):
    """Tool for fetching real-time and historical market data."""

    name = "market_data"
    description = "Fetch cryptocurrency market data (prices, OHLCV, volume) from Binance"
    permissions = [ToolPermission.NETWORK]
    requires_confirmation = False
    parameters = [
        ToolParameter(
            name="symbol",
            type="string",
            description="Trading pair symbol (e.g., 'BTCUSDT', 'ETHUSDT')",
        ),
        ToolParameter(
            name="interval",
            type="string",
            description="Timeframe: 1m, 5m, 15m, 1h, 4h, 1d (default: 1h)",
            required=False,
            default="1h",
        ),
        ToolParameter(
            name="limit",
            type="integer",
            description="Number of candles to fetch (max: 1000, default: 100)",
            required=False,
            default=100,
        ),
    ]

    def validate_params(self, **kwargs) -> tuple[bool, str | None]:
        """Validate parameters."""
        if "symbol" not in kwargs:
            return False, "symbol parameter is required"

        symbol = kwargs["symbol"].upper()
        if not symbol:
            return False, "symbol cannot be empty"

        valid_intervals = ["1m", "3m", "5m", "15m", "30m", "1h", "2h", "4h", "6h", "8h", "12h", "1d", "3d", "1w", "1M"]
        interval = kwargs.get("interval", "1h")
        if interval not in valid_intervals:
            return False, f"interval must be one of {valid_intervals}"

        return True, None

    async def execute(self, **kwargs) -> ToolResult:
        """
        Fetch market data from Binance.

        Args:
            symbol: Trading pair (e.g., BTCUSDT)
            interval: Timeframe
            limit: Number of candles

        Returns:
            ToolResult with OHLCV data
        """
        symbol = kwargs["symbol"].upper()
        interval = kwargs.get("interval", "1h")
        limit = kwargs.get("limit", 100)

        try:
            logger.info(f"Fetching market data for {symbol} ({interval})")

            # Binance public API
            async with httpx.AsyncClient(timeout=30.0) as client:
                response = await client.get(
                    "https://api.binance.com/api/v3/klines",
                    params={
                        "symbol": symbol,
                        "interval": interval,
                        "limit": min(limit, 1000),
                    },
                )
                response.raise_for_status()
                data = response.json()

                # Parse OHLCV data
                candles = []
                for candle in data:
                    candles.append({
                        "timestamp": datetime.fromtimestamp(candle[0] / 1000).isoformat(),
                        "open": float(candle[1]),
                        "high": float(candle[2]),
                        "low": float(candle[3]),
                        "close": float(candle[4]),
                        "volume": float(candle[5]),
                    })

                logger.info(f"Fetched {len(candles)} candles for {symbol}")

                return ToolResult(
                    success=True,
                    output=candles,
                    metadata={
                        "symbol": symbol,
                        "interval": interval,
                        "count": len(candles),
                        "first": candles[0]["timestamp"] if candles else None,
                        "last": candles[-1]["timestamp"] if candles else None,
                    },
                )

        except httpx.HTTPError as e:
            logger.error(f"HTTP error fetching market data: {e}")
            return ToolResult(
                success=False, error=f"Failed to fetch data: {str(e)}", output=[]
            )
        except Exception as e:
            logger.error(f"Error fetching market data: {e}")
            return ToolResult(
                success=False, error=f"Error: {str(e)}", output=[]
            )


class TechnicalIndicatorTool(BaseTool):
    """Tool for calculating technical indicators."""

    name = "technical_indicator"
    description = "Calculate technical indicators (SMA, EMA, RSI, MACD, Bollinger Bands) from price data"
    permissions = []
    requires_confirmation = False
    parameters = [
        ToolParameter(
            name="indicator",
            type="string",
            description="Indicator type: sma, ema, rsi, macd, bollinger",
        ),
        ToolParameter(
            name="prices",
            type="array",
            description="Array of price values (close prices)",
        ),
        ToolParameter(
            name="period",
            type="integer",
            description="Period for calculation (default: 14 for RSI, 20 for SMA/Bollinger)",
            required=False,
            default=14,
        ),
    ]

    def validate_params(self, **kwargs) -> tuple[bool, str | None]:
        """Validate parameters."""
        if "indicator" not in kwargs:
            return False, "indicator parameter is required"

        if "prices" not in kwargs:
            return False, "prices parameter is required"

        valid_indicators = ["sma", "ema", "rsi", "macd", "bollinger"]
        if kwargs["indicator"].lower() not in valid_indicators:
            return False, f"indicator must be one of {valid_indicators}"

        prices = kwargs["prices"]
        if not isinstance(prices, list) or len(prices) < 2:
            return False, "prices must be an array with at least 2 values"

        return True, None

    async def execute(self, **kwargs) -> ToolResult:
        """
        Calculate technical indicator.

        Args:
            indicator: Type of indicator
            prices: Price data
            period: Calculation period

        Returns:
            ToolResult with calculated indicator values
        """
        indicator = kwargs["indicator"].lower()
        prices = [float(p) for p in kwargs["prices"]]
        period = kwargs.get("period", 14)

        try:
            logger.info(f"Calculating {indicator} with period {period}")

            if indicator == "sma":
                result = self._calculate_sma(prices, period)
            elif indicator == "ema":
                result = self._calculate_ema(prices, period)
            elif indicator == "rsi":
                result = self._calculate_rsi(prices, period)
            elif indicator == "macd":
                result = self._calculate_macd(prices)
            elif indicator == "bollinger":
                result = self._calculate_bollinger(prices, period)
            else:
                return ToolResult(
                    success=False, error=f"Unknown indicator: {indicator}", output=[]
                )

            return ToolResult(
                success=True,
                output=result,
                metadata={"indicator": indicator, "period": period, "count": len(result)},
            )

        except Exception as e:
            logger.error(f"Error calculating {indicator}: {e}")
            return ToolResult(
                success=False, error=f"Calculation error: {str(e)}", output=[]
            )

    def _calculate_sma(self, prices: list[float], period: int) -> list[float]:
        """Calculate Simple Moving Average."""
        sma = []
        for i in range(len(prices)):
            if i < period - 1:
                sma.append(None)
            else:
                window = prices[i - period + 1 : i + 1]
                sma.append(sum(window) / period)
        return sma

    def _calculate_ema(self, prices: list[float], period: int) -> list[float]:
        """Calculate Exponential Moving Average."""
        ema = []
        multiplier = 2 / (period + 1)

        # First EMA is SMA
        sma = sum(prices[:period]) / period
        ema.extend([None] * (period - 1))
        ema.append(sma)

        for i in range(period, len(prices)):
            ema_value = (prices[i] - ema[-1]) * multiplier + ema[-1]
            ema.append(ema_value)

        return ema

    def _calculate_rsi(self, prices: list[float], period: int = 14) -> list[float]:
        """Calculate Relative Strength Index."""
        rsi = []
        gains = []
        losses = []

        # Calculate price changes
        for i in range(1, len(prices)):
            change = prices[i] - prices[i - 1]
            gains.append(max(change, 0))
            losses.append(max(-change, 0))

        rsi.append(None)  # First value has no RSI

        for i in range(len(gains)):
            if i < period - 1:
                rsi.append(None)
            elif i == period - 1:
                avg_gain = sum(gains[: period]) / period
                avg_loss = sum(losses[: period]) / period
                rs = avg_gain / avg_loss if avg_loss != 0 else 0
                rsi.append(100 - (100 / (1 + rs)))
            else:
                # Smoothed average
                avg_gain = (rsi[-1] * (period - 1) + gains[i]) / period
                avg_loss = (rsi[-1] * (period - 1) + losses[i]) / period
                rs = avg_gain / avg_loss if avg_loss != 0 else 0
                rsi.append(100 - (100 / (1 + rs)))

        return rsi

    def _calculate_macd(
        self, prices: list[float], fast: int = 12, slow: int = 26, signal: int = 9
    ) -> dict[str, list[float]]:
        """Calculate MACD (Moving Average Convergence Divergence)."""
        ema_fast = self._calculate_ema(prices, fast)
        ema_slow = self._calculate_ema(prices, slow)

        # MACD line
        macd_line = []
        for i in range(len(prices)):
            if ema_fast[i] is None or ema_slow[i] is None:
                macd_line.append(None)
            else:
                macd_line.append(ema_fast[i] - ema_slow[i])

        # Signal line (EMA of MACD)
        valid_macd = [m for m in macd_line if m is not None]
        signal_line_values = self._calculate_ema(valid_macd, signal)

        # Combine with None values
        signal_line = [None] * (len(macd_line) - len(signal_line_values)) + signal_line_values

        # Histogram
        histogram = []
        for i in range(len(macd_line)):
            if macd_line[i] is None or signal_line[i] is None:
                histogram.append(None)
            else:
                histogram.append(macd_line[i] - signal_line[i])

        return {
            "macd": macd_line,
            "signal": signal_line,
            "histogram": histogram,
        }

    def _calculate_bollinger(
        self, prices: list[float], period: int = 20, std_dev: float = 2.0
    ) -> dict[str, list[float]]:
        """Calculate Bollinger Bands."""
        sma = self._calculate_sma(prices, period)
        upper = []
        lower = []

        for i in range(len(prices)):
            if sma[i] is None:
                upper.append(None)
                lower.append(None)
            else:
                window = prices[i - period + 1 : i + 1]
                std = (sum((x - sma[i]) ** 2 for x in window) / period) ** 0.5
                upper.append(sma[i] + (std_dev * std))
                lower.append(sma[i] - (std_dev * std))

        return {"upper": upper, "middle": sma, "lower": lower}


class BacktestTool(BaseTool):
    """Tool for simple strategy backtesting."""

    name = "backtest_strategy"
    description = "Backtest a trading strategy with buy/sell signals on historical data"
    permissions = []
    requires_confirmation = False
    parameters = [
        ToolParameter(
            name="prices",
            type="array",
            description="Array of price data (close prices)",
        ),
        ToolParameter(
            name="signals",
            type="array",
            description="Array of trading signals: 1 (buy), -1 (sell), 0 (hold)",
        ),
        ToolParameter(
            name="initial_capital",
            type="number",
            description="Starting capital (default: 10000)",
            required=False,
            default=10000,
        ),
        ToolParameter(
            name="fee_percent",
            type="number",
            description="Trading fee percentage (default: 0.1)",
            required=False,
            default=0.1,
        ),
    ]

    def validate_params(self, **kwargs) -> tuple[bool, str | None]:
        """Validate parameters."""
        if "prices" not in kwargs or "signals" not in kwargs:
            return False, "prices and signals parameters are required"

        prices = kwargs["prices"]
        signals = kwargs["signals"]

        if len(prices) != len(signals):
            return False, "prices and signals must have the same length"

        if not all(s in [-1, 0, 1] for s in signals):
            return False, "signals must be -1 (sell), 0 (hold), or 1 (buy)"

        return True, None

    async def execute(self, **kwargs) -> ToolResult:
        """
        Backtest trading strategy.

        Args:
            prices: Historical prices
            signals: Trading signals
            initial_capital: Starting capital
            fee_percent: Trading fee

        Returns:
            ToolResult with backtest results
        """
        prices = [float(p) for p in kwargs["prices"]]
        signals = kwargs["signals"]
        capital = float(kwargs.get("initial_capital", 10000))
        fee_percent = float(kwargs.get("fee_percent", 0.1)) / 100

        try:
            logger.info(f"Running backtest with initial capital: {capital}")

            position = 0  # 0 = no position, > 0 = holding
            cash = capital
            trades = []
            equity_curve = []

            for i in range(len(prices)):
                price = prices[i]
                signal = signals[i]

                # Buy signal
                if signal == 1 and position == 0:
                    # Buy with all cash
                    fee = cash * fee_percent
                    position = (cash - fee) / price
                    cash = 0
                    trades.append({
                        "index": i,
                        "action": "BUY",
                        "price": price,
                        "quantity": position,
                        "fee": fee,
                    })

                # Sell signal
                elif signal == -1 and position > 0:
                    # Sell all position
                    cash = position * price
                    fee = cash * fee_percent
                    cash -= fee
                    trades.append({
                        "index": i,
                        "action": "SELL",
                        "price": price,
                        "quantity": position,
                        "fee": fee,
                    })
                    position = 0

                # Calculate current equity
                current_value = cash + (position * price if position > 0 else 0)
                equity_curve.append(current_value)

            # Final equity
            final_equity = cash + (position * prices[-1] if position > 0 else 0)

            # Calculate metrics
            total_return = ((final_equity - capital) / capital) * 100
            num_trades = len([t for t in trades if t["action"] == "BUY"])

            # Calculate max drawdown
            peak = capital
            max_dd = 0
            for equity in equity_curve:
                if equity > peak:
                    peak = equity
                dd = ((peak - equity) / peak) * 100
                if dd > max_dd:
                    max_dd = dd

            results = {
                "initial_capital": capital,
                "final_equity": final_equity,
                "total_return_percent": round(total_return, 2),
                "num_trades": num_trades,
                "max_drawdown_percent": round(max_dd, 2),
                "trades": trades,
                "equity_curve": equity_curve,
            }

            logger.info(
                f"Backtest complete: {total_return:.2f}% return, {num_trades} trades"
            )

            return ToolResult(success=True, output=results)

        except Exception as e:
            logger.error(f"Error in backtest: {e}")
            return ToolResult(
                success=False, error=f"Backtest error: {str(e)}", output={}
            )
