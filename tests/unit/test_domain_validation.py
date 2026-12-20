from pathlib import Path

import pytest
from pydantic import ValidationError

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
from domain.services.normativa_validator import NormativaValidator

RUTA_CURRICULO_MADRID_3ESO = (
    Path(__file__).resolve().parents[2] / "data" / "curriculos" / "madrid_eso_3_musica_65_2022.json"
)


def _rubrica_base() -> NivelDesempeno:
    return NivelDesempeno(
        iniciado="Identifica rasgos básicos y participa en la sonorización solo con guía constante.",
        en_proceso="Relaciona música e imagen y aplica técnicas instrumentales con imprecisiones.",
        adquirido="Explica la función musical en su contexto e interpreta con precisión y control escénico.",
        avanzado="Integra rasgos estilísticos barrocos y audiovisuales con alta expresividad y autonomía.",
    )


def _crear_sda_base(**overrides) -> SituacionAprendizaje:
    datos = {
        "titulo": "Paisajes sonoros en escena: del Barroco a la música audiovisual",
        "contexto": ContextoCentro(
            nombre_centro="IES Ejemplo Madrid",
            curso="3º ESO",
            sesiones_disponibles=4,
            instrumental_disponible=[
                "Instrumental Orff",
                "Pequeña percusión",
                "Equipos corporativos con software de audio",
            ],
            perfil_alumnado_anonimizado="26 alumnos; 2 con DEA/TDAH y 1 alumno de 3º EE.PP. de Conservatorio.",
            tiene_alumnado_neae=True,
        ),
        "justificacion_vida_cotidiana": (
            "El alumnado consume música audiovisual diariamente; conectar la teoría de los afectos barroca "
            "con las bandas sonoras actuales dota de sentido histórico a su escucha cotidiana."
        ),
        "reto_autentico": "Sonorizar en directo una escena muda aplicando recursos expresivos del Barroco y del cine.",
        "producto_final": "Sonorización en directo con instrumental Orff, voz y percusión corporal.",
        "rol_profesional_simulado": "Estudio de dirección y diseño sonoro escénico",
        "actividad_comprension_lectora": "Lectura guiada de notas al programa y glosario de términos barrocos y audiovisuales.",
        "aportacion_proyectos_colaborativos_5_porciento": "Proyecto colaborativo de 4 sesiones integrado en el 5% anual.",
        "licencias_y_propiedad_intelectual": "Uso exclusivo de obras de dominio público (Barroco) y licencias Creative Commons (art. 32.3 RDL 1/1996).",
        "elementos_transversales": ["Comprensión lectora", "Igualdad de género (compositoras barrocas)", "Uso seguro TIC"],
        "conexion_interdisciplinar": "Geografía e Historia y Lengua Castellana",
        "objetivos_etapa": ["l", "b", "e"],
        "descriptores_operativos": ["CCL2", "CD2", "CPSAA3", "CC1", "CCEC1", "CCEC4"],
        "competencias_especificas": ["CE.1", "CE.3", "CE.4"],
        "contenidos": ["MUS.3.A.2", "MUS.3.B.3", "MUS.3.C.1", "MUS.3.C.2"],
        "criterios_evaluacion": [
            CriterioEvaluacionSdA(
                codigo="CE.1.2",
                competencia_especifica_padre="CE.1",
                ponderacion=30.0,
                tipo_instrumento=TipoInstrumento.LISTA_COTEJO,
                nombre_instrumento="Guía de audición y notas al programa",
                rubrica_niveles=_rubrica_base(),
            ),
            CriterioEvaluacionSdA(
                codigo="CE.3.3",
                competencia_especifica_padre="CE.3",
                ponderacion=35.0,
                tipo_instrumento=TipoInstrumento.RUBRICA,
                nombre_instrumento="Rúbrica de interpretación y control escénico",
                rubrica_niveles=_rubrica_base(),
            ),
            CriterioEvaluacionSdA(
                codigo="CE.4.1",
                competencia_especifica_padre="CE.4",
                ponderacion=35.0,
                tipo_instrumento=TipoInstrumento.PORTFOLIO,
                nombre_instrumento="Cuaderno de producción sonora grupal",
                rubrica_niveles=_rubrica_base(),
            ),
        ],
        "medidas_dua": [
            MedidaDUA(
                principio=PrincipioDUA.IMPLICACION,
                barrera_detectada="Miedo escénico ante la interpretación frente al grupo.",
                accion_aula="Ensayos previos en parejas antes del montaje conjunto en gran grupo.",
            ),
            MedidaDUA(
                principio=PrincipioDUA.REPRESENTACION,
                barrera_detectada="Dificultad de lectura en partitura convencional.",
                accion_aula="Partituras codificadas por color y audición modelo en pizarra digital.",
            ),
            MedidaDUA(
                principio=PrincipioDUA.ACCION_EXPRESION,
                barrera_detectada="Barrera motora fina en instrumentos de láminas.",
                accion_aula="Roles multinivel con percusión corporal, ostinatos sencillos o baquetas adaptadas.",
            ),
        ],
        "enriquecimiento_aacc_conservatorio": (
            "Elaboración de un arreglo armónico a dos voces y rol de dirección de ensayo en pequeño grupo (Plan IncluYO)."
        ),
        "adaptaciones_neae": [
            AdaptacionNEAE(
                perfil_destinatario="DEA/TDAH",
                tipo="ACNS",
                medida_concreta="Secuenciación de ensayos en bloques de 10 minutos con checklist visual.",
            )
        ],
        "salvaguarda_digital": SalvaguardaDigitalYPrivacidad(
            usa_moviles_personales=False,
            exige_deberes_digitales_casa=False,
            uso_dispositivos_aula="Equipos corporativos compartidos bajo supervisión docente (art. 4.3.c Decreto 64/2025).",
            incluye_grabacion_evaluable=True,
            grabacion_con_dispositivo_corporativo=True,
            custodia_en_educamadrid=True,
            difusion_externa_prevista=False,
        ),
        "evaluacion_docente": EvaluacionPracticaDocente(
            indicadores_logro=[
                "Adecuación del minutaje de montaje y recogida del instrumental Orff.",
                "Grado de autonomía y respeto en los ensayos cooperativos.",
                "Efectividad de las medidas DUA y de enriquecimiento AACC.",
            ]
        ),
        "sesiones": [
            Sesion(
                numero=1,
                titulo="Teoría de los afectos y reto audiovisual",
                fase=FasePedagogica.MOTIVACION,
                agrupamientos=[TipoAgrupamiento.GRAN_GRUPO],
                actividades=["Lectura de notas al programa y visionado de escena muda"],
                recursos_necesarios=["Equipos corporativos con software de audio"],
            ),
            Sesion(
                numero=2,
                titulo="Exploración rítmica y arreglos multinivel",
                fase=FasePedagogica.EXPLORACION,
                agrupamientos=[TipoAgrupamiento.PAREJAS, TipoAgrupamiento.PEQUENO_GRUPO],
                actividades=["Práctica de ostinatos barrocos y reparto de roles"],
                recursos_necesarios=["Instrumental Orff", "Pequeña percusión"],
            ),
            Sesion(
                numero=3,
                titulo="Montaje de la sonorización",
                fase=FasePedagogica.APLICACION,
                agrupamientos=[TipoAgrupamiento.PEQUENO_GRUPO],
                actividades=["Sincronización en directo de instrumental y voz"],
                recursos_necesarios=["Instrumental Orff", "Pequeña percusión"],
            ),
            Sesion(
                numero=4,
                titulo="Estreno, grabación corporativa y coevaluación",
                fase=FasePedagogica.CONCLUSION,
                agrupamientos=[TipoAgrupamiento.GRAN_GRUPO, TipoAgrupamiento.INDIVIDUAL],
                actividades=["Interpretación final y diana de autoevaluación/coevaluación"],
                recursos_necesarios=["Instrumental Orff"],
            ),
        ],
    }
    datos.update(overrides)
    return SituacionAprendizaje(**datos)


