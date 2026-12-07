"""Pestaña Administración: el Administrador de Servidores gestiona usuarios, dispositivos (con sus
credenciales SSH) y permisos desde la aplicación, y consulta la auditoría (RF 10 a 12). Desde el
2026-11-05 también los comandos de cada módulo y la apariencia de los reportes PDF.

Las contraseñas de los equipos se escriben acá pero nunca se muestran: el backend no las
devuelve, solo informa si las credenciales están vigentes o revocadas.
"""
import base64
import tkinter as tk
from pathlib import Path
from tkinter import filedialog, ttk
from tkinter import font as tkfont

import cliente_api
import estilos
from comun import agrupar_en_carpetas, en_segundo_plano, hora_local

SECCIONES = (("usuarios", "USUARIOS"), ("dispositivos", "DISPOSITIVOS"), ("permisos", "PERMISOS"),
             ("modulos", "MÓDULOS"), ("pdf", "REPORTES PDF"), ("auditoria", "AUDITORÍA"))


def _tabla(padre, columnas):
    """Treeview con barra de desplazamiento. columnas: [(id, título, ancho relativo)]."""
    marco = tk.Frame(padre, bg=estilos.CAMPO)
    tabla = ttk.Treeview(marco, columns=[c[0] for c in columnas], show="headings", selectmode="browse", height=6)
    for clave, titulo, ancho in columnas:
        tabla.heading(clave, text=titulo, anchor="w")
        tabla.column(clave, width=ancho * 10, minwidth=50, anchor="w", stretch=True)
    tabla.tag_configure("apagado", foreground=estilos.TEXTO_SECUNDARIO)
    tabla.tag_configure("alerta", foreground=estilos.ERROR)
    barra = ttk.Scrollbar(marco, orient="vertical", command=tabla.yview)
    tabla.configure(yscrollcommand=barra.set)
    tabla.pack(side="left", fill="both", expand=True)
    barra.pack(side="right", fill="y")
    return marco, tabla


def _fila_formulario(formulario, fila, etiqueta, widget):
    estilos.etiqueta(formulario, etiqueta).grid(row=fila, column=0, sticky="w", pady=4, padx=(0, 10))
    widget.grid(row=fila, column=1, sticky="ew", pady=4, ipady=3)
    return widget


class _Seccion(tk.Frame):
    """Lista a la izquierda, formulario a la derecha y una línea de avisos."""

    def __init__(self, padre, titulo_lista, titulo_formulario, desplazable=True):
        super().__init__(padre, bg=estilos.FONDO)
        self.columnconfigure(0, weight=3)
        self.columnconfigure(1, weight=2)
        self.rowconfigure(0, weight=1)
        self.panel_lista = estilos.panel(self)
        self.panel_lista.grid(row=0, column=0, sticky="nsew", padx=(0, 14))
        estilos.titulo_seccion(self.panel_lista, titulo_lista).pack(fill="x")
        self.panel_formulario = estilos.panel(self)
        self.panel_formulario.grid(row=0, column=1, sticky="nsew")
        self.var_titulo_formulario = tk.StringVar(value=titulo_formulario)
        encabezado = tk.Frame(self.panel_formulario, bg=estilos.PANEL)
        encabezado.pack(fill="x")
        tk.Label(encabezado, textvariable=self.var_titulo_formulario, bg=estilos.PANEL, fg=estilos.TITULO_SECCION,
                 font=estilos.FUENTE_TITULO_SECCION, anchor="w").pack(fill="x", padx=14, pady=(10, 8))
        tk.Frame(self.panel_formulario, bg=estilos.BORDE, height=1).pack(fill="x")
        # El aviso va siempre abajo y a la vista; el formulario, si no entra, se desplaza
        self.var_aviso = tk.StringVar()
        self.etiqueta_aviso = tk.Label(self.panel_formulario, textvariable=self.var_aviso, bg=estilos.PANEL,
                                       fg=estilos.TEXTO_SECUNDARIO, font=estilos.FUENTE_CHICA, anchor="w",
                                       justify="left", width=1)
        self.etiqueta_aviso.pack(side="bottom", fill="x", padx=14, pady=(0, 10))
        self.etiqueta_aviso.bind("<Configure>", lambda e: self.etiqueta_aviso.config(wraplength=e.width))
        if desplazable:
            contenedor = estilos.Desplazable(self.panel_formulario)
            contenedor.pack(fill="both", expand=True)
            padre_formulario = contenedor.interior
        else:
            padre_formulario = self.panel_formulario
        self.formulario = tk.Frame(padre_formulario, bg=estilos.PANEL)
        self.formulario.pack(fill="x", padx=14, pady=12)
        self.formulario.columnconfigure(1, weight=1)

    def avisar(self, texto, es_error=False):
        self.var_aviso.set(texto)
        self.etiqueta_aviso.config(fg=estilos.ERROR if es_error else estilos.OK)

    def resultado(self, mensaje_ok, al_terminar=None):
        """Callback para en_segundo_plano: avisa el resultado y, si salió bien, recarga."""
        def manejar(valor, error):
            if error is not None:
                self.avisar(str(error), es_error=True)
                return
            self.avisar(mensaje_ok)
            if al_terminar:
                al_terminar(valor)
        return manejar

    def botones(self, fila, *botones):
        """Fila de botones del formulario; si no entran a lo ancho, siguen en otro renglón."""
        marco = estilos.FilaAdaptable(self.formulario)
        marco.grid(row=fila, column=0, columnspan=2, sticky="ew", pady=(10, 0))
        self._botones = getattr(self, "_botones", {})
        for texto, comando, primario in botones:
            crear = estilos.boton_primario if primario else estilos.boton_secundario
            self._botones[texto] = crear(marco, texto, comando)
            marco.agregar(self._botones[texto])
        return marco


