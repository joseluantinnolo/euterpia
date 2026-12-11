from pathlib import Path

from application.use_cases.generar_sda import GenerarSdAUseCase
from domain.models.sda import ContextoCentro
from infrastructure.ai.mock_ai_adapter import MockAIAdapter
from infrastructure.ingestion.pdf_rag_adapter import LocalPdfRagAdapter

RUTA_CURRICULO = (
    Path(__file__).resolve().parents[2]
    / "data"
    / "curriculos"
    / "madrid_eso_3_musica_65_2022.json"
)


def _contexto_prueba() -> ContextoCentro:
    return ContextoCentro(
        nombre_centro="IES Prueba Madrid",
        curso="3º ESO",
        sesiones_disponibles=4,
        instrumental_disponible=["Instrumental Orff", "Equipos corporativos"],
        perfil_alumnado_anonimizado="25 alumnos; 1 con TDAH y 1 de Conservatorio.",
        tiene_alumnado_neae=True,
    )


def test_comite_genera_sda_aprobada_con_trazas():
    rag = LocalPdfRagAdapter()
    rag.indexar_texto(
        "El Barroco emplea el bajo continuo y la teoría de los afectos.",
        fuente="libro_3eso.pdf",
        pagina=18,
    )
    caso_uso = GenerarSdAUseCase(
        ai_port=MockAIAdapter(simular_error_inicial=False),
        knowledge_port=rag,
        ruta_curriculo=RUTA_CURRICULO,
    )

    resultado = caso_uso.ejecutar(_contexto_prueba(), "Barroco y bandas sonoras")

    assert resultado.dictamen_final.aprobado is True
    assert resultado.dictamen_final.errores_criticos == []
    assert len(resultado.dictamen_final.advertencias_profesor) >= 1
    assert [t.agente for t in resultado.trazas] == [
        "Sala de Profesores",
        "Consejo de Inspectores",
        "Consejo Escolar",
    ]


def test_comite_detecta_alucinacion_en_inspeccion_y_la_corrige_en_consejo_escolar():
    rag = LocalPdfRagAdapter()
    caso_uso = GenerarSdAUseCase(
        ai_port=MockAIAdapter(simular_error_inicial=True),
        knowledge_port=rag,
        ruta_curriculo=RUTA_CURRICULO,
    )

    resultado = caso_uso.ejecutar(_contexto_prueba(), "Barroco y cine")

    # El Consejo de Inspectores tuvo que cazar el código falso MUS.99.FAKE
    traza_inspector = resultado.trazas[1]
    assert traza_inspector.agente == "Consejo de Inspectores"
    assert any("MUS.99.FAKE" in e for e in traza_inspector.errores_detectados)

    # El Consejo Escolar corrigió el borrador y el resultado final está aprobado
    assert resultado.dictamen_final.aprobado is True
    assert resultado.dictamen_final.errores_criticos == []
    assert "MUS.99.FAKE" not in resultado.sda.contenidos