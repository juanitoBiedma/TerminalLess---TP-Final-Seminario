"""Reglas de acceso de un operador a un dispositivo, comunes a conectar y a ejecutar módulos."""
from fastapi import status

from models import Permiso


def motivo_de_rechazo(db, operador_id, dispositivo):
    """(código HTTP, mensaje) si el operador no puede usar el dispositivo, o None si puede.

    Se verifica primero el permiso: a un operador no autorizado no se le dice nada del estado
    de las credenciales del equipo (CP-06).
    """
    if db.get(Permiso, (operador_id, dispositivo.id)) is None:
        return (status.HTTP_403_FORBIDDEN,
                f"No tenés permiso para conectarte a '{dispositivo.nombre}'. Consultá al administrador.")
    if not dispositivo.credenciales_vigentes:
        return (status.HTTP_409_CONFLICT,
                f"'{dispositivo.nombre}' no tiene credenciales SSH vigentes en TerminalLess. "
                "Avisá al administrador.")
    return None
