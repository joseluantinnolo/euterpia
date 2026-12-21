import os
import tempfile
from pathlib import Path

import streamlit as st
from dotenv import load_dotenv

from application.ports.ai_port import AIAssistantPort
from application.use_cases.generar_sda import ResultadoGeneracionSdA
from domain.models.perfil_aula import (
    DesgloseDiversidad,
    PerfilAula,
    detectar_posible_dato_personal,
)
from domain.models.sda import ContextoCentro
from domain.models.submodelos import DecisionHumanaIdea
from infrastructure.ai.gemini_ai_adapter import GeminiAIAdapter
from infrastructure.ai.langchain_gemini_adapter import LangChainGeminiAdapter
from infrastructure.ai.mock_ai_adapter import MockAIAdapter
from infrastructure.exporters.presentation_mapper import construir_contexto_editorial
from infrastructure.exporters.zip_package_exporter import ZipPackageExporter
from infrastructure.ingestion.pdf_rag_adapter import LocalPdfRagAdapter
from infrastructure.orchestration.langgraph_runner import (
    EstadoPausaHITL,
    LangGraphComiteRunner,
)
from infrastructure.persistence.perfiles_aula_repo import (
    PerfilesAulaRepository,
    slugify_perfil,
)
from interface.presets_musica_3eso import (
    ATAJOS_TEMARIO_3ESO,
    INVENTARIO_BASE_MUSICA,
    aplicar_modo_sin_pantallas,
)

load_dotenv()

RAIZ = Path(__file__).resolve().parents[2]
RUTA_CURRICULO = RAIZ / "data" / "curriculos" / "madrid_eso_3_musica_65_2022.json"
REPO_PERFILES = PerfilesAulaRepository(RAIZ / "data" / "perfiles_aula")

st.set_page_config(page_title="EuterpIA - SdA Música 3º ESO", layout="wide")
st.title("EuterpIA: Generador de Situaciones de Aprendizaje")
st.caption("Música 3º ESO — Comunidad de Madrid (Decreto 65/2022, Plan IncluYO y Decreto 64/2025)")


def _cargar_perfil_en_estado(perfil: PerfilAula) -> None:
    st.session_state["nombre_grupo"] = perfil.nombre_grupo
    st.session_state["nombre_centro"] = perfil.nombre_centro
    st.session_state["num_alumnos"] = perfil.num_alumnos
    st.session_state["chips_inventario"] = [
        item for item in perfil.instrumental_disponible if item in INVENTARIO_BASE_MUSICA
    ]
    st.session_state["recursos_extra"] = "\n".join(
        item for item in perfil.instrumental_disponible if item not in INVENTARIO_BASE_MUSICA
    )
    st.session_state["div_dea"] = perfil.diversidad.dea_dislexia
    st.session_state["div_tdah"] = perfil.diversidad.tdah
    st.session_state["div_aacc"] = perfil.diversidad.conservatorio_aacc
    st.session_state["div_motora"] = perfil.diversidad.barrera_motora_o_sensorial
    st.session_state["div_cultural"] = perfil.diversidad.alta_diversidad_cultural
    st.session_state["notas_grupo"] = perfil.notas_grupo_anonimas


if "nombre_centro" not in st.session_state:
    perfiles_iniciales = REPO_PERFILES.listar()
    _cargar_perfil_en_estado(
        perfiles_iniciales[0] if perfiles_iniciales else REPO_PERFILES.perfil_por_defecto()
    )
if "idea_o_tema" not in st.session_state:
    st.session_state["idea_o_tema"] = ATAJOS_TEMARIO_3ESO[
        "Tema 5 · Romanticismo y Nacionalismos (Chopin, Liszt, Wagner, Albéniz)"
    ]

