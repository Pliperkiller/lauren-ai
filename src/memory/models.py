"""SQLAlchemy models for persistent memory."""

from datetime import datetime
from typing import Optional

from sqlalchemy import JSON, DateTime, ForeignKey, Integer, String, Text, func
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, relationship


class Base(DeclarativeBase):
    """Base class for all models."""

    pass


class Project(Base):
    """Project information."""

    __tablename__ = "projects"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    name: Mapped[str] = mapped_column(String(255), unique=True, nullable=False)
    path: Mapped[str] = mapped_column(String(512), unique=True, nullable=False)
    language: Mapped[Optional[str]] = mapped_column(String(50))
    framework: Mapped[Optional[str]] = mapped_column(String(100))
    description: Mapped[Optional[str]] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(
        DateTime, server_default=func.now()
    )
    last_indexed: Mapped[Optional[datetime]] = mapped_column(DateTime)
    last_accessed: Mapped[Optional[datetime]] = mapped_column(DateTime)
    settings: Mapped[Optional[dict]] = mapped_column(JSON)

    # Relationships
    conversations: Mapped[list["Conversation"]] = relationship(
        "Conversation", back_populates="project", cascade="all, delete-orphan"
    )
    decisions: Mapped[list["Decision"]] = relationship(
        "Decision", back_populates="project", cascade="all, delete-orphan"
    )
    code_symbols: Mapped[list["CodeSymbol"]] = relationship(
        "CodeSymbol", back_populates="project", cascade="all, delete-orphan"
    )
    file_accesses: Mapped[list["FileAccess"]] = relationship(
        "FileAccess", back_populates="project", cascade="all, delete-orphan"
    )
    trading_strategies: Mapped[list["TradingStrategy"]] = relationship(
        "TradingStrategy", back_populates="project", cascade="all, delete-orphan"
    )
    backtests: Mapped[list["Backtest"]] = relationship(
        "Backtest", back_populates="project", cascade="all, delete-orphan"
    )
    optimizations: Mapped[list["Optimization"]] = relationship(
        "Optimization", back_populates="project", cascade="all, delete-orphan"
    )
    user_profile: Mapped[Optional["UserProfile"]] = relationship(
        "UserProfile",
        back_populates="project",
        uselist=False,
        cascade="all, delete-orphan",
    )

    def __repr__(self) -> str:
        return f"<Project(name='{self.name}', language='{self.language}')>"


class Conversation(Base):
    """Conversation history."""

    __tablename__ = "conversations"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    project_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("projects.id"), nullable=False
    )
    timestamp: Mapped[datetime] = mapped_column(DateTime, server_default=func.now())
    user_message: Mapped[str] = mapped_column(Text, nullable=False)
    agent_response: Mapped[str] = mapped_column(Text, nullable=False)
    tools_used: Mapped[Optional[list]] = mapped_column(JSON)
    model_used: Mapped[Optional[str]] = mapped_column(String(50))
    token_count: Mapped[Optional[int]] = mapped_column(Integer)
    success: Mapped[bool] = mapped_column(default=True)

    # Relationships
    project: Mapped["Project"] = relationship("Project", back_populates="conversations")

    def __repr__(self) -> str:
        return f"<Conversation(id={self.id}, timestamp='{self.timestamp}')>"


class Decision(Base):
    """Important decisions made during development."""

    __tablename__ = "decisions"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    project_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("projects.id"), nullable=False
    )
    timestamp: Mapped[datetime] = mapped_column(DateTime, server_default=func.now())
    category: Mapped[Optional[str]] = mapped_column(String(50))
    decision: Mapped[str] = mapped_column(Text, nullable=False)
    rationale: Mapped[str] = mapped_column(Text, nullable=False)
    context: Mapped[Optional[str]] = mapped_column(Text)
    impact: Mapped[Optional[str]] = mapped_column(String(20))  # low, medium, high

    # Relationships
    project: Mapped["Project"] = relationship("Project", back_populates="decisions")

    def __repr__(self) -> str:
        return f"<Decision(id={self.id}, category='{self.category}')>"


