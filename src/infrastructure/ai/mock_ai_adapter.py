from typing import TypeVar

from pydantic import BaseModel

from application.use_cases.generar_sda import DictamenInspector
from domain.models.sda import (
    AdaptacionNEAE,
    ContextoCentro,
    CriterioEvaluacionSdA,
    EvaluacionPracticaDocente,
    FasePedagogica,
    MedidaDUA,
    NivelDesempeno,
    PrincipioDUA,
    SalvaguardaDigitalYPrivacidad,
    Sesion,
    SituacionAprendizaje,
    TipoAgrupamiento,
    TipoInstrumento,
)

T = TypeVar("T", bound=BaseModel)


class MockAIAdapter:
    """Adaptador determinista para tests del flujo multi-agente sin llamadas externas."""

    def __init__(self, simular_error_inicial: bool = False) -> None:
        self.simular_error_inicial = simular_error_inicial
        self._llamadas_sda = 0

    def _construir_sda(self, con_error_contenido: bool) -> SituacionAprendizaje:
        rubrica = NivelDesempeno(
            iniciado="Identifica rasgos básicos y participa en la sonorización con guía constante.",
            en_proceso="Relaciona música e imagen aplicando técnicas instrumentales con imprecisiones.",
            adquirido="Explica funciones musicales en contexto e interpreta con control escénico.",
            avanzado="Integra recursos barrocos y audiovisuales con alta expresividad y autonomía.",
        )
        contenidos = (
            ["MUS.3.A.2", "MUS.99.FAKE"]
            if con_error_contenido
            else ["MUS.3.A.2", "MUS.3.B.3", "MUS.3.C.1", "MUS.3.C.2"]
        )
        return SituacionAprendizaje(
            titulo="Del Barroco al cine: laboratorio de afectos sonoros",
            contexto=ContextoCentro(
                nombre_centro="IES Prueba Madrid",
                curso="3º ESO",
                sesiones_disponibles=4,
                instrumental_disponible=["Instrumental Orff", "Equipos corporativos"],
                perfil_alumnado_anonimizado="25 alumnos; 1 con TDAH y 1 de Conservatorio.",
                tiene_alumnado_neae=True,
            ),
            justificacion_vida_cotidiana=(
                "Conecta la retórica musical barroca con el diseño de bandas sonoras que el alumnado consume a diario."
            ),
            reto_autentico="Sonorizar en directo una escena muda de 90 segundos en pequeño grupo.",
            producto_final="Sonorización en directo con instrumental Orff y percusión corporal.",
            rol_profesional_simulado="Estudio de diseño sonoro escénico",
            actividad_comprension_lectora="Lectura guiada de notas al programa sobre compositoras barrocas.",
            aportacion_proyectos_colaborativos_5_porciento="Proyecto de 4 sesiones integrado en el 5% anual.",
            licencias_y_propiedad_intelectual="Obras de dominio público y Creative Commons (art. 32.3 RDL 1/1996).",
            elementos_transversales=["Comprensión lectora", "Igualdad de género", "Uso seguro TIC"],
            objetivos_etapa=["l", "b"],
            descriptores_operativos=["CCL2", "CD2", "CPSAA3", "CCEC1", "CCEC4"],
            competencias_especificas=["CE.1", "CE.3"],
            contenidos=contenidos,
            criterios_evaluacion=[
                CriterioEvaluacionSdA(
                    codigo="CE.1.2",
                    competencia_especifica_padre="CE.1",
                    ponderacion=40.0,
                    tipo_instrumento=TipoInstrumento.LISTA_COTEJO,
                    nombre_instrumento="Guía de audición y notas al programa",
                    rubrica_niveles=rubrica,
                ),
                CriterioEvaluacionSdA(
                    codigo="CE.3.3",
                    competencia_especifica_padre="CE.3",
                    ponderacion=60.0,
                    tipo_instrumento=TipoInstrumento.RUBRICA,
                    nombre_instrumento="Rúbrica de interpretación y control escénico",
                    rubrica_niveles=rubrica,
                ),
            ],
            medidas_dua=[
                MedidaDUA(
                    principio=PrincipioDUA.IMPLICACION,
                    barrera_detectada="Miedo escénico ante el grupo.",
                    accion_aula="Ensayos previos por parejas antes del gran grupo.",
                ),
                MedidaDUA(
                    principio=PrincipioDUA.REPRESENTACION,
                    barrera_detectada="Dificultad de lectura en partitura convencional.",
                    accion_aula="Partituras codificadas por color y audición modelo.",
                ),
                MedidaDUA(
                    principio=PrincipioDUA.ACCION_EXPRESION,
                    barrera_detectada="Barrera motora fina en placas.",
                    accion_aula="Roles multinivel con percusión corporal y ostinatos.",
                ),
            ],
            enriquecimiento_aacc_conservatorio="Arreglo armónico a dos voces y dirección de ensayo (Plan IncluYO).",
            adaptaciones_neae=[
                AdaptacionNEAE(
                    perfil_destinatario="TDAH",
                    tipo="ACNS",
                    medida_concreta="Bloques de ensayo de 10 minutos con checklist visual.",
                )
            ],
            salvaguarda_digital=SalvaguardaDigitalYPrivacidad(
                uso_dispositivos_aula="Equipos corporativos compartidos supervisados (art. 4.3.c D. 64/2025).",
                incluye_grabacion_evaluable=True,
                grabacion_con_dispositivo_corporativo=True,
                custodia_en_educamadrid=True,
            ),
            evaluacion_docente=EvaluacionPracticaDocente(
                indicadores_logro=["Minutaje realista", "Clima de ensayo", "Eficacia DUA"]
            ),
            sesiones=[
                Sesion(
                    numero=1,
                    titulo="Reto y teoría de los afectos",
                    fase=FasePedagogica.MOTIVACION,
                    agrupamientos=[TipoAgrupamiento.GRAN_GRUPO],
                    actividades=["Visionado de escena muda y lectura"],
                    recursos_necesarios=["Equipos corporativos"],
                ),
                Sesion(
                    numero=2,
                    titulo="Práctica de ostinatos",
                    fase=FasePedagogica.EXPLORACION,
                    agrupamientos=[TipoAgrupamiento.PEQUENO_GRUPO],
                    actividades=["Ensayo multinivel por roles"],
                    recursos_necesarios=["Instrumental Orff"],
                ),
                Sesion(
                    numero=3,
                    titulo="Montaje de la sonorización",
                    fase=FasePedagogica.APLICACION,
                    agrupamientos=[TipoAgrupamiento.PEQUENO_GRUPO],
                    actividades=["Sincronización con imagen"],
                    recursos_necesarios=["Instrumental Orff"],
                ),
                Sesion(
                    numero=4,
                    titulo="Estreno y coevaluación",
                    fase=FasePedagogica.CONCLUSION,
                    agrupamientos=[TipoAgrupamiento.GRAN_GRUPO],
                    actividades=["Interpretación final y diana"],
                    recursos_necesarios=["Instrumental Orff"],
                ),
            ],
        )

    def generar_estructurado(
        self,
        prompt_sistema: str,
        prompt_usuario: str,
        esquema: type[T],
    ) -> T:
        if esquema is SituacionAprendizaje:
            self._llamadas_sda += 1
            con_error = self.simular_error_inicial and self._llamadas_sda == 1
            return self._construir_sda(con_error_contenido=con_error)  # type: ignore[return-value]

        if esquema is DictamenInspector:
            dictamen = DictamenInspector(
                aprobado=True,
                errores_criticos=[],
                advertencias_profesor=[
                    "Verifica que la grabación se realice solo con dispositivo corporativo y se custodie en EducaMadrid.",
                    "Si decides difundir el vídeo fuera del aula, recaba consentimiento expreso (>=14 alumno; <14 tutores).",
                ],
                sugerencias_mejora=[],
            )
            return dictamen  # type: ignore[return-value]

        raise NotImplementedError(f"Esquema no soportado en MockAIAdapter: {esquema}")