"""Conexión SSH a los dispositivos de red mediante Netmiko.

Es el único módulo del sistema que abre sesiones SSH. Las credenciales se descifran acá, en
el momento de conectar, y nunca salen del backend.
"""
import re
import time
from contextlib import contextmanager

from netmiko import ConnectHandler
from netmiko.exceptions import (
    NetmikoAuthenticationException,
    NetmikoTimeoutException,
    ReadTimeout,
)
from netmiko.utilities import get_structured_data
from paramiko.ssh_exception import SSHException

from cifrado import descifrar

TIEMPO_CONEXION = 10  # segundos para establecer la conexión TCP/SSH
TIEMPO_AUTENTICACION = 15


class ErrorConexion(Exception):
    """Falla al conectar con un dispositivo, con un mensaje apto para mostrar al operador."""


@contextmanager
def abrir(dispositivo, plataforma):
    """Abre una sesión SSH con el dispositivo y la cierra al salir del bloque `with`."""
    destino = f"{dispositivo.host}:{dispositivo.puerto}"
    parametros = {
        "device_type": plataforma["netmiko_device_type"],
        "host": dispositivo.host,
        "port": dispositivo.puerto,
        "username": dispositivo.usuario_ssh,
        "password": descifrar(dispositivo.clave_ssh_cifrada),
        "secret": descifrar(dispositivo.secret_cifrado) if dispositivo.secret_cifrado else "",
        "conn_timeout": TIEMPO_CONEXION,
        "auth_timeout": TIEMPO_AUTENTICACION,
        "banner_timeout": TIEMPO_AUTENTICACION,
    }
    try:
        conexion = ConnectHandler(**parametros)
    except NetmikoAuthenticationException:
        raise ErrorConexion(
            f"{destino} rechazó las credenciales guardadas en TerminalLess. "
            "Avisá al administrador para que las revise."
        ) from None
    except NetmikoTimeoutException:
        raise ErrorConexion(
            f"No se pudo alcanzar {destino}: no respondió a tiempo. Verificá que el equipo "
            "esté encendido y accesible por la red, y que tenga SSH habilitado."
        ) from None
    except (SSHException, OSError, ValueError) as error:
        raise ErrorConexion(f"No se pudo establecer la sesión SSH con {destino}: {error}") from None

    try:
        if parametros["secret"]:
            try:
                conexion.enable()
            except (ValueError, ReadTimeout):
                raise ErrorConexion(
                    f"{destino} rechazó el enable secret guardado en TerminalLess. "
                    "Avisá al administrador para que lo revise."
                ) from None
        yield conexion
    finally:
        conexion.disconnect()


def ejecutar(conexion, comando, read_timeout):
    """Corre un comando y devuelve su salida tal como la muestra el equipo (CP-08).

    Netmiko, al sacar el eco del comando, también le quita la sangría a la primera línea; en
    RouterOS eso desalinea las salidas "clave: valor" (/system resource print). Por eso se le
    pide la salida con el eco y se saca acá esa línea, sin tocar el resto. Si el eco no es
    exactamente el comando, se usa la limpieza de Netmiko."""
    crudo = conexion.send_command(comando, read_timeout=read_timeout, strip_command=False)
    primera, _, resto = crudo.partition("\n")
    if primera.strip() != comando.strip():
        return conexion.strip_command(comando, crudo)
    return resto.strip("\r\n").rstrip()


def _primero(valor):
    """TextFSM a veces devuelve listas (p. ej. hardware); nos quedamos con el primer valor."""
    if isinstance(valor, list):
        return valor[0] if valor else None
    return valor or None


def _interpretar(salida, plataforma):
    """Interpreta la salida de show version con las plantillas TextFSM de Netmiko. Si el formato
    no coincide con la plantilla (otra versión de software, otro modelo), devuelve {}: la
    información del equipo es un dato extra y nunca debe hacer fallar la conexión."""
    try:
        datos = get_structured_data(salida, platform=plataforma["netmiko_device_type"],
                                    command=plataforma["comando_informacion"])
    except Exception:  # TextFSMError y similares: plantilla que no coincide
        return {}
    return datos[0] if isinstance(datos, list) and datos and isinstance(datos[0], dict) else {}


# Nombres con que las plantillas TextFSM de cada sistema operativo devuelven cada dato
# (hardware / board_name / model / product, version / os / product_version...)
_CAMPOS_TEXTFSM = {
    "modelo": ("hardware", "board_name", "model", "product"),
    "version": ("version", "os", "product_version"),
    "uptime": ("uptime",),
}


def _de_la_plataforma(plataforma, dato, salida):
    """Dato sacado con los patrones que declara el fabricante en su archivo del catálogo
    ("patrones_informacion"), para cuando la plantilla TextFSM no lo reconoce o lo da en otro
    formato. Se prueban en orden; cada patrón devuelve su primer grupo."""
    for patron in plataforma.get("patrones_informacion", {}).get(dato, []):
        encontrado = re.search(patron, salida or "", re.MULTILINE)
        if encontrado:
            return encontrado.group(1).strip()
    return None


def _nombre_del_prompt(prompt):
    """Nombre del equipo según el prompt, en los formatos habituales: "R1#" -> R1,
    "[usuario@MK-R1] >" -> MK-R1, "usuario@PA-FW1>" -> PA-FW1, "<AR1>" -> AR1."""
    con_corchetes = re.match(r"\[[^@\]]+@(.+?)\]", prompt)
    if con_corchetes:
        return con_corchetes.group(1)
    nombre = prompt.strip().rstrip("#>$] ").lstrip("<[")
    return nombre.rsplit("@", 1)[-1] or None


def informacion_del_equipo(salida, plataforma, prompt=""):
    """Nombre, modelo, versión y tiempo activo a partir de la salida del comando de información.
    Primero, los patrones del fabricante (son específicos y saben de las imágenes que la
    plantilla no reconoce); después, la plantilla TextFSM; el nombre, si no aparece, del prompt."""
    registro = _interpretar(salida, plataforma)
    informacion = {"hostname": _primero(registro.get("hostname")) or _nombre_del_prompt(prompt)}
    for dato, campos in _CAMPOS_TEXTFSM.items():
        informacion[dato] = (_de_la_plataforma(plataforma, dato, salida)
                             or next((_primero(registro.get(c)) for c in campos if _primero(registro.get(c))), None))
    return informacion


def probar(dispositivo, plataforma):
    """Se conecta, trae la información básica del equipo y devuelve (informacion, ms)."""
    inicio = time.perf_counter()
    with abrir(dispositivo, plataforma) as conexion:
        prompt = conexion.find_prompt()
        try:
            salida = conexion.send_command(plataforma["comando_informacion"])
        except (ReadTimeout, OSError):
            salida = ""
    milisegundos = int((time.perf_counter() - inicio) * 1000)
    return informacion_del_equipo(salida, plataforma, prompt), milisegundos
