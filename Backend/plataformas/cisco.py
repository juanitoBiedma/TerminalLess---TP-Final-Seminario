"""Cisco: routers y switches con Cisco IOS, firewalls con Cisco ASA.

Para cada tipo, solo se listan los módulos compatibles: los que no aparecen quedan
deshabilitados en la interfaz (por ejemplo, un switch no tiene BGP ni VPN).
"""
_SISTEMA_IOS = [
    "show version",
    "show processes cpu | include CPU utilization",
    "show memory statistics",
]

FABRICANTE = {
    "id": "cisco",
    "nombre": "Cisco",
    "tipos": {
        "router": {
            "sistema_operativo": "Cisco IOS",
            "netmiko_device_type": "cisco_ios",
            "modulos": {
                "bgp": ["show ip bgp summary"],
                "interfaces": ["show ip interface brief", "show interfaces description"],
                "rutas": ["show ip route"],
                "vpn_ipsec": ["show crypto isakmp sa", "show crypto ipsec sa"],
                "sistema": _SISTEMA_IOS,
                "acl": ["show access-lists"],
                "arp_mac": ["show arp"],
                "logs": ["show logging"],
            },
        },
        "switch": {
            "sistema_operativo": "Cisco IOS",
            "netmiko_device_type": "cisco_ios",
            "modulos": {
                "interfaces": ["show ip interface brief", "show interfaces status"],
                "rutas": ["show ip route"],
                "sistema": _SISTEMA_IOS,
                "acl": ["show access-lists"],
                "arp_mac": ["show mac address-table"],
                "logs": ["show logging"],
            },
        },
        "firewall": {
            "sistema_operativo": "Cisco ASA",
            "netmiko_device_type": "cisco_asa",
            "modulos": {
                "bgp": ["show bgp summary"],
                "interfaces": ["show interface ip brief", "show nameif"],
                "rutas": ["show route"],
                "vpn_ipsec": ["show crypto isakmp sa", "show crypto ipsec sa",
                              "show vpn-sessiondb summary"],
                "sistema": ["show version", "show cpu usage", "show memory"],
                "acl": ["show access-list"],
                "arp_mac": ["show arp"],
                "logs": ["show logging"],
            },
        },
    },
}
