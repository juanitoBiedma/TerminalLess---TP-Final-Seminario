"""Personalización del administrador (2026-11-05, cambios surgidos con el profesor).

Módulos: por cada combinación fabricante + tipo + módulo, el administrador puede desactivar
comandos del catálogo, cambiarles el orden y agregar comandos propios de solo lectura. Los
archivos de plataformas/ no se tocan (son la configuración "de fábrica"): lo que cambia se guarda
en la tabla personalizacion_modulos y se combina con el catálogo al ejecutar. Un comando nuevo
del catálogo aparece activo al final.

PDF: título y logo de la empresa en los reportes. Cada cambio es una versión nueva y cada reporte
guarda la que tenía al crearse.
"""
import io

from PIL import Image
from sqlalchemy import select

import plataformas
from consola import ErrorAdministracion
from models import PersonalizacionModulo, PersonalizacionPdf

MAX_COMANDOS = 40
MAX_LARGO_COMANDO = 200
MAX_LOGO = 1024 * 1024
MAX_LADO_LOGO = 4000
MAX_TITULO = 60


# --- Módulos ---

def _catalogo(fabricante, tipo, modulo):
    lista = plataformas.comandos(fabricante, tipo, modulo)
    if lista is None:
        raise ErrorAdministracion(f"No existe el módulo '{modulo}' para {fabricante} / {tipo}.")
    return lista


def _guardada(db, fabricante, tipo, modulo):
    return db.scalar(select(PersonalizacionModulo).where(
        PersonalizacionModulo.fabricante == fabricante, PersonalizacionModulo.tipo == tipo,
        PersonalizacionModulo.modulo == modulo))


def _combinar(catalogo, guardados):
    """Lista completa [{comando, opcional, activo, propio}] en orden de ejecución."""
    if not guardados:
        return [{**c, "activo": True, "propio": False} for c in catalogo]
    del_catalogo = {c["comando"]: c for c in catalogo}
    salida, vistos = [], set()
    for g in guardados:
        if g.get("propio"):
            salida.append({"comando": g["comando"], "opcional": bool(g.get("opcional")),
                           "activo": bool(g.get("activo", True)), "propio": True})
        elif g["comando"] in del_catalogo and g["comando"] not in vistos:  # si salió del catálogo, se va
            salida.append({**del_catalogo[g["comando"]], "activo": bool(g.get("activo", True)), "propio": False})
            vistos.add(g["comando"])
    salida += [{**c, "activo": True, "propio": False} for c in catalogo if c["comando"] not in vistos]
    return salida


def vista(db, fabricante, tipo, modulo):
    """Lo que ve el administrador: (lista completa, está personalizado)."""
    fila = _guardada(db, fabricante, tipo, modulo)
    return _combinar(_catalogo(fabricante, tipo, modulo), fila.comandos if fila else None), fila is not None


def comandos_efectivos(db, fabricante, tipo, modulo):
    """Comandos que se ejecutan ([{comando, opcional}]), o None si el módulo no es compatible."""
    catalogo = plataformas.comandos(fabricante, tipo, modulo)
    if catalogo is None:
        return None
    fila = _guardada(db, fabricante, tipo, modulo)
    if fila is None:
        return catalogo
    activos = [{"comando": c["comando"], "opcional": c["opcional"]}
               for c in _combinar(catalogo, fila.comandos) if c["activo"]]
    return activos or catalogo


def personalizados(db):
    """[(fabricante, tipo, modulo)] de los módulos que no están como en el catálogo."""
    return [(f.fabricante, f.tipo, f.modulo) for f in db.scalars(select(PersonalizacionModulo))]


def guardar(db, fabricante, tipo, modulo, comandos):
    """Guarda la lista completa que manda el administrador. Devuelve (lista, resumen del cambio).
    Reglas: todos los del catálogo tienen que estar (se desactivan, no se borran); los propios
    son de lectura, sin repetir; al menos uno activo. Si queda igual al catálogo, se borra la fila."""
    catalogo = _catalogo(fabricante, tipo, modulo)
    del_catalogo = {c["comando"]: c for c in catalogo}
    if len(comandos) > MAX_COMANDOS:
        raise ErrorAdministracion(f"Un módulo puede tener hasta {MAX_COMANDOS} comandos.")
    lista, vistos = [], set()
    for c in comandos:
        texto = " ".join(str(c.get("comando", "")).split())
        if not texto:
            raise ErrorAdministracion("Hay un comando vacío.")
        if c.get("propio") and texto in del_catalogo:
            raise ErrorAdministracion(f"'{texto}' ya es un comando del módulo: activalo en vez de agregarlo.")
        if texto.lower() in vistos:
            raise ErrorAdministracion(f"El comando '{texto}' está repetido.")
        vistos.add(texto.lower())
        if c.get("propio"):
            if len(texto) > MAX_LARGO_COMANDO:
                raise ErrorAdministracion(f"Un comando puede tener hasta {MAX_LARGO_COMANDO} caracteres.")
            motivo = plataformas.motivo_comando_no_permitido(fabricante, tipo, texto)
            if motivo:
                raise ErrorAdministracion(f"'{texto}': {motivo}")
            lista.append({"comando": texto, "opcional": bool(c.get("opcional")),
                          "activo": bool(c.get("activo", True)), "propio": True})
        else:
            if texto not in del_catalogo:
                raise ErrorAdministracion(f"'{texto}' no es un comando del catálogo de este módulo.")
            lista.append({**del_catalogo[texto], "activo": bool(c.get("activo", True)), "propio": False})
    faltan = [c for c in del_catalogo if c.lower() not in vistos]
    if faltan:
        raise ErrorAdministracion("Faltan comandos del catálogo (se pueden desactivar, no quitar): "
                                  + ", ".join(faltan))
    if not any(c["activo"] for c in lista):
        raise ErrorAdministracion("El módulo tiene que quedar con al menos un comando activo.")

    resumen = _resumen(catalogo, lista)
    fila = _guardada(db, fabricante, tipo, modulo)
    if resumen is None:                      # igual al catálogo: no hace falta guardar nada
        if fila is not None:
            db.delete(fila)
        db.commit()
        return _combinar(catalogo, None), "como en el catálogo"
    if fila is None:
        fila = PersonalizacionModulo(fabricante=fabricante, tipo=tipo, modulo=modulo, comandos=lista)
        db.add(fila)
    else:
        fila.comandos = lista
    db.commit()
    return lista, resumen


