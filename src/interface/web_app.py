import os
import tempfile
from pathlib import Path

import streamlit as st
from dotenv import load_dotenv

from application.ports.ai_port import AIAssistantPort
from domain.models.sda import ContextoCentro
from domain.models.submodelos import DecisionHumanaIdea
from infrastructure.ai.gemini_ai_adapter import GeminiAIAdapter
from infrastructure.ai.langchain_gemini_adapter import LangChainGeminiAdapter
from infrastructure.ai.mock_ai_adapter import MockAIAdapter
from infrastructure.exporters.zip_package_exporter import ZipPackageExporter
from infrastructure.ingestion.pdf_rag_adapter import LocalPdfRagAdapter
from infrastructure.orchestration.langgraph_runner import (
    EstadoPausaHITL,
    LangGraphComiteRunner,
)

load_dotenv()

RAIZ = Path(__file__).resolve().parents[2]
RUTA_CURRICULO = RAIZ / "data" / "curriculos" / "madrid_eso_3_musica_65_2022.json"

st.set_page_config(page_title="EuterpIA v0.2 - SdA Musica 3º ESO", layout="wide")
st.title("EuterpIA v0.2: Comité Multi-Agente con Supervisión Docente")
st.caption("Música 3º ESO - Comunidad de Madrid | LangGraph + LangSmith (EU) + Human-in-the-Loop")

with st.sidebar:
    st.header("Configuración del Motor")
    modo = st.radio(
        "Proveedor de IA",
        options=[
            "Modo Demo (Mock sin coste)",
            "LangChain + Gemini (Trazas LangSmith EU)",
            "Gemini SDK Directo",
        ],
    )
    habilitar_hitl = st.toggle(
        "Modo Interactivo (elegir idea antes de diseñar sesiones)",
        value=True,
    )
    api_key = ""
    modelo_gemini = os.getenv("GEMINI_MODEL", "gemini-2.5-flash")
    if modo != "Modo Demo (Mock sin coste)":
        api_key = st.text_input(
            "GEMINI_API_KEY",
            value=os.getenv("GEMINI_API_KEY", ""),
            type="password",
        )
        modelo_gemini = st.text_input("Modelo Gemini", value=modelo_gemini)

    st.info(
        "Privacidad (RGPD / AEPD 2026): No introduzcas nombres reales ni datos "
        "personales del alumnado; usa únicamente perfiles agregados y anonimizados."
    )

with st.form("formulario_sda"):
    col1, col2 = st.columns(2)
    with col1:
        nombre_centro = st.text_input("Nombre del centro", value="IES Ejemplo Madrid")
        sesiones = st.slider("Número de sesiones disponibles", min_value=4, max_value=12, value=6)
        tiene_neae = st.checkbox("El grupo cuenta con alumnado NEAE", value=True)
    with col2:
        instrumental_raw = st.text_area(
            "Instrumental y recursos corporativos (uno por línea)",
            value="Instrumental Orff\nPequeña percusión\nEquipos corporativos con software de audio",
            height=110,
        )

    perfil_alumnado = st.text_input(
        "Perfil anonimizado del grupo",
        value="26 alumnos; 2 con DEA/TDAH y 1 alumno de 3º EE.PP. de Conservatorio.",
    )
    idea_o_tema = st.text_area(
        "Idea previa, temática o reto deseado",
        value=(
            "Conectar la teoría de los afectos del Barroco con la sonorización en directo "
            "de una escena audiovisual muda."
        ),
    )
    pdf_temario = st.file_uploader(
        "Temario o tema del libro de texto en PDF (opcional para RAG)",
        type=["pdf"],
    )
    etiqueta_boton = (
        "1. Generar lluvia de ideas y analizar viabilidad"
        if habilitar_hitl
        else "Generar Situación de Aprendizaje completa"
    )
    enviar = st.form_submit_button(etiqueta_boton, type="primary")


def _construir_ai_port() -> AIAssistantPort:
    if modo == "LangChain + Gemini (Trazas LangSmith EU)":
        return LangChainGeminiAdapter(api_key=api_key, modelo=modelo_gemini)
    if modo == "Gemini SDK Directo":
        return GeminiAIAdapter(api_key=api_key, modelo=modelo_gemini)
    return MockAIAdapter(simular_error_inicial=True)


def _mostrar_resultado_final(resultado_key: str) -> None:
    resultado = st.session_state[resultado_key]
    st.success(f"SdA generada: {resultado.sda.titulo}")

    col_res1, col_res2 = st.columns(2)
    with col_res1:
        st.subheader("Dictamen del Consejo de Inspectores")
        estado = "APROBADO" if resultado.dictamen_final.aprobado else "REQUIERE REVISIÓN"
        st.metric("Estado normativo", estado)
        if resultado.dictamen_final.advertencias_profesor:
            st.markdown("**Avisos para revisión humana:**")
            for aviso in resultado.dictamen_final.advertencias_profesor:
                st.warning(aviso)

    with col_res2:
        st.subheader("Trazabilidad del Comité (LangGraph)")
        for traza in resultado.trazas:
            st.markdown(f"- **{traza.agente}:** {traza.resumen}")
            for err in traza.errores_detectados:
                st.caption(f"  Incidencia detectada: {err}")

    with tempfile.TemporaryDirectory() as tmp_dir:
        exporter = ZipPackageExporter()
        ruta_zip = exporter.exportar_zip(resultado, directorio_salida=Path(tmp_dir))
        st.download_button(
            label=f"Descargar paquete completo ({ruta_zip.name})",
            data=ruta_zip.read_bytes(),
            file_name=ruta_zip.name,
            mime="application/zip",
            type="primary",
        )


