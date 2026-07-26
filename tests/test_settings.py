import importlib
import io
import sys
from pathlib import Path

import pytest

from config import settings
from tests.conftest import restaurar_salida_estandar


@pytest.fixture
def recargar_settings():
    """Recarga config.settings y restaura el modulo original al terminar."""
    original = {k: v for k, v in vars(settings).items() if not k.startswith("__")}
    stdout, stderr = sys.stdout, sys.stderr
    yield lambda: importlib.reload(settings)
    # La recarga final se hace sobre salidas de usar y tirar para no envolver la
    # captura de pytest, y despues se restauran los valores originales del modulo.
    sys.stdout, sys.stderr = io.StringIO(), io.StringIO()
    importlib.reload(settings)
    restaurar_salida_estandar(stdout, stderr)
    for clave, valor in original.items():
        setattr(settings, clave, valor)


def test_base_dir_es_la_raiz_del_proyecto():
    assert settings.BASE_DIR == Path(settings.__file__).parent.parent
    assert (settings.BASE_DIR / "database" / "Schema.sql").is_file()


def test_rutas_son_absolutas_y_dentro_del_proyecto():
    for ruta in (settings.DB_PATH, settings.LOG_PATH):
        assert isinstance(ruta, Path)
        assert ruta.is_absolute()
        assert settings.BASE_DIR in ruta.parents


def test_log_path_fijo():
    assert settings.LOG_PATH == settings.BASE_DIR / "data" / "Asistente.log"


def test_guardar_cada_es_positivo():
    assert isinstance(settings.GUADRAR_CADA, int)
    assert settings.GUADRAR_CADA > 0


def test_valores_por_defecto_sin_variables_de_entorno(monkeypatch, recargar_settings):
    for var in ("DB_PATH", "LLM_API_KEY", "LLM_MODEL"):
        monkeypatch.delenv(var, raising=False)
    monkeypatch.setattr(sys, "stdout", io.StringIO())
    monkeypatch.setattr(sys, "stderr", io.StringIO())
    monkeypatch.setattr("dotenv.load_dotenv", lambda *a, **k: False)

    recargado = recargar_settings()

    assert recargado.DB_PATH == recargado.BASE_DIR / "data/Asistente.db"
    assert recargado.LLM_API_KEY == ""
    assert recargado.LLM_MODEL


def test_variables_de_entorno_sobreescriben_los_valores(monkeypatch, recargar_settings):
    monkeypatch.setenv("DB_PATH", "otra/ruta.db")
    monkeypatch.setenv("LLM_API_KEY", "clave-de-prueba")
    monkeypatch.setenv("LLM_MODEL", "modelo-de-prueba")
    monkeypatch.setattr(sys, "stdout", io.StringIO())
    monkeypatch.setattr(sys, "stderr", io.StringIO())
    monkeypatch.setattr("dotenv.load_dotenv", lambda *a, **k: False)

    recargado = recargar_settings()

    assert recargado.DB_PATH == recargado.BASE_DIR / "otra/ruta.db"
    assert recargado.LLM_API_KEY == "clave-de-prueba"
    assert recargado.LLM_MODEL == "modelo-de-prueba"


def test_salida_estandar_se_fuerza_a_utf8(monkeypatch, recargar_settings):
    monkeypatch.setattr(sys, "stdout", io.TextIOWrapper(io.BytesIO(), encoding="latin-1"))
    monkeypatch.setattr(sys, "stderr", io.TextIOWrapper(io.BytesIO(), encoding="latin-1"))
    monkeypatch.setattr("dotenv.load_dotenv", lambda *a, **k: False)

    recargar_settings()

    assert sys.stdout.encoding == "utf-8"
    assert sys.stderr.encoding == "utf-8"


def test_sin_buffer_no_se_envuelve_la_salida(monkeypatch, recargar_settings):
    falso_stdout = io.StringIO()
    monkeypatch.setattr(sys, "stdout", falso_stdout)
    monkeypatch.setattr(sys, "stderr", io.StringIO())
    monkeypatch.setattr("dotenv.load_dotenv", lambda *a, **k: False)

    recargar_settings()

    assert sys.stdout is falso_stdout
