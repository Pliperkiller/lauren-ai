"""Service for normalizing user input into structured format."""

from loguru import logger
from ..llm.ollama_client import OllamaClient, Message


class InformationNormalizer:
    """Normalizes user information into third-person structured format."""

    def __init__(self, ollama_client: OllamaClient, model: str = "deepseek-r1:14b"):
        """
        Initialize the normalizer.

        Args:
            ollama_client: Ollama client for LLM calls
            model: Model to use for normalization (default: deepseek-r1:14b)
        """
        self.ollama_client = ollama_client
        self.model = model
        logger.info(f"InformationNormalizer initialized with model: {model}")

    async def normalize_decision(
        self,
        user_input: str,
        category: str = "general"
    ) -> str:
        """
        Normalize user input into structured third-person format.

        Args:
            user_input: Original user input (e.g., "Tengo 30 años")
            category: Decision category (personal, architecture, etc.)

        Returns:
            Normalized content (e.g., "edad: 30 años")
        """
        prompt = self._build_normalization_prompt(user_input, category)

        messages = [Message(role="user", content=prompt)]

        try:
            response = await self.ollama_client.chat(
                messages=messages,
                model=self.model
            )

            normalized = response.message.content.strip()
            logger.info(f"Normalized '{user_input}' → '{normalized}'")
            return normalized

        except Exception as e:
            logger.error(f"Normalization failed: {e}")
            # Fallback: return original input
            return user_input

    def _build_normalization_prompt(
        self,
        user_input: str,
        category: str
    ) -> str:
        """Build prompt for normalizing user input."""
        return f"""You are a data normalizer. Convert user input into structured, third-person format.

INPUT: "{user_input}"
CATEGORY: {category}

TASK:
1. Extract key information from the input
2. Convert to third-person or neutral format
3. Structure as key-value pairs when possible
4. Remove conversational elements (hola, por favor, etc.)
5. Keep language same as input (Spanish → Spanish, English → English)

EXAMPLES:

Input: "Tengo 30 años"
Output: edad: 30 años

Input: "Mi nombre es Carlos Felipe"
Output: nombre: Carlos Felipe

Input: "Vivo en Colombia y mi mascota se llama Nikita"
Output: país de residencia: Colombia, nombre de mascota: Nikita

Input: "Using React + TypeScript for the frontend"
Output: frontend: React + TypeScript

Input: "Backend en FastAPI con PostgreSQL"
Output: backend: FastAPI con PostgreSQL

IMPORTANT:
- DO NOT add extra explanations
- DO NOT use first person (tengo, mi)
- DO NOT use second person (tienes, tu)
- DO use third person or neutral labels
- Keep it concise and structured

Now normalize the input above. Output ONLY the normalized content, nothing else."""