class CodeSymbol(Base):
    """Code symbols (functions, classes, variables) indexed from projects."""

    __tablename__ = "code_symbols"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    project_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("projects.id"), nullable=False
    )
    file_path: Mapped[str] = mapped_column(String(512), nullable=False)
    symbol_type: Mapped[str] = mapped_column(
        String(50), nullable=False
    )  # function, class, variable, import
    name: Mapped[str] = mapped_column(String(255), nullable=False)
    full_name: Mapped[Optional[str]] = mapped_column(
        String(512)
    )  # e.g., ClassName.method_name
    signature: Mapped[Optional[str]] = mapped_column(Text)
    docstring: Mapped[Optional[str]] = mapped_column(Text)
    line_start: Mapped[int] = mapped_column(Integer, nullable=False)
    line_end: Mapped[Optional[int]] = mapped_column(Integer)
    parent_symbol: Mapped[Optional[str]] = mapped_column(String(255))
    created_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now())

    # Relationships
    project: Mapped["Project"] = relationship("Project", back_populates="code_symbols")

    def __repr__(self) -> str:
        return f"<CodeSymbol(name='{self.name}', type='{self.symbol_type}')>"


class FileAccess(Base):
    """Track files accessed by the agent."""

    __tablename__ = "file_accesses"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    project_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("projects.id"), nullable=False
    )
    file_path: Mapped[str] = mapped_column(String(512), nullable=False)
    access_type: Mapped[str] = mapped_column(
        String(20), nullable=False
    )  # read, write, edit
    timestamp: Mapped[datetime] = mapped_column(DateTime, server_default=func.now())
    operation: Mapped[Optional[str]] = mapped_column(
        String(255)
    )  # Brief description of what was done

    # Relationships
    project: Mapped["Project"] = relationship("Project", back_populates="file_accesses")

    def __repr__(self) -> str:
        return f"<FileAccess(file='{self.file_path}', type='{self.access_type}')>"


class IndexedChunk(Base):
    """Indexed code chunks for vector search."""

    __tablename__ = "indexed_chunks"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    project_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("projects.id"), nullable=False
    )
    file_path: Mapped[str] = mapped_column(String(512), nullable=False)
    chunk_index: Mapped[int] = mapped_column(Integer, nullable=False)
    content: Mapped[str] = mapped_column(Text, nullable=False)
    content_hash: Mapped[str] = mapped_column(String(64), nullable=False)
    line_start: Mapped[int] = mapped_column(Integer, nullable=False)
    line_end: Mapped[int] = mapped_column(Integer, nullable=False)
    chunk_type: Mapped[str] = mapped_column(
        String(50)
    )  # function, class, module, comment
    vector_id: Mapped[str] = mapped_column(
        String(128), nullable=False, unique=True
    )  # ID in ChromaDB
    created_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(
        DateTime, server_default=func.now(), onupdate=func.now()
    )

    def __repr__(self) -> str:
        return f"<IndexedChunk(file='{self.file_path}', chunk={self.chunk_index})>"


class TradingStrategy(Base):
    """Trading strategies generated or used by the agent."""

    __tablename__ = "trading_strategies"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    project_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("projects.id"), nullable=False
    )
    name: Mapped[str] = mapped_column(String(255), nullable=False)
    class_name: Mapped[str] = mapped_column(String(255), nullable=False)
    description: Mapped[str] = mapped_column(Text, nullable=False)
    code: Mapped[str] = mapped_column(Text, nullable=False)
    file_path: Mapped[str] = mapped_column(String(512), nullable=False)
    indicators_used: Mapped[Optional[list]] = mapped_column(JSON)
    risk_management: Mapped[Optional[dict]] = mapped_column(JSON)
    created_by: Mapped[str] = mapped_column(
        String(20), nullable=False
    )  # "llm" or "user"
    created_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now())
    last_backtested: Mapped[Optional[datetime]] = mapped_column(DateTime)
    validation_status: Mapped[str] = mapped_column(
        String(20), nullable=False
    )  # "passed", "failed", "pending"
    validation_errors: Mapped[Optional[list]] = mapped_column(JSON)
    validation_warnings: Mapped[Optional[list]] = mapped_column(JSON)

    # Relationships
    project: Mapped["Project"] = relationship("Project", back_populates="trading_strategies")
    backtests: Mapped[list["Backtest"]] = relationship(
        "Backtest", back_populates="strategy", cascade="all, delete-orphan"
    )
    optimizations: Mapped[list["Optimization"]] = relationship(
        "Optimization", back_populates="strategy", cascade="all, delete-orphan"
    )

    def __repr__(self) -> str:
        return f"<TradingStrategy(name='{self.name}', class='{self.class_name}')>"


