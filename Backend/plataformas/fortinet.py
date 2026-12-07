"""Fortinet: firewalls con FortiOS y switches con FortiSwitchOS.

FortiOS probado el 2026-10-18 contra FortiFirewall-VM 7.4.12 en GNS3: los 8 módulos y sus 40
comandos responden. Esa VM no tiene licencia ("License Status: Invalid") y, así, FortiOS solo
admite la cuenta admin de fábrica: rechaza a cualquier otro administrador aunque la clave sea
correcta (registro de eventos: reason="virtual_license"). Por eso en el laboratorio TerminalLess
usa admin en ese equipo; con un equipo licenciado se usa un administrador de solo lectura.

FortiOS usa "get" para ver estado, "show" para ver configuración y "diagnose" para el detalle
interno. Con un perfil de administrador de solo lectura algunos "diagnose" y "execute" no
están permitidos: por eso van como complementarios.

Netmiko desactiva la paginación cambiando "config system console / set output standard",
algo que un usuario de solo lectura no puede hacer: en el equipo esa opción tiene que quedar
configurada de antemano (ver docs/Laboratorio GNS3 - configuraciones.txt). Si ya está en
"standard", Netmiko no toca nada.

Quedan afuera los comandos que muestran claves precompartidas o contraseñas, aunque sea
cifradas ("show vpn ipsec phase1-interface", "show system admin"): FortiOS las cifra con una
clave conocida, así que no deben llegar a la pantalla del operador ni al historial.

FortiSwitchOS (switch) SIN PROBAR CONTRA UN EQUIPO (2026-10-17): Fortinet no publica imagen
virtual de FortiSwitch (no hay para GNS3) y no se consiguió un equipo físico. Netmiko no tiene
driver propio: se usa "fortinet", porque la CLI es la de FortiOS (get/show/diagnose/execute,
mismo "get system status" y misma opción de paginación). Si fallara, el plan B previsto en la
tesis es la conexión SSH genérica con Paramiko. Los comandos salen de la referencia de la CLI
de FortiSwitchOS 7.x; los que dependen del modelo van como complementarios. Documentado como
limitación.
"""
from plataformas.base import opcional

# Cómo avisa FortiOS que un comando falló
# Comandos que el administrador puede agregar a un módulo: solo get y show. El catálogo usa
# algunos diagnose y execute de lectura, pero esas familias también reinician o modifican.
_LECTURA_FORTIOS = [r"^get\s", r"^show\s"]

_ERRORES_FORTIOS = ["Unknown action", "command parse error", "Command fail. Return code"]

# Datos del equipo: get system status da modelo y versión en la misma línea
# ("Version: FortiGate-VM64-KVM v7.4.12,build2829,250401 (GA.M)")
_INFORMACION = {
    "modelo": [r"^Version:\s+(\S+)\s+v\d"],
    "version": [r"^Version:\s+\S+\s+v(\d[\d.]*,build\d+)"],
}

_MODULOS = {
    "bgp": [
        "get router info bgp summary",         # vecinos, estado y prefijos recibidos: la base
        "get router info bgp neighbors",
        "get router info routing-table bgp",
        "show router bgp",
    ],
    "interfaces": [
        "get system interface physical",       # estado, velocidad y dúplex: la base
        "get system interface",                # direcciones, modo y estado de cada interfaz
        opcional("show system zone"),
        opcional("diagnose lldprx neighbor summary"),
    ],
    "rutas": [
        "get router info routing-table database",  # todas las rutas, también las no elegidas
        "get router info routing-table static",
        "get router info routing-table connected",
        opcional("get router info routing-table ospf"),
        opcional("get router info ospf neighbor"),
        opcional("get router info6 routing-table"),
        "show router static",
        "get router info routing-table all",   # tabla completa al final: puede ser enorme
    ],
    "vpn_ipsec": [
        "get vpn ipsec tunnel summary",        # túneles y si están arriba: la base
        "get vpn ipsec tunnel details",
        opcional("diagnose vpn ike gateway list"),  # fase 1
        opcional("diagnose vpn tunnel list"),       # fase 2, con contadores
        opcional("get vpn ipsec stats tunnel"),
        opcional("get vpn ssl monitor"),       # usuarios de la VPN SSL conectados
    ],
    "sistema": [
        "get system status",                   # versión, número de serie, licencia y hora: la base
        "get system performance status",       # CPU, memoria, sesiones y uptime
        "get hardware status",
        opcional("get hardware memory"),
        "get system ha status",                # alta disponibilidad
        opcional("get system session status"),
        opcional("get system fortiguard-service status"),
        opcional("diagnose sys ntp status"),
    ],
    "acl": [
        "show firewall policy",                # políticas de firewall: la base
        opcional("show firewall local-in-policy"),
        opcional("diagnose sys session stat"),  # sesiones y descartes
    ],
    "arp_mac": [
        "get system arp",
        opcional("diagnose ip arp list"),
        opcional("diagnose ipv6 neighbor-cache list"),
        opcional("execute dhcp lease-list"),
    ],
    "logs": [
        "execute log filter category event",   # elige el registro de eventos del sistema
        "execute log display",                 # últimos eventos
        opcional("get system info admin status"),  # quién está conectado al equipo
    ],
}

# --- FortiSwitchOS (switch). Sin BGP ni VPN, como los otros switches ---
_SWITCH = {
    "interfaces": [
        "diagnose switch physical-ports summary",  # estado, velocidad y VLAN de cada puerto: la base
        "get switch interface",
        "get switch vlan",
        "get switch lldp neighbors-summary",
        opcional("get switch trunk"),           # agregaciones (LAG)
        opcional("diagnose switch physical-ports transceiver"),  # ópticos: según el modelo
        "get system interface",                 # interfaz de administración (mgmt / internal)
    ],
    "rutas": [
        "get router info routing-table all",
        opcional("get router info routing-table static"),
        opcional("show router static"),
    ],
    "sistema": [
        "get system status",                    # modelo, versión, serie y hora: la base
        "get system performance status",        # CPU, memoria y uptime
        opcional("get hardware status"),
        opcional("get system ntp"),
        opcional("diagnose sys ntp status"),
    ],
    "acl": [
        "show switch acl ingress",              # reglas de ACL de entrada: la base
        opcional("get switch acl counters ingress"),
        opcional("show switch acl egress"),
    ],
    "arp_mac": [
        "diagnose switch mac-address list",     # tabla MAC: la base
        "get system arp",
        opcional("diagnose switch mac-address filter"),
    ],
    "logs": [
        "execute log filter category event",
        "execute log display",
        opcional("get system info admin status"),  # quién está conectado al equipo
    ],
}

FABRICANTE = {
    "id": "fortinet",
    "nombre": "Fortinet",
    "tipos": {
        "switch": {
            "sistema_operativo": "FortiSwitchOS",
            "netmiko_device_type": "fortinet",
            "comando_informacion": "get system status",
            "patrones_error": _ERRORES_FORTIOS,
            "lectura": _LECTURA_FORTIOS,
            "patrones_informacion": _INFORMACION,
            "modulos": _SWITCH,
        },
        "firewall": {
            "sistema_operativo": "FortiOS",
            "netmiko_device_type": "fortinet",
            "comando_informacion": "get system status",
            "patrones_error": _ERRORES_FORTIOS,
            "lectura": _LECTURA_FORTIOS,
            "patrones_informacion": _INFORMACION,
            "modulos": _MODULOS,
        },
    },
}
