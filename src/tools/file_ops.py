"""File operation tools for reading, writing, and searching files."""

import glob as glob_module
import subprocess
from pathlib import Path

from diff_match_patch import diff_match_patch
from loguru import logger

from .base import FileToolBase, ToolParameter, ToolPermission, ToolResult


class FileReadTool(FileToolBase):
    """Tool for reading file contents."""

    name = "file_read"
    description = "Read contents of a file"
    permissions = [ToolPermission.READ]
    requires_confirmation = False
    parameters = [
        ToolParameter(
            name="file_path", type="string", description="Path to file to read"
        ),
        ToolParameter(
            name="start_line",
            type="integer",
            description="Starting line number (1-indexed)",
            required=False,
            default=1,
        ),
        ToolParameter(
            name="end_line",
            type="integer",
            description="Ending line number (inclusive)",
            required=False,
            default=None,
        ),
    ]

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
        """Execute file read."""
        # Get working_dir from kwargs (injected by registry) or use current dir
        working_dir = kwargs.get("working_dir", ".")

        # Use intelligent path resolution
        file_path = self.resolve_path(kwargs["file_path"], working_dir)
        start_line = kwargs.get("start_line", 1)
        end_line = kwargs.get("end_line")

        try:
            with open(file_path, "r", encoding="utf-8") as f:
                lines = f.readlines()

            # Apply line range
            if end_line:
                selected_lines = lines[start_line - 1 : end_line]
            else:
                selected_lines = lines[start_line - 1 :]

            content = "".join(selected_lines)

            return ToolResult(
                success=True,
                output=content,
                metadata={
                    "file_path": str(file_path),
                    "total_lines": len(lines),
                    "returned_lines": len(selected_lines),
                },
            )

        except UnicodeDecodeError:
            return ToolResult(
                success=False, error="File is not a text file (binary content detected)"
            )
        except Exception as e:
            return ToolResult(success=False, error=f"Error reading file: {str(e)}")


class FileWriteTool(FileToolBase):
    """Tool for writing file contents."""

    name = "file_write"
    description = "Write contents to a file (creates or overwrites)"
    permissions = [ToolPermission.WRITE]
    requires_confirmation = True
    parameters = [
        ToolParameter(
            name="file_path", type="string", description="Path to file to write"
        ),
        ToolParameter(
            name="content", type="string", description="Content to write to file"
        ),
        ToolParameter(
            name="create_dirs",
            type="boolean",
            description="Create parent directories if they don't exist",
            required=False,
            default=True,
        ),
    ]

    def validate_params(self, **kwargs) -> tuple[bool, str | None]:
        """Validate parameters."""
        file_path = kwargs.get("file_path")
        content = kwargs.get("content")

        if not file_path:
            return False, "file_path is required"
        if content is None:
            return False, "content is required"

        is_valid, error = self.validate_path(file_path)
        if not is_valid:
            return False, error

        return True, None

    async def execute(self, **kwargs) -> ToolResult:
        """Execute file write."""
        # Get working_dir from kwargs (injected by registry) or use current dir
        working_dir = kwargs.get("working_dir", ".")

        # Use intelligent path resolution
        file_path = self.resolve_path(kwargs["file_path"], working_dir)
        content = kwargs["content"]
        create_dirs = kwargs.get("create_dirs", True)

        try:
            # Create parent directories if needed
            if create_dirs and not file_path.parent.exists():
                logger.info(f"Creating parent directories for: {file_path.parent}")
                file_path.parent.mkdir(parents=True, exist_ok=True)

            # Write file
            with open(file_path, "w", encoding="utf-8") as f:
                f.write(content)

            return ToolResult(
                success=True,
                output=f"Successfully wrote {len(content)} characters to {file_path}",
                metadata={"file_path": str(file_path), "bytes_written": len(content)},
            )

        except Exception as e:
            return ToolResult(success=False, error=f"Error writing file: {str(e)}")


