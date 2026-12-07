"""Actualización automática de la aplicación (2026-11-23).

Al abrir la aplicación y antes de cada inicio de sesión, la estación compara su versión con la que
reparte el servidor (GET /aplicacion). Si es distinta, baja el paquete (GET /aplicacion/paquete)
por el mismo HTTPS en el que ya confía, reemplaza sus archivos y se reinicia sola. No toca lo que es
de cada estación: el certificado (certificado/), la dirección del servidor (servidor.txt), el
lanzador ni el entorno de Python (venv/). Si algo falla, sigue con la versión que tiene y lo avisa.

No se actualiza cuando corre desde el repositorio de desarrollo (hay un .git al lado), para no pisar
el código, ni si la variable TERMINALLESS_SIN_ACTUALIZAR está definida.
"""
import io
import os
import shutil
import subprocess
import sys
import zipfile
from pathlib import Path

import cliente_api
from version import VERSION

CARPETA = Path(__file__).resolve().parent
PERMITIDOS = {".py", ".txt"}  # además del archivo VERSION
SOLO_DE_LA_ESTACION = {"servidor.txt"}  # nunca se reemplaza ni se borra


class ErrorDeActualizacion(Exception):
    pass


def habilitada():
    return not (CARPETA.parent / ".git").exists() and not os.environ.get("TERMINALLESS_SIN_ACTUALIZAR")


def version_nueva():
    """La versión que reparte el servidor si es distinta de la instalada, o None (también si el
    servidor no responde o es de una versión que no reparte la aplicación)."""
    if not habilitada():
        return None
    try:
        disponible = cliente_api.version_de_la_aplicacion()
    except cliente_api.ErrorApi:
        return None
    return disponible if disponible and disponible != VERSION else None


def _nombres_validos(zip_):
    nombres = zip_.namelist()
    for nombre in nombres:
        ruta = Path(nombre)
        if ruta.is_absolute() or len(ruta.parts) != 1 or ".." in ruta.parts:
            raise ErrorDeActualizacion(f"El paquete trae una ruta inválida: {nombre}")
        if ruta.suffix not in PERMITIDOS and nombre != "VERSION":
            raise ErrorDeActualizacion(f"El paquete trae un archivo inesperado: {nombre}")
    if "App.py" not in nombres or "VERSION" not in nombres:
        raise ErrorDeActualizacion("El paquete está incompleto.")
    return nombres


def aplicar(version_esperada):
    """Baja el paquete y reemplaza los archivos de la aplicación. Devuelve la versión instalada."""
    datos, _ = cliente_api.bajar_aplicacion()
    with zipfile.ZipFile(io.BytesIO(datos)) as zip_:
        nombres = _nombres_validos(zip_)
        contenido = {nombre: zip_.read(nombre) for nombre in nombres if nombre not in SOLO_DE_LA_ESTACION}
    version = contenido["VERSION"].decode("utf-8").strip()
    if version != version_esperada:
        raise ErrorDeActualizacion(f"Se esperaba la versión {version_esperada} y llegó la {version}.")

    # Si cambian las dependencias, se instalan antes de tocar nada (si falla, queda todo como estaba)
    requisitos = contenido.get("requirements.txt")
    actuales = CARPETA / "requirements.txt"
    if requisitos is not None and (not actuales.exists() or actuales.read_bytes() != requisitos):
        temporal = CARPETA / "requirements.nuevo.txt"
        temporal.write_bytes(requisitos)
        try:
            resultado = subprocess.run([sys.executable, "-m", "pip", "install", "-q", "-r", str(temporal)],
                                       capture_output=True, text=True, timeout=300)
        finally:
            temporal.unlink(missing_ok=True)
        if resultado.returncode != 0:
            raise ErrorDeActualizacion("No se pudieron instalar las dependencias nuevas: "
                                       + (resultado.stderr.strip().splitlines() or ["sin detalle"])[-1])

    # Archivos nuevos: primero en temporales y después se reemplazan, así no queda uno a medias
    for nombre, bytes_ in contenido.items():
        (CARPETA / f"{nombre}.nuevo").write_bytes(bytes_)
    for nombre in contenido:
        os.replace(CARPETA / f"{nombre}.nuevo", CARPETA / nombre)
    # Módulos que ya no forman parte de la aplicación
    for viejo in CARPETA.glob("*.py"):
        if viejo.name not in contenido:
            viejo.unlink()
    shutil.rmtree(CARPETA / "__pycache__", ignore_errors=True)
    return version


def reiniciar():
    """Abre la aplicación de nuevo (ya actualizada) con los mismos argumentos y entorno."""
    subprocess.Popen([sys.executable, *sys.argv], cwd=str(CARPETA))


def actualizar_si_hace_falta(ventana, al_mostrar=None):
    """Si el servidor reparte otra versión, avisa, actualiza y reinicia la aplicación (devuelve True:
    quien llama tiene que cerrar la ventana). Si no hace falta o falla, devuelve False."""
    import estilos  # acá, para poder usar el resto del módulo sin Tkinter (pruebas)

    nueva = version_nueva()
    if nueva is None:
        return False
    if al_mostrar:
        al_mostrar(f"Actualizando TerminalLess a la versión {nueva}…")
    ventana.update_idletasks()
    try:
        aplicar(nueva)
    except (cliente_api.ErrorApi, ErrorDeActualizacion, OSError, zipfile.BadZipFile,
            subprocess.SubprocessError) as error:
        estilos.confirmar(ventana, "Actualización", f"No se pudo actualizar a la versión {nueva}: {error}\n\n"
                          f"Se sigue usando la versión {VERSION}. Avisá al administrador.",
                          "ACEPTAR", None, tipo="advertencia")
        return False
    estilos.confirmar(ventana, "Actualización", f"TerminalLess se actualizó a la versión {nueva}. "
                      "La aplicación se va a abrir de nuevo.", "ACEPTAR", None)
    reiniciar()
    return True
