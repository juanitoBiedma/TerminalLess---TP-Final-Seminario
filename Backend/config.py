"""Configuración del backend, leída de Backend/.env (no se versiona; ver .env.example)."""
import os
from pathlib import Path
from zoneinfo import ZoneInfo

from dotenv import load_dotenv

load_dotenv(Path(__file__).parent / ".env")


def _obligatoria(nombre):
    valor = os.getenv(nombre)
    if not valor:
        raise RuntimeError(f"Falta {nombre} en Backend/.env (copiá .env.example y completalo)")
    return valor


DATABASE_URL = _obligatoria("DATABASE_URL")
CLAVE_CIFRADO = _obligatoria("CLAVE_CIFRADO")

# Redis para Celery y para avisar resultados. Si no está definido, las tareas se ejecutan
# dentro del mismo proceso del backend (modo desarrollo, sin concurrencia real entre tareas).
REDIS_URL = os.getenv("REDIS_URL") or None

# Zona horaria de los operadores: define qué es "un día" en los filtros del historial
ZONA_HORARIA = ZoneInfo("America/Argentina/Buenos_Aires")
