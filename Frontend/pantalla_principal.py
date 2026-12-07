"""Pantalla principal, armada por partes siguiendo el prototipo (Figura 4.5 de la tesis).

Por ahora: elección del equipo entre los que el administrador habilitó al operador (desde el
2026-11-11; fabricante y tipo salen del equipo y habilitan los módulos compatibles, CP-03),
conexión al dispositivo (CP-04 a CP-06) y ejecución de módulos con el resultado en el área de salida (CP-07/CP-08).

Reporte en curso (pedido de Juan, 2026-10-04): cada módulo que termina se agrega abajo en el
área de salida. Al exportar, todos esos módulos forman un solo reporte PDF, que queda
registrado en el historial. Un reporte es de un solo equipo: al conectarse a otro, el reporte
sin exportar se descarta (los diagnósticos siguen guardados uno por uno). LIMPIAR también lo
descarta.
"""
import queue
import tkinter as tk
from datetime import datetime

import cliente_api
import estilos
from comun import (ESTADOS_FINALES, agrupar_en_carpetas, en_segundo_plano, exportar_reporte,
                   formatear_diagnostico, nombre_de_reporte)
from pantalla_administracion import VistaAdministracion
from pantalla_historial import VistaHistorial
from version import VERSION

SIN_DATO = "—"


def _cortar_segun_ancho(etiqueta):
    """Hace que el texto de la etiqueta corte línea según el ancho que tiene en pantalla.

    La etiqueta tiene que crearse con width=1 para que no ensanche la columna con su texto.
    """
    etiqueta.bind("<Configure>", lambda evento: etiqueta.config(wraplength=evento.width))


def _primera_oracion(texto):
    """Primera oración de un mensaje (los mensajes del backend empiezan por el motivo)."""
    oracion, separador, _ = texto.partition(". ")
    return oracion + "." if separador else texto


class TarjetaModulo(tk.Frame):
    """Botón grande de la grilla de módulos.

    Estados: incompatible con el tipo elegido (apagada), compatible pero sin conexión
    (visible, sin clic), activa (se puede elegir) y seleccionada.
    """

    def __init__(self, padre, modulo, al_elegir):
        super().__init__(padre, bg=estilos.BORDE, padx=1, pady=1)
        self.modulo = modulo
        self.al_elegir = al_elegir
        self.compatible = False
        self.activa = False
        self.seleccionada = False

        self.texto = tk.Label(self, text=modulo["nombre"].upper(), font=estilos.FUENTE_BOTON,
                              height=3, padx=6)
        self.texto.pack(fill="both", expand=True)

        for widget in (self, self.texto):
            widget.bind("<Button-1>", self._clic)
            widget.bind("<Enter>", lambda _: self._pintar(hover=True))
            widget.bind("<Leave>", lambda _: self._pintar())
        self._pintar()

    def configurar(self, compatible, activa):
        self.compatible = compatible
        self.activa = compatible and activa
        if not self.activa:
            self.seleccionada = False
        self._pintar()

    def seleccionar(self, seleccionada):
        self.seleccionada = seleccionada and self.activa
        self._pintar()

    def _clic(self, _evento):
        if self.activa:
            self.al_elegir(self.modulo)

    def _pintar(self, hover=False):
        cursor = "hand2" if self.activa else ""
        if not self.compatible:
            fondo, texto, borde = estilos.CAMPO, estilos.TEXTO_DESHABILITADO, estilos.BORDE
        elif not self.activa:
            fondo, texto, borde = estilos.SECUNDARIO, estilos.TEXTO_SECUNDARIO, estilos.BORDE
        elif self.seleccionada:
            fondo, texto, borde = estilos.SELECCIONADO, estilos.TEXTO, estilos.ACENTO
        else:
            fondo = estilos.SECUNDARIO_HOVER if hover else estilos.SECUNDARIO
            texto, borde = estilos.TEXTO, estilos.BORDE
        self.config(bg=borde, cursor=cursor)
        self.texto.config(bg=fondo, fg=texto, cursor=cursor)


