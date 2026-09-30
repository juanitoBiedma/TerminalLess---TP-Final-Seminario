"""Catálogo de plataformas soportadas: fabricantes, tipos de dispositivo, módulos y comandos.

Cada fabricante vive en su propio archivo dentro de esta carpeta y define un diccionario
FABRICANTE. Cada tipo de dispositivo de ese fabricante declara su sistema operativo, el
driver de Netmiko que le corresponde y los comandos de cada módulo compatible. Para sumar
un fabricante nuevo alcanza con crear su archivo y agregarlo a la lista FABRICANTES de
abajo: el resto del sistema no se toca.

Todos los comandos son de solo lectura (la tesis excluye modificar configuraciones).
"""
from plataformas import cisco

# Tipos de dispositivo del alcance (id -> nombre visible)
TIPOS = {
    "router": "Router",
    "switch": "Switch",
    "firewall": "Firewall",
}

# Marcas definidas en la tesis para cada tipo de dispositivo (capítulo 3, alcance)
ALCANCE = {
    "router": {"cisco", "mikrotik", "huawei"},
    "switch": {"cisco", "fortinet", "aruba"},
    "firewall": {"cisco", "fortinet", "paloalto"},
}

# Módulos de diagnóstico, en el orden en que se muestran en la grilla (id -> nombre visible)
MODULOS = {
    "bgp": "BGP",
    "interfaces": "Interfaces",
    "rutas": "Rutas",
    "vpn_ipsec": "VPN / IPsec",
    "sistema": "Sistema",
    "acl": "ACL",
    "arp_mac": "ARP / MAC",
    "logs": "Logs",
}

# Fabricantes implementados, en el orden en que aparecen en el desplegable
FABRICANTES = [
    cisco.FABRICANTE,
]


def _validar():
    """Falla al arrancar si un archivo de fabricante tiene un error o se sale del alcance."""
    ids = set()
    for fabricante in FABRICANTES:
        id_fab = fabricante["id"]
        if id_fab in ids:
            raise ValueError(f"Fabricante repetido en el catálogo: {id_fab}")
        ids.add(id_fab)
        for tipo, plataforma in fabricante["tipos"].items():
            if tipo not in TIPOS:
                raise ValueError(f"{id_fab}: tipo de dispositivo desconocido '{tipo}'")
            if id_fab not in ALCANCE[tipo]:
                raise ValueError(f"{id_fab}: '{tipo}' no está en el alcance definido en la tesis")
            for clave in ("sistema_operativo", "netmiko_device_type", "modulos"):
                if not plataforma.get(clave):
                    raise ValueError(f"{id_fab}/{tipo}: falta '{clave}'")
            for modulo, comandos in plataforma["modulos"].items():
                if modulo not in MODULOS:
                    raise ValueError(f"{id_fab}/{tipo}: módulo desconocido '{modulo}'")
                if not comandos:
                    raise ValueError(f"{id_fab}/{tipo}/{modulo}: no tiene comandos")


_validar()


def plataforma(fabricante_id, tipo_id):
    """Datos de un fabricante + tipo (sistema operativo, driver, módulos), o None si no existe."""
    for fabricante in FABRICANTES:
        if fabricante["id"] == fabricante_id:
            return fabricante["tipos"].get(tipo_id)
    return None


def comandos(fabricante_id, tipo_id, modulo_id):
    """Comandos que corresponden a un módulo en una plataforma, o None si no es compatible."""
    datos = plataforma(fabricante_id, tipo_id)
    return datos["modulos"].get(modulo_id) if datos else None
