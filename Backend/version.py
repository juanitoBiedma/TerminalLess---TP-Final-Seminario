"""Versión de TerminalLess (2026-11-23). La fuente es el archivo VERSION de la raíz del repositorio;
los paquetes de instalación y de actualización lo copian también adentro de esta carpeta, porque en
el servidor y en la estación esta carpeta se instala sola."""
from pathlib import Path


def _leer():
    for ruta in (Path(__file__).parent / "VERSION", Path(__file__).parent.parent / "VERSION"):
        if ruta.exists():
            return ruta.read_text(encoding="utf-8").strip()
    return "desconocida"


VERSION = _leer()
