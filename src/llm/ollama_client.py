"""Ollama client for communication with local LLM models."""

import json
from typing import Any, AsyncIterator

import httpx
from loguru import logger
from pydantic import BaseModel, Field


class Message(BaseModel):
    """Chat message."""

    role: str = Field(..., description="Role: system, user, or assistant")
    content: str = Field(..., description="Message content")


class ChatRequest(BaseModel):
    """Request to Ollama chat API."""

    model: str
    messages: list[Message]
    stream: bool = False
    tools: list[dict[str, Any]] | None = None
    options: dict[str, Any] | None = None


class ChatResponse(BaseModel):
    """Response from Ollama chat API."""

    model: str
    created_at: str
    message: Message
    done: bool
    total_duration: int | None = None
    load_duration: int | None = None
    prompt_eval_count: int | None = None
    eval_count: int | None = None


class OllamaClient:
    """Client for communicating with Ollama API."""

    def __init__(
        self,
        base_url: str = "http://localhost:11434",
        timeout: float = 120.0,
        default_model: str = "llama3:8b",
    ):
        """
        Initialize Ollama client.

        Args:
            base_url: Base URL for Ollama API
            timeout: Timeout for requests in seconds
            default_model: Default model to use if not specified
        """
        self.base_url = base_url
        self.default_model = default_model
        self.client = httpx.AsyncClient(timeout=timeout)
        logger.info(f"Initialized Ollama client with base URL: {base_url}")

    async def __aenter__(self):
        """Async context manager entry."""
        return self

    async def __aexit__(self, exc_type, exc_val, exc_tb):
        """Async context manager exit."""
        await self.client.aclose()

    async def close(self):
        """Close the HTTP client."""
        await self.client.aclose()

    async def chat(
        self,
        messages: list[Message] | list[dict[str, str]],
        model: str | None = None,
        tools: list[dict[str, Any]] | None = None,
        stream: bool = False,
        options: dict[str, Any] | None = None,
    ) -> ChatResponse | AsyncIterator[dict[str, Any]]:
        """
        Send chat messages to Ollama.

        Args:
            messages: List of chat messages
            model: Model to use (defaults to self.default_model)
            tools: Optional list of tools the model can use
            stream: Whether to stream the response
            options: Additional model options (temperature, top_p, etc.)

        Returns:
            ChatResponse if not streaming, AsyncIterator of chunks if streaming
        """
        # Convert dict messages to Message objects
        if messages and isinstance(messages[0], dict):
            messages = [Message(**msg) for msg in messages]

        model = model or self.default_model

        payload = {
            "model": model,
            "messages": [msg.model_dump() for msg in messages],
            "stream": stream,
        }

        if tools:
            payload["tools"] = tools

        if options:
            payload["options"] = options

        logger.debug(f"Sending chat request to Ollama with model: {model}")

        try:
            if stream:
                return self._stream_response(payload)
            else:
                response = await self.client.post(
                    f"{self.base_url}/api/chat", json=payload
                )
                response.raise_for_status()
                data = response.json()
                return ChatResponse(**data)

        except httpx.HTTPError as e:
            logger.error(f"HTTP error communicating with Ollama: {e}")
            raise
        except Exception as e:
            logger.error(f"Error communicating with Ollama: {e}")
            raise

    async def _stream_response(
        self, payload: dict[str, Any]
    ) -> AsyncIterator[dict[str, Any]]:
        """
        Stream response from Ollama.

        Args:
            payload: Request payload

        Yields:
            Chunks of the response
        """
        try:
            async with self.client.stream(
                "POST", f"{self.base_url}/api/chat", json=payload
            ) as response:
                response.raise_for_status()
                async for line in response.aiter_lines():
                    if line:
                        try:
                            chunk = json.loads(line)
                            yield chunk
                        except json.JSONDecodeError:
                            logger.warning(f"Failed to decode JSON line: {line}")
                            continue

        except httpx.HTTPError as e:
            logger.error(f"HTTP error during streaming: {e}")
            raise

    async def generate_embedding(
        self, text: str, model: str = "llama3:8b"
    ) -> list[float]:
        """
        Generate embeddings for text.

        Args:
            text: Text to embed
            model: Model to use for embeddings

        Returns:
            List of embedding values
        """
        payload = {"model": model, "prompt": text}

        try:
            response = await self.client.post(
                f"{self.base_url}/api/embeddings", json=payload
            )
            response.raise_for_status()
            data = response.json()
            return data["embedding"]

        except httpx.HTTPError as e:
            logger.error(f"HTTP error generating embedding: {e}")
            raise

    async def list_models(self) -> list[dict[str, Any]]:
        """
        List available models.

        Returns:
            List of model information dictionaries
        """
        try:
            response = await self.client.get(f"{self.base_url}/api/tags")
            response.raise_for_status()
            data = response.json()
            return data.get("models", [])

        except httpx.HTTPError as e:
            logger.error(f"HTTP error listing models: {e}")
            raise

    async def pull_model(self, model: str) -> AsyncIterator[dict[str, Any]]:
        """
        Pull a model from Ollama registry.

        Args:
            model: Model name to pull

        Yields:
            Progress updates
        """
        payload = {"name": model}

        try:
            async with self.client.stream(
                "POST", f"{self.base_url}/api/pull", json=payload
            ) as response:
                response.raise_for_status()
                async for line in response.aiter_lines():
                    if line:
                        try:
                            chunk = json.loads(line)
                            yield chunk
                        except json.JSONDecodeError:
                            continue

        except httpx.HTTPError as e:
            logger.error(f"HTTP error pulling model: {e}")
            raise

    async def check_health(self) -> bool:
        """
        Check if Ollama service is healthy.

        Returns:
            True if Ollama is responding, False otherwise
        """
        try:
            response = await self.client.get(f"{self.base_url}/api/tags")
            return response.status_code == 200
        except Exception as e:
            logger.warning(f"Ollama health check failed: {e}")
            return False


async def main():
    """Example usage."""
    async with OllamaClient() as client:
        # Check health
        healthy = await client.check_health()
        print(f"Ollama healthy: {healthy}")

        if not healthy:
            print("Ollama is not running. Start it with: ollama serve")
            return

        # List models
        models = await client.list_models()
        print(f"Available models: {[m['name'] for m in models]}")

        # Simple chat
        messages = [
            Message(role="system", content="You are a helpful coding assistant."),
            Message(role="user", content="What is Python?"),
        ]

        response = await client.chat(messages)
        print(f"\nResponse: {response.message.content}")


if __name__ == "__main__":
    import asyncio

    asyncio.run(main())
