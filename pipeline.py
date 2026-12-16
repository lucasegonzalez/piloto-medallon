#!/usr/bin/env python3
"""Corre el circuito completo, en orden, y al final muestra el estado.

    .venv/bin/python pipeline.py            # todo
    .venv/bin/python pipeline.py --mostrar  # solo lista los pasos, no corre nada

Pasos:
  1. Reglas de Vigía    gobierno/leer_reglas.py   (solo lee la carpeta de Vigía)
  2. Glosario de Vigía  gobierno/leer_glosario.py (solo lee la carpeta de Vigía)
  3. Clasificación      gobierno/leer_clasificacion.py (qué es personal o sensible, y qué ve cada rol)
  4. Extraer del origen origen_sql/extraer.py (saca los CSV del sistema de origen, si existe)
  5. Bronce             spark/bronce.py (con contrato de columnas y control de volumen)
  6. Plata              spark/plata.py
  7. Validación         spark/validar_plata.py
  8. dbt: frescura      dbt source freshness (avisa si el origen dejó de mandar datos)
  9. dbt: medir y oro   dbt run   (calidad, oro y una copia de oro por rol en acceso_<rol>)
 10. dbt: probar        dbt test
 11. Perfil             gobierno/perfil_datos.py (distribución de cada columna; avisa si cambia mucho)
 12. Excel de calidad   gobierno/exportar_calidad.py
 13. Estructura         gobierno/exportar_estructura.py (consultas 1, 2 y 3 para Vigía)
 14. Publicar oro       gobierno/publicar_oro.py (oro del rol "tablero", en CSV: publicado/ y PUBLICAR_EN)
 15. Seguridad          gobierno/revisar_seguridad.py (nada personal publicado, sin credenciales en el repo)
 16. Conocimiento       gobierno/base_conocimiento.py (ontología controlada + conocimiento.jsonl para buscar y para una IA)
 17. Avisos             gobierno/avisos.py (borradores de mail en comunicaciones/: solo cuando pasa algo)
 18. Documentación      dbt docs generate en target/docs (la página web de dbt: recorrido.py docs)

El DBA imaginario (dba/dba_imaginario.py) no es un paso: corrige en el sistema de
origen cuando quiere, y la corrida siguiente lo toma en "Extraer del origen".

Si un paso falla, se detiene ahí, salvo la frescura y las pruebas de dbt: si fallan, igual se
exporta el Excel (Vigía tiene que enterarse justamente cuando la calidad es
mala) y el comando termina con error.

Lo único que no hace es cargar el Excel en Vigía: eso es tuyo, con
"Cargar archivo". Es a propósito: Vigía no se conecta con el pipeline.

Airflow (etapa 8) usa esta misma lista: dags/piloto_medallon.py lee PASOS y arma
una tarea por paso. Si agregás un paso acá, aparece solo en Airflow.
(.venv/bin/python airflow_local.py correr | levantar)
"""
from __future__ import annotations

import os
import subprocess
import sys
import time
from datetime import datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent / "gobierno"))
import circuito  # noqa: E402  registro para Vigía (página Circuito); sin valores de filas
import secreto  # noqa: E402  clave de los seudónimos (fuera del repo)

secreto.asegurar()

BASE = Path(__file__).resolve().parent
PY = str(BASE / ".venv" / "bin" / "python")
DBT = str(BASE / ".venv" / "bin" / "dbt")
VIGIA_PRIVADO = Path(os.environ.get("VIGIA_PRIVADO",
                                    Path.home() / "Developer" / "vigia-prueba" / "privado")).expanduser()

