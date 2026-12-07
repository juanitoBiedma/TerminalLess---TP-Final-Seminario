# Instala la aplicación de TerminalLess en una estación Windows 10/11 (2026-11-23). Se corre desde
# la carpeta del paquete (el .tar.gz descomprimido o el de preparar_paquete_cliente.ps1), como el
# usuario que va a usar la aplicación; no necesita permisos de administrador:
#
#     powershell -ExecutionPolicy Bypass -File instalacion\cliente\instalar_cliente.ps1
#
# Qué hace: busca Python 3 con Tkinter (si no está, ofrece instalarlo con winget), copia la
# aplicación a %LOCALAPPDATA%\TerminalLess con su entorno de Python, baja el certificado del
# servidor mostrando su huella para compararla, guarda la dirección del servidor, crea los accesos
# en el menú Inicio y en el escritorio y comprueba la conexión. Se puede volver a correr.
#
# Opciones: -Servidor (IP o nombre; si no se indica, lo pregunta), -Puerto (8000), -Destino,
# -Huella (la huella esperada del certificado: si coincide no pregunta) y -SinAccesos.
param(
    [string]$Servidor,
    [int]$Puerto = 8000,
    [string]$Destino = (Join-Path $env:LOCALAPPDATA "TerminalLess"),
    [string]$Huella,
    [switch]$SinAccesos
)

$ErrorActionPreference = "Stop"
$paquete = Split-Path (Split-Path $PSScriptRoot -Parent) -Parent
$herramientas = Join-Path $PSScriptRoot "herramientas_estacion.py"
if (-not (Test-Path "$paquete\Frontend\App.py")) { throw "No encuentro Frontend\App.py en $paquete" }

function Paso($texto) { Write-Host "==> $texto" -ForegroundColor Cyan }

# 1. Python 3 con Tkinter
Paso "Python 3 con Tkinter"
function Buscar-Python {
    $ErrorActionPreference = "Continue"  # que un error de py.exe no corte el script
    foreach ($candidato in @(@("py", "-3"), @("python"))) {
        $exe = $candidato[0]
        if (-not (Get-Command $exe -ErrorAction SilentlyContinue)) { continue }
        $argumentos = @($candidato | Select-Object -Skip 1) + @("-c", "import sys, tkinter; print(sys.executable)")
        $ruta = & $exe @argumentos 2>$null
        if ($LASTEXITCODE -eq 0 -and $ruta) { return $ruta.Trim() }
    }
    return $null
}
$python = Buscar-Python
if (-not $python) {
    if (Get-Command winget -ErrorAction SilentlyContinue) {
        $respuesta = Read-Host "No encontré Python 3 con Tkinter. ¿Lo instalo con winget (Python 3.13, solo para este usuario)? (s/N)"
        if ($respuesta -eq "s") {
            winget install -e --id Python.Python.3.13 --scope user --accept-package-agreements --accept-source-agreements
            $env:Path = [Environment]::GetEnvironmentVariable("Path", "User") + ";" + [Environment]::GetEnvironmentVariable("Path", "Machine")
            $python = Buscar-Python
        }
    }
    if (-not $python) {
        throw "Hace falta Python 3 con Tkinter: instalarlo desde https://www.python.org (opciones por defecto) y volver a correr esto."
    }
}
Write-Host "Python: $python"

# 2. Servidor
if (-not $Servidor) { $Servidor = Read-Host "IP o nombre del servidor de TerminalLess (por ejemplo 192.168.5.20)" }
if (-not $Servidor) { throw "Falta la dirección del servidor." }
$url = "https://${Servidor}:$Puerto"

# 3. Aplicación
Paso "Aplicación en $Destino"
New-Item -ItemType Directory -Force $Destino | Out-Null
robocopy "$paquete\Frontend" $Destino /E /XD __pycache__ certificado /XF *.pyc /NFL /NDL /NJH /NJS /NP | Out-Null
if ($LASTEXITCODE -ge 8) { throw "No se pudo copiar la aplicación (robocopy $LASTEXITCODE)." }
[IO.File]::WriteAllText((Join-Path $Destino "servidor.txt"), "$url`n", (New-Object Text.UTF8Encoding $false))

# 4. Certificado del servidor
Paso "Certificado del servidor"
$carpetaCa = Join-Path $Destino "certificado"
New-Item -ItemType Directory -Force $carpetaCa | Out-Null
$ca = Join-Path $carpetaCa "ca.crt"
if (Test-Path "$paquete\Frontend\certificado\ca.crt") {
    Copy-Item "$paquete\Frontend\certificado\ca.crt" $ca -Force
    Write-Host "Se usa el certificado que trae el paquete."
} else {
    $temporal = "$ca.nuevo"
    $recibida = & $python $herramientas bajar-ca $url $temporal
    if ($LASTEXITCODE -ne 0) { throw "No se pudo bajar el certificado de $url (¿dirección, firewall o servidor apagado?)." }
    Write-Host "Huella SHA-256 del certificado recibido:"
    Write-Host "    $recibida"
    if ($Huella) {
        $coincide = ($Huella.Trim().ToUpper() -eq $recibida.Trim().ToUpper())
    } else {
        $coincide = ((Read-Host "¿Es la misma que mostró el servidor al instalarse? (s/N)") -eq "s")
    }
    if (-not $coincide) {
        Remove-Item $temporal -Force
        throw "No se instaló: el certificado no es el del servidor. Avisá al administrador."
    }
    Move-Item $temporal $ca -Force
}

# 5. Entorno de Python
Paso "Entorno de Python (venv) y websockets"
if (-not (Test-Path "$Destino\venv\Scripts\python.exe")) { & $python -m venv "$Destino\venv" }
& "$Destino\venv\Scripts\python.exe" -m pip install -q --disable-pip-version-check -r "$Destino\requirements.txt"
if ($LASTEXITCODE -ne 0) { throw "No se pudieron instalar las dependencias (¿hay salida a internet?)." }

# 6. Accesos
if (-not $SinAccesos) {
    Paso "Accesos en el menú Inicio y en el escritorio"
    $shell = New-Object -ComObject WScript.Shell
    $menu = Join-Path ([Environment]::GetFolderPath("Programs")) "TerminalLess.lnk"
    $escritorio = Join-Path ([Environment]::GetFolderPath("Desktop")) "TerminalLess.lnk"
    foreach ($ruta in $menu, $escritorio) {
        $acceso = $shell.CreateShortcut($ruta)
        $acceso.TargetPath = "$Destino\venv\Scripts\pythonw.exe"
        $acceso.Arguments = "App.py"
        $acceso.WorkingDirectory = $Destino
        $acceso.Description = "TerminalLess - diagnóstico de dispositivos de red sin línea de comandos"
        $acceso.Save()
    }
}

# 7. Comprobación
Paso "Comprobación de la conexión con el backend"
$version = & "$Destino\venv\Scripts\python.exe" $herramientas comprobar $url $ca
if ($LASTEXITCODE -eq 0) {
    Write-Host "El backend responde (versión $version) y su certificado es el de la instalación." -ForegroundColor Green
} else {
    Write-Host "AVISO: no se pudo verificar $url/health (¿servidor apagado, firewall o antivirus que inspecciona HTTPS?)." -ForegroundColor Yellow
}
Write-Host ""
Write-Host "Listo. Abrir TerminalLess desde el menú Inicio o el escritorio."
Write-Host "Para desinstalar: borrar $Destino y los dos accesos."
