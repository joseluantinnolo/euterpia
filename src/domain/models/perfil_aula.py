import re

from pydantic import BaseModel, Field


class DesgloseDiversidad(BaseModel):
    """Contadores agregados y 100% anónimos para cumplir el principio de minimización (AEPD 2026)."""

    dea_dislexia: int = Field(default=0, ge=0, le=15)
    tdah: int = Field(default=0, ge=0, le=15)
    conservatorio_aacc: int = Field(default=0, ge=0, le=15)
    barrera_motora_o_sensorial: int = Field(default=0, ge=0, le=10)
    alta_diversidad_cultural: bool = Field(default=False)

    def tiene_neae(self) -> bool:
        return (
            self.dea_dislexia > 0
            or self.tdah > 0
            or self.conservatorio_aacc > 0
            or self.barrera_motora_o_sensorial > 0
        )


class PerfilAula(BaseModel):
    """Configuración persistente de un grupo/aula reutilizable durante todo el curso."""

    id_perfil: str = Field(..., min_length=2, max_length=60)
    nombre_grupo: str = Field(..., min_length=2, max_length=60)
    nombre_centro: str = Field(..., min_length=2, max_length=120)
    curso: str = Field(default="3º ESO")
    num_alumnos: int = Field(default=26, ge=5, le=45)
    instrumental_disponible: list[str] = Field(default_factory=list)
    diversidad: DesgloseDiversidad = Field(default_factory=DesgloseDiversidad)
    notas_grupo_anonimas: str = Field(default="")

    def generar_perfil_anonimizado(self) -> str:
        """Construye una descripción agregada lista para ContextoCentro sin datos identificables."""
        partes: list[str] = [f"{self.num_alumnos} alumnos de {self.curso}"]
        detalles: list[str] = []

        if self.diversidad.dea_dislexia > 0:
            detalles.append(f"{self.diversidad.dea_dislexia} con DEA/dislexia")
        if self.diversidad.tdah > 0:
            detalles.append(f"{self.diversidad.tdah} con TDAH")
        if self.diversidad.conservatorio_aacc > 0:
            detalles.append(
                f"{self.diversidad.conservatorio_aacc} con alta capacidad musical / Conservatorio"
            )
        if self.diversidad.barrera_motora_o_sensorial > 0:
            detalles.append(
                f"{self.diversidad.barrera_motora_o_sensorial} con dificultad motriz o sensorial leve"
            )
        if self.diversidad.alta_diversidad_cultural:
            detalles.append("alta diversidad cultural en el aula")

        texto = partes[0]
        if detalles:
            texto += "; " + ", ".join(detalles)
        if self.notas_grupo_anonimas.strip():
            texto += f". {self.notas_grupo_anonimas.strip()}"
        return texto + ("." if not texto.endswith(".") else "")


def detectar_posible_dato_personal(texto: str) -> list[str]:
    """Detecta patrones de riesgo RGPD (email, DNI/NIE, teléfono o nombres propios en notas)."""
    alertas: list[str] = []
    if not texto.strip():
        return alertas

    if re.search(r"[\w.+-]+@[\w-]+\.[\w.-]+", texto):
        alertas.append("Se ha detectado un posible correo electrónico.")
    if re.search(r"\b(?:\d{8}[A-Za-z]|[XYZxyz]\d{7}[A-Za-z])\b", texto):
        alertas.append("Se ha detectado un posible DNI/NIE.")
    if re.search(r"\b[6789]\d{8}\b", texto.replace(" ", "").replace("-", "")):
        alertas.append("Se ha detectado un posible número de teléfono.")
    if re.search(
        r"\b(?:se llama|llamad[oa]|alumn[oa]\s+[A-ZÁÉÍÓÚÑ][a-záéíóúñ]{2,})\b",
        texto,
    ):
        alertas.append(
            "Posible nombre propio de alumnado detectado; sustitúyelo por un perfil agregado."
        )
    return alertas