class SeccionUsuarios(_Seccion):
    def __init__(self, padre, usuario_actual):
        super().__init__(padre, "Usuarios", "Nuevo usuario")
        self.usuario_actual = usuario_actual
        self.usuarios = {}       # usuario -> datos
        self.editando = None     # usuario que se está editando, o None si es uno nuevo
        marco, self.tabla = _tabla(self.panel_lista, [("usuario", "Usuario", 12), ("nombre", "Nombre", 20),
                                                      ("roles", "Roles", 18), ("estado", "Estado", 10)])
        marco.pack(fill="both", expand=True, padx=14, pady=14)
        self.tabla.bind("<<TreeviewSelect>>", self._al_seleccionar)

        f = self.formulario
        self.var_usuario, self.var_nombre = tk.StringVar(), tk.StringVar()
        self.var_clave, self.var_clave2 = tk.StringVar(), tk.StringVar()
        self.var_operador, self.var_admin = tk.BooleanVar(value=True), tk.BooleanVar()
        self.campo_usuario = _fila_formulario(f, 0, "Usuario", estilos.campo(f, self.var_usuario))
        _fila_formulario(f, 1, "Nombre completo", estilos.campo(f, self.var_nombre))
        _fila_formulario(f, 2, "Contraseña", estilos.campo(f, self.var_clave, show="•"))
        _fila_formulario(f, 3, "Repetir contraseña", estilos.campo(f, self.var_clave2, show="•"))
        self.var_ayuda_clave = tk.StringVar()
        tk.Label(f, textvariable=self.var_ayuda_clave, bg=estilos.PANEL, fg=estilos.TEXTO_SECUNDARIO,
                 font=estilos.FUENTE_CHICA, anchor="w").grid(row=4, column=1, sticky="w")
        roles = tk.Frame(f, bg=estilos.PANEL)
        roles.grid(row=5, column=0, columnspan=2, sticky="w", pady=(8, 0))
        estilos.etiqueta(roles, "Roles:").pack(side="left", padx=(0, 10))
        estilos.casilla(roles, "Operador", self.var_operador).pack(side="left", padx=(0, 14))
        estilos.casilla(roles, "Administrador", self.var_admin).pack(side="left")
        self.botones(6, ("GUARDAR", self.guardar, True), ("NUEVO", self.nuevo, False),
                     ("DAR DE BAJA", self.alternar_baja, False), ("ELIMINAR", self.eliminar, False))
        self.nuevo()

    def cargar(self):
        en_segundo_plano(self, cliente_api.usuarios, self._mostrar)

    def _mostrar(self, usuarios, error):
        if error is not None:
            self.avisar(f"No se pudo cargar la lista de usuarios. {error}", True)
            return
        self.usuarios = {u["usuario"]: u for u in usuarios}
        seleccion = self.editando
        self.tabla.delete(*self.tabla.get_children())
        for u in usuarios:
            roles = " + ".join(n for n, tiene in (("Operador", u["es_operador"]),
                                                  ("Administrador", u["es_administrador"])) if tiene)
            fila = self.tabla.insert("", "end", iid=u["usuario"], tags=() if u["activo"] else ("apagado",),
                                     values=(u["usuario"], u["nombre"], roles,
                                             "Activo" if u["activo"] else "Dado de baja"))
            if u["usuario"] == seleccion:
                self.tabla.selection_set(fila)

    def nuevo(self):
        self.editando = None
        self.tabla.selection_remove(*self.tabla.selection())
        self.var_titulo_formulario.set("NUEVO USUARIO")
        for variable in (self.var_usuario, self.var_nombre, self.var_clave, self.var_clave2):
            variable.set("")
        self.var_operador.set(True)
        self.var_admin.set(False)
        self.campo_usuario.config(state="normal")
        self.var_ayuda_clave.set("")
        self._botones["DAR DE BAJA"].config(state="disabled", text="DAR DE BAJA")
        self._botones["ELIMINAR"].config(state="disabled")

    def _al_seleccionar(self, _evento):
        seleccion = self.tabla.selection()
        if not seleccion:
            return
        u = self.usuarios[seleccion[0]]
        if u["usuario"] != self.editando:
            self.var_aviso.set("")  # al recargar la lista se vuelve a seleccionar el mismo: el aviso queda
        self.editando = u["usuario"]
        self.var_titulo_formulario.set(f"USUARIO: {u['usuario'].upper()}")
        self.var_usuario.set(u["usuario"])
        self.campo_usuario.config(state="disabled")  # el usuario identifica a la persona: no se cambia
        self.var_nombre.set(u["nombre"])
        self.var_clave.set("")
        self.var_clave2.set("")
        self.var_ayuda_clave.set("Dejala vacía para no cambiarla.")
        self.var_operador.set(u["es_operador"])
        self.var_admin.set(u["es_administrador"])
        self._botones["DAR DE BAJA"].config(state="normal", text="DAR DE BAJA" if u["activo"] else "REACTIVAR")
        self._botones["ELIMINAR"].config(state="normal")

    def guardar(self):
        nombre, clave = self.var_nombre.get().strip(), self.var_clave.get()
        if clave != self.var_clave2.get():
            self.avisar("Las contraseñas no coinciden.", True)
            return
        if not self.var_operador.get() and not self.var_admin.get():
            self.avisar("Elegí al menos un rol: operador, administrador o los dos.", True)
            return
        if self.editando is None:
            usuario = self.var_usuario.get().strip()
            if not usuario or not nombre or not clave:
                self.avisar("Completá usuario, nombre y contraseña.", True)
                return
            accion = lambda: cliente_api.crear_usuario(usuario, nombre, clave, self.var_operador.get(),
                                                       self.var_admin.get())
            mensaje = f"Usuario '{usuario}' creado."
            self.editando = usuario
        else:
            usuario = self.editando
            cambios = {"nombre": nombre, "es_operador": self.var_operador.get(),
                       "es_administrador": self.var_admin.get()}
            if clave:
                cambios["contrasena"] = clave
            accion = lambda: cliente_api.modificar_usuario(usuario, **cambios)
            mensaje = f"Usuario '{usuario}' guardado."
        self.var_clave.set("")
        self.var_clave2.set("")
        en_segundo_plano(self, accion, self.resultado(mensaje, lambda _v: self.cargar()))

    def alternar_baja(self):
        u = self.usuarios.get(self.editando)
        if u is None:
            return
        if u["activo"]:
            if not estilos.confirmar(self, "Dar de baja", f"¿Dar de baja a '{u['usuario']}'? No va a poder "
                                     "entrar y sus sesiones abiertas se cierran en el momento. Después se lo "
                                     "puede reactivar.", aceptar="DAR DE BAJA", tipo="advertencia"):
                return
            accion, mensaje = (lambda: cliente_api.baja_usuario(u["usuario"])), f"'{u['usuario']}' dado de baja."
        else:
            accion, mensaje = (lambda: cliente_api.reactivar_usuario(u["usuario"])), f"'{u['usuario']}' reactivado."

        def al_terminar(datos):
            self.cargar()
            self._botones["DAR DE BAJA"].config(text="DAR DE BAJA" if datos["activo"] else "REACTIVAR")
        en_segundo_plano(self, accion, self.resultado(mensaje, al_terminar))


    def eliminar(self):
        u = self.usuarios.get(self.editando)
        if u is None:
            return
        if not estilos.confirmar(
                self, "Eliminar usuario",
                f"¿Eliminar a '{u['usuario']}' ({u['nombre']})?\n\n"
                "Deja de aparecer en la lista, no puede volver a entrar y se borran sus permisos. "
                "Lo que hizo (conexiones, diagnósticos, reportes) sigue en el "
                "historial con su nombre.\n\nNo se puede deshacer. Si solo querés que no entre por un "
                "tiempo, usá Dar de baja.", aceptar="ELIMINAR", tipo="peligro"):
            return

        def al_terminar(datos, error):
            if error is not None:
                self.avisar(str(error), es_error=True)
                return
            self.nuevo()
            self.avisar(f"Usuario '{u['usuario']}' eliminado" + (
                " (no tenía historial: se borró por completo)." if datos["resultado"] == "borrado"
                else ". Su historial se conserva."))
            self.cargar()
        en_segundo_plano(self, lambda: cliente_api.eliminar_usuario(u["usuario"]), al_terminar)


