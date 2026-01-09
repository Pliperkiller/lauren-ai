"""Agent orchestrator - coordinates LLM, tools, and context."""

import re
from enum import Enum
from typing import Any

from loguru import logger
from rich.console import Console
from rich.markdown import Markdown
from rich.panel import Panel

from ..context.manager import ContextManager
from ..llm.ollama_client import Message, OllamaClient
from ..llm.prompts import ContextWindowManager, PromptBuilder
from ..tools.bash import BashTool, SafeBashTool
from ..tools.file_ops import FileEditTool, FileReadTool, FileWriteTool, GlobTool, GrepTool
from ..tools.registry import ToolsRegistry, UserContext


class ConversationState(Enum):
    """States for interactive conversation flow."""
    NORMAL = "normal"
    ASKING_TO_SAVE = "asking_to_save"
    PROMPTING_FOR_VALUE = "prompting_for_value"


class AgentOrchestrator:
    """Orchestrates the AI agent's operations."""

    # Mapeo de keywords a campos de perfil para detección proactiva
    PROFILE_FIELD_TRIGGERS = {
        "nombre": ["nombre", "llamo", "me llaman", "mi nombre"],
        "apellido": ["apellido", "apellidos"],
        "edad": ["edad", "años", "tengo", "nací", "nacimiento", "cumpleaños"],
        "profesion": ["profesion", "trabajo", "soy ingeniero", "soy desarrollador", "ocupación"],
        "email": ["email", "correo", "correo electrónico", "e-mail"],
        "telefono": ["telefono", "teléfono", "número", "celular", "móvil"],
        "nacionalidad": ["país", "nacionalidad", "vivo en", "resido en", "soy de"],
        "perfil_riesgo": ["riesgo", "perfil de riesgo", "conservador", "moderado", "agresivo"],
        "capital": ["capital", "dinero disponible", "fondos"],
        "broker": ["broker", "bróker", "plataforma de trading"],
        "estrategias": ["estrategia", "estrategias", "trading strategy"],
        "instrumentos": ["instrumento", "instrumentos", "opero", "tradeo"],
    }

    # Triggers para save explícito
    EXPLICIT_SAVE_TRIGGERS = [
        "save:",
        "guarda:",
        "recuerda:",
        "almacena:",
        "anota:",
        "save this:",
        "remember:",
    ]

    def __init__(
        self,
        ollama_client: OllamaClient,
        context_manager: ContextManager,
        model: str = "llama3:8b",
        auto_approve: bool = False,
        debug_mode: bool = False,
    ):
        """
        Initialize agent orchestrator.

        Args:
            ollama_client: Ollama client for LLM
            context_manager: Context manager
            model: Model to use
            auto_approve: Auto-approve tool confirmations
            debug_mode: Enable debug output showing full model responses
        """
        self.ollama_client = ollama_client
        self.context_manager = context_manager
        self.model = model
        self.auto_approve = auto_approve
        self.debug_mode = debug_mode

        # Initialize normalizer for semantic memory normalization
        from ..services.normalizer import InformationNormalizer
        self.normalizer = InformationNormalizer(
            ollama_client=ollama_client,
            model="deepseek-r1:14b"  # User requested deepseek-r1:14b for normalization
        )

        # Initialize tools registry
        self.tools_registry = ToolsRegistry()
        self._register_tools()

        # Console for output
        self.console = Console()

        # Context window manager
        self.context_window = ContextWindowManager(max_tokens=4096)

        # Interactive state management
        self.conversation_state = ConversationState.NORMAL
        self.pending_save_feature = None  # e.g., "nombre", "edad"
        self.pending_save_question = None  # Original question for context

        logger.info(f"Initialized AgentOrchestrator with model: {model}, debug_mode: {debug_mode}")

    def _register_tools(self) -> None:
        """Register all available tools."""
        from ..tools.code_analysis import (
            AnalyzeSymbolsTool,
            FindDefinitionTool,
            FindReferencesTool,
            SymbolInfoTool,
        )
        from ..tools.web_tools import WebSearchTool, WebFetchTool
        from ..tools.system_tools import DateTimeTool, CalculationTool
        # DEPRECATED: Old simple trading tools (kept for backwards compatibility)
        # from ..tools.trading_tools import (
        #     MarketDataTool,
        #     TechnicalIndicatorTool,
        #     BacktestTool,
        # )
        # NEW: Trad-loop integration tools (Phase 1)
        from ..tools.tradloop_tools import (
            TradLoopDataTool,
            TradLoopIndicatorTool,
            TradLoopBacktestTool,
            TradLoopOptimizeTool,
            TradLoopVisualizeTool,
            TradLoopStrategyGeneratorTool,
        )
        from ..tools.memory_tools import (
            SaveDecisionTool,
            RecallMemoryTool,
            ProjectStatsTool,
            ForgetMemoryTool,
            DeleteProjectTool,
        )
        from ..tools.profile_tools import (
            UpdateProfileTool,
            GetProfileTool,
            AddGenericMemoryTool,
        )

        tools = [
            FileReadTool(),
            FileWriteTool(),
            FileEditTool(),
            GlobTool(),
            GrepTool(),
            SafeBashTool(),  # Use safe version by default
            # Fase 3: Advanced Code Analysis
            AnalyzeSymbolsTool(),
            FindDefinitionTool(),
            FindReferencesTool(),
            SymbolInfoTool(),
            # Web Tools: Search and fetch
            WebSearchTool(),
            WebFetchTool(),
            # System Tools: Date/time and calculations
            DateTimeTool(),
            CalculationTool(),
            # Trading Tools: Trad-loop integration (6 new tools)
            TradLoopDataTool(context_manager=self.context_manager),
            TradLoopIndicatorTool(),
            TradLoopBacktestTool(context_manager=self.context_manager),
            TradLoopOptimizeTool(context_manager=self.context_manager),  # Phase 3
            TradLoopVisualizeTool(context_manager=self.context_manager),  # Phase 3
            TradLoopStrategyGeneratorTool(
                ollama_client=self.ollama_client,
                context_manager=self.context_manager
            ),  # Phase 2
            # Memory Tools: Save and recall information
            SaveDecisionTool(
                context_manager=self.context_manager,
                normalizer=self.normalizer  # Pass normalizer for semantic normalization
            ),
            RecallMemoryTool(context_manager=self.context_manager),
            ProjectStatsTool(context_manager=self.context_manager),
            ForgetMemoryTool(context_manager=self.context_manager),
            DeleteProjectTool(context_manager=self.context_manager),
            # Profile Tools: User profile management
            UpdateProfileTool(context_manager=self.context_manager),
            GetProfileTool(context_manager=self.context_manager),
            AddGenericMemoryTool(context_manager=self.context_manager),
        ]

        self.tools_registry.register_multiple(tools)
        logger.info(f"Registered {len(tools)} tools (with Trad-loop, memory, system tools)")

    def _get_tools_summary(self) -> str:
        """Get summary of available tools."""
        tools = []
        for tool_name in self.tools_registry.list_tools():
            tool = self.tools_registry.get_tool(tool_name)

            # Get parameters
            params_desc = []
            for param in tool.parameters:
                required = " (required)" if param.required else " (optional)"
                params_desc.append(f"{param.name}: {param.description}{required}")

            params_str = ", ".join(params_desc) if params_desc else "no parameters"
            tools.append(f"- {tool_name}: {tool.description}\n  Parameters: {params_str}")

        return "\n".join(tools)

    def _detect_web_search_intent(self, message: str) -> bool:
        """Detect if user wants to search the web."""
        search_keywords = [
            "busca", "buscar", "búsqueda", "encuentra", "encontrar",
            "investiga", "investigar", "investigación", "research",
            "search", "find", "look up", "lookup", "google",
            "consulta", "consultar", "averigua", "averiguar",
            "qué es", "que es", "what is", "quien es", "who is",
            "dónde", "donde", "where", "cuándo", "cuando", "when",
            "cómo", "como", "how", "why", "por qué", "porque",
            "información sobre", "informacion sobre", "info about",
        ]

        message_lower = message.lower()

        # Check for search keywords
        for keyword in search_keywords:
            if keyword in message_lower:
                # Exclude if user explicitly mentions a tool or file
                if "file" not in message_lower and "archivo" not in message_lower:
                    if "def " not in message_lower and "class " not in message_lower:
                        return True

        return False

    async def process_message(
        self, user_message: str, project_path: str | None = None, stream: bool = True
    ) -> tuple[str, bool]:
        """
        Process user message with ReAct pattern (Reason + Act).

        Flow:
        1. Build context
        2. Phase 1: LLM generates tools only
        3. If tools found: execute → Phase 2: LLM sees results and generates final response
        4. If no tools: return Phase 1 response directly

        Args:
            user_message: User's message
            project_path: Optional project path
            stream: Whether to stream the response (prints in real-time)

        Returns:
            Tuple of (response_text, was_streamed)
        """
        logger.info(f"Processing message: {user_message[:100]}...")

        try:
            # Handle "pwd" command directly without LLM
            if user_message.strip().lower() == "pwd":
                return (str(self.context_manager.working_dir), False)

            # Handle identity questions and simple greetings directly without tools
            message_lower = user_message.lower().strip()

            # Simple greetings (just "hola", "hello", etc. without other content)
            simple_greetings = ["hola", "hello", "hi", "hey", "buenos días", "buenas tardes", "buenas noches", "good morning", "good afternoon", "good evening"]
            is_simple_greeting = message_lower in simple_greetings

            if is_simple_greeting:
                return ("¡Hola! Soy LAUREN AI. ¿En qué puedo ayudarte hoy?", False)

            # Identity questions
            identity_patterns = [
                "quien eres", "who are you", "what are you",
                "quién eres", "que eres", "qué eres",
                "dime quien eres", "tell me who you are",
                "presentate", "introduce yourself"
            ]

            # Check if it's ONLY an identity question (not combined with user questions)
            is_identity_question = any(pattern in message_lower for pattern in identity_patterns)
            is_user_question = any(word in message_lower for word in ["soy yo", "am i", "sobre mi", "about me"])

            if is_identity_question and not is_user_question and len(message_lower) < 50:
                # Respond directly about LAUREN AI identity
                identity_response = (
                    "Soy LAUREN AI, tu asistente de programación especializado en desarrollo de software, "
                    "trading algorítmico y análisis cuantitativo. Estoy aquí para ayudarte con tus proyectos, "
                    f"código y cualquier pregunta técnica que tengas. Actualmente ejecutándome en el modelo {self.model}."
                )

                # Add greeting if message starts with greeting
                if any(greeting in message_lower for greeting in ["hola", "hello", "hi", "hey"]):
                    identity_response = f"¡Hola! {identity_response}"

                return (identity_response, False)

            # Auto-detect web search intent
            if self._detect_web_search_intent(user_message):
                logger.info("Detected web search intent, enhancing prompt")
                # Extract query from message
                search_trigger = None
                for word in ["busca", "search", "encuentra", "find", "investiga", "research"]:
                    if word in user_message.lower():
                        search_trigger = word
                        break

                if search_trigger:
                    # Enhance message to explicitly request web_search tool
                    enhanced_message = f"{user_message}\n\nUSE THE web_search TOOL to find this information online."
                    user_message = enhanced_message
                    logger.info("Enhanced message to trigger web_search")

            # Detect project if path provided
            if project_path:
                self.context_manager.detect_project(project_path)

            # Build system prompt
            tools_summary = self._get_tools_summary()
            project_context = (
                self.context_manager.current_project.model_dump()
                if self.context_manager.current_project
                else None
            )

            system_prompt = PromptBuilder.build_system_prompt(
                tools_summary=tools_summary,
                working_dir=str(self.context_manager.working_dir),
                project_context=project_context,
                model=self.model,
            )

            # Load conversation history from database if available
            db_history = self.context_manager.load_conversation_history(limit=5)
            combined_history = db_history + self.context_manager.get_recent_history()

            # Try to find relevant code context using semantic search
            code_context = ""
            if self.context_manager.current_project_db:
                try:
                    # Search for relevant code chunks
                    search_results = self.context_manager.search_similar_code(
                        query=user_message, top_k=3
                    )

                    if search_results:
                        code_snippets = []
                        for result in search_results:
                            code_snippets.append(
                                f"# {result.file_path}:{result.line_start}\n{result.content[:300]}"
                            )
                        code_context = "\n\n".join(code_snippets)
                except Exception as e:
                    logger.warning(f"Error searching code context: {e}")

            # Build messages with context window management
            messages = self.context_window.build_optimized_context(
                system_prompt=system_prompt,
                user_message=user_message,
                conversation_history=combined_history,
                code_context=code_context,
            )

            # Convert to Message objects
            message_objects = [Message(**msg) for msg in messages]

            # === PHASE 1: Tools Generation ===
            # Create simplified system prompt for phase 1 focused only on tool generation
            phase1_system_prompt = f"""You are LAUREN AI tool generator. Generate ONLY tool calls, never answer directly.

Format:
TOOL: tool_name
PARAMS: {{json}}

Tools:
{tools_summary}

When to use tools:
- "list files" → glob
- "que sabes sobre mi" / "quien soy yo" → recall_memory with query=""
- "cual es mi nombre" → recall_memory with query="nombre"
- Read file → file_read
- Get user personal info → recall_memory or get_profile
- Modify user profile → update_profile

Examples:
User: "list files"
TOOL: glob
PARAMS: {{"pattern": "*"}}

User: "que sabes sobre mi?"
TOOL: recall_memory
PARAMS: {{"query": "", "limit": 10}}

User: "quien soy yo?"
TOOL: recall_memory
PARAMS: {{"query": "", "limit": 10}}

User: "modifica mi nombre, es Carlos"
TOOL: update_profile
PARAMS: {{"field": "nombre", "value": "Carlos"}}

Generate tools NOW:"""

            phase1_messages = [
                Message(role="system", content=phase1_system_prompt),
                Message(role="user", content=user_message),
            ]

            # First LLM call - generate tools only
            logger.debug("ReAct Phase 1: Requesting tools")

            if self.debug_mode:
                self.console.print("\n[bold yellow]═══ DEBUG: Phase 1 - Requesting tools ═══[/bold yellow]")

            phase1_response = await self.ollama_client.chat(
                messages=phase1_messages,
                model=self.model,
                options={"temperature": 0.3}  # Low temperature for consistent tool selection
            )

            phase1_text = phase1_response.message.content
            logger.debug(f"Phase 1 response:\n{phase1_text}")

            if self.debug_mode:
                self.console.print("[bold cyan]Model raw response:[/bold cyan]")
                self.console.print(f"[dim]{phase1_text}[/dim]")

            # Parse tool calls
            tool_calls = self._parse_tool_calls(phase1_text)
            logger.debug(f"Parsed {len(tool_calls)} tool calls: {[c['tool'] for c in tool_calls]}")

            if self.debug_mode:
                self.console.print(f"\n[bold cyan]Parsed tool calls ({len(tool_calls)}):[/bold cyan]")
                for i, call in enumerate(tool_calls):
                    self.console.print(f"  [green]{i+1}. {call['tool']}[/green]")
                    self.console.print(f"     params: [dim]{call.get('params', {})}[/dim]")

            # If no tools needed, return phase 1 response directly
            if not tool_calls:
                logger.debug("No tools needed, returning direct response")

                # Update history
                self.context_manager.add_to_history("user", user_message)
                self.context_manager.add_to_history("assistant", phase1_text)

                # Save to database
                self.context_manager.save_conversation(
                    user_message=user_message,
                    agent_response=phase1_text,
                    tools_used=None,
                    model_used=self.model,
                    success=True,
                )

                return (phase1_text, False)  # Not streamed

            # === PHASE 2: Tool Execution ===
            logger.debug(f"ReAct Phase 2: Executing {len(tool_calls)} tools")

            if self.debug_mode:
                self.console.print(f"\n[bold yellow]═══ DEBUG: Phase 2 - Executing {len(tool_calls)} tools ═══[/bold yellow]")

            tool_results = await self._execute_tools(tool_calls)

            if self.debug_mode:
                self.console.print("[bold cyan]Tool execution results:[/bold cyan]")
                for result in tool_results:
                    tool_name = result.get("tool", "unknown")
                    success = result.get("success", False)
                    status = "[green]SUCCESS[/green]" if success else "[red]FAILED[/red]"
                    self.console.print(f"  {tool_name}: {status}")
                    if result.get("error"):
                        self.console.print(f"    error: [red]{result['error']}[/red]")
                    if result.get("output"):
                        output_str = str(result["output"])[:500]
                        self.console.print(f"    output: [dim]{output_str}{'...' if len(str(result['output'])) > 500 else ''}[/dim]")

            # Track tools used
            tools_used_list = [call["tool"] for call in tool_calls]

            # Check if this is a memory operation - use specialized memory model if configured
            memory_tools = {"save_decision", "recall_memory", "forget_memory", "delete_project", "project_stats"}
            is_memory_operation = any(tool in memory_tools for tool in tools_used_list)

            # Use memory model if available and this is a memory operation
            import os
            memory_model = os.getenv("MEMORY_MODEL", self.model)
            model_for_response = memory_model if is_memory_operation and memory_model else self.model

            if is_memory_operation and memory_model != self.model:
                logger.info(f"Using specialized memory model: {memory_model}")

            # === PHASE 3: Final Response ===
            logger.debug("ReAct Phase 3: Generating final response with tool results")

            if self.debug_mode:
                self.console.print(f"\n[bold yellow]═══ DEBUG: Phase 3 - Generating final response ═══[/bold yellow]")
                self.console.print(f"[bold cyan]Model for response:[/bold cyan] {model_for_response}")

            # Format tool results for LLM
            tool_results_text = self._format_tool_results_for_llm(tool_results)
            logger.debug(f"Formatted tool results:\n{tool_results_text}")

            if self.debug_mode:
                self.console.print("[bold cyan]Tool results sent to model:[/bold cyan]")
                self.console.print(f"[dim]{tool_results_text[:1000]}{'...' if len(tool_results_text) > 1000 else ''}[/dim]")

            # Determine if this is a memory operation to choose the right prompt
            memory_related_tools = {"recall_memory", "save_decision", "forget_memory", "update_profile", "add_generic_memory", "get_profile", "project_stats"}
            uses_memory_tools = any(tool in memory_related_tools for tool in tools_used_list)

            # Build messages for second LLM call
            if uses_memory_tools:
                # Use full prompt with memory markers for memory operations
                phase2_system_prompt = """You are LAUREN AI, an expert AI coding assistant.
You just executed memory tools. Provide a final answer based on the tool results.
IMPORTANT: Do not generate any new tool calls."""

                phase2_prompt_content = PromptBuilder.REACT_PHASE2_PROMPT.format(
                    tool_results_formatted=tool_results_text
                )
            else:
                # Use simplified prompt for file/code operations - NO memory markers
                phase2_system_prompt = """You are LAUREN AI, an expert AI coding assistant.
You just executed tools to gather information. Provide a clear, direct answer.
IMPORTANT: Do not generate any new tool calls."""

                phase2_prompt_content = f"""TOOL RESULTS:

{tool_results_text}

INSTRUCTIONS:
- Answer the user's question using ONLY the data above
- Be concise and direct
- Do NOT use any markers like (u), (g), (p) - those are only for memory operations
- Just present the information clearly
- Do NOT make up or invent any data not shown above"""

            phase2_messages = [
                Message(role="system", content=phase2_system_prompt),
                Message(role="user", content=user_message),
                Message(role="assistant", content=phase1_text),
            ]

            phase2_messages.append(Message(
                role="user",
                content=phase2_prompt_content
            ))

            logger.debug(f"Phase 2 messages count: {len(phase2_messages)}")
            logger.debug(f"Phase 2 final prompt:\n{phase2_prompt_content[:500]}")

            # Second LLM call - generate final response with optional streaming
            if stream:
                # Streaming mode: print chunks as they arrive
                import sys
                self.console.print("\n[bold green]LAUREN AI:[/bold green]")

                final_text = ""
                chunk_count = 0
                async for chunk in await self.ollama_client.chat(
                    messages=phase2_messages,
                    model=model_for_response,
                    stream=True,
                    options={"temperature": 0.3}  # Low temperature for consistent responses
                ):
                    if chunk.get("message") and chunk["message"].get("content"):
                        text_chunk = chunk["message"]["content"]
                        final_text += text_chunk
                        chunk_count += 1
                        # Use standard print with flush for immediate output
                        print(text_chunk, end="", flush=True)

                logger.debug(f"Received {chunk_count} chunks during streaming")

                # Add final newline
                print()
            else:
                # Non-streaming mode: return complete response
                final_response = await self.ollama_client.chat(
                    messages=phase2_messages,
                    model=model_for_response,
                    options={"temperature": 0.3}  # Low temperature for consistent responses
                )
                final_text = final_response.message.content

            # Update history with final response
            self.context_manager.add_to_history("user", user_message)
            self.context_manager.add_to_history("assistant", final_text)

            # Save to database
            self.context_manager.save_conversation(
                user_message=user_message,
                agent_response=final_text,
                tools_used=tools_used_list,
                model_used=model_for_response,
                success=True,
            )

            return (final_text, stream)  # Return text and whether it was streamed

        except Exception as e:
            logger.error(f"Error processing message: {e}", exc_info=True)

            # Save failed conversation
            self.context_manager.save_conversation(
                user_message=user_message,
                agent_response=f"Error: {str(e)}",
                model_used=self.model,
                success=False,
            )

            return (f"Error: {str(e)}", False)  # Errors are not streamed

    def _parse_tool_calls(self, response: str) -> list[dict[str, Any]]:
        """
        Parse tool calls from LLM response.

        Args:
            response: LLM response text

        Returns:
            List of tool calls
        """
        import json
        import re
        tool_calls = []

        # First try regex pattern for same-line format: TOOL: name PARAMS: {...}
        # Use a simpler pattern and extract JSON by counting braces
        # Note: Use [ \t]+ instead of \s+ to NOT match newlines (avoid double-parsing multi-line format)
        same_line_pattern = r'TOOL:\s*(\w+)[ \t]+PARAMS:\s*(\{)'
        for match in re.finditer(same_line_pattern, response):
            tool_name = match.group(1)

            # Ignore "None" or "N/A" as tool names (indicates no tool needed)
            if tool_name.lower() in ['none', 'n/a', 'na']:
                continue

            start_pos = match.end() - 1  # Position of opening brace

            # Extract JSON by counting braces
            brace_count = 0
            json_str = ""
            for i in range(start_pos, len(response)):
                char = response[i]
                json_str += char
                if char == '{':
                    brace_count += 1
                elif char == '}':
                    brace_count -= 1
                    if brace_count == 0:
                        break

            try:
                # Convert Python boolean/null to JSON format
                json_str = json_str.replace(': True', ': true')
                json_str = json_str.replace(': False', ': false')
                json_str = json_str.replace(': None', ': null')

                # Try to parse as-is first (assumes LLM generated valid JSON)
                try:
                    params = json.loads(json_str)
                except json.JSONDecodeError:
                    # If that fails, try replacing single quotes (but this might break strings)
                    # Only do this as a fallback
                    json_str = json_str.replace("'", '"')
                    params = json.loads(json_str)

                tool_calls.append({"tool": tool_name, "params": params})
            except json.JSONDecodeError as e:
                logger.warning(f"Failed to parse same-line tool params for {tool_name}: {e}")
                logger.debug(f"JSON string was: {json_str}")

        # Then try multi-line format
        lines = response.split('\n')
        i = 0
        while i < len(lines):
            line = lines[i].strip()

            # Check for TOOL: line
            if line.startswith('TOOL:') and 'PARAMS:' not in line:
                tool_name = line.replace('TOOL:', '').strip()

                # Ignore "None" or "N/A" as tool names (indicates no tool needed)
                if tool_name.lower() in ['none', 'n/a', 'na']:
                    i += 1
                    continue

                # Look for PARAMS: on next line(s)
                i += 1
                while i < len(lines):
                    if lines[i].strip().startswith('PARAMS:'):
                        params_line = lines[i].replace('PARAMS:', '', 1).strip()

                        # Handle multi-line JSON by counting braces
                        if params_line.startswith('{'):
                            json_str = params_line
                            brace_count = json_str.count('{') - json_str.count('}')

                            # Continue reading lines until braces are balanced
                            j = i + 1
                            while brace_count > 0 and j < len(lines):
                                json_str += ' ' + lines[j].strip()
                                brace_count += lines[j].count('{') - lines[j].count('}')
                                j += 1

                            try:
                                # Convert Python boolean/null to JSON format
                                json_str = json_str.replace(': True', ': true')
                                json_str = json_str.replace(': False', ': false')
                                json_str = json_str.replace(': None', ': null')

                                # Try to parse as-is first (assumes LLM generated valid JSON)
                                try:
                                    params = json.loads(json_str)
                                except json.JSONDecodeError:
                                    # If that fails, try replacing single quotes (but this might break strings)
                                    # Only do this as a fallback
                                    json_str = json_str.replace("'", '"')
                                    params = json.loads(json_str)

                                tool_calls.append({"tool": tool_name, "params": params})
                                i = j - 1  # Skip processed lines
                            except json.JSONDecodeError as e:
                                logger.warning(f"Failed to parse tool params for {tool_name}: {e}")
                                logger.debug(f"JSON string was: {json_str[:200]}")
                        break
                    i += 1

            i += 1

        return tool_calls

    async def _execute_tools(
        self, tool_calls: list[dict[str, Any]]
    ) -> list[dict[str, Any]]:
        """
        Execute a list of tool calls.

        Args:
            tool_calls: List of tool calls

        Returns:
            List of tool results
        """
        results = []
        user_context = UserContext(
            auto_approve=self.auto_approve,
            working_directory=str(self.context_manager.working_dir),
            project_path=(
                self.context_manager.current_project.path
                if self.context_manager.current_project
                else None
            ),
        )

        for call in tool_calls:
            tool_name = call["tool"]
            params = call["params"]

            # Console output commented out for cleaner UX
            # self.console.print(
            #     f"\n[bold cyan]Executing tool:[/bold cyan] {tool_name}"
            # )
            # self.console.print(f"[cyan]Parameters:[/cyan] {params}")

            result = await self.tools_registry.execute(tool_name, params, user_context)

            results.append(
                {
                    "tool": tool_name,
                    "params": params,
                    "success": result.success,
                    "output": result.output,
                    "error": result.error,
                }
            )

            # Track file access
            if tool_name in ["file_read", "file_write", "file_edit"]:
                file_path = params.get("file_path")
                if file_path:
                    access_type = "read" if tool_name == "file_read" else (
                        "write" if tool_name == "file_write" else "edit"
                    )
                    self.context_manager.track_file_access(file_path, access_type)

            # Console output commented out for cleaner UX
            # if result.success:
            #     self.console.print(f"[green]✓ Success[/green]")
            #     if isinstance(result.output, str) and len(result.output) < 500:
            #         self.console.print(f"[dim]{result.output}[/dim]")
            # else:
            #     self.console.print(f"[red]✗ Failed: {result.error}[/red]")

        return results

    def _format_tool_results_for_llm(
        self, tool_results: list[dict[str, Any]]
    ) -> str:
        """
        Format tool execution results for LLM consumption in ReAct phase 2.

        Args:
            tool_results: List of tool execution results

        Returns:
            Formatted string for LLM
        """
        if not tool_results:
            return "No tools were executed."

        formatted = ["TOOL EXECUTION RESULTS:", ""]

        for i, result in enumerate(tool_results, 1):
            tool_name = result['tool']
            params = result['params']
            status = "✓ SUCCESS" if result['success'] else "✗ FAILED"

            formatted.append(f"{i}. {tool_name}")
            formatted.append(f"   Parameters: {params}")
            formatted.append(f"   Status: {status}")

            if result['success']:
                output = result['output']

                # Handle different output types
                if isinstance(output, list):
                    # Special formatting for glob results with type info (file/directory)
                    if output and isinstance(output[0], dict) and 'type' in output[0]:
                        # Separate directories and files for clearer presentation
                        directories = [item for item in output if item.get('type') == 'directory']
                        files = [item for item in output if item.get('type') == 'file']

                        formatted.append(f"   Output:")
                        if directories:
                            formatted.append(f"     DIRECTORIES ({len(directories)}): {[d['name'] for d in directories[:200]]}")
                        if files:
                            formatted.append(f"     FILES ({len(files)}): {[f['name'] for f in files[:200]]}")
                    # For glob/grep results without type, show up to 200 items
                    elif len(output) > 200:
                        formatted.append(f"   Output: {len(output)} items total")
                        formatted.append(f"   First 200: {output[:200]}")
                        formatted.append(f"   (Remaining {len(output) - 200} items truncated)")
                    else:
                        formatted.append(f"   Output: {output}")
                elif isinstance(output, str):
                    if len(output) > 3000:
                        formatted.append(f"   Output (truncated): {output[:3000]}...")
                    else:
                        formatted.append(f"   Output: {output}")
                else:
                    formatted.append(f"   Output: {output}")
            else:
                formatted.append(f"   Error: {result['error']}")

            formatted.append("")

        return "\n".join(formatted)

    def _format_response_with_tools(
        self, response: str, tool_results: list[dict[str, Any]]
    ) -> str:
        """
        Format response to include tool results.

        Args:
            response: Original response
            tool_results: Tool execution results

        Returns:
            Formatted response
        """
        # Remove tool call syntax from response
        cleaned = re.sub(
            r"TOOL:\s*\w+\s*\nPARAMS:\s*{[^}]+}", "", response, flags=re.MULTILINE
        )

        # Add tool results summary
        if tool_results:
            results_text = "\n\n## Tool Execution Results\n\n"
            for result in tool_results:
                status = "✓" if result["success"] else "✗"
                results_text += f"{status} **{result['tool']}**"

                if result["success"]:
                    output = result["output"]

                    # Special formatting for web_search results
                    if result["tool"] == "web_search" and isinstance(output, list):
                        results_text += f" ({len(output)} results found):\n"
                        for i, item in enumerate(output, 1):
                            if isinstance(item, dict):
                                title = item.get("title", "No title")
                                url = item.get("url", "")
                                snippet = item.get("snippet", "")
                                results_text += f"\n{i}. **{title}**\n"
                                results_text += f"   URL: {url}\n"
                                if snippet:
                                    results_text += f"   {snippet}\n"
                        results_text += "\n"

                    # Special formatting for web_fetch results
                    elif result["tool"] == "web_fetch" and isinstance(output, str):
                        preview = output[:500] + "..." if len(output) > 500 else output
                        results_text += f":\n{preview}\n"

                    # Special formatting for recall_memory results
                    elif result["tool"] == "recall_memory" and isinstance(output, list):
                        if not output:
                            results_text += ": No memories found\n"
                        else:
                            results_text += f" ({len(output)} memories found):\n"
                            for i, memory in enumerate(output, 1):
                                if isinstance(memory, dict):
                                    decision = memory.get("decision", "")
                                    rationale = memory.get("rationale", "")
                                    category = memory.get("category", "general")
                                    results_text += f"\n{i}. [{category}] **{decision}**\n"
                                    if rationale:
                                        results_text += f"   Rationale: {rationale}\n"
                            results_text += "\n"

                    # Special formatting for project_stats results
                    elif result["tool"] == "project_stats" and isinstance(output, dict):
                        results_text += ":\n"
                        results_text += f"  Project: {output.get('project_name', 'Unknown')}\n"
                        results_text += f"  Conversations: {output.get('conversation_count', 0)}\n"
                        results_text += f"  Decisions: {output.get('decision_count', 0)}\n"
                        results_text += f"  Files accessed: {output.get('file_access_count', 0)}\n"
                        results_text += f"  Code symbols: {output.get('symbol_count', 0)}\n"

                    # Default formatting for strings
                    elif isinstance(output, str):
                        output_preview = (
                            output[:200] + "..."
                            if len(output) > 200
                            else output
                        )
                        results_text += f": {output_preview}\n"
                    else:
                        # For lists, dicts, etc.
                        results_text += f": {type(output).__name__}\n"
                else:
                    results_text += f": Error - {result['error']}\n"

            cleaned += results_text

        return cleaned.strip()

    async def chat_interactive(self) -> None:
        """Run interactive chat mode."""
        self.console.print(
            Panel(
                "[bold green]LAUREN AI - Interactive Mode[/bold green]\n"
                f"Model: {self.model}\n"
                f"Working Directory: {self.context_manager.working_dir}\n"
                "Type 'exit' or 'quit' to end session",
                title="Welcome",
            )
        )

        while True:
            try:
                user_input = self.console.input("\n[bold blue]You:[/bold blue] ")

                if user_input.lower() in ["exit", "quit", "q"]:
                    self.console.print("[yellow]Goodbye![/yellow]")
                    break

                if not user_input.strip():
                    continue

                # Special commands
                if user_input.startswith("/"):
                    await self._handle_command(user_input)
                    continue

                # Check for explicit save (save:, guarda:, recuerda:)
                is_explicit_save, save_content = self._is_explicit_save(user_input)
                if is_explicit_save and self.conversation_state == ConversationState.NORMAL:
                    # User explicitly wants to save something to generic memory
                    try:
                        add_generic_tool = self.tools_registry.get_tool("add_generic_memory")
                        result = await add_generic_tool.execute(content=save_content)

                        if result.success:
                            self.console.print(
                                "\n[bold green]LAUREN AI:[/bold green] (g) He guardado esta información en tu perfil general!"
                            )
                        else:
                            self.console.print(
                                f"\n[bold red]Error:[/bold red] No pude guardar: {result.error}"
                            )
                    except Exception as e:
                        logger.error(f"Error saving generic memory: {e}")
                        self.console.print(f"\n[bold red]Error:[/bold red] {str(e)}")

                    continue  # Don't process further

                # STATE MACHINE
                if self.conversation_state == ConversationState.NORMAL:
                    # Normal message processing
                    response, was_streamed = await self.process_message(user_input)

                    # Check if response contains [ASK_TO_SAVE: feature]
                    if "[ASK_TO_SAVE:" in response:
                        # Extract feature
                        match = re.search(r'\[ASK_TO_SAVE:\s*([^\]]+)\]', response)
                        if match:
                            self.pending_save_feature = match.group(1).strip()
                            self.pending_save_question = user_input
                            self.conversation_state = ConversationState.ASKING_TO_SAVE

                            # Clean response (remove marker)
                            response = re.sub(r'\[ASK_TO_SAVE:[^\]]+\]', '', response).strip()

                    # Display response only if not already streamed
                    if not was_streamed:
                        self.console.print("\n[bold green]LAUREN AI:[/bold green]")
                        self.console.print(Markdown(response))

                elif self.conversation_state == ConversationState.ASKING_TO_SAVE:
                    # User should respond Y/N
                    if user_input.lower() in ['y', 'yes', 'si', 'sí']:
                        # Transition to prompting for value
                        self.conversation_state = ConversationState.PROMPTING_FOR_VALUE

                        # Generate contextual prompt
                        prompt = self._generate_value_prompt(self.pending_save_feature)
                        self.console.print(f"\n[bold green]LAUREN AI:[/bold green] {prompt}")

                    elif user_input.lower() in ['n', 'no']:
                        # User declined, go back to normal
                        self.conversation_state = ConversationState.NORMAL
                        self.pending_save_feature = None
                        self.pending_save_question = None
                        self.console.print("\n[bold green]LAUREN AI:[/bold green] Entendido!")

                    else:
                        # Invalid response, ask again
                        self.console.print("\n[bold yellow]LAUREN AI:[/bold yellow] Por favor responde Y (sí) o N (no)")

                elif self.conversation_state == ConversationState.PROMPTING_FOR_VALUE:
                    # User provided the value to save
                    value = user_input

                    # Save to memory
                    success = await self._save_to_memory(
                        feature=self.pending_save_feature,
                        value=value
                    )

                    if success:
                        # Determine marker
                        marker = "(+)" if self.context_manager.current_project_db else "(*)"
                        self.console.print(
                            f"\n[bold green]LAUREN AI:[/bold green] {marker} Excelente! He almacenado esta información en memoria!"
                        )
                    else:
                        self.console.print(
                            f"\n[bold red]LAUREN AI:[/bold red] Error al guardar la información. Por favor intenta nuevamente."
                        )

                    # Reset state
                    self.conversation_state = ConversationState.NORMAL
                    self.pending_save_feature = None
                    self.pending_save_question = None

            except KeyboardInterrupt:
                self.console.print("\n[yellow]Interrupted. Type 'exit' to quit.[/yellow]")
            except Exception as e:
                self.console.print(f"\n[red]Error: {str(e)}[/red]")
                logger.error(f"Interactive chat error: {e}", exc_info=True)

    def _generate_value_prompt(self, feature: str) -> str:
        """Generate contextual prompt based on feature type."""
        prompts = {
            "nombre": "Por favor ingresa tu nombre",
            "edad": "Por favor ingresa tu edad",
            "país": "Por favor ingresa el país donde vives",
            "país de residencia": "Por favor ingresa el país donde vives",
            "comida favorita": "Por favor ingresa tu comida favorita",
            "color favorito": "Por favor ingresa tu color favorito",
            "backend": "Por favor ingresa el backend que están usando",
            "frontend": "Por favor ingresa el frontend que están usando",
            "database": "Por favor ingresa la base de datos que están usando",
        }

        return prompts.get(feature.lower(), f"Por favor ingresa {feature}")

    async def _save_to_memory(self, feature: str, value: str) -> bool:
        """Save feature-value pair to memory using save_decision tool."""
        try:
            # Construct natural language input for normalization
            if feature.lower() in ["nombre", "edad", "comida favorita", "color favorito"]:
                natural_input = f"Mi {feature} es {value}"
            else:
                natural_input = f"{feature}: {value}"

            # Determine category
            personal_features = ["nombre", "edad", "país", "país de residencia", "comida favorita", "color favorito"]
            category = "personal" if feature.lower() in personal_features else "architecture"

            # Get SaveDecisionTool
            save_tool = self.tools_registry.get_tool("save_decision")

            # Execute save
            result = await save_tool.execute(
                decision=natural_input,
                rationale="User provided information",
                category=category
            )

            return result.success

        except Exception as e:
            logger.error(f"Error saving to memory: {e}")
            return False

    def _detect_profile_field(self, message: str) -> tuple[str, str] | None:
        """
        Detect if user mentioned a profile field.

        Returns:
            (field_name, extracted_value) or None
        """
        message_lower = message.lower()

        for field, triggers in self.PROFILE_FIELD_TRIGGERS.items():
            for trigger in triggers:
                if trigger in message_lower:
                    # Intentar extraer valor (implementación simple)
                    value = self._extract_value_simple(message, field, trigger)
                    if value:
                        return (field, value)

        return None

    def _extract_value_simple(self, message: str, field: str, trigger: str) -> str | None:
        """Extract value from message based on field and trigger (simple heuristic)."""
        message_lower = message.lower()

        # Patrones comunes para extraer valores
        # "Tengo 30 años" → valor = "30"
        # "Mi nombre es Carlos" → valor = "Carlos"
        # "Soy ingeniero de datos" → valor = "ingeniero de datos"

        if field == "edad":
            # Buscar números
            import re

            numbers = re.findall(r"\d+", message)
            if numbers:
                return numbers[0]

        elif field == "nombre":
            # Buscar después de "nombre es", "llamo", etc.
            patterns = [r"nombre es (\w+)", r"me llamo (\w+)", r"mi nombre (\w+)"]
            import re

            for pattern in patterns:
                match = re.search(pattern, message_lower)
                if match:
                    return match.group(1).title()

        elif field == "profesion":
            # Buscar después de "soy", "trabajo como"
            patterns = [
                r"soy ([a-záéíóúñ\s]+)",
                r"trabajo como ([a-záéíóúñ\s]+)",
                r"profesion[:\s]+([a-záéíóúñ\s]+)",
            ]
            import re

            for pattern in patterns:
                match = re.search(pattern, message_lower)
                if match:
                    value = match.group(1).strip()
                    # Limpiar (tomar hasta punto, coma, etc.)
                    value = value.split(".")[0].split(",")[0].strip()
                    return value

        # Para otros campos, devolver el mensaje completo (el LLM lo procesará)
        return message

    def _is_explicit_save(self, message: str) -> tuple[bool, str]:
        """
        Check if user explicitly requested to save something.

        Returns:
            (is_explicit, content_to_save)
        """
        message_lower = message.lower()

        for trigger in self.EXPLICIT_SAVE_TRIGGERS:
            if trigger in message_lower:
                # Extraer contenido después del trigger
                parts = message.split(trigger, 1)
                if len(parts) == 2:
                    content = parts[1].strip()
                    return (True, content)

        return (False, "")

    async def _handle_command(self, command: str) -> None:
        """
        Handle special commands.

        Args:
            command: Command string (starts with /)
        """
        parts = command[1:].split()
        cmd = parts[0] if parts else ""

        if cmd == "help":
            self.console.print(
                Panel(
                    "**Available Commands:**\n"
                    "/help - Show this help\n"
                    "/status - Show current status\n"
                    "/clear - Clear conversation history\n"
                    "/project - Show project info\n"
                    "/tools - List available tools\n"
                    "/stats - Show execution statistics",
                    title="Help",
                )
            )

        elif cmd == "status":
            summary = self.context_manager.get_context_summary()
            self.console.print(Panel(str(summary), title="Status"))

        elif cmd == "clear":
            self.context_manager.clear_history()
            self.console.print("[green]Conversation history cleared[/green]")

        elif cmd == "project":
            if self.context_manager.current_project:
                project = self.context_manager.current_project
                self.console.print(
                    Panel(
                        f"**Name:** {project.name}\n"
                        f"**Path:** {project.path}\n"
                        f"**Language:** {project.language}\n"
                        f"**Framework:** {project.framework}",
                        title="Project Info",
                    )
                )
            else:
                self.console.print("[yellow]No project detected[/yellow]")

        elif cmd == "tools":
            tools_list = "\n".join(
                f"- {name}" for name in self.tools_registry.list_tools()
            )
            self.console.print(Panel(tools_list, title="Available Tools"))

        elif cmd == "stats":
            stats = self.tools_registry.get_stats()
            self.console.print(Panel(str(stats), title="Statistics"))

        else:
            self.console.print(f"[yellow]Unknown command: {cmd}[/yellow]")
