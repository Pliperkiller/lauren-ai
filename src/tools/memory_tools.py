"""Memory tools for saving and retrieving information."""

from loguru import logger

from .base import BaseTool, ToolParameter, ToolPermission, ToolResult


class SaveDecisionTool(BaseTool):
    """Tool for saving important decisions to memory."""

    name = "save_decision"
    description = "Save an important decision, preference, or note to long-term memory for this project"
    permissions = []
    requires_confirmation = False
    parameters = [
        ToolParameter(
            name="decision",
            type="string",
            description="The decision or information to remember",
        ),
        ToolParameter(
            name="rationale",
            type="string",
            description="Why this decision was made or context about it",
            required=False,
            default="User preference",
        ),
        ToolParameter(
            name="category",
            type="string",
            description="Category (e.g., 'architecture', 'strategy', 'preference')",
            required=False,
            default="general",
        ),
    ]

    def __init__(self, context_manager=None, normalizer=None):
        """Initialize with context manager and normalizer."""
        super().__init__()
        self.context_manager = context_manager
        self.normalizer = normalizer

    def validate_params(self, **kwargs) -> tuple[bool, str | None]:
        """Validate parameters."""
        if "decision" not in kwargs:
            return False, "decision parameter is required"

        if not kwargs["decision"].strip():
            return False, "decision cannot be empty"

        return True, None

    async def execute(self, **kwargs) -> ToolResult:
        """
        Save decision to memory.

        Args:
            decision: The decision to remember
            rationale: Why this decision was made
            category: Category of the decision

        Returns:
            ToolResult confirming the save
        """
        decision = kwargs["decision"]
        rationale = kwargs.get("rationale", "User preference")
        category = kwargs.get("category", "general")

        try:
            if not self.context_manager:
                return ToolResult(
                    success=False,
                    error="Context manager not available",
                    output="",
                )

            # Save decisions ONLY to current project (not global)
            # Personal data should use update_profile or add_generic_memory instead
            if not self.context_manager.current_project_db:
                return ToolResult(
                    success=False,
                    error="No active project. Use 'update_profile' or 'add_generic_memory' for personal data.",
                    output="",
                )

            # Normalize the decision content before saving if applicable
            content_to_save = decision  # Default: use original

            if self.normalizer and category in ["personal", "general"]:
                # Only normalize personal/general info
                try:
                    content_to_save = await self.normalizer.normalize_decision(
                        decision, category
                    )
                    logger.debug(f"Normalized: '{decision}' → '{content_to_save}'")
                except Exception as e:
                    logger.warning(f"Normalization failed, using original: {e}")
                    content_to_save = decision

            # Save decision to database (normalized if applicable)
            self.context_manager.database.save_decision(
                project_id=self.context_manager.current_project_db.id,
                decision=content_to_save,
                rationale=rationale,
                category=category,
            )

            # Visual marker: (p) for project memory
            marker = "(p)"
            logger.info(f"Saved decision to project: {content_to_save}")

            return ToolResult(
                success=True,
                output=f"{marker} Decision saved to project memory: {decision}",
                metadata={"category": category, "rationale": rationale},
            )

        except Exception as e:
            logger.error(f"Error saving decision: {e}")
            return ToolResult(
                success=False, error=f"Failed to save: {str(e)}", output=""
            )


