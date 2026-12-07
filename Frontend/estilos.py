"""Paleta, fuentes y widgets base de TerminalLess.

Tomados del prototipo de la pantalla principal (Figura 4.5 de la tesis, docs/Diseño pantalla
principal.png) para que todas las pantallas compartan el mismo aspecto.
"""
import sys
import tkinter as tk
import unicodedata
from tkinter import font as tkfont
from tkinter import ttk

# Colores
FONDO = "#0A1422"
PANEL = "#0F1C2E"
BORDE = "#1F3149"
CAMPO = "#0B1626"
TEXTO = "#E6EDF5"
TEXTO_SECUNDARIO = "#8FA3BF"
TEXTO_DESHABILITADO = "#44556D"
TITULO_SECCION = "#4DA3FF"
ACENTO = "#1F6FD1"
ACENTO_HOVER = "#2A7FE6"
SECUNDARIO = "#1A2A40"
SECUNDARIO_HOVER = "#243852"
SELECCIONADO = "#13294A"
OK = "#2FBF5B"
ERROR = "#E5484D"
ERROR_HOVER = "#F0646A"
ADVERTENCIA = "#F2B13B"

# Fuentes
FUENTE = "Segoe UI"
FUENTE_NORMAL = (FUENTE, 10)
FUENTE_CHICA = (FUENTE, 9)
FUENTE_ETIQUETA = (FUENTE, 10)
FUENTE_BOTON = (FUENTE, 10, "bold")
FUENTE_TITULO_SECCION = (FUENTE, 10, "bold")
FUENTE_LOGO = (FUENTE, 22, "bold")
FUENTE_LOGO_CHICO = (FUENTE, 16, "bold")
FUENTE_CONSOLA = ("Consolas", 10)


def configurar_ttk(raiz):
    """Aplica la paleta a los widgets ttk (los desplegables no se pueden colorear con tk)."""
    estilo = ttk.Style(raiz)
    estilo.theme_use("clam")
    estilo.configure(
        "TCombobox", fieldbackground=CAMPO, background=SECUNDARIO, foreground=TEXTO,
        arrowcolor=TEXTO, bordercolor=BORDE, lightcolor=CAMPO, darkcolor=CAMPO, padding=6,
    )
    estilo.map(
        "TCombobox",
        fieldbackground=[("readonly", CAMPO), ("disabled", PANEL)],
        foreground=[("disabled", TEXTO_DESHABILITADO), ("readonly", TEXTO)],
        selectbackground=[("readonly", CAMPO)],
        selectforeground=[("readonly", TEXTO)],
        bordercolor=[("focus", ACENTO)],
        arrowcolor=[("disabled", TEXTO_DESHABILITADO)],
        background=[("active", SECUNDARIO_HOVER)],
    )
    for orientacion in ("Vertical", "Horizontal"):
        estilo.configure(
            f"{orientacion}.TScrollbar", background=SECUNDARIO, troughcolor=FONDO, bordercolor=FONDO,
            arrowcolor=TEXTO_SECUNDARIO, lightcolor=SECUNDARIO, darkcolor=SECUNDARIO,
        )
        estilo.map(f"{orientacion}.TScrollbar", background=[("active", SECUNDARIO_HOVER)])
    # Tablas (historial): alto de fila según la fuente, para que escale con el zoom de Windows
    alto_fila = tkfont.Font(root=raiz, font=FUENTE_NORMAL).metrics("linespace") + 10
    estilo.configure("Treeview", background=CAMPO, fieldbackground=CAMPO, foreground=TEXTO,
                     bordercolor=BORDE, lightcolor=CAMPO, darkcolor=CAMPO, rowheight=alto_fila,
                     font=FUENTE_NORMAL)
    estilo.map("Treeview", background=[("selected", SELECCIONADO)], foreground=[("selected", TEXTO)])
    estilo.configure("Treeview.Heading", background=SECUNDARIO, foreground=TITULO_SECCION,
                     font=FUENTE_TITULO_SECCION, relief="flat", bordercolor=BORDE,
                     lightcolor=SECUNDARIO, darkcolor=SECUNDARIO, padding=(6, 4))
    estilo.map("Treeview.Heading", background=[("active", SECUNDARIO_HOVER)])
    # Lista que se despliega al abrir el combo
    raiz.option_add("*TCombobox*Listbox.background", CAMPO)
    raiz.option_add("*TCombobox*Listbox.foreground", TEXTO)
    raiz.option_add("*TCombobox*Listbox.selectBackground", ACENTO)
    raiz.option_add("*TCombobox*Listbox.selectForeground", TEXTO)
    raiz.option_add("*TCombobox*Listbox.font", FUENTE_NORMAL)


