#!/usr/bin/env python3
"""Lee la clasificación de columnas de Vigía y arma el acceso por rol en dbt.

Vigía guarda, columna por columna, si un dato es público, interno, personal o
sensible (Ley 25.326). Este script, en SOLO LECTURA sobre la carpeta de Vigía:

1. Toma la clasificación de las columnas de plata (plata_*).
2. La lleva a oro con el linaje por columna de models/oro/_oro.yml (meta.origen).
3. Escribe gobierno/clasificacion.json (versionado: qué clasificación estaba vigente).
4. Genera macros/generado_clasificacion_vigia.sql (la clasificación y la política
   de gobierno/politica_acceso.yml, para dbt) y un modelo por rol y tabla de oro en
   models/acceso/ (esquema acceso_<rol>), que aplica la política con
   macros/acceso.sql.

Si una columna no está clasificada en Vigía, se clasifica por el nombre y queda en la
lista "sin_clasificar": hay que clasificarla en Vigía. Por defecto, cerrado: si el
nombre parece de una persona, se trata como dato personal.

No se edita nada de lo generado a mano: se cambia en Vigía (clasificación) o en
politica_acceso.yml (qué ve cada rol) y se vuelve a correr este script.

Uso:
    .venv/bin/python gobierno/leer_clasificacion.py
"""
from __future__ import annotations

import json
import sys
from datetime import datetime, timezone
from pathlib import Path

import yaml

sys.path.insert(0, str(Path(__file__).resolve().parent))
from generar_dbt import a_jinja  # noqa: E402
from leer_reglas import BASE, carpeta_de_vigia  # noqa: E402

SALIDA = BASE / "gobierno" / "clasificacion.json"
POLITICA = BASE / "gobierno" / "politica_acceso.yml"
MACRO = BASE / "macros" / "generado_clasificacion_vigia.sql"
MODELOS = BASE / "models" / "acceso"
ORO_YML = BASE / "models" / "oro" / "_oro.yml"

CLASES = ("publico", "interno", "personal", "sensible")
TRATOS = ("ver", "seudonimo", "ocultar")

# Por el nombre (cuando Vigía no dice nada). Mismo criterio en macros/acceso.sql.
PERSONALES = {"legajo", "dni", "cuil", "cuit", "email", "mail", "nombre", "apellido",
              "nombre_completo", "telefono", "celular", "direccion", "domicilio",
              "fecha_nacimiento"}
SENSIBLES = ("salud", "diagnostico", "discapacidad", "religion", "afiliacion", "sindical",
             "etnia", "origen_racial", "orientacion_sexual", "politica")


def por_nombre(columna: str) -> str:
    c = columna.lower()
    if any(s in c for s in SENSIBLES):
        return "sensible"
    return "personal" if c in PERSONALES else "interno"


def leer_politica() -> dict:
    p = yaml.safe_load(POLITICA.read_text(encoding="utf-8"))
    roles = p.get("roles") or {}
    for rol, tratos in roles.items():
        if not rol.isidentifier():
            sys.exit(f"politica_acceso.yml: el rol {rol!r} tiene que ser una palabra sin espacios")
        for clase in CLASES:
            if tratos.get(clase, "ocultar") not in TRATOS:
                sys.exit(f"politica_acceso.yml: {rol}.{clase} = {tratos.get(clase)!r}; "
                         f"tiene que ser uno de {', '.join(TRATOS)}")
    if p.get("publicar") not in roles:
        sys.exit("politica_acceso.yml: 'publicar' tiene que ser uno de los roles")
    return {"roles": {r: {c: t.get(c, "ocultar") for c in CLASES} for r, t in roles.items()},
            "publicar": p["publicar"]}


def linaje_oro() -> dict[str, dict[str, str]]:
    """{tabla_oro: {columna: 'plata_x.columna'}} desde meta.origen de _oro.yml."""
    doc = yaml.safe_load(ORO_YML.read_text(encoding="utf-8"))
    salida = {}
    for m in doc.get("models", []):
        cols = {c["name"]: c["meta"]["origen"] for c in m.get("columns", [])
                if (c.get("meta") or {}).get("origen")}
        salida[m["name"]] = cols
    return salida


def tablas_oro() -> list[str]:
    return sorted(p.stem for p in (BASE / "models" / "oro").glob("oro_*.sql"))


