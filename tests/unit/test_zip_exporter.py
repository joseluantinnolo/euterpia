import zipfile
from pathlib import Path

from openpyxl import load_workbook

from application.use_cases.generar_sda import GenerarSdAUseCase
from domain.models.sda import ContextoCentro
from infrastructure.ai.mock_ai_adapter import MockAIAdapter
from infrastructure.exporters.zip_package_exporter import ZipPackageExporter
from infrastructure.ingestion.pdf_rag_adapter import LocalPdfRagAdapter

RUTA_CURRICULO = (
    Path(__file__).resolve().parents[2]
    / "data"
    / "curriculos"
    / "madrid_eso_3_musica_65_2022.json"
)


def test_flujo_completo_genera_zip_con_todos_los_entregables(tmp_path: Path) -> None:
    rag = LocalPdfRagAdapter()
    rag.indexar_texto(
        "El Barroco musical emplea el bajo continuo y la teoria de los afectos.",
        fuente="temario_3eso.pdf",
        pagina=10,
    )
    caso_uso = GenerarSdAUseCase(
        ai_port=MockAIAdapter(simular_error_inicial=True),
        knowledge_port=rag,
        ruta_curriculo=RUTA_CURRICULO,
    )
    contexto = ContextoCentro(
        nombre_centro="IES Prueba Madrid",
        curso="3º ESO",
        sesiones_disponibles=4,
        instrumental_disponible=["Instrumental Orff", "Equipos corporativos"],
        perfil_alumnado_anonimizado="25 alumnos; 1 con TDAH y 1 de Conservatorio.",
        tiene_alumnado_neae=True,
    )

    resultado = caso_uso.ejecutar(contexto, "Barroco y cine")
    exporter = ZipPackageExporter()
    ruta_zip = exporter.exportar_zip(resultado, directorio_salida=tmp_path)

    assert ruta_zip.exists()
    assert ruta_zip.suffix == ".zip"

    with zipfile.ZipFile(ruta_zip, "r") as zf:
        archivos = set(zf.namelist())
        assert "01_Programacion_Docente/Situacion_de_aprendizaje_completa.pdf" in archivos
        assert "02_Evaluacion_Criterial/Rubrica_y_Calculadora_Notas.xlsx" in archivos
        assert "03_Material_Alumnado/Guia_Alumnado.docx" in archivos
        assert "04_Datos_y_Auditoria/sda_maestra.json" in archivos
        assert "04_Datos_y_Auditoria/INFORME_REVISION_PROFESOR.md" in archivos

        # Verifica que el informe del inspector contiene la trazabilidad y avisos
        informe = zf.read("04_Datos_y_Auditoria/INFORME_REVISION_PROFESOR.md").decode("utf-8")
        assert "APROBADO" in informe
        assert "EducaMadrid" in informe

        # Extrae el Excel y verifica que las formulas reales existen
        xlsx_extraido = Path(zf.extract("02_Evaluacion_Criterial/Rubrica_y_Calculadora_Notas.xlsx", tmp_path))
        wb = load_workbook(xlsx_extraido, data_only=False)
        ws_calc = wb["Calculadora_Notas"]
        assert str(ws_calc["D2"].value).startswith("=SUM(")
        assert str(ws_calc["D3"].value).startswith("=ROUND(SUMPRODUCT(")