"""Equipos que cada operador puede usar (2026-11-11, pedido de Juan; reemplaza a los equipos
que guardaba el operador). Aparecen solos en cuanto el administrador lo habilita, con el nombre
y la dirección del inventario: el operador elige de esa lista y no escribe nada, así no hay
errores de tipeo ni intentos contra equipos que no le corresponden.

Solo se listan los equipos con los que la conexión puede prosperar: vigentes, con credenciales
cargadas y de una plataforma soportada. Nunca incluyen credenciales. El permiso se vuelve a
verificar igual al conectar y al ejecutar cada módulo (acceso.py).
"""
from fastapi import APIRouter, Depends
from sqlalchemy import select
from sqlalchemy.orm import Session

import notificaciones
import plataformas
from auth import sesion_de_operador
from database import get_db
from models import Dispositivo, Permiso, Sesion
from schemas import EquipoHabilitado

router = APIRouter(tags=["Equipos habilitados"])


def de_operador(db, operador_id):
    equipos = db.scalars(
        select(Dispositivo)
        .join(Permiso, Permiso.dispositivo_id == Dispositivo.id)
        .where(Permiso.operador_id == operador_id, Dispositivo.activo)
        .order_by(Dispositivo.nombre)
    ).all()
    return [d for d in equipos
            if d.credenciales_vigentes and plataformas.plataforma(d.fabricante, d.tipo) is not None]


def operadores_habilitados(db, dispositivo_id):
    """Ids de los operadores con permiso sobre un equipo (a quiénes avisar si cambia)."""
    return db.scalars(select(Permiso.operador_id).where(Permiso.dispositivo_id == dispositivo_id)).all()


def avisar(operador_ids):
    notificaciones.avisar_cambio_de_equipos(operador_ids)


@router.get("/equipos", response_model=list[EquipoHabilitado])
def listar(sesion: Sesion = Depends(sesion_de_operador), db: Session = Depends(get_db)):
    return de_operador(db, sesion.operador_id)
