"""Administración de las cuentas de usuario (operadores y administradores).

Desde el 2026-10-04 la forma normal de hacerlo es la pestaña Administración de la aplicación;
estas herramientas de consola quedan de respaldo: para crear el primer administrador al instalar
y para recuperar el acceso si nadie puede entrar. Las dos usan las mismas funciones de abajo.

Uso, desde la carpeta Backend/ (en PowerShell o la terminal de VS Code):

    ..\\venv\\Scripts\\python.exe operadores.py inicial      (lo corre el instalador del servidor)
    ..\\venv\\Scripts\\python.exe operadores.py crear
    ..\\venv\\Scripts\\python.exe operadores.py listar
    ..\\venv\\Scripts\\python.exe operadores.py modificar <usuario>
    ..\\venv\\Scripts\\python.exe operadores.py baja <usuario>
    ..\\venv\\Scripts\\python.exe operadores.py reactivar <usuario>

El nombre de usuario no se puede cambiar: es lo que identifica al usuario en el registro
de sesiones, conexiones y diagnósticos. Los usuarios no se borran, se dan de baja, para
no perder la trazabilidad de lo que hicieron.

Roles: operador (ejecuta diagnósticos) y administrador (gestiona usuarios, dispositivos y
permisos). Un usuario tiene al menos uno y puede tener los dos. El sistema nunca puede quedar
sin un administrador activo.
"""
import argparse
import sys

import auditoria

from sqlalchemy import delete, func, select, update

from consola import ErrorAdministracion, confirmar, pedir_con_valor_actual, pedir_contrasena, pedir_no_vacio
import migraciones
from database import Base, SessionLocal, engine
from models import Auditoria, Operador, Permiso, Sesion
from seguridad import hashear


def buscar(db, usuario, incluir_eliminados=False):
    operador = db.scalar(select(Operador).where(Operador.usuario == usuario))
    if operador is None or (operador.eliminado and not incluir_eliminados):
        raise ErrorAdministracion(f"No existe el usuario '{usuario}'.")
    return operador


def _hash(contrasena):
    try:
        return hashear(contrasena)
    except ValueError as error:
        raise ErrorAdministracion(str(error)) from None


def _verificar_roles(es_operador, es_administrador):
    if not es_operador and not es_administrador:
        raise ErrorAdministracion("El usuario tiene que ser operador, administrador o las dos cosas.")


def _hay_otro_administrador(db, excepto_id):
    return db.scalar(select(func.count()).select_from(Operador).where(
        Operador.es_administrador.is_(True), Operador.activo.is_(True), Operador.id != excepto_id)) > 0


def crear(db, usuario, nombre, contrasena, es_operador=True, es_administrador=False):
    _verificar_roles(es_operador, es_administrador)
    existente = db.scalar(select(Operador).where(Operador.usuario == usuario))
    if existente and existente.eliminado:
        raise ErrorAdministracion(f"El usuario '{usuario}' existió y fue eliminado: su nombre se conserva por su "
                                  "historial. Elegí otro nombre de usuario.")
    if existente:
        raise ErrorAdministracion(f"Ya existe un usuario '{usuario}'.")
    operador = Operador(usuario=usuario, nombre=nombre, password_hash=_hash(contrasena),
                        es_operador=es_operador, es_administrador=es_administrador)
    db.add(operador)
    db.commit()
    return operador


def modificar(db, usuario, nombre=None, contrasena=None, es_operador=None, es_administrador=None):
    """Cambia nombre, contraseña y roles (None = no se toca). Devuelve la lista de cambios, para
    la auditoría (sin contraseñas)."""
    operador = buscar(db, usuario)
    nuevo_operador = operador.es_operador if es_operador is None else es_operador
    nuevo_admin = operador.es_administrador if es_administrador is None else es_administrador
    _verificar_roles(nuevo_operador, nuevo_admin)
    if (operador.es_administrador and not nuevo_admin and operador.activo
            and not _hay_otro_administrador(db, operador.id)):
        raise ErrorAdministracion(f"'{usuario}' es el único administrador activo: no se le puede "
                                  "quitar el rol (el sistema quedaría sin nadie que lo administre).")
    cambios = []
    if nombre and nombre != operador.nombre:
        operador.nombre = nombre
        cambios.append(f"nombre: {nombre}")
    if contrasena:
        operador.password_hash = _hash(contrasena)
        cambios.append("contraseña cambiada")
    if nuevo_operador != operador.es_operador:
        operador.es_operador = nuevo_operador
        cambios.append(f"operador: {'sí' if nuevo_operador else 'no'}")
    if nuevo_admin != operador.es_administrador:
        operador.es_administrador = nuevo_admin
        cambios.append(f"administrador: {'sí' if nuevo_admin else 'no'}")
    db.commit()
    return cambios


