# Instalación de TerminalLess

TerminalLess se instala en dos máquinas:

| Máquina | Qué corre | Requisitos mínimos |
|---|---|---|
| **Servidor** | Backend (FastAPI, HTTPS), worker de Celery, Redis y PostgreSQL | Ubuntu Server 24.04 LTS, 2 GB de RAM, 2 núcleos, 10 GB de disco, alcance por SSH a los equipos de red |
| **Estación del operador** (una o más) | Aplicación de escritorio (Tkinter) | Linux con escritorio (probado en Ubuntu 26.04; también Ubuntu/Xubuntu 24.04) o Windows 10/11 con Python 3, 2 GB de RAM, alcance al servidor por el puerto 8000 (puede estar en otra red) |

La estación nunca se conecta a la base de datos ni a los equipos de red y no guarda
credenciales: todo pasa por el backend, por HTTPS. Redis y PostgreSQL quedan escuchando solo
dentro del servidor (127.0.0.1); desde la red solo se ve el puerto 8000 (y SSH para administrar).

Versión: archivo `VERSION` de la raíz (1.1.0). Se ve en la aplicación (inicio de sesión y pie de
la pantalla) y en `https://SERVIDOR:8000/health`.

## Tres formas de obtener el paquete

| Forma | Desde dónde | Para qué |
|---|---|---|
| **`desplegar.ps1`** (recomendada en la PC del proyecto) | Windows con el repositorio | Instalar o actualizar el servidor **con un solo comando**: arma el paquete, lo copia, lo ejecuta y lo borra |
| **`armar_paquete.sh`** → `dist/terminalless-VERSIÓN.tar.gz` | Linux, macOS o Git Bash | Distribuir el producto sin depender de Windows: el mismo archivo instala el servidor y las estaciones |
| Scripts `preparar_paquete_*.ps1` | Windows con el repositorio | Pasos manuales (los usa `desplegar.ps1`). `preparar_paquete_servidor.ps1` sin `-SinDatos` lleva la base y la clave de cifrado de la PC (migración) |

## 1. Servidor

### Con un solo comando (desde la PC, PowerShell)

    powershell -ExecutionPolicy Bypass -File instalacion\desplegar.ps1 -Servidor 192.168.5.20 -Instalar -SinDatos

`-Instalar -SinDatos` es una instalación nueva; `-Instalar` solo, una migración con los datos de la
PC; sin `-Instalar`, una actualización. Pregunta el usuario de Ubuntu del servidor (o `-Usuario`),
pide la contraseña de SSH dos veces y la de sudo una (con una clave SSH cargada en el servidor,
`ssh-copy-id`, solo la de sudo). `-Simular` muestra los pasos sin conectarse.

### Con el paquete .tar.gz (sin Windows)

    bash instalacion/armar_paquete.sh            (en la máquina con el repositorio)
    scp dist/terminalless-1.1.0.tar.gz usuario@IP_DEL_SERVIDOR:~
    ssh usuario@IP_DEL_SERVIDOR
    tar xzf terminalless-1.1.0.tar.gz && cd terminalless-1.1.0
    sudo bash instalacion/servidor/instalar_servidor.sh

El paquete trae su suma SHA-256 (`.sha256`) para comprobar que llegó entero (`sha256sum -c`).

### Qué hace el instalador

Pide la IP del servidor, un **nombre DNS opcional** (ver «Si cambia el servidor») y una
contraseña nueva para el usuario de la base. Después, sin intervención:

- instala PostgreSQL 18, Redis (solo dentro del servidor) y el entorno de Python;
- restaura los datos si el paquete los trae;
- genera la configuración (`/opt/terminalless/Backend/.env`) y los certificados HTTPS;
- deja el backend y el worker como servicios que arrancan solos;
- guarda una copia de la aplicación del operador para **repartirla a las estaciones**, que se
  actualizan solas;
- activa la **renovación automática del certificado**, el **respaldo diario** y el comando
  **`terminalless-chequeo`**;
- en una instalación nueva crea el usuario **`admin`, sin contraseña** (ver abajo);
- hace un primer respaldo, corre el chequeo y muestra la **huella del certificado** que las
  estaciones van a pedir comparar.

Se puede volver a correr. Si se usó un paquete con datos, borrarlo después (tiene la clave
maestra); `desplegar.ps1` lo borra solo.

### Primer ingreso: el administrador inicial

En una instalación nueva el instalador crea **`admin`**, con el rol de administrador y **sin
contraseña**. Se entra desde una estación con ese usuario y la contraseña vacía, y la aplicación
obliga a definir una (8 caracteres o más) antes de hacer cualquier otra cosa: si se cancela, no
entra, y se vuelve a pedir en cada ingreso hasta que se defina. Mientras tanto, el backend
rechaza cualquier otro pedido de esa sesión. **Conviene hacerlo apenas termina la instalación**
(`terminalless-chequeo` avisa si quedó pendiente). Después, los demás usuarios se crean desde la
pestaña Administración. La consola (`operadores.py`) queda para recuperar el acceso.

