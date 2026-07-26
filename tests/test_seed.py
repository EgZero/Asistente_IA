import sqlite3

import pytest

from database import seed


# ---- DATOS ----

def test_comandos_mapa_tiene_forma_valida():
    assert seed.COMANDOS_MAPA
    for palabra, tipo, windows, linux in seed.COMANDOS_MAPA:
        assert palabra and palabra == palabra.lower()
        assert tipo in {"open_app", "system"}
        assert windows and linux


def test_comandos_mapa_sin_palabras_clave_repetidas():
    palabras = [fila[0] for fila in seed.COMANDOS_MAPA]

    assert len(palabras) == len(set(palabras))


def test_triggers_modos_tiene_forma_valida():
    assert seed.TRIGGERS_MODOS
    for palabra, modo, peso in seed.TRIGGERS_MODOS:
        assert palabra
        assert modo.lower() in {"tutor", "conversacion"}
        assert 0.0 <= peso <= 1.0


def test_triggers_modos_sin_palabras_clave_repetidas():
    palabras = [fila[0].lower() for fila in seed.TRIGGERS_MODOS]

    assert len(palabras) == len(set(palabras))


# ---- INSERCIONES ----

def test_seed_mapa_comandos_inserta_todos_los_comandos(conexion):
    seed.seed_mapaComandos(conexion)

    filas = conexion.execute(
        "SELECT palabra_clave, tipo_comando, target_windows, target_linux FROM mapa_comandos"
    ).fetchall()
    assert {tuple(fila) for fila in filas} == set(seed.COMANDOS_MAPA)


def test_seed_mapa_comandos_es_idempotente(conexion):
    seed.seed_mapaComandos(conexion)
    seed.seed_mapaComandos(conexion)

    total = conexion.execute("SELECT COUNT(*) FROM mapa_comandos").fetchone()[0]
    assert total == len(seed.COMANDOS_MAPA)


def test_seed_trigger_modos_inserta_todos_los_triggers(conexion):
    seed.seed_triggerModos(conexion)

    filas = conexion.execute(
        "SELECT palabra_clave, modo_objetivo, peso FROM triggers_de_modo"
    ).fetchall()
    assert {tuple(fila) for fila in filas} == set(seed.TRIGGERS_MODOS)


def test_seed_trigger_modos_es_idempotente(conexion):
    seed.seed_triggerModos(conexion)
    seed.seed_triggerModos(conexion)

    total = conexion.execute("SELECT COUNT(*) FROM triggers_de_modo").fetchone()[0]
    assert total == len(seed.TRIGGERS_MODOS)


# ---- ORQUESTACION ----

@pytest.fixture
def conexion_persistente(monkeypatch, conexion):
    """seed.conectar() devuelve la conexion del test y cerrar_conexion no la cierra."""
    cerradas = []
    monkeypatch.setattr(seed, "conectar", lambda: conexion)
    monkeypatch.setattr(seed, "cerrar_conexion", lambda conn: cerradas.append(conn))
    return conexion, cerradas


def test_ejecutar_seeds_persiste_los_datos_y_cierra_la_conexion(conexion_persistente, capsys):
    conn, cerradas = conexion_persistente

    seed.ejecutar_seeds()

    assert conn.execute("SELECT COUNT(*) FROM mapa_comandos").fetchone()[0] == len(
        seed.COMANDOS_MAPA
    )
    assert conn.execute("SELECT COUNT(*) FROM triggers_de_modo").fetchone()[0] == len(
        seed.TRIGGERS_MODOS
    )
    assert cerradas == [conn]
    assert "correctamente" in capsys.readouterr().out


def test_ejecutar_seeds_hace_rollback_si_falla(conexion_persistente, monkeypatch, capsys):
    conn, cerradas = conexion_persistente

    def falla(_conn):
        raise sqlite3.OperationalError("tabla inexistente")

    monkeypatch.setattr(seed, "seed_triggerModos", falla)

    seed.ejecutar_seeds()

    assert conn.execute("SELECT COUNT(*) FROM mapa_comandos").fetchone()[0] == 0
    assert cerradas == [conn]
    assert "Error en seed" in capsys.readouterr().out


def test_ejecutar_seeds_no_propaga_errores_de_conexion(monkeypatch, capsys):
    monkeypatch.setattr(seed, "conectar", lambda: (_ for _ in ()).throw(sqlite3.Error("sin bd")))

    seed.ejecutar_seeds()

    assert "Error en seed" in capsys.readouterr().out
