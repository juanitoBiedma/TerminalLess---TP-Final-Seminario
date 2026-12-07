import secrets

from fastapi import APIRouter, Depends, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from database import get_db
from models import Operador, Sesion
import auditoria
from schemas import CambioClaveRequest, LoginRequest, LoginResponse, OperadorPublico
from seguridad import HASH_FICTICIO, hashear, verificar

router = APIRouter(prefix="/auth", tags=["Autenticación"])

# Mismo mensaje para usuario inexistente y contraseña incorrecta (CP-02): no se revela cuál falló
MENSAJE_CREDENCIALES_INVALIDAS = "Usuario o contraseña inválidos"

esquema_bearer = HTTPBearer(auto_error=False)


def buscar_sesion_abierta(db: Session, token: str | None) -> Sesion | None:
    """Sesión abierta de un operador activo con ese token, o None."""
    if not token:
        return None
    sesion = db.scalar(select(Sesion).where(Sesion.token == token, Sesion.fin.is_(None)))
    return sesion if sesion is not None and sesion.operador.activo else None


def sesion_abierta(
    credenciales: HTTPAuthorizationCredentials | None = Depends(esquema_bearer),
    db: Session = Depends(get_db),
) -> Sesion:
    """Valida el token del header Authorization y devuelve la sesión abierta asociada, aunque el
    usuario todavía tenga que definir su contraseña (solo para cambiarla o cerrar sesión)."""
    sesion = buscar_sesion_abierta(db, credenciales.credentials if credenciales else None)
    if sesion is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Sesión inválida o cerrada",
            headers={"WWW-Authenticate": "Bearer"},
        )
    return sesion


MENSAJE_DEBE_CAMBIAR_CLAVE = "Tenés que definir una contraseña nueva antes de usar TerminalLess."


def sesion_actual(sesion: Sesion = Depends(sesion_abierta)) -> Sesion:
    """Como sesion_abierta, pero rechaza la sesión de un usuario que todavía tiene que definir su
    contraseña: hasta que lo haga no puede hacer nada más (2026-11-23)."""
    if sesion.operador.debe_cambiar_clave:
        raise HTTPException(status.HTTP_403_FORBIDDEN, MENSAJE_DEBE_CAMBIAR_CLAVE)
    return sesion


def sesion_de_operador(sesion: Sesion = Depends(sesion_actual)) -> Sesion:
    """Como sesion_actual, pero exige el rol de operador (conectarse, ejecutar módulos,
    historial y reportes)."""
    if not sesion.operador.es_operador:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Tu usuario no tiene el rol de operador.")
    return sesion


def sesion_de_administrador(sesion: Sesion = Depends(sesion_actual)) -> Sesion:
    """Como sesion_actual, pero exige el rol de administrador (usuarios, dispositivos, permisos)."""
    if not sesion.operador.es_administrador:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Esta acción es solo para administradores.")
    return sesion


def operador_actual(sesion: Sesion = Depends(sesion_actual)) -> Operador:
    """Dependencia para que cada endpoint sepa qué operador hizo la acción (trazabilidad)."""
    return sesion.operador


@router.post("/login", response_model=LoginResponse)
def login(datos: LoginRequest, db: Session = Depends(get_db)):
    operador = db.scalar(select(Operador).where(Operador.usuario == datos.usuario))

    if operador is not None and operador.password_hash is None:
        # Cuenta sin contraseña (administrador inicial): entra solo con la contraseña vacía y la
        # sesión queda limitada a definir una. Se verifica igual un hash para tardar lo mismo.
        verificar(datos.contrasena, HASH_FICTICIO)
        contrasena_ok = datos.contrasena == "" and operador.debe_cambiar_clave
    else:
        hash_a_verificar = operador.password_hash if operador else HASH_FICTICIO
        contrasena_ok = bool(datos.contrasena) and verificar(datos.contrasena, hash_a_verificar)

    if operador is None or not operador.activo or not contrasena_ok:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail=MENSAJE_CREDENCIALES_INVALIDAS,
        )

    sesion = Sesion(token=secrets.token_urlsafe(32), operador_id=operador.id)
    db.add(sesion)
    db.commit()

    return LoginResponse(token=sesion.token, operador=OperadorPublico.model_validate(operador))


@router.post("/cambiar-clave", response_model=OperadorPublico)
def cambiar_clave(datos: CambioClaveRequest, sesion: Sesion = Depends(sesion_abierta),
                  db: Session = Depends(get_db)):
    """El usuario define su propia contraseña. Es lo único que puede hacer (además de cerrar
    sesión) mientras debe_cambiar_clave sea True; al hacerlo, la sesión queda habilitada."""
    operador = sesion.operador
    if operador.password_hash is None:
        actual_ok = datos.actual == ""
    else:
        actual_ok = verificar(datos.actual, operador.password_hash)
    if not actual_ok:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "La contraseña actual no es correcta.")
    if operador.password_hash is not None and verificar(datos.nueva, operador.password_hash):
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "La contraseña nueva tiene que ser distinta de la actual.")
    try:
        operador.password_hash = hashear(datos.nueva)
    except ValueError as error:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, str(error)) from None
    operador.debe_cambiar_clave = False
    db.commit()
    auditoria.registrar(db, "cambiar contraseña", operador.usuario, "contraseña propia", sesion=sesion)
    return operador


@router.post("/logout")
def logout(sesion: Sesion = Depends(sesion_abierta), db: Session = Depends(get_db)):
    sesion.fin = func.now()
    db.commit()
    return {"detalle": "Sesión cerrada"}


@router.get("/operadores", response_model=list[OperadorPublico], dependencies=[Depends(sesion_actual)])
def listar_operadores(db: Session = Depends(get_db)):
    """Todos los operadores, incluidos los dados de baja (para filtrar el historial)."""
    return db.scalars(select(Operador).order_by(Operador.nombre)).all()


@router.get("/operador", response_model=OperadorPublico)
def operador_de_la_sesion(operador: Operador = Depends(operador_actual)):
    """Devuelve el operador dueño del token. Sirve para verificar que la sesión sigue abierta."""
    return operador
