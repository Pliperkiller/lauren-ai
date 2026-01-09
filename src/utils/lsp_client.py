"""LSP (Language Server Protocol) client for code intelligence."""

import asyncio
import json
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Optional

from loguru import logger


@dataclass
class Location:
    """Represents a location in a file."""

    file_path: str
    line: int  # 0-indexed
    character: int  # 0-indexed


@dataclass
class SymbolInformation:
    """Information about a code symbol."""

    name: str
    kind: int  # LSP SymbolKind
    location: Location
    container_name: Optional[str] = None


@dataclass
class Hover:
    """Hover information for a symbol."""

    contents: str
    location: Location


class LSPClient:
    """Simple LSP client for basic language server operations."""

    # LSP SymbolKind mapping
    SYMBOL_KIND = {
        1: "File",
        2: "Module",
        3: "Namespace",
        4: "Package",
        5: "Class",
        6: "Method",
        7: "Property",
        8: "Field",
        9: "Constructor",
        10: "Enum",
        11: "Interface",
        12: "Function",
        13: "Variable",
        14: "Constant",
        15: "String",
        16: "Number",
        17: "Boolean",
        18: "Array",
    }

    def __init__(self, language_server_command: list[str]):
        """
        Initialize LSP client.

        Args:
            language_server_command: Command to start language server
        """
        self.command = language_server_command
        self.process: Optional[asyncio.subprocess.Process] = None
        self.request_id = 0
        self.initialized = False

        logger.info(f"Initialized LSP client with command: {' '.join(language_server_command)}")

    async def start(self):
        """Start the language server."""
        try:
            self.process = await asyncio.create_subprocess_exec(
                *self.command,
                stdin=asyncio.subprocess.PIPE,
                stdout=asyncio.subprocess.PIPE,
                stderr=asyncio.subprocess.PIPE,
            )

            logger.info("Language server process started")

            # Send initialize request
            await self._send_request(
                "initialize",
                {
                    "processId": None,
                    "rootUri": None,
                    "capabilities": {},
                },
            )

            # Read initialize response
            response = await self._read_response()

            if response and "result" in response:
                self.initialized = True
                logger.info("Language server initialized")

                # Send initialized notification
                await self._send_notification("initialized", {})

            return self.initialized

        except Exception as e:
            logger.error(f"Error starting language server: {e}")
            return False

    async def stop(self):
        """Stop the language server."""
        if self.process:
            await self._send_request("shutdown", {})
            await self._send_notification("exit", {})

            try:
                await asyncio.wait_for(self.process.wait(), timeout=5.0)
            except asyncio.TimeoutError:
                self.process.kill()
                await self.process.wait()

            logger.info("Language server stopped")

    async def _send_request(self, method: str, params: dict) -> int:
        """Send a JSON-RPC request."""
        if not self.process or not self.process.stdin:
            raise RuntimeError("Language server not started")

        self.request_id += 1
        request = {
            "jsonrpc": "2.0",
            "id": self.request_id,
            "method": method,
            "params": params,
        }

        content = json.dumps(request)
        message = f"Content-Length: {len(content)}\r\n\r\n{content}"

        self.process.stdin.write(message.encode("utf-8"))
        await self.process.stdin.drain()

        return self.request_id

    async def _send_notification(self, method: str, params: dict):
        """Send a JSON-RPC notification (no response expected)."""
        if not self.process or not self.process.stdin:
            raise RuntimeError("Language server not started")

        notification = {
            "jsonrpc": "2.0",
            "method": method,
            "params": params,
        }

        content = json.dumps(notification)
        message = f"Content-Length: {len(content)}\r\n\r\n{content}"

        self.process.stdin.write(message.encode("utf-8"))
        await self.process.stdin.drain()

    async def _read_response(self, timeout: float = 5.0) -> Optional[dict]:
        """Read a JSON-RPC response."""
        if not self.process or not self.process.stdout:
            return None

        try:
            # Read headers
            headers = {}
            while True:
                line = await asyncio.wait_for(
                    self.process.stdout.readline(), timeout=timeout
                )
                line = line.decode("utf-8").strip()

                if not line:
                    break

                if ":" in line:
                    key, value = line.split(":", 1)
                    headers[key.strip()] = value.strip()

            # Read content
            content_length = int(headers.get("Content-Length", 0))
            if content_length == 0:
                return None

            content = await asyncio.wait_for(
                self.process.stdout.read(content_length), timeout=timeout
            )
            response = json.loads(content.decode("utf-8"))

            return response

        except asyncio.TimeoutError:
            logger.warning("Timeout reading LSP response")
            return None
        except Exception as e:
            logger.error(f"Error reading LSP response: {e}")
            return None

    async def go_to_definition(
        self, file_path: str, line: int, character: int
    ) -> Optional[list[Location]]:
        """
        Get definition location for symbol at position.

        Args:
            file_path: File path
            line: Line number (0-indexed)
            character: Character offset (0-indexed)

        Returns:
            List of definition locations
        """
        if not self.initialized:
            return None

        file_uri = Path(file_path).as_uri()

        # Send textDocument/didOpen
        await self._send_notification(
            "textDocument/didOpen",
            {
                "textDocument": {
                    "uri": file_uri,
                    "languageId": "python",
                    "version": 1,
                    "text": open(file_path).read(),
                }
            },
        )

        # Send definition request
        request_id = await self._send_request(
            "textDocument/definition",
            {
                "textDocument": {"uri": file_uri},
                "position": {"line": line, "character": character},
            },
        )

        # Read response
        response = await self._read_response()

        if response and "result" in response:
            result = response["result"]

            if isinstance(result, dict):
                result = [result]

            locations = []
            for loc in result:
                uri = loc.get("uri", "")
                range_data = loc.get("range", {})
                start = range_data.get("start", {})

                locations.append(
                    Location(
                        file_path=uri.replace("file://", ""),
                        line=start.get("line", 0),
                        character=start.get("character", 0),
                    )
                )

            return locations

        return None

    async def find_references(
        self, file_path: str, line: int, character: int
    ) -> Optional[list[Location]]:
        """
        Find all references to symbol at position.

        Args:
            file_path: File path
            line: Line number (0-indexed)
            character: Character offset (0-indexed)

        Returns:
            List of reference locations
        """
        if not self.initialized:
            return None

        file_uri = Path(file_path).as_uri()

        # Send references request
        request_id = await self._send_request(
            "textDocument/references",
            {
                "textDocument": {"uri": file_uri},
                "position": {"line": line, "character": character},
                "context": {"includeDeclaration": True},
            },
        )

        # Read response
        response = await self._read_response()

        if response and "result" in response:
            result = response["result"]

            locations = []
            for loc in result:
                uri = loc.get("uri", "")
                range_data = loc.get("range", {})
                start = range_data.get("start", {})

                locations.append(
                    Location(
                        file_path=uri.replace("file://", ""),
                        line=start.get("line", 0),
                        character=start.get("character", 0),
                    )
                )

            return locations

        return None

    async def hover(
        self, file_path: str, line: int, character: int
    ) -> Optional[Hover]:
        """
        Get hover information for symbol at position.

        Args:
            file_path: File path
            line: Line number (0-indexed)
            character: Character offset (0-indexed)

        Returns:
            Hover information
        """
        if not self.initialized:
            return None

        file_uri = Path(file_path).as_uri()

        # Send hover request
        request_id = await self._send_request(
            "textDocument/hover",
            {
                "textDocument": {"uri": file_uri},
                "position": {"line": line, "character": character},
            },
        )

        # Read response
        response = await self._read_response()

        if response and "result" in response:
            result = response["result"]

            if result:
                contents = result.get("contents", "")
                if isinstance(contents, dict):
                    contents = contents.get("value", "")

                return Hover(
                    contents=contents,
                    location=Location(file_path=file_path, line=line, character=character),
                )

        return None


# Pre-configured LSP clients for common languages
async def create_python_lsp_client() -> Optional[LSPClient]:
    """Create LSP client for Python using pyright."""
    try:
        # Check if pyright is available
        import shutil

        if not shutil.which("pyright-langserver"):
            logger.warning("pyright-langserver not found")
            return None

        client = LSPClient(["pyright-langserver", "--stdio"])
        if await client.start():
            return client

        return None

    except Exception as e:
        logger.error(f"Error creating Python LSP client: {e}")
        return None


async def create_typescript_lsp_client() -> Optional[LSPClient]:
    """Create LSP client for TypeScript."""
    try:
        import shutil

        if not shutil.which("typescript-language-server"):
            logger.warning("typescript-language-server not found")
            return None

        client = LSPClient(["typescript-language-server", "--stdio"])
        if await client.start():
            return client

        return None

    except Exception as e:
        logger.error(f"Error creating TypeScript LSP client: {e}")
        return None
