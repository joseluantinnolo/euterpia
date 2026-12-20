import json
import uuid
from pathlib import Path
from typing import Any

from langgraph.checkpoint.memory import MemorySaver
from langgraph.types import Command
from pydantic import BaseModel

from application.ports.ai_port import AIAssistantPort
from application.ports.knowledge_port import KnowledgeBasePort
from application.use_cases.generar_sda import ResultadoGeneracionSdA
from domain.models.sda import ContextoCentro
from domain.models.submodelos import (
    DecisionHumanaIdea,
    LluviaIdeas,
    SeleccionConcepto,
)
from domain.services.normativa_validator import NormativaValidator
from infrastructure.orchestration.langgraph_comite import (
    EstadoComiteSdA,
    construir_grafo_comite,
)


class EstadoPausaHITL(BaseModel):
    """Datos devueltos a la interfaz cuando el grafo se pausa esperando al docente."""

    thread_id: str
    lluvia_ideas: LluviaIdeas
    seleccion_ia: SeleccionConcepto


class LangGraphComiteRunner:
    """Ejecutor hexagonal del grafo LangGraph con soporte Human-in-the-Loop y modo automático."""

    def __init__(
        self,
        ai_port: AIAssistantPort,
        knowledge_port: KnowledgeBasePort,
        ruta_curriculo: Path,
        max_iteraciones: int = 2,
    ) -> None:
        self._knowledge_port = knowledge_port
        self._curriculo_json: dict[str, Any] = json.loads(
            ruta_curriculo.read_text(encoding="utf-8")
        )
        self._max_iteraciones = max_iteraciones
        validador = NormativaValidator.desde_json(ruta_curriculo)
        self._checkpointer = MemorySaver()
        self._grafo = construir_grafo_comite(
            ai_port=ai_port,
            validador=validador,
            checkpointer=self._checkpointer,
        )

    def _estado_inicial(
        self,
        contexto: ContextoCentro,
        idea_o_tema: str,
        habilitar_hitl: bool,
    ) -> EstadoComiteSdA:
        resultados = self._knowledge_port.buscar(
            f"{idea_o_tema} {contexto.curso} Musica",
            top_k=4,
        )
        fragmentos = [
            f if isinstance(f, str) else str(getattr(f, "texto", f))
            for f in resultados
        ]
        return {
            "contexto_original": contexto.model_copy(deep=True),
            "idea_o_tema": idea_o_tema,
            "curriculo_json": self._curriculo_json,
            "fragmentos_rag": fragmentos,
            "max_iteraciones": self._max_iteraciones,
            "habilitar_hitl": habilitar_hitl,
            "lluvia_ideas": None,
            "seleccion_concepto": None,
            "decision_humana": None,
            "propuesta_creativa": None,
            "plan_inclusion": None,
            "plan_evaluacion": None,
            "sda_actual": None,
            "dictamen_actual": None,
            "iteracion": 0,
            "material_alumnado": None,
            "trazas": [],
        }

    @staticmethod
    def _a_resultado(estado_final: dict[str, Any]) -> ResultadoGeneracionSdA:
        return ResultadoGeneracionSdA(
            sda=estado_final["sda_actual"],
            dictamen_final=estado_final["dictamen_actual"],
            trazas=estado_final["trazas"],
            material_alumnado=estado_final.get("material_alumnado"),
            lluvia_ideas=estado_final.get("lluvia_ideas"),
            seleccion_concepto=estado_final.get("seleccion_concepto"),
        )

    def ejecutar_automatico(
        self,
        contexto: ContextoCentro,
        idea_o_tema: str,
    ) -> ResultadoGeneracionSdA:
        """Ejecuta todo el grafo sin pausa HITL (ideal para lotes y tests)."""
        config = {"configurable": {"thread_id": f"auto-{uuid.uuid4().hex}"}}
        estado = self._estado_inicial(contexto, idea_o_tema, habilitar_hitl=False)
        salida = self._grafo.invoke(estado, config=config)
        return self._a_resultado(salida)

    def iniciar_ideacion_hitl(
        self,
        contexto: ContextoCentro,
        idea_o_tema: str,
    ) -> EstadoPausaHITL:
        """Paso 1 HITL: genera lluvia de ideas, las evalúa y se pausa en interrupt()."""
        thread_id = f"hitl-{uuid.uuid4().hex}"
        config = {"configurable": {"thread_id": thread_id}}
        estado = self._estado_inicial(contexto, idea_o_tema, habilitar_hitl=True)
        salida = self._grafo.invoke(estado, config=config)

        interrupciones = salida.get("__interrupt__")
        if not interrupciones:
            raise RuntimeError("El grafo no se detuvo en el punto Human-in-the-Loop esperado.")

        payload = interrupciones[0].value
        return EstadoPausaHITL(
            thread_id=thread_id,
            lluvia_ideas=LluviaIdeas.model_validate(payload["lluvia_ideas"]),
            seleccion_ia=SeleccionConcepto.model_validate(payload["seleccion_ia"]),
        )

    def reanudar_con_decision_humana(
        self,
        thread_id: str,
        decision: DecisionHumanaIdea,
    ) -> ResultadoGeneracionSdA:
        """Paso 2 HITL: reanuda desde el checkpoint con la idea elegida por el docente."""
        config = {"configurable": {"thread_id": thread_id}}
        salida = self._grafo.invoke(Command(resume=decision.model_dump()), config=config)
        return self._a_resultado(salida)