import json
import re
from pathlib import Path

from domain.models.perfil_aula import DesgloseDiversidad, PerfilAula


def slugify_perfil(nombre: str) -> str:
    limpio = re.sub(r"[^a-zA-Z0-9]+", "_", nombre.lower()).strip("_")
    return limpio[:50] or "grupo_3eso"


class PerfilesAulaRepository:
    """Almacenamiento local en JSON de perfiles de aula reutilizables (sin datos personales)."""

    def __init__(self, directorio: Path) -> None:
        self._directorio = directorio
        self._directorio.mkdir(parents=True, exist_ok=True)

    def _ruta_archivo(self, id_perfil: str) -> Path:
        return self._directorio / f"{slugify_perfil(id_perfil)}.json"

    def listar(self) -> list[PerfilAula]:
        perfiles: list[PerfilAula] = []
        for archivo in sorted(self._directorio.glob("*.json")):
            try:
                datos = json.loads(archivo.read_text(encoding="utf-8"))
                perfiles.append(PerfilAula.model_validate(datos))
            except (OSError, ValueError):
                continue
        return perfiles

    def guardar(self, perfil: PerfilAula) -> Path:
        ruta = self._ruta_archivo(perfil.id_perfil)
        ruta.write_text(
            json.dumps(perfil.model_dump(mode="json"), indent=2, ensure_ascii=False),
            encoding="utf-8",
        )
        return ruta

    def eliminar(self, id_perfil: str) -> bool:
        ruta = self._ruta_archivo(id_perfil)
        if ruta.exists():
            ruta.unlink()
            return True
        return False

    @staticmethod
    def perfil_por_defecto() -> PerfilAula:
        return PerfilAula(
            id_perfil="3eso_a_ejemplo",
            nombre_grupo="3º ESO A (Ejemplo)",
            nombre_centro="IES Villa de Madrid",
            curso="3º ESO",
            num_alumnos=28,
            instrumental_disponible=[
                "Instrumental Orff",
                "Pequeña percusión",
                "Flautas dulces soprano",
                "Teclado eléctrico del aula",
                "Equipos corporativos con software de audio",
                "Pizarra digital corporativa",
            ],
            diversidad=DesgloseDiversidad(
                dea_dislexia=2,
                tdah=1,
                conservatorio_aacc=1,
                barrera_motora_o_sensorial=0,
                alta_diversidad_cultural=True,
            ),
            notas_grupo_anonimas="El alumnado de Conservatorio cursa 4º EE.PP. de Piano.",
        )