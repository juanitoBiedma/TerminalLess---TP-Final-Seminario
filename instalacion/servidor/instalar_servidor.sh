#!/usr/bin/env bash
# Instala el servidor de TerminalLess (backend + worker + PostgreSQL + Redis) en Ubuntu Server
# 24.04. Se corre con sudo desde la carpeta del paquete armado con preparar_paquete_servidor.ps1:
#
#     cd ~/terminalless-paquete && sudo bash instalacion/servidor/instalar_servidor.sh
#
# Se puede volver a correr: lo que ya está hecho no se rehace. Pide la contraseña nueva del
# usuario de la base, la IP por la que las estaciones llegan al servidor y, si lo hay, el nombre
# DNS del servidor (queda en el certificado). Nunca imprime contraseñas.
#
# Qué queda instalado:
#   /opt/terminalless/Backend       código del backend, .env (solo lo lee el usuario terminalless)
#   /opt/terminalless/venv          entorno de Python con requirements.txt
#   PostgreSQL 18 (repositorio oficial del proyecto PostgreSQL), base "terminalless"
#   Redis escuchando solo en 127.0.0.1 (ya no expuesto a la red)
#   servicios systemd: terminalless-backend (HTTPS, puerto 8000) y terminalless-worker (Celery)
#   temporizador terminalless-certificado.timer: renueva solo el certificado HTTPS antes de que venza
set -euo pipefail

PAQUETE="$(cd "$(dirname "$0")/../.." && pwd)"
DESTINO=/opt/terminalless
USUARIO=terminalless
BASE=terminalless
USUARIO_BASE=terminalless_app

paso() { printf '\n\033[1;34m==> %s\033[0m\n' "$*"; }
falla() { printf '\033[1;31mERROR: %s\033[0m\n' "$*" >&2; exit 1; }

[[ $EUID -eq 0 ]] || falla "correlo con sudo"
grep -q 'VERSION_ID="24.04"' /etc/os-release || echo "Aviso: probado en Ubuntu 24.04; esta versión es otra."
[[ -f "$PAQUETE/Backend/main.py" && -f "$PAQUETE/requirements.txt" ]] || falla "no encuentro Backend/ y requirements.txt en $PAQUETE"

read -rp "IP del servidor para las estaciones (por ejemplo 192.168.5.20): " IP_SERVIDOR
[[ -n "$IP_SERVIDOR" ]] || falla "falta la IP"
echo "Si en la red hay un nombre DNS para el servidor (por ejemplo terminalless.empresa.local), conviene"
echo "que las estaciones usen ese nombre: si el servidor cambia de IP o de máquina, alcanza con actualizar el DNS."
read -rp "Nombre DNS del servidor (opcional, Enter para omitir): " NOMBRE_DNS
[[ -z "$NOMBRE_DNS" || "$NOMBRE_DNS" =~ ^[A-Za-z0-9]([A-Za-z0-9.-]*[A-Za-z0-9])?$ ]] || falla "nombre DNS inválido: $NOMBRE_DNS"
DIRECCION_ESTACIONES="${NOMBRE_DNS:-$IP_SERVIDOR}"

paso "Paquetes del sistema"
apt-get update -q
apt-get install -y -q python3-venv python3-pip curl ca-certificates gnupg ufw rsync redis-server

paso "PostgreSQL 18 (repositorio oficial apt.postgresql.org, misma versión que en desarrollo)"
if ! command -v /usr/lib/postgresql/18/bin/postgres >/dev/null; then
    install -d /usr/share/postgresql-common/pgdg
    curl -fsSL -o /usr/share/postgresql-common/pgdg/apt.postgresql.org.asc https://www.postgresql.org/media/keys/ACCC4CF8.asc
    . /etc/os-release
    echo "deb [signed-by=/usr/share/postgresql-common/pgdg/apt.postgresql.org.asc] https://apt.postgresql.org/pub/repos/apt ${VERSION_CODENAME}-pgdg main" \
        > /etc/apt/sources.list.d/pgdg.list
    apt-get update -q
    apt-get install -y -q postgresql-18
fi
systemctl enable --now postgresql

paso "Usuario del sistema y código en $DESTINO"
id "$USUARIO" >/dev/null 2>&1 || useradd --system --home "$DESTINO" --shell /usr/sbin/nologin "$USUARIO"
install -d -o "$USUARIO" -g "$USUARIO" "$DESTINO"
# El .env y los certificados de una instalación anterior se conservan si el paquete no trae otros
rsync -a --exclude '__pycache__' --exclude '.env' --exclude 'certificado/' "$PAQUETE/Backend/" "$DESTINO/Backend/"
cp "$PAQUETE/requirements.txt" "$DESTINO/"
# Copia de la aplicación del operador que el servidor reparte a las estaciones (actualización automática)
if [[ -f "$PAQUETE/Frontend/App.py" ]]; then
    rsync -a --delete --exclude '__pycache__' --exclude 'certificado/' --exclude 'servidor.txt' \
        "$PAQUETE/Frontend/" "$DESTINO/Frontend/"
