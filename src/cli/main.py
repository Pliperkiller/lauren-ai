"""Main CLI interface for LAUREN AI agent."""

import asyncio
import os
import sys
from pathlib import Path

import typer
from dotenv import load_dotenv
from loguru import logger
from rich.console import Console
from rich.markdown import Markdown
from rich.panel import Panel

from ..agent.orchestrator import AgentOrchestrator
from ..context.manager import ContextManager
from ..llm.ollama_client import OllamaClient

# Load environment variables
load_dotenv()

# Create Typer app
app = typer.Typer(
    name="ai-agent",
    help="LAUREN AI - Local AI agent powered by Ollama",
    add_completion=False,
)

console = Console()


def setup_logging(verbose: bool = False, debug: bool = False):
    """Setup logging configuration.

    Args:
        verbose: Show INFO level logs
        debug: Show DEBUG level logs with full model output
    """
    if debug:
        log_level = "DEBUG"
        log_format = (
            "<green>{time:HH:mm:ss.SSS}</green> | "
            "<level>{level: <8}</level> | "
            "<cyan>{name}</cyan>:<cyan>{function}</cyan>:<cyan>{line}</cyan> | "
            "<level>{message}</level>"
        )
    elif verbose:
        log_level = "INFO"
        log_format = "<green>{time:HH:mm:ss}</green> | <level>{level: <8}</level> | <level>{message}</level>"
    else:
        log_level = "WARNING"
        log_format = "<green>{time:HH:mm:ss}</green> | <level>{level: <8}</level> | <level>{message}</level>"

    logger.remove()
    logger.add(
        sys.stderr,
        level=log_level,
        format=log_format,
    )
    # Always log everything to file for debugging
    logger.add(
        Path.home() / ".ai-agent" / "logs" / "agent.log",
        rotation="10 MB",
        retention="7 days",
        level="DEBUG",
    )


async def check_ollama_health() -> bool:
    """Check if Ollama is running."""
    async with OllamaClient() as client:
        healthy = await client.check_health()
        if not healthy:
            console.print(
                Panel(
                    "[bold red]Ollama is not running![/bold red]\n\n"
                    "Please start Ollama with:\n"
                    "[cyan]ollama serve[/cyan]",
                    title="Error",
                )
            )
        return healthy


@app.command()
def chat(
    message: str = typer.Argument(None, help="Message to send to the agent"),
    project: str = typer.Option(
        None, "--project", "-p", help="Project path to use for context"
    ),
    model: str = typer.Option(
        None, "--model", "-m", help="Ollama model to use (default: from .env)"
    ),
    auto_approve: bool = typer.Option(
        False, "--yes", "-y", help="Auto-approve all confirmations"
    ),
    interactive: bool = typer.Option(
        False, "--interactive", "-i", help="Start interactive mode"
    ),
    verbose: bool = typer.Option(
        False, "--verbose", "-v", help="Enable verbose logging"
    ),
    debug: bool = typer.Option(
        False, "--debug", "-d", help="Enable debug mode (shows full model output and tool calls)"
    ),
):
    """
    Chat with the AI agent.

    If no message is provided, starts interactive mode.

    Use --debug to see full model responses and tool invocations.
    """
    setup_logging(verbose=verbose, debug=debug)

    # Run async code
    asyncio.run(_chat_async(message, project, model, auto_approve, interactive, debug))


async def _chat_async(
    message: str | None,
    project: str | None,
    model: str | None,
    auto_approve: bool,
    interactive: bool,
    debug: bool = False,
):
    """Async implementation of chat command."""
    # Check Ollama health
    if not await check_ollama_health():
        raise typer.Exit(1)

    # Use model from env if not specified
    model = model or os.getenv("DEFAULT_MODEL", "deepseek-coder:33b")

    # Initialize components
    working_dir = project or "."
    context_manager = ContextManager(working_dir)

    async with OllamaClient(default_model=model) as ollama_client:
        orchestrator = AgentOrchestrator(
            ollama_client=ollama_client,
            context_manager=context_manager,
            model=model,
            auto_approve=auto_approve,
            debug_mode=debug,
        )

        # Interactive mode
        if interactive or not message:
            await orchestrator.chat_interactive()
            return

        # Single message mode
        console.print(f"\n[bold blue]You:[/bold blue] {message}")

        response, was_streamed = await orchestrator.process_message(message, project)

        # Only print if not already streamed
        if not was_streamed:
            console.print("\n[bold green]LAUREN AI:[/bold green]")
            console.print(Markdown(response))


