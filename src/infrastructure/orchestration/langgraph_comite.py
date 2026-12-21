import json
import operator
from typing import Annotated, Any, Literal, TypedDict

from langgraph.checkpoint.memory import MemorySaver
from langgraph.graph import END, START, StateGraph
from langgraph.types import interrupt
from pydantic import ValidationError

from application.ports.ai_port import AIAssistantPort
from application.use_cases.generar_sda import DictamenInspector, TrazaAgente
from domain.models.sda import ContextoCentro, SituacionAprendizaje
from domain.models.submodelos import (
    DecisionHumanaIdea,
    LluviaIdeas,
    MaterialAlumnado,
    PlanEvaluacion,
    PlanInclusionYDigital,
    PropuestaCreativa,
    SeleccionConcepto,
)
from domain.services.normativa_validator import NormativaValidator


class EstadoComiteSdA(TypedDict):
    # Entradas inmutables
    contexto_original: ContextoCentro
    idea_o_tema: str
    curriculo_json: dict[str, Any]
    fragmentos_rag: list[str]
    max_iteraciones: int
    habilitar_hitl: bool

    # Fase Divergente -> Convergente + HITL
    lluvia_ideas: LluviaIdeas | None
    seleccion_concepto: SeleccionConcepto | None
    decision_humana: DecisionHumanaIdea | None

    # Fase Especialistas (1 + 2 en paralelo)
    propuesta_creativa: PropuestaCreativa | None
    plan_inclusion: PlanInclusionYDigital | None
    plan_evaluacion: PlanEvaluacion | None

    # Consolidación y bucle de gobernanza
    sda_actual: SituacionAprendizaje | None
    dictamen_actual: DictamenInspector | None
    iteracion: int

    # Vista editorial y trazabilidad acumulativa
    material_alumnado: MaterialAlumnado | None
    trazas: Annotated[list[TrazaAgente], operator.add]