def desplegable(padre):
    """Combo de solo selección (el operador elige, nunca escribe)."""
    return ttk.Combobox(padre, state="disabled", font=FUENTE_NORMAL)


class SelectorEnCarpetas(tk.Frame):
    """Desplegable que se abre como un árbol de carpetas (un Combobox de ttk no admite niveles).
    Cerrado se ve como los demás desplegables; abierto muestra las carpetas expandidas y se
    elige un elemento con un clic. Esc o un clic afuera lo cierran sin elegir.

    carpetas: [(id, nombre, [(id, nombre, [elementos])])], como devuelve
    comun.agrupar_en_carpetas(). Al elegir un elemento se llama a al_elegir(elemento).

    Arriba del árbol hay un campo para buscar (2026-11-23): escribiendo parte del nombre, de la
    dirección, del fabricante o del tipo quedan solo los que coinciden (sin importar mayúsculas ni
    tildes). Enter elige el primero; la flecha abajo pasa al árbol.
    """

    FILAS_VISIBLES = 12

    def __init__(self, padre, al_elegir, texto_de):
        super().__init__(padre, bg=CAMPO, highlightthickness=1, highlightbackground=BORDE,
                         highlightcolor=ACENTO, takefocus=True)
        self.al_elegir = al_elegir
        self.texto_de = texto_de  # elemento -> texto de su fila en el árbol
        self.carpetas = []
        self.cerradas = set()     # carpetas que el operador cerró: se respetan al volver a abrir
        self.ventana = None       # el árbol desplegado, o None si está cerrado
        self.var_texto = tk.StringVar()
        # width=1: el texto largo se recorta en vez de ensanchar la columna
        self.etiqueta = tk.Label(self, textvariable=self.var_texto, bg=CAMPO, fg=TEXTO, font=FUENTE_NORMAL,
                                 anchor="w", padx=6, pady=6, width=1)
        self.etiqueta.pack(side="left", fill="x", expand=True)
        self.flecha = tk.Label(self, text="▾", bg=SECUNDARIO, fg=TEXTO, font=FUENTE_NORMAL, padx=7)
        self.flecha.pack(side="right", fill="y")
        for widget in (self, self.etiqueta, self.flecha):
            widget.bind("<Button-1>", self.abrir)
        for tecla in ("<Return>", "<space>", "<Down>"):
            self.bind(tecla, self.abrir)

    def cargar(self, carpetas, texto, vacio="(vacío)"):
        """Cambia el contenido y el texto visible. Sin carpetas queda deshabilitado."""
        self.carpetas = carpetas
        self.mostrar(texto if carpetas else vacio)

    def mostrar(self, texto):
        habilitado = bool(self.carpetas)
        self.var_texto.set(texto)
        fondo = CAMPO if habilitado else PANEL
        cursor = "hand2" if habilitado else ""
        self.config(bg=fondo, cursor=cursor)
        self.etiqueta.config(bg=fondo, fg=TEXTO if habilitado else TEXTO_DESHABILITADO, cursor=cursor)
        self.flecha.config(fg=TEXTO if habilitado else TEXTO_DESHABILITADO, cursor=cursor)

    def abrir(self, _evento=None):
        if not self.carpetas or self.ventana is not None:
            return "break"
        ventana = self.ventana = tk.Toplevel(self, bg=ACENTO)
        ventana.overrideredirect(True)  # sin barra de título: es parte del desplegable
        ventana.attributes("-topmost", True)  # como la lista de los Combobox de ttk
        busqueda = tk.Frame(ventana, bg=PANEL)
        busqueda.pack(side="top", fill="x", padx=1, pady=(1, 0))
        tk.Label(busqueda, text="Buscar", bg=PANEL, fg=TEXTO_SECUNDARIO, font=FUENTE_CHICA).pack(side="left", padx=(6, 6))
        self.var_buscar = tk.StringVar()
        self.campo_buscar = campo(busqueda, self.var_buscar)
        self.campo_buscar.pack(side="left", fill="x", expand=True, ipady=3, pady=4, padx=(0, 6))
        arbol = self.arbol = ttk.Treeview(ventana, show="tree", selectmode="browse")
        arbol.tag_configure("carpeta", foreground=TITULO_SECCION, font=FUENTE_TITULO_SECCION)
        barra = ttk.Scrollbar(ventana, orient="vertical", command=arbol.yview)
        arbol.configure(yscrollcommand=barra.set)
        arbol.pack(side="left", fill="both", expand=True, padx=(1, 0), pady=1)
        self._llenar("")

        # Alto según las filas visibles (con tope); si no entran, aparece la barra
        visibles = self._filas_visibles()
        arbol.configure(height=min(max(visibles, 1), self.FILAS_VISIBLES))
        if visibles > self.FILAS_VISIBLES:
            barra.pack(side="right", fill="y", pady=1, padx=(0, 1))

        self.var_buscar.trace_add("write", lambda *_: self._llenar(self.var_buscar.get()))
        self.campo_buscar.bind("<Return>", lambda _e: self._activar(next(iter(self.elementos), "")))
        self.campo_buscar.bind("<Down>", lambda _e: self._al_arbol())
        arbol.bind("<Button-1>", self._clic)
        arbol.bind("<Motion>", self._resaltar)
        arbol.bind("<Return>", lambda _e: self._activar(arbol.focus()))
        arbol.bind("<Left>", lambda _e: self._abrir_carpeta(arbol.focus(), False))
        arbol.bind("<Right>", lambda _e: self._abrir_carpeta(arbol.focus(), True))
        ventana.bind("<Escape>", lambda _e: self.cerrar())
        # Con el grab, un clic fuera del árbol también llega acá: cierra sin elegir
        ventana.bind("<ButtonPress>", self._clic_afuera, add="+")

        # Debajo del campo (o arriba, si no entra en la pantalla), al menos tan ancho como él
        ventana.update_idletasks()
        ancho = max(self.winfo_width(), int(self.winfo_fpixels("1i") * 3.2))
        alto = ventana.winfo_reqheight()
        x, y = self.winfo_rootx(), self.winfo_rooty() + self.winfo_height()
        if y + alto > self.winfo_screenheight():
            y = self.winfo_rooty() - alto
        ventana.geometry(f"{ancho}x{alto}+{x}+{y}")
        ventana.lift()
        ventana.grab_set()
        self.campo_buscar.focus_force()  # una ventana sin barra de título no recibe el teclado sola
        primera = next(iter(self.elementos), "")
        if primera:
            arbol.see(primera)
            arbol.focus(primera)
            arbol.selection_set(primera)
        arbol.yview_moveto(0)
        return "break"

    @staticmethod
    def _normalizar(texto):
        """Minúsculas y sin tildes, para buscar «medicion» y encontrar «Medición»."""
        return "".join(c for c in unicodedata.normalize("NFD", texto.lower()) if unicodedata.category(c) != "Mn")

    def _llenar(self, filtro):
        """Arma el árbol con los elementos que coinciden con lo buscado (todos si no hay nada)."""
        arbol = self.arbol
        arbol.delete(*arbol.get_children())
        self.elementos = {}
        buscado = self._normalizar(filtro.strip())
        for id_carpeta, nombre, subcarpetas in self.carpetas:
            filas = []
            for id_sub, nombre_sub, elementos in subcarpetas:
                ruta = self._normalizar(f"{nombre} {nombre_sub}")
                coinciden = [e for e in elementos
                             if not buscado or buscado in ruta or buscado in self._normalizar(self.texto_de(e))]
                if coinciden:
                    filas.append((id_sub, nombre_sub, coinciden))
            if not filas:
                continue
            carpeta = f"c:{id_carpeta}"
            cantidad = sum(len(elementos) for _i, _n, elementos in filas)
            # Buscando, las carpetas se abren para mostrar lo encontrado
            arbol.insert("", "end", iid=carpeta, text=f"{nombre}   ({cantidad})", tags=("carpeta",),
                         open=bool(buscado) or carpeta not in self.cerradas)
            for id_sub, nombre_sub, elementos in filas:
                subcarpeta = f"s:{id_carpeta}:{id_sub}"
                arbol.insert(carpeta, "end", iid=subcarpeta, text=f"{nombre_sub}   ({len(elementos)})",
                             tags=("carpeta",), open=bool(buscado) or subcarpeta not in self.cerradas)
                for elemento in elementos:
                    fila = arbol.insert(subcarpeta, "end", text=self.texto_de(elemento))
                    self.elementos[fila] = elemento
        if not self.elementos:
            arbol.insert("", "end", iid="sin-resultados", text="(ningún equipo coincide)")
        primera = next(iter(self.elementos), "")
        if primera and buscado:
            arbol.see(primera)
            arbol.selection_set(primera)
            arbol.focus(primera)

    def _al_arbol(self):
        self.arbol.focus_set()
        primera = next(iter(self.elementos), "")
        if primera:
            self.arbol.focus(primera)
            self.arbol.selection_set(primera)
        return "break"

    def cerrar(self):
        if self.ventana is not None:
            self.ventana.grab_release()
            self.ventana.destroy()
            self.ventana = None
            self.focus_set()

    def _filas_visibles(self, item=""):
        cantidad = 0
        for hijo in self.arbol.get_children(item):
            cantidad += 1
            if self.arbol.item(hijo, "open"):
                cantidad += self._filas_visibles(hijo)
        return cantidad

    def _clic(self, evento):
        fila = self.arbol.identify_row(evento.y)
        if fila:
            self._activar(fila)
        return "break"

    def _clic_afuera(self, evento):
        v = self.ventana
        if v is not None and not (v.winfo_rootx() <= evento.x_root < v.winfo_rootx() + v.winfo_width()
                                  and v.winfo_rooty() <= evento.y_root < v.winfo_rooty() + v.winfo_height()):
            self.cerrar()

    def _resaltar(self, evento):
        fila = self.arbol.identify_row(evento.y)
        if fila and fila not in self.arbol.selection():
            self.arbol.selection_set(fila)
            self.arbol.focus(fila)

    def _abrir_carpeta(self, fila, abrir):
        if fila in self.elementos or not fila or fila == "sin-resultados":
            return None
        self.arbol.item(fila, open=abrir)
        (self.cerradas.discard if abrir else self.cerradas.add)(fila)
        return "break"

    def _activar(self, fila):
        """Clic o Enter: en un elemento lo elige; en una carpeta la abre o la cierra."""
        if fila in self.elementos:
            elemento = self.elementos[fila]
            self.cerrar()
            self.al_elegir(elemento)
        elif fila:
            self._abrir_carpeta(fila, not self.arbol.item(fila, "open"))


