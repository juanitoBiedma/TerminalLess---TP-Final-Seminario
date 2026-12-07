@echo off
rem Lanzador MANUAL de la aplicación en Windows. Lo recomendable es instalar_cliente.ps1 (ver LEEME.md),
rem que hace todo solo. Este archivo queda para instalar a mano: Copiar junto a la carpeta Frontend\
rem (Frontend\certificado\ca.crt tiene que ser la del servidor) y cambiar la dirección del backend.
rem Requisitos: Python 3 con Tkinter (el instalador de python.org lo trae) y, una sola vez:
rem     py -m pip install -r Frontend\requirements.txt
set TERMINALLESS_BACKEND=https://192.168.5.20:8000
cd /d "%~dp0Frontend"
start "" pyw App.py
