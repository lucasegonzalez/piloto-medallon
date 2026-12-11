#!/usr/bin/env python3
"""Trae del glosario de Vigía datos las métricas que calcula oro.

Igual que leer_reglas.py, pero con el glosario:

1. Lee glosario.json de la carpeta de prueba de Vigía (solo lectura; misma
   protección: solo acepta una carpeta vigia-prueba).
2. Se queda con las MÉTRICAS cuyas columnas salen de plata.
3. Escribe gobierno/metricas_oro.json (se versiona: deja registro de qué
   definición estaba vigente) y, para dbt:
   - macros/generado_metricas_vigia.sql: metricas_vigia() devuelve cada métrica
     con su definición, dueño y estado ("acordado" o "propuesto").
   - models/oro/generado_metricas.md: la definición como texto de documentación,
     para que dbt docs muestre lo que acordó el área.
   Solo reescribe si algo cambió.

Una métrica es CERTIFICADA cuando está acordada con el área en Vigía y pasan las
pruebas de oro (tests/oro_*.sql). Si el área la vuelve a "propuesto", la prueba
oro_metrica_acordada falla.

Uso:
    .venv/bin/python gobierno/leer_glosario.py
"""
from __future__ import annotations

import hashlib
import json
import sys
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from generar_dbt import a_jinja  # noqa: E402
from leer_reglas import BASE, carpeta_de_vigia  # noqa: E402

SALIDA = BASE / "gobierno" / "metricas_oro.json"
MACRO = BASE / "macros" / "generado_metricas_vigia.sql"
DOCS = BASE / "models" / "oro" / "generado_metricas.md"
CAMPOS = ["nombre", "estado", "area", "referente", "custodio", "definicion", "formula",
          "grano", "aditividad"]


def huella(metricas: dict) -> str:
    return hashlib.sha256(json.dumps(metricas, sort_keys=True, ensure_ascii=False).encode()).hexdigest()


def leer(carpeta: Path) -> dict:
    archivo = carpeta / "glosario.json"
    if not archivo.is_file():
        sys.exit(f"No encontré {archivo}: ¿cargaste el término en el glosario de Vigía?")
    terminos = json.loads(archivo.read_text(encoding="utf-8")).get("terminos", [])
    metricas = {}
    for t in sorted(terminos, key=lambda t: t["id"]):
        columnas = [[c["vista"], c["campo"]] for c in t.get("columnas", [])]
        if t.get("tipo") != "metrica" or not any(v.startswith("plata_") for v, _ in columnas):
            continue
        m = {k: t.get(k, "") for k in CAMPOS}
        m["columnas"] = sorted(columnas)
        metricas[t["id"]] = m
    return metricas


def escribir_dbt(metricas: dict) -> None:
    MACRO.write_text("\n".join([
        "{# GENERADO por gobierno/leer_glosario.py desde el glosario de Vigía. NO EDITAR A MANO. #}",
        "",
        "{% macro huella_metricas_vigia() %}" + huella(metricas) + "{% endmacro %}",
        "",
        "{% macro metricas_vigia() %}",
        "{{ return({",
        *[f"    {json.dumps(i)}: {a_jinja(m)}," for i, m in metricas.items()],
        "}) }}",
        "{% endmacro %}",
        "",
        "{# La métrica pedida, o un error claro si no está en el glosario. #}",
        "{% macro metrica_vigia(id) %}",
        "{% set m = metricas_vigia().get(id) %}",
        "{% if m is none %}{{ exceptions.raise_compiler_error(",
        "    'La métrica ' ~ id ~ ' no está en el glosario de Vigía: cargala y corré gobierno/leer_glosario.py') }}{% endif %}",
        "{{ return(m) }}",
        "{% endmacro %}",
        "",
    ]), encoding="utf-8")
    DOCS.parent.mkdir(parents=True, exist_ok=True)
    bloques = ["<!-- GENERADO por gobierno/leer_glosario.py desde el glosario de Vigía. NO EDITAR A MANO. -->", ""]
    for i, m in metricas.items():
        bloques += [
            "{% docs " + i.replace("-", "_") + " %}",
            f"**{m['nombre']}** · {m['estado']} con {m['area']} "
            f"(referente: {m['referente']}; custodio: {m['custodio']}).",
            "",
            m["definicion"],
            "",
            f"Fórmula: {m['formula']}",
            "",
            f"Grano: {m['grano']}.",
            "{% enddocs %}",
            "",
        ]
    DOCS.write_text("\n".join(bloques), encoding="utf-8")


def main() -> None:
    carpeta = carpeta_de_vigia()
    metricas = leer(carpeta)
    ahora = datetime.now(timezone.utc).isoformat(timespec="seconds")
    anterior = json.loads(SALIDA.read_text(encoding="utf-8")) if SALIDA.is_file() else {}
    cambiaron = anterior.get("metricas") != metricas
    if cambiaron:
        SALIDA.write_text(json.dumps({
            "esquema": "piloto-medallon/metricas-oro/v1",
            "origen": "Vigía datos · glosario.json (carpeta vigia-prueba)",
            "leido": ahora,
            "huella": huella(metricas),
            "metricas": metricas,
        }, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    if cambiaron or not MACRO.is_file() or not DOCS.is_file() \
            or huella(metricas) not in MACRO.read_text(encoding="utf-8"):
        escribir_dbt(metricas)

    constancia = BASE / "lakehouse" / "_estado" / "leer_glosario.json"
    constancia.parent.mkdir(parents=True, exist_ok=True)
    constancia.write_text(json.dumps({"fecha": ahora, "cambiaron": cambiaron}), encoding="utf-8")

    for i, m in metricas.items():
        print(f"{m['nombre']}  ({m['estado']} con {m['area'] or '—'}; {len(m['columnas'])} columnas)")
    print(f"\n{len(metricas)} métricas -> {SALIDA.relative_to(BASE)}"
          + ("" if cambiaron else "  (sin cambios desde la última lectura: no se reescribió)"))


if __name__ == "__main__":
    main()
