"""TradLoopDataTool - Fetch market data from multiple exchanges."""

from datetime import datetime, timedelta
from typing import Optional

from loguru import logger

from ..base import BaseTool, ToolParameter, ToolPermission, ToolResult
from ...integrations.tradloop_client import TradLoopClient


class TradLoopDataTool(BaseTool):
    """
    Fetch market data from multiple exchanges using Trad-loop DataExtractor.

    Supports 100+ exchanges via CCXT:
    - Tier 1: Binance, Coinbase, Kraken, Bitfinex, Bitstamp
    - Tier 2: Bybit, OKX, KuCoin, Gate.io, Huobi, Bitget, MEXC
    - Futures: Binance, Bybit, OKX, Deribit, BitMEX
    - And 90+ more exchanges!

    Also supports:
    - Yahoo Finance for stocks/ETFs (coming soon)
    """

    name = "tradloop_data"
    description = "Fetch historical market data (OHLCV) from 100+ exchanges (Binance, Coinbase, Bybit, OKX, Kraken, etc.) via CCXT"
    permissions = [ToolPermission.NETWORK]
    requires_confirmation = False

    parameters = [
        ToolParameter(
            name="exchange",
            type="string",
            description="Exchange name: Binance, Coinbase, Bybit, OKX, Kraken, Bitfinex, KuCoin, etc. (100+ exchanges via CCXT)",
            required=True
        ),
        ToolParameter(
            name="symbol",
            type="string",
            description="Trading pair symbol (e.g., BTC/USDT for crypto, AAPL for stocks)",
            required=True
        ),
        ToolParameter(
            name="timeframe",
            type="string",
            description="Candle timeframe: 1m, 5m, 15m, 30m, 1h, 2h, 4h, 1d, 1w, 1M",
            required=True
        ),
        ToolParameter(
            name="start_date",
            type="string",
            description="Start date in ISO format (YYYY-MM-DD or YYYY-MM-DDTHH:MM:SS)",
            required=False,
            default=None
        ),
        ToolParameter(
            name="end_date",
            type="string",
            description="End date in ISO format (YYYY-MM-DD or YYYY-MM-DDTHH:MM:SS)",
            required=False,
            default=None
        ),
        ToolParameter(
            name="days_back",
            type="integer",
            description="Alternative to start_date: fetch last N days (e.g., 30 for last 30 days)",
            required=False,
            default=None
        ),
        ToolParameter(
            name="market_type",
            type="string",
            description="Market type: SPOT, FUTURES, MARGIN (default: SPOT)",
            required=False,
            default="SPOT"
        ),
        ToolParameter(
            name="output_format",
            type="string",
            description="Output format: dataframe, json, csv (default: dataframe)",
            required=False,
            default="dataframe"
        )
    ]

    def __init__(self, context_manager=None):
        """Initialize with context manager and TradLoop client."""
        super().__init__()
        self.context_manager = context_manager
        self.tradloop_client = TradLoopClient(mode="library")

    def validate_params(self, **kwargs) -> tuple[bool, str | None]:
        """Validate tool parameters."""
        # Exchange validation
        if "exchange" not in kwargs or not kwargs["exchange"]:
            return False, "exchange parameter is required"

        # Symbol validation
        if "symbol" not in kwargs or not kwargs["symbol"]:
            return False, "symbol parameter is required"

        # Timeframe validation
        if "timeframe" not in kwargs or not kwargs["timeframe"]:
            return False, "timeframe parameter is required"

        valid_timeframes = ["1m", "5m", "15m", "30m", "1h", "2h", "4h", "1d", "1w", "1M"]
        if kwargs["timeframe"] not in valid_timeframes:
            return False, f"timeframe must be one of: {', '.join(valid_timeframes)}"

        # Date validation
        start_date = kwargs.get("start_date")
        end_date = kwargs.get("end_date")
        days_back = kwargs.get("days_back")

        if not start_date and not days_back:
            return False, "Either start_date or days_back must be provided"

        if start_date and end_date:
            try:
                start = datetime.fromisoformat(start_date.replace('Z', '+00:00'))
                end = datetime.fromisoformat(end_date.replace('Z', '+00:00'))
                if start >= end:
                    return False, "start_date must be before end_date"
            except ValueError as e:
                return False, f"Invalid date format: {e}"

        return True, None

    async def execute(self, **kwargs) -> ToolResult:
        """
        Fetch market data from specified exchange.

        Returns:
            ToolResult with:
                - success: bool
                - output: Dict with data, metadata
                - error: Optional error message
        """
        try:
            exchange = kwargs["exchange"]
            symbol = kwargs["symbol"]
            timeframe = kwargs["timeframe"]
            market_type = kwargs.get("market_type", "SPOT")
            output_format = kwargs.get("output_format", "dataframe")

            # Calculate date range
            end_date = kwargs.get("end_date")
            if end_date:
                end_dt = datetime.fromisoformat(end_date.replace('Z', '+00:00'))
            else:
                end_dt = datetime.now()

            start_date = kwargs.get("start_date")
            days_back = kwargs.get("days_back")

            if start_date:
                start_dt = datetime.fromisoformat(start_date.replace('Z', '+00:00'))
            elif days_back:
                start_dt = end_dt - timedelta(days=int(days_back))
            else:
                # Default: last 30 days
                start_dt = end_dt - timedelta(days=30)

            logger.info(
                f"Fetching {symbol} from {exchange} "
                f"({timeframe}, {start_dt.date()} to {end_dt.date()})"
            )

            # Fetch data via TradLoopClient
            result = await self.tradloop_client.get_market_data(
                exchange=exchange,
                symbol=symbol,
                timeframe=timeframe,
                start_date=start_dt,
                end_date=end_dt,
                market_type=market_type
            )

            # Format output based on output_format
            data = result["data"]

            if output_format == "json":
                output_data = data.reset_index().to_dict(orient="records")
            elif output_format == "csv":
                csv_path = f"/tmp/{symbol.replace('/', '_')}_{timeframe}.csv"
                data.to_csv(csv_path)
                output_data = {"csv_path": csv_path, "dataframe": data}
            else:  # dataframe
                output_data = data

            # Track file access if context manager available
            if self.context_manager and self.context_manager.current_project_db:
                self.context_manager.track_file_access(
                    file_path=f"market_data/{exchange}/{symbol}/{timeframe}",
                    access_type="read"
                )

            logger.info(
                f"Successfully fetched {result['candle_count']} candles "
                f"(quality: {result['data_quality_score']:.2%})"
            )

            return ToolResult(
                success=True,
                output={
                    "data": output_data,
                    "candle_count": result["candle_count"],
                    "exchange": exchange,
                    "symbol": symbol,
                    "timeframe": timeframe,
                    "date_range": result["date_range"],
                    "data_quality_score": result["data_quality_score"],
                    "missing_candles": result["missing_candles"],
                    "output_format": output_format
                },
                metadata={
                    "execution_time_ms": 0,  # TODO: Track execution time
                    "cache_hit": False,
                    "data_source": "Trad-loop DataExtractor"
                }
            )

        except Exception as e:
            logger.error(f"Error fetching market data: {e}")
            return ToolResult(
                success=False,
                error=f"Failed to fetch market data: {str(e)}",
                output=None
            )
