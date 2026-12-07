"""PDF de un reporte, para adjuntar a un ticket o escalar el incidente (CP-13).

Un reporte junta uno o más diagnósticos de un mismo equipo, en el orden en que se ejecutaron.
Se genera en el backend con fpdf2 (ver bitácora 2026-10-03): la estación del operador no
necesita ninguna librería extra, solo descarga el archivo. El contenido sale solo de lo
guardado en la base, así que volver a descargar un reporte da el mismo documento: también el
título y el logo (2026-11-05), porque cada reporte guarda la apariencia que estaba vigente.
"""
import io

from fpdf import FPDF
from fpdf.enums import XPos, YPos

import plataformas
from config import ZONA_HORARIA

AZUL = (31, 78, 140)
GRIS = (90, 90, 90)
ROJO = (192, 28, 40)
VERDE = (46, 125, 50)
NOMBRES_ESTADO = {"exitoso": "Exitoso", "con_errores": "Con errores", "fallido": "Fallido"}
MAX_MODULOS_EN_NOMBRE = 3
SIN_DATOS = "(El equipo no devolvió datos para este comando: no hay elementos para mostrar.)"


def _texto(valor):
    """Las fuentes estándar de PDF solo cubren Latin-1: lo que no entre se reemplaza por '?'."""
    return str(valor).expandtabs(8).encode("latin-1", "replace").decode("latin-1")


def _hora(momento):
    return momento.astimezone(ZONA_HORARIA).strftime("%d/%m/%Y %H:%M:%S")


def nombre_de_archivo(equipo, momento, modulos):
    """Como en el prototipo: EQUIPO_AAAAMMDD_HHMMSS_modulo.pdf. Con varios módulos se unen con
    guiones; si son muchos, va la cantidad."""
    equipo = "".join(c if c.isalnum() or c in "-_" else "_" for c in equipo)
    fecha = momento.astimezone(ZONA_HORARIA).strftime("%Y%m%d_%H%M%S")
    unicos = list(dict.fromkeys(modulos))
    sufijo = "-".join(unicos) if len(unicos) <= MAX_MODULOS_EN_NOMBRE else f"{len(modulos)}-modulos"
    return f"{equipo}_{fecha}_{sufijo}.pdf"


class _Documento(FPDF):
    def __init__(self, pie, titulo="TerminalLess", logo=None):
        super().__init__(orientation="P", unit="mm", format="A4")
        self.pie = pie
        self.titulo = titulo
        self.logo = logo  # bytes de la imagen o None (2026-11-05: logo de la empresa)
        self.set_auto_page_break(auto=True, margin=18)
        self.set_margins(15, 15, 15)

    def header(self):
        if self.logo:
            # Arriba a la derecha, hasta 40 x 13 mm sin deformarlo; el título no se le superpone
            self.image(io.BytesIO(self.logo), x=155, y=10, w=40, h=13, keep_aspect_ratio=True)
        self.set_font("Helvetica", "B", 15)
        self.set_text_color(*AZUL)
        self.cell(135 if self.logo else 0, 8, _texto(self.titulo), new_x=XPos.LMARGIN, new_y=YPos.NEXT)
        self.set_font("Helvetica", "", 9)
        self.set_text_color(*GRIS)
        self.cell(0, 5, "Reporte de diagnóstico - Herramienta de diagnóstico para dispositivos de red",
                  new_x=XPos.LMARGIN, new_y=YPos.NEXT)
        self.set_draw_color(*AZUL)
        self.line(15, self.get_y() + 2, 195, self.get_y() + 2)
        self.ln(6)

    def footer(self):
        self.set_y(-13)
        self.set_font("Helvetica", "", 7.5)
        self.set_text_color(*GRIS)
        self.cell(0, 5, _texto(self.pie), align="L")
        self.cell(0, 5, f"Página {self.page_no()}/{{nb}}", align="R")

    def datos(self, filas, ancho_etiqueta=32, estado=None):
        """Tabla de dos columnas etiqueta / valor. La fila 'Estado' va en verde o rojo."""
        for etiqueta, valor in filas:
            self.set_font("Helvetica", "B", 9.5)
            self.set_text_color(*GRIS)
            self.cell(ancho_etiqueta, 6, _texto(etiqueta))
            es_estado = etiqueta == "Estado"
            self.set_font("Helvetica", "B" if es_estado else "", 9.5)
            self.set_text_color(*((VERDE if estado == "exitoso" else ROJO) if es_estado else (0, 0, 0)))
            self.multi_cell(0, 6, _texto(valor), new_x=XPos.LMARGIN, new_y=YPos.NEXT)


def _duracion(diagnostico):
    return f"{diagnostico.duracion_ms / 1000:.1f} s" if diagnostico.duracion_ms is not None else "-"