### Operación del servidor

    sudo terminalless-chequeo                      (revisa todo: OK, AVISO o FALLA, con qué hacer)
    systemctl status terminalless-backend terminalless-worker
    sudo systemctl restart terminalless-backend terminalless-worker
    journalctl -u terminalless-backend -f          (registro del backend)
    journalctl -u terminalless-worker -f           (registro de los diagnósticos)
    systemctl list-timers 'terminalless-*'         (próximo respaldo y próxima revisión del certificado)
    journalctl -u terminalless-respaldo            (respaldos)
    journalctl -u terminalless-certificado         (renovaciones del certificado)

`terminalless-chequeo` revisa los servicios, que el backend responda por HTTPS, que haya worker
para los diagnósticos, Redis, la base (y si hay usuarios que todavía no definieron su contraseña),
los vencimientos de los certificados, los temporizadores, la antigüedad del último respaldo, el
disco, la hora, el firewall y la versión de la aplicación que se reparte. Termina con código 1 si
algo falla, así que también sirve para un monitoreo externo.

## 2. Estación del operador

El instalador de la estación **baja solo el certificado del servidor** (`ca.crt`) y muestra su
huella SHA-256: tiene que ser la misma que mostró el instalador del servidor (también la muestra
`openssl x509 -in /opt/terminalless/Backend/certificado/ca.crt -noout -fingerprint -sha256` en el
servidor). Si no coincide, no instala. Si el paquete ya trae el `ca.crt` (el de
`preparar_paquete_cliente.ps1`), usa ese.

**Linux** (desde el paquete `.tar.gz` o el de `preparar_paquete_cliente.ps1`; si la estación no
acepta conexiones entrantes, se baja del servidor con `scp` desde la estación):

    tar xzf terminalless-1.1.0.tar.gz && cd terminalless-1.1.0
    bash instalacion/cliente/instalar_cliente.sh

Pide la dirección del servidor (el nombre DNS, si se cargó uno; si no, la IP), instala Tkinter,
crea un acceso en el menú de aplicaciones y comprueba la conexión.

**Windows 10/11** (desde el paquete descomprimido; no necesita permisos de administrador):

    powershell -ExecutionPolicy Bypass -File instalacion\cliente\instalar_cliente.ps1

Busca Python 3 con Tkinter (si no está, ofrece instalarlo con winget), copia la aplicación a
`%LOCALAPPDATA%\TerminalLess` con su entorno de Python, baja el certificado mostrando la huella,
guarda la dirección del servidor (`servidor.txt`), crea los accesos en el menú Inicio y en el
escritorio y comprueba la conexión. `TerminalLess.bat` queda para una instalación manual.

## 3. Actualizaciones

**Servidor:** desde la PC, `desplegar.ps1 -Servidor IP` (sin `-Instalar`); o, con el `.tar.gz`, en
el servidor:

    tar xzf terminalless-1.1.0.tar.gz && cd terminalless-1.1.0
    sudo bash instalacion/servidor/actualizar_servidor.sh "$PWD"

El script **respalda la base antes de tocar nada**, se frena si el paquete es igual a lo
instalado (o si quedó un paquete dentro de otro), copia el código y la aplicación que se reparte,
reinicia los servicios, comprueba que el backend responda y corre el chequeo. El código anterior
queda en `/opt/terminalless/Backend.anterior` y el script dice cómo volver a él. Si hacen falta
columnas o tablas nuevas, el backend las agrega solo al arrancar.

**Estaciones: se actualizan solas** (desde la 1.1.0). Al abrir la aplicación y antes de cada
inicio de sesión, la estación compara su versión con la que reparte el servidor; si es distinta,
avisa, baja la aplicación nueva por el mismo HTTPS en el que ya confía, reemplaza sus archivos
(sin tocar el certificado, la dirección del servidor ni el lanzador) y se vuelve a abrir. Si
cambiaron las dependencias, las instala antes. Si algo falla, sigue con la versión que tiene y lo
avisa.

**Una sola vez, a mano:** las estaciones con la 1.0 todavía no tienen la actualización
automática. Se pasan a la 1.1.0 con el paquete de actualización (`actualizar_cliente.sh`, como
antes) o reinstalándolas; desde ahí, se actualizan solas.

`actualizar_cliente.sh` sigue disponible para actualizar una estación a mano:

    bash ~/terminalless-actualizacion/instalacion/cliente/actualizar_cliente.sh ~/terminalless-actualizacion

(Si se copia con `scp -r` sobre una carpeta que ya existe, el paquete nuevo queda adentro del
viejo; el script lo detecta y se frena. Borrar antes la carpeta anterior.)

## 4. Respaldo de la base

El temporizador `terminalless-respaldo.timer` respalda todos los días a las 3 de la mañana (o al
arrancar, si el servidor estaba apagado) en **`/var/backups/terminalless`**, que solo puede leer
root, y conserva los **últimos 14**:

- `terminalless-AAAAMMDD-HHMM.dump`: la base completa (`pg_dump`);
- `configuracion-AAAAMMDD-HHMM.tar.gz`: el `.env` (con la clave de cifrado: sin ella las
  credenciales SSH del respaldo no sirven) y los certificados.

