#!/usr/bin/env bash
# Actualiza el código de un servidor de TerminalLess ya instalado. No toca la base de datos, el
# .env ni los certificados. Las columnas o tablas nuevas las agrega el backend solo al arrancar
# (Backend/migraciones.py).
#
# Uso, en el servidor, con el paquete de preparar_paquete_actualizacion.ps1 ya copiado (borrando
# antes el anterior: si la carpeta existe, scp -r deja el nuevo adentro del viejo):
#
#     sudo bash ~/terminalless-actualizacion/instalacion/servidor/actualizar_servidor.sh ~/terminalless-actualizacion
#
# Deja el código anterior en /opt/terminalless/Backend.anterior por si hay que volver atrás.
set -euo pipefail

PAQUETE="${1:?Uso: sudo bash actualizar_servidor.sh CARPETA_DEL_PAQUETE}"
DESTINO=/opt/terminalless
USUARIO=terminalless

[[ $EUID -eq 0 ]] || { echo "Correlo con sudo."; exit 1; }
PAQUETE="${PAQUETE%/}"
# Si la carpeta ya existía, scp -r deja el paquete nuevo ADENTRO del viejo: se instalaría el viejo
if [[ -d "$PAQUETE/$(basename "$PAQUETE")" ]]; then
    echo "Hay un paquete dentro de otro ($PAQUETE/$(basename "$PAQUETE")): el de afuera es el anterior."
    echo "Borrá la carpeta (rm -rf $PAQUETE) y volvé a copiarla desde la PC."
    exit 1
fi
[[ -f "$PAQUETE/Backend/main.py" ]] || { echo "No encuentro $PAQUETE/Backend/main.py: ¿es la carpeta del paquete?"; exit 1; }
[[ -f "$DESTINO/Backend/.env" ]] || { echo "No hay una instalación en $DESTINO: para instalar de cero, usá instalar_servidor.sh."; exit 1; }

echo "Paquete del $(cat "$PAQUETE/PAQUETE.txt" 2>/dev/null || echo '(sin fecha: armado con una versión vieja del script)')"

# Si el paquete es igual a lo instalado, no hay nada que hacer: casi seguro se copió el viejo
cambios=$(rsync -ai --dry-run --delete --checksum --exclude '__pycache__' --exclude '.env' --exclude 'certificado/' \
    "$PAQUETE/Backend/" "$DESTINO/Backend/" | grep -v '/$' | sed 's|^|Backend: |' || true)
# La aplicación que el servidor reparte a las estaciones (actualización automática, desde la 1.1.0)
if [[ -f "$PAQUETE/Frontend/App.py" ]]; then
    mkdir -p "$DESTINO/Frontend"
    cambios_aplicacion=$(rsync -ai --dry-run --delete --checksum --exclude '__pycache__' --exclude 'certificado/' \
        --exclude 'servidor.txt' "$PAQUETE/Frontend/" "$DESTINO/Frontend/" | grep -v '/$' | sed 's|^|Aplicación: |' || true)
    cambios=$(printf '%s\n%s' "$cambios" "$cambios_aplicacion" | sed '/^$/d')
fi
if [[ -z "$cambios" ]]; then
    echo "ATENCIÓN: el paquete es igual al código instalado; no se cambió nada. Si esperabas cambios,"
    echo "volvé a copiarlo desde la PC (borrando antes ~/$(basename "$PAQUETE"))."
    exit 1
fi

echo "==> Respaldo de la base y la configuración antes de actualizar"
bash "$PAQUETE/instalacion/servidor/respaldar.sh" || {
    echo "No se pudo respaldar: no se actualiza nada. Revisá el error de arriba."
    exit 1
}

echo "==> Copia del código actual en $DESTINO/Backend.anterior"
rm -rf "$DESTINO/Backend.anterior"
rsync -a --exclude '__pycache__' "$DESTINO/Backend/" "$DESTINO/Backend.anterior/"

echo "==> Código nuevo (sin tocar .env ni certificado/)"
echo "$cambios" | sed 's/^/    /'
rsync -a --delete --checksum --exclude '__pycache__' --exclude '.env' --exclude 'certificado/' \
    "$PAQUETE/Backend/" "$DESTINO/Backend/"
cp "$PAQUETE/requirements.txt" "$DESTINO/"
if [[ -f "$PAQUETE/Frontend/App.py" ]]; then
    echo "==> Aplicación para las estaciones (se actualizan solas al abrirse o al iniciar sesión)"
    rsync -a --delete --checksum --exclude '__pycache__' --exclude 'certificado/' --exclude 'servidor.txt' \
        "$PAQUETE/Frontend/" "$DESTINO/Frontend/"
    echo "    versión $(cat "$DESTINO/Frontend/VERSION" 2>/dev/null || echo '(sin VERSION)')"
fi
"$DESTINO/venv/bin/pip" install -q -r "$DESTINO/requirements.txt"
chown -R "$USUARIO:$USUARIO" "$DESTINO"

echo "==> Renovación automática del certificado HTTPS (temporizador diario)"
install -m 644 "$PAQUETE/instalacion/servidor/terminalless-certificado.service" /etc/systemd/system/
install -m 644 "$PAQUETE/instalacion/servidor/terminalless-certificado.timer" /etc/systemd/system/
install -m 755 "$PAQUETE/instalacion/servidor/renovar_certificado.sh" "$DESTINO/renovar_certificado.sh"
systemctl daemon-reload
systemctl enable --now terminalless-certificado.timer >/dev/null
echo "==> Respaldo diario (conserva 14) y comando terminalless-chequeo"
install -m 644 "$PAQUETE/instalacion/servidor/terminalless-respaldo.service" /etc/systemd/system/
install -m 644 "$PAQUETE/instalacion/servidor/terminalless-respaldo.timer" /etc/systemd/system/
install -m 755 "$PAQUETE/instalacion/servidor/respaldar.sh" "$DESTINO/respaldar.sh"
install -m 755 "$PAQUETE/instalacion/servidor/terminalless-chequeo" /usr/local/bin/terminalless-chequeo
systemctl daemon-reload
systemctl enable --now terminalless-respaldo.timer >/dev/null
runuser -u "$USUARIO" -- bash -c "cd $DESTINO/Backend && $DESTINO/venv/bin/python generar_certificado.py --renovar 0" || true

echo "==> Reinicio de los servicios"
systemctl restart terminalless-backend terminalless-worker
# Comprobación local: -k porque el certificado es para la IP del servidor, no para 127.0.0.1
for _ in $(seq 1 30); do
    if curl -fsSk https://127.0.0.1:8000/health >/dev/null 2>&1; then
        systemctl --no-pager --lines=0 status terminalless-backend terminalless-worker | grep -E '●|Active:'
        echo "Listo: el backend responde."
        echo
        terminalless-chequeo || true
        echo "Para volver atrás: sudo rsync -a --delete $DESTINO/Backend.anterior/ $DESTINO/Backend/ && sudo systemctl restart terminalless-backend terminalless-worker"
        exit 0
    fi
    sleep 1
done
echo "El backend no respondió en 30 segundos. Últimas líneas del registro:"
journalctl -u terminalless-backend -n 30 --no-pager
exit 1
