#!/usr/bin/env python3
"""Pasa las reglas de Vigía datos a dbt.

Lee gobierno/reglas_plata.json (lo escribe gobierno/leer_reglas.py desde Vigía) y
genera macros/generado_reglas_vigia.sql: una macro de dbt, reglas_vigia(), que
devuelve la lista de reglas. Con esa lista dbt:

- prueba que plata las cumple todas (tests/vigia_contrato_plata.sql),
- mide cuánto de lo que llega las cumple, contra el umbral que puso el área
  (tests/vigia_umbral_entrada.sql y models/calidad/calidad_reglas.sql),
- comprueba que Spark y dbt cuentan lo mismo (tests/vigia_reconciliacion.sql).

El archivo generado se versiona y no se edita a mano. Lleva la huella (sha256)
del contenido del JSON del que salió: gobierno/exportar_calidad.py se niega a exportar si no
coinciden, para que nunca se midan reglas viejas.

leer_reglas.py llama a este script al terminar; también se puede correr solo:
    .venv/bin/python gobierno/generar_dbt.py
"""
from __future__ import annotations

import hashlib
import json
import re
import sys
from pathlib import Path

BASE = Path(__file__).resolve().parent.parent
REGLAS = BASE / "gobierno" / "reglas_plata.json"
SALIDA = BASE / "macros" / "generado_reglas_vigia.sql"

RE_FECHA = re.compile(r"^\d{4}-\d{2}-\d{2}$")


def huella(ruta: Path = REGLAS) -> str:
    """sha256 del CONTENIDO de las reglas (sin la fecha de lectura): si se vuelven
    a leer de Vigía y no cambiaron, la huella es la misma."""
    vistas = json.loads(ruta.read_text(encoding="utf-8"))["vistas"]
    return hashlib.sha256(json.dumps(vistas, sort_keys=True, ensure_ascii=False).encode()).hexdigest()


def es_fecha(r: dict) -> bool:
    """Un rango es de fechas si sus límites son fechas o si prohíbe el futuro."""
    limites = [str(r[k]) for k in ("min", "max") if r.get(k) is not None]
    return bool(r.get("sin_futuro")) or any(RE_FECHA.match(v) for v in limites)


def aplanar(vistas: dict) -> list[dict]:
    salida = []
    for vista, datos in sorted(vistas.items()):
        for columna, reglas in sorted(datos.get("columnas", {}).items()):
            for r in reglas:
                fila = {"vista": vista, "columna": columna, "id": r["id"], "tipo": r["tipo"],
                        "umbral": r["umbral"], "descripcion": r.get("descripcion", "")}
                if r["tipo"] == "rango":
                    fila.update(min=r.get("min"), max=r.get("max"),
                                sin_futuro=bool(r.get("sin_futuro")), es_fecha=es_fecha(r))
                elif r["tipo"] == "formato":
                    fila["formato"] = r["formato"]
                elif r["tipo"] == "conjunto":
                    fila["valores"] = [v.strip() for v in re.split(r"[,;\n]", r["valores"]) if v.strip()]
                elif r["tipo"] == "condicion":
                    fila["condicion"] = r["condicion"]
                else:
                    sys.exit(f"Tipo de regla desconocido en {vista}.{columna}: {r['tipo']}")
                salida.append(fila)
    return salida


def a_jinja(v) -> str:
    """Un valor de Python escrito como literal de Jinja."""
    if v is None:
        return "none"
    if isinstance(v, bool):
        return "true" if v else "false"
    if isinstance(v, (int, float)):
        return repr(v)
    if isinstance(v, str):
        return json.dumps(v, ensure_ascii=False)
    if isinstance(v, list):
        return "[" + ", ".join(a_jinja(x) for x in v) + "]"
    if isinstance(v, dict):
        return "{" + ", ".join(f"{json.dumps(k)}: {a_jinja(x)}" for k, x in v.items()) + "}"
    raise TypeError(type(v))


def main() -> None:
    if not REGLAS.is_file():
        sys.exit(f"Falta {REGLAS.relative_to(BASE)}: corré antes gobierno/leer_reglas.py")
    datos = json.loads(REGLAS.read_text(encoding="utf-8"))
    reglas = aplanar(datos["vistas"])
    lineas = [
        "{# GENERADO por gobierno/generar_dbt.py desde gobierno/reglas_plata.json. NO EDITAR A MANO. #}",
        "{# Para cambiar una regla: cambiarla en Vigía datos y correr gobierno/leer_reglas.py. #}",
        "",
        "{% macro huella_reglas_vigia() %}" + huella() + "{% endmacro %}",
        "",
        "{% macro reglas_vigia() %}",
        "{{ return([",
        *[f"    {a_jinja(r)}," for r in reglas],
        "]) }}",
        "{% endmacro %}",
        "",
    ]
    SALIDA.write_text("\n".join(lineas), encoding="utf-8")
    print(f"Reglas para dbt: {len(reglas)} -> {SALIDA.relative_to(BASE)}")


if __name__ == "__main__":
    main()