class FileEditTool(FileToolBase):
    """Tool for editing file contents using diff-match-patch."""

    name = "file_edit"
    description = "Edit a file by replacing old text with new text"
    permissions = [ToolPermission.WRITE]
    requires_confirmation = True
    parameters = [
        ToolParameter(
            name="file_path", type="string", description="Path to file to edit"
        ),
        ToolParameter(
            name="old_text",
            type="string",
            description="Text to replace (must exist in file)",
        ),
        ToolParameter(
            name="new_text", type="string", description="New text to insert"
        ),
    ]

    def validate_params(self, **kwargs) -> tuple[bool, str | None]:
        """Validate parameters."""
        file_path = kwargs.get("file_path")
        old_text = kwargs.get("old_text")
        new_text = kwargs.get("new_text")

        if not file_path:
            return False, "file_path is required"
        if old_text is None:
            return False, "old_text is required"
        if new_text is None:
            return False, "new_text is required"

        is_valid, error = self.validate_path(file_path)
        if not is_valid:
            return False, error

        if not Path(file_path).exists():
            return False, f"File does not exist: {file_path}"

        return True, None

    async def execute(self, **kwargs) -> ToolResult:
        """Execute file edit."""
        # Get working_dir from kwargs (injected by registry) or use current dir
        working_dir = kwargs.get("working_dir", ".")

        # Use intelligent path resolution
        file_path = self.resolve_path(kwargs["file_path"], working_dir)
        old_text = kwargs["old_text"]
        new_text = kwargs["new_text"]

        try:
            # Read current content
            with open(file_path, "r", encoding="utf-8") as f:
                current_content = f.read()

            # Check if old_text exists
            if old_text not in current_content:
                return ToolResult(
                    success=False,
                    error=f"Text to replace not found in file: {old_text[:50]}...",
                )

            # Count occurrences
            occurrences = current_content.count(old_text)
            if occurrences > 1:
                return ToolResult(
                    success=False,
                    error=f"Text appears {occurrences} times in file. "
                    "Please provide more context to make replacement unique.",
                )

            # Perform replacement
            new_content = current_content.replace(old_text, new_text)

            # Write back
            with open(file_path, "w", encoding="utf-8") as f:
                f.write(new_content)

            # Generate diff for display
            dmp = diff_match_patch()
            diffs = dmp.diff_main(current_content, new_content)
            dmp.diff_cleanupSemantic(diffs)

            return ToolResult(
                success=True,
                output=f"Successfully edited {file_path}",
                metadata={
                    "file_path": str(file_path),
                    "old_length": len(current_content),
                    "new_length": len(new_content),
                    "diff": diffs[:10],  # First 10 diff entries
                },
            )

        except Exception as e:
            return ToolResult(success=False, error=f"Error editing file: {str(e)}")


class GlobTool(FileToolBase):
    """Tool for finding files matching a pattern."""

    name = "glob"
    description = (
        "Find files and directories matching a glob pattern. Returns list of items with 'name' and 'type' (file/directory). "
        "REQUIRED: 'pattern' parameter must be provided. "
        "Examples: pattern='*' lists all items in current dir, pattern='*.py' finds Python files. "
        "For recursive search, use recursive=true. Default: non-recursive (current directory only). "
        "To filter results, check the 'type' field: 'directory' for folders, 'file' for files."
    )
    permissions = [ToolPermission.READ]
    requires_confirmation = False
    parameters = [
        ToolParameter(
            name="pattern",
            type="string",
            description="REQUIRED. Glob pattern to match files (e.g., '*.py', '**/*.js', '*' for all files)",
            required=True,
        ),
        ToolParameter(
            name="path",
            type="string",
            description="Base path to search from",
            required=False,
            default=".",
        ),
        ToolParameter(
            name="recursive",
            type="boolean",
            description="Search recursively (use True to search subdirectories)",
            required=False,
            default=False,
        ),
    ]

    def validate_params(self, **kwargs) -> tuple[bool, str | None]:
        """Validate parameters."""
        pattern = kwargs.get("pattern")
        if not pattern:
            return False, "pattern is required"

        return True, None

    async def execute(self, **kwargs) -> ToolResult:
        """Execute glob search."""
        pattern = kwargs["pattern"]
        base_path = Path(kwargs.get("path", ".")).expanduser().resolve()
        recursive = kwargs.get("recursive", False)

        try:
            if recursive:
                matches = list(base_path.glob(f"**/{pattern}"))
            else:
                matches = list(base_path.glob(pattern))

            # Build result with type information (file or directory)
            results = []
            for match in matches:
                relative_path = str(match.relative_to(base_path))
                item_type = "directory" if match.is_dir() else "file"
                results.append({"name": relative_path, "type": item_type})

            # Sort by name
            results = sorted(results, key=lambda x: x["name"])

            return ToolResult(
                success=True,
                output=results,
                metadata={
                    "pattern": pattern,
                    "count": len(results),
                    "directories": sum(1 for r in results if r["type"] == "directory"),
                    "files": sum(1 for r in results if r["type"] == "file"),
                },
            )

        except Exception as e:
            return ToolResult(success=False, error=f"Error globbing files: {str(e)}")


