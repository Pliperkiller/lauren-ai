"""Base classes for tools that the agent can use."""

from abc import ABC, abstractmethod
from enum import Enum
from pathlib import Path
from typing import Any

from pydantic import BaseModel, Field


class ToolPermission(Enum):
    """Permissions required by tools."""

    READ = "read"  # Read files or data
    WRITE = "write"  # Write/modify files
    EXECUTE = "execute"  # Execute commands
    SUDO = "sudo"  # Requires sudo/root privileges
    NETWORK = "network"  # Network access


class ToolResult(BaseModel):
    """Result from tool execution."""

    success: bool = Field(..., description="Whether the tool executed successfully")
    output: Any = Field(None, description="Output from the tool")
    error: str | None = Field(None, description="Error message if failed")
    metadata: dict[str, Any] = Field(
        default_factory=dict, description="Additional metadata"
    )

    def __str__(self) -> str:
        """String representation of result."""
        if self.success:
            return f"Success: {self.output}"
        else:
            return f"Error: {self.error}"


class ToolParameter(BaseModel):
    """Parameter definition for a tool."""

    name: str
    type: str  # "string", "integer", "boolean", "array", "object"
    description: str
    required: bool = True
    default: Any = None


class BaseTool(ABC):
    """Base class for all tools."""

    # Tool metadata (override in subclasses)
    name: str = "base_tool"
    description: str = "Base tool class"
    permissions: list[ToolPermission] = []
    requires_confirmation: bool = False
    parameters: list[ToolParameter] = []

    @abstractmethod
    async def execute(self, **kwargs) -> ToolResult:
        """
        Execute the tool.

        Args:
            **kwargs: Tool-specific parameters

        Returns:
            ToolResult with success status and output
        """
        pass

    @abstractmethod
    def validate_params(self, **kwargs) -> tuple[bool, str | None]:
        """
        Validate parameters before execution.

        Args:
            **kwargs: Parameters to validate

        Returns:
            Tuple of (is_valid, error_message)
        """
        pass

    def get_schema(self) -> dict[str, Any]:
        """
        Get tool schema for LLM function calling.

        Returns:
            Dictionary with tool schema in OpenAI function calling format
        """
        properties = {}
        required = []

        for param in self.parameters:
            properties[param.name] = {
                "type": param.type,
                "description": param.description,
            }
            if param.default is not None:
                properties[param.name]["default"] = param.default

            if param.required:
                required.append(param.name)

        return {
            "type": "function",
            "function": {
                "name": self.name,
                "description": self.description,
                "parameters": {
                    "type": "object",
                    "properties": properties,
                    "required": required,
                },
            },
        }

    def get_permissions_summary(self) -> str:
        """Get human-readable summary of permissions."""
        if not self.permissions:
            return "No special permissions required"

        perms = ", ".join([p.value for p in self.permissions])
        return f"Requires: {perms}"

    async def safe_execute(self, **kwargs) -> ToolResult:
        """
        Safely execute tool with validation.

        Args:
            **kwargs: Tool parameters

        Returns:
            ToolResult
        """
        # Validate parameters
        is_valid, error_msg = self.validate_params(**kwargs)
        if not is_valid:
            return ToolResult(
                success=False, error=f"Parameter validation failed: {error_msg}"
            )

        # Execute
        try:
            result = await self.execute(**kwargs)
            return result
        except Exception as e:
            return ToolResult(success=False, error=f"Tool execution failed: {str(e)}")

    def __repr__(self) -> str:
        """String representation."""
        return f"<Tool: {self.name}>"


class FileToolBase(BaseTool):
    """Base class for file operation tools."""

    def __init__(self, working_dir: str = "."):
        """Initialize file tool.

        Args:
            working_dir: Working directory for resolving relative paths
        """
        super().__init__()
        self.working_dir = working_dir

    def resolve_path(self, path: str, working_dir: str | None = None) -> Path:
        """
        Intelligently resolve file path, handling relative and absolute paths.

        Args:
            path: Path to resolve (can be absolute, relative, or start with ~)
            working_dir: Working directory for relative paths (defaults to self.working_dir)

        Returns:
            Resolved Path object

        Examples:
            ~/code/test -> /home/user/code/test
            code/test -> {working_dir}/code/test
            /code/test -> Try as absolute, if fails try {working_dir}/code/test
        """
        base_dir = Path(working_dir or self.working_dir).expanduser().resolve()

        # Handle ~ expansion
        if path.startswith("~"):
            return Path(path).expanduser().resolve()

        # Handle absolute paths
        if path.startswith("/"):
            abs_path = Path(path)
            home = Path.home()

            # First, try as a real absolute path
            try:
                resolved = abs_path.resolve()
                # Check if it's under user's home directory
                if str(resolved).startswith(str(home)):
                    return resolved
                # Check if parent directory exists (for new files)
                if abs_path.parent.exists():
                    return resolved
            except:
                pass

            # Not a valid absolute path, treat as relative
            # Try to intelligently resolve by checking if it matches a known directory structure
            relative_part = path.lstrip("/")

            # Check if path starts with the same directory name as working_dir
            # Example: path="/code/test", working_dir="/home/user/code" → use parent of working_dir
            working_dir_name = base_dir.name
            if relative_part.startswith(working_dir_name + "/"):
                # Use parent of working_dir to avoid duplication
                # /code/test with working_dir=/home/user/code → /home/user/code/test
                return (base_dir.parent / relative_part).resolve()

            # Otherwise, resolve from working_dir
            return (base_dir / relative_part).resolve()

        # Handle relative paths
        return (base_dir / path).resolve()

    def validate_path(self, path: str) -> tuple[bool, str | None]:
        """
        Validate file path for safety.

        Args:
            path: File path to validate

        Returns:
            Tuple of (is_valid, error_message)
        """
        from pathlib import Path

        # Dangerous paths that should never be accessed
        dangerous_paths = [
            "/etc/passwd",
            "/etc/shadow",
            "/boot/",
            "/.ssh/id_rsa",
            "/.ssh/id_ed25519",
            "/.ssh/id_ecdsa",
        ]

        try:
            resolved_path = Path(path).expanduser().resolve()

            # Check against dangerous paths
            for dangerous in dangerous_paths:
                if str(resolved_path).startswith(dangerous) or dangerous in str(
                    resolved_path
                ):
                    return False, f"Access denied to sensitive path: {dangerous}"

            return True, None

        except Exception as e:
            return False, f"Invalid path: {str(e)}"


class CommandToolBase(BaseTool):
    """Base class for command execution tools."""

    # Dangerous commands that should be blocked
    DANGEROUS_COMMANDS = [
        "rm -rf /",
        "dd if=/dev/zero",
        "mkfs",
        ":(){ :|:& };:",  # Fork bomb
        "> /dev/sda",
        "chmod -R 777 /",
    ]

    def __init__(self):
        """Initialize command tool."""
        super().__init__()

    def validate_command(self, command: str) -> tuple[bool, str | None]:
        """
        Validate command for safety.

        Args:
            command: Command to validate

        Returns:
            Tuple of (is_valid, error_message)
        """
        # Check for dangerous patterns
        for dangerous in self.DANGEROUS_COMMANDS:
            if dangerous in command:
                return (
                    False,
                    f"Command blocked for safety: contains '{dangerous}'",
                )

        # Check for suspicious patterns
        if "rm -rf" in command and "/" in command.split("rm -rf")[1][:10]:
            return False, "Potentially dangerous rm -rf command blocked"

        return True, None
