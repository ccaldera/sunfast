"""Acceso a SQLite. Cada módulo crea sus propias tablas con CREATE TABLE IF NOT EXISTS.

Sin WAL: en Azure /home es un disco de red. Una conexión por operación.
"""

import sqlite3
from contextlib import contextmanager
from pathlib import Path
from typing import Iterator

from sunfast import config


@contextmanager
def conectar() -> Iterator[sqlite3.Connection]:
    """Abre una conexión, hace commit al salir sin error y rollback si hay excepción."""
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
