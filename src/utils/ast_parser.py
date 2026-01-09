"""AST parser using tree-sitter for multiple languages."""

from dataclasses import dataclass
from pathlib import Path
from typing import Any, Optional

from loguru import logger
from tree_sitter import Language, Parser

# Language library paths will be set at runtime
_LANGUAGES: dict[str, Language] = {}
_PARSERS: dict[str, Parser] = {}


@dataclass
class CodeSymbol:
    """Represents a code symbol (function, class, variable, etc.)."""

    type: str  # function, class, method, variable, import, etc.
    name: str
    full_name: str  # e.g., ClassName.method_name
    line_start: int
    line_end: int
    col_start: int
    col_end: int
    signature: Optional[str] = None
    docstring: Optional[str] = None
    parent: Optional[str] = None
    body: Optional[str] = None
    decorators: list[str] = None
    parameters: list[str] = None

    def __post_init__(self):
        if self.decorators is None:
            self.decorators = []
        if self.parameters is None:
            self.parameters = []


class ASTParser:
    """AST parser using tree-sitter."""

    def __init__(self):
        """Initialize AST parser."""
        self._ensure_languages()

    def _ensure_languages(self):
        """Ensure tree-sitter languages are loaded."""
        global _LANGUAGES, _PARSERS

        if _LANGUAGES:
            return

        try:
            # Try to import tree-sitter languages
            from tree_sitter_python import language as python_language
            from tree_sitter_javascript import language as javascript_language

            # Wrap language capsules in Language objects (new API)
            python_lang = Language(python_language())
            javascript_lang = Language(javascript_language())

            _LANGUAGES["python"] = python_lang
            _LANGUAGES["javascript"] = javascript_lang
            _LANGUAGES["typescript"] = javascript_lang  # TypeScript uses JS parser

            # Create parsers with language (new API)
            for lang_name, lang in _LANGUAGES.items():
                parser = Parser(lang)
                _PARSERS[lang_name] = parser

            logger.info(f"Loaded {len(_LANGUAGES)} tree-sitter languages")

        except ImportError as e:
            logger.warning(f"Could not load tree-sitter languages: {e}")
            _LANGUAGES = {}
            _PARSERS = {}

    def parse_file(self, file_path: str | Path, language: str) -> Optional[Any]:
        """
        Parse a file and return AST.

        Args:
            file_path: Path to file
            language: Programming language

        Returns:
            Tree-sitter tree or None if parsing failed
        """
        file_path = Path(file_path)

        if language not in _PARSERS:
            logger.warning(f"No parser available for language: {language}")
            return None

        try:
            with open(file_path, "rb") as f:
                source_code = f.read()

            parser = _PARSERS[language]
            tree = parser.parse(source_code)

            return tree

        except Exception as e:
            logger.error(f"Error parsing {file_path}: {e}")
            return None

    def extract_symbols_python(
        self, file_path: str | Path
    ) -> list[CodeSymbol]:
        """
        Extract symbols from Python file.

        Args:
            file_path: Path to Python file

        Returns:
            List of code symbols
        """
        tree = self.parse_file(file_path, "python")
        if not tree:
            return []

        symbols = []

        with open(file_path, "r", encoding="utf-8") as f:
            source_code = f.read()
            lines = source_code.splitlines()

        def visit_node(node, parent_name: Optional[str] = None):
            """Recursively visit AST nodes."""

            if node.type == "function_definition":
                # Extract function
                name_node = node.child_by_field_name("name")
                if name_node:
                    name = name_node.text.decode("utf8")
                    full_name = f"{parent_name}.{name}" if parent_name else name

                    # Get parameters
                    params_node = node.child_by_field_name("parameters")
                    params = []
                    if params_node:
                        for param in params_node.named_children:
                            if param.type == "identifier":
                                params.append(param.text.decode("utf8"))

                    # Get docstring
                    docstring = None
                    body_node = node.child_by_field_name("body")
                    if body_node and body_node.named_child_count > 0:
                        first_stmt = body_node.named_children[0]
                        if first_stmt.type == "expression_statement":
                            string_node = first_stmt.named_children[0]
                            if string_node.type == "string":
                                docstring = string_node.text.decode("utf8").strip("'\"")

                    # Get decorators
                    decorators = []
                    for child in node.children:
                        if child.type == "decorator":
                            dec_name = child.text.decode("utf8")
                            decorators.append(dec_name)

                    symbols.append(
                        CodeSymbol(
                            type="function",
                            name=name,
                            full_name=full_name,
                            line_start=node.start_point[0] + 1,
                            line_end=node.end_point[0] + 1,
                            col_start=node.start_point[1],
                            col_end=node.end_point[1],
                            signature=f"def {name}(...)",
                            docstring=docstring,
                            parent=parent_name,
                            parameters=params,
                            decorators=decorators,
                        )
                    )

            elif node.type == "class_definition":
                # Extract class
                name_node = node.child_by_field_name("name")
                if name_node:
                    name = name_node.text.decode("utf8")
                    full_name = f"{parent_name}.{name}" if parent_name else name

                    # Get docstring
                    docstring = None
                    body_node = node.child_by_field_name("body")
                    if body_node and body_node.named_child_count > 0:
                        first_stmt = body_node.named_children[0]
                        if first_stmt.type == "expression_statement":
                            string_node = first_stmt.named_children[0]
                            if string_node.type == "string":
                                docstring = string_node.text.decode("utf8").strip("'\"")

                    symbols.append(
                        CodeSymbol(
                            type="class",
                            name=name,
                            full_name=full_name,
                            line_start=node.start_point[0] + 1,
                            line_end=node.end_point[0] + 1,
                            col_start=node.start_point[1],
                            col_end=node.end_point[1],
                            docstring=docstring,
                            parent=parent_name,
                        )
                    )

                    # Visit methods in class
                    if body_node:
                        for child in body_node.named_children:
                            visit_node(child, full_name)

                    return  # Don't visit children again

            elif node.type == "import_statement" or node.type == "import_from_statement":
                # Extract imports
                import_text = node.text.decode("utf8")
                symbols.append(
                    CodeSymbol(
                        type="import",
                        name=import_text,
                        full_name=import_text,
                        line_start=node.start_point[0] + 1,
                        line_end=node.end_point[0] + 1,
                        col_start=node.start_point[1],
                        col_end=node.end_point[1],
                    )
                )

            # Recursively visit children
            for child in node.named_children:
                visit_node(child, parent_name)

        # Start visiting from root
        visit_node(tree.root_node)

        return symbols

    def extract_symbols_javascript(
        self, file_path: str | Path
    ) -> list[CodeSymbol]:
        """
        Extract symbols from JavaScript/TypeScript file.

        Args:
            file_path: Path to JS/TS file

        Returns:
            List of code symbols
        """
        # Determine language
        ext = Path(file_path).suffix
        language = "typescript" if ext in [".ts", ".tsx"] else "javascript"

        tree = self.parse_file(file_path, language)
        if not tree:
            return []

        symbols = []

        with open(file_path, "r", encoding="utf-8") as f:
            source_code = f.read()

        def visit_node(node, parent_name: Optional[str] = None):
            """Recursively visit AST nodes."""

            if node.type in ["function_declaration", "function"]:
                # Extract function
                name_node = node.child_by_field_name("name")
                if name_node:
                    name = name_node.text.decode("utf8")
                    full_name = f"{parent_name}.{name}" if parent_name else name

                    # Get parameters
                    params_node = node.child_by_field_name("parameters")
                    params = []
                    if params_node:
                        for param in params_node.named_children:
                            if param.type in ["identifier", "required_parameter"]:
                                param_name = param.text.decode("utf8").split(":")[0]
                                params.append(param_name)

                    symbols.append(
                        CodeSymbol(
                            type="function",
                            name=name,
                            full_name=full_name,
                            line_start=node.start_point[0] + 1,
                            line_end=node.end_point[0] + 1,
                            col_start=node.start_point[1],
                            col_end=node.end_point[1],
                            signature=f"function {name}(...)",
                            parent=parent_name,
                            parameters=params,
                        )
                    )

            elif node.type == "class_declaration":
                # Extract class
                name_node = node.child_by_field_name("name")
                if name_node:
                    name = name_node.text.decode("utf8")
                    full_name = f"{parent_name}.{name}" if parent_name else name

                    symbols.append(
                        CodeSymbol(
                            type="class",
                            name=name,
                            full_name=full_name,
                            line_start=node.start_point[0] + 1,
                            line_end=node.end_point[0] + 1,
                            col_start=node.start_point[1],
                            col_end=node.end_point[1],
                            parent=parent_name,
                        )
                    )

                    # Visit methods in class
                    body_node = node.child_by_field_name("body")
                    if body_node:
                        for child in body_node.named_children:
                            visit_node(child, full_name)

                    return

            # Recursively visit children
            for child in node.named_children:
                visit_node(child, parent_name)

        # Start visiting from root
        visit_node(tree.root_node)

        return symbols

    def extract_symbols(
        self, file_path: str | Path, language: str
    ) -> list[CodeSymbol]:
        """
        Extract symbols from a file.

        Args:
            file_path: Path to file
            language: Programming language

        Returns:
            List of code symbols
        """
        if language == "python":
            return self.extract_symbols_python(file_path)
        elif language in ["javascript", "typescript"]:
            return self.extract_symbols_javascript(file_path)
        else:
            logger.warning(f"Symbol extraction not implemented for: {language}")
            return []

    def find_symbol_at_position(
        self, file_path: str | Path, line: int, column: int, language: str
    ) -> Optional[CodeSymbol]:
        """
        Find symbol at specific position.

        Args:
            file_path: Path to file
            line: Line number (1-indexed)
            column: Column number (0-indexed)
            language: Programming language

        Returns:
            CodeSymbol at position or None
        """
        symbols = self.extract_symbols(file_path, language)

        for symbol in symbols:
            if (
                symbol.line_start <= line <= symbol.line_end
                and symbol.col_start <= column <= symbol.col_end
            ):
                return symbol

        return None
