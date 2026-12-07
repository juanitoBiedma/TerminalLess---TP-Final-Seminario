"""Funciones compartidas por las pantallas: trabajo en segundo plano y formato de diagnósticos."""
import threading
from datetime import datetime
from pathlib import Path
from tkinter import filedialog

import cliente_api
import estilos

ESTADOS_FINALES = {"exitoso", "con_errores", "fallido"}
NOMBRES_ESTADO = {
    "pendiente": "Pendiente",
    "en_curso": "En curso",
    "exitoso": "Exitoso",
    "con_errores": "Con errores",
    "fallido": "Fallido",
}
SEPARADOR = "═" * 72
MAX_TICKET = 40  # lo mismo que acepta el backend: entra en una línea del PDF
SIN_DATOS = "(El equipo no devolvió datos para este comando: no hay elementos para mostrar.)"


def en_segundo_plano(widget, funcion, al_terminar):
    """Corre `funcion` en otro hilo para no congelar la ventana. Al terminar llama a
    al_terminar(resultado, error) desde el hilo de Tkinter, salvo que el widget ya no exista
    (por ejemplo, si el operador cerró sesión mientras tanto)."""
    resultado = {}

    def trabajo():
        try:
            resultado["valor"] = funcion()
        except Exception as error:  # se muestra en pantalla, no se pierde
            resultado["error"] = error

    hilo = threading.Thread(target=trabajo, daemon=True)
    hilo.start()

    def revisar():
        if not widget.winfo_exists():
            return
        if hilo.is_alive():
            widget.after(100, revisar)
            return
        al_terminar(resultado.get("valor"), resultado.get("error"))

    widget.after(100, revisar)


def nombre_de_reporte(equipo, modulos):
    """Nombre sugerido, como en el prototipo: EQUIPO_AAAAMMDD_HHMMSS_modulo.pdf (con varios
    módulos se unen con guiones; si son muchos, va la cantidad)."""
    equipo = "".join(c if c.isalnum() or c in "-_" else "_" for c in equipo)
    unicos = list(dict.fromkeys(modulos))
    sufijo = "-".join(unicos) if len(unicos) <= 3 else f"{len(modulos)}-modulos"
    return f"{equipo}_{datetime.now():%Y%m%d_%H%M%S}_{sufijo}.pdf"


def _elegir_destino(widget, nombre):
    destino = filedialog.asksaveasfilename(
        parent=widget.winfo_toplevel(), title="Guardar reporte", initialfile=nombre,
        defaultextension=".pdf", filetypes=[("Reporte PDF", "*.pdf")])
    return Path(destino) if destino else None


def _guardar(destino, contenido, avisar):
    try:
        destino.write_bytes(contenido)
    except OSError as error:
        avisar(f"No se pudo guardar el archivo: {error}", True)
        return False
    return True


def exportar_reporte(widget, diagnosticos, nombre_sugerido, avisar, al_exportar):
    """Crea un reporte nuevo con esos diagnósticos y lo guarda en la PC.

    Primero pide el número de ticket (opcional, 2026-11-05) y dónde guardarlo: si el operador
    cancela, no se crea nada. Después el backend registra el reporte (queda en el historial) y
    devuelve el PDF. al_exportar(reporte_id, destino) se llama cuando el archivo ya quedó guardado.
    """
    ticket = estilos.pedir_texto(
        widget, "Exportar reporte",
        "Si el reporte va a un ticket, escribí su número y aparece en el PDF. Si no, dejalo vacío.",
        "Ticket N°", MAX_TICKET, aceptar="CONTINUAR")
    if ticket is None:
        avisar("Exportación cancelada.", False)
        return
    destino = _elegir_destino(widget, nombre_sugerido)
    if destino is None:
        avisar("Exportación cancelada.", False)
        return
    avisar("Generando el reporte...", False)

    def al_crear(resultado, error):
        if error is not None:
            avisar(f"No se pudo generar el reporte. {error}", True)
            return
        reporte_id, contenido = resultado
        if _guardar(destino, contenido, avisar):
            al_exportar(reporte_id, destino)

    en_segundo_plano(widget, lambda: cliente_api.crear_reporte(diagnosticos, ticket), al_crear)


def descargar_reporte(widget, reporte_id, avisar):
    """Vuelve a descargar un reporte del historial y pregunta dónde guardarlo."""
    avisar("Descargando el reporte...", False)

    def al_descargar(resultado, error):
        if error is not None:
            avisar(f"No se pudo descargar el reporte. {error}", True)
            return
        nombre, contenido = resultado
        destino = _elegir_destino(widget, nombre)
        if destino is None:
            avisar("Descarga cancelada.", False)
        elif _guardar(destino, contenido, avisar):
            avisar(f"Reporte guardado: {destino.name}", False)

    en_segundo_plano(widget, lambda: cliente_api.descargar_reporte(reporte_id), al_descargar)