class SeccionDispositivos(_Seccion):
    def __init__(self, padre, catalogo):
        super().__init__(padre, "Dispositivos", "Nuevo dispositivo")
        self.fabricantes = catalogo["fabricantes"]
        self.nombres_tipo = {t["id"]: t["nombre"] for f in self.fabricantes for t in f["tipos"]}
        self.dispositivos = {}
        self.editando = None  # id del dispositivo, o None si es uno nuevo
        marco, self.tabla = _tabla(self.panel_lista, [
            ("nombre", "Nombre", 13), ("host", "Dirección", 12), ("puerto", "Puerto", 5),
            ("plataforma", "Fabricante / tipo", 14), ("credenciales", "Credenciales", 10),
            ("habilitados", "Operadores", 7)])
        marco.pack(fill="both", expand=True, padx=14, pady=14)
        self.tabla.bind("<<TreeviewSelect>>", self._al_seleccionar)

        f = self.formulario
        self.var_nombre, self.var_host, self.var_puerto = tk.StringVar(), tk.StringVar(), tk.StringVar(value="22")
        _fila_formulario(f, 0, "Nombre", estilos.campo(f, self.var_nombre))
        _fila_formulario(f, 1, "Dirección IP / host", estilos.campo(f, self.var_host))
        _fila_formulario(f, 2, "Puerto SSH", estilos.campo(f, self.var_puerto))
        self.combo_fabricante = _fila_formulario(f, 3, "Fabricante", estilos.desplegable(f))
        self.combo_fabricante.config(values=[x["nombre"] for x in self.fabricantes], state="readonly")
        self.combo_fabricante.bind("<<ComboboxSelected>>", lambda _e: self._actualizar_tipos())
        self.combo_tipo = _fila_formulario(f, 4, "Tipo", estilos.desplegable(f))
        tk.Label(f, text="CREDENCIALES SSH (no se muestran nunca)", bg=estilos.PANEL, fg=estilos.TITULO_SECCION,
                 font=estilos.FUENTE_CHICA, anchor="w").grid(row=5, column=0, columnspan=2, sticky="w", pady=(12, 2))
        self.var_usuario_ssh, self.var_clave, self.var_clave2, self.var_secret = (tk.StringVar() for _ in range(4))
        _fila_formulario(f, 6, "Usuario SSH", estilos.campo(f, self.var_usuario_ssh))
        _fila_formulario(f, 7, "Contraseña SSH", estilos.campo(f, self.var_clave, show="•"))
        _fila_formulario(f, 8, "Repetir contraseña", estilos.campo(f, self.var_clave2, show="•"))
        _fila_formulario(f, 9, "Enable secret (opcional)", estilos.campo(f, self.var_secret, show="•"))
        self.var_ayuda = tk.StringVar()
        ayuda = tk.Label(f, textvariable=self.var_ayuda, bg=estilos.PANEL, fg=estilos.TEXTO_SECUNDARIO,
                         font=estilos.FUENTE_CHICA, anchor="w", justify="left", width=1)
        ayuda.grid(row=10, column=1, sticky="ew")
        ayuda.bind("<Configure>", lambda e: ayuda.config(wraplength=e.width))  # corta línea si no entra
        self.botones(11, ("GUARDAR", self.guardar, True), ("PROBAR CONEXIÓN", self.probar, False),
                     ("NUEVO", self.nuevo, False), ("REVOCAR CREDENCIALES", self.revocar, False),
                     ("ELIMINAR", self.eliminar, False))
        self.nuevo()

    def _actualizar_tipos(self, tipo_id=None):
        fabricante = self.fabricantes[self.combo_fabricante.current()]
        self.combo_tipo.config(values=[t["nombre"] for t in fabricante["tipos"]], state="readonly")
        ids = [t["id"] for t in fabricante["tipos"]]
        self.combo_tipo.current(ids.index(tipo_id) if tipo_id in ids else 0)

    def cargar(self):
        en_segundo_plano(self, cliente_api.dispositivos_admin, self._mostrar)

    def _mostrar(self, dispositivos, error):
        if error is not None:
            self.avisar(f"No se pudo cargar el inventario. {error}", True)
            return
        self.dispositivos = {d["id"]: d for d in dispositivos}
        self.tabla.delete(*self.tabla.get_children())
        nombres_fab = {x["id"]: x["nombre"] for x in self.fabricantes}
        for d in dispositivos:
            fila = self.tabla.insert("", "end", iid=str(d["id"]), tags=() if d["credenciales_vigentes"] else ("alerta",),
                                     values=(d["nombre"], d["host"], d["puerto"],
                                             f"{nombres_fab.get(d['fabricante'], d['fabricante'])} / "
                                             f"{self.nombres_tipo.get(d['tipo'], d['tipo'])}",
                                             "Vigentes" if d["credenciales_vigentes"] else "REVOCADAS",
                                             d["operadores_habilitados"]))
            if d["id"] == self.editando:
                self.tabla.selection_set(fila)

    def _limpiar_credenciales(self):
        for variable in (self.var_usuario_ssh, self.var_clave, self.var_clave2, self.var_secret):
            variable.set("")

    def nuevo(self):
        self.editando = None
        self.tabla.selection_remove(*self.tabla.selection())
        self.var_titulo_formulario.set("NUEVO DISPOSITIVO")
        self.var_nombre.set("")
        self.var_host.set("")
        self.var_puerto.set("22")
        self.combo_fabricante.config(state="readonly")
        self.combo_fabricante.current(0)
        self._actualizar_tipos()
        self._limpiar_credenciales()
        self.var_ayuda.set("Usuario y contraseña SSH obligatorios en el alta.")
        self._botones["REVOCAR CREDENCIALES"].config(state="disabled")
        self._botones["ELIMINAR"].config(state="disabled")

    def _al_seleccionar(self, _evento):
        seleccion = self.tabla.selection()
        if not seleccion:
            return
        d = self.dispositivos[int(seleccion[0])]
        if d["id"] != self.editando:
            self.var_aviso.set("")
        self.editando = d["id"]
        self.var_titulo_formulario.set(f"DISPOSITIVO: {d['nombre']}")
        self.var_nombre.set(d["nombre"])
        self.var_host.set(d["host"])
        self.var_puerto.set(str(d["puerto"]))
        ids = [x["id"] for x in self.fabricantes]
        self.combo_fabricante.current(ids.index(d["fabricante"]) if d["fabricante"] in ids else 0)
        self._actualizar_tipos(d["tipo"])
        # Fabricante y tipo no se cambian: si el equipo es otro, se da de alta uno nuevo
        self.combo_fabricante.config(state="disabled")
        self.combo_tipo.config(state="disabled")
        self._limpiar_credenciales()
        self.var_ayuda.set("Dejá las credenciales vacías para no cambiarlas.")
        self._botones["REVOCAR CREDENCIALES"].config(state="normal" if d["credenciales_vigentes"] else "disabled")
        self._botones["ELIMINAR"].config(state="normal")

    def guardar(self):
        nombre, host = self.var_nombre.get().strip(), self.var_host.get().strip()
        try:
            puerto = int(self.var_puerto.get())
            assert 1 <= puerto <= 65535
        except (ValueError, AssertionError):
            self.avisar("El puerto tiene que ser un número entre 1 y 65535.", True)
            return
        usuario_ssh, clave, secret = self.var_usuario_ssh.get().strip(), self.var_clave.get(), self.var_secret.get()
        if clave != self.var_clave2.get():
            self.avisar("Las contraseñas no coinciden.", True)
            return
        if not nombre or not host:
            self.avisar("Completá nombre y dirección.", True)
            return
        con_credenciales = bool(usuario_ssh or clave)
        if (self.editando is None or con_credenciales) and not (usuario_ssh and clave):
            self.avisar("Completá usuario y contraseña SSH.", True)
            return
        if self.editando is None:
            fabricante = self.fabricantes[self.combo_fabricante.current()]
            tipo = fabricante["tipos"][self.combo_tipo.current()]["id"]
            accion = lambda: cliente_api.crear_dispositivo(nombre, host, puerto, fabricante["id"], tipo,
                                                           usuario_ssh, clave, secret)
            mensaje = f"Dispositivo '{nombre}' creado. Habilitá a los operadores en Permisos."
        else:
            dispositivo_id = self.editando

            def accion():
                resultado = cliente_api.modificar_dispositivo(dispositivo_id, nombre, host, puerto)
                if con_credenciales:
                    resultado = cliente_api.cargar_credenciales(dispositivo_id, usuario_ssh, clave, secret)
                return resultado
            mensaje = f"Dispositivo '{nombre}' guardado" + (" con credenciales nuevas." if con_credenciales else ".")
        self._limpiar_credenciales()

        def al_terminar(_datos):
            # Guardado: el formulario vuelve a quedar vacío, listo para otro alta (pedido de Juan,
            # 2026-10-16). Para seguir editando el mismo equipo, se lo vuelve a elegir de la lista.
            self.nuevo()
            self.cargar()
        en_segundo_plano(self, accion, self.resultado(mensaje, al_terminar))

    def probar(self):
        """Prueba la conexión SSH con lo que está en el formulario, sin guardar (2026-11-23): así un
        usuario o una contraseña mal cargados se ven en el momento y no cuando un operador se conecta."""
        host = self.var_host.get().strip()
        try:
            puerto = int(self.var_puerto.get())
            assert 1 <= puerto <= 65535
        except (ValueError, AssertionError):
            self.avisar("El puerto tiene que ser un número entre 1 y 65535.", True)
            return
        usuario_ssh, clave, secret = self.var_usuario_ssh.get().strip(), self.var_clave.get(), self.var_secret.get()
        if clave != self.var_clave2.get():
            self.avisar("Las contraseñas no coinciden.", True)
            return
        if not host:
            self.avisar("Completá la dirección del equipo.", True)
            return
        if not (usuario_ssh and clave) and (self.editando is None or usuario_ssh or clave):
            self.avisar("Completá usuario y contraseña SSH (o dejalos vacíos para probar con las guardadas).", True)
            return
        fabricante = self.fabricantes[self.combo_fabricante.current()]
        tipo = fabricante["tipos"][self.combo_tipo.current()]["id"]
        boton = self._botones["PROBAR CONEXIÓN"]
        boton.config(state="disabled", text="PROBANDO...")
        self.avisar(f"Probando la conexión SSH con {host}:{puerto}...")

        def al_terminar(resultado, error):
            boton.config(state="normal", text="PROBAR CONEXIÓN")
            if error is not None:
                self.avisar(str(error), es_error=True)
            elif not resultado["exitosa"]:
                self.avisar(f"✗ {resultado['mensaje']}", es_error=True)
            else:
                info = resultado["informacion"] or {}
                datos = ", ".join(f"{etiqueta} {info[clave_]}" for clave_, etiqueta in
                                  (("hostname", "nombre"), ("modelo", "modelo"), ("version", "versión"))
                                  if info.get(clave_))
                self.avisar(f"✓ Conexión exitosa{': ' + datos if datos else ''}. Ya se puede guardar.")
        en_segundo_plano(self, lambda: cliente_api.probar_dispositivo(
            host, puerto, fabricante["id"], tipo, usuario_ssh, clave, secret, self.editando), al_terminar)

    def revocar(self):
        d = self.dispositivos.get(self.editando)
        if d is None or not estilos.confirmar(
                self, "Revocar credenciales", f"¿Revocar las credenciales de '{d['nombre']}'? Nadie va a "
                "poder conectarse a ese equipo hasta que cargues otras.", aceptar="REVOCAR", tipo="peligro"):
            return
        en_segundo_plano(self, lambda: cliente_api.revocar_credenciales(d["id"]),
                         self.resultado(f"Credenciales de '{d['nombre']}' revocadas.", lambda _v: self.cargar()))

    def eliminar(self):
        d = self.dispositivos.get(self.editando)
        if d is None or not estilos.confirmar(
                self, "Eliminar dispositivo",
                f"¿Eliminar '{d['nombre']}' ({d['host']})?\n\n"
                "Deja de aparecer en el inventario y nadie se puede conectar. Se borran sus credenciales "
                "y sus permisos. Los diagnósticos y reportes que "
                "se hicieron sobre el equipo siguen en el historial con su nombre.\n\nNo se puede deshacer. "
                "Si solo querés cortar el acceso por un tiempo, usá Revocar credenciales.",
                aceptar="ELIMINAR", tipo="peligro"):
            return

        def al_terminar(datos, error):
            if error is not None:
                self.avisar(str(error), es_error=True)
                return
            self.nuevo()
            self.avisar(f"Dispositivo '{d['nombre']}' eliminado" + (
                " (no tenía historial: se borró por completo)." if datos["resultado"] == "borrado"
                else ". Su historial se conserva."))
            self.cargar()
        en_segundo_plano(self, lambda: cliente_api.eliminar_dispositivo(d["id"]), al_terminar)


