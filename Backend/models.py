from datetime import datetime

from sqlalchemy import (Boolean, DateTime, ForeignKey, Index, Integer, LargeBinary, String, Text, UniqueConstraint,
                        func, text)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column, relationship

from database import Base


class Operador(Base):
    """Usuario de TerminalLess. Puede ser operador (ejecuta diagnósticos), administrador
    (gestiona usuarios, dispositivos y permisos) o las dos cosas (2026-10-04). La tabla conserva
    el nombre "operadores" para no migrar todas las referencias."""

    __tablename__ = "operadores"

    id: Mapped[int] = mapped_column(primary_key=True)
    usuario: Mapped[str] = mapped_column(String(50), unique=True, index=True)
    nombre: Mapped[str] = mapped_column(String(100))
    # None = sin contraseña: solo el administrador inicial que crea el instalador (2026-11-23), que
    # entra con la contraseña vacía y está obligado a definir una (debe_cambiar_clave)
    password_hash: Mapped[str | None] = mapped_column(String(100), nullable=True)
    # Mientras sea True, la sesión solo sirve para definir la contraseña nueva (o cerrar sesión)
    debe_cambiar_clave: Mapped[bool] = mapped_column(Boolean, default=False, server_default="false")
    activo: Mapped[bool] = mapped_column(Boolean, default=True)
    es_operador: Mapped[bool] = mapped_column(Boolean, default=True, server_default="true")
    es_administrador: Mapped[bool] = mapped_column(Boolean, default=False, server_default="false")
    # Eliminado (2026-10-07): ya no figura en la administración ni puede volver a entrar, pero se
    # conserva porque tiene historial (sesiones, diagnósticos, reportes) que tiene que seguir
    # diciendo quién lo hizo. Un usuario sin historial se borra de verdad.
    eliminado: Mapped[bool] = mapped_column(Boolean, default=False, server_default="false")
    creado_en: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())

    sesiones: Mapped[list["Sesion"]] = relationship(back_populates="operador")


class Sesion(Base):
    """Cada login genera una sesión: permite reconstruir quién estuvo operando y cuándo."""

    __tablename__ = "sesiones"

    id: Mapped[int] = mapped_column(primary_key=True)
    token: Mapped[str] = mapped_column(String(64), unique=True, index=True)
    operador_id: Mapped[int] = mapped_column(ForeignKey("operadores.id"))
    inicio: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    fin: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    operador: Mapped[Operador] = relationship(back_populates="sesiones")


