"""Registry for managing and executing tools."""

from typing import Any

from loguru import logger
from pydantic import BaseModel

from .base import BaseTool, ToolPermission, ToolResult


class UserContext(BaseModel):
    """Context about the user and their permissions."""

    auto_approve: bool = False  # Auto-approve confirmations
    allowed_permissions: list[ToolPermission] = list(ToolPermission)  # All by default
    working_directory: str = "."
    project_path: str | None = None


class ToolsRegistry:
    """Central registry for all tools."""

    def __init__(self):
        """Initialize tools registry."""
        self._tools: dict[str, BaseTool] = {}
        self._execution_log: list[dict[str, Any]] = []
        logger.info("Initialized ToolsRegistry")

    def register(self, tool: BaseTool) -> None:
        """
        Register a tool.

        Args:
            tool: Tool instance to register
        """
        if tool.name in self._tools:
            logger.warning(f"Tool {tool.name} already registered, overwriting")

        self._tools[tool.name] = tool
        logger.debug(
            f"Registered tool: {tool.name} (permissions: {tool.get_permissions_summary()})"
        )

    def register_multiple(self, tools: list[BaseTool]) -> None:
        """
        Register multiple tools at once.

        Args:
            tools: List of tool instances
        """
        for tool in tools:
            self.register(tool)

    def get_tool(self, name: str) -> BaseTool | None:
        """
        Get a tool by name.

        Args:
            name: Tool name

        Returns:
            Tool instance or None if not found
        """
        return self._tools.get(name)

    def list_tools(self) -> list[str]:
        """
        List all registered tool names.

        Returns:
            List of tool names
        """
        return list(self._tools.keys())

    def get_tools_schema(self) -> list[dict[str, Any]]:
        """
        Get schemas of all tools for LLM function calling.

        Returns:
            List of tool schemas
        """
        return [tool.get_schema() for tool in self._tools.values()]

    async def execute(
        self, tool_name: str, params: dict[str, Any], user_context: UserContext
    ) -> ToolResult:
        """
        Execute a tool with validation and permission checks.

        Args:
            tool_name: Name of the tool to execute
            params: Parameters for the tool
            user_context: User context with permissions

        Returns:
            ToolResult with execution outcome
        """
        # Get tool
        tool = self.get_tool(tool_name)
        if not tool:
            error_msg = f"Tool '{tool_name}' not found"
            logger.error(error_msg)
            return ToolResult(success=False, error=error_msg)

        logger.info(f"Executing tool: {tool_name} with params: {params}")

        # Check permissions
        if not self._check_permissions(tool, user_context):
            error_msg = (
                f"Permission denied for tool '{tool_name}'. "
                f"Required: {tool.get_permissions_summary()}"
            )
            logger.warning(error_msg)
            return ToolResult(success=False, error=error_msg)

        # Check if confirmation is needed
        if tool.requires_confirmation and not user_context.auto_approve:
            if not await self._ask_confirmation(tool, params):
                error_msg = "User cancelled operation"
                logger.info(error_msg)
                return ToolResult(success=False, error=error_msg)

        # Inject working_directory for file tools
        if tool_name in ["glob", "grep"] and params.get("path") in [".", None]:
            params["path"] = user_context.working_directory
            logger.debug(f"Injected working_directory for {tool_name}: {params['path']}")

        # Inject working_directory for file operations (read, write, edit)
        if tool_name in ["file_read", "file_write", "file_edit"]:
            params["working_dir"] = user_context.working_directory
            logger.debug(f"Injected working_dir for {tool_name}: {params['working_dir']}")

        # Execute tool safely
        try:
            result = await tool.safe_execute(**params)

            # Log execution
            self._log_execution(tool, params, result, user_context)

            return result

        except Exception as e:
            error_msg = f"Unexpected error executing tool: {str(e)}"
            logger.error(error_msg, exc_info=True)
            return ToolResult(success=False, error=error_msg)

    def _check_permissions(
        self, tool: BaseTool, user_context: UserContext
    ) -> bool:
        """
        Check if user has required permissions for tool.

        Args:
            tool: Tool to check
            user_context: User context

        Returns:
            True if user has all required permissions
        """
        for permission in tool.permissions:
            if permission not in user_context.allowed_permissions:
                return False
        return True

    async def _ask_confirmation(
        self, tool: BaseTool, params: dict[str, Any]
    ) -> bool:
        """
        Ask user for confirmation before executing tool.

        Args:
            tool: Tool to execute
            params: Parameters

        Returns:
            True if user confirms, False otherwise
        """
        from rich.console import Console
        from rich.panel import Panel

        console = Console()

        console.print(
            Panel(
                f"[bold yellow]Tool:[/bold yellow] {tool.name}\n"
                f"[bold yellow]Description:[/bold yellow] {tool.description}\n"
                f"[bold yellow]Parameters:[/bold yellow] {params}\n"
                f"[bold yellow]Permissions:[/bold yellow] {tool.get_permissions_summary()}",
                title="[bold red]Confirmation Required[/bold red]",
            )
        )

        response = input("Execute this tool? [y/N]: ")
        return response.lower() in ["y", "yes"]

    def _log_execution(
        self,
        tool: BaseTool,
        params: dict[str, Any],
        result: ToolResult,
        user_context: UserContext,
    ) -> None:
        """
        Log tool execution.

        Args:
            tool: Tool that was executed
            params: Parameters used
            result: Execution result
            user_context: User context
        """
        from datetime import datetime

        log_entry = {
            "timestamp": datetime.now().isoformat(),
            "tool": tool.name,
            "params": params,
            "success": result.success,
            "error": result.error,
            "user_context": {
                "auto_approve": user_context.auto_approve,
                "project_path": user_context.project_path,
            },
        }

        self._execution_log.append(log_entry)

        # Also log to loguru
        if result.success:
            logger.info(f"Tool {tool.name} executed successfully")
        else:
            logger.warning(f"Tool {tool.name} failed: {result.error}")

    def get_execution_log(self, limit: int | None = None) -> list[dict[str, Any]]:
        """
        Get execution log.

        Args:
            limit: Maximum number of entries to return (most recent first)

        Returns:
            List of log entries
        """
        if limit:
            return self._execution_log[-limit:]
        return self._execution_log.copy()

    def clear_log(self) -> None:
        """Clear execution log."""
        self._execution_log.clear()
        logger.info("Cleared execution log")

    def get_stats(self) -> dict[str, Any]:
        """
        Get usage statistics.

        Returns:
            Dictionary with statistics
        """
        total_executions = len(self._execution_log)
        successful = sum(1 for entry in self._execution_log if entry["success"])
        failed = total_executions - successful

        tool_usage = {}
        for entry in self._execution_log:
            tool_name = entry["tool"]
            tool_usage[tool_name] = tool_usage.get(tool_name, 0) + 1

        return {
            "total_executions": total_executions,
            "successful": successful,
            "failed": failed,
            "success_rate": successful / total_executions if total_executions > 0 else 0,
            "tool_usage": tool_usage,
            "registered_tools": len(self._tools),
        }
