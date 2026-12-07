"""Administración del inventario de dispositivos y de sus credenciales SSH.

La usa el Administrador de Servidores. Las credenciales se guardan cifradas y nunca se
muestran: ni acá ni a los operadores. Uso, desde la carpeta Backend/ (en PowerShell o la
terminal de VS Code):

    ..\\venv\\Scripts\\python.exe dispositivos.py crear
    ..\\venv\\Scripts\\python.exe dispositivos.py listar
    ..\\venv\\Scripts\\python.exe dispositivos.py modificar <dispositivo>
    ..\\venv\\Scripts\\python.exe dispositivos.py credenciales <dispositivo>
    ..\\venv\\Scripts\\python.exe dispositivos.py revocar <dispositivo>
    ..\\venv\\Scripts\\python.exe dispositivos.py eliminar <dispositivo>

<dispositivo> puede ser el nombre o la dirección IP/hostname del equipo. Después de dar de
alta un equipo, hay que habilitar a los operadores que pueden usarlo con permisos.py.
Los cambios de credenciales se aplican en la próxima conexión al equipo. Cada cambio que
altera la lista de equipos de un operador (dirección, nombre, credenciales, eliminación) se le
avisa a su aplicación, que la actualiza sola.
"""
import argparse
import sys

from sqlalchemy import delete, func, or_, select

import auditoria
import equipos_habilitados
import plataformas
from cifrado import cifrar
from consola import (ErrorAdministracion, confirmar, elegir, pedir_con_valor_actual,
                     pedir_contrasena, pedir_no_vacio, pedir_puerto)
from database import Base, SessionLocal, engine
from models import Conexion, Diagnostico, Dispositivo, Permiso, Reporte


def buscar(db, referencia):
    """Equipo vigente por nombre o dirección (los eliminados no se pueden administrar)."""
    dispositivo = db.scalar(select(Dispositivo).where(
        or_(Dispositivo.nombre == referencia, Dispositivo.host == referencia), Dispositivo.activo))
    if dispositivo is None:
        raise ErrorAdministracion(f"No existe el dispositivo '{referencia}'.")
    return dispositivo


def _verificar_libre(db, nombre, host, excepto_id=None):
    """Nombre y dirección identifican al equipo: no pueden repetirse entre los vigentes."""
    consulta = select(Dispositivo).where(or_(Dispositivo.nombre == nombre, Dispositivo.host == host),
                                         Dispositivo.activo)
    if excepto_id is not None:
        consulta = consulta.where(Dispositivo.id != excepto_id)
    otro = db.scalar(consulta)
    if otro:
        raise ErrorAdministracion(f"Ya existe un dispositivo con ese nombre o esa dirección "
                                  f"({otro.nombre}, {otro.host}).")


def _aplicar_credenciales(dispositivo, usuario_ssh, clave_ssh, secret):
    dispositivo.usuario_ssh = usuario_ssh
    dispositivo.clave_ssh_cifrada = cifrar(clave_ssh)
    dispositivo.secret_cifrado = cifrar(secret) if secret else None


def crear(db, nombre, host, puerto, fabricante, tipo, usuario_ssh, clave_ssh, secret=""):
    if plataformas.plataforma(fabricante, tipo) is None:
        raise ErrorAdministracion(f"'{fabricante}/{tipo}' no es una plataforma soportada.")
    _verificar_libre(db, nombre, host)
    dispositivo = Dispositivo(nombre=nombre, host=host, puerto=puerto, fabricante=fabricante, tipo=tipo)
    _aplicar_credenciales(dispositivo, usuario_ssh, clave_ssh, secret)
    db.add(dispositivo)
    db.commit()
    return dispositivo


def modificar(db, referencia, nombre=None, host=None, puerto=None):
    """Cambia los datos de ubicación del equipo. El fabricante y el tipo no se cambian: si el
    equipo es otro, se da de alta uno nuevo (así el historial no queda mezclado)."""
    dispositivo = buscar(db, referencia)
    nombre, host = nombre or dispositivo.nombre, host or dispositivo.host
    _verificar_libre(db, nombre, host, excepto_id=dispositivo.id)
    dispositivo.nombre, dispositivo.host = nombre, host
    if puerto:
        dispositivo.puerto = puerto
    db.commit()
    _avisar(db, dispositivo)
    return dispositivo


