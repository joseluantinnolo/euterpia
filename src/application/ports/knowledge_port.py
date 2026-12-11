from pathlib import Path
from typing import List, Protocol
from pydantic import BaseModel, Field


class FragmentoTemario(BaseModel):
    """Unidad mínima de conocimiento recuperada del libro de texto o temario."""

    fuente: str
    pagina: int = Field(..., ge=1)
    texto: str
    puntuacion: float = Field(default=0.0, ge=0.0)


class KnowledgeBasePort(Protocol):
    """Puerto de salida para la ingesta y búsqueda sobre temarios/libros de texto."""

    def indexar_texto(self, texto: str, fuente: str, pagina: int = 1) -> int:
        """Trocea e indexa texto plano. Devuelve el número de fragmentos creados."""
        ...

    def indexar_pdf(self, ruta_pdf: Path) -> int:
        """Extrae texto de un PDF, lo trocea y lo indexa. Devuelve total de fragmentos."""
        ...

    def buscar(self, consulta: str, top_k: int = 5) -> List[FragmentoTemario]:
        """Recupera los fragmentos más relevantes para una consulta."""
        ...