from enum import Enum

from pydantic import BaseModel, Field, model_validator


class FasePedagogica(str, Enum):
    MOTIVACION = "motivacion_activacion"
    EXPLORACION = "exploracion_estructuracion"
    APLICACION = "aplicacion_creacion"
    CONCLUSION = "conclusion_transferencia"


class TipoAgrupamiento(str, Enum):
    INDIVIDUAL = "individual"
    PAREJAS = "parejas"
    PEQUENO_GRUPO = "pequeno_grupo_cooperativo"
    GRAN_GRUPO = "gran_grupo"


class PrincipioDUA(str, Enum):
    IMPLICACION = "multiples_formas_implicacion"
    REPRESENTACION = "multiples_formas_representacion"
    ACCION_EXPRESION = "multiples_formas_accion_expresion"


class TipoInstrumento(str, Enum):
    RUBRICA = "rubrica_analitica"
    LISTA_COTEJO = "lista_cotejo"
    ESCALA_OBSERVACION = "escala_observacion"
    PORTFOLIO = "portfolio_diario"
    PRUEBA_PRACTICA = "prueba_practica_musical"
    DIANA_AUTOEVALUACION = "diana_autoevaluacion"
    COEVALUACION = "coevaluacion_entre_iguales"


class MedidaDUA(BaseModel):
    principio: PrincipioDUA
    barrera_detectada: str = Field(..., min_length=10)
    accion_aula: str = Field(..., min_length=15)


class AdaptacionNEAE(BaseModel):
    perfil_destinatario: str = Field(
        ..., examples=["TDAH", "DEA/Dislexia", "ACNEE", "AACC/Conservatorio"]
    )
    tipo: str = Field(..., pattern="^(ordinaria_acceso|ACNS|ACIS|enriquecimiento_AACC)$")
    medida_concreta: str = Field(..., min_length=15)


class NivelDesempeno(BaseModel):
    iniciado: str = Field(..., min_length=10, description="Nivel 1 (1-4)")
    en_proceso: str = Field(..., min_length=10, description="Nivel 2 (5-6)")
    adquirido: str = Field(..., min_length=10, description="Nivel 3 (7-8)")
    avanzado: str = Field(..., min_length=10, description="Nivel 4 (9-10)")


class CriterioEvaluacionSdA(BaseModel):
    codigo: str = Field(..., examples=["CE.1.2", "CE.3.2"])
    competencia_especifica_padre: str = Field(..., examples=["CE.1", "CE.3"])
    ponderacion: float = Field(..., gt=0, le=100)
    tipo_instrumento: TipoInstrumento
    nombre_instrumento: str = Field(..., min_length=5)
    rubrica_niveles: NivelDesempeno


class SalvaguardaDigitalYPrivacidad(BaseModel):
    """Blindaje legal Decreto 64/2025, Decreto 32/2019 y Guía AEPD nov. 2026."""

    usa_moviles_personales: bool = Field(
        default=False,
        description="Prohibido en toda la jornada escolar (Decreto 32/2019 mod. 64/2025)",
    )
    exige_deberes_digitales_casa: bool = Field(
        default=False,
        description="Evitar tareas evaluables digitales fuera del horario escolar (art. 2.5 D. 64/2025)",
    )
    uso_dispositivos_aula: str = Field(
        ...,
        min_length=15,
        examples=["Equipos corporativos compartidos supervisados (art. 4.3.c) y pizarra digital"],
    )
    incluye_grabacion_evaluable: bool = Field(default=False)
    grabacion_con_dispositivo_corporativo: bool = Field(default=True)
    custodia_en_educamadrid: bool = Field(default=True)
    difusion_externa_prevista: bool = Field(default=False)
    consentimiento_expreso_diferenciado_14_anios: bool = Field(
        default=True,
        description="Obligatorio si hay difusión externa (>=14 alumno; <14 tutores, art. 7 LOPDGDD)",
    )

    @model_validator(mode="after")
    def validar_cumplimiento_digital_y_aepd(self) -> "SalvaguardaDigitalYPrivacidad":
        if self.usa_moviles_personales:
            raise ValueError(
                "Infracción Decreto 64/2025 y Decreto 32/2019: el uso de teléfonos móviles "
                "personales está prohibido en ESO."
            )
        if self.exige_deberes_digitales_casa:
            raise ValueError(
                "Infracción art. 2.5 Decreto 64/2025: no se pueden exigir tareas evaluables "
                "digitales en casa en ESO."
            )
        if self.incluye_grabacion_evaluable:
            if not self.grabacion_con_dispositivo_corporativo:
                raise ValueError(
                    "Infracción Guía AEPD 2026: prohibido grabar evidencias con dispositivos "
                    "personales del docente."
                )
            if not self.custodia_en_educamadrid:
                raise ValueError(
                    "Infracción Guía AEPD 2026: las grabaciones evaluables deben custodiarse "
                    "en EducaMadrid."
                )
        if self.difusion_externa_prevista and not self.consentimiento_expreso_diferenciado_14_anios:
            raise ValueError(
                "Infracción RGPD/LOPDGDD: la difusión externa exige consentimiento expreso "
                "diferenciado (<14 vs >=14 años)."
            )
        return self


