import logging
import os
import sys
import tempfile
from pathlib import Path

logger = logging.getLogger(__name__)

_SRC_DIR = str(Path(__file__).resolve().parents[1])
if _SRC_DIR not in sys.path:
    sys.path.insert(0, _SRC_DIR)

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
from domain.models.submodelos import DecisionHumanaIdea, EntradaCueSheet, RolEquipoAlumnado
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
from infrastructure.persistence.biblioteca_sda_repo import BibliotecaSdaRepository
from infrastructure.persistence.perfiles_aula_repo import (
    PerfilesAulaRepository,
    slugify_perfil,
)
from interface.presets_musica_3eso import (
    ATAJOS_TEMARIO_3ESO,
    CHIPS_AJUSTE_DOCENTE,
    FILTROS_REGENERACION_IDEAS,
    INVENTARIO_BASE_MUSICA,
    aplicar_modo_sin_pantallas,
    construir_notas_hitl,
    construir_prompt_regeneracion,
)

load_dotenv()

RAIZ = Path(__file__).resolve().parents[2]
RUTA_CURRICULO = RAIZ / "data" / "curriculos" / "madrid_eso_3_musica_65_2022.json"
REPO_PERFILES = PerfilesAulaRepository(RAIZ / "data" / "perfiles_aula")
REPO_BIBLIOTECA = BibliotecaSdaRepository(RAIZ / "data" / "biblioteca_sda")
PALETAS_CENTRO: dict[str, str] = {
    "Azul marino institucional": "#1B365D",
    "Burdeos conservatorio": "#7F1D1D",
    "Verde botella": "#14532D",
    "Grafito moderno": "#334155",
}

st.set_page_config(page_title="EuterpIA - SdA Música 3º ESO", layout="wide")
st.title("EuterpIA: Generador de Situaciones de Aprendizaje")
st.caption("Música 3º ESO — Comunidad de Madrid (Decreto 65/2022, Plan IncluYO y Decreto 64/2025)")

def _leer_secreto(clave: str, defecto: str = "") -> str:
    valor_env = os.getenv(clave)
    if valor_env:
        return valor_env
    try:
        if clave in st.secrets:
            return str(st.secrets[clave])
    except Exception as exc:  # noqa: BLE001
        logger.debug("No se pudo leer '%s' desde st.secrets: %s", clave, exc)
    return defecto
    


# Propaga secretos de LangSmith/Gemini a os.environ para LangChain en Streamlit Cloud
for _clave_env in (
    "GEMINI_API_KEY",
    "LANGSMITH_TRACING",
    "LANGSMITH_ENDPOINT",
    "LANGSMITH_API_KEY",
    "LANGSMITH_PROJECT",
):
    _val = _leer_secreto(_clave_env)
    if _val and not os.getenv(_clave_env):
        os.environ[_clave_env] = _val

# Puerta de acceso sencilla para pruebas privadas (solo se activa si existe APP_PASSWORD)
_password_app = _leer_secreto("APP_PASSWORD")
if _password_app and not st.session_state.get("autenticado_euterpia", False):
    st.title("EuterpIA — Acceso a pruebas docentes")
    st.caption("Introduce la clave de acceso compartida para iniciar la prueba piloto.")
    clave_intro = st.text_input("Contraseña de acceso", type="password")
    if st.button("Entrar", type="primary"):
        if clave_intro == _password_app:
            st.session_state["autenticado_euterpia"] = True
            st.rerun()
        else:
            st.error("Contraseña incorrecta.")
    st.stop()


def _cargar_perfil_en_estado(perfil: PerfilAula) -> None:
    st.session_state["nombre_grupo"] = perfil.nombre_grupo
    st.session_state["nombre_centro"] = perfil.nombre_centro
    st.session_state["num_alumnos"] = perfil.num_alumnos
    st.session_state["chips_inventario"] = [
        item for item in perfil.instrumental_disponible if item in INVENTARIO_BASE_MUSICA
    ]
    st.session_state["recursos_extra"] = ", ".join(
        item for item in perfil.instrumental_disponible if item not in INVENTARIO_BASE_MUSICA
    )
    st.session_state["div_dea"] = perfil.diversidad.dea_dislexia
    st.session_state["div_tdah"] = perfil.diversidad.tdah
    st.session_state["div_aacc"] = perfil.diversidad.conservatorio_aacc
    st.session_state["div_motora"] = perfil.diversidad.barrera_motora_o_sensorial
    st.session_state["div_cultural"] = perfil.diversidad.alta_diversidad_cultural
    st.session_state["notas_grupo"] = perfil.notas_grupo_anonimas


