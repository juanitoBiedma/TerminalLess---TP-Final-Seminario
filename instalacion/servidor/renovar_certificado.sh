#!/usr/bin/env bash
# Renovación automática del certificado HTTPS del backend. La corre todos los días el
# temporizador terminalless-certificado.timer (no hace falta correrla a mano).
#
# Si el certificado vence dentro de 60 días, lo vuelve a emitir con las mismas direcciones y la
# misma autoridad certificante (las estaciones no se tocan), reinicia el backend y comprueba que
# responda. Si todavía no hace falta, no hace nada. El resultado queda en el registro:
#
#     journalctl -u terminalless-certificado
set -uo pipefail

DESTINO=/opt/terminalless
USUARIO=terminalless

cd "$DESTINO/Backend" || exit 1
runuser -u "$USUARIO" -- "$DESTINO/venv/bin/python" generar_certificado.py --renovar
resultado=$?
case $resultado in
    0) ;;               # renovado: hay que reiniciar el backend
    2) exit 0 ;;        # todavía vigente
    *) echo "No se pudo renovar el certificado (código $resultado)."; exit "$resultado" ;;
esac

systemctl restart terminalless-backend
for _ in $(seq 1 30); do
    if curl -fsS --cacert "$DESTINO/Backend/certificado/ca.crt" https://127.0.0.1:8000/health >/dev/null 2>&1; then
        echo "Backend reiniciado con el certificado nuevo: responde."
        exit 0
    fi
    sleep 1
done
echo "El backend no respondió después de renovar el certificado. Últimas líneas del registro:"
journalctl -u terminalless-backend -n 30 --no-pager
exit 1
