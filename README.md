# TerminalLess

**Diagnóstico de equipos de red multimarca para operadores de Nivel 1 de un SOC/NOC, sin escribir comandos.**

Trabajo Final de la Tecnicatura en Informática Aplicada (UTN-INSPT), materia Seminario, cátedra del Prof. Daniel
Mermoz. Autor: Juan Martín Biedma. Versión 1.1.0 (archivo [`VERSION`](VERSION)).

## Qué resuelve

En un Centro de Operaciones de Seguridad (SOC) o de Red (NOC), el operador de Nivel 1 es la primera línea de
respuesta: recibe la alerta, hace las verificaciones iniciales y diagnostica antes de escalar. Para eso tiene que
conectarse a routers, switches y firewalls de distintos fabricantes y escribir comandos en la consola de cada uno,
y cada fabricante tiene su propia sintaxis.

TerminalLess reemplaza los comandos por botones. El operador elige uno de los equipos que tiene habilitados y un
módulo de diagnóstico (Interfaces, Rutas, BGP, Sistema…), y el servidor ejecuta los comandos correctos para ese
sistema operativo, le muestra la salida tal como la devuelve el equipo y la guarda en un historial común para todo
el equipo de trabajo.

## Funcionalidades

- **Inicio de sesión** con usuario y contraseña. Cada acción queda asociada a quién la hizo.
- **Equipos habilitados por operador**, en carpetas fabricante ▸ tipo. El operador no escribe direcciones ni
  credenciales.
- **Ocho módulos de diagnóstico** (según el tipo de equipo), con un botón cada uno o todos de una vez.
- **Varios operadores a la vez**: los diagnósticos van a una cola de tareas y el resultado llega por WebSocket,
  sin congelar la aplicación.
- **Historial compartido** de diagnósticos y reportes, con filtros por fecha, fabricante, tipo y operador.
- **Reportes PDF** de uno o varios módulos de un mismo equipo, con número de ticket opcional.
- **Administración desde la aplicación**: usuarios y roles, dispositivos con sus credenciales SSH (cifradas,
  nunca visibles para los operadores), permisos por operador y equipo, y registro de auditoría.
- **Personalización**: el administrador puede desactivar, reordenar o sumar comandos de solo lectura en cada
  módulo, y poner el título y el logo de la empresa en los PDF.
- **Instalación y mantenimiento**: kit de instalación del servidor y de las estaciones, actualización automática
  de la aplicación, respaldo diario de la base y renovación automática del certificado HTTPS.

## Fabricantes y sistemas operativos

| Tipo | Fabricante | Sistema operativo | Estado |
|---|---|---|---|
| Router | Cisco | IOS | Probado (GNS3) |
| Router | MikroTik | RouterOS 7 | Probado (GNS3) |
| Router | Huawei | VRP | Implementado, sin probar (sin imagen ni equipo disponible) |
| Switch | Cisco | IOS | Probado (GNS3 y un Catalyst 3750-X físico) |
| Switch | HPE Aruba | ArubaOS-CX | Probado (GNS3) |
| Switch | Fortinet | FortiSwitchOS | Implementado, sin probar (sin imagen ni equipo disponible) |
| Firewall | Cisco | ASA | Probado (GNS3) |
| Firewall | Fortinet | FortiOS | Probado (GNS3) |
| Firewall | Palo Alto Networks | PAN-OS | Probado (GNS3) |

Cada fabricante es un archivo en [`Backend/plataformas/`](Backend/plataformas): sumar uno nuevo no requiere tocar el
resto del sistema.

## Arquitectura

```
Estación del operador            Servidor (Ubuntu Server 24.04)
┌──────────────────────┐        ┌───────────────────────────────┐
│ Aplicación Tkinter   │ HTTPS  │ Backend FastAPI ── PostgreSQL │
│ (Frontend/)          │◄──────►│        │                      │
│ sin credenciales     │  wss   │ Redis (cola y avisos)         │
└──────────────────────┘ :8000  │        │                      │
                                │ Worker Celery                 │
                                └────────┬──────────────────────┘
                                         │ SSH (Netmiko)
                                         ▼
                                 routers, switches y firewalls
```