class GrepTool(FileToolBase):
    """Tool for searching file contents using ripgrep."""

    name = "grep"
    description = "Search for text pattern in files using ripgrep"
    permissions = [ToolPermission.READ]
    requires_confirmation = False
    parameters = [
        ToolParameter(
            name="pattern", type="string", description="Pattern to search for (regex)"
        ),
        ToolParameter(
            name="path",
            type="string",
            description="Path to search in",
            required=False,
            default=".",
        ),
        ToolParameter(
            name="file_pattern",
            type="string",
            description="File pattern to filter (e.g., '*.py')",
            required=False,
            default=None,
        ),
        ToolParameter(
            name="case_sensitive",
            type="boolean",
            description="Case sensitive search",
            required=False,
            default=True,
        ),
    ]

    def validate_params(self, **kwargs) -> tuple[bool, str | None]:
        """Validate parameters."""
        pattern = kwargs.get("pattern")
        if not pattern:
            return False, "pattern is required"

        return True, None

    async def execute(self, **kwargs) -> ToolResult:
        """Execute grep search."""
        pattern = kwargs["pattern"]
        path = kwargs.get("path", ".")
        file_pattern = kwargs.get("file_pattern")
        case_sensitive = kwargs.get("case_sensitive", True)

        try:
            # Build ripgrep command
            cmd = ["rg", "--json", pattern, path]

            if file_pattern:
                cmd.extend(["-g", file_pattern])

            if not case_sensitive:
                cmd.append("-i")

            # Execute ripgrep
            result = subprocess.run(cmd, capture_output=True, text=True, timeout=30)

            if result.returncode == 1:
                # No matches found
                return ToolResult(
                    success=True, output=[], metadata={"pattern": pattern, "count": 0}
                )
            elif result.returncode != 0:
                return ToolResult(
                    success=False,
                    error=f"ripgrep error: {result.stderr}",
                )

            # Parse JSON output
            import json

            matches = []
            for line in result.stdout.strip().split("\n"):
                if not line:
                    continue
                try:
                    data = json.loads(line)
                    if data.get("type") == "match":
                        match_data = data.get("data", {})
                        matches.append(
                            {
                                "file": match_data.get("path", {}).get("text"),
                                "line": match_data.get("line_number"),
                                "text": match_data.get("lines", {}).get("text"),
                            }
                        )
                except json.JSONDecodeError:
                    continue

            return ToolResult(
                success=True,
                output=matches,
                metadata={"pattern": pattern, "count": len(matches)},
            )

        except FileNotFoundError:
            return ToolResult(
                success=False,
                error="ripgrep (rg) not found. Install with: sudo apt install ripgrep",
            )
        except subprocess.TimeoutExpired:
            return ToolResult(success=False, error="Search timed out after 30 seconds")
        except Exception as e:
            return ToolResult(success=False, error=f"Error searching: {str(e)}")
