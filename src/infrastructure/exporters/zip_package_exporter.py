import re
import tempfile
import zipfile
from pathlib import Path

from docx import Document
from fpdf import FPDF
from openpyxl import Workbook

from application.use_cases.generar_sda import ResultadoGeneracionSdA
from domain.models.sda import SituacionAprendizaje


def _slug(texto: str) -> str:
    limpio = re.sub(r"[^a-zA-Z0-9]+", "_", texto.strip()).strip("_")
    return limpio[:50] or "SdA_Musica"


def _sanitizar_pdf(texto: str) -> str:
    """Normaliza caracteres tipográficos para compatibilidad segura con fuentes estándar PDF."""
    reemplazos = {
        "—": "-",
        "–": "-",
        "“": '"',
        "”": '"',
        "‘": "'",
        "’": "'",
        "…": "...",
        "≥": ">=",
        "≤": "<=",
        "•": "-",
    }
    for origen, destino in reemplazos.items():
        texto = texto.replace(origen, destino)
    return texto.encode("latin-1", errors="replace").decode("latin-1")


class ZipPackageExporter:
    """Adaptador de infraestructura que materializa el JSON Maestro en un paquete .zip."""

    def exportar_zip(
        self,
        resultado: ResultadoGeneracionSdA,
        directorio_salida: Path,
    ) -> Path:
        directorio_salida.mkdir(parents=True, exist_ok=True)
        nombre_zip = f"SdA_{_slug(resultado.sda.titulo)}_3ESO.zip"
        ruta_zip = directorio_salida / nombre_zip

        with tempfile.TemporaryDirectory() as tmp_dir:
            base = Path(tmp_dir)
            ruta_pdf = base / "Situacion_de_aprendizaje_completa.pdf"
            ruta_xlsx = base / "Rubrica_y_Calculadora_Notas.xlsx"
            ruta_docx = base / "Guia_Alumnado.docx"
            ruta_md = base / "INFORME_REVISION_PROFESOR.md"
            ruta_json = base / "sda_maestra.json"

            self._generar_pdf_oficial(resultado.sda, ruta_pdf)
            self._generar_excel_evaluacion(resultado.sda, ruta_xlsx)
            self._generar_docx_alumnado(resultado, ruta_docx)
            self._generar_informe_inspector(resultado, ruta_md)
            ruta_json.write_text(
                resultado.sda.model_dump_json(indent=2),
                encoding="utf-8",
            )

            with zipfile.ZipFile(ruta_zip, "w", compression=zipfile.ZIP_DEFLATED) as zf:
                zf.write(ruta_pdf, "01_Legal_PGA/Situacion_de_aprendizaje_completa.pdf")
                zf.write(ruta_json, "01_Legal_PGA/sda_maestra.json")
                zf.write(ruta_xlsx, "02_Evaluacion/Rubrica_y_Calculadora_Notas.xlsx")
                zf.write(ruta_docx, "03_Material_Alumnado/Guia_Alumnado.docx")
                zf.write(ruta_md, "04_Informe_Inspector/INFORME_REVISION_PROFESOR.md")

        return ruta_zip

    def _generar_pdf_oficial(self, sda: SituacionAprendizaje, ruta: Path) -> None:
        pdf = FPDF()
        pdf.set_auto_page_break(auto=True, margin=15)
        pdf.add_page()

        def escribir(texto: str, alto: float = 6.0) -> None:
            pdf.set_x(pdf.l_margin)
            pdf.multi_cell(
                pdf.epw,
                alto,
                _sanitizar_pdf(texto),
                new_x="LMARGIN",
                new_y="NEXT",
            )

        def titulo_seccion(texto: str) -> None:
            pdf.ln(3)
            pdf.set_font("Helvetica", "B", 12)
            escribir(texto, alto=7.0)
            pdf.set_font("Helvetica", "", 10)

        pdf.set_font("Helvetica", "B", 15)
        escribir(f"SITUACION DE APRENDIZAJE: {sda.titulo}", alto=8.0)
        pdf.set_font("Helvetica", "", 10)
        escribir(
            f"Centro: {sda.contexto.nombre_centro} | Curso: {sda.contexto.curso} "
            f"| {sda.contexto.comunidad_autonoma} (Decreto 65/2022)"
        )

        titulo_seccion("1. Justificacion, Reto y Producto Final")
        escribir(f"Justificacion: {sda.justificacion_vida_cotidiana}")
        escribir(f"Reto autentico: {sda.reto_autentico}")
        escribir(f"Producto final: {sda.producto_final}")
        escribir(f"Rol simulado: {sda.rol_profesional_simulado}")
        escribir(f"Comprension lectora (art. 4.3): {sda.actividad_comprension_lectora}")
        escribir(f"Aportacion 5% proyectos: {sda.aportacion_proyectos_colaborativos_5_porciento}")
        escribir(f"Propiedad intelectual: {sda.licencias_y_propiedad_intelectual}")

        titulo_seccion("2. Concrecion Curricular (Decreto 65/2022)")
        escribir(f"Objetivos de etapa: {', '.join(sda.objetivos_etapa)}")
        escribir(f"Descriptores operativos: {', '.join(sda.descriptores_operativos)}")
        escribir(f"Competencias especificas: {', '.join(sda.competencias_especificas)}")
        escribir(f"Contenidos: {', '.join(sda.contenidos)}")

        titulo_seccion("3. Criterios de Evaluacion y Ponderacion (Orden 1712/2023)")
        for crit in sda.criterios_evaluacion:
            escribir(
                f"- {crit.codigo} ({crit.ponderacion}%): {crit.nombre_instrumento} "
                f"[{crit.tipo_instrumento.value}]"
            )

        titulo_seccion("4. Inclusion (DUA, Decreto 23/2023 y Plan IncluYO)")
        for medida in sda.medidas_dua:
            escribir(
                f"- [{medida.principio.value}] Barrera: {medida.barrera_detectada} "
                f"-> Medida: {medida.accion_aula}"
            )
        escribir(f"Enriquecimiento AACC/Conservatorio: {sda.enriquecimiento_aacc_conservatorio}")

        titulo_seccion("5. Salvaguarda Digital (Decreto 64/2025) y Privacidad (AEPD 2026)")
        sd = sda.salvaguarda_digital
        escribir(f"Uso de dispositivos: {sd.uso_dispositivos_aula}")
        escribir(
            f"Moviles personales: NO | Deberes digitales evaluables en casa: NO | "
            f"Custodia EducaMadrid: {'SI' if sd.custodia_en_educamadrid else 'NO'}"
        )

        titulo_seccion("6. Secuenciacion de Sesiones")
        for ses in sda.sesiones:
            agrup = ", ".join(a.value for a in ses.agrupamientos)
            acts = "; ".join(ses.actividades)
            escribir(
                f"Sesion {ses.numero} ({ses.duracion_minutos} min - {ses.fase.value}): "
                f"{ses.titulo} | Agrupamientos: {agrup} | Actividades: {acts}"
            )

        pdf.output(str(ruta))

    def _generar_excel_evaluacion(self, sda: SituacionAprendizaje, ruta: Path) -> None:
        wb = Workbook()

        # Hoja 1: Rúbrica analítica por criterio
        ws_rub = wb.active
        assert ws_rub is not None
        ws_rub.title = "Rubrica_Criterial"
        ws_rub.append(
            [
                "Criterio",
                "CE Padre",
                "Peso (%)",
                "Instrumento",
                "Iniciado (1-4)",
                "En proceso (5-6)",
                "Adquirido (7-8)",
                "Avanzado (9-10)",
            ]
        )
        for crit in sda.criterios_evaluacion:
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

        # Hoja 2: Calculadora criterial con fórmulas reales (compatible con Raíces 1-10)
        ws_calc = wb.create_sheet("Calculadora_Notas")
        codigos = [c.codigo for c in sda.criterios_evaluacion]
        pesos = [c.ponderacion / 100.0 for c in sda.criterios_evaluacion]

        ws_calc.append(["Alumnado (Codigo anonimo)"] + codigos + ["Nota Final (1-10)"])
        ws_calc.append(
            ["Ponderacion"] + pesos + [f"=SUM(B2:{self._col_excel(len(codigos) + 1)}2)"]
        )

        col_fin = self._col_excel(len(codigos) + 1)
        for idx in range(1, 6):
            fila = idx + 2
            formula = f"=ROUND(SUMPRODUCT($B$2:${col_fin}$2, B{fila}:{col_fin}{fila}), 0)"
            ws_calc.append([f"Alumno_{idx:02d}"] + [7] * len(codigos) + [formula])

        wb.save(ruta)

    @staticmethod
    def _col_excel(indice: int) -> str:
        """Convierte un índice 1-based (1=A, 2=B...) a letra de columna Excel."""
        letras = ""
        while indice > 0:
            indice, resto = divmod(indice - 1, 26)
            letras = chr(65 + resto) + letras
        return letras

    def _generar_docx_alumnado(
        self,
        resultado: ResultadoGeneracionSdA,
        ruta_salida: Path,
    ) -> None:
        doc = Document()
        material = resultado.material_alumnado
        sda = resultado.sda

        if material is not None:
            doc.add_heading(material.titulo_cercano, level=0)
            doc.add_paragraph(f"Materia: Música ({sda.contexto.curso}) | {sda.contexto.nombre_centro}")

            doc.add_heading("Vuestra Misión", level=1)
            doc.add_paragraph(material.mision_equipo)
            doc.add_paragraph(f"Producto final: {material.producto_a_entregar}")

            doc.add_heading("Lectura y Vocabulario Musical", level=1)
            doc.add_paragraph(material.actividad_lectura_cercana)

            doc.add_heading("Roles del Equipo", level=1)
            tabla_roles = doc.add_table(rows=1, cols=2)
            tabla_roles.rows[0].cells[0].text = "Rol"
            tabla_roles.rows[0].cells[1].text = "Responsabilidades"
            for rol in material.tabla_roles:
                fila = tabla_roles.add_row().cells
                fila[0].text = rol.nombre_rol
                fila[1].text = rol.responsabilidades

            doc.add_heading("Guion Sonoro (Cue Sheet)", level=1)
            tabla_cue = doc.add_table(rows=1, cols=4)
            cabeceras = ["Tiempo / Bloque", "Qué ocurre", "Música / Efecto Foley", "Responsable"]
            for i, texto in enumerate(cabeceras):
                tabla_cue.rows[0].cells[i].text = texto
            for entrada in material.guion_trabajo_cue_sheet:
                fila = tabla_cue.add_row().cells
                fila[0].text = entrada.bloque_o_tiempo
                fila[1].text = entrada.que_ocurre
                fila[2].text = entrada.recurso_musical_o_efecto
                fila[3].text = entrada.responsable_rol

            doc.add_heading("Hoja de Ruta por Sesiones", level=1)
            for sesion in material.hoja_ruta_sesiones:
                doc.add_heading(f"Sesión {sesion.numero}: {sesion.titulo}", level=2)
                doc.add_paragraph(f"Objetivo del día: {sesion.mision_del_dia}")
                for paso in sesion.pasos_practicos:
                    doc.add_paragraph(paso, style="List Bullet")

            doc.add_heading("Cómo se evalúa vuestro trabajo", level=1)
            for item in material.rubrica_alumnado:
                doc.add_paragraph(
                    f"{item.que_se_evalua} ({item.peso_porcentaje:.0f}%): "
                    f"{item.nivel_excelente_en_tus_palabras}",
                    style="List Bullet",
                )
            doc.save(str(ruta_salida))
            return

        # Fallback v0.1 si no hay MaterialAlumnado
        doc.add_heading(f"Guia del Alumnado: {sda.titulo}", level=0)
        doc.add_paragraph(f"Materia: Musica ({sda.contexto.curso}) | Centro: {sda.contexto.nombre_centro}")
        doc.add_heading("Vuestro Reto", level=1)
        doc.add_paragraph(f"Rol del equipo: {sda.rol_profesional_simulado}")
        doc.add_paragraph(sda.reto_autentico)
        doc.save(str(ruta_salida))

    def _generar_informe_inspector(
        self,
        resultado: ResultadoGeneracionSdA,
        ruta: Path,
    ) -> None:
        d = resultado.dictamen_final
        estado = "APROBADO" if d.aprobado else "REQUIERE REVISION CRITICA"
        lineas = [
            f"# Informe de Revision del Inspector - {resultado.sda.titulo}",
            "",
            f"**Estado normativo:** {estado}",
            (
                f"**Curso y marco:** {resultado.sda.contexto.curso} - "
                f"{resultado.sda.contexto.comunidad_autonoma} (Decreto 65/2022)"
            ),
            "",
            "## 1. Errores criticos pendientes",
        ]
        if d.errores_criticos:
            lineas.extend(f"- [ ] {err}" for err in d.errores_criticos)
        else:
            lineas.append("- Ninguno. Validacion determinista y curricular superada.")

        lineas.extend(["", "## 2. Avisos de revision humana para el docente"])
        if d.advertencias_profesor:
            lineas.extend(f"- [ ] {adv}" for adv in d.advertencias_profesor)
        else:
            lineas.append("- Sin advertencias adicionales.")

        lineas.extend(["", "## 3. Trazabilidad del Comite Multi-Agente (Supervision Humana)"])
        for traza in resultado.trazas:
            lineas.append(f"- **{traza.agente}:** {traza.resumen}")
            for err in traza.errores_detectados:
                lineas.append(f"  - Incidencia detectada: {err}")

        ruta.write_text("\n".join(lineas) + "\n", encoding="utf-8")