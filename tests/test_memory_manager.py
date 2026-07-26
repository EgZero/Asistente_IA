import sqlite3

import pytest

from core import memory_manager
from core.memory_manager import MemoryManager

# Las funciones de CRUD estan definidas a nivel de modulo (reciben 'self' pero no
# pertenecen a la clase), por lo que se enlazan aqui para poder ejercitarlas.
FUNCIONES_CRUD = [
    "crearEstudiante",
    "obtenerEstudiante",
    "obtener_o_crear_estudiante",
    "obtener_o_crear_tema",
    "obtener_tema",
    "actualizarDominio",
    "crearSesion",
    "crearCheckpoint",
    "cerrarSesion",
    "recuperar_sesiones_huerfanas",
    "obtener_resumenes_recientes",
    "guardarMensaje",
    "obtener_mensajes_recientes",
    "registrarError",
    "obtener_errores_frecuentes",
    "guardar_pablabras_clave",
]


class GestorEnlazado:
    """Expone las funciones de modulo de memory_manager como metodos sobre una conexion."""

    def __init__(self, conn: sqlite3.Connection):
        self.conn = conn


for _nombre in FUNCIONES_CRUD:
    setattr(GestorEnlazado, _nombre, getattr(memory_manager, _nombre))


@pytest.fixture
def gestor(conexion):
    return GestorEnlazado(conexion)


@pytest.fixture
def estudiante(gestor):
    return gestor.crearEstudiante("Angel")


@pytest.fixture
def tema(conexion, estudiante):
    cursor = conexion.execute(
        "INSERT INTO temas (id_estudiante, nombre, categoria) VALUES (?, ?, ?)",
        (estudiante, "Recursividad", "programacion"),
    )
    conexion.commit()
    return cursor.lastrowid


def _crear_sesion(conn, id_estudiante, id_tema, modo="tutor"):
    cursor = conn.execute(
        "INSERT INTO sesiones (id_estudiante, id_tema, modo) VALUES (?, ?, ?)",
        (id_estudiante, id_tema, modo),
    )
    conn.commit()
    return cursor.lastrowid


# ---- CICLO DE VIDA ----

def test_memory_manager_abre_y_cierra_la_conexion():
    gestor = MemoryManager()

    assert gestor.conn.execute("SELECT COUNT(*) FROM estudiantes").fetchone()[0] == 0

    gestor.cerrar()

    with pytest.raises(sqlite3.ProgrammingError):
        gestor.conn.execute("SELECT 1")


# ---- ESTUDIANTES ----

def test_crear_estudiante_persiste_el_perfil(gestor, conexion):
    id_estudiante = gestor.crearEstudiante("Angel", "visual")

    fila = conexion.execute(
        "SELECT * FROM estudiantes WHERE id_estudiante = ?", (id_estudiante,)
    ).fetchone()
    assert fila["nombre"] == "Angel"
    assert fila["estilo_aprendizaje"] == "visual"


def test_crear_estudiante_usa_estilo_por_defecto(gestor, conexion):
    id_estudiante = gestor.crearEstudiante("Angel")

    fila = conexion.execute(
        "SELECT estilo_aprendizaje FROM estudiantes WHERE id_estudiante = ?", (id_estudiante,)
    ).fetchone()
    assert fila["estilo_aprendizaje"] == "paso_a_paso"


def test_obtener_o_crear_estudiante_crea_si_no_existe(gestor, conexion):
    id_estudiante = gestor.obtener_o_crear_estudiante("Angel")

    assert conexion.execute("SELECT COUNT(*) FROM estudiantes").fetchone()[0] == 1
    assert id_estudiante == 1


def test_obtener_o_crear_estudiante_reutiliza_el_existente(gestor, conexion, estudiante):
    id_estudiante = gestor.obtener_o_crear_estudiante("Angel")

    assert id_estudiante == estudiante
    assert conexion.execute("SELECT COUNT(*) FROM estudiantes").fetchone()[0] == 1


# ---- TEMAS ----

def test_obtener_tema_devuelve_el_registro(gestor, tema):
    fila = gestor.obtener_tema(tema)

    assert fila["nombre"] == "Recursividad"
    assert fila["nivel_dominio"] == 0
    assert fila["veces_revisado"] == 0


def test_obtener_tema_devuelve_none_si_no_existe(gestor):
    assert gestor.obtener_tema(999) is None


def test_actualizar_dominio_sube_el_nivel_y_cuenta_repasos(gestor, tema):
    gestor.actualizarDominio(tema, 7)

    fila = gestor.obtener_tema(tema)
    assert fila["nivel_dominio"] == 7
    assert fila["veces_revisado"] == 1
    assert fila["ultima_revision"] is not None


def test_actualizar_dominio_acumula_repasos(gestor, tema):
    gestor.actualizarDominio(tema, 3)
    gestor.actualizarDominio(tema, 5)

    fila = gestor.obtener_tema(tema)
    assert fila["nivel_dominio"] == 5
    assert fila["veces_revisado"] == 2


