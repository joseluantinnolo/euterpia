from pathlib import Path
from typing import Protocol

from application.use_cases.generar_sda import ResultadoGeneracionSdA


class PackageExporterPort(Protocol):
    """Puerto de salida para renderizar la SdA y empaquetarla en un archivo .zip."""

    def exportar_zip(
        self,
        resultado: ResultadoGeneracionSdA,
        directorio_salida: Path,
    ) -> Path:
        """Genera PDF, DOCX, XLSX e Informe del Inspector y devuelve la ruta al .zip."""
        ...