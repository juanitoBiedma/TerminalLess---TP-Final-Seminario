import sys
import tkinter as tk

import cliente_api
import estilos
from pantalla_login import PantallaLogin
from pantalla_principal import PantallaPrincipal


class App(tk.Tk):
    def __init__(self):
        super().__init__()
        self.title("TerminalLess")
        self.configure(bg=estilos.FONDO)
        estilos.configurar_ttk(self)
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
