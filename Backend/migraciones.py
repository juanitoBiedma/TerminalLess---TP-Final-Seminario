"""Cambios de tablas y columnas en una base que ya existe. create_all() crea las tablas que faltan pero no
toca las existentes: lo que se suma a una tabla vieja va acá, siempre con IF NOT EXISTS, así se
puede correr en cada arranque (PostgreSQL) sin hacer nada si ya está aplicado."""
from sqlalchemy import text

CAMBIOS = [
    # 2026-11-05: ticket del operador y apariencia del PDF de cada reporte
    "ALTER TABLE reportes ADD COLUMN IF NOT EXISTS ticket VARCHAR(40)",
    "ALTER TABLE reportes ADD COLUMN IF NOT EXISTS personalizacion_pdf_id INTEGER "
    "REFERENCES personalizacion_pdf(id)",
    # 2026-11-11: los equipos los habilita el administrador y le aparecen solos al operador; los
    # que guardaba cada operador (solo accesos rápidos, sin credenciales) dejan de existir
    "DROP TABLE IF EXISTS equipos_guardados",
    # 2026-11-23: administrador inicial sin contraseña, obligado a definirla al primer ingreso
    "ALTER TABLE operadores ADD COLUMN IF NOT EXISTS debe_cambiar_clave BOOLEAN NOT NULL DEFAULT false",
    "ALTER TABLE operadores ALTER COLUMN password_hash DROP NOT NULL",
]


def aplicar(engine):
    with engine.begin() as conexion:
        for sentencia in CAMBIOS:
            conexion.execute(text(sentencia))
