from contextlib import asynccontextmanager

from fastapi import FastAPI

import auth
import catalogo
import conexiones
import diagnosticos
import reportes
import administracion
import equipos_habilitados
import distribucion
import migraciones
from database import Base, engine
from version import VERSION


@asynccontextmanager
async def ciclo_de_vida(app: FastAPI):
    # Crea las tablas que falten al arrancar (no borra ni modifica las existentes) y suma las
    # columnas nuevas a las tablas viejas (migraciones.py)
    Base.metadata.create_all(bind=engine)
    migraciones.aplicar(engine)
    yield


app = FastAPI(title="TerminalLess Backend", version=VERSION, lifespan=ciclo_de_vida)
app.include_router(auth.router)
app.include_router(catalogo.router)
app.include_router(conexiones.router)
app.include_router(diagnosticos.router)
app.include_router(reportes.router)
app.include_router(equipos_habilitados.router)
app.include_router(administracion.router)
app.include_router(distribucion.router)


@app.get("/health")
def health():
    return {"status": "ok", "version": VERSION}