def test_sda_3eso_valida_contra_json_oficial_madrid():
    sda = _crear_sda_base()
    validador = NormativaValidator.desde_json(RUTA_CURRICULO_MADRID_3ESO)
    assert validador.auditar(sda) == []


def test_falla_si_falta_objetivo_etapa_l():
    with pytest.raises(ValidationError, match="objetivo de etapa 'l'"):
        _crear_sda_base(objetivos_etapa=["a", "b"])


def test_falla_si_usa_moviles_personales_decreto_64_2025():
    with pytest.raises(ValidationError, match="Decreto 64/2025"):
        SalvaguardaDigitalYPrivacidad(
            usa_moviles_personales=True,
            uso_dispositivos_aula="Móviles del alumnado como sonómetros.",
        )


def test_falla_si_exige_deberes_digitales_en_casa():
    with pytest.raises(ValidationError, match="art. 2.5 Decreto 64/2025"):
        SalvaguardaDigitalYPrivacidad(
            exige_deberes_digitales_casa=True,
            uso_dispositivos_aula="Trabajo digital evaluable en casa.",
        )


def test_falla_si_graba_con_movil_personal_docente_aepd_2026():
    with pytest.raises(ValidationError, match="Guía AEPD 2026"):
        SalvaguardaDigitalYPrivacidad(
            uso_dispositivos_aula="Grabación de práctica en aula.",
            incluye_grabacion_evaluable=True,
            grabacion_con_dispositivo_corporativo=False,
            custodia_en_educamadrid=True,
        )


