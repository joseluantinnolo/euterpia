from pydantic import BaseModel, Field, model_validator

from domain.models.sda import (
    AdaptacionNEAE,
    CriterioEvaluacionSdA,
    EvaluacionPracticaDocente,
    FasePedagogica,
    MedidaDUA,
    PrincipioDUA,
    SalvaguardaDigitalYPrivacidad,
    Sesion,
    TipoAgrupamiento,
)


class IdeaConceptoSdA(BaseModel):
    """Ficha ligera de una propuesta creativa durante la lluvia de ideas."""

    id_idea: str = Field(..., examples=["IDEA_1", "IDEA_2"])
    titulo_provisional: str = Field(..., min_length=5)
    enfoque_metodologico: str = Field(..., min_length=15)
    repertorio_y_obras: list[str] = Field(
        ...,
        min_length=1,
        description="Obras, compositores o fragmentos concretos a trabajar en el aula.",
    )
    materiales_necesarios: list[str] = Field(..., min_length=1)
    producto_final_propuesto: str = Field(..., min_length=15)
    gancho_3eso: str = Field(..., min_length=15)
    riesgos_aula: str = Field(..., min_length=10)


class LluviaIdeas(BaseModel):
    """Salida divergente del ideador creativo (3 a 4 enfoques diferenciados)."""

    ideas: list[IdeaConceptoSdA] = Field(..., min_length=3, max_length=4)


class EvaluacionIdea(BaseModel):
    """Valoración objetiva de viabilidad de aula para cada idea propuesta."""

    id_idea: str
    viabilidad_tiempo_aula: int = Field(..., ge=1, le=5)
    ajuste_inventario: int = Field(..., ge=1, le=5)
    potencial_creativo: int = Field(..., ge=1, le=5)
    alineacion_curricular: int = Field(..., ge=1, le=5)
    fortalezas: str = Field(..., min_length=10)
    debilidades: str = Field(..., min_length=10)

    @property
    def puntuacion_total(self) -> int:
        return (
            self.viabilidad_tiempo_aula
            + self.ajuste_inventario
            + self.potencial_creativo
            + self.alineacion_curricular
        )


class SeleccionConcepto(BaseModel):
    """Recomendación estructurada tras evaluar la lluvia de ideas."""

    evaluaciones: list[EvaluacionIdea] = Field(..., min_length=3, max_length=4)
    id_idea_ganadora: str
    justificacion_seleccion: str = Field(..., min_length=20)
    elementos_rescatados_de_otras_ideas: list[str] = Field(default_factory=list)
    brief_consolidado: str = Field(..., min_length=30)


class DecisionHumanaIdea(BaseModel):
    """Decisión emitida por el docente en el punto Human-in-the-Loop."""

    id_idea_elegida: str
    notas_docente: str = Field(default="")


class PropuestaCreativa(BaseModel):
    """Diseño didáctico y secuenciación generados sobre la idea seleccionada."""

    titulo: str = Field(..., min_length=5)
    justificacion_vida_cotidiana: str = Field(..., min_length=25)
    reto_autentico: str = Field(..., min_length=20)
    producto_final: str = Field(..., min_length=15)
    rol_profesional_simulado: str = Field(..., min_length=5)
    actividad_comprension_lectora: str = Field(..., min_length=15)
    aportacion_proyectos_colaborativos_5_porciento: str = Field(..., min_length=15)
    elementos_transversales: list[str] = Field(..., min_length=1)
    conexion_interdisciplinar: str | None = Field(default=None)
    sesiones: list[Sesion] = Field(..., min_length=4)

    @model_validator(mode="after")
    def validar_secuencia_creativa(self) -> "PropuestaCreativa":
        numeros = [s.numero for s in self.sesiones]
        if numeros != list(range(1, len(self.sesiones) + 1)):
            raise ValueError(f"Numeración de sesiones no correlativa: {numeros}")
        if self.sesiones[0].fase != FasePedagogica.MOTIVACION:
            raise ValueError("La sesión 1 debe ser de motivación/activación.")
        if self.sesiones[-1].fase != FasePedagogica.CONCLUSION:
            raise ValueError("La última sesión debe ser de conclusión/transferencia.")
        if FasePedagogica.APLICACION not in {s.fase for s in self.sesiones}:
            raise ValueError("Debe existir al menos una sesión de aplicación/creación.")
        agrupamientos = {a for s in self.sesiones for a in s.agrupamientos}
        if TipoAgrupamiento.PEQUENO_GRUPO not in agrupamientos:
            raise ValueError("Debe existir trabajo en pequeño grupo cooperativo.")
        return self


