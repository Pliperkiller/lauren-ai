"""Profile management tools."""

from datetime import datetime, date
from typing import Any
from loguru import logger

from .base import BaseTool, ToolParameter, ToolResult
from ..memory.validators import ProfileValidator


class UpdateProfileTool(BaseTool):
    """Tool for updating structured user profile fields."""

    name = "update_profile"
    description = "Update user profile with structured information (name, age, trading preferences, etc.)"
    permissions = []
    requires_confirmation = False
    parameters = [
        ToolParameter(
            name="field",
            type="string",
            description="Profile field to update (e.g., 'nombres', 'edad', 'profesion', 'perfil_riesgo')",
        ),
        ToolParameter(
            name="value",
            type="string",
            description="Value to set (will be validated/converted based on field type)",
        ),
    ]

    # Mapeo de keywords a campos de BD
    FIELD_MAPPING = {
        # Datos personales
        "nombre": "nombres",
        "nombres": "nombres",
        "apellido": "apellidos",
        "apellidos": "apellidos",
        "edad": "fecha_nacimiento",  # Se convierte edad → fecha_nacimiento
        "fecha_nacimiento": "fecha_nacimiento",
        "nacimiento": "fecha_nacimiento",
        "nacionalidad": "nacionalidad",
        "país": "nacionalidad",
        "pais": "nacionalidad",
        "direccion": "direccion",
        "codigo_postal": "codigo_postal",
        "profesion": "profesion",
        "trabajo": "profesion",
        "telefono": "telefono",
        "teléfono": "telefono",
        "email": "email",
        "correo": "email",
        "idiomas": "idiomas",
        "idioma": "idiomas",
        # Datos trading
        "perfil_riesgo": "perfil_riesgo",
        "riesgo": "perfil_riesgo",
        "estrategias": "estrategias_preferidas",
        "estrategia": "estrategias_preferidas",
        "instrumentos": "instrumentos",
        "instrumento": "instrumentos",
        "capital": "capital_disponible",
        "broker": "broker",
        "mercados": "mercados_operados",
        "mercado": "mercados_operados",
        "timeframes": "timeframes_favoritos",
        "timeframe": "timeframes_favoritos",
        "indicadores": "indicadores_favoritos",
        "indicador": "indicadores_favoritos",
    }

    def __init__(self, context_manager=None):
        super().__init__()
        self.context_manager = context_manager

    def validate_params(self, **kwargs) -> tuple[bool, str | None]:
        """Validate parameters."""
        if "field" not in kwargs or "value" not in kwargs:
            return False, "field and value parameters are required"
        return True, None

    async def execute(self, **kwargs) -> ToolResult:
        """Update user profile field."""
        field_name = kwargs["field"].lower()
        value = kwargs["value"]

        try:
            # Mapear field a nombre de columna
            db_field = self.FIELD_MAPPING.get(field_name)
            if not db_field:
                return ToolResult(
                    success=False, error=f"Unknown profile field: {field_name}", output=""
                )

            # Validar y convertir valor
            converted_value = self._convert_value(db_field, value)

            # User profile data is always stored in the global project
            project_id = self.context_manager.global_project_db.id

            # Actualizar perfil
            updated = self.context_manager.database.update_user_profile_field(
                project_id=project_id,
                field=db_field,
                value=converted_value,
            )

            if updated:
                return ToolResult(
                    success=True,
                    output=f"Profile field '{db_field}' updated to: {converted_value}",
                    metadata={"field": db_field, "value": converted_value},
                )
            else:
                return ToolResult(success=False, error="Failed to update profile", output="")

        except Exception as e:
            logger.error(f"Error updating profile: {e}")
            return ToolResult(success=False, error=f"Failed to update: {str(e)}", output="")

    def _convert_value(self, field: str, value: str) -> Any:
        """Convert value to appropriate type based on field."""
        # Arrays (JSON)
        if field in [
            "idiomas",
            "estrategias_preferidas",
            "instrumentos",
            "mercados_operados",
            "timeframes_favoritos",
            "indicadores_favoritos",
        ]:
            if isinstance(value, str):
                # Parse comma-separated values
                return [v.strip() for v in value.split(",")]
            return value

        # Edad → Fecha de nacimiento
        if field == "fecha_nacimiento":
            # Si es edad numérica, calcular fecha de nacimiento
            try:
                edad = int(value)
                current_year = date.today().year
                birth_year = current_year - edad
                return date(birth_year, 1, 1)  # Fecha aproximada
            except ValueError:
                # Si es fecha, parsear
                from datetime import datetime

                try:
                    return datetime.strptime(value, "%Y-%m-%d").date()
                except:
                    # Try other formats
                    try:
                        return datetime.strptime(value, "%d-%m-%Y").date()
                    except:
                        raise ValueError(f"Invalid date format: {value}")

        # Decimal
        if field == "capital_disponible":
            return float(value.replace(",", ""))

        # Check constraints
        if field == "perfil_riesgo":
            if not ProfileValidator.validate_perfil_riesgo(value):
                raise ValueError("perfil_riesgo debe ser: conservador, moderado, o agresivo")
            return value.lower()

        # Validate email
        if field == "email":
            if not ProfileValidator.validate_email(value):
                raise ValueError(f"Email inválido: {value}")
            return value.lower()

        # Validate telefono
        if field == "telefono":
            if not ProfileValidator.validate_telefono(value):
                raise ValueError(f"Teléfono inválido: {value}")
            return value

        # Validate codigo_postal
        if field == "codigo_postal":
            if not ProfileValidator.validate_codigo_postal(value):
                raise ValueError(f"Código postal inválido: {value}")
            return value

        # Validate capital
        if field == "capital_disponible":
            amount = float(value.replace(",", ""))
            if not ProfileValidator.validate_capital(amount):
                raise ValueError("Capital debe ser mayor o igual a 0")
            return amount

        # Default: string
        return value