def test_validador_json_detecta_contenido_inexistente():
    sda = _crear_sda_base(contenidos=["MUS.3.A.2", "MUS.9.Z.99"])
    validador = NormativaValidator.desde_json(RUTA_CURRICULO_MADRID_3ESO)
    errores = validador.auditar(sda)
    assert any("MUS.9.Z.99" in e for e in errores)

def test_falla_si_hay_competencia_especifica_huerfana():
    sda_base = _crear_sda_base()
    datos = sda_base.model_dump()
    ces_evaluadas = {c["competencia_especifica_padre"] for c in datos["criterios_evaluacion"]}
    ce_huerfana = next(ce for ce in ["CE.1", "CE.2", "CE.3", "CE.4"] if ce not in ces_evaluadas)
    datos["competencias_especificas"] = [*datos["competencias_especificas"], ce_huerfana]

    with pytest.raises(ValidationError, match="sin criterio de evaluacion asociado"):
        SituacionAprendizaje.model_validate(datos)


def test_validador_ignora_tildes_y_mayusculas_en_inventario():
    validador = NormativaValidator.desde_json(RUTA_CURRICULO_MADRID_3ESO)
    sda = _crear_sda_base()
    sda.contexto.instrumental_disponible.append("Pequena percusion")
    sda.sesiones[0].recursos_necesarios.append("Pequeña percusión")

    errores = validador.auditar(sda, contexto_original=sda.contexto)
    assert not any("Pequeña percusión" in e for e in errores)


def test_validador_detecta_manipulacion_del_inventario_original():
    validador = NormativaValidator.desde_json(RUTA_CURRICULO_MADRID_3ESO)
    sda = _crear_sda_base()
    contexto_original = sda.contexto.model_copy(deep=True)

    # Simulamos que el Consejo Escolar "hace trampas" añadiendo recursos inventados
    sda.contexto.instrumental_disponible.append("Pizarra digital inventada")

    errores = validador.auditar(sda, contexto_original=contexto_original)
    assert any("modificado respecto al original" in e for e in errores)