def cambiar_credenciales(db, referencia, usuario_ssh, clave_ssh, secret=""):
    dispositivo = buscar(db, referencia)
    _aplicar_credenciales(dispositivo, usuario_ssh, clave_ssh, secret)
    db.commit()
    _avisar(db, dispositivo)  # si estaban revocadas, el equipo vuelve a aparecer
    return dispositivo


def revocar_credenciales(db, referencia):
    """Borra las credenciales guardadas: el backend deja de poder conectarse al equipo hasta
    que se carguen otras. El equipo sigue en el inventario y en el historial."""
    dispositivo = buscar(db, referencia)
    if not dispositivo.credenciales_vigentes:
        raise ErrorAdministracion(f"'{dispositivo.nombre}' no tenía credenciales vigentes.")
    dispositivo.usuario_ssh = dispositivo.clave_ssh_cifrada = dispositivo.secret_cifrado = None
    db.commit()
    _avisar(db, dispositivo)  # sin credenciales deja de aparecer en la lista de los operadores
    return dispositivo


def eliminar(db, referencia):
    """Saca un equipo del inventario. Se borran sus credenciales y sus permisos (desaparece de
    la lista de los operadores que lo tenían habilitado). Si nunca se usó, se borra por completo; si tiene historial
    (conexiones, diagnósticos, reportes), se conserva marcado como eliminado para que el
    historial siga diciendo sobre qué equipo se trabajó, pero deja de figurar y nadie puede
    conectarse. Su nombre y su dirección quedan libres. Devuelve "borrado" o "eliminado"."""
    dispositivo = buscar(db, referencia)
    habilitados = equipos_habilitados.operadores_habilitados(db, dispositivo.id)
    db.execute(delete(Permiso).where(Permiso.dispositivo_id == dispositivo.id))
    con_historial = any(
        db.scalar(select(func.count()).select_from(tabla).where(tabla.dispositivo_id == dispositivo.id))
        for tabla in (Conexion, Diagnostico, Reporte))
    if not con_historial:
        db.delete(dispositivo)
        db.commit()
        equipos_habilitados.avisar(habilitados)
        return "borrado"
    dispositivo.usuario_ssh = dispositivo.clave_ssh_cifrada = dispositivo.secret_cifrado = None
    dispositivo.activo = False
    db.commit()
    equipos_habilitados.avisar(habilitados)
    return "eliminado"


def _avisar(db, dispositivo):
    equipos_habilitados.avisar(equipos_habilitados.operadores_habilitados(db, dispositivo.id))


def listar(db):
    return db.execute(
        select(Dispositivo, func.count(Permiso.operador_id))
        .outerjoin(Permiso, Permiso.dispositivo_id == Dispositivo.id)
        .where(Dispositivo.activo)
        .group_by(Dispositivo.id).order_by(Dispositivo.nombre)
    ).all()


# --- Consola ---

def _pedir_credenciales():
    usuario_ssh = pedir_no_vacio("Usuario SSH: ")
    clave_ssh = pedir_contrasena("Contraseña SSH")
    secret = pedir_contrasena("Enable secret (Enter si no tiene)", opcional=True)
    return usuario_ssh, clave_ssh, secret


def _consola_crear(db):
    print("=== Alta de dispositivo ===")
    nombre = pedir_no_vacio("Nombre (por ejemplo R1-CORE): ")
    host = pedir_no_vacio("Dirección IP o hostname: ")
    _verificar_libre(db, nombre, host)
    puerto = pedir_puerto("Puerto SSH", 22)
    fabricante = elegir("Fabricante:", [(f["id"], f["nombre"]) for f in plataformas.FABRICANTES])
    tipo = elegir("Tipo de dispositivo:", [
        (tipo, f"{plataformas.TIPOS[tipo]} ({datos['sistema_operativo']})")
        for tipo, datos in plataformas.fabricante(fabricante)["tipos"].items()
    ])
    crear(db, nombre, host, puerto, fabricante, tipo, *_pedir_credenciales())
    auditoria.registrar(db, "crear dispositivo", nombre, f"{host}:{puerto} {fabricante}/{tipo}")
    print(f"Dispositivo '{nombre}' creado. Para que un operador pueda usarlo:")
    print(f"  ..\\venv\\Scripts\\python.exe permisos.py otorgar <usuario> {nombre}")