class FilaAdaptable(tk.Frame):
    """Fila de botones que pasa a dos o más renglones cuando no entra a lo ancho, en vez de
    recortar los últimos (pantallas chicas o ventana achicada). Los botones se crean con este
    marco como padre y se suman con agregar().

    Pide como ancho solo el del botón más ancho: el contenedor decide cuánto le da y la fila
    se acomoda a eso. alinear: "w" (izquierda) o "e" (derecha).
    """

    def __init__(self, padre, separacion=8, alinear="w"):
        super().__init__(padre, bg=padre["bg"])
        self.separacion = separacion
        self.alinear = alinear
        self.widgets = []
        self._ultima = None
        self.bind("<Configure>", lambda _e: self.acomodar())

    def agregar(self, *widgets):
        self.widgets.extend(widgets)
        for w in widgets:  # un botón que cambia de texto (DAR DE BAJA / REACTIVAR) cambia de ancho
            w.bind("<Configure>", lambda _e: self.acomodar(), add="+")
        self.acomodar()
        return self

    def ancho_natural(self):
        """Lo que ocupan todos los botones en un solo renglón."""
        anchos = [w.winfo_reqwidth() for w in self.widgets]
        return sum(anchos) + self.separacion * max(len(anchos) - 1, 0)

    def acomodar(self, forzar=False):
        ancho = self.winfo_width()
        if ancho <= 1:  # todavía no se mostró: un solo renglón
            ancho = self.ancho_natural()
        filas, actual, ocupado = [], [], 0
        for w in self.widgets:
            a = w.winfo_reqwidth()
            if actual and ocupado + self.separacion + a > ancho:
                filas.append(actual)
                actual, ocupado = [], 0
            ocupado += (self.separacion if actual else 0) + a
            actual.append(w)
        if actual:
            filas.append(actual)
        disposicion = (ancho, self.alinear, tuple(tuple((str(w), w.winfo_reqwidth()) for w in f) for f in filas))
        if disposicion == self._ultima and not forzar:
            return
        self._ultima = disposicion
        y = 0
        for fila in filas:
            usado = sum(w.winfo_reqwidth() for w in fila) + self.separacion * (len(fila) - 1)
            x = max(ancho - usado, 0) if self.alinear == "e" else 0
            alto = max(w.winfo_reqheight() for w in fila)
            for w in fila:
                w.place(x=x, y=y, height=alto)
                x += w.winfo_reqwidth() + self.separacion
            y += alto + self.separacion
        self.configure(width=max((w.winfo_reqwidth() for w in self.widgets), default=1),
                       height=max(y - self.separacion, 1))


