"""Avisos del backend a la aplicación del operador, por el WebSocket.

Dos clases de aviso:
- novedades de un diagnóstico, para la sesión que lo pidió (canal de la sesión);
- cambios en los equipos que el operador tiene habilitados (permiso otorgado o quitado, equipo
  modificado, credenciales revocadas...), para todas sus sesiones abiertas (canal del
  operador, 2026-11-11): así la lista de equipos de la aplicación se actualiza sola.

Con Redis, quien publica (el worker de Celery, que puede estar en otra máquina, o la consola
del administrador) publica en un canal de Redis y el backend lo reenvía por el WebSocket. Sin
Redis (modo desarrollo, tareas en el mismo proceso) se usa una cola en memoria.
"""
import asyncio
import json

from config import REDIS_URL


def _canal(sesion_id):
    return f"terminalless:sesion:{sesion_id}"


def _canal_operador(operador_id):
    return f"terminalless:operador:{operador_id}"


def _a_json(mensaje):
    return json.dumps(mensaje, default=str)


if REDIS_URL:
    import redis
    import redis.asyncio as redis_async

    _redis = redis.Redis.from_url(REDIS_URL)

    def _publicar(canal, mensaje):
        _redis.publish(canal, _a_json(mensaje))

    async def _escuchar(canales):
        cliente = redis_async.Redis.from_url(REDIS_URL)
        pubsub = cliente.pubsub()
        await pubsub.subscribe(*canales)
        try:
            async for mensaje in pubsub.listen():
                if mensaje["type"] == "message":
                    yield json.loads(mensaje["data"])
        finally:
            await pubsub.aclose()
            await cliente.aclose()

else:
    _suscriptores = {}  # canal -> lista de (event loop, cola)

    def _publicar(canal, mensaje):
        # Quien publica corre en un hilo del backend: se entrega a cada WebSocket en su propio loop
        datos = json.loads(_a_json(mensaje))
        for loop, cola in list(_suscriptores.get(canal, [])):
            loop.call_soon_threadsafe(cola.put_nowait, datos)

    async def _escuchar(canales):
        entrada = (asyncio.get_running_loop(), asyncio.Queue())
        for canal in canales:
            _suscriptores.setdefault(canal, []).append(entrada)
        try:
            while True:
                yield await entrada[1].get()
        finally:
            for canal in canales:
                _suscriptores[canal].remove(entrada)


def publicar(sesion_id, mensaje):
    """Aviso para una sesión (novedades de un diagnóstico)."""
    _publicar(_canal(sesion_id), mensaje)


def avisar_cambio_de_equipos(operador_ids):
    """Avisa a los operadores que su lista de equipos habilitados cambió; la aplicación la vuelve
    a pedir. Si no se puede avisar (Redis caído), no se interrumpe la acción del administrador:
    el operador ve la lista nueva al volver a entrar o cuando se recupera el canal."""
    for operador_id in set(operador_ids):
        try:
            _publicar(_canal_operador(operador_id), {"tipo": "equipos"})
        except Exception:  # noqa: BLE001 - el aviso es una comodidad, no parte de la acción
            pass


def escuchar(sesion_id, operador_id):
    """Todo lo que hay que reenviar al WebSocket de esa sesión."""
    return _escuchar([_canal(sesion_id), _canal_operador(operador_id)])
