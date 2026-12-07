from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field, field_validator


class LoginRequest(BaseModel):
    usuario: str = Field(min_length=1, max_length=50)
    # Puede venir vacía: solo la acepta la cuenta sin contraseña del administrador inicial
    contrasena: str = Field(max_length=72)


LARGO_MINIMO_CONTRASENA = 8


class CambioClaveRequest(BaseModel):
    actual: str = Field(max_length=72)  # vacía si la cuenta todavía no tiene contraseña
    nueva: str = Field(min_length=LARGO_MINIMO_CONTRASENA, max_length=72)


class OperadorPublico(BaseModel):
    """Datos del operador que se pueden mandar al Frontend (nunca el hash)."""

    model_config = ConfigDict(from_attributes=True)

    id: int
    usuario: str
    nombre: str
    es_operador: bool
    es_administrador: bool
    debe_cambiar_clave: bool = False


class LoginResponse(BaseModel):
    token: str
    operador: OperadorPublico


class ModuloCatalogo(BaseModel):
    id: str
    nombre: str


class TipoCatalogo(BaseModel):
    id: str
    nombre: str
    sistema_operativo: str
    modulos: list[str]  # ids de los módulos compatibles con este tipo


class FabricanteCatalogo(BaseModel):
    id: str
    nombre: str
    tipos: list[TipoCatalogo]


class Catalogo(BaseModel):
    modulos: list[ModuloCatalogo]  # todos los módulos, en el orden de la grilla
    fabricantes: list[FabricanteCatalogo]


class ConexionRequest(BaseModel):
    fabricante: str
    tipo: str
    host: str = Field(min_length=1, max_length=255)  # IP o nombre del dispositivo


class DispositivoPublico(BaseModel):
    """Datos del dispositivo que ve el operador (nunca las credenciales)."""

    id: int
    nombre: str
    host: str
    fabricante: str
    tipo: str
    sistema_operativo: str


class InformacionDispositivo(BaseModel):
    hostname: str | None
    modelo: str | None
    version: str | None
    uptime: str | None


class ConexionResponse(BaseModel):
    conexion_id: int
    dispositivo: DispositivoPublico
    informacion: InformacionDispositivo
    tiempo_respuesta_ms: int


class DiagnosticoRequest(BaseModel):
    dispositivo_id: int
    modulo: str


class ResultadoComando(BaseModel):
    comando: str
    salida: str
    ok: bool
    opcional: bool = False
    # False: comando complementario que el equipo no reconoce. Se guarda, pero no se muestra
    disponible: bool = True


class DiagnosticoResumen(BaseModel):
    """Una fila del historial (sin las salidas de los comandos, que pueden ser largas)."""

    model_config = ConfigDict(from_attributes=True)

    id: int
    fecha: datetime
    operador_usuario: str
    operador_nombre: str
    dispositivo_nombre: str
    fabricante: str
    tipo: str
    modulo: str
    estado: str
    duracion_ms: int | None


