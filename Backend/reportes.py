"""Reportes: uno o más diagnósticos de un mismo equipo, exportados en PDF (CP-13).

El operador ejecuta módulos y, cuando decide exportar, la aplicación manda la lista de
diagnósticos. Ahí se crea el reporte, queda registrado (aparece en el historial de reportes)
y se devuelve el PDF. Después se puede volver a descargar el mismo reporte desde el historial.
"""
from datetime import date

from fastapi import APIRouter, Depends, HTTPException, Query, Response, status
from sqlalchemy import select
from sqlalchemy.orm import Session, joinedload, selectinload

import generador_pdf
import personalizacion
from auth import sesion_de_operador
from database import get_db
from diagnosticos import filtrar_por_fechas
from models import Diagnostico, Dispositivo, Operador, Reporte, ReporteDiagnostico, Sesion
from schemas import ReporteDetalle, ReporteRequest, ReporteResumen

router = APIRouter(tags=["Reportes"])

ESTADOS_FINALES = ("exitoso", "con_errores", "fallido")
_RESPUESTA_PDF = {200: {"content": {"application/pdf": {}}}}


def _con_detalle(consulta):
    """Carga en una sola tanda todo lo que el reporte necesita (operadores, equipo, diagnósticos)."""
    return consulta.options(
        joinedload(Reporte.operador), joinedload(Reporte.dispositivo), joinedload(Reporte.personalizacion_pdf),
        selectinload(Reporte.items).joinedload(ReporteDiagnostico.diagnostico).options(
            joinedload(Diagnostico.operador), joinedload(Diagnostico.dispositivo)),
    )


def _buscar(db, reporte_id):
    reporte = db.scalars(_con_detalle(select(Reporte).where(Reporte.id == reporte_id))).first()
    if reporte is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "No existe ese reporte.")
    return reporte


def _pdf(reporte):
    nombre = generador_pdf.nombre_de_archivo(reporte.dispositivo.nombre, reporte.fecha, reporte.modulos)
    return Response(content=generador_pdf.generar_pdf(reporte), media_type="application/pdf",
                    headers={"Content-Disposition": f'attachment; filename="{nombre}"',
                             "X-Reporte-Id": str(reporte.id)})


@router.post("/reportes", response_class=Response, responses=_RESPUESTA_PDF)
def crear(datos: ReporteRequest, sesion: Sesion = Depends(sesion_de_operador), db: Session = Depends(get_db)):
    """Crea el reporte con los diagnósticos indicados (todos terminados y del mismo equipo),
    lo registra y devuelve el PDF. Cualquier operador puede reportar cualquier diagnóstico."""
    ids = list(dict.fromkeys(datos.diagnosticos))  # sin repetidos, respetando el orden
    encontrados = {d.id: d for d in db.scalars(select(Diagnostico).where(Diagnostico.id.in_(ids)))}
    faltantes = [i for i in ids if i not in encontrados]
    if faltantes:
        raise HTTPException(status.HTTP_404_NOT_FOUND,
                            f"No existen los diagnósticos {', '.join(map(str, faltantes))}.")
    diagnosticos = [encontrados[i] for i in ids]
    if any(d.estado not in ESTADOS_FINALES for d in diagnosticos):
        raise HTTPException(status.HTTP_409_CONFLICT, "Hay diagnósticos que todavía no terminaron.")
    if len({d.dispositivo_id for d in diagnosticos}) > 1:
        raise HTTPException(status.HTTP_409_CONFLICT, "Un reporte incluye diagnósticos de un solo equipo.")

    # El ticket que escribió el operador y la apariencia vigente del PDF quedan con el reporte
    apariencia = personalizacion.pdf_vigente(db)
    reporte = Reporte(dispositivo_id=diagnosticos[0].dispositivo_id, operador_id=sesion.operador_id,
                      sesion_id=sesion.id, formato="pdf", ticket=datos.ticket,
                      personalizacion_pdf_id=apariencia.id if apariencia else None,
                      items=[ReporteDiagnostico(diagnostico_id=d.id, orden=n)
                             for n, d in enumerate(diagnosticos, start=1)])
    db.add(reporte)
    db.commit()
    return _pdf(_buscar(db, reporte.id))


@router.get("/reportes", response_model=list[ReporteResumen], dependencies=[Depends(sesion_de_operador)])
def historial(
    desde: date | None = None,
    hasta: date | None = None,
    fabricante: str | None = None,
    tipo: str | None = None,
    operador: str | None = Query(None, description="usuario del operador que generó el reporte"),
    limite: int = Query(200, ge=1, le=1000),
    db: Session = Depends(get_db),
):
    """Reportes de todos los operadores, del más nuevo al más viejo, con los mismos filtros
    que el historial de diagnósticos."""
    consulta = (_con_detalle(select(Reporte)).join(Reporte.operador).join(Reporte.dispositivo)
                .order_by(Reporte.fecha.desc(), Reporte.id.desc()).limit(limite))
    consulta = filtrar_por_fechas(consulta, Reporte.fecha, desde, hasta)
    if fabricante:
        consulta = consulta.where(Dispositivo.fabricante == fabricante)
    if tipo:
        consulta = consulta.where(Dispositivo.tipo == tipo)
    if operador:
        consulta = consulta.where(Operador.usuario == operador)
    return db.scalars(consulta).unique().all()


@router.get("/reportes/{reporte_id}", response_model=ReporteDetalle, dependencies=[Depends(sesion_de_operador)])
def obtener(reporte_id: int, db: Session = Depends(get_db)):
    return _buscar(db, reporte_id)


@router.get("/reportes/{reporte_id}/pdf", response_class=Response, responses=_RESPUESTA_PDF,
            dependencies=[Depends(sesion_de_operador)])
def descargar(reporte_id: int, db: Session = Depends(get_db)):
    """Vuelve a descargar un reporte ya creado. Sale del contenido guardado, así que es el
    mismo documento; no crea un reporte nuevo."""
    return _pdf(_buscar(db, reporte_id))