class Backtest(Base):
    """Backtest results for trading strategies."""

    __tablename__ = "backtests"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    project_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("projects.id"), nullable=False
    )
    strategy_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("trading_strategies.id"), nullable=False
    )
    symbol: Mapped[str] = mapped_column(String(50), nullable=False)
    exchange: Mapped[str] = mapped_column(String(50), nullable=False)
    timeframe: Mapped[str] = mapped_column(String(10), nullable=False)
    start_date: Mapped[datetime] = mapped_column(DateTime, nullable=False)
    end_date: Mapped[datetime] = mapped_column(DateTime, nullable=False)
    initial_capital: Mapped[float] = mapped_column(nullable=False)
    final_capital: Mapped[float] = mapped_column(nullable=False)
    total_return_pct: Mapped[float] = mapped_column(nullable=False)
    sharpe_ratio: Mapped[Optional[float]] = mapped_column()
    sortino_ratio: Mapped[Optional[float]] = mapped_column()
    calmar_ratio: Mapped[Optional[float]] = mapped_column()
    max_drawdown_pct: Mapped[float] = mapped_column(nullable=False)
    win_rate: Mapped[float] = mapped_column(nullable=False)
    profit_factor: Mapped[Optional[float]] = mapped_column()
    total_trades: Mapped[int] = mapped_column(nullable=False)
    winning_trades: Mapped[int] = mapped_column(nullable=False)
    losing_trades: Mapped[int] = mapped_column(nullable=False)
    avg_win: Mapped[Optional[float]] = mapped_column()
    avg_loss: Mapped[Optional[float]] = mapped_column()
    detailed_metrics: Mapped[dict] = mapped_column(JSON, nullable=False)
    trades: Mapped[list] = mapped_column(JSON, nullable=False)
    equity_curve: Mapped[list] = mapped_column(JSON, nullable=False)
    execution_mode: Mapped[str] = mapped_column(
        String(20), nullable=False
    )  # "library" or "api"
    config: Mapped[dict] = mapped_column(JSON, nullable=False)
    strategy_params: Mapped[Optional[dict]] = mapped_column(JSON)
    created_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now())

    # Relationships
    project: Mapped["Project"] = relationship("Project", back_populates="backtests")
    strategy: Mapped["TradingStrategy"] = relationship(
        "TradingStrategy", back_populates="backtests"
    )

    def __repr__(self) -> str:
        return f"<Backtest(strategy_id={self.strategy_id}, symbol='{self.symbol}', return={self.total_return_pct:.2f}%)>"


class Optimization(Base):
    """Optimization runs for trading strategies."""

    __tablename__ = "optimizations"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    project_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("projects.id"), nullable=False
    )
    strategy_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("trading_strategies.id"), nullable=False
    )
    optimization_method: Mapped[str] = mapped_column(
        String(50), nullable=False
    )  # "grid_search", "random_search", "bayesian", "genetic"
    objective_metric: Mapped[str] = mapped_column(
        String(50), nullable=False
    )  # "sharpe_ratio", "total_return_pct", etc.
    parameter_space: Mapped[dict] = mapped_column(JSON, nullable=False)
    best_parameters: Mapped[dict] = mapped_column(JSON, nullable=False)
    best_score: Mapped[float] = mapped_column(nullable=False)
    total_evaluations: Mapped[int] = mapped_column(nullable=False)
    convergence_curve: Mapped[list] = mapped_column(JSON)
    top_10_results: Mapped[list] = mapped_column(JSON)
    execution_mode: Mapped[str] = mapped_column(
        String(20), nullable=False
    )  # "library" or "api"
    execution_time_seconds: Mapped[Optional[float]] = mapped_column()
    symbol: Mapped[str] = mapped_column(String(50), nullable=False)
    exchange: Mapped[str] = mapped_column(String(50), nullable=False)
    timeframe: Mapped[str] = mapped_column(String(10), nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now())

    # Relationships
    project: Mapped["Project"] = relationship("Project", back_populates="optimizations")
    strategy: Mapped["TradingStrategy"] = relationship(
        "TradingStrategy", back_populates="optimizations"
    )

    def __repr__(self) -> str:
        return f"<Optimization(strategy_id={self.strategy_id}, method='{self.optimization_method}', best_score={self.best_score:.4f})>"