def test_actualizar_dominio_rechaza_niveles_fuera_de_rango(gestor, tema):
    with pytest.raises(sqlite3.IntegrityError):
        gestor.actualizarDominio(tema, 11)


# ---- SESIONES ----

def test_crear_checkpoint_marca_el_guardado(gestor, conexion, estudiante, tema):
    id_sesion = _crear_sesion(conexion, estudiante, tema)

    gestor.crearCheckpoint(id_sesion)

    fila = conexion.execute(
        "SELECT * FROM sesiones WHERE id_sesion = ?", (id_sesion,)
    ).fetchone()
    assert fila["veces_guardado"] == 1
    assert fila["ultimo_guardado"] is not None


def test_cerrar_sesion_guarda_resumen_y_fecha(gestor, conexion, estudiante, tema):
    id_sesion = _crear_sesion(conexion, estudiante, tema)

    gestor.cerrarSesion(id_sesion, "Repasamos recursividad")

    fila = conexion.execute(
        "SELECT * FROM sesiones WHERE id_sesion = ?", (id_sesion,)
    ).fetchone()
    assert fila["resumen"] == "Repasamos recursividad"
    assert fila["terminado_en"] is not None


def test_obtener_resumenes_recientes_solo_devuelve_sesiones_cerradas(
    gestor, conexion, estudiante, tema
):
    cerrada = _crear_sesion(conexion, estudiante, tema)
    gestor.cerrarSesion(cerrada, "Sesion cerrada")
    _crear_sesion(conexion, estudiante, tema)  # abierta, sin resumen

    resumenes = gestor.obtener_resumenes_recientes(estudiante)

    assert [fila["resumen"] for fila in resumenes] == ["Sesion cerrada"]


def test_obtener_resumenes_recientes_respeta_el_limite(gestor, conexion, estudiante, tema):
    for indice in range(4):
        id_sesion = _crear_sesion(conexion, estudiante, tema)
        gestor.cerrarSesion(id_sesion, f"Resumen {indice}")

    assert len(gestor.obtener_resumenes_recientes(estudiante, limite=2)) == 2


def test_obtener_resumenes_recientes_ignora_otros_estudiantes(
    gestor, conexion, estudiante, tema
):
    otro = gestor.crearEstudiante("Otro")
    id_sesion = _crear_sesion(conexion, otro, tema)
    gestor.cerrarSesion(id_sesion, "Resumen ajeno")

    assert gestor.obtener_resumenes_recientes(estudiante) == []


# ---- MENSAJES ----

def test_guardar_mensaje_persiste_rol_y_contenido(gestor, conexion, estudiante, tema):
    id_sesion = _crear_sesion(conexion, estudiante, tema)

    gestor.guardarMensaje(id_sesion, "user", "¿Que es recursividad?")

    fila = conexion.execute("SELECT * FROM mensajes").fetchone()
    assert fila["id_sesion"] == id_sesion
    assert fila["rol"] == "user"
    assert fila["contenido"] == "¿Que es recursividad?"
    assert fila["creado_en"] is not None


def test_guardar_mensaje_exige_contenido(gestor, conexion, estudiante, tema):
    id_sesion = _crear_sesion(conexion, estudiante, tema)

    with pytest.raises(sqlite3.IntegrityError):
        gestor.guardarMensaje(id_sesion, "user", None)


# ---- ERRORES ----

def test_obtener_errores_frecuentes_ordena_por_frecuencia(gestor, conexion, estudiante, tema):
    conexion.executemany(
        "INSERT INTO errores (id_estudiante, id_tema, descripcion, frecuencia) VALUES (?, ?, ?, ?)",
        [
            (estudiante, tema, "Confunde caso base", 5),
            (estudiante, tema, "Olvida el retorno", 9),
        ],
    )
    conexion.commit()

    errores = gestor.obtener_errores_frecuentes(estudiante, tema)

    assert [fila["descripcion"] for fila in errores] == [
        "Olvida el retorno",
        "Confunde caso base",
    ]


def test_obtener_errores_frecuentes_respeta_el_limite(gestor, conexion, estudiante, tema):
    conexion.executemany(
        "INSERT INTO errores (id_estudiante, id_tema, descripcion) VALUES (?, ?, ?)",
        [(estudiante, tema, f"Error {i}") for i in range(4)],
    )
    conexion.commit()

    assert len(gestor.obtener_errores_frecuentes(estudiante, tema, limite=2)) == 2


def test_obtener_errores_frecuentes_sin_registros(gestor, estudiante, tema):
    assert gestor.obtener_errores_frecuentes(estudiante, tema) == []


# ---- PALABRAS CLAVE ----