class Dispositivo(Base):
    """Equipo de red registrado por el administrador. Las credenciales SSH se guardan cifradas
    y nunca salen del backend."""

    __tablename__ = "dispositivos"
    # Nombre y dirección no se repiten entre los equipos vigentes; uno eliminado con historial
    # no ocupa su nombre ni su IP (se puede volver a dar de alta). Migrado a mano el 2026-10-16.
    __table_args__ = (
        Index("uq_dispositivos_nombre_activo", "nombre", unique=True, postgresql_where=text("activo")),
        Index("uq_dispositivos_host_activo", "host", unique=True, postgresql_where=text("activo")),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    nombre: Mapped[str] = mapped_column(String(100))
    host: Mapped[str] = mapped_column(String(255))  # IP o nombre DNS
    puerto: Mapped[int] = mapped_column(Integer, default=22)
    fabricante: Mapped[str] = mapped_column(String(30))  # id del catálogo (plataformas)
    tipo: Mapped[str] = mapped_column(String(20))        # router / switch / firewall
    # Credenciales en None = revocadas por el administrador: el equipo sigue en el inventario
    # (y en el historial) pero el backend no puede conectarse hasta que se carguen otras.
    usuario_ssh: Mapped[str | None] = mapped_column(String(100))
    clave_ssh_cifrada: Mapped[str | None] = mapped_column(Text)
    secret_cifrado: Mapped[str | None] = mapped_column(Text)  # enable secret (Cisco), opcional

    @property
    def credenciales_vigentes(self) -> bool:
        return bool(self.usuario_ssh and self.clave_ssh_cifrada)
    # activo=False: eliminado por el administrador (2026-10-16). Se conserva porque tiene
    # historial (conexiones, diagnósticos, reportes); ya no figura en el inventario y no se le
    # puede conectar nadie. Un equipo sin historial se borra de verdad.
    activo: Mapped[bool] = mapped_column(Boolean, default=True)
    creado_en: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class Permiso(Base):
    """Qué operador puede conectarse a qué dispositivo."""

    __tablename__ = "permisos"

    operador_id: Mapped[int] = mapped_column(ForeignKey("operadores.id"), primary_key=True)
    dispositivo_id: Mapped[int] = mapped_column(ForeignKey("dispositivos.id"), primary_key=True)
    otorgado_en: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class Conexion(Base):
    """Cada intento de conexión, exitoso o no: quién, a qué equipo, cuándo y con qué resultado."""

    __tablename__ = "conexiones"

    id: Mapped[int] = mapped_column(primary_key=True)
    sesion_id: Mapped[int] = mapped_column(ForeignKey("sesiones.id"))
    operador_id: Mapped[int] = mapped_column(ForeignKey("operadores.id"))
    dispositivo_id: Mapped[int | None] = mapped_column(ForeignKey("dispositivos.id"))
    host_ingresado: Mapped[str] = mapped_column(String(255))
    fabricante: Mapped[str] = mapped_column(String(30))
    tipo: Mapped[str] = mapped_column(String(20))
    fecha: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    exitosa: Mapped[bool] = mapped_column(Boolean, default=False)
    mensaje: Mapped[str | None] = mapped_column(String(500))
    tiempo_respuesta_ms: Mapped[int | None] = mapped_column(Integer)

    dispositivo: Mapped[Dispositivo | None] = relationship()


class Diagnostico(Base):
    """Cada ejecución de un módulo de diagnóstico: quién, sobre qué equipo, cuándo y qué devolvió.

    estado: pendiente -> en_curso -> exitoso | con_errores (algún comando dio error en el
    equipo) | fallido (no se pudo completar: conexión, timeout, etc.).
    resultados: lista de {comando, salida, ok, opcional, disponible}, guardada como JSONB porque
    cada fabricante y módulo devuelve una cantidad y forma distinta de salidas. disponible=False
    es un comando complementario que el equipo no reconoce: se guarda, pero no se muestra.
    """

    __tablename__ = "diagnosticos"

    id: Mapped[int] = mapped_column(primary_key=True)
    sesion_id: Mapped[int] = mapped_column(ForeignKey("sesiones.id"))
    operador_id: Mapped[int] = mapped_column(ForeignKey("operadores.id"), index=True)
    dispositivo_id: Mapped[int] = mapped_column(ForeignKey("dispositivos.id"), index=True)
    fabricante: Mapped[str] = mapped_column(String(30), index=True)
    tipo: Mapped[str] = mapped_column(String(20), index=True)
    modulo: Mapped[str] = mapped_column(String(30))
    comandos: Mapped[list] = mapped_column(JSONB)
    estado: Mapped[str] = mapped_column(String(20), default="pendiente")
    resultados: Mapped[list | None] = mapped_column(JSONB)
    mensaje: Mapped[str | None] = mapped_column(String(500))
    fecha: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), index=True)
    inicio: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    fin: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    duracion_ms: Mapped[int | None] = mapped_column(Integer)

    operador: Mapped[Operador] = relationship()
    dispositivo: Mapped[Dispositivo] = relationship()

    @property
    def dispositivo_nombre(self) -> str:
        return self.dispositivo.nombre

    @property
    def operador_usuario(self) -> str:
        return self.operador.usuario

    @property
    def operador_nombre(self) -> str:
        return self.operador.nombre