class SeccionPermisos(_Seccion):
    """Elegís un usuario y tildás los equipos que puede usar. Cada casilla se aplica en el momento.

    Los equipos se muestran en carpetas fabricante ▸ tipo, armadas solas a partir de cada
    dispositivo (pedido de Juan, 2026-10-12)."""

    def __init__(self, padre, catalogo):
        # Sin desplazamiento: el árbol de equipos ocupa todo el alto y tiene su propia barra
        super().__init__(padre, "Operadores", "Equipos habilitados", desplazable=False)
        self.fabricantes = catalogo["fabricantes"]
        self.usuarios, self.dispositivos, self.permisos = [], {}, set()
        self.elegido = None
        self.carpetas = {}      # iid de cada carpeta del árbol -> (nombre, ids de sus dispositivos)
        self.cerradas = set()   # carpetas que el administrador cerró (se respetan al redibujar)
        marco, self.tabla = _tabla(self.panel_lista, [("usuario", "Usuario", 12), ("nombre", "Nombre", 20),
                                                      ("equipos", "Equipos habilitados", 10)])
        marco.pack(fill="both", expand=True, padx=14, pady=14)
        self.tabla.bind("<<TreeviewSelect>>", self._al_seleccionar)
        self.var_ayuda = tk.StringVar(value="Elegí un operador de la lista.")
        tk.Label(self.formulario, textvariable=self.var_ayuda, bg=estilos.PANEL, fg=estilos.TEXTO_SECUNDARIO,
                 font=estilos.FUENTE_CHICA, anchor="w", justify="left").grid(row=0, column=0, sticky="w")

        # Árbol de equipos: ocupa todo el alto del panel
        self.formulario.pack_configure(fill="both", expand=True)
        self.formulario.columnconfigure(0, weight=1)
        self.formulario.columnconfigure(1, weight=0)
        self.formulario.rowconfigure(1, weight=1)
        marco = tk.Frame(self.formulario, bg=estilos.CAMPO)
        marco.grid(row=1, column=0, sticky="nsew", pady=(8, 0))
        self.arbol = ttk.Treeview(marco, show="tree", selectmode="none", height=10)
        self.arbol.column("#0", width=260, stretch=True)
        self.arbol.tag_configure("carpeta", foreground=estilos.TITULO_SECCION, font=estilos.FUENTE_TITULO_SECCION)
        self.arbol.tag_configure("habilitado", foreground=estilos.TEXTO)
        self.arbol.tag_configure("deshabilitado", foreground=estilos.TEXTO_SECUNDARIO)
        barra = ttk.Scrollbar(marco, orient="vertical", command=self.arbol.yview)
        self.arbol.configure(yscrollcommand=barra.set)
        self.arbol.pack(side="left", fill="both", expand=True)
        barra.pack(side="right", fill="y")
        self.arbol.bind("<Button-1>", self._al_hacer_clic)
        self.arbol.bind("<space>", lambda _e: self._alternar(self.arbol.focus()))
        self.arbol.bind("<<TreeviewOpen>>", lambda _e: self.cerradas.discard(self.arbol.focus()))
        self.arbol.bind("<<TreeviewClose>>", lambda _e: self.cerradas.add(self.arbol.focus()))

    def cargar(self):
        en_segundo_plano(self, lambda: (cliente_api.usuarios(), cliente_api.dispositivos_admin(),
                                        cliente_api.permisos()), self._mostrar)

    def _mostrar(self, datos, error):
        if error is not None:
            self.avisar(f"No se pudieron cargar los permisos. {error}", True)
            return
        usuarios, dispositivos, permisos = datos
        self.dispositivos = {d["id"]: d for d in dispositivos}
        # Los permisos aplican a quien ejecuta diagnósticos: usuarios activos con el rol de operador
        self.usuarios = [u for u in usuarios if u["es_operador"] and u["activo"]]
        self.permisos = {(p["usuario"], p["dispositivo_id"]) for p in permisos}
        self.tabla.delete(*self.tabla.get_children())
        for u in self.usuarios:
            cantidad = sum(1 for usuario, _ in self.permisos if usuario == u["usuario"])
            self.tabla.insert("", "end", iid=u["usuario"], values=(u["usuario"], u["nombre"], cantidad))
        if self.elegido in {u["usuario"] for u in self.usuarios}:
            self.tabla.selection_set(self.elegido)
        else:
            self.elegido = None
        self._dibujar_arbol()

    def _al_seleccionar(self, _evento):
        seleccion = self.tabla.selection()
        if seleccion:
            self.elegido = seleccion[0]
            self.var_aviso.set("")
            self._dibujar_arbol()

    def _dibujar_arbol(self):
        self.arbol.delete(*self.arbol.get_children())
        self.carpetas = {}
        if self.elegido is None:
            self.var_titulo_formulario.set("EQUIPOS HABILITADOS")
            self.var_ayuda.set("Elegí un operador de la lista.")
            return
        self.var_titulo_formulario.set(f"EQUIPOS HABILITADOS: {self.elegido.upper()}")
        self.var_ayuda.set("Hacé clic en un equipo para habilitarlo o quitarlo. Se aplica en el momento: el "
                           "equipo aparece o desaparece de la lista del operador."
                           if self.dispositivos else "No hay dispositivos registrados.")
        for id_fabricante, fabricante, tipos in agrupar_en_carpetas(self.dispositivos.values(), self.fabricantes):
            carpeta = f"f:{id_fabricante}"
            self.arbol.insert("", "end", iid=carpeta, open=carpeta not in self.cerradas, tags=("carpeta",))
            self.carpetas[carpeta] = (fabricante, [d["id"] for _i, _n, lista in tipos for d in lista])
            for id_tipo, tipo, lista in tipos:
                subcarpeta = f"t:{id_fabricante}:{id_tipo}"
                self.arbol.insert(carpeta, "end", iid=subcarpeta, open=subcarpeta not in self.cerradas,
                                  tags=("carpeta",))
                self.carpetas[subcarpeta] = (tipo, [d["id"] for d in lista])
                for d in lista:
                    self.arbol.insert(subcarpeta, "end", iid=str(d["id"]))
        self._actualizar_textos()

    def _actualizar_textos(self):
        """Casilla de cada equipo y 'habilitados de total' en cada carpeta, sin redibujar el árbol."""
        habilitados = {i for u, i in self.permisos if u == self.elegido}
        for carpeta, (nombre, ids) in self.carpetas.items():
            self.arbol.item(carpeta, text=f"{nombre}   ({len(habilitados & set(ids))} de {len(ids)})")
        for d in self.dispositivos.values():
            if self.arbol.exists(str(d["id"])):
                tiene = d["id"] in habilitados
                self.arbol.item(str(d["id"]), text=f"{'☑' if tiene else '☐'}  {d['nombre']}   {d['host']}",
                                tags=("habilitado" if tiene else "deshabilitado",))

    def _al_hacer_clic(self, evento):
        fila = self.arbol.identify_row(evento.y)
        if fila and not fila.startswith(("f:", "t:")):
            self.arbol.focus(fila)
            self._alternar(fila)
            return "break"
        return None  # en una carpeta: abre o cierra como siempre

    def _alternar(self, fila):
        if not fila or fila.startswith(("f:", "t:")) or self.elegido is None:
            return
        dispositivo = self.dispositivos[int(fila)]
        usuario = self.elegido
        clave = (usuario, dispositivo["id"])
        habilitar = clave not in self.permisos
        if habilitar:
            accion = lambda: cliente_api.otorgar_permiso(usuario, dispositivo["id"])
            mensaje = f"'{usuario}' puede usar {dispositivo['nombre']}."
        else:
            accion = lambda: cliente_api.quitar_permiso(usuario, dispositivo["id"])
            mensaje = f"'{usuario}' ya no puede usar {dispositivo['nombre']}."

        def aplicar(habilitado):
            (self.permisos.add if habilitado else self.permisos.discard)(clave)
            if self.elegido == usuario:
                self._actualizar_textos()
            if self.tabla.exists(usuario):
                self.tabla.set(usuario, "equipos", sum(1 for u, _ in self.permisos if u == usuario))

        aplicar(habilitar)  # la casilla cambia ya; si el backend lo rechaza, vuelve a como estaba

        def manejar(valor, error):
            if error is not None:
                aplicar(not habilitar)
            self.resultado(mensaje)(valor, error)
        en_segundo_plano(self, accion, manejar)


