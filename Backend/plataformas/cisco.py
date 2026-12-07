"""Cisco: routers y switches con Cisco IOS, firewalls con Cisco ASA.

Para cada tipo, solo se listan los módulos compatibles: los que no aparecen quedan
deshabilitados en la interfaz (por ejemplo, un switch no tiene BGP ni VPN).

Los comandos de IOS siguen la lista definida por Juan el 2026-10-04 (ver bitácora). Quedan
afuera los que necesitan un dato que tendría que escribir el operador (show interfaces
<interfaz>, show ip arp vrf <vrf>). El ASA tiene otra sintaxis: sus comandos son los
equivalentes de cada módulo.
"""
from plataformas.base import opcional

# Cómo avisa el equipo que un comando falló (comando inexistente, incompleto, etc.)
# Comandos que el administrador puede agregar a un módulo: solo de lectura (IOS y ASA)
_LECTURA_CISCO = [r"^show\s"]

_ERRORES_CISCO = ["% Invalid input", "% Incomplete command", "% Ambiguous command",
                  "% Unknown command", "ERROR: %"]

# Datos del equipo cuando la plantilla TextFSM de show version no los trae: el IOSvL2 dice
# "Experimental Version 15.2(...)" y el ASAv 9.4 agrega "Licensing mode is Smart Licensing",
# que hace fallar toda la plantilla del ASA
_INFORMACION_CISCO = {
    "version": [r"\bVersion\s+([^\s,]+)"],                 # ... Version 15.6(1)T, / Version 9.4(1)200
    "modelo": [r"^Hardware:\s+([^,\n]+)"],                 # ASA: Hardware:   ASAv, 2048 MB RAM...
    "uptime": [r"^\S+ (?:uptime is|up) (.+?)\s*$"],        # R1 uptime is 1 hour / FW1 up 2 hours 37 mins
}

# --- Cisco IOS (routers y switches) ---

_BGP_IOS = [
    "show ip bgp summary",                 # vecinos, prefijos recibidos y uptime: la base
    "show ip route bgp",                   # rutas BGP que entraron en la tabla de ruteo
    "show ip bgp neighbors",
    "show running-config | section bgp",
    opcional("show bgp all summary"),      # IPv6 u otras familias de direcciones
]

_INTERFACES_IOS = [
    "show ip interface brief",             # estado up/down: la base
    "show interfaces",                     # contadores, errores, CRC y drops
    "show interfaces description",
    "show cdp neighbors",
    opcional("show lldp neighbors"),
    opcional("show interfaces transceiver"),  # niveles ópticos: depende de la plataforma
]

_INTERFACES_SWITCH = _INTERFACES_IOS + [
    "show interfaces status",
    "show interfaces trunk",
    "show vlan brief",
    "show etherchannel summary",
]

_RUTAS_IOS = [
    "show ip route summary",               # rutas por protocolo, sin volcar la tabla entera
    "show ip route 0.0.0.0",               # ruta por defecto
    "show ip route connected",
    "show ip route static",
    opcional("show ip route ospf"),
    opcional("show ip route eigrp"),
    "show ip protocols",
    opcional("show ip ospf neighbor"),
    opcional("show ip eigrp neighbors"),
    opcional("show ipv6 route"),
    "show ip route",                       # tabla completa al final: puede ser enorme
]

_VPN_IOS = [
    "show crypto session",                 # vista rápida
    "show crypto isakmp sa",               # fase 1 (IKEv1)
    opcional("show crypto ikev2 sa"),      # fase 1 (IKEv2)
    "show crypto ipsec sa",                # fase 2, con contadores de cifrado/descifrado
    opcional("show crypto session detail"),
    "show crypto map",
    "show crypto isakmp policy",
    "show crypto ipsec transform-set",
    opcional("show crypto engine connections active"),
    opcional("show dmvpn"),
    "show running-config | section crypto",
]

_SISTEMA_IOS = [
    "show version",                        # modelo, versión, uptime y motivo del último reinicio
    "show processes cpu sorted",
    "show processes memory sorted",
    opcional("show memory statistics"),    # IOS clásico
    opcional("show platform resources"),   # IOS-XE
    opcional("show environment all"),      # temperatura, ventiladores, fuentes: según plataforma
    "show inventory",
    opcional("show platform"),             # IOS-XE
    "show file systems",
    opcional("show redundancy"),           # solo con alta disponibilidad
    "show clock",
]

