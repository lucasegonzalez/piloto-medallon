"""Circuito del piloto medallón en Airflow: los mismos pasos que pipeline.py,
cada uno como una tarea que se ve en verde, rojo o rosa (salteada).

Se dispara a mano (no tiene horario): botón ▶ "Trigger DAG" en la pantalla de
Airflow, o `.venv/bin/python airflow_local.py correr` en la terminal.

Los pasos no se repiten acá: se leen de PASOS en pipeline.py. Si se agrega una
etapa nueva a pipeline.py, aparece sola como tarea nueva.

Reglas, iguales a las de pipeline.py:
- Si un paso falla, los siguientes no corren (quedan "upstream_failed").
- Si fallan las pruebas de dbt, igual se exporta el Excel de calidad: Vigía tiene
  que enterarse justamente cuando la calidad es mala.
- Si no está la carpeta de Vigía, los pasos de Vigía quedan salteados y se usan
  las reglas y el glosario que ya están en gobierno/.
- La última tarea, "estado", muestra estado.py y deja la corrida en rojo si algo
  falló. Cargar el Excel en Vigía sigue siendo tuyo.
"""
from __future__ import annotations

import importlib.util
import json
import os
import subprocess
from datetime import datetime, timezone
from pathlib import Path

from airflow import DAG
from airflow.exceptions import AirflowFailException, AirflowSkipException
from airflow.operators.python import PythonOperator
from airflow.utils.trigger_rule import TriggerRule

BASE = Path(os.environ.get("PILOTO_BASE", Path(__file__).resolve().parent.parent))

# pipeline.py y gobierno/circuito.py se cargan por ruta (no con sys.path) para no
# mezclar los módulos del proyecto con los de Airflow.
def _cargar(nombre: str, ruta: Path):
    spec = importlib.util.spec_from_file_location(nombre, ruta)
    modulo = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(modulo)
    return modulo


pipeline = _cargar("piloto_pipeline", BASE / "pipeline.py")
circuito = _cargar("piloto_circuito", BASE / "gobierno" / "circuito.py")
id_de = circuito.id_de
PASOS_DEL_CIRCUITO = [(n, c) for n, c, _ in pipeline.PASOS]


def correr(cmd: list[str], de_vigia: bool, deben_estar_bien: list[str], ti, **_) -> None:
    # La primera tarea que llega arma la corrida en el registro (lakehouse/_estado/circuito.json).
    circuito.asegurar_corrida(ti.run_id, "airflow", PASOS_DEL_CIRCUITO)

    # Después de un paso que "sigue" (dbt test), esta tarea arranca igual aunque
    # ese paso haya fallado; pero no si falló algo anterior (por ejemplo, plata).
    if deben_estar_bien:
        corrida = ti.get_dagrun()
        for tid in deben_estar_bien:
            estado = corrida.get_task_instance(tid).state
            if estado not in ("success", "skipped"):
                circuito.saltear_paso(ti.task_id, f"No corrió: '{tid}' quedó en '{estado}'.",
                                      estado="no_corrio")
                raise AirflowSkipException(f"No corre: '{tid}' quedó en '{estado}'.")

    if de_vigia and not (pipeline.VIGIA_PRIVADO / "metadatos.json").is_file():
        motivo = (f"No encontré la carpeta de Vigía en {pipeline.VIGIA_PRIVADO}: "
                  "se usan las reglas y el glosario que ya están en gobierno/.")
        circuito.saltear_paso(ti.task_id, motivo)
        raise AirflowSkipException(motivo)

    print("$", " ".join(cmd), flush=True)
    circuito.empezar_paso(ti.task_id)
    proc = subprocess.Popen(cmd, cwd=BASE, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                            text=True, bufsize=1)
    for linea in proc.stdout:
        print(linea, end="", flush=True)
    codigo = proc.wait()
    circuito.terminar_paso(ti.task_id, codigo == 0,
                           None if codigo == 0 else f"Terminó con código {codigo}.")
    if codigo != 0:
        # AirflowFailException: no reintenta. Un paso de datos que falla se mira, no se repite solo.
        raise AirflowFailException(f"El comando terminó con código {codigo}.")


