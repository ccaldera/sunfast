"""Configuración leída del entorno (App Settings en Azure, `.env` en local).

Ningún secreto vive en el repo: TOKEN_SECRET y WEBHOOK_URL solo existen en el entorno.
"""

import json
import os
from datetime import date
from decimal import Decimal, InvalidOperation
from pathlib import Path

try:  # `.env` solo para desarrollo local
    from dotenv import load_dotenv

    load_dotenv()
except ImportError:  # pragma: no cover
    pass

RAIZ = Path(__file__).resolve().parent.parent


class ConfigError(RuntimeError):
    """Configuración inválida: el servidor no debe arrancar."""


def _margen(valor: str) -> Decimal:
    try:
        margen = Decimal(valor)
    except InvalidOperation as e:
        raise ConfigError(f"MARGEN inválido: {valor!r}") from e
    if not Decimal(0) <= margen < Decimal(1):
        raise ConfigError(f"MARGEN debe estar en [0, 1): {valor!r}")
    return margen


def _hoy(data_path: Path) -> date:
    valor = os.environ.get("HOY")
    if not valor:
        with data_path.open(encoding="utf-8") as f:
            valor = json.load(f)["hoy"]
    return date.fromisoformat(valor)


# URL pública sin barra final. Todas las URLs OAuth se construyen con esto, nunca con la
# petición: Azure termina TLS en un proxy y la app ve http.
BASE_URL: str = os.environ.get("BASE_URL", "http://localhost:8000").rstrip("/")
ES_PRODUCCION: bool = BASE_URL.startswith("https://")

# Margen de la cotización: parámetro de configuración, 0.12 por defecto.
MARGEN: Decimal = _margen(os.environ.get("MARGEN", "0.12"))

# Canal que recibe el aviso de "pedir camión" (Discord, Slack o webhook.site).
WEBHOOK_URL: str = os.environ.get("WEBHOOK_URL", "")

# Llave HMAC para guardar los tokens hasheados. Obligatoria fuera de localhost.
TOKEN_SECRET: str = os.environ.get("TOKEN_SECRET", "")
if not TOKEN_SECRET:
    if ES_PRODUCCION:
        raise ConfigError("Falta TOKEN_SECRET en el entorno.")
    TOKEN_SECRET = "solo-desarrollo-local"

# SQLite. En Azure: /home/data/sunfast.db (persistente entre reinicios y redeploys).
DB_PATH: str = os.environ.get("DB_PATH", str(RAIZ / "data" / "local.db"))

DATA_PATH: Path = Path(os.environ.get("DATA_PATH", str(RAIZ / "data" / "sunfast-demo.json")))

# Fecha de referencia para vigencias y solicitudes. Por defecto el "hoy" del JSON (2026-12-05).
HOY: date = _hoy(DATA_PATH)
