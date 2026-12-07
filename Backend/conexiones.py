from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import or_, select
from sqlalchemy.orm import Session

import acceso
import conexion_ssh
import plataformas
from auth import sesion_de_operador
from database import get_db
from models import Conexion, Dispositivo, Sesion
from schemas import ConexionRequest, ConexionResponse

router = APIRouter(tags=["Conexiones"])


def _nombre_plataforma(fabricante_id, tipo_id):
    fabricante = plataformas.fabricante(fabricante_id)
    nombre_fabricante = fabricante["nombre"] if fabricante else fabricante_id
    return f"{nombre_fabricante} {plataformas.TIPOS.get(tipo_id, tipo_id).lower()}"


@router.post("/conexiones", response_model=ConexionResponse)
def conectar(datos: ConexionRequest, sesion: Sesion = Depends(sesion_de_operador),
             db: Session = Depends(get_db)):
    """Verifica que el operador pueda usar el dispositivo y prueba la conexión SSH.

    Las credenciales del equipo las pone el backend: el operador solo indica cuál es.
    Todos los intentos quedan registrados en la tabla conexiones, también los fallidos.
    """
    host = datos.host.strip()
    dispositivo = db.scalar(
        select(Dispositivo).where(or_(Dispositivo.host == host, Dispositivo.nombre == host),
                                  Dispositivo.activo)
    )
    registro = Conexion(
        sesion_id=sesion.id, operador_id=sesion.operador_id,
        dispositivo_id=dispositivo.id if dispositivo else None,
        host_ingresado=host, fabricante=datos.fabricante, tipo=datos.tipo, exitosa=False,
    )

    def rechazar(codigo, mensaje):
        registro.mensaje = mensaje
        db.add(registro)
        db.commit()
        raise HTTPException(status_code=codigo, detail=mensaje)

    if dispositivo is None:
        rechazar(status.HTTP_404_NOT_FOUND,
                 f"El dispositivo '{host}' no está registrado en TerminalLess. "
                 "Consultá al administrador.")

    motivo = acceso.motivo_de_rechazo(db, sesion.operador_id, dispositivo)
    if motivo:
        rechazar(*motivo)

    if (dispositivo.fabricante, dispositivo.tipo) != (datos.fabricante, datos.tipo):
        rechazar(status.HTTP_409_CONFLICT,
                 f"'{dispositivo.nombre}' está registrado como "
                 f"{_nombre_plataforma(dispositivo.fabricante, dispositivo.tipo)}, no como "
                 f"{_nombre_plataforma(datos.fabricante, datos.tipo)}. "
                 "Revisá el fabricante y el tipo elegidos.")

    plataforma = plataformas.plataforma(dispositivo.fabricante, dispositivo.tipo)
    if plataforma is None:
        rechazar(status.HTTP_409_CONFLICT,
                 f"{_nombre_plataforma(dispositivo.fabricante, dispositivo.tipo)} todavía no "
                 "está soportado por TerminalLess.")

    try:
        informacion, milisegundos = conexion_ssh.probar(dispositivo, plataforma)
    except conexion_ssh.ErrorConexion as error:
        rechazar(status.HTTP_502_BAD_GATEWAY, str(error))

    registro.exitosa = True
    registro.mensaje = "Conexión SSH establecida"
    registro.tiempo_respuesta_ms = milisegundos
    db.add(registro)
    db.commit()

    return {
        "conexion_id": registro.id,
        "dispositivo": {
            "id": dispositivo.id,
            "nombre": dispositivo.nombre,
            "host": dispositivo.host,
            "fabricante": dispositivo.fabricante,
            "tipo": dispositivo.tipo,
            "sistema_operativo": plataforma["sistema_operativo"],
        },
        "informacion": informacion,
        "tiempo_respuesta_ms": milisegundos,
    }
