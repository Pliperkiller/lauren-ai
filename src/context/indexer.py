"""Code indexer for extracting and indexing code chunks."""

import ast
from pathlib import Path
from typing import Any

from loguru import logger
from rich.console import Console
from rich.progress import (
    BarColumn,
    Progress,
    SpinnerColumn,
    TextColumn,
    TimeElapsedColumn,
)

from ..memory.database import Database
from ..memory.vector_store import CodeChunk, VectorStore

console = Console()


class CodeIndexer:
    """Indexes code files for semantic search."""

    def __init__(self, database: Database, vector_store: VectorStore):
        """
        Initialize code indexer.

        Args:
            database: Database instance
            vector_store: Vector store instance
        """
        self.database = database
        self.vector_store = vector_store

        # Supported file extensions
        self.supported_extensions = {
            ".py": "python",
            ".js": "javascript",
            ".ts": "typescript",
            ".jsx": "javascript",
            ".tsx": "typescript",
            ".c": "c",
            ".h": "c",
            ".cpp": "cpp",
            ".hpp": "cpp",
            ".go": "go",
            ".rs": "rust",
            ".java": "java",
        }

    def should_index_file(self, file_path: Path) -> bool:
        """Check if file should be indexed."""
        # Check extension
        if file_path.suffix not in self.supported_extensions:
            return False

        # Skip hidden files and directories
        if any(part.startswith(".") for part in file_path.parts):
            return False

        # Skip common non-source directories
        skip_dirs = {
            "node_modules",
            "venv",
            "env",
            ".venv",
            "__pycache__",
            "build",
            "dist",
            ".git",
            ".pytest_cache",
            "htmlcov",
        }

        if any(skip_dir in file_path.parts for skip_dir in skip_dirs):
            return False

        # Check file size (skip very large files > 1MB)
        try:
            if file_path.stat().st_size > 1_000_000:
                logger.warning(f"Skipping large file: {file_path}")
                return False
        except Exception:
            return False

        return True

    def extract_chunks_python(self, file_path: Path) -> list[CodeChunk]:
        """
        Extract code chunks from Python file using AST.

        Args:
            file_path: Path to Python file

        Returns:
            List of code chunks
        """
        chunks = []

        try:
            with open(file_path, "r", encoding="utf-8") as f:
                content = f.read()
                lines = content.splitlines()

            # Parse AST
            tree = ast.parse(content)

            chunk_index = 0

            # Extract functions and classes
            for node in ast.walk(tree):
                if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                    # Get function source
                    line_start = node.lineno
                    line_end = node.end_lineno or line_start

                    func_lines = lines[line_start - 1 : line_end]
                    func_content = "\n".join(func_lines)

                    chunks.append(
                        CodeChunk(
                            content=func_content,
                            file_path=str(file_path),
                            line_start=line_start,
                            line_end=line_end,
                            chunk_index=chunk_index,
                            chunk_type="function",
                            language="python",
                        )
                    )
                    chunk_index += 1

                elif isinstance(node, ast.ClassDef):
                    # Get class source
                    line_start = node.lineno
                    line_end = node.end_lineno or line_start

                    class_lines = lines[line_start - 1 : line_end]
                    class_content = "\n".join(class_lines)

                    chunks.append(
                        CodeChunk(
                            content=class_content,
                            file_path=str(file_path),
                            line_start=line_start,
                            line_end=line_end,
                            chunk_index=chunk_index,
                            chunk_type="class",
                            language="python",
                        )
                    )
                    chunk_index += 1

            # If no chunks extracted, create chunks from whole file
            if not chunks:
                chunks.append(
                    CodeChunk(
                        content=content,
                        file_path=str(file_path),
                        line_start=1,
                        line_end=len(lines),
                        chunk_index=0,
                        chunk_type="module",
                        language="python",
                    )
                )

        except SyntaxError as e:
            logger.warning(f"Syntax error in {file_path}: {e}")
            # Index file as-is
            try:
                with open(file_path, "r", encoding="utf-8") as f:
                    content = f.read()
                chunks.append(
                    CodeChunk(
                        content=content,
                        file_path=str(file_path),
                        line_start=1,
                        line_end=len(content.splitlines()),
                        chunk_index=0,
                        chunk_type="module",
                        language="python",
                    )
                )
            except Exception:
                pass

        except Exception as e:
            logger.error(f"Error extracting chunks from {file_path}: {e}")

        return chunks

    def extract_chunks_generic(
        self, file_path: Path, language: str
    ) -> list[CodeChunk]:
        """
        Extract chunks from non-Python files using simple line-based chunking.

        Args:
            file_path: Path to file
            language: Programming language

        Returns:
            List of code chunks
        """
        chunks = []

        try:
            with open(file_path, "r", encoding="utf-8") as f:
                content = f.read()
                lines = content.splitlines()

            # Simple chunking: split by blank lines or every ~50 lines
            chunk_size = 50
            overlap = 5

            for i in range(0, len(lines), chunk_size - overlap):
                chunk_lines = lines[i : i + chunk_size]
                if not chunk_lines:
                    continue

                chunk_content = "\n".join(chunk_lines)

                chunks.append(
                    CodeChunk(
                        content=chunk_content,
                        file_path=str(file_path),
                        line_start=i + 1,
                        line_end=min(i + chunk_size, len(lines)),
                        chunk_index=len(chunks),
                        chunk_type="code_block",
                        language=language,
                    )
                )

        except Exception as e:
            logger.error(f"Error reading {file_path}: {e}")

        return chunks

    def extract_chunks(self, file_path: Path) -> list[CodeChunk]:
        """
        Extract code chunks from a file.

        Args:
            file_path: Path to file

        Returns:
            List of code chunks
        """
        language = self.supported_extensions.get(file_path.suffix)

        if language == "python":
            return self.extract_chunks_python(file_path)
        else:
            return self.extract_chunks_generic(file_path, language)

    def index_file(self, project_id: int, project_name: str, file_path: Path) -> int:
        """
        Index a single file.

        Args:
            project_id: Project ID
            project_name: Project name
            file_path: Path to file

        Returns:
            Number of chunks indexed
        """
        if not self.should_index_file(file_path):
            return 0

        # Extract chunks
        chunks = self.extract_chunks(file_path)

        if not chunks:
            return 0

        # Delete existing chunks for this file
        self.database.delete_chunks_by_file(project_id, str(file_path))
        self.vector_store.delete_file_chunks(project_name, str(file_path))

        # Index in vector store
        indexed = self.vector_store.index_chunks(project_name, chunks)

        # Save to database
        for chunk in chunks:
            try:
                self.database.save_indexed_chunk(
                    project_id=project_id,
                    file_path=chunk.file_path,
                    chunk_index=chunk.chunk_index,
                    content=chunk.content,
                    content_hash=chunk.content_hash,
                    line_start=chunk.line_start,
                    line_end=chunk.line_end,
                    chunk_type=chunk.chunk_type,
                    vector_id=chunk.vector_id,
                )
            except Exception as e:
                logger.warning(f"Error saving chunk to database: {e}")

        return indexed

    def index_project(
        self, project_path: str, force: bool = False
    ) -> dict[str, Any]:
        """
        Index an entire project.

        Args:
            project_path: Path to project root
            force: Force re-indexing even if already indexed

        Returns:
            Dictionary with indexing statistics
        """
        project_path_obj = Path(project_path).expanduser().resolve()

        if not project_path_obj.exists():
            raise FileNotFoundError(f"Project path does not exist: {project_path}")

        # Detect project info
        from .manager import ContextManager

        context_manager = ContextManager(str(project_path_obj))
        project_context = context_manager.detect_project()

        # Get or create project in database
        project = self.database.get_or_create_project(
            name=project_context.name,
            path=str(project_path_obj),
            language=project_context.language,
            framework=project_context.framework,
        )

        # Check if already indexed recently (unless force)
        if not force and project.last_indexed:
            from datetime import datetime, timedelta

            if datetime.now() - project.last_indexed < timedelta(hours=1):
                console.print(
                    f"[yellow]Project was indexed less than 1 hour ago. "
                    f"Use --force to re-index.[/yellow]"
                )
                return {
                    "project_id": project.id,
                    "project_name": project.name,
                    "files_indexed": 0,
                    "chunks_indexed": 0,
                    "skipped": True,
                }

        # Find all files
        all_files = []
        for ext in self.supported_extensions.keys():
            all_files.extend(project_path_obj.rglob(f"*{ext}"))

        # Filter files that should be indexed
        files_to_index = [f for f in all_files if self.should_index_file(f)]

        console.print(
            f"\n[bold cyan]Indexing project:[/bold cyan] {project.name}"
        )
        console.print(f"[cyan]Path:[/cyan] {project_path_obj}")
        console.print(f"[cyan]Files to index:[/cyan] {len(files_to_index)}")

        # Index files with progress bar
        total_chunks = 0

        with Progress(
            SpinnerColumn(),
            TextColumn("[progress.description]{task.description}"),
            BarColumn(),
            TextColumn("[progress.percentage]{task.percentage:>3.0f}%"),
            TimeElapsedColumn(),
            console=console,
        ) as progress:
            task = progress.add_task(
                "[cyan]Indexing files...", total=len(files_to_index)
            )

            for file_path in files_to_index:
                try:
                    chunks = self.index_file(project.id, project.name, file_path)
                    total_chunks += chunks
                    progress.advance(task)
                except Exception as e:
                    logger.error(f"Error indexing {file_path}: {e}")
                    progress.advance(task)

        # Update project's last_indexed
        self.database.update_project_indexed(project.id)

        stats = {
            "project_id": project.id,
            "project_name": project.name,
            "files_indexed": len(files_to_index),
            "chunks_indexed": total_chunks,
            "skipped": False,
        }

        console.print(f"\n[bold green]✓ Indexing complete![/bold green]")
        console.print(f"[green]Files indexed:[/green] {stats['files_indexed']}")
        console.print(f"[green]Chunks indexed:[/green] {stats['chunks_indexed']}")

        return stats
