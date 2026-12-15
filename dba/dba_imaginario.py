#!/usr/bin/env python3
"""El DBA imaginario: corrige en el sistema de origen lo que le marcó el pipeline.

Es un actor aparte, no un paso del pipeline: en la vida real el DBA trabaja en el SQL
de la institución, cuando puede. Acá:

1. Lee la lista que le pasa el pipeline (gobierno/exportes/errores_para_dba.xlsx):
   clave, columna y regla de cada error. Sin valores.
2. Decide qué puede corregir y cómo, como haría una persona:
   - fila repetida exacta     -> borra la copia (DELETE), deja la primera
   - monto negativo           -> el signo estaba mal (UPDATE con el valor absoluto)
   - fecha mal escrita        -> la reescribe en formato AAAA-MM-DD si se entiende;
                                 si es imposible (31/02), queda pendiente
   - email mal formado        -> le asigna el mail institucional del legajo
   - apellido vacío           -> lo completa desde el legajo en papel
   - carrera inexistente      -> la deduce de la cuota que se le factura, si hay una
                                 sola carrera con esa cuota; si no, queda pendiente
   - pago de factura inexistente -> no lo toca: lo tiene que aclarar Tesorería
3. Escribe el SQL que corrió en dba/sql/ (no se sube a git: tiene claves) y lo aplica
   en origen_sql/sistema_origen.sqlite, todo en una transacción.
4. Descuenta lo corregido del control de errores sembrados (para validar_plata).
5. Deja constancia en lakehouse/_estado/dba.json y dba-historial.jsonl: solo conteos
   por motivo. Eso es lo que ve Vigía en el Circuito.

Después hay que volver a correr el pipeline: lo corregido entra por "Extraer del
origen", bronce lo guarda como una entrega nueva y la corrida muestra la diferencia.

Uso:
    .venv/bin/python dba/dba_imaginario.py                # corrige todo lo que puede
    .venv/bin/python dba/dba_imaginario.py --porcentaje 60  # solo el 60 % (un día de trabajo)
    .venv/bin/python dba/dba_imaginario.py --mostrar      # solo dice qué haría, no toca nada
"""
from __future__ import annotations

import argparse
import json
import random
import re
import sqlite3
import sys
from collections import Counter, defaultdict
from datetime import date, datetime, timezone
from pathlib import Path

from openpyxl import load_workbook

BASE = Path(__file__).resolve().parent.parent
BD = BASE / "origen_sql" / "sistema_origen.sqlite"
LISTA = BASE / "gobierno" / "exportes" / "errores_para_dba.xlsx"
SQL_DIR = BASE / "dba" / "sql"
ESTADO = BASE / "lakehouse" / "_estado"

# código del error -> clave en errores_sembrados (mismo mapeo que ESPERADOS en
# spark/validar_plata.py; la prueba de la nota de aprendizaje lo compara).
SEMBRADO = {
    "vigia:apellido:condicion": "vacios_en_campos_obligatorios",
    "vigia:email:formato": "emails_mal_formados",
    "vigia:monto:condicion": "montos_negativos",
    "fecha_nacimiento_no_convertible": "fechas_mal_formateadas",
    "carrera_inexistente": "alumnos_carrera_inexistente",
    "duplicado_exacto": "filas_duplicadas_exactas",
    "factura_inexistente": "pagos_factura_inexistente",
}
MESES = {m: i for i, m in enumerate(["enero", "febrero", "marzo", "abril", "mayo", "junio", "julio",
                                     "agosto", "septiembre", "octubre", "noviembre", "diciembre"], 1)}
APELLIDOS = ["Acosta", "Benítez", "Cabrera", "Domínguez", "Escobar", "Ferreyra", "Giménez", "Herrera",
             "Ibarra", "Juárez", "Ledesma", "Medina", "Navarro", "Ojeda", "Paz", "Quiroga", "Ríos",
             "Sosa", "Toledo", "Vera"]  # inventados para el ejercicio, como todo el piloto
DOMINIO = "estudiantes.unre.edu.ar"   # universidad inventada


def leer_lista() -> list[dict]:
    if not LISTA.exists():
        sys.exit("No está la lista para el DBA: corré antes el pipeline (gobierno/exportes/errores_para_dba.xlsx).")
    filas = list(load_workbook(LISTA, read_only=True).active.iter_rows(values_only=True))
    cab = filas[0]
    return [dict(zip(cab, f)) for f in filas[1:]]