def generar_pdf(reporte):
    """Devuelve los bytes del PDF de un reporte guardado (con sus diagnósticos)."""
    diagnosticos = reporte.diagnosticos
    equipo = reporte.dispositivo
    plataforma = plataformas.plataforma(equipo.fabricante, equipo.tipo) or {}
    fabricante = plataformas.fabricante(equipo.fabricante) or {}
    nombres_modulos = [plataformas.MODULOS.get(d.modulo, d.modulo) for d in diagnosticos]

    apariencia = reporte.personalizacion_pdf  # la que estaba vigente al crear el reporte
    pdf = _Documento(pie=f"Reporte #{reporte.id} generado por TerminalLess el {_hora(reporte.fecha)} "
                         f"a pedido de {reporte.operador.nombre} ({reporte.operador.usuario})",
                     titulo=(apariencia.titulo if apariencia and apariencia.titulo else "TerminalLess"),
                     logo=apariencia.logo if apariencia else None)
    pdf.set_creation_date(reporte.fecha)  # así cada descarga da exactamente el mismo archivo
    pdf.alias_nb_pages()
    pdf.add_page()

    # Datos generales del reporte
    pdf.datos([
        ("Reporte", f"#{reporte.id}"),
        *([("Ticket N°", reporte.ticket)] if reporte.ticket else []),  # sin ticket, ni se menciona
        ("Generado", f"{_hora(reporte.fecha)} por {reporte.operador.nombre} ({reporte.operador.usuario})"),
        ("Equipo", f"{equipo.nombre} ({equipo.host})"),
        ("Plataforma", f"{fabricante.get('nombre', equipo.fabricante)} - "
                       f"{plataformas.TIPOS.get(equipo.tipo, equipo.tipo)} - "
                       f"{plataforma.get('sistema_operativo', '-')}"),
        ("Módulos", f"{len(diagnosticos)}: {', '.join(nombres_modulos)}"),
    ])

    # Un apartado por diagnóstico, con la salida de cada comando tal cual la devolvió el equipo
    for numero, (diagnostico, nombre_modulo) in enumerate(zip(diagnosticos, nombres_modulos), start=1):
        pdf.ln(5)
        pdf.set_draw_color(*AZUL)
        pdf.line(15, pdf.get_y(), 195, pdf.get_y())
        pdf.ln(2)
        pdf.set_font("Helvetica", "B", 12)
        pdf.set_text_color(*AZUL)
        pdf.cell(0, 7, _texto(f"{numero}. Módulo {nombre_modulo}"), new_x=XPos.LMARGIN, new_y=YPos.NEXT)
        filas = [
            ("Registro", f"#{diagnostico.id}"),
            ("Fecha y hora", _hora(diagnostico.fecha)),
            ("Operador", f"{diagnostico.operador.nombre} ({diagnostico.operador.usuario})"),
            ("Estado", NOMBRES_ESTADO.get(diagnostico.estado, diagnostico.estado)),
            ("Duración", _duracion(diagnostico)),
        ]
        if diagnostico.mensaje:
            filas.append(("Detalle", diagnostico.mensaje))
        pdf.datos(filas, estado=diagnostico.estado)

        resultados = [r for r in diagnostico.resultados or [] if r.get("disponible", True)]
        if not resultados:
            pdf.set_font("Helvetica", "I", 9.5)
            pdf.set_text_color(*GRIS)
            pdf.multi_cell(0, 5, "No se obtuvo salida del equipo.", new_x=XPos.LMARGIN, new_y=YPos.NEXT)
        for resultado in resultados:
            pdf.ln(2)
            pdf.set_font("Courier", "B", 9)
            pdf.set_text_color(*VERDE)
            pdf.multi_cell(0, 5, _texto(f">>> {resultado['comando']}"), new_x=XPos.LMARGIN, new_y=YPos.NEXT)
            if resultado["salida"].strip():
                pdf.set_font("Courier", "", 7.5)
                pdf.set_text_color(0, 0, 0)
                pdf.multi_cell(0, 3.6, _texto(resultado["salida"].rstrip()), new_x=XPos.LMARGIN, new_y=YPos.NEXT)
            else:  # p. ej. RouterOS no imprime nada si no hay elementos (sin BGP, sin reglas...)
                pdf.set_font("Helvetica", "I", 8)
                pdf.set_text_color(*GRIS)
                pdf.multi_cell(0, 4, SIN_DATOS, new_x=XPos.LMARGIN, new_y=YPos.NEXT)
            if not resultado["ok"]:
                pdf.set_font("Helvetica", "B", 8.5)
                pdf.set_text_color(*ROJO)
                pdf.multi_cell(0, 5, "El equipo devolvió un error para este comando.",
                               new_x=XPos.LMARGIN, new_y=YPos.NEXT)
    return bytes(pdf.output())
