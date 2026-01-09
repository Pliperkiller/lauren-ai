"""Context manager for project and conversation context with persistent memory."""

from pathlib import Path
from typing import Any, Optional

from loguru import logger
from pydantic import BaseModel, Field

from ..memory.database import Database
from ..memory.models import Project
from ..memory.vector_store import VectorStore


class ProjectContext(BaseModel):
    """Context information about a project."""

    id: Optional[int] = None
    name: str
    path: str
    language: str = "Python"
    framework: str = "None"
    recent_files: list[str] = Field(default_factory=list)
    recent_decisions: list[str] = Field(default_factory=list)


class ContextManager:
    """Manages context for the AI agent with persistent memory."""

    def __init__(
        self,
        working_dir: str = ".",
        database: Optional[Database] = None,
        vector_store: Optional[VectorStore] = None,
    ):
        """
        Initialize context manager.

        Args:
            working_dir: Current working directory
            database: Database instance (creates new if None)
            vector_store: Vector store instance (creates new if None)
        """
        self.working_dir = Path(working_dir).expanduser().resolve()
        self.current_project: Optional[ProjectContext] = None
        self.current_project_db: Optional[Project] = None
        self.conversation_history: list[dict[str, str]] = []
        self.recent_files: list[str] = []

        # Initialize database and vector store
        self.database = database or Database()
        self.vector_store = vector_store or VectorStore()

        # Initialize global user profile project for personal information
        self.global_project_db = self._init_global_project()

        logger.info(f"Initialized ContextManager with memory at: {working_dir}")

    def _init_global_project(self) -> Project:
        """
        Initialize or load the global user profile project.

        This project stores personal information that isn't tied to any specific project.

        Returns:
            Global project database object
        """
        global_project_name = "_user_global"
        global_project_path = str(Path.home() / ".ai-agent" / "global")

        # Try to load existing global project
        db_project = self.database.get_project_by_path(global_project_path)

        if not db_project:
            # Create new global project
            db_project = self.database.create_project(
                name=global_project_name,
                path=global_project_path,
                language="general",
                framework="user_profile",
            )
            logger.info(f"Created global user profile project at: {global_project_path}")
        else:
            logger.debug(f"Loaded existing global user profile project")

        return db_project

    def detect_project(self, path: str | None = None) -> ProjectContext:
        """
        Detect project information from directory and load from memory.

        Args:
            path: Path to detect from (defaults to working_dir)

        Returns:
            ProjectContext with detected and stored information
        """
        search_path = Path(path) if path else self.working_dir
        search_path = search_path.expanduser().resolve()

        logger.info(f"Detecting project at: {search_path}")

        # Try to find project root
        project_root = self._find_project_root(search_path)
        project_name = project_root.name

        # Check if project exists in database
        db_project = self.database.get_project_by_path(str(project_root))

        if db_project:
            logger.info(f"Loaded project from memory: {db_project.name}")

            # Load recent files from database
            file_accesses = self.database.get_recent_file_accesses(
                db_project.id, limit=20
            )
            recent_files = [access.file_path for access in file_accesses]

            # Load recent decisions
            decisions = self.database.get_recent_decisions(db_project.id, limit=10)
            recent_decisions = [
                f"{dec.decision} (Reason: {dec.rationale})" for dec in decisions
            ]

            context = ProjectContext(
                id=db_project.id,
                name=db_project.name,
                path=db_project.path,
                language=db_project.language or "Unknown",
                framework=db_project.framework or "None",
                recent_files=recent_files,
                recent_decisions=recent_decisions,
            )

            self.current_project_db = db_project

        else:
            # Detect language and framework
            language = self._detect_language(project_root)
            framework = self._detect_framework(project_root, language)

            # Create new project in database
            db_project = self.database.create_project(
                name=project_name,
                path=str(project_root),
                language=language,
                framework=framework,
            )

            context = ProjectContext(
                id=db_project.id,
                name=project_name,
                path=str(project_root),
                language=language,
                framework=framework,
            )

            self.current_project_db = db_project

            logger.info(f"Created new project: {project_name} ({language}, {framework})")

        self.current_project = context

        # Change working directory to project root when project is detected
        self.working_dir = Path(context.path)
        logger.debug(f"Changed working directory to: {self.working_dir}")

        return context

    def _find_project_root(self, start_path: Path) -> Path:
        """Find project root by looking for markers."""
        markers = [
            ".git",
            "pyproject.toml",
            "package.json",
            "go.mod",
            "Cargo.toml",
            "pom.xml",
            "build.gradle",
        ]

        current = start_path
        while current != current.parent:
            for marker in markers:
                if (current / marker).exists():
                    return current
            current = current.parent

        return start_path

    def _detect_language(self, project_path: Path) -> str:
        """Detect primary programming language."""
        if (project_path / "pyproject.toml").exists() or (
            project_path / "setup.py"
        ).exists():
            return "Python"
        elif (project_path / "package.json").exists():
            return "JavaScript"
        elif (project_path / "go.mod").exists():
            return "Go"
        elif (project_path / "Cargo.toml").exists():
            return "Rust"
        elif (project_path / "pom.xml").exists():
            return "Java"

        # Count file extensions
        extensions = {
            ".py": "Python",
            ".js": "JavaScript",
            ".ts": "TypeScript",
            ".go": "Go",
            ".rs": "Rust",
            ".java": "Java",
            ".c": "C",
            ".cpp": "C++",
        }

        counts = {}
        for ext, lang in extensions.items():
            files = list(project_path.glob(f"**/*{ext}"))[:100]  # Sample first 100
            if files:
                counts[lang] = counts.get(lang, 0) + len(files)

        if counts:
            return max(counts, key=counts.get)

        return "Unknown"

    def _detect_framework(self, project_path: Path, language: str) -> str:
        """Detect framework being used."""
        if language == "Python":
            if (project_path / "pyproject.toml").exists():
                try:
                    with open(project_path / "pyproject.toml") as f:
                        content = f.read().lower()
                        if "fastapi" in content:
                            return "FastAPI"
                        elif "django" in content:
                            return "Django"
                        elif "flask" in content:
                            return "Flask"
                except:
                    pass

            if (project_path / "requirements.txt").exists():
                try:
                    with open(project_path / "requirements.txt") as f:
                        content = f.read().lower()
                        if "fastapi" in content:
                            return "FastAPI"
                        elif "django" in content:
                            return "Django"
                        elif "flask" in content:
                            return "Flask"
                except:
                    pass

        elif language in ["JavaScript", "TypeScript"]:
            if (project_path / "package.json").exists():
                try:
                    import json

                    with open(project_path / "package.json") as f:
                        data = json.load(f)
                        deps = {
                            **data.get("dependencies", {}),
                            **data.get("devDependencies", {}),
                        }
                        if "next" in deps:
                            return "Next.js"
                        elif "react" in deps:
                            return "React"
                        elif "vue" in deps:
                            return "Vue"
                        elif "express" in deps:
                            return "Express"
                except:
                    pass

        return "None"

    def add_to_history(self, role: str, content: str) -> None:
        """Add message to conversation history."""
        self.conversation_history.append({"role": role, "content": content})

    def get_recent_history(self, limit: int = 10) -> list[dict[str, str]]:
        """Get recent conversation history."""
        return self.conversation_history[-limit:]

    def save_conversation(
        self,
        user_message: str,
        agent_response: str,
        tools_used: list | None = None,
        model_used: str | None = None,
        success: bool = True,
    ) -> None:
        """Save conversation to database."""
        if self.current_project_db:
            self.database.save_conversation(
                project_id=self.current_project_db.id,
                user_message=user_message,
                agent_response=agent_response,
                tools_used=tools_used,
                model_used=model_used,
                success=success,
            )

    def load_conversation_history(self, limit: int = 10) -> list[dict[str, str]]:
        """Load conversation history from database."""
        if not self.current_project_db:
            return []

        conversations = self.database.get_recent_conversations(
            self.current_project_db.id, limit=limit
        )

        history = []
        for conv in reversed(conversations):  # Reverse to get chronological order
            history.append({"role": "user", "content": conv.user_message})
            history.append({"role": "assistant", "content": conv.agent_response})

        return history

    def track_file_access(self, file_path: str, access_type: str = "read") -> None:
        """Track recently accessed files."""
        if file_path not in self.recent_files:
            self.recent_files.append(file_path)
            if self.current_project:
                self.current_project.recent_files.append(file_path)

        # Keep only recent 20 files
        self.recent_files = self.recent_files[-20:]
        if self.current_project:
            self.current_project.recent_files = self.current_project.recent_files[-20:]

        # Save to database
        if self.current_project_db:
            self.database.track_file_access(
                project_id=self.current_project_db.id,
                file_path=file_path,
                access_type=access_type,
            )

    def search_similar_code(
        self, query: str, top_k: int = 5, filter_file: str | None = None
    ) -> list:
        """Search for similar code using vector store."""
        if not self.current_project:
            return []

        results = self.vector_store.search_similar(
            project_name=self.current_project.name,
            query=query,
            top_k=top_k,
            filter_file=filter_file,
        )

        return results

    def get_context_summary(self) -> dict[str, Any]:
        """Get summary of current context."""
        summary = {
            "working_dir": str(self.working_dir),
            "recent_files": self.recent_files,
            "conversation_length": len(self.conversation_history),
        }

        if self.current_project:
            summary["project"] = {
                "id": self.current_project.id,
                "name": self.current_project.name,
                "path": self.current_project.path,
                "language": self.current_project.language,
                "framework": self.current_project.framework,
            }

            # Add stats if project exists in DB
            if self.current_project_db:
                stats = self.database.get_project_stats(self.current_project_db.id)
                summary["project"]["stats"] = stats

        return summary

    def clear_history(self) -> None:
        """Clear conversation history."""
        self.conversation_history.clear()
        logger.info("Cleared conversation history")

    def save_decision(
        self,
        decision: str,
        rationale: str,
        category: str | None = None,
        impact: str | None = None,
    ) -> None:
        """Save an important decision for future reference."""
        entry = f"{decision} (Reason: {rationale})"

        if self.current_project:
            self.current_project.recent_decisions.append(entry)
            self.current_project.recent_decisions = (
                self.current_project.recent_decisions[-10:]
            )

        # Save to database
        if self.current_project_db:
            self.database.save_decision(
                project_id=self.current_project_db.id,
                decision=decision,
                rationale=rationale,
                category=category,
                impact=impact,
            )

        logger.info(f"Saved decision: {decision}")