def agrupar_en_carpetas(equipos, fabricantes):
    """Ordena equipos (dicts con fabricante, tipo y nombre) en carpetas fabricante -> tipo.

    Las carpetas salen solas de los datos de cada equipo: el operador o el administrador no
    las eligen. Fabricantes por orden alfabético, tipos en el orden del catálogo (router,
    switch, firewall) y equipos por nombre; solo aparecen las carpetas que tienen equipos.
    Devuelve [(id_fabricante, nombre, [(id_tipo, nombre, [equipos])])].
    """
    catalogo = {f["id"]: f for f in fabricantes}
    carpetas = {}
    for equipo in equipos:
        carpetas.setdefault(equipo["fabricante"], {}).setdefault(equipo["tipo"], []).append(equipo)

    resultado = []
    for id_fabricante, tipos in carpetas.items():
        fabricante = catalogo.get(id_fabricante, {"nombre": id_fabricante.capitalize(), "tipos": []})
        orden = [t["id"] for t in fabricante["tipos"]]
        nombres = {t["id"]: t["nombre"] for t in fabricante["tipos"]}
        subcarpetas = [(id_tipo, nombres.get(id_tipo, id_tipo.capitalize()),
                        sorted(lista, key=lambda e: e["nombre"].casefold()))
                       for id_tipo, lista in tipos.items()]
        subcarpetas.sort(key=lambda t: orden.index(t[0]) if t[0] in orden else len(orden))
        resultado.append((id_fabricante, fabricante["nombre"], subcarpetas))
    resultado.sort(key=lambda f: f[1].casefold())
    return resultado


def hora_local(iso, formato="%d/%m/%Y %H:%M:%S"):
    return datetime.fromisoformat(iso).astimezone().strftime(formato)


def formatear_diagnostico(diagnostico, nombre_modulo):
    """Partes (texto, etiqueta) para mostrar un diagnóstico terminado en una consola.

    La salida de cada comando se muestra tal cual la devolvió el equipo; lo que agrega
    TerminalLess (encabezado, comandos, errores, resumen) va en otros colores (CP-08).
    """
    partes = [
        (f"{SEPARADOR}\n", "titulo"),
        (f"MÓDULO {nombre_modulo.upper()} — {diagnostico['dispositivo_nombre']} — "
         f"{hora_local(diagnostico['fecha'])}\n", "titulo"),
        (f"{SEPARADOR}\n", "titulo"),
    ]
    # Los complementarios que el equipo no reconoce quedan guardados, pero no se muestran
    resultados = [r for r in diagnostico["resultados"] or [] if r.get("disponible", True)]
    for resultado in resultados:
        partes.append((f">>> {resultado['comando']}\n", "comando"))
        if resultado["salida"].strip():
            partes.append(resultado["salida"].rstrip() + "\n")
        else:  # p. ej. RouterOS no imprime nada si no hay elementos (sin BGP, sin reglas...)
            partes.append((f"{SIN_DATOS}\n", "secundario"))
        if not resultado["ok"]:
            partes.append(("✕ El equipo devolvió un error para este comando.\n", "error"))
        partes.append("\n")

    cantidad = len(resultados)
    detalle = (f"{cantidad} comando{'s' if cantidad != 1 else ''} · "
               f"{(diagnostico['duracion_ms'] or 0) / 1000:.1f} s · "
               f"registro #{diagnostico['id']} · operador {diagnostico['operador_usuario']}")
    if diagnostico["estado"] == "exitoso":
        partes.append(("✓ Diagnóstico exitoso", "exito"))
    elif diagnostico["estado"] == "con_errores":
        partes.append((f"✕ Diagnóstico con errores: {diagnostico['mensaje']}", "error"))
    elif diagnostico["estado"] == "fallido":
        partes.append((f"✕ No se pudo completar el diagnóstico.\n{diagnostico['mensaje']}", "error"))
    else:
        partes.append((f"… Diagnóstico {NOMBRES_ESTADO.get(diagnostico['estado'], diagnostico['estado']).lower()}",
                       "secundario"))
    partes.append((f"\n{detalle}\n", "secundario"))
    return partes


def formatear_reporte(reporte, nombres_modulo):
    """Partes para mostrar un reporte completo: encabezado y cada uno de sus diagnósticos."""
    modulos = ", ".join(nombres_modulo.get(m, m) for m in reporte["modulos"])
    cantidad = len(reporte["modulos"])
    partes = [
        (f"REPORTE #{reporte['id']} — {reporte['dispositivo_nombre']}"
         + (f" · Ticket N° {reporte['ticket']}" if reporte.get("ticket") else "") + "\n", "titulo"),
        (f"Generado el {hora_local(reporte['fecha'])} por {reporte['operador_nombre']} "
         f"({reporte['operador_usuario']}) · {cantidad} módulo{'s' if cantidad != 1 else ''}: "
         f"{modulos}\n\n", "secundario"),
    ]
    for diagnostico in reporte["diagnosticos"]:
        partes += formatear_diagnostico(diagnostico, nombres_modulo.get(diagnostico["modulo"],
                                                                        diagnostico["modulo"]))
        partes.append("\n")
    return partes
