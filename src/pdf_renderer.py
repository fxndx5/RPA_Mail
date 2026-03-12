"""
pdf_renderer.py
Convierte cada pagina de un archivo PDF en una imagen PNG.
Utiliza PyMuPDF (fitz), que no requiere dependencias externas del sistema operativo.
"""

import logging
from pathlib import Path

logger = logging.getLogger(__name__)

try:
    import fitz  
    PYMUPDF_AVAILABLE = True
except ImportError:
    PYMUPDF_AVAILABLE = False
    logger.warning(
        "PyMuPDF no esta instalado. La conversion de PDF a imagen estara deshabilitada. "
        "Instalar con: pip install pymupdf"
    )


def render_pdf_to_images(
    pdf_path: Path,
    output_dir: Path,
    dpi: int = 150,
) -> list[Path]:
    """
    Renderiza cada pagina de un PDF como imagen PNG independiente.

    Parametros:
        pdf_path   : Ruta al archivo PDF de origen.
        output_dir : Directorio donde se guardaran las imagenes.
        dpi        : Resolucion de salida en puntos por pulgada (default 150).
                     Valores recomendados: 96 (baja), 150 (media), 300 (alta).

    Devuelve:
        Lista de rutas (Path) de las imagenes generadas.
        Lista vacia si el PDF no tiene paginas o hay algun error.

    Convencion de nombre de salida:
        {nombre_del_pdf}_pagina_{N:03d}.png
        Ejemplo: 2026-03-12_factura_pagina_001.png
    """
    if not PYMUPDF_AVAILABLE:
        return []

    if not pdf_path.exists():
        logger.error("PDF no encontrado: %s", pdf_path)
        return []

    output_dir.mkdir(parents=True, exist_ok=True)
    stem = pdf_path.stem  
    generated = []

    try:
        doc = fitz.open(str(pdf_path))
    except Exception as exc:
        logger.error("No se pudo abrir el PDF '%s': %s", pdf_path.name, exc)
        return []

    total_pages = len(doc)
    if total_pages == 0:
        logger.warning("El PDF '%s' no contiene paginas.", pdf_path.name)
        doc.close()
        return []

    #escala para convertir puntos a pixeles segun el DPI deseado (72 puntos por pulgada es la referencia)
    zoom = dpi / 72.0
    matrix = fitz.Matrix(zoom, zoom)

    logger.info(
        "Renderizando '%s' (%d pagina(s)) a %d DPI...",
        pdf_path.name, total_pages, dpi
    )

    for page_index in range(total_pages):
        page = doc.load_page(page_index)
        pixmap = page.get_pixmap(matrix=matrix, alpha=False)

        image_name = f"{stem}_pagina_{page_index + 1:03d}.png"
        image_path = output_dir / image_name

        pixmap.save(str(image_path))
        generated.append(image_path)
        logger.debug("Pagina %d guardada: %s", page_index + 1, image_path)

    doc.close()
    logger.info(
        "Conversion completada: %d imagen(es) generadas desde '%s'.",
        len(generated), pdf_path.name
    )
    return generated