if enviar:
    st.session_state.pop("resultado_final", None)
    st.session_state.pop("pausa_hitl", None)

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
        rag = LocalPdfRagAdapter()
        if pdf_temario is not None:
            with tempfile.TemporaryDirectory() as tmp_dir:
                ruta_pdf = Path(tmp_dir) / pdf_temario.name
                ruta_pdf.write_bytes(pdf_temario.getvalue())
                n_frags = rag.indexar_pdf(ruta_pdf)
                st.toast(f"PDF indexado en {n_frags} fragmentos para RAG.")

        runner = LangGraphComiteRunner(
            ai_port=_construir_ai_port(),
            knowledge_port=rag,
            ruta_curriculo=RUTA_CURRICULO,
        )
        st.session_state["runner"] = runner

        if habilitar_hitl:
            with st.spinner("Ejecutando Ideador Creativo y Evaluador de Viabilidad..."):
                pausa = runner.iniciar_ideacion_hitl(contexto=contexto, idea_o_tema=idea_o_tema)
            st.session_state["pausa_hitl"] = pausa
        else:
            with st.spinner("Ejecutando grafo multi-agente completo..."):
                st.session_state["resultado_final"] = runner.ejecutar_automatico(
                    contexto=contexto,
                    idea_o_tema=idea_o_tema,
                )
    except Exception as exc:  # noqa: BLE001
        st.error(f"Error durante la ejecución: {exc}")

if "pausa_hitl" in st.session_state and "resultado_final" not in st.session_state:
    pausa_actual: EstadoPausaHITL = st.session_state["pausa_hitl"]
    st.divider()
    st.subheader("Paso 2 (Human-in-the-Loop): Elige el enfoque ganador")
    st.info(
        f"**Recomendación IA:** `{pausa_actual.seleccion_ia.id_idea_ganadora}` — "
        f"{pausa_actual.seleccion_ia.justificacion_seleccion}"
    )

    eval_por_id = {e.id_idea: e for e in pausa_actual.seleccion_ia.evaluaciones}
    cols = st.columns(len(pausa_actual.lluvia_ideas.ideas))
    for col, idea in zip(cols, pausa_actual.lluvia_ideas.ideas, strict=False):
        ev = eval_por_id.get(idea.id_idea)
        with col, st.container(border=True):
            st.markdown(f"### {idea.id_idea}: {idea.titulo_provisional}")
            if ev is not None:
                st.metric("Puntuación viabilidad", f"{ev.puntuacion_total} / 20")
                st.caption(
                    f"Tiempo: {ev.viabilidad_tiempo_aula}/5 | Inventario: {ev.ajuste_inventario}/5 | "
                    f"Creatividad: {ev.potencial_creativo}/5 | Currículo: {ev.alineacion_curricular}/5"
                )
            st.markdown(f"**Enfoque:** {idea.enfoque_metodologico}")
            st.markdown(f"**Repertorio:** {', '.join(idea.repertorio_y_obras)}")
            st.markdown(f"**Producto:** {idea.producto_final_propuesto}")
            st.caption(f"Riesgo a vigilar: {idea.riesgos_aula}")

    opciones_id = [i.id_idea for i in pausa_actual.lluvia_ideas.ideas]
    indice_rec = (
        opciones_id.index(pausa_actual.seleccion_ia.id_idea_ganadora)
        if pausa_actual.seleccion_ia.id_idea_ganadora in opciones_id
        else 0
    )
    with st.form("formulario_hitl"):
        id_elegida = st.radio(
            "¿Qué idea quieres desarrollar en sesiones, DUA, rúbricas y Guía del Alumnado?",
            options=opciones_id,
            index=indice_rec,
            horizontal=True,
        )
        notas_docente = st.text_area(
            "Notas o ajustes opcionales para el Diseñador de Sesiones",
            placeholder="Ej.: Quiero asegurar que aparezca Barbara Strozzi y usar solo 5 grupos.",
        )
        confirmar = st.form_submit_button(
            "2. Confirmar idea y generar SdA completa",
            type="primary",
        )

    if confirmar:
        try:
            runner_activo: LangGraphComiteRunner = st.session_state["runner"]
            decision = DecisionHumanaIdea(
                id_idea_elegida=id_elegida,
                notas_docente=notas_docente.strip(),
            )
            with st.spinner("Ejecutando especialistas en paralelo, Inspección y Editor de Alumnado..."):
                st.session_state["resultado_final"] = runner_activo.reanudar_con_decision_humana(
                    thread_id=pausa_actual.thread_id,
                    decision=decision,
                )
            st.rerun()
        except Exception as exc:  # noqa: BLE001
            st.error(f"Error al reanudar el grafo: {exc}")

if "resultado_final" in st.session_state:
    st.divider()
    _mostrar_resultado_final("resultado_final")