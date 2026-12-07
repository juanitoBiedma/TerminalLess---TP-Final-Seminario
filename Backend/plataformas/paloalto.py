"""Palo Alto Networks: firewalls con PAN-OS.

Los comandos son del modo operativo de PAN-OS (el prompt termina en ">"); Netmiko activa
"set cli scripting-mode on" y "set cli pager off" al conectar. El usuario de TerminalLess
tiene el rol "superreader" (solo lectura). En el laboratorio, PA-VM 11.0 con el motor de
ruteo clásico (legacy): los comandos "advanced-routing" son para el motor nuevo y van como
complementarios.

Quedan afuera los comandos de configuración ("show config running"): pueden mostrar claves
precompartidas y secretos, y no deben llegar a la pantalla del operador ni al historial.
"""
from plataformas.base import opcional

# Cómo avisa PAN-OS que un comando falló
# Comandos que el administrador puede agregar a un módulo: solo de lectura (el catálogo usa
# además "request license info", pero "request" en general cambia cosas)
_LECTURA_PANOS = [r"^show\s"]

_ERRORES_PANOS = ["Invalid syntax.", "Unknown command:", "Server error :", "Validation Error:"]

_MODULOS = {
    "bgp": [
        "show routing protocol bgp summary",   # estado de BGP y de cada vecino: la base
        "show routing protocol bgp peer",
        "show routing route type bgp",
        opcional("show advanced-routing bgp peer status"),
    ],
    "interfaces": [
        "show interface all",                  # estado, velocidad, zona y dirección: la base
        "show interface management",
        opcional("show counter interface all"),  # contadores de errores y descartes
        opcional("show lldp neighbors all"),
        opcional("show lacp aggregate-ethernet all"),
    ],
    "rutas": [
        "show routing summary",                # rutas por protocolo, sin volcar la tabla
        "show routing route type static",
        opcional("show routing route type connect"),
        opcional("show routing protocol ospf neighbor"),
        opcional("show advanced-routing route"),
        "show routing fib",                    # rutas que efectivamente usa el firewall
        "show routing route",                  # tabla completa al final: puede ser enorme
    ],
    "vpn_ipsec": [
        "show vpn ike-sa",                     # fase 1: la base
        "show vpn ipsec-sa",                   # fase 2
        "show vpn flow",                       # túneles con contadores
        "show vpn gateway",
        "show vpn tunnel",
        opcional("show global-protect-gateway current-user"),  # usuarios de GlobalProtect
    ],
    "sistema": [
        "show system info",                    # modelo, versión, serie y uptime: la base
        "show system resources",               # CPU, memoria y procesos (una sola vez)
        "show system disk-space",
        "show high-availability state",        # alta disponibilidad
        "show session info",                   # sesiones activas y capacidad
        opcional("show system environmentals"),  # hardware: solo en equipos físicos
        opcional("request license info"),
        "show clock",
    ],
    "acl": [
        "show running security-policy",        # reglas de seguridad en uso: la base
        "show running nat-policy",
        "show counter global filter severity drop",  # paquetes descartados y el motivo
    ],
    "arp_mac": [
        "show arp all",
        opcional("show mac all"),              # solo con interfaces de capa 2
        opcional("show neighbor interface all"),  # vecinos IPv6
    ],
    "logs": [
        "show log system direction equal backward",  # registro del sistema, lo más nuevo primero
        opcional("show log config direction equal backward"),  # cambios de configuración
        "show admins",                         # quién está conectado al equipo
    ],
}

FABRICANTE = {
    "id": "paloalto",
    "nombre": "Palo Alto Networks",
    "tipos": {
        "firewall": {
            "sistema_operativo": "PAN-OS",
            "netmiko_device_type": "paloalto_panos",
            "comando_informacion": "show system info",
            "patrones_error": _ERRORES_PANOS,
            "lectura": _LECTURA_PANOS,
            "modulos": _MODULOS,
        },
    },
}
