"""Pestaña Administración: el Administrador de Servidores gestiona usuarios, dispositivos (con sus
credenciales SSH) y permisos desde la aplicación (RF 10 a 12; antes solo por consola). Desde el
2026-11-05 también los comandos de cada módulo y la apariencia de los reportes PDF.

Usa las mismas funciones que las herramientas de consola (operadores.py, dispositivos.py,
permisos.py), así las reglas son idénticas por los dos caminos. Cada acción queda en la
auditoría con el administrador y la sesión que la hicieron. Las contraseñas de los equipos se
pueden cargar pero nunca se devuelven.
"""
import base64
import binascii
from types import SimpleNamespace

from fastapi import APIRouter, Depends, HTTPException, Query, Response, status
from sqlalchemy import func, select
from sqlalchemy.orm import Session, joinedload

import auditoria
import conexion_ssh
import dispositivos
import operadores
import permisos
import personalizacion
import plataformas
from auth import sesion_de_administrador
from cifrado import cifrar
from consola import ErrorAdministracion
from database import get_db
from models import Auditoria, Dispositivo, Operador, Permiso, Sesion
from schemas import (CredencialesNuevas, DispositivoAdmin, DispositivoCambios, DispositivoNuevo, DispositivoPrueba, ResultadoPrueba, ModuloAdmin,
                     ModuloCambios, ModuloPersonalizado, PdfAdmin, PdfCambios, PermisoAdmin, RegistroAuditoria,
                     UsuarioAdmin, UsuarioCambios, UsuarioNuevo)

router = APIRouter(prefix="/admin", tags=["Administración"])


def _error(error):
    """Las reglas de administración responden con su mensaje: 404 si no existe, 409 si no se puede."""
    codigo = status.HTTP_404_NOT_FOUND if str(error).startswith("No existe") else status.HTTP_409_CONFLICT
    return HTTPException(codigo, str(error))


# --- Usuarios ---

@router.get("/usuarios", response_model=list[UsuarioAdmin], dependencies=[Depends(sesion_de_administrador)])
def listar_usuarios(db: Session = Depends(get_db)):
    return operadores.listar(db)


@router.post("/usuarios", response_model=UsuarioAdmin, status_code=status.HTTP_201_CREATED)
def crear_usuario(datos: UsuarioNuevo, sesion: Sesion = Depends(sesion_de_administrador),
                  db: Session = Depends(get_db)):
    try:
        usuario = operadores.crear(db, datos.usuario.strip(), datos.nombre.strip(), datos.contrasena,
                                   datos.es_operador, datos.es_administrador)
    except ErrorAdministracion as error:
        raise _error(error) from None
    auditoria.registrar(db, "crear usuario", usuario.usuario, operadores.roles(usuario), sesion)
    return usuario


@router.patch("/usuarios/{usuario}", response_model=UsuarioAdmin)
def modificar_usuario(usuario: str, datos: UsuarioCambios, sesion: Sesion = Depends(sesion_de_administrador),
                      db: Session = Depends(get_db)):
    try:
        cambios = operadores.modificar(db, usuario, nombre=datos.nombre, contrasena=datos.contrasena,
                                       es_operador=datos.es_operador, es_administrador=datos.es_administrador)
    except ErrorAdministracion as error:
        raise _error(error) from None
    if cambios:
        auditoria.registrar(db, "modificar usuario", usuario, "; ".join(cambios), sesion)
    return operadores.buscar(db, usuario)


@router.post("/usuarios/{usuario}/baja", response_model=UsuarioAdmin)
def dar_de_baja(usuario: str, sesion: Sesion = Depends(sesion_de_administrador), db: Session = Depends(get_db)):
    try:
        cerradas = operadores.dar_de_baja(db, usuario, quien_id=sesion.operador_id)
    except ErrorAdministracion as error:
        raise _error(error) from None
    auditoria.registrar(db, "baja de usuario", usuario, f"sesiones abiertas cerradas: {cerradas}", sesion)
    return operadores.buscar(db, usuario)


