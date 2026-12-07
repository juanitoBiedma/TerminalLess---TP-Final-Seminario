"""Tareas de Celery: la ejecución de los módulos de diagnóstico sobre los equipos."""
import logging
import time
from datetime import datetime, timezone

from netmiko.exceptions import ReadTimeout

import conexion_ssh
import notificaciones
import plataformas
from celery_app import celery
from database import SessionLocal
from models import Diagnostico
from schemas import DiagnosticoDetalle

TIEMPO_POR_COMANDO = 60  # segundos; salidas largas como show logging pueden tardar

log = logging.getLogger(__name__)


def _comando(item):
    """(texto, opcional) de un comando guardado. Los diagnósticos anteriores al 2026-10-04
    guardaban solo el texto."""
    if isinstance(item, str):
        return item, False
    return item["comando"], item.get("opcional", False)


def avisar(diagnostico):
    notificaciones.publicar(diagnostico.sesion_id, {
        "tipo": "diagnostico",
        "diagnostico": DiagnosticoDetalle.model_validate(diagnostico).model_dump(mode="json"),
    })


@celery.task(name="terminalless.ejecutar_diagnostico")
def ejecutar_diagnostico(diagnostico_id):
    with SessionLocal() as db:
        diagnostico = db.get(Diagnostico, diagnostico_id)
        if diagnostico is None or diagnostico.estado != "pendiente":
            return  # ya ejecutado (p. ej. reintento después de una caída del worker)

        diagnostico.estado = "en_curso"
        diagnostico.inicio = datetime.now(timezone.utc)
        db.commit()
        avisar(diagnostico)

        plataforma = plataformas.plataforma(diagnostico.fabricante, diagnostico.tipo)
        resultados, comando_actual = [], None
        inicio = time.perf_counter()
        try:
            with conexion_ssh.abrir(diagnostico.dispositivo, plataforma) as conexion:
                for item in diagnostico.comandos:
                    comando_actual, opcional = _comando(item)
                    # Salida tal como la devuelve el equipo (sin interpretar): CP-08 pide
                    # conservar el formato original
                    salida = conexion_ssh.ejecutar(conexion, comando_actual, TIEMPO_POR_COMANDO)
                    error = plataformas.salida_con_error(plataforma, salida)
                    resultados.append({
                        "comando": comando_actual,
                        "salida": salida,
                        "ok": not error,
                        "opcional": opcional,
                        # Un complementario que el equipo no reconoce no es un error: queda
                        # registrado, pero no se muestra ni cuenta para el estado
                        "disponible": not (error and opcional),
                    })
            mostrados = [r for r in resultados if r["disponible"]]
            fallidos = sum(not r["ok"] for r in mostrados)
            diagnostico.estado = "con_errores" if fallidos else "exitoso"
            diagnostico.mensaje = (f"{fallidos} de {len(mostrados)} comandos devolvieron error en el equipo"
                                   if fallidos else None)
        except conexion_ssh.ErrorConexion as error:
            diagnostico.estado, diagnostico.mensaje = "fallido", str(error)
        except ReadTimeout:
            diagnostico.estado = "fallido"
            diagnostico.mensaje = (f"El equipo dejó de responder durante '{comando_actual}' "
                                   f"(más de {TIEMPO_POR_COMANDO} s).")
        except Exception as error:  # se registra igual, para que nunca quede "en curso" para siempre
            log.exception("Error inesperado en el diagnóstico %s", diagnostico_id)
            diagnostico.estado, diagnostico.mensaje = "fallido", f"Error inesperado: {error}"[:500]

        diagnostico.resultados = resultados
        diagnostico.fin = datetime.now(timezone.utc)
        diagnostico.duracion_ms = int((time.perf_counter() - inicio) * 1000)
        db.commit()
        avisar(diagnostico)