def main() -> None:
    carpeta = carpeta_de_vigia()
    meta = json.loads((carpeta / "metadatos.json").read_text(encoding="utf-8"))
    politica = leer_politica()

    # 1. Lo que dice Vigía, columna por columna de plata.
    vigia: dict[str, str] = {}
    for clave, obj in meta.get("objetos", {}).items():
        if not clave.startswith("plata_"):
            continue
        tabla = obj.get("nombre", clave)
        for col_clave, col in obj.get("columnas", {}).items():
            if col.get("clasificacion") in CLASES:
                vigia[f"{tabla}.{col.get('nombre', col_clave)}"] = col["clasificacion"]

    # 2. Llevarlo a oro por el linaje; lo que falta, por el nombre (y se avisa).
    columnas: dict[str, dict] = {}
    for k, v in sorted(vigia.items()):
        columnas[k] = {"clasificacion": v, "fuente": "vigia"}
    for tabla, cols in linaje_oro().items():
        for col, origen in cols.items():
            if origen in vigia:
                columnas[f"{tabla}.{col}"] = {"clasificacion": vigia[origen], "fuente": "vigia", "origen": origen}
            else:
                columnas[f"{tabla}.{col}"] = {"clasificacion": por_nombre(col), "fuente": "por_nombre",
                                              "origen": origen}
    sin_clasificar = sorted({c["origen"] for c in columnas.values() if c["fuente"] == "por_nombre"})

    ahora = datetime.now(timezone.utc).isoformat(timespec="seconds")
    contenido = {"columnas": columnas, "sin_clasificar": sin_clasificar, "politica": politica}
    anterior = json.loads(SALIDA.read_text(encoding="utf-8")) if SALIDA.is_file() else {}
    cambiaron = {k: anterior.get(k) for k in contenido} != contenido
    if cambiaron:
        SALIDA.write_text(json.dumps({"esquema": "piloto-medallon/clasificacion/v1",
                                      "origen": "Vigía datos · metadatos.json (carpeta vigia-prueba) "
                                                "+ gobierno/politica_acceso.yml",
                                      "leido": ahora, **contenido},
                                     ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    # 3. Para dbt: la clasificación y la política como macros.
    MACRO.write_text(
        "{# GENERADO por gobierno/leer_clasificacion.py desde Vigía y politica_acceso.yml. "
        "NO EDITAR A MANO. #}\n\n"
        "{% macro clasificacion_vigia() %}\n{{ return("
        + a_jinja({k: v["clasificacion"] for k, v in columnas.items()}) + ") }}\n{% endmacro %}\n\n"
        "{% macro politica_acceso() %}\n{{ return(" + a_jinja(politica["roles"]) + ") }}\n{% endmacro %}\n",
        encoding="utf-8")

    # 4. Un modelo por rol y tabla de oro. Se borran los generados que ya no van.
    MODELOS.mkdir(parents=True, exist_ok=True)
    nuevos = set()
    for rol in politica["roles"]:
        for tabla in tablas_oro():
            archivo = MODELOS / f"generado_acceso_{rol}__{tabla}.sql"
            nuevos.add(archivo)
            archivo.write_text(
                "{# GENERADO por gobierno/leer_clasificacion.py. NO EDITAR A MANO. #}\n"
                f"{{{{ config(schema='acceso_{rol}', alias='{tabla}') }}}}\n"
                f"{{{{ vista_por_rol('{tabla}', '{rol}') }}}}\n", encoding="utf-8")
    for viejo in MODELOS.glob("generado_acceso_*.sql"):
        if viejo not in nuevos:
            viejo.unlink()

    constancia = BASE / "lakehouse" / "_estado" / "leer_clasificacion.json"
    constancia.parent.mkdir(parents=True, exist_ok=True)
    constancia.write_text(json.dumps({"fecha": ahora, "cambiaron": cambiaron,
                                      "clasificadas_en_vigia": len(vigia),
                                      "sin_clasificar": len(sin_clasificar)}), encoding="utf-8")
    try:
        import circuito
        circuito.anotar("leer_clasificacion", clasificadas_en_vigia=len(vigia),
                        sin_clasificar=len(sin_clasificar), roles=len(politica["roles"]))
    except Exception:  # noqa: BLE001 — la constancia del circuito nunca frena la lectura
        pass

    print(f"Clasificadas en Vigía: {len(vigia)} columnas de plata.")
    for k, v in columnas.items():
        if "." in k and k.split(".")[0].startswith("oro_"):
            print(f"   {k:<45} {v['clasificacion']:<9} ({'Vigía' if v['fuente'] == 'vigia' else 'por el nombre'})")
    if sin_clasificar:
        print(f"Sin clasificar en Vigía ({len(sin_clasificar)}): {', '.join(sin_clasificar)}"
              " -> clasificalas en Vigía (Catálogo → columna → Clasificación).")
    print("Roles: " + "; ".join(f"{r} (personal: {t['personal']}, sensible: {t['sensible']})"
                                for r, t in politica["roles"].items()))
    print(f"Modelos por rol: {len(nuevos)} en models/acceso/ · publica: {politica['publicar']}")


if __name__ == "__main__":
    main()