class EvaluacionPracticaDocente(BaseModel):
    indicadores_logro: list[str] = Field(..., min_length=3)
    instrumento_docente: str = Field(
        default="Cuestionario de autoevaluación docente y diario de aula"
    )
    referencia_mrcdd: str = Field(
        default=(
            "Área 3 (Enseñanza y aprendizaje) y Área 6 (Desarrollo CD alumnado) - BOE 16/05/2022"
        )
    )


class Sesion(BaseModel):
    numero: int = Field(..., ge=1)
    titulo: str = Field(..., min_length=5)
    duracion_minutos: int = Field(default=50, ge=45, le=60)
    fase: FasePedagogica
    agrupamientos: list[TipoAgrupamiento] = Field(..., min_length=1)
    actividades: list[str] = Field(..., min_length=1)
    tiempo_montaje_recogida_min: int = Field(default=5, ge=0, le=15)
    recursos_necesarios: list[str] = Field(default_factory=list)


class ContextoCentro(BaseModel):
    nombre_centro: str
    curso: str = Field(default="3º ESO")
    comunidad_autonoma: str = Field(default="Comunidad de Madrid")
    sesiones_disponibles: int = Field(..., ge=4, le=15)
    num_alumnos: int = Field(default=26, ge=5, le=45)
    instrumental_disponible: list[str] = Field(default_factory=list)
    perfil_alumnado_anonimizado: str = Field(
        ...,
        description="Descripción agregada sin datos personales reales (privacidad RGPD/RIA)",
    )
    tiene_alumnado_neae: bool = Field(default=False)


