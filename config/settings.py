import sys
import io
from pathlib import Path
from dotenv import load_dotenv
import os

if hasattr(sys.stdout, 'buffer'):
    sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding='utf-8')
    sys.stderr = io.TextIOWrapper(sys.stderr.buffer, encoding='utf-8')

load_dotenv()

# Direccion a la raiz del proyecto
BASE_DIR = Path(__file__).parent.parent 

#Rutas - Siempre uso pathlib
def _ruta_dentro_del_proyecto(valor: str) -> Path:
    """Resuelve una ruta relativa a BASE_DIR y rechaza rutas que se escapen del proyecto"""
    ruta = (BASE_DIR / valor).resolve()
    if not ruta.is_relative_to(BASE_DIR.resolve()):
        raise ValueError(f"Ruta fuera del proyecto no permitida: {valor}")
    return ruta

DB_PATH = _ruta_dentro_del_proyecto(os.getenv("DB_PATH", "data/Asistente.db"))
LOG_PATH = BASE_DIR / "data" / "Asistente.log"

#LLM

LLM_API_KEY = os.getenv("LLM_API_KEY" , "")
LLM_MODEL = os.getenv("LLM_MODEL" , "calude-haiku-4-5")

#Comprotamiento de sesion
GUADRAR_CADA = 3 #Guardar cada 3 intercambios (Checkpoints)