def _inicializar_estado() -> None:
    if "paso_actual" not in st.session_state:
        st.session_state["paso_actual"] = 1
    if "nombre_centro" not in st.session_state:
        perfiles = REPO_PERFILES.listar()
        _cargar_perfil_en_estado(perfiles[0] if perfiles else REPO_PERFILES.perfil_por_defecto())
    if "idea_o_tema" not in st.session_state:
        st.session_state["idea_o_tema"] = ATAJOS_TEMARIO_3ESO[
            "Tema 5 · Romanticismo y Nacionalismos (Chopin, Liszt, Wagner, Albéniz)"
        ]
    if "sesiones_sel" not in st.session_state:
        st.session_state["sesiones_sel"] = 6
    if "modo_sin_pantallas" not in st.session_state:
        st.session_state["modo_sin_pantallas"] = False
    if "titulos_descartados" not in st.session_state:
        st.session_state["titulos_descartados"] = []


_inicializar_estado()


def _renderizar_barra_pasos(paso_actual: int) -> None:
    etiquetas = [
        (1, "1. Aula y Tema"),
        (2, "2. Elegir Idea"),
        (3, "3. Revisar y Afinar"),
        (4, "4. Descargar"),
    ]
    cols = st.columns(4)
    for col, (num, texto) in zip(cols, etiquetas, strict=False):
        if num == paso_actual:
            col.info(f"**{texto}**")
        elif num < paso_actual:
            col.success(f"✓ {texto}")
        else:
            col.markdown(f"<div style='padding:0.6rem;color:#64748b;'>{texto}</div>", unsafe_allow_html=True)
    st.divider()


# --- BARRA LATERAL ---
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
        api_key_servidor = _leer_secreto("GEMINI_API_KEY")
        if modo_simple == "Modo IA (Gemini)":
         if api_key_servidor:
            api_key = api_key_servidor
            st.success("Motor IA listo para pruebas.")
        else:
            api_key = st.text_input("Clave API de Gemini", value="", type="password")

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
        st.caption("Guarda tu grupo en el Paso 1 para reutilizarlo todo el curso.")

    if st.session_state["paso_actual"] > 1:
        st.divider()
        if st.button("Empezar una nueva SdA", use_container_width=True):
            for clave in ("pausa_hitl", "resultado_final", "contexto_activo", "tema_activo"):
                st.session_state.pop(clave, None)
            st.session_state["titulos_descartados"] = []
            st.session_state["paso_actual"] = 1
            st.rerun()

    st.info(
        "Privacidad desde el diseño (AEPD 2026): usa solo contadores anónimos; "
        "nunca introduzcas nombres reales del alumnado."
    )

    st.divider()
    st.header("Biblioteca (Mis SdA)")
    sdas_guardadas = REPO_BIBLIOTECA.listar_resumenes()
    if sdas_guardadas:
        mapa_sdas = {f"{s.titulo[:32]} ({s.sesiones} ses.)": s for s in sdas_guardadas}
        sda_sel = st.selectbox("Reabrir SdA guardada", options=list(mapa_sdas.keys()))
        col_b1, col_b2 = st.columns(2)
        if col_b1.button("Abrir", use_container_width=True):
            st.session_state["resultado_final"] = REPO_BIBLIOTECA.cargar(
                mapa_sdas[sda_sel].id_archivo
            )
            st.session_state["paso_actual"] = 3
            st.toast("SdA cargada en Revisión.")
            st.rerun()
        if col_b2.button("Eliminar", use_container_width=True):
            REPO_BIBLIOTECA.eliminar(mapa_sdas[sda_sel].id_archivo)
            st.toast("SdA eliminada de la biblioteca.")
            st.rerun()

        with st.expander("Mapa de cobertura del curso"):
            cob = REPO_BIBLIOTECA.calcular_cobertura_curso()
            st.caption("Veces trabajadas en tus SdA guardadas:")
            for ce, veces in cob["competencias"].items():
                st.markdown(f"- **{ce}:** {veces} SdA")
            if cob["contenidos"]:
                st.caption(f"Contenidos cubiertos: {', '.join(cob['contenidos'].keys())}")
    else:
        st.caption("Guarda tus SdA en el Paso 4 para reutilizarlas y ver la cobertura del curso.")


