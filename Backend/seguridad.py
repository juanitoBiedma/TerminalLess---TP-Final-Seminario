import bcrypt

# bcrypt solo toma los primeros 72 bytes; más largo que eso se rechaza en vez de truncar en silencio
LARGO_MAXIMO_BYTES = 72


def hashear(contrasena: str) -> str:
    if len(contrasena.encode("utf-8")) > LARGO_MAXIMO_BYTES:
        raise ValueError(f"La contraseña no puede superar los {LARGO_MAXIMO_BYTES} bytes")
    return bcrypt.hashpw(contrasena.encode("utf-8"), bcrypt.gensalt()).decode("ascii")


def verificar(contrasena: str, password_hash: str) -> bool:
    try:
        return bcrypt.checkpw(contrasena.encode("utf-8"), password_hash.encode("ascii"))
    except ValueError:
        return False


# Se usa cuando el usuario no existe, para que el login tarde lo mismo que con un usuario
# real y no se pueda deducir por el tiempo de respuesta qué usuarios existen.
HASH_FICTICIO = hashear("usuario-inexistente")