- La **aplicación** nunca se conecta a los equipos de red ni a la base de datos: todo pasa por el backend, por
  HTTPS con una autoridad certificante propia de la instalación.
- El **backend** es el único que conoce las credenciales SSH, guardadas cifradas en la base, y el único que
  se conecta a los equipos.
- Los diagnósticos se ejecutan en el **worker** de Celery. El backend responde enseguida y avisa el resultado
  por WebSocket cuando termina.

## Tecnologías

Todo el stack es de código abierto y sin costo de licencias.

| Parte | Tecnologías |
|---|---|
| Aplicación de escritorio | Python, Tkinter, `urllib` (HTTPS) y `websockets` |
| Backend | FastAPI, Pydantic y Uvicorn |
| Conexión a los equipos | Netmiko sobre Paramiko, y TextFSM |
| Cola de tareas y avisos | Celery y Redis |
| Base de datos | PostgreSQL y SQLAlchemy |
| Seguridad | HTTPS con CA propia (`cryptography`), bcrypt para contraseñas y Fernet para credenciales |
| Reportes | fpdf2 |
| Servidor | Ubuntu Server 24.04 y systemd |
| Laboratorio de pruebas | GNS3 sobre VMware Workstation |

## Estructura del repositorio

| Carpeta o archivo | Contenido |
|---|---|
| [`Backend/`](Backend) | El servidor: API, ejecución de diagnósticos, reportes, administración y herramientas de consola |
| [`Backend/plataformas/`](Backend/plataformas) | El catálogo: un archivo por fabricante con sus sistemas operativos, módulos y comandos |
| [`Frontend/`](Frontend) | La aplicación de escritorio del operador y del administrador |
| [`instalacion/`](instalacion) | El kit de instalación y actualización del servidor y de las estaciones |
| [`requirements.txt`](requirements.txt) | Dependencias del servidor, con versión fija |
| [`Frontend/requirements.txt`](Frontend/requirements.txt) | La única dependencia externa de la estación (`websockets`) |
| [`VERSION`](VERSION) | Número de versión |

## Instalación

La guía completa está en **[`instalacion/LEEME.md`](instalacion/LEEME.md)**. Cubre el servidor, las estaciones
(Linux y Windows), las actualizaciones, los respaldos, la preparación de los equipos de red y los certificados.

En resumen, para un servidor nuevo, desde una PC con Windows y este repositorio:

```powershell
powershell -ExecutionPolicy Bypass -File instalacion\desplegar.ps1 -Servidor IP_DEL_SERVIDOR -Instalar -SinDatos
```

El instalador crea el usuario `admin` sin contraseña. La primera vez que entra a la aplicación, la obliga a
definir una.

## Desarrollo local

Requiere Python 3.12 o posterior y un PostgreSQL al que el backend se pueda conectar.

```powershell
python -m venv venv
venv\Scripts\python.exe -m pip install -r requirements.txt

cd Backend
copy .env.example .env                       # completar DATABASE_URL y CLAVE_CIFRADO
..\venv\Scripts\python.exe generar_certificado.py
..\venv\Scripts\python.exe operadores.py inicial
..\venv\Scripts\python.exe iniciar.py        # backend en https://127.0.0.1:8000

cd ..\Frontend
..\venv\Scripts\python.exe App.py
```

- **Sin `REDIS_URL`** en el `.env`, los diagnósticos se ejecutan dentro del propio backend, lo que alcanza para
  desarrollar.
- **Con `REDIS_URL`**, hay que levantar el worker desde `Backend/`:
  `..\venv\Scripts\python.exe -m celery -A celery_app worker --pool=threads --concurrency=4`. En Linux no
  hace falta `--pool=threads`.
- **La documentación de la API** está en `https://127.0.0.1:8000/docs` con el backend corriendo.
- **Archivos que no se versionan:** el `.env` y la carpeta `certificado/`. `generar_certificado.py` deja una
  copia del `ca.crt` en `Frontend/certificado/`, que es lo único que necesita la aplicación para confiar en el
  backend.
