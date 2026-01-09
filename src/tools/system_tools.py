"""System tools for datetime and calculations."""

import math
from datetime import datetime
from zoneinfo import ZoneInfo

from loguru import logger

from .base import BaseTool, ToolParameter, ToolResult


class DateTimeTool(BaseTool):
    """Tool to get current date and time with timezone support."""

    name = "get_datetime"
    description = "Get CURRENT date and time (NOT future/past dates), optionally in a specific timezone"
    permissions = []
    requires_confirmation = False
    parameters = [
        ToolParameter(
            name="timezone",
            type="string",
            description="Timezone (e.g., 'UTC', 'America/Bogota', 'America/New_York'). Default: system timezone",
            required=False,
            default="system",
        ),
        ToolParameter(
            name="format",
            type="string",
            description="Output format: 'iso' (2026-01-08T10:30:00), 'date' (2026-01-08), 'readable' (January 8, 2026 10:30 AM). Default: 'iso'",
            required=False,
            default="iso",
        ),
    ]

    def validate_params(self, **kwargs) -> tuple[bool, str | None]:
        """Validate timezone and format parameters."""
        tz = kwargs.get("timezone", "system")

        # Treat empty string, None, or whitespace as "system"
        if not tz or not tz.strip():
            tz = "system"

        if tz != "system":
            try:
                ZoneInfo(tz)
            except Exception:
                return False, f"Invalid timezone: {tz}. Use format like 'America/Bogota' or 'UTC'"

        fmt = kwargs.get("format", "iso")
        if fmt not in ["iso", "date", "readable"]:
            return False, "format must be 'iso', 'date', or 'readable'"

        return True, None

    async def execute(self, **kwargs) -> ToolResult:
        """Get current datetime with specified timezone and format."""
        tz_name = kwargs.get("timezone", "system")
        fmt = kwargs.get("format", "iso")

        # Normalize timezone parameter (empty string -> "system")
        if not tz_name or not tz_name.strip():
            tz_name = "system"

        try:
            # Get datetime
            if tz_name == "system":
                dt = datetime.now()
                tz_info = "system (local)"
            else:
                tz = ZoneInfo(tz_name)
                dt = datetime.now(tz=tz)
                tz_info = tz_name

            # Format output
            if fmt == "iso":
                output = dt.strftime("%Y-%m-%d %H:%M:%S")
            elif fmt == "date":
                output = dt.strftime("%Y-%m-%d")
            else:  # readable
                output = dt.strftime("%B %d, %Y %I:%M %p")

            logger.info(f"DateTime: {output} (timezone: {tz_info}, format: {fmt})")

            return ToolResult(
                success=True,
                output=output,
                metadata={
                    "timezone": tz_info,
                    "format": fmt,
                    "iso_full": dt.isoformat(),
                    "date_only": dt.strftime("%Y-%m-%d"),
                    "time_only": dt.strftime("%H:%M:%S"),
                },
            )

        except Exception as e:
            logger.error(f"Error getting datetime: {e}")
            return ToolResult(success=False, error=f"Failed to get datetime: {str(e)}")


class CalculationTool(BaseTool):
    """Tool for mathematical calculations."""

    name = "calculate"
    description = "Perform mathematical calculations: basic math (add, subtract, multiply, divide), statistics (sum, avg, min, max), powers, square root"
    permissions = []
    requires_confirmation = False
    parameters = [
        ToolParameter(
            name="operation",
            type="string",
            description="Operation to perform: 'add', 'subtract', 'multiply', 'divide', 'power', 'sqrt', 'sum', 'avg', 'min', 'max'",
        ),
        ToolParameter(
            name="values",
            type="array",
            description="Array of numbers for the operation (e.g., [2, 3, 5])",
        ),
    ]

    ALLOWED_OPERATIONS = {
        "add", "subtract", "multiply", "divide",
        "power", "sqrt", "sum", "avg", "min", "max"
    }

    def validate_params(self, **kwargs) -> tuple[bool, str | None]:
        """Validate operation and values."""
        op = kwargs.get("operation", "").lower()

        if op not in self.ALLOWED_OPERATIONS:
            return False, f"Operation must be one of: {', '.join(self.ALLOWED_OPERATIONS)}"

        values = kwargs.get("values")
        if not values:
            return False, "values array is required"

        if not isinstance(values, list):
            return False, "values must be an array of numbers"

        # Validate all values are numbers
        for v in values:
            if not isinstance(v, (int, float)):
                return False, f"All values must be numbers, got: {type(v).__name__}"

        # Operation-specific validations
        if op in ["subtract", "multiply", "divide", "add", "sum"] and len(values) < 1:
            return False, f"{op} requires at least 1 value"

        if op == "power" and len(values) != 2:
            return False, "power requires exactly 2 values (base and exponent)"

        if op == "sqrt" and len(values) != 1:
            return False, "sqrt requires exactly 1 value"

        if op == "sqrt" and values[0] < 0:
            return False, "sqrt cannot be performed on negative numbers"

        if op == "divide" and any(v == 0 for v in values[1:]):
            return False, "Cannot divide by zero"

        return True, None

    async def execute(self, **kwargs) -> ToolResult:
        """Perform the calculation."""
        op = kwargs.get("operation", "").lower()
        values = kwargs.get("values", [])

        try:
            if op == "add":
                result = sum(values)
            elif op == "subtract":
                result = values[0] - sum(values[1:]) if len(values) > 1 else values[0]
            elif op == "multiply":
                result = math.prod(values)
            elif op == "divide":
                result = values[0]
                for v in values[1:]:
                    result /= v
            elif op == "power":
                result = values[0] ** values[1]
            elif op == "sqrt":
                result = math.sqrt(values[0])
            elif op == "sum":
                result = sum(values)
            elif op == "avg":
                result = sum(values) / len(values) if values else 0
            elif op == "min":
                result = min(values)
            elif op == "max":
                result = max(values)
            else:
                return ToolResult(
                    success=False,
                    error=f"Unknown operation: {op}"
                )

            logger.info(f"Calculation: {op}({values}) = {result}")

            return ToolResult(
                success=True,
                output=result,
                metadata={
                    "operation": op,
                    "input_values": values,
                    "result_type": type(result).__name__,
                },
            )

        except Exception as e:
            logger.error(f"Calculation error: {e}")
            return ToolResult(
                success=False,
                error=f"Calculation failed: {str(e)}"
            )