_ACL_IOS = [
    "show access-lists",                   # con contadores de coincidencias: la base
    "show running-config | include access-group",
    opcional("show ipv6 access-list"),
]

_LOGS_IOS = [
    "show logging",                        # buffer local y configuración de syslog: la base
    "show logging | include -[0-3]-",      # solo severidad 0 a 3 (crítica)
    opcional("show logging history"),
    "show users",
    opcional("show archive log config all"),  # solo si archive está configurado
]

# --- Cisco ASA (firewall): equivalentes de cada módulo ---

_ASA = {
    "bgp": [
        "show bgp summary",
        "show route bgp",
        "show bgp neighbors",
        "show running-config router bgp",
    ],
    "interfaces": [
        "show interface ip brief",
        "show nameif",
        "show interface",                  # contadores, errores y drops
    ],
    "rutas": [
        opcional("show route summary"),
        "show route connected",
        "show route static",
        opcional("show route ospf"),
        opcional("show route eigrp"),
        opcional("show ospf neighbor"),
        opcional("show eigrp neighbors"),
        opcional("show ipv6 route"),
        "show route",
    ],
    "vpn_ipsec": [
        "show vpn-sessiondb summary",      # vista rápida
        opcional("show vpn-sessiondb l2l"),  # detalle de los túneles entre sitios
        "show crypto ikev1 sa",            # fase 1
        opcional("show crypto ikev2 sa"),
        "show crypto ipsec sa",            # fase 2
        "show running-config crypto",
    ],
    "sistema": [
        "show version",
        "show cpu usage",
        opcional("show processes cpu-usage sorted non-zero"),
        "show memory",
        opcional("show environment"),
        "show inventory",
        "show failover",                   # alta disponibilidad
        "show conn count",                 # conexiones abiertas en el firewall
        "show xlate count",                # traducciones NAT activas
        opcional("show disk0:"),
        "show clock",
    ],
    "acl": [
        "show access-list",
        "show running-config access-group",
        "show asp drop",                   # paquetes descartados por el firewall y el motivo
    ],
    "arp_mac": [
        "show arp",
        opcional("show ipv6 neighbor"),
        opcional("show mac-address-table"),  # solo en modo transparente
    ],
    "logs": [
        "show logging",
        "show logging | include -[0-3]-",
        "show ssh sessions",               # quién está conectado al equipo
    ],
}

FABRICANTE = {
    "id": "cisco",
    "nombre": "Cisco",
    "tipos": {
        "router": {
            "sistema_operativo": "Cisco IOS",
            "netmiko_device_type": "cisco_ios",
            "comando_informacion": "show version",
            "patrones_error": _ERRORES_CISCO,
            "lectura": _LECTURA_CISCO,
            "patrones_informacion": _INFORMACION_CISCO,
            "modulos": {
                "bgp": _BGP_IOS,
                "interfaces": _INTERFACES_IOS,
                "rutas": _RUTAS_IOS,
                "vpn_ipsec": _VPN_IOS,
                "sistema": _SISTEMA_IOS,
                "acl": _ACL_IOS,
                "arp_mac": [
                    "show ip arp",
                    opcional("show ipv6 neighbors"),
                ],
                "logs": _LOGS_IOS,
            },
        },
        "switch": {
            "sistema_operativo": "Cisco IOS",
            "netmiko_device_type": "cisco_ios",
            "comando_informacion": "show version",
            "patrones_error": _ERRORES_CISCO,
            "lectura": _LECTURA_CISCO,
            "patrones_informacion": _INFORMACION_CISCO,
            "modulos": {
                "interfaces": _INTERFACES_SWITCH,
                "rutas": _RUTAS_IOS,
                "sistema": _SISTEMA_IOS,
                "acl": _ACL_IOS,
                "arp_mac": [
                    "show ip arp",
                    "show mac address-table",
                    "show mac address-table count",   # útil para detectar inundación de MACs
                    opcional("show ip dhcp snooping binding"),
                    opcional("show ipv6 neighbors"),
                ],
                "logs": _LOGS_IOS,
            },
        },
        "firewall": {
            "sistema_operativo": "Cisco ASA",
            "netmiko_device_type": "cisco_asa",
            "comando_informacion": "show version",
            "patrones_error": _ERRORES_CISCO,
            "lectura": _LECTURA_CISCO,
            "patrones_informacion": _INFORMACION_CISCO,
            "modulos": _ASA,
        },
    },
}
