"""Validators for user profile fields."""

import re
from datetime import date


class ProfileValidator:
    """Validate user profile field values."""

    @staticmethod
    def validate_email(email: str) -> bool:
        """Validate email format."""
        pattern = r"^[a-zA-Z0-9._%+-]+@[a-zA-Z0-9.-]+\.[a-zA-Z]{2,}$"
        return bool(re.match(pattern, email))

    @staticmethod
    def validate_telefono(telefono: str) -> bool:
        """Validate phone number (basic)."""
        # Permitir números con +, -, espacios, paréntesis
        clean = re.sub(r"[+\-\s()]", "", telefono)
        return clean.isdigit() and 7 <= len(clean) <= 15

    @staticmethod
    def validate_fecha_nacimiento(fecha: date) -> bool:
        """Validate birth date (must be in past, realistic age)."""
        today = date.today()
        age = (today - fecha).days // 365
        return 0 < age < 150

    @staticmethod
    def validate_perfil_riesgo(valor: str) -> bool:
        """Validate risk profile."""
        return valor.lower() in ["conservador", "moderado", "agresivo"]

    @staticmethod
    def validate_capital(valor: float) -> bool:
        """Validate capital amount."""
        return valor >= 0

    @staticmethod
    def validate_codigo_postal(codigo: str) -> bool:
        """Validate postal code (basic check)."""
        # Permitir códigos de 4-10 caracteres alfanuméricos
        return bool(re.match(r"^[a-zA-Z0-9\-\s]{4,10}$", codigo))