def encabezado_adaptable(contenedor, titulo, botones, separacion=12):
    """Título a la izquierda y botones (una FilaAdaptable) a la derecha, en la misma línea; si
    no entran juntos, los botones bajan a un segundo renglón, alineados a la izquierda."""
    contenedor.columnconfigure(1, weight=1)
    estado = {"abajo": None}

    def acomodar(_evento=None):
        ancho = contenedor.winfo_width()
        if ancho <= 1:
            return
        abajo = titulo.winfo_reqwidth() + separacion + botones.ancho_natural() > ancho
        if abajo == estado["abajo"]:
            return
        estado["abajo"] = abajo
        if abajo:
            titulo.grid(row=0, column=0, columnspan=2, sticky="w")
            botones.grid(row=1, column=0, columnspan=2, sticky="ew", padx=0, pady=(8, 0))
            botones.alinear = "w"
        else:
            titulo.grid(row=0, column=0, columnspan=1, sticky="w")
            botones.grid(row=0, column=1, columnspan=1, sticky="ew", padx=(separacion, 0), pady=0)
            botones.alinear = "e"
        botones.acomodar(forzar=True)

    titulo.grid(row=0, column=0, sticky="w")
    botones.grid(row=0, column=1, sticky="ew", padx=(separacion, 0))
    contenedor.bind("<Configure>", acomodar, add="+")
    titulo.bind("<Configure>", acomodar, add="+")  # el título puede cambiar de texto
    return acomodar


