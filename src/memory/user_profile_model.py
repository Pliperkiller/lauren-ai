"""UserProfile model for structured user information."""

from datetime import datetime, date
from typing import Optional

from sqlalchemy import (
    JSON,
    DateTime,
    Date,
    Numeric,
    Integer,
    String,
    ForeignKey,
    func,
    CheckConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from .models import Base


class UserProfile(Base):
    """User profile with structured personal and trading data."""

    __tablename__ = "user_profile"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    project_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("projects.id"), unique=True, nullable=False
    )

    # DATOS PERSONALES
    nombres: Mapped[Optional[str]] = mapped_column(String(100))
    apellidos: Mapped[Optional[str]] = mapped_column(String(100))
    fecha_nacimiento: Mapped[Optional[date]] = mapped_column(Date)
    nacionalidad: Mapped[Optional[str]] = mapped_column(String(50))
    direccion: Mapped[Optional[str]] = mapped_column(String(255))
    codigo_postal: Mapped[Optional[str]] = mapped_column(String(20))
    profesion: Mapped[Optional[str]] = mapped_column(String(100))
    telefono: Mapped[Optional[str]] = mapped_column(String(30))
    email: Mapped[Optional[str]] = mapped_column(String(100))
    idiomas: Mapped[Optional[list]] = mapped_column(JSON)  # ["español", "inglés"]

    # DATOS DE TRADING/FINANZAS
    perfil_riesgo: Mapped[Optional[str]] = mapped_column(
        String(20)
    )  # conservador/moderado/agresivo
    estrategias_preferidas: Mapped[Optional[list]] = mapped_column(
        JSON
    )  # ["momentum", "mean reversion"]
    instrumentos: Mapped[Optional[list]] = mapped_column(JSON)  # ["acciones", "forex"]
    capital_disponible: Mapped[Optional[float]] = mapped_column(Numeric(15, 2))
    broker: Mapped[Optional[str]] = mapped_column(String(100))
    mercados_operados: Mapped[Optional[list]] = mapped_column(
        JSON
    )  # ["US", "Colombia"]
    timeframes_favoritos: Mapped[Optional[list]] = mapped_column(
        JSON
    )  # ["1h", "4h", "1d"]
    indicadores_favoritos: Mapped[Optional[list]] = mapped_column(
        JSON
    )  # ["RSI", "MACD"]

    # GENERIC DATA (flexible storage)
    generic_data: Mapped[Optional[list]] = mapped_column(
        JSON
    )  # [{content: str, timestamp: str}, ...]

    # METADATA
    created_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(
        DateTime, server_default=func.now(), onupdate=func.now()
    )

    # Relationship
    project: Mapped["Project"] = relationship(
        "Project", back_populates="user_profile"
    )

    __table_args__ = (
        CheckConstraint(
            "perfil_riesgo IN ('conservador', 'moderado', 'agresivo')",
            name="check_perfil_riesgo",
        ),
    )

    def __repr__(self) -> str:
        return f"<UserProfile(project_id={self.project_id}, nombres='{self.nombres}')>"
