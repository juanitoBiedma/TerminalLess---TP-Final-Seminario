"""Pantalla principal, armada por partes siguiendo el prototipo (Figura 4.5 de la tesis).

Por ahora: selección de fabricante y tipo de dispositivo, grilla de módulos que se habilitan
según esa selección (CP-03) y el área de salida. La conexión SSH y la ejecución se suman en
los próximos incrementos.
"""
import tkinter as tk
from datetime import datetime

import cliente_api
import estilos


class TarjetaModulo(tk.Frame):
    """Botón grande de la grilla de módulos, con estados habilitado/deshabilitado/seleccionado."""

    def __init__(self, padre, modulo, al_elegir):
        super().__init__(padre, bg=estilos.BORDE, padx=1, pady=1)
        self.modulo = modulo
        self.al_elegir = al_elegir
        self.habilitada = False
        self.seleccionada = False

        self.texto = tk.Label(self, text=modulo["nombre"].upper(), font=estilos.FUENTE_BOTON,
                              height=3, padx=6)
        self.texto.pack(fill="both", expand=True)

        for widget in (self, self.texto):
            widget.bind("<Button-1>", self._clic)
            widget.bind("<Enter>", lambda _: self._pintar(hover=True))
            widget.bind("<Leave>", lambda _: self._pintar())
        self._pintar()

    def habilitar(self, habilitada):
        self.habilitada = habilitada
        if not habilitada:
            self.seleccionada = False
        self._pintar()

    def seleccionar(self, seleccionada):
        self.seleccionada = seleccionada and self.habilitada
        self._pintar()

    def _clic(self, _evento):
        if self.habilitada:
            self.al_elegir(self.modulo)

    def _pintar(self, hover=False):
        if not self.habilitada:
            fondo, texto, borde, cursor = estilos.CAMPO, estilos.TEXTO_DESHABILITADO, estilos.BORDE, ""
        elif self.seleccionada:
            fondo, texto, borde, cursor = estilos.SELECCIONADO, estilos.TEXTO, estilos.ACENTO, "hand2"
        else:
            fondo = estilos.SECUNDARIO_HOVER if hover else estilos.SECUNDARIO
            texto, borde, cursor = estilos.TEXTO, estilos.BORDE, "hand2"
        self.config(bg=borde, cursor=cursor)
        self.texto.config(bg=fondo, fg=texto, cursor=cursor)