def roles(operador):
    """Texto de los roles de un usuario, para listados y auditoría."""
    return " + ".join(n for n, tiene in (("operador", operador.es_operador),
                                         ("administrador", operador.es_administrador)) if tiene)


def _cerrar_sesiones_abiertas(db, operador_id):
    resultado = db.execute(
        update(Sesion).where(Sesion.operador_id == operador_id, Sesion.fin.is_(None))
        .values(fin=func.now())
    )
    return resultado.rowcount


def dar_de_baja(db, usuario, quien_id=None):
    """Desactiva al usuario y cierra sus sesiones abiertas: queda afuera en el momento.
    quien_id: el administrador que lo pide (no puede darse de baja a sí mismo)."""
    operador = buscar(db, usuario)
    if not operador.activo:
        raise ErrorAdministracion(f"El usuario '{usuario}' ya estaba dado de baja.")
    if operador.id == quien_id:
        raise ErrorAdministracion("No podés darte de baja a vos mismo.")
    if operador.es_administrador and not _hay_otro_administrador(db, operador.id):
        raise ErrorAdministracion(f"'{usuario}' es el único administrador activo: no se lo puede "
                                  "dar de baja (el sistema quedaría sin nadie que lo administre).")
    operador.activo = False
    cerradas = _cerrar_sesiones_abiertas(db, operador.id)
    db.commit()
    return cerradas


def reactivar(db, usuario):
    operador = buscar(db, usuario)
    if operador.activo:
        raise ErrorAdministracion(f"El usuario '{usuario}' ya estaba activo.")
    operador.activo = True
    db.commit()


def eliminar(db, usuario, quien_id=None):
    """Elimina un usuario. Si nunca inició sesión, se borra por completo. Si tiene historial, se
    marca como eliminado: desaparece de la administración, no puede volver a entrar ni ser
    reactivado, y se borran sus permisos; sus sesiones, conexiones,
    diagnósticos y reportes se conservan (trazabilidad). Devuelve "borrado" o "eliminado"."""
    operador = buscar(db, usuario)
    if operador.id == quien_id:
        raise ErrorAdministracion("No podés eliminarte a vos mismo.")
    if operador.es_administrador and operador.activo and not _hay_otro_administrador(db, operador.id):
        raise ErrorAdministracion(f"'{usuario}' es el único administrador activo: no se lo puede eliminar "
                                  "(el sistema quedaría sin nadie que lo administre).")
    db.execute(delete(Permiso).where(Permiso.operador_id == operador.id))
    con_historial = (db.scalar(select(func.count()).select_from(Sesion).where(Sesion.operador_id == operador.id))
                     or db.scalar(select(func.count()).select_from(Auditoria)
                                  .where(Auditoria.administrador_id == operador.id)))
    if not con_historial:
        db.delete(operador)
        db.commit()
        return "borrado"
    _cerrar_sesiones_abiertas(db, operador.id)
    operador.activo, operador.eliminado = False, True
    db.commit()
    return "eliminado"


USUARIO_INICIAL = "admin"


def crear_administrador_inicial(db):
    """Instalación nueva (2026-11-23): si no hay ningún usuario, crea «admin», con el rol de
    administrador y sin contraseña. Entra con la contraseña vacía y la aplicación lo obliga a
    definir una antes de dejarlo hacer cualquier otra cosa. Devuelve el usuario creado, o None si
    la base ya tenía usuarios (por ejemplo, una migración con datos)."""
    if db.scalar(select(func.count()).select_from(Operador)) > 0:
        return None
    operador = Operador(usuario=USUARIO_INICIAL, nombre="Administrador", password_hash=None,
                        debe_cambiar_clave=True, es_operador=False, es_administrador=True)
    db.add(operador)
    db.commit()
    auditoria.registrar(db, "crear usuario", USUARIO_INICIAL,
                        "administrador inicial sin contraseña (la define en su primer ingreso)")
    return operador


def listar(db, incluir_eliminados=False):
    consulta = select(Operador).order_by(Operador.usuario)
    if not incluir_eliminados:
        consulta = consulta.where(Operador.eliminado.is_(False))
    return db.scalars(consulta).all()


# --- Consola ---

