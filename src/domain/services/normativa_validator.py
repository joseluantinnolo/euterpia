import json
from pathlib import Path
from typing import Dict, List, Set

from domain.models.sda import SituacionAprendizaje


class NormativaValidator:
    def __init__(
        self,
        codigos_descriptores_validos: Set[str],
        codigos_ce_validos: Set[str],
        codigos_criterios_validos: Set[str],
        codigos_contenidos_validos: Set[str],
        mapa_ce_a_criterios: Dict[str, Set[str]],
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

    def auditar(self, sda: SituacionAprendizaje) -> List[str]:
        """Auditoría determinista de legalidad curricular y viabilidad de aula."""
        errores: List[str] = []

        for desc in sda.descriptores_operativos:
            if desc not in self.codigos_descriptores_validos:
                errores.append(f"Descriptor operativo inexistente en LOMLOE: {desc}")

        for ce in sda.competencias_especificas:
            if ce not in self.codigos_ce_validos:
                errores.append(f"Competencia Específica inexistente en currículo: {ce}")

        for crit in sda.criterios_evaluacion:
            if crit.codigo not in self.codigos_criterios_validos:
                errores.append(f"Criterio de Evaluación inexistente en currículo: {crit.codigo}")
            else:
                criterios_de_ce = self.mapa_ce_a_criterios.get(crit.competencia_especifica_padre, set())
                if crit.codigo not in criterios_de_ce:
                    errores.append(
                        f"Incoherencia curricular: {crit.codigo} no pertenece a {crit.competencia_especifica_padre}"
                    )

        for contenido in sda.contenidos:
            if contenido not in self.codigos_contenidos_validos:
                errores.append(f"Contenido inexistente en currículo oficial: {contenido}")

        recursos_centro = {r.lower().strip() for r in sda.contexto.instrumental_disponible}
        if recursos_centro:
            for sesion in sda.sesiones:
                for recurso in sesion.recursos_necesarios:
                    if recurso.lower().strip() not in recursos_centro:
                        errores.append(
                            f"Sesión {sesion.numero} requiere '{recurso}', "
                            "pero no figura en el inventario del centro."
                        )

        return errores