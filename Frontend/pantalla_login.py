import tkinter as tk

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
