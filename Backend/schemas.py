from pydantic import BaseModel, ConfigDict, Field


class LoginRequest(BaseModel):
    usuario: str = Field(min_length=1, max_length=50)
    contrasena: str = Field(min_length=1, max_length=72)


class OperadorPublico(BaseModel):
    """Datos del operador que se pueden mandar al Frontend (nunca el hash)."""

    model_config = ConfigDict(from_attributes=True)

    id: int
    usuario: str
    nombre: str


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