def _consola_modificar(db, referencia):
    dispositivo = buscar(db, referencia)
    print(f"=== Modificar '{dispositivo.nombre}' (Enter deja el valor actual) ===")
    nombre = pedir_con_valor_actual("Nombre", dispositivo.nombre)
    host = pedir_con_valor_actual("Dirección IP o hostname", dispositivo.host)
    puerto = pedir_puerto("Puerto SSH", dispositivo.puerto)
    modificar(db, referencia, nombre=nombre, host=host, puerto=puerto)
    auditoria.registrar(db, "modificar dispositivo", nombre, f"{host}:{puerto}")
    print(f"Dispositivo '{nombre}' modificado.")


def _consola_credenciales(db, referencia):
    dispositivo = buscar(db, referencia)
    print(f"=== Nuevas credenciales SSH para '{dispositivo.nombre}' ===")
    cambiar_credenciales(db, referencia, *_pedir_credenciales())
    auditoria.registrar(db, "cambiar credenciales", dispositivo.nombre)
    print("Credenciales actualizadas. Se usan desde la próxima conexión.")


def _consola_revocar(db, referencia):
    dispositivo = buscar(db, referencia)
    if not confirmar(f"¿Revocar las credenciales de '{dispositivo.nombre}'? "
                     "Nadie va a poder conectarse hasta que cargues otras"):
        print("No se hizo nada.")
        return
    revocar_credenciales(db, referencia)
    auditoria.registrar(db, "revocar credenciales", dispositivo.nombre)
    print(f"Credenciales de '{dispositivo.nombre}' revocadas.")


def _consola_eliminar(db, referencia):
    dispositivo = buscar(db, referencia)
    if not confirmar(f"¿Eliminar '{dispositivo.nombre}' ({dispositivo.host})? Se borran sus credenciales "
                     "y sus permisos; su historial se conserva. "
                     "No se puede deshacer"):
        print("No se hizo nada.")
        return
    nombre = dispositivo.nombre
    resultado = eliminar(db, referencia)
    auditoria.registrar(db, "eliminar dispositivo", nombre,
                        "borrado (sin historial)" if resultado == "borrado" else "eliminado; se conserva su historial")
    print(f"Dispositivo '{nombre}' " + ("borrado (no tenía historial)." if resultado == "borrado"
                                        else "eliminado (se conserva su historial)."))


def _consola_listar(db):
    filas = listar(db)
    if not filas:
        print("No hay dispositivos registrados.")
    for dispositivo, permisos in filas:
        credenciales = "vigentes" if dispositivo.credenciales_vigentes else "REVOCADAS"
        print(f"{dispositivo.nombre:<22} {dispositivo.host + ':' + str(dispositivo.puerto):<22} "
              f"{dispositivo.fabricante}/{dispositivo.tipo:<10} credenciales {credenciales:<9} "
              f"operadores habilitados: {permisos}")


def main():
    parser = argparse.ArgumentParser(description="Inventario de dispositivos de TerminalLess")
    acciones = parser.add_subparsers(dest="accion", required=True)
    acciones.add_parser("crear", help="dar de alta un dispositivo con sus credenciales")
    acciones.add_parser("listar", help="ver el inventario (sin mostrar credenciales)")
    for accion, ayuda in (("modificar", "cambiar nombre, dirección o puerto"),
                          ("credenciales", "cargar nuevas credenciales SSH"),
                          ("revocar", "borrar las credenciales SSH guardadas"),
                          ("eliminar", "sacar el equipo del inventario (su historial se conserva)")):
        acciones.add_parser(accion, help=ayuda).add_argument("dispositivo")
    argumentos = parser.parse_args()

    Base.metadata.create_all(bind=engine)
    with SessionLocal() as db:
        try:
            if argumentos.accion == "crear":
                _consola_crear(db)
            elif argumentos.accion == "listar":
                _consola_listar(db)
            elif argumentos.accion == "modificar":
                _consola_modificar(db, argumentos.dispositivo)
            elif argumentos.accion == "credenciales":
                _consola_credenciales(db, argumentos.dispositivo)
            elif argumentos.accion == "eliminar":
                _consola_eliminar(db, argumentos.dispositivo)
            else:
                _consola_revocar(db, argumentos.dispositivo)
        except ErrorAdministracion as error:
            sys.exit(f"Error: {error}")


if __name__ == "__main__":
    main()
