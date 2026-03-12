"""
main.py
Punto de entrada del RPA de extracción de correos.
Carga la configuración, configura el planificador (APScheduler) y
ejecuta el ciclo de extracción a la hora definida en config.yaml.

Uso:
    python main.py                        # Usa config.yaml por defecto
    python main.py --config mi_config.yaml
    python main.py --run-now              # Ejecución inmediata + planificador
"""

import argparse
import logging
import os
import sys
from datetime import date, timedelta
from pathlib import Path

import yaml
from apscheduler.schedulers.blocking import BlockingScheduler
from apscheduler.triggers.cron import CronTrigger

from src.email_reader import fetch_emails
from src.data_writer import persist, load_last_run
from src.gmail_screenshot import capture_all as gmail_capture_all


# ---------------------------------------------------------------------------
# Configuración del logger
# ---------------------------------------------------------------------------

def setup_logging(config: dict) -> None:
    log_cfg = config.get("logging", {})
    level_name = log_cfg.get("level", "INFO").upper()
    level = getattr(logging, level_name, logging.INFO)
    log_file = log_cfg.get("log_file", "./logs/rpa.log")

    Path(log_file).parent.mkdir(parents=True, exist_ok=True)

    handlers = [
        logging.StreamHandler(sys.stdout),
        logging.FileHandler(log_file, encoding="utf-8"),
    ]

    logging.basicConfig(
        level=level,
        format="%(asctime)s  [%(levelname)-8s]  %(name)s — %(message)s",
        datefmt="%Y-%m-%d %H:%M:%S",
        handlers=handlers,
    )


# ---------------------------------------------------------------------------
# Carga de configuración
# ---------------------------------------------------------------------------

def load_config(config_path: str) -> dict:
    with open(config_path, "r", encoding="utf-8") as f:
        cfg = yaml.safe_load(f)

    # Validaciones mínimas
    required = [
        ("email", "server"),
        ("email", "address"),
        ("email", "password"),
        ("schedule", "time"),
        ("output", "directory"),
    ]
    for section, key in required:
        if not cfg.get(section, {}).get(key):
            raise ValueError(
                f"Configuración incompleta: falta '{section}.{key}' en {config_path}"
            )

    return cfg


# ---------------------------------------------------------------------------
# Tarea principal de extracción
# ---------------------------------------------------------------------------

def extraction_job(config: dict) -> None:
    """
    Tarea ejecutada por el planificador.
    Determina el rango de fechas, extrae correos y persiste los datos.
    """
    logger = logging.getLogger("rpa.job")
    logger.info("=== Inicio del ciclo de extracción ===")

    since_date = None
    if config.get("filters", {}).get("since_last_run", True):
        last_run = load_last_run(config["output"]["directory"])
        if last_run:
            since_date = last_run
            logger.info("Extrayendo correos desde: %s", since_date)
        else:
            logger.info("Primera ejecución: extrayendo todos los correos disponibles.")

    try:
        records = fetch_emails(config, since_date=since_date)
    except Exception as exc:
        logger.error("Error durante la extracción de correos: %s", exc, exc_info=True)
        return

    if not records:
        logger.info("No se encontraron correos nuevos en este ciclo.")
        # Actualizar estado igualmente para no volver a consultar fechas pasadas
        from src.data_writer import save_last_run
        output_dir = config["output"]["directory"]
        Path(output_dir).mkdir(parents=True, exist_ok=True)
        save_last_run(output_dir)
        logger.info("=== Ciclo finalizado sin nuevos registros ===")
        return

    try:
        persist(records, config)
    except Exception as exc:
        logger.error("Error durante el almacenamiento: %s", exc, exc_info=True)
        return

    # Capturas de pantalla de Gmail (opcional, controlado por config)
    if config.get("output", {}).get("gmail_screenshots", False):
        try:
            gmail_capture_all(records, config)
        except Exception as exc:
            logger.error("Error durante las capturas de Gmail: %s", exc, exc_info=True)

    logger.info("=== Ciclo de extracción completado. Registros: %d ===", len(records))


# ---------------------------------------------------------------------------
# Configuración del planificador
# ---------------------------------------------------------------------------

def start_scheduler(config: dict, run_now: bool = False) -> None:
    logger = logging.getLogger("rpa.scheduler")

    schedule_time = config["schedule"]["time"]
    try:
        hour, minute = map(int, schedule_time.split(":"))
    except ValueError:
        raise ValueError(
            f"Formato de hora inválido: '{schedule_time}'. Use HH:MM (ej: 08:30)"
        )

    if run_now or config.get("schedule", {}).get("run_on_start", False):
        logger.info("Ejecutando extracción inmediata antes de iniciar el planificador.")
        extraction_job(config)

    scheduler = BlockingScheduler(timezone="America/Bogota")
    scheduler.add_job(
        extraction_job,
        trigger=CronTrigger(hour=hour, minute=minute),
        args=[config],
        id="email_extraction",
        name="RPA Email Extractor",
        misfire_grace_time=300,   # 5 minutos de tolerancia si el sistema estaba ocupado
    )

    logger.info(
        "Planificador iniciado. Próxima ejecución programada a las %02d:%02d (America/Bogota).",
        hour,
        minute,
    )
    logger.info("Presione Ctrl+C para detener el proceso.")

    try:
        scheduler.start()
    except (KeyboardInterrupt, SystemExit):
        logger.info("Proceso detenido manualmente.")


# ---------------------------------------------------------------------------
# CLI
# ---------------------------------------------------------------------------

def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="RPA Email Extractor — extrae y almacena correos periódicamente."
    )
    parser.add_argument(
        "--config",
        default="config.yaml",
        help="Ruta al archivo de configuración YAML (por defecto: config.yaml)",
    )
    parser.add_argument(
        "--run-now",
        action="store_true",
        help="Ejecutar una extracción inmediatamente al arrancar, antes del ciclo programado.",
    )
    return parser.parse_args()


# ---------------------------------------------------------------------------
# Entrada principal
# ---------------------------------------------------------------------------

if __name__ == "__main__":
    args = parse_args()

    if not Path(args.config).exists():
        print(f"ERROR: No se encontró el archivo de configuración: {args.config}")
        sys.exit(1)

    config = load_config(args.config)
    setup_logging(config)

    logging.getLogger("rpa.main").info(
        "Configuración cargada desde: %s", args.config
    )

    start_scheduler(config, run_now=args.run_now)
