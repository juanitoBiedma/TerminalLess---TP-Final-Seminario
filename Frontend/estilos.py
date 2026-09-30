"""Paleta, fuentes y widgets base de TerminalLess.

Tomados del prototipo de la pantalla principal (Figura 4.5 de la tesis, docs/Diseño pantalla
principal.png) para que todas las pantallas compartan el mismo aspecto.
"""
import tkinter as tk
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
    # Lista que se despliega al abrir el combo
    raiz.option_add("*TCombobox*Listbox.background", CAMPO)
    raiz.option_add("*TCombobox*Listbox.foreground", TEXTO)
    raiz.option_add("*TCombobox*Listbox.selectBackground", ACENTO)
    raiz.option_add("*TCombobox*Listbox.selectForeground", TEXTO)
    raiz.option_add("*TCombobox*Listbox.font", FUENTE_NORMAL)


def desplegable(padre):
    """Combo de solo selección (el operador elige, nunca escribe)."""
    return ttk.Combobox(padre, state="disabled", font=FUENTE_NORMAL)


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
        relief="flat", font=FUENTE_NORMAL, highlightthickness=1,
        highlightbackground=BORDE, highlightcolor=ACENTO, **kwargs,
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
