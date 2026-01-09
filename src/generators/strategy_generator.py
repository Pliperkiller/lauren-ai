"""StrategyCodeGenerator - Generate trading strategy code from natural language."""

import ast
import re
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List, Optional

from loguru import logger


class StrategyCodeGenerator:
    """
    Generate trading strategy Python code from natural language descriptions.

    Features:
    - LLM-based code generation using templates
    - AST validation for syntax correctness
    - TradingStrategy inheritance verification
    - Required methods validation
    - File persistence
    """

    def __init__(self, ollama_client=None):
        """Initialize generator with LLM client."""
        self.ollama_client = ollama_client
        self.templates_dir = Path(__file__).parent / "templates"
        self.output_dir = Path.home() / ".ai-agent" / "strategies"
        self.output_dir.mkdir(parents=True, exist_ok=True)

        logger.info(f"StrategyCodeGenerator initialized, output dir: {self.output_dir}")

    async def generate_strategy(
        self,
        description: str,
        strategy_name: str,
        indicators: Optional[List[str]] = None,
        risk_management: Optional[Dict[str, Any]] = None
    ) -> Dict[str, Any]:
        """
        Generate strategy code from natural language description.

        Args:
            description: Natural language description of strategy logic
            strategy_name: Name for the strategy class (PascalCase)
            indicators: List of indicator names to use (e.g., ['RSI', 'MACD'])
            risk_management: Dict with stop_loss, position_size, etc.

        Returns:
            Dict with:
                - code: Generated Python code
                - validation: Validation results
                - file_path: Path where strategy was saved
                - class_name: Name of the strategy class
        """
        try:
            logger.info(f"Generating strategy: {strategy_name}")
            logger.debug(f"Description: {description}")
            logger.debug(f"Indicators: {indicators}")

            # Build prompt with template
            prompt = self._build_prompt(
                description=description,
                strategy_name=strategy_name,
                indicators=indicators or [],
                risk_management=risk_management or {}
            )

            # Generate code using LLM
            generated_code = await self._generate_code_with_llm(prompt)

            if not generated_code:
                return {
                    "success": False,
                    "error": "LLM failed to generate code",
                    "code": None,
                    "validation": {"valid": False, "errors": ["No code generated"]},
                    "file_path": None
                }

            # Validate generated code
            validation_result = self._validate_code(generated_code, strategy_name)

            if not validation_result["valid"]:
                logger.error(f"Validation failed: {validation_result['errors']}")
                return {
                    "success": False,
                    "error": f"Code validation failed: {', '.join(validation_result['errors'])}",
                    "code": generated_code,
                    "validation": validation_result,
                    "file_path": None
                }

            # Save to file
            file_path = self._save_strategy(generated_code, strategy_name)

            logger.info(f"✅ Strategy generated successfully: {file_path}")

            return {
                "success": True,
                "code": generated_code,
                "validation": validation_result,
                "file_path": str(file_path),
                "class_name": strategy_name
            }

        except Exception as e:
            logger.error(f"Error generating strategy: {e}")
            import traceback
            traceback.print_exc()
            return {
                "success": False,
                "error": str(e),
                "code": None,
                "validation": {"valid": False, "errors": [str(e)]},
                "file_path": None
            }

    def _build_prompt(
        self,
        description: str,
        strategy_name: str,
        indicators: List[str],
        risk_management: Dict[str, Any]
    ) -> str:
        """Build LLM prompt with template and requirements."""

        # Load base template
        base_template = self._load_base_template()

        # Build indicator initialization code
        indicator_init = self._build_indicator_init(indicators)

        # Build risk management params
        risk_params = self._build_risk_params(risk_management)

        prompt = f"""You are an expert Python developer specializing in algorithmic trading strategies.

Generate a complete Python trading strategy class that inherits from TradingStrategy.

REQUIREMENTS:
1. Class name must be: {strategy_name}
2. Must inherit from: TradingStrategy
3. Must implement these methods:
   - calculate_indicators(self, data: pd.DataFrame) -> pd.DataFrame
   - generate_signals(self, data: pd.DataFrame) -> pd.DataFrame
4. Strategy logic: {description}
5. Use these indicators: {', '.join(indicators) if indicators else 'None specified'}
6. Risk management: {risk_params}

BASE TEMPLATE TO FOLLOW:
{base_template}

STRATEGY DESCRIPTION:
{description}

INDICATORS TO USE:
{indicator_init}

IMPORTANT RULES:
- Import all required libraries at the top
- Use self.indicators (TechnicalIndicators instance) for indicator calculations
- Return DataFrame with 'signal' column: 1=buy, -1=sell, 0=hold
- Add docstrings explaining the logic
- Handle edge cases (NaN values, insufficient data)
- Use defensive programming (check data validity)

Generate ONLY the Python code, no explanations. Start with imports and end with the class definition.
"""

        return prompt

    async def _generate_code_with_llm(self, prompt: str) -> Optional[str]:
        """Call LLM to generate strategy code."""
        try:
            if not self.ollama_client:
                logger.error("No Ollama client available")
                return None

            logger.info("Calling LLM to generate strategy code...")

            # Call Ollama with options for code generation
            response = await self.ollama_client.chat(
                messages=[{
                    "role": "user",
                    "content": prompt
                }],
                options={
                    "temperature": 0.3,  # Lower temperature for more deterministic code
                    "num_predict": 2000  # Max tokens to generate
                }
            )

            # Extract code from response (ChatResponse object)
            generated_text = response.message.content

            # Clean up: extract code blocks if present
            code = self._extract_code_from_response(generated_text)

            logger.debug(f"Generated code length: {len(code)} chars")

            return code

        except Exception as e:
            logger.error(f"Error calling LLM: {e}")
            return None

    def _extract_code_from_response(self, response: str) -> str:
        """Extract Python code from LLM response (handles markdown code blocks)."""
        # Try to find code blocks
        code_block_pattern = r"```(?:python)?\n(.*?)```"
        matches = re.findall(code_block_pattern, response, re.DOTALL)

        if matches:
            # Return the first code block found
            return matches[0].strip()

        # If no code blocks, return the whole response (assume it's all code)
        return response.strip()

    def _validate_code(self, code: str, expected_class_name: str) -> Dict[str, Any]:
        """
        Validate generated strategy code.

        Checks:
        1. Syntax validity (ast.parse)
        2. Inherits from TradingStrategy
        3. Has required methods
        4. Class name matches expected

        Returns:
            Dict with validation results
        """
        errors = []
        warnings = []

        try:
            # 1. Parse syntax
            try:
                tree = ast.parse(code)
            except SyntaxError as e:
                errors.append(f"Syntax error: {e}")
                return {"valid": False, "errors": errors, "warnings": warnings}

            # 2. Find class definition
            classes = [node for node in ast.walk(tree) if isinstance(node, ast.ClassDef)]

            if not classes:
                errors.append("No class definition found")
                return {"valid": False, "errors": errors, "warnings": warnings}

            # Find the strategy class (should be the main one)
            strategy_class = None
            for cls in classes:
                if cls.name == expected_class_name:
                    strategy_class = cls
                    break

            if not strategy_class:
                # Maybe class name is different, take the first one
                strategy_class = classes[0]
                warnings.append(
                    f"Expected class name '{expected_class_name}', found '{strategy_class.name}'"
                )

            # 3. Check inheritance
            has_trading_strategy = False
            for base in strategy_class.bases:
                if isinstance(base, ast.Name) and base.id == "TradingStrategy":
                    has_trading_strategy = True
                    break

            if not has_trading_strategy:
                errors.append("Class does not inherit from TradingStrategy")

            # 4. Check required methods
            method_names = [
                node.name for node in strategy_class.body
                if isinstance(node, ast.FunctionDef)
            ]

            required_methods = ["calculate_indicators", "generate_signals"]
            for method in required_methods:
                if method not in method_names:
                    errors.append(f"Missing required method: {method}")

            # 5. Check for imports
            imports = [node for node in tree.body if isinstance(node, (ast.Import, ast.ImportFrom))]
            if not imports:
                warnings.append("No imports found - may be missing required libraries")

            # Validation result
            is_valid = len(errors) == 0

            return {
                "valid": is_valid,
                "errors": errors,
                "warnings": warnings,
                "class_name": strategy_class.name,
                "methods_found": method_names
            }

        except Exception as e:
            errors.append(f"Validation exception: {str(e)}")
            return {"valid": False, "errors": errors, "warnings": warnings}

    def _save_strategy(self, code: str, strategy_name: str) -> Path:
        """Save generated strategy to file."""
        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        filename = f"{strategy_name.lower()}_{timestamp}.py"
        file_path = self.output_dir / filename

        with open(file_path, "w") as f:
            f.write(code)

        logger.info(f"Strategy saved to: {file_path}")

        return file_path

    def _load_base_template(self) -> str:
        """Load base strategy template."""
        template_path = self.templates_dir / "strategy_base_template.py"

        if template_path.exists():
            with open(template_path, "r") as f:
                return f.read()

        # Fallback: inline template
        return """
import pandas as pd
import numpy as np
from StrategyTrader.src.strategy import TradingStrategy

class MyStrategy(TradingStrategy):
    '''Trading strategy implementation.'''

    def __init__(self, params=None):
        super().__init__(params)
        # Initialize parameters here

    def calculate_indicators(self, data: pd.DataFrame) -> pd.DataFrame:
        '''Calculate technical indicators.'''
        # Use self.indicators for calculations
        # Example: data['sma_20'] = self.indicators.sma(data['close'], 20)
        return data

    def generate_signals(self, data: pd.DataFrame) -> pd.DataFrame:
        '''Generate trading signals.'''
        # Create signal column: 1=buy, -1=sell, 0=hold
        data['signal'] = 0

        # Implement your logic here

        return data
"""

    def _build_indicator_init(self, indicators: List[str]) -> str:
        """Build indicator initialization code snippet."""
        if not indicators:
            return "# No specific indicators requested"

        snippets = []
        for indicator in indicators:
            ind_lower = indicator.lower()

            if ind_lower == "rsi":
                snippets.append("data['rsi'] = self.indicators.rsi(data['close'], period=14)")
            elif ind_lower == "macd":
                snippets.append("macd, signal, hist = self.indicators.macd(data['close'])")
                snippets.append("data['macd'] = macd")
                snippets.append("data['macd_signal'] = signal")
            elif ind_lower == "sma":
                snippets.append("data['sma_20'] = self.indicators.sma(data['close'], period=20)")
            elif ind_lower == "ema":
                snippets.append("data['ema_20'] = self.indicators.ema(data['close'], period=20)")
            elif ind_lower == "bollinger":
                snippets.append("upper, middle, lower = self.indicators.bollinger_bands(data['close'])")
                snippets.append("data['bb_upper'] = upper")
                snippets.append("data['bb_lower'] = lower")
            elif ind_lower == "atr":
                snippets.append("data['atr'] = self.indicators.atr(data['high'], data['low'], data['close'])")
            elif ind_lower == "stochastic":
                snippets.append("k, d = self.indicators.stochastic(data['high'], data['low'], data['close'])")
                snippets.append("data['stoch_k'] = k")
                snippets.append("data['stoch_d'] = d")

        return "\n".join(snippets)

    def _build_risk_params(self, risk_management: Dict[str, Any]) -> str:
        """Build risk management parameter description."""
        if not risk_management:
            return "Standard risk management (use defaults)"

        params = []
        if "stop_loss" in risk_management:
            params.append(f"Stop loss: {risk_management['stop_loss']}%")
        if "take_profit" in risk_management:
            params.append(f"Take profit: {risk_management['take_profit']}%")
        if "position_size" in risk_management:
            params.append(f"Position size: {risk_management['position_size']}%")
        if "max_positions" in risk_management:
            params.append(f"Max positions: {risk_management['max_positions']}")

        return ", ".join(params) if params else "Standard risk management"