fi
install -d "$DESTINO/Backend/certificado"
for archivo in ca.crt ca.key; do  # misma autoridad certificante: las estaciones no se tocan
    [[ -f "$PAQUETE/Backend/certificado/$archivo" && ! -f "$DESTINO/Backend/certificado/$archivo" ]] \
        && cp "$PAQUETE/Backend/certificado/$archivo" "$DESTINO/Backend/certificado/"
done

paso "Entorno de Python"
[[ -d "$DESTINO/venv" ]] || python3 -m venv "$DESTINO/venv"
"$DESTINO/venv/bin/pip" install -q --upgrade pip
"$DESTINO/venv/bin/pip" install -q -r "$DESTINO/requirements.txt"

paso "Base de datos"
if ! sudo -u postgres psql -tAc "SELECT 1 FROM pg_roles WHERE rolname='$USUARIO_BASE'" | grep -q 1; then
    read -rsp "Contraseña nueva para el usuario $USUARIO_BASE de PostgreSQL (letras, números, - y _): " CLAVE_BASE; echo
    [[ "$CLAVE_BASE" =~ ^[A-Za-z0-9_-]{8,}$ ]] || falla "la contraseña tiene que tener 8 o más letras, números, - o _"
    sudo -u postgres psql -q -c "CREATE ROLE $USUARIO_BASE LOGIN PASSWORD '$CLAVE_BASE'"
    sudo -u postgres psql -q -c "CREATE DATABASE $BASE OWNER $USUARIO_BASE ENCODING 'UTF8' TEMPLATE template0"
    NUEVA_BASE=1
else
    echo "El usuario $USUARIO_BASE ya existe: se deja como está."
    NUEVA_BASE=0
fi

paso "Redis solo para este servidor (127.0.0.1)"
CONF_REDIS=/etc/redis/redis.conf
sed -i -E 's/^bind .*/bind 127.0.0.1 -::1/' "$CONF_REDIS"
CLAVE_REDIS=$(grep -E '^requirepass ' "$CONF_REDIS" | awk '{print $2}' || true)
if [[ -z "$CLAVE_REDIS" ]]; then
    CLAVE_REDIS=$(tr -dc 'A-Za-z0-9' </dev/urandom | head -c 32)
    echo "requirepass $CLAVE_REDIS" >> "$CONF_REDIS"
fi
systemctl restart redis-server
systemctl enable redis-server >/dev/null

paso "Configuración del backend (.env)"
ENV="$DESTINO/Backend/.env"
if [[ ! -f "$ENV" ]]; then
    if [[ -f "$PAQUETE/Backend/.env" ]]; then
        # Se reutiliza la clave maestra de cifrado: sin ella, las credenciales SSH guardadas
        # en la base que se migra no se pueden descifrar
        CLAVE_CIFRADO=$(grep -E '^CLAVE_CIFRADO=' "$PAQUETE/Backend/.env" | cut -d= -f2-)
    fi
    [[ -n "${CLAVE_CIFRADO:-}" ]] || CLAVE_CIFRADO=$("$DESTINO/venv/bin/python" -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())")
    [[ -n "${CLAVE_BASE:-}" ]] || { read -rsp "Contraseña del usuario $USUARIO_BASE de PostgreSQL: " CLAVE_BASE; echo; }
    umask 077
    cat > "$ENV" <<EOF
# Generado por instalar_servidor.sh. No se sube a GitHub.
DATABASE_URL=postgresql+psycopg2://$USUARIO_BASE:$CLAVE_BASE@127.0.0.1:5432/$BASE
CLAVE_CIFRADO=$CLAVE_CIFRADO
REDIS_URL=redis://:$CLAVE_REDIS@127.0.0.1:6379/0
EOF
    umask 022
fi
chown -R "$USUARIO:$USUARIO" "$DESTINO"
chmod 600 "$ENV"

paso "Certificado HTTPS del backend para $IP_SERVIDOR${NOMBRE_DNS:+ y $NOMBRE_DNS}"
(cd "$DESTINO/Backend" && sudo -u "$USUARIO" "$DESTINO/venv/bin/python" generar_certificado.py "$IP_SERVIDOR" "$(hostname)" $NOMBRE_DNS)
chmod 600 "$DESTINO/Backend/certificado/"*.key

