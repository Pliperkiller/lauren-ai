"""Web search and fetch tools for internet research."""

import asyncio
from typing import Any

import httpx
from loguru import logger

from .base import BaseTool, ToolParameter, ToolPermission, ToolResult


class WebSearchTool(BaseTool):
    """Tool for searching the web using DuckDuckGo."""

    name = "web_search"
    description = "Search the internet for information using DuckDuckGo"
    permissions = [ToolPermission.NETWORK]
    requires_confirmation = False
    parameters = [
        ToolParameter(
            name="query",
            type="string",
            description="Search query to look up on the internet",
        ),
        ToolParameter(
            name="max_results",
            type="integer",
            description="Maximum number of results to return (default: 5)",
            required=False,
            default=5,
        ),
    ]

    def validate_params(self, **kwargs) -> tuple[bool, str | None]:
        """Validate parameters."""
        if "query" not in kwargs:
            return False, "query parameter is required"

        if not kwargs["query"].strip():
            return False, "query cannot be empty"

        return True, None

    async def execute(self, **kwargs) -> ToolResult:
        """
        Execute web search.

        Args:
            query: Search query
            max_results: Maximum number of results

        Returns:
            ToolResult with search results
        """
        query = kwargs["query"]
        max_results = kwargs.get("max_results", 5)

        try:
            logger.info(f"Searching web for: {query}")

            # Use DuckDuckGo HTML search (no API key required)
            async with httpx.AsyncClient(timeout=30.0) as client:
                # DuckDuckGo HTML search
                response = await client.get(
                    "https://html.duckduckgo.com/html/",
                    params={"q": query},
                    headers={
                        "User-Agent": "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36"
                    },
                )
                response.raise_for_status()

                # Parse results (simple HTML parsing)
                html = response.text
                results = self._parse_duckduckgo_results(html, max_results)

                if not results:
                    return ToolResult(
                        success=True,
                        output=[],
                        metadata={"message": "No results found"},
                    )

                logger.info(f"Found {len(results)} results")
                return ToolResult(success=True, output=results)

        except Exception as e:
            logger.error(f"Web search failed: {e}")
            return ToolResult(
                success=False, error=f"Search failed: {str(e)}", output=[]
            )

    def _parse_duckduckgo_results(self, html: str, max_results: int) -> list[dict]:
        """Parse DuckDuckGo HTML results."""
        results = []

        # Simple regex-based parsing (good enough for MVP)
        import re

        # Find result blocks
        pattern = r'<a rel="nofollow" class="result__a" href="([^"]+)">([^<]+)</a>'
        matches = re.finditer(pattern, html)

        for i, match in enumerate(matches):
            if i >= max_results:
                break

            url = match.group(1)
            title = match.group(2)

            # Try to find snippet
            snippet = ""
            snippet_pattern = r'<a class="result__snippet"[^>]*>([^<]+)</a>'
            snippet_match = re.search(snippet_pattern, html[match.end() : match.end() + 500])
            if snippet_match:
                snippet = snippet_match.group(1).strip()

            results.append({"title": title, "url": url, "snippet": snippet})

        return results


class WebFetchTool(BaseTool):
    """Tool for fetching content from URLs."""

    name = "web_fetch"
    description = "Fetch and read content from a specific URL"
    permissions = [ToolPermission.NETWORK]
    requires_confirmation = False
    parameters = [
        ToolParameter(
            name="url", type="string", description="URL to fetch content from"
        ),
        ToolParameter(
            name="extract_text",
            type="boolean",
            description="Extract only text content from HTML (default: true)",
            required=False,
            default=True,
        ),
    ]

    def validate_params(self, **kwargs) -> tuple[bool, str | None]:
        """Validate parameters."""
        if "url" not in kwargs:
            return False, "url parameter is required"

        url = kwargs["url"]
        if not url.startswith(("http://", "https://")):
            return False, "URL must start with http:// or https://"

        return True, None

    async def execute(self, **kwargs) -> ToolResult:
        """
        Execute web fetch.

        Args:
            url: URL to fetch
            extract_text: Whether to extract only text from HTML

        Returns:
            ToolResult with page content
        """
        url = kwargs["url"]
        extract_text = kwargs.get("extract_text", True)

        try:
            logger.info(f"Fetching URL: {url}")

            async with httpx.AsyncClient(timeout=30.0, follow_redirects=True) as client:
                response = await client.get(
                    url,
                    headers={
                        "User-Agent": "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36"
                    },
                )
                response.raise_for_status()

                content_type = response.headers.get("content-type", "").lower()

                # Handle different content types
                if "text/html" in content_type and extract_text:
                    # Extract text from HTML
                    text = self._extract_text_from_html(response.text)
                    return ToolResult(
                        success=True,
                        output=text,
                        metadata={"url": url, "content_type": content_type},
                    )
                elif "application/json" in content_type:
                    # Return JSON
                    return ToolResult(
                        success=True,
                        output=response.json(),
                        metadata={"url": url, "content_type": content_type},
                    )
                else:
                    # Return raw text
                    return ToolResult(
                        success=True,
                        output=response.text[:10000],  # Limit to 10k chars
                        metadata={"url": url, "content_type": content_type},
                    )

        except httpx.HTTPError as e:
            logger.error(f"HTTP error fetching {url}: {e}")
            return ToolResult(success=False, error=f"HTTP error: {str(e)}", output="")
        except Exception as e:
            logger.error(f"Error fetching {url}: {e}")
            return ToolResult(success=False, error=f"Fetch failed: {str(e)}", output="")

    def _extract_text_from_html(self, html: str) -> str:
        """Extract readable text from HTML."""
        import re

        # Remove script and style tags
        html = re.sub(r"<script[^>]*>.*?</script>", "", html, flags=re.DOTALL | re.IGNORECASE)
        html = re.sub(r"<style[^>]*>.*?</style>", "", html, flags=re.DOTALL | re.IGNORECASE)

        # Remove HTML tags
        text = re.sub(r"<[^>]+>", " ", html)

        # Decode HTML entities
        import html as html_module

        text = html_module.unescape(text)

        # Clean up whitespace
        text = re.sub(r"\s+", " ", text)
        text = text.strip()

        # Limit length
        return text[:5000]  # Return first 5000 chars
