#!/usr/bin/env python3
"""Lee las reglas de calidad definidas en Vigía datos y las deja para el pipeline.

Vigía guarda lo que escribe una persona (dueños, clasificación, reglas) en
metadatos.json, dentro de su carpeta de datos. Este script:

1. Lee ese archivo en SOLO LECTURA: nunca escribe en la carpeta de Vigía.
2. Se queda con las vistas de plata (plata_*) y sus reglas.
3. Escribe gobierno/reglas_plata.json, que es lo que usa spark/plata.py para
   decidir qué va a cuarentena.
4. Genera macros/generado_reglas_vigia.sql (gobierno/generar_dbt.py), que es
   lo que usa dbt para probar y medir esas mismas reglas (etapa 6).

reglas_plata.json se versiona en el repo: muestra qué reglas estaban vigentes
y de dónde salieron. Para cambiar una regla se cambia en Vigía y se vuelve a
correr este script; no se edita a mano.

Seguridad: solo acepta una carpeta que se llame vigia-prueba (o esté dentro de
una), para no leer nunca la carpeta de datos de otra instalación.

Uso:
    .venv/bin/python gobierno/leer_reglas.py
    VIGIA_PRIVADO=/otra/ruta/vigia-prueba/privado .venv/bin/python gobierno/leer_reglas.py
"""
from __future__ import annotations

import json
import os
import sys
from datetime import datetime, timezone
from pathlib import Path

BASE = Path(__file__).resolve().parent.parent
SALIDA = BASE / "gobierno" / "reglas_plata.json"
MACRO_DBT = BASE / "macros" / "generado_reglas_vigia.sql"
POR_DEFECTO = Path.home() / "Developer" / "vigia-prueba" / "privado"
CARPETA_PERMITIDA = "vigia-prueba"

TIPOS = {"rango", "conjunto", "formato", "condicion"}
FORMATOS = {"email", "dni", "cuil"}


def carpeta_de_vigia() -> Path:
    ruta = Path(os.environ.get("VIGIA_PRIVADO", POR_DEFECTO)).expanduser().resolve()
    if CARPETA_PERMITIDA not in ruta.parts:
        sys.exit(f"Me niego a leer {ruta}: solo leo la carpeta de prueba ({CARPETA_PERMITIDA}).")
    if not (ruta / "metadatos.json").is_file():
        sys.exit(f"No encontré {ruta / 'metadatos.json'}: ¿cargaste reglas en Vigía?")
    return ruta


def describir(r: dict) -> str:
    """El mismo texto que muestra Vigía en pantalla."""
    if r["tipo"] == "rango":
        partes = []
        if r.get("min") not in (None, ""):
            partes.append(f"desde {r['min']}")
        if r.get("max") not in (None, ""):
            partes.append(f"hasta {r['max']}")
        texto = "Rango: " + " ".join(partes) if partes else "Rango"
        return texto + ("; no puede ser una fecha futura" if r.get("sin_futuro") else "")
    if r["tipo"] == "formato":
        return f"Formato: {r['formato']}"
    if r["tipo"] == "conjunto":
        return f"Valores permitidos: {r.get('maestro') or r.get('valores')}"
    return f"Condición: {r['condicion']}"


def limpiar(r: dict) -> dict:
    """Deja solo lo que el pipeline necesita, y valida que lo entienda."""
    tipo = r.get("tipo")
    if tipo not in TIPOS:
        sys.exit(f"Regla {r.get('id')}: tipo desconocido {tipo!r}")
    if tipo == "formato" and r.get("formato") not in FORMATOS:
        sys.exit(f"Regla {r.get('id')}: formato desconocido {r.get('formato')!r}")
    if tipo == "conjunto" and r.get("maestro"):
        sys.exit(f"Regla {r.get('id')}: los maestros todavía no están soportados en el pipeline; "
                 "usá una lista de valores.")
    campos = {"rango": ["min", "max", "sin_futuro"], "formato": ["formato"],
              "conjunto": ["valores"], "condicion": ["condicion"]}[tipo]
    limpia = {"id": r["id"], "tipo": tipo, "umbral": r.get("umbral", 95)}
    limpia.update({k: r[k] for k in campos if r.get(k) not in (None, "")})
    limpia["descripcion"] = describir(limpia)
    return limpia


def main() -> None:
    carpeta = carpeta_de_vigia()
    meta = json.loads((carpeta / "metadatos.json").read_text(encoding="utf-8"))
    vistas = {}
    for clave, obj in sorted(meta.get("objetos", {}).items()):
        if not clave.startswith("plata_"):
            continue
        columnas = {}
        for col_clave, col in sorted(obj.get("columnas", {}).items()):
            reglas = [limpiar(r) for r in col.get("reglas", [])]
            if reglas:
                columnas[col.get("nombre", col_clave)] = reglas
        vistas[obj.get("nombre", clave)] = {
            "responsables": {rol: obj.get(rol, "") for rol in ("dueno", "referente", "custodio")},
            "columnas": columnas,
        }

    ahora = datetime.now(timezone.utc).isoformat(timespec="seconds")
    anterior = json.loads(SALIDA.read_text(encoding="utf-8")) if SALIDA.is_file() else {}
    cambiaron = anterior.get("vistas") != vistas
    if cambiaron:
        # Solo se reescribe si cambió algo: así git muestra un cambio solo cuando
        # de verdad cambió una regla o un responsable.
        salida = {
            "esquema": "piloto-medallon/reglas-plata/v1",
            "origen": "Vigía datos · metadatos.json (carpeta vigia-prueba)",
            "leido": ahora,
            "vistas": vistas,
        }
        SALIDA.write_text(json.dumps(salida, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    # Constancia de la lectura para estado.py (no se versiona).
    constancia = BASE / "lakehouse" / "_estado" / "leer_reglas.json"
    constancia.parent.mkdir(parents=True, exist_ok=True)
    constancia.write_text(json.dumps({"fecha": ahora, "cambiaron": cambiaron}), encoding="utf-8")

    total = 0
    for vista, d in vistas.items():
        print(f"{vista}  (dueño: {d['responsables']['dueno'] or '—'})")
        for col, reglas in d["columnas"].items():
            for r in reglas:
                total += 1
                print(f"   {col:<18} {r['descripcion']}  · umbral {r['umbral']}%")
    print(f"\n{total} reglas -> {SALIDA.relative_to(BASE)}"
          + ("" if cambiaron else "  (sin cambios desde la última lectura: no se reescribió)"))

    # Las mismas reglas, para dbt (etapa 6).
    if cambiaron or not MACRO_DBT.is_file():
        import generar_dbt
        generar_dbt.main()


if __name__ == "__main__":
    main()
