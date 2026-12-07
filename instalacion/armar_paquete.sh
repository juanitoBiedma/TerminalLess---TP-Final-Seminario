#!/usr/bin/env bash
# Arma el paquete de distribución de TerminalLess, un .tar.gz listo para instalar o actualizar el
# servidor y las estaciones, sin necesidad de Windows (corre en Linux, macOS o Git Bash):
#
#     bash instalacion/armar_paquete.sh            -> dist/terminalless-VERSIÓN.tar.gz
#     bash instalacion/armar_paquete.sh /otra/carpeta
#
# Lleva el código del backend y de la aplicación, los instaladores y la guía (LEEME.md). No lleva
# datos ni secretos: ni la base, ni .env, ni certificados (el servidor crea los suyos al
# instalarse y las estaciones bajan el ca.crt del servidor). Para migrar la base de una
# instalación existente se usa preparar_paquete_servidor.ps1 (ver LEEME.md).
set -euo pipefail

RAIZ="$(cd "$(dirname "$0")/.." && pwd)"
VERSION="$(tr -d '[:space:]' < "$RAIZ/VERSION")"
NOMBRE="terminalless-$VERSION"
SALIDA="${1:-$RAIZ/dist}"
TEMPORAL="$(mktemp -d)"
trap 'rm -rf "$TEMPORAL"' EXIT
DESTINO="$TEMPORAL/$NOMBRE"
mkdir -p "$DESTINO"

echo "==> Copiando el código (sin caché, secretos ni certificados)"
tar -C "$RAIZ" --exclude='__pycache__' --exclude='*.pyc' --exclude='.env' --exclude='certificado' \
    -cf - Backend Frontend instalacion requirements.txt VERSION | tar -C "$DESTINO" -xf -
cp "$RAIZ/instalacion/LEEME.md" "$DESTINO/LEEME.md"
# La versión viaja también adentro de cada componente (en el servidor y en la estación se instalan solos)
cp "$RAIZ/VERSION" "$DESTINO/Backend/VERSION"
cp "$RAIZ/VERSION" "$DESTINO/Frontend/VERSION"
date '+%Y-%m-%d %H:%M' > "$DESTINO/PAQUETE.txt"

# Los scripts y servicios de Linux tienen que tener fin de línea LF (en Windows Git puede dejar CRLF)
find "$DESTINO/instalacion" -type f \( -name '*.sh' -o -name '*.service' -o -name '*.timer' -o -name 'terminalless-chequeo' \) -print |
    while IFS= read -r archivo; do
        tr -d '\r' < "$archivo" > "$archivo.lf" && mv "$archivo.lf" "$archivo"
    done
find "$DESTINO/instalacion" \( -name '*.sh' -o -name 'terminalless-chequeo' \) -exec chmod +x {} +

# Nunca puede salir un secreto en el paquete
if [[ -n "$(find "$DESTINO" \( -name '.env' -o -name '*.key' -o -name '*.dump' \) -print)" ]]; then
    echo "ERROR: el paquete tiene un .env, una clave privada o un respaldo de la base. No se armó." >&2
    exit 1
fi

mkdir -p "$SALIDA"
ARCHIVO="$SALIDA/$NOMBRE.tar.gz"
tar -C "$TEMPORAL" -czf "$ARCHIVO" "$NOMBRE"
if command -v sha256sum >/dev/null; then
    HUELLA="$(sha256sum "$ARCHIVO" | cut -d' ' -f1)"
else
    HUELLA="$(shasum -a 256 "$ARCHIVO" | cut -d' ' -f1)"   # macOS
fi
echo "$HUELLA  $NOMBRE.tar.gz" > "$ARCHIVO.sha256"

cat <<EOF

Paquete listo: $ARCHIVO ($(du -h "$ARCHIVO" | cut -f1))
SHA-256: $HUELLA  (también en $NOMBRE.tar.gz.sha256)

Servidor (Ubuntu Server 24.04), después de copiarlo (scp, USB o descarga):
    tar xzf $NOMBRE.tar.gz && cd $NOMBRE
    sudo bash instalacion/servidor/instalar_servidor.sh                 (instalación nueva)
    sudo bash instalacion/servidor/actualizar_servidor.sh "\$PWD"        (actualizar uno ya instalado)

Estación Linux (no hace falta copiarle el certificado: el instalador lo baja del servidor):
    tar xzf $NOMBRE.tar.gz && cd $NOMBRE
    bash instalacion/cliente/instalar_cliente.sh
EOF