class RecallMemoryTool(BaseTool):
    """Tool for recalling saved decisions and information."""

    name = "recall_memory"
    description = "Recall previously saved decisions, preferences, and notes from memory"
    permissions = []
    requires_confirmation = False
    parameters = [
        ToolParameter(
            name="query",
            type="string",
            description="What to search for in memory (optional - shows all if not provided)",
            required=False,
            default="",
        ),
        ToolParameter(
            name="limit",
            type="integer",
            description="Maximum number of memories to recall (default: 10)",
            required=False,
            default=10,
        ),
    ]

    def __init__(self, context_manager=None):
        """Initialize with context manager."""
        super().__init__()
        self.context_manager = context_manager

    def validate_params(self, **kwargs) -> tuple[bool, str | None]:
        """Validate parameters."""
        return True, None

    async def execute(self, **kwargs) -> ToolResult:
        """
        Recall memories from database.

        Args:
            query: Search query (optional)
            limit: Max results

        Returns:
            ToolResult with recalled memories
        """
        query = kwargs.get("query", "")
        limit = kwargs.get("limit", 10)

        try:
            if not self.context_manager:
                return ToolResult(
                    success=False,
                    error="Context manager not available",
                    output=[],
                )

            # Always use global_project_db for user profile/generic data (no project context needed)
            # Use current_project_db for project-specific decisions
            global_project_id = self.context_manager.global_project_db.id if self.context_manager.global_project_db else None
            current_project_id = self.context_manager.current_project_db.id if self.context_manager.current_project_db else None

            if not global_project_id:
                return ToolResult(
                    success=False,
                    error="No global project context available",
                    output=[],
                )

            # Search in THREE sources: user_profile, generic_data, and project decisions
            all_results = []

            # 1. Search in user_profile (structured fields) - ALWAYS from global project
            try:
                profile_results = self.context_manager.database.search_user_profile(
                    global_project_id, query or ""
                )
                for result in profile_results:
                    all_results.append({
                        "decision": f"{result['field']}: {result['value']}",
                        "category": "profile",
                        "created_at": None,
                        "source": "(u)"  # User profile marker
                    })
            except Exception as e:
                logger.warning(f"Error searching user_profile: {e}")

            # 2. Search in generic_data (unstructured memories) - ALWAYS from global project
            try:
                generic_results = self.context_manager.database.search_generic_memories(
                    global_project_id, query or "", limit=limit
                )
                for result in generic_results:
                    all_results.append({
                        "decision": result['content'],
                        "category": "generic",
                        "created_at": result.get('timestamp'),
                        "source": "(g)"  # Generic data marker
                    })
            except Exception as e:
                logger.warning(f"Error searching generic_data: {e}")

            # 3. Get decisions from database ONLY if there's a current project
            decisions = []
            if current_project_id:
                decisions = self.context_manager.database.get_recent_decisions(
                    current_project_id, limit=limit
                )

            if not all_results and not decisions:
                return ToolResult(
                    success=True,
                    output=[],
                    metadata={"message": "No memories found"},
                )

            # Filter by query if provided
            if query:
                query_lower = query.lower()

                # Add synonym translations for common terms
                synonyms = {
                    "nombre": ["name", "nombre", "llamo", "called"],
                    "name": ["name", "nombre", "llamo", "called"],
                    "llamo": ["name", "nombre", "llamo", "called"],
                    "apellido": ["last name", "apellido", "surname"],
                    "last": ["last name", "apellido", "surname"],
                    "surname": ["last name", "apellido", "surname"],
                    "edad": ["age", "edad", "years", "años", "viejo", "old"],
                    "age": ["age", "edad", "years", "años", "viejo", "old"],
                    "años": ["years", "años", "age", "edad"],
                    "years": ["years", "años", "age", "edad"],
                    "viejo": ["age", "edad", "years", "años", "viejo", "old"],
                    "profesion": ["profession", "profesion", "job", "work", "trabajo", "occupation"],
                    "profession": ["profession", "profesion", "job", "work", "trabajo"],
                    "trabajo": ["profession", "profesion", "job", "work", "trabajo"],
                    "birth": ["birth", "nacimiento", "nací", "born", "birthday", "cumpleaños", "fecha"],
                    "nacimiento": ["birth", "nacimiento", "nací", "born", "birthday", "cumpleaños", "fecha"],
                    "nací": ["birth", "nacimiento", "nací", "born", "birthday", "cumpleaños", "fecha"],
                    "born": ["birth", "nacimiento", "nací", "born", "birthday", "cumpleaños", "fecha"],
                    "cumpleaños": ["birth", "nacimiento", "nací", "born", "birthday", "cumpleaños", "fecha"],
                    "birthday": ["birth", "nacimiento", "nací", "born", "birthday", "cumpleaños", "fecha"],
                    "comida": ["comida", "food", "comer", "eat", "gusta comer", "favorita", "favorite"],
                    "comer": ["comida", "food", "comer", "eat", "gusta comer", "favorita", "favorite"],
                    "food": ["comida", "food", "comer", "eat", "gusta comer", "favorita", "favorite"],
                    "eat": ["comida", "food", "comer", "eat", "gusta comer", "favorita", "favorite"],
                    "favorito": ["favorito", "favorite", "favorita", "gusta", "like", "prefer", "prefiero"],
                    "favorita": ["favorito", "favorite", "favorita", "gusta", "like", "prefer", "prefiero"],
                    "favorite": ["favorito", "favorite", "favorita", "gusta", "like", "prefer"],
                    "gusta": ["favorito", "favorite", "favorita", "gusta", "like", "prefer", "prefiero"],
                    "like": ["favorito", "favorite", "favorita", "gusta", "like", "prefer"],
                    "color": ["color", "colour"],
                    "colour": ["color", "colour"],
                }

                # Get all search terms (original + synonyms)
                # First add the full query
                search_terms = [query_lower]

                # Then check if any word in the query has synonyms
                query_words = query_lower.split()
                for word in query_words:
                    if word in synonyms:
                        search_terms.extend(synonyms[word])

                # Filter decisions
                decisions = [
                    d
                    for d in decisions
                    if any(
                        term in d.decision.lower()
                        or term in (d.rationale or "").lower()
                        or term in (d.category or "").lower()
                        for term in search_terms
                    )
                ]

                # Filter all_results (profile + generic)
                all_results = [
                    r
                    for r in all_results
                    if any(term in r["decision"].lower() for term in search_terms)
                ]

            # Marker for project memories (only if there's a current project)
            marker = "(p)"  # Project memory marker

            # Format results from ALL sources
            memories = []

            # Track which profile fields we've seen from user_profile (to avoid duplicates from decisions)
            profile_fields_seen = set()

            # Add profile and generic results (already have source markers)
            for result in all_results:
                # Track profile field names (e.g., "nombres", "profesion")
                if result["category"] == "profile":
                    # Extract field name from "field: value" format
                    field_name = result["decision"].split(":")[0].strip()
                    profile_fields_seen.add(field_name)

                memories.append({
                    "marker": result["source"],  # (u) for user profile or (g) for generic
                    "decision": result["decision"],
                    "rationale": None,
                    "category": result["category"],
                    "impact": None,
                    "timestamp": result.get("created_at"),
                })

            # Add decisions from database (but skip if it's a profile field already in user_profile)
            # Map of user_profile field names to keywords that might appear in decisions
            profile_keywords = {
                "nombres": ["nombres", "nombre", "name", "llamo", "llamarme"],
                "apellidos": ["apellidos", "apellido", "surname", "last name"],
                "profesion": ["profesion", "profesión", "profession", "trabajo", "job"],
                "fecha_nacimiento": ["edad", "age", "años", "years old", "nacimiento", "birthday"],
                "email": ["email", "correo", "e-mail"],
                "telefono": ["telefono", "teléfono", "phone"],
                "nacionalidad": ["nacionalidad", "nationality", "país", "pais", "country"],
            }

            for dec in decisions:
                # Check if this decision is about a profile field that exists in user_profile
                skip_decision = False
                for profile_field, keywords in profile_keywords.items():
                    # If user_profile has this field and decision mentions it, skip it
                    if profile_field in profile_fields_seen:
                        if any(keyword in dec.decision.lower() for keyword in keywords):
                            skip_decision = True
                            break

                if not skip_decision:
                    memories.append({
                        "marker": marker,  # (p) for project
                        "decision": dec.decision,
                        "rationale": dec.rationale,
                        "category": dec.category,
                        "impact": dec.impact,
                        "timestamp": dec.timestamp.isoformat() if dec.timestamp else None,
                    })

            # Sort all memories by timestamp (most recent first)
            memories = sorted(
                memories,
                key=lambda m: m["timestamp"] if m["timestamp"] else "",
                reverse=True
            )

            # Limit to requested count
            memories = memories[:limit]

            # Build context description
            sources = []
            if any(m["marker"] == "(u)" for m in memories):
                sources.append("profile")
            if any(m["marker"] == "(g)" for m in memories):
                sources.append("generic")
            if any(m["marker"] == "(p)" for m in memories):
                sources.append("project")

            context_desc = " + ".join(sources) if sources else "no data"

            logger.info(f"Recalled {len(memories)} memories from: {context_desc}")

            return ToolResult(
                success=True,
                output=memories,
                metadata={"count": len(memories), "query": query, "sources": sources},
            )

        except Exception as e:
            logger.error(f"Error recalling memory: {e}")
            return ToolResult(
                success=False, error=f"Failed to recall: {str(e)}", output=[]
            )


