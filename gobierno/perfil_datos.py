#!/usr/bin/env python3
"""Perfil de los datos: el pilar de observabilidad "distribución".

Paso "Perfil de los datos" del pipeline. Por cada columna de lo que llegó (vistas
entrada_* de DuckDB, la última carga con los tipos de plata) mide:

- % de nulos y cantidad de valores distintos (todas las columnas);
- mínimo, máximo y promedio (solo columnas numéricas o de fecha que NO sean personales
  ni sensibles: de una columna personal no se guarda ningún valor, ni siquiera el máximo).

Lo compara con la corrida anterior y avisa (no frena) si cambia mucho:
- el % de nulos sube más de los puntos que dice gobierno/monitoreo.yml;
- los distintos caen por debajo de la fracción que dice;
- el promedio se mueve más del % que dice.

Guarda el perfil en lakehouse/_estado/perfil.json y suma una línea por corrida a
perfil-historial.jsonl. Solo agregados: nunca filas (decisión 0003).

Uso: .venv/bin/python gobierno/perfil_datos.py
"""
from __future__ import annotations

import json
import sys
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import circuito  # noqa: E402
from leer_clasificacion import por_nombre  # noqa: E402
from leer_reglas import BASE  # noqa: E402

BD = BASE / "piloto_medallon.duckdb"
ESTADO = BASE / "lakehouse" / "_estado"
ACTUAL = ESTADO / "perfil.json"
HISTORIAL = ESTADO / "perfil-historial.jsonl"
MONITOREO = BASE / "gobierno" / "monitoreo.yml"


def leer_limites() -> dict:
    """Límites de gobierno/monitoreo.yml. Si falta una clave, frena: un límite que no se
    sabe de dónde sale es un aviso que nadie puede explicar."""
    import yaml
    p = yaml.safe_load(MONITOREO.read_text(encoding="utf-8"))["perfil"]
    return {k: float(p[k]) for k in ("nulos_puntos", "promedio_pct", "distintos_razon")}


LIMITES = leer_limites()
NUMERICOS = ("INT", "DECIMAL", "DOUBLE", "FLOAT", "NUMERIC", "REAL", "HUGEINT")
FECHAS = ("DATE", "TIMESTAMP")


def perfilar() -> dict:
    import duckdb
    clasif = json.loads((BASE / "gobierno" / "clasificacion.json").read_text(encoding="utf-8")) \
        if (BASE / "gobierno" / "clasificacion.json").is_file() else {}
    clases = clasif.get("columnas", {})
    con = duckdb.connect(str(BD), read_only=True)
    columnas = con.execute(
        "select table_name, column_name, data_type from information_schema.columns "
        "where table_schema = 'entrada' order by table_name, ordinal_position").fetchall()
    perfil: dict[str, dict] = {}
    for tabla, col, tipo in columnas:
        if col.startswith("_") or col.startswith("texto_"):
            continue
        t = f"entrada.{tabla}"
        filas, nulos, distintos = con.execute(
            f'select count(*), count(*) - count("{col}"), approx_count_distinct("{col}") from {t}').fetchone()
        p = {"filas": filas, "nulos_pct": round(100.0 * nulos / filas, 2) if filas else 0.0,
             "distintos": distintos, "tipo": tipo}
        plata = tabla.replace("entrada_", "plata_", 1)
        clase = (clases.get(f"{plata}.{col}") or {}).get("clasificacion") or por_nombre(col)
        p["clasificacion"] = clase
        tipo_up = tipo.upper()
        if clase not in ("personal", "sensible"):
            if any(x in tipo_up for x in NUMERICOS):
                mn, mx, prom = con.execute(f'select min("{col}"), max("{col}"), avg("{col}") from {t}').fetchone()
                p.update(minimo=float(mn) if mn is not None else None, maximo=float(mx) if mx is not None else None,
                         promedio=round(float(prom), 4) if prom is not None else None)
            elif any(x in tipo_up for x in FECHAS):
                mn, mx = con.execute(f'select min("{col}"), max("{col}") from {t}').fetchone()
                p.update(minimo=str(mn) if mn is not None else None, maximo=str(mx) if mx is not None else None)
        perfil[f"{plata}.{col}"] = p
    con.close()
    return perfil


def comparar(actual: dict, anterior: dict) -> list[dict]:
    controles = []
    for clave, p in actual.items():
        a = anterior.get(clave)
        if not a:
            continue
        cambios = []
        if p["nulos_pct"] - a.get("nulos_pct", 0) > LIMITES["nulos_puntos"]:
            cambios.append(f"nulos {a['nulos_pct']}% → {p['nulos_pct']}%")
        if a.get("distintos") and p["distintos"] < a["distintos"] * LIMITES["distintos_razon"]:
            cambios.append(f"valores distintos {a['distintos']} → {p['distintos']}")
        if p.get("promedio") is not None and a.get("promedio"):
            var = 100.0 * (p["promedio"] - a["promedio"]) / abs(a["promedio"])
            if abs(var) > LIMITES["promedio_pct"]:
                cambios.append(f"promedio {var:+.0f} %")
        if cambios:
            tabla, col = clave.split(".", 1)
            controles.append({"nombre": f"distribucion_{clave}", "sobre": tabla, "columna": col,
                              "que_revisa": "Que la distribución de la columna no cambie mucho entre corridas",
                              "estado": "warn", "severidad": "warn", "mensaje": "; ".join(cambios)})
    return controles


def main() -> int:
    if not BD.is_file():
        print("No está la base de dbt: corré antes dbt run.")
        return 1
    anterior = json.loads(ACTUAL.read_text(encoding="utf-8")).get("columnas", {}) if ACTUAL.is_file() else {}
    actual = perfilar()
    controles = comparar(actual, anterior)
    ahora = datetime.now(timezone.utc).isoformat(timespec="seconds")
    ESTADO.mkdir(parents=True, exist_ok=True)
    ACTUAL.write_text(json.dumps({"fecha": ahora, "columnas": actual}, ensure_ascii=False, indent=1), encoding="utf-8")
    with HISTORIAL.open("a", encoding="utf-8") as f:
        f.write(json.dumps({"fecha": ahora, "columnas": actual}, ensure_ascii=False) + "\n")
    print(f"Perfil de los datos: {len(actual)} columnas"
          + (" (primera corrida: no hay con qué comparar)" if not anterior else ""))
    for c in controles:
        print(f"  ! {c['sobre']}.{c['columna']}: {c['mensaje']}")
    if not controles:
        controles.append({"nombre": "distribucion_estable", "sobre": "entrada",
                          "que_revisa": "Que la distribución de las columnas no cambie mucho entre corridas",
                          "estado": "pass", "severidad": "warn",
                          "mensaje": f"{len(actual)} columnas" + ("" if anterior else "; primera medición")})
    circuito.anotar("perfil_datos", columnas=len(actual),
                    cambios=sum(c["estado"] == "warn" for c in controles), controles=controles)
    print("RESULTADO: " + ("sin cambios grandes" if all(c["estado"] == "pass" for c in controles)
                           else f"{sum(c['estado'] == 'warn' for c in controles)} columna(s) cambiaron mucho"))
    return 0


if __name__ == "__main__":
    sys.exit(main())