class PantallaPrincipal(tk.Frame):
    def __init__(self, padre, operador, al_cerrar_sesion):
        super().__init__(padre, bg=estilos.FONDO)
        self.al_cerrar_sesion = al_cerrar_sesion
        self.usuario = operador
        # Roles (2026-10-04): un usuario puede ser operador, administrador o las dos cosas
        self.es_operador = operador.get("es_operador", True)
        self.es_administrador = operador.get("es_administrador", False)
        self.var_reloj = tk.StringVar()
        self._id_reloj = None
        self._id_mensajes = None
        self._conectando = False

        self.fabricantes = []   # catálogo recibido del backend
        self.fabricante = None  # fabricante elegido (dict del catálogo)
        self.tipo = None        # tipo de dispositivo elegido (dict del catálogo)
        self.modulo = None      # módulo elegido (dict del catálogo)
        self.conexion = None    # respuesta del backend al conectar, o None si no hay conexión
        self.tarjetas = {}      # id de módulo -> TarjetaModulo
        self.diagnostico_en_curso = None  # id del diagnóstico que se está esperando
        # Reporte en curso: {"dispositivo": {id, nombre, host}, "diagnosticos": [ids],
        # "modulos": [ids de módulo]}, o None si todavía no se ejecutó nada
        self.reporte = None
        self._marca_avance = None  # dónde empieza el aviso "Ejecutando..." en la consola
        self._dispositivo_en_curso = None  # equipo del módulo que se está ejecutando
        self._avisos = {}       # avisos finales que llegaron antes que la respuesta al pedido
        self._cola_todos = []   # «Ejecutar todos»: módulos que faltan, en orden (2026-11-23)
        self._repetir_al_conectar = None  # «Repetir» desde el historial: módulo a ejecutar al conectar
        self._total_todos = 0
        self.equipos = []       # equipos habilitados del operador (id, nombre, fabricante, tipo, host)
        self.equipo = None      # el equipo elegido en el desplegable
        self._canal_caido = False

        # Los avisos del backend llegan en otro hilo: se pasan a Tkinter por esta cola
        self._mensajes = queue.Queue()
        self.canal = cliente_api.CanalDeResultados(
            al_recibir=lambda mensaje: self._mensajes.put(("aviso", mensaje)),
            al_cambiar_estado=lambda conectado: self._mensajes.put(("canal", conectado)),
        )

        self.pestanas = {}  # nombre -> (etiqueta, línea de abajo)
        self._armar_barra_superior(operador)
        tk.Frame(self, bg=estilos.BORDE, height=1).pack(fill="x")
        self._armar_pie(operador)

        # Vista "Conexión": la pantalla de trabajo del prototipo (Figura 4.5)
        cuerpo = self.vista_conexion = tk.Frame(self, bg=estilos.FONDO)
        cuerpo.columnconfigure(1, weight=1)
        cuerpo.rowconfigure(1, weight=1)
        self._armar_columna_dispositivo(cuerpo)
        self._armar_modulos(cuerpo)
        self._armar_salida(cuerpo)
        self.vista_historial = None  # se crea al cargar el catálogo
        self.vista_admin = None      # ídem, solo para administradores
        self.vista_actual = None
        if self.es_operador:
            self.mostrar_vista("Conexión")

        self.actualizar_reloj()
        self._mostrar_desconectado()
        self.cargar_catalogo()
        self.canal.iniciar()
        self._revisar_mensajes()

    # --- Armado de la interfaz ---

    def _armar_barra_superior(self, operador):
        barra = tk.Frame(self, bg=estilos.FONDO)
        barra.pack(fill="x", padx=18, pady=(12, 10))

        marca = tk.Frame(barra, bg=estilos.FONDO)
        marca.pack(side="left")
        self._logo = estilos.logo(marca, estilos.FUENTE_LOGO_CHICO)
        self._logo.pack(anchor="w")
        self._subtitulo = tk.Label(marca, text="Herramienta de diagnóstico para dispositivos de red",
                                   bg=estilos.FONDO, fg=estilos.TEXTO_SECUNDARIO, font=estilos.FUENTE_CHICA)
        self._subtitulo.pack(anchor="w")

        navegacion = self._navegacion = tk.Frame(barra, bg=estilos.FONDO)
        navegacion.pack(side="left", padx=(60, 0), fill="y")
        visibles = (["Conexión", "Historial"] if self.es_operador else []) + \
                   (["Administración"] if self.es_administrador else [])
        for nombre in visibles:
            pestana = tk.Frame(navegacion, bg=estilos.FONDO, cursor="hand2")
            pestana.pack(side="left", padx=4, fill="y")
            etiqueta = tk.Label(pestana, text=nombre.upper(), bg=estilos.FONDO, font=estilos.FUENTE_BOTON,
                                padx=16, pady=6, cursor="hand2")
            etiqueta.pack(expand=True)
            linea = tk.Frame(pestana, height=3, bg=estilos.FONDO)
            linea.pack(fill="x", side="bottom")
            for widget in (pestana, etiqueta):
                widget.bind("<Button-1>", lambda _e, n=nombre: self.mostrar_vista(n))
            self.pestanas[nombre] = (etiqueta, linea)

        estado = self._estado = estilos.panel(barra)
        estado.pack(side="right")
        tk.Label(estado, text="●", bg=estilos.PANEL, fg=estilos.OK,
                 font=estilos.FUENTE_NORMAL).pack(side="left", padx=(12, 4), pady=8)
        self._nombre = tk.Label(estado, text=operador["nombre"], bg=estilos.PANEL, fg=estilos.TEXTO,
                                font=estilos.FUENTE_NORMAL)
        self._nombre.pack(side="left", padx=(0, 14))
        self._reloj = tk.Label(estado, textvariable=self.var_reloj, bg=estilos.PANEL, fg=estilos.TEXTO,
                               font=estilos.FUENTE_NORMAL)
        self._reloj.pack(side="left", padx=(0, 14))
        self._boton_salir = estilos.boton_secundario(estado, "CERRAR SESIÓN", self.cerrar_sesion)
        self._boton_salir.pack(side="left", padx=(0, 6), pady=6)
        self._compacta = None
        barra.bind("<Configure>", lambda e: self._acomodar_barra(e.width))

    def _acomodar_barra(self, ancho):
        """Si la ventana se angosta, la barra superior va sacando lo menos importante (primero
        el subtítulo, después el espacio antes de las pestañas, el reloj y el nombre) para que
        las pestañas y CERRAR SESIÓN queden siempre a la vista."""
        sub, logo, nav = self._subtitulo.winfo_reqwidth(), self._logo.winfo_reqwidth(), \
            self._navegacion.winfo_reqwidth()
        nombre, reloj = self._nombre.winfo_reqwidth() + 14, self._reloj.winfo_reqwidth() + 14
        fijo = nav + 12 + 4 + 16 + self._boton_salir.winfo_reqwidth() + 6 + 2 + 16  # punto, márgenes
        pasos = [  # (sin subtítulo, espacio antes de las pestañas, con reloj, con nombre)
            (False, 60, True, True), (True, 60, True, True), (True, 20, True, True),
            (True, 20, False, True), (True, 20, False, False)]
        elegido = pasos[-1]
        for sin_sub, espacio, con_reloj, con_nombre in pasos:
            necesario = (logo if sin_sub else max(logo, sub)) + espacio + fijo + \
                (reloj if con_reloj else 0) + (nombre if con_nombre else 0)
            if necesario <= ancho:
                elegido = (sin_sub, espacio, con_reloj, con_nombre)
                break
        if elegido == self._compacta:
            return
        self._compacta = elegido
        sin_sub, espacio, con_reloj, con_nombre = elegido
        if sin_sub:
            self._subtitulo.pack_forget()
        elif not self._subtitulo.winfo_manager():
            self._subtitulo.pack(anchor="w")
        self._navegacion.pack_configure(padx=(espacio, 0))
        self._nombre.pack_forget()
        self._reloj.pack_forget()
        # se vuelven a empaquetar en orden, antes del botón
        if con_nombre:
            self._nombre.pack(side="left", padx=(0, 14), before=self._boton_salir)
        if con_reloj:
            self._reloj.pack(side="left", padx=(0, 14), before=self._boton_salir)

    def _armar_pie(self, operador):
        pie = tk.Frame(self, bg=estilos.FONDO)
        pie.pack(side="bottom", fill="x", padx=18, pady=(0, 8))
        tk.Label(pie, text=f"Usuario: {operador['usuario']}", bg=estilos.FONDO,
                 fg=estilos.TEXTO_SECUNDARIO, font=estilos.FUENTE_CHICA).pack(side="left")
        tk.Label(pie, text=f"TerminalLess {VERSION} — Trabajo Final UTN-INSPT", bg=estilos.FONDO,
                 fg=estilos.TEXTO_SECUNDARIO, font=estilos.FUENTE_CHICA).pack(side="right")

    def _armar_columna_dispositivo(self, cuerpo):
        contenedor = estilos.Desplazable(cuerpo)
        contenedor.grid(row=0, column=0, rowspan=2, sticky="nsew", padx=(0, 14))
        columna = contenedor.interior

        # Conexión al dispositivo
        panel = estilos.panel(columna)
        panel.pack(fill="x")
        estilos.titulo_seccion(panel, "Conexión al dispositivo").pack(fill="x")
        formulario = tk.Frame(panel, bg=estilos.PANEL)
        formulario.pack(fill="x", padx=14, pady=(12, 14))

        # El operador elige el equipo de la lista de los que el administrador le habilitó, con el
        # nombre del inventario, en carpetas fabricante ▸ tipo; fabricante, tipo y dirección se
        # completan solos y no se escriben (2026-11-11, pedido de Juan: sin errores de tipeo ni
        # intentos contra equipos que no le corresponden)
        estilos.etiqueta(formulario, "Equipo").pack(fill="x")
        self.selector_equipos = estilos.SelectorEnCarpetas(
            formulario, self.al_elegir_equipo, texto_de=lambda e: f"{e['nombre']}    {e['host']}")
        self.selector_equipos.pack(fill="x", pady=(4, 10))
        self.selector_equipos.mostrar("")  # deshabilitado hasta que cargan los equipos

        estilos.etiqueta(formulario, "Fabricante").pack(fill="x")
        self.combo_fabricante = estilos.desplegable(formulario)  # solo muestra: queda deshabilitado
        self.combo_fabricante.pack(fill="x", pady=(4, 8))

        estilos.etiqueta(formulario, "Tipo de dispositivo").pack(fill="x")
        self.combo_tipo = estilos.desplegable(formulario)
        self.combo_tipo.pack(fill="x", pady=(4, 6))

        self.var_sistema = tk.StringVar()
        tk.Label(formulario, textvariable=self.var_sistema, bg=estilos.PANEL,
                 fg=estilos.TEXTO_SECUNDARIO, font=estilos.FUENTE_CHICA, anchor="w").pack(fill="x")

        estilos.etiqueta(formulario, "Dirección IP / Hostname").pack(fill="x", pady=(6, 0))
        self.var_host = tk.StringVar()
        self.campo_host = estilos.campo(formulario, self.var_host, width=28, state="disabled")
        self.campo_host.pack(fill="x", ipady=5, pady=(4, 14))

        botones = tk.Frame(formulario, bg=estilos.PANEL)
        botones.pack(fill="x")
        botones.columnconfigure((0, 1), weight=1, uniform="botones")
        self.boton_conectar = estilos.boton_primario(botones, "CONECTAR", self.conectar)
        self.boton_conectar.grid(row=0, column=0, sticky="ew", padx=(0, 4))
        self.boton_desconectar = estilos.boton_secundario(botones, "DESCONECTAR", self.al_tocar_desconectar)
        self.boton_desconectar.grid(row=0, column=1, sticky="ew", padx=(4, 0))

        # Información del dispositivo
        panel = estilos.panel(columna)
        panel.pack(fill="x", pady=(12, 0))
        estilos.titulo_seccion(panel, "Información del dispositivo").pack(fill="x")
        tabla = tk.Frame(panel, bg=estilos.PANEL)
        tabla.pack(fill="x", padx=14, pady=(8, 10))
        tabla.columnconfigure(1, weight=1)
        self.vars_info = {}
        campos = [("nombre", "Nombre"), ("hostname", "Hostname"),
                  ("modelo", "Modelo"), ("sistema_operativo", "Sistema operativo"),
                  ("version", "Versión"), ("uptime", "Tiempo activo")]
        for fila, (clave, etiqueta) in enumerate(campos):
            self.vars_info[clave] = tk.StringVar(value=SIN_DATO)
            tk.Label(tabla, text=f"{etiqueta}:", bg=estilos.PANEL, fg=estilos.TEXTO_SECUNDARIO,
                     font=estilos.FUENTE_CHICA, anchor="w").grid(row=fila, column=0, sticky="w", pady=1)
            valor = tk.Label(tabla, textvariable=self.vars_info[clave], bg=estilos.PANEL,
                             fg=estilos.TEXTO, font=estilos.FUENTE_CHICA, anchor="w", justify="left",
                             width=1)
            valor.grid(row=fila, column=1, sticky="ew", padx=(10, 0), pady=1)
            _cortar_segun_ancho(valor)

        # Estado de conexión
        panel = estilos.panel(columna)
        panel.pack(fill="x", pady=(12, 0))
        estilos.titulo_seccion(panel, "Estado de conexión").pack(fill="x")
        self.var_estado = tk.StringVar()
        self.var_detalle = tk.StringVar()
        self.etiqueta_estado = tk.Label(panel, textvariable=self.var_estado, bg=estilos.PANEL,
                                        font=estilos.FUENTE_NORMAL, anchor="w")
        self.etiqueta_estado.pack(fill="x", padx=14, pady=(8, 2))
        detalle = tk.Label(panel, textvariable=self.var_detalle, bg=estilos.PANEL,
                           fg=estilos.TEXTO_SECUNDARIO, font=estilos.FUENTE_CHICA, anchor="w",
                           justify="left", width=1)
        detalle.pack(fill="x", padx=14, pady=(0, 10))
        _cortar_segun_ancho(detalle)

    def _armar_modulos(self, cuerpo):
        panel = estilos.panel(cuerpo)
        panel.grid(row=0, column=1, sticky="ew", pady=(0, 14))
        estilos.titulo_seccion(panel, "Módulos de diagnóstico").pack(fill="x")
        self.grilla_modulos = tk.Frame(panel, bg=estilos.PANEL)
        self.grilla_modulos.pack(fill="x", padx=14, pady=14)

    def _armar_salida(self, cuerpo):
        panel = estilos.panel(cuerpo)
        panel.grid(row=1, column=1, sticky="nsew")

        encabezado = tk.Frame(panel, bg=estilos.PANEL)
        encabezado.pack(fill="x", padx=14, pady=8)
        self.var_titulo_salida = tk.StringVar(value="SALIDA DEL MÓDULO")
        titulo = tk.Label(encabezado, textvariable=self.var_titulo_salida, bg=estilos.PANEL,
                          fg=estilos.TITULO_SECCION, font=estilos.FUENTE_TITULO_SECCION)
        # Si la ventana es angosta, los botones bajan debajo del título en vez de cortarse
        botones = estilos.FilaAdaptable(encabezado, alinear="e")
        self.boton_ejecutar = estilos.boton_primario(botones, "▶  EJECUTAR MÓDULO", self.ejecutar)
        self.boton_ejecutar.config(state="disabled")
        # Todos los módulos compatibles, uno detrás del otro, en un mismo reporte (2026-11-23)
        self.boton_todos = estilos.boton_secundario(botones, "▶▶  EJECUTAR TODOS", self.ejecutar_todos)
        self.boton_todos.config(state="disabled")
        self.boton_limpiar = estilos.boton_secundario(botones, "LIMPIAR", self.limpiar_salida)
        self.boton_exportar = estilos.boton_secundario(botones, "EXPORTAR PDF", self.exportar)
        self.boton_exportar.config(state="disabled")
        botones.agregar(self.boton_ejecutar, self.boton_todos, self.boton_limpiar, self.boton_exportar)
        estilos.encabezado_adaptable(encabezado, titulo, botones)
        tk.Frame(panel, bg=estilos.BORDE, height=1).pack(fill="x")
        self.var_aviso = tk.StringVar()
        self.etiqueta_aviso = tk.Label(panel, textvariable=self.var_aviso, bg=estilos.PANEL,
                                       fg=estilos.TEXTO_SECUNDARIO, font=estilos.FUENTE_CHICA, anchor="e")
        self.etiqueta_aviso.pack(fill="x", padx=14, pady=(4, 0))

        marco, self.consola = estilos.consola(panel)
        marco.pack(fill="both", expand=True, padx=14, pady=14)

    def _crear_tarjetas(self, modulos):
        for modulo in modulos:
            self.tarjetas[modulo["id"]] = TarjetaModulo(self.grilla_modulos, modulo, self.al_elegir_modulo)
        self._columnas_modulos = None
        self.grilla_modulos.bind("<Configure>", lambda _e: self._acomodar_tarjetas())
        self._acomodar_tarjetas()

    def _acomodar_tarjetas(self):
        """Una fila de 8 tarjetas si entran sin cortar el nombre; si no, 4 por fila y, en
        ventanas muy angostas, 2 (responsive, pedido de Juan, 2026-10-12)."""
        tarjetas = list(self.tarjetas.values())
        ancho = self.grilla_modulos.winfo_width()
        minimo = max(t.winfo_reqwidth() for t in tarjetas) + 8  # 4 px de cada lado
        columnas = next((n for n in (len(tarjetas), 4, 2) if ancho <= 1 or n * minimo <= ancho), 2)
        if columnas == self._columnas_modulos:
            return
        self._columnas_modulos = columnas
        for columna in range(len(tarjetas)):
            self.grilla_modulos.columnconfigure(columna, weight=1 if columna < columnas else 0,
                                                uniform="modulos" if columna < columnas else "")
        for i, tarjeta in enumerate(tarjetas):
            tarjeta.grid(row=i // columnas, column=i % columnas, sticky="nsew", padx=4,
                         pady=(0 if i < columnas else 8, 0))

    # --- Utilidades ---

    def escribir_salida(self, *partes):
        estilos.escribir_consola(self.consola, *partes)

    def _informar(self, texto, es_error=False):
        """Indicaciones al operador. Si hay un reporte en curso no se borra la salida: el
        mensaje va a la línea de avisos."""
        if self.reporte:
            self._avisar(" ".join(texto.split()), es_error)
        else:
            self.escribir_salida((texto, "error" if es_error else "mensaje"))

    def _avisar(self, texto, es_error):
        self.var_aviso.set(texto)
        self.etiqueta_aviso.config(fg=estilos.ERROR if es_error else estilos.TEXTO_SECUNDARIO)

    def _actualizar_reporte(self):
        """Título del área de salida y botón Exportar según el reporte en curso."""
        if self.reporte:
            cantidad = len(self.reporte["diagnosticos"])
            self.var_titulo_salida.set(f"REPORTE EN CURSO:  {self.reporte['dispositivo']['nombre']}  ·  "
                                       f"{cantidad} MÓDULO{'S' if cantidad != 1 else ''}")
        elif self.modulo:
            self.var_titulo_salida.set(f"SALIDA DEL MÓDULO:  {self.modulo['nombre'].upper()}")
        else:
            self.var_titulo_salida.set("SALIDA DEL MÓDULO")
        exportable = self.reporte is not None and self.diagnostico_en_curso is None and not self._cola_todos
        self.boton_exportar.config(state="normal" if exportable else "disabled")

    def _descartar_reporte(self):
        self.reporte = None
        self._marca_avance = None
        self.var_aviso.set("")
        self._actualizar_reporte()

    def limpiar_salida(self):
        """Borra la salida y descarta el reporte en curso. Los diagnósticos siguen guardados
        uno por uno en el historial. También corta «Ejecutar todos» (el que está corriendo termina)."""
        self._cola_todos = []
        self.escribir_salida("")
        self._descartar_reporte()

    def exportar(self):
        if not self.reporte or self.diagnostico_en_curso is not None or self._cola_todos:
            return
        reporte = self.reporte
        nombre = nombre_de_reporte(reporte["dispositivo"]["nombre"], reporte["modulos"])
        exportar_reporte(self, list(reporte["diagnosticos"]), nombre, self._avisar,
                         lambda reporte_id, destino: self._al_exportar(reporte, reporte_id, destino))

    def _al_exportar(self, reporte, reporte_id, destino):
        cantidad = len(reporte["diagnosticos"])
        if self.reporte is reporte:  # el operador pudo haber limpiado mientras tanto
            self._descartar_reporte()
            self.escribir_salida(
                (f"✓ Reporte #{reporte_id} exportado: {reporte['dispositivo']['nombre']}, {cantidad} "
                 f"módulo{'s' if cantidad != 1 else ''}.\n\n", "exito"),
                (f"Guardado en: {destino}\n"
                 "Quedó registrado en el historial (pestaña Historial, vista Reportes).\n\n", "mensaje"),
                ("Los próximos módulos que ejecutes van a un reporte nuevo.", "secundario"))
        self._avisar(f"Reporte #{reporte_id} guardado: {destino.name}", False)

    def cerrar_sesion(self):
        if self.reporte and not self._confirmar_descarte("cerrar sesión"):
            return
        self.al_cerrar_sesion()

    def _confirmar_descarte(self, accion):
        cantidad = len(self.reporte["diagnosticos"])
        return estilos.confirmar(
            self, "Reporte sin exportar",
            f"Tenés {cantidad} módulo{'s' if cantidad != 1 else ''} de "
            f"{self.reporte['dispositivo']['nombre']} sin exportar.\n\n"
            f"Si vas a {accion}, ese reporte se descarta (los diagnósticos igual quedan "
            "guardados en el historial).\n\n¿Querés continuar?",
            aceptar="DESCARTAR Y SEGUIR", tipo="advertencia")

    def _actualizar_modulos(self):
        """Muestra los módulos compatibles con el tipo elegido (CP-03); solo se pueden usar
        con una conexión establecida (CP-05)."""
        compatibles = set(self.tipo["modulos"]) if self.tipo else set()
        self.modulo = None
        for id_modulo, tarjeta in self.tarjetas.items():
            tarjeta.configurar(id_modulo in compatibles, self.conexion is not None)
        self._actualizar_reporte()
        self._actualizar_boton_ejecutar()

    def _actualizar_boton_ejecutar(self):
        ocupado = self.diagnostico_en_curso is not None or bool(self._cola_todos)
        if ocupado:
            self.boton_ejecutar.config(state="disabled", text="EJECUTANDO...")
        else:
            habilitado = self.conexion is not None and self.modulo is not None
            self.boton_ejecutar.config(state="normal" if habilitado else "disabled",
                                       text="▶  EJECUTAR MÓDULO")
        todos = self.conexion is not None and self.tipo is not None and not ocupado
        self.boton_todos.config(state="normal" if todos else "disabled")

    def _mostrar_estado(self, texto, color, detalle=""):
        self.var_estado.set(texto)
        self.etiqueta_estado.config(fg=color)
        self.var_detalle.set(detalle)

    def _mostrar_desconectado(self):
        for variable in self.vars_info.values():
            variable.set(SIN_DATO)
        self._mostrar_estado("○  Sin conexión", estilos.TEXTO_SECUNDARIO)
        self.boton_desconectar.config(state="disabled")

    # --- Lógica ---

    def mostrar_vista(self, nombre):
        vista = {"Conexión": self.vista_conexion, "Historial": self.vista_historial,
                 "Administración": self.vista_admin}[nombre]
        if vista is None:
            return  # el historial y la administración necesitan el catálogo (todavía no cargó)
        if self.vista_actual is not None:
            self.vista_actual.pack_forget()
        vista.pack(fill="both", expand=True, padx=18, pady=14)
        self.vista_actual = vista
        for nombre_pestana, (etiqueta, linea) in self.pestanas.items():
            activa = nombre_pestana == nombre
            etiqueta.config(fg=estilos.TITULO_SECCION if activa else estilos.TEXTO_SECUNDARIO)
            linea.config(bg=estilos.ACENTO if activa else estilos.FONDO)
        if vista is self.vista_historial:
            self.vista_historial.buscar()  # al entrar siempre se ve lo último
        elif vista is self.vista_admin:
            self.vista_admin.actualizar()

    def cargar_catalogo(self):
        try:
            catalogo = cliente_api.catalogo()
        except cliente_api.ErrorApi as error:
            self.escribir_salida((f"No se pudo cargar el catálogo de fabricantes.\n{error}", "error"))
            return

        self.fabricantes = catalogo["fabricantes"]
        self._crear_tarjetas(catalogo["modulos"])
        self.vista_historial = VistaHistorial(self, catalogo,
                                              al_repetir=self.repetir_diagnostico if self.es_operador else None)
        if self.es_administrador:
            self.vista_admin = VistaAdministracion(self, catalogo, self.usuario)
            if not self.es_operador:
                self.mostrar_vista("Administración")
                return
        self.cargar_equipos()
        self.escribir_salida(("Elegí el equipo en el que vas a trabajar y presioná Conectar. En la "
                              "lista están los equipos que el administrador te habilitó.", "mensaje"))

    # --- Equipos habilitados ---

    def cargar_equipos(self):
        """Pide la lista de equipos habilitados. Se llama al entrar, cuando el backend avisa que
        cambió (el administrador otorgó o quitó un permiso, modificó o eliminó un equipo...) y
        cuando se recupera el canal (pudo haberse perdido un aviso)."""
        def al_terminar(equipos, error):
            if error is not None:
                self._avisar(f"No se pudo cargar la lista de equipos. {error}", True)
                return
            self.equipos = equipos
            if self.equipo is not None:
                actual = next((e for e in equipos if e["id"] == self.equipo["id"]), None)
                if actual is None:
                    self._quitar_equipo_elegido()
                elif actual != self.equipo and self.conexion is None and not self._conectando:
                    self._mostrar_equipo(actual)  # el administrador le cambió el nombre o la dirección
            self.selector_equipos.cargar(agrupar_en_carpetas(equipos, self.fabricantes),
                                         self._ruta_equipo(self.equipo),
                                         vacio="(no tenés equipos habilitados)")
        en_segundo_plano(self, cliente_api.equipos, al_terminar)

    def _quitar_equipo_elegido(self):
        """El equipo elegido ya no está en la lista (le quitaron el permiso, lo eliminaron o le
        revocaron las credenciales)."""
        nombre = self.equipo["nombre"]
        if self.conexion is not None and self.diagnostico_en_curso is None:
            self.desconectar(avisar=False)
        if self.conexion is None and not self._conectando:
            self.equipo = self.fabricante = self.tipo = None
            for widget in (self.combo_fabricante, self.combo_tipo):
                widget.set("")
            self.var_sistema.set("")
            self.var_host.set("")
            self._actualizar_modulos()
        self._avisar(f"'{nombre}' ya no está entre tus equipos habilitados. Consultá al administrador.", True)

    def repetir_diagnostico(self, diagnostico):
        """«Repetir» desde el historial (2026-11-23): mismo equipo, mismo módulo. Pasa a la pantalla
        de conexión, se conecta si hace falta y lo ejecuta; el resultado se suma al reporte en curso.
        Devuelve None si arrancó, o el motivo por el que no se pudo."""
        if self._conectando or self.diagnostico_en_curso is not None or self._cola_todos:
            return "Esperá a que termine lo que está en curso en la pantalla de conexión."
        equipo = next((e for e in self.equipos if e["id"] == diagnostico["dispositivo_id"]), None)
        if equipo is None:
            return f"'{diagnostico['dispositivo_nombre']}' no está entre tus equipos habilitados."
        tarjeta = self.tarjetas.get(diagnostico["modulo"])
        tipo = next((t for f in self.fabricantes if f["id"] == equipo["fabricante"]
                     for t in f["tipos"] if t["id"] == equipo["tipo"]), None)
        if tarjeta is None or tipo is None or diagnostico["modulo"] not in tipo["modulos"]:
            return "Ese módulo ya no está disponible para este equipo."
        mismo_equipo = self.conexion is not None and self.conexion["dispositivo"]["id"] == equipo["id"]
        if self.reporte and self.reporte["dispositivo"]["id"] != equipo["id"]:
            if not self._confirmar_descarte(f"repetir el diagnóstico en {equipo['nombre']}"):
                return "No se repitió: el reporte en curso sigue como estaba."
            self.limpiar_salida()
        self.mostrar_vista("Conexión")
        if mismo_equipo:
            self.al_elegir_modulo(tarjeta.modulo)
            self.ejecutar()
            return None
        self.al_elegir_equipo(equipo)
        self._repetir_al_conectar = tarjeta.modulo
        self.conectar()
        if not self._conectando and self.conexion is None:
            self._repetir_al_conectar = None
            return "No se pudo empezar la conexión con el equipo."
        return None

    def _ruta_equipo(self, equipo):
        """Texto del desplegable: 'Cisco ▸ Router ▸ CISCO-R1', o la invitación a elegir."""
        if equipo is None:
            return "Elegí un equipo..."
        fabricante = next((f for f in self.fabricantes if f["id"] == equipo["fabricante"]), None)
        tipos = {t["id"]: t["nombre"] for t in fabricante["tipos"]} if fabricante else {}
        return (f"{fabricante['nombre'] if fabricante else equipo['fabricante']} ▸ "
                f"{tipos.get(equipo['tipo'], equipo['tipo'])} ▸ {equipo['nombre']}")

    def al_elegir_equipo(self, equipo):
        if self._conectando:
            self._avisar("Esperá a que termine la conexión en curso.", True)
            return
        if self.diagnostico_en_curso is not None:
            self._avisar("Esperá a que termine el módulo en curso.", True)
            return
        if self.conexion is not None and self.conexion["dispositivo"]["id"] == equipo["id"]:
            return  # ya está conectado a ese equipo
        self.desconectar(avisar=False)
        if not self._mostrar_equipo(equipo):
            return
        cantidad = len(self.tipo["modulos"])
        self._informar(f"{equipo['nombre']} ({equipo['host']}): {self.fabricante['nombre']} · "
                       f"{self.tipo['nombre']} ({self.tipo['sistema_operativo']}), "
                       f"{cantidad} de {len(self.tarjetas)} módulos compatibles.\n"
                       "Presioná Conectar.")

    def _mostrar_equipo(self, equipo):
        """Completa fabricante, tipo, sistema operativo y dirección con los datos del equipo, y
        habilita los módulos compatibles con su tipo (CP-03). Devuelve False si el catálogo de
        esta aplicación no conoce la plataforma."""
        fabricante = next((f for f in self.fabricantes if f["id"] == equipo["fabricante"]), None)
        tipo = next((t for t in fabricante["tipos"] if t["id"] == equipo["tipo"]), None) if fabricante else None
        if tipo is None:
            self._avisar(f"La plataforma de '{equipo['nombre']}' no está en el catálogo de esta aplicación.", True)
            return False
        self.equipo, self.fabricante, self.tipo = equipo, fabricante, tipo
        self.selector_equipos.mostrar(self._ruta_equipo(equipo))
        self.combo_fabricante.set(fabricante["nombre"])
        self.combo_tipo.set(tipo["nombre"])
        self.var_sistema.set(f"Sistema operativo: {tipo['sistema_operativo']}")
        self.var_host.set(equipo["host"])
        self._actualizar_modulos()
        return True

    def conectar(self, _evento=None):
        if self._conectando:
            return  # ya hay una conexión en curso
        if self.diagnostico_en_curso is not None:
            self._avisar("Esperá a que termine el módulo en curso.", True)
            return
        equipo = self.equipo
        if equipo is None:
            self._mostrar_estado("✕  Falta el equipo", estilos.ERROR,
                                 "Elegí el equipo de la lista." if self.equipos else
                                 "No tenés equipos habilitados. Consultá al administrador.")
            return
        # Un reporte es de un solo equipo: conectarse a otro descarta el que no se exportó
        if (self.reporte and equipo["id"] != self.reporte["dispositivo"]["id"]
                and not self._confirmar_descarte(f"conectarte a {equipo['nombre']}")):
            return

        self.desconectar(avisar=False)
        self._conectando = True
        self.boton_conectar.config(state="disabled", text="CONECTANDO...")
        self._mostrar_estado(f"…  Conectando a {equipo['nombre']}", estilos.TEXTO_SECUNDARIO,
                             "Puede tardar unos segundos.")
        en_segundo_plano(self, lambda: cliente_api.conectar(equipo["fabricante"], equipo["tipo"], equipo["host"]),
                         self._al_terminar_conexion)

    def _al_terminar_conexion(self, resultado, error):
        self._conectando = False
        self.boton_conectar.config(state="normal", text="CONECTAR")

        if error is not None:
            self._repetir_al_conectar = None
            self._mostrar_estado("✕  No se pudo conectar", estilos.ERROR,
                                 _primera_oracion(str(error)))
            self._informar(f"Conexión rechazada.\n\n{error}", es_error=bool(self.reporte))
            self._actualizar_modulos()
            return

        self.conexion = resultado
        dispositivo, info = resultado["dispositivo"], resultado["informacion"]
        if self.reporte and self.reporte["dispositivo"]["id"] != dispositivo["id"]:
            self.escribir_salida("")
            self._descartar_reporte()  # otro equipo (por ejemplo, el mismo con otro nombre)
        valores = {**info, "nombre": dispositivo["nombre"], "host": dispositivo["host"],
                   "sistema_operativo": dispositivo["sistema_operativo"]}
        for clave, variable in self.vars_info.items():
            variable.set(valores.get(clave) or SIN_DATO)
        self._mostrar_estado("✓  Conexión SSH establecida", estilos.OK,
                             f"Tiempo de respuesta: {resultado['tiempo_respuesta_ms']} ms")
        self.boton_desconectar.config(state="normal")
        self._actualizar_modulos()
        self._informar(f"Conectado a {dispositivo['nombre']} ({dispositivo['host']}).\n"
                       "Elegí un módulo de diagnóstico de la grilla.")
        if self._repetir_al_conectar is not None:  # vino de «Repetir» en el historial
            modulo, self._repetir_al_conectar = self._repetir_al_conectar, None
            self.al_elegir_modulo(modulo)
            self.ejecutar()

    def al_tocar_desconectar(self):
        """Botón Desconectar. Con un reporte sin exportar pregunta antes; si el operador sigue,
        se descarta el reporte y se limpia la salida para trabajar con otro equipo."""
        if self.conexion is None:
            return
        if self.diagnostico_en_curso is not None:
            self._avisar("Esperá a que termine el módulo en curso.", True)
            return
        if self.reporte:
            if not self._confirmar_descarte("desconectarte"):
                return
            self.escribir_salida("")
            self._descartar_reporte()
        self.desconectar()

    def desconectar(self, avisar=True):
        if self.conexion is None:
            return
        nombre = self.conexion["dispositivo"]["nombre"]
        self.conexion = None
        self._mostrar_desconectado()
        self._actualizar_modulos()
        if avisar:
            self._informar(f"Desconectado de {nombre}.")

    def al_elegir_modulo(self, modulo):
        self.modulo = modulo
        for id_modulo, tarjeta in self.tarjetas.items():
            tarjeta.seleccionar(id_modulo == modulo["id"])
        self._actualizar_reporte()
        self._actualizar_boton_ejecutar()
        if self.diagnostico_en_curso is None:
            self._informar(f"Módulo {modulo['nombre']} sobre "
                           f"{self.conexion['dispositivo']['nombre']}.\n"
                           "Presioná Ejecutar módulo.")

    def ejecutar(self):
        if self.conexion is None or self.modulo is None or self.diagnostico_en_curso is not None:
            return
        self._ejecutar(self.modulo)

    def ejecutar_todos(self):
        """Ejecuta, uno detrás del otro, todos los módulos compatibles del equipo conectado; cada
        uno se suma al reporte en curso (2026-11-23). De a uno, para no abrir varias sesiones SSH a
        la vez contra el mismo equipo."""
        if self.conexion is None or self.tipo is None or self.diagnostico_en_curso is not None or self._cola_todos:
            return
        compatibles = [self.tarjetas[m].modulo for m in self.tarjetas if m in set(self.tipo["modulos"])]
        if not compatibles:
            return
        self._cola_todos = compatibles
        self._total_todos = len(compatibles)
        self._siguiente_de_todos()

    def _siguiente_de_todos(self):
        if not self._cola_todos:
            return
        if self.conexion is None:  # se desconectó en el medio
            self._cola_todos = []
            self._actualizar_boton_ejecutar()
            return
        modulo = self._cola_todos.pop(0)
        self.modulo = modulo
        for id_modulo, tarjeta in self.tarjetas.items():
            tarjeta.seleccionar(id_modulo == modulo["id"])
        numero = self._total_todos - len(self._cola_todos)
        self._ejecutar(modulo, f"Ejecutar todos: {numero} de {self._total_todos} ({modulo['nombre']})")

    def _ejecutar(self, modulo, aviso=""):
        dispositivo = self.conexion["dispositivo"]
        self.diagnostico_en_curso = 0  # pedido enviado, todavía sin número
        self._dispositivo_en_curso = dispositivo
        self._actualizar_boton_ejecutar()
        self._actualizar_reporte()
        self._avisar(aviso, False)
        if not self.reporte:
            self.escribir_salida("")  # se van las indicaciones: empieza el reporte
        self._marca_avance = estilos.agregar_consola(
            self.consola, (f"Ejecutando {modulo['nombre']} en {dispositivo['nombre']}... el resultado "
                           "aparece acá cuando el equipo responda.\n", "secundario"))
        en_segundo_plano(self, 
            lambda: cliente_api.ejecutar_diagnostico(dispositivo["id"], modulo["id"]),
            self._al_registrarse_diagnostico,
        )

    def _al_registrarse_diagnostico(self, diagnostico, error):
        if error is not None:
            self.diagnostico_en_curso = None
            self._cola_todos = []  # si no se pudo pedir uno, no se siguen pidiendo los demás
            self._quitar_avance()
            self._actualizar_boton_ejecutar()
            self._actualizar_reporte()
            self._informar(f"No se pudo ejecutar el módulo. {error}", es_error=True)
            return
        self.diagnostico_en_curso = diagnostico["id"]
        # El aviso final puede haber llegado por el canal antes que esta respuesta
        self._mostrar_avance(self._avisos.pop(diagnostico["id"], diagnostico))

    def _revisar_mensajes(self):
        """Pasa al hilo de Tkinter lo que llegó por el canal de resultados."""
        try:
            while True:
                tipo, contenido = self._mensajes.get_nowait()
                if tipo == "aviso" and contenido.get("tipo") == "diagnostico":
                    self._al_recibir_aviso(contenido["diagnostico"])
                elif tipo == "aviso" and contenido.get("tipo") == "equipos":
                    self.cargar_equipos()  # el administrador cambió algo de sus equipos habilitados
                elif tipo == "canal":
                    self._al_cambiar_canal(contenido)
        except queue.Empty:
            pass
        self._id_mensajes = self.after(100, self._revisar_mensajes)

    def _al_recibir_aviso(self, diagnostico):
        if diagnostico["id"] == self.diagnostico_en_curso:
            self._mostrar_avance(diagnostico)
        elif diagnostico["estado"] in ESTADOS_FINALES:
            self._avisos[diagnostico["id"]] = diagnostico

    def _al_cambiar_canal(self, conectado):
        if not conectado:
            self._canal_caido = True
            return
        if self._canal_caido and self.es_operador and self.fabricantes:
            self.cargar_equipos()  # mientras estuvo caído pudo cambiar la lista de equipos
        if self._canal_caido and self.diagnostico_en_curso:
            # Se cortó el canal mientras se esperaba un resultado: puede haberse perdido el
            # aviso, así que se consulta una vez lo que quedó guardado
            id_buscado = self.diagnostico_en_curso
            en_segundo_plano(self, lambda: cliente_api.obtener_diagnostico(id_buscado),
                                   lambda d, error: d and self._al_recibir_aviso(d))
        self._canal_caido = False

    def _quitar_avance(self):
        if self._marca_avance is not None:
            estilos.quitar_de_consola(self.consola, self._marca_avance)
            self._marca_avance = None

    def _mostrar_avance(self, diagnostico):
        if diagnostico["estado"] not in ESTADOS_FINALES:
            return  # ya se ve el aviso "Ejecutando..."
        self.diagnostico_en_curso = None
        self._quitar_avance()
        # El diagnóstico terminado se suma al reporte en curso (siempre del mismo equipo)
        if self.reporte is None:
            self.reporte = {"dispositivo": self._dispositivo_en_curso, "diagnosticos": [], "modulos": []}
        primero = not self.reporte["diagnosticos"]
        self.reporte["diagnosticos"].append(diagnostico["id"])
        self.reporte["modulos"].append(diagnostico["modulo"])
        estilos.agregar_consola(self.consola, *([] if primero else ["\n"]),
                                *formatear_diagnostico(diagnostico,
                                                       self._nombre_modulo(diagnostico["modulo"])))
        if self._cola_todos and diagnostico["estado"] == "fallido":
            # Falló la conexión con el equipo: los que siguen fallarían igual
            self._cola_todos = []
            self._avisar("Ejecutar todos se detuvo: el equipo no respondió al último módulo.", True)
        elif self._cola_todos:
            self.after(150, self._siguiente_de_todos)
        elif self._total_todos:
            self._avisar(f"Ejecutar todos: listos los {self._total_todos} módulos. Ya se puede exportar el reporte.",
                         False)
            self._total_todos = 0
        self._actualizar_boton_ejecutar()
        self._actualizar_reporte()

    def _nombre_modulo(self, id_modulo):
        tarjeta = self.tarjetas.get(id_modulo)
        return tarjeta.modulo["nombre"] if tarjeta else id_modulo

    def actualizar_reloj(self):
        self.var_reloj.set(datetime.now().strftime("%d/%m/%Y  %H:%M:%S"))
        self._id_reloj = self.after(1000, self.actualizar_reloj)

    def destroy(self):
        self.canal.detener()
        for id_after in (self._id_reloj, self._id_mensajes):
            if id_after is not None:
                self.after_cancel(id_after)
        super().destroy()

