import secrets

from fastapi import APIRouter, Depends, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from database import get_db
from models import Operador, Sesion
from schemas import LoginRequest, LoginResponse, OperadorPublico
from seguridad import HASH_FICTICIO, verificar

router = APIRouter(prefix="/auth", tags=["Autenticación"])

# Mismo mensaje para usuario inexistente y contraseña incorrecta (CP-02): no se revela cuál falló
MENSAJE_CREDENCIALES_INVALIDAS = "Usuario o contraseña inválidos"

esquema_bearer = HTTPBearer(auto_error=False)


def sesion_actual(
    credenciales: HTTPAuthorizationCredentials | None = Depends(esquema_bearer),
    db: Session = Depends(get_db),
) -> Sesion:
    """Valida el token del header Authorization y devuelve la sesión abierta asociada."""
    sesion = None
    if credenciales is not None:
        sesion = db.scalar(
            select(Sesion).where(Sesion.token == credenciales.credentials, Sesion.fin.is_(None))
        )
    if sesion is None or not sesion.operador.activo:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Sesión inválida o cerrada",
            headers={"WWW-Authenticate": "Bearer"},
        )
    return sesion


def operador_actual(sesion: Sesion = Depends(sesion_actual)) -> Operador:
    """Dependencia para que cada endpoint sepa qué operador hizo la acción (trazabilidad)."""
    return sesion.operador


@router.post("/login", response_model=LoginResponse)
def login(datos: LoginRequest, db: Session = Depends(get_db)):
    operador = db.scalar(select(Operador).where(Operador.usuario == datos.usuario))

    hash_a_verificar = operador.password_hash if operador else HASH_FICTICIO
    contrasena_ok = verificar(datos.contrasena, hash_a_verificar)

    if operador is None or not operador.activo or not contrasena_ok:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail=MENSAJE_CREDENCIALES_INVALIDAS,
        )

    sesion = Sesion(token=secrets.token_urlsafe(32), operador_id=operador.id)
    db.add(sesion)
    db.commit()

    return LoginResponse(token=sesion.token, operador=OperadorPublico.model_validate(operador))


@router.post("/logout")
def logout(sesion: Sesion = Depends(sesion_actual), db: Session = Depends(get_db)):
    sesion.fin = func.now()
    db.commit()
    return {"detalle": "Sesión cerrada"}


@router.get("/operador", response_model=OperadorPublico)
def operador_de_la_sesion(operador: Operador = Depends(operador_actual)):
    """Devuelve el operador dueño del token. Sirve para verificar que la sesión sigue abierta."""
    return operador
