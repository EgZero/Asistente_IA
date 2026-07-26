import io
import sqlite3
import sys

import pytest

_STDOUT, _STDERR = sys.stdout, sys.stderr

from config import settings  # noqa: E402  (envuelve sys.stdout/stderr al importarse)
from database import db_connection  # noqa: E402


def restaurar_salida_estandar(stdout=_STDOUT, stderr=_STDERR) -> None:
    """Deshace el TextIOWrapper que config.settings instala sobre sys.stdout/stderr.

    Sin el detach(), al recolectarse el wrapper cierra el buffer subyacente (el
    archivo de captura de pytest) y la sesion termina en error.
    """
    for envoltura, original in ((sys.stdout, stdout), (sys.stderr, stderr)):
        if envoltura is not original and isinstance(envoltura, io.TextIOWrapper):
            envoltura.detach()
    sys.stdout, sys.stderr = stdout, stderr


restaurar_salida_estandar()


@pytest.fixture(autouse=True)
def ruta_bd_temporal(tmp_path, monkeypatch):
    """Aisla la base de datos: cada test usa un archivo SQLite propio en tmp_path."""
    ruta = tmp_path / "data" / "Asistente.db"
    monkeypatch.setattr(db_connection, "DB_PATH", ruta)
    return ruta


@pytest.fixture
def conexion():
    """Conexion a una base de datos temporal con el esquema real aplicado."""
    conn = db_connection.conectar()
    yield conn
    conn.close()


@pytest.fixture
def esquema_sql():
    return (settings.BASE_DIR / "database" / "Schema.sql").read_text(encoding="utf-8")


def tablas(conn: sqlite3.Connection) -> set[str]:
    filas = conn.execute("SELECT name FROM sqlite_master WHERE type = 'table'").fetchall()
    return {fila["name"] for fila in filas}
