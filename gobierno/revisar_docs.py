#!/usr/bin/env python3
"""Controla que la documentación siga el estándar de docs/README.md.

Frena (código 1) si:
- una nota de docs/aprendizaje/ no está en su índice, o el índice apunta a una que no existe;
- una nota no tiene "Conceptos" y "Cómo comprobarlo" (las de la etapa 10 en adelante,
  además "Qué se hizo" y "Por qué");
- una decisión de docs/decisiones/ no tiene sus secciones, o no está en su índice;
- CHANGELOG.md no tiene la sección "[Sin publicar]";
- un paso de pipeline.py no tiene su entrada en QUE_ES de gobierno/circuito.py, o no
  aparece en docs/guia-de-uso.md.

Las notas viejas que se escribieron antes del estándar quedan en HISTORICAS: no se
reescriben (son material de estudio).

Uso: .venv/bin/python gobierno/revisar_docs.py
"""
from __future__ import annotations

import re
import sys
from pathlib import Path

BASE = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(BASE / "gobierno"))
sys.path.insert(0, str(BASE))

APRENDIZAJE = BASE / "docs" / "aprendizaje"
DECISIONES = BASE / "docs" / "decisiones"
HISTORICAS = {"herramienta-spark-ui.md"}   # anteriores al estándar: no se reescriben
SECCIONES_DECISION = ["Contexto", "Opciones consideradas", "Decisión", "Consecuencias"]


def secciones(texto: str) -> set[str]:
    return {m.strip() for m in re.findall(r"^## (.+)$", texto, re.M)}


def main() -> int:
    problemas: list[str] = []

    # Notas de aprendizaje.
    indice = (APRENDIZAJE / "README.md").read_text(encoding="utf-8")
    enlazadas = set(re.findall(r"\]\(([^)]+\.md)\)", indice))
    notas = sorted(p.name for p in APRENDIZAJE.glob("*.md") if p.name != "README.md")
    for n in notas:
        if n not in enlazadas:
            problemas.append(f"docs/aprendizaje/{n} no está en el índice (docs/aprendizaje/README.md)")
    for e in sorted(enlazadas):
        if not (APRENDIZAJE / e).is_file():
            problemas.append(f"el índice de aprendizaje apunta a {e}, que no existe")
    for n in notas:
        if n in HISTORICAS:
            continue
        s = secciones((APRENDIZAJE / n).read_text(encoding="utf-8"))
        pide = ["Conceptos", "Cómo comprobarlo"]
        m = re.match(r"etapa-(\d+)", n)
        if m and int(m.group(1)) >= 10:
            pide += ["Qué se hizo", "Por qué"]
        faltan = [x for x in pide if not any(y.startswith(x) for y in s)]
        if faltan:
            problemas.append(f"docs/aprendizaje/{n}: le falta {', '.join(faltan)}")

    # Decisiones.
    indice_dec = (DECISIONES / "README.md").read_text(encoding="utf-8") if (DECISIONES / "README.md").is_file() else ""
    for p in sorted(DECISIONES.glob("[0-9][0-9][0-9][0-9]-*.md")):
        texto = p.read_text(encoding="utf-8")
        faltan = [x for x in SECCIONES_DECISION if x not in secciones(texto)]
        if faltan:
            problemas.append(f"docs/decisiones/{p.name}: le falta {', '.join(faltan)}")
        if "**Estado:**" not in texto or "**Fecha:**" not in texto:
            problemas.append(f"docs/decisiones/{p.name}: le falta Estado o Fecha")
        if p.name not in indice_dec:
            problemas.append(f"docs/decisiones/{p.name} no está en docs/decisiones/README.md")

    # Registro de cambios.
    cambios = BASE / "CHANGELOG.md"
    if not cambios.is_file() or "## [Sin publicar]" not in cambios.read_text(encoding="utf-8"):
        problemas.append("CHANGELOG.md no tiene la sección '## [Sin publicar]'")

    # Cada paso del pipeline, descripto en el Circuito y en la guía.
    import circuito
    import pipeline
    guia = (BASE / "docs" / "guia-de-uso.md").read_text(encoding="utf-8").lower()
    for nombre, *_ in pipeline.PASOS:
        pid = circuito.id_de(nombre)
        if pid not in circuito.QUE_ES:
            problemas.append(f"el paso '{nombre}' no tiene entrada en QUE_ES (gobierno/circuito.py)")
        if nombre.lower() not in guia:
            problemas.append(f"el paso '{nombre}' no aparece en docs/guia-de-uso.md")

    print("Revisión de la documentación")
    for x in problemas:
        print(f"  ✗ {x}")
    print("RESULTADO: " + ("sigue el estándar" if not problemas else f"{len(problemas)} problema(s)"))
    return 1 if problemas else 0


if __name__ == "__main__":
    sys.exit(main())
