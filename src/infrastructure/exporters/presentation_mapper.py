import re
from typing import Any

from application.use_cases.generar_sda import ResultadoGeneracionSdA
from domain.models.sda import (
    FasePedagogica,
    PrincipioDUA,
    TipoAgrupamiento,
    TipoInstrumento,
)

ETIQUETAS_FASE: dict[FasePedagogica, str] = {
    FasePedagogica.MOTIVACION: "Motivación y activación",
    FasePedagogica.EXPLORACION: "Exploración y estructuración",
    FasePedagogica.APLICACION: "Aplicación y creación",
    FasePedagogica.CONCLUSION: "Conclusión y transferencia",
}

ETIQUETAS_AGRUPAMIENTO: dict[TipoAgrupamiento, str] = {
    TipoAgrupamiento.INDIVIDUAL: "Individual",
    TipoAgrupamiento.PAREJAS: "Parejas",
    TipoAgrupamiento.PEQUENO_GRUPO: "Pequeño grupo cooperativo",
    TipoAgrupamiento.GRAN_GRUPO: "Gran grupo",
}

ETIQUETAS_DUA: dict[PrincipioDUA, str] = {
    PrincipioDUA.IMPLICACION: "Múltiples formas de implicación",
    PrincipioDUA.REPRESENTACION: "Múltiples formas de representación",
    PrincipioDUA.ACCION_EXPRESION: "Múltiples formas de acción y expresión",
}

ETIQUETAS_INSTRUMENTO: dict[TipoInstrumento, str] = {
    TipoInstrumento.RUBRICA: "Rúbrica analítica",
    TipoInstrumento.LISTA_COTEJO: "Lista de cotejo",
    TipoInstrumento.ESCALA_OBSERVACION: "Escala de observación",
    TipoInstrumento.PORTFOLIO: "Portfolio / Diario de aprendizaje",
    TipoInstrumento.PRUEBA_PRACTICA: "Prueba práctica musical",
    TipoInstrumento.DIANA_AUTOEVALUACION: "Diana de autoevaluación",
    TipoInstrumento.COEVALUACION: "Coevaluación entre iguales",
}

ETIQUETAS_NEAE: dict[str, str] = {
    "ordinaria_acceso": "Medida ordinaria de acceso",
    "ACNS": "Adaptación Curricular No Significativa (ACNS)",
    "ACIS": "Adaptación Curricular Individual Significativa (ACIS)",
    "enriquecimiento_AACC": "Enriquecimiento curricular (AACC)",
}


def extraer_numero_alumnos(perfil_anonimizado: str, defecto: int = 26) -> int:
    """Extrae el tamaño real del grupo desde el perfil anonimizado (acotado entre 5 y 40)."""
    match = re.search(r"\b(\d{1,2})\s*(?:alumn|estudiant|chic)", perfil_anonimizado.lower())
    if match:
        cantidad = int(match.group(1))
        if 5 <= cantidad <= 40:
            return cantidad
    return defecto


