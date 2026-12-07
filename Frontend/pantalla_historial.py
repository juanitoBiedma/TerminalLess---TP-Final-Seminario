"""Historial compartido: cualquier operador ve lo que hicieron todos (CP-10), con filtros por
fecha, fabricante, tipo de dispositivo y operador (CP-11).

Tiene dos vistas con los mismos filtros: los reportes (lo que cada operador exportó en PDF, con
uno o más módulos), que es la que se abre primero, y los diagnósticos (cada módulo ejecutado,
que se guardan solos).
"""
import tkinter as tk
from datetime import datetime
from tkinter import font as tkfont
from tkinter import ttk

import cliente_api
import estilos
from comun import (ESTADOS_FINALES, NOMBRES_ESTADO, descargar_reporte, en_segundo_plano, exportar_reporte,
                   formatear_diagnostico, formatear_reporte, hora_local, nombre_de_reporte)

TODOS = "Todos"
LIMITE = 200
DIAGNOSTICOS, REPORTES = "diagnosticos", "reportes"
COLUMNAS = (  # id, ancho relativo
    ("fecha", 14),
    ("operador", 27),
    ("equipo", 19),
    ("fabricante", 9),
    ("tipo", 8),
    ("modulo", 10),
    ("ticket", 8),
    ("estado", 10),
)
TITULOS = {  # títulos de columna que cambian según la vista
    DIAGNOSTICOS: {"fecha": "Fecha", "operador": "Operador", "modulo": "Módulo"},
    REPORTES: {"fecha": "Fecha", "operador": "Generado por", "modulo": "Módulos"},
}
TITULOS_COMUNES = {"equipo": "Equipo", "fabricante": "Fabricante", "tipo": "Tipo", "ticket": "Ticket",
                   "estado": "Estado"}


def _leer_fecha(texto, campo):
    """dd/mm/aaaa -> date. Vacío -> None. Lanza ValueError con un mensaje para el operador."""
    texto = texto.strip()
    if not texto:
        return None
    try:
        return datetime.strptime(texto, "%d/%m/%Y").date()
    except ValueError:
        raise ValueError(f"La fecha '{campo}' tiene que tener el formato dd/mm/aaaa.") from None