@router.post("/usuarios/{usuario}/reactivar", response_model=UsuarioAdmin)
def reactivar(usuario: str, sesion: Sesion = Depends(sesion_de_administrador), db: Session = Depends(get_db)):
    try:
        operadores.reactivar(db, usuario)
    except ErrorAdministracion as error:
        raise _error(error) from None
    auditoria.registrar(db, "reactivar usuario", usuario, None, sesion)
    return operadores.buscar(db, usuario)


@router.delete("/usuarios/{usuario}")
def eliminar(usuario: str, sesion: Sesion = Depends(sesion_de_administrador), db: Session = Depends(get_db)):
    """Elimina un usuario: lo borra si nunca usó el sistema; si tiene historial lo conserva marcado
    como eliminado (no aparece más, no puede entrar ni reactivarse)."""
    try:
        resultado = operadores.eliminar(db, usuario, quien_id=sesion.operador_id)
    except ErrorAdministracion as error:
        raise _error(error) from None
    auditoria.registrar(db, "eliminar usuario", usuario,
                        "borrado (sin historial)" if resultado == "borrado" else "eliminado; se conserva su historial",
                        sesion)
    return {"resultado": resultado}


# --- Dispositivos y credenciales SSH ---

def _a_admin(dispositivo, habilitados):
    return DispositivoAdmin(id=dispositivo.id, nombre=dispositivo.nombre, host=dispositivo.host,
                            puerto=dispositivo.puerto, fabricante=dispositivo.fabricante, tipo=dispositivo.tipo,
                            credenciales_vigentes=dispositivo.credenciales_vigentes,
                            operadores_habilitados=habilitados, creado_en=dispositivo.creado_en)


def _dispositivo(db, dispositivo_id):
    dispositivo = db.get(Dispositivo, dispositivo_id)
    if dispositivo is None or not dispositivo.activo:  # los eliminados no se administran
        raise HTTPException(status.HTTP_404_NOT_FOUND, "No existe ese dispositivo.")
    return dispositivo


def _habilitados(db, dispositivo_id):
    return db.scalar(select(func.count()).select_from(Permiso).where(Permiso.dispositivo_id == dispositivo_id))


@router.get("/dispositivos", response_model=list[DispositivoAdmin], dependencies=[Depends(sesion_de_administrador)])
def listar_dispositivos(db: Session = Depends(get_db)):
    return [_a_admin(d, habilitados) for d, habilitados in dispositivos.listar(db)]


@router.post("/dispositivos", response_model=DispositivoAdmin, status_code=status.HTTP_201_CREATED)
def crear_dispositivo(datos: DispositivoNuevo, sesion: Sesion = Depends(sesion_de_administrador),
                      db: Session = Depends(get_db)):
    try:
        dispositivo = dispositivos.crear(db, datos.nombre.strip(), datos.host.strip(), datos.puerto,
                                         datos.fabricante, datos.tipo, datos.usuario_ssh, datos.clave_ssh,
                                         datos.secret)
    except ErrorAdministracion as error:
        raise _error(error) from None
    auditoria.registrar(db, "crear dispositivo", dispositivo.nombre,
                        f"{dispositivo.host}:{dispositivo.puerto} {dispositivo.fabricante}/{dispositivo.tipo}", sesion)
    return _a_admin(dispositivo, 0)