def construir_grafo_comite(
    ai_port: AIAssistantPort,
    validador: NormativaValidator,
    checkpointer: MemorySaver | None = None,
) -> Any:
    """Construye y compila el grafo LangGraph con HITL, especialistas en paralelo y bucle acotado."""

    def _bloque_rag(fragmentos: list[str]) -> str:
        if not fragmentos:
            return "Sin fragmentos adicionales de libro de texto."
        return "\n---\n".join(fragmentos)

    def nodo_ideador_creativo(state: EstadoComiteSdA) -> dict[str, Any]:
        ctx = state["contexto_original"]
        prompt_sistema = (
            "Eres un docente creativo especialista en didactica de la Musica en 3º ESO (Madrid). "
            "Propone entre 3 y 4 conceptos de Situacion de Aprendizaje CLARAMENTE DISTINTOS entre "
            "si (diferentes metodologias, productos finales y dinamicas de aula). "
            "Cita siempre obras o repertorio musical concreto y ciñete al inventario real del aula."
        )
        prompt_usuario = (
            f"Tema o idea del docente: {state['idea_o_tema']}\n"
            f"Sesiones disponibles: {ctx.sesiones_disponibles} sesiones de 50 min\n"
            f"Inventario real del aula: {ctx.instrumental_disponible}\n"
            f"Perfil anonimizado del grupo: {ctx.perfil_alumnado_anonimizado}\n"
            f"Extractos del libro de texto (RAG):\n{_bloque_rag(state['fragmentos_rag'])}"
        )
        lluvia = ai_port.generar_estructurado(
            prompt_sistema=prompt_sistema,
            prompt_usuario=prompt_usuario,
            esquema=LluviaIdeas,
            temperatura=0.85,
        )
        titulos = ", ".join(f"{i.id_idea}: {i.titulo_provisional}" for i in lluvia.ideas)
        return {
            "lluvia_ideas": lluvia,
            "trazas": [
                TrazaAgente(
                    agente="Ideador Creativo",
                    resumen=f"Lluvia de ideas generada ({len(lluvia.ideas)} opciones): {titulos}.",
                )
            ],
        }

    def nodo_evaluador_viabilidad(state: EstadoComiteSdA) -> dict[str, Any]:
        ctx = state["contexto_original"]
        lluvia = state["lluvia_ideas"]
        assert lluvia is not None

        prompt_sistema = (
            "Eres jefe de departamento de Musica con 15 años de experiencia en secundaria. "
            "Evalua con realismo cada idea (1 a 5) en tiempo real de 50 minutos con adolescentes, "
            "ajuste estricto al inventario, potencial creativo y alineacion con Decreto 65/2022. "
            "Selecciona la mejor idea y rescata elementos valiosos de las descartadas si enriquecen."
        )
        prompt_usuario = (
            f"Contexto del centro: {ctx.model_dump_json(indent=2)}\n"
            f"Ideas candidatas:\n{lluvia.model_dump_json(indent=2)}"
        )
        seleccion = ai_port.generar_estructurado(
            prompt_sistema=prompt_sistema,
            prompt_usuario=prompt_usuario,
            esquema=SeleccionConcepto,
            temperatura=0.2,
        )
        return {
            "seleccion_concepto": seleccion,
            "trazas": [
                TrazaAgente(
                    agente="Evaluador de Viabilidad",
                    resumen=(
                        f"Recomendacion IA: {seleccion.id_idea_ganadora}. "
                        f"Motivo: {seleccion.justificacion_seleccion}"
                    ),
                )
            ],
        }

    def nodo_esperar_seleccion_humana(state: EstadoComiteSdA) -> dict[str, Any]:
        lluvia = state["lluvia_ideas"]
        seleccion = state["seleccion_concepto"]
        assert lluvia is not None and seleccion is not None

        if not state["habilitar_hitl"]:
            decision = DecisionHumanaIdea(
                id_idea_elegida=seleccion.id_idea_ganadora,
                notas_docente="Seleccion automatica (HITL desactivado).",
            )
            return {
                "decision_humana": decision,
                "trazas": [
                    TrazaAgente(
                        agente="Supervision Docente (HITL)",
                        resumen=f"Modo automatico: confirmada {decision.id_idea_elegida}.",
                    )
                ],
            }

        payload_pausa = {
            "mensaje": "Selecciona la idea ganadora para desarrollar la Situacion de Aprendizaje.",
            "lluvia_ideas": lluvia.model_dump(),
            "seleccion_ia": seleccion.model_dump(),
        }
        respuesta_humana = interrupt(payload_pausa)
        decision = DecisionHumanaIdea.model_validate(respuesta_humana)

        return {
            "decision_humana": decision,
            "trazas": [
                TrazaAgente(
                    agente="Supervision Docente (HITL)",
                    resumen=(
                        f"El docente eligio {decision.id_idea_elegida}. "
                        f"Notas: {decision.notas_docente or 'Sin notas adicionales.'}"
                    ),
                )
            ],
        }

    def nodo_disenador_sesiones(state: EstadoComiteSdA) -> dict[str, Any]:
        ctx = state["contexto_original"]
        lluvia = state["lluvia_ideas"]
        seleccion = state["seleccion_concepto"]
        decision = state["decision_humana"]
        assert lluvia is not None and seleccion is not None and decision is not None

        idea_elegida = next(
            (i for i in lluvia.ideas if i.id_idea == decision.id_idea_elegida),
            lluvia.ideas[0],
        )
        prompt_sistema = (
            "Eres diseñador instruccional de Musica 3º ESO (Madrid). Desarrolla la idea elegida "
            "en exactamente el numero de sesiones disponibles (50 min reales cada una). "
            "REGLAS ESTRICTAS:\n"
            "1. Coherencia total entre reto autentico y producto final realista.\n"
            "2. Nombra obras concretas del repertorio y desglosa tiempos internos en cada actividad "
            "(ej. '[10 min] ...').\n"
            "3. Usa UNICAMENTE recursos exactos de la lista de inventario del centro; no inventes "
            "ni renombres recursos.\n"
            "4. Sesion 1 = motivacion_activacion, ultima sesion = conclusion_transferencia, "
            "al menos una sesion de aplicacion_creacion y trabajo cooperativo en pequeno_grupo."
        )
        prompt_usuario = (
            f"Idea elegida por el docente: {idea_elegida.model_dump_json(indent=2)}\n"
            f"Elementos rescatados y brief: {seleccion.brief_consolidado}\n"
            f"Notas del docente: {decision.notas_docente}\n"
            f"Numero exacto de sesiones: {ctx.sesiones_disponibles}\n"
            f"Inventario EXACTO permitido: {ctx.instrumental_disponible}\n"
            f"Extractos del libro (RAG):\n{_bloque_rag(state['fragmentos_rag'])}"
        )
        propuesta = ai_port.generar_estructurado(
            prompt_sistema=prompt_sistema,
            prompt_usuario=prompt_usuario,
            esquema=PropuestaCreativa,
            temperatura=0.45,
        )
        return {
            "propuesta_creativa": propuesta,
            "trazas": [
                TrazaAgente(
                    agente="Disenador de Sesiones",
                    resumen=(
                        f"Secuencia diseñada: '{propuesta.titulo}' "
                        f"({len(propuesta.sesiones)} sesiones)."
                    ),
                )
            ],
        }

    def nodo_especialista_dua(state: EstadoComiteSdA) -> dict[str, Any]:
        ctx = state["contexto_original"]
        propuesta = state["propuesta_creativa"]
        assert propuesta is not None

        prompt_sistema = (
            "Eres orientador educativo especialista en DUA (Decreto 23/2023, Plan IncluYO), "
            "salvaguarda digital (Decreto 64/2025) y privacidad educativa (Guia AEPD 2026). "
            "Aterriza las 3 medidas DUA, adaptaciones NEAE y enriquecimiento AACC/Conservatorio "
            "a las actividades concretas de la propuesta. "
            "REGLAS ESTRICTAS:\n"
            "1. CERO moviles personales y CERO deberes digitales evaluables en casa.\n"
            "2. Si cualquier sesion o instrumento implica grabar audio/video, exportar pistas "
            "o entregar un portfolio digital del alumnado, DEBES marcar "
            "incluye_grabacion_evaluable=true, grabacion_con_dispositivo_corporativo=true "
            "y custodia_en_educamadrid=true.\n"
            "3. Redacta en español correcto, revisando ortografia y tildes."
        )
        prompt_usuario = (
            f"Perfil anonimizado del grupo: {ctx.perfil_alumnado_anonimizado}\n"
            f"Tiene alumnado NEAE: {ctx.tiene_alumnado_neae}\n"
            f"Inventario del centro: {ctx.instrumental_disponible}\n"
            f"Propuesta didactica:\n{propuesta.model_dump_json(indent=2)}"
        )
        plan_dua = ai_port.generar_estructurado(
            prompt_sistema=prompt_sistema,
            prompt_usuario=prompt_usuario,
            esquema=PlanInclusionYDigital,
            temperatura=0.3,
        )
        return {
            "plan_inclusion": plan_dua,
            "trazas": [
                TrazaAgente(
                    agente="Especialista DUA y Privacidad",
                    resumen=(
                        f"Plan de inclusion completado ({len(plan_dua.medidas_dua)} medidas DUA, "
                        f"{len(plan_dua.adaptaciones_neae)} adaptaciones NEAE)."
                    ),
                )
            ],
        }

    def nodo_especialista_eval(state: EstadoComiteSdA) -> dict[str, Any]:
        propuesta = state["propuesta_creativa"]
        assert propuesta is not None

        prompt_sistema = (
            "Eres especialista en evaluacion competencial LOMLOE (Decreto 65/2022 y Orden 1712/2023 "
            "de la Comunidad de Madrid). "
            "REGLAS ESTRICTAS:\n"
            "1. Usa SOLO codigos oficiales presentes en el JSON del curriculo proporcionado.\n"
            "2. objetivos_etapa usa letras minusculas oficiales ('a'..'n'), incluyendo siempre 'l'.\n"
            "3. CERO Competencias Especificas huerfanas: cada CE declarada debe tener al menos "
            "un criterio evaluado y viceversa.\n"
            "4. La suma de ponderaciones debe ser exactamente 100.0 con al menos 2 instrumentos.\n"
            "5. Rubricas 100% observables y basadas en desempeños musicales verificables: "
            "PROHIBIDO evaluar actitudes subjetivas o rasgos de personalidad (nunca uses "
            "'actitud pasiva', 'muestra apatia', 'falta de interes' ni 'buena actitud')."
        )
        prompt_usuario = (
            f"Curriculo oficial Madrid 3º ESO (JSON):\n"
            f"{json.dumps(state['curriculo_json'], ensure_ascii=False)}\n\n"
            f"Propuesta didactica a evaluar:\n{propuesta.model_dump_json(indent=2)}"
        )
        plan_eval = ai_port.generar_estructurado(
            prompt_sistema=prompt_sistema,
            prompt_usuario=prompt_usuario,
            esquema=PlanEvaluacion,
            temperatura=0.25,
        )
        return {
            "plan_evaluacion": plan_eval,
            "trazas": [
                TrazaAgente(
                    agente="Especialista Evaluacion LOMLOE",
                    resumen=(
                        f"Evaluacion definida: {len(plan_eval.criterios_evaluacion)} criterios "
                        f"para CEs {plan_eval.competencias_especificas}."
                    ),
                )
            ],
        }

    def nodo_ensamblador_sda(state: EstadoComiteSdA) -> dict[str, Any]:
        propuesta = state["propuesta_creativa"]
        plan_dua = state["plan_inclusion"]
        plan_eval = state["plan_evaluacion"]
        assert propuesta is not None and plan_dua is not None and plan_eval is not None

        sda = SituacionAprendizaje(
            titulo=propuesta.titulo,
            contexto=state["contexto_original"].model_copy(deep=True),
            justificacion_vida_cotidiana=propuesta.justificacion_vida_cotidiana,
            reto_autentico=propuesta.reto_autentico,
            producto_final=propuesta.producto_final,
            rol_profesional_simulado=propuesta.rol_profesional_simulado,
            actividad_comprension_lectora=propuesta.actividad_comprension_lectora,
            aportacion_proyectos_colaborativos_5_porciento=(
                propuesta.aportacion_proyectos_colaborativos_5_porciento
            ),
            licencias_y_propiedad_intelectual=plan_dua.licencias_y_propiedad_intelectual,
            elementos_transversales=propuesta.elementos_transversales,
            conexion_interdisciplinar=propuesta.conexion_interdisciplinar,
            objetivos_etapa=plan_eval.objetivos_etapa,
            descriptores_operativos=plan_eval.descriptores_operativos,
            competencias_especificas=plan_eval.competencias_especificas,
            contenidos=plan_eval.contenidos,
            criterios_evaluacion=plan_eval.criterios_evaluacion,
            medidas_dua=plan_dua.medidas_dua,
            enriquecimiento_aacc_conservatorio=plan_dua.enriquecimiento_aacc_conservatorio,
            adaptaciones_neae=plan_dua.adaptaciones_neae,
            salvaguarda_digital=plan_dua.salvaguarda_digital,
            incluye_autoevaluacion_y_coevaluacion=plan_eval.incluye_autoevaluacion_y_coevaluacion,
            evaluacion_docente=plan_eval.evaluacion_docente,
            sesiones=propuesta.sesiones,
        )
        return {
            "sda_actual": sda,
            "trazas": [
                TrazaAgente(
                    agente="Ensamblador Determinista",
                    resumen="Sub-modelos fusionados y validados contra invariantes Pydantic (0 tokens).",
                )
            ],
        }

    def nodo_consejo_inspectores(state: EstadoComiteSdA) -> dict[str, Any]:
        sda = state["sda_actual"]
        assert sda is not None

        errores_det = validador.auditar(sda, contexto_original=state["contexto_original"])

        prompt_sistema = (
            "Eres el Consejo de Inspectores de Educacion de la Comunidad de Madrid. "
            "Audita la SdA verificando rigor curricular, realismo temporal en 50 min, "
            "inclusion DUA y salvaguarda digital (Decreto 64/2025 y AEPD 2026). "
            "Nota normativa: objetivos_etapa utiliza letras minusculas oficiales ('a'..'n') "
            "del Decreto 65/2022; 'l' es obligatorio y valido. "
            "Incluye advertencias practicas de revision humana para el docente."
            "Verifica tambien que si las sesiones graban o exportan audio/video evaluable, "
            "salvaguarda_digital.custodia_en_educamadrid sea true, y que las rubricas no "
            "incluyan valoraciones actitudinales subjetivas ('pasiva', 'apatia')."
        )
        prompt_usuario = (
            f"Iteracion de auditoria: {state['iteracion'] + 1}\n"
            f"Errores deterministas detectados por codigo: {errores_det}\n"
            f"SdA a auditar:\n{sda.model_dump_json(indent=2)}"
        )
        dictamen = ai_port.generar_estructurado(
            prompt_sistema=prompt_sistema,
            prompt_usuario=prompt_usuario,
            esquema=DictamenInspector,
            temperatura=0.2,
        )

        # Fusion segura: el LLM nunca puede ocultar errores deterministas del validador
        todos_errores = list(dict.fromkeys([*errores_det, *dictamen.errores_criticos]))
        aprobado = dictamen.aprobado and not todos_errores
        dictamen_consolidado = DictamenInspector(
            aprobado=aprobado,
            errores_criticos=todos_errores,
            sugerencias_mejora=dictamen.sugerencias_mejora,
            advertencias_profesor=dictamen.advertencias_profesor,
        )
        return {
            "dictamen_actual": dictamen_consolidado,
            "trazas": [
                TrazaAgente(
                    agente=f"Consejo de Inspectores (Ronda {state['iteracion'] + 1})",
                    resumen=(
                        "Dictamen APROBADO."
                        if aprobado
                        else f"Detectadas {len(todos_errores)} incidencias criticas."
                    ),
                    errores_detectados=todos_errores,
                )
            ],
        }

    def nodo_consejo_escolar(state: EstadoComiteSdA) -> dict[str, Any]:
        sda = state["sda_actual"]
        dictamen = state["dictamen_actual"]
        assert sda is not None and dictamen is not None

        prompt_sistema = (
            "Eres el Consejo Escolar (arbitro refinador). Corrige TODOS los errores criticos "
            "y sugerencias del Consejo de Inspectores sobre la Situacion de Aprendizaje. "
            "PROHIBIDO modificar 'contexto' ni añadir recursos a 'instrumental_disponible'; "
            "ajusta las sesiones al inventario real del centro."
        )
        prompt_usuario = (
            f"Dictamen de Inspeccion:\n{dictamen.model_dump_json(indent=2)}\n\n"
            f"Curriculo oficial permitido:\n"
            f"{json.dumps(state['curriculo_json'], ensure_ascii=False)}\n\n"
            f"SdA a corregir:\n{sda.model_dump_json(indent=2)}"
        )
        corregida = ai_port.generar_estructurado(
            prompt_sistema=prompt_sistema,
            prompt_usuario=prompt_usuario,
            esquema=SituacionAprendizaje,
            temperatura=0.25,
        )

        # Inmutabilidad dura: restauramos siempre el contexto original del docente
        try:
            corregida = corregida.model_copy(
                update={"contexto": state["contexto_original"].model_copy(deep=True)}
            )
            SituacionAprendizaje.model_validate(corregida.model_dump())
        except ValidationError:
            pass

        return {
            "sda_actual": corregida,
            "iteracion": state["iteracion"] + 1,
            "trazas": [
                TrazaAgente(
                    agente=f"Consejo Escolar (Refinamiento {state['iteracion'] + 1})",
                    resumen="Borrador corregido manteniendo inmutable el inventario del centro.",
                )
            ],
        }

    def decidir_tras_inspeccion(
        state: EstadoComiteSdA,
    ) -> Literal["consejo_escolar", "editor_guia_alumnado"]:
        dictamen = state["dictamen_actual"]
        assert dictamen is not None
        if dictamen.aprobado or state["iteracion"] >= state["max_iteraciones"]:
            return "editor_guia_alumnado"
        return "consejo_escolar"

    def nodo_editor_guia_alumnado(state: EstadoComiteSdA) -> dict[str, Any]:
        sda = state["sda_actual"]
        assert sda is not None

        prompt_sistema = (
            "Eres un redactor pedagogico que transforma una programacion docente en una "
            "Guia del Alumnado atractiva para estudiantes de 3º ESO (14-15 años). "
            "REGLAS ESTRICTAS:\n"
            "1. Tono cercano, claro y motivador (tutear al equipo).\n"
            "2. PROHIBIDO incluir jerga legal o docente ('art. 4.3', 'Decreto', 'NEAE', "
            "'TDAH', 'Conservatorio', 'LOMLOE', 'CE.1.1').\n"
            "3. Incluye una tabla practica de roles de equipo y la rubrica traducida a lenguaje "
            "comprensible para el alumnado.\n"
            "4. En guion_trabajo_cue_sheet, los tiempos deben corresponder a la estructura "
            "interna de la PIEZA SONORA o AUDIOVISUAL que creara el alumnado (por ejemplo: "
            "'0:00 - 0:20', '0:20 - 0:45', '0:45 - 1:00' con introduccion, desarrollo/climax "
            "y cierre), NUNCA a los 50 minutos de una sesion de clase."
        )
        prompt_usuario = f"Situacion de Aprendizaje aprobada:\n{sda.model_dump_json(indent=2)}"
        material = ai_port.generar_estructurado(
            prompt_sistema=prompt_sistema,
            prompt_usuario=prompt_usuario,
            esquema=MaterialAlumnado,
            temperatura=0.5,
        )
        return {
            "material_alumnado": material,
            "trazas": [
                TrazaAgente(
                    agente="Editor Guia del Alumnado",
                    resumen=(
                        f"Material de aula generado: '{material.titulo_cercano}' "
                        f"({len(material.tabla_roles)} roles y {len(material.guion_trabajo_cue_sheet)} "
                        "bloques en Cue Sheet)."
                    ),
                )
            ],
        }

    builder: StateGraph[EstadoComiteSdA] = StateGraph(EstadoComiteSdA)

    builder.add_node("ideador_creativo", nodo_ideador_creativo)
    builder.add_node("evaluador_viabilidad", nodo_evaluador_viabilidad)
    builder.add_node("esperar_seleccion_humana", nodo_esperar_seleccion_humana)
    builder.add_node("disenador_sesiones", nodo_disenador_sesiones)
    builder.add_node("especialista_dua", nodo_especialista_dua)
    builder.add_node("especialista_eval", nodo_especialista_eval)
    builder.add_node("ensamblador_sda", nodo_ensamblador_sda)
    builder.add_node("consejo_inspectores", nodo_consejo_inspectores)
    builder.add_node("consejo_escolar", nodo_consejo_escolar)
    builder.add_node("editor_guia_alumnado", nodo_editor_guia_alumnado)

    # Flujo Divergente -> Convergente -> HITL -> Sesiones
    builder.add_edge(START, "ideador_creativo")
    builder.add_edge("ideador_creativo", "evaluador_viabilidad")
    builder.add_edge("evaluador_viabilidad", "esperar_seleccion_humana")
    builder.add_edge("esperar_seleccion_humana", "disenador_sesiones")

    # Fan-out paralelo (DUA || Evaluacion) -> Fan-in determinista
    builder.add_edge("disenador_sesiones", "especialista_dua")
    builder.add_edge("disenador_sesiones", "especialista_eval")
    builder.add_edge(["especialista_dua", "especialista_eval"], "ensamblador_sda")

    # Gobernanza con bucle acotado
    builder.add_edge("ensamblador_sda", "consejo_inspectores")
    builder.add_conditional_edges(
        "consejo_inspectores",
        decidir_tras_inspeccion,
        {
            "consejo_escolar": "consejo_escolar",
            "editor_guia_alumnado": "editor_guia_alumnado",
        },
    )
    builder.add_edge("consejo_escolar", "consejo_inspectores")
    builder.add_edge("editor_guia_alumnado", END)

    return builder.compile(checkpointer=checkpointer or MemorySaver())