class SituacionAprendizaje(BaseModel):
    """JSON Maestro v0.3: Música 3º ESO - Comunidad de Madrid (2026-2027)."""

    titulo: str = Field(..., min_length=5)
    contexto: ContextoCentro
    justificacion_vida_cotidiana: str = Field(..., min_length=25)
    reto_autentico: str = Field(..., min_length=20)
    producto_final: str = Field(..., min_length=15)
    rol_profesional_simulado: str = Field(..., examples=["Estudio de postproducción sonora"])

    # Preceptos transversales obligatorios Decreto 65/2022 y RDL 1/1996
    actividad_comprension_lectora: str = Field(
        ...,
        min_length=15,
        description="Actividad de lectura y terminología musical (art. 4.3 Decreto 65/2022)",
    )
    aportacion_proyectos_colaborativos_5_porciento: str = Field(
        ...,
        min_length=15,
        description="Contribución al 5% mínimo del horario destinado a proyectos colaborativos",
    )
    licencias_y_propiedad_intelectual: str = Field(
        ...,
        min_length=15,
        description="Uso de dominio público / Creative Commons y art. 32.3 RDL 1/1996",
    )
    elementos_transversales: list[str] = Field(..., min_length=1)
    conexion_interdisciplinar: str | None = Field(default=None)

    # Alineación Curricular LOMLOE / Decreto 65/2022 (Madrid usa 'Contenidos')
    objetivos_etapa: list[str] = Field(..., min_length=1, examples=[["l", "b", "e"]])
    descriptores_operativos: list[str] = Field(..., min_length=2)
    competencias_especificas: list[str] = Field(..., min_length=1)
    contenidos: list[str] = Field(
        ..., min_length=1, description="Códigos oficiales de Contenidos (Decreto 65/2022)"
    )
    criterios_evaluacion: list[CriterioEvaluacionSdA] = Field(..., min_length=1)

    # Inclusión (Decreto 23/2023 - Plan IncluYO), Salvaguarda Digital y Evaluación
    medidas_dua: list[MedidaDUA] = Field(..., min_length=3)
    enriquecimiento_aacc_conservatorio: str = Field(
        ...,
        min_length=15,
        description="Medida de ampliación para alumnado de conservatorio o AACC (techo bajo)",
    )
    adaptaciones_neae: list[AdaptacionNEAE] = Field(default_factory=list)
    salvaguarda_digital: SalvaguardaDigitalYPrivacidad
    incluye_autoevaluacion_y_coevaluacion: bool = Field(default=True)
    evaluacion_docente: EvaluacionPracticaDocente
    sesiones: list[Sesion] = Field(..., min_length=4)

    @model_validator(mode="after")
    def validar_reglas_invariantes_lomloe(self) -> "SituacionAprendizaje":
        # 1. Suma exacta de ponderaciones = 100%
        total_peso = round(sum(c.ponderacion for c in self.criterios_evaluacion), 2)
        if total_peso != 100.0:
            raise ValueError(f"La suma de ponderaciones debe ser 100%, actual: {total_peso}%")

        # 2. Objetivo de etapa 'l' obligatorio en Música
        if "l" not in [o.lower() for o in self.objetivos_etapa]:
            raise ValueError("Toda SdA de Música en ESO debe contribuir al objetivo de etapa 'l'.")

        # 3. Coherencia jerárquica CE -> Criterio
        ces_declaradas = set(self.competencias_especificas)
        for crit in self.criterios_evaluacion:
            if crit.competencia_especifica_padre not in ces_declaradas:
                raise ValueError(
                    f"El criterio {crit.codigo} depende de {crit.competencia_especifica_padre}, "
                    "que no está declarada en competencias_especificas."
                )

        # 4. Cobertura obligatoria de los 3 principios DUA
        principios_cubiertos = {m.principio for m in self.medidas_dua}
        if len(principios_cubiertos) < 3:
            faltantes = set(PrincipioDUA) - principios_cubiertos
            raise ValueError(f"Faltan principios DUA obligatorios: {[p.value for p in faltantes]}")

        # 5. Adaptaciones NEAE obligatorias si el contexto declara alumnado NEAE
        if self.contexto.tiene_alumnado_neae and not self.adaptaciones_neae:
            raise ValueError(
                "El contexto declara alumnado NEAE pero no se han definido adaptaciones_neae."
            )

        # 6. Variedad de instrumentos de evaluación
        if len(self.criterios_evaluacion) > 1:
            tipos_usados = {c.tipo_instrumento for c in self.criterios_evaluacion}
            if len(tipos_usados) < 2:
                raise ValueError(
                    "La evaluación debe emplear al menos 2 tipos distintos de instrumentos."
                )

        # 7. Secuencia didáctica: cantidad, correlatividad y progresión
        if len(self.sesiones) != self.contexto.sesiones_disponibles:
            raise ValueError(
                f"Se esperaban {self.contexto.sesiones_disponibles} sesiones, "
                f"diseñadas: {len(self.sesiones)}."
            )
        numeros = [s.numero for s in self.sesiones]
        if numeros != list(range(1, len(self.sesiones) + 1)):
            raise ValueError(
                f"La numeración de sesiones debe ser correlativa (1..N), actual: {numeros}"
            )
        if self.sesiones[0].fase != FasePedagogica.MOTIVACION:
            raise ValueError("La sesión 1 debe corresponder a la fase de motivación/activación.")
        if self.sesiones[-1].fase != FasePedagogica.CONCLUSION:
            raise ValueError("La última sesión debe corresponder a la fase de conclusión/transferencia.")
        if FasePedagogica.APLICACION not in {s.fase for s in self.sesiones}:
            raise ValueError("La SdA debe incluir al menos una sesión de aplicación/creación.")

        # 8. Trabajo cooperativo obligatorio
        agrupamientos_usados = {a for s in self.sesiones for a in s.agrupamientos}
        if TipoAgrupamiento.PEQUENO_GRUPO not in agrupamientos_usados:
            raise ValueError(
                "La SdA debe incluir trabajo cooperativo en pequeño grupo en al menos una sesión."
            )

        return self

    @model_validator(mode="after")
    def validar_coherencia_curricular_interna(self) -> "SituacionAprendizaje":
        # 1. Cero Competencias Especificas huerfanas (toda CE declarada debe evaluarse)
        ces_declaradas = set(self.competencias_especificas)
        ces_evaluadas = {c.competencia_especifica_padre for c in self.criterios_evaluacion}
        huerfanas = sorted(ces_declaradas - ces_evaluadas)
        if huerfanas:
            raise ValueError(
                "Competencias especificas declaradas sin criterio de evaluacion asociado: "
                f"{huerfanas}"
            )

        # 2. Objetivos de etapa en formato oficial de letras minusculas (a-n, Decreto 65/2022)
        letras_validas = set("abcdefghijklmn")
        invalidos = [obj for obj in self.objetivos_etapa if obj.lower() not in letras_validas]
        if invalidos:
            raise ValueError(
                f"Objetivos de etapa invalidos: {invalidos}. Usa letras oficiales de 'a' a 'n'."
            )
        return self