class Desplazable(tk.Frame):
    """Contenedor vertical que muestra barra de desplazamiento solo si el contenido no entra
    (por ejemplo, en pantallas chicas o con zoom de Windows alto).

    Los widgets hijos se agregan a `self.interior`. El ancho lo define el contenido.
    """

    def __init__(self, padre):
        fondo = padre["bg"]
        super().__init__(padre, bg=fondo)
        self._ancho = None
        self.canvas = tk.Canvas(self, bg=fondo, highlightthickness=0, bd=0)
        self.barra = ttk.Scrollbar(self, orient="vertical", command=self.canvas.yview)
        self.interior = tk.Frame(self.canvas, bg=fondo)
        self._ventana = self.canvas.create_window(0, 0, window=self.interior, anchor="nw")
        self.canvas.configure(yscrollcommand=self.barra.set)
        self.canvas.pack(side="left", fill="both", expand=True)

        self.interior.bind("<Configure>", self._ajustar)
        self.canvas.bind("<Configure>", self._ajustar)
        self.bind("<Enter>", lambda _: self.bind_all("<MouseWheel>", self._rueda))
        self.bind("<Leave>", lambda _: self.unbind_all("<MouseWheel>"))

    def _ajustar(self, _evento=None):
        ancho, alto = self.interior.winfo_reqwidth(), self.interior.winfo_reqheight()
        if self._ancho != ancho:
            self._ancho = ancho
            self.canvas.configure(width=ancho)
        self.canvas.itemconfigure(self._ventana, width=self.canvas.winfo_width())
        self.canvas.configure(scrollregion=(0, 0, ancho, alto))
        hace_falta = alto > self.canvas.winfo_height() > 1
        if hace_falta and not self.barra.winfo_ismapped():
            # before=canvas: si falta ancho, se achica el contenido y no la barra
            self.barra.pack(side="right", fill="y", padx=(4, 0), before=self.canvas)
        elif not hace_falta and self.barra.winfo_ismapped():
            self.barra.pack_forget()
            self.canvas.yview_moveto(0)

    def _rueda(self, evento):
        if self.barra.winfo_ismapped():
            self.canvas.yview_scroll(int(-evento.delta / 120), "units")


def consola(padre):
    """Área de texto tipo consola, de solo lectura, con barras de desplazamiento y colores.

    Devuelve (marco, texto): el marco se ubica con pack/grid; en el texto se escribe con
    escribir_consola(). wrap="none" para que la salida de los equipos conserve su formato
    (columnas alineadas) sin cortar líneas.
    """
    marco = tk.Frame(padre, bg=CAMPO)
    marco.columnconfigure(0, weight=1)
    marco.rowconfigure(0, weight=1)
    texto = tk.Text(marco, bg=CAMPO, fg=TEXTO, font=FUENTE_CONSOLA, relief="flat",
                    highlightthickness=0, padx=12, pady=10, wrap="none", state="disabled",
                    height=6, width=40)  # mínimo: el espacio real lo reparte el contenedor
    barra_v = ttk.Scrollbar(marco, orient="vertical", command=texto.yview)
    barra_h = ttk.Scrollbar(marco, orient="horizontal", command=texto.xview)
    texto.config(yscrollcommand=barra_v.set, xscrollcommand=barra_h.set)
    texto.grid(row=0, column=0, sticky="nsew")
    barra_v.grid(row=0, column=1, sticky="ns")
    barra_h.grid(row=1, column=0, sticky="ew")

    negrita = (FUENTE_CONSOLA[0], FUENTE_CONSOLA[1], "bold")
    texto.tag_configure("titulo", foreground=TITULO_SECCION, font=negrita)
    texto.tag_configure("comando", foreground=OK, font=negrita)
    # Lo que escribe TerminalLess (errores, avisos, resúmenes) sí corta línea por palabra; la
    # salida de los equipos, que va sin etiqueta, no se corta para no deformar sus tablas
    texto.tag_configure("error", foreground=ERROR, font=negrita, wrap="word")
    texto.tag_configure("exito", foreground=OK, font=negrita, wrap="word")
    texto.tag_configure("secundario", foreground=TEXTO_SECUNDARIO, wrap="word")
    texto.tag_configure("mensaje", wrap="word")
    return marco, texto


