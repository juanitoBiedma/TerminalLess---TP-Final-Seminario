"""Ayudas del instalador de la estación en Windows (instalar_cliente.ps1), solo con la biblioteca
estándar de Python (2026-11-23):

    python herramientas_estacion.py bajar-ca https://SERVIDOR:8000 DESTINO\\ca.crt
        baja el certificado público de la autoridad certificante del servidor y muestra su huella
        SHA-256 (la misma que muestra el instalador del servidor), para compararlas
    python herramientas_estacion.py huella ARCHIVO.crt
    python herramientas_estacion.py comprobar https://SERVIDOR:8000 ca.crt
        comprueba que el backend responda con ese certificado y muestra su versión
"""
import hashlib
import json
import ssl
import sys
import urllib.request


def huella(pem):
    """Huella SHA-256 en el mismo formato que openssl (AB:CD:...)."""
    digesto = hashlib.sha256(ssl.PEM_cert_to_DER_cert(pem)).hexdigest().upper()
    return ":".join(digesto[i:i + 2] for i in range(0, len(digesto), 2))


def bajar_ca(url, destino):
    # Todavía no se confía en ningún certificado: por eso se muestra la huella para compararla
    contexto = ssl._create_unverified_context()
    with urllib.request.urlopen(url.rstrip("/") + "/instalacion/ca.crt", context=contexto, timeout=15) as respuesta:
        pem = respuesta.read().decode("ascii")
    texto_huella = huella(pem)  # también valida que sea un certificado
    with open(destino, "w", encoding="ascii", newline="\n") as archivo:
        archivo.write(pem)
    print(texto_huella)


def comprobar(url, ca):
    contexto = ssl.create_default_context(cafile=ca)
    with urllib.request.urlopen(url.rstrip("/") + "/health", context=contexto, timeout=15) as respuesta:
        print(json.load(respuesta).get("version", "desconocida"))


if __name__ == "__main__":
    try:
        if sys.argv[1] == "bajar-ca":
            bajar_ca(sys.argv[2], sys.argv[3])
        elif sys.argv[1] == "huella":
            with open(sys.argv[2], encoding="ascii") as archivo:
                print(huella(archivo.read()))
        elif sys.argv[1] == "comprobar":
            comprobar(sys.argv[2], sys.argv[3])
        else:
            sys.exit(f"Acción desconocida: {sys.argv[1]}")
    except IndexError:
        sys.exit(__doc__)
    except (OSError, ValueError, ssl.SSLError) as error:
        sys.exit(f"ERROR: {error}")
