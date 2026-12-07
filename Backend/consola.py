"""Funciones para pedir datos por consola en los scripts del administrador.

En Windows, correr los scripts desde PowerShell o la terminal de VS Code: en Git Bash
(mintty) el ingreso oculto de contraseñas puede no funcionar.
"""
from getpass import getpass


class ErrorAdministracion(Exception):
    """Operación de administración que no se puede hacer; el mensaje es para el administrador."""


def pedir_con_valor_actual(etiqueta: str, actual) -> str:
    """Pide un dato mostrando el valor actual; Enter vacío lo deja como está."""
    valor = input(f"{etiqueta} [{actual}]: ").strip()
    return valor or str(actual)


def confirmar(pregunta: str, por_defecto: bool = False) -> bool:
    """Pregunta sí/no. Enter vacío devuelve por_defecto (en mayúscula en la pregunta)."""
    respuesta = input(f"{pregunta} ({'S/n' if por_defecto else 's/N'}): ").strip().lower()
    return por_defecto if not respuesta else respuesta in ("s", "si", "sí")


def pedir_no_vacio(etiqueta: str) -> str:
    while True:
        valor = input(etiqueta).strip()
        if valor:
            return valor
        print("  El campo no puede quedar vacío.")


def pedir_puerto(etiqueta: str, por_defecto: int) -> int:
    while True:
        valor = input(f"{etiqueta} [{por_defecto}]: ").strip()
        if not valor:
            return por_defecto
        if valor.isdigit() and 1 <= int(valor) <= 65535:
            return int(valor)
        print("  Tiene que ser un número de puerto (1 a 65535).")


def pedir_contrasena(etiqueta: str = "Contraseña", opcional: bool = False) -> str:
    """Pide una contraseña oculta dos veces. Si es opcional, Enter vacío devuelve ''."""
    while True:
        contrasena = getpass(f"{etiqueta}: ")
        if not contrasena:
            if opcional:
                return ""
            print("  La contraseña no puede quedar vacía.")
            continue
        # Solo la primera letra en minúscula: "Contraseña SSH" -> "Repetir contraseña SSH"
        if contrasena != getpass(f"Repetir {etiqueta[:1].lower()}{etiqueta[1:]}: "):
            print("  No coinciden.")
            continue
        return contrasena


def elegir(etiqueta: str, opciones: list[tuple[str, str]]) -> str:
    """Muestra opciones numeradas (id, nombre visible) y devuelve el id elegido."""
    print(etiqueta)
    for numero, (_, nombre) in enumerate(opciones, start=1):
        print(f"  {numero}. {nombre}")
    while True:
        valor = input("Número: ").strip()
        if valor.isdigit() and 1 <= int(valor) <= len(opciones):
            return opciones[int(valor) - 1][0]
        print(f"  Elegí un número entre 1 y {len(opciones)}.")