paso "Datos"
if [[ "$NUEVA_BASE" == 1 && -f "$PAQUETE/terminalless.dump" ]]; then
    # Se restaura con el usuario de la aplicación para que quede como dueño de las tablas
    PGPASSWORD="$CLAVE_BASE" /usr/lib/postgresql/18/bin/pg_restore -h 127.0.0.1 -U "$USUARIO_BASE" -d "$BASE" \
        --no-owner --no-privileges "$PAQUETE/terminalless.dump"
    echo "Base restaurada desde terminalless.dump."
elif [[ "$NUEVA_BASE" == 1 ]]; then
    echo "No hay terminalless.dump: la base arranca vacía (las tablas las crea el backend al iniciar)."
    echo "Al final se crea el usuario «admin», sin contraseña: la define en su primer ingreso."
fi

paso "Servicios"
install -m 644 "$PAQUETE/instalacion/servidor/terminalless-backend.service" /etc/systemd/system/
install -m 644 "$PAQUETE/instalacion/servidor/terminalless-worker.service" /etc/systemd/system/
install -m 644 "$PAQUETE/instalacion/servidor/terminalless-certificado.service" /etc/systemd/system/
install -m 644 "$PAQUETE/instalacion/servidor/terminalless-certificado.timer" /etc/systemd/system/
install -m 755 "$PAQUETE/instalacion/servidor/renovar_certificado.sh" "$DESTINO/renovar_certificado.sh"
systemctl daemon-reload
systemctl enable terminalless-backend terminalless-worker >/dev/null
systemctl restart terminalless-backend terminalless-worker
# Renovación automática del certificado: lo revisa todos los días y lo rehace 60 días antes de que venza
systemctl enable --now terminalless-certificado.timer >/dev/null
# Respaldo diario de la base y la configuración (conserva 14) y el comando terminalless-chequeo
install -m 644 "$PAQUETE/instalacion/servidor/terminalless-respaldo.service" /etc/systemd/system/
install -m 644 "$PAQUETE/instalacion/servidor/terminalless-respaldo.timer" /etc/systemd/system/
install -m 755 "$PAQUETE/instalacion/servidor/respaldar.sh" "$DESTINO/respaldar.sh"
install -m 755 "$PAQUETE/instalacion/servidor/terminalless-chequeo" /usr/local/bin/terminalless-chequeo
systemctl daemon-reload
systemctl enable --now terminalless-respaldo.timer >/dev/null

paso "Firewall (ufw): SSH y el backend; Redis y PostgreSQL no se exponen"
ufw allow OpenSSH >/dev/null
ufw allow 8000/tcp comment 'TerminalLess backend (HTTPS)' >/dev/null
# Las reglas viejas que abrían Redis a la PC de desarrollo ya no hacen falta (de la última a la primera)
for regla in $(ufw status numbered | grep -E '\b6379\b' | sed -E 's/^\[ *([0-9]+)\].*/\1/' | sort -rn); do
    ufw --force delete "$regla" >/dev/null
done
ufw --force enable >/dev/null

paso "Comprobación"
for i in $(seq 1 20); do
    if curl -fsS --cacert "$DESTINO/Backend/certificado/ca.crt" "https://127.0.0.1:8000/health" >/dev/null 2>&1; then break; fi
    sleep 1
done
curl -fsS --cacert "$DESTINO/Backend/certificado/ca.crt" "https://127.0.0.1:8000/health" && echo
systemctl --no-pager --lines=0 status terminalless-backend terminalless-worker | grep -E '●|Active:'

paso "Administrador inicial"
# Solo si la base no tiene ningún usuario (instalación nueva): «admin», sin contraseña
(cd "$DESTINO/Backend" && sudo -u "$USUARIO" "$DESTINO/venv/bin/python" operadores.py inicial)

paso "Primer respaldo"
"$DESTINO/respaldar.sh" || echo "AVISO: no se pudo hacer el primer respaldo (ver arriba)."

paso "Chequeo del servidor"
terminalless-chequeo || true
cat <<EOF

Listo. En cada estación de operador:
  - el instalador de la estación baja solo el certificado del servidor y muestra su huella, que
    tiene que ser esta (anotala):
      $(openssl x509 -in "$DESTINO/Backend/certificado/ca.crt" -noout -fingerprint -sha256 | cut -d= -f2)
  - dirección del servidor al instalar la estación: $DIRECCION_ESTACIONES  (https://$DIRECCION_ESTACIONES:8000)
  - primer ingreso (instalación nueva): usuario «admin» con la contraseña vacía; la aplicación pide
    definir una antes de seguir. Conviene hacerlo enseguida.
El certificado del backend se renueva solo (terminalless-certificado.timer):  systemctl list-timers terminalless-certificado.timer
Herramientas del administrador (consola de respaldo), desde $DESTINO/Backend:
  sudo -u $USUARIO $DESTINO/venv/bin/python operadores.py listar
Registros:  journalctl -u terminalless-backend -f   /   journalctl -u terminalless-worker -f
EOF
