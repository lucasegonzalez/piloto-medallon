#!/usr/bin/env python3
"""Estimación del costo mensual de correr el piloto en AWS.

Toma lo que el piloto ya mide (duración media de cada corrida, del log por corrida, y
el tamaño del lakehouse) y los precios de gobierno/costos.yml, y calcula tres escenarios:

- máquina prendida todo el mes (lo más simple, lo más caro);
- máquina que se prende solo para cada corrida (lo que conviene para cargas diarias);
- lo mismo, con los datos multiplicados por --escala (para presupuestar un cliente
  más grande; supone que el tiempo crece en proporción, lo que es una aproximación).

Es una estimación para conversar, no una factura: dice de dónde sale cada número.

Uso:
    .venv/bin/python gobierno/estimar_costo.py
    .venv/bin/python gobierno/estimar_costo.py --corridas-por-dia 1 --escala 100
"""
from __future__ import annotations

import argparse
import json
import statistics
import sys
from pathlib import Path

import yaml

sys.path.insert(0, str(Path(__file__).resolve().parent))
from leer_reglas import BASE  # noqa: E402

LOGS = BASE / "lakehouse" / "_estado" / "logs"
HORAS_MES = 730


def duracion_media_corrida() -> tuple[float | None, int]:
    """Segundos medios de una corrida completa (suma de sus pasos), de las últimas 30."""
    totales = []
    for f in sorted(LOGS.glob("*.jsonl"))[-30:]:
        segundos, completa = 0.0, False
        for linea in f.read_text(encoding="utf-8").splitlines():
            try:
                ev = json.loads(linea)
            except ValueError:
                continue
            if ev.get("evento") == "paso_termina" and ev.get("segundos") is not None:
                segundos += float(ev["segundos"])
            if ev.get("evento") == "corrida_termina":
                completa = True
        if completa and segundos:
            totales.append(segundos)
    return (statistics.median(totales) if totales else None), len(totales)


def tamano_gb(p: Path) -> float:
    return sum(f.stat().st_size for f in p.rglob("*") if f.is_file()) / 1e9 if p.exists() else 0.0


def estimar(segundos: float, gb: float, archivos: int, p: dict, corridas_dia: float, escala: float) -> dict:
    c, a = p["computo"], p["almacenamiento"]
    horas_corrida = (segundos * escala + c["minutos_de_arranque"] * 60) / 3600
    corridas_mes = corridas_dia * 30
    datos_gb = gb * escala * a["copias_por_historial"]
    s3 = datos_gb * a["s3_usd_por_gb_mes"] \
        + corridas_mes * archivos * escala * (a["s3_usd_por_1000_put"] + a["s3_usd_por_1000_get"]) / 1000
    disco = a["ebs_gb"] * a["ebs_usd_por_gb_mes"]
    return {
        "siempre_prendida": round(HORAS_MES * c["usd_por_hora"] + disco + s3, 2),
        "solo_al_correr": round(corridas_mes * horas_corrida * c["usd_por_hora"] + disco + s3, 2),
        "horas_por_corrida": round(horas_corrida, 3), "gb_en_s3": round(datos_gb, 3),
        "s3": round(s3, 2), "disco": round(disco, 2),
    }


def main() -> int:
    ap = argparse.ArgumentParser(description="Costo mensual estimado en AWS")
    ap.add_argument("--corridas-por-dia", type=float, default=1)
    ap.add_argument("--escala", type=float, default=1, help="multiplica volumen y tiempo (aproximación lineal)")
    a = ap.parse_args()
    precios = yaml.safe_load((BASE / "gobierno" / "costos.yml").read_text(encoding="utf-8"))
    segundos, n = duracion_media_corrida()
    if segundos is None:
        print("Todavía no hay corridas completas en lakehouse/_estado/logs/: corré pipeline.py primero.")
        return 1
    lake = BASE / "lakehouse"
    gb = tamano_gb(lake / "bronce") + tamano_gb(lake / "plata") + tamano_gb(lake / "cuarentena")
    archivos = sum(1 for _ in lake.rglob("*.parquet"))
    e = estimar(segundos, gb, archivos, precios, a.corridas_por_dia, a.escala)
    print(f"Costo mensual estimado en AWS (precios {precios['moneda']} revisados el {precios['revisado']}, "
          f"{precios['computo']['instancia']})")
    print(f"  Medido en este piloto: corrida de {segundos / 60:.1f} min (mediana de {n}), lakehouse de "
          f"{gb * 1000:.1f} MB en {archivos} archivos.")
    print(f"  Escenario: {a.corridas_por_dia:g} corrida(s) por día, datos x{a.escala:g} "
          f"→ {e['horas_por_corrida'] * 60:.0f} min por corrida, {e['gb_en_s3']} GB en S3.")
    print(f"  Máquina prendida todo el mes:   USD {e['siempre_prendida']:>8.2f}")
    print(f"  Máquina prendida solo al correr: USD {e['solo_al_correr']:>8.2f}  "
          f"(disco {e['disco']}, S3 {e['s3']})")
    if e["horas_por_corrida"] * a.corridas_por_dia > 20:
        print("  ATENCIÓN: así la corrida no entra en el día. Con ese volumen hay que pasar a una máquina más"
              " grande o a un servicio distribuido (EMR, Databricks): rehacé la estimación con otro precio.")
    elif e["horas_por_corrida"] > 2:
        print("  Ojo: más de 2 horas por corrida. Probá una instancia más grande en costos.yml y compará.")
    print("  Es una aproximación: no incluye transferencia de datos, impuestos ni herramientas pagas.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
