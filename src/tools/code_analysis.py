"""Advanced code analysis tools using tree-sitter and LSP."""

from pathlib import Path

from loguru import logger

from ..utils.ast_parser import ASTParser
from ..utils.lsp_client import create_python_lsp_client
from .base import FileToolBase, ToolParameter, ToolPermission, ToolResult


class AnalyzeSymbolsTool(FileToolBase):
    """Tool for analyzing code symbols using tree-sitter."""

    name = "analyze_symbols"
    description = "Extract and analyze code symbols (functions, classes, etc.) from a file"
    permissions = [ToolPermission.READ]
    requires_confirmation = False
    parameters = [
        ToolParameter(
            name="file_path",
            type="string",
            description="Path to file to analyze",
        ),
        ToolParameter(
            name="symbol_type",
            type="string",
            description="Filter by symbol type (function, class, import, etc.)",
            required=False,
            default=None,
        ),
    ]

    def __init__(self):
        super().__init__()
        self.parser = ASTParser()

    def validate_params(self, **kwargs) -> tuple[bool, str | None]:
        """Validate parameters."""
        file_path = kwargs.get("file_path")
        if not file_path:
            return False, "file_path is required"

        is_valid, error = self.validate_path(file_path)
        if not is_valid:
            return False, error

        if not Path(file_path).exists():
            return False, f"File does not exist: {file_path}"

        return True, None

    async def execute(self, **kwargs) -> ToolResult:
        """Execute symbol analysis."""
        file_path = Path(kwargs["file_path"]).expanduser().resolve()
        symbol_type_filter = kwargs.get("symbol_type")

        try:
            # Detect language
            ext = file_path.suffix
            language_map = {
                ".py": "python",
                ".js": "javascript",
                ".ts": "typescript",
                ".jsx": "javascript",
                ".tsx": "typescript",
            }

            language = language_map.get(ext)
            if not language:
                return ToolResult(
                    success=False,
                    error=f"Unsupported file type: {ext}",
                )

            # Extract symbols
            symbols = self.parser.extract_symbols(file_path, language)

            # Filter by type if specified
            if symbol_type_filter:
                symbols = [s for s in symbols if s.type == symbol_type_filter]

            # Format output
            output = []
            for symbol in symbols:
                symbol_info = {
                    "type": symbol.type,
                    "name": symbol.name,
                    "full_name": symbol.full_name,
                    "location": f"{symbol.line_start}-{symbol.line_end}",
                    "signature": symbol.signature,
                    "docstring": symbol.docstring[:100] if symbol.docstring else None,
                }

                if symbol.parameters:
                    symbol_info["parameters"] = symbol.parameters

                if symbol.decorators:
                    symbol_info["decorators"] = symbol.decorators

                output.append(symbol_info)

            return ToolResult(
                success=True,
                output=output,
                metadata={
                    "file_path": str(file_path),
                    "total_symbols": len(output),
                    "language": language,
                },
            )

        except Exception as e:
            logger.error(f"Error analyzing symbols: {e}", exc_info=True)
            return ToolResult(
                success=False,
                error=f"Error analyzing symbols: {str(e)}",
            )


class FindDefinitionTool(FileToolBase):
    """Tool for finding symbol definitions using LSP."""

    name = "find_definition"
    description = "Find the definition of a symbol at a specific location"
    permissions = [ToolPermission.READ]
    requires_confirmation = False
    parameters = [
        ToolParameter(
            name="file_path",
            type="string",
            description="Path to file",
        ),
        ToolParameter(
            name="line",
            type="integer",
            description="Line number (1-indexed)",
        ),
        ToolParameter(
            name="character",
            type="integer",
            description="Character offset (1-indexed)",
        ),
    ]

    def validate_params(self, **kwargs) -> tuple[bool, str | None]:
        """Validate parameters."""
        file_path = kwargs.get("file_path")
        line = kwargs.get("line")
        character = kwargs.get("character")

        if not file_path:
            return False, "file_path is required"
        if line is None:
            return False, "line is required"
        if character is None:
            return False, "character is required"

        is_valid, error = self.validate_path(file_path)
        if not is_valid:
            return False, error

        if not Path(file_path).exists():
            return False, f"File does not exist: {file_path}"

        return True, None

    async def execute(self, **kwargs) -> ToolResult:
        """Execute find definition."""
        file_path = Path(kwargs["file_path"]).expanduser().resolve()
        line = kwargs["line"] - 1  # Convert to 0-indexed
        character = kwargs["character"] - 1  # Convert to 0-indexed

        try:
            # Detect language
            ext = file_path.suffix
            if ext == ".py":
                lsp_client = await create_python_lsp_client()
                if not lsp_client:
                    return ToolResult(
                        success=False,
                        error="pyright-langserver not available. Install with: pip install pyright",
                    )
            else:
                return ToolResult(
                    success=False,
                    error=f"LSP not implemented for file type: {ext}",
                )

            # Find definition
            locations = await lsp_client.go_to_definition(
                str(file_path), line, character
            )

            # Stop LSP client
            await lsp_client.stop()

            if not locations:
                return ToolResult(
                    success=False,
                    error="No definition found",
                )

            # Format output
            output = []
            for loc in locations:
                output.append({
                    "file": loc.file_path,
                    "line": loc.line + 1,  # Convert back to 1-indexed
                    "character": loc.character + 1,
                })

            return ToolResult(
                success=True,
                output=output,
                metadata={
                    "query_file": str(file_path),
                    "query_line": line + 1,
                    "query_character": character + 1,
                },
            )

        except Exception as e:
            logger.error(f"Error finding definition: {e}", exc_info=True)
            return ToolResult(
                success=False,
                error=f"Error finding definition: {str(e)}",
            )