def restaurar(db, fabricante, tipo, modulo):
    """Vuelve el módulo a como está en el catálogo. Devuelve la lista y si había algo para restaurar."""
    catalogo = _catalogo(fabricante, tipo, modulo)
    fila = _guardada(db, fabricante, tipo, modulo)
    if fila is not None:
        db.delete(fila)
        db.commit()
    return _combinar(catalogo, None), fila is not None


def _resumen(catalogo, lista):
    """Texto corto para la auditoría, o None si la lista es igual al catálogo."""
    desactivados = [c["comando"] for c in lista if not c["propio"] and not c["activo"]]
    propios = [c["comando"] + ("" if c["activo"] else " (inactivo)") for c in lista if c["propio"]]
    # Sin reordenar, quedan los del catálogo en su orden y los propios al final
    esperado = [c["comando"] for c in catalogo] + [c["comando"] for c in lista if c["propio"]]
    partes = []
    if desactivados:
        partes.append("desactivados: " + ", ".join(desactivados))
    if propios:
        partes.append("propios: " + ", ".join(propios))
    if [c["comando"] for c in lista] != esperado:
        partes.append("orden cambiado")
    if not partes:
        return None
    return "; ".join(partes)[:480]


# --- PDF ---

def pdf_vigente(db):
    """La última versión de la apariencia del PDF, o None si nunca se cambió."""
    return db.scalar(select(PersonalizacionPdf).order_by(PersonalizacionPdf.id.desc()).limit(1))


def _validar_logo(datos):
    if len(datos) > MAX_LOGO:
        raise ErrorAdministracion("El logo puede pesar hasta 1 MB.")
    try:
        with Image.open(io.BytesIO(datos)) as imagen:
            formato, ancho, alto = imagen.format, imagen.width, imagen.height
            imagen.verify()
    except Exception:
        raise ErrorAdministracion("El archivo no es una imagen PNG o JPG válida.") from None
    if formato not in ("PNG", "JPEG"):
        raise ErrorAdministracion("El logo tiene que ser una imagen PNG o JPG.")
    if max(ancho, alto) > MAX_LADO_LOGO:
        raise ErrorAdministracion(f"El logo puede medir hasta {MAX_LADO_LOGO} píxeles por lado.")
    return formato.lower()


def guardar_pdf(db, titulo, logo, quitar_logo, administrador_id):
    """Nueva versión de la apariencia. titulo: texto o "" (vuelve a "TerminalLess"); logo: bytes
    nuevos o None (conserva el anterior, salvo quitar_logo). Devuelve (versión, resumen)."""
    titulo = " ".join((titulo or "").split())
    if len(titulo) > MAX_TITULO:
        raise ErrorAdministracion(f"El título puede tener hasta {MAX_TITULO} caracteres.")
    if titulo.encode("latin-1", "replace").decode("latin-1") != titulo:
        raise ErrorAdministracion("El título tiene caracteres que el PDF no puede mostrar.")
    anterior = pdf_vigente(db)
    if logo is not None:
        logo_tipo = _validar_logo(logo)
    elif quitar_logo or anterior is None:
        logo, logo_tipo = None, None
    else:
        logo, logo_tipo = anterior.logo, anterior.logo_tipo
    version = PersonalizacionPdf(titulo=titulo or None, logo=logo, logo_tipo=logo_tipo,
                                 administrador_id=administrador_id)
    db.add(version)
    db.commit()
    resumen = f"título: {titulo or 'TerminalLess'}; logo: " + (
        "nuevo" if logo is not None and (anterior is None or anterior.logo != logo) else
        "el mismo" if logo is not None else "sin logo")
    return version, resumen


def restaurar_pdf(db, administrador_id):
    """Vuelve a la apariencia de TerminalLess (una versión nueva vacía: los reportes viejos no cambian)."""
    version = PersonalizacionPdf(titulo=None, logo=None, logo_tipo=None, administrador_id=administrador_id)
    db.add(version)
    db.commit()
    return version
