"""TradLoopStrategyGeneratorTool - Generate strategy code from natural language (Phase 2)."""

from loguru import logger

from ..base import BaseTool, ToolParameter, ToolPermission, ToolResult
from ...generators.strategy_generator import StrategyCodeGenerator


class TradLoopStrategyGeneratorTool(BaseTool):
    """
    Generate trading strategy code from natural language descriptions.

    Features:
    - LLM-based code generation from natural language
    - Template-based strategy creation
    - AST syntax validation
    - TradingStrategy inheritance verification
    - Automatic file persistence
    """

    name = "tradloop_strategy_generator"
    description = "Generate trading strategy Python code from natural language description"
    permissions = [ToolPermission.WRITE]
    requires_confirmation = False

    parameters = [
        ToolParameter(
            name="description",
            type="string",
            description="Natural language description of the strategy logic",
            required=True
        ),
        ToolParameter(
            name="strategy_name",
            type="string",
            description="Name for the generated strategy class (PascalCase recommended)",
            required=True
        ),
        ToolParameter(
            name="indicators",
            type="array",
            description="List of technical indicators to use (e.g., ['RSI', 'MACD', 'SMA'])",
            required=False,
            default=None
        ),
        ToolParameter(
            name="risk_management",
            type="object",
            description="Risk management parameters (stop_loss, take_profit, position_size, etc.)",
            required=False,
            default=None
        ),
        ToolParameter(
            name="save_to_file",
            type="boolean",
            description="Whether to save the generated strategy to a file (default: True)",
            required=False,
            default=True
        )
    ]

    def __init__(self, ollama_client=None, context_manager=None):
        """Initialize strategy generator tool."""
        super().__init__()
        self.ollama_client = ollama_client
        self.context_manager = context_manager
        self.generator = None

    def validate_params(self, **kwargs) -> tuple[bool, str | None]:
        """Validate parameters."""
        # Check description
        if "description" not in kwargs or not kwargs["description"]:
            return False, "description parameter is required"

        # Check strategy_name
        if "strategy_name" not in kwargs or not kwargs["strategy_name"]:
            return False, "strategy_name parameter is required"

        # Validate strategy name format (should be valid Python class name)
        strategy_name = kwargs["strategy_name"]
        if not strategy_name.isidentifier():
            return False, f"strategy_name must be a valid Python identifier: {strategy_name}"

        # Recommend PascalCase
        if not strategy_name[0].isupper():
            logger.warning(f"Strategy name '{strategy_name}' should use PascalCase (e.g., 'MyStrategy')")

        return True, None

    async def execute(self, **kwargs) -> ToolResult:
        """
        Execute strategy generation.

        Returns:
            ToolResult with:
                - code: Generated Python code
                - file_path: Path where strategy was saved
                - validation: Validation results
                - class_name: Name of the strategy class
        """
        try:
            description = kwargs["description"]
            strategy_name = kwargs["strategy_name"]
            indicators = kwargs.get("indicators")
            risk_management = kwargs.get("risk_management")
            save_to_file = kwargs.get("save_to_file", True)

            logger.info(f"Generating strategy: {strategy_name}")
            logger.debug(f"Description: {description[:100]}...")

            # Initialize generator lazily
            if self.generator is None:
                self.generator = StrategyCodeGenerator(ollama_client=self.ollama_client)

            # Generate strategy
            result = await self.generator.generate_strategy(
                description=description,
                strategy_name=strategy_name,
                indicators=indicators,
                risk_management=risk_management
            )

            if not result["success"]:
                return ToolResult(
                    success=False,
                    error=result["error"],
                    output={
                        "code": result.get("code"),
                        "validation": result.get("validation"),
                        "suggestions": self._get_error_suggestions(result.get("validation", {}))
                    }
                )

            # Save to database if context manager available
            if self.context_manager and self.context_manager.current_project_db:
                try:
                    db = self.context_manager.current_project_db
                    project_id = self.context_manager.current_project.id if self.context_manager.current_project else 1

                    # Save trading strategy to database
                    db.save_trading_strategy(
                        project_id=project_id,
                        name=strategy_name,
                        class_name=result["class_name"],
                        description=description,
                        code=result["code"],
                        file_path=result["file_path"],
                        created_by="llm",
                        validation_status="passed" if result["validation"]["valid"] else "failed",
                        indicators_used=indicators,
                        risk_management=risk_management,
                        validation_errors=result["validation"].get("errors"),
                        validation_warnings=result["validation"].get("warnings")
                    )
                    logger.info(f"✅ Strategy saved to database (name={strategy_name})")
                except Exception as e:
                    logger.warning(f"Failed to save strategy to database: {e}")

            logger.info(
                f"✅ Strategy generated successfully: {result['class_name']}\n"
                f"   File: {result['file_path']}\n"
                f"   Validation: {result['validation']['valid']}"
            )

            return ToolResult(
                success=True,
                output={
                    "code": result["code"],
                    "file_path": result["file_path"],
                    "class_name": result["class_name"],
                    "validation": result["validation"],
                    "summary": f"Successfully generated {result['class_name']} strategy"
                },
                metadata={
                    "strategy_name": strategy_name,
                    "indicators": indicators,
                    "file_path": result["file_path"],
                    "validation_status": "passed" if result["validation"]["valid"] else "failed"
                }
            )

        except Exception as e:
            logger.error(f"Error generating strategy: {e}")
            import traceback
            traceback.print_exc()
            return ToolResult(
                success=False,
                error=f"Strategy generation failed: {str(e)}",
                output=None
            )

    def _get_error_suggestions(self, validation: dict) -> list[str]:
        """Generate helpful suggestions based on validation errors."""
        suggestions = []

        errors = validation.get("errors", [])

        for error in errors:
            if "syntax" in error.lower():
                suggestions.append("The LLM generated invalid Python syntax. Try simplifying the description.")
            elif "inherit" in error.lower():
                suggestions.append("Ensure the strategy inherits from TradingStrategy base class.")
            elif "missing required method" in error.lower():
                suggestions.append("The strategy must implement calculate_indicators() and generate_signals() methods.")
            elif "no class definition" in error.lower():
                suggestions.append("The generated code must contain a class definition.")

        if not suggestions:
            suggestions.append("Try rephrasing the strategy description or providing more specific details.")

        return suggestions
