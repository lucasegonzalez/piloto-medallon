#!/usr/bin/env python3
"""Recorrido visual: ver en pantalla cómo funciona cada parte del piloto.

    .venv/bin/python recorrido.py           # lista lo que se puede ver
    .venv/bin/python recorrido.py docs      # documentación de dbt: tablas, linaje, pruebas, métrica
    .venv/bin/python recorrido.py tablas    # las tablas de todas las capas en una interfaz web (DuckDB UI)
    .venv/bin/python recorrido.py delta     # las versiones de cada tabla Delta (qué carga hizo qué)
    .venv/bin/python recorrido.py vigia     # las páginas de Vigía donde llegan los resultados

Nada de esto cambia datos: solo muestra. `docs` y `tablas` dejan una página web
abierta hasta que apretás Enter (tablas) o Ctrl+C (docs).
"""
from __future__ import annotations

import json
import subprocess
import sys
import webbrowser
from datetime import datetime
from pathlib import Path

BASE = Path(__file__).resolve().parent
DBT = str(BASE / ".venv" / "bin" / "dbt")
sys.path.insert(0, str(BASE / "gobierno"))
import secreto  # noqa: E402  dbt docs compila los modelos por rol, que usan la clave

secreto.asegurar()
DB = BASE / "piloto_medallon.duckdb"
LAKEHOUSE = BASE / "lakehouse"
VIGIA = "http://localhost:4180"


def docs() -> None:
    """dbt arma una página web con cada tabla, su linaje, sus pruebas y la definición de la métrica."""
    print("Armando la documentación de dbt (dbt docs generate)…", flush=True)
    # target/docs: así no pisa target/run_results.json, que estado.py usa para saber cómo salió dbt test.
    if subprocess.call([DBT, "docs", "generate", "--target-path", "target/docs"], cwd=BASE) != 0:
        sys.exit("No se pudo generar la documentación: ¿corriste pipeline.py antes?")
    print("\nAbriendo http://localhost:8081 (se abre sola en el navegador). Para cerrarla: Ctrl+C.\n"
          "Qué mirar:\n"
          "  - Abajo a la derecha, el botón azul de linaje: el grafo bronce -> plata -> entrada -> calidad -> oro.\n"
          "  - Proyecto -> models -> oro -> oro_deuda_vencida_por_alumno: la definición del glosario de Vigía.\n"
          "  - En cada tabla, la pestaña de columnas y las pruebas que tiene.\n", flush=True)
    subprocess.call([DBT, "docs", "serve", "--port", "8081", "--target-path", "target/docs"], cwd=BASE)


def tablas() -> None:
    """La interfaz web de DuckDB: escribís una consulta y ves las filas de cualquier capa."""
    import duckdb
    if not DB.exists():
        sys.exit("No existe piloto_medallon.duckdb: corré antes pipeline.py")
    # La interfaz necesita crear su propia base interna (_duckdb_ui), y no puede si la
    # conexión principal es de solo lectura. Por eso: una sesión en memoria (escribible)
    # y nuestra base conectada aparte, en solo lectura, con el nombre "piloto".
    con = duckdb.connect()
    try:
        con.execute("LOAD delta")   # las vistas de bronce, plata y cuarentena leen tablas Delta
    except duckdb.Error:
        con.execute("INSTALL delta")
        con.execute("LOAD delta")
    con.execute(f"ATTACH '{DB.as_posix()}' AS piloto (READ_ONLY)")
    con.execute("USE piloto")
    con.execute("CALL start_ui()")
    print("\nInterfaz de DuckDB en http://localhost:4213 (se abre sola).\n"
          "A la izquierda, la base \"piloto\" con sus esquemas: bronce, plata, cuarentena (Spark) y\n"
          "entrada, calidad, oro (dbt). En las consultas, cada tabla va con \"piloto.\" adelante.\n"
          "Consultas para probar (pegalas en una celda y apretá Ctrl+Enter):\n"
          "  select * from piloto.oro.oro_metrica_deuda_vencida;\n"
          "  select * from piloto.oro.oro_deuda_vencida_por_alumno order by deuda_vencida desc limit 20;\n"
          "  select dq_errors, count(*) from piloto.cuarentena.cuarentena_alumnos group by all;\n"
          "  select * from piloto.calidad.calidad_reglas;\n"
          "  select * from piloto.oro.oro_historico_deuda_vencida order by medido_en;\n"
          "Es solo lectura: no se puede romper nada.\n")
    try:
        input("Enter para cerrar la interfaz… ")
    finally:
        con.close()


def delta() -> None:
    """Lee el registro de cambios (_delta_log) de cada tabla y muestra sus versiones."""
    tablas_delta = sorted(p.parent for p in LAKEHOUSE.glob("*/*/_delta_log"))
    if not tablas_delta:
        sys.exit("No hay tablas Delta en lakehouse/: corré antes pipeline.py")
    print("Cada tabla Delta es una carpeta con archivos Parquet (los datos) y _delta_log/ (el registro).\n"
          "Cada archivo de _delta_log es una versión: qué operación la hizo, cuándo y cuántas filas escribió.\n")
    for tabla in tablas_delta:
        print(f"{tabla.relative_to(BASE)}")
        for archivo in sorted((tabla / "_delta_log").glob("*.json")):
            for linea in archivo.read_text(encoding="utf-8").splitlines():
                info = json.loads(linea).get("commitInfo")
                if not info:
                    continue
                cuando = datetime.fromtimestamp(info.get("timestamp", 0) / 1000)
                filas = (info.get("operationMetrics") or {}).get("numOutputRows", "?")
                modo = (info.get("operationParameters") or {}).get("mode", "")
                print(f"   versión {int(archivo.stem):>3}  {cuando:%d/%m %H:%M}  "
                      f"{info.get('operation', ''):<14} {modo:<10} {filas:>7} filas escritas")
        parquet = list(tabla.glob("*.parquet"))
        mb = sum(p.stat().st_size for p in parquet) / 1e6
        print(f"   {len(parquet)} archivos Parquet, {mb:.1f} MB en total (incluye versiones viejas)\n")
    print("Bronce: cada carga es WRITE en modo Append (se suma). Plata: WRITE en modo Overwrite (se\n"
          "rearma), pero las versiones anteriores siguen ahí. Para ver la carpeta: open lakehouse")


def vigia() -> None:
    paginas = [
        ("Avance: puntaje de calidad por dimensión, capas, evolución", "/avance"),
        ("Catálogo de datos: cada vista y columna, con el % de cada regla", "/datos"),
        ("Glosario: la definición de la métrica certificada", "/glosario"),
        ("Linaje: de dónde sale cada tabla, hasta oro", "/linaje"),
        ("Relaciones: claves y relaciones entre tablas", "/relaciones"),
        ("Mejoras: los hallazgos para decidir", "/mejoras"),
    ]
    for texto, ruta in paginas:
        print(f"  {VIGIA}{ruta:<12} {texto}")
    webbrowser.open(f"{VIGIA}/avance")


def main() -> None:
    comandos = {"docs": docs, "tablas": tablas, "delta": delta, "vigia": vigia}
    pedido = sys.argv[1] if len(sys.argv) > 1 else ""
    if pedido not in comandos:
        print(__doc__)
        return
    comandos[pedido]()


if __name__ == "__main__":
    main()