# --- BARRA LATERAL: Motor + Gestor Mis Grupos ---
with st.sidebar:
    st.header("Modo de trabajo")
    modo_simple = st.radio(
        "Entorno de generación",
        options=["Modo Prueba (Demo sin clave)", "Modo IA (Gemini)"],
    )
    habilitar_hitl = st.toggle(
        "Elegir enfoque creativo antes de diseñar sesiones",
        value=True,
    )

    api_key = ""
    modelo_gemini = os.getenv("GEMINI_MODEL", "gemini-2.5-flash")
    motor_avanzado = "LangChain + Gemini (LangSmith EU)"
    max_iteraciones = 2

    if modo_simple == "Modo IA (Gemini)":
        api_key = st.text_input(
            "Clave API de Gemini",
            value=os.getenv("GEMINI_API_KEY", ""),
            type="password",
        )

    with st.expander("Opciones avanzadas"):
        motor_avanzado = st.selectbox(
            "Adaptador LLM",
            options=["LangChain + Gemini (LangSmith EU)", "Gemini SDK Directo"],
            index=0,
        )
        modelo_gemini = st.text_input("Modelo Gemini", value=modelo_gemini)
        max_iteraciones = st.slider(
            "Máx. rondas de corrección",
            min_value=1,
            max_value=3,
            value=2,
        )

    st.divider()
    st.header("Mis Grupos guardados")
    perfiles_guardados = REPO_PERFILES.listar()
    if perfiles_guardados:
        mapa_perfiles = {
            f"{p.nombre_grupo} ({p.num_alumnos} alum.)": p for p in perfiles_guardados
        }
        etiqueta_sel = st.selectbox("Cargar perfil de aula", options=list(mapa_perfiles.keys()))
        col_g1, col_g2 = st.columns(2)
        if col_g1.button("Cargar", use_container_width=True):
            _cargar_perfil_en_estado(mapa_perfiles[etiqueta_sel])
            st.toast(f"Perfil '{etiqueta_sel}' cargado.")
            st.rerun()
        if col_g2.button("Borrar", use_container_width=True):
            REPO_PERFILES.eliminar(mapa_perfiles[etiqueta_sel].id_perfil)
            st.toast("Perfil eliminado.")
            st.rerun()
    else:
        st.caption("Aún no tienes grupos guardados. Configura tu aula y pulsa 'Guardar grupo'.")

    st.info(
        "Privacidad desde el diseño (AEPD 2026): usa solo contadores anónimos; "
        "nunca introduzcas nombres reales del alumnado."
    )

# --- PASO 1: ENTRADA SIN FRICCIÓN ---
st.subheader("1. Configura tu aula y el tema")

c_top1, c_top2, c_top3, c_top4 = st.columns([1.4, 2, 1, 1])
with c_top1:
    nombre_grupo = st.text_input("Nombre del grupo", key="nombre_grupo")
with c_top2:
    nombre_centro = st.text_input("Nombre del centro", key="nombre_centro")
with c_top3:
    sesiones = st.slider("Sesiones", min_value=4, max_value=12, value=6)
with c_top4:
    num_alumnos = st.number_input(
        "N.º alumnos",
        min_value=5,
        max_value=45,
        step=1,
        key="num_alumnos",
    )

st.markdown("**Instrumental y recursos corporativos disponibles**")
seleccion_chips = st.pills(
    "Selecciona el equipamiento real de tu aula",
    options=INVENTARIO_BASE_MUSICA,
    selection_mode="multi",
    key="chips_inventario",
)
recursos_extra = st.text_input(
    "Otros recursos del centro (opcional, separados por coma)",
    key="recursos_extra",
    placeholder="Ej.: Guitarra española, Cajón flamenco",
)
modo_sin_pantallas = st.toggle(
    "Modo «Sin pantallas / Papel primero» (100% acústico y analógico, Decreto 64/2025)",
    value=False,
)

st.markdown("**Constructor guiado de diversidad (100% anónimo)**")
d1, d2, d3, d4, d5 = st.columns(5)
div_dea = d1.number_input("DEA / Dislexia", min_value=0, max_value=15, step=1, key="div_dea")
div_tdah = d2.number_input("TDAH", min_value=0, max_value=15, step=1, key="div_tdah")
div_aacc = d3.number_input("Conservatorio / AACC", min_value=0, max_value=15, step=1, key="div_aacc")
div_motora = d4.number_input(
    "Barrera motriz/sens.",
    min_value=0,
    max_value=10,
    step=1,
    key="div_motora",
)
div_cultural = d5.checkbox("Alta diversidad cultural", key="div_cultural")