class ProjectStatsTool(BaseTool):
    """Tool for getting project statistics from memory."""

    name = "project_stats"
    description = "Get statistics about the current project (files accessed, conversations, decisions)"
    permissions = []
    requires_confirmation = False
    parameters = []

    def __init__(self, context_manager=None):
        """Initialize with context manager."""
        super().__init__()
        self.context_manager = context_manager

    def validate_params(self, **kwargs) -> tuple[bool, str | None]:
        """Validate parameters."""
        return True, None

    async def execute(self, **kwargs) -> ToolResult:
        """
        Get project statistics.

        Returns:
            ToolResult with project stats
        """
        try:
            if not self.context_manager:
                return ToolResult(
                    success=False,
                    error="Context manager not available",
                    output={},
                )

            if not self.context_manager.current_project_db:
                return ToolResult(
                    success=False,
                    error="No project context. Use --project flag to specify a project",
                    output={},
                )

            project_db = self.context_manager.current_project_db
            stats = self.context_manager.database.get_project_stats(project_db.id)

            # Add project info
            stats["project_name"] = project_db.name
            stats["project_path"] = project_db.path
            stats["language"] = project_db.language
            stats["framework"] = project_db.framework
            stats["created_at"] = (
                project_db.created_at.isoformat() if project_db.created_at else None
            )
            stats["last_accessed"] = (
                project_db.last_accessed.isoformat()
                if project_db.last_accessed
                else None
            )

            logger.info(f"Retrieved stats for project: {project_db.name}")

            return ToolResult(success=True, output=stats)

        except Exception as e:
            logger.error(f"Error getting project stats: {e}")
            return ToolResult(
                success=False, error=f"Failed to get stats: {str(e)}", output={}
            )


