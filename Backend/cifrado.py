"""Cifrado de las credenciales SSH de los dispositivos antes de guardarlas en la base.

Se usa Fernet (de la librería cryptography, ya instalada como dependencia de Paramiko).
La clave maestra está solo en Backend/.env: quien lea la base sin esa clave no ve las
contraseñas de los equipos.
"""
from cryptography.fernet import Fernet, InvalidToken

from config import CLAVE_CIFRADO

_fernet = Fernet(CLAVE_CIFRADO.encode("ascii"))


def cifrar(texto: str) -> str:
    return _fernet.encrypt(texto.encode("utf-8")).decode("ascii")


def descifrar(texto_cifrado: str) -> str:
    try:
        return _fernet.decrypt(texto_cifrado.encode("ascii")).decode("utf-8")
    except InvalidToken:
        raise RuntimeError(
            "No se pudo descifrar una credencial guardada: la CLAVE_CIFRADO de Backend/.env "
            "no es la misma con la que se cifró"
        ) from None