notas_grupo = st.text_input(
    "Nota pedagógica breve del grupo (sin nombres propios)",
    key="notas_grupo",
    placeholder="Ej.: Grupo muy participativo en percusión; 1 alumno cursa 4º EE.PP. de Piano.",
)
alertas_privacidad = detectar_posible_dato_personal(notas_grupo)
for alerta in alertas_privacidad:
    st.warning(f"Aviso de privacidad (RGPD/AEPD): {alerta}")

instrumental_seleccionado = list(seleccion_chips) if seleccion_chips else []
for extra in [x.strip() for x in recursos_extra.replace("\n", ",").split(",") if x.strip()]:
    if extra not in instrumental_seleccionado:
        instrumental_seleccionado.append(extra)

perfil_actual = PerfilAula(
    id_perfil=slugify_perfil(f"{nombre_grupo}_{nombre_centro}"),
    nombre_grupo=nombre_grupo.strip() or "3º ESO",
    nombre_centro=nombre_centro.strip() or "IES Madrid",
    curso="3º ESO",
    num_alumnos=int(num_alumnos),
    instrumental_disponible=instrumental_seleccionado,
    diversidad=DesgloseDiversidad(
        dea_dislexia=int(div_dea),
        tdah=int(div_tdah),
        conservatorio_aacc=int(div_aacc),
        barrera_motora_o_sensorial=int(div_motora),
        alta_diversidad_cultural=bool(div_cultural),
    ),
    notas_grupo_anonimas=notas_grupo.strip(),
)

col_prev, col_save = st.columns([3.5, 1])
col_prev.caption(f"**Perfil anonimizado generado:** {perfil_actual.generar_perfil_anonimizado()}")
if col_save.button("Guardar grupo en Mis Grupos", use_container_width=True):
    REPO_PERFILES.guardar(perfil_actual)
    st.toast(f"Grupo '{perfil_actual.nombre_grupo}' guardado para todo el curso.")
    st.rerun()

st.divider()
st.markdown("**Temática, atajo del currículo de 3º ESO y libro de texto (RAG)**")
atajo_elegido = st.selectbox(
    "Atajo rápido de bloque temático (opcional)",
    options=list(ATAJOS_TEMARIO_3ESO.keys()),
    index=5,
)
if st.button("Aplicar atajo al campo de temática"):
    st.session_state["idea_o_tema"] = ATAJOS_TEMARIO_3ESO[atajo_elegido]
    st.rerun()

idea_o_tema = st.text_area(
    "Temática, obras de referencia o reto deseado",
    key="idea_o_tema",
    height=100,
)
pdf_temario = st.file_uploader(
    "Libro de texto o apuntes del tema en PDF (opcional para contextualizar con RAG)",
    type=["pdf"],
)

etiqueta_boton = (
    "1. Generar propuestas creativas y evaluar viabilidad"
    if habilitar_hitl
    else "Generar Situación de Aprendizaje completa"
)
enviar = st.button(
    etiqueta_boton,
    type="primary",
    disabled=bool(alertas_privacidad) or not idea_o_tema.strip(),
)


def _construir_ai_port() -> AIAssistantPort:
    if modo_simple == "Modo Prueba (Demo sin clave)":
        return MockAIAdapter(simular_error_inicial=True)
    if motor_avanzado == "Gemini SDK Directo":
        return GeminiAIAdapter(api_key=api_key, modelo=modelo_gemini)
    return LangChainGeminiAdapter(api_key=api_key, modelo=modelo_gemini)


