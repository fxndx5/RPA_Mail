"""
data_writer.py
Gestiona el almacenamiento de los registros extraidos y sus adjuntos.

Estructura de salida por correo:
    output/
    ├── emails_2026-03-12_08-00-00.csv
    └── correos/
        └── 2026-03-12_08-30_Asunto-del-correo/
            ├── captura_gmail.png        <- screenshot de Gmail (gmail_screenshot.py)
            ├── correo.pdf               <- correo exportado como PDF (gmail_screenshot.py)
            ├── factura_marzo.pdf        <- adjunto original
            └── factura_marzo_pagina_001.png  <- paginas del PDF si render_pdf=True
"""

import csv
import json
import logging
import re
from datetime import datetime, date
from pathlib import Path
from typing import Optional

from src.pdf_renderer import render_pdf_to_images

logger = logging.getLogger(__name__)

STATE_FILE = ".last_run"


# ---------------------------------------------------------------------------
# Construccion de rutas
# ---------------------------------------------------------------------------

def _sanitize(name: str, max_len: int = 50) -> str:
    """Elimina caracteres invalidos para nombres de archivo/carpeta."""
    clean = re.sub(r'[\\/*?:"<>|\n\r\t]', "_", name).strip()
    return clean[:max_len].rstrip(".")


def build_email_folder(record: dict, emails_dir: Path) -> Path:
    """
    Devuelve la ruta de la carpeta dedicada a un correo especifico.
    Formato: YYYY-MM-DD_HH-MM_{asunto}
    Ejemplo: 2026-03-12_08-30_Factura-de-servicios-marzo
    """
    try:
        date_part = record["date"][:10]       # YYYY-MM-DD
        time_part = record["date"][11:16].replace(":", "-")  # HH-MM
    except Exception:
        now = datetime.now()
        date_part = now.strftime("%Y-%m-%d")
        time_part = now.strftime("%H-%M")

    subject = _sanitize(record.get("subject", "sin_asunto"), max_len=50)
    folder_name = f"{date_part}_{time_part}_{subject}"
    return emails_dir / folder_name


def _build_data_filename(prefix: str, fmt: str) -> str:
    """Genera el nombre del archivo de datos con marca temporal."""
    timestamp = datetime.now().strftime("%Y-%m-%d_%H-%M-%S")
    return f"{_sanitize(prefix)}_{timestamp}.{fmt}"


# ---------------------------------------------------------------------------
# Estado de ejecucion (control de duplicados entre corridas)
# ---------------------------------------------------------------------------

def load_last_run(output_dir: str) -> Optional[date]:
    """Lee la fecha de la ultima ejecucion exitosa. Devuelve None si no existe."""
    state_path = Path(output_dir) / STATE_FILE
    if not state_path.exists():
        return None
    try:
        content = state_path.read_text(encoding="utf-8").strip()
        return datetime.strptime(content, "%Y-%m-%d").date()
    except Exception as exc:
        logger.warning("No se pudo leer el estado anterior: %s", exc)
        return None


def save_last_run(output_dir: str) -> None:
    """Persiste la fecha de la ejecucion actual."""
    state_path = Path(output_dir) / STATE_FILE
    state_path.write_text(datetime.now().strftime("%Y-%m-%d"), encoding="utf-8")


# ---------------------------------------------------------------------------
# Escritura del archivo de datos principal (CSV / JSON)
# ---------------------------------------------------------------------------

def _prepare_row(record: dict) -> dict:
    """Elimina campos internos (prefijados con _) antes de exportar."""
    return {k: v for k, v in record.items() if not k.startswith("_")}


def write_csv(records: list[dict], filepath: Path) -> None:
    rows = [_prepare_row(r) for r in records]
    if not rows:
        return
    with open(filepath, "w", newline="", encoding="utf-8-sig") as f:
        writer = csv.DictWriter(f, fieldnames=list(rows[0].keys()))
        writer.writeheader()
        writer.writerows(rows)
    logger.info("CSV generado: %s (%d registros)", filepath, len(rows))


def write_json(records: list[dict], filepath: Path) -> None:
    rows = [_prepare_row(r) for r in records]
    if not rows:
        return
    with open(filepath, "w", encoding="utf-8") as f:
        json.dump(rows, f, ensure_ascii=False, indent=2)
    logger.info("JSON generado: %s (%d registros)", filepath, len(rows))


# ---------------------------------------------------------------------------
# Almacenamiento de adjuntos por carpeta de correo
# ---------------------------------------------------------------------------

def _save_email_attachments(
    record: dict,
    email_folder: Path,
    render_pdf: bool,
    pdf_dpi: int,
) -> None:
    """
    Guarda los adjuntos de un correo en su carpeta dedicada.
    Los adjuntos se guardan con su nombre original (la fecha ya esta en la carpeta).
    Si render_pdf=True, convierte cada PDF adjunto a imagenes PNG en la misma carpeta.
    """
    for attachment in record.get("_attachments", []):
        safe_name = _sanitize(attachment["filename"], max_len=120)
        dest_path = email_folder / safe_name

        if dest_path.exists():
            logger.debug("Adjunto ya existe, omitido: %s", dest_path)
        else:
            dest_path.write_bytes(attachment["data"])
            logger.debug("Adjunto guardado: %s", dest_path)

        if render_pdf and dest_path.suffix.lower() == ".pdf":
            render_pdf_to_images(dest_path, email_folder, dpi=pdf_dpi)


# ---------------------------------------------------------------------------
# Punto de entrada principal
# ---------------------------------------------------------------------------

def persist(records: list[dict], config: dict) -> None:
    """
    Orquesta el almacenamiento completo:
      1. Crea los directorios necesarios.
      2. Escribe el archivo de datos (CSV o JSON) con marca temporal.
      3. Crea una carpeta por correo y guarda adjuntos + imagenes de PDF.
      4. Registra en cada record la ruta _folder para que gmail_screenshot.py
         pueda escribir captura_gmail.png y correo.pdf en el mismo lugar.
      5. Actualiza el archivo de estado.
    """
    if not records:
        logger.info("No hay registros nuevos que persistir.")
        return

    output_cfg = config["output"]
    output_dir = Path(output_cfg["directory"])
    prefix = output_cfg.get("file_prefix", "emails")
    fmt = output_cfg.get("format", "csv").lower()
    emails_subdir = output_cfg.get("emails_subdir", "correos")
    render_pdf = output_cfg.get("render_pdf_as_images", False)
    pdf_dpi = int(output_cfg.get("pdf_dpi", 150))

    output_dir.mkdir(parents=True, exist_ok=True)
    emails_base = output_dir / emails_subdir

    # Archivo de datos principal (indice de todos los correos del ciclo)
    data_filename = _build_data_filename(prefix, fmt)
    data_filepath = output_dir / data_filename

    if fmt == "json":
        write_json(records, data_filepath)
    else:
        write_csv(records, data_filepath)

    # Carpeta individual por correo
    for record in records:
        email_folder = build_email_folder(record, emails_base)
        email_folder.mkdir(parents=True, exist_ok=True)

        # Exponer la ruta para que gmail_screenshot.py la use
        record["_folder"] = email_folder

        _save_email_attachments(record, email_folder, render_pdf, pdf_dpi)

    save_last_run(str(output_dir))
    logger.info(
        "Almacenamiento completado. Carpetas creadas en: %s", emails_base
    )
