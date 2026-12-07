r"""Aplicación Celery: cola de tareas para ejecutar los diagnósticos sin bloquear al backend.

Con REDIS_URL definido, las tareas viajan por Redis y las ejecuta un worker aparte, que se
levanta desde la carpeta Backend/ con:

    celery -A celery_app worker --loglevel=info

(en Windows: ..\venv\Scripts\python.exe -m celery -A celery_app worker --loglevel=info
--pool=threads --concurrency=4). Si no hay worker, POST /diagnosticos lo rechaza con 503.

Sin REDIS_URL (modo desarrollo) las tareas se ejecutan dentro del propio proceso del backend,
en el momento en que se piden.
"""
from celery import Celery

from config import REDIS_URL, ZONA_HORARIA

celery = Celery("terminalless", broker=REDIS_URL or "memory://", include=["tareas"])
celery.conf.update(
    task_always_eager=REDIS_URL is None,
    task_ignore_result=True,      # el resultado se guarda en PostgreSQL, no en Celery
    task_acks_late=True,          # si el worker se cae a mitad de una tarea, se reintenta
    worker_prefetch_multiplier=1,  # cada worker toma de a un diagnóstico
    broker_connection_retry_on_startup=True,
    timezone=ZONA_HORARIA.key,
)


def motivo_sin_worker(espera=1.0):
    """Devuelve por qué no se puede encolar un diagnóstico, o None si hay quien lo ejecute.

    Sin esta comprobación, si el worker no está corriendo el diagnóstico queda "pendiente" en
    la cola y la aplicación espera un resultado que nunca llega."""
    if celery.conf.task_always_eager:  # modo desarrollo: lo ejecuta el propio backend
        return None
    try:
        respuestas = celery.control.ping(timeout=espera, limit=1)
    except Exception:  # Redis caído o inalcanzable
        return ("No se pudo contactar a la cola de diagnósticos (Redis). "
                "Avisá al administrador.")
    if not respuestas:
        return ("No hay ningún worker de Celery corriendo para ejecutar diagnósticos. "
                "Avisá al administrador.")
    return None