def escribir_consola(texto, *partes):
    """Reemplaza el contenido de una consola. Cada parte es un texto o un par (texto, etiqueta)."""
    texto.config(state="normal")
    texto.delete("1.0", "end")
    for parte in partes:
        contenido, etiqueta = parte if isinstance(parte, tuple) else (parte, ())
        texto.insert("end", contenido, etiqueta)
    texto.config(state="disabled")
    texto.yview_moveto(0)
    texto.xview_moveto(0)


def agregar_consola(texto, *partes):
    """Agrega al final de una consola, sin borrar lo anterior, y lleva la vista al comienzo de
    lo agregado. Devuelve la posición donde empieza, para poder quitarlo con quitar_de_consola()."""
    texto.config(state="normal")
    inicio = texto.index("end-1c")
    for parte in partes:
        contenido, etiqueta = parte if isinstance(parte, tuple) else (parte, ())
        texto.insert("end", contenido, etiqueta)
    texto.config(state="disabled")
    texto.yview(inicio)
    texto.xview_moveto(0)
    return inicio


def quitar_de_consola(texto, desde):
    """Borra desde una posición devuelta por agregar_consola() hasta el final."""
    texto.config(state="normal")
    texto.delete(desde, "end")
    texto.config(state="disabled")


def logo(padre, fuente=FUENTE_LOGO):
    """Nombre de la herramienta: "Terminal" en blanco y "Less" en azul."""
    contenedor = tk.Frame(padre, bg=padre["bg"])
    for texto, color in (("Terminal", TEXTO), ("Less", TITULO_SECCION)):
        tk.Label(contenedor, text=texto, bg=padre["bg"], fg=color, font=fuente,
                 padx=0, bd=0).pack(side="left")
    return contenedor


def panel(padre, **kwargs):
    """Recuadro con borde fino, como los bloques del prototipo."""
    return tk.Frame(padre, bg=PANEL, highlightthickness=1, highlightbackground=BORDE, **kwargs)


def titulo_seccion(padre, texto):
    """Título en azul y mayúsculas con una línea divisoria debajo."""
    contenedor = tk.Frame(padre, bg=padre["bg"])
    tk.Label(
        contenedor, text=texto.upper(), bg=padre["bg"], fg=TITULO_SECCION,
        font=FUENTE_TITULO_SECCION, anchor="w",
    ).pack(fill="x", padx=14, pady=(10, 8))
    tk.Frame(contenedor, bg=BORDE, height=1).pack(fill="x")
    return contenedor


def etiqueta(padre, texto, secundaria=False, **kwargs):
    return tk.Label(
        padre, text=texto, bg=padre["bg"], fg=TEXTO_SECUNDARIO if secundaria else TEXTO,
        font=FUENTE_ETIQUETA, anchor="w", **kwargs,
    )


def campo(padre, variable, **kwargs):
    return tk.Entry(
        padre, textvariable=variable, bg=CAMPO, fg=TEXTO, insertbackground=TEXTO,
        disabledbackground=PANEL, disabledforeground=TEXTO_SECUNDARIO,
        relief="flat", font=FUENTE_NORMAL, highlightthickness=1,
        highlightbackground=BORDE, highlightcolor=ACENTO, **kwargs,
    )


def casilla(padre, texto, variable, comando=None):
    """Casilla de verificación con la paleta oscura."""
    return tk.Checkbutton(
        padre, text=texto, variable=variable, command=comando, bg=padre["bg"], fg=TEXTO,
        activebackground=padre["bg"], activeforeground=TEXTO, selectcolor=CAMPO,
        disabledforeground=TEXTO_DESHABILITADO, font=FUENTE_NORMAL, anchor="w", relief="flat",
        highlightthickness=0, cursor="hand2",
    )


