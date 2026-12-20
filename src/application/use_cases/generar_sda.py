import json
from pathlib import Path

from pydantic import BaseModel, Field

from application.ports.ai_port import AIAssistantPort
from application.ports.knowledge_port import KnowledgeBasePort
from domain.models.sda import ContextoCentro, SituacionAprendizaje
from domain.models.submodelos import LluviaIdeas, MaterialAlumnado, SeleccionConcepto
from domain.services.normativa_validator import NormativaValidator


class DictamenInspector(BaseModel):
    """Salida estructurada del Consejo de Inspectores."""

    aprobado: bool
    errores_criticos: list[str] = Field(default_factory=list)
    advertencias_profesor: list[str] = Field(
        default_factory=list,
        description="Avisos para revisión humana (RGPD, enlaces, instrumental).",
    )
    sugerencias_mejora: list[str] = Field(default_factory=list)


class TrazaAgente(BaseModel):
    """Registro auditable de cada intervención del comité."""

    agente: str
    resumen: str
    errores_detectados: list[str] = Field(default_factory=list)


class ResultadoGeneracionSdA(BaseModel):
    sda: SituacionAprendizaje
    dictamen_final: DictamenInspector
    trazas: list[TrazaAgente]
    material_alumnado: MaterialAlumnado | None = None
    lluvia_ideas: LluviaIdeas | None = None
    seleccion_concepto: SeleccionConcepto | None = None


class GenerarSdAUseCase:
    """Orquesta Sala de Profesores -> Consejo de Inspectores -> Consejo Escolar."""

    def __init__(
        self,
        ai_port: AIAssistantPort,
        knowledge_port: KnowledgeBasePort,
        ruta_curriculo: Path,
    ) -> None:
        self.ai_port = ai_port
        self.knowledge_port = knowledge_port
        self.ruta_curriculo = ruta_curriculo
        self.validador = NormativaValidator.desde_json(ruta_curriculo)
        self._curriculo_texto = ruta_curriculo.read_text(encoding="utf-8")

    def ejecutar(
        self,
        contexto: ContextoCentro,
        idea_o_tema: str,
        top_k_rag: int = 4,
    ) -> ResultadoGeneracionSdA:
        trazas: list[TrazaAgente] = []

        # 0. Recuperar contexto del libro de texto / temario (RAG)
        fragmentos = self.knowledge_port.buscar(idea_o_tema, top_k=top_k_rag)
        contexto_rag = "\n".join(
            f"- [{f.fuente}, pág. {f.pagina}]: {f.texto}" for f in fragmentos
        ) or "Sin fragmentos de libro de texto aportados."

        # 1. SALA DE PROFESORES: Generación creativa y didáctica
        prompt_sala = (
            "Eres la Sala de Profesores de Música de 3º ESO (Madrid). "
            "Diseña una Situación de Aprendizaje competencial partiendo de las 4 CE, "
            "integrando lectura musical (art. 4.3), 5% proyectos, propiedad intelectual, "
            "DUA completo, enriquecimiento AACC/Conservatorio y cero móviles personales."
        )
        input_sala = (
            f"CONTEXTO CENTRO:\n{contexto.model_dump_json(indent=2)}\n\n"
            f"IDEA PREVIA:\n{idea_o_tema}\n\n"
            f"FRAGMENTOS DEL TEMARIO (RAG):\n{contexto_rag}\n\n"
            f"CURRÍCULO OFICIAL (JSON):\n{self._curriculo_texto}"
        )
        borrador = self.ai_port.generar_estructurado(
            prompt_sistema=prompt_sala,
            prompt_usuario=input_sala,
            esquema=SituacionAprendizaje,
        )
        trazas.append(
            TrazaAgente(
                agente="Sala de Profesores",
                resumen=f"Borrador inicial creado: '{borrador.titulo}'.",
            )
        )

        # 2. CONSEJO DE INSPECTORES: Filtro determinista + Auditoría semántica IA
        errores_deterministas = self.validador.auditar(borrador, contexto_original=contexto)

        prompt_inspector = (
            "Eres el Consejo de Inspectores de Educación de la Comunidad de Madrid. "
            "Audita la SdA frente al Decreto 65/2022, Orden 1712/2023, Decreto 23/2023 "
            "(Plan IncluYO), Decreto 64/2025 (digitalización) y Guía AEPD 2026. "
            "Genera advertencias claras para revisión humana del docente."
            "Nota normativa: el campo objetivos_etapa utiliza letras minusculas oficiales ('a' a 'n') del Decreto 65/2022; 'l' es obligatorio y valido."
        )
        input_inspector = (
            f"BORRADOR SdA:\n{borrador.model_dump_json(indent=2)}\n\n"
            f"ERRORES DETERMINISTAS DETECTADOS POR CÓDIGO:\n"
            f"{json.dumps(errores_deterministas, ensure_ascii=False)}"
        )
        dictamen = self.ai_port.generar_estructurado(
            prompt_sistema=prompt_inspector,
            prompt_usuario=input_inspector,
            esquema=DictamenInspector,
        )

        # Garantizamos que ningún error determinista quede oculto por el LLM
        errores_combinados = list(dict.fromkeys(errores_deterministas + dictamen.errores_criticos))
        dictamen = dictamen.model_copy(
            update={
                "errores_criticos": errores_combinados,
                "aprobado": len(errores_combinados) == 0 and dictamen.aprobado,
            }
        )
        trazas.append(
            TrazaAgente(
                agente="Consejo de Inspectores",
                resumen="Auditoría normativa y pedagógica completada.",
                errores_detectados=errores_combinados,
            )
        )

        # 3. CONSEJO ESCOLAR: Arbitraje de viabilidad y consolidación final
        if not dictamen.aprobado or dictamen.sugerencias_mejora:
            prompt_consejo = (
                "Eres el Consejo Escolar (árbitro de viabilidad). "
                "Corrige TODOS los errores críticos señalados por Inspección y ajusta "
                "recursos, tiempos y viabilidad real sin perder calidad pedagógica."
                "PROHIBIDO modificar el objeto 'contexto' ni añadir recursos a 'instrumental_disponible'; ajusta las sesiones al inventario real."
            )
            input_consejo = (
                f"BORRADOR ACTUAL:\n{borrador.model_dump_json(indent=2)}\n\n"
                f"DICTAMEN DE INSPECCIÓN:\n{dictamen.model_dump_json(indent=2)}\n\n"
                f"CURRÍCULO OFICIAL (JSON):\n{self._curriculo_texto}"
            )
            sda_final = self.ai_port.generar_estructurado(
                prompt_sistema=prompt_consejo,
                prompt_usuario=input_consejo,
                esquema=SituacionAprendizaje,
            )
            errores_post = self.validador.auditar(sda_final, contexto_original=contexto)
            dictamen = dictamen.model_copy(
                update={
                    "errores_criticos": errores_post,
                    "aprobado": len(errores_post) == 0,
                }
            )
            trazas.append(
                TrazaAgente(
                    agente="Consejo Escolar",
                    resumen="Borrador corregido y consolidado según dictamen.",
                    errores_detectados=errores_post,
                )
            )
        else:
            sda_final = borrador
            trazas.append(
                TrazaAgente(
                    agente="Consejo Escolar",
                    resumen="Aprobación directa sin modificaciones pendientes.",
                )
            )

        return ResultadoGeneracionSdA(
            sda=sda_final,
            dictamen_final=dictamen,
            trazas=trazas,
        )