def _consola_crear(db):
    print("=== Alta de usuario ===")
    usuario = pedir_no_vacio("Usuario: ")
    nombre = pedir_no_vacio("Nombre completo: ")
    contrasena = pedir_contrasena()
    es_operador = confirmar("¿Es operador (ejecuta diagnósticos)?", por_defecto=True)
    es_administrador = confirmar("¿Es administrador (gestiona usuarios, dispositivos y permisos)?")
    operador = crear(db, usuario, nombre, contrasena, es_operador, es_administrador)
    auditoria.registrar(db, "crear usuario", usuario, roles(operador))
    print(f"Usuario '{usuario}' creado ({roles(operador)}). Ya puede iniciar sesión.")


def _consola_modificar(db, usuario):
    operador = buscar(db, usuario)
    print(f"=== Modificar usuario '{usuario}' (Enter deja el valor actual) ===")
    nombre = pedir_con_valor_actual("Nombre completo", operador.nombre)
    contrasena = pedir_contrasena("Nueva contraseña") if confirmar("¿Cambiar la contraseña?") else None
    es_operador = confirmar("¿Es operador?", por_defecto=operador.es_operador)
    es_administrador = confirmar("¿Es administrador?", por_defecto=operador.es_administrador)
    cambios = modificar(db, usuario, nombre=nombre, contrasena=contrasena,
                        es_operador=es_operador, es_administrador=es_administrador)
    if cambios:
        auditoria.registrar(db, "modificar usuario", usuario, "; ".join(cambios))
    print(f"Usuario '{usuario}' modificado.")


def _consola_listar(db):
    operadores = listar(db)
    if not operadores:
        print("No hay operadores registrados.")
    for operador in operadores:
        estado = "activo" if operador.activo else "DADO DE BAJA"
        if operador.debe_cambiar_clave:
            estado += " (debe definir su contraseña)"
        print(f"{operador.usuario:<20} {operador.nombre:<35} {roles(operador):<25} {estado}")


def main():
    parser = argparse.ArgumentParser(description="Administración de usuarios de TerminalLess "
                                                 "(respaldo de la pestaña Administración)")
    acciones = parser.add_subparsers(dest="accion", required=True)
    acciones.add_parser("inicial", help="instalación nueva: crea «admin» sin contraseña si no hay usuarios")
    acciones.add_parser("crear", help="dar de alta un usuario (operador, administrador o los dos)")
    acciones.add_parser("listar", help="ver todos los usuarios y sus roles")
    for accion, ayuda in (("modificar", "cambiar nombre, contraseña o roles"),
                          ("baja", "dar de baja (no puede volver a entrar)"),
                          ("reactivar", "volver a habilitar un usuario dado de baja"),
                          ("eliminar", "eliminar un usuario (si tiene historial, se conserva para la trazabilidad)")):
        acciones.add_parser(accion, help=ayuda).add_argument("usuario")
    argumentos = parser.parse_args()

    Base.metadata.create_all(bind=engine)
    migraciones.aplicar(engine)
    with SessionLocal() as db:
        try:
            if argumentos.accion == "inicial":
                if crear_administrador_inicial(db):
                    print(f"Usuario '{USUARIO_INICIAL}' creado (administrador, sin contraseña). En el primer "
                          "ingreso a la aplicación se entra con la contraseña vacía y hay que definir una.")
                else:
                    print("La base ya tiene usuarios: no se creó el administrador inicial.")
            elif argumentos.accion == "crear":
                _consola_crear(db)
            elif argumentos.accion == "listar":
                _consola_listar(db)
            elif argumentos.accion == "modificar":
                _consola_modificar(db, argumentos.usuario)
            elif argumentos.accion == "baja":
                cerradas = dar_de_baja(db, argumentos.usuario)
                auditoria.registrar(db, "baja de usuario", argumentos.usuario,
                                    f"sesiones abiertas cerradas: {cerradas}")
                print(f"Usuario '{argumentos.usuario}' dado de baja. "
                      f"Sesiones abiertas cerradas: {cerradas}.")
            elif argumentos.accion == "eliminar":
                if not confirmar(f"¿Eliminar a '{argumentos.usuario}'? No se puede deshacer"):
                    print("No se hizo nada.")
                    return
                resultado = eliminar(db, argumentos.usuario)
                auditoria.registrar(db, "eliminar usuario", argumentos.usuario, resultado)
                print(f"Usuario '{argumentos.usuario}' {'borrado' if resultado == 'borrado' else 'eliminado (se conserva su historial)'}.")
            else:
                reactivar(db, argumentos.usuario)
                auditoria.registrar(db, "reactivar usuario", argumentos.usuario)
                print(f"Usuario '{argumentos.usuario}' reactivado.")
        except ErrorAdministracion as error:
            sys.exit(f"Error: {error}")


if __name__ == "__main__":
    main()