class ForgetMemoryTool(BaseTool):
    """Tool for deleting saved decisions and information from memory."""

    name = "forget_memory"
    description = "Delete saved decisions, preferences, and notes from memory"
    permissions = []
    requires_confirmation = True  # Require confirmation before deleting
    parameters = [
        ToolParameter(
            name="scope",
            type="string",
            description="What to forget: 'all' (everything), 'personal' (only personal info), 'category:NAME' (specific category), or 'query:TEXT' (matching text)",
            required=True,
        ),
        ToolParameter(
            name="confirm",
            type="boolean",
            description="Must be true to confirm deletion",
            required=False,
            default=False,
        ),
    ]

    def __init__(self, context_manager=None):
        """Initialize with context manager."""
        super().__init__()
        self.context_manager = context_manager

    def validate_params(self, **kwargs) -> tuple[bool, str | None]:
        """Validate parameters."""
        if "scope" not in kwargs:
            return False, "scope parameter is required"

        scope = kwargs["scope"]
        valid_scopes = ["all", "personal"]

        # Check if it's a category or query scope
        if not (
            scope in valid_scopes
            or scope.startswith("category:")
            or scope.startswith("query:")
        ):
            return (
                False,
                "scope must be 'all', 'personal', 'category:NAME', or 'query:TEXT'",
            )

        return True, None

    async def execute(self, **kwargs) -> ToolResult:
        """
        Delete memories from database.

        Args:
            scope: What to delete ('all', 'personal', 'category:NAME', 'query:TEXT')
            confirm: Must be True to proceed

        Returns:
            ToolResult with number of deleted memories
        """
        scope = kwargs["scope"]
        confirm = kwargs.get("confirm", False)

        # Safety check: require confirmation
        if not confirm:
            return ToolResult(
                success=False,
                error="Deletion requires confirm=true parameter for safety",
                output={"deleted_count": 0},
            )

        try:
            if not self.context_manager:
                return ToolResult(
                    success=False,
                    error="Context manager not available",
                    output={"deleted_count": 0},
                )

            # Use current project if available, otherwise use global project
            target_project = (
                self.context_manager.current_project_db
                or self.context_manager.global_project_db
            )

            if not target_project:
                return ToolResult(
                    success=False,
                    error="No project context available",
                    output={"deleted_count": 0},
                )

            # Parse scope and delete accordingly
            category = None
            query = None
            delete_all = False

            if scope == "all":
                delete_all = True
            elif scope == "personal":
                category = "personal"
            elif scope.startswith("category:"):
                category = scope.split(":", 1)[1]
            elif scope.startswith("query:"):
                query = scope.split(":", 1)[1]

            # Delete from database
            deleted_count = self.context_manager.database.delete_decisions(
                project_id=target_project.id,
                category=category,
                decision_query=query,
                delete_all=delete_all,
            )

            # If scope is "all", also clear user_profile data (u) and generic_data (g)
            profile_cleared = False
            if delete_all:
                # For "all" scope, clear user profile data from global project
                global_project_id = self.context_manager.global_project_db.id if self.context_manager.global_project_db else None
                if global_project_id:
                    profile_cleared = self.context_manager.database.clear_user_profile(global_project_id)

            context_type = "project" if self.context_manager.current_project_db else "global profile"
            # Delete markers: (-) for project deletion, (/) for global deletion
            delete_marker = "(-)" if self.context_manager.current_project_db else "(/)"

            if deleted_count > 0 or profile_cleared:
                # Build message based on what was deleted
                items_deleted = []
                if profile_cleared:
                    items_deleted.append("perfil de usuario (u) y datos generales (g)")
                if deleted_count > 0:
                    items_deleted.append(f"{deleted_count} decisiones de proyecto (p)")

                message = f"{delete_marker} Eliminado: {', '.join(items_deleted)}"

                logger.info(
                    f"Deleted {deleted_count} memories from {context_type} (scope: {scope}), profile_cleared={profile_cleared}"
                )
                return ToolResult(
                    success=True,
                    output={
                        "marker": delete_marker,
                        "deleted_count": deleted_count,
                        "profile_cleared": profile_cleared,
                        "scope": scope,
                        "context": context_type,
                    },
                    metadata={"message": message},
                )
            else:
                return ToolResult(
                    success=True,
                    output={"deleted_count": 0},
                    metadata={"message": "No memories found matching the criteria"},
                )

        except Exception as e:
            logger.error(f"Error deleting memories: {e}")
            return ToolResult(
                success=False,
                error=f"Failed to delete: {str(e)}",
                output={"deleted_count": 0},
            )


