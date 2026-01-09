"""Database management for persistent memory."""

from datetime import datetime
from pathlib import Path
from typing import Optional

from loguru import logger
from sqlalchemy import create_engine, select
from sqlalchemy.orm import Session, sessionmaker

from .models import (
    Backtest,
    Base,
    CodeSymbol,
    Conversation,
    Decision,
    FileAccess,
    IndexedChunk,
    Optimization,
    Project,
    TradingStrategy,
)
from .user_profile_model import UserProfile


class Database:
    """Database manager for LAUREN AI."""

    def __init__(self, db_path: str | None = None):
        """
        Initialize database.

        Args:
            db_path: Path to SQLite database file
        """
        if db_path is None:
            db_path = str(Path.home() / ".ai-agent" / "memory.db")

        # Ensure directory exists
        Path(db_path).parent.mkdir(parents=True, exist_ok=True)

        self.db_path = db_path
        self.engine = create_engine(f"sqlite:///{db_path}", echo=False)
        self.SessionLocal = sessionmaker(bind=self.engine, expire_on_commit=False)

        # Create tables if they don't exist
        Base.metadata.create_all(self.engine)

        logger.info(f"Initialized database at: {db_path}")

    def get_session(self) -> Session:
        """Get a new database session."""
        return self.SessionLocal()

    # Project operations
    def create_project(
        self,
        name: str,
        path: str,
        language: str | None = None,
        framework: str | None = None,
        description: str | None = None,
    ) -> Project:
        """
        Create a new project.

        Args:
            name: Project name
            path: Project path
            language: Primary language
            framework: Framework used
            description: Project description

        Returns:
            Created Project instance
        """
        with self.get_session() as session:
            project = Project(
                name=name,
                path=path,
                language=language,
                framework=framework,
                description=description,
            )
            session.add(project)
            session.commit()
            session.refresh(project)
            logger.info(f"Created project: {name}")
            return project

    def get_project_by_path(self, path: str) -> Optional[Project]:
        """Get project by path."""
        with self.get_session() as session:
            stmt = select(Project).where(Project.path == path)
            return session.execute(stmt).scalar_one_or_none()

    def get_project_by_name(self, name: str) -> Optional[Project]:
        """Get project by name."""
        with self.get_session() as session:
            stmt = select(Project).where(Project.name == name)
            return session.execute(stmt).scalar_one_or_none()

    def get_or_create_project(
        self,
        name: str,
        path: str,
        language: str | None = None,
        framework: str | None = None,
    ) -> Project:
        """Get existing project or create new one."""
        project = self.get_project_by_path(path)
        if project:
            # Update last accessed
            with self.get_session() as session:
                # Merge the object into the new session
                project = session.merge(project)
                project.last_accessed = datetime.now()
                session.commit()
            return project

        return self.create_project(name, path, language, framework)

    def update_project_indexed(self, project_id: int) -> None:
        """Update project's last_indexed timestamp."""
        with self.get_session() as session:
            stmt = select(Project).where(Project.id == project_id)
            project = session.execute(stmt).scalar_one_or_none()
            if project:
                project.last_indexed = datetime.now()
                session.commit()

    def delete_project(self, project_id: int) -> bool:
        """
        Delete a project and all associated data.

        Args:
            project_id: ID of the project to delete

        Returns:
            True if project was deleted, False if not found
        """
        with self.get_session() as session:
            # Get the project first
            stmt = select(Project).where(Project.id == project_id)
            project = session.execute(stmt).scalar_one_or_none()

            if not project:
                logger.warning(f"Project with id {project_id} not found")
                return False

            project_name = project.name

            # Delete all associated data (cascade should handle this, but being explicit)
            # Delete decisions
            session.execute(select(Decision).where(Decision.project_id == project_id)).scalars().all()
            session.query(Decision).filter(Decision.project_id == project_id).delete()

            # Delete conversations
            session.query(Conversation).filter(Conversation.project_id == project_id).delete()

            # Delete file accesses
            session.query(FileAccess).filter(FileAccess.project_id == project_id).delete()

            # Delete code symbols
            session.query(CodeSymbol).filter(CodeSymbol.project_id == project_id).delete()

            # Delete indexed chunks
            session.query(IndexedChunk).filter(IndexedChunk.project_id == project_id).delete()

            # Delete trading strategies
            session.query(TradingStrategy).filter(TradingStrategy.project_id == project_id).delete()

            # Delete backtests
            session.query(Backtest).filter(Backtest.project_id == project_id).delete()

            # Delete optimizations
            session.query(Optimization).filter(Optimization.project_id == project_id).delete()

            # Finally, delete the project itself
            session.delete(project)
            session.commit()

            logger.info(f"Deleted project: {project_name} (id: {project_id})")
            return True

    def list_projects(self, limit: int = 50) -> list[Project]:
        """List all projects."""
        with self.get_session() as session:
            stmt = (
                select(Project)
                .order_by(Project.last_accessed.desc())
                .limit(limit)
            )
            return list(session.execute(stmt).scalars().all())

    # Conversation operations
    def save_conversation(
        self,
        project_id: int,
        user_message: str,
        agent_response: str,
        tools_used: list | None = None,
        model_used: str | None = None,
        success: bool = True,
    ) -> Conversation:
        """Save a conversation."""
        with self.get_session() as session:
            conv = Conversation(
                project_id=project_id,
                user_message=user_message,
                agent_response=agent_response,
                tools_used=tools_used,
                model_used=model_used,
                success=success,
            )
            session.add(conv)
            session.commit()
            session.refresh(conv)
            return conv

    def get_recent_conversations(
        self, project_id: int, limit: int = 10
    ) -> list[Conversation]:
        """Get recent conversations for a project."""
        with self.get_session() as session:
            stmt = (
                select(Conversation)
                .where(Conversation.project_id == project_id)
                .order_by(Conversation.timestamp.desc())
                .limit(limit)
            )
            return list(session.execute(stmt).scalars().all())

    # Decision operations
    def save_decision(
        self,
        project_id: int,
        decision: str,
        rationale: str,
        category: str | None = None,
        context: str | None = None,
        impact: str | None = None,
    ) -> Decision:
        """Save an important decision."""
        with self.get_session() as session:
            dec = Decision(
                project_id=project_id,
                decision=decision,
                rationale=rationale,
                category=category,
                context=context,
                impact=impact,
            )
            session.add(dec)
            session.commit()
            session.refresh(dec)
            logger.info(f"Saved decision: {decision}")
            return dec

    def get_recent_decisions(
        self, project_id: int, limit: int = 10
    ) -> list[Decision]:
        """Get recent decisions for a project."""
        with self.get_session() as session:
            stmt = (
                select(Decision)
                .where(Decision.project_id == project_id)
                .order_by(Decision.timestamp.desc())
                .limit(limit)
            )
            return list(session.execute(stmt).scalars().all())

    def delete_decisions(
        self,
        project_id: int,
        category: str | None = None,
        decision_query: str | None = None,
        delete_all: bool = False,
    ) -> int:
        """
        Delete decisions from a project.

        Args:
            project_id: Project ID
            category: Delete only decisions with this category (optional)
            decision_query: Delete decisions matching this text (optional)
            delete_all: If True, delete ALL decisions for the project (use with caution)

        Returns:
            Number of decisions deleted
        """
        with self.get_session() as session:
            stmt = select(Decision).where(Decision.project_id == project_id)

            # Apply filters
            if category:
                stmt = stmt.where(Decision.category == category)

            if decision_query:
                # Search in decision text or rationale
                search_pattern = f"%{decision_query}%"
                stmt = stmt.where(
                    (Decision.decision.like(search_pattern))
                    | (Decision.rationale.like(search_pattern))
                )

            # Safety check: require explicit delete_all flag to delete everything
            if not delete_all and not category and not decision_query:
                logger.warning(
                    "Attempted to delete all decisions without delete_all=True flag"
                )
                return 0

            decisions_to_delete = list(session.execute(stmt).scalars().all())
            count = len(decisions_to_delete)

            for decision in decisions_to_delete:
                session.delete(decision)

            session.commit()
            logger.info(f"Deleted {count} decisions from project {project_id}")
            return count

    # Code symbol operations
    def save_code_symbol(
        self,
        project_id: int,
        file_path: str,
        symbol_type: str,
        name: str,
        line_start: int,
        line_end: int | None = None,
        signature: str | None = None,
        docstring: str | None = None,
        full_name: str | None = None,
        parent_symbol: str | None = None,
    ) -> CodeSymbol:
        """Save a code symbol."""
        with self.get_session() as session:
            symbol = CodeSymbol(
                project_id=project_id,
                file_path=file_path,
                symbol_type=symbol_type,
                name=name,
                line_start=line_start,
                line_end=line_end,
                signature=signature,
                docstring=docstring,
                full_name=full_name,
                parent_symbol=parent_symbol,
            )
            session.add(symbol)
            session.commit()
            session.refresh(symbol)
            return symbol

    def get_symbols_by_file(
        self, project_id: int, file_path: str
    ) -> list[CodeSymbol]:
        """Get all symbols in a file."""
        with self.get_session() as session:
            stmt = (
                select(CodeSymbol)
                .where(
                    CodeSymbol.project_id == project_id,
                    CodeSymbol.file_path == file_path,
                )
                .order_by(CodeSymbol.line_start)
            )
            return list(session.execute(stmt).scalars().all())

    def search_symbols(
        self, project_id: int, query: str, symbol_type: str | None = None
    ) -> list[CodeSymbol]:
        """Search for symbols by name."""
        with self.get_session() as session:
            stmt = select(CodeSymbol).where(
                CodeSymbol.project_id == project_id,
                CodeSymbol.name.like(f"%{query}%"),
            )

            if symbol_type:
                stmt = stmt.where(CodeSymbol.symbol_type == symbol_type)

            return list(session.execute(stmt).scalars().all())

    def delete_symbols_by_file(self, project_id: int, file_path: str) -> None:
        """Delete all symbols from a file (for re-indexing)."""
        with self.get_session() as session:
            stmt = select(CodeSymbol).where(
                CodeSymbol.project_id == project_id,
                CodeSymbol.file_path == file_path,
            )
            symbols = session.execute(stmt).scalars().all()
            for symbol in symbols:
                session.delete(symbol)
            session.commit()

    # File access operations
    def track_file_access(
        self,
        project_id: int,
        file_path: str,
        access_type: str,
        operation: str | None = None,
    ) -> FileAccess:
        """Track file access."""
        with self.get_session() as session:
            access = FileAccess(
                project_id=project_id,
                file_path=file_path,
                access_type=access_type,
                operation=operation,
            )
            session.add(access)
            session.commit()
            session.refresh(access)
            return access

    def get_recent_file_accesses(
        self, project_id: int, limit: int = 20
    ) -> list[FileAccess]:
        """Get recently accessed files."""
        with self.get_session() as session:
            stmt = (
                select(FileAccess)
                .where(FileAccess.project_id == project_id)
                .order_by(FileAccess.timestamp.desc())
                .limit(limit)
            )
            return list(session.execute(stmt).scalars().all())

    # Indexed chunk operations
    def save_indexed_chunk(
        self,
        project_id: int,
        file_path: str,
        chunk_index: int,
        content: str,
        content_hash: str,
        line_start: int,
        line_end: int,
        chunk_type: str,
        vector_id: str,
    ) -> IndexedChunk:
        """Save an indexed chunk."""
        with self.get_session() as session:
            chunk = IndexedChunk(
                project_id=project_id,
                file_path=file_path,
                chunk_index=chunk_index,
                content=content,
                content_hash=content_hash,
                line_start=line_start,
                line_end=line_end,
                chunk_type=chunk_type,
                vector_id=vector_id,
            )
            session.add(chunk)
            session.commit()
            session.refresh(chunk)
            return chunk

    def get_chunks_by_file(
        self, project_id: int, file_path: str
    ) -> list[IndexedChunk]:
        """Get all indexed chunks for a file."""
        with self.get_session() as session:
            stmt = (
                select(IndexedChunk)
                .where(
                    IndexedChunk.project_id == project_id,
                    IndexedChunk.file_path == file_path,
                )
                .order_by(IndexedChunk.chunk_index)
            )
            return list(session.execute(stmt).scalars().all())

    def delete_chunks_by_file(self, project_id: int, file_path: str) -> None:
        """Delete all chunks from a file (for re-indexing)."""
        with self.get_session() as session:
            stmt = select(IndexedChunk).where(
                IndexedChunk.project_id == project_id,
                IndexedChunk.file_path == file_path,
            )
            chunks = session.execute(stmt).scalars().all()
            for chunk in chunks:
                session.delete(chunk)
            session.commit()

    # Trading Strategy operations
    def save_trading_strategy(
        self,
        project_id: int,
        name: str,
        class_name: str,
        description: str,
        code: str,
        file_path: str,
        created_by: str,
        validation_status: str,
        indicators_used: list | None = None,
        risk_management: dict | None = None,
        validation_errors: list | None = None,
        validation_warnings: list | None = None,
    ) -> TradingStrategy:
        """
        Save a trading strategy.

        Args:
            project_id: Project ID
            name: Strategy name
            class_name: Python class name
            description: Strategy description
            code: Generated Python code
            file_path: Path where strategy was saved
            created_by: "llm" or "user"
            validation_status: "passed", "failed", "pending"
            indicators_used: List of indicators
            risk_management: Risk management params
            validation_errors: Validation errors
            validation_warnings: Validation warnings

        Returns:
            Created TradingStrategy instance
        """
        with self.get_session() as session:
            strategy = TradingStrategy(
                project_id=project_id,
                name=name,
                class_name=class_name,
                description=description,
                code=code,
                file_path=file_path,
                created_by=created_by,
                validation_status=validation_status,
                indicators_used=indicators_used,
                risk_management=risk_management,
                validation_errors=validation_errors,
                validation_warnings=validation_warnings,
            )
            session.add(strategy)
            session.commit()
            session.refresh(strategy)
            logger.info(f"Saved trading strategy: {name}")
            return strategy

    def get_strategy_by_name(
        self, project_id: int, name: str
    ) -> Optional[TradingStrategy]:
        """Get strategy by name."""
        with self.get_session() as session:
            stmt = select(TradingStrategy).where(
                TradingStrategy.project_id == project_id,
                TradingStrategy.name == name,
            )
            return session.execute(stmt).scalar_one_or_none()

    def get_strategy_by_id(self, strategy_id: int) -> Optional[TradingStrategy]:
        """Get strategy by ID."""
        with self.get_session() as session:
            stmt = select(TradingStrategy).where(TradingStrategy.id == strategy_id)
            return session.execute(stmt).scalar_one_or_none()

    def list_strategies(
        self, project_id: int, limit: int = 20
    ) -> list[TradingStrategy]:
        """List all strategies for a project."""
        with self.get_session() as session:
            stmt = (
                select(TradingStrategy)
                .where(TradingStrategy.project_id == project_id)
                .order_by(TradingStrategy.created_at.desc())
                .limit(limit)
            )
            return list(session.execute(stmt).scalars().all())

    def update_strategy_backtested(
        self, strategy_id: int, timestamp: datetime | None = None
    ) -> None:
        """Update strategy's last_backtested timestamp."""
        if timestamp is None:
            timestamp = datetime.now()

        with self.get_session() as session:
            stmt = select(TradingStrategy).where(TradingStrategy.id == strategy_id)
            strategy = session.execute(stmt).scalar_one_or_none()
            if strategy:
                strategy.last_backtested = timestamp
                session.commit()

    # Backtest operations
    def save_backtest(
        self,
        project_id: int,
        strategy_id: int,
        symbol: str,
        exchange: str,
        timeframe: str,
        start_date: datetime,
        end_date: datetime,
        initial_capital: float,
        final_capital: float,
        total_return_pct: float,
        max_drawdown_pct: float,
        win_rate: float,
        total_trades: int,
        winning_trades: int,
        losing_trades: int,
        detailed_metrics: dict,
        trades: list,
        equity_curve: list,
        execution_mode: str,
        config: dict,
        sharpe_ratio: float | None = None,
        sortino_ratio: float | None = None,
        calmar_ratio: float | None = None,
        profit_factor: float | None = None,
        avg_win: float | None = None,
        avg_loss: float | None = None,
        strategy_params: dict | None = None,
    ) -> Backtest:
        """
        Save backtest results.

        Args:
            project_id: Project ID
            strategy_id: Strategy ID
            symbol: Trading symbol
            exchange: Exchange name
            timeframe: Timeframe
            start_date: Backtest start date
            end_date: Backtest end date
            initial_capital: Starting capital
            final_capital: Ending capital
            total_return_pct: Total return percentage
            max_drawdown_pct: Maximum drawdown percentage
            win_rate: Win rate percentage
            total_trades: Total number of trades
            winning_trades: Number of winning trades
            losing_trades: Number of losing trades
            detailed_metrics: Full metrics dict
            trades: List of all trades
            equity_curve: Equity curve data
            execution_mode: "library" or "api"
            config: Backtest configuration
            sharpe_ratio: Sharpe ratio (optional)
            sortino_ratio: Sortino ratio (optional)
            calmar_ratio: Calmar ratio (optional)
            profit_factor: Profit factor (optional)
            avg_win: Average winning trade (optional)
            avg_loss: Average losing trade (optional)
            strategy_params: Strategy parameters (optional)

        Returns:
            Created Backtest instance
        """
        with self.get_session() as session:
            backtest = Backtest(
                project_id=project_id,
                strategy_id=strategy_id,
                symbol=symbol,
                exchange=exchange,
                timeframe=timeframe,
                start_date=start_date,
                end_date=end_date,
                initial_capital=initial_capital,
                final_capital=final_capital,
                total_return_pct=total_return_pct,
                sharpe_ratio=sharpe_ratio,
                sortino_ratio=sortino_ratio,
                calmar_ratio=calmar_ratio,
                max_drawdown_pct=max_drawdown_pct,
                win_rate=win_rate,
                profit_factor=profit_factor,
                total_trades=total_trades,
                winning_trades=winning_trades,
                losing_trades=losing_trades,
                avg_win=avg_win,
                avg_loss=avg_loss,
                detailed_metrics=detailed_metrics,
                trades=trades,
                equity_curve=equity_curve,
                execution_mode=execution_mode,
                config=config,
                strategy_params=strategy_params,
            )
            session.add(backtest)
            session.commit()
            session.refresh(backtest)

            # Update strategy's last_backtested
            self.update_strategy_backtested(strategy_id)

            logger.info(
                f"Saved backtest: strategy_id={strategy_id}, "
                f"return={total_return_pct:.2f}%, trades={total_trades}"
            )
            return backtest

    def get_backtests_for_strategy(
        self, strategy_id: int, limit: int = 10
    ) -> list[Backtest]:
        """Get recent backtests for a strategy."""
        with self.get_session() as session:
            stmt = (
                select(Backtest)
                .where(Backtest.strategy_id == strategy_id)
                .order_by(Backtest.created_at.desc())
                .limit(limit)
            )
            return list(session.execute(stmt).scalars().all())

    def get_best_backtests(
        self, project_id: int, metric: str = "sharpe_ratio", limit: int = 10
    ) -> list[Backtest]:
        """
        Get best backtests ordered by a metric.

        Args:
            project_id: Project ID
            metric: Metric to sort by (sharpe_ratio, total_return_pct, etc.)
            limit: Maximum results

        Returns:
            List of Backtest instances
        """
        with self.get_session() as session:
            # Map metric name to column
            metric_column = getattr(Backtest, metric, Backtest.sharpe_ratio)

            stmt = (
                select(Backtest)
                .where(Backtest.project_id == project_id)
                .order_by(metric_column.desc())
                .limit(limit)
            )
            return list(session.execute(stmt).scalars().all())

    # Optimization operations
    def save_optimization(
        self,
        project_id: int,
        strategy_id: int,
        optimization_method: str,
        objective_metric: str,
        parameter_space: dict,
        best_parameters: dict,
        best_score: float,
        total_evaluations: int,
        symbol: str,
        exchange: str,
        timeframe: str,
        execution_mode: str,
        convergence_curve: list | None = None,
        top_10_results: list | None = None,
        execution_time_seconds: float | None = None,
    ) -> Optimization:
        """
        Save optimization results.

        Args:
            project_id: Project ID
            strategy_id: Strategy ID
            optimization_method: Method used (grid_search, bayesian, etc.)
            objective_metric: Metric optimized
            parameter_space: Parameter ranges
            best_parameters: Best parameter values found
            best_score: Best score achieved
            total_evaluations: Number of evaluations
            symbol: Trading symbol
            exchange: Exchange name
            timeframe: Timeframe
            execution_mode: "library" or "api"
            convergence_curve: Convergence curve data (optional)
            top_10_results: Top 10 parameter sets (optional)
            execution_time_seconds: Execution time (optional)

        Returns:
            Created Optimization instance
        """
        with self.get_session() as session:
            optimization = Optimization(
                project_id=project_id,
                strategy_id=strategy_id,
                optimization_method=optimization_method,
                objective_metric=objective_metric,
                parameter_space=parameter_space,
                best_parameters=best_parameters,
                best_score=best_score,
                total_evaluations=total_evaluations,
                convergence_curve=convergence_curve,
                top_10_results=top_10_results,
                execution_mode=execution_mode,
                execution_time_seconds=execution_time_seconds,
                symbol=symbol,
                exchange=exchange,
                timeframe=timeframe,
            )
            session.add(optimization)
            session.commit()
            session.refresh(optimization)
            logger.info(
                f"Saved optimization: strategy_id={strategy_id}, "
                f"method={optimization_method}, best_score={best_score:.4f}"
            )
            return optimization

    def get_optimizations_for_strategy(
        self, strategy_id: int, limit: int = 10
    ) -> list[Optimization]:
        """Get recent optimizations for a strategy."""
        with self.get_session() as session:
            stmt = (
                select(Optimization)
                .where(Optimization.strategy_id == strategy_id)
                .order_by(Optimization.created_at.desc())
                .limit(limit)
            )
            return list(session.execute(stmt).scalars().all())

    def get_strategy_history(
        self, strategy_id: int
    ) -> dict:
        """
        Get full history for a strategy (backtests + optimizations).

        Args:
            strategy_id: Strategy ID

        Returns:
            Dict with strategy, backtests, and optimizations
        """
        strategy = self.get_strategy_by_id(strategy_id)
        backtests = self.get_backtests_for_strategy(strategy_id, limit=50)
        optimizations = self.get_optimizations_for_strategy(strategy_id, limit=20)

        return {
            "strategy": strategy,
            "backtests": backtests,
            "optimizations": optimizations,
            "total_backtests": len(backtests),
            "total_optimizations": len(optimizations),
        }

    # Statistics
    def get_project_stats(self, project_id: int) -> dict:
        """Get statistics for a project."""
        with self.get_session() as session:
            stats = {
                "conversations": session.query(Conversation)
                .filter_by(project_id=project_id)
                .count(),
                "decisions": session.query(Decision)
                .filter_by(project_id=project_id)
                .count(),
                "code_symbols": session.query(CodeSymbol)
                .filter_by(project_id=project_id)
                .count(),
                "indexed_chunks": session.query(IndexedChunk)
                .filter_by(project_id=project_id)
                .count(),
                "file_accesses": session.query(FileAccess)
                .filter_by(project_id=project_id)
                .count(),
                "trading_strategies": session.query(TradingStrategy)
                .filter_by(project_id=project_id)
                .count(),
                "backtests": session.query(Backtest)
                .filter_by(project_id=project_id)
                .count(),
                "optimizations": session.query(Optimization)
                .filter_by(project_id=project_id)
                .count(),
            }
            return stats

    # ========================
    # USER PROFILE METHODS
    # ========================

    def get_or_create_user_profile(self, project_id: int) -> UserProfile:
        """Get existing profile or create new one."""
        with self.get_session() as session:
            stmt = select(UserProfile).where(UserProfile.project_id == project_id)
            profile = session.execute(stmt).scalar_one_or_none()

            if not profile:
                profile = UserProfile(project_id=project_id)
                session.add(profile)
                session.commit()
                session.refresh(profile)
                logger.info(f"Created user profile for project {project_id}")

            return profile

    def get_user_profile(self, project_id: int) -> Optional[UserProfile]:
        """Get user profile for project."""
        with self.get_session() as session:
            stmt = select(UserProfile).where(UserProfile.project_id == project_id)
            return session.execute(stmt).scalar_one_or_none()

    def update_user_profile_field(
        self, project_id: int, field: str, value: any
    ) -> bool:
        """Update single field in user profile."""
        with self.get_session() as session:
            stmt = select(UserProfile).where(UserProfile.project_id == project_id)
            profile = session.execute(stmt).scalar_one_or_none()

            if not profile:
                profile = UserProfile(project_id=project_id)
                session.add(profile)

            # Update field
            setattr(profile, field, value)
            profile.updated_at = datetime.now()
            session.commit()

            logger.info(f"Updated profile field '{field}' for project {project_id}")
            return True

    def add_generic_memory(self, project_id: int, memory: dict) -> bool:
        """Add entry to generic_data array."""
        with self.get_session() as session:
            stmt = select(UserProfile).where(UserProfile.project_id == project_id)
            profile = session.execute(stmt).scalar_one_or_none()

            if not profile:
                profile = UserProfile(project_id=project_id, generic_data=[])
                session.add(profile)

            # Agregar a array
            if profile.generic_data is None:
                profile.generic_data = []

            profile.generic_data.append(memory)
            profile.updated_at = datetime.now()
            session.commit()

            logger.info(f"Added generic memory to project {project_id}")
            return True

    def search_user_profile(self, project_id: int, query: str) -> list[dict]:
        """Search in structured profile fields."""
        with self.get_session() as session:
            stmt = select(UserProfile).where(UserProfile.project_id == project_id)
            profile = session.execute(stmt).scalar_one_or_none()

            if not profile:
                return []

            results = []
            query_lower = query.lower() if query else ""

            # Buscar en campos string
            searchable_fields = [
                "nombres",
                "apellidos",
                "nacionalidad",
                "profesion",
                "email",
                "telefono",
                "perfil_riesgo",
                "broker",
            ]

            for field in searchable_fields:
                value = getattr(profile, field)
                # If query is empty, return ALL fields with values
                # If query has value, search in field NAME or field VALUE
                if value:
                    if not query:
                        # No query - return all fields
                        results.append(
                            {"field": field, "value": value, "source": "user_profile"}
                        )
                    elif query_lower in field.lower() or query_lower in str(value).lower():
                        # Query matches field name OR value
                        results.append(
                            {"field": field, "value": value, "source": "user_profile"}
                        )

            # Buscar en arrays JSON
            array_fields = [
                "idiomas",
                "estrategias_preferidas",
                "instrumentos",
                "mercados_operados",
                "timeframes_favoritos",
                "indicadores_favoritos",
            ]

            for field in array_fields:
                value = getattr(profile, field)
                if value and isinstance(value, list):
                    # If query is empty, return field if it has values
                    if not query:
                        results.append(
                            {
                                "field": field,
                                "value": value,
                                "source": "user_profile",
                            }
                        )
                    else:
                        # If query has value, search in field NAME or within array items
                        if query_lower in field.lower():
                            # Query matches field name
                            results.append(
                                {
                                    "field": field,
                                    "value": value,
                                    "source": "user_profile",
                                }
                            )
                        else:
                            # Search within array items
                            for item in value:
                                if query_lower in str(item).lower():
                                    results.append(
                                        {
                                            "field": field,
                                            "value": value,
                                            "source": "user_profile",
                                        }
                                    )
                                    break  # Solo agregar una vez por campo

            return results

    def search_generic_memories(
        self, project_id: int, query: str, limit: int = 10
    ) -> list[dict]:
        """Search in generic_data array."""
        with self.get_session() as session:
            stmt = select(UserProfile).where(UserProfile.project_id == project_id)
            profile = session.execute(stmt).scalar_one_or_none()

            if not profile or not profile.generic_data:
                return []

            results = []
            query_lower = query.lower()

            for entry in profile.generic_data:
                if query_lower in entry.get("content", "").lower():
                    results.append(
                        {
                            "content": entry["content"],
                            "timestamp": entry.get("timestamp"),
                            "source": "generic",
                        }
                    )

                    if len(results) >= limit:
                        break

            return results

    def clear_user_profile(self, project_id: int) -> bool:
        """Clear all user profile data (structured fields and generic_data)."""
        with self.get_session() as session:
            stmt = select(UserProfile).where(UserProfile.project_id == project_id)
            profile = session.execute(stmt).scalar_one_or_none()

            if profile:
                session.delete(profile)
                session.commit()
                logger.info(f"Cleared user profile for project {project_id}")
                return True

            return False
