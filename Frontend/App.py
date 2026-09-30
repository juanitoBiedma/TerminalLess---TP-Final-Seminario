import sys
import tkinter as tk
from datetime import datetime

import cliente_api
import estilos


class PantallaLogin(tk.Frame):
    def __init__(self, padre, al_ingresar):
        super().__init__(padre, bg=estilos.FONDO)
        self.al_ingresar = al_ingresar
        self.var_usuario = tk.StringVar()
        self.var_contrasena = tk.StringVar()
        self.var_mostrar = tk.BooleanVar(value=False)
        self.var_mensaje = tk.StringVar()

        centro = tk.Frame(self, bg=estilos.FONDO)
        centro.place(relx=0.5, rely=0.5, anchor="center")

        estilos.logo(centro).pack(pady=(0, 4))
        tk.Label(centro, text="Herramienta de diagnóstico para dispositivos de red",
                 bg=estilos.FONDO, fg=estilos.TEXTO_SECUNDARIO,
                 font=estilos.FUENTE_NORMAL).pack(pady=(0, 20))

        caja = estilos.panel(centro)
        caja.pack(fill="x")
        estilos.titulo_seccion(caja, "Inicio de sesión").pack(fill="x")

        formulario = tk.Frame(caja, bg=estilos.PANEL)
        formulario.pack(fill="x", padx=18, pady=(14, 18))

        estilos.etiqueta(formulario, "Usuario").pack(fill="x")
        self.campo_usuario = estilos.campo(formulario, self.var_usuario, width=34)
        self.campo_usuario.pack(fill="x", ipady=6, pady=(4, 12))

        estilos.etiqueta(formulario, "Contraseña").pack(fill="x")
        self.campo_contrasena = estilos.campo(formulario, self.var_contrasena, show="•")
        self.campo_contrasena.pack(fill="x", ipady=6, pady=(4, 6))

        tk.Checkbutton(
            formulario, text="Mostrar contraseña", variable=self.var_mostrar,
            command=self.alternar_contrasena, bg=estilos.PANEL, fg=estilos.TEXTO_SECUNDARIO,
            selectcolor=estilos.CAMPO, activebackground=estilos.PANEL,
            activeforeground=estilos.TEXTO, font=estilos.FUENTE_CHICA, bd=0,
            highlightthickness=0, anchor="w",
        ).pack(fill="x", pady=(0, 14))

        self.boton_ingresar = estilos.boton_primario(formulario, "INGRESAR", self.ingresar)
        self.boton_ingresar.pack(fill="x")

        tk.Label(formulario, textvariable=self.var_mensaje, bg=estilos.PANEL, fg=estilos.ERROR,
                 font=estilos.FUENTE_NORMAL, wraplength=300, justify="center").pack(fill="x", pady=(12, 0))

        self.campo_usuario.bind("<Return>", lambda _: self.campo_contrasena.focus_set())
        self.campo_contrasena.bind("<Return>", self.ingresar)
        self.campo_usuario.focus_set()

    def alternar_contrasena(self):
        self.campo_contrasena.config(show="" if self.var_mostrar.get() else "•")

    def ingresar(self, _evento=None):
        usuario = self.var_usuario.get().strip()
        contrasena = self.var_contrasena.get()
        if not usuario or not contrasena:
            self.var_mensaje.set("Completá usuario y contraseña")
            return

        self.var_mensaje.set("")
        self.boton_ingresar.config(state="disabled", text="INGRESANDO...")
        self.update_idletasks()

        try:
            operador = cliente_api.login(usuario, contrasena)
        except cliente_api.CredencialesInvalidas as error:
            self.var_mensaje.set(str(error))
            self.var_contrasena.set("")
            self.campo_contrasena.focus_set()
        except cliente_api.ErrorApi as error:
            self.var_mensaje.set(str(error))
        else:
            self.al_ingresar(operador)
            return

        self.boton_ingresar.config(state="normal", text="INGRESAR")


