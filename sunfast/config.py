"""Configuración leída del entorno (App Settings en Azure, .env en local).

Ningún secreto vive en el repo: TOKEN_SECRET y WEBHOOK_URL solo existen en el entorno.
"""

import json
import os
from datetime import date
from decimal import Decimal
from pathlib import Path

try:  # .env solo para desarrollo local
    from dotenv import load_dotenv

    load_dotenv()
except ImportError:  # pragma: no cover
    pass

RAIZ = Path(__file__).resolve().parent.parent

# URL pública HTTPS sin barra final. Todas las URLs OAuth se construyen con esto,
# nunca con la petición (Azure termina TLS en un proxy y la app ve http).
BASE_URL: str = os.environ.get("BASE_URL", "http://localhost:8000").rstrip("/")

# Margen de la cotización: parámetro de configuración, 0.12 por defecto.
MARGEN: Decimal = Decimal(os.environ.get("MARGEN", "0.12"))

# Canal que recibe el aviso de "pedir camión" (webhook.site, Discord o Slack).
WEBHOOK_URL: str = os.environ.get("WEBHOOK_URL", "")

# Secreto para firmar/hashear tokens. Obligatorio en producción.
TOKEN_SECRET: str = os.environ.get("TOKEN_SECRET", "")
if not TOKEN_SECRET:
    TOKEN_SECRET = "solo-desarrollo-local-no-usar-en-produccion"

# SQLite. En Azure: /home/data/sunfast.db (persistente entre reinicios y redeploys).
DB_PATH: str = os.environ.get("DB_PATH", str(RAIZ / "data" / "local.db"))

DATA_PATH: Path = Path(os.environ.get("DATA_PATH", str(RAIZ / "data" / "sunfast-demo.json")))


def _hoy() -> date:
    valor = os.environ.get("HOY")
    if not valor:
        with DATA_PATH.open(encoding="utf-8") as f:
            valor = json.load(f)["hoy"]
    return date.fromisoformat(valor)


# Fecha de referencia para vigencias. Por defecto el "hoy" del JSON (2026-12-05).
HOY: date = _hoy()
