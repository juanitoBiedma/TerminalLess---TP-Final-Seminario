"""Único punto de contacto del Frontend con el backend.

Los pedidos HTTP usan solo la biblioteca estándar (urllib + json). La única dependencia
externa del Frontend es `websockets`, para recibir los resultados de los diagnósticos sin
tener que consultarlos (ver bitácora 2026-10-03). Las pantallas no hablan HTTP ni WebSocket:
llaman a estas funciones y manejan las excepciones de abajo.

La comunicación va por HTTPS (2026-10-04): por acá viajan la contraseña del login y, desde la
pestaña Administración, las credenciales SSH de los equipos. La aplicación confía solo en la
autoridad certificante de la instalación (certificado/ca.crt, generada en el backend con
generar_certificado.py). La dirección del backend se puede cambiar con la variable de entorno
TERMINALLESS_BACKEND (por ejemplo, https://192.168.5.20:8000) o con el archivo servidor.txt.
"""
import base64
import json
import os
import ssl
import threading
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

from websockets.exceptions import InvalidStatus, WebSocketException
from websockets.sync.client import connect



def _url_del_backend():
    """La variable TERMINALLESS_BACKEND (lanzador de Linux, TerminalLess.bat) o, si no está, el
    archivo servidor.txt que deja el instalador de Windows al lado de la aplicación (2026-11-23)."""
    if os.environ.get("TERMINALLESS_BACKEND"):
        return os.environ["TERMINALLESS_BACKEND"].strip()
    archivo = Path(__file__).parent / "servidor.txt"
    if archivo.exists() and archivo.read_text(encoding="utf-8").strip():
        return archivo.read_text(encoding="utf-8").strip()
    return "https://127.0.0.1:8000"


URL_BACKEND = _url_del_backend()
CERTIFICADO_CA = Path(__file__).parent / "certificado" / "ca.crt"
TIEMPO_ESPERA = 5  # segundos
TIEMPO_ESPERA_CONEXION = 60  # conectar a un equipo por SSH puede tardar varios segundos

# Token de la sesión actual. Vive solo en memoria: al cerrar la app se pierde.
_token = None
_contexto_tls = None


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


def _tls():
    """Contexto TLS que confía solo en la CA de la instalación (None si el backend es http)."""
    global _contexto_tls
    if not URL_BACKEND.startswith("https"):
        return None
    if _contexto_tls is None:
        if not CERTIFICADO_CA.exists():
            raise BackendNoDisponible(f"Falta el certificado del backend ({CERTIFICADO_CA}). "
                                      "Pedíselo al administrador.")
        _contexto_tls = ssl.create_default_context(cafile=str(CERTIFICADO_CA))
    return _contexto_tls


def _pedir(metodo, ruta, datos=None, tiempo_espera=TIEMPO_ESPERA, crudo=False):
    """Hace el pedido y devuelve el JSON de la respuesta. Con crudo=True devuelve
    (bytes, encabezados), para descargar archivos."""
    cuerpo = json.dumps(datos).encode("utf-8") if datos is not None else None
    pedido = urllib.request.Request(URL_BACKEND + ruta, data=cuerpo, method=metodo)
    pedido.add_header("Accept", "*/*" if crudo else "application/json")
    if cuerpo is not None:
        pedido.add_header("Content-Type", "application/json")
    if _token:
        pedido.add_header("Authorization", f"Bearer {_token}")

    try:
        with urllib.request.urlopen(pedido, timeout=tiempo_espera, context=_tls()) as respuesta:
            contenido = respuesta.read()
            encabezados = respuesta.headers
    except urllib.error.HTTPError as error:  # el backend respondió, pero con 4xx/5xx
        raise ErrorHttp(error.code, _detalle_de_error(error)) from None
    except urllib.error.URLError as error:
        if isinstance(error.reason, ssl.SSLError):  # certificado que no es el de la instalación
            raise BackendNoDisponible("No se pudo verificar la identidad del backend (certificado "
                                      "inválido). Avisá al administrador.") from error
        raise BackendNoDisponible("No se pudo conectar al backend. ¿Está corriendo?") from error
    except OSError as error:  # conexión rechazada, timeout
        raise BackendNoDisponible("No se pudo conectar al backend. ¿Está corriendo?") from error

    if crudo:
        return contenido, encabezados
    try:
        return json.loads(contenido) if contenido else None
    except ValueError:
        raise ErrorApi("El backend devolvió una respuesta inválida") from None