class PantallaPrincipal(tk.Frame):
    def __init__(self, padre, operador, al_cerrar_sesion):
        super().__init__(padre, bg=estilos.FONDO)
        self.al_cerrar_sesion = al_cerrar_sesion
        self.var_reloj = tk.StringVar()
        self._id_reloj = None

        self.fabricantes = []   # catálogo recibido del backend
        self.fabricante = None  # fabricante elegido (dict del catálogo)
        self.tipo = None        # tipo de dispositivo elegido (dict del catálogo)
        self.modulo = None      # módulo elegido (dict del catálogo)
        self.tarjetas = {}      # id de módulo -> TarjetaModulo

        self._armar_barra_superior(operador)
        tk.Frame(self, bg=estilos.BORDE, height=1).pack(fill="x")
        self._armar_pie(operador)

        cuerpo = tk.Frame(self, bg=estilos.FONDO)
        cuerpo.pack(fill="both", expand=True, padx=18, pady=14)
        cuerpo.columnconfigure(1, weight=1)
        cuerpo.rowconfigure(1, weight=1)
        self._armar_columna_dispositivo(cuerpo)
        self._armar_modulos(cuerpo)
        self._armar_salida(cuerpo)

        self.actualizar_reloj()
        self.cargar_catalogo()

    # --- Armado de la interfaz ---

    def _armar_barra_superior(self, operador):
        barra = tk.Frame(self, bg=estilos.FONDO)
        barra.pack(fill="x", padx=18, pady=(12, 10))

        marca = tk.Frame(barra, bg=estilos.FONDO)
        marca.pack(side="left")
        estilos.logo(marca, estilos.FUENTE_LOGO_CHICO).pack(anchor="w")
        tk.Label(marca, text="Herramienta de diagnóstico para dispositivos de red", bg=estilos.FONDO,
                 fg=estilos.TEXTO_SECUNDARIO, font=estilos.FUENTE_CHICA).pack(anchor="w")

        estado = estilos.panel(barra)
        estado.pack(side="right")
        tk.Label(estado, text="●", bg=estilos.PANEL, fg=estilos.OK,
                 font=estilos.FUENTE_NORMAL).pack(side="left", padx=(12, 4), pady=8)
        tk.Label(estado, text=operador["nombre"], bg=estilos.PANEL, fg=estilos.TEXTO,
                 font=estilos.FUENTE_NORMAL).pack(side="left", padx=(0, 14))
        tk.Label(estado, textvariable=self.var_reloj, bg=estilos.PANEL, fg=estilos.TEXTO,
                 font=estilos.FUENTE_NORMAL).pack(side="left", padx=(0, 14))
        estilos.boton_secundario(estado, "CERRAR SESIÓN", self.al_cerrar_sesion).pack(
            side="left", padx=(0, 6), pady=6)

    def _armar_pie(self, operador):
        pie = tk.Frame(self, bg=estilos.FONDO)
        pie.pack(side="bottom", fill="x", padx=18, pady=(0, 8))
        tk.Label(pie, text=f"Usuario: {operador['usuario']}", bg=estilos.FONDO,
                 fg=estilos.TEXTO_SECUNDARIO, font=estilos.FUENTE_CHICA).pack(side="left")
        tk.Label(pie, text="TerminalLess — Trabajo Final UTN-INSPT", bg=estilos.FONDO,
                 fg=estilos.TEXTO_SECUNDARIO, font=estilos.FUENTE_CHICA).pack(side="right")

    def _armar_columna_dispositivo(self, cuerpo):
        columna = estilos.panel(cuerpo)
        columna.grid(row=0, column=0, rowspan=2, sticky="nsew", padx=(0, 14))
        estilos.titulo_seccion(columna, "Conexión al dispositivo").pack(fill="x")

        formulario = tk.Frame(columna, bg=estilos.PANEL)
        formulario.pack(fill="x", padx=14, pady=(12, 14))

        estilos.etiqueta(formulario, "Fabricante").pack(fill="x")
        self.combo_fabricante = estilos.desplegable(formulario)
        self.combo_fabricante.pack(fill="x", pady=(4, 12))
        self.combo_fabricante.bind("<<ComboboxSelected>>", self.al_elegir_fabricante)

        estilos.etiqueta(formulario, "Tipo de dispositivo").pack(fill="x")
        self.combo_tipo = estilos.desplegable(formulario)
        self.combo_tipo.pack(fill="x", pady=(4, 6))
        self.combo_tipo.bind("<<ComboboxSelected>>", self.al_elegir_tipo)

        self.var_sistema = tk.StringVar()
        tk.Label(formulario, textvariable=self.var_sistema, bg=estilos.PANEL,
                 fg=estilos.TEXTO_SECUNDARIO, font=estilos.FUENTE_CHICA, anchor="w").pack(fill="x")

    def _armar_modulos(self, cuerpo):
        panel = estilos.panel(cuerpo)
        panel.grid(row=0, column=1, sticky="ew", pady=(0, 14))
        estilos.titulo_seccion(panel, "Módulos de diagnóstico").pack(fill="x")
        self.grilla_modulos = tk.Frame(panel, bg=estilos.PANEL)
        self.grilla_modulos.pack(fill="x", padx=14, pady=14)

    def _armar_salida(self, cuerpo):
        panel = estilos.panel(cuerpo)
        panel.grid(row=1, column=1, sticky="nsew")
        estilos.titulo_seccion(panel, "Salida del módulo").pack(fill="x")
        self.consola = tk.Text(
            panel, bg=estilos.CAMPO, fg=estilos.TEXTO, font=estilos.FUENTE_CONSOLA,
            relief="flat", highlightthickness=0, padx=12, pady=10, wrap="word", state="disabled",
        )
        self.consola.pack(fill="both", expand=True, padx=14, pady=14)

    def _crear_tarjetas(self, modulos):
        for columna, modulo in enumerate(modulos):
            tarjeta = TarjetaModulo(self.grilla_modulos, modulo, self.al_elegir_modulo)
            tarjeta.grid(row=0, column=columna, sticky="nsew", padx=4)
            self.grilla_modulos.columnconfigure(columna, weight=1, uniform="modulos")
            self.tarjetas[modulo["id"]] = tarjeta

    # --- Lógica ---

    def escribir_salida(self, texto):
        self.consola.config(state="normal")
        self.consola.delete("1.0", "end")
        self.consola.insert("end", texto)
        self.consola.config(state="disabled")

    def cargar_catalogo(self):
        try:
            catalogo = cliente_api.catalogo()
        except cliente_api.ErrorApi as error:
            self.escribir_salida(f"No se pudo cargar el catálogo de fabricantes.\n{error}")
            return

        self.fabricantes = catalogo["fabricantes"]
        self._crear_tarjetas(catalogo["modulos"])
        self.combo_fabricante.config(values=[f["nombre"] for f in self.fabricantes], state="readonly")
        self.escribir_salida("Seleccioná el fabricante y el tipo de dispositivo para ver los "
                             "módulos de diagnóstico disponibles.")

    def al_elegir_fabricante(self, _evento=None):
        self.fabricante = self.fabricantes[self.combo_fabricante.current()]
        self.tipo = None
        self.combo_tipo.set("")
        self.var_sistema.set("")
        self.combo_tipo.config(values=[t["nombre"] for t in self.fabricante["tipos"]], state="readonly")
        self._actualizar_modulos()
        self.escribir_salida(f"Fabricante: {self.fabricante['nombre']}.\n"
                             "Seleccioná el tipo de dispositivo.")

    def al_elegir_tipo(self, _evento=None):
        self.tipo = self.fabricante["tipos"][self.combo_tipo.current()]
        self.var_sistema.set(f"Sistema operativo: {self.tipo['sistema_operativo']}")
        self._actualizar_modulos()
        cantidad = len(self.tipo["modulos"])
        self.escribir_salida(f"{self.fabricante['nombre']} · {self.tipo['nombre']} "
                             f"({self.tipo['sistema_operativo']}): "
                             f"{cantidad} de {len(self.tarjetas)} módulos disponibles.\n"
                             "Elegí un módulo de la grilla.")

    def _actualizar_modulos(self):
        """Habilita solo los módulos compatibles con el tipo elegido (CP-03)."""
        compatibles = set(self.tipo["modulos"]) if self.tipo else set()
        self.modulo = None
        for id_modulo, tarjeta in self.tarjetas.items():
            tarjeta.habilitar(id_modulo in compatibles)

    def al_elegir_modulo(self, modulo):
        self.modulo = modulo
        for id_modulo, tarjeta in self.tarjetas.items():
            tarjeta.seleccionar(id_modulo == modulo["id"])
        self.escribir_salida(f"Módulo seleccionado: {modulo['nombre']} "
                             f"({self.fabricante['nombre']} · {self.tipo['nombre']}).\n\n"
                             "La ejecución se habilita cuando esté implementada la conexión "
                             "SSH al dispositivo.")

    def actualizar_reloj(self):
        self.var_reloj.set(datetime.now().strftime("%d/%m/%Y  %H:%M:%S"))
        self._id_reloj = self.after(1000, self.actualizar_reloj)

    def destroy(self):
        if self._id_reloj is not None:
            self.after_cancel(self._id_reloj)
        super().destroy()