@router.post("/dispositivos/probar", response_model=ResultadoPrueba)
def probar_dispositivo(datos: DispositivoPrueba, sesion: Sesion = Depends(sesion_de_administrador),
                       db: Session = Depends(get_db)):
    """Prueba la conexión SSH con los datos del formulario, antes de guardar (2026-11-23). Con usuario y
    contraseña vacíos usa las credenciales guardadas del equipo. No guarda nada; queda en la auditoría,
    sin credenciales."""
    plataforma = plataformas.plataforma(datos.fabricante, datos.tipo)
    if plataforma is None:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Esa combinación de fabricante y tipo no está soportada.")
    guardado = _dispositivo(db, datos.dispositivo_id) if datos.dispositivo_id is not None else None
    if datos.usuario_ssh.strip() and datos.clave_ssh:
        usuario, clave = datos.usuario_ssh.strip(), cifrar(datos.clave_ssh)
        secret = cifrar(datos.secret) if datos.secret else None
        indicadas = True
    elif guardado is not None and guardado.credenciales_vigentes:
        usuario, clave, secret = guardado.usuario_ssh, guardado.clave_ssh_cifrada, guardado.secret_cifrado
        indicadas = False
    else:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Completá usuario y contraseña SSH para probar la conexión.")
    host = datos.host.strip()
    equipo = SimpleNamespace(host=host, puerto=datos.puerto, usuario_ssh=usuario, clave_ssh_cifrada=clave,
                             secret_cifrado=secret)
    objeto = guardado.nombre if guardado is not None else host
    try:
        informacion, milisegundos = conexion_ssh.probar(equipo, plataforma)
    except conexion_ssh.ErrorConexion as error:
        # Los mensajes están escritos para el operador: acá el que prueba es el administrador
        mensaje = (str(error).replace(" Avisá al administrador para que las revise.", "")
                   .replace(" Avisá al administrador para que lo revise.", ""))
        if indicadas:
            mensaje = (mensaje.replace("las credenciales guardadas en TerminalLess", "el usuario y la contraseña indicados")
                       .replace("el enable secret guardado en TerminalLess", "el enable secret indicado"))
        auditoria.registrar(db, "probar conexión", objeto, f"{host}:{datos.puerto}: falló", sesion)
        return ResultadoPrueba(exitosa=False, mensaje=mensaje)
    auditoria.registrar(db, "probar conexión", objeto, f"{host}:{datos.puerto}: exitosa", sesion)
    return ResultadoPrueba(exitosa=True, mensaje="Conexión exitosa.", informacion=informacion,
                           tiempo_respuesta_ms=milisegundos)


@router.patch("/dispositivos/{dispositivo_id}", response_model=DispositivoAdmin)
def modificar_dispositivo(dispositivo_id: int, datos: DispositivoCambios,
                          sesion: Sesion = Depends(sesion_de_administrador), db: Session = Depends(get_db)):
    dispositivo = _dispositivo(db, dispositivo_id)
    try:
        dispositivo = dispositivos.modificar(db, dispositivo.nombre, nombre=datos.nombre, host=datos.host,
                                             puerto=datos.puerto)
    except ErrorAdministracion as error:
        raise _error(error) from None
    auditoria.registrar(db, "modificar dispositivo", dispositivo.nombre,
                        f"{dispositivo.host}:{dispositivo.puerto}", sesion)
    return _a_admin(dispositivo, _habilitados(db, dispositivo.id))


@router.put("/dispositivos/{dispositivo_id}/credenciales", response_model=DispositivoAdmin)
def cargar_credenciales(dispositivo_id: int, datos: CredencialesNuevas,
                        sesion: Sesion = Depends(sesion_de_administrador), db: Session = Depends(get_db)):
    dispositivo = _dispositivo(db, dispositivo_id)
    dispositivos.cambiar_credenciales(db, dispositivo.nombre, datos.usuario_ssh, datos.clave_ssh, datos.secret)
    auditoria.registrar(db, "cambiar credenciales", dispositivo.nombre, None, sesion)
    return _a_admin(dispositivo, _habilitados(db, dispositivo.id))


@router.delete("/dispositivos/{dispositivo_id}/credenciales", response_model=DispositivoAdmin)
def revocar_credenciales(dispositivo_id: int, sesion: Sesion = Depends(sesion_de_administrador),
                         db: Session = Depends(get_db)):
    dispositivo = _dispositivo(db, dispositivo_id)
    try:
        dispositivos.revocar_credenciales(db, dispositivo.nombre)
    except ErrorAdministracion as error:
        raise _error(error) from None
    auditoria.registrar(db, "revocar credenciales", dispositivo.nombre, None, sesion)
    return _a_admin(dispositivo, _habilitados(db, dispositivo.id))