class GetProfileTool(BaseTool):
    """Tool for retrieving user profile information."""

    name = "get_profile"
    description = "Retrieve user profile information (all fields or specific field)"
    permissions = []
    requires_confirmation = False
    parameters = [
        ToolParameter(
            name="field",
            type="string",
            description="Specific field to retrieve (optional, returns all if not provided)",
            required=False,
            default="",
        ),
    ]

    def __init__(self, context_manager=None):
        super().__init__()
        self.context_manager = context_manager

    def validate_params(self, **kwargs) -> tuple[bool, str | None]:
        return True, None

    async def execute(self, **kwargs) -> ToolResult:
        """Get user profile."""
        field = kwargs.get("field", "")

        try:
            # User profile data is always stored in the global project
            project_id = self.context_manager.global_project_db.id

            profile = self.context_manager.database.get_user_profile(project_id=project_id)

            if not profile:
                return ToolResult(success=True, output={}, metadata={"message": "No profile found"})

            # Si se especificó campo, devolver solo ese
            if field:
                field_lower = field.lower()
                db_field = UpdateProfileTool.FIELD_MAPPING.get(field_lower, field_lower)
                value = getattr(profile, db_field, None)

                return ToolResult(success=True, output={db_field: value}, metadata={"field": db_field})

            # Devolver perfil completo
            profile_dict = {
                "datos_personales": {
                    "nombres": profile.nombres,
                    "apellidos": profile.apellidos,
                    "fecha_nacimiento": (
                        profile.fecha_nacimiento.isoformat() if profile.fecha_nacimiento else None
                    ),
                    "nacionalidad": profile.nacionalidad,
                    "direccion": profile.direccion,
                    "codigo_postal": profile.codigo_postal,
                    "profesion": profile.profesion,
                    "telefono": profile.telefono,
                    "email": profile.email,
                    "idiomas": profile.idiomas,
                },
                "datos_trading": {
                    "perfil_riesgo": profile.perfil_riesgo,
                    "estrategias_preferidas": profile.estrategias_preferidas,
                    "instrumentos": profile.instrumentos,
                    "capital_disponible": (
                        float(profile.capital_disponible) if profile.capital_disponible else None
                    ),
                    "broker": profile.broker,
                    "mercados_operados": profile.mercados_operados,
                    "timeframes_favoritos": profile.timeframes_favoritos,
                    "indicadores_favoritos": profile.indicadores_favoritos,
                },
                "generic": profile.generic_data or [],
            }

            return ToolResult(
                success=True,
                output=profile_dict,
                metadata={"count": sum(1 for v in profile_dict.values() if v)},
            )

        except Exception as e:
            logger.error(f"Error getting profile: {e}")
            return ToolResult(success=False, error=f"Failed to get profile: {str(e)}", output={})


class AddGenericMemoryTool(BaseTool):
    """Tool for adding generic/unstructured memories to user profile."""

    name = "add_generic_memory"
    description = "Add generic/unstructured memory to user profile (for info that doesn't fit structured fields)"
    permissions = []
    requires_confirmation = False
    parameters = [
        ToolParameter(
            name="content",
            type="string",
            description="Memory content to save",
        ),
    ]

    def __init__(self, context_manager=None):
        super().__init__()
        self.context_manager = context_manager

    def validate_params(self, **kwargs) -> tuple[bool, str | None]:
        if "content" not in kwargs:
            return False, "content parameter is required"
        return True, None

    async def execute(self, **kwargs) -> ToolResult:
        """Add generic memory."""
        content = kwargs["content"]

        try:
            # Crear entrada generic
            generic_entry = {"content": content, "timestamp": datetime.now().isoformat()}

            # User profile data is always stored in the global project
            project_id = self.context_manager.global_project_db.id

            # Agregar a generic_data
            success = self.context_manager.database.add_generic_memory(
                project_id=project_id, memory=generic_entry
            )

            if success:
                return ToolResult(
                    success=True,
                    output=f"Generic memory added: {content}",
                    metadata={"timestamp": generic_entry["timestamp"]},
                )
            else:
                return ToolResult(success=False, error="Failed to add generic memory", output="")

        except Exception as e:
            logger.error(f"Error adding generic memory: {e}")
            return ToolResult(success=False, error=f"Failed to add: {str(e)}", output="")