@app.command()
def edit(
    file_path: str = typer.Argument(..., help="File to edit"),
    instruction: str = typer.Argument(..., help="Edit instruction"),
    model: str = typer.Option(
        None, "--model", "-m", help="Ollama model to use (default: from .env)"
    ),
    auto_approve: bool = typer.Option(
        False, "--yes", "-y", help="Auto-approve changes"
    ),
    verbose: bool = typer.Option(
        False, "--verbose", "-v", help="Enable verbose logging"
    ),
):
    """
    Edit a file using natural language instructions.

    Example:
        ai-agent edit main.py "Add error handling to the main function"
    """
    setup_logging(verbose)
    asyncio.run(_edit_async(file_path, instruction, model, auto_approve))


async def _edit_async(
    file_path: str, instruction: str, model: str | None, auto_approve: bool
):
    """Async implementation of edit command."""
    if not await check_ollama_health():
        raise typer.Exit(1)

    # Use model from env if not specified (prefer CODE_MODEL for editing)
    model = model or os.getenv("CODE_MODEL") or os.getenv("DEFAULT_MODEL", "deepseek-coder:33b")

    # Check if file exists
    if not Path(file_path).exists():
        console.print(f"[red]Error: File not found: {file_path}[/red]")
        raise typer.Exit(1)

    # Initialize components
    context_manager = ContextManager()

    async with OllamaClient(default_model=model) as ollama_client:
        orchestrator = AgentOrchestrator(
            ollama_client=ollama_client,
            context_manager=context_manager,
            model=model,
            auto_approve=auto_approve,
        )

        # Read file content first
        try:
            with open(file_path, 'r', encoding='utf-8') as f:
                file_content = f.read()
        except Exception as e:
            console.print(f"[red]Error reading file: {e}[/red]")
            raise typer.Exit(1)

        # Build message to edit file with content included
        message = f"""Edit the file {file_path}: {instruction}

Current content of {file_path}:
```
{file_content}
```

Use file_edit tool with the EXACT text from above in old_text parameter."""

        console.print(f"\n[bold cyan]Editing {file_path}...[/bold cyan]")
        console.print(f"[cyan]Instruction:[/cyan] {instruction}\n")

        response, was_streamed = await orchestrator.process_message(message)

        # Only print if not already streamed
        if not was_streamed:
            console.print("\n[bold green]Result:[/bold green]")
            console.print(Markdown(response))


@app.command()
def search(
    query: str = typer.Argument(..., help="Search query"),
    path: str = typer.Option(".", "--path", "-p", help="Path to search in"),
    file_pattern: str = typer.Option(
        None, "--pattern", "-g", help="File pattern (e.g., '*.py')"
    ),
    verbose: bool = typer.Option(
        False, "--verbose", "-v", help="Enable verbose logging"
    ),
):
    """
    Search for code using grep.

    Example:
        ai-agent search "function main" --pattern "*.py"
    """
    setup_logging(verbose)
    asyncio.run(_search_async(query, path, file_pattern))


async def _search_async(query: str, path: str, file_pattern: str | None):
    """Async implementation of search command."""
    from pathlib import Path as PathLib
    from ..tools.file_ops import GrepTool

    # Resolve path relative to current directory
    search_path = PathLib(path).expanduser()
    if not search_path.is_absolute():
        search_path = PathLib.cwd() / search_path
    search_path = str(search_path.resolve())

    tool = GrepTool()
    params = {"pattern": query, "path": search_path}
    if file_pattern:
        params["file_pattern"] = file_pattern

    result = await tool.execute(**params)

    if result.success:
        matches = result.output
        if not matches:
            console.print("[yellow]No matches found[/yellow]")
        else:
            console.print(
                f"\n[bold green]Found {len(matches)} matches:[/bold green]\n"
            )
            for match in matches[:20]:  # Show first 20
                console.print(
                    f"[cyan]{match['file']}:{match['line']}[/cyan] {match['text'].strip()}"
                )
            if len(matches) > 20:
                console.print(f"\n[dim]... and {len(matches) - 20} more[/dim]")
    else:
        console.print(f"[red]Error: {result.error}[/red]")


@app.command()
def index(
    project_path: str = typer.Argument(".", help="Project path to index"),
    force: bool = typer.Option(
        False, "--force", "-f", help="Force re-indexing"
    ),
    verbose: bool = typer.Option(
        False, "--verbose", "-v", help="Enable verbose logging"
    ),
):
    """
    Index a project for semantic code search.

    Example:
        ai-agent index ~/code/Trad-loop
        ai-agent index . --force
    """
    setup_logging(verbose)
    asyncio.run(_index_async(project_path, force))


