#!/usr/bin/env bash
# Actualiza la aplicación del operador en una estación Linux ya instalada (~/TerminalLess). No
# toca el certificado del servidor (certificado/ca.crt) ni la dirección del backend.
#
# Uso, en la estación (el paquete se baja del servidor, porque la estación no acepta conexiones):
#
#     rm -rf ~/terminalless-actualizacion      (el paquete anterior, si quedó)
#     scp -r USUARIO@IP_DEL_SERVIDOR:~/terminalless-actualizacion ~/
#     bash ~/terminalless-actualizacion/instalacion/cliente/actualizar_cliente.sh ~/terminalless-actualizacion
set -euo pipefail

PAQUETE="${1:?Uso: bash actualizar_cliente.sh CARPETA_DEL_PAQUETE}"
DESTINO="$HOME/TerminalLess"

PAQUETE="${PAQUETE%/}"
# Si la carpeta ya existía, scp -r deja el paquete nuevo ADENTRO del viejo: se instalaría el viejo
if [[ -d "$PAQUETE/$(basename "$PAQUETE")" ]]; then
    echo "Hay un paquete dentro de otro ($PAQUETE/$(basename "$PAQUETE")): el de afuera es el anterior."
    echo "Borrá la carpeta y bajala de nuevo:"
    echo "    rm -rf $PAQUETE && scp -r USUARIO@IP_DEL_SERVIDOR:~/$(basename "$PAQUETE") ~/"
    exit 1
fi
[[ -f "$PAQUETE/Frontend/App.py" ]] || { echo "No encuentro $PAQUETE/Frontend/App.py: ¿es la carpeta del paquete?"; exit 1; }
[[ -f "$DESTINO/terminalless.sh" ]] || { echo "No hay una instalación en $DESTINO: para instalar de cero, usá instalar_cliente.sh."; exit 1; }
echo "Paquete del $(cat "$PAQUETE/PAQUETE.txt" 2>/dev/null || echo '(sin fecha: armado con una versión vieja del script)')"

echo "==> Aplicación nueva en $DESTINO (sin tocar certificado/ ni el lanzador)"
cambiados=()
for archivo in "$PAQUETE"/Frontend/*.py "$PAQUETE"/Frontend/requirements.txt "$PAQUETE"/Frontend/VERSION; do
    [[ -f "$archivo" ]] || continue
    cmp -s "$archivo" "$DESTINO/$(basename "$archivo")" || cambiados+=("$(basename "$archivo")")
    cp "$archivo" "$DESTINO/"
done
find "$DESTINO" -name __pycache__ -type d -prune -exec rm -rf {} +
"$DESTINO/venv/bin/pip" install -q -r "$DESTINO/requirements.txt"
if [[ ${#cambiados[@]} -eq 0 ]]; then
    echo "ATENCIÓN: ningún archivo cambió; la estación ya tenía este paquete. Si esperabas cambios,"
    echo "el paquete del servidor es el viejo: volvé a copiarlo desde la PC (borrando antes el anterior)."
    exit 1
fi
echo "Archivos actualizados (${#cambiados[@]}): ${cambiados[*]}"
echo "Listo. Si la aplicación estaba abierta, cerrala y volvé a abrirla."