def cerrar(ti, **_) -> None:
    """Muestra estado.py, deja constancia y pone la corrida en rojo si algo falló."""
    corrida = ti.get_dagrun()
    otras = [x for x in corrida.get_task_instances() if x.task_id != ti.task_id]
    fallas = [x.task_id for x in otras if x.state == "failed"]
    no_corrieron = [x.task_id for x in otras if x.state in ("upstream_failed", "skipped")]
    # Las tareas que Airflow no llegó a arrancar no anotaron nada: se anotan acá.
    circuito.asegurar_corrida(ti.run_id, "airflow", PASOS_DEL_CIRCUITO)
    for x in otras:
        if x.state == "upstream_failed":
            circuito.saltear_paso(x.task_id, "No corrió: falló un paso anterior.", estado="no_corrio")
        elif x.state == "skipped":
            circuito.saltear_paso(x.task_id, "Salteado: el paso anterior quedó salteado.",
                                  solo_si_espera=True)
    circuito.cerrar_corrida()
    destino = BASE / "lakehouse" / "_estado" / "airflow.json"
    destino.parent.mkdir(parents=True, exist_ok=True)
    destino.write_text(json.dumps({
        "fecha": datetime.now(timezone.utc).isoformat(),
        "corrida": corrida.run_id,
        "ok": not fallas,
        "fallas": fallas,
        "no_corrieron": no_corrieron,
    }, ensure_ascii=False), encoding="utf-8")

    # estado.py termina con 1 cuando falta algo tuyo (cargar en Vigía): no es una falla.
    print(subprocess.run([pipeline.PY, "estado.py"], cwd=BASE, capture_output=True,
                         text=True).stdout, flush=True)
    if no_corrieron:
        print("No corrieron (salteadas o por una falla anterior): " + ", ".join(no_corrieron))
    if fallas:
        raise AirflowFailException("Falló: " + ", ".join(fallas)
                                   + ". Mirá el registro (Log) de esa tarea en Airflow.")


with DAG(
    dag_id="piloto_medallon",
    description="Circuito completo: Vigía → bronce → plata → dbt (calidad y oro) → exportes para Vigía",
    schedule=None,  # a mano: no se paga una máquina prendida esperando un horario
    start_date=datetime(2025, 1, 1),
    catchup=False,
    max_active_runs=1,  # dos corridas a la vez se pisarían el lakehouse
    default_args={"owner": "piloto", "retries": 0},
    doc_md=__doc__,
    tags=["piloto", "medallón"],
) as dag:
    anterior = None
    previos_que_frenan: list[str] = []
    despues_de_uno_que_sigue = False
    for nombre, cmd, si_falla in pipeline.PASOS:
        tid = id_de(nombre)
        de_vigia = nombre.endswith("de Vigía")
        if despues_de_uno_que_sigue:
            regla = TriggerRule.ALL_DONE
        elif anterior is not None and anterior.task_id.endswith("de_vigia") and not de_vigia:
            regla = TriggerRule.NONE_FAILED  # corre aunque los pasos de Vigía estén salteados
        else:
            regla = TriggerRule.ALL_SUCCESS
        tarea = PythonOperator(
            task_id=tid,
            python_callable=correr,
            op_kwargs={"cmd": cmd, "de_vigia": de_vigia,
                       "deben_estar_bien": list(previos_que_frenan) if despues_de_uno_que_sigue else []},
            trigger_rule=regla,
            doc_md=circuito.QUE_ES.get(tid, {}).get("que_hace", nombre),
        )
        if anterior is not None:
            anterior >> tarea
        anterior = tarea
        despues_de_uno_que_sigue = si_falla == "sigue"
        if si_falla == "frena":
            previos_que_frenan.append(tid)

    anterior >> PythonOperator(task_id="estado", python_callable=cerrar,
                               trigger_rule=TriggerRule.ALL_DONE,
                               doc_md="Muestra estado.py y deja la corrida en rojo si algo falló.")