@router.delete("/dispositivos/{dispositivo_id}")
def eliminar_dispositivo(dispositivo_id: int, sesion: Sesion = Depends(sesion_de_administrador),
                         db: Session = Depends(get_db)):
    """Saca un equipo del inventario: lo borra si nunca se usó; si tiene historial lo conserva
    marcado como eliminado (sin credenciales, sin permisos, nadie se puede conectar)."""
    dispositivo = _dispositivo(db, dispositivo_id)
    nombre, host = dispositivo.nombre, dispositivo.host
    resultado = dispositivos.eliminar(db, nombre)
    auditoria.registrar(db, "eliminar dispositivo", nombre,
                        f"{host}: " + ("borrado (sin historial)" if resultado == "borrado"
                                       else "eliminado; se conserva su historial"), sesion)
    return {"resultado": resultado}


# --- Permisos ---

@router.get("/permisos", response_model=list[PermisoAdmin], dependencies=[Depends(sesion_de_administrador)])
def listar_permisos(db: Session = Depends(get_db)):
    filas = db.execute(select(Operador.usuario, Permiso.dispositivo_id)
                       .join(Operador, Operador.id == Permiso.operador_id)).all()
    return [PermisoAdmin(usuario=usuario, dispositivo_id=dispositivo_id) for usuario, dispositivo_id in filas]


@router.put("/permisos/{usuario}/{dispositivo_id}", status_code=status.HTTP_204_NO_CONTENT)
def otorgar(usuario: str, dispositivo_id: int, sesion: Sesion = Depends(sesion_de_administrador),
            db: Session = Depends(get_db)):
    dispositivo = _dispositivo(db, dispositivo_id)
    try:
        if permisos.otorgar(db, usuario, dispositivo.nombre):
            auditoria.registrar(db, "otorgar permiso", usuario, f"dispositivo: {dispositivo.nombre}", sesion)
    except ErrorAdministracion as error:
        raise _error(error) from None


@router.delete("/permisos/{usuario}/{dispositivo_id}", status_code=status.HTTP_204_NO_CONTENT)
def quitar(usuario: str, dispositivo_id: int, sesion: Sesion = Depends(sesion_de_administrador),
           db: Session = Depends(get_db)):
    dispositivo = _dispositivo(db, dispositivo_id)
    try:
        if permisos.quitar(db, usuario, dispositivo.nombre):
            auditoria.registrar(db, "quitar permiso", usuario, f"dispositivo: {dispositivo.nombre}", sesion)
    except ErrorAdministracion as error:
        raise _error(error) from None


# --- Auditoría ---

@router.get("/auditoria", response_model=list[RegistroAuditoria], dependencies=[Depends(sesion_de_administrador)])
def listar_auditoria(limite: int = Query(300, ge=1, le=2000), db: Session = Depends(get_db)):
    return db.scalars(select(Auditoria).options(joinedload(Auditoria.administrador))
                      .order_by(Auditoria.fecha.desc(), Auditoria.id.desc()).limit(limite)).all()


# --- Módulos: comandos por fabricante + tipo + módulo (2026-11-05) ---

def _objeto_modulo(fabricante, tipo, modulo):
    datos = plataformas.fabricante(fabricante)
    nombre = datos["nombre"] if datos else fabricante
    return f"{nombre} / {plataformas.TIPOS.get(tipo, tipo)} / {plataformas.MODULOS.get(modulo, modulo)}"


def _modulo(fabricante, tipo, modulo, comandos, personalizado):
    return ModuloAdmin(fabricante=fabricante, tipo=tipo, modulo=modulo, personalizado=personalizado,
                       comandos=comandos)


@router.get("/modulos", response_model=list[ModuloPersonalizado], dependencies=[Depends(sesion_de_administrador)])
def listar_modulos_personalizados(db: Session = Depends(get_db)):
    """Los módulos que el administrador cambió (los demás están como en el catálogo)."""
    return [ModuloPersonalizado(fabricante=f, tipo=t, modulo=m) for f, t, m in personalizacion.personalizados(db)]


