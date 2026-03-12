"""
email_reader.py
Responsable de conectarse al servidor IMAP, filtrar y leer correos,
extraer metadatos, cuerpo del mensaje y adjuntos.
"""

import imaplib
import email
import logging
import os
from email.header import decode_header
from datetime import datetime, date, timedelta
from typing import Optional

logger = logging.getLogger(__name__)


def _decode_mime_words(value: str) -> str:
    """Decodifica encabezados MIME (asunto, remitente, etc.) a UTF-8."""
    parts = decode_header(value)
    decoded = []
    for part, enc in parts:
        if isinstance(part, bytes):
            decoded.append(part.decode(enc or "utf-8", errors="replace"))
        else:
            decoded.append(part)
    return "".join(decoded)


def _get_body(msg: email.message.Message) -> tuple[str, str]:
    """
    Extrae el cuerpo del mensaje en texto plano y HTML.
    Devuelve (body_plain, body_html).
    """
    body_plain = ""
    body_html = ""

    if msg.is_multipart():
        for part in msg.walk():
            content_type = part.get_content_type()
            content_disposition = str(part.get("Content-Disposition", ""))

            if "attachment" in content_disposition:
                continue

            if content_type == "text/plain" and not body_plain:
                payload = part.get_payload(decode=True)
                charset = part.get_content_charset() or "utf-8"
                body_plain = payload.decode(charset, errors="replace")

            elif content_type == "text/html" and not body_html:
                payload = part.get_payload(decode=True)
                charset = part.get_content_charset() or "utf-8"
                body_html = payload.decode(charset, errors="replace")
    else:
        payload = msg.get_payload(decode=True)
        charset = msg.get_content_charset() or "utf-8"
        if msg.get_content_type() == "text/html":
            body_html = payload.decode(charset, errors="replace")
        else:
            body_plain = payload.decode(charset, errors="replace")

    return body_plain, body_html


def _collect_attachments(msg: email.message.Message) -> list[dict]:
    """
    Recopila todos los adjuntos del mensaje.
    Devuelve lista de dicts con 'filename' y 'data' (bytes).
    """
    attachments = []
    for part in msg.walk():
        content_disposition = str(part.get("Content-Disposition", ""))
        if "attachment" in content_disposition:
            raw_name = part.get_filename() or "adjunto_sin_nombre"
            filename = _decode_mime_words(raw_name)
            data = part.get_payload(decode=True)
            if data:
                attachments.append({"filename": filename, "data": data})
    return attachments


def _build_imap_date_criterion(since_date: date) -> str:
    """Convierte un objeto date al formato de fecha que espera IMAP: DD-Mon-YYYY."""
    months = [
        "Jan", "Feb", "Mar", "Apr", "May", "Jun",
        "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"
    ]
    return f"{since_date.day:02d}-{months[since_date.month - 1]}-{since_date.year}"


def fetch_emails(
    config: dict,
    since_date: Optional[date] = None,
) -> list[dict]:
    """
    Conecta al servidor IMAP, aplica filtros y devuelve una lista de registros.

    Cada registro contiene:
        message_id, date, sender, recipients, subject,
        body_plain, body_html, has_attachments, attachment_names, raw_msg
    """
    email_cfg = config["email"]
    filters_cfg = config.get("filters", {})

    server = email_cfg["server"]
    port = int(email_cfg["port"])
    address = email_cfg["address"]
    password = email_cfg["password"]
    folder = email_cfg.get("folder", "INBOX")

    logger.info("Conectando a %s:%s como %s", server, port, address)

    try:
        conn = imaplib.IMAP4_SSL(server, port)
        conn.login(address, password)
    except imaplib.IMAP4.error as exc:
        logger.error("Error de autenticación IMAP: %s", exc)
        raise

    conn.select(folder)

    # --- Construir criterios de búsqueda ---
    criteria = []

    if filters_cfg.get("only_unread"):
        criteria.append("UNSEEN")

    if since_date:
        imap_date = _build_imap_date_criterion(since_date)
        criteria.append(f'SINCE "{imap_date}"')

    sender_filter = filters_cfg.get("sender", "").strip()
    if sender_filter:
        criteria.append(f'FROM "{sender_filter}"')

    subject_filter = filters_cfg.get("subject_contains", "").strip()
    if subject_filter:
        criteria.append(f'SUBJECT "{subject_filter}"')

    search_query = "(" + " ".join(criteria) + ")" if criteria else "ALL"
    logger.info("Criterio de búsqueda IMAP: %s", search_query)

    status, message_ids = conn.search(None, search_query)
    if status != "OK" or not message_ids[0]:
        logger.info("No se encontraron mensajes con los filtros aplicados.")
        conn.logout()
        return []

    ids = message_ids[0].split()
    logger.info("Mensajes encontrados: %d", len(ids))

    records = []
    for uid in ids:
        status, msg_data = conn.fetch(uid, "(RFC822)")
        if status != "OK":
            logger.warning("No se pudo obtener el mensaje UID=%s", uid.decode())
            continue

        raw_email = msg_data[0][1]
        msg = email.message_from_bytes(raw_email)

        # Metadatos
        message_id = msg.get("Message-ID", "").strip()
        subject = _decode_mime_words(msg.get("Subject", "(sin asunto)"))
        sender = _decode_mime_words(msg.get("From", ""))
        recipients = _decode_mime_words(msg.get("To", ""))
        date_str = msg.get("Date", "")

        # Parsear fecha del mensaje
        try:
            parsed_date = email.utils.parsedate_to_datetime(date_str)
            date_iso = parsed_date.strftime("%Y-%m-%d %H:%M:%S")
        except Exception:
            date_iso = date_str

        body_plain, body_html = _get_body(msg)
        attachments = _collect_attachments(msg)

        records.append({
            "message_id": message_id,
            "date": date_iso,
            "sender": sender,
            "recipients": recipients,
            "subject": subject,
            "body_plain": body_plain.strip(),
            "body_html": body_html.strip(),
            "has_attachments": len(attachments) > 0,
            "attachment_names": "; ".join(a["filename"] for a in attachments),
            "_attachments": attachments,  # raw para escritura a disco
        })

    conn.logout()
    logger.info("Extracción IMAP finalizada. Registros recuperados: %d", len(records))
    return records
