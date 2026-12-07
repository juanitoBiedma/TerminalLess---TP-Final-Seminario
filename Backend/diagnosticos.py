import asyncio
from datetime import date, datetime, time, timedelta

from fastapi import APIRouter, Depends, HTTPException, Query, WebSocket, status
from fastapi.concurrency import run_in_threadpool
from sqlalchemy import select
from sqlalchemy.orm import Session, joinedload

import acceso
import celery_app
import notificaciones
import personalizacion
import tareas
from auth import buscar_sesion_abierta, sesion_de_operador
from config import ZONA_HORARIA
from database import SessionLocal, get_db
from models import Diagnostico, Dispositivo, Operador, Sesion
from schemas import DiagnosticoDetalle, DiagnosticoRequest, DiagnosticoResumen

router = APIRouter(tags=["Diagnósticos"])


@router.post("/diagnosticos", response_model=DiagnosticoDetalle, status_code=status.HTTP_202_ACCEPTED)
def solicitar(datos: DiagnosticoRequest, sesion: Sesion = Depends(sesion_de_operador),
              db: Session = Depends(get_db)):
    """Registra el pedido de diagnóstico y lo encola en Celery. El resultado llega después por
    el WebSocket /ws (y queda guardado: se puede consultar con GET /diagnosticos/{id})."""
    dispositivo = db.get(Dispositivo, datos.dispositivo_id)
    if dispositivo is None or not dispositivo.activo:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "El dispositivo no está registrado en TerminalLess.")
    motivo = acceso.motivo_de_rechazo(db, sesion.operador_id, dispositivo)
    if motivo:
        raise HTTPException(*motivo)

    # Los del catálogo con lo que haya cambiado el administrador (activos, orden y propios)
    comandos = personalizacion.comandos_efectivos(db, dispositivo.fabricante, dispositivo.tipo, datos.modulo)
    if comandos is None:
        raise HTTPException(status.HTTP_409_CONFLICT,
                            f"El módulo '{datos.modulo}' no es compatible con '{dispositivo.nombre}'.")
    motivo = celery_app.motivo_sin_worker()
    if motivo:
        raise HTTPException(status.HTTP_503_SERVICE_UNAVAILABLE, motivo)

    diagnostico = Diagnostico(
        sesion_id=sesion.id, operador_id=sesion.operador_id, dispositivo_id=dispositivo.id,
        fabricante=dispositivo.fabricante, tipo=dispositivo.tipo, modulo=datos.modulo,
        comandos=comandos, estado="pendiente",
    )
    db.add(diagnostico)
    db.commit()

    tareas.ejecutar_diagnostico.delay(diagnostico.id)
    db.refresh(diagnostico)  # en modo desarrollo la tarea ya terminó acá
    return diagnostico


def _comienzo_del_dia(dia):
    return datetime.combine(dia, time.min, tzinfo=ZONA_HORARIA)


def filtrar_por_fechas(consulta, columna, desde, hasta):
    """Desde y hasta son días completos e inclusivos, en la hora de Argentina."""
    if desde and hasta and desde > hasta:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY,
                            "La fecha 'desde' no puede ser posterior a la fecha 'hasta'.")
    if desde:
        consulta = consulta.where(columna >= _comienzo_del_dia(desde))
    if hasta:
        consulta = consulta.where(columna < _comienzo_del_dia(hasta + timedelta(days=1)))
    return consulta


@router.get("/diagnosticos", response_model=list[DiagnosticoResumen], dependencies=[Depends(sesion_de_operador)])
def historial(
    desde: date | None = None,
    hasta: date | None = None,
    fabricante: str | None = None,
    tipo: str | None = None,
    operador: str | None = Query(None, description="usuario del operador"),
    limite: int = Query(200, ge=1, le=1000),
    db: Session = Depends(get_db),
):
    """Historial compartido: cualquier operador ve los diagnósticos de todos (CP-10), del más
    nuevo al más viejo, filtrado por fecha, fabricante, tipo de dispositivo y operador (CP-11).
    Desde y hasta son días completos e inclusivos, en la hora de Argentina."""
    consulta = (select(Diagnostico).join(Diagnostico.operador)
                .options(joinedload(Diagnostico.operador), joinedload(Diagnostico.dispositivo))
                .order_by(Diagnostico.fecha.desc(), Diagnostico.id.desc()).limit(limite))
    consulta = filtrar_por_fechas(consulta, Diagnostico.fecha, desde, hasta)
    if fabricante:
        consulta = consulta.where(Diagnostico.fabricante == fabricante)
    if tipo:
        consulta = consulta.where(Diagnostico.tipo == tipo)
    if operador:
        consulta = consulta.where(Operador.usuario == operador)
    return db.scalars(consulta).all()


@router.get("/diagnosticos/{diagnostico_id}", response_model=DiagnosticoDetalle,
            dependencies=[Depends(sesion_de_operador)])
def obtener(diagnostico_id: int, db: Session = Depends(get_db)):
    diagnostico = db.get(Diagnostico, diagnostico_id)
    if diagnostico is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "No existe ese diagnóstico.")
    return diagnostico


def _sesion_del_token(token):
    """(id de la sesión, id del operador), o None si la sesión no es válida."""
    with SessionLocal() as db:
        sesion = buscar_sesion_abierta(db, token)
        if sesion is None or sesion.operador.debe_cambiar_clave:  # sin contraseña definida, nada
            return None
        return sesion.id, sesion.operador_id


@router.websocket("/ws")
async def canal_de_resultados(websocket: WebSocket):
    """Canal por el que el backend avisa a la aplicación los resultados de sus diagnósticos
    y los cambios en sus equipos habilitados, sin que la aplicación tenga que preguntar. Requiere el mismo token que el resto de la API."""
    encabezado = websocket.headers.get("authorization", "")
    token = encabezado.removeprefix("Bearer ").strip() or None
    datos_sesion = await run_in_threadpool(_sesion_del_token, token)
    if datos_sesion is None:
        await websocket.close(code=status.WS_1008_POLICY_VIOLATION, reason="Sesión inválida o cerrada")
        return
    await websocket.accept()

    async def reenviar():
        async for mensaje in notificaciones.escuchar(*datos_sesion):
            await websocket.send_json(mensaje)

    async def esperar_cierre():
        while True:  # la aplicación no manda nada: solo se espera a que cierre la conexión
            if (await websocket.receive())["type"] == "websocket.disconnect":
                return

    # Lo que termine primero (cierre de la aplicación o falla al enviar) corta las dos tareas,
    # así no quedan suscripciones colgadas por cada conexión que se cierra
    tareas_ws = {asyncio.create_task(reenviar()), asyncio.create_task(esperar_cierre())}
    _, pendientes = await asyncio.wait(tareas_ws, return_when=asyncio.FIRST_COMPLETED)
    for tarea in pendientes:
        tarea.cancel()
    await asyncio.gather(*pendientes, return_exceptions=True)