def test_guardar_palabras_clave_inserta_las_nuevas(gestor, conexion, estudiante, tema):
    id_sesion = _crear_sesion(conexion, estudiante, tema)

    gestor.guardar_pablabras_clave(id_sesion, tema, ["recursion", "caso base"])

    filas = conexion.execute(
        "SELECT palabra_clave, frecuencia FROM palabras_clave_de_sesion ORDER BY palabra_clave"
    ).fetchall()
    assert [tuple(fila) for fila in filas] == [("caso base", 1), ("recursion", 1)]


def test_guardar_palabras_clave_con_lista_vacia_no_escribe(gestor, conexion, estudiante, tema):
    id_sesion = _crear_sesion(conexion, estudiante, tema)

    gestor.guardar_pablabras_clave(id_sesion, tema, [])

    assert conexion.execute(
        "SELECT COUNT(*) FROM palabras_clave_de_sesion"
    ).fetchone()[0] == 0


# ---- COMPORTAMIENTO PENDIENTE (bugs conocidos) ----

@pytest.mark.xfail(
    reason="BUG: las funciones de CRUD estan definidas a nivel de modulo y no como "
    "metodos de MemoryManager (falta indentacion dentro de la clase)",
)
@pytest.mark.parametrize("nombre", FUNCIONES_CRUD)
def test_memory_manager_expone_las_funciones_de_crud(nombre):
    assert callable(getattr(MemoryManager, nombre, None))


@pytest.mark.xfail(reason="BUG: obtenerEstudiante llama a cursor.fetchoe() en vez de fetchone()")
def test_obtener_estudiante_devuelve_el_registro(gestor, estudiante):
    assert gestor.obtenerEstudiante(estudiante)["nombre"] == "Angel"


@pytest.mark.xfail(
    reason="BUG: obtener_o_crear_tema ejecuta el SELECT sin parametros y devuelve "
    "fila['id_estudiante'] en lugar del id del tema",
)
def test_obtener_o_crear_tema_crea_y_reutiliza(gestor, estudiante):
    creado = gestor.obtener_o_crear_tema(estudiante, "Recursividad")

    assert gestor.obtener_o_crear_tema(estudiante, "Recursividad") == creado


@pytest.mark.xfail(reason="BUG: crearSesion llama a cursor.self.commit()")
def test_crear_sesion_devuelve_el_id(gestor, estudiante, tema):
    assert gestor.crearSesion(estudiante, tema) == 1


@pytest.mark.xfail(
    reason="BUG: recuperar_sesiones_huerfanas compara 'terminado_en = NULL' en vez de "
    "'terminado_en IS NULL', por lo que nunca devuelve resultados",
)
def test_recuperar_sesiones_huerfanas(gestor, conexion, estudiante, tema):
    conexion.execute(
        "INSERT INTO sesiones (id_estudiante, id_tema, empezado_en) "
        "VALUES (?, ?, datetime('now', '-1 hour'))",
        (estudiante, tema),
    )
    conexion.commit()

    assert len(gestor.recuperar_sesiones_huerfanas(estudiante)) == 1


@pytest.mark.xfail(
    reason="BUG: obtener_mensajes_recientes ordena la consulta externa por creado_en, "
    "columna que la subconsulta no proyecta",
)
def test_obtener_mensajes_recientes_en_orden_cronologico(gestor, conexion, estudiante, tema):
    id_sesion = _crear_sesion(conexion, estudiante, tema)
    gestor.guardarMensaje(id_sesion, "user", "primero")
    gestor.guardarMensaje(id_sesion, "assistant", "segundo")

    mensajes = gestor.obtener_mensajes_recientes(id_sesion)

    assert [fila["contenido"] for fila in mensajes] == ["primero", "segundo"]


@pytest.mark.xfail(
    reason="BUG: registrarError ejecuta el SELECT sin parametros y usa la columna "
    "inexistente 'id_descripcion'",
)
def test_registrar_error_inserta_y_acumula_frecuencia(gestor, conexion, estudiante, tema):
    gestor.registrarError(estudiante, tema, "Confunde caso base")
    gestor.registrarError(estudiante, tema, "Confunde caso base")

    fila = conexion.execute("SELECT descripcion, frecuencia FROM errores").fetchone()
    assert tuple(fila) == ("Confunde caso base", 2)


@pytest.mark.xfail(
    reason="BUG: guardar_pablabras_clave actualiza por 'id_palabra', columna que en el "
    "esquema se llama 'id_palabra_clave'",
)
def test_guardar_palabras_clave_acumula_frecuencia(gestor, conexion, estudiante, tema):
    id_sesion = _crear_sesion(conexion, estudiante, tema)

    gestor.guardar_pablabras_clave(id_sesion, tema, ["recursion"])
    gestor.guardar_pablabras_clave(id_sesion, tema, ["recursion"])

    fila = conexion.execute(
        "SELECT frecuencia FROM palabras_clave_de_sesion"
    ).fetchone()
    assert fila["frecuencia"] == 2