def _renderizar_vista_previa_y_descarga(resultado: ResultadoGeneracionSdA) -> None:
    ctx = construir_contexto_editorial(resultado)
    st.success(f"Situación de Aprendizaje lista: {ctx['titulo']}")

    m1, m2, m3, m4 = st.columns(4)
    m1.metric("Dictamen normativo", ctx["dictamen"]["estado_texto"])
    m2.metric("Sesiones", f"{ctx['num_sesiones']} × 50 min")
    m3.metric("Criterios evaluados", len(ctx["criterios"]))
    m4.metric("Filas en Excel", f"{ctx['num_alumnos']} alumnos")

    tab_res, tab_ses, tab_rub, tab_alum, tab_traza = st.tabs(
        [
            "Resumen y Normativa",
            "Secuencia de Sesiones",
            "Rúbrica Criterial",
            "Guía del Alumnado",
            "Trazabilidad del Comité",
        ]
    )

    with tab_res:
        c1, c2 = st.columns(2)
        with c1:
            st.markdown(f"**Reto auténtico:** {ctx['reto_autentico']}")
            st.markdown(f"**Producto final:** {ctx['producto_final']}")
            st.markdown(f"**Rol simulado:** {ctx['rol_simulado']}")
            st.markdown(f"**Comprensión lectora (art. 4.3):** {ctx['comprension_lectora']}")
        with c2:
            st.markdown(f"**Objetivos de etapa:** `{ctx['objetivos_etapa']}`")
            st.markdown(f"**Competencias específicas:** `{ctx['competencias']}`")
            st.markdown(f"**Contenidos:** `{ctx['contenidos']}`")
            st.markdown(
                f"**Salvaguarda digital (Decreto 64/2025 / AEPD):** "
                f"Móviles: `{ctx['salvaguarda']['moviles']}` | "
                f"Deberes digitales casa: `{ctx['salvaguarda']['deberes_casa']}` | "
                f"Custodia EducaMadrid: `{ctx['salvaguarda']['educamadrid']}`"
            )
        if ctx["dictamen"]["advertencias_profesor"]:
            st.markdown("**Avisos del Inspector para el docente:**")
            for aviso in ctx["dictamen"]["advertencias_profesor"]:
                st.warning(aviso)

    with tab_ses:
        for ses in ctx["sesiones"]:
            with st.expander(
                f"Sesión {ses['numero']}: {ses['titulo']} ({ses['fase']})",
                expanded=(ses["numero"] == 1),
            ):
                st.caption(
                    f"Duración: {ses['duracion']} min (montaje/recogida: {ses['montaje']} min) | "
                    f"Agrupamiento: {ses['agrupamientos']} | Recursos: {ses['recursos']}"
                )
                for act in ses["actividades"]:
                    st.markdown(f"- {act}")

    with tab_rub:
        filas_rub = [
            {
                "Criterio": c["codigo"],
                "CE": c["ce_padre"],
                "Peso": c["ponderacion"],
                "Instrumento": f"{c['instrumento']} ({c['tipo_instrumento']})",
                "Adquirido (7-8)": c["adquirido"],
                "Avanzado (9-10)": c["avanzado"],
            }
            for c in ctx["criterios"]
        ]
        st.dataframe(filas_rub, use_container_width=True, hide_index=True)

    with tab_alum:
        alum = ctx["alumnado"]
        st.subheader(alum["titulo_cercano"])
        st.info(f"**Misión:** {alum['mision_equipo']}\n\n**Entrega:** {alum['producto_a_entregar']}")
        col_r, col_c = st.columns(2)
        with col_r:
            st.markdown("**Roles del equipo**")
            st.dataframe(alum["tabla_roles"], use_container_width=True, hide_index=True)
        with col_c:
            st.markdown("**Guion sonoro (Cue Sheet)**")
            st.dataframe(
                alum["guion_trabajo_cue_sheet"],
                use_container_width=True,
                hide_index=True,
            )

    with tab_traza:
        if ctx["ideas_hitl"]:
            st.markdown("**Opciones evaluadas en la fase creativa (HITL):**")
            st.dataframe(ctx["ideas_hitl"], use_container_width=True, hide_index=True)
        for traza in ctx["trazas"]:
            st.markdown(f"- **{traza['agente']}:** {traza['resumen']}")
            for err in traza["errores_detectados"]:
                st.caption(f"  Incidencia detectada: {err}")

    st.divider()
    st.subheader("Supervisión humana antes de exportar (RGPD / AEPD / RIA)")
    chk1 = st.checkbox(
        "He verificado la disponibilidad real del instrumental y equipos corporativos en el centro.",
        key="chk_instrumental",
    )
    chk2 = st.checkbox(
        "Confirmo que las evidencias/grabaciones evaluables se custodiarán solo en EducaMadrid "
        "y sin uso de móviles personales.",
        key="chk_privacidad",
    )
    chk3 = st.checkbox(
        "He revisado las medidas DUA y adaptaciones NEAE para adecuarlas a mi grupo real.",
        key="chk_dua",
    )

    if chk1 and chk2 and chk3:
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
    else:
        st.caption(
            "Marca las 3 casillas de supervisión docente para habilitar la descarga del paquete .zip."
        )


