from pathlib import Path

from docx import Document
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Inches, Pt, RGBColor


def _sombrear_celda(celda: object, color_hex: str) -> None:
    tc_pr = celda._tc.get_or_add_tcPr()  # type: ignore[attr-defined]
    shd = OxmlElement("w:shd")
    shd.set(qn("w:fill"), color_hex)
    tc_pr.append(shd)


def _crear_tabla_con_bucle(
    doc: object,
    cabeceras: list[str],
    etiqueta_for: str,
    celdas_fila: list[str],
) -> None:
    tabla = doc.add_table(rows=4, cols=len(cabeceras))  # type: ignore[attr-defined]
    tabla.style = "Table Grid"

    # Fila 0: Cabecera sombreada en azul marino
    for idx, texto in enumerate(cabeceras):
        celda = tabla.rows[0].cells[idx]
        celda.text = ""
        run = celda.paragraphs[0].add_run(texto)
        run.bold = True
        run.font.color.rgb = RGBColor(0xFF, 0xFF, 0xFF)
        run.font.size = Pt(9.5)
        _sombrear_celda(celda, "1B365D")

    # Fila 1: Apertura de bucle docxtpl
    tabla.rows[1].cells[0].text = etiqueta_for

    # Fila 2: Campos de datos
    for idx, expr in enumerate(celdas_fila):
        celda = tabla.rows[2].cells[idx]
        celda.text = expr
        for p in celda.paragraphs:
            for r in p.runs:
                r.font.size = Pt(9.5)

    # Fila 3: Cierre de bucle docxtpl
    tabla.rows[3].cells[0].text = "{%tr endfor %}"


def crear_plantilla_guia_alumnado(ruta_destino: Path) -> Path:
    """Genera la plantilla base .docx con marcadores Jinja2 para docxtpl."""
    ruta_destino.parent.mkdir(parents=True, exist_ok=True)
    doc = Document()

    for seccion in doc.sections:
        seccion.top_margin = Inches(0.75)
        seccion.bottom_margin = Inches(0.75)
        seccion.left_margin = Inches(0.8)
        seccion.right_margin = Inches(0.8)

    # Título principal
    titulo = doc.add_heading("{{ alumnado.titulo_cercano }}", level=0)
    for run in titulo.runs:
        run.font.color.rgb = RGBColor(0x1B, 0x36, 0x5D)

    sub = doc.add_paragraph("Música ({{ curso }})  |  {{ centro }}  |  Equipo: ______________________")
    sub.runs[0].italic = True
    sub.runs[0].font.color.rgb = RGBColor(0x47, 0x55, 0x69)

    # Caja destacada de Misión
    doc.add_heading("Vuestra Misión", level=1)
    caja = doc.add_table(rows=1, cols=1)
    caja.style = "Table Grid"
    celda_mision = caja.rows[0].cells[0]
    _sombrear_celda(celda_mision, "EFF6FF")
    p1 = celda_mision.paragraphs[0]
    p1.add_run("Reto del equipo: ").bold = True
    p1.add_run("{{ alumnado.mision_equipo }}")
    p2 = celda_mision.add_paragraph()
    p2.add_run("Producto final a entregar: ").bold = True
    p2.add_run("{{ alumnado.producto_a_entregar }}")

    # Lectura musical
    doc.add_heading("Lectura y Vocabulario Musical", level=1)
    doc.add_paragraph("{{ alumnado.actividad_lectura_cercana }}")

    # Tabla de Roles del Equipo
    doc.add_heading("Roles del Equipo", level=1)
    _crear_tabla_con_bucle(
        doc=doc,
        cabeceras=["Rol", "Responsabilidades", "Integrante del equipo"],
        etiqueta_for="{%tr for rol in alumnado.tabla_roles %}",
        celdas_fila=["{{ rol.nombre_rol }}", "{{ rol.responsabilidades }}", ""],
    )

    # Tabla Guion Sonoro (Cue Sheet)
    doc.add_heading("Guion Sonoro (Cue Sheet de vuestra obra)", level=1)
    _crear_tabla_con_bucle(
        doc=doc,
        cabeceras=["Tiempo / Bloque", "Qué ocurre", "Música / Efecto", "Responsable"],
        etiqueta_for="{%tr for entrada in alumnado.guion_trabajo_cue_sheet %}",
        celdas_fila=[
            "{{ entrada.bloque_o_tiempo }}",
            "{{ entrada.que_ocurre }}",
            "{{ entrada.recurso_musical_o_efecto }}",
            "{{ entrada.responsable_rol }}",
        ],
    )

    # Hoja de Ruta por Sesiones
    doc.add_heading("Hoja de Ruta por Sesiones", level=1)
    doc.add_paragraph("{%p for sesion in alumnado.hoja_ruta_sesiones %}")
    p_ses = doc.add_paragraph()
    r_ses = p_ses.add_run("Sesión {{ sesion.numero }}: {{ sesion.titulo }}")
    r_ses.bold = True
    r_ses.font.color.rgb = RGBColor(0x1B, 0x36, 0x5D)
    doc.add_paragraph("Objetivo del día: {{ sesion.mision_del_dia }}")
    doc.add_paragraph("{%p for paso in sesion.pasos_practicos %}")
    doc.add_paragraph("• {{ paso }}")
    doc.add_paragraph("{%p endfor %}")
    doc.add_paragraph("{%p endfor %}")

    # Rúbrica del alumnado
    doc.add_heading("Cómo se evalúa vuestro trabajo", level=1)
    _crear_tabla_con_bucle(
        doc=doc,
        cabeceras=["Qué se evalúa", "Peso", "Cómo lograr el nivel excelente"],
        etiqueta_for="{%tr for item in alumnado.rubrica_alumnado %}",
        celdas_fila=[
            "{{ item.que_se_evalua }}",
            "{{ item.peso_porcentaje }}",
            "{{ item.nivel_excelente_en_tus_palabras }}",
        ],
    )

    # Mini-ficha de coevaluación imprimible en papel
    doc.add_heading("Coevaluación rápida del estreno (en papel)", level=1)
    tabla_coev = doc.add_table(rows=4, cols=4)
    tabla_coev.style = "Table Grid"
    for idx, cab in enumerate(["Grupo evaluado", "Pulso / Sincronía (1-4)", "Expresividad (1-4)", "Un punto fuerte"]):
        c = tabla_coev.rows[0].cells[idx]
        c.text = cab
        c.paragraphs[0].runs[0].bold = True
        _sombrear_celda(c, "E2E8F0")

    doc.save(str(ruta_destino))
    return ruta_destino