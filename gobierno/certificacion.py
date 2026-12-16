"""¿Está certificada la métrica? Una sola regla, la usan estado.py y publicar_oro.py.

Certificada = la definición está "acordada" en el glosario de Vigía Y las pruebas de dbt
sobre oro corrieron y ninguna falla (los avisos no impiden certificar).
"""
from __future__ import annotations

import json
from pathlib import Path

BASE = Path(__file__).resolve().parent.parent
RESULTADOS_DBT = BASE / "target" / "run_results.json"


def evaluar(estado_glosario: str | None, run_results: dict | None) -> dict:
    """Devuelve {"certificada": bool, "motivo": str}. No lee archivos: fácil de probar."""
    if estado_glosario != "acordado":
        return {"certificada": False, "motivo": f'en el glosario de Vigía la métrica está "{estado_glosario}"'}
    pruebas_oro = [r for r in (run_results or {}).get("results", []) if "oro_" in r.get("unique_id", "")]
    if not pruebas_oro:
        return {"certificada": False, "motivo": "falta correr las pruebas de oro (dbt test)"}
    fallan = [r for r in pruebas_oro if r.get("status") in ("fail", "error")]
    if fallan:
        return {"certificada": False, "motivo": f"fallan {len(fallan)} pruebas de oro"}
    return {"certificada": True, "motivo": "glosario acordado y pruebas de oro sin fallas"}


def leer_resultados() -> dict | None:
    return json.loads(RESULTADOS_DBT.read_text(encoding="utf-8")) if RESULTADOS_DBT.is_file() else None
