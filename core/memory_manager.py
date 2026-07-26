#Este documento tiene la respondsabilidad de manejar los mensajes, perfiles, sesiones,
#errores y demas temas de interes para la base de datos. NINGUN OTRO MODULO TOCA LA BD
import sqlite3
import logging as log
from database.db_connection import conectar, cerrar_conexion
from database.db_helpers import (
    escribir,
    incrementar_o_insertar,
    insertar,
    leer_todos,
    leer_uno,
    obtener_o_insertar,
)
from typing import Optional

logger = log.getLogger(__name__)


class MemoryManager:
    """
        Gestiona toda la persistencia del sistema
        Se instancia una vez en Orquestador y se pasa a los modulos que lo necesitan
    """
    def __init__(self):
        self.conn: sqlite3.Connection = conectar()

    def cerrar(self) -> None:
        """Cierra la conexion de la BD de forma segura, debe llamarse al apagar el sistema"""
        cerrar_conexion(self.conn)

    #---- ESTUDIANTE------

    def crearEstudiante(self, nombre: str, estilo: str = "paso_a_paso") -> int:
        """
            Crea el perfil del estudiante en la BD y retorna su id
        """
        return insertar(
            self.conn,
            """
                INSERT INTO estudiantes (nombre , estilo_aprendizaje)
                VALUES (?,?)
            """,
            (nombre, estilo)
        )

    def obtenerEstudiante(self, id_estudiante: int) -> Optional[sqlite3.Row]:
        """
            Retorna el registro del estudiante objetivo o None si no existe
        """
        return leer_uno(
            self.conn,
            "SELECT * FROM estudiantes WHERE id_estudiante = ?",
            (id_estudiante,)
        )

    def obtener_o_crear_estudiante(self, nombre: str) -> int:
        """
            Busca un estudiante por nombre, si no existe, lo crea
        """
        return obtener_o_insertar(
            self.conn,
            "SELECT id_estudiante FROM estudiantes WHERE nombre = ?",
            (nombre,),
            "id_estudiante",
            """
                INSERT INTO estudiantes (nombre)
                VALUES (?)
            """,
            (nombre,)
        )

    #--- TEMAS ----
    def obtener_o_crear_tema(self, id_estudiante: int, nombre: str, categoria: str = "") -> int:
        """
            Busca un tema por nombre para el estudiante seleccionado
            Si no existe, lo creamos con nivel_dominio 0
            Los temas se crean cuando se mencionan por primera vez.
        """
        return obtener_o_insertar(
            self.conn,
            """
                SELECT id_tema FROM temas
                WHERE id_estudiante = ? AND nombre = ?
            """,
            (id_estudiante, nombre),
            "id_tema",
            """
                INSERT INTO temas (id_estudiante,nombre,categoria)
                VALUES (? , ? , ?)
            """,
            (id_estudiante, nombre, categoria)
        )

    def obtener_tema(self, id_tema: int) -> Optional[sqlite3.Row]:
        """RETORNA todos los datos de un tema de la tabla temas"""
        return leer_uno(
            self.conn,
            """
                SELECT * FROM temas
                WHERE id_tema = ?
            """,
            (id_tema,)
        )

    def actualizarDominio(self, id_tema: int, nuevo_dominio: int) -> None:
        """
            Actualiza El dominio sobre un tema tratado, el valor está entre 0 y 10
            y registra cuantas veces has repasado un tema, ademas de la ultima vez
            se llama en cada checkpoint de sesión
        """
        escribir(
            self.conn,
            """
                UPDATE temas
                SET nivel_dominio = ? , veces_revisado = veces_revisado + 1, ultima_revision = CURRENT_TIMESTAMP
                WHERE id_tema = ?
            """,
            (nuevo_dominio, id_tema)
        )

    #----SESIONES -----
    def crearSesion(self, id_estudiante: int, id_tema: int, modo: str = "tutor") -> int:
        """
            Abre una sesion nueva, tambien 'terminado_en' queda en NULL,
            lo que nos va a permitir detectar sesiones huerfanas cuando el sistema se caiga
            Retorna el id de la nueva sesion creada
        """
        return insertar(
            self.conn,
            """
                INSERT INTO sesiones (id_estudiante, id_tema, modo)
                VALUES (? , ? , ?)
            """,
            (id_estudiante, id_tema, modo)
        )

    def crearCheckpoint(self, id_sesion: int) -> None:
        """
            Marca un punto de guardado en la sesion activa y suma 1 al contador de checkpoints
            se llama cada 'settings.GUADRAR_CADA' desde el orquestador
        """
        escribir(
            self.conn,
            """
                UPDATE sesiones
                SET ultimo_guardado = CURRENT_TIMESTAMP, veces_guardado = veces_guardado + 1
                WHERE id_sesion = ?
            """,
            (id_sesion,)
        )
        logger.info(f"Checkpoint guardado - sesion {id_sesion}")

    def cerrarSesion(self, id_sesion: int, resumen: str) -> None:
        """
            Cierra la sesion correctamente: guarda el resumen y registra la hora de cierre
            terminado_en deja de ser null y se convierte en CURRENT_TIMESTAMP, por lo que ya no es huerfana
        """
        escribir(
            self.conn,
            """
                UPDATE sesiones
                SET terminado_en = CURRENT_TIMESTAMP, resumen = ?
                WHERE id_sesion = ?
            """,
            (resumen, id_sesion)
        )

    def recuperar_sesiones_huerfanas(self, id_estudiante: int) -> list:
        """
            Recupera las sesiones con 'terminado_en' = NULL que empezaron hace mas de 5 mins
        """
        return leer_todos(
            self.conn,
            """
                SELECT * FROM sesiones
                WHERE id_estudiante = ? AND terminado_en IS NULL AND empezado_en < datetime('now' , '-5 minutes')
                ORDER BY empezado_en DESC
            """,  # datetime es una funcion de SQLite, datetime('now' , '-5 minutes') => Hace 5 minutos exactos xd
            (id_estudiante,)
        )

    def obtener_resumenes_recientes(self, id_estudiante: int, limite: int = 5) -> list:
        """
            Retorna resumenes de las ultimas sesiones cerradas,
            lo va a usar el contextBuilder para darle un contexto al LLM
            sin gastar tokens ni todos los mensajes con ruido
        """
        return leer_todos(
            self.conn,
            """
                SELECT resumen, modo, empezado_en FROM sesiones
                WHERE id_estudiante = ?
                AND terminado_en IS NOT NULL
                AND resumen IS NOT NULL
                ORDER BY empezado_en DESC
                LIMIT ?
            """,
            (id_estudiante, limite)
        )

    #---- MENSAJES -----
    def guardarMensaje(self, id_sesion: int, rol: str, contenido: str) -> None:
        """
            Guarda un mensaje en la BD en el momento en el que ocurre. rol es user o assistant
            Se llama despues de cada intercambio
        """
        escribir(
            self.conn,
            """
                INSERT INTO mensajes (id_sesion, rol, contenido)
                VALUES (? , ? , ?)
            """,
            (id_sesion, rol, contenido)
        )

    def obtener_mensajes_recientes(self, id_sesion: int, limite: int = 20) -> list:
        """
            Retorna los ultimos mensajes de una sesion activa
        """
        return leer_todos(
            self.conn,
            """
                SELECT rol, contenido FROM (
                    SELECT rol, contenido, creado_en FROM mensajes
                    WHERE id_sesion = ?
                    ORDER BY creado_en DESC
                    LIMIT ?
                )
                ORDER BY creado_en ASC
            """,
            (id_sesion, limite)
        )

    # ---- ERRORES -----

    def registrarError(self, id_estudiante: int, id_tema: int, descripcion: str) -> None:
        """
            Registra los errores cometidos por el estudiante,
            si ya existe un error identico para el tema, aumenta la frecuencia + 1
        """
        incrementar_o_insertar(
            self.conn,
            """
                SELECT id_error FROM errores
                WHERE id_estudiante = ?
                AND id_tema = ?
                AND descripcion = ?
            """,
            (id_estudiante, id_tema, descripcion),
            "id_error",
            """
                UPDATE errores
                SET frecuencia = frecuencia + 1, ultima_vista = CURRENT_TIMESTAMP
                WHERE id_error = ?
            """,
            """
                INSERT INTO errores (id_estudiante, id_tema , descripcion)
                VALUES (? , ? , ?)
            """,
            (id_estudiante, id_tema, descripcion)
        )

    def obtener_errores_frecuentes(self, id_estudiante: int, id_tema: int, limite: int = 5) -> list:
        """
            Retorna los errores mas frecuentes de un estudiante sobre un tema,
            el Context Builder los usa para que el LLM pueda saber donde se confunde el estudiante
        """
        return leer_todos(
            self.conn,
            """
                SELECT descripcion, frecuencia FROM errores
                WHERE id_estudiante = ? AND id_tema = ?
                ORDER BY frecuencia DESC
                LIMIT ?
            """,
            (id_estudiante, id_tema, limite)
        )

    # --- Palabras Clave ----
    def guardar_pablabras_clave(self, id_sesion: int, id_tema: int, palabras_clave: list[str]) -> None:
        """
            Guarda las palabras clave extraidas al cerrar una sesion, Incrementa la frecuencia si ya existe
        """
        for palabra in palabras_clave:
            incrementar_o_insertar(
                self.conn,
                """
                    SELECT id_palabra_clave FROM palabras_clave_de_sesion
                    WHERE id_sesion = ? AND palabra_clave = ?
                """,
                (id_sesion, palabra),
                "id_palabra_clave",
                """
                    UPDATE palabras_clave_de_sesion
                    SET frecuencia = frecuencia + 1
                    WHERE id_palabra_clave = ?
                """,
                """
                    INSERT INTO palabras_clave_de_sesion (id_sesion, id_tema, palabra_clave)
                    VALUES(? , ? , ?)
                """,
                (id_sesion, id_tema, palabra)
            )