def _boton(padre, texto, comando, color, color_hover):
    boton = tk.Button(
        padre, text=texto, command=comando, bg=color, fg=TEXTO,
        activebackground=color_hover, activeforeground=TEXTO, disabledforeground=TEXTO_SECUNDARIO,
        relief="flat", bd=0, cursor="hand2", font=FUENTE_BOTON, padx=14, pady=8,
    )
    boton.bind("<Enter>", lambda _: boton.config(bg=color_hover) if boton["state"] == "normal" else None)
    boton.bind("<Leave>", lambda _: boton.config(bg=color))
    return boton


def boton_primario(padre, texto, comando):
    return _boton(padre, texto, comando, ACENTO, ACENTO_HOVER)


def boton_secundario(padre, texto, comando):
    return _boton(padre, texto, comando, SECUNDARIO, SECUNDARIO_HOVER)


def boton_peligro(padre, texto, comando):
    """Botón rojo para confirmar acciones que no se pueden deshacer (eliminar, revocar...)."""
    return _boton(padre, texto, comando, ERROR, ERROR_HOVER)


def barra_de_titulo_oscura(ventana):
    """En Windows 10/11 pide la barra de título oscura, para que haga juego con la app.
    Si la versión de Windows no lo soporta, no pasa nada (queda la barra clara)."""
    if sys.platform != "win32":
        return
    try:
        import ctypes
        ventana.update_idletasks()
        hwnd = ctypes.windll.user32.GetParent(ventana.winfo_id())
        valor = ctypes.c_int(1)
        # 20 = DWMWA_USE_IMMERSIVE_DARK_MODE; 19 en Windows 10 anteriores a 20H1
        for atributo in (20, 19):
            if ctypes.windll.dwmapi.DwmSetWindowAttribute(hwnd, atributo, ctypes.byref(valor),
                                                          ctypes.sizeof(valor)) == 0:
                break
        # Redibuja el marco ya mismo (si no, una ventana ya visible queda con la barra clara)
        ctypes.windll.user32.SetWindowPos(hwnd, 0, 0, 0, 0, 0, 0x0001 | 0x0002 | 0x0004 | 0x0020)
    except (AttributeError, OSError):
        pass


_SIMBOLOS = {"pregunta": ("?", TITULO_SECCION), "advertencia": ("!", ADVERTENCIA), "peligro": ("!", ERROR)}


def confirmar(padre, titulo, mensaje, aceptar="ACEPTAR", cancelar="CANCELAR", tipo="pregunta"):
    """Ventana de confirmación con el estilo de TerminalLess (reemplaza a messagebox.askyesno,
    que usa el estilo de Windows). Bloquea hasta que se responde y devuelve True o False.

    tipo: "pregunta" (botón azul), "advertencia" (aviso en amarillo) o "peligro" (acciones que
    no se pueden deshacer: botón rojo y el foco arranca en Cancelar). Esc o cerrar = cancelar.
    """
    return _dialogo(padre, titulo, mensaje, aceptar, cancelar, tipo)


def pedir_texto(padre, titulo, mensaje, etiqueta_campo, maximo, aceptar="ACEPTAR", cancelar="CANCELAR"):
    """Como confirmar, pero con un campo de texto de hasta `maximo` caracteres (2026-11-05, para el
    número de ticket). Devuelve el texto escrito (puede ser "") o None si se canceló."""
    variable = tk.StringVar()
    if _dialogo(padre, titulo, mensaje, aceptar, cancelar, "pregunta", [(etiqueta_campo, variable, maximo, None)]):
        return variable.get().strip()
    return None


def pedir_contrasena_nueva(padre, titulo, mensaje, minimo=8, maximo=72, aceptar="GUARDAR", cancelar="CANCELAR"):
    """Pide una contraseña nueva dos veces, oculta (2026-11-23, primer ingreso del administrador
    inicial). Vuelve a preguntar mientras sea corta o no coincida. Devuelve la contraseña o None si
    se canceló."""
    nueva, repetida = tk.StringVar(), tk.StringVar()
    aviso = ""
    while True:
        texto = f"{mensaje}\n\n{aviso}" if aviso else mensaje
        if not _dialogo(padre, titulo, texto, aceptar, cancelar, "pregunta",
                        [("Contraseña nueva", nueva, maximo, "•"), ("Repetirla", repetida, maximo, "•")]):
            return None
        if len(nueva.get()) < minimo:
            aviso = f"⚠ Tiene que tener al menos {minimo} caracteres."
        elif nueva.get() != repetida.get():
            aviso = "⚠ Las dos contraseñas no coinciden."
        else:
            return nueva.get()
        repetida.set("")


