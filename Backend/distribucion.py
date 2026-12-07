"""Lo que el servidor reparte a las estaciones (2026-11-23).

- El certificado público de la autoridad certificante de la instalación (ca.crt), para que el
  instalador de una estación lo baje solo en lugar de copiarlo a mano. Es público por definición:
  sirve para verificar al servidor, no para hacerse pasar por él. El instalador muestra su huella
  para compararla con la que imprimió el servidor al instalarse.
- La aplicación del operador, para la actualización automática de las estaciones: el servidor
  guarda una copia de la aplicación (/opt/terminalless/Frontend, la deja el kit al instalar o
  actualizar) y cada estación, al abrirse o al iniciar sesión, compara su versión con la de acá y,
  si es distinta, se baja este paquete y se actualiza sola. Viaja por el mismo HTTPS en el que la
  estación ya confía, así que no se puede reemplazar por otro en el camino. No lleva credenciales:
  solo el código de la aplicación, que no es secreto.
"""
import io
import os
import zipfile
from pathlib import Path

from fastapi import APIRouter, HTTPException
from fastapi.responses import Response

from version import VERSION

router = APIRouter(tags=["Distribución"])

CARPETA_CERTIFICADO = Path(__file__).parent / "certificado"
# En el servidor, /opt/terminalless/Frontend; en desarrollo, la carpeta Frontend del repositorio
CARPETA_APLICACION = Path(os.environ.get("TERMINALLESS_DIR_APLICACION")
                          or Path(__file__).resolve().parent.parent / "Frontend")
# Lo que forma la aplicación (la carpeta es plana): nunca el certificado, la dirección del servidor
# ni el lanzador, que son de cada estación
ARCHIVOS_DE_LA_APLICACION = ("*.py", "requirements.txt")
_cache = {}


@router.get("/instalacion/ca.crt")
def certificado_de_la_autoridad():
    """El ca.crt de la instalación (público), para instalar estaciones."""
    ruta = CARPETA_CERTIFICADO / "ca.crt"
    if not ruta.exists():
        raise HTTPException(404, "El servidor no tiene autoridad certificante.")
    return Response(ruta.read_bytes(), media_type="application/x-pem-file")


def version_de_la_aplicacion():
    for ruta in (CARPETA_APLICACION / "VERSION", CARPETA_APLICACION.parent / "VERSION"):
        if ruta.exists():
            return ruta.read_text(encoding="utf-8").strip()
    return VERSION


def _archivos():
    archivos = set()
    for patron in ARCHIVOS_DE_LA_APLICACION:
        archivos.update(p for p in CARPETA_APLICACION.glob(patron) if p.is_file())
    return sorted(archivos)


def _hay_aplicacion():
    if not (CARPETA_APLICACION / "App.py").exists():
        raise HTTPException(404, "Este servidor no tiene la aplicación para repartir a las estaciones.")


@router.get("/aplicacion")
def aplicacion_disponible():
    """Versión de la aplicación que reparte el servidor (la estación se compara con esta)."""
    _hay_aplicacion()
    return {"version": version_de_la_aplicacion()}


@router.get("/aplicacion/paquete")
def paquete_de_la_aplicacion():
    """La aplicación en un .zip, con su VERSION. Se arma una vez por versión y contenido."""
    _hay_aplicacion()
    archivos = _archivos()
    version = version_de_la_aplicacion()
    clave = (version, tuple((p.name, p.stat().st_mtime_ns, p.stat().st_size) for p in archivos))
    if _cache.get("clave") != clave:
        memoria = io.BytesIO()
        with zipfile.ZipFile(memoria, "w", zipfile.ZIP_DEFLATED) as zip_:
            for archivo in archivos:
                zip_.write(archivo, archivo.name)
            zip_.writestr("VERSION", version + "\n")
        _cache.update(clave=clave, datos=memoria.getvalue())
    return Response(_cache["datos"], media_type="application/zip", headers={"X-Version": version})