class SeccionModulos(_Seccion):
    """Comandos de cada módulo por plataforma (2026-11-05): el administrador los activa o desactiva,
    les cambia el orden y agrega comandos propios de lectura. Cada cambio vale solo para esa
    combinación fabricante + tipo + módulo y se aplica al tocar GUARDAR."""

    def __init__(self, padre, catalogo):
        super().__init__(padre, "Módulos por plataforma", "Comandos del módulo", desplazable=False)
        self.catalogo = catalogo
        self.nombres_modulo = {m["id"]: m["nombre"] for m in catalogo["modulos"]}
        self.personalizados = set()
        self.elegido = None   # (fabricante, tipo, módulo)
        self.comandos = []    # lista que se está editando
        self.original = []    # como la devolvió el backend

        marco = tk.Frame(self.panel_lista, bg=estilos.CAMPO)
        marco.pack(fill="both", expand=True, padx=14, pady=14)
        self.arbol = ttk.Treeview(marco, show="tree", selectmode="browse", height=10)
        self.arbol.column("#0", width=240, stretch=True)
        self.arbol.tag_configure("carpeta", foreground=estilos.TITULO_SECCION, font=estilos.FUENTE_TITULO_SECCION)
        self.arbol.tag_configure("cambiado", foreground=estilos.ADVERTENCIA)
        barra = ttk.Scrollbar(marco, orient="vertical", command=self.arbol.yview)
        self.arbol.configure(yscrollcommand=barra.set)
        self.arbol.pack(side="left", fill="both", expand=True)
        barra.pack(side="right", fill="y")
        self.arbol.bind("<<TreeviewSelect>>", self._al_elegir_modulo)

        f = self.formulario
        f.pack_configure(fill="both", expand=True)
        f.columnconfigure(0, weight=1)
        f.columnconfigure(1, weight=0)
        f.rowconfigure(1, weight=1)
        self.var_ayuda = tk.StringVar(value="Elegí un módulo del árbol.")
        ayuda = tk.Label(f, textvariable=self.var_ayuda, bg=estilos.PANEL, fg=estilos.TEXTO_SECUNDARIO,
                         font=estilos.FUENTE_CHICA, anchor="w", justify="left", width=1)
        ayuda.grid(row=0, column=0, columnspan=2, sticky="ew")
        ayuda.bind("<Configure>", lambda e: ayuda.config(wraplength=e.width))
        marco = tk.Frame(f, bg=estilos.CAMPO)
        marco.grid(row=1, column=0, columnspan=2, sticky="nsew", pady=(8, 0))
        self.tabla = ttk.Treeview(marco, columns=("activo", "comando", "clase", "origen"), show="headings",
                                  selectmode="browse", height=10)
        letra = tkfont.Font(font=estilos.FUENTE_NORMAL)  # anchos según la letra: con zoom de Windows no se cortan
        for clave, titulo, muestra, estirar in (("activo", "", "☑", False), ("comando", "Comando", "show interfaces", True),
                                               ("clase", "Tipo", "Complementario", False),
                                               ("origen", "Origen", "Catálogo", False)):
            ancho = letra.measure(muestra) + 28
            self.tabla.heading(clave, text=titulo, anchor="w")
            self.tabla.column(clave, width=ancho, minwidth=ancho, anchor="w", stretch=estirar)
        self.tabla.tag_configure("inactivo", foreground=estilos.TEXTO_SECUNDARIO)
        barra = ttk.Scrollbar(marco, orient="vertical", command=self.tabla.yview)
        self.tabla.configure(yscrollcommand=barra.set)
        self.tabla.pack(side="left", fill="both", expand=True)
        barra.pack(side="right", fill="y")
        self.tabla.bind("<Button-1>", self._al_hacer_clic)
        self.tabla.bind("<space>", lambda _e: self._alternar_elegido())

        agregar = tk.Frame(f, bg=estilos.PANEL)
        agregar.grid(row=2, column=0, columnspan=2, sticky="ew", pady=(10, 0))
        estilos.etiqueta(agregar, "Comando nuevo").pack(side="left", padx=(0, 8))
        self.var_nuevo = tk.StringVar()
        limite = (self.register(lambda nuevo: len(nuevo) <= 200), "%P")
        self.campo_nuevo = estilos.campo(agregar, self.var_nuevo, validate="key", validatecommand=limite)
        self.campo_nuevo.pack(side="left", fill="x", expand=True, ipady=3)
        self.campo_nuevo.bind("<Return>", lambda _e: self._agregar())
        self.var_opcional = tk.BooleanVar(value=False)
        estilos.casilla(agregar, "Complementario", self.var_opcional).pack(side="left", padx=8)
        self.boton_agregar = estilos.boton_secundario(agregar, "AGREGAR", self._agregar)
        self.boton_agregar.pack(side="left")
        self.botones(3, ("SUBIR", lambda: self._mover(-1), False), ("BAJAR", lambda: self._mover(1), False),
                     ("ACTIVAR / DESACTIVAR", self._alternar_elegido, False), ("QUITAR", self._quitar, False))
        self.botones(4, ("GUARDAR", self._guardar, True), ("DESCARTAR CAMBIOS", self._descartar, False),
                     ("RESTAURAR DE FÁBRICA", self._restaurar, False))
        self._habilitar(False)

    # --- Árbol de módulos ---

    def _nombre(self, clave):
        fabricante, tipo, modulo = clave
        datos = next(x for x in self.catalogo["fabricantes"] if x["id"] == fabricante)
        nombre_tipo = next(x["nombre"] for x in datos["tipos"] if x["id"] == tipo)
        return f"{datos['nombre']} / {nombre_tipo} / {self.nombres_modulo.get(modulo, modulo)}"

    def cargar(self):
        en_segundo_plano(self, cliente_api.modulos_personalizados, self._mostrar_arbol)

    def _mostrar_arbol(self, lista, error):
        if error is not None:
            self.avisar(f"No se pudieron cargar los módulos. {error}", True)
            return
        self.personalizados = {(m["fabricante"], m["tipo"], m["modulo"]) for m in lista}
        if not self.arbol.get_children():
            for fabricante in self.catalogo["fabricantes"]:
                carpeta = f"f:{fabricante['id']}"
                self.arbol.insert("", "end", iid=carpeta, text=fabricante["nombre"], open=True, tags=("carpeta",))
                for tipo in fabricante["tipos"]:
                    subcarpeta = f"t:{fabricante['id']}:{tipo['id']}"
                    self.arbol.insert(carpeta, "end", iid=subcarpeta, open=True, tags=("carpeta",))
                    for modulo in tipo["modulos"]:
                        self.arbol.insert(subcarpeta, "end", iid=f"m:{fabricante['id']}:{tipo['id']}:{modulo}")
        self._textos_arbol()
        if self.elegido is not None and not self._hay_cambios():
            self._cargar_modulo(self.elegido)

    def _textos_arbol(self):
        for fabricante in self.catalogo["fabricantes"]:
            for tipo in fabricante["tipos"]:
                cambiados = 0
                for modulo in tipo["modulos"]:
                    cambiado = (fabricante["id"], tipo["id"], modulo) in self.personalizados
                    cambiados += cambiado
                    self.arbol.item(f"m:{fabricante['id']}:{tipo['id']}:{modulo}",
                                    text=self.nombres_modulo.get(modulo, modulo) + ("   ✎ cambiado" if cambiado else ""),
                                    tags=("cambiado",) if cambiado else ())
                self.arbol.item(f"t:{fabricante['id']}:{tipo['id']}",
                                text=tipo["nombre"] + (f"   ({cambiados} cambiado{'s' if cambiados != 1 else ''})"
                                                       if cambiados else ""))

    def _al_elegir_modulo(self, _evento):
        seleccion = self.arbol.selection()
        if not seleccion or not seleccion[0].startswith("m:"):
            return
        clave = tuple(seleccion[0].split(":")[1:])
        if clave == self.elegido:
            return
        if self._hay_cambios() and not estilos.confirmar(
                self, "Cambios sin guardar",
                f"Hay cambios sin guardar en {self._nombre(self.elegido)}. ¿Descartarlos?",
                "DESCARTAR", "VOLVER", tipo="advertencia"):
            self.arbol.selection_set("m:" + ":".join(self.elegido))
            return
        self._cargar_modulo(clave)

    def _cargar_modulo(self, clave):
        self.elegido = clave
        self.var_titulo_formulario.set(f"COMANDOS: {self._nombre(clave).upper()}")
        en_segundo_plano(self, lambda: cliente_api.modulo_admin(*clave),
                         lambda datos, error: self._mostrar_modulo(clave, datos, error))

    def _mostrar_modulo(self, clave, datos, error):
        if clave != self.elegido:
            return  # llegó tarde: ya eligió otro módulo
        if error is not None:
            self.avisar(f"No se pudo cargar el módulo. {error}", True)
            return
        self.original = [dict(c) for c in datos["comandos"]]
        self.comandos = [dict(c) for c in datos["comandos"]]
        self.var_ayuda.set(f"Se ejecutan en este orden. Clic en la casilla (o espacio) para activar o desactivar "
                           f"un comando. Los cambios valen solo para {self._nombre(clave)} y se aplican al tocar "
                           f"GUARDAR. Los propios tienen que ser de lectura.")
        self.var_aviso.set("")
        self._habilitar(True)
        self._dibujar()

    # --- Lista de comandos ---

    def _dibujar(self, elegir=None):
        self.tabla.delete(*self.tabla.get_children())
        for i, c in enumerate(self.comandos):
            self.tabla.insert("", "end", iid=str(i), tags=() if c["activo"] else ("inactivo",), values=(
                "☑" if c["activo"] else "☐", c["comando"], "Complementario" if c["opcional"] else "Base",
                "Propio" if c["propio"] else "Catálogo"))
        if elegir is not None and 0 <= elegir < len(self.comandos):
            self.tabla.selection_set(str(elegir))
            self.tabla.focus(str(elegir))
            self.tabla.see(str(elegir))
        activos = sum(c["activo"] for c in self.comandos)
        self.var_titulo_formulario.set(f"COMANDOS: {self._nombre(self.elegido).upper()}   "
                                       f"({activos} de {len(self.comandos)} activos)")
        if self._hay_cambios():
            self.var_aviso.set("Hay cambios sin guardar.")
            self.etiqueta_aviso.config(fg=estilos.ADVERTENCIA)

    def _hay_cambios(self):
        return self.elegido is not None and self.comandos != self.original

    def _indice(self):
        seleccion = self.tabla.selection()
        if not seleccion:
            self.avisar("Elegí un comando de la lista.", True)
            return None
        return int(seleccion[0])

    def _al_hacer_clic(self, evento):
        fila = self.tabla.identify_row(evento.y)
        if fila and self.tabla.identify_column(evento.x) == "#1":
            self.tabla.selection_set(fila)
            self._alternar(int(fila))
            return "break"
        return None

    def _alternar(self, i):
        self.comandos[i]["activo"] = not self.comandos[i]["activo"]
        self._dibujar(elegir=i)

    def _alternar_elegido(self):
        i = self._indice()
        if i is not None:
            self._alternar(i)

    def _mover(self, paso):
        i = self._indice()
        if i is None or not 0 <= i + paso < len(self.comandos):
            return
        self.comandos[i], self.comandos[i + paso] = self.comandos[i + paso], self.comandos[i]
        self._dibujar(elegir=i + paso)

    def _quitar(self):
        i = self._indice()
        if i is None:
            return
        if not self.comandos[i]["propio"]:
            self.avisar("Los comandos del catálogo no se quitan: se desactivan.", True)
            return
        del self.comandos[i]
        self._dibujar(elegir=min(i, len(self.comandos) - 1))

    def _agregar(self):
        texto = " ".join(self.var_nuevo.get().split())
        if not texto or self.elegido is None:
            return
        if any(c["comando"].lower() == texto.lower() for c in self.comandos):
            self.avisar("Ese comando ya está en el módulo.", True)
            return
        self.comandos.append({"comando": texto, "opcional": bool(self.var_opcional.get()), "activo": True,
                              "propio": True})
        self.var_nuevo.set("")
        self._dibujar(elegir=len(self.comandos) - 1)

    def _aplicado(self, clave, mensaje):
        """Callback de GUARDAR y RESTAURAR: muestra lo que quedó y marca el módulo en el árbol."""
        def manejar(datos, error):
            if error is not None:
                self.avisar(str(error), True)
                return
            (self.personalizados.add if datos["personalizado"] else self.personalizados.discard)(clave)
            self._textos_arbol()
            if clave == self.elegido:
                self._mostrar_modulo(clave, datos, None)
            self.avisar(mensaje(datos))
        return manejar

    def _guardar(self):
        if self.elegido is None:
            return
        clave, lista = self.elegido, [dict(c) for c in self.comandos]
        en_segundo_plano(self, lambda: cliente_api.guardar_modulo(*clave, lista), self._aplicado(
            clave, lambda d: "Guardado: se aplica desde el próximo diagnóstico de este módulo." if d["personalizado"]
            else "Guardado: el módulo quedó como en el catálogo."))

    def _descartar(self):
        self.comandos = [dict(c) for c in self.original]
        self._dibujar()
        self.var_aviso.set("")

    def _restaurar(self):
        if self.elegido is None:
            return
        clave = self.elegido
        if not estilos.confirmar(self, "Restaurar de fábrica",
                                 f"{self._nombre(clave)} vuelve a los comandos del catálogo, todos activos y en "
                                 f"su orden. Los comandos propios se pierden.", "RESTAURAR", "CANCELAR",
                                 tipo="advertencia"):
            return
        en_segundo_plano(self, lambda: cliente_api.restaurar_modulo(*clave),
                         self._aplicado(clave, lambda _d: "Restaurado: el módulo quedó como en el catálogo."))

    def _habilitar(self, habilitado):
        estado = "normal" if habilitado else "disabled"
        for boton in self._botones.values():
            boton.config(state=estado)
        self.boton_agregar.config(state=estado)
        self.campo_nuevo.config(state=estado)