async def _index_async(project_path: str, force: bool):
    """Async implementation of index command."""
    from ..context.indexer import CodeIndexer
    from ..memory.database import Database
    from ..memory.vector_store import VectorStore

    # Initialize components
    database = Database()
    vector_store = VectorStore()
    indexer = CodeIndexer(database, vector_store)

    try:
        stats = indexer.index_project(project_path, force=force)

        if not stats.get("skipped"):
            console.print(f"\n[bold green]Indexing Statistics:[/bold green]")
            console.print(f"Project: {stats['project_name']}")
            console.print(f"Files indexed: {stats['files_indexed']}")
            console.print(f"Chunks indexed: {stats['chunks_indexed']}")

    except Exception as e:
        console.print(f"[red]Error indexing project: {e}[/red]")
        logger.error(f"Indexing error: {e}", exc_info=True)
        raise typer.Exit(1)


@app.command()
def analyze(
    file_path: str = typer.Argument(..., help="File to analyze"),
    action: str = typer.Option(
        "symbols", "--action", "-a", help="Action: symbols, definition, references, info"
    ),
    line: int = typer.Option(None, "--line", "-l", help="Line number (for definition/references/info)"),
    char: int = typer.Option(None, "--char", "-c", help="Character position (for definition/references/info)"),
    symbol_type: str = typer.Option(None, "--type", "-t", help="Filter by symbol type (for symbols)"),
    verbose: bool = typer.Option(False, "--verbose", "-v", help="Enable verbose logging"),
):
    """
    Analyze code using tree-sitter and LSP.

    Actions:
        symbols     - Extract all symbols (functions, classes, etc.)
        definition  - Find definition of symbol at position
        references  - Find all references to symbol
        info        - Get detailed info about symbol

    Examples:
        ai-agent analyze main.py --action symbols
        ai-agent analyze main.py --action symbols --type function
        ai-agent analyze main.py --action definition --line 10 --char 5
        ai-agent analyze main.py --action references --line 10 --char 5
    """
    setup_logging(verbose)
    asyncio.run(_analyze_async(file_path, action, line, char, symbol_type))


async def _analyze_async(
    file_path: str, action: str, line: int | None, char: int | None, symbol_type: str | None
):
    """Async implementation of analyze command."""
    from ..tools.code_analysis import (
        AnalyzeSymbolsTool,
        FindDefinitionTool,
        FindReferencesTool,
        SymbolInfoTool,
    )

    try:
        if action == "symbols":
            tool = AnalyzeSymbolsTool()
            params = {"file_path": file_path}
            if symbol_type:
                params["symbol_type"] = symbol_type

            result = await tool.execute(**params)

            if result.success:
                symbols = result.output
                console.print(f"\n[bold green]Found {len(symbols)} symbols in {file_path}[/bold green]\n")

                for symbol in symbols:
                    console.print(f"[cyan]{symbol['type'].upper()}[/cyan] {symbol['name']} ({symbol['location']})")
                    if symbol.get('signature'):
                        console.print(f"  [dim]{symbol['signature']}[/dim]")
                    if symbol.get('docstring'):
                        console.print(f"  [dim]{symbol['docstring']}[/dim]")
                    console.print()
            else:
                console.print(f"[red]Error: {result.error}[/red]")

        elif action == "definition":
            if line is None or char is None:
                console.print("[red]Error: --line and --char are required for definition action[/red]")
                raise typer.Exit(1)

            tool = FindDefinitionTool()
            result = await tool.execute(file_path=file_path, line=line, character=char)

            if result.success:
                locations = result.output
                console.print(f"\n[bold green]Definition found:[/bold green]\n")
                for loc in locations:
                    console.print(f"[cyan]{loc['file']}:{loc['line']}:{loc['character']}[/cyan]")
            else:
                console.print(f"[yellow]{result.error}[/yellow]")

        elif action == "references":
            if line is None or char is None:
                console.print("[red]Error: --line and --char are required for references action[/red]")
                raise typer.Exit(1)

            tool = FindReferencesTool()
            result = await tool.execute(file_path=file_path, line=line, character=char)

            if result.success:
                locations = result.output
                console.print(f"\n[bold green]Found {len(locations)} references:[/bold green]\n")
                for loc in locations:
                    console.print(f"[cyan]{loc['file']}:{loc['line']}:{loc['character']}[/cyan]")
            else:
                console.print(f"[yellow]{result.error}[/yellow]")

        elif action == "info":
            if line is None or char is None:
                console.print("[red]Error: --line and --char are required for info action[/red]")
                raise typer.Exit(1)

            tool = SymbolInfoTool()
            result = await tool.execute(file_path=file_path, line=line, character=char)

            if result.success:
                info = result.output
                console.print(f"\n[bold green]Symbol Information:[/bold green]\n")
                console.print(f"[cyan]Type:[/cyan] {info['type']}")
                console.print(f"[cyan]Name:[/cyan] {info['name']}")
                console.print(f"[cyan]Full Name:[/cyan] {info['full_name']}")
                console.print(f"[cyan]Location:[/cyan] {info['location']}")
                if info.get('signature'):
                    console.print(f"[cyan]Signature:[/cyan] {info['signature']}")
                if info.get('docstring'):
                    console.print(f"[cyan]Docstring:[/cyan] {info['docstring']}")
                if info.get('parameters'):
                    console.print(f"[cyan]Parameters:[/cyan] {', '.join(info['parameters'])}")
                if info.get('decorators'):
                    console.print(f"[cyan]Decorators:[/cyan] {', '.join(info['decorators'])}")
            else:
                console.print(f"[yellow]{result.error}[/yellow]")

        else:
            console.print(f"[red]Unknown action: {action}[/red]")
            console.print("Valid actions: symbols, definition, references, info")
            raise typer.Exit(1)

    except Exception as e:
        console.print(f"[red]Error: {e}[/red]")
        logger.error(f"Analysis error: {e}", exc_info=True)
        raise typer.Exit(1)


