"""Construye el documento del proyecto (Markdown y Word en blanco y negro).

    python -m scripts.construir_documento

Entrada:  docs/fuente/documento.md + docs/adr/adrs.py + docs/diagramas/*.png
Salida:   docs/documento-proyecto.md y docs/Documento_Proyecto_Final_Computacion_Nube.docx
Requiere: pandoc y python-docx.
"""
from __future__ import annotations

import importlib.util
import os
import subprocess

from docx import Document
from docx.enum.table import WD_TABLE_ALIGNMENT
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Cm, Pt, RGBColor

RAIZ = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DOCS = os.path.join(RAIZ, "docs")
NEGRO = RGBColor(0, 0, 0)


def _adrs():
    spec = importlib.util.spec_from_file_location("adrs", os.path.join(DOCS, "adr", "adrs.py"))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def markdown() -> str:
    m = _adrs()
    resumen = ["| ID | Decisión | Alternativas evaluadas | Estado |", "|---|---|---|---|"]
    resumen += [f"| {a['id']} | {a['titulo']} | {a['alternativas']} | {a['estado']} |" for a in m.ADRS]
    seccion = (
        "# 4. Registro de decisiones de arquitectura (ADR)\n\n"
        f"Se documentan {len(m.ADRS)} decisiones. Cada una registra contexto, alternativas, justificación técnica "
        "y criterio FinOps. También están como archivos individuales en `docs/adr/`.\n\n"
        + "\n".join(resumen) + "\n\n" + m.detalle()
    )
    with open(os.path.join(DOCS, "fuente", "documento.md"), encoding="utf-8") as f:
        texto = f.read().replace("<!-- ADRS -->", seccion)
    with open(os.path.join(DOCS, "documento-proyecto.md"), "w", encoding="utf-8") as f:
        f.write(texto)
    return os.path.join(DOCS, "documento-proyecto.md")


def _bordes(tabla) -> None:
    tblPr = tabla._tbl.tblPr
    for viejo in tblPr.findall(qn("w:tblBorders")):
        tblPr.remove(viejo)
    bordes = OxmlElement("w:tblBorders")
    for lado in ("top", "left", "bottom", "right", "insideH", "insideV"):
        e = OxmlElement(f"w:{lado}")
        e.set(qn("w:val"), "single")
        e.set(qn("w:sz"), "6")
        e.set(qn("w:color"), "000000")
        bordes.append(e)
    tblPr.append(bordes)


def _sin_sombreado(celda) -> None:
    tcPr = celda._tc.get_or_add_tcPr()
    for s in tcPr.findall(qn("w:shd")):
        tcPr.remove(s)
    shd = OxmlElement("w:shd")
    shd.set(qn("w:val"), "clear")
    shd.set(qn("w:color"), "auto")
    shd.set(qn("w:fill"), "FFFFFF")
    tcPr.append(shd)


# Diagramas anchos que van en una página horizontal para que se lean al imprimir (alt text que empieza así)
HORIZONTALES = ("Arquitectura de la solución", "Flujo de una marcación", "Seguridad e identidades", "CI/CD:")


def _sect_pr(base, horizontal: bool):
    import copy

    sp = copy.deepcopy(base)
    pg = sp.find(qn("w:pgSz"))
    ancho, alto = (15840, 12240) if horizontal else (12240, 15840)  # carta, en veinteavos de punto
    pg.set(qn("w:w"), str(ancho))
    pg.set(qn("w:h"), str(alto))
    if horizontal:
        pg.set(qn("w:orient"), "landscape")
    elif pg.get(qn("w:orient")) is not None:
        del pg.attrib[qn("w:orient")]
    return sp