class DiagnosticoDetalle(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    dispositivo_id: int
    dispositivo_nombre: str
    operador_usuario: str
    fabricante: str
    tipo: str
    modulo: str
    estado: str  # pendiente / en_curso / exitoso / con_errores / fallido
    resultados: list[ResultadoComando] | None
    mensaje: str | None
    fecha: datetime
    inicio: datetime | None
    fin: datetime | None
    duracion_ms: int | None


class ReporteRequest(BaseModel):
    """Diagnósticos de un mismo equipo que forman el reporte, en el orden en que se muestran."""

    diagnosticos: list[int] = Field(min_length=1, max_length=100)
    # Número de ticket que escribe el operador (2026-11-05). Vacío = el PDF no lo menciona. Admite
    # letras, números y signos; hasta 40 caracteres para que entre en una línea del PDF.
    ticket: str | None = Field(default=None, max_length=40)

    @field_validator("ticket")
    @classmethod
    def _ticket(cls, valor):
        if valor is None:
            return None
        valor = " ".join(valor.split())
        if any(not c.isprintable() for c in valor):
            raise ValueError("El ticket tiene caracteres no válidos.")
        if valor.encode("latin-1", "replace").decode("latin-1") != valor:
            raise ValueError("El ticket tiene caracteres que el PDF no puede mostrar.")
        return valor or None


class ReporteResumen(BaseModel):
    """Una fila del historial de reportes."""

    model_config = ConfigDict(from_attributes=True)

    id: int
    fecha: datetime
    operador_usuario: str
    operador_nombre: str
    dispositivo_id: int
    dispositivo_nombre: str
    fabricante: str
    tipo: str
    modulos: list[str]
    estado: str  # el peor de sus diagnósticos
    formato: str
    ticket: str | None = None


class ReporteDetalle(ReporteResumen):
    diagnosticos: list[DiagnosticoDetalle]


# --- Administración (pestaña Administración; solo administradores) ---

class UsuarioAdmin(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    usuario: str
    nombre: str
    activo: bool
    es_operador: bool
    es_administrador: bool
    creado_en: datetime


class UsuarioNuevo(BaseModel):
    usuario: str = Field(min_length=1, max_length=50)
    nombre: str = Field(min_length=1, max_length=100)
    contrasena: str = Field(min_length=1, max_length=72)
    es_operador: bool = True
    es_administrador: bool = False


class UsuarioCambios(BaseModel):
    """Campos en None = no se tocan."""

    nombre: str | None = Field(None, min_length=1, max_length=100)
    contrasena: str | None = Field(None, min_length=1, max_length=72)
    es_operador: bool | None = None
    es_administrador: bool | None = None


class DispositivoAdmin(BaseModel):
    """Lo que ve el administrador de un equipo: nunca las credenciales, solo si están vigentes."""

    id: int
    nombre: str
    host: str
    puerto: int
    fabricante: str
    tipo: str
    credenciales_vigentes: bool
    operadores_habilitados: int
    creado_en: datetime


class CredencialesNuevas(BaseModel):
    usuario_ssh: str = Field(min_length=1, max_length=100)
    clave_ssh: str = Field(min_length=1, max_length=200)
    secret: str = Field("", max_length=200)  # enable secret, opcional


class DispositivoNuevo(CredencialesNuevas):
    nombre: str = Field(min_length=1, max_length=100)
    host: str = Field(min_length=1, max_length=255)
    puerto: int = Field(22, ge=1, le=65535)
    fabricante: str
    tipo: str


class DispositivoPrueba(BaseModel):
    """Datos del formulario de dispositivos para probar la conexión antes de guardar (2026-11-23).
    Si usuario y contraseña vienen vacíos, se prueba con las credenciales guardadas del equipo."""

    dispositivo_id: int | None = None
    host: str = Field(min_length=1, max_length=255)
    puerto: int = Field(22, ge=1, le=65535)
    fabricante: str
    tipo: str
    usuario_ssh: str = Field("", max_length=100)
    clave_ssh: str = Field("", max_length=200)
    secret: str = Field("", max_length=200)


class ResultadoPrueba(BaseModel):
    exitosa: bool
    mensaje: str
    informacion: InformacionDispositivo | None = None
    tiempo_respuesta_ms: int | None = None


class DispositivoCambios(BaseModel):
    nombre: str | None = Field(None, min_length=1, max_length=100)
    host: str | None = Field(None, min_length=1, max_length=255)
    puerto: int | None = Field(None, ge=1, le=65535)


class PermisoAdmin(BaseModel):
    usuario: str
    dispositivo_id: int


class RegistroAuditoria(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    fecha: datetime
    administrador_usuario: str
    accion: str
    objeto: str
    detalle: str | None


# --- Equipos habilitados de cada operador (2026-11-11) ---

class EquipoHabilitado(BaseModel):
    """Lo que el operador ve de un equipo: nunca las credenciales."""
    model_config = ConfigDict(from_attributes=True)

    id: int
    nombre: str
    fabricante: str
    tipo: str
    host: str


# --- Personalización de módulos y del PDF (2026-11-05) ---

class ComandoModulo(BaseModel):
    comando: str = Field(min_length=1, max_length=200)
    opcional: bool = False   # complementario: si el equipo no lo reconoce, no es error
    activo: bool = True
    propio: bool = False     # lo agregó el administrador (los del catálogo se desactivan, no se quitan)


class ModuloAdmin(BaseModel):
    fabricante: str
    tipo: str
    modulo: str
    personalizado: bool
    comandos: list[ComandoModulo]


class ModuloCambios(BaseModel):
    comandos: list[ComandoModulo] = Field(min_length=1, max_length=40)


class ModuloPersonalizado(BaseModel):
    fabricante: str
    tipo: str
    modulo: str


class PdfAdmin(BaseModel):
    titulo: str | None       # None = "TerminalLess"
    tiene_logo: bool
    logo_tipo: str | None
    fecha: datetime | None   # de la versión vigente; None = nunca se cambió


class PdfCambios(BaseModel):
    titulo: str = Field(default="", max_length=60)
    logo_base64: str | None = Field(default=None, max_length=1_500_000)  # None = conservar el actual
    quitar_logo: bool = False
