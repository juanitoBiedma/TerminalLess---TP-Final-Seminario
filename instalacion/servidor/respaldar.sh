#!/usr/bin/env bash
# Respaldo de TerminalLess (2026-11-23). Lo corre todos los días el temporizador
# terminalless-respaldo.timer; también se puede correr a mano:  sudo /opt/terminalless/respaldar.sh
#
# Guarda en /var/backups/terminalless (solo root puede leerla):
#   terminalless-AAAAMMDD-HHMM.dump          la base completa (pg_dump, formato personalizado)
#   configuracion-AAAAMMDD-HHMM.tar.gz        el .env (con la clave de cifrado: sin ella las
#                                             credenciales SSH del respaldo no sirven) y los certificados
# Conserva los últimos 14 respaldos (TERMINALLESS_RESPALDOS para cambiarlo). Restaurar: ver LEEME.md.
set -euo pipefail

CARPETA=/var/backups/terminalless
DESTINO=/opt/terminalless
CONSERVAR="${TERMINALLESS_RESPALDOS:-14}"

[[ $EUID -eq 0 ]] || { echo "Correlo con sudo."; exit 1; }
install -d -m 700 "$CARPETA"
umask 077
marca="$(date +%Y%m%d-%H%M)"
base="$CARPETA/terminalless-$marca.dump"
configuracion="$CARPETA/configuracion-$marca.tar.gz"

# Primero a un temporal: un respaldo cortado a la mitad nunca queda con el nombre definitivo
runuser -u postgres -- pg_dump -Fc terminalless > "$base.parcial"
mv "$base.parcial" "$base"
tar -C "$DESTINO/Backend" -czf "$configuracion" .env certificado

# Rotación: quedan los más nuevos
for patron in 'terminalless-*.dump' 'configuracion-*.tar.gz'; do
    find "$CARPETA" -maxdepth 1 -type f -name "$patron" -printf '%T@ %p\n' | sort -rn |
        tail -n +"$((CONSERVAR + 1))" | cut -d' ' -f2- | xargs -r rm -f
done
rm -f "$CARPETA"/*.parcial

echo "Respaldo listo: $(basename "$base") ($(du -h "$base" | cut -f1)) y $(basename "$configuracion")."
echo "Respaldos guardados: $(find "$CARPETA" -maxdepth 1 -name 'terminalless-*.dump' | wc -l) (se conservan $CONSERVAR)."
