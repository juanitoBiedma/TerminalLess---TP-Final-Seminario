# Arma el paquete para ACTUALIZAR una instalación que ya existe (servidor y estaciones): el código
# del backend y de la aplicación, sin la base de datos, el .env ni los certificados. Se corre en la
# PC donde está el repositorio:
#
#     powershell -ExecutionPolicy Bypass -File instalacion\preparar_paquete_actualizacion.ps1
#
# Para instalar de cero se usan preparar_paquete_servidor.ps1 y preparar_paquete_cliente.ps1.
param([string]$Salida = "$env:TEMP\terminalless-actualizacion")

$ErrorActionPreference = "Stop"
$raiz = Split-Path $PSScriptRoot -Parent
if (Test-Path $Salida) { Remove-Item -Recurse -Force $Salida }
New-Item -ItemType Directory $Salida | Out-Null

robocopy "$raiz\Backend" "$Salida\Backend" /E /XD __pycache__ certificado /XF *.pyc .env /NFL /NDL /NJH /NJS /NP | Out-Null
robocopy "$raiz\Frontend" "$Salida\Frontend" /E /XD __pycache__ certificado /XF *.pyc /NFL /NDL /NJH /NJS /NP | Out-Null
robocopy "$raiz\instalacion" "$Salida\instalacion" /E /NFL /NDL /NJH /NJS /NP | Out-Null
Copy-Item "$raiz\requirements.txt" $Salida
# Versión: adentro de cada componente, porque en el servidor y en la estación se instalan por separado
foreach ($carpeta in $Salida, "$Salida\Backend", "$Salida\Frontend") { Copy-Item "$raiz\VERSION" $carpeta }

Get-ChildItem "$Salida\instalacion" -Recurse -Include *.sh, *.service, *.timer, terminalless-chequeo | ForEach-Object {
    $texto = [IO.File]::ReadAllText($_.FullName) -replace "`r`n", "`n"
    [IO.File]::WriteAllText($_.FullName, $texto, (New-Object Text.UTF8Encoding $false))
}
if (Test-Path "$Salida\Backend\.env") { throw "El paquete no puede llevar el .env" }
# Fecha del paquete: los scripts de actualización la muestran, así se ve que se instaló el nuevo
$fecha = Get-Date -Format "yyyy-MM-dd HH:mm"
[IO.File]::WriteAllText("$Salida\PAQUETE.txt", "$fecha`n", (New-Object Text.UTF8Encoding $false))
Write-Host "Paquete del $fecha listo en $Salida (sin base de datos, .env ni certificados)."
Write-Host ""
Write-Host "IMPORTANTE: borrar antes el paquete anterior. Si la carpeta ya existe, scp -r copia el nuevo"
Write-Host "ADENTRO de la vieja (terminalless-actualizacion/terminalless-actualizacion) y se instalaría el viejo."
Write-Host ""
Write-Host "1. Servidor:  ssh USUARIO@IP_DEL_SERVIDOR `"rm -rf ~/terminalless-actualizacion`""
Write-Host "              scp -r `"$Salida`" USUARIO@IP_DEL_SERVIDOR:~/terminalless-actualizacion"
Write-Host "              y ahí:  sudo bash ~/terminalless-actualizacion/instalacion/servidor/actualizar_servidor.sh ~/terminalless-actualizacion"
Write-Host "2. Estación:  rm -rf ~/terminalless-actualizacion"
Write-Host "              scp -r USUARIO@IP_DEL_SERVIDOR:~/terminalless-actualizacion ~/"
Write-Host "              bash ~/terminalless-actualizacion/instalacion/cliente/actualizar_cliente.sh ~/terminalless-actualizacion"
Write-Host "Los dos scripts tienen que mostrar: Paquete del $fecha"