def _diagramas_horizontales(doc) -> None:
    """Pone cada diagrama ancho (y su pie) en una sección horizontal propia, a todo el ancho útil.

    Recorre el cuerpo en orden (párrafos y tablas): el corte de la sección vertical va en el último elemento
    antes de los títulos que acompañan al diagrama. Si ese elemento es una tabla, se agrega un párrafo vacío
    después de ella para llevar el corte; si ya cierra otra sección horizontal, no se agrega nada.
    """
    base = doc.element.body.sectPr
    util_cm = 27.94 - 2 * 2.0  # ancho útil en horizontal con márgenes de 2 cm
    hijos = [e for e in doc.element.body.iterchildren() if e.tag in (qn("w:p"), qn("w:tbl"))]

    def es_titulo(e) -> bool:
        if e.tag != qn("w:p"):
            return False
        estilo = e.find(qn("w:pPr") + "/" + qn("w:pStyle"))
        return estilo is not None and estilo.get(qn("w:val"), "").startswith("Heading")

    for i, e in enumerate(hijos):
        if e.tag != qn("w:p"):
            continue
        docpr = e.find(".//" + qn("wp:docPr"))
        if docpr is None or not docpr.get("descr", "").startswith(HORIZONTALES):
            continue
        j = i - 1
        while j > 0 and es_titulo(hijos[j]):
            j -= 1  # el título de la sección viaja con su diagrama a la página horizontal
        anterior = hijos[j]
        if anterior.tag == qn("w:tbl"):
            vacio = OxmlElement("w:p")
            anterior.addnext(vacio)
            anterior = vacio
        ppr = anterior.find(qn("w:pPr"))
        if ppr is None:
            ppr = OxmlElement("w:pPr")
            anterior.insert(0, ppr)
        if ppr.find(qn("w:sectPr")) is None:
            ppr.append(_sect_pr(base, horizontal=False))
        pie = hijos[i + 1]
        sp = _sect_pr(base, horizontal=True)
        mar = sp.find(qn("w:pgMar"))
        for lado in ("left", "right", "top", "bottom"):
            mar.set(qn(f"w:{lado}"), str(int(2.0 / 2.54 * 1440)))
        pie_ppr = pie.find(qn("w:pPr"))
        if pie_ppr is None:
            pie_ppr = OxmlElement("w:pPr")
            pie.insert(0, pie_ppr)
        pie_ppr.append(sp)
        ancho = Cm(util_cm)
        for etiqueta in ("wp:extent", "a:ext"):
            for img in e.iter(qn(etiqueta)):
                cx, cy = int(img.get("cx")), int(img.get("cy"))
                escala = min(ancho / cx, Cm(15.5) / cy)
                img.set("cx", str(int(cx * escala)))
                img.set("cy", str(int(cy * escala)))


def _portada(doc) -> None:
    """Reemplaza el bloque de título de pandoc por la portada UAO (como la de los laboratorios del curso)."""
    from docx.enum.text import WD_BREAK

    titulo = [p for p in doc.paragraphs if p.style.name in ("Title", "Subtitle", "Author", "Date")]
    if not titulo:
        return
    ancla = titulo[0]

    def linea(texto="", antes=0.0, alinear=WD_ALIGN_PARAGRAPH.CENTER, negrita=False, tam=12):
        par = ancla.insert_paragraph_before()
        par.style = doc.styles["Normal"]
        par.alignment = alinear
        fmt = par.paragraph_format
        fmt.space_before, fmt.space_after, fmt.line_spacing = Cm(antes), Pt(0), 1.0
        if texto:
            r = par.add_run(texto)
            r.font.name, r.font.size, r.font.bold, r.font.color.rgb = "Arial", Pt(tam), negrita, NEGRO
        return par

    logo = linea(alinear=WD_ALIGN_PARAGRAPH.LEFT)
    logo.add_run().add_picture(os.path.join(DOCS, "fuente", "logos_uao.png"), width=Cm(3.6))
    linea("COMPUTACION EN LA NUBE - 2 - (2026-2S)", antes=0.6)
    linea("PROYECTO FINAL - GRUPO 12")
    linea("Arquitectura cloud para la gestión y validación inteligente de turnos y asistencia", antes=2.2, tam=11)
    linea("en la Gerencia de Cosecha del Ingenio del Cauca S.A.S.", tam=11)
    linea("Trabajo presentado por:  JOSÉ OMAR VIDAL MERA", antes=3.0)
    linea("Docente: Ing.: JUAN GUILLERMO GOMEZ TORRES", antes=4.4)
    linea("Universidad Autónoma de Occidente - UAO", antes=5.4)
    linea("Maestría en Inteligencia Artificial y Ciencias de Datos")
    linea("Facultad de Ingeniería y Ciencias Básicas")
    linea("Santiago de Cali (Valle)")
    fin = linea("2026")
    fin.add_run().add_break(WD_BREAK.PAGE)
    for par in titulo:
        par._p.getparent().remove(par._p)


