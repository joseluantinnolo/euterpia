import base64
import json
import re
import tempfile
import zipfile
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from docxtpl import DocxTemplate
from jinja2 import Environment, FileSystemLoader, select_autoescape
from openpyxl import Workbook
from openpyxl.formatting.rule import CellIsRule
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter
from openpyxl.worksheet.datavalidation import DataValidation
from xhtml2pdf import pisa

from application.use_cases.generar_sda import ResultadoGeneracionSdA
from infrastructure.exporters.docx_template_builder import crear_plantilla_guia_alumnado
from infrastructure.exporters.presentation_mapper import construir_contexto_editorial

DIR_PLANTILLAS = Path(__file__).resolve().parent / "templates"


@dataclass(frozen=True)
class PaqueteEditorialBytes:
    nombre_zip: str
    zip_bytes: bytes
    pdf_bytes: bytes
    docx_bytes: bytes
    xlsx_bytes: bytes
    md_bytes: bytes


class ZipPackageExporter:
    """Fábrica editorial v0.2: PDF (HTML/Jinja2), DOCX (docxtpl), XLSX dinámico y MD."""

    def __init__(self, dir_plantillas: Path | None = None) -> None:
        self._dir_plantillas = dir_plantillas or DIR_PLANTILLAS
        self._jinja = Environment(
            loader=FileSystemLoader(str(self._dir_plantillas)),
            autoescape=select_autoescape(["html", "xml"]),
            trim_blocks=True,
            lstrip_blocks=True,
        )

    def exportar_artefactos(
        self,
        resultado: ResultadoGeneracionSdA,
        color_primario: str = "#1B365D",
        logo_bytes: bytes | None = None,
    ) -> PaqueteEditorialBytes:
        """Genera en memoria tanto el .zip completo como cada entregable por separado."""
        slug = self._slugify(resultado.sda.titulo)
        nombre_zip = f"SdA_{slug}.zip"
        color_limpio = color_primario if re.fullmatch(r"#[0-9A-Fa-f]{6}", color_primario) else "#1B365D"

        contexto = construir_contexto_editorial(resultado)
        contexto["color_primario"] = color_limpio
        contexto["logo_base64"] = (
            base64.b64encode(logo_bytes).decode("ascii") if logo_bytes else None
        )

        with tempfile.TemporaryDirectory() as tmp:
            tmp_dir = Path(tmp)
            ruta_pdf = tmp_dir / "Situacion_de_aprendizaje_completa.pdf"
            ruta_xlsx = tmp_dir / "Rubrica_y_Calculadora_Notas.xlsx"
            ruta_docx = tmp_dir / "Guia_Alumnado.docx"
            ruta_json = tmp_dir / "sda_maestra.json"
            ruta_md = tmp_dir / "INFORME_REVISION_PROFESOR.md"
            ruta_zip = tmp_dir / nombre_zip

            self._generar_pdf_docente(contexto, ruta_pdf)
            self._generar_excel_evaluacion(
                resultado,
                contexto["num_alumnos"],
                ruta_xlsx,
                color_hex=color_limpio.lstrip("#").upper(),
            )
            self._generar_docx_alumnado(contexto, ruta_docx)
            ruta_json.write_text(
                json.dumps(resultado.sda.model_dump(mode="json"), indent=2, ensure_ascii=False),
                encoding="utf-8",
            )
            self._generar_informe_inspector(contexto, ruta_md)

            with zipfile.ZipFile(ruta_zip, "w", compression=zipfile.ZIP_DEFLATED) as zf:
                zf.write(ruta_pdf, "01_Programacion_Docente/Situacion_de_aprendizaje_completa.pdf")
                zf.write(ruta_xlsx, "02_Evaluacion_Criterial/Rubrica_y_Calculadora_Notas.xlsx")
                zf.write(ruta_docx, "03_Material_Alumnado/Guia_Alumnado.docx")
                zf.write(ruta_json, "04_Datos_y_Auditoria/sda_maestra.json")
                zf.write(ruta_md, "04_Datos_y_Auditoria/INFORME_REVISION_PROFESOR.md")

            return PaqueteEditorialBytes(
                nombre_zip=nombre_zip,
                zip_bytes=ruta_zip.read_bytes(),
                pdf_bytes=ruta_pdf.read_bytes(),
                docx_bytes=ruta_docx.read_bytes(),
                xlsx_bytes=ruta_xlsx.read_bytes(),
                md_bytes=ruta_md.read_bytes(),
            )

    def exportar_zip(
        self,
        resultado: ResultadoGeneracionSdA,
        directorio_salida: Path,
        color_primario: str = "#1B365D",
        logo_bytes: bytes | None = None,
    ) -> Path:
        directorio_salida.mkdir(parents=True, exist_ok=True)
        paquete = self.exportar_artefactos(
            resultado=resultado,
            color_primario=color_primario,
            logo_bytes=logo_bytes,
        )
        ruta_zip = directorio_salida / paquete.nombre_zip
        ruta_zip.write_bytes(paquete.zip_bytes)
        return ruta_zip

    def _generar_pdf_docente(self, contexto: dict[str, Any], ruta_salida: Path) -> None:
        plantilla = self._jinja.get_template("sda_oficial.html.j2")
        html_renderizado = plantilla.render(**contexto)
        with ruta_salida.open("wb") as archivo_pdf:
            estado = pisa.CreatePDF(
                src=html_renderizado.encode("utf-8"),
                dest=archivo_pdf,
                encoding="utf-8",
            )
        if estado.err:
            raise RuntimeError(f"Error al generar el PDF editorial con xhtml2pdf: {estado.err}")

    def _generar_docx_alumnado(self, contexto: dict[str, Any], ruta_salida: Path) -> None:
        ruta_plantilla = self._dir_plantillas / "guia_alumnado_base.docx"
        if not ruta_plantilla.exists():
            crear_plantilla_guia_alumnado(ruta_plantilla)

        doc = DocxTemplate(str(ruta_plantilla))
        doc.render(contexto)
        doc.save(str(ruta_salida))

    def _generar_informe_inspector(self, contexto: dict[str, Any], ruta_salida: Path) -> None:
        plantilla = self._jinja.get_template("informe_inspector.md.j2")
        ruta_salida.write_text(plantilla.render(**contexto), encoding="utf-8")

    def _generar_excel_evaluacion(
        self,
        resultado: ResultadoGeneracionSdA,
        num_alumnos: int,
        ruta_salida: Path,
        color_hex: str = "1B365D",
    ) -> None:
        sda = resultado.sda
        wb = Workbook()

        relleno_cab = PatternFill(start_color=color_hex, end_color=color_hex, fill_type="solid")
        relleno_sub = PatternFill(start_color="E2E8F0", end_color="E2E8F0", fill_type="solid")
        relleno_zebra = PatternFill(start_color="F8FAFC", end_color="F8FAFC", fill_type="solid")
        fuente_cab = Font(name="Calibri", size=11, bold=True, color="FFFFFF")
        fuente_negrita = Font(name="Calibri", size=10, bold=True, color="1E293B")
        fuente_normal = Font(name="Calibri", size=10, color="1E293B")
        borde_fino = Side(border_style="thin", color="CBD5E1")
        borde = Border(left=borde_fino, right=borde_fino, top=borde_fino, bottom=borde_fino)

        ws_rub = wb.active
        assert ws_rub is not None
        ws_rub.title = "Rubrica_Criterial"

        cab_rub = [
            "Criterio",
            "CE Padre",
            "Peso (%)",
            "Instrumento",
            "Iniciado (1-4)",
            "En proceso (5-6)",
            "Adquirido (7-8)",
            "Avanzado (9-10)",
        ]
        ws_rub.append(cab_rub)
        for col_idx in range(1, len(cab_rub) + 1):
            celda = ws_rub.cell(row=1, column=col_idx)
            celda.fill = relleno_cab
            celda.font = fuente_cab
            celda.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)
            celda.border = borde
        ws_rub.row_dimensions[1].height = 26

        for fila_idx, crit in enumerate(sda.criterios_evaluacion, start=2):
            ws_rub.append(
                [
                    crit.codigo,
                    crit.competencia_especifica_padre,
                    crit.ponderacion,
                    crit.nombre_instrumento,
                    crit.rubrica_niveles.iniciado,
                    crit.rubrica_niveles.en_proceso,
                    crit.rubrica_niveles.adquirido,
                    crit.rubrica_niveles.avanzado,
                ]
            )
            for col_idx in range(1, 9):
                celda = ws_rub.cell(row=fila_idx, column=col_idx)
                celda.font = fuente_negrita if col_idx <= 3 else fuente_normal
                celda.border = borde
                celda.alignment = Alignment(
                    horizontal="center" if col_idx <= 3 else "left",
                    vertical="top",
                    wrap_text=True,
                )
                if fila_idx % 2 == 1:
                    celda.fill = relleno_zebra
            ws_rub.row_dimensions[fila_idx].height = 58

        for idx, ancho in enumerate([11, 10, 10, 28, 30, 30, 30, 30], start=1):
            ws_rub.column_dimensions[get_column_letter(idx)].width = ancho
        ws_rub.freeze_panes = "A2"

        ws_calc = wb.create_sheet("Calculadora_Notas")
        n_crit = len(sda.criterios_evaluacion)
        col_fin_crit = get_column_letter(1 + n_crit)
        col_nota = get_column_letter(2 + n_crit)

        cab_calc = [
            "Alumnado (Código anónimo)",
            *[c.codigo for c in sda.criterios_evaluacion],
            "Nota Final (1-10)",
        ]
        ws_calc.append(cab_calc)
        for col_idx in range(1, len(cab_calc) + 1):
            celda = ws_calc.cell(row=1, column=col_idx)
            celda.fill = relleno_cab
            celda.font = fuente_cab
            celda.alignment = Alignment(horizontal="center", vertical="center")
            celda.border = borde
        ws_calc.row_dimensions[1].height = 24

        ws_calc.append(
            [
                "Ponderación",
                *[round(c.ponderacion / 100.0, 4) for c in sda.criterios_evaluacion],
                f"=SUM(B2:{col_fin_crit}2)",
            ]
        )
        for col_idx in range(1, len(cab_calc) + 1):
            celda = ws_calc.cell(row=2, column=col_idx)
            celda.fill = relleno_sub
            celda.font = fuente_negrita
            celda.border = borde
            celda.alignment = Alignment(horizontal="center")
            if col_idx >= 2:
                celda.number_format = "0%"

        for num in range(1, num_alumnos + 1):
            fila = num + 2
            ws_calc.append(
                [
                    f"Alumno_{num:02d}",
                    *[7 for _ in sda.criterios_evaluacion],
                    f"=ROUND(SUMPRODUCT($B$2:${col_fin_crit}$2, B{fila}:{col_fin_crit}{fila}), 0)",
                ]
            )
            for col_idx in range(1, len(cab_calc) + 1):
                celda = ws_calc.cell(row=fila, column=col_idx)
                celda.font = fuente_negrita if col_idx == len(cab_calc) else fuente_normal
                celda.border = borde
                celda.alignment = Alignment(horizontal="left" if col_idx == 1 else "center")
                if num % 2 == 0:
                    celda.fill = relleno_zebra

        ultima_fila = num_alumnos + 2
        dv = DataValidation(type="decimal", operator="between", formula1="1", formula2="10")
        dv.error = "Introduce una calificación entre 1 y 10."
        dv.errorTitle = "Nota fuera de rango"
        ws_calc.add_data_validation(dv)
        dv.add(f"B3:{col_fin_crit}{ultima_fila}")

        rango_nota = f"{col_nota}3:{col_nota}{ultima_fila}"
        ws_calc.conditional_formatting.add(
            rango_nota,
            CellIsRule(
                operator="lessThan",
                formula=["5"],
                fill=PatternFill(start_color="FEE2E2", end_color="FEE2E2", fill_type="solid"),
                font=Font(color="991B1B", bold=True),
            ),
        )
        ws_calc.conditional_formatting.add(
            rango_nota,
            CellIsRule(
                operator="greaterThanOrEqual",
                formula=["9"],
                fill=PatternFill(start_color="DCFCE7", end_color="DCFCE7", fill_type="solid"),
                font=Font(color="166534", bold=True),
            ),
        )

        ws_calc.column_dimensions["A"].width = 26
        for idx in range(2, len(cab_calc)):
            ws_calc.column_dimensions[get_column_letter(idx)].width = 12
        ws_calc.column_dimensions[col_nota].width = 18
        ws_calc.freeze_panes = "A3"

        wb.save(str(ruta_salida))

    @staticmethod
    def _slugify(texto: str) -> str:
        limpio = re.sub(r"[^a-zA-Z0-9]+", "_", texto).strip("_")
        return limpio[:50] or "Musica_3ESO"