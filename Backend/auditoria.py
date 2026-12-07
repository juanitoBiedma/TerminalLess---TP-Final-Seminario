"""Registro de auditoría de las acciones administrativas (alta y baja de usuarios, roles,
dispositivos, credenciales y permisos). Complementa la trazabilidad de los diagnósticos: así
también se puede reconstruir quién cambió qué en la configuración del sistema y cuándo."""
from models import Auditoria


def registrar(db, accion, objeto, detalle=None, sesion=None):
    """sesion: la del administrador que hizo la acción desde la aplicación. None = consola del
    servidor (herramientas de respaldo). El detalle nunca debe incluir contraseñas."""
    db.add(Auditoria(administrador_id=sesion.operador_id if sesion else None,
                     sesion_id=sesion.id if sesion else None,
                     accion=accion, objeto=objeto, detalle=detalle))
    db.commit()
