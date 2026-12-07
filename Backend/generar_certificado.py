"""Genera los certificados para que la aplicación y el backend se comuniquen por HTTPS.

Crea, si no existe, una autoridad certificante (CA) propia de la instalación, y con ella firma el
certificado del backend para las direcciones indicadas. La aplicación del operador confía en la
CA (copia de ca.crt en Frontend/certificado/), así que si el backend cambia de dirección alcanza
con volver a generar el certificado del backend: las estaciones no se tocan.

Uso, desde la carpeta Backend/:

    ..\\venv\\Scripts\\python.exe generar_certificado.py                      (solo esta PC)
    ..\\venv\\Scripts\\python.exe generar_certificado.py 192.168.5.20 backend  (más direcciones)

    ..\\venv\\Scripts\\python.exe generar_certificado.py --renovar [DÍAS]       (renovación)

--renovar vuelve a emitir el certificado del backend, con las mismas direcciones y la misma CA,
solo si vence dentro de DÍAS (60 por defecto). En el servidor lo corre todos los días el
temporizador terminalless-certificado.timer, que después reinicia el backend: el administrador
no tiene que hacer nada y las estaciones no se tocan.

Siempre incluye localhost y 127.0.0.1. Las claves privadas (ca.key, servidor.key) no salen de
Backend/certificado/ ni se versionan. Usa la librería cryptography, que ya estaba instalada
como dependencia de Paramiko.
"""
import ipaddress
import shutil
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

from cryptography import x509
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import rsa
from cryptography.x509.oid import ExtendedKeyUsageOID, NameOID

CARPETA = Path(__file__).parent / "certificado"
CARPETA_FRONTEND = Path(__file__).parent.parent / "Frontend" / "certificado"
AHORA = datetime.now(timezone.utc)
VIGENCIA_SERVIDOR = 730   # días (2 años); la CA dura 10
MARGEN_RENOVACION = 60    # --renovar lo rehace cuando faltan menos de estos días
SIN_RENOVAR = 2           # código de salida de --renovar cuando todavía no hacía falta


def _guardar_clave(clave, ruta):
    ruta.write_bytes(clave.private_bytes(serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8,
                                         serialization.NoEncryption()))
    ruta.chmod(0o600)  # en Linux, solo el dueño la lee (en Windows no tiene efecto)


def _nombre(texto):
    return x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, texto),
                      x509.NameAttribute(NameOID.ORGANIZATION_NAME, "TerminalLess")])


def autoridad():
    """Carga la CA de la instalación o la crea la primera vez (válida 10 años)."""
    ruta_clave, ruta_cert = CARPETA / "ca.key", CARPETA / "ca.crt"
    if ruta_clave.exists() and ruta_cert.exists():
        clave = serialization.load_pem_private_key(ruta_clave.read_bytes(), password=None)
        return clave, x509.load_pem_x509_certificate(ruta_cert.read_bytes())
    clave = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    nombre = _nombre("TerminalLess - autoridad certificante local")
    certificado = (
        x509.CertificateBuilder().subject_name(nombre).issuer_name(nombre).public_key(clave.public_key())
        .serial_number(x509.random_serial_number())
        .not_valid_before(AHORA - timedelta(minutes=5)).not_valid_after(AHORA + timedelta(days=3650))
        .add_extension(x509.BasicConstraints(ca=True, path_length=0), critical=True)
        .add_extension(x509.KeyUsage(digital_signature=False, content_commitment=False, key_encipherment=False,
                                     data_encipherment=False, key_agreement=False, key_cert_sign=True,
                                     crl_sign=True, encipher_only=False, decipher_only=False), critical=True)
        .add_extension(x509.SubjectKeyIdentifier.from_public_key(clave.public_key()), critical=False)
        .sign(clave, hashes.SHA256())
    )
    _guardar_clave(clave, ruta_clave)
    ruta_cert.write_bytes(certificado.public_bytes(serialization.Encoding.PEM))
    print(f"Autoridad certificante nueva: {ruta_cert}")
    return clave, certificado


