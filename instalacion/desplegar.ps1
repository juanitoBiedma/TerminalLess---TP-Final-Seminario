# Instala o actualiza el servidor de TerminalLess con un solo comando, desde la PC donde está el
# repositorio (PowerShell). Arma el paquete, lo copia al servidor, corre el script que corresponde y
# borra el paquete del servidor al terminar (también si falla: puede llevar la clave maestra).
#
#     powershell -ExecutionPolicy Bypass -File instalacion\desplegar.ps1 -Servidor 192.168.5.20
#         actualiza el código de un servidor ya instalado (no toca la base, el .env ni los certificados)
#     powershell -ExecutionPolicy Bypass -File instalacion\desplegar.ps1 -Servidor 192.168.5.20 -Instalar
#         instala el servidor llevando la base y la clave de cifrado de esta PC (migración)
#     powershell -ExecutionPolicy Bypass -File instalacion\desplegar.ps1 -Servidor 192.168.5.20 -Instalar -SinDatos
#         instalación nueva, sin datos (crea el administrador inicial)
#
# Opciones: -Usuario (usuario de Ubuntu en el servidor; si no se indica, lo pregunta) y -Simular
# (muestra los pasos sin conectarse a nada). Pide la contraseña de SSH dos veces (copia y ejecución)
# y la de sudo una; con una clave SSH cargada en el servidor (ssh-copy-id) solo queda la de sudo.
param(
    [Parameter(Mandatory = $true)][string]$Servidor,
    [string]$Usuario,
    [switch]$Instalar,
    [switch]$SinDatos,
    [switch]$Simular
)

$ErrorActionPreference = "Stop"
$raiz = Split-Path $PSScriptRoot -Parent
if ($SinDatos -and -not $Instalar) { throw "-SinDatos solo tiene sentido con -Instalar." }
foreach ($programa in "ssh", "scp") {
    if (-not (Get-Command $programa -ErrorAction SilentlyContinue)) {
        throw "Falta $programa. Activá el «Cliente OpenSSH» en Configuración > Sistema > Características opcionales."
    }
}
if (-not $Usuario) { $Usuario = Read-Host "Usuario de Ubuntu en el servidor $Servidor" }
if (-not $Usuario) { throw "Falta el usuario del servidor." }
$destino = "$Usuario@$Servidor"

# 1. Paquete (los mismos scripts de siempre, en una carpeta propia de este despliegue)
$marca = Get-Date -Format "yyyyMMdd-HHmmss"
$local = Join-Path $env:TEMP "terminalless-despliegue-$marca"
$remoto = "terminalless-despliegue-$marca"   # nombre único: nunca queda un paquete dentro de otro
Write-Host "==> 1/3 Armando el paquete" -ForegroundColor Cyan
if ($Instalar) {
    $argumentos = @{ Salida = $local }
    if ($SinDatos) { $argumentos.SinDatos = $true }
    if (-not $SinDatos) { Write-Host "Lleva el respaldo de la base de esta PC: pide la contraseña del usuario terminalless_app." }
    # 6>$null: las instrucciones manuales de esos scripts no aplican acá (este script hace los pasos)
    & "$PSScriptRoot\preparar_paquete_servidor.ps1" @argumentos 6>$null | Out-Null
} else {
    & "$PSScriptRoot\preparar_paquete_actualizacion.ps1" -Salida $local 6>$null | Out-Null
    Write-Host "Paquete del $((Get-Content "$local\PAQUETE.txt" -Raw).Trim())"
}

if ($Instalar) {
    $comando = "cd ~/$remoto && sudo bash instalacion/servidor/instalar_servidor.sh"
} else {
    $comando = "sudo bash ~/$remoto/instalacion/servidor/actualizar_servidor.sh ~/$remoto"
}
# El paquete se borra siempre, salga bien o mal, y se devuelve el resultado del script
$remotoCompleto = "$comando; resultado=`$?; rm -rf ~/$remoto; exit `$resultado"

if ($Simular) {
    Write-Host "==> (simulación) Se copiaría con:  scp -r `"$local`" ${destino}:~/$remoto"
    Write-Host "==> (simulación) Y se ejecutaría:  ssh -t $destino `"$remotoCompleto`""
    Remove-Item -Recurse -Force $local
    exit 0
}

try {
    Write-Host "==> 2/3 Copiando al servidor $Servidor (contraseña de SSH)" -ForegroundColor Cyan
    scp -q -r "$local" "${destino}:~/$remoto"
    if ($LASTEXITCODE -ne 0) { throw "No se pudo copiar el paquete (usuario, contraseña o servidor)." }

    Write-Host "==> 3/3 Ejecutando en el servidor (contraseña de SSH y después la de sudo)" -ForegroundColor Cyan
    ssh -t $destino $remotoCompleto
    $resultado = $LASTEXITCODE
} finally {
    Remove-Item -Recurse -Force $local -ErrorAction SilentlyContinue   # la copia local también
}
if ($resultado -ne 0) {
    Write-Host "El servidor terminó con errores (código $resultado): revisá la salida de arriba." -ForegroundColor Red
    exit $resultado
}
Write-Host "Listo: el servidor quedó $(if ($Instalar) { 'instalado' } else { 'actualizado' }) y el paquete se borró." -ForegroundColor Green
