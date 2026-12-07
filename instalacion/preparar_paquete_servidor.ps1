# Arma el paquete para instalar el servidor de TerminalLess en una VM Ubuntu y lo deja listo
# para copiar con scp. Se corre en la PC donde está el repositorio (PowerShell):
#
#     powershell -ExecutionPolicy Bypass -File instalacion\preparar_paquete_servidor.ps1
#     powershell -ExecutionPolicy Bypass -File instalacion\preparar_paquete_servidor.ps1 -SinDatos
#
# El paquete lleva: el código del backend, requirements.txt, los scripts de instalacion/, la
# autoridad certificante de la instalación (así las estaciones no se tocan) y, salvo -SinDatos,
# un respaldo de la base (pg_dump) y la clave maestra de cifrado (sin ella las credenciales SSH
# guardadas en ese respaldo no se pueden usar). No lleva el resto del .env de desarrollo.
param([switch]$SinDatos, [string]$Salida = "$env:TEMP\terminalless-paquete")

$ErrorActionPreference = "Stop"
$raiz = Split-Path $PSScriptRoot -Parent

if (Test-Path $Salida) { Remove-Item -Recurse -Force $Salida }
New-Item -ItemType Directory $Salida | Out-Null

Write-Host "Copiando el código del backend..."
robocopy "$raiz\Backend" "$Salida\Backend" /E /XD __pycache__ certificado /XF .env *.pyc /NFL /NDL /NJH /NJS /NP | Out-Null
Copy-Item "$raiz\requirements.txt" $Salida
foreach ($carpeta in $Salida, "$Salida\Backend") { Copy-Item "$raiz\VERSION" $carpeta }  # versión
robocopy "$raiz\instalacion" "$Salida\instalacion" /E /NFL /NDL /NJH /NJS /NP | Out-Null
# La aplicación del operador, que el servidor reparte a las estaciones (actualización automática)
robocopy "$raiz\Frontend" "$Salida\Frontend" /E /XD __pycache__ certificado /XF *.pyc servidor.txt /NFL /NDL /NJH /NJS /NP | Out-Null
Copy-Item "$raiz\VERSION" "$Salida\Frontend\VERSION"
New-Item -ItemType Directory "$Salida\Backend\certificado" | Out-Null
if (Test-Path "$raiz\Backend\certificado\ca.key") {
    Copy-Item "$raiz\Backend\certificado\ca.crt", "$raiz\Backend\certificado\ca.key" "$Salida\Backend\certificado\"
} else {
    # Instalación nueva (repositorio recién clonado): el servidor crea su propia autoridad certificante
    Write-Host "No hay autoridad certificante en esta PC: el servidor va a crear una nueva al instalarse."
}

# Los scripts de Linux tienen que tener fin de línea LF
Get-ChildItem "$Salida\instalacion" -Recurse -Include *.sh, *.service, *.timer, terminalless-chequeo | ForEach-Object {
    $texto = [IO.File]::ReadAllText($_.FullName) -replace "`r`n", "`n"
    [IO.File]::WriteAllText($_.FullName, $texto, (New-Object Text.UTF8Encoding $false))
}

if (-not $SinDatos) {
    $clave = (Get-Content "$raiz\Backend\.env" | Where-Object { $_ -match '^CLAVE_CIFRADO=' }) -replace '^CLAVE_CIFRADO=', ''
    if (-not $clave) { throw "No encontré CLAVE_CIFRADO en Backend\.env" }
    [IO.File]::WriteAllText("$Salida\Backend\.env", "CLAVE_CIFRADO=$clave`n", (New-Object Text.UTF8Encoding $false))

    Write-Host "Respaldo de la base (pide la contraseña del usuario terminalless_app)..."
    & "C:\Program Files\PostgreSQL\18\bin\pg_dump.exe" -h localhost -U terminalless_app -d terminalless -Fc -f "$Salida\terminalless.dump"
    if ($LASTEXITCODE -ne 0) { throw "pg_dump falló" }
}

$tamano = "{0:N1} MB" -f ((Get-ChildItem $Salida -Recurse | Measure-Object Length -Sum).Sum / 1MB)
Write-Host ""
Write-Host "Paquete listo en $Salida ($tamano). Para copiarlo a la VM:"
Write-Host "  scp -r `"$Salida`" USUARIO@192.168.5.20:~/terminalless-paquete"
Write-Host "Y en la VM:"
Write-Host "  cd ~/terminalless-paquete && sudo bash instalacion/servidor/instalar_servidor.sh"
Write-Host "Después de instalarlo, borrá el paquete (tiene la clave maestra):  rm -rf ~/terminalless-paquete"
