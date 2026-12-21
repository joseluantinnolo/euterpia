import re
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path

from pydantic import TypeAdapter

from application.use_cases.generar_sda import ResultadoGeneracionSdA

_ADAPTER = TypeAdapter(ResultadoGeneracionSdA)


def _slugify(texto: str) -> str:
    limpio = re.sub(r"[^a-zA-Z0-9]+", "_", texto.lower()).strip("_")
    return limpio[:45] or "sda_musica"


@dataclass(frozen=True)
class ResumenBibliotecaSdA:
    id_archivo: str
    titulo: str
    centro: str
    sesiones: int
    aprobado: bool
    competencias: list[str]
    contenidos: list[str]


class BibliotecaSdaRepository:
    """Persistencia local en JSON de Situaciones de Aprendizaje generadas durante el curso."""

    def __init__(self, directorio: Path) -> None:
        self._directorio = directorio
        self._directorio.mkdir(parents=True, exist_ok=True)

    def guardar(self, resultado: ResultadoGeneracionSdA) -> Path:
        marca = datetime.now().strftime("%Y%m%d_%H%M%S")
        nombre = f"{marca}_{_slugify(resultado.sda.titulo)}.json"
        ruta = self._directorio / nombre
        ruta.write_bytes(_ADAPTER.dump_json(resultado, indent=2))
        return ruta

    def listar_resumenes(self) -> list[ResumenBibliotecaSdA]:
        resumenes: list[ResumenBibliotecaSdA] = []
        for archivo in sorted(self._directorio.glob("*.json"), reverse=True):
            try:
                res = _ADAPTER.validate_json(archivo.read_bytes())
                resumenes.append(
                    ResumenBibliotecaSdA(
                        id_archivo=archivo.name,
                        titulo=res.sda.titulo,
                        centro=res.sda.contexto.nombre_centro,
                        sesiones=res.sda.contexto.sesiones_disponibles,
                        aprobado=res.dictamen_final.aprobado,
                        competencias=list(res.sda.competencias_especificas),
                        contenidos=list(res.sda.contenidos),
                    )
                )
            except (OSError, ValueError):
                continue
        return resumenes

    def cargar(self, id_archivo: str) -> ResultadoGeneracionSdA:
        ruta = self._directorio / id_archivo
        if not ruta.exists():
            raise FileNotFoundError(f"No existe la SdA guardada: {id_archivo}")
        return _ADAPTER.validate_json(ruta.read_bytes())

    def eliminar(self, id_archivo: str) -> bool:
        ruta = self._directorio / id_archivo
        if ruta.exists():
            ruta.unlink()
            return True
        return False

    def calcular_cobertura_curso(self) -> dict[str, dict[str, int]]:
        """Cuenta cuántas veces se han trabajado CE.1-CE.4 y contenidos en las SdA guardadas."""
        resumenes = self.listar_resumenes()
        cobertura_ce: dict[str, int] = {"CE.1": 0, "CE.2": 0, "CE.3": 0, "CE.4": 0}
        cobertura_cont: dict[str, int] = {}

        for item in resumenes:
            for ce in item.competencias:
                cobertura_ce[ce] = cobertura_ce.get(ce, 0) + 1
            for cont in item.contenidos:
                cobertura_cont[cont] = cobertura_cont.get(cont, 0) + 1

        return {"competencias": cobertura_ce, "contenidos": dict(sorted(cobertura_cont.items()))}