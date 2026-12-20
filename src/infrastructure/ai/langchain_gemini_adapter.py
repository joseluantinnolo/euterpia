import os
from typing import TypeVar

from langchain_core.messages import HumanMessage, SystemMessage
from langchain_google_genai import ChatGoogleGenerativeAI
from pydantic import BaseModel, ValidationError

T = TypeVar("T", bound=BaseModel)


class LangChainGeminiAdapter:
    """Adaptador Gemini sobre LangChain con Structured Output y trazabilidad LangSmith EU."""

    def __init__(
        self,
        api_key: str | None = None,
        modelo: str = "gemini-2.5-flash",
        max_reintentos: int = 2,
    ) -> None:
        clave = api_key or os.getenv("GEMINI_API_KEY")
        if not clave:
            raise ValueError(
                "Falta GEMINI_API_KEY. Configurala en .env o pasala al inicializar el adaptador."
            )
        self._api_key = clave
        self._modelo = modelo
        self._max_reintentos = max_reintentos

    def generar_estructurado(
        self,
        prompt_sistema: str,
        prompt_usuario: str,
        esquema: type[T],
        temperatura: float = 0.4,
    ) -> T:
        llm = ChatGoogleGenerativeAI(
            model=self._modelo,
            google_api_key=self._api_key,
            temperature=temperatura,
        )
        llm_estructurado = llm.with_structured_output(
            schema=esquema.model_json_schema(),
            method="json_schema",
        )

        contenido_actual = prompt_usuario
        ultimo_error: Exception | None = None

        for _ in range(self._max_reintentos + 1):
            mensajes = [
                SystemMessage(content=prompt_sistema),
                HumanMessage(content=contenido_actual),
            ]
            try:
                respuesta_raw = llm_estructurado.invoke(mensajes)
                return esquema.model_validate(respuesta_raw)
            except (ValidationError, ValueError, TypeError) as exc:
                ultimo_error = exc
                contenido_actual = (
                    f"{prompt_usuario}\n\n"
                    "Tu respuesta JSON anterior incumplio estas reglas de validacion:\n"
                    f"{exc}\n\n"
                    "Corrige todos los fallos y devuelve un objeto JSON 100% valido."
                )

        raise RuntimeError(
            f"No se pudo obtener una salida valida para {esquema.__name__}: {ultimo_error}"
        )