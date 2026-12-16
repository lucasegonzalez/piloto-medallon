#!/usr/bin/env python3
"""¿Dónde estoy? Muestra en qué quedó cada paso del circuito y cuál es el próximo.

No corre nada ni cambia nada: solo mira fechas y resultados que dejan los pasos.

    .venv/bin/python estado.py

Para cada paso dice si está al día (✓), si quedó viejo o falló (✗) o si
todavía no se puede saber (·). Al final, el PRÓXIMO PASO con el comando exacto.

Un paso queda viejo cuando algo anterior cambió después de que corrió. Por
ejemplo: cambiaste una regla en Vigía después de la última corrida de plata.

De dónde saca cada dato:
- Glosario: glosario.json de Vigía (solo la fecha) y gobierno/metricas_oro.json.
- Oro: la tabla oro.oro_metrica_deuda_vencida y las pruebas de oro de dbt.
- Reglas: metadatos.json de Vigía (solo la fecha del archivo),
  gobierno/reglas_plata.json y la constancia de la última lectura.
- Bronce, plata y validación: lakehouse/_estado/*.json (cada script deja
  constancia al terminar).
- dbt: la tabla calidad.calidad_corrida y target/run_results.json.
- Excel: la fecha de gobierno/exportes/consulta5_calidad.xlsx.
- Carga en Vigía: calidad.json de Vigía (solo la fecha de importación) y, si
  Vigía está prendido, cuántos hallazgos hay por decidir.
- Airflow: lakehouse/_estado/airflow.json (lo deja la última tarea del DAG).
"""
from __future__ import annotations

import json
import os
import re
import sys
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

BASE = Path(__file__).resolve().parent
sys.path.insert(0, str(BASE / "gobierno"))
from generar_dbt import REGLAS, SALIDA as MACRO, huella  # noqa: E402

ORIGEN = BASE / "origen"
ESTADO = BASE / "lakehouse" / "_estado"
DUCKDB = BASE / "piloto_medallon.duckdb"
RESULTADOS_DBT = BASE / "target" / "run_results.json"
MANIFIESTO_DBT = BASE / "target" / "manifest.json"
EXCEL = BASE / "gobierno" / "exportes" / "consulta5_calidad.xlsx"
VIGIA_PRIVADO = Path(os.environ.get("VIGIA_PRIVADO",
                                    Path.home() / "Developer" / "vigia-prueba" / "privado")).expanduser()
VIGIA_URL = os.environ.get("VIGIA_URL", "http://localhost:4180")
PY = ".venv/bin/python"

OK, MAL, NADA = "✓", "✗", "·"


# ---------- utilidades ----------

def fecha_archivo(p: Path) -> datetime | None:
    return datetime.fromtimestamp(p.stat().st_mtime, timezone.utc) if p.exists() else None


def fecha_iso(texto: str | None) -> datetime | None:
    if not texto:
        return None
    try:
        f = datetime.fromisoformat(texto.replace("Z", "+00:00"))
    except ValueError:
        return None
    return f if f.tzinfo else f.astimezone()