class VistaHistorial(tk.Frame):
    def __init__(self, padre, catalogo, al_repetir=None):
        super().__init__(padre, bg=estilos.FONDO)
        # «Repetir» un diagnóstico (2026-11-23): lo hace la pantalla de conexión; devuelve None si
        # arrancó o el motivo por el que no se pudo. Solo para usuarios con el rol de operador.
        self.al_repetir = al_repetir
        self.nombres_fabricante = {f["id"]: f["nombre"] for f in catalogo["fabricantes"]}
        self.nombres_tipo = {t["id"]: t["nombre"] for f in catalogo["fabricantes"] for t in f["tipos"]}
        self.nombres_modulo = {m["id"]: m["nombre"] for m in catalogo["modulos"]}
        self.operadores = []      # [(usuario, nombre)] para el filtro
        self.vista = REPORTES  # se abre en reportes (pedido de Juan, 2026-10-04)
        self.filas = {}           # id de fila de la tabla -> id de diagnóstico o de reporte
        self.mostrado = None      # lo que se ve en el detalle y se puede exportar: dict o None
        self._buscando = False

        self.columnconfigure(1, weight=1)
        self.rowconfigure(0, weight=1, uniform="filas")
        self.rowconfigure(1, weight=1, uniform="filas")
        self._armar_filtros()
        self._armar_tabla()
        self._armar_detalle()
        self._pintar_vista()

    # --- Armado ---

    def _armar_filtros(self):
        panel = estilos.panel(self)
        panel.grid(row=0, column=0, rowspan=2, sticky="nsew", padx=(0, 14))
        estilos.titulo_seccion(panel, "Filtros").pack(fill="x")
        # Desplazable: si la ventana es baja, los botones no se cortan (se llega con la barra)
        contenedor = estilos.Desplazable(panel)
        contenedor.pack(fill="both", expand=True)
        formulario = tk.Frame(contenedor.interior, bg=estilos.PANEL)
        formulario.pack(fill="x", padx=14, pady=(12, 14))

        self.var_desde, self.var_hasta = tk.StringVar(), tk.StringVar()
        for etiqueta, variable in (("Desde (dd/mm/aaaa)", self.var_desde),
                                   ("Hasta (dd/mm/aaaa)", self.var_hasta)):
            estilos.etiqueta(formulario, etiqueta).pack(fill="x")
            campo = estilos.campo(formulario, variable, width=24)
            campo.pack(fill="x", ipady=5, pady=(4, 10))
            campo.bind("<Return>", lambda _e: self.buscar())

        self.combos = {}
        for clave, etiqueta, valores in (
            ("fabricante", "Fabricante", [TODOS, *self.nombres_fabricante.values()]),
            ("tipo", "Tipo de dispositivo", [TODOS, *dict.fromkeys(self.nombres_tipo.values())]),
            ("operador", "Operador", [TODOS]),
        ):
            estilos.etiqueta(formulario, etiqueta).pack(fill="x")
            combo = estilos.desplegable(formulario)
            combo.config(values=valores, state="readonly")
            combo.set(TODOS)
            combo.pack(fill="x", pady=(4, 10))
            self.combos[clave] = combo

        botones = tk.Frame(formulario, bg=estilos.PANEL)
        botones.pack(fill="x", pady=(4, 0))
        botones.columnconfigure((0, 1), weight=1, uniform="botones")
        self.boton_buscar = estilos.boton_primario(botones, "BUSCAR", self.buscar)
        self.boton_buscar.grid(row=0, column=0, sticky="ew", padx=(0, 4))
        estilos.boton_secundario(botones, "LIMPIAR", self.limpiar_filtros).grid(
            row=0, column=1, sticky="ew", padx=(4, 0))

        self.var_error = tk.StringVar()
        aviso = tk.Label(formulario, textvariable=self.var_error, bg=estilos.PANEL, fg=estilos.ERROR,
                         font=estilos.FUENTE_CHICA, anchor="w", justify="left", width=1)
        aviso.pack(fill="x", pady=(10, 0))
        aviso.bind("<Configure>", lambda e: aviso.config(wraplength=e.width))

    def _armar_tabla(self):
        panel = estilos.panel(self)
        panel.grid(row=0, column=1, sticky="nsew", pady=(0, 14))
        encabezado = tk.Frame(panel, bg=estilos.PANEL)
        encabezado.pack(fill="x", padx=14, pady=(10, 8))
        tk.Label(encabezado, text="HISTORIAL:", bg=estilos.PANEL, fg=estilos.TITULO_SECCION,
                 font=estilos.FUENTE_TITULO_SECCION).pack(side="left")
        self.selector = {}
        for vista, texto in ((REPORTES, "REPORTES"), (DIAGNOSTICOS, "DIAGNÓSTICOS")):
            opcion = tk.Label(encabezado, text=texto, bg=estilos.PANEL, font=estilos.FUENTE_TITULO_SECCION,
                              padx=8, cursor="hand2")
            opcion.pack(side="left")
            opcion.bind("<Button-1>", lambda _e, v=vista: self.cambiar_vista(v))
            self.selector[vista] = opcion
        self.var_cantidad = tk.StringVar()
        tk.Label(encabezado, textvariable=self.var_cantidad, bg=estilos.PANEL,
                 fg=estilos.TEXTO_SECUNDARIO, font=estilos.FUENTE_CHICA).pack(side="right")
        tk.Frame(panel, bg=estilos.BORDE, height=1).pack(fill="x")

        marco = tk.Frame(panel, bg=estilos.CAMPO)
        marco.pack(fill="both", expand=True, padx=14, pady=14)
        self.tabla = ttk.Treeview(marco, columns=[c[0] for c in COLUMNAS], show="headings",
                                  selectmode="browse", height=4)
        # La fecha nunca se corta (con la columna Ticket, desde el 05/11, quedaba justa con zoom de Windows)
        ancho_fecha = tkfont.Font(font=estilos.FUENTE_NORMAL).measure("00/00/0000 00:00") + 16
        for clave, ancho in COLUMNAS:
            self.tabla.column(clave, width=max(ancho * 10, ancho_fecha) if clave == "fecha" else ancho * 10,
                              minwidth=ancho_fecha if clave == "fecha" else 60, anchor="w",
                              stretch=clave != "fecha")
        self.tabla.tag_configure("error", foreground=estilos.ERROR)
        barra = ttk.Scrollbar(marco, orient="vertical", command=self.tabla.yview)
        self.tabla.configure(yscrollcommand=barra.set)
        self.tabla.pack(side="left", fill="both", expand=True)
        barra.pack(side="right", fill="y")
        self.tabla.bind("<<TreeviewSelect>>", self._al_seleccionar)

    def _armar_detalle(self):
        panel = estilos.panel(self)
        panel.grid(row=1, column=1, sticky="nsew")
        encabezado = tk.Frame(panel, bg=estilos.PANEL)
        encabezado.pack(fill="x", padx=14, pady=(10, 8))
        self.var_titulo_detalle = tk.StringVar()
        titulo = tk.Label(encabezado, textvariable=self.var_titulo_detalle, bg=estilos.PANEL,
                          fg=estilos.TITULO_SECCION, font=estilos.FUENTE_TITULO_SECCION)
        botones = estilos.FilaAdaptable(encabezado, alinear="e")
        self.boton_repetir = estilos.boton_secundario(botones, "↻  REPETIR", self.repetir)
        self.boton_repetir.config(state="disabled")
        self.boton_pdf = estilos.boton_secundario(botones, "EXPORTAR PDF", self.exportar)
        self.boton_pdf.config(state="disabled")
        if self.al_repetir is not None:
            botones.agregar(self.boton_repetir)
        botones.agregar(self.boton_pdf)
        estilos.encabezado_adaptable(encabezado, titulo, botones)
        tk.Frame(panel, bg=estilos.BORDE, height=1).pack(fill="x")
        # Avisos (descargando, guardado...) en su propia línea: al lado del botón se cortaban
        self.var_aviso = tk.StringVar()
        self.etiqueta_aviso = tk.Label(panel, textvariable=self.var_aviso, bg=estilos.PANEL,
                                       fg=estilos.TEXTO_SECUNDARIO, font=estilos.FUENTE_CHICA, anchor="e")
        self.etiqueta_aviso.pack(fill="x", padx=14, pady=(4, 0))
        marco, self.consola = estilos.consola(panel)
        marco.pack(fill="both", expand=True, padx=14, pady=14)

    # --- Lógica ---

    def _pintar_vista(self):
        """Selector, títulos de columnas, botón y detalle según la vista elegida."""
        for vista, opcion in self.selector.items():
            opcion.config(fg=estilos.TEXTO if vista == self.vista else estilos.TEXTO_SECUNDARIO,
                          font=(*estilos.FUENTE_TITULO_SECCION[:2], "bold underline")
                          if vista == self.vista else estilos.FUENTE_TITULO_SECCION)
        titulos = {**TITULOS_COMUNES, **TITULOS[self.vista]}
        for clave, _ancho in COLUMNAS:
            self.tabla.heading(clave, text=titulos[clave], anchor="w")
        es_reporte = self.vista == REPORTES
        # El ticket es del reporte: en la vista Diagnósticos la columna no se muestra
        self.tabla.config(displaycolumns=[c for c, _ in COLUMNAS if es_reporte or c != "ticket"])
        self.boton_pdf.config(text="DESCARGAR PDF" if es_reporte else "EXPORTAR PDF")
        self.var_titulo_detalle.set("DETALLE DEL REPORTE" if es_reporte else "DETALLE DEL DIAGNÓSTICO")
        self._fijar_mostrado(None)
        estilos.escribir_consola(self.consola, (
            "Elegí un reporte de la tabla para ver su contenido." if es_reporte
            else "Elegí un diagnóstico de la tabla para ver el detalle.", "secundario"))

    def cambiar_vista(self, vista):
        if vista == self.vista or self._buscando:
            return
        self.vista = vista
        self.tabla.delete(*self.tabla.get_children())
        self.filas = {}
        self.var_cantidad.set("")
        self._pintar_vista()
        self.buscar()

    def _cargar_operadores(self):
        def al_terminar(operadores, error):
            if error is None:
                self.operadores = [(o["usuario"], o["nombre"]) for o in operadores]
                elegido = self.combos["operador"].get()
                self.combos["operador"].config(
                    values=[TODOS, *(f"{nombre} ({usuario})" for usuario, nombre in self.operadores)])
                self.combos["operador"].set(elegido)
        en_segundo_plano(self, cliente_api.operadores, al_terminar)

    def _filtros(self):
        filtros = {
            "desde": _leer_fecha(self.var_desde.get(), "desde"),
            "hasta": _leer_fecha(self.var_hasta.get(), "hasta"),
        }
        if filtros["desde"] and filtros["hasta"] and filtros["desde"] > filtros["hasta"]:
            raise ValueError("La fecha 'desde' no puede ser posterior a la fecha 'hasta'.")
        por_nombre = {
            "fabricante": {v: k for k, v in self.nombres_fabricante.items()},
            "tipo": {v: k for k, v in self.nombres_tipo.items()},
        }
        for clave, inverso in por_nombre.items():
            filtros[clave] = inverso.get(self.combos[clave].get())
        elegido = self.combos["operador"].current() - 1  # 0 es "Todos"
        filtros["operador"] = self.operadores[elegido][0] if elegido >= 0 else None
        return filtros

    def buscar(self):
        if self._buscando:
            return
        if not self.operadores:
            self._cargar_operadores()
        try:
            filtros = self._filtros()
        except ValueError as error:
            self.var_error.set(str(error))
            return
        self.var_error.set("")
        self._buscando = True
        self.boton_buscar.config(state="disabled", text="BUSCANDO...")
        consulta = cliente_api.historial_reportes if self.vista == REPORTES else cliente_api.historial
        vista = self.vista
        en_segundo_plano(self, lambda: consulta(limite=LIMITE, **filtros),
                         lambda filas, error: self._mostrar(vista, filas, error))

    def _modulos(self, ids):
        nombres = [self.nombres_modulo.get(m, m) for m in ids]
        return ", ".join(nombres) if len(nombres) <= 2 else f"{len(nombres)}: {', '.join(nombres)}"

    def _mostrar(self, vista, filas, error):
        self._buscando = False
        self.boton_buscar.config(state="normal", text="BUSCAR")
        if vista != self.vista:
            return  # llegó tarde: el operador ya cambió de vista
        if error is not None:
            self.var_error.set(f"No se pudo consultar el historial. {error}")
            return
        self.tabla.delete(*self.tabla.get_children())
        self.filas = {}
        for f in filas:
            modulo = self._modulos(f["modulos"]) if vista == REPORTES else self.nombres_modulo.get(
                f["modulo"], f["modulo"])
            fila = self.tabla.insert("", "end", tags=("error",) if f["estado"] in ("con_errores", "fallido") else (),
                                     values=(
                hora_local(f["fecha"], "%d/%m/%Y %H:%M"),
                f"{f['operador_nombre']} ({f['operador_usuario']})",
                f["dispositivo_nombre"],
                self.nombres_fabricante.get(f["fabricante"], f["fabricante"]),
                self.nombres_tipo.get(f["tipo"], f["tipo"]),
                modulo,
                f.get("ticket") or "",
                NOMBRES_ESTADO.get(f["estado"], f["estado"]),
            ))
            self.filas[fila] = f["id"]
        cantidad = len(filas)
        palabra = "reporte" if vista == REPORTES else "diagnóstico"
        if cantidad >= LIMITE:
            self.var_cantidad.set(f"Mostrando los {LIMITE} más recientes: ajustá los filtros para ver otros")
        else:
            self.var_cantidad.set(f"{cantidad} {palabra}{'s' if cantidad != 1 else ''}")
        if not filas:
            estilos.escribir_consola(self.consola, (f"No hay {palabra}s que cumplan los filtros.", "secundario"))

    def _fijar_mostrado(self, elemento):
        self.mostrado = elemento
        self.boton_pdf.config(state="normal" if elemento else "disabled")
        repetible = elemento is not None and self.vista != REPORTES and self.al_repetir is not None
        self.boton_repetir.config(state="normal" if repetible else "disabled")
        self.var_aviso.set("")

    def repetir(self):
        """Vuelve a ejecutar el mismo módulo sobre el mismo equipo, desde la pantalla de conexión
        (por ejemplo, para comparar el antes y el después de un cambio)."""
        if not self.mostrado or self.vista == REPORTES or self.al_repetir is None:
            return
        motivo = self.al_repetir(self.mostrado)
        if motivo:
            self._avisar(motivo, True)

    def _avisar(self, texto, es_error):
        self.var_aviso.set(texto)
        self.etiqueta_aviso.config(fg=estilos.ERROR if es_error else estilos.TEXTO_SECUNDARIO)

    def exportar(self):
        if not self.mostrado:
            return
        if self.vista == REPORTES:
            descargar_reporte(self, self.mostrado["id"], self._avisar)
        else:
            # Un diagnóstico del historial se exporta como un reporte de un solo módulo
            diagnostico = self.mostrado
            exportar_reporte(self, [diagnostico["id"]],
                             nombre_de_reporte(diagnostico["dispositivo_nombre"], [diagnostico["modulo"]]),
                             self._avisar,
                             lambda reporte_id, destino: self._avisar(
                                 f"Reporte #{reporte_id} guardado: {destino.name}", False))

    def limpiar_filtros(self):
        self.var_desde.set("")
        self.var_hasta.set("")
        for combo in self.combos.values():
            combo.set(TODOS)
        self.buscar()

    def _al_seleccionar(self, _evento):
        seleccion = self.tabla.selection()
        if not seleccion:
            return
        vista, elegido = self.vista, self.filas[seleccion[0]]
        es_reporte = vista == REPORTES
        self.var_titulo_detalle.set(f"DETALLE DEL {'REPORTE' if es_reporte else 'DIAGNÓSTICO'} #{elegido}")
        self._fijar_mostrado(None)
        estilos.escribir_consola(self.consola, ("Cargando...", "secundario"))

        def al_terminar(datos, error):
            if self.vista != vista or self.filas.get(next(iter(self.tabla.selection()), None)) != elegido:
                return  # el operador ya eligió otra cosa
            if error is not None:
                estilos.escribir_consola(self.consola, (f"No se pudo cargar el detalle. {error}", "error"))
                return
            if es_reporte:
                estilos.escribir_consola(self.consola, *formatear_reporte(datos, self.nombres_modulo))
                self._fijar_mostrado(datos)
                return
            nombre = self.nombres_modulo.get(datos["modulo"], datos["modulo"])
            estilos.escribir_consola(self.consola, *formatear_diagnostico(datos, nombre))
            if datos["estado"] in ESTADOS_FINALES:
                self._fijar_mostrado(datos)

        consulta = cliente_api.obtener_reporte if es_reporte else cliente_api.obtener_diagnostico
        en_segundo_plano(self, lambda: consulta(elegido), al_terminar)
