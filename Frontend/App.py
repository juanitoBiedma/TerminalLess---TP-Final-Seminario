import tkinter as tk
import requests

def verificar_conexion():
    try:
        respuesta = requests.get("http://127.0.0.1:8000/health", timeout=3)
        resultado.set(f"Backend respondió: {respuesta.json()}")
    except requests.exceptions.ConnectionError:
        resultado.set("No se pudo conectar al backend. ¿Está corriendo?")

ventana = tk.Tk()
ventana.title("TerminalLess - Prueba de conexión")
ventana.geometry("400x150")

resultado = tk.StringVar(value="Presioná el botón para probar la conexión")

tk.Label(ventana, textvariable=resultado, wraplength=350).pack(pady=20)
tk.Button(ventana, text="Verificar conexión", command=verificar_conexion).pack()

ventana.mainloop()