import ast
import json
import re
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
from domain.models.submodelos import (
    EntradaCueSheet,
    EvaluacionIdea,
    IdeaConceptoSdA,
    ItemRubricaAlumnado,
    LluviaIdeas,
    MaterialAlumnado,
    PlanEvaluacion,
    PlanInclusionYDigital,
    PropuestaCreativa,
    RolEquipoAlumnado,
    SeleccionConcepto,
    SesionAlumnado,
)

T = TypeVar("T", bound=BaseModel)


class MockAIAdapter:
    """Adaptador determinista para tests unitarios y Modo Demo sin coste de API."""

    def __init__(self, simular_error_inicial: bool = False) -> None:
        self._simular_error_inicial = simular_error_inicial
        self._llamadas_sda = 0
        self._llamadas_eval = 0

    def generar_estructurado(
        self,
        prompt_sistema: str,
        prompt_usuario: str,
        esquema: type[T],
        temperatura: float = 0.4,
    ) -> T:
        _ = (prompt_sistema, temperatura)

        if esquema is LluviaIdeas:
            return esquema.model_validate(self._mock_lluvia_ideas().model_dump())

        if esquema is SeleccionConcepto:
            return esquema.model_validate(self._mock_seleccion_concepto().model_dump())

        if esquema is PropuestaCreativa:
            num_sesiones = self._extraer_num_sesiones(prompt_usuario, default=6)
            recursos = self._extraer_inventario(prompt_usuario)
            return esquema.model_validate(
                self._mock_propuesta_creativa(num_sesiones, recursos).model_dump()
            )

        if esquema is PlanInclusionYDigital:
            return esquema.model_validate(self._mock_plan_inclusion().model_dump())

        if esquema is PlanEvaluacion:
            self._llamadas_eval += 1
            inyectar_error = self._simular_error_inicial and self._llamadas_eval == 1
            return esquema.model_validate(self._mock_plan_evaluacion(inyectar_error).model_dump())

        if esquema is MaterialAlumnado:
            return esquema.model_validate(self._mock_material_alumnado().model_dump())

        if esquema is DictamenInspector:
            hay_errores = (
                "Errores deterministas detectados por codigo: []" not in prompt_usuario
                and "Errores detectados por validador determinista: []" not in prompt_usuario
                and (
                    "MUS.99.FAKE" in prompt_usuario
                    or "no figura en el inventario" in prompt_usuario
                )
            )
            dictamen = DictamenInspector(
                aprobado=not hay_errores,
                errores_criticos=(
                    ["Se detectaron códigos curriculares no válidos en la propuesta."]
                    if hay_errores
                    else []
                ),
                sugerencias_mejora=(
                    [
                        ("Sustituir cualquier código inexistente por códigos oficiales "
                        "del Decreto 65/2022.")
                    ]
                    if hay_errores
                    else []
                ),
                advertencias_profesor=[
                    ("Verifique que las grabaciones evaluables se custodian exclusivamente "
                    "en EducaMadrid."),
                    ("Revise la adecuación de las partituras adaptadas para el alumnado "
                    "con DEA/TDAH."),
                ],
            )
            return esquema.model_validate(dictamen.model_dump())

        if esquema is SituacionAprendizaje:
            self._llamadas_sda += 1
            num_sesiones = self._extraer_num_sesiones(prompt_usuario, default=4)
            recursos = self._extraer_inventario(prompt_usuario)
            inyectar_error = self._simular_error_inicial and self._llamadas_sda == 1
            sda = self._mock_sda_completa(
                num_sesiones=num_sesiones,
                recursos=recursos,
                con_error=inyectar_error,
            )
            return esquema.model_validate(sda.model_dump())

        raise ValueError(f"Esquema no soportado en MockAIAdapter: {esquema.__name__}")

    @staticmethod
    def _extraer_num_sesiones(texto: str, default: int) -> int:
        match = re.search(r"Numero exacto de sesiones:\s*(\d+)", texto)
        if match:
            return max(4, int(match.group(1)))
        match_json = re.search(r'"sesiones_disponibles":\s*(\d+)', texto)
        if match_json:
            return max(4, int(match_json.group(1)))
        return default

    @staticmethod
    def _extraer_inventario(texto: str) -> list[str]:
        match = re.search(r"Inventario EXACTO permitido:\s*(\[.*?\])", texto)
        if match:
            try:
                parsed = ast.literal_eval(match.group(1))
                if isinstance(parsed, list) and parsed:
                    return [str(x) for x in parsed]
            except (SyntaxError, ValueError):
                pass

        match_json = re.search(r'"instrumental_disponible"\s*:\s*(\[.*?\])', texto, re.DOTALL)
        if match_json:
            try:
                parsed_json = json.loads(match_json.group(1))
                if isinstance(parsed_json, list) and parsed_json:
                    return [str(x) for x in parsed_json]
            except json.JSONDecodeError:
                pass

        return ["Instrumental Orff"]

    @staticmethod
    def _construir_sesiones(num_sesiones: int, recursos: list[str]) -> list[Sesion]:
        recurso_base = recursos[0] if recursos else "Instrumental Orff"
        sesiones: list[Sesion] = []
        for idx in range(1, num_sesiones + 1):
            if idx == 1:
                fase = FasePedagogica.MOTIVACION
                titulo = "Activación: Afectos Barrocos y escena muda"
                agrup = [TipoAgrupamiento.GRAN_GRUPO, TipoAgrupamiento.PAREJAS]
                acts = [
                    "[15 min] Visionado de escena muda de Méliès con dos músicas contrastadas.",
                    "[20 min] Lectura guiada sobre la Teoría de los Afectos y el Canon de Pachelbel.",
                    "[10 min] Debate por parejas sobre contrastes dinámicos forte/piano.",
                ]
            elif idx == num_sesiones:
                fase = FasePedagogica.CONCLUSION
                titulo = "Estreno en directo y diana de coevaluación"
                agrup = [TipoAgrupamiento.GRAN_GRUPO]
                acts = [
                    "[25 min] Interpretación y grabación corporativa en directo de cada equipo.",
                    "[15 min] Coevaluación entre iguales con diana rápida y cierre metacognitivo.",
                ]
            elif idx == 2:
                fase = FasePedagogica.EXPLORACION
                titulo = "Taller del ostinato y lectura rítmico-melódica"
                agrup = [TipoAgrupamiento.GRAN_GRUPO, TipoAgrupamiento.PEQUENO_GRUPO]
                acts = [
                    "[20 min] Lectura práctica del bajo ostinato del Canon de Pachelbel.",
                    "[25 min] Reparto de roles multinivel y diseño del guion sonoro (Cue Sheet).",
                ]
            else:
                fase = FasePedagogica.APLICACION
                titulo = f"Laboratorio sonoro y ensayo sincronizado (Fase {idx - 2})"
                agrup = [TipoAgrupamiento.PEQUENO_GRUPO]
                acts = [
                    "[25 min] Ensayo por equipos sincronizando instrumental Orff y efectos Foley.",
                    "[15 min] Ajuste de dinámicas en eco y retroalimentación entre pares.",
                ]

            sesiones.append(
                Sesion(
                    numero=idx,
                    titulo=titulo,
                    duracion_minutos=50,
                    fase=fase,
                    agrupamientos=agrup,
                    actividades=acts,
                    tiempo_montaje_recogida_min=5,
                    recursos_necesarios=[recurso_base],
                )
            )
        return sesiones

    @staticmethod
    def _mock_lluvia_ideas() -> LluviaIdeas:
        return LluviaIdeas(
            ideas=[
                IdeaConceptoSdA(
                    id_idea="IDEA_1",
                    titulo_provisional="Afectos Barrocos en el Cine Mudo (Estudio Foley)",
                    enfoque_metodologico="Aprendizaje basado en retos y creación sonora sincronizada.",
                    repertorio_y_obras=[
                        "Canon en Re mayor de J. Pachelbel",
                        "El Invierno (Las Cuatro Estaciones) de A. Vivaldi",
                    ],
                    materiales_necesarios=["Instrumental Orff", "Pequena percusion"],
                    producto_final_propuesto=(
                        "Sonorización en directo de una microescena muda de 60 segundos."
                    ),
                    gancho_3eso="Convertir el aula en un estudio de cine y efectos Foley en vivo.",
                    riesgos_aula="Controlar los tiempos de montaje para que todos los grupos actúen.",
                ),
                IdeaConceptoSdA(
                    id_idea="IDEA_2",
                    titulo_provisional="Batalla de Cortes Barrocas: Concierto Comentado",
                    enfoque_metodologico="Gamificación histórica y simulación de capillas musicales.",
                    repertorio_y_obras=[
                        "Minueto de los Reales Fuegos Artificiales de G. F. Händel",
                        "Che si può fare de Barbara Strozzi",
                    ],
                    materiales_necesarios=["Instrumental Orff", "Pequena percusion"],
                    producto_final_propuesto=(
                        "Concierto comentado con duelo estilístico entre cortes europeas."
                    ),
                    gancho_3eso="Competir por equipos defendiendo el estilo de su corte barroca.",
                    riesgos_aula="Requiere equilibrar el tiempo de presentación oral y ejecución.",
                ),
                IdeaConceptoSdA(
                    id_idea="IDEA_3",
                    titulo_provisional="Podcast Barroco: La Manipulación Emocional Hoy",
                    enfoque_metodologico="Investigación guiada y producción radiofónica escolar.",
                    repertorio_y_obras=[
                        "Toccata y Fuga en Re menor BWV 565 de J. S. Bach",
                        "Lascia ch'io pianga de G. F. Händel",
                    ],
                    materiales_necesarios=["Equipos corporativos con software de audio"],
                    producto_final_propuesto=(
                        "Episodio de podcast de 3 minutos con ejemplos tocados en el aula."
                    ),
                    gancho_3eso="Conectar memes, publicidad y videojuegos con la retórica barroca.",
                    riesgos_aula="Dependencia alta de equipos informáticos si hay pocos ordenadores.",
                ),
            ]
        )

    @staticmethod
    def _mock_seleccion_concepto() -> SeleccionConcepto:
        return SeleccionConcepto(
            evaluaciones=[
                EvaluacionIdea(
                    id_idea="IDEA_1",
                    viabilidad_tiempo_aula=5,
                    ajuste_inventario=5,
                    potencial_creativo=5,
                    alineacion_curricular=5,
                    fortalezas="Alta implicación práctica y encaje exacto en 6 sesiones.",
                    debilidades="Exige cronometrar estrictamente el estreno de la última sesión.",
                ),
                EvaluacionIdea(
                    id_idea="IDEA_2",
                    viabilidad_tiempo_aula=4,
                    ajuste_inventario=5,
                    potencial_creativo=4,
                    alineacion_curricular=5,
                    fortalezas="Visibiliza a compositoras como Barbara Strozzi.",
                    debilidades="Menor atractivo tecnológico que la sonorización audiovisual.",
                ),
                EvaluacionIdea(
                    id_idea="IDEA_3",
                    viabilidad_tiempo_aula=3,
                    ajuste_inventario=3,
                    potencial_creativo=4,
                    alineacion_curricular=4,
                    fortalezas="Conexión directa con publicidad y redes sociales.",
                    debilidades="Riesgo de cuello de botella con los ordenadores corporativos.",
                ),
            ],
            id_idea_ganadora="IDEA_1",
            justificacion_seleccion=(
                "IDEA_1 maximiza la práctica instrumental cooperativa, se ajusta al inventario real "
                "y ofrece un producto acotado y viable en 50 minutos."
            ),
            elementos_rescatados_de_otras_ideas=[
                "Incluir la figura de Barbara Strozzi (de IDEA_2) en la lectura inicial."
            ],
            brief_consolidado=(
                "Desarrollar una sonorización en directo de 60 segundos basada en el Canon de "
                "Pachelbel y contrastes de Vivaldi, incorporando una lectura sobre Barbara Strozzi."
            ),
        )

    def _mock_propuesta_creativa(
        self, num_sesiones: int, recursos: list[str]
    ) -> PropuestaCreativa:
        return PropuestaCreativa(
            titulo="Afectos Barrocos en el Cine Mudo: Estudio Foley 3º ESO",
            justificacion_vida_cotidiana=(
                "El alumnado consume vídeo a diario sin percibir cómo la música dirige sus emociones; "
                "descodificar los afectos barrocos desarrolla escucha crítica."
            ),
            reto_autentico=(
                "Sonorizar en directo una microescena muda de 60 segundos aplicando contrastes "
                "y afectos del Barroco con roles cooperativos multinivel."
            ),
            producto_final=(
                "Interpretación y grabación en directo de una microescena muda de 60 segundos."
            ),
            rol_profesional_simulado="Estudio de Foley y Composición Audiovisual",
            actividad_comprension_lectora=(
                "Lectura guiada sobre la Teoría de los Afectos y Barbara Strozzi con glosario visual."
            ),
            aportacion_proyectos_colaborativos_5_porciento=(
                "Creación de un banco de escenas sonorizadas compartido con el aula de Lengua."
            ),
            elementos_transversales=["Comprensión lectora", "Igualdad y referentes femeninos"],
            conexion_interdisciplinar="Lengua Castellana y Literatura (narrativa audiovisual)",
            sesiones=self._construir_sesiones(num_sesiones, recursos),
        )

    @staticmethod
    def _mock_plan_inclusion() -> PlanInclusionYDigital:
        return PlanInclusionYDigital(
            medidas_dua=[
                MedidaDUA(
                    principio=PrincipioDUA.IMPLICACION,
                    barrera_detectada="Baja motivación inicial hacia la música histórica barroca.",
                    accion_aula="Elección guiada de microescenas mudas y roles de estudio de cine.",
                ),
                MedidaDUA(
                    principio=PrincipioDUA.REPRESENTACION,
                    barrera_detectada="Sobrecarga textual en definiciones musicales abstractas.",
                    accion_aula="Partituras con código de colores y musicograma visual en pizarra.",
                ),
                MedidaDUA(
                    principio=PrincipioDUA.ACCION_EXPRESION,
                    barrera_detectada="Inseguridad escénica al tocar un instrumento melódico solo.",
                    accion_aula="Roles flexibles: ostinato grave Orff, Foley rítmico o dirección.",
                ),
            ],
            enriquecimiento_aacc_conservatorio=(
                "Composición de un bajo cifrado sobre el ostinato de Pachelbel e improvisación "
                "de ornamentación barroca en la voz superior."
            ),
            adaptaciones_neae=[
                AdaptacionNEAE(
                    perfil_destinatario="DEA/TDAH",
                    tipo="ordinaria_acceso",
                    medida_concreta="Instrucciones en bloques de 10 minutos y partitura ampliada.",
                )
            ],
            salvaguarda_digital=SalvaguardaDigitalYPrivacidad(
                usa_moviles_personales=False,
                exige_deberes_digitales_casa=False,
                uso_dispositivos_aula="Equipos corporativos del aula supervisados en horario lectivo.",
                incluye_grabacion_evaluable=True,
                grabacion_con_dispositivo_corporativo=True,
                custodia_en_educamadrid=True,
                difusion_externa_prevista=False,
            ),
            licencias_y_propiedad_intelectual=(
                "Uso exclusivo de obras barrocas en dominio público y clips con licencia CC-BY-SA."
            ),
        )

    @staticmethod
    def _mock_plan_evaluacion(con_error: bool = False) -> PlanEvaluacion:
        niveles = NivelDesempeno(
            iniciado="Identifica un único rasgo barroco con apoyo visual constante del docente.",
            en_proceso="Reconoce rasgos básicos del estilo barroco y los relaciona con una emoción.",
            adquirido="Analiza correctamente los contrastes barrocos y justifica su uso expresivo.",
            avanzado="Integra con precisión terminología barroca y justifica decisiones musicales.",
        )
        return PlanEvaluacion(
            objetivos_etapa=["l", "b", "e"],
            descriptores_operativos=["CCL1", "CD1", "CCEC1"],
            competencias_especificas=["CE.1", "CE.3"],
            contenidos=["MUS.3.A.1", "MUS.99.FAKE"] if con_error else ["MUS.3.A.1", "MUS.3.B.1"],
            criterios_evaluacion=[
                CriterioEvaluacionSdA(
                    codigo="CE.1.1",
                    competencia_especifica_padre="CE.1",
                    ponderacion=40.0,
                    tipo_instrumento=TipoInstrumento.LISTA_COTEJO,
                    nombre_instrumento="Lista de cotejo de escucha barroca",
                    rubrica_niveles=niveles,
                ),
                CriterioEvaluacionSdA(
                    codigo="CE.3.1",
                    competencia_especifica_padre="CE.3",
                    ponderacion=60.0,
                    tipo_instrumento=TipoInstrumento.PRUEBA_PRACTICA,
                    nombre_instrumento="Prueba práctica de sonorización en directo",
                    rubrica_niveles=niveles,
                ),
            ],
            incluye_autoevaluacion_y_coevaluacion=True,
            evaluacion_docente=EvaluacionPracticaDocente(
                indicadores_logro=[
                    "Adecuación del minutaje real a las sesiones de 50 minutos.",
                    "Participación efectiva de todo el alumnado mediante roles multinivel.",
                    "Claridad de los criterios observables en la rúbrica.",
                ]
            ),
        )

    @staticmethod
    def _mock_material_alumnado() -> MaterialAlumnado:
        return MaterialAlumnado(
            titulo_cercano="¡Silencio, se graba! Banda sonora barroca en directo",
            mision_equipo=(
                "Vuestro equipo es un estudio de sonido: vais a dar vida musical en directo "
                "a una escena de cine mudo de 60 segundos usando trucos del Barroco."
            ),
            producto_a_entregar="Actuación en directo de 60 segundos grabada en clase.",
            actividad_lectura_cercana=(
                "Leed la ficha sobre cómo los músicos barrocos y Barbara Strozzi provocaban "
                "emociones concretas, y completad el mapa de palabras clave."
            ),
            tabla_roles=[
                RolEquipoAlumnado(
                    nombre_rol="Base Ostinato",
                    responsabilidades="Mantiene el pulso estable y repite el patrón grave de Pachelbel.",
                ),
                RolEquipoAlumnado(
                    nombre_rol="Artista Foley",
                    responsabilidades="Crea efectos de sonido sincronizados con los gestos en pantalla.",
                ),
                RolEquipoAlumnado(
                    nombre_rol="Dirección y Dinámicas",
                    responsabilidades="Marca las entradas, silencios y cambios forte/piano al grupo.",
                ),
            ],
            guion_trabajo_cue_sheet=[
                EntradaCueSheet(
                    bloque_o_tiempo="0:00 - 0:20",
                    que_ocurre="Presentación tranquila del personaje en pantalla.",
                    recurso_musical_o_efecto="Ostinato suave en piano y pasos con pequeña percusión.",
                    responsable_rol="Base Ostinato + Artista Foley",
                ),
                EntradaCueSheet(
                    bloque_o_tiempo="0:20 - 0:45",
                    que_ocurre="Conflicto repentino o persecución cómica.",
                    recurso_musical_o_efecto="Contraste súbito en forte con ritmo acelerado.",
                    responsable_rol="Dirección y Dinámicas",
                ),
                EntradaCueSheet(
                    bloque_o_tiempo="0:45 - 1:00",
                    que_ocurre="Resolución final de la escena.",
                    recurso_musical_o_efecto="Cadencia final clara y golpe seco de cierre.",
                    responsable_rol="Todo el equipo",
                ),
            ],
            hoja_ruta_sesiones=[
                SesionAlumnado(
                    numero=1,
                    titulo="Descubrimos el truco del cine mudo",
                    mision_del_dia="Comprobar cómo la música cambia una misma escena.",
                    pasos_practicos=["Ver la escena sin sonido", "Completar el mapa de afectos"],
                ),
                SesionAlumnado(
                    numero=2,
                    titulo="Reparto de roles y patrón de Pachelbel",
                    mision_del_dia="Dominar el pulso base y rellenar el guion sonoro.",
                    pasos_practicos=["Elegir roles del equipo", "Escribir vuestro Cue Sheet"],
                ),
                SesionAlumnado(
                    numero=3,
                    titulo="Laboratorio de ensayos y efectos Foley",
                    mision_del_dia="Sincronizar música y efectos con la pantalla.",
                    pasos_practicos=["Probar objetos para Foley", "Ensayar los contrastes forte/piano"],
                ),
                SesionAlumnado(
                    numero=4,
                    titulo="¡Estreno en directo!",
                    mision_del_dia="Interpretar vuestra banda sonora y valorar a otros equipos.",
                    pasos_practicos=["Actuación de 60 segundos", "Rellenar la diana de coevaluación"],
                ),
            ],
            rubrica_alumnado=[
                ItemRubricaAlumnado(
                    que_se_evalua="Reconocimiento de trucos barrocos",
                    peso_porcentaje=40.0,
                    nivel_excelente_en_tus_palabras=(
                        "Explicamos con claridad qué afecto usamos y por qué encaja en la escena."
                    ),
                ),
                ItemRubricaAlumnado(
                    que_se_evalua="Interpretación y sincronía en directo",
                    peso_porcentaje=60.0,
                    nivel_excelente_en_tus_palabras=(
                        "Mantenemos el pulso, respetamos las entradas y cada rol cumple su parte."
                    ),
                ),
            ],
        )

    def _mock_sda_completa(
        self, num_sesiones: int, recursos: list[str], con_error: bool
    ) -> SituacionAprendizaje:
        propuesta = self._mock_propuesta_creativa(num_sesiones, recursos)
        inclusion = self._mock_plan_inclusion()
        evaluacion = self._mock_plan_evaluacion(con_error=con_error)
        return SituacionAprendizaje(
            titulo=propuesta.titulo,
            contexto=ContextoCentro(
                nombre_centro="IES Ejemplo Madrid",
                sesiones_disponibles=num_sesiones,
                instrumental_disponible=recursos,
                perfil_alumnado_anonimizado="26 alumnos; 2 con DEA/TDAH y 1 de conservatorio.",
                tiene_alumnado_neae=True,
            ),
            justificacion_vida_cotidiana=propuesta.justificacion_vida_cotidiana,
            reto_autentico=propuesta.reto_autentico,
            producto_final=propuesta.producto_final,
            rol_profesional_simulado=propuesta.rol_profesional_simulado,
            actividad_comprension_lectora=propuesta.actividad_comprension_lectora,
            aportacion_proyectos_colaborativos_5_porciento=(
                propuesta.aportacion_proyectos_colaborativos_5_porciento
            ),
            licencias_y_propiedad_intelectual=inclusion.licencias_y_propiedad_intelectual,
            elementos_transversales=propuesta.elementos_transversales,
            conexion_interdisciplinar=propuesta.conexion_interdisciplinar,
            objetivos_etapa=evaluacion.objetivos_etapa,
            descriptores_operativos=evaluacion.descriptores_operativos,
            competencias_especificas=evaluacion.competencias_especificas,
            contenidos=evaluacion.contenidos,
            criterios_evaluacion=evaluacion.criterios_evaluacion,
            medidas_dua=inclusion.medidas_dua,
            enriquecimiento_aacc_conservatorio=inclusion.enriquecimiento_aacc_conservatorio,
            adaptaciones_neae=inclusion.adaptaciones_neae,
            salvaguarda_digital=inclusion.salvaguarda_digital,
            incluye_autoevaluacion_y_coevaluacion=evaluacion.incluye_autoevaluacion_y_coevaluacion,
            evaluacion_docente=evaluacion.evaluacion_docente,
            sesiones=propuesta.sesiones,
        )