class DeleteProjectTool(BaseTool):
    """Tool for deleting a project and all its data from memory."""

    name = "delete_project"
    description = "Delete a project and all associated data (decisions, conversations, file accesses) from memory"
    permissions = []
    requires_confirmation = True  # Require confirmation before deleting
    parameters = [
        ToolParameter(
            name="confirm",
            type="boolean",
            description="Must be true to confirm project deletion (IRREVERSIBLE)",
            required=False,
            default=False,
        ),
    ]

    def __init__(self, context_manager=None):
        """Initialize with context manager."""
        super().__init__()
        self.context_manager = context_manager

    def validate_params(self, **kwargs) -> tuple[bool, str | None]:
        """Validate parameters."""
        return True, None

    async def execute(self, **kwargs) -> ToolResult:
        """
        Delete the current project from database.

        Args:
            confirm: Must be True to proceed (IRREVERSIBLE)

        Returns:
            ToolResult with deletion status
        """
        confirm = kwargs.get("confirm", False)

        # Safety check: require confirmation
        if not confirm:
            return ToolResult(
                success=False,
                error="Project deletion requires confirm=true parameter (IRREVERSIBLE OPERATION)",
                output={"deleted": False},
            )

        try:
            if not self.context_manager:
                return ToolResult(
                    success=False,
                    error="Context manager not available",
                    output={"deleted": False},
                )

            # Can only delete project-specific contexts, not global profile
            if not self.context_manager.current_project_db:
                return ToolResult(
                    success=False,
                    error="No project context available. Cannot delete global profile.",
                    output={"deleted": False},
                )

            project = self.context_manager.current_project_db
            project_id = project.id
            project_name = project.name
            project_path = project.path

            # Delete from database
            deleted = self.context_manager.database.delete_project(project_id)

            if deleted:
                logger.info(f"Deleted project: {project_name} from memory")
                return ToolResult(
                    success=True,
                    output={
                        "deleted": True,
                        "project_name": project_name,
                        "project_path": project_path,
                    },
                    metadata={
                        "message": f"Project '{project_name}' and all associated data deleted from memory"
                    },
                )
            else:
                return ToolResult(
                    success=False,
                    error="Failed to delete project",
                    output={"deleted": False},
                )

        except Exception as e:
            logger.error(f"Error deleting project: {e}")
            return ToolResult(
                success=False,
                error=f"Failed to delete project: {str(e)}",
                output={"deleted": False},
            )