def word(md: str) -> str:
    salida = os.path.join(DOCS, "Documento_Proyecto_Final_Computacion_Nube.docx")
    subprocess.run(
        ["pandoc", md, "-o", salida, "--toc", "--toc-depth=2", f"--resource-path={DOCS}", "-M", "toc-title=Contenido"],
        check=True,
    )
    doc = Document(salida)
    for sec in doc.sections:
        sec.page_width, sec.page_height = Cm(21.59), Cm(27.94)  # carta
        sec.left_margin = sec.right_margin = Cm(2.2)
        sec.top_margin = sec.bottom_margin = Cm(2.0)
    ancho = doc.sections[0].page_width - doc.sections[0].left_margin - doc.sections[0].right_margin

    for estilo in doc.styles:
        if estilo.type == 1 and estilo.font is not None:  # estilos de párrafo
            estilo.font.color.rgb = NEGRO
            estilo.font.name = "Arial"
    for nombre, tam in (("Normal", 11), ("Body Text", 11), ("First Paragraph", 11), ("Compact", 10),
                        ("Heading 1", 15), ("Heading 2", 12.5), ("Heading 3", 11.5), ("Title", 20), ("Subtitle", 13)):
        estilo = {s.name: s for s in doc.styles}.get(nombre)
        if estilo is not None:
            estilo.font.size = Pt(tam)
            estilo.font.color.rgb = NEGRO
            if nombre.startswith("Heading") or nombre == "Title":
                estilo.font.bold = True

    for p in doc.paragraphs:
        for r in p.runs:
            r.font.color.rgb = NEGRO
            r.font.name = "Arial"
        if p.style.name in ("Title", "Subtitle", "Author", "Date"):
            p.alignment = WD_ALIGN_PARAGRAPH.CENTER
        if p.style.name in ("Body Text", "First Paragraph"):
            p.alignment = WD_ALIGN_PARAGRAPH.JUSTIFY
        for etiqueta in ("wp:extent", "a:ext"):  # imágenes al ancho útil de la página (máx. 60 % de alto)
            for img in p._p.iter(qn(etiqueta)):
                cx, cy = int(img.get("cx")), int(img.get("cy"))
                escala = min(ancho / cx, (doc.sections[0].page_height * 0.6) / cy)
                img.set("cx", str(int(cx * escala)))
                img.set("cy", str(int(cy * escala)))

    _diagramas_horizontales(doc)

    for t in doc.tables:
        _bordes(t)
        t.alignment = WD_TABLE_ALIGNMENT.CENTER
        for i, fila in enumerate(t.rows):
            for celda in fila.cells:
                _sin_sombreado(celda)
                for p in celda.paragraphs:
                    for r in p.runs:
                        r.font.size = Pt(9)
                        r.font.color.rgb = NEGRO
                        r.font.name = "Arial"
                        if i == 0:
                            r.font.bold = True
    _portada(doc)
    primera = next(p for p in doc.paragraphs if p.style.name == "Heading 1")
    primera.paragraph_format.page_break_before = True  # la identificación empieza en página propia
    # Word actualiza la tabla de contenido al abrir el archivo
    ajustes = doc.settings.element
    upd = OxmlElement("w:updateFields")
    upd.set(qn("w:val"), "true")
    ajustes.append(upd)
    doc.save(salida)
    return salida


if __name__ == "__main__":
    md = markdown()
    print("Markdown:", md)
    print("Word:", word(md))