# (nombre, comando, si falla: "frena" o "sigue")
PASOS = [
    ("Reglas de Vigía", [PY, "gobierno/leer_reglas.py"], "frena"),
    ("Glosario de Vigía", [PY, "gobierno/leer_glosario.py"], "frena"),
    ("Clasificación de Vigía", [PY, "gobierno/leer_clasificacion.py"], "frena"),
    ("Extraer del origen", [PY, "origen_sql/extraer.py"], "frena"),
    ("Bronce", [PY, "spark/bronce.py"], "frena"),
    ("Plata", [PY, "spark/plata.py"], "frena"),
    ("Validación de plata", [PY, "spark/validar_plata.py"], "frena"),
    # Frescura antes de construir: si el origen dejó de mandar, avisa (no frena).
    ("dbt: frescura del origen", [DBT, "source", "freshness", "--target-path", "target/frescura"], "sigue"),
    ("dbt: medir y oro", [DBT, "run"], "frena"),
    ("dbt: probar", [DBT, "test"], "sigue"),
    ("Perfil de los datos", [PY, "gobierno/perfil_datos.py"], "sigue"),
    ("Excel de calidad", [PY, "gobierno/exportar_calidad.py"], "frena"),
    ("Estructura para Vigía", [PY, "gobierno/exportar_estructura.py"], "frena"),
    ("Publicar oro", [PY, "gobierno/publicar_oro.py"], "frena"),
    ("Revisión de seguridad", [PY, "gobierno/revisar_seguridad.py"], "frena"),
    ("Base de conocimiento", [PY, "gobierno/base_conocimiento.py"], "sigue"),
    ("Avisos", [PY, "gobierno/avisos.py"], "sigue"),
    # En su propia carpeta (target/docs): si no, pisa target/run_results.json y
    # estado.py pierde el resultado de dbt test.
    ("Documentación de dbt", [DBT, "docs", "generate", "--target-path", "target/docs"], "sigue"),
]


def main() -> int:
    if "--mostrar" in sys.argv:
        for i, (nombre, cmd, _) in enumerate(PASOS, 1):
            print(f"{i}. {nombre:<20} {' '.join(Path(c).name if c in (PY, DBT) else c for c in cmd)}")
        return 0

    pasos = list(PASOS)
    circuito.iniciar_corrida(f"pipeline-{datetime.now():%Y%m%d-%H%M%S}", "pipeline.py",
                             [(n, c) for n, c, _ in PASOS])
    if not (VIGIA_PRIVADO / "metadatos.json").is_file():
        print(f"(No encontré la carpeta de Vigía en {VIGIA_PRIVADO}: uso las reglas que ya están "
              "en gobierno/reglas_plata.json.)")
        for n, _, _ in pasos:
            if n.endswith("de Vigía"):
                circuito.saltear_paso(circuito.id_de(n), "No está la carpeta de Vigía: se usan las "
                                      "reglas y el glosario que ya están en gobierno/.")
        pasos = [x for x in pasos if not x[0].endswith("de Vigía")]

    fallo_que_sigue = None
    inicio = time.time()
    for i, (nombre, cmd, si_falla) in enumerate(pasos, 1):
        print(f"\n{'=' * 70}\nPaso {i} de {len(pasos)}: {nombre}\n{'=' * 70}", flush=True)
        t = time.time()
        circuito.empezar_paso(circuito.id_de(nombre))
        try:
            codigo = subprocess.call(cmd, cwd=BASE)
        except KeyboardInterrupt:
            circuito.terminar_paso(circuito.id_de(nombre), False, "Cortado a mano (Ctrl+C).")
            circuito.cerrar_corrida()
            raise
        circuito.terminar_paso(circuito.id_de(nombre), codigo == 0,
                               None if codigo == 0 else f"Terminó con código {codigo}.")
        print(f"--> {nombre}: {'OK' if codigo == 0 else 'FALLÓ'} ({time.time() - t:.0f} s)", flush=True)
        if codigo != 0:
            if si_falla == "frena":
                circuito.cerrar_corrida()
                print(f"\nSe detuvo en el paso {i} ({nombre}). Arreglá eso y volvé a correr.\n")
                print(circuito.diagnostico())
                # Borrador de aviso al equipo de datos; si falla, se dice y se sigue.
                if subprocess.call([PY, "gobierno/avisos.py", "--fallo"], cwd=BASE) != 0:
                    print("(No pude armar el borrador de aviso del fallo.)")
                return codigo
            fallo_que_sigue = nombre

    circuito.cerrar_corrida()

    print(f"\nCircuito terminado en {(time.time() - inicio) / 60:.1f} minutos.")
    print("Falta lo tuyo: en Vigía, \"Cargar archivo\" con gobierno/exportes/consulta5_calidad.xlsx.")
    print("(consulta1, 2 y 3 solo hace falta cargarlas cuando cambian las tablas o las pruebas.)")
    print("Para verlo en pantalla: .venv/bin/python recorrido.py\n")
    subprocess.call([PY, "estado.py"], cwd=BASE)
    if fallo_que_sigue:
        print("\n" + circuito.diagnostico())
    return 1 if fallo_que_sigue else 0


if __name__ == "__main__":
    sys.exit(main())
