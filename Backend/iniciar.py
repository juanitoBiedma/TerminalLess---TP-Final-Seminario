"""Arranca el backend con HTTPS.

Uso, desde la carpeta Backend/:

    ..\\venv\\Scripts\\python.exe iniciar.py                       (solo para esta PC)
    ..\\venv\\Scripts\\python.exe iniciar.py --host 0.0.0.0        (para que lleguen otras estaciones)

Necesita los certificados de generar_certificado.py. Equivale a correr uvicorn con
--ssl-keyfile y --ssl-certfile.
"""
import argparse
import sys
from pathlib import Path

import uvicorn

CARPETA = Path(__file__).parent / "certificado"


def main():
    parser = argparse.ArgumentParser(description="Arranca el backend de TerminalLess con HTTPS")
    parser.add_argument("--host", default="127.0.0.1", help="dirección donde escucha (0.0.0.0 = todas)")
    parser.add_argument("--puerto", type=int, default=8000)
    argumentos = parser.parse_args()

    clave, certificado = CARPETA / "servidor.key", CARPETA / "servidor.crt"
    if not (clave.exists() and certificado.exists()):
        sys.exit("Faltan los certificados. Generalos primero con:\n"
                 "  ..\\venv\\Scripts\\python.exe generar_certificado.py")
    uvicorn.run("main:app", host=argumentos.host, port=argumentos.puerto,
                ssl_keyfile=str(clave), ssl_certfile=str(certificado))


if __name__ == "__main__":
    main()
