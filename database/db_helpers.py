#Utilidades compartidas para hablar con SQLite.
#Centralizan los patrones que antes se repetian en cada consulta:
#ejecutar + commit, leer una fila, leer varias, y el "buscar / insertar si no existe".

import sqlite3
from typing import Any, Optional, Sequence

Parametros = Sequence[Any]


def escribir(conexion: sqlite3.Connection, sql: str, parametros: Parametros = ()) -> sqlite3.Cursor:
    """Ejecuta una sentencia de escritura (INSERT/UPDATE/DELETE) y confirma los cambios."""
    cursor = conexion.execute(sql, parametros)
    conexion.commit()
    return cursor


def insertar(conexion: sqlite3.Connection, sql: str, parametros: Parametros = ()) -> int:
    """Ejecuta un INSERT y retorna el id de la fila creada."""
    return escribir(conexion, sql, parametros).lastrowid


def escribir_muchos(conexion: sqlite3.Connection, sql: str, filas: Sequence[Parametros]) -> int:
    """Ejecuta la misma sentencia para varias filas y retorna cuantas se procesaron."""
    conexion.executemany(sql, filas)
    conexion.commit()
    return len(filas)


def leer_uno(conexion: sqlite3.Connection, sql: str, parametros: Parametros = ()) -> Optional[sqlite3.Row]:
    """Retorna la primera fila del resultado o None."""
    return conexion.execute(sql, parametros).fetchone()


def leer_todos(conexion: sqlite3.Connection, sql: str, parametros: Parametros = ()) -> list[sqlite3.Row]:
    """Retorna todas las filas del resultado (lista vacia si no hay)."""
    return conexion.execute(sql, parametros).fetchall()


def obtener_o_insertar(
    conexion: sqlite3.Connection,
    sql_buscar: str,
    parametros_buscar: Parametros,
    columna_id: str,
    sql_insertar: str,
    parametros_insertar: Parametros,
) -> int:
    """
    Busca una fila y retorna su id; si no existe la inserta y retorna el id nuevo.
    Usado por los 'obtener_o_crear_*' del MemoryManager.
    """
    fila = leer_uno(conexion, sql_buscar, parametros_buscar)
    if fila:
        return fila[columna_id]
    return insertar(conexion, sql_insertar, parametros_insertar)


def incrementar_o_insertar(
    conexion: sqlite3.Connection,
    sql_buscar: str,
    parametros_buscar: Parametros,
    columna_id: str,
    sql_incrementar: str,
    sql_insertar: str,
    parametros_insertar: Parametros,
) -> None:
    """
    Patron 'contador': si la fila ya existe se ejecuta 'sql_incrementar' con su id,
    si no existe se inserta una nueva. Usado por errores y palabras clave.
    """
    fila = leer_uno(conexion, sql_buscar, parametros_buscar)
    if fila:
        escribir(conexion, sql_incrementar, (fila[columna_id],))
    else:
        escribir(conexion, sql_insertar, parametros_insertar)
