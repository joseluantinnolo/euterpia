import os
import time
from typing import TypeVar

from google import genai
from google.genai import errors, types
from pydantic import BaseModel, ValidationError

T = TypeVar("T", bound=BaseModel)
CODIGOS_TRANSITORIOS = {429, 500, 503, 504}

class GeminiAIAdapter:
    """Adaptador real de Gemini que implementa AIAssistantPort con Structured Output."""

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
        self._client = genai.Client(api_key=clave)
        self._modelo = modelo
        self._max_reintentos = max_reintentos

    def generar_estructurado(
        self,
        prompt_sistema: str,
        prompt_usuario: str,
        esquema: type[T],
        temperatura: float = 0.4,
    ) -> T:
        contenido_actual = prompt_usuario
        ultimo_error: Exception | None = None

        for intento in range(self._max_reintentos + 1):
            try:
                respuesta = self._client.models.generate_content(
                    model=self._modelo,
                    contents=contenido_actual,
                    config=types.GenerateContentConfig(
                        system_instruction=prompt_sistema,
                        response_mime_type="application/json",
                        response_json_schema=esquema.model_json_schema(),
                        temperature=temperatura,
                    ),
                )
                return esquema.model_validate_json(respuesta.text or "{}")
            except errors.APIError as exc:
                ultimo_error = exc
                if exc.code in CODIGOS_TRANSITORIOS and intento < self._max_reintentos:
                    time.sleep(2 ** (intento + 1))
                    continue
                raise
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