def leer_json(p: Path) -> dict | None:
    try:
        return json.loads(p.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None


def corto(f: datetime | None) -> str:
    return f.astimezone().strftime("%d/%m %H:%M") if f else "nunca"


def despues(a: datetime | None, b: datetime | None) -> bool:
    """¿a es posterior (o igual) a b? Si falta b, no hay nada contra qué comparar."""
    return a is not None and (b is None or a >= b)


class Pasos:
    def __init__(self) -> None:
        self.filas: list[tuple[str, str, str]] = []
        self.proximo: tuple[str, str] | None = None

    def agregar(self, marca: str, nombre: str, detalle: str, comando: str | None = None) -> None:
        self.filas.append((marca, nombre, detalle))
        if marca == MAL and comando and self.proximo is None:
            self.proximo = (nombre, comando)


# ---------- cada paso ----------

def paso_reglas(p: Pasos) -> datetime | None:
    reglas = leer_json(REGLAS)
    # Última lectura: la constancia de leer_reglas.py (o, si no está, la fecha del JSON).
    constancia = leer_json(ESTADO / "leer_reglas.json") or {}
    leidas = fecha_iso(constancia.get("fecha")) or (fecha_iso(reglas.get("leido")) if reglas else None)
    n = sum(len(x) for v in (reglas or {}).get("vistas", {}).values() for x in v["columnas"].values())
    en_vigia = fecha_archivo(VIGIA_PRIVADO / "metadatos.json")
    comando = f"{PY} gobierno/leer_reglas.py"
    if not reglas:
        p.agregar(MAL, "Reglas de Vigía", "todavía no se leyeron", comando)
    elif en_vigia and en_vigia > leidas:
        p.agregar(MAL, "Reglas de Vigía", f"cambiaron en Vigía el {corto(en_vigia)}, "
                  f"se leyeron el {corto(leidas)}", comando)
    elif MACRO.is_file() and huella(REGLAS) not in MACRO.read_text(encoding="utf-8"):
        p.agregar(MAL, "Reglas de Vigía", "dbt tiene otra versión de las reglas",
                  f"{PY} gobierno/generar_dbt.py")
    else:
        extra = "" if en_vigia else " (no encontré la carpeta de Vigía: no comparo)"
        p.agregar(OK, "Reglas de Vigía", f"{n} reglas, leídas el {corto(leidas)}{extra}")
    return leidas


def paso_glosario(p: Pasos) -> None:
    metricas = leer_json(BASE / "gobierno" / "metricas_oro.json")
    constancia = leer_json(ESTADO / "leer_glosario.json") or {}
    leido = fecha_iso(constancia.get("fecha")) or (fecha_iso(metricas.get("leido")) if metricas else None)
    en_vigia = fecha_archivo(VIGIA_PRIVADO / "glosario.json")
    comando = f"{PY} gobierno/leer_glosario.py"
    if not metricas:
        p.agregar(MAL, "Glosario de Vigía", "todavía no se leyó", comando)
    elif en_vigia and en_vigia > leido:
        p.agregar(MAL, "Glosario de Vigía", f"cambió en Vigía el {corto(en_vigia)}, "
                  f"se leyó el {corto(leido)}", comando)
    else:
        m = metricas["metricas"]
        acordadas = sum(1 for x in m.values() if x.get("estado") == "acordado")
        p.agregar(OK, "Glosario de Vigía", f"{len(m)} métrica(s), {acordadas} acordada(s), "
                  f"leído el {corto(leido)}")


def paso_bronce(p: Pasos) -> datetime | None:
    csvs = sorted(ORIGEN.glob("*.csv"))
    if not csvs:
        p.agregar(MAL, "Bronce", "no hay CSV en origen/", f"{PY} generar_datos.py")
        return None
    ultimo_csv = max(fecha_archivo(c) for c in csvs)
    corrida = leer_json(ESTADO / "bronce.json")
    fecha = fecha_iso(corrida.get("fecha")) if corrida else None
    comando = f"{PY} spark/bronce.py"
    if not despues(fecha, ultimo_csv):
        motivo = "nunca corrió" if not fecha else f"hay CSV del {corto(ultimo_csv)}, más nuevos"
        p.agregar(MAL, "Bronce", motivo, comando)
    else:
        p.agregar(OK, "Bronce", f"{corto(fecha)}: {corrida['archivos']} archivos, "
                  f"{corrida['cargados']} nuevos en esa corrida")
    return fecha


def paso_plata(p: Pasos, bronce: datetime | None) -> datetime | None:
    corrida = leer_json(ESTADO / "plata.json")
    fecha = fecha_iso(corrida.get("fecha")) if corrida else None
    comando = f"{PY} spark/plata.py && {PY} spark/validar_plata.py"
    if not fecha:
        p.agregar(MAL, "Plata y cuarentena", "nunca corrió", comando)
        return None
    if not despues(fecha, bronce):
        p.agregar(MAL, "Plata y cuarentena", f"bronce cambió después ({corto(bronce)})", comando)
        return fecha
    if corrida.get("huella_reglas") != huella_actual():
        p.agregar(MAL, "Plata y cuarentena", "corrió con otras reglas: las de Vigía cambiaron", comando)
        return fecha
    val = leer_json(ESTADO / "validar_plata.json")
    fval = fecha_iso(val.get("fecha")) if val else None
    if not despues(fval, fecha):
        p.agregar(MAL, "Plata y cuarentena", f"{corto(fecha)}, falta validar",
                  f"{PY} spark/validar_plata.py")
    elif not val.get("ok"):
        p.agregar(MAL, "Plata y cuarentena", f"la validación falló ({val.get('fallas')} controles)",
                  f"{PY} spark/validar_plata.py  (y leé qué control falló)")
    else:
        p.agregar(OK, "Plata y cuarentena", f"{corto(fecha)}, validada: todo coincide")
    return fecha


def medicion_glosario() -> str | None:
    """Huella del glosario con el que dbt calculó oro por última vez."""
    if not DUCKDB.exists():
        return None
    try:
        import duckdb
        con = duckdb.connect(str(DUCKDB), read_only=True)
        try:
            (h,) = con.execute("select huella_glosario from oro.oro_metrica_deuda_vencida").fetchone()
        finally:
            con.close()
    except duckdb.Error:   # sin oro todavía: el paso 7 lo informa
        return None
    return h


def huella_actual() -> str | None:
    return huella(REGLAS) if REGLAS.is_file() else None


def medicion_dbt() -> tuple[datetime | None, str | None]:
    if not DUCKDB.exists():
        return None, None
    try:
        import duckdb
        con = duckdb.connect(str(DUCKDB), read_only=True)
        try:
            f, h = con.execute("select medido_en, huella_reglas from calidad.calidad_corrida").fetchone()
        finally:
            con.close()
    except duckdb.Error:  # tabla inexistente o base en uso: el paso 6 lo informa
        return None, None
    return (f if f.tzinfo else f.astimezone()), h


def nombre_prueba(uid: str, nodos: dict) -> str:
    """Nombre legible de una prueba de dbt."""
    nodo = nodos.get(uid, {})
    meta = nodo.get("test_metadata") or {}
    kw = meta.get("kwargs", {})
    # La tabla probada está en kwargs["model"]: "... source('plata', 'plata_facturas') ...".
    probada = re.findall(r"'([^']+)'", str(kw.get("model", "")))
    tabla = probada[-1] if probada else (nodo.get("depends_on", {}).get("nodes") or [""])[-1].split(".")[-1]
    col = kw.get("column_name", "")
    if meta.get("name") == "unique":
        return f"{tabla}.{col} repetido"
    if meta.get("name") == "not_null":
        return f"{tabla}.{col} vacío"
    if meta.get("name") == "relationships":
        destino = re.findall(r"'([^']+)'", str(kw.get("to", "")))
        return f"{tabla}.{col} sin su fila en {destino[-1] if destino else '?'}"
    return {"vigia_contrato_plata": "plata no cumple alguna regla de Vigía",
            "vigia_umbral_entrada": "lo que llega está debajo del umbral de alguna regla",
            "vigia_reconciliacion": "Spark y dbt no cuentan lo mismo"}.get(
        uid.split(".")[2] if uid.count(".") >= 2 else uid, uid)


def paso_dbt(p: Pasos, plata: datetime | None) -> tuple[datetime | None, list[str]]:
    medido, huella_dbt = medicion_dbt()
    avisos: list[str] = []
    if not medido:
        p.agregar(MAL, "dbt: medir", "todavía no midió", ".venv/bin/dbt run")
        p.agregar(NADA, "dbt: probar", "después de medir")
        return None, avisos
    if not despues(medido, plata):
        p.agregar(MAL, "dbt: medir", f"{corto(medido)}, plata cambió después", ".venv/bin/dbt run")
    elif huella_dbt != huella_actual():
        p.agregar(MAL, "dbt: medir", f"{corto(medido)}, midió con otras reglas", ".venv/bin/dbt run")
    else:
        mg = (leer_json(BASE / "gobierno" / "metricas_oro.json") or {}).get("huella")
        hecho = medicion_glosario()
        if mg and hecho and hecho != mg:
            p.agregar(MAL, "dbt: medir", f"{corto(medido)}, el glosario cambió después", ".venv/bin/dbt run")
        else:
            p.agregar(OK, "dbt: medir", corto(medido))

    res = leer_json(RESULTADOS_DBT)
    es_test = res and res.get("args", {}).get("which") in ("test", "build")
    fecha = fecha_iso(res.get("metadata", {}).get("generated_at")) if res else None
    if not es_test or not despues(fecha, medido):
        p.agregar(MAL, "dbt: probar", "falta correr las pruebas después de medir", ".venv/bin/dbt test")
        return medido, avisos
    nodos = (leer_json(MANIFIESTO_DBT) or {}).get("nodes", {})
    cuenta: dict[str, int] = {}
    frenan = []
    for r in res["results"]:
        cuenta[r["status"]] = cuenta.get(r["status"], 0) + 1
        if r["status"] == "warn":
            avisos.append(f"{r.get('failures', '?'):>6}  {nombre_prueba(r['unique_id'], nodos)}")
        elif r["status"] in ("fail", "error"):
            frenan.append(nombre_prueba(r["unique_id"], nodos))
    resumen = " · ".join(f"{k} {v}" for k, v in sorted(cuenta.items()))
    if frenan:
        p.agregar(MAL, "dbt: probar", f"{resumen}. Frenan: {'; '.join(frenan)}",
                  ".venv/bin/dbt test --store-failures  (y mirá qué filas fallan)")
    else:
        p.agregar(OK, "dbt: probar", f"{corto(fecha)}: {resumen}")
    return medido, avisos


def pesos(v) -> str:
    return "$ " + f"{float(v):,.0f}".replace(",", ".")


def paso_oro(p: Pasos, medido: datetime | None) -> None:
    if medido is None:
        p.agregar(NADA, "Oro: métrica", "después de medir con dbt")
        return
    try:
        import duckdb
        con = duckdb.connect(str(DUCKDB), read_only=True)
        try:
            fila = con.execute("""select fecha_corte, deuda_vencida_total, alumnos_con_deuda,
                                         alumnos_validados, deuda_fuera_de_la_metrica, estado_en_glosario
                                  from oro.oro_metrica_deuda_vencida""").fetchone()
        finally:
            con.close()
    except duckdb.Error as e:
        motivo = "la base está en uso por otro proceso" if "lock" in str(e).lower() else "no está la tabla de oro"
        p.agregar(MAL, "Oro: métrica", f"{motivo} ({type(e).__name__})", ".venv/bin/dbt run")
        return
    corte, total, con_deuda, alumnos, fuera, estado = fila
    numero = (f"deuda vencida al {corte:%d/%m/%Y}: {pesos(total)} en {con_deuda} de {alumnos} "
              f"alumnos (+ {pesos(fuera)} fuera de la métrica)")
    sys.path.insert(0, str(BASE / "gobierno"))
    import certificacion   # la misma regla que usa publicar_oro.py
    cert = certificacion.evaluar(estado, leer_json(RESULTADOS_DBT))
    if cert["certificada"]:
        p.agregar(OK, "Oro: métrica", f"CERTIFICADA. {numero}")
    elif estado != "acordado":
        p.agregar(MAL, "Oro: métrica", f"{numero}. NO certificada: {cert['motivo']}",
                  f"acordala en Vigía ({VIGIA_URL}/glosario) y corré {PY} pipeline.py")
    elif "falta correr" in cert["motivo"]:
        p.agregar(MAL, "Oro: métrica", f"{numero}. Falta probarla", ".venv/bin/dbt test")
    else:
        p.agregar(MAL, "Oro: métrica", f"{numero}. NO certificada: {cert['motivo']}",
                  ".venv/bin/dbt test --select oro  (y leé qué prueba falla)")


def paso_excel(p: Pasos, medido: datetime | None) -> datetime | None:
    fecha = fecha_archivo(EXCEL)
    if medido is None:
        p.agregar(NADA, "Excel para Vigía", "después de medir con dbt")
    elif not despues(fecha, medido):
        p.agregar(MAL, "Excel para Vigía", "más viejo que la última medición" if fecha else "no existe",
                  f"{PY} gobierno/exportar_calidad.py")
    else:
        p.agregar(OK, "Excel para Vigía", f"{corto(fecha)}: {EXCEL.relative_to(BASE)}")
    return fecha


def paso_vigia(p: Pasos, excel: datetime | None) -> None:
    calidad = leer_json(VIGIA_PRIVADO / "calidad.json")
    cargado = fecha_iso(calidad.get("importado")) if calidad else None
    if excel is None:
        p.agregar(NADA, "Cargado en Vigía", "después de exportar el Excel")
    elif not (VIGIA_PRIVADO / "metadatos.json").exists():
        p.agregar(NADA, "Cargado en Vigía", "no encontré la carpeta de Vigía: no puedo saberlo")
    elif not despues(cargado, excel):
        p.agregar(MAL, "Cargado en Vigía", "el Excel es más nuevo que lo cargado",
                  f"en Vigía ({VIGIA_URL}): \"Cargar archivo\" y elegí {EXCEL.relative_to(BASE)}")
    else:
        p.agregar(OK, "Cargado en Vigía", f"{corto(cargado)}")


def ultima_corrida_airflow() -> str | None:
    """Cómo terminó la última corrida del DAG (si alguna vez se corrió con Airflow)."""
    corrida = leer_json(ESTADO / "airflow.json")
    if not corrida:
        return None
    cuando = corto(fecha_iso(corrida.get("fecha")))
    if corrida.get("ok"):
        return f"Última corrida en Airflow: {cuando}, todas las tareas bien."
    return f"Última corrida en Airflow: {cuando}, falló: {', '.join(corrida.get('fallas') or [])}."


def ultimo_dba() -> str | None:
    """Lo último que corrigió el DBA imaginario en el sistema de origen."""
    d = leer_json(ESTADO / "dba.json")
    if not d:
        return None
    linea = (f"Último trabajo del DBA: {corto(fecha_iso(d.get('fecha')))}, corrigió {d.get('corregidos')} "
             f"de {d.get('errores_en_la_lista')}; {d.get('pendientes')} dependen de otras áreas.")
    extraido = leer_json(ESTADO / "extraer_origen.json")
    if not extraido or not despues(fecha_iso(extraido.get("fecha")), fecha_iso(d.get("fecha"))):
        linea += "\n  Falta correr el pipeline para que entren sus correcciones."
    return linea


def ingesta_y_frescura() -> str | None:
    """Marca de agua de los pagos y frescura del origen según dbt (si ya corrieron)."""
    lineas = []
    marca = (leer_json(ESTADO / "marca_de_agua.json") or {}).get("pagos")
    if marca:
        lineas.append(f"Ingesta incremental de pagos: marca de agua {corto(fecha_iso(marca.get('marca')))}; "
                      f"última extracción trajo {marca.get('nuevos')} nuevos "
                      f"({marca.get('descartados_por_solape')} ya habían entrado).")
    fresc = leer_json(BASE / "target" / "frescura" / "sources.json")
    if fresc:
        viejas = [r["unique_id"].split(".")[-1] for r in fresc.get("results", [])
                  if str(r.get("status", "")).lower() != "pass"]
        lineas.append("Frescura del origen: " + (f"vieja en {', '.join(viejas)} (dbt source freshness)."
                                                 if viejas else "al día."))
    return "\n".join(lineas) or None


def seguridad() -> str | None:
    """Clasificación leída de Vigía y resultado de la última revisión de seguridad."""
    lineas = []
    c = leer_json(ESTADO / "leer_clasificacion.json")
    if c:
        lineas.append(f"Clasificación de Vigía: {c.get('clasificadas_en_vigia', 0)} columnas clasificadas"
                      + (f"; {c['sin_clasificar']} sin clasificar (se tratan por el nombre: clasificalas en Vigía)."
                         if c.get("sin_clasificar") else "."))
    r = leer_json(ESTADO / "revisar_seguridad.json")
    if r:
        lineas.append(f"Seguridad: se publica el rol {r.get('rol_publicado')}; "
                      + ("sin hallazgos" if not r.get("fallas") else f"{r['fallas']} control(es) FALLARON")
                      + (f", {r['avisos']} aviso(s)" if r.get("avisos") else "") + " (gobierno/revisar_seguridad.py).")
    return "\n".join(lineas) or None


def perfil() -> str | None:
    p = leer_json(ESTADO / "perfil_datos.json")
    if not p:
        return None
    return (f"Perfil de los datos: {p.get('columnas')} columnas; "
            + (f"{p['cambios']} cambiaron mucho respecto de la corrida anterior (mirá el Circuito)."
               if p.get("cambios") else "sin cambios grandes."))


def conocimiento() -> str | None:
    c = leer_json(ESTADO / "base_conocimiento.json")
    if not c:
        return None
    falla = any(x.get("estado") == "fail" for x in c.get("controles", []))
    return (f"Base de conocimiento: {c.get('registros')} registros ({c.get('entidades')} entidades, "
            f"{c.get('relaciones')} relaciones); ontología " + ("con PROBLEMAS" if falla else "consistente")
            + " (gobierno/exportes/conocimiento.jsonl).")


def linea_publicacion() -> str | None:
    import csv
    archivo = BASE / "publicado" / "_estado_publicacion.csv"
    if not archivo.is_file():
        return None
    with archivo.open(encoding="utf-8", newline="") as f:
        e = next(csv.DictReader(f), {})
    if e.get("certificada") == "si":
        return f"Tablero: publicado el dato certificado del {e.get('dato_certificado_al', '')[:16]}."
    return (f"Tablero: la última corrida NO se publicó ({e.get('motivo', '')}). "
            f"Sigue el dato certificado del {(e.get('dato_certificado_al') or 'ninguno')[:16]}.")


def linea_avisos() -> str | None:
    paso = leer_json(ESTADO / "avisos.json")
    if not paso:
        return None
    n = paso.get("borradores", 0)
    return (f"Avisos: {n} borrador(es) para revisar en comunicaciones/{paso.get('carpeta')}/LEEME.md"
            if n else "Avisos: nada nuevo para avisar.")


def hallazgos_en_vigia() -> str:
    try:
        with urllib.request.urlopen(f"{VIGIA_URL}/api/mejoras", timeout=2) as r:
            datos = json.loads(r.read().decode("utf-8"))
    except (OSError, ValueError) as e:   # URLError es un OSError; ValueError si no es JSON
        return f"Vigía no responde en {VIGIA_URL} (¿está apagado?): {type(e).__name__}."
    lista = datos if isinstance(datos, list) else datos.get("mejoras", [])
    pendientes = [m for m in lista if m.get("estado") == "propuesta"]
    if not pendientes:
        return "En Vigía no hay hallazgos por decidir."
    altas = sum(1 for m in pendientes if m.get("severidad") == "alta")
    return (f"En Vigía hay {len(pendientes)} hallazgos por decidir ({altas} de severidad alta): "
            f"{VIGIA_URL}/mejoras")


# ---------- principal ----------

def main() -> int:
    p = Pasos()
    paso_reglas(p)
    paso_glosario(p)
    bronce = paso_bronce(p)
    plata = paso_plata(p, bronce)
    medido, avisos = paso_dbt(p, plata)
    paso_oro(p, medido)
    excel = paso_excel(p, medido)
    paso_vigia(p, excel)

    print(f"Estado del piloto · {datetime.now():%d/%m/%Y %H:%M}\n")
    for i, (marca, nombre, detalle) in enumerate(p.filas, 1):
        print(f"  {marca} {i}. {nombre:<20} {detalle}")

    if avisos:
        print("\nAvisos de dbt (no frenan; hoy no llegan a Vigía):")
        print("\n".join(f"  {a}" for a in avisos))

    print("\n" + hallazgos_en_vigia())
    airflow = ultima_corrida_airflow()
    if airflow:
        print(airflow)
    dba = ultimo_dba()
    if dba:
        print(dba)
    ingesta = ingesta_y_frescura()
    if ingesta:
        print(ingesta)
    seg = seguridad()
    if seg:
        print(seg)
    per = perfil()
    if per:
        print(per)
    con = conocimiento()
    if con:
        print(con)
    for linea in (linea_publicacion(), linea_avisos()):
        if linea:
            print(linea)

    print()
    if p.proximo:
        nombre, comando = p.proximo
        print(f"PRÓXIMO PASO ({nombre}):\n  {comando}")
        if nombre != "Cargado en Vigía":  # cargar en Vigía es tuyo: pipeline.py no lo hace
            print("  (o todo junto, en orden: .venv/bin/python pipeline.py"
                  " o .venv/bin/python airflow_local.py correr)")
        return 1
    print("Todo al día. Lo próximo es decidir los hallazgos en Vigía o seguir con la etapa siguiente.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
