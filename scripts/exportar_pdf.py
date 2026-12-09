"""Exporta el Word a PDF con la tabla de contenido actualizada (LibreOffice por UNO).

Uso: python3 scripts/exportar_pdf.py docs/Documento_Proyecto_Final_Computacion_Nube.docx \
         docs/proyecto_final_cloud_grupo_12.pdf
"""

import subprocess
import sys
import time

import uno  # type: ignore[import-not-found]
from com.sun.star.beans import PropertyValue  # type: ignore[import-not-found]


def _prop(nombre: str, valor) -> PropertyValue:
    p = PropertyValue()
    p.Name, p.Value = nombre, valor
    return p


def exportar(origen: str, destino: str) -> None:
    proc = subprocess.Popen(["soffice", "--headless", "--invisible", "--norestore",
                             "--accept=socket,host=localhost,port=2002;urp;"])
    ctx = None
    for _ in range(40):
        try:
            local = uno.getComponentContext()
            resolver = local.ServiceManager.createInstanceWithContext("com.sun.star.bridge.UnoUrlResolver", local)
            ctx = resolver.resolve("uno:socket,host=localhost,port=2002;urp;StarOffice.ComponentContext")
            break
        except Exception:  # noqa: BLE001 - LibreOffice aún no acepta conexiones
            time.sleep(0.5)
    escritorio = ctx.ServiceManager.createInstanceWithContext("com.sun.star.frame.Desktop", ctx)
    doc = escritorio.loadComponentFromURL(uno.systemPathToFileUrl(origen), "_blank", 0, (_prop("Hidden", True),))
    estilos = doc.getStyleFamilies().getByName("ParagraphStyles")
    for nombre in ("Contents 1", "Contents 2", "Contents 3"):
        if estilos.hasByName(nombre):  # la tabla de contenido cabe en una página
            est = estilos.getByName(nombre)
            est.ParaTopMargin, est.ParaBottomMargin = 0, 60
    indices = doc.getDocumentIndexes()
    for i in range(indices.getCount()):
        indices.getByIndex(i).update()
    doc.refresh()
    doc.storeToURL(uno.systemPathToFileUrl(destino), (_prop("FilterName", "writer_pdf_Export"),))
    doc.close(True)
    try:
        escritorio.terminate()
    except Exception:  # noqa: BLE001 - LibreOffice puede cerrar la conexión al terminar
        pass
    proc.wait(timeout=30)


if __name__ == "__main__":
    exportar(sys.argv[1], sys.argv[2])
