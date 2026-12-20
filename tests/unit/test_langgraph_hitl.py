from pathlib import Path

from domain.models.sda import ContextoCentro
from domain.models.submodelos import DecisionHumanaIdea
from infrastructure.ai.mock_ai_adapter import MockAIAdapter
from infrastructure.ingestion.pdf_rag_adapter import LocalPdfRagAdapter
from infrastructure.orchestration.langgraph_runner import LangGraphComiteRunner

RUTA_CURRICULO = (
    Path(__file__).resolve().parents[2]
    / "data"
    / "curriculos"
    / "madrid_eso_3_musica_65_2022.json"
)


def _contexto_demo() -> ContextoCentro:
    return ContextoCentro(
        nombre_centro="IES Prueba Madrid",
        sesiones_disponibles=6,
        instrumental_disponible=["Instrumental Orff", "Pequena percusion"],
        perfil_alumnado_anonimizado="26 alumnos; 2 con DEA/TDAH y 1 de conservatorio.",
        tiene_alumnado_neae=True,
    )


def test_langgraph_modo_automatico_ejecuta_especialistas_bucle_y_editor():
    runner = LangGraphComiteRunner(
        ai_port=MockAIAdapter(simular_error_inicial=True),
        knowledge_port=LocalPdfRagAdapter(),
        ruta_curriculo=RUTA_CURRICULO,
    )
    resultado = runner.ejecutar_automatico(_contexto_demo(), "Barroco y cine mudo")

    assert resultado.dictamen_final.aprobado is True
    assert resultado.material_alumnado is not None
    assert len(resultado.material_alumnado.tabla_roles) >= 3
    assert len(resultado.material_alumnado.guion_trabajo_cue_sheet) >= 3

    agentes = [t.agente for t in resultado.trazas]
    assert "Ideador Creativo" in agentes
    assert "Especialista DUA y Privacidad" in agentes
    assert "Especialista Evaluacion LOMLOE" in agentes
    assert any("Consejo Escolar" in a for a in agentes)
    assert "Editor Guia del Alumnado" in agentes


def test_langgraph_hitl_pausa_y_reanuda_con_decision_docente():
    runner = LangGraphComiteRunner(
        ai_port=MockAIAdapter(simular_error_inicial=False),
        knowledge_port=LocalPdfRagAdapter(),
        ruta_curriculo=RUTA_CURRICULO,
    )
    pausa = runner.iniciar_ideacion_hitl(_contexto_demo(), "Barroco y cine mudo")

    assert pausa.thread_id.startswith("hitl-")
    assert len(pausa.lluvia_ideas.ideas) == 3
    assert pausa.seleccion_ia.id_idea_ganadora == "IDEA_1"

    decision = DecisionHumanaIdea(
        id_idea_elegida="IDEA_2",
        notas_docente="Destacar el papel de Barbara Strozzi.",
    )
    resultado = runner.reanudar_con_decision_humana(pausa.thread_id, decision)

    assert resultado.dictamen_final.aprobado is True
    assert any("IDEA_2" in t.resumen for t in resultado.trazas)