Respaldo a mano: `sudo /opt/terminalless/respaldar.sh`. La actualización del servidor también
respalda antes de empezar.

**Restaurar** (por ejemplo, después de un error):

    sudo systemctl stop terminalless-backend terminalless-worker
    sudo -u postgres pg_restore --clean --if-exists -d terminalless /var/backups/terminalless/terminalless-AAAAMMDD-HHMM.dump
    sudo systemctl start terminalless-backend terminalless-worker

**En otro servidor** (si se perdió el original): instalar con `-SinDatos`/el `.tar.gz`, detener los
servicios, extraer `configuracion-….tar.gz` en `/opt/terminalless/Backend` (reemplaza `.env` y
`certificado/`; ajustar en el `.env` la contraseña de la base si es otra), restaurar el `.dump`
como arriba y arrancar los servicios. Las estaciones siguen confiando en el servidor porque la
autoridad certificante es la misma.

**Una copia fuera del servidor:** el respaldo está en el mismo disco que la base; si se rompe el
disco, se pierden los dos. Conviene llevar una copia a otra máquina, por ejemplo:

    ssh -t usuario@IP_DEL_SERVIDOR "sudo tar -C /var/backups -czf /tmp/respaldo.tar.gz terminalless && sudo chown \$USER /tmp/respaldo.tar.gz"
    scp usuario@IP_DEL_SERVIDOR:/tmp/respaldo.tar.gz .

(y borrar `/tmp/respaldo.tar.gz` del servidor: tiene la clave de cifrado).

## 5. Preparar los dispositivos de red

Cada equipo necesita SSH habilitado y un usuario para TerminalLess, preferentemente de solo
lectura. Las plantillas por fabricante (Cisco IOS y ASA, MikroTik, Fortinet FortiOS y
FortiSwitchOS, HPE Aruba, Palo Alto y Huawei) están en el Anexo B (B.2). Al cargar el equipo en
la aplicación, el botón **PROBAR CONEXIÓN** confirma dirección, usuario y contraseña antes de
guardarlo.

## Certificados HTTPS: vencimiento y renovación

La instalación tiene dos certificados:

| Certificado | Dónde está | Vigencia | Renovación |
|---|---|---|---|
| **Autoridad certificante** (`ca.crt` / `ca.key`) | Servidor; el `ca.crt` también en cada estación | 10 años | Manual (ver abajo) |
| **Certificado del backend** (`servidor.crt` / `servidor.key`) | Solo en el servidor | 2 años | **Automática** |

**El del backend se renueva solo.** El temporizador `terminalless-certificado.timer` revisa
todos los días, a las 4 de la mañana, si vence dentro de 60 días. Si es así, lo vuelve a emitir
con las mismas direcciones y la misma autoridad certificante, reinicia el backend (unos segundos;
la aplicación se reconecta sola) y comprueba que responda. Las estaciones no se tocan, porque
confían en la autoridad certificante, no en el certificado del backend. Si el servidor estaba
apagado a esa hora, la revisión se hace al arrancar. El resultado queda en
`journalctl -u terminalless-certificado`.

**La autoridad certificante dura 10 años** y es la única que requiere intervención: antes de que
venza hay que crear una nueva y llevar su `ca.crt` a cada estación. Desde el último año, la
revisión diaria y `terminalless-chequeo` lo avisan.

## Si cambia el servidor

Las estaciones no se enteran solas: la dirección del servidor queda en cada estación al
instalarla (`~/TerminalLess/terminalless.sh` en Linux; `%LOCALAPPDATA%\TerminalLess\servidor.txt`
en Windows).

| Qué cambia | En el servidor | En cada estación |
|---|---|---|
| El mismo servidor cambia de IP | Volver a correr `instalar_servidor.sh` con la IP nueva (rehace el certificado del backend con la misma autoridad certificante; no toca los datos) | Con nombre DNS: nada (se actualiza el registro DNS). Sin nombre DNS: cambiar la IP en el lanzador / `servidor.txt`, o volver a correr el instalador de la estación |
| Se muda a otra máquina con la misma IP | Instalar con los datos (`desplegar.ps1 -Instalar`, o restaurar un respaldo: base + configuración, ver «Respaldo») | Nada |
| Se muda a otra máquina con otra IP | Igual que el anterior, indicando el mismo nombre DNS | Con nombre DNS: nada. Sin nombre DNS: cambiar la IP |
| Servidor nuevo desde cero (otra autoridad certificante) | Instalación normal | Bajar el `ca.crt` nuevo y cambiar la dirección (en la práctica, reinstalar la estación) |

**Recomendado: usar un nombre DNS** (por ejemplo `terminalless.empresa.local`, registrado en el
DNS interno). El instalador del servidor lo pregunta y lo incluye en el certificado del backend,
que valida exactamente el nombre al que se conecta la aplicación. Al instalar cada estación se
indica ese nombre en lugar de la IP. Si el servidor cambia de IP o de máquina, alcanza con
actualizar el registro DNS.
