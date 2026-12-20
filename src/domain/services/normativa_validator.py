import json
import unicodedata
from pathlib import Path

from domain.models.sda import ContextoCentro, SituacionAprendizaje


def _normalizar_texto(texto: str) -> str:
    """Elimina tildes, pasa a minusculas y colapsa espacios para comparar recursos."""
    sin_tildes = "".join(
        c for c in unicodedata.normalize("NFD", texto) if unicodedata.category(c) != "Mn"
    )
    return " ".join(sin_tildes.lower().split())

class NormativaValidator:
    def __init__(
        self,
        codigos_descriptores_validos: set[str],
        codigos_ce_validos: set[str],
        codigos_criterios_validos: set[str],
        codigos_contenidos_validos: set[str],
        mapa_ce_a_criterios: dict[str, set[str]],
    ) -> None:
        self.codigos_descriptores_validos = codigos_descriptores_validos
        self.codigos_ce_validos = codigos_ce_validos
        self.codigos_criterios_validos = codigos_criterios_validos
        self.codigos_contenidos_validos = codigos_contenidos_validos
        self.mapa_ce_a_criterios = mapa_ce_a_criterios

    @classmethod
    def desde_json(cls, ruta_curriculo: Path) -> "NormativaValidator":
        datos = json.loads(ruta_curriculo.read_text(encoding="utf-8"))
        ces = datos["competencias_especificas"]
        mapa_ce_criterios = {ce: set(info["criterios"].keys()) for ce, info in ces.items()}
        todos_criterios = {c for crits in mapa_ce_criterios.values() for c in crits}

        return cls(
            codigos_descriptores_validos=set(datos["descriptores_operativos_validos"]),
            codigos_ce_validos=set(ces.keys()),
            codigos_criterios_validos=todos_criterios,
            codigos_contenidos_validos=set(datos["contenidos"].keys()),
            mapa_ce_a_criterios=mapa_ce_criterios,
        )

    def auditar(
        self,
        sda: SituacionAprendizaje,
        contexto_original: ContextoCentro | None = None,
    ) -> list[str]:
        """Auditoria determinista de legalidad curricular, inmutabilidad y viabilidad de aula."""
        errores: list[str] = []

        # 0. Inmutabilidad del contexto del docente (evita que un agente altere el inventario)
        contexto_ref = contexto_original or sda.contexto
        if contexto_original is not None:
            inv_orig = {_normalizar_texto(r) for r in contexto_original.instrumental_disponible}
            inv_actual = {_normalizar_texto(r) for r in sda.contexto.instrumental_disponible}
            if inv_actual != inv_orig:
                errores.append(
                    "El inventario del centro fue modificado respecto al original del docente."
                )
            if sda.contexto.sesiones_disponibles != contexto_original.sesiones_disponibles:
                errores.append(
                    "El numero de sesiones disponibles fue alterado respecto al contexto original."
                )

        # 1. Descriptores operativos
        for desc in sda.descriptores_operativos:
            if desc not in self.codigos_descriptores_validos:
                errores.append(f"Descriptor operativo no reconocido en el curriculo: '{desc}'.")

        # 2. Competencias especificas
        for ce in sda.competencias_especificas:
            if ce not in self.codigos_ce_validos:
                errores.append(f"Competencia especifica inexistente en el curriculo: '{ce}'.")

        # 3. Contenidos oficiales
        for contenido in sda.contenidos:
            if contenido not in self.codigos_contenidos_validos:
                errores.append(f"Contenido no reconocido en el curriculo oficial: '{contenido}'.")

        # 4. Criterios de evaluacion y pertenencia a su CE padre
        for criterio in sda.criterios_evaluacion:
            if criterio.codigo not in self.codigos_criterios_validos:
                errores.append(
                    f"Criterio de evaluacion inexistente en el curriculo: '{criterio.codigo}'."
                )
            criterios_ce = self.mapa_ce_a_criterios.get(criterio.competencia_especifica_padre, set())
            if criterio.codigo not in criterios_ce:
                errores.append(
                    f"El criterio '{criterio.codigo}' no pertenece a la competencia "
                    f"'{criterio.competencia_especifica_padre}'."
                )

        # 5. Recursos por sesion normalizados (sin falsos fallos por tildes/mayusculas)
        inventario_norm = {_normalizar_texto(r) for r in contexto_ref.instrumental_disponible}
        for sesion in sda.sesiones:
            for recurso in sesion.recursos_necesarios:
                if _normalizar_texto(recurso) not in inventario_norm:
                    errores.append(
                        f"Sesión {sesion.numero} requiere '{recurso}', "
                        "pero no figura en el inventario del centro."
                    )

        return errores