import os
import tempfile
from pathlib import Path

import streamlit as st
from dotenv import load_dotenv

from application.ports.ai_port import AIAssistantPort
from application.use_cases.generar_sda import GenerarSdAUseCase
from domain.models.sda import ContextoCentro
from infrastructure.ai.gemini_ai_adapter import GeminiAIAdapter
from infrastructure.ai.mock_ai_adapter import MockAIAdapter
from infrastructure.exporters.zip_package_exporter import ZipPackageExporter
from infrastructure.ingestion.pdf_rag_adapter import LocalPdfRagAdapter

load_dotenv()

RAIZ = Path(__file__).resolve().parents[2]
RUTA_CURRICULO = RAIZ / "data" / "curriculos" / "madrid_eso_3_musica_65_2022.json"

st.set_page_config(page_title="EuterpIA - SdA Musica 3º ESO", layout="wide")
st.title("EuterpIA: Generador de Situaciones de Aprendizaje")
st.caption("Musica 3º ESO - Comunidad de Madrid (Decreto 65/2022, 23/2023, 64/2025 y AEPD 2026)")

with st.sidebar:
    st.header("Configuracion del Motor")
    modo = st.radio(
        "Proveedor de IA",
        options=["Modo Demo (Mock sin coste)", "Gemini API (IA Real)"],
    )
    api_key = ""
    modelo_gemini = os.getenv("GEMINI_MODEL", "gemini-2.5-flash")
    if modo == "Gemini API (IA Real)":
        api_key = st.text_input(
            "GEMINI_API_KEY",
            value=os.getenv("GEMINI_API_KEY", ""),
            type="password",
        )
        modelo_gemini = st.text_input("Modelo Gemini", value=modelo_gemini)

    st.info(
        "Privacidad (RGPD / AEPD 2026): No introduzcas nombres reales ni datos "
        "personales del alumnado; usa unicamente perfiles agregados y anonimizados."
    )

with st.form("formulario_sda"):
    col1, col2 = st.columns(2)
    with col1:
        nombre_centro = st.text_input("Nombre del centro", value="IES Ejemplo Madrid")
        sesiones = st.slider("Numero de sesiones disponibles", min_value=4, max_value=12, value=6)
        tiene_neae = st.checkbox("El grupo cuenta con alumnado NEAE", value=True)
    with col2:
        instrumental_raw = st.text_area(
            "Instrumental y recursos corporativos (uno por linea)",
            value="Instrumental Orff\nPequena percusion\nEquipos corporativos con software de audio",
            height=110,
        )

    perfil_alumnado = st.text_input(
        "Perfil anonimizado del grupo",
        value="26 alumnos; 2 con DEA/TDAH y 1 alumno de 3º EE.PP. de Conservatorio.",
    )
    idea_o_tema = st.text_area(
        "Idea previa, tematica o reto deseado",
        value=(
            "Conectar la teoria de los afectos del Barroco con la sonorizacion en directo "
            "de una escena audiovisual muda."
        ),
    )
    pdf_temario = st.file_uploader(
        "Temario o tema del libro de texto en PDF (opcional para RAG)",
        type=["pdf"],
    )
    enviar = st.form_submit_button("Generar Situacion de Aprendizaje", type="primary")

if enviar:
    instrumental = [linea.strip() for linea in instrumental_raw.splitlines() if linea.strip()]
    contexto = ContextoCentro(
        nombre_centro=nombre_centro,
        curso="3º ESO",
        comunidad_autonoma="Comunidad de Madrid",
        sesiones_disponibles=sesiones,
        instrumental_disponible=instrumental,
        perfil_alumnado_anonimizado=perfil_alumnado,
        tiene_alumnado_neae=tiene_neae,
    )

    try:
        ai_port: AIAssistantPort
        if modo == "Gemini API (IA Real)":
            ai_port = GeminiAIAdapter(api_key=api_key, modelo=modelo_gemini)
        else:
            ai_port = MockAIAdapter(simular_error_inicial=True)

        rag = LocalPdfRagAdapter()
        with (
            st.spinner("Ejecutando RAG, Comite Multi-Agente y Fabrica de Documentos..."),
            tempfile.TemporaryDirectory() as tmp_dir,
        ):
            tmp_path = Path(tmp_dir)
            if pdf_temario is not None:
                ruta_pdf = tmp_path / pdf_temario.name
                ruta_pdf.write_bytes(pdf_temario.getvalue())
                n_frags = rag.indexar_pdf(ruta_pdf)
                st.toast(f"PDF indexado en {n_frags} fragmentos para RAG.")

            caso_uso = GenerarSdAUseCase(
                ai_port=ai_port,
                knowledge_port=rag,
                ruta_curriculo=RUTA_CURRICULO,
            )
            resultado = caso_uso.ejecutar(contexto=contexto, idea_o_tema=idea_o_tema)

            exporter = ZipPackageExporter()
            ruta_zip = exporter.exportar_zip(resultado, directorio_salida=tmp_path)
            zip_bytes = ruta_zip.read_bytes()
            nombre_zip = ruta_zip.name

        st.success(f"SdA generada: {resultado.sda.titulo}")

        col_res1, col_res2 = st.columns(2)
        with col_res1:
            st.subheader("Dictamen del Consejo de Inspectores")
            estado = "APROBADO" if resultado.dictamen_final.aprobado else "REQUIERE REVISION"
            st.metric("Estado normativo", estado)
            if resultado.dictamen_final.advertencias_profesor:
                st.markdown("**Avisos para revision humana:**")
                for aviso in resultado.dictamen_final.advertencias_profesor:
                    st.warning(aviso)

        with col_res2:
            st.subheader("Trazabilidad del Comite")
            for traza in resultado.trazas:
                st.markdown(f"- **{traza.agente}:** {traza.resumen}")
                for err in traza.errores_detectados:
                    st.caption(f"  Incidencia corregida/detectada: {err}")

        st.download_button(
            label=f"Descargar paquete completo ({nombre_zip})",
            data=zip_bytes,
            file_name=nombre_zip,
            mime="application/zip",
            type="primary",
        )
    except Exception as exc:  # noqa: BLE001
        st.error(f"Error durante la generacion: {exc}")