class SeccionPdf(_Seccion):
    """Apariencia de los reportes PDF (2026-11-05): título y logo de la empresa. Los reportes ya
    creados conservan la que tenían: volver a descargarlos da el mismo archivo."""

    def __init__(self, padre):
        super().__init__(padre, "Vista previa del encabezado", "APARIENCIA DE LOS REPORTES PDF")
        self.logo_actual, self.tipo_actual = None, None   # lo guardado
        self.logo_nuevo = None                            # (bytes, tipo) elegido y todavía sin guardar
        self.quitar = False
        self.imagen = None                                # referencia para que Tk no la borre

        previa = tk.Frame(self.panel_lista, bg="white", highlightthickness=1, highlightbackground=estilos.BORDE)
        previa.pack(fill="x", padx=14, pady=(14, 8))
        previa.columnconfigure(0, weight=1)
        self.etiqueta_titulo = tk.Label(previa, bg="white", fg="#1F4E8C", font=(estilos.FUENTE, 15, "bold"),
                                        anchor="w")
        self.etiqueta_titulo.grid(row=0, column=0, sticky="w", padx=14, pady=(12, 0))
        tk.Label(previa, text="Reporte de diagnóstico - Herramienta de diagnóstico para dispositivos de red",
                 bg="white", fg="#5A5A5A", font=(estilos.FUENTE, 8), anchor="w").grid(
            row=1, column=0, sticky="w", padx=14, pady=(0, 12))
        self.etiqueta_logo = tk.Label(previa, bg="white", fg="#5A5A5A", font=(estilos.FUENTE, 8))
        self.etiqueta_logo.grid(row=0, column=1, rowspan=2, sticky="e", padx=14)
        nota = tk.Label(self.panel_lista, bg=estilos.PANEL, fg=estilos.TEXTO_SECUNDARIO, font=estilos.FUENTE_CHICA,
                        anchor="w", justify="left", width=1,
                        text="Así empieza cada página del reporte. Los reportes ya creados conservan la apariencia "
                             "con la que se crearon: volver a descargarlos da el mismo archivo.")
        nota.pack(fill="x", padx=14)
        nota.bind("<Configure>", lambda e: nota.config(wraplength=e.width))

        f = self.formulario
        self.var_titulo = tk.StringVar()
        limite = (self.register(lambda nuevo: len(nuevo) <= 60), "%P")
        _fila_formulario(f, 0, "Título", estilos.campo(f, self.var_titulo, validate="key", validatecommand=limite))
        estilos.etiqueta(f, "Vacío = TerminalLess. Por ejemplo, el nombre de la empresa.", secundaria=True).grid(
            row=1, column=1, sticky="w")
        self.var_logo = tk.StringVar(value="Sin logo")
        estilos.etiqueta(f, "Logo").grid(row=2, column=0, sticky="w", pady=(12, 4), padx=(0, 10))
        estilos.etiqueta(f, "", textvariable=self.var_logo).grid(row=2, column=1, sticky="w", pady=(12, 4))
        self.botones(3, ("ELEGIR LOGO…", self._elegir_logo, False), ("QUITAR LOGO", self._quitar_logo, False))
        estilos.etiqueta(f, "PNG o JPG, hasta 1 MB. Va arriba a la derecha de cada página.", secundaria=True).grid(
            row=4, column=1, sticky="w", pady=(4, 0))
        self.botones(5, ("GUARDAR", self._guardar, True), ("RESTAURAR DE FÁBRICA", self._restaurar, False))
        self.var_titulo.trace_add("write", lambda *_: self._previa())

    def cargar(self):
        def leer():
            apariencia = cliente_api.apariencia_pdf()
            return apariencia, (cliente_api.logo_pdf() if apariencia["tiene_logo"] else None)
        en_segundo_plano(self, leer, self._mostrar)

    def _mostrar(self, datos, error):
        if error is not None:
            self.avisar(f"No se pudo cargar la apariencia del PDF. {error}", True)
            return
        apariencia, logo = datos
        self.logo_actual, self.tipo_actual = logo, apariencia["logo_tipo"]
        self.logo_nuevo, self.quitar = None, False
        self.var_titulo.set(apariencia["titulo"] or "")
        self.var_logo.set({"png": "Logo PNG cargado", "jpeg": "Logo JPG cargado"}.get(self.tipo_actual, "Sin logo")
                          if logo else "Sin logo")
        self._previa()

    def _logo_en_pantalla(self):
        if self.quitar:
            return None, None
        return self.logo_nuevo if self.logo_nuevo else (self.logo_actual, self.tipo_actual)

    def _previa(self):
        self.etiqueta_titulo.config(text=self.var_titulo.get().strip() or "TerminalLess")
        datos, tipo = self._logo_en_pantalla()
        self.imagen = None
        if datos and tipo == "png":
            try:
                imagen = tk.PhotoImage(data=base64.b64encode(datos).decode("ascii"))
                factor = max(1, -(-imagen.width() // 160), -(-imagen.height() // 52))  # entra en 160 x 52
                self.imagen = imagen.subsample(factor)
            except tk.TclError:
                self.imagen = None
        if self.imagen is not None:
            self.etiqueta_logo.config(image=self.imagen, text="")
        else:
            self.etiqueta_logo.config(image="", text="Logo JPG\n(se ve en el PDF)" if datos else "")

    def _elegir_logo(self):
        ruta = filedialog.askopenfilename(parent=self, title="Elegir logo",
                                          filetypes=[("Imágenes PNG o JPG", "*.png *.jpg *.jpeg")])
        if not ruta:
            return
        datos = Path(ruta).read_bytes()
        tipo = "png" if datos[:8] == b"\x89PNG\r\n\x1a\n" else "jpeg" if datos[:3] == b"\xff\xd8\xff" else None
        if tipo is None:
            self.avisar("El archivo no es una imagen PNG o JPG.", True)
            return
        if len(datos) > 1024 * 1024:
            self.avisar("El logo puede pesar hasta 1 MB.", True)
            return
        self.logo_nuevo, self.quitar = (datos, tipo), False
        self.var_logo.set(f"{Path(ruta).name} (falta guardar)")
        self._previa()
        self.avisar("Tocá GUARDAR para aplicarlo a los reportes nuevos.")

    def _quitar_logo(self):
        self.logo_nuevo, self.quitar = None, True
        self.var_logo.set("Sin logo (falta guardar)")
        self._previa()

    def _guardar(self):
        titulo = self.var_titulo.get().strip()
        logo = self.logo_nuevo[0] if self.logo_nuevo else None
        quitar = self.quitar
        en_segundo_plano(self, lambda: cliente_api.guardar_apariencia_pdf(titulo, logo, quitar), self.resultado(
            "Guardado: los reportes que se exporten desde ahora salen con esta apariencia.", lambda _v: self.cargar()))

    def _restaurar(self):
        if not estilos.confirmar(self, "Restaurar de fábrica",
                                 "Los reportes nuevos van a salir con el título TerminalLess y sin logo, como "
                                 "al principio. Los reportes ya creados no cambian.", "RESTAURAR", "CANCELAR",
                                 tipo="advertencia"):
            return
        en_segundo_plano(self, cliente_api.restaurar_apariencia_pdf, self.resultado(
            "Restaurado: los reportes nuevos salen con el título TerminalLess y sin logo.",
            lambda _v: self.cargar()))


class SeccionAuditoria(tk.Frame):
    def __init__(self, padre):
        super().__init__(padre, bg=estilos.FONDO)
        panel = estilos.panel(self)
        panel.pack(fill="both", expand=True)
        encabezado = tk.Frame(panel, bg=estilos.PANEL)
        encabezado.pack(fill="x", padx=14, pady=(8, 8))
        tk.Label(encabezado, text="REGISTRO DE ACCIONES ADMINISTRATIVAS", bg=estilos.PANEL,
                 fg=estilos.TITULO_SECCION, font=estilos.FUENTE_TITULO_SECCION).pack(side="left")
        estilos.boton_secundario(encabezado, "ACTUALIZAR", self.cargar).pack(side="right")
        self.var_cantidad = tk.StringVar()
        tk.Label(encabezado, textvariable=self.var_cantidad, bg=estilos.PANEL, fg=estilos.TEXTO_SECUNDARIO,
                 font=estilos.FUENTE_CHICA).pack(side="right", padx=10)
        tk.Frame(panel, bg=estilos.BORDE, height=1).pack(fill="x")
        marco, self.tabla = _tabla(panel, [("fecha", "Fecha", 13), ("quien", "Administrador", 14),
                                           ("accion", "Acción", 15), ("objeto", "Sobre", 13), ("detalle", "Detalle", 30)])
        marco.pack(fill="both", expand=True, padx=14, pady=14)

    def cargar(self):
        en_segundo_plano(self, cliente_api.auditoria, self._mostrar)

    def _mostrar(self, registros, error):
        if error is not None:
            self.var_cantidad.set(f"No se pudo cargar la auditoría. {error}")
            return
        self.tabla.delete(*self.tabla.get_children())
        for r in registros:
            self.tabla.insert("", "end", values=(hora_local(r["fecha"], "%d/%m/%Y %H:%M:%S"), r["administrador_usuario"],
                                                 r["accion"], r["objeto"], r["detalle"] or ""))
        self.var_cantidad.set(f"{len(registros)} acciones (las más recientes primero)")


class VistaAdministracion(tk.Frame):
    def __init__(self, padre, catalogo, usuario_actual):
        super().__init__(padre, bg=estilos.FONDO)
        selector = tk.Frame(self, bg=estilos.FONDO)
        selector.pack(fill="x", pady=(0, 10))
        tk.Label(selector, text="ADMINISTRACIÓN:", bg=estilos.FONDO, fg=estilos.TITULO_SECCION,
                 font=estilos.FUENTE_TITULO_SECCION).pack(side="left")
        self.opciones = {}
        for clave, texto in SECCIONES:
            opcion = tk.Label(selector, text=texto, bg=estilos.FONDO, font=estilos.FUENTE_TITULO_SECCION,
                              padx=10, cursor="hand2")
            opcion.pack(side="left")
            opcion.bind("<Button-1>", lambda _e, c=clave: self.mostrar(c))
            self.opciones[clave] = opcion
        self.secciones = {
            "usuarios": SeccionUsuarios(self, usuario_actual),
            "dispositivos": SeccionDispositivos(self, catalogo),
            "permisos": SeccionPermisos(self, catalogo),
            "modulos": SeccionModulos(self, catalogo),
            "pdf": SeccionPdf(self),
            "auditoria": SeccionAuditoria(self),
        }
        self.actual = None
        self.mostrar("usuarios")

    def mostrar(self, clave):
        if self.actual is not None:
            self.secciones[self.actual].pack_forget()
        self.actual = clave
        self.secciones[clave].pack(fill="both", expand=True)
        for c, opcion in self.opciones.items():
            activa = c == clave
            opcion.config(fg=estilos.TEXTO if activa else estilos.TEXTO_SECUNDARIO,
                          font=(*estilos.FUENTE_TITULO_SECCION[:2], "bold underline") if activa
                          else estilos.FUENTE_TITULO_SECCION)
        self.secciones[clave].cargar()  # siempre lo último, por si otro administrador cambió algo

    def actualizar(self):
        self.secciones[self.actual].cargar()
