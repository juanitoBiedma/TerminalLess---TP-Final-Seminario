# Arma el paquete de la aplicación del operador (Frontend + instaladores) para copiarlo a una
# estación. Se corre en la PC donde está el repositorio:
#
#     powershell -ExecutionPolicy Bypass -File instalacion\preparar_paquete_cliente.ps1
#
# El paquete no lleva ninguna credencial: solo el código de la aplicación y el certificado
# público de la autoridad certificante (ca.crt) para reconocer al backend.
param([string]$Salida = "$env:TEMP\terminalless-cliente")

$ErrorActionPreference = "Stop"
$raiz = Split-Path $PSScriptRoot -Parent
if (Test-Path $Salida) { Remove-Item -Recurse -Force $Salida }
New-Item -ItemType Directory $Salida | Out-Null

robocopy "$raiz\Frontend" "$Salida\Frontend" /E /XD __pycache__ /XF *.pyc /NFL /NDL /NJH /NJS /NP | Out-Null
robocopy "$raiz\instalacion\cliente" "$Salida\instalacion\cliente" /E /NFL /NDL /NJH /NJS /NP | Out-Null
Copy-Item "$raiz\instalacion\cliente\TerminalLess.bat" $Salida
Copy-Item "$raiz\VERSION" "$Salida\Frontend\VERSION"  # versión de la aplicación
New-Item -ItemType Directory -Force "$Salida\Frontend\certificado" | Out-Null
$sinCertificado = -not (Test-Path "$raiz\Backend\certificado\ca.crt")
if (-not $sinCertificado) { Copy-Item "$raiz\Backend\certificado\ca.crt" "$Salida\Frontend\certificado\ca.crt" -Force }

Get-ChildItem "$Salida\instalacion" -Recurse -Include *.sh, *.service, *.timer, terminalless-chequeo | ForEach-Object {
    $texto = [IO.File]::ReadAllText($_.FullName) -replace "`r`n", "`n"
    [IO.File]::WriteAllText($_.FullName, $texto, (New-Object Text.UTF8Encoding $false))
}
Write-Host "Paquete listo en $Salida."
if ($sinCertificado) {
    # Instalación nueva: la autoridad certificante la creó el servidor al instalarse
    Write-Host "Falta el certificado del servidor (ca.crt). En la estación, antes de instalar:"
    Write-Host "  scp USUARIO@IP_DEL_SERVIDOR:/opt/terminalless/Backend/certificado/ca.crt ~/terminalless-cliente/Frontend/certificado/"
}
Write-Host "Estación Linux:   scp -r `"$Salida`" USUARIO@IP_DE_LA_ESTACION:~/terminalless-cliente"
Write-Host "                  y ahí:  bash ~/terminalless-cliente/instalacion/cliente/instalar_cliente.sh"
Write-Host "Estación Windows: copiar la carpeta y usar TerminalLess.bat (ver las instrucciones adentro)."