@app.command()
def version():
    """Show version information."""
    from .. import __version__

    console.print(
        Panel(
            f"[bold]LAUREN AI[/bold]\n"
            f"Version: {__version__}\n"
            f"Powered by Ollama",
            title="Version Info",
        )
    )


@app.command()
def doctor():
    """Check system dependencies and configuration."""
    setup_logging(False)
    asyncio.run(_doctor_async())


async def _doctor_async():
    """Async implementation of doctor command."""
    console.print(Panel("[bold]Running system diagnostics...[/bold]", title="Doctor"))

    checks = []

    # Check Ollama
    console.print("\n[cyan]1. Checking Ollama...[/cyan]")
    async with OllamaClient() as client:
        ollama_ok = await client.check_health()
        if ollama_ok:
            console.print("[green]✓ Ollama is running[/green]")
            models = await client.list_models()
            console.print(f"[green]✓ Found {len(models)} models[/green]")
            checks.append(True)
        else:
            console.print("[red]✗ Ollama is not running[/red]")
            checks.append(False)

    # Check ripgrep
    console.print("\n[cyan]2. Checking ripgrep...[/cyan]")
    import shutil

    if shutil.which("rg"):
        console.print("[green]✓ ripgrep is installed[/green]")
        checks.append(True)
    else:
        console.print(
            "[yellow]✗ ripgrep not found (install with: sudo apt install ripgrep)[/yellow]"
        )
        checks.append(False)

    # Check Python version
    console.print("\n[cyan]3. Checking Python version...[/cyan]")
    if sys.version_info >= (3, 12):
        console.print(f"[green]✓ Python {sys.version_info.major}.{sys.version_info.minor}[/green]")
        checks.append(True)
    else:
        console.print(
            f"[yellow]✗ Python 3.12+ recommended (current: {sys.version_info.major}.{sys.version_info.minor})[/yellow]"
        )
        checks.append(False)

    # Check log directory
    console.print("\n[cyan]4. Checking log directory...[/cyan]")
    log_dir = Path.home() / ".ai-agent" / "logs"
    if log_dir.exists():
        console.print(f"[green]✓ Log directory exists: {log_dir}[/green]")
        checks.append(True)
    else:
        log_dir.mkdir(parents=True, exist_ok=True)
        console.print(f"[green]✓ Created log directory: {log_dir}[/green]")
        checks.append(True)

    # Summary
    console.print(f"\n[bold]Summary:[/bold] {sum(checks)}/{len(checks)} checks passed")

    if all(checks):
        console.print("[bold green]✓ All checks passed! System ready.[/bold green]")
    else:
        console.print(
            "[bold yellow]⚠ Some checks failed. Agent may have limited functionality.[/bold yellow]"
        )


if __name__ == "__main__":
    app()
