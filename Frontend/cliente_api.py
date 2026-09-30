"""Único punto de contacto del Frontend con el backend.

Usa solo la biblioteca estándar (urllib + json) para que la estación del operador no
necesite instalar paquetes extra. Las pantallas no hablan HTTP: llaman a estas funciones
y manejan las excepciones de abajo.
"""
import json
import urllib.error
import urllib.request

URL_BACKEND = "http://127.0.0.1:8000"
TIEMPO_ESPERA = 5  # segundos

# Token de la sesión actual. Vive solo en memoria: al cerrar la app se pierde.
_token = None


class ErrorApi(Exception):
    """Cualquier problema al hablar con el backend."""


class BackendNoDisponible(ErrorApi):
    pass


class CredencialesInvalidas(ErrorApi):
    pass


class ErrorHttp(ErrorApi):
    def __init__(self, codigo, detalle):
        super().__init__(detalle)
        self.codigo = codigo


def _detalle_de_error(error):
    """Extrae el mensaje que manda FastAPI en {"detail": "..."}; si no hay, uno genérico."""
    try:
        detalle = json.loads(error.read()).get("detail")
    except (ValueError, AttributeError):
        detalle = None
    return detalle if isinstance(detalle, str) else f"El backend respondió con error {error.code}"


def _pedir(metodo, ruta, datos=None):
    cuerpo = json.dumps(datos).encode("utf-8") if datos is not None else None
    pedido = urllib.request.Request(URL_BACKEND + ruta, data=cuerpo, method=metodo)
    pedido.add_header("Accept", "application/json")
    if cuerpo is not None:
        pedido.add_header("Content-Type", "application/json")
    if _token:
        pedido.add_header("Authorization", f"Bearer {_token}")

    try:
        with urllib.request.urlopen(pedido, timeout=TIEMPO_ESPERA) as respuesta:
            contenido = respuesta.read()
    except urllib.error.HTTPError as error:  # el backend respondió, pero con 4xx/5xx
        raise ErrorHttp(error.code, _detalle_de_error(error)) from None
    except OSError as error:  # URLError, conexión rechazada, timeout
        raise BackendNoDisponible("No se pudo conectar al backend. ¿Está corriendo?") from error

    try:
        return json.loads(contenido) if contenido else None
    except ValueError:
        raise ErrorApi("El backend devolvió una respuesta inválida") from None


def health():
    return _pedir("GET", "/health")


def login(usuario, contrasena):
    """Inicia sesión y guarda el token. Devuelve los datos del operador (id, usuario, nombre)."""
    global _token
    try:
        respuesta = _pedir("POST", "/auth/login", {"usuario": usuario, "contrasena": contrasena})
    except ErrorHttp as error:
        if error.codigo == 401:
            raise CredencialesInvalidas(str(error)) from None
        raise
    _token = respuesta["token"]
    return respuesta["operador"]


def catalogo():
    """Fabricantes, tipos de dispositivo y módulos compatibles (requiere sesión iniciada)."""
    return _pedir("GET", "/catalogo")


def logout():
    """Cierra la sesión en el backend. El token local se descarta aunque el backend no responda."""
    global _token
    if _token is None:
        return
    try:
        _pedir("POST", "/auth/logout")
    finally:
        _token = None
