from pathlib import Path

from domain.models.sda import ContextoCentro
from infrastructure.ai.mock_ai_adapter import MockAIAdapter
from infrastructure.exporters.zip_package_exporter import ZipPackageExporter
from infrastructure.ingestion.pdf_rag_adapter import LocalPdfRagAdapter
from infrastructure.orchestration.langgraph_runner import LangGraphComiteRunner
from infrastructure.persistence.biblioteca_sda_repo import BibliotecaSdaRepository

RUTA_CURRICULO = (
    Path(__file__).resolve().parents[2]
    / "data"
    / "curriculos"
    / "madrid_eso_3_musica_65_2022.json"
)


def _generar_resultado_mock():
    runner = LangGraphComiteRunner(
        ai_port=MockAIAdapter(simular_error_inicial=False),
        knowledge_port=LocalPdfRagAdapter(),
        ruta_curriculo=RUTA_CURRICULO,
    )
    ctx = ContextoCentro(
        nombre_centro="IES Villa de Madrid",
        sesiones_disponibles=6,
        num_alumnos=25,
        instrumental_disponible=["Instrumental Orff", "Pequeña percusión"],
        perfil_alumnado_anonimizado="25 alumnos de 3º ESO.",
        tiene_alumnado_neae=True,
    )
    return runner.ejecutar_automatico(ctx, "Barroco y cine mudo")


def test_biblioteca_sda_guarda_carga_y_calcula_cobertura(tmp_path: Path):
    repo = BibliotecaSdaRepository(tmp_path)
    resultado = _generar_resultado_mock()

    ruta = repo.guardar(resultado)
    assert ruta.exists()

    resumenes = repo.listar_resumenes()
    assert len(resumenes) == 1
    assert resumenes[0].titulo == resultado.sda.titulo

    cargado = repo.cargar(resumenes[0].id_archivo)
    assert cargado.sda.titulo == resultado.sda.titulo

    cobertura = repo.calcular_cobertura_curso()
    assert cobertura["competencias"]["CE.1"] >= 1
    assert len(cobertura["contenidos"]) >= 1

    assert repo.eliminar(resumenes[0].id_archivo) is True
    assert repo.listar_resumenes() == []


def test_exportar_artefactos_individuales_y_color_personalizado():
    resultado = _generar_resultado_mock()
    paquete = ZipPackageExporter().exportar_artefactos(
        resultado=resultado,
        color_primario="#7F1D1D",
    )

    assert paquete.pdf_bytes.startswith(b"%PDF")
    assert len(paquete.docx_bytes) > 1000
    assert len(paquete.xlsx_bytes) > 1000
    assert len(paquete.zip_bytes) > 2000
    assert "Decreto 64/2025" in paquete.md_bytes.decode("utf-8")