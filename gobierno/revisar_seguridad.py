#!/usr/bin/env python3
"""Revisión de seguridad: el paso que frena si algo se va a compartir de más.

Controles (cada uno queda como expectativa en el Circuito; solo nombres y conteos):

1. lo_publicado_sin_datos_personales: ninguna columna de publicado/ (ni de PUBLICAR_EN)
   es personal o sensible según la clasificación (gobierno/clasificacion.json, o el
   nombre si no está clasificada), salvo que la política deje "ver" al rol publicado.
2. lo_publicado_sin_emails: ningún valor de lo publicado tiene forma de email.
3. sin_credenciales_en_el_repo: los archivos versionados no tienen claves de AWS,
   claves privadas, contraseñas o tokens escritos, ni archivos de secretos (.env,
   *.pem, *.key, credentials*.json).
4. gitignore_cubre_lo_sensible: .gitignore incluye .env, publicado/ y lakehouse/.
5. clave_de_seudonimos_protegida: la clave está fuera del repositorio, con permisos
   600, y no aparece escrita en ningún archivo versionado.
6. sin_palabras_prohibidas (opcional): si existe
   ~/.config/piloto-medallon/palabras_prohibidas.txt (una por línea; vive fuera del
   repositorio a propósito), ningún archivo versionado las menciona.
7. columnas_sin_clasificar (aviso, no frena): columnas que se trataron por el nombre
   porque no están clasificadas en Vigía.

Uso: .venv/bin/python gobierno/revisar_seguridad.py
"""
from __future__ import annotations

import csv
import json
import os
import re
import stat
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import circuito  # noqa: E402
import secreto  # noqa: E402
from leer_clasificacion import por_nombre  # noqa: E402
from leer_reglas import BASE  # noqa: E402

PUBLICADO = BASE / "publicado"
CLASIFICACION = BASE / "gobierno" / "clasificacion.json"
PROHIBIDAS = Path.home() / ".config" / "piloto-medallon" / "palabras_prohibidas.txt"

EMAIL = re.compile(r"[\w.+-]+@[\w-]+\.[\w.-]+")
SECRETOS = [
    ("clave de acceso de AWS", re.compile(r"\b(AKIA|ASIA)[0-9A-Z]{16}\b")),
    ("clave privada", re.compile(r"-----BEGIN [A-Z ]*PRIVATE KEY-----")),
    ("secreto de AWS", re.compile(r"aws_secret_access_key\s*[=:]\s*\S{20,}", re.I)),
    ("contraseña escrita", re.compile(r"\b(password|passwd|contrase(ñ|n)a|pwd)\s*[=:]\s*['\"][^'\"\s]{4,}['\"]", re.I)),
    ("token escrito", re.compile(r"\b(token|api_key|apikey|secret)\s*[=:]\s*['\"][A-Za-z0-9_\-]{16,}['\"]", re.I)),
    ("token de GitHub", re.compile(r"\bgh[pousr]_[A-Za-z0-9]{30,}\b")),
]
ARCHIVOS_SECRETOS = re.compile(r"(^|/)(\.env(?!\.example$)(\..*)?|.*\.pem|.*\.key|.*\.p12|credentials.*\.json|.*secret.*\.json)$", re.I)
NO_REVISAR = re.compile(r"(^|/)(\.env\.example|.*\.(png|jpg|jpeg|gif|xlsx|parquet|duckdb|sqlite|ico|pdf|zip))$", re.I)


def control(nombre: str, que_revisa: str, ok: bool, mensaje: str, aviso: bool = False,
            filas: int | None = None) -> dict:
    estado = "pass" if ok else ("warn" if aviso else "fail")
    print(f"  {'✓' if ok else ('!' if aviso else '✗')} {que_revisa}: {mensaje}")
    return {"nombre": nombre, "que_revisa": que_revisa, "sobre": "seguridad", "estado": estado,
            "severidad": "warn" if aviso else "error", "mensaje": mensaje, "filas": filas}


def archivos_versionados() -> list[str] | None:
    try:
        r = subprocess.run(["git", "ls-files", "-z"], cwd=BASE, capture_output=True, check=True)
    except (OSError, subprocess.CalledProcessError):
        return None
    return [f for f in r.stdout.decode().split("\0") if f]


def leer_texto(ruta: Path) -> str | None:
    try:
        return ruta.read_text(encoding="utf-8")
    except (UnicodeDecodeError, OSError):
        return None