def certificado_servidor(clave_ca, cert_ca, direcciones):
    """Certificado del backend para esas direcciones (válido 2 años, nunca más que la CA)."""
    vence = min(AHORA + timedelta(days=VIGENCIA_SERVIDOR), cert_ca.not_valid_after_utc)
    alternativos = []
    for direccion in direcciones:
        try:
            alternativos.append(x509.IPAddress(ipaddress.ip_address(direccion)))
        except ValueError:
            alternativos.append(x509.DNSName(direccion))
    clave = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    certificado = (
        x509.CertificateBuilder().subject_name(_nombre("TerminalLess - backend")).issuer_name(cert_ca.subject)
        .public_key(clave.public_key()).serial_number(x509.random_serial_number())
        .not_valid_before(AHORA - timedelta(minutes=5)).not_valid_after(vence)
        .add_extension(x509.SubjectAlternativeName(alternativos), critical=False)
        .add_extension(x509.BasicConstraints(ca=False, path_length=None), critical=True)
        .add_extension(x509.ExtendedKeyUsage([ExtendedKeyUsageOID.SERVER_AUTH]), critical=False)
        .add_extension(x509.AuthorityKeyIdentifier.from_issuer_public_key(clave_ca.public_key()), critical=False)
        .sign(clave_ca, hashes.SHA256())
    )
    # Se escribe en archivos temporales y se reemplaza al final: si algo falla a mitad de camino,
    # el backend sigue teniendo un par clave/certificado que coincide
    temporal_clave, temporal_cert = CARPETA / "servidor.key.nuevo", CARPETA / "servidor.crt.nuevo"
    _guardar_clave(clave, temporal_clave)
    temporal_cert.write_bytes(certificado.public_bytes(serialization.Encoding.PEM))
    temporal_clave.replace(CARPETA / "servidor.key")
    temporal_cert.replace(CARPETA / "servidor.crt")
    return vence


def _fecha(momento):
    return momento.astimezone().strftime("%d/%m/%Y")


def renovar(margen_dias):
    """Renueva el certificado del backend si vence dentro de margen_dias, con las mismas
    direcciones y la misma CA (las estaciones no se tocan). Sale con 0 si lo renovó, con
    SIN_RENOVAR si no hacía falta y con 1 si no pudo."""
    ruta_cert, ruta_ca = CARPETA / "servidor.crt", CARPETA / "ca.crt"
    if not (ruta_cert.exists() and ruta_ca.exists() and (CARPETA / "ca.key").exists()):
        print("No hay certificado del backend o falta la autoridad certificante: no se renueva nada.")
        return 1
    actual = x509.load_pem_x509_certificate(ruta_cert.read_bytes())
    clave_ca, cert_ca = autoridad()
    if cert_ca.not_valid_after_utc - AHORA < timedelta(days=365):
        print(f"AVISO: la autoridad certificante vence el {_fecha(cert_ca.not_valid_after_utc)}. "
              "Antes de esa fecha hay que crear una nueva y llevar su ca.crt a cada estación.")
    restante = actual.not_valid_after_utc - AHORA
    if restante > timedelta(days=margen_dias):
        print(f"El certificado del backend vence el {_fecha(actual.not_valid_after_utc)} "
              f"(faltan {restante.days} días): no hace falta renovarlo.")
        return SIN_RENOVAR
    if cert_ca.not_valid_after_utc - AHORA < timedelta(days=1):
        print("La autoridad certificante está vencida: no se puede renovar el certificado del backend.")
        return 1
    san = actual.extensions.get_extension_for_class(x509.SubjectAlternativeName).value
    direcciones = [str(ip) for ip in san.get_values_for_type(x509.IPAddress)] + san.get_values_for_type(x509.DNSName)
    vence = certificado_servidor(clave_ca, cert_ca, direcciones)
    print(f"Certificado del backend renovado hasta el {_fecha(vence)} para: {', '.join(direcciones)}")
    return 0


def main():
    if len(sys.argv) > 1 and sys.argv[1] == "--renovar":
        margen = int(sys.argv[2]) if len(sys.argv) > 2 else MARGEN_RENOVACION
        sys.exit(renovar(margen))
    direcciones = list(dict.fromkeys(["localhost", "127.0.0.1", *(d for d in sys.argv[1:] if d.strip())]))
    CARPETA.mkdir(exist_ok=True)
    clave_ca, cert_ca = autoridad()
    vence = certificado_servidor(clave_ca, cert_ca, direcciones)
    CARPETA_FRONTEND.mkdir(parents=True, exist_ok=True)  # en el servidor no hay Frontend/
    shutil.copy(CARPETA / "ca.crt", CARPETA_FRONTEND / "ca.crt")
    print(f"Certificado del backend para: {', '.join(direcciones)} (vence el {_fecha(vence)}; "
          f"la autoridad certificante, el {_fecha(cert_ca.not_valid_after_utc)})")
    print(f"Copiado {CARPETA_FRONTEND / 'ca.crt'}: en cada estación de operador tiene que estar en "
          "Frontend\\certificado\\ca.crt.")


if __name__ == "__main__":
    main()