def fecha_iso(texto: str) -> str | None:
    t = (texto or "").strip().lower()
    m = re.fullmatch(r"(\d{1,2})/(\d{1,2})/(\d{4})", t)
    if m:
        d, mes, a = map(int, m.groups())
    else:
        m = re.fullmatch(r"(\d{1,2}) de ([a-z]+) de (\d{4})", t)
        if not m or m.group(2) not in MESES:
            return None
        d, mes, a = int(m.group(1)), MESES[m.group(2)], int(m.group(3))
    try:
        return date(a, mes, d).isoformat()
    except ValueError:
        return None


def q(v: str) -> str:
    return "'" + str(v).replace("'", "''") + "'"


def plan(con: sqlite3.Connection, errores: list[dict]) -> tuple[list[dict], list[dict]]:
    """Qué hace el DBA con cada error: (correcciones con su SQL, pendientes con su motivo)."""
    cuotas = defaultdict(list)
    for nombre, cuota in con.execute("SELECT nombre, cuota_mensual FROM carreras"):
        cuotas[cuota].append(nombre)
    hechas, pendientes, vistos = [], [], set()
    for e in errores:
        cod, clave = e["codigo"], str(e["valor_clave"])
        if (cod, clave) in vistos:
            continue
        vistos.add((cod, clave))
        base = {"tabla": e["vista"], "columna": e["columna"], "motivo": e["que_fallo"], "codigo": cod}
        if cod == "duplicado_exacto":
            sql = (f"DELETE FROM facturas WHERE nro_factura = {q(clave)} AND _fila > "
                   f"(SELECT MIN(_fila) FROM facturas WHERE nro_factura = {q(clave)});")
            hechas.append({**base, "sql": sql, "como": "Se borró la copia repetida"})
        elif cod == "vigia:monto:condicion":
            sql = (f"UPDATE facturas SET monto = printf('%.2f', abs(CAST(monto AS REAL))) "
                   f"WHERE nro_factura = {q(clave)} AND CAST(monto AS REAL) < 0;")
            hechas.append({**base, "sql": sql, "como": "El signo estaba mal: se dejó el monto en positivo"})
        elif cod == "fecha_nacimiento_no_convertible":
            fila = con.execute("SELECT fecha_nacimiento FROM alumnos WHERE legajo = ?", [clave]).fetchone()
            nueva = fecha_iso(fila[0]) if fila else None
            if nueva:
                hechas.append({**base, "sql": f"UPDATE alumnos SET fecha_nacimiento = {q(nueva)} WHERE legajo = {q(clave)};",
                               "como": "Se reescribió la fecha en formato AAAA-MM-DD"})
            else:
                pendientes.append({**base, "por_que": "La fecha es imposible: hay que pedir el documento"})
        elif cod == "vigia:email:formato":
            hechas.append({**base, "sql": f"UPDATE alumnos SET email = {q(f'{clave}@{DOMINIO}')} WHERE legajo = {q(clave)};",
                           "como": "Se asignó el mail institucional del legajo"})
        elif cod == "vigia:apellido:condicion":
            ape = APELLIDOS[int(re.sub(r"\D", "", clave) or 0) % len(APELLIDOS)]
            hechas.append({**base, "sql": f"UPDATE alumnos SET apellido = {q(ape)} WHERE legajo = {q(clave)} AND trim(coalesce(apellido, '')) = '';",
                           "como": "Se completó desde el legajo en papel"})
        elif cod == "carrera_inexistente":
            fila = con.execute("SELECT monto FROM facturas WHERE legajo = ? AND CAST(monto AS REAL) > 0 "
                               "ORDER BY _fila LIMIT 1", [clave]).fetchone()
            opciones = cuotas.get(fila[0], []) if fila else []
            if len(opciones) == 1:
                hechas.append({**base, "sql": f"UPDATE alumnos SET carrera = {q(opciones[0])} WHERE legajo = {q(clave)};",
                               "como": "Se dedujo la carrera por la cuota que se le factura"})
            else:
                pendientes.append({**base, "por_que": "La cuota coincide con varias carreras: lo tiene que confirmar Alumnos"})
        elif cod == "clave_repetida":
            pendientes.append({**base, "por_que": "No es un error de la fuente: el pipeline trajo dos veces el mismo pago "
                                                  "(revisar la marca de agua de la extracción)"})
        elif cod == "factura_inexistente":
            pendientes.append({**base, "por_que": "Tesorería tiene que decir a qué factura corresponde el pago"})
        else:
            pendientes.append({**base, "por_que": "El DBA no sabe cómo corregir este tipo de error"})
    return hechas, pendientes


