#RESPONSABILIDAD - CREAR BD SI NO EXISTE, CREAR CARPETA DATA SI NO EXISTE, Y APLICAR EL ESQUEMA (TODO EN EL PRIMER ARRANQUE)

import sqlite3
import logging
from typing import Optional
from config.settings import BASE_DIR, DB_PATH

logger = logging.getLogger(__name__)

#Ruta al esquema SQL

_SCHEMA_PATH = BASE_DIR / "database" / "Schema.sql"


class ErrorBaseDeDatos(RuntimeError):
    """Error irrecuperable al preparar o abrir la base de datos."""


def conectar() -> sqlite3.Connection:
    """
    Retorna un conexion activa a SQLite
    -Crea la carpeta Data si no existe
    Crea la base de datos si no existe
    Aplica el esquema en el primer arranque
    Activa claves formaneas (Estas estan desactivadas)

    Lanza ErrorBaseDeDatos si algo falla; nunca retorna una conexion a medio
    inicializar. Si el primer arranque falla, borra el archivo incompleto para
    que el siguiente intento vuelva a aplicar el esquema.
    """
    #Crear carpeta data (si no existe)
    try:
        DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    except OSError as e:
        raise ErrorBaseDeDatos(
            f"No se pudo crear la carpeta de datos {DB_PATH.parent}: {e}"
        ) from e

    primera_ejecucion = not DB_PATH.exists()
    #si la carpeta no existe, es la primera ejecucion, si existe no lo es
    try:
        conexion = sqlite3.connect(DB_PATH)
    except sqlite3.Error as e:
        raise ErrorBaseDeDatos(
            f"No se pudo abrir la base de datos en {DB_PATH}: {e}"
        ) from e

    try:
        #Retorna filas como diccionarios en lugar de tuplas
        conexion.row_factory = sqlite3.Row

        _activar_claves_foraneas(conexion)

        if primera_ejecucion:
            _aplicar_esquema(conexion)
            logger.info("Base de datos creada en: %s", DB_PATH)
    except Exception:
        cerrar_conexion(conexion)
        if primera_ejecucion:
            _descartar_bd_incompleta()
        raise
    return conexion


def _activar_claves_foraneas(conexion: sqlite3.Connection) -> None:
    """
    Activa las claves foraneas y verifica que quedaron activas.

    SQLite ignora en silencio los PRAGMA que no reconoce, asi que sin esta
    verificacion un error de escritura del nombre dejaria la integridad
    referencial apagada sin ningun aviso.
    """
    try:
        conexion.execute("PRAGMA foreign_keys = ON")
        activas = conexion.execute("PRAGMA foreign_keys").fetchone()[0]
    except sqlite3.Error as e:
        raise ErrorBaseDeDatos(f"No se pudo activar las claves foraneas: {e}") from e

    if not activas:
        raise ErrorBaseDeDatos(
            "SQLite no acepto activar las claves foraneas; "
            "la integridad referencial quedaria desactivada."
        )


def _aplicar_esquema(conexion: sqlite3.Connection) -> None:
    """Lee schema.sql y crea las tablas"""
    try:
        esquema = _SCHEMA_PATH.read_text(encoding="utf-8")
    except OSError as e:
        raise ErrorBaseDeDatos(
            f"No se pudo leer el esquema en {_SCHEMA_PATH}: {e}"
        ) from e

    try:
        with conexion:
            #'with conexion' hace commit al salir bien y rollback si algo falla
            conexion.executescript(esquema)
    except sqlite3.Error as e:
        raise ErrorBaseDeDatos(
            f"No se pudo aplicar el esquema {_SCHEMA_PATH}: {e}"
        ) from e
    logger.info("Esquema aplicado correctamente.")


def _descartar_bd_incompleta() -> None:
    """
    Borra el archivo de BD creado por un primer arranque fallido.

    Sin esto el archivo vacio ya existiria y el arranque siguiente lo tomaria
    como una BD valida, fallando despues con 'no such table'.
    """
    try:
        DB_PATH.unlink(missing_ok=True)
    except OSError:
        logger.warning(
            "No se pudo borrar la base de datos incompleta en %s; "
            "borrala a mano antes de reintentar.",
            DB_PATH,
            exc_info=True,
        )


def cerrar_conexion(conexion: Optional[sqlite3.Connection]) -> None:
    """
    Cierra la conexion de forma segura.

    Se usa en rutas de limpieza, por eso registra el fallo en lugar de
    propagarlo: propagar aqui taparia el error original.
    """
    if conexion is None:
        return
    try:
        conexion.close()
    except sqlite3.Error:
        logger.exception("Error al cerrar la conexion con la base de datos")
