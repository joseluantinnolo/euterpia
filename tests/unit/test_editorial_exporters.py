import zipfile
from pathlib import Path

from openpyxl import load_workbook

from domain.models.sda import ContextoCentro
from infrastructure.ai.mock_ai_adapter import MockAIAdapter
from infrastructure.exporters.presentation_mapper import (
    construir_contexto_editorial,
    extraer_numero_alumnos,
)
from infrastructure.exporters.zip_package_exporter import ZipPackageExporter
from infrastructure.ingestion.pdf_rag_adapter import LocalPdfRagAdapter
from infrastructure.orchestration.langgraph_runner import LangGraphComiteRunner

RUTA_CURRICULO = (
    Path(__file__).resolve().parents[2]
    / "data"
    / "curriculos"
    / "madrid_eso_3_musica_65_2022.json"
)


def test_extraer_numero_alumnos_y_mapeo_sin_enums_crudos():
    assert extraer_numero_alumnos("28 alumnos de 3º ESO; 2 con DEA.") == 28
    assert extraer_numero_alumnos("Grupo heterogéneo sin cifra.") == 26

    runner = LangGraphComiteRunner(
        ai_port=MockAIAdapter(simular_error_inicial=False),
        knowledge_port=LocalPdfRagAdapter(),
        ruta_curriculo=RUTA_CURRICULO,
    )
    ctx = ContextoCentro(
        nombre_centro="IES Villa de Madrid",
        sesiones_disponibles=6,
        instrumental_disponible=["Instrumental Orff", "Pequeña percusión"],
        perfil_alumnado_anonimizado="28 alumnos de 3º ESO; 2 con DEA y 1 de conservatorio.",
        tiene_alumnado_neae=True,
    )
    resultado = runner.ejecutar_automatico(ctx, "Romanticismo y leitmotiv")
    contexto = construir_contexto_editorial(resultado)

    assert contexto["num_alumnos"] == 28
    assert contexto["sesiones"][0]["fase"] == "Motivación y activación"
    assert "pequeno_grupo_cooperativo" not in str(contexto["sesiones"])


def test_bloque_c_genera_pdf_docx_xlsx_dinamico_y_md(tmp_path: Path):
    runner = LangGraphComiteRunner(
        ai_port=MockAIAdapter(simular_error_inicial=False),
        knowledge_port=LocalPdfRagAdapter(),
        ruta_curriculo=RUTA_CURRICULO,
    )
    ctx = ContextoCentro(
        nombre_centro="IES Villa de Madrid",
        sesiones_disponibles=6,
        instrumental_disponible=["Instrumental Orff", "Pequeña percusión"],
        perfil_alumnado_anonimizado="28 alumnos de 3º ESO; 2 con DEA y 1 de conservatorio.",
        tiene_alumnado_neae=True,
    )
    resultado = runner.ejecutar_automatico(ctx, "Barroco y cine mudo")
    ruta_zip = ZipPackageExporter().exportar_zip(resultado, directorio_salida=tmp_path)

    with zipfile.ZipFile(ruta_zip, "r") as zf:
        nombres = set(zf.namelist())
        assert "01_Programacion_Docente/Situacion_de_aprendizaje_completa.pdf" in nombres
        assert "02_Evaluacion_Criterial/Rubrica_y_Calculadora_Notas.xlsx" in nombres
        assert "03_Material_Alumnado/Guia_Alumnado.docx" in nombres
        assert "04_Datos_y_Auditoria/INFORME_REVISION_PROFESOR.md" in nombres

        # Verificar PDF válido
        pdf_bytes = zf.read("01_Programacion_Docente/Situacion_de_aprendizaje_completa.pdf")
        assert pdf_bytes.startswith(b"%PDF")

        # Verificar Informe MD con sección HITL y tabla normativa
        md_texto = zf.read("04_Datos_y_Auditoria/INFORME_REVISION_PROFESOR.md").decode("utf-8")
        assert "Resumen de Ideación y Selección Human-in-the-Loop" in md_texto
        assert "Decreto 64/2025" in md_texto

        # Verificar Excel dinámico con exactamente 28 alumnos (filas 3..30)
        ruta_xlsx = tmp_path / "extraido.xlsx"
        ruta_xlsx.write_bytes(zf.read("02_Evaluacion_Criterial/Rubrica_y_Calculadora_Notas.xlsx"))
        wb = load_workbook(ruta_xlsx, data_only=False)
        ws = wb["Calculadora_Notas"]
        assert ws["A3"].value == "Alumno_01"
        assert ws["A30"].value == "Alumno_28"
        assert ws["A31"].value is None
        assert "SUMPRODUCT" in str(ws["D30"].value)