"""Clave secreta para los seudónimos (enmascarado por rol).

Un seudónimo es sha256(clave + valor): el mismo legajo da siempre el mismo código, así
que se puede cruzar, pero sin la clave no se puede volver al legajo ni armar una tabla
de legajos -> códigos. Por eso la clave:

- nunca va en el repositorio;
- se toma de la variable CLAVE_SEUDONIMO si está definida;
- si no, de ~/.config/piloto-medallon/clave_seudonimo (permisos 600). Si no existe,
  se crea una al azar la primera vez. Queda fuera de lakehouse/ para que sobreviva a
  "empezar de cero" y los códigos no cambien.

En producción la clave va en un gestor de secretos (AWS Secrets Manager, Azure Key
Vault) y la lee el motor; ver docs/estandares.md, "Seguridad".
"""
from __future__ import annotations

import os
import secrets
from pathlib import Path

ARCHIVO = Path(os.environ.get("CLAVE_SEUDONIMO_ARCHIVO",
                              Path.home() / ".config" / "piloto-medallon" / "clave_seudonimo"))


def clave() -> str:
    if os.environ.get("CLAVE_SEUDONIMO"):
        return os.environ["CLAVE_SEUDONIMO"]
    if not ARCHIVO.is_file():
        ARCHIVO.parent.mkdir(parents=True, exist_ok=True)
        ARCHIVO.write_text(secrets.token_hex(32), encoding="utf-8")
    os.chmod(ARCHIVO, 0o600)
    return ARCHIVO.read_text(encoding="utf-8").strip()


def asegurar() -> None:
    """Deja la clave en el entorno para que la usen dbt y los pasos siguientes."""
    os.environ["CLAVE_SEUDONIMO"] = clave()
