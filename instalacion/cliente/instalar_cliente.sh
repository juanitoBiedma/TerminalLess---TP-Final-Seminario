#!/usr/bin/env bash
# Instala la aplicación del operador de TerminalLess en una estación Linux con escritorio
# (probado en Ubuntu 26.04; pensado también para Ubuntu/Xubuntu 24.04). Se corre como el usuario que va a usar la aplicación
# (pide sudo solo para instalar Tkinter), desde la carpeta del paquete armado con
# preparar_paquete_cliente.ps1:
#
#     cd ~/terminalless-cliente && bash instalacion/cliente/instalar_cliente.sh
#
# La estación no guarda credenciales de equipos ni se conecta a la base ni a los equipos:
# solo necesita llegar al backend (HTTPS, puerto 8000) y confiar en su autoridad certificante.
set -euo pipefail

PAQUETE="$(cd "$(dirname "$0")/../.." && pwd)"
DESTINO="$HOME/TerminalLess"

[[ -f "$PAQUETE/Frontend/App.py" ]] || { echo "No encuentro Frontend/ en $PAQUETE"; exit 1; }
read -rp "IP o nombre del servidor de TerminalLess (por ejemplo 192.168.5.20): " SERVIDOR
[[ -n "$SERVIDOR" ]] || { echo "Falta la dirección del servidor."; exit 1; }

echo "==> Python con Tkinter"
sudo apt-get update -q  # con la lista de paquetes vieja, apt da 404
sudo apt-get install -y -q python3-tk python3-venv curl openssl

# Certificado del servidor: si el paquete no lo trae, se baja del propio servidor (es público) y se
# muestra su huella para compararla con la que mostró el instalador del servidor (así nadie puede
# hacerse pasar por él durante la instalación)
CA="$PAQUETE/Frontend/certificado/ca.crt"
if [[ ! -f "$CA" ]]; then
    echo "==> Certificado del servidor (se baja de https://$SERVIDOR:8000)"
    mkdir -p "$(dirname "$CA")"
    if ! curl -fsSk "https://$SERVIDOR:8000/instalacion/ca.crt" -o "$CA.nuevo"; then
        rm -f "$CA.nuevo"
        echo "No se pudo bajar el certificado del servidor (¿dirección, firewall o servidor apagado?)."
        exit 1
    fi
    echo "Huella SHA-256 del certificado recibido:"
    echo "    $(openssl x509 -in "$CA.nuevo" -noout -fingerprint -sha256 | cut -d= -f2)"
    read -rp "¿Es la misma que mostró el servidor al instalarse? (s/N): " COINCIDE
    if [[ "${COINCIDE,,}" != "s" ]]; then
        rm -f "$CA.nuevo"
        echo "No se instaló: el certificado no es el del servidor. Avisá al administrador."
        exit 1
    fi
    mv "$CA.nuevo" "$CA"
fi

echo "==> Aplicación en $DESTINO"
mkdir -p "$DESTINO"
cp -r "$PAQUETE/Frontend/." "$DESTINO/"
find "$DESTINO" -name __pycache__ -type d -prune -exec rm -rf {} +
[[ -d "$DESTINO/venv" ]] || python3 -m venv --system-site-packages "$DESTINO/venv"
"$DESTINO/venv/bin/pip" install -q -r "$DESTINO/requirements.txt"

echo "==> Lanzador"
cat > "$DESTINO/terminalless.sh" <<EOF
#!/usr/bin/env bash
export TERMINALLESS_BACKEND=https://$SERVIDOR:8000
cd "$DESTINO" && exec "$DESTINO/venv/bin/python" App.py
EOF
chmod +x "$DESTINO/terminalless.sh"
mkdir -p "$HOME/.local/share/applications"
cat > "$HOME/.local/share/applications/terminalless.desktop" <<EOF
[Desktop Entry]
Type=Application
Name=TerminalLess
Comment=Diagnóstico de dispositivos de red sin línea de comandos
Exec=$DESTINO/terminalless.sh
Terminal=false
Categories=Network;
EOF

echo "==> Comprobación de la conexión con el backend"
if curl -fsS --cacert "$DESTINO/certificado/ca.crt" "https://$SERVIDOR:8000/health" >/dev/null; then
    echo "El backend responde y su certificado es el de la instalación."
else
    echo "AVISO: no se pudo verificar https://$SERVIDOR:8000/health (¿servidor apagado, firewall, ca.crt de otra instalación?)."
fi
echo
echo "Listo. Abrir con el menú de aplicaciones (TerminalLess) o con: $DESTINO/terminalless.sh"
