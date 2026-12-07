"""Catálogo de plataformas soportadas: fabricantes, tipos de dispositivo, módulos y comandos.

Cada fabricante vive en su propio archivo dentro de esta carpeta y define un diccionario
FABRICANTE. Cada tipo de dispositivo de ese fabricante declara su sistema operativo, el
driver de Netmiko que le corresponde, el comando que trae la información básica del equipo
al conectar, los textos con los que el equipo avisa que un comando falló, qué comandos de lectura
puede agregar el administrador a un módulo ("lectura") y los comandos de cada módulo compatible
(los "de fábrica": el administrador los puede desactivar y reordenar, ver personalizacion.py). Para sumar
un fabricante nuevo alcanza con crear su archivo y agregarlo a la lista FABRICANTES de
abajo: el resto del sistema no se toca.

Todos los comandos son de solo lectura (la tesis excluye modificar configuraciones).

Cada módulo es una lista de comandos en el orden en que se ejecutan. Un texto es un comando
base; opcional("...") marca un comando complementario (ver plataformas/base.py). Así cada
fabricante y cada tipo declaran solo lo que existe en su sistema operativo, y lo que depende
del modelo o la versión no hace fallar el diagnóstico.
"""
import re

from plataformas import aruba, cisco, fortinet, huawei, mikrotik, paloalto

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
    mikrotik.FABRICANTE,
    huawei.FABRICANTE,
    aruba.FABRICANTE,
    fortinet.FABRICANTE,
    paloalto.FABRICANTE,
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
            for clave in ("sistema_operativo", "netmiko_device_type", "comando_informacion",
                          "patrones_error", "lectura", "modulos"):
                if not plataforma.get(clave):
                    raise ValueError(f"{id_fab}/{tipo}: falta '{clave}'")
            for modulo, comandos in plataforma["modulos"].items():
                if modulo not in MODULOS:
                    raise ValueError(f"{id_fab}/{tipo}: módulo desconocido '{modulo}'")
                plataforma["modulos"][modulo] = comandos = [_normalizar(c, id_fab, tipo, modulo)
                                                            for c in comandos]
                if not any(not c["opcional"] for c in comandos):
                    raise ValueError(f"{id_fab}/{tipo}/{modulo}: necesita al menos un comando base")
                textos = [c["comando"] for c in comandos]
                if len(textos) != len(set(textos)):
                    raise ValueError(f"{id_fab}/{tipo}/{modulo}: hay comandos repetidos")


def _normalizar(comando, id_fab, tipo, modulo):
    """Texto -> comando base; opcional("...") -> complementario. Siempre {comando, opcional}."""
    if isinstance(comando, str):
        comando = {"comando": comando, "opcional": False}
    if not isinstance(comando, dict) or not str(comando.get("comando", "")).strip():
        raise ValueError(f"{id_fab}/{tipo}/{modulo}: comando mal declarado: {comando!r}")
    return {"comando": comando["comando"].strip(), "opcional": bool(comando.get("opcional"))}


_validar()


def fabricante(fabricante_id):
    """Datos de un fabricante del catálogo, o None si no está implementado."""
    return next((f for f in FABRICANTES if f["id"] == fabricante_id), None)


def plataforma(fabricante_id, tipo_id):
    """Datos de un fabricante + tipo (sistema operativo, driver, módulos), o None si no existe."""
    datos = fabricante(fabricante_id)
    return datos["tipos"].get(tipo_id) if datos else None


def comandos(fabricante_id, tipo_id, modulo_id):
    """Comandos de un módulo en una plataforma ([{comando, opcional}]), o None si no es compatible."""
    datos = plataforma(fabricante_id, tipo_id)
    lista = datos["modulos"].get(modulo_id) if datos else None
    return [dict(c) for c in lista] if lista is not None else None


# Lo que ningún comando propio puede tener, en ninguna plataforma: encadenar comandos o mandar la
# salida a un archivo del equipo (| redirect, | tee, | append, >, file=)
_PROHIBIDO = re.compile(r"[;\n\r>]|\|\s*(redirect|tee|append)\b|\bfile=", re.IGNORECASE)


def motivo_comando_no_permitido(fabricante_id, tipo_id, comando):
    """None si el administrador puede agregar `comando` a un módulo de esa plataforma; si no, el
    motivo. Solo se aceptan comandos de lectura: cada plataforma declara cuáles en "lectura"."""
    datos = plataforma(fabricante_id, tipo_id)
    if datos is None:
        return "La plataforma no existe."
    if _PROHIBIDO.search(comando):
        return "El comando no puede encadenar otros comandos ni guardar la salida en un archivo del equipo."
    if not any(re.match(patron, comando) for patron in datos["lectura"]):
        return (f"En {datos['sistema_operativo']} solo se pueden agregar comandos de lectura "
                f"({_ejemplos_de_lectura(datos['lectura'])}).")
    return None


def _ejemplos_de_lectura(patrones):
    nombres = {r"^show\s": "show …", r"^display\s": "display …", r"^get\s": "get …"}
    return ", ".join(nombres.get(p, "un menú seguido de print, por ejemplo /ip address print") for p in patrones)


def salida_con_error(plataforma, salida):
    """True si la salida de un comando contiene un aviso de error del sistema operativo."""
    return any(patron in salida for patron in plataforma["patrones_error"])
