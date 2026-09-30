"""Alta de operadores por consola.

Lo usa el Administrador de Servidores (no hay registro de usuarios desde la aplicación).
Uso, desde la carpeta Backend/ y con el venv activo:

    python crear_operador.py

En Windows correrlo desde PowerShell o la terminal de VS Code: en Git Bash (mintty)
el ingreso oculto de la contraseña puede no funcionar.
"""
from getpass import getpass

from sqlalchemy import select

from database import Base, SessionLocal, engine
from models import Operador
from seguridad import hashear


def pedir_no_vacio(etiqueta: str) -> str:
    while True:
        valor = input(etiqueta).strip()
        if valor:
            return valor
        print("  El campo no puede quedar vacío.")


def pedir_contrasena() -> str:
    while True:
        contrasena = getpass("Contraseña: ")
        if not contrasena:
            print("  La contraseña no puede quedar vacía.")
            continue
        if contrasena != getpass("Repetir contraseña: "):
            print("  Las contraseñas no coinciden.")
            continue
        return contrasena


def main():
    Base.metadata.create_all(bind=engine)

    print("=== Alta de operador TerminalLess ===")
    usuario = pedir_no_vacio("Usuario: ")
    nombre = pedir_no_vacio("Nombre completo: ")

    with SessionLocal() as db:
        if db.scalar(select(Operador).where(Operador.usuario == usuario)):
            print(f"Ya existe un operador con el usuario '{usuario}'. No se creó nada.")
            return

        try:
            password_hash = hashear(pedir_contrasena())
        except ValueError as error:
            print(f"Error: {error}")
            return

        db.add(Operador(usuario=usuario, nombre=nombre, password_hash=password_hash))
        db.commit()

    print(f"Operador '{usuario}' creado correctamente.")


if __name__ == "__main__":
    main()
