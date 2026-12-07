"""MikroTik: routers con RouterOS 7 (en el laboratorio, CHR: Cloud Hosted Router).

Comandos de RouterOS 7: la versión 6 cambió la sintaxis de BGP y OSPF (/routing bgp peer en
la 6, /routing bgp session y connection en la 7). Probados el 2026-10-13 contra un CHR 7.24.5
en GNS3 con un usuario del grupo "read": los 8 módulos terminan bien; /system routerboard no
existe en el CHR (complementario: se oculta). Si no hay elementos (sin BGP, sin reglas de
firewall), RouterOS no imprime nada, ni siquiera el encabezado.

Quedan afuera los comandos que muestran secretos en texto plano (/ip ipsec identity, /ppp
secret, /interface wireguard): las claves de las VPN no deben llegar a la pantalla del
operador ni al historial. También los que necesitan un dato que escribiría el operador.
"""
from plataformas.base import opcional

# Cómo avisa RouterOS que un comando falló. Van con el comienzo de la posición del error
# ("(line 1 column 7)") cuando lo tienen, para no confundirlos con texto del registro.
# Comandos que el administrador puede agregar a un módulo: un menú seguido de print
# (por ejemplo "/ip address print"), sin guardar en archivo (file=)
_LECTURA_ROUTEROS = [r"^/[\w\-/ ]*?\bprint(\s|$)"]

_ERRORES_ROUTEROS = ["bad command name", "syntax error (line", "expected end of command (line",
                     "no such item", "input does not match any value", "invalid value for argument"]

# Datos del equipo: la plantilla TextFSM de /system resource print es de RouterOS 6 y falla
# con los campos de la 7
_INFORMACION = {
    "version": [r"^\s*version:\s+(.+?)\s*$"],        # version: 7.24.5 (stable)
    "modelo": [r"^\s*board-name:\s+(.+?)\s*$"],      # board-name: CHR QEMU Standard PC ...
    "uptime": [r"^\s*uptime:\s+(.+?)\s*$"],          # uptime: 1h2m3s
}

_MODULOS = {
    "bgp": [
        "/routing bgp session print",          # sesiones establecidas con cada vecino: la base
        "/routing bgp connection print",       # vecinos configurados
        "/ip route print where bgp",           # rutas BGP en la tabla de ruteo
        opcional("/routing bgp template print"),
    ],
    "interfaces": [
        "/interface print",                    # estado: R = running, X = deshabilitada: la base
        "/interface print stats",              # contadores de tráfico, errores y descartes
        "/ip address print",
        "/interface ethernet print",
        opcional("/interface vlan print"),
        opcional("/interface bridge port print"),
        "/ip neighbor print",                  # vecinos por CDP, LLDP y MNDP
    ],
    "rutas": [
        "/ip route print count-only",          # cantidad de rutas, sin volcar la tabla entera
        "/ip route print where dst-address=0.0.0.0/0",  # ruta por defecto
        "/ip route print where connect",
        "/ip route print where static",
        opcional("/ip route print where ospf"),
        opcional("/routing ospf neighbor print"),
        opcional("/ipv6 route print"),
        "/routing table print",
        "/ip route print",                     # tabla completa al final: puede ser enorme
    ],
    "vpn_ipsec": [
        "/ip ipsec active-peers print",        # fase 1 establecida: la base
        "/ip ipsec installed-sa print",        # fase 2, con contadores
        "/ip ipsec peer print",
        "/ip ipsec policy print",
        "/ip ipsec proposal print",
        "/ip ipsec profile print",
        "/ppp active print",                   # sesiones L2TP, PPTP, SSTP, OpenVPN activas
    ],
    "sistema": [
        "/system resource print",              # versión, uptime, CPU, memoria y disco: la base
        "/system resource cpu print",          # carga por núcleo
        "/system identity print",
        opcional("/system routerboard print"),  # modelo y firmware de equipos físicos
        opcional("/system health print"),      # temperatura y voltaje: según el modelo
        "/system package print",
        opcional("/system license print"),     # nivel de licencia (CHR)
        opcional("/system ntp client print"),
        "/system clock print",
    ],
    "acl": [
        "/ip firewall filter print stats",     # reglas con contadores de coincidencias: la base
        "/ip firewall filter print",
        "/ip firewall nat print stats",
        "/ip firewall address-list print",
        "/ip firewall connection print count-only",  # conexiones abiertas
        opcional("/ipv6 firewall filter print stats"),
    ],
    "arp_mac": [
        "/ip arp print",
        opcional("/interface bridge host print"),  # tabla MAC, si hay bridges
        opcional("/ip dhcp-server lease print"),
        opcional("/ipv6 neighbor print"),
    ],
    "logs": [
        "/log print",                          # registro en memoria: la base
        opcional('/log print where topics~"critical|error"'),
        "/user active print",                  # quién está conectado al equipo
        "/system logging print",
        opcional("/system history print"),    # últimos cambios de configuración
    ],
}

FABRICANTE = {
    "id": "mikrotik",
    "nombre": "MikroTik",
    "tipos": {
        "router": {
            "sistema_operativo": "RouterOS",
            "netmiko_device_type": "mikrotik_routeros",
            "comando_informacion": "/system resource print",
            "patrones_error": _ERRORES_ROUTEROS,
            "lectura": _LECTURA_ROUTEROS,
            "patrones_informacion": _INFORMACION,
            "modulos": _MODULOS,
        },
    },
}