class Reporte(Base):
    """Cada reporte exportado: uno o más diagnósticos de un mismo equipo (en el orden en que se
    ejecutaron), quién lo pidió, desde qué sesión, cuándo y en qué formato."""

    __tablename__ = "reportes"

    id: Mapped[int] = mapped_column(primary_key=True)
    dispositivo_id: Mapped[int] = mapped_column(ForeignKey("dispositivos.id"), index=True)
    operador_id: Mapped[int] = mapped_column(ForeignKey("operadores.id"))
    sesion_id: Mapped[int] = mapped_column(ForeignKey("sesiones.id"))
    formato: Mapped[str] = mapped_column(String(10))
    fecha: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), index=True)
    # 2026-11-05: número de ticket que escribe el operador al exportar (opcional) y la apariencia del
    # PDF vigente en ese momento (None = la de TerminalLess), así volver a descargarlo da el mismo archivo
    ticket: Mapped[str | None] = mapped_column(String(40))
    personalizacion_pdf_id: Mapped[int | None] = mapped_column(ForeignKey("personalizacion_pdf.id"))

    operador: Mapped[Operador] = relationship()
    dispositivo: Mapped[Dispositivo] = relationship()
    personalizacion_pdf: Mapped["PersonalizacionPdf | None"] = relationship()
    items: Mapped[list["ReporteDiagnostico"]] = relationship(
        order_by="ReporteDiagnostico.orden", cascade="all, delete-orphan")

    @property
    def diagnosticos(self) -> list[Diagnostico]:
        return [item.diagnostico for item in self.items]

    @property
    def modulos(self) -> list[str]:
        return [item.diagnostico.modulo for item in self.items]

    @property
    def estado(self) -> str:
        """El peor estado de sus diagnósticos: fallido > con_errores > exitoso."""
        estados = {d.estado for d in self.diagnosticos}
        return next((e for e in ("fallido", "con_errores") if e in estados), "exitoso")

    @property
    def dispositivo_nombre(self) -> str:
        return self.dispositivo.nombre

    @property
    def fabricante(self) -> str:
        return self.dispositivo.fabricante

    @property
    def tipo(self) -> str:
        return self.dispositivo.tipo

    @property
    def operador_usuario(self) -> str:
        return self.operador.usuario

    @property
    def operador_nombre(self) -> str:
        return self.operador.nombre


class ReporteDiagnostico(Base):
    """Qué diagnósticos incluye cada reporte y en qué orden."""

    __tablename__ = "reporte_diagnosticos"

    reporte_id: Mapped[int] = mapped_column(ForeignKey("reportes.id"), primary_key=True)
    diagnostico_id: Mapped[int] = mapped_column(ForeignKey("diagnosticos.id"), primary_key=True, index=True)
    orden: Mapped[int] = mapped_column(Integer)

    diagnostico: Mapped[Diagnostico] = relationship()


class Auditoria(Base):
    """Cada acción administrativa: quién la hizo (o si fue desde la consola del servidor),
    cuándo, sobre qué y qué cambió. Nunca guarda contraseñas."""

    __tablename__ = "auditoria"

    id: Mapped[int] = mapped_column(primary_key=True)
    fecha: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), index=True)
    administrador_id: Mapped[int | None] = mapped_column(ForeignKey("operadores.id"))  # None = consola
    sesion_id: Mapped[int | None] = mapped_column(ForeignKey("sesiones.id"))
    accion: Mapped[str] = mapped_column(String(50))
    objeto: Mapped[str] = mapped_column(String(150))
    detalle: Mapped[str | None] = mapped_column(String(500))

    administrador: Mapped[Operador | None] = relationship()

    @property
    def administrador_usuario(self) -> str:
        return self.administrador.usuario if self.administrador else "(consola del servidor)"


class PersonalizacionModulo(Base):
    """Cómo dejó el administrador un módulo en una plataforma (fabricante + tipo + módulo), 2026-11-05.

    `comandos` es la lista completa en el orden de ejecución: [{comando, opcional, activo, propio}].
    Los del catálogo (propio = False) se pueden desactivar y reordenar; los propios los agregó el
    administrador. Sin fila, el módulo es el del catálogo tal cual."""

    __tablename__ = "personalizacion_modulos"
    __table_args__ = (UniqueConstraint("fabricante", "tipo", "modulo"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    fabricante: Mapped[str] = mapped_column(String(30))
    tipo: Mapped[str] = mapped_column(String(20))
    modulo: Mapped[str] = mapped_column(String(30))
    comandos: Mapped[list] = mapped_column(JSONB)
    actualizado: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(),
                                                  onupdate=func.now())


class PersonalizacionPdf(Base):
    """Apariencia de los reportes PDF (2026-11-05): título y logo de la empresa. Cada cambio es una
    fila nueva y la vigente es la última; los reportes guardan cuál tenían al crearse."""

    __tablename__ = "personalizacion_pdf"

    id: Mapped[int] = mapped_column(primary_key=True)
    titulo: Mapped[str | None] = mapped_column(String(60))     # None = "TerminalLess"
    logo: Mapped[bytes | None] = mapped_column(LargeBinary)     # PNG o JPG; None = sin logo
    logo_tipo: Mapped[str | None] = mapped_column(String(10))  # "png" / "jpeg"
    fecha: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    administrador_id: Mapped[int | None] = mapped_column(ForeignKey("operadores.id"))
