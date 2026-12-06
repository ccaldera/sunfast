"""Persistencia en SQLite: un solo lugar para el esquema y las conexiones.

Sin WAL: en Azure `/home` es un disco de red. Una conexión por operación.
"""

import sqlite3
from contextlib import contextmanager
from pathlib import Path
from typing import Iterator

from sunfast import config

ESQUEMA = (
    # OAuth: clientes registrados (DCR), solicitudes de /authorize, códigos y tokens (hasheados).
    "CREATE TABLE IF NOT EXISTS clients (client_id TEXT PRIMARY KEY, data TEXT NOT NULL)",
    """CREATE TABLE IF NOT EXISTS auth_requests (
        id TEXT PRIMARY KEY, client_id TEXT, redirect_uri TEXT, explicit INTEGER,
        code_challenge TEXT, state TEXT, scopes TEXT, resource TEXT, expires_at REAL)""",
    """CREATE TABLE IF NOT EXISTS auth_codes (
        code TEXT PRIMARY KEY, client_id TEXT, redirect_uri TEXT, explicit INTEGER,
        code_challenge TEXT, scopes TEXT, resource TEXT,
        email TEXT, nombre TEXT, empresa TEXT, rol TEXT, expires_at REAL)""",
    """CREATE TABLE IF NOT EXISTS tokens (
        hash TEXT PRIMARY KEY, tipo TEXT, client_id TEXT, scopes TEXT, resource TEXT,
        email TEXT, nombre TEXT, empresa TEXT, rol TEXT, expires_at REAL, pareja TEXT)""",
    # Solicitudes de camión con referencia consecutiva SF-0001, SF-0002...
    """CREATE TABLE IF NOT EXISTS solicitudes (
        id INTEGER PRIMARY KEY AUTOINCREMENT, referencia TEXT UNIQUE,
        empresa TEXT, solicitante_nombre TEXT, solicitante_email TEXT,
        origen TEXT, destino TEXT, fecha TEXT, equipo TEXT, producto TEXT,
        notas TEXT, creado_en TEXT, webhook_ok INTEGER)""",
)


@contextmanager
def conectar() -> Iterator[sqlite3.Connection]:
    """Transacción corta: commit al salir sin error, rollback si hay excepción."""
    Path(config.DB_PATH).parent.mkdir(parents=True, exist_ok=True)
    con = sqlite3.connect(config.DB_PATH, timeout=10, isolation_level=None)
    con.row_factory = sqlite3.Row
    try:
        con.execute("BEGIN IMMEDIATE")
        yield con
        con.execute("COMMIT")
    except BaseException:
        con.execute("ROLLBACK")
        raise
    finally:
        con.close()


def inicializar() -> None:
    """Crea las tablas si no existen. Se llama una vez al arrancar la app."""
    with conectar() as con:
        for sentencia in ESQUEMA:
            con.execute(sentencia)
