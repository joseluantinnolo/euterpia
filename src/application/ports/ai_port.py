from typing import Protocol, TypeVar

from pydantic import BaseModel

T = TypeVar("T", bound=BaseModel)


class AIAssistantPort(Protocol):
    """Puerto de salida para cualquier proveedor LLM con Structured Output."""

    def generar_estructurado(
        self,
        prompt_sistema: str,
        prompt_usuario: str,
        esquema: type[T],
    ) -> T:
        """Invoca al modelo y devuelve una instancia validada del esquema Pydantic."""
        ...