class FindReferencesTool(FileToolBase):
    """Tool for finding all references to a symbol using LSP."""

    name = "find_references"
    description = "Find all references to a symbol at a specific location"
    permissions = [ToolPermission.READ]
    requires_confirmation = False
    parameters = [
        ToolParameter(
            name="file_path",
            type="string",
            description="Path to file",
        ),
        ToolParameter(
            name="line",
            type="integer",
            description="Line number (1-indexed)",
        ),
        ToolParameter(
            name="character",
            type="integer",
            description="Character offset (1-indexed)",
        ),
    ]

    def validate_params(self, **kwargs) -> tuple[bool, str | None]:
        """Validate parameters."""
        file_path = kwargs.get("file_path")
        line = kwargs.get("line")
        character = kwargs.get("character")

        if not file_path:
            return False, "file_path is required"
        if line is None:
            return False, "line is required"
        if character is None:
            return False, "character is required"

        is_valid, error = self.validate_path(file_path)
        if not is_valid:
            return False, error

        if not Path(file_path).exists():
            return False, f"File does not exist: {file_path}"

        return True, None

    async def execute(self, **kwargs) -> ToolResult:
        """Execute find references."""
        file_path = Path(kwargs["file_path"]).expanduser().resolve()
        line = kwargs["line"] - 1  # Convert to 0-indexed
        character = kwargs["character"] - 1  # Convert to 0-indexed

        try:
            # Detect language
            ext = file_path.suffix
            if ext == ".py":
                lsp_client = await create_python_lsp_client()
                if not lsp_client:
                    return ToolResult(
                        success=False,
                        error="pyright-langserver not available",
                    )
            else:
                return ToolResult(
                    success=False,
                    error=f"LSP not implemented for file type: {ext}",
                )

            # Find references
            locations = await lsp_client.find_references(
                str(file_path), line, character
            )

            # Stop LSP client
            await lsp_client.stop()

            if not locations:
                return ToolResult(
                    success=True,
                    output=[],
                    metadata={"message": "No references found"},
                )

            # Format output
            output = []
            for loc in locations:
                output.append({
                    "file": loc.file_path,
                    "line": loc.line + 1,  # Convert back to 1-indexed
                    "character": loc.character + 1,
                })

            return ToolResult(
                success=True,
                output=output,
                metadata={
                    "query_file": str(file_path),
                    "total_references": len(output),
                },
            )

        except Exception as e:
            logger.error(f"Error finding references: {e}", exc_info=True)
            return ToolResult(
                success=False,
                error=f"Error finding references: {str(e)}",
            )


class SymbolInfoTool(FileToolBase):
    """Tool for getting detailed information about a symbol."""

    name = "symbol_info"
    description = "Get detailed information about a symbol (type, signature, docs)"
    permissions = [ToolPermission.READ]
    requires_confirmation = False
    parameters = [
        ToolParameter(
            name="file_path",
            type="string",
            description="Path to file",
        ),
        ToolParameter(
            name="line",
            type="integer",
            description="Line number (1-indexed)",
        ),
        ToolParameter(
            name="character",
            type="integer",
            description="Character offset (1-indexed)",
        ),
    ]

    def __init__(self):
        super().__init__()
        self.parser = ASTParser()

    def validate_params(self, **kwargs) -> tuple[bool, str | None]:
        """Validate parameters."""
        file_path = kwargs.get("file_path")
        line = kwargs.get("line")
        character = kwargs.get("character")

        if not file_path:
            return False, "file_path is required"
        if line is None:
            return False, "line is required"
        if character is None:
            return False, "character is required"

        is_valid, error = self.validate_path(file_path)
        if not is_valid:
            return False, error

        if not Path(file_path).exists():
            return False, f"File does not exist: {file_path}"

        return True, None

    async def execute(self, **kwargs) -> ToolResult:
        """Execute symbol info."""
        file_path = Path(kwargs["file_path"]).expanduser().resolve()
        line = kwargs["line"]
        character = kwargs["character"]

        try:
            # Detect language
            ext = file_path.suffix
            language_map = {
                ".py": "python",
                ".js": "javascript",
                ".ts": "typescript",
            }

            language = language_map.get(ext)
            if not language:
                return ToolResult(
                    success=False,
                    error=f"Unsupported file type: {ext}",
                )

            # Find symbol at position using tree-sitter
            symbol = self.parser.find_symbol_at_position(
                file_path, line, character, language
            )

            if not symbol:
                return ToolResult(
                    success=False,
                    error=f"No symbol found at {line}:{character}",
                )

            # Format output
            output = {
                "type": symbol.type,
                "name": symbol.name,
                "full_name": symbol.full_name,
                "location": {
                    "line_start": symbol.line_start,
                    "line_end": symbol.line_end,
                    "col_start": symbol.col_start,
                    "col_end": symbol.col_end,
                },
                "signature": symbol.signature,
                "docstring": symbol.docstring,
                "parent": symbol.parent,
            }

            if symbol.parameters:
                output["parameters"] = symbol.parameters

            if symbol.decorators:
                output["decorators"] = symbol.decorators

            return ToolResult(
                success=True,
                output=output,
                metadata={"file_path": str(file_path), "language": language},
            )

        except Exception as e:
            logger.error(f"Error getting symbol info: {e}", exc_info=True)
            return ToolResult(
                success=False,
                error=f"Error getting symbol info: {str(e)}",
            )
