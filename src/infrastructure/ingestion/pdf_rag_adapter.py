import math
import re
from collections import Counter
from pathlib import Path
from typing import Dict, List, Set

from pypdf import PdfReader

from application.ports.knowledge_port import FragmentoTemario

STOPWORDS_ES: Set[str] = {
    "de", "la", "que", "el", "en", "y", "a", "los", "del", "se", "las", "por",
    "un", "para", "con", "no", "una", "su", "al", "lo", "como", "mas", "pero",
    "sus", "le", "ya", "o", "este", "si", "porque", "esta", "entre", "cuando",
    "muy", "sin", "sobre", "tambien", "me", "hasta", "hay", "donde", "quien",
    "desde", "todo", "nos", "durante", "todos", "uno", "les", "ni", "contra",
    "otros", "ese", "eso", "ante", "ellos", "e", "esto", "mi", "antes", "unos",
}


def _tokenizar(texto: str) -> List[str]:
    palabras = re.findall(r"[a-záéíóúüñ0-9]+", texto.lower())
    return [p for p in palabras if len(p) > 2 and p not in STOPWORDS_ES]


class LocalPdfRagAdapter:
    """Adaptador RAG ligero en memoria para el MVP (sustituible por Vector DB sin tocar el dominio)."""

    def __init__(self, tamano_chunk: int = 600, solapamiento: int = 100) -> None:
        if solapamiento >= tamano_chunk:
            raise ValueError("El solapamiento debe ser menor que el tamaño del chunk.")
        self.tamano_chunk = tamano_chunk
        self.solapamiento = solapamiento
        self._fragmentos: List[FragmentoTemario] = []
        self._tokens_por_fragmento: List[Counter[str]] = []

    def _trocear(self, texto: str) -> List[str]:
        limpio = re.sub(r"\s+", " ", texto).strip()
        if not limpio:
            return []
        chunks: List[str] = []
        inicio = 0
        while inicio < len(limpio):
            fin = inicio + self.tamano_chunk
            chunks.append(limpio[inicio:fin].strip())
            if fin >= len(limpio):
                break
            inicio = fin - self.solapamiento
        return chunks

    def indexar_texto(self, texto: str, fuente: str, pagina: int = 1) -> int:
        chunks = self._trocear(texto)
        for chunk in chunks:
            self._fragmentos.append(FragmentoTemario(fuente=fuente, pagina=pagina, texto=chunk))
            self._tokens_por_fragmento.append(Counter(_tokenizar(chunk)))
        return len(chunks)

    def indexar_pdf(self, ruta_pdf: Path) -> int:
        if not ruta_pdf.exists():
            raise FileNotFoundError(f"No se encuentra el PDF del temario: {ruta_pdf}")

        lector = PdfReader(str(ruta_pdf))
        total = 0
        for indice, pagina in enumerate(lector.pages, start=1):
            texto_pagina = pagina.extract_text() or ""
            total += self.indexar_texto(texto_pagina, fuente=ruta_pdf.name, pagina=indice)
        return total

    def buscar(self, consulta: str, top_k: int = 5) -> List[FragmentoTemario]:
        if not self._fragmentos:
            return []

        tokens_consulta = _tokenizar(consulta)
        if not tokens_consulta:
            return []

        n_docs = len(self._fragmentos)
        frecuencia_doc: Dict[str, int] = {
            token: sum(1 for c in self._tokens_por_fragmento if token in c)
            for token in set(tokens_consulta)
        }

        resultados: List[FragmentoTemario] = []
        for frag, conteo in zip(self._fragmentos, self._tokens_por_fragmento):
            score = 0.0
            for token in tokens_consulta:
                tf = conteo.get(token, 0)
                if tf > 0:
                    idf = math.log((n_docs + 1) / (frecuencia_doc[token] + 1)) + 1.0
                    score += (1.0 + math.log(tf)) * idf
            if score > 0:
                resultados.append(frag.model_copy(update={"puntuacion": round(score, 4)}))

        resultados.sort(key=lambda f: f.puntuacion, reverse=True)
        return resultados[:top_k]