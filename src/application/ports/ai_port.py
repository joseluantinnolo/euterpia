from typing import Protocol, TypeVar

from pydantic import BaseModel

T = TypeVar("T", bound=BaseModel)


class AIAssistantPort(Protocol):
    """Puerto de salida hexagonal para cualquier proveedor LLM (Gemini, LangChain, Mock)."""

    def generar_estructurado(
        self,
        prompt_sistema: str,
        prompt_usuario: str,
        esquema: type[T],
        temperatura: float = 0.4,
    ) -> T:
        """Genera una respuesta validada estrictamente contra el esquema Pydantic."""
        ...