def main() -> int:
    print("Revisión de seguridad")
    clasif = json.loads(CLASIFICACION.read_text(encoding="utf-8")) if CLASIFICACION.is_file() else {}
    columnas = clasif.get("columnas", {})
    politica = clasif.get("politica", {})
    rol = politica.get("publicar", "tablero")
    tratos = politica.get("roles", {}).get(rol, {})
    controles = []

    # 1 y 2. Lo publicado.
    destinos = [PUBLICADO] + ([Path(os.environ["PUBLICAR_EN"]).expanduser()] if os.environ.get("PUBLICAR_EN") else [])
    expuestas, emails, archivos = [], 0, 0
    for carpeta in destinos:
        for f in sorted(carpeta.glob("*.csv")) if carpeta.is_dir() else []:
            archivos += 1
            with f.open(encoding="utf-8", newline="") as h:
                lector = csv.reader(h)
                encabezado = next(lector, [])
                for col in encabezado:
                    clase = (columnas.get(f"{f.stem}.{col}") or {}).get("clasificacion") or por_nombre(col)
                    if clase in ("personal", "sensible") and tratos.get(clase) != "ver":
                        expuestas.append(f"{f.name}:{col} ({clase})")
                for fila in lector:
                    emails += sum(1 for v in fila if EMAIL.search(v))
    controles.append(control("lo_publicado_sin_datos_personales", "Lo publicado no tiene datos personales ni sensibles",
                             not expuestas, f"{archivos} archivos revisados" if not expuestas
                             else f"columnas expuestas: {', '.join(expuestas)}", filas=len(expuestas)))
    controles.append(control("lo_publicado_sin_emails", "Lo publicado no tiene emails", emails == 0,
                             "ninguno" if emails == 0 else f"{emails} valores con forma de email", filas=emails))

    # 3, 5 y 6. El repositorio.
    versionados = archivos_versionados()
    if versionados is None:
        controles.append(control("sin_credenciales_en_el_repo", "Sin credenciales en el repositorio", False,
                                 "no es un repositorio git: no se pudo revisar", aviso=True))
    else:
        hallazgos = [f"{f} (archivo de secretos)" for f in versionados if ARCHIVOS_SECRETOS.search(f)]
        clave = secreto.clave()
        con_clave = []
        prohibidas = []
        palabras = []
        if PROHIBIDAS.is_file():
            palabras = [p.strip().lower() for p in PROHIBIDAS.read_text(encoding="utf-8").splitlines()
                        if p.strip() and not p.startswith("#")]
        for f in versionados:
            if NO_REVISAR.search(f):
                continue
            texto = leer_texto(BASE / f)
            if texto is None:
                continue
            for que, patron in SECRETOS:
                if patron.search(texto):
                    hallazgos.append(f"{f} ({que})")
            if clave and clave in texto:
                con_clave.append(f)
            bajo = texto.lower()
            prohibidas += [f for p in palabras if p in bajo]
        controles.append(control("sin_credenciales_en_el_repo", "Sin credenciales en el repositorio", not hallazgos,
                                 f"{len(versionados)} archivos versionados revisados" if not hallazgos
                                 else "; ".join(hallazgos[:10]), filas=len(hallazgos)))
        archivo_clave = secreto.ARCHIVO
        permisos_ok = (not archivo_clave.is_file() or stat.S_IMODE(archivo_clave.stat().st_mode) == 0o600)
        dentro_del_repo = archivo_clave.resolve().is_relative_to(BASE.resolve())
        controles.append(control("clave_de_seudonimos_protegida", "La clave de los seudónimos está protegida",
                                 permisos_ok and not dentro_del_repo and not con_clave,
                                 "fuera del repositorio, permisos 600 y no escrita en ningún archivo"
                                 if permisos_ok and not dentro_del_repo and not con_clave else
                                 "; ".join(x for x in [
                                     "permisos distintos de 600" if not permisos_ok else "",
                                     "el archivo está dentro del repositorio" if dentro_del_repo else "",
                                     f"aparece escrita en {', '.join(con_clave)}" if con_clave else ""] if x)))
        if palabras:
            controles.append(control("sin_palabras_prohibidas", "Sin palabras prohibidas en el repositorio",
                                     not prohibidas, f"{len(palabras)} palabras revisadas" if not prohibidas
                                     else f"aparecen en: {', '.join(sorted(set(prohibidas)))}",
                                     filas=len(set(prohibidas))))

    # 4. .gitignore.
    ignorados = (BASE / ".gitignore").read_text(encoding="utf-8") if (BASE / ".gitignore").is_file() else ""
    faltan = [x for x in (".env", "publicado/", "lakehouse/") if x not in ignorados]
    controles.append(control("gitignore_cubre_lo_sensible", ".gitignore cubre .env, publicado/ y lakehouse/",
                             not faltan, "sí" if not faltan else f"falta: {', '.join(faltan)}"))

    # 7. Sin clasificar en Vigía.
    sin = clasif.get("sin_clasificar", [])
    controles.append(control("columnas_sin_clasificar", "Columnas clasificadas en Vigía", not sin,
                             "todas" if not sin else f"{len(sin)} se trataron por el nombre: {', '.join(sin)}",
                             aviso=True, filas=len(sin)))

    fallas = [c for c in controles if c["estado"] == "fail"]
    circuito.anotar("revisar_seguridad", publicados=archivos, rol_publicado=rol,
                    fallas=len(fallas), avisos=sum(c["estado"] == "warn" for c in controles), controles=controles)
    print("RESULTADO: " + ("sin hallazgos" if not fallas else f"{len(fallas)} control(es) fallaron"))
    return 1 if fallas else 0


if __name__ == "__main__":
    sys.exit(main())