def health():
    return _pedir("GET", "/health")


def version_de_la_aplicacion():
    """Versión de la aplicación que reparte el servidor (actualización automática, 2026-11-23). No
    requiere sesión. Espera poco: si el servidor no responde, la aplicación sigue igual."""
    return _pedir("GET", "/aplicacion", tiempo_espera=3)["version"]


def bajar_aplicacion():
    """El paquete .zip de la aplicación que reparte el servidor: (bytes, encabezados)."""
    return _pedir("GET", "/aplicacion/paquete", tiempo_espera=60, crudo=True)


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


def conectar(fabricante, tipo, host):
    """Pide al backend que se conecte al dispositivo. Las credenciales las pone el backend.

    Devuelve los datos del dispositivo, su información básica y el tiempo de respuesta.
    Si el backend rechaza la conexión, lanza ErrorHttp con el motivo.
    """
    return _pedir("POST", "/conexiones", {"fabricante": fabricante, "tipo": tipo, "host": host},
                  tiempo_espera=TIEMPO_ESPERA_CONEXION)


def ejecutar_diagnostico(dispositivo_id, modulo):
    """Pide la ejecución de un módulo. Devuelve el diagnóstico tal como quedó registrado; el
    resultado final llega por el CanalDeResultados (o ya viene, si el backend lo terminó)."""
    return _pedir("POST", "/diagnosticos", {"dispositivo_id": dispositivo_id, "modulo": modulo},
                  tiempo_espera=TIEMPO_ESPERA_CONEXION)


def obtener_diagnostico(diagnostico_id):
    return _pedir("GET", f"/diagnosticos/{diagnostico_id}")


def _filtros_de_historial(desde, hasta, fabricante, tipo, operador, limite):
    parametros = {"limite": limite, "fabricante": fabricante, "tipo": tipo, "operador": operador,
                  "desde": desde.isoformat() if desde else None,
                  "hasta": hasta.isoformat() if hasta else None}
    return urllib.parse.urlencode({k: v for k, v in parametros.items() if v is not None})


def historial(desde=None, hasta=None, fabricante=None, tipo=None, operador=None, limite=200):
    """Diagnósticos de todos los operadores, del más nuevo al más viejo. desde/hasta son date."""
    return _pedir("GET", f"/diagnosticos?{_filtros_de_historial(desde, hasta, fabricante, tipo, operador, limite)}")


def crear_reporte(diagnosticos, ticket=None):
    """Crea un reporte con esos diagnósticos (todos del mismo equipo, en ese orden) y lo
    registra. ticket: número de ticket del operador, o None/"" si no hay. Devuelve (id del
    reporte, bytes del PDF)."""
    contenido, encabezados = _pedir("POST", "/reportes", {"diagnosticos": diagnosticos, "ticket": ticket or None},
                                    tiempo_espera=TIEMPO_ESPERA_CONEXION, crudo=True)
    return int(encabezados.get("X-Reporte-Id")), contenido


def historial_reportes(desde=None, hasta=None, fabricante=None, tipo=None, operador=None, limite=200):
    """Reportes de todos los operadores, del más nuevo al más viejo. desde/hasta son date."""
    return _pedir("GET", f"/reportes?{_filtros_de_historial(desde, hasta, fabricante, tipo, operador, limite)}")


def obtener_reporte(reporte_id):
    """Un reporte con todos sus diagnósticos."""
    return _pedir("GET", f"/reportes/{reporte_id}")


def descargar_reporte(reporte_id):
    """Vuelve a descargar un reporte ya creado. Devuelve (nombre de archivo sugerido, bytes)."""
    contenido, encabezados = _pedir("GET", f"/reportes/{reporte_id}/pdf",
                                    tiempo_espera=TIEMPO_ESPERA_CONEXION, crudo=True)
    return encabezados.get_filename() or f"reporte_{reporte_id}.pdf", contenido


def operadores():
    """Usuario y nombre de todos los operadores (para filtrar el historial)."""
    return _pedir("GET", "/auth/operadores")