if enviar:
    st.session_state.pop("resultado_final", None)
    st.session_state.pop("pausa_hitl", None)

    instrumental_final, tema_final = aplicar_modo_sin_pantallas(
        instrumental=perfil_actual.instrumental_disponible,
        idea_o_tema=idea_o_tema,
        sin_pantallas=modo_sin_pantallas,
    )
    contexto = ContextoCentro(
        nombre_centro=perfil_actual.nombre_centro,
        curso=perfil_actual.curso,
        comunidad_autonoma="Comunidad de Madrid",
        sesiones_disponibles=sesiones,
        num_alumnos=perfil_actual.num_alumnos,
        instrumental_disponible=instrumental_final,
        perfil_alumnado_anonimizado=perfil_actual.generar_perfil_anonimizado(),
        tiene_alumnado_neae=perfil_actual.diversidad.tiene_neae(),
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
            max_iteraciones=max_iteraciones,
        )
        st.session_state["runner"] = runner

        if habilitar_hitl:
            with st.spinner("Generando lluvia de ideas y evaluando viabilidad de aula..."):
                pausa = runner.iniciar_ideacion_hitl(contexto=contexto, idea_o_tema=tema_final)
            st.session_state["pausa_hitl"] = pausa
        else:
            with st.spinner("Ejecutando comité multi-agente completo..."):
                st.session_state["resultado_final"] = runner.ejecutar_automatico(
                    contexto=contexto,
                    idea_o_tema=tema_final,
                )
    except Exception as exc:  # noqa: BLE001
        st.error(f"Error durante la ejecución: {exc}")

if "pausa_hitl" in st.session_state and "resultado_final" not in st.session_state:
    pausa_actual: EstadoPausaHITL = st.session_state["pausa_hitl"]
    st.divider()
    st.subheader("2. Supervisión Docente: Elige el enfoque ganador")
    st.info(
        f"**Recomendación de la IA:** `{pausa_actual.seleccion_ia.id_idea_ganadora}` — "
        f"{pausa_actual.seleccion_ia.justificacion_seleccion}"
    )

    eval_por_id = {e.id_idea: e for e in pausa_actual.seleccion_ia.evaluaciones}
    cols = st.columns(len(pausa_actual.lluvia_ideas.ideas))
    for col, idea in zip(cols, pausa_actual.lluvia_ideas.ideas, strict=False):
        ev = eval_por_id.get(idea.id_idea)
        with col, st.container(border=True):
            st.markdown(f"### {idea.id_idea}: {idea.titulo_provisional}")
            if ev is not None:
                st.metric("Viabilidad de aula", f"{ev.puntuacion_total} / 20")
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
            "¿Qué propuesta quieres desarrollar en sesiones, DUA, rúbricas y Guía del Alumnado?",
            options=opciones_id,
            index=indice_rec,
            horizontal=True,
        )
        notas_docente = st.text_area(
            "Notas o ajustes opcionales para el Diseñador de Sesiones",
            placeholder="Ej.: Quiero asegurar que el alumno de piano acompañe la base armónica.",
        )
        confirmar = st.form_submit_button(
            "Confirmar propuesta y generar SdA completa",
            type="primary",
        )

    if confirmar:
        try:
            runner_activo: LangGraphComiteRunner = st.session_state["runner"]
            decision = DecisionHumanaIdea(
                id_idea_elegida=id_elegida,
                notas_docente=notas_docente.strip(),
            )
            with st.spinner("Diseñando sesiones, DUA, evaluación, auditoría y Guía del Alumnado..."):
                st.session_state["resultado_final"] = runner_activo.reanudar_con_decision_humana(
                    thread_id=pausa_actual.thread_id,
                    decision=decision,
                )
            st.rerun()
        except Exception as exc:  # noqa: BLE001
            st.error(f"Error al reanudar el grafo: {exc}")

if "resultado_final" in st.session_state:
    st.divider()
    _renderizar_vista_previa_y_descarga(st.session_state["resultado_final"])