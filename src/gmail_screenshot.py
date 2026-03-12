"""
gmail_screenshot.py
Abre Gmail en un navegador Chromium (via Playwright), busca cada correo
por su Message-ID y guarda dentro de su carpeta dedicada:
  - captura_gmail.png  : screenshot de la vista completa del correo
  - correo.pdf         : el correo exportado como documento PDF

Primera ejecucion:
    El navegador se abre en modo visible para que el usuario inicie sesion
    manualmente. La sesion se guarda en disco para ejecuciones posteriores.

Ejecuciones siguientes:
    El navegador corre en modo headless usando la sesion guardada.
"""

import logging
import re
import urllib.parse
from datetime import datetime
from pathlib import Path

logger = logging.getLogger(__name__)

SESSION_FILE = ".gmail_session.json"

try:
    from playwright.sync_api import sync_playwright, TimeoutError as PlaywrightTimeout
    PLAYWRIGHT_AVAILABLE = True
except ImportError:
    PLAYWRIGHT_AVAILABLE = False
    logger.warning(
        "Playwright no esta instalado. Las capturas de Gmail estaran deshabilitadas. "
        "Instalar con: pip install playwright && playwright install chromium"
    )


# ---------------------------------------------------------------------------
# Gestion de sesion
# ---------------------------------------------------------------------------

def _session_path(output_dir: Path) -> Path:
    return output_dir / SESSION_FILE


def _login_and_save_session(page, context, session_path: Path) -> bool:
    """
    Abre Gmail en modo visible, espera el login manual del usuario
    y persiste la sesion resultante en disco.
    """
    print("\n" + "=" * 60)
    print("PRIMERA EJECUCION: Se requiere inicio de sesion manual.")
    print("Se ha abierto una ventana de Chrome con Gmail.")
    print("Por favor inicie sesion con su cuenta de Google.")
    print("El proceso continuara automaticamente una vez detecte")
    print("que esta dentro del buzon de entrada.")
    print("=" * 60 + "\n")

    page.goto("https://mail.google.com", wait_until="domcontentloaded")

    try:
        page.wait_for_url("**/mail.google.com/mail/**", timeout=180_000)
    except PlaywrightTimeout:
        logger.error("Tiempo de espera agotado para el inicio de sesion (3 minutos).")
        return False

    session_path.parent.mkdir(parents=True, exist_ok=True)
    context.storage_state(path=str(session_path))
    logger.info("Sesion de Gmail guardada en: %s", session_path)
    print("\nSesion guardada. Las proximas ejecuciones seran automaticas.\n")
    return True


# ---------------------------------------------------------------------------
# Captura de un correo individual
# ---------------------------------------------------------------------------

def _capture_email(page, record: dict) -> bool:
    """
    Busca el correo en Gmail por su Message-ID, toma el screenshot y
    exporta el PDF. Ambos archivos se guardan en record['_folder'].
    Devuelve True si al menos el screenshot se realizo correctamente.
    """
    folder = record.get("_folder")
    if not folder:
        logger.warning("El registro no tiene _folder asignado: %s", record.get("subject"))
        return False

    folder = Path(folder)
    png_path = folder / "captura_gmail.png"
    pdf_path = folder / "correo.pdf"

    message_id = record.get("message_id", "").strip().strip("<>")
    if not message_id:
        logger.warning("Sin Message-ID, se omite la captura: %s", record.get("subject"))
        return False

    # rfc822msgid es el operador de Gmail para buscar por Message-ID exacto
    search_query = urllib.parse.quote(f"rfc822msgid:{message_id}")
    search_url = f"https://mail.google.com/mail/u/0/#search/{search_query}"

    try:
        page.goto(search_url, wait_until="networkidle", timeout=30_000)
    except PlaywrightTimeout:
        logger.warning("Tiempo de carga agotado: %s", message_id)
        return False

    # Hacer clic en el primer resultado de la busqueda
    try:
        first_row = page.locator("tr.zA").first
        first_row.wait_for(timeout=10_000)
        first_row.click()
    except PlaywrightTimeout:
        logger.warning(
            "Correo no encontrado en Gmail (puede haber sido eliminado). "
            "Message-ID: %s", message_id
        )
        return False

    # Esperar a que el cuerpo del correo cargue
    try:
        page.wait_for_selector("div.adn", timeout=15_000)
    except PlaywrightTimeout:
        logger.warning("El cuerpo del correo no cargo completamente: %s", message_id)

    folder.mkdir(parents=True, exist_ok=True)

    # Screenshot de pagina completa
    if not png_path.exists():
        page.screenshot(path=str(png_path), full_page=True)
        logger.info("Screenshot guardado: %s", png_path)
    else:
        logger.debug("Screenshot ya existe, omitido: %s", png_path)

    # Exportar como PDF (solo en modo headless con Chromium)
    if not pdf_path.exists():
        try:
            page.pdf(
                path=str(pdf_path),
                format="A4",
                print_background=True,
            )
            logger.info("PDF del correo guardado: %s", pdf_path)
        except Exception as exc:
            logger.warning("No se pudo exportar el correo como PDF: %s", exc)
    else:
        logger.debug("PDF del correo ya existe, omitido: %s", pdf_path)

    return True


# ---------------------------------------------------------------------------
# Punto de entrada principal
# ---------------------------------------------------------------------------

def capture_all(records: list[dict], config: dict) -> None:
    """
    Orquesta las capturas de Gmail para todos los registros.
    Requiere que persist() haya sido llamado antes para que cada record
    tenga la clave _folder con la ruta de su carpeta dedicada.
    """
    if not PLAYWRIGHT_AVAILABLE:
        return

    output_dir = Path(config["output"]["directory"])
    session_path = _session_path(output_dir)
    first_run = not session_path.exists()

    with sync_playwright() as playwright:
        browser = playwright.chromium.launch(headless=not first_run)

        if first_run:
            context = browser.new_context(viewport={"width": 1440, "height": 900})
        else:
            context = browser.new_context(
                storage_state=str(session_path),
                viewport={"width": 1440, "height": 900},
            )

        page = context.new_page()

        if first_run:
            ok = _login_and_save_session(page, context, session_path)
            if not ok:
                browser.close()
                return
        else:
            page.goto("https://mail.google.com", wait_until="domcontentloaded")

        total = 0
        for record in records:
            success = _capture_email(page, record)
            if success:
                total += 1

        browser.close()
        logger.info("Capturas de Gmail completadas: %d / %d", total, len(records))
