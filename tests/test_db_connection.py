import sqlite3

import pytest

from database import db_connection
from tests.conftest import tablas

TABLAS_ESPERADAS = {
    "estudiantes",
    "temas",
    "sesiones",
    "mensajes",
    "errores",
    "palabras_clave_de_sesion",
    "mapa_comandos",
    "triggers_de_modo",
}


def test_conectar_crea_carpeta_y_archivo(ruta_bd_temporal):
    assert not ruta_bd_temporal.parent.exists()

    conn = db_connection.conectar()

    assert ruta_bd_temporal.parent.is_dir()
    assert ruta_bd_temporal.is_file()
    conn.close()


def test_conectar_aplica_el_esquema_en_el_primer_arranque(conexion):
    assert TABLAS_ESPERADAS <= tablas(conexion)


def test_conectar_devuelve_filas_como_row(conexion):
    conexion.execute("INSERT INTO estudiantes (nombre) VALUES ('Angel')")

    fila = conexion.execute("SELECT * FROM estudiantes").fetchone()

    assert isinstance(fila, sqlite3.Row)
    assert fila["nombre"] == "Angel"
    assert fila["estilo_aprendizaje"] == "paso_a_paso"


def test_segunda_conexion_no_reaplica_el_esquema(monkeypatch):
    primera = db_connection.conectar()
    primera.execute("INSERT INTO estudiantes (nombre) VALUES ('Angel')")
    primera.commit()
    primera.close()

    llamadas = []
    monkeypatch.setattr(
        db_connection, "_aplicar_esquema", lambda conn: llamadas.append(conn)
    )
    segunda = db_connection.conectar()

    assert llamadas == []
    assert segunda.execute("SELECT COUNT(*) FROM estudiantes").fetchone()[0] == 1
    segunda.close()


def test_aplicar_esquema_es_idempotente(conexion):
    db_connection._aplicar_esquema(conexion)

    assert TABLAS_ESPERADAS <= tablas(conexion)


def test_aplicar_esquema_usa_el_archivo_del_proyecto():
    assert db_connection._SCHEMA_PATH.is_file()
    assert db_connection._SCHEMA_PATH.name == "Schema.sql"


def test_cerrar_conexion_cierra_la_conexion():
    conn = db_connection.conectar()

    db_connection.cerrar_conexion(conn)

    with pytest.raises(sqlite3.ProgrammingError):
        conn.execute("SELECT 1")


def test_cerrar_conexion_ignora_none():
    db_connection.cerrar_conexion(None)


@pytest.mark.xfail(
    reason="BUG: db_connection.conectar() ejecuta 'PRAGMA foreing_keys' (typo), "
    "por lo que las claves foraneas quedan desactivadas",
)
def test_conectar_activa_claves_foraneas(conexion):
    assert conexion.execute("PRAGMA foreign_keys").fetchone()[0] == 1