@router.get("/modulos/{fabricante}/{tipo}/{modulo}", response_model=ModuloAdmin,
            dependencies=[Depends(sesion_de_administrador)])
def obtener_modulo(fabricante: str, tipo: str, modulo: str, db: Session = Depends(get_db)):
    try:
        comandos, personalizado = personalizacion.vista(db, fabricante, tipo, modulo)
    except ErrorAdministracion as error:
        raise _error(error) from None
    return _modulo(fabricante, tipo, modulo, comandos, personalizado)


@router.put("/modulos/{fabricante}/{tipo}/{modulo}", response_model=ModuloAdmin)
def guardar_modulo(fabricante: str, tipo: str, modulo: str, datos: ModuloCambios,
                   sesion: Sesion = Depends(sesion_de_administrador), db: Session = Depends(get_db)):
    try:
        comandos, resumen = personalizacion.guardar(db, fabricante, tipo, modulo,
                                                    [c.model_dump() for c in datos.comandos])
    except ErrorAdministracion as error:
        raise _error(error) from None
    auditoria.registrar(db, "modificar módulo", _objeto_modulo(fabricante, tipo, modulo), resumen, sesion)
    return _modulo(fabricante, tipo, modulo, comandos, resumen != "como en el catálogo")


@router.delete("/modulos/{fabricante}/{tipo}/{modulo}", response_model=ModuloAdmin)
def restaurar_modulo(fabricante: str, tipo: str, modulo: str, sesion: Sesion = Depends(sesion_de_administrador),
                     db: Session = Depends(get_db)):
    try:
        comandos, habia = personalizacion.restaurar(db, fabricante, tipo, modulo)
    except ErrorAdministracion as error:
        raise _error(error) from None
    if habia:
        auditoria.registrar(db, "restaurar módulo", _objeto_modulo(fabricante, tipo, modulo),
                            "como en el catálogo", sesion)
    return _modulo(fabricante, tipo, modulo, comandos, False)


# --- Apariencia de los reportes PDF (2026-11-05) ---

def _pdf(version):
    if version is None:
        return PdfAdmin(titulo=None, tiene_logo=False, logo_tipo=None, fecha=None)
    return PdfAdmin(titulo=version.titulo, tiene_logo=version.logo is not None, logo_tipo=version.logo_tipo,
                    fecha=version.fecha)


@router.get("/pdf", response_model=PdfAdmin, dependencies=[Depends(sesion_de_administrador)])
def obtener_pdf(db: Session = Depends(get_db)):
    return _pdf(personalizacion.pdf_vigente(db))


@router.get("/pdf/logo", dependencies=[Depends(sesion_de_administrador)])
def obtener_logo(db: Session = Depends(get_db)):
    version = personalizacion.pdf_vigente(db)
    if version is None or version.logo is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "No hay logo cargado.")
    return Response(version.logo, media_type=f"image/{version.logo_tipo}")


@router.put("/pdf", response_model=PdfAdmin)
def guardar_pdf(datos: PdfCambios, sesion: Sesion = Depends(sesion_de_administrador), db: Session = Depends(get_db)):
    logo = None
    if datos.logo_base64:
        try:
            logo = base64.b64decode(datos.logo_base64, validate=True)
        except (binascii.Error, ValueError):
            raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, "El logo no llegó bien.") from None
    try:
        version, resumen = personalizacion.guardar_pdf(db, datos.titulo, logo, datos.quitar_logo, sesion.operador_id)
    except ErrorAdministracion as error:
        raise _error(error) from None
    auditoria.registrar(db, "personalizar PDF", "reportes PDF", resumen, sesion)
    return _pdf(version)


@router.delete("/pdf", response_model=PdfAdmin)
def restaurar_pdf(sesion: Sesion = Depends(sesion_de_administrador), db: Session = Depends(get_db)):
    version = personalizacion.restaurar_pdf(db, sesion.operador_id)
    auditoria.registrar(db, "restaurar PDF", "reportes PDF", "título y logo de TerminalLess", sesion)
    return _pdf(version)