# --- Equipos habilitados del operador ---

def equipos():
    """Los equipos que el administrador le habilitó al operador: [{id, nombre, fabricante, tipo,
    host}], con el nombre y la dirección del inventario. Si cambian mientras la aplicación está
    abierta, el backend avisa por el WebSocket ({"tipo": "equipos"}) y se vuelven a pedir."""
    return _pedir("GET", "/equipos")


# --- Administración (solo usuarios con el rol de administrador) ---

def usuarios():
    return _pedir("GET", "/admin/usuarios")


def crear_usuario(usuario, nombre, contrasena, es_operador, es_administrador):
    return _pedir("POST", "/admin/usuarios", {"usuario": usuario, "nombre": nombre, "contrasena": contrasena,
                                              "es_operador": es_operador, "es_administrador": es_administrador})


def modificar_usuario(usuario, **cambios):
    """cambios: nombre, contrasena, es_operador, es_administrador (los que no se pasan no se tocan)."""
    return _pedir("PATCH", f"/admin/usuarios/{urllib.parse.quote(usuario)}", cambios)


def baja_usuario(usuario):
    return _pedir("POST", f"/admin/usuarios/{urllib.parse.quote(usuario)}/baja")


def eliminar_usuario(usuario):
    """Devuelve {"resultado": "borrado"} si no tenía historial, o "eliminado" si se conserva."""
    return _pedir("DELETE", f"/admin/usuarios/{urllib.parse.quote(usuario)}")


def reactivar_usuario(usuario):
    return _pedir("POST", f"/admin/usuarios/{urllib.parse.quote(usuario)}/reactivar")


def dispositivos_admin():
    return _pedir("GET", "/admin/dispositivos")


def crear_dispositivo(nombre, host, puerto, fabricante, tipo, usuario_ssh, clave_ssh, secret=""):
    return _pedir("POST", "/admin/dispositivos", {
        "nombre": nombre, "host": host, "puerto": puerto, "fabricante": fabricante, "tipo": tipo,
        "usuario_ssh": usuario_ssh, "clave_ssh": clave_ssh, "secret": secret})


def modificar_dispositivo(dispositivo_id, nombre, host, puerto):
    return _pedir("PATCH", f"/admin/dispositivos/{dispositivo_id}", {"nombre": nombre, "host": host, "puerto": puerto})


def cargar_credenciales(dispositivo_id, usuario_ssh, clave_ssh, secret=""):
    return _pedir("PUT", f"/admin/dispositivos/{dispositivo_id}/credenciales",
                  {"usuario_ssh": usuario_ssh, "clave_ssh": clave_ssh, "secret": secret})


def revocar_credenciales(dispositivo_id):
    return _pedir("DELETE", f"/admin/dispositivos/{dispositivo_id}/credenciales")


def eliminar_dispositivo(dispositivo_id):
    """Devuelve {"resultado": "borrado"} si no tenía historial, o "eliminado" si se conserva."""
    return _pedir("DELETE", f"/admin/dispositivos/{dispositivo_id}")


def permisos():
    return _pedir("GET", "/admin/permisos")


def otorgar_permiso(usuario, dispositivo_id):
    return _pedir("PUT", f"/admin/permisos/{urllib.parse.quote(usuario)}/{dispositivo_id}")


def quitar_permiso(usuario, dispositivo_id):
    return _pedir("DELETE", f"/admin/permisos/{urllib.parse.quote(usuario)}/{dispositivo_id}")


def auditoria(limite=300):
    return _pedir("GET", f"/admin/auditoria?limite={limite}")


# --- Personalización: comandos de cada módulo y apariencia del PDF (2026-11-05) ---

def modulos_personalizados():
    """[{fabricante, tipo, modulo}] de los módulos que no están como en el catálogo."""
    return _pedir("GET", "/admin/modulos")


def modulo_admin(fabricante, tipo, modulo):
    """{..., personalizado, comandos: [{comando, opcional, activo, propio}]} en orden de ejecución."""
    return _pedir("GET", f"/admin/modulos/{fabricante}/{tipo}/{modulo}")


def guardar_modulo(fabricante, tipo, modulo, comandos):
    return _pedir("PUT", f"/admin/modulos/{fabricante}/{tipo}/{modulo}", {"comandos": comandos})


