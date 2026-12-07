"""HPE Aruba: switches con ArubaOS-CX (AOS-CX).

La sintaxis se parece a la de Cisco IOS, con otros nombres ("show mac-address-table",
"show lldp neighbor-info", "show events"). Probados el 2026-10-16 contra el AOS-CX Switch
Simulator 10.07 con un usuario del grupo "operators" (solo lectura, privilegio 1): ese grupo
no puede ver la configuración ("show running-config" da "Command incomplete") ni algunos
comandos de sistema ("show images", "show module", "show system resource-utilization" dan
"Invalid input"); esos van como complementarios para cuando el usuario tenga más permisos.

La interfaz de administración (mgmt) está en la VRF "mgmt", que no tiene tabla de rutas
propia ("Show routes is not supported for VRF 'mgmt'"): sus datos salen de "show interface
mgmt". Como en el switch Cisco, no se habilitan BGP ni VPN.
"""
from plataformas.base import opcional

# Cómo avisa AOS-CX que un comando falló ("Command not supported." es la respuesta a lo que
# el grupo del usuario no puede ejecutar)
# Comandos que el administrador puede agregar a un módulo: solo de lectura
_LECTURA_AOSCX = [r"^show\s"]

_ERRORES_AOSCX = ["Invalid input:", "Command incomplete", "Ambiguous command", "Command not supported"]

# Datos del equipo: la plantilla TextFSM de show system no reconoce el modelo ni el tiempo
# activo de la 10.07
_INFORMACION = {
    "modelo": [r"^Product Name\s*:\s+(.+?)\s*$"],     # Product Name : ABC123 ArubaOS-CX_OVA
    "uptime": [r"^Up Time\s*:\s+(.+?)\s*$"],          # Up Time : 4 minutes
}

_MODULOS = {
    "interfaces": [
        "show interface brief",                # estado, VLAN, velocidad y motivo de caída: la base
        "show ip interface brief",
        "show interface mgmt",                 # interfaz de administración (VRF mgmt)
        "show vlan",
        "show lldp neighbor-info",
        opcional("show lacp aggregates"),
        opcional("show interface transceiver"),  # ópticos: solo en equipos físicos
        "show interface",                      # contadores de todos los puertos: largo, va al final
    ],
    "rutas": [
        "show ip route summary",
        "show ip route static",
        opcional("show ip ospf neighbors"),
        opcional("show ipv6 route"),
        "show ip route all-vrfs",              # tabla completa de todas las VRF
    ],
    "sistema": [
        "show system",                         # modelo, versión, uptime, CPU y memoria: la base
        "show version",
        "show uptime",
        opcional("show system resource-utilization"),  # detalle por proceso: no lo ve "operators"
        opcional("show environment fan"),      # hardware: en el simulador vienen vacíos
        opcional("show environment temperature"),
        opcional("show environment power-supply"),
        opcional("show module"),
        opcional("show vsf"),                  # equipos apilados (VSF)
        opcional("show images"),
        "show capacities-status",              # uso de tablas (ARP, MAC, ACL, rutas) contra el máximo
        "show ntp status",
        "show clock",
    ],
    "acl": [
        "show access-list",
        opcional("show access-list hitcounts all"),
        opcional("show running-config | include apply access-list"),  # no lo ve "operators"
    ],
    "arp_mac": [
        "show arp all-vrfs",
        "show mac-address-table",
        opcional("show mac-address-table count"),
        opcional("show dhcpv4-snooping binding"),
        opcional("show ipv6 neighbors"),
    ],
    "logs": [
        "show events -r -n 100",               # últimos 100 eventos, del más nuevo al más viejo
        opcional("show events -r -s err"),     # solo errores o más graves
        opcional("show logging -r -n 100"),
    ],
}

FABRICANTE = {
    "id": "aruba",
    "nombre": "HPE Aruba",
    "tipos": {
        "switch": {
            "sistema_operativo": "ArubaOS-CX",
            "netmiko_device_type": "aruba_aoscx",
            "comando_informacion": "show system",
            "patrones_error": _ERRORES_AOSCX,
            "lectura": _LECTURA_AOSCX,
            "patrones_informacion": _INFORMACION,
            "modulos": _MODULOS,
        },
    },
}