def _construir_ai_port() -> AIAssistantPort:
    if modo_simple == "Modo Prueba (Demo sin clave)":
        return MockAIAdapter(simular_error_inicial=True)
    if motor_avanzado == "Gemini SDK Directo":
        return GeminiAIAdapter(api_key=api_key, modelo=modelo_gemini)
    return LangChainGeminiAdapter(api_key=api_key, modelo=modelo_gemini)


_renderizar_barra_pasos(st.session_state["paso_actual"])


# ==============================================================================
# PASO 1: AULA Y TEMA
# ==============================================================================
if st.session_state["paso_actual"] == 1:
    st.subheader("Configura tu aula y el tema")

    c1, c2, c3, c4 = st.columns([1.4, 2, 1, 1])
    with c1:
        nombre_grupo = st.text_input("Nombre del grupo", key="nombre_grupo")
    with c2:
        nombre_centro = st.text_input("Nombre del centro", key="nombre_centro")
    with c3:
        sesiones = st.slider("Sesiones", min_value=4, max_value=12, key="sesiones_sel")
    with c4:
        num_alumnos = st.number_input(
            "N.º alumnos", min_value=5, max_value=45, step=1, key="num_alumnos"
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
        key="modo_sin_pantallas",
    )

    st.markdown("**Constructor guiado de diversidad (100% anónimo)**")
    d1, d2, d3, d4, d5 = st.columns(5)
    div_dea = d1.number_input("DEA / Dislexia", min_value=0, max_value=15, step=1, key="div_dea")
    div_tdah = d2.number_input("TDAH", min_value=0, max_value=15, step=1, key="div_tdah")
    div_aacc = d3.number_input(
        "Conservatorio / AACC", min_value=0, max_value=15, step=1, key="div_aacc"
    )
    div_motora = d4.number_input(
        "Barrera motriz/sens.", min_value=0, max_value=10, step=1, key="div_motora"
    )
    div_cultural = d5.checkbox("Alta diversidad cultural", key="div_cultural")

    notas_grupo = st.text_input(
        "Nota pedagógica breve del grupo (sin nombres propios)",
        key="notas_grupo",
        placeholder="Ej.: 1 alumno cursa 4º EE.PP. de Piano en Conservatorio.",
    )
    alertas_privacidad = detectar_posible_dato_personal(notas_grupo)
    for alerta in alertas_privacidad:
        st.warning(f"Aviso de privacidad (RGPD/AEPD): {alerta}")

    instrumental_sel = list(seleccion_chips) if seleccion_chips else []
    for extra in [x.strip() for x in recursos_extra.replace("\n", ",").split(",") if x.strip()]:
        if extra not in instrumental_sel:
            instrumental_sel.append(extra)

    perfil_actual = PerfilAula(
        id_perfil=slugify_perfil(f"{nombre_grupo}_{nombre_centro}"),
        nombre_grupo=nombre_grupo.strip() or "3º ESO",
        nombre_centro=nombre_centro.strip() or "IES Madrid",
        curso="3º ESO",
        num_alumnos=int(num_alumnos),
        instrumental_disponible=instrumental_sel,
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
    col_prev.caption(
        f"**Perfil anonimizado generado:** {perfil_actual.generar_perfil_anonimizado()}"
    )
    if col_save.button("Guardar grupo en Mis Grupos", use_container_width=True):
        REPO_PERFILES.guardar(perfil_actual)
        st.toast(f"Grupo '{perfil_actual.nombre_grupo}' guardado.")
        st.rerun()

    st.divider()
    st.markdown("**Temática, atajo del currículo de 3º ESO y libro de texto (RAG)**")
    col_at1, col_at2 = st.columns([3.5, 1])
    atajo_elegido = col_at1.selectbox(
        "Atajo rápido de bloque temático (opcional)",
        options=list(ATAJOS_TEMARIO_3ESO.keys()),
        index=5,
    )
    if col_at2.button("Aplicar atajo", use_container_width=True):
        st.session_state["idea_o_tema"] = ATAJOS_TEMARIO_3ESO[atajo_elegido]
        st.rerun()

    idea_o_tema = st.text_area("Temática, obras de referencia o reto deseado", key="idea_o_tema", height=95)
    pdf_temario = st.file_uploader(
        "Libro de texto o apuntes del tema en PDF (opcional para RAG)", type=["pdf"]
    )

    etiqueta_btn = (
        "Siguiente: Generar propuestas creativas →"
        if habilitar_hitl
        else "Generar Situación de Aprendizaje completa →"
    )
    if st.button(
        etiqueta_btn,
        type="primary",
        disabled=bool(alertas_privacidad) or not idea_o_tema.strip(),
    ):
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
            with st.status("Poniendo en marcha el Comité Multi-Agente...", expanded=True) as status:
                rag = LocalPdfRagAdapter()
                if pdf_temario is not None:
                    st.write("Indexando libro de texto PDF para recuperación RAG...")
                    with tempfile.TemporaryDirectory() as tmp_dir:
                        ruta_pdf = Path(tmp_dir) / pdf_temario.name
                        ruta_pdf.write_bytes(pdf_temario.getvalue())
                        n_frags = rag.indexar_pdf(ruta_pdf)
                    st.write(f"✓ PDF indexado en {n_frags} fragmentos.")

                runner = LangGraphComiteRunner(
                    ai_port=_construir_ai_port(),
                    knowledge_port=rag,
                    ruta_curriculo=RUTA_CURRICULO,
                    max_iteraciones=max_iteraciones,
                )
                st.session_state["runner"] = runner
                st.session_state["contexto_activo"] = contexto
                st.session_state["tema_activo"] = tema_final
                st.session_state["titulos_descartados"] = []

                if habilitar_hitl:
                    st.write("Ideador Creativo generando 3-4 enfoques divergentes...")
                    st.write("Evaluador de Viabilidad puntuando tiempos, inventario y currículo...")
                    pausa = runner.iniciar_ideacion_hitl(contexto=contexto, idea_o_tema=tema_final)
                    st.session_state["pausa_hitl"] = pausa
                    st.session_state["paso_actual"] = 2
                    status.update(label="Propuestas listas para supervisión docente", state="complete")
                else:
                    st.write("Ejecutando flujo completo (Ideación → Sesiones → DUA/Eval → Inspector → Guía)...")
                    res = runner.ejecutar_automatico(contexto=contexto, idea_o_tema=tema_final)
                    st.session_state["resultado_final"] = res
                    st.session_state["paso_actual"] = 3
                    status.update(label="Situación de Aprendizaje generada y auditada", state="complete")
            st.rerun()
        except Exception as exc:  # noqa: BLE001
            st.error(f"Error durante la ejecución: {exc}")


# ==============================================================================
# PASO 2: ELEGIR IDEA (HITL AVANZADO)
# ==============================================================================
elif st.session_state["paso_actual"] == 2 and "pausa_hitl" in st.session_state:
    pausa_actual: EstadoPausaHITL = st.session_state["pausa_hitl"]
    st.subheader("Supervisión Docente: Elige o combina tu enfoque ganador")

    st.info(
        f"**Recomendación de la IA:** `{pausa_actual.seleccion_ia.id_idea_ganadora}` — "
        f"{pausa_actual.seleccion_ia.justificacion_seleccion}"
    )

    eval_por_id = {e.id_idea: e for e in pausa_actual.seleccion_ia.evaluaciones}
    ideas = pausa_actual.lluvia_ideas.ideas
    cols = st.columns(len(ideas))
    for col, idea in zip(cols, ideas, strict=False):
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

    # Bloque de regeneración rápida ("Dame otras 3 ideas")
    with st.expander("¿Ninguna te convence del todo? Pedir otras 3 ideas distintas"):
        col_f1, col_f2 = st.columns([3, 1.3])
        filtro_sel = col_f1.selectbox(
            "Filtro de enfoque para la nueva ronda",
            options=list(FILTROS_REGENERACION_IDEAS.keys()),
        )
        if col_f2.button("Dame otras 3 ideas", use_container_width=True):
            try:
                runner_activo: LangGraphComiteRunner = st.session_state["runner"]
                descartados: list[str] = st.session_state.get("titulos_descartados", [])
                descartados.extend(i.titulo_provisional for i in ideas)
                st.session_state["titulos_descartados"] = descartados

                prompt_regen = construir_prompt_regeneracion(
                    tema_base=st.session_state["tema_activo"],
                    titulos_descartados=descartados,
                    filtro_elegido=filtro_sel,
                )
                with st.status("Generando nuevos enfoques creativos...", expanded=True) as status:
                    nueva_pausa = runner_activo.iniciar_ideacion_hitl(
                        contexto=st.session_state["contexto_activo"],
                        idea_o_tema=prompt_regen,
                    )
                    st.session_state["pausa_hitl"] = nueva_pausa
                    status.update(label="Nuevas propuestas generadas", state="complete")
                st.rerun()
            except Exception as exc:  # noqa: BLE001
                st.error(f"Error al regenerar ideas: {exc}")

    st.divider()
    opciones_id = [i.id_idea for i in ideas]
    mapa_ideas = {i.id_idea: i for i in ideas}
    indice_rec = (
        opciones_id.index(pausa_actual.seleccion_ia.id_idea_ganadora)
        if pausa_actual.seleccion_ia.id_idea_ganadora in opciones_id
        else 0
    )

    col_sel1, col_sel2 = st.columns([1.2, 1.8])
    with col_sel1:
        id_elegida = st.radio(
            "Propuesta principal a desarrollar",
            options=opciones_id,
            index=indice_rec,
            horizontal=True,
        )
    with col_sel2:
        opciones_hibridas = ["Ninguna (solo la propuesta principal)"] + [
            f"{i.id_idea}: {i.titulo_provisional}" for i in ideas if i.id_idea != id_elegida
        ]
        hibrida_sel = st.selectbox(
            "Hibridación opcional (rescatar repertorio de otra idea)",
            options=opciones_hibridas,
        )

    chips_ajuste = st.pills(
        "Ajustes rápidos opcionales para el Diseñador de Sesiones",
        options=CHIPS_AJUSTE_DOCENTE,
        selection_mode="multi",
    )
    notas_libres = st.text_area(
        "Notas adicionales del docente (opcional)",
        placeholder="Ej.: Quiero asegurar que el alumno de piano acompañe la base armónica.",
        height=80,
    )

    col_nav1, col_nav2 = st.columns([1, 2])
    if col_nav1.button("← Volver a Aula y Tema", use_container_width=True):
        st.session_state["paso_actual"] = 1
        st.rerun()

    if col_nav2.button(
        "Confirmar propuesta y diseñar SdA completa →",
        type="primary",
        use_container_width=True,
    ):
        try:
            titulo_hib: str | None = None
            repertorio_hib: list[str] = []
            if hibrida_sel != "Ninguna (solo la propuesta principal)":
                id_hib = hibrida_sel.split(":", 1)[0].strip()
                if id_hib in mapa_ideas:
                    titulo_hib = mapa_ideas[id_hib].titulo_provisional
                    repertorio_hib = mapa_ideas[id_hib].repertorio_y_obras

            notas_combinadas = construir_notas_hitl(
                titulo_idea_hibrida=titulo_hib,
                repertorio_idea_hibrida=repertorio_hib,
                chips_seleccionados=list(chips_ajuste) if chips_ajuste else [],
                notas_libres=notas_libres,
            )
            decision = DecisionHumanaIdea(
                id_idea_elegida=id_elegida,
                notas_docente=notas_combinadas,
            )
            runner_activo = st.session_state["runner"]
            with st.status("Diseñando y auditando la Situación de Aprendizaje...", expanded=True) as status:
                st.write("1/5 Diseñador de Sesiones estructurando tiempos y agrupamientos...")
                st.write("2/5 Especialista DUA y Especialista Evaluación trabajando en paralelo...")
                st.write("3/5 Ensamblador Determinista verificando invariantes curriculares...")
                st.write("4/5 Consejo de Inspectores auditando normativa de Madrid y AEPD 2026...")
                st.write("5/5 Editor de Alumnado redactando Guía de Aula y Cue Sheet...")
                resultado = runner_activo.reanudar_con_decision_humana(
                    thread_id=pausa_actual.thread_id,
                    decision=decision,
                )
                st.session_state["resultado_final"] = resultado
                st.session_state["paso_actual"] = 3
                status.update(label="Situación de Aprendizaje auditada y lista", state="complete")
            st.rerun()
        except Exception as exc:  # noqa: BLE001
            st.error(f"Error al reanudar el grafo: {exc}")


# ==============================================================================
# PASO 3: REVISAR Y AFINAR
# ==============================================================================
elif st.session_state["paso_actual"] == 3 and "resultado_final" in st.session_state:
    resultado_actual: ResultadoGeneracionSdA = st.session_state["resultado_final"]
    ctx = construir_contexto_editorial(resultado_actual)
    st.subheader(f"Revisión pedagógica: {ctx['titulo']}")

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
        s1, s2, s3, s4 = st.columns(4)
        if ctx["dictamen"]["aprobado"]:
            s1.success("**Decreto 65/2022**\nCurrículo y CEs alineados")
        else:
            s1.warning("**Decreto 65/2022**\nRevisar incidencias")
        s2.success(
            f"**Plan IncluYO**\n{len(ctx['medidas_dua'])} DUA · {len(ctx['adaptaciones_neae'])} NEAE"
        )
        s3.success(
            f"**Decreto 64/2025**\nMóviles: {ctx['salvaguarda']['moviles']} · Casa: {ctx['salvaguarda']['deberes_casa']}"
        )
        s4.success(
            f"**AEPD 2026**\nEducaMadrid: {ctx['salvaguarda']['educamadrid']}"
        )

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
            st.markdown(f"**Uso digital aula:** {ctx['salvaguarda']['uso_dispositivos']}")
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
        st.caption("Puedes ajustar pesos e instrumentos en directo (0 tokens); los pesos deben sumar 100 %.")
        filas_editables = [
            {
                "Criterio": c.codigo,
                "CE": c.competencia_especifica_padre,
                "Peso (%)": float(c.ponderacion),
                "Instrumento": c.nombre_instrumento,
                "Adquirido (7-8)": c.rubrica_niveles.adquirido,
            }
            for c in resultado_actual.sda.criterios_evaluacion
        ]
        editadas_rub = st.data_editor(
            filas_editables,
            disabled=["Criterio", "CE"],
            use_container_width=True,
            hide_index=True,
            key="editor_rubrica",
        )
        pesos = [float(str(f["Peso (%)"])) for f in editadas_rub]
        suma_pesos = round(sum(pesos, 0.0), 2)
        if abs(suma_pesos - 100.0) <= 0.01:
            if st.button("Aplicar cambios a Rúbrica y Excel (0 tokens)"):
                for crit, fila in zip(
                    resultado_actual.sda.criterios_evaluacion, editadas_rub, strict=False
                ):
                    crit.ponderacion = float(str(fila["Peso (%)"]))
                    crit.nombre_instrumento = str(fila["Instrumento"])
                    crit.rubrica_niveles.adquirido = str(fila["Adquirido (7-8)"])
                st.toast("Rúbrica actualizada (se reflejará en PDF y Excel).")
                st.rerun()
        else:
            st.error(f"Las ponderaciones suman {suma_pesos:.1f} % (deben sumar exactamente 100 %).")

    with tab_alum:
        alum = ctx["alumnado"]
        st.subheader(alum["titulo_cercano"])
        st.info(f"**Misión:** {alum['mision_equipo']}\n\n**Entrega:** {alum['producto_a_entregar']}")
        col_r, col_c = st.columns(2)
        with col_r:
            st.markdown("**Roles del equipo (editable)**")
            roles_edit = st.data_editor(
                alum["tabla_roles"], use_container_width=True, hide_index=True, key="ed_roles"
            )
        with col_c:
            st.markdown("**Guion sonoro / Cue Sheet (editable)**")
            cue_edit = st.data_editor(
                alum["guion_trabajo_cue_sheet"],
                use_container_width=True,
                hide_index=True,
                key="ed_cue",
            )
        if resultado_actual.material_alumnado is not None and st.button(
            "Aplicar cambios a la Guía del Alumnado (0 tokens)"
        ):
            resultado_actual.material_alumnado.tabla_roles = [
                RolEquipoAlumnado.model_validate(r) for r in roles_edit
            ]
            resultado_actual.material_alumnado.guion_trabajo_cue_sheet = [
                EntradaCueSheet.model_validate(e) for e in cue_edit
            ]
            st.toast("Guía del Alumnado actualizada para el Word.")
            st.rerun()

    with tab_traza:
        if ctx["ideas_hitl"]:
            st.markdown("**Opciones evaluadas en la fase creativa (HITL):**")
            st.dataframe(ctx["ideas_hitl"], use_container_width=True, hide_index=True)
        for traza in ctx["trazas"]:
            st.markdown(f"- **{traza['agente']}:** {traza['resumen']}")
            for err in traza["errores_detectados"]:
                st.caption(f"  Incidencia detectada: {err}")

    st.divider()
    col_b1, col_b2 = st.columns([1, 2])
    if "pausa_hitl" in st.session_state:
        if col_b1.button("← Volver a elegir otra idea", use_container_width=True):
            st.session_state["paso_actual"] = 2
            st.rerun()
    else:
        if col_b1.button("← Volver a Aula y Tema", use_container_width=True):
            st.session_state["paso_actual"] = 1
            st.rerun()

    if col_b2.button("Todo correcto: ir a Supervisión y Descarga →", type="primary", use_container_width=True):
        st.session_state["paso_actual"] = 4
        st.rerun()


# ==============================================================================
# PASO 4: SUPERVISIÓN HUMANA Y DESCARGA
# ==============================================================================
elif st.session_state["paso_actual"] == 4 and "resultado_final" in st.session_state:
    resultado_final: ResultadoGeneracionSdA = st.session_state["resultado_final"]
    ctx = construir_contexto_editorial(resultado_final)

    st.subheader(f"Supervisión humana y exportación: {ctx['titulo']}")

    with st.expander("Personalización visual del centro (opcional — PDF y Excel)"):
        col_p1, col_p2, col_p3 = st.columns([1.5, 1.5, 1])
        nombre_paleta = col_p1.selectbox("Color corporativo", options=list(PALETAS_CENTRO.keys()))
        color_sel = PALETAS_CENTRO[nombre_paleta]
        logo_subido = col_p2.file_uploader("Escudo o logo del centro (PNG/JPG)", type=["png", "jpg", "jpeg"])
        num_alum_export = col_p3.number_input(
            "Ajustar N.º alumnos para Excel",
            min_value=5,
            max_value=45,
            value=resultado_final.sda.contexto.num_alumnos,
            step=1,
        )
        resultado_final.sda.contexto.num_alumnos = int(num_alum_export)

    col_bib1, col_bib2 = st.columns([3, 1.3])
    col_bib1.caption(
        "Antes de exportar, confirma los 3 puntos de supervisión docente (RGPD / AEPD 2026 / RIA)."
    )
    if col_bib2.button("Guardar en Biblioteca (Mis SdA)", use_container_width=True):
        ruta_guardada = REPO_BIBLIOTECA.guardar(resultado_final)
        st.toast(f"SdA guardada en biblioteca ({ruta_guardada.name}).")
        st.rerun()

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

    col_d1, col_d2 = st.columns([1, 2])
    if col_d1.button("← Volver a Revisión", use_container_width=True):
        st.session_state["paso_actual"] = 3
        st.rerun()

    if chk1 and chk2 and chk3:
        paquete = ZipPackageExporter().exportar_artefactos(
            resultado=resultado_final,
            color_primario=color_sel,
            logo_bytes=logo_subido.getvalue() if logo_subido is not None else None,
        )
        with col_d2:
            st.download_button(
                label=f"Descargar paquete completo ({paquete.nombre_zip})",
                data=paquete.zip_bytes,
                file_name=paquete.nombre_zip,
                mime="application/zip",
                type="primary",
                use_container_width=True,
            )

        st.caption("O descarga únicamente el archivo que necesites imprimir hoy:")
        b1, b2, b3, b4 = st.columns(4)
        b1.download_button(
            "Solo PDF (PGA)",
            data=paquete.pdf_bytes,
            file_name="Situacion_de_aprendizaje_completa.pdf",
            mime="application/pdf",
            use_container_width=True,
        )
        b2.download_button(
            "Solo Word (Alumnado)",
            data=paquete.docx_bytes,
            file_name="Guia_Alumnado.docx",
            mime="application/vnd.openxmlformats-officedocument.wordprocessingml.document",
            use_container_width=True,
        )
        b3.download_button(
            "Solo Excel (Notas)",
            data=paquete.xlsx_bytes,
            file_name="Rubrica_y_Calculadora_Notas.xlsx",
            mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            use_container_width=True,
        )
        b4.download_button(
            "Solo Informe (.md)",
            data=paquete.md_bytes,
            file_name="INFORME_REVISION_PROFESOR.md",
            mime="text/markdown",
            use_container_width=True,
        )
    else:
        with col_d2:
            st.info("Marca las 3 casillas de supervisión docente para habilitar las descargas.")