def construir_contexto_editorial(resultado: ResultadoGeneracionSdA) -> dict[str, Any]:
    """Convierte ResultadoGeneracionSdA en un diccionario limpio sin enums crudos."""
    sda = resultado.sda
    num_alumnos = (
        sda.contexto.num_alumnos
        if sda.contexto.num_alumnos != 26
        else extraer_numero_alumnos(sda.contexto.perfil_alumnado_anonimizado, defecto=26)
    )

    criterios = [
        {
            "codigo": c.codigo,
            "ce_padre": c.competencia_especifica_padre,
            "ponderacion": f"{c.ponderacion:.0f}%",
            "ponderacion_num": c.ponderacion,
            "instrumento": c.nombre_instrumento,
            "tipo_instrumento": ETIQUETAS_INSTRUMENTO.get(
                c.tipo_instrumento, c.tipo_instrumento.value
            ),
            "iniciado": c.rubrica_niveles.iniciado,
            "en_proceso": c.rubrica_niveles.en_proceso,
            "adquirido": c.rubrica_niveles.adquirido,
            "avanzado": c.rubrica_niveles.avanzado,
        }
        for c in sda.criterios_evaluacion
    ]

    medidas_dua = [
        {
            "principio": ETIQUETAS_DUA.get(m.principio, m.principio.value),
            "barrera": m.barrera_detectada,
            "accion": m.accion_aula,
        }
        for m in sda.medidas_dua
    ]

    adaptaciones_neae = [
        {
            "perfil": a.perfil_destinatario,
            "tipo": ETIQUETAS_NEAE.get(a.tipo, a.tipo),
            "medida": a.medida_concreta,
        }
        for a in sda.adaptaciones_neae
    ]

    sesiones = [
        {
            "numero": s.numero,
            "titulo": s.titulo,
            "duracion": s.duracion_minutos,
            "montaje": s.tiempo_montaje_recogida_min,
            "fase": ETIQUETAS_FASE.get(s.fase, s.fase.value),
            "agrupamientos": ", ".join(
                ETIQUETAS_AGRUPAMIENTO.get(a, a.value) for a in s.agrupamientos
            ),
            "actividades": s.actividades,
            "recursos": ", ".join(s.recursos_necesarios) if s.recursos_necesarios else "Aula general",
        }
        for s in sda.sesiones
    ]

    # Contexto para Guia_Alumnado.docx (usa MaterialAlumnado o fallback limpio si viene de v0.1)
    mat = resultado.material_alumnado
    if mat is not None:
        alumnado: dict[str, Any] = {
            "titulo_cercano": mat.titulo_cercano,
            "mision_equipo": mat.mision_equipo,
            "producto_a_entregar": mat.producto_a_entregar,
            "actividad_lectura_cercana": mat.actividad_lectura_cercana,
            "tabla_roles": [r.model_dump() for r in mat.tabla_roles],
            "guion_trabajo_cue_sheet": [e.model_dump() for e in mat.guion_trabajo_cue_sheet],
            "hoja_ruta_sesiones": [s.model_dump() for s in mat.hoja_ruta_sesiones],
            "rubrica_alumnado": [
                {
                    "que_se_evalua": it.que_se_evalua,
                    "peso_porcentaje": f"{it.peso_porcentaje:.0f}%",
                    "nivel_excelente_en_tus_palabras": it.nivel_excelente_en_tus_palabras,
                }
                for it in mat.rubrica_alumnado
            ],
        }
    else:
        alumnado = {
            "titulo_cercano": sda.titulo,
            "mision_equipo": sda.reto_autentico,
            "producto_a_entregar": sda.producto_final,
            "actividad_lectura_cercana": sda.actividad_comprension_lectora,
            "tabla_roles": [
                {
                    "nombre_rol": "Coordinación musical",
                    "responsabilidades": "Organiza entradas, pulso y tiempos del equipo.",
                },
                {
                    "nombre_rol": "Interpretación instrumental",
                    "responsabilidades": "Prepara y ejecuta las partes rítmicas y melódicas.",
                },
                {
                    "nombre_rol": "Soporte técnico y montaje",
                    "responsabilidades": "Cuida el material del aula y el orden de ensayo.",
                },
            ],
            "guion_trabajo_cue_sheet": [
                {
                    "bloque_o_tiempo": "Inicio (0:00 - 0:20)",
                    "que_ocurre": "Presentación del tema musical principal.",
                    "recurso_musical_o_efecto": "Base instrumental suave",
                    "responsable_rol": "Coordinación musical",
                },
                {
                    "bloque_o_tiempo": "Desarrollo (0:20 - 0:45)",
                    "que_ocurre": "Contraste rítmico y momento de máxima intensidad.",
                    "recurso_musical_o_efecto": "Instrumental completo y efectos",
                    "responsable_rol": "Interpretación instrumental",
                },
                {
                    "bloque_o_tiempo": "Cierre (0:45 - 1:00)",
                    "que_ocurre": "Resolución final y silencio de cierre.",
                    "recurso_musical_o_efecto": "Cadencia final",
                    "responsable_rol": "Todo el equipo",
                },
            ],
            "hoja_ruta_sesiones": [
                {
                    "numero": s.numero,
                    "titulo": s.titulo,
                    "mision_del_dia": ETIQUETAS_FASE.get(s.fase, s.fase.value),
                    "pasos_practicos": s.actividades,
                }
                for s in sda.sesiones
            ],
            "rubrica_alumnado": [
                {
                    "que_se_evalua": c.nombre_instrumento,
                    "peso_porcentaje": f"{c.ponderacion:.0f}%",
                    "nivel_excelente_en_tus_palabras": c.rubrica_niveles.avanzado,
                }
                for c in sda.criterios_evaluacion
            ],
        }

    # Datos HITL para el informe del profesor
    ideas_hitl: list[dict[str, Any]] = []
    if resultado.lluvia_ideas is not None:
        eval_map = (
            {e.id_idea: e for e in resultado.seleccion_concepto.evaluaciones}
            if resultado.seleccion_concepto is not None
            else {}
        )
        for idea in resultado.lluvia_ideas.ideas:
            ev = eval_map.get(idea.id_idea)
            ideas_hitl.append(
                {
                    "id_idea": idea.id_idea,
                    "titulo": idea.titulo_provisional,
                    "enfoque": idea.enfoque_metodologico,
                    "repertorio": ", ".join(idea.repertorio_y_obras),
                    "puntuacion": f"{ev.puntuacion_total}/20" if ev else "N/A",
                }
            )

    return {
        "titulo": sda.titulo,
        "centro": sda.contexto.nombre_centro,
        "curso": sda.contexto.curso,
        "comunidad": sda.contexto.comunidad_autonoma,
        "num_sesiones": sda.contexto.sesiones_disponibles,
        "num_alumnos": num_alumnos,
        "perfil_alumnado": sda.contexto.perfil_alumnado_anonimizado,
        "instrumental": ", ".join(sda.contexto.instrumental_disponible),
        "justificacion": sda.justificacion_vida_cotidiana,
        "reto_autentico": sda.reto_autentico,
        "producto_final": sda.producto_final,
        "rol_simulado": sda.rol_profesional_simulado,
        "comprension_lectora": sda.actividad_comprension_lectora,
        "proyectos_5_porciento": sda.aportacion_proyectos_colaborativos_5_porciento,
        "propiedad_intelectual": sda.licencias_y_propiedad_intelectual,
        "elementos_transversales": ", ".join(sda.elementos_transversales),
        "conexion_interdisciplinar": sda.conexion_interdisciplinar or "No especificada",
        "objetivos_etapa": ", ".join(sda.objetivos_etapa),
        "descriptores": ", ".join(sda.descriptores_operativos),
        "competencias": ", ".join(sda.competencias_especificas),
        "contenidos": ", ".join(sda.contenidos),
        "criterios": criterios,
        "medidas_dua": medidas_dua,
        "adaptaciones_neae": adaptaciones_neae,
        "enriquecimiento_aacc": sda.enriquecimiento_aacc_conservatorio,
        "salvaguarda": {
            "uso_dispositivos": sda.salvaguarda_digital.uso_dispositivos_aula,
            "moviles": "SÍ" if sda.salvaguarda_digital.usa_moviles_personales else "NO",
            "deberes_casa": "SÍ" if sda.salvaguarda_digital.exige_deberes_digitales_casa else "NO",
            "grabacion": "SÍ" if sda.salvaguarda_digital.incluye_grabacion_evaluable else "NO",
            "educamadrid": "SÍ" if sda.salvaguarda_digital.custodia_en_educamadrid else "NO",
            "difusion": "SÍ" if sda.salvaguarda_digital.difusion_externa_prevista else "NO",
        },
        "evaluacion_docente": {
            "instrumento": sda.evaluacion_docente.instrumento_docente,
            "mrcdd": sda.evaluacion_docente.referencia_mrcdd,
            "indicadores": sda.evaluacion_docente.indicadores_logro,
        },
        "sesiones": sesiones,
        "alumnado": alumnado,
        "dictamen": {
            "aprobado": resultado.dictamen_final.aprobado,
            "estado_texto": (
                "APROBADO" if resultado.dictamen_final.aprobado else "REQUIERE REVISIÓN CRÍTICA"
            ),
            "errores_criticos": resultado.dictamen_final.errores_criticos,
            "advertencias_profesor": resultado.dictamen_final.advertencias_profesor,
            "sugerencias_mejora": resultado.dictamen_final.sugerencias_mejora,
        },
        "trazas": [t.model_dump() for t in resultado.trazas],
        "ideas_hitl": ideas_hitl,
        "recomendacion_ia": (
            resultado.seleccion_concepto.id_idea_ganadora
            if resultado.seleccion_concepto is not None
            else None
        ),
    }