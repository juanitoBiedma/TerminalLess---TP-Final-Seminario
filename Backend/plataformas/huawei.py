"""Huawei: routers con VRP (Versatile Routing Platform), por ejemplo la serie AR.

VRP usa "display" en lugar de "show". Netmiko desactiva la paginación con
"screen-length 0 temporary" y reconoce el prompt <NOMBRE>. Se usa el driver "huawei_vrp" (el
mismo que "huawei") porque con ese nombre están las plantillas TextFSM de "display version".

SIN PROBAR CONTRA UN EQUIPO (2026-10-17): no se consiguió imagen (el AR1000V exige aprobación
de Huawei por producto, que en la práctica se da a socios; eNSP Pro es solo para socios) ni un
equipo físico. Los comandos salen de la documentación de VRP V5 (serie AR); los que dependen
del modelo o la versión van como complementarios. Documentado como limitación. Si el
reconocimiento del prompt falla en algún modelo, el plan B previsto en la tesis es la
conexión SSH genérica con Paramiko.

Quedan afuera los comandos de configuración ("display current-configuration"): pueden mostrar
claves de BGP, IKE o usuarios (cifradas con un formato reversible).
"""
from plataformas.base import opcional

# Cómo avisa VRP que un comando falló ("Error: Unrecognized command found at '^' position.")
# Comandos que el administrador puede agregar a un módulo: solo de lectura
_LECTURA_VRP = [r"^display\s"]

_ERRORES_VRP = ["Error: Unrecognized command", "Error: Wrong parameter", "Error: Incomplete command",
                "Error: Too many parameters", "Error: Ambiguous command", "Error: No permission"]

_MODULOS = {
    "bgp": [
        "display bgp peer",                    # vecinos, estado y prefijos recibidos: la base
        "display ip routing-table protocol bgp",
        "display bgp routing-table",
        opcional("display bgp ipv6 peer"),
    ],
    "interfaces": [
        "display interface brief",             # estado físico y de protocolo, errores: la base
        "display ip interface brief",
        "display interface description",
        "display interface",                   # contadores de cada interfaz
        opcional("display lldp neighbor brief"),
        opcional("display transceiver verbose"),  # ópticos: según el modelo
    ],
    "rutas": [
        "display ip routing-table statistics",  # rutas por protocolo, sin volcar la tabla
        "display ip routing-table 0.0.0.0",    # ruta por defecto
        "display ip routing-table protocol direct",
        "display ip routing-table protocol static",
        opcional("display ip routing-table protocol ospf"),
        opcional("display ospf peer brief"),
        opcional("display ipv6 routing-table"),
        "display ip routing-table",            # tabla completa al final: puede ser enorme
    ],
    "vpn_ipsec": [
        "display ike sa",                      # fase 1: la base
        "display ipsec sa brief",              # fase 2
        opcional("display ipsec statistics"),
        "display ipsec policy brief",
        "display ipsec proposal",
        "display ike proposal",
    ],
    "sistema": [
        "display version",                     # modelo, versión de VRP y uptime: la base
        "display cpu-usage",
        "display memory-usage",
        "display device",                      # placas y su estado
        opcional("display temperature all"),
        opcional("display power"),
        opcional("display license"),
        "display startup",                     # software y configuración con que arrancó
        opcional("display patch-information"),
        "display clock",
    ],
    "acl": [
        "display acl all",                     # reglas con contadores de coincidencias: la base
        opcional("display traffic-filter applied-record"),  # dónde está aplicada cada ACL
        opcional("display acl ipv6 all"),
    ],
    "arp_mac": [
        "display arp all",
        opcional("display mac-address"),       # solo en modelos con puertos de switch
        opcional("display ipv6 neighbors"),
    ],
    "logs": [
        "display logbuffer",                   # registro en memoria: la base
        opcional("display trapbuffer"),        # alarmas
        "display users",                       # quién está conectado al equipo
    ],
}

FABRICANTE = {
    "id": "huawei",
    "nombre": "Huawei",
    "tipos": {
        "router": {
            "sistema_operativo": "Huawei VRP",
            "netmiko_device_type": "huawei_vrp",
            "comando_informacion": "display version",
            "patrones_error": _ERRORES_VRP,
            "lectura": _LECTURA_VRP,
            "modulos": _MODULOS,
        },
    },
}
