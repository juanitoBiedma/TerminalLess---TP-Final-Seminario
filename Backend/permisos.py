"""Permisos de acceso de los operadores a los dispositivos.

Lo usa el Administrador de Servidores. Uso, desde la carpeta Backend/:

    ..\\venv\\Scripts\\python.exe permisos.py otorgar <usuario> <dispositivo>
    ..\\venv\\Scripts\\python.exe permisos.py quitar <usuario> <dispositivo>
    ..\\venv\\Scripts\\python.exe permisos.py listar

<dispositivo> puede ser el nombre o la dirección IP/hostname del equipo. Al habilitarlo, el
equipo le aparece al operador en su lista de equipos, con el nombre del inventario; al quitarle
el permiso, desaparece (si tiene la aplicación abierta, se actualiza sola).
"""
import argparse
import sys

from sqlalchemy import select

import auditoria
import dispositivos
import equipos_habilitados
import operadores
from consola import ErrorAdministracion
from database import Base, SessionLocal, engine
from models import Dispositivo, Operador, Permiso


def otorgar(db, usuario, referencia):
    """Devuelve False si el operador ya tenía el permiso."""
    operador, equipo = operadores.buscar(db, usuario), dispositivos.buscar(db, referencia)
    if db.get(Permiso, (operador.id, equipo.id)):
        return False
    db.add(Permiso(operador_id=operador.id, dispositivo_id=equipo.id))
    db.commit()
    equipos_habilitados.avisar([operador.id])
    return True


def quitar(db, usuario, referencia):
    """Devuelve False si el operador no tenía el permiso."""
    operador, equipo = operadores.buscar(db, usuario), dispositivos.buscar(db, referencia)
    permiso = db.get(Permiso, (operador.id, equipo.id))
    if permiso is None:
        return False
    db.delete(permiso)
    db.commit()
    equipos_habilitados.avisar([operador.id])
    return True


def listar(db):
    return db.execute(
        select(Dispositivo.nombre, Dispositivo.host, Dispositivo.fabricante, Dispositivo.tipo,
               Operador.usuario)
        .outerjoin(Permiso, Permiso.dispositivo_id == Dispositivo.id)
        .outerjoin(Operador, Operador.id == Permiso.operador_id)
        .where(Dispositivo.activo)
        .order_by(Dispositivo.nombre, Operador.usuario)
    ).all()


def main():
    parser = argparse.ArgumentParser(description="Permisos de operadores sobre dispositivos")
    acciones = parser.add_subparsers(dest="accion", required=True)
    for accion, ayuda in (("otorgar", "habilitar a un operador en un dispositivo"),
                          ("quitar", "revocar el acceso de un operador a un dispositivo")):
        sub = acciones.add_parser(accion, help=ayuda)
        sub.add_argument("usuario")
        sub.add_argument("dispositivo")
    acciones.add_parser("listar", help="ver qué operador puede usar cada dispositivo")
    argumentos = parser.parse_args()

    Base.metadata.create_all(bind=engine)
    with SessionLocal() as db:
        try:
            if argumentos.accion == "listar":
                filas = listar(db)
                if not filas:
                    print("No hay dispositivos registrados.")
                for nombre, host, fabricante, tipo, usuario in filas:
                    print(f"{nombre:<22} {host:<18} {fabricante}/{tipo:<10} -> {usuario or '(nadie)'}")
            elif argumentos.accion == "otorgar":
                if otorgar(db, argumentos.usuario, argumentos.dispositivo):
                    auditoria.registrar(db, "otorgar permiso", argumentos.usuario,
                                        f"dispositivo: {argumentos.dispositivo}")
                    print(f"Listo: '{argumentos.usuario}' puede conectarse a '{argumentos.dispositivo}'.")
                else:
                    print(f"'{argumentos.usuario}' ya tenía permiso sobre '{argumentos.dispositivo}'.")
            else:
                if quitar(db, argumentos.usuario, argumentos.dispositivo):
                    auditoria.registrar(db, "quitar permiso", argumentos.usuario,
                                        f"dispositivo: {argumentos.dispositivo}")
                    print(f"Listo: '{argumentos.usuario}' ya no puede conectarse a "
                          f"'{argumentos.dispositivo}'.")
                else:
                    print(f"'{argumentos.usuario}' no tenía permiso sobre '{argumentos.dispositivo}'.")
        except ErrorAdministracion as error:
            sys.exit(f"Error: {error}")


if __name__ == "__main__":
    main()