def _dialogo(padre, titulo, mensaje, aceptar, cancelar, tipo, entradas=None):
    principal = padre.winfo_toplevel()
    ventana = tk.Toplevel(principal, bg=PANEL, highlightthickness=1, highlightbackground=BORDE)
    ventana.withdraw()  # se muestra recién cuando está armada y centrada
    ventana.title(titulo)
    ventana.resizable(False, False)
    ventana.transient(principal)
    respuesta = {"valor": False}

    def responder(valor):
        respuesta["valor"] = valor
        ventana.destroy()

    simbolo, color = _SIMBOLOS.get(tipo, _SIMBOLOS["pregunta"])
    cuerpo = tk.Frame(ventana, bg=PANEL)
    cuerpo.pack(fill="both", expand=True, padx=22, pady=(20, 14))
    tk.Label(cuerpo, text=simbolo, bg=color, fg=FONDO, font=(FUENTE, 16, "bold"),
             width=2).grid(row=0, column=0, rowspan=2, sticky="n", padx=(0, 16), pady=(2, 0))
    tk.Label(cuerpo, text=titulo.upper(), bg=PANEL, fg=TITULO_SECCION, font=FUENTE_TITULO_SECCION,
             anchor="w").grid(row=0, column=1, sticky="w", pady=(0, 8))
    ancho = tkfont.Font(root=ventana, font=FUENTE_NORMAL).measure("0") * 58
    tk.Label(cuerpo, text=mensaje, bg=PANEL, fg=TEXTO, font=FUENTE_NORMAL, justify="left", anchor="w",
             wraplength=ancho).grid(row=1, column=1, sticky="w")
    cajas = []
    if entradas:
        filas = tk.Frame(cuerpo, bg=PANEL)
        filas.grid(row=2, column=1, sticky="ew", pady=(12, 0))
        for numero, (etiqueta_campo, variable, maximo, ocultar) in enumerate(entradas):
            tk.Label(filas, text=etiqueta_campo, bg=PANEL, fg=TEXTO, font=FUENTE_NORMAL, anchor="w").grid(
                row=numero, column=0, sticky="w", padx=(0, 10), pady=(0 if numero == 0 else 8, 0))
            limite = (ventana.register(lambda nuevo, m=maximo: len(nuevo) <= m), "%P")  # no deja escribir de más
            caja = campo(filas, variable, validate="key", validatecommand=limite, width=min(maximo, 40),
                         show=ocultar or "")
            caja.grid(row=numero, column=1, sticky="ew", ipady=3, pady=(0 if numero == 0 else 8, 0))
            cajas.append(caja)
        filas.columnconfigure(1, weight=1)

    tk.Frame(ventana, bg=BORDE, height=1).pack(fill="x")
    pie = tk.Frame(ventana, bg=PANEL)
    pie.pack(fill="x", padx=22, pady=12)
    hacer = boton_peligro if tipo == "peligro" else boton_primario
    boton_aceptar = hacer(pie, aceptar, lambda: responder(True))
    # cancelar=None: solo un botón (avisos que no se pueden rechazar)
    boton_cancelar = boton_secundario(pie, cancelar, lambda: responder(False)) if cancelar else None
    boton_aceptar.pack(side="right")
    if boton_cancelar is not None:
        boton_cancelar.pack(side="right", padx=(0, 10))

    # Enter activa el botón que tiene el foco (el foco se marca con un borde claro)
    for boton in (b for b in (boton_aceptar, boton_cancelar) if b is not None):
        boton.config(highlightthickness=2, highlightbackground=PANEL, highlightcolor=TEXTO)
        boton.bind("<Return>", lambda _e, b=boton: b.invoke())
    for numero, caja in enumerate(cajas):  # Enter pasa al campo siguiente; en el último, acepta
        if numero < len(cajas) - 1:
            caja.bind("<Return>", lambda _e, siguiente=cajas[numero + 1]: siguiente.focus_set())
        else:
            caja.bind("<Return>", lambda _e: responder(True))
    ventana.bind("<Escape>", lambda _e: responder(False))
    ventana.protocol("WM_DELETE_WINDOW", lambda: responder(False))

    # Centrada sobre la ventana de la app
    ventana.update_idletasks()
    x = principal.winfo_rootx() + (principal.winfo_width() - ventana.winfo_reqwidth()) // 2
    y = principal.winfo_rooty() + (principal.winfo_height() - ventana.winfo_reqheight()) // 3
    ventana.geometry(f"+{max(x, 0)}+{max(y, 0)}")
    ventana.deiconify()
    barra_de_titulo_oscura(ventana)
    (cajas[0] if cajas else (boton_cancelar if tipo == "peligro" and boton_cancelar else boton_aceptar)).focus_set()
    ventana.grab_set()
    ventana.wait_window()
    return respuesta["valor"]