class PlanInclusionYDigital(BaseModel):
    """Salida del especialista DUA / Plan IncluYO / Decreto 64/2025 / AEPD 2026."""

    medidas_dua: list[MedidaDUA] = Field(..., min_length=3)
    enriquecimiento_aacc_conservatorio: str = Field(..., min_length=15)
    adaptaciones_neae: list[AdaptacionNEAE] = Field(default_factory=list)
    salvaguarda_digital: SalvaguardaDigitalYPrivacidad
    licencias_y_propiedad_intelectual: str = Field(..., min_length=15)

    @model_validator(mode="after")
    def validar_tres_principios_dua(self) -> "PlanInclusionYDigital":
        principios = {m.principio for m in self.medidas_dua}
        if len(principios) < 3:
            faltantes = set(PrincipioDUA) - principios
            raise ValueError(f"Faltan principios DUA obligatorios: {[p.value for p in faltantes]}")
        return self


class PlanEvaluacion(BaseModel):
    """Salida del especialista en concreción curricular y evaluación criterial."""

    objetivos_etapa: list[str] = Field(..., min_length=1)
    descriptores_operativos: list[str] = Field(..., min_length=2)
    competencias_especificas: list[str] = Field(..., min_length=1)
    contenidos: list[str] = Field(..., min_length=1)
    criterios_evaluacion: list[CriterioEvaluacionSdA] = Field(..., min_length=1)
    incluye_autoevaluacion_y_coevaluacion: bool = Field(default=True)
    evaluacion_docente: EvaluacionPracticaDocente

    @model_validator(mode="after")
    def validar_plan_evaluacion(self) -> "PlanEvaluacion":
        total_peso = round(sum(c.ponderacion for c in self.criterios_evaluacion), 2)
        if total_peso != 100.0:
            raise ValueError(f"La suma de ponderaciones debe ser 100%, actual: {total_peso}%")
        if "l" not in [o.lower() for o in self.objetivos_etapa]:
            raise ValueError("Debe incluirse el objetivo de etapa 'l'.")
        ces_declaradas = set(self.competencias_especificas)
        ces_evaluadas = {c.competencia_especifica_padre for c in self.criterios_evaluacion}
        if ces_declaradas != ces_evaluadas:
            raise ValueError(
                f"Desajuste entre CEs declaradas {sorted(ces_declaradas)} "
                f"y CEs evaluadas {sorted(ces_evaluadas)}."
            )
        if len(self.criterios_evaluacion) > 1:
            tipos = {c.tipo_instrumento for c in self.criterios_evaluacion}
            if len(tipos) < 2:
                raise ValueError("Deben usarse al menos 2 tipos distintos de instrumentos.")
        return self


class RolEquipoAlumnado(BaseModel):
    nombre_rol: str = Field(..., min_length=3)
    responsabilidades: str = Field(..., min_length=10)


class EntradaCueSheet(BaseModel):
    bloque_o_tiempo: str = Field(..., examples=["0:00 - 0:25"])
    que_ocurre: str = Field(..., min_length=5)
    recurso_musical_o_efecto: str = Field(..., min_length=5)
    responsable_rol: str = Field(..., min_length=3)


class SesionAlumnado(BaseModel):
    numero: int = Field(..., ge=1)
    titulo: str = Field(..., min_length=5)
    mision_del_dia: str = Field(..., min_length=10)
    pasos_practicos: list[str] = Field(..., min_length=1)


class ItemRubricaAlumnado(BaseModel):
    que_se_evalua: str = Field(..., min_length=5)
    peso_porcentaje: float = Field(..., gt=0, le=100)
    nivel_excelente_en_tus_palabras: str = Field(..., min_length=10)


class MaterialAlumnado(BaseModel):
    """Vista editorial pensada para alumnado de 3º ESO (sin jerga legal ni NEAE)."""

    titulo_cercano: str = Field(..., min_length=5)
    mision_equipo: str = Field(..., min_length=20)
    producto_a_entregar: str = Field(..., min_length=15)
    actividad_lectura_cercana: str = Field(..., min_length=15)
    tabla_roles: list[RolEquipoAlumnado] = Field(..., min_length=3)
    guion_trabajo_cue_sheet: list[EntradaCueSheet] = Field(..., min_length=3)
    hoja_ruta_sesiones: list[SesionAlumnado] = Field(..., min_length=4)
    rubrica_alumnado: list[ItemRubricaAlumnado] = Field(..., min_length=1)