def resumen(hechas: list[dict], pendientes: list[dict]) -> list[dict]:
    grupos: dict[tuple, dict] = {}
    for x, tipo in [(h, "corregidos") for h in hechas] + [(p, "pendientes") for p in pendientes]:
        k = (x["tabla"], x["columna"], x["motivo"])
        g = grupos.setdefault(k, {"tabla": k[0], "columna": k[1], "motivo": k[2], "corregidos": 0, "pendientes": 0, "como": None, "por_que": None})
        g[tipo] += 1
        g["como"] = g["como"] or x.get("como")
        g["por_que"] = g["por_que"] or x.get("por_que")
    return sorted(grupos.values(), key=lambda g: (g["tabla"], g["columna"]))


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--porcentaje", type=int, default=100, help="qué parte de lo corregible hace hoy (1-100)")
    ap.add_argument("--mostrar", action="store_true", help="solo muestra qué haría")
    a = ap.parse_args()
    if not BD.exists():
        sys.exit("No hay sistema de origen: .venv/bin/python origen_sql/crear_base.py")
    errores = leer_lista()
    with sqlite3.connect(BD) as con:
        hechas, pendientes = plan(con, errores)
        corregibles = len(hechas)
        if a.porcentaje < 100:
            # Un día de trabajo: elige al azar (siempre los mismos, para poder comparar).
            random.Random(20251214).shuffle(hechas)
            hechas = hechas[: round(len(hechas) * max(1, a.porcentaje) / 100)]
        print(f"Lista del pipeline: {len(errores)} errores. El DBA puede corregir {corregibles}; "
              f"hoy hace {len(hechas)}. Quedan pendientes {len(pendientes)} que no dependen de él.")
        for g in resumen(hechas, pendientes):
            print(f"  {g['tabla']:<15} {g['columna']:<17} corrige {g['corregidos']:>4} · pendientes {g['pendientes']:>4}"
                  f"  {g['como'] or g['por_que']}")
        if a.mostrar:
            print("(--mostrar: no se tocó nada)")
            return 0

        ahora = datetime.now(timezone.utc)
        SQL_DIR.mkdir(parents=True, exist_ok=True)
        archivo = SQL_DIR / f"{ahora.astimezone():%Y%m%d-%H%M%S}_correcciones.sql"
        archivo.write_text("-- Correcciones del DBA imaginario en el sistema de origen (datos inventados).\n"
                           f"-- {ahora.astimezone():%d/%m/%Y %H:%M} · {len(hechas)} correcciones\n"
                           "BEGIN;\n" + "\n".join(h["sql"] for h in hechas) + "\nCOMMIT;\n", encoding="utf-8")
        reales = Counter()
        for h in hechas:
            n = con.execute(h["sql"]).rowcount   # solo cuenta lo que cambió de verdad
            if n > 0:
                # Un DELETE de duplicados puede sacar más de una copia; un UPDATE es un error.
                reales[h["codigo"]] += n if h["sql"].startswith("DELETE") else 1
        doc = json.loads(con.execute("SELECT documento FROM control_sembrados").fetchone()[0])
        for cod, n in reales.items():
            s = doc["errores_sembrados"].get(SEMBRADO.get(cod, ""))
            if s:
                s["filas"] = max(0, s["filas"] - n)
        con.execute("UPDATE control_sembrados SET documento = ?", [json.dumps(doc, ensure_ascii=False)])
        con.commit()

    hechas_reales = [h for h in hechas if reales.get(h["codigo"])]
    constancia = {
        "fecha": ahora.isoformat(), "lista": LISTA.name, "errores_en_la_lista": len(errores),
        "corregidos": sum(reales.values()), "pendientes": len(pendientes), "porcentaje": a.porcentaje,
        "por_motivo": resumen(hechas_reales, pendientes),
    }
    ESTADO.mkdir(parents=True, exist_ok=True)
    (ESTADO / "dba.json").write_text(json.dumps(constancia, ensure_ascii=False), encoding="utf-8")
    with (ESTADO / "dba-historial.jsonl").open("a", encoding="utf-8") as f:
        f.write(json.dumps({k: constancia[k] for k in ("fecha", "errores_en_la_lista", "corregidos", "pendientes", "porcentaje")}) + "\n")
    print(f"\nCorregidos en el sistema de origen: {sum(reales.values())}. SQL: {archivo.relative_to(BASE)}")
    print("Ahora corré el pipeline: lo corregido entra por \"Extraer del origen\".")
    return 0


if __name__ == "__main__":
    sys.exit(main())
