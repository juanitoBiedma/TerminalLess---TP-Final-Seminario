"""Herramientas para declarar los comandos de cada fabricante."""


def opcional(comando):
    """Comando complementario: depende del modelo, la versión o de lo que tenga configurado el
    equipo (IPv6, OSPF, alta disponibilidad, etc.). Si el equipo no lo reconoce, no cuenta como
    error del diagnóstico ni se muestra al operador, pero queda registrado como "no disponible".

    Los comandos sin marcar son la base del módulo: si el equipo los rechaza, el diagnóstico
    queda "con errores".
    """
    return {"comando": comando, "opcional": True}
