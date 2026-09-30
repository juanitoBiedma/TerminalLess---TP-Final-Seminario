from contextlib import asynccontextmanager

from fastapi import FastAPI

import auth
import catalogo
from database import Base, engine


@asynccontextmanager
async def ciclo_de_vida(app: FastAPI):
    # Crea las tablas que falten al arrancar (no borra ni modifica las existentes)
    Base.metadata.create_all(bind=engine)
    yield


app = FastAPI(title="TerminalLess Backend", lifespan=ciclo_de_vida)
app.include_router(auth.router)
app.include_router(catalogo.router)


@app.get("/health")
def health():
    return {"status": "ok"}
