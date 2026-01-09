"""Bash command execution tool."""

import asyncio
import shlex

from loguru import logger

from .base import CommandToolBase, ToolParameter, ToolPermission, ToolResult


class BashTool(CommandToolBase):
    """Tool for executing bash commands."""

    name = "bash"
    description = "Execute a bash command and return output"
    permissions = [ToolPermission.EXECUTE]
    requires_confirmation = False
    parameters = [
        ToolParameter(
            name="command", type="string", description="Bash command to execute"
        ),
        ToolParameter(
            name="timeout",
            type="integer",
            description="Timeout in seconds",
            required=False,
            default=30,
        ),
        ToolParameter(
            name="working_dir",
            type="string",
            description="Working directory for command",
            required=False,
            default=".",
        ),
    ]

    def validate_params(self, **kwargs) -> tuple[bool, str | None]:
        """Validate parameters."""
        command = kwargs.get("command")
        if not command:
            return False, "command is required"

        is_valid, error = self.validate_command(command)
        if not is_valid:
            return False, error

        if "sudo" in command:
            return False, "sudo commands are not allowed via bash tool (use system_config tool)"

        return True, None

    async def execute(self, **kwargs) -> ToolResult:
        """Execute bash command."""
        command = kwargs["command"]
        timeout = kwargs.get("timeout", 30)
        working_dir = kwargs.get("working_dir", ".")

        logger.info(f"Executing bash command: {command}")

        try:
            # Create subprocess
            process = await asyncio.create_subprocess_shell(
                command,
                stdout=asyncio.subprocess.PIPE,
                stderr=asyncio.subprocess.PIPE,
                cwd=working_dir,
            )

            # Wait for completion with timeout
            try:
                stdout, stderr = await asyncio.wait_for(
                    process.communicate(), timeout=timeout
                )
            except asyncio.TimeoutError:
                process.kill()
                await process.wait()
                return ToolResult(
                    success=False,
                    error=f"Command timed out after {timeout} seconds",
                )

            # Decode output
            stdout_text = stdout.decode("utf-8", errors="replace")
            stderr_text = stderr.decode("utf-8", errors="replace")

            # Check return code
            if process.returncode == 0:
                return ToolResult(
                    success=True,
                    output=stdout_text,
                    metadata={
                        "return_code": 0,
                        "stderr": stderr_text if stderr_text else None,
                    },
                )
            else:
                return ToolResult(
                    success=False,
                    error=f"Command failed with code {process.returncode}",
                    output={"stdout": stdout_text, "stderr": stderr_text},
                )

        except Exception as e:
            logger.error(f"Error executing bash command: {e}")
            return ToolResult(
                success=False, error=f"Error executing command: {str(e)}"
            )


class SafeBashTool(BashTool):
    """Safer version of BashTool with whitelist of allowed commands."""

    name = "safe_bash"
    description = "Execute safe bash commands (limited to whitelist)"
    requires_confirmation = False

    # Whitelist of safe commands
    ALLOWED_COMMANDS = [
        "ls",
        "pwd",
        "echo",
        "cat",
        "grep",
        "find",
        "git",
        "python",
        "python3",
        "pip",
        "npm",
        "node",
        "which",
        "whoami",
        "date",
        "uname",
        "df",
        "du",
        "ps",
        "top",
        "htop",
        "free",
    ]

    def validate_params(self, **kwargs) -> tuple[bool, str | None]:
        """Validate parameters with whitelist check."""
        # First, do standard validation
        is_valid, error = super().validate_params(**kwargs)
        if not is_valid:
            return False, error

        # Check whitelist
        command = kwargs.get("command", "")
        cmd_parts = shlex.split(command)
        if not cmd_parts:
            return False, "Empty command"

        base_command = cmd_parts[0].split("/")[-1]  # Handle full paths

        if base_command not in self.ALLOWED_COMMANDS:
            return (
                False,
                f"Command '{base_command}' not in allowed list. "
                f"Allowed: {', '.join(self.ALLOWED_COMMANDS)}",
            )

        return True, None