def restaurar_modulo(fabricante, tipo, modulo):
    return _pedir("DELETE", f"/admin/modulos/{fabricante}/{tipo}/{modulo}")


def apariencia_pdf():
    """{titulo, tiene_logo, logo_tipo, fecha} de la apariencia vigente de los reportes PDF."""
    return _pedir("GET", "/admin/pdf")


def logo_pdf():
    """Bytes del logo vigente."""
    contenido, _ = _pedir("GET", "/admin/pdf/logo", crudo=True)
    return contenido


def guardar_apariencia_pdf(titulo, logo=None, quitar_logo=False):
    """logo: bytes de un PNG/JPG nuevo, o None para conservar el actual."""
    return _pedir("PUT", "/admin/pdf", {"titulo": titulo, "quitar_logo": quitar_logo,
                                        "logo_base64": base64.b64encode(logo).decode("ascii") if logo else None},
                  tiempo_espera=TIEMPO_ESPERA_CONEXION)


def restaurar_apariencia_pdf():
    return _pedir("DELETE", "/admin/pdf")


class CanalDeResultados:
    """Conexión WebSocket permanente con el backend, por la que llegan los avisos de los
    diagnósticos de esta sesión y los cambios en los equipos habilitados del operador
    ({"tipo": "equipos"}). Corre en un hilo aparte y se reconecta sola si se corta.

    al_recibir(mensaje) y al_cambiar_estado(conectado) se llaman desde ese hilo: la pantalla
    tiene que pasarlos al hilo de Tkinter (por ejemplo, con una cola).
    """

    ESPERA_RECONEXION = 3  # segundos

    def __init__(self, al_recibir, al_cambiar_estado=None):
        self.al_recibir = al_recibir
        self.al_cambiar_estado = al_cambiar_estado or (lambda conectado: None)
        self._detener = threading.Event()
        self._websocket = None
        self._hilo = threading.Thread(target=self._bucle, daemon=True)

    def iniciar(self):
        self._hilo.start()

    def detener(self):
        self._detener.set()
        if self._websocket is not None:
            self._websocket.close()

    def _bucle(self):
        url = URL_BACKEND.replace("http", "ws", 1) + "/ws"
        while not self._detener.is_set():
            try:
                with connect(url, additional_headers={"Authorization": f"Bearer {_token}"},
                             open_timeout=TIEMPO_ESPERA, ssl=_tls()) as websocket:
                    self._websocket = websocket
                    self.al_cambiar_estado(True)
                    for mensaje in websocket:
                        self.al_recibir(json.loads(mensaje))
            except InvalidStatus:
                return  # el backend rechazó la sesión (cerrada o vencida): no tiene sentido reintentar
            except (OSError, WebSocketException, ValueError, ErrorApi):
                pass  # backend caído o conexión cortada: se reintenta
            finally:
                self._websocket = None
            if not self._detener.is_set():
                self.al_cambiar_estado(False)
                self._detener.wait(self.ESPERA_RECONEXION)


def probar_dispositivo(host, puerto, fabricante, tipo, usuario_ssh="", clave_ssh="", secret="", dispositivo_id=None):
    """Prueba la conexión SSH con los datos del formulario de dispositivos, sin guardar nada. Con
    usuario y contraseña vacíos, usa las credenciales guardadas del equipo (dispositivo_id)."""
    return _pedir("POST", "/admin/dispositivos/probar",
                  {"dispositivo_id": dispositivo_id, "host": host, "puerto": puerto, "fabricante": fabricante,
                   "tipo": tipo, "usuario_ssh": usuario_ssh, "clave_ssh": clave_ssh, "secret": secret},
                  tiempo_espera=TIEMPO_ESPERA_CONEXION)


def cambiar_clave(actual, nueva):
    """Define la contraseña propia (obligatorio en el primer ingreso del administrador inicial).
    Devuelve los datos actualizados del usuario."""
    return _pedir("POST", "/auth/cambiar-clave", {"actual": actual, "nueva": nueva})


def logout():
    """Cierra la sesión en el backend. El token local se descarta aunque el backend no responda."""
    global _token
    if _token is None:
        return
    try:
        _pedir("POST", "/auth/logout")
    finally:
        _token = None