class PantallaPrincipal(tk.Frame):
    """Esqueleto de la pantalla principal: se completa en los próximos incrementos."""

    def __init__(self, padre, operador, al_cerrar_sesion):
        super().__init__(padre, bg=estilos.FONDO)
        self.al_cerrar_sesion = al_cerrar_sesion
        self.var_reloj = tk.StringVar()
        self._id_reloj = None

        # Barra superior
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

        tk.Frame(self, bg=estilos.BORDE, height=1).pack(fill="x")

        # Cuerpo (placeholder)
        cuerpo = estilos.panel(self)
        cuerpo.pack(fill="both", expand=True, padx=18, pady=14)
        estilos.titulo_seccion(cuerpo, "Pantalla principal").pack(fill="x")
        tk.Label(cuerpo, text=f"Bienvenido, {operador['nombre']}.", bg=estilos.PANEL,
                 fg=estilos.TEXTO, font=(estilos.FUENTE, 14)).pack(pady=(40, 6))
        tk.Label(cuerpo, text="Conexión a dispositivos, módulos de diagnóstico e historial "
                              "se incorporan en los próximos incrementos.",
                 bg=estilos.PANEL, fg=estilos.TEXTO_SECUNDARIO, font=estilos.FUENTE_NORMAL).pack()

        # Barra inferior
        pie = tk.Frame(self, bg=estilos.FONDO)
        pie.pack(fill="x", padx=18, pady=(0, 8))
        tk.Label(pie, text=f"Usuario: {operador['usuario']}", bg=estilos.FONDO,
                 fg=estilos.TEXTO_SECUNDARIO, font=estilos.FUENTE_CHICA).pack(side="left")
        tk.Label(pie, text="TerminalLess — Trabajo Final UTN-INSPT", bg=estilos.FONDO,
                 fg=estilos.TEXTO_SECUNDARIO, font=estilos.FUENTE_CHICA).pack(side="right")

        self.actualizar_reloj()

    def actualizar_reloj(self):
        self.var_reloj.set(datetime.now().strftime("%d/%m/%Y  %H:%M:%S"))
        self._id_reloj = self.after(1000, self.actualizar_reloj)

    def destroy(self):
        if self._id_reloj is not None:
            self.after_cancel(self._id_reloj)
        super().destroy()


class App(tk.Tk):
    def __init__(self):
        super().__init__()
        self.title("TerminalLess")
        self.configure(bg=estilos.FONDO)
        self.protocol("WM_DELETE_WINDOW", self.salir)
        self.pantalla = None
        self.mostrar_login()

    def _cambiar_pantalla(self, pantalla, ancho, alto, redimensionable):
        if self.pantalla is not None:
            self.pantalla.destroy()
        self.pantalla = pantalla
        self.pantalla.pack(fill="both", expand=True)

        # Tamaños pensados a 96 DPI; se escalan si Windows tiene zoom (125 %, 150 %...)
        escala = self.winfo_fpixels("1i") / 96
        # ...sin pasarse del 90 % de la pantalla (si no, el pie queda fuera de vista)
        ancho = min(int(ancho * escala), int(self.winfo_screenwidth() * 0.9))
        alto = min(int(alto * escala), int(self.winfo_screenheight() * 0.85))
        x = (self.winfo_screenwidth() - ancho) // 2
        y = (self.winfo_screenheight() - alto) // 3
        self.geometry(f"{ancho}x{alto}+{x}+{y}")
        self.resizable(redimensionable, redimensionable)
        self.minsize(int(ancho * 0.8), int(alto * 0.8))

    def mostrar_login(self):
        self._cambiar_pantalla(PantallaLogin(self, self.mostrar_principal), 480, 560, False)

    def mostrar_principal(self, operador):
        self._cambiar_pantalla(PantallaPrincipal(self, operador, self.cerrar_sesion), 1280, 800, True)

    def cerrar_sesion(self):
        try:
            cliente_api.logout()
        except cliente_api.ErrorApi:
            pass  # si el backend no responde, igual se descarta el token local
        self.mostrar_login()

    def salir(self):
        try:
            cliente_api.logout()
        except cliente_api.ErrorApi:
            pass
        self.destroy()


if __name__ == "__main__":
    if sys.platform == "win32":
        try:  # evita que Windows escale la ventana y se vea borrosa en pantallas con zoom
            import ctypes
            ctypes.windll.shcore.SetProcessDpiAwareness(1)
        except (AttributeError, OSError):
            pass
    App().mainloop()
