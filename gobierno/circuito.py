"""Registro del circuito: qué paso corrió, cuándo, cómo terminó y qué expectativas fallaron.

Escribe dos archivos en lakehouse/_estado/:

- circuito.json: la foto de la corrida actual (o la última). Se reescribe entero
  en cada cambio: al empezar y al terminar cada paso.
- circuito-historial.jsonl: una línea por corrida terminada. Solo se agrega.

Los escriben pipeline.py y el DAG de Airflow (los dos usan estas funciones). Los
leen la página Circuito de Vigía (con FARO_CIRCUITO apuntando a esta carpeta) y
el monitor de Claude Code.

Nunca hay valores de filas: solo nombres de pasos, tablas, columnas y reglas,
conteos, fechas y estados. Es lo mismo que ya puede ver Vigía.

Solo usa la biblioteca estándar: lo importan también procesos de Airflow, que
corren en otro entorno de Python.
"""
from __future__ import annotations

import json
import os
import re
import tempfile
import unicodedata
import sys
from datetime import datetime, timezone
from pathlib import Path

BASE = Path(__file__).resolve().parent.parent
ESTADO = BASE / "lakehouse" / "_estado"
ACTUAL = ESTADO / "circuito.json"
HISTORIAL = ESTADO / "circuito-historial.jsonl"
RESULTADOS_DBT = BASE / "target" / "run_results.json"
MANIFIESTO_DBT = BASE / "target" / "manifest.json"
# dbt source freshness escribe en su propia carpeta para no pisar run_results.json de dbt test.
FRESCURA_DBT = BASE / "target" / "frescura" / "sources.json"

# Qué es cada paso, para quien mira el circuito. La clave es el id del paso
# (id_de(nombre) de PASOS en pipeline.py). Un paso nuevo sin entrada acá
# aparece igual, con su nombre y sin nota.
QUE_ES = {
    "reglas_de_vigia": {
        "herramienta": "Vigía", "zona": "vigia",
        "que_hace": "Lee las reglas de calidad que decidió el área en Vigía (solo lectura).",
        "constancia": "leer_reglas",
        "si_falla": ["Revisá que exista la carpeta de Vigía (VIGIA_PRIVADO) y que Vigía haya guardado las reglas.",
                     "Corré solo este paso para ver el error: .venv/bin/python gobierno/leer_reglas.py"],
    },
    "glosario_de_vigia": {
        "herramienta": "Vigía", "zona": "vigia",
        "que_hace": "Lee la definición de las métricas acordadas en el glosario de Vigía.",
        "constancia": "leer_glosario",
        "si_falla": ["Revisá que la métrica esté acordada en el glosario de Vigía.",
                     "Corré solo este paso para ver el error: .venv/bin/python gobierno/leer_glosario.py"],
    },
    "extraer_del_origen": {
        "herramienta": "SQLite (origen)", "zona": "origen",
        "que_hace": "Saca los CSV del sistema de origen, como el export nocturno de un sistema real. Lo que corrigió el DBA entra por acá.",
        "constancia": "extraer_origen",
        "si_falla": ["Revisá que exista origen_sql/sistema_origen.sqlite (origen_sql/crear_base.py).",
                     "Corré solo este paso para ver el error: .venv/bin/python origen_sql/extraer.py"],
    },
    "bronce": {
        "herramienta": "Spark + Delta", "zona": "bronce",
        "que_hace": "Copia tal cual lo que llegó de origen, con fecha y archivo. Nunca pisa nada.",
        "constancia": "bronce",
        "si_falla": ["Revisá que estén los CSV en origen/.",
                     "Volvé a correrlo sin miedo: bronce reconoce cada archivo por su huella y no lo carga dos veces."],
    },
    "plata": {
        "herramienta": "Spark + Delta", "zona": "plata",
        "que_hace": "Revisa cada fila con las reglas: lo correcto a plata, lo que falla a cuarentena con su motivo.",
        "constancia": "plata",
        "si_falla": ["Mirá el error en la terminal o en el Log de Airflow: suele ser una regla nueva que no se puede traducir.",
                     "Volvé a leer las reglas de Vigía: .venv/bin/python gobierno/leer_reglas.py"],
    },
    "validacion_de_plata": {
        "herramienta": "Spark", "zona": "plata",
        "que_hace": "Compuerta: no se perdió ninguna fila (bronce = plata + cuarentena) y la cuarentena tiene lo esperado.",
        "constancia": "validar_plata",
        "si_falla": ["No sigas a dbt: se perdió una fila o la cuarentena no tiene lo esperado.",
                     "Mirá qué control salió con ✗ en la salida de spark/validar_plata.py.",
                     "Si son pagos repetidos (duplicado_exacto o clave_repetida que no se esperaban): entró dos veces "
                     "un mismo pago por la ingesta incremental; ver docs/estandares.md, «Ingesta incremental»."],
    },
    "clasificacion_de_vigia": {
        "herramienta": "Python", "zona": "vigia",
        "que_hace": "Lee de Vigía qué columna es pública, interna, personal o sensible y arma una copia de oro por rol (qué ve cada uno).",
        "constancia": "leer_clasificacion",
        "si_falla": ["Leé el mensaje: suele ser gobierno/politica_acceso.yml mal escrito (un rol o un tratamiento que no existe).",
                     "Las columnas sin clasificar no frenan: se tratan por el nombre. Clasificalas en Vigía (Catálogo → columna).",
                     "Reintentá: .venv/bin/python gobierno/leer_clasificacion.py"],
    },
    "revision_de_seguridad": {
        "herramienta": "Python", "zona": "tablero",
        "que_hace": "Revisa que lo publicado no tenga datos personales ni sensibles y que el repositorio no tenga credenciales ni archivos de secretos.",
        "constancia": "revisar_seguridad",
        "si_falla": ["Mirá abajo qué control falló: si es lo publicado, no compartas publicado/ ni la carpeta de Drive hasta arreglarlo.",
                     "Si es una credencial en el repositorio: sacala, cambiala (ya hay que darla por expuesta) y no la vuelvas a escribir en un archivo versionado.",
                     "Reintentá: .venv/bin/python gobierno/revisar_seguridad.py"],
    },
    "perfil_de_los_datos": {
        "herramienta": "DuckDB", "zona": "dbt",
        "que_hace": "Mide cada columna de lo que llegó (nulos, distintos y, si no es personal, mínimo, máximo y promedio) y avisa si cambia mucho respecto de la corrida anterior.",
        "constancia": "perfil_datos",
        "si_falla": ["Un aviso no frena: mirá qué columna cambió y si tiene explicación (un mes nuevo, un cambio en el origen).",
                     "Si no la tiene, revisá la última carga de esa tabla en bronce y preguntale al DBA.",
                     "Los límites están en gobierno/monitoreo.yml (se cambian con una rama)."],
    },
    "avisos": {
        "herramienta": "Python", "zona": "tablero",
        "que_hace": "Arma borradores de mail (comunicaciones/) solo cuando pasa algo que pide una acción: métrica sin certificar, salto grande, registros para revisar por área.",
        "constancia": "avisos",
        "si_falla": ["Un fallo acá no cambia los datos: los avisos se pueden armar de nuevo.",
                     "Revisá gobierno/destinatarios.yml (YAML bien escrito, un área por línea).",
                     "Reintentá: .venv/bin/python gobierno/avisos.py"],
    },
    "base_de_conocimiento": {
        "herramienta": "Python", "zona": "vigia",
        "que_hace": "Controla la ontología (entidades, relaciones y dominios contra los datos y las pruebas de dbt) y arma la base de conocimiento para personas y máquinas.",
        "constancia": "base_conocimiento",
        "si_falla": ["Mirá qué no cierra: una tabla o columna que no existe, o una relación sin su prueba en models/fuentes.yml.",
                     "Corregí gobierno/ontologia.yml (o agregá la prueba en dbt) con una rama.",
                     "Reintentá: .venv/bin/python gobierno/base_conocimiento.py"],
    },
    "dbt_frescura_del_origen": {
        "herramienta": "dbt + DuckDB", "zona": "dbt",
        "que_hace": "Frescura: mira hace cuánto entró el último dato de cada fuente en bronce y avisa si el origen dejó de mandar.",
        "si_falla": ["Mirá abajo qué fuente está vieja y desde cuándo.",
                     "Si el origen dejó de mandar: .venv/bin/python origen_sql/simular_dia.py (en el piloto) o preguntá al DBA.",
                     "Los límites (aviso y error) están en models/fuentes.yml, en freshness."],
    },
    "dbt_medir_y_oro": {
        "herramienta": "dbt + DuckDB", "zona": "dbt",
        "que_hace": "Mide la calidad de lo que llega (entrada, calidad) y calcula la métrica certificada (oro).",
        "si_falla": ["Mirá qué modelo falló en la salida de dbt run.",
                     "Si cambió una regla: .venv/bin/python gobierno/generar_dbt.py y volvé a correr."],
    },
    "dbt_probar": {
        "herramienta": "dbt + DuckDB", "zona": "dbt",
        "que_hace": "Compuerta: pruebas de contrato, umbrales de Vigía, conservación y reconciliación.",
        "si_falla": ["Mirá abajo qué expectativa no se cumple, sobre qué tabla y columna.",
                     "Hasta que pase, la métrica de oro no está certificada."],
    },
    "excel_de_calidad": {
        "herramienta": "Python", "zona": "vuelta",
        "que_hace": "Arma la consulta 5 para cargar en Vigía y la lista de errores para el DBA (sin valores).",
        "constancia": "calidad_medida",
        "si_falla": ["Si dice que las reglas no coinciden: gobierno/generar_dbt.py, después dbt run y dbt test."],
    },
    "estructura_para_vigia": {
        "herramienta": "Python + DuckDB", "zona": "vuelta",
        "que_hace": "Arma las consultas 1, 2 y 3: tablas, columnas, dependencias y relaciones.",
    },
    "publicar_oro": {
        "herramienta": "DuckDB", "zona": "tablero",
        "que_hace": "Deja oro, en la versión del rol tablero (sin datos personales), en CSV para el tablero (publicado/ y, si se define PUBLICAR_EN, la carpeta de Drive). Solo oro, nunca bronce ni plata.",
        "constancia": "publicar_oro",
        "si_falla": ["Revisá que dbt run haya terminado bien (oro tiene que existir).",
                     "Si falla la copia a Drive, revisá la ruta de PUBLICAR_EN."],
    },
    "documentacion_de_dbt": {
        "herramienta": "dbt", "zona": "vuelta",
        "que_hace": "Genera la página web de dbt (linaje y pruebas) en target/docs.",
    },
}

# Pruebas propias (tests/*.sql): qué revisa cada una, en palabras.
PRUEBAS_PROPIAS = {
    "vigia_contrato_plata": "Plata tiene las columnas y los tipos que espera Vigía",
    "vigia_umbral_entrada": "Cada regla de Vigía llega al umbral que pidió el área",
    "vigia_reconciliacion": "Spark y dbt aplican las mismas reglas",
    "oro_conservacion_deuda": "La deuda de oro más lo excluido es toda la deuda vencida",
    "oro_metrica_acordada": "La métrica coincide con la definición del glosario",
    "oro_columnas_del_glosario": "Oro tiene las columnas que pide el glosario",
    "oro_salto_de_la_metrica": "La métrica certificada no salta más de un 30 % de una corrida a otra",
    "acceso_tablero_sin_datos_personales": "Lo que se publica para el tablero no tiene columnas personales ni sensibles",
}


def ahora() -> str:
    return datetime.now(timezone.utc).isoformat()


def id_de(nombre: str) -> str:
    """'Validación de plata' -> 'validacion_de_plata' (sin acentos: también es el id en Airflow)."""
    sin_acentos = unicodedata.normalize("NFKD", nombre).encode("ascii", "ignore").decode()
    return "_".join("".join(c if c.isalnum() else " " for c in sin_acentos.lower()).split())


def _leer(p: Path) -> dict | None:
    try:
        return json.loads(p.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None


def _escribir(datos: dict) -> None:
    """Escribe el archivo entero en uno temporal y lo cambia de lugar: quien lo lee
    nunca ve un archivo a medias."""
    ESTADO.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=ESTADO, prefix=".circuito-", suffix=".json")
    with os.fdopen(fd, "w", encoding="utf-8") as f:
        json.dump(datos, f, ensure_ascii=False, indent=1)
    os.replace(tmp, ACTUAL)


# --- log estructurado -----------------------------------------------------------
# Un archivo JSON Lines por corrida (lakehouse/_estado/logs/<corrida>.jsonl): una línea
# por evento, siempre con el id de la corrida, la hora, el nivel y el paso. Sirve para
# filtrar y contar (jq, DuckDB) en vez de leer salidas de consola. Nunca valores de filas.
# Se guardan las últimas LOGS_A_GUARDAR corridas. Ver docs/estandares.md.
LOGS = ESTADO / "logs"
LOGS_A_GUARDAR = int(os.environ.get("LOGS_A_GUARDAR", "30"))


def _log(datos: dict, evento: str, nivel: str = "info", **campos) -> None:
    try:
        corrida = datos["corrida"]["id"]
        LOGS.mkdir(parents=True, exist_ok=True)
        nombre = "".join(c if c.isalnum() or c in "-_." else "_" for c in corrida)
        with (LOGS / f"{nombre}.jsonl").open("a", encoding="utf-8") as f:
            f.write(json.dumps({"hora": ahora(), "nivel": nivel, "corrida": corrida,
                                "origen": datos["corrida"].get("origen"), "evento": evento,
                                **{k: v for k, v in campos.items() if v is not None}},
                               ensure_ascii=False, default=str) + "\n")
    except OSError as e:
        # El log nunca frena el pipeline, pero tampoco falla en silencio.
        print(f"[circuito] no pude escribir el log de la corrida: {e}", file=sys.stderr)


def _podar_logs() -> None:
    viejos = sorted(LOGS.glob("*.jsonl"), key=lambda f: f.stat().st_mtime)[:-LOGS_A_GUARDAR or None]
    for f in viejos:
        f.unlink(missing_ok=True)


def anotar(nombre: str, **datos) -> None:
    """Constancia de un paso (como entorno.anotar_paso, para scripts de gobierno/)."""
    ESTADO.mkdir(parents=True, exist_ok=True)
    (ESTADO / f"{nombre}.json").write_text(
        json.dumps({"fecha": ahora(), **datos}, ensure_ascii=False, default=str), encoding="utf-8")


def actual() -> dict | None:
    return _leer(ACTUAL)


# --- corrida -----------------------------------------------------------------

def iniciar_corrida(corrida_id: str, origen: str, pasos: list[tuple[str, list[str]]]) -> dict:
    """pasos: [(nombre, comando)] en orden."""
    datos = {
        "version": 1,
        "corrida": {"id": corrida_id, "origen": origen, "inicio": ahora(), "fin": None,
                    "estado": "corriendo"},
        "pasos": [{
            "id": id_de(nombre), "nombre": nombre,
            "herramienta": QUE_ES.get(id_de(nombre), {}).get("herramienta", ""),
            "zona": QUE_ES.get(id_de(nombre), {}).get("zona", ""),
            "que_hace": QUE_ES.get(id_de(nombre), {}).get("que_hace", ""),
            "si_falla": QUE_ES.get(id_de(nombre), {}).get("si_falla", []),
            "comando": " ".join(_corto(c) for c in cmd),
            "estado": "esperando", "inicio": None, "fin": None, "segundos": None,
            "motivo": None, "detalle": {},
        } for nombre, cmd in pasos],
        "expectativas": [],
        "cuarentena": [],
        # Lo último que hizo el DBA en el sistema de origen (solo conteos).
        "dba": _dba(),
    }
    _escribir(datos)
    _log(datos, "corrida_empieza", pasos=len(pasos))
    return datos


def _dba() -> dict | None:
    d = _leer(ESTADO / "dba.json")
    if not d:
        return None
    return {k: d.get(k) for k in ("fecha", "errores_en_la_lista", "corregidos", "pendientes", "por_motivo")}


def asegurar_corrida(corrida_id: str, origen: str, pasos: list[tuple[str, list[str]]]) -> dict:
    """Para Airflow: cada tarea es otro proceso. La primera que llega arma la corrida."""
    datos = actual()
    if datos and datos.get("corrida", {}).get("id") == corrida_id:
        return datos
    return iniciar_corrida(corrida_id, origen, pasos)


def _corto(c: str) -> str:
    p = Path(c)
    return f".venv/bin/{p.name}" if p.parent.name == "bin" and p.parent.parent.name == ".venv" else c


def _paso(datos: dict, paso_id: str) -> dict:
    for p in datos["pasos"]:
        if p["id"] == paso_id:
            return p
    raise KeyError(paso_id)


def empezar_paso(paso_id: str) -> None:
    datos = actual()
    if not datos:
        return
    p = _paso(datos, paso_id)
    p.update(estado="corriendo", inicio=ahora(), fin=None, segundos=None, motivo=None, detalle={})
    _escribir(datos)
    _log(datos, "paso_empieza", paso=paso_id, herramienta=p.get("herramienta"))


def terminar_paso(paso_id: str, ok: bool, motivo: str | None = None) -> None:
    datos = actual()
    if not datos:
        return
    p = _paso(datos, paso_id)
    fin = datetime.now(timezone.utc)
    p["fin"] = fin.isoformat()
    if p.get("inicio"):
        p["segundos"] = round((fin - datetime.fromisoformat(p["inicio"])).total_seconds(), 1)
    p["estado"] = "ok" if ok else "fallo"
    p["motivo"] = motivo
    p["detalle"] = _detalle(paso_id, p.get("inicio"))
    # Controles propios de un paso (contrato, volumen, seguridad): van a expectativas.
    controles = (p["detalle"] or {}).pop("controles", None)
    if controles is not None:
        datos["expectativas"] = [e for e in datos["expectativas"]
                                 if not (e["tipo"] == "control" and e.get("paso") == paso_id)]
        datos["expectativas"] += [{"columna": None, "filas": None, "severidad": "error", **c,
                                   "tipo": "control", "paso": paso_id,
                                   "cuando": c.get("cuando") or ahora()} for c in controles]
        if ok and any(c.get("estado") == "warn" for c in controles):
            p["estado"] = "aviso"
    if paso_id == "dbt_probar":
        datos["expectativas"] = [e for e in datos["expectativas"] if e["tipo"] != "prueba_dbt"]
        datos["expectativas"] += expectativas_dbt(p.get("inicio"))
        if ok and any(e["estado"] == "warn" for e in datos["expectativas"]):
            p["estado"] = "aviso"
    if paso_id == "dbt_frescura_del_origen":
        datos["expectativas"] = [e for e in datos["expectativas"] if e["tipo"] != "frescura"]
        datos["expectativas"] += expectativas_frescura(p.get("inicio"))
        if ok and any(e["estado"] == "warn" for e in datos["expectativas"] if e["tipo"] == "frescura"):
            p["estado"] = "aviso"
    if paso_id == "excel_de_calidad":
        medida = _constancia("calidad_medida", p.get("inicio")) or {}
        datos["expectativas"] = [e for e in datos["expectativas"] if e["tipo"] != "regla_vigia"]
        datos["expectativas"] += medida.get("reglas", [])
        datos["cuarentena"] = medida.get("errores_para_dba", [])
    if paso_id == "validacion_de_plata" and not datos["cuarentena"]:
        datos["cuarentena"] = (p["detalle"] or {}).get("cuarentena_por_motivo", [])
    _escribir(datos)
    _log(datos, "paso_termina", {"ok": "info", "aviso": "aviso"}.get(p["estado"], "error"),
         paso=paso_id, estado=p["estado"], segundos=p.get("segundos"), motivo=motivo,
         detalle=p["detalle"] or None)


def saltear_paso(paso_id: str, motivo: str, estado: str = "salteado",
                 solo_si_espera: bool = False) -> None:
    datos = actual()
    if not datos:
        return
    p = _paso(datos, paso_id)
    if solo_si_espera and p["estado"] != "esperando":
        return
    p.update(estado=estado, motivo=motivo)
    _escribir(datos)
    _log(datos, "paso_salteado", "aviso", paso=paso_id, estado=estado, motivo=motivo)


def cerrar_corrida() -> dict | None:
    """Pone el estado general y agrega una línea al historial."""
    datos = actual()
    if not datos:
        return None
    for p in datos["pasos"]:
        if p["estado"] in ("esperando", "corriendo"):
            p["estado"] = "no_corrio"
            p["motivo"] = p["motivo"] or "No llegó a correr: se frenó antes."
    fallas = [p["id"] for p in datos["pasos"] if p["estado"] == "fallo"]
    avisos = [p["id"] for p in datos["pasos"] if p["estado"] == "aviso"]
    c = datos["corrida"]
    c["fin"] = ahora()
    c["estado"] = "fallo" if fallas else ("aviso" if avisos else "ok")
    _escribir(datos)
    _log(datos, "corrida_termina", {"ok": "info", "aviso": "aviso"}.get(c["estado"], "error"),
         estado=c["estado"], fallas=fallas or None, avisos=avisos or None,
         expectativas_que_fallan=sum(1 for e in datos["expectativas"] if e["estado"] in ("fail", "error", "debajo")))
    _podar_logs()
    HISTORIAL.parent.mkdir(parents=True, exist_ok=True)
    with HISTORIAL.open("a", encoding="utf-8") as f:
        f.write(json.dumps({
            "id": c["id"], "origen": c["origen"], "inicio": c["inicio"], "fin": c["fin"],
            "estado": c["estado"], "fallas": fallas, "avisos": avisos,
            "expectativas_que_fallan": sum(1 for e in datos["expectativas"]
                                           if e["estado"] in ("fail", "error", "debajo")),
        }, ensure_ascii=False) + "\n")
    return datos


def diagnostico() -> str:
    """Dónde se rompió y qué hacer, para mostrar al final de una corrida en la terminal.
    Lo mismo que la página Circuito de Vigía, sin valores de filas."""
    datos = actual()
    if not datos:
        return ""
    lineas = []
    for p in datos["pasos"]:
        if p["estado"] != "fallo":
            continue
        cuando = datetime.fromisoformat(p["fin"]).astimezone().strftime("%d/%m %H:%M") if p.get("fin") else "sin terminar"
        lineas.append(f"Dónde se rompió: {p['nombre']} ({p['herramienta']}), {cuando}."
                      + (f" {p['motivo']}" if p.get("motivo") else ""))
        pasos = list(p.get("si_falla") or []) + ([f"Correlo de nuevo: {p['comando']}"] if p.get("comando") else [])
        lineas += [f"  {i}. {x}" for i, x in enumerate(pasos, 1)]
    frenan = [e for e in datos.get("expectativas", []) if e["estado"] in ("fail", "error", "debajo")]
    if frenan:
        lineas.append("Expectativas que no se cumplen:")
        for e in frenan[:8]:
            sobre = " · ".join(x for x in (e.get("sobre"), e.get("columna")) if x)
            lineas.append(f"  - {e.get('que_revisa') or e.get('nombre')} ({sobre}): {e.get('filas')} filas")
    if lineas:
        lineas.append("Para seguirlo con tu IA: en Vigía, Control → Circuito → \"Copiar para mi IA\"; "
                      "o pedile \"¿cómo venimos?\" (skill como-venimos).")
    return "\n".join(lineas)


# --- detalle de cada paso ------------------------------------------------------

def _constancia(nombre: str, desde: str | None) -> dict | None:
    """La constancia que dejó el script, solo si es de esta corrida (con 2 s de margen)."""
    d = _leer(ESTADO / f"{nombre}.json")
    if not d or not desde:
        return d
    try:
        fecha = datetime.fromisoformat(str(d.get("fecha", "")).replace("Z", "+00:00"))
        if fecha.tzinfo is None:
            fecha = fecha.astimezone()
        if (datetime.fromisoformat(desde) - fecha).total_seconds() > 2:
            return None
    except ValueError:
        return None
    return d


def _detalle(paso_id: str, desde: str | None) -> dict:
    nombre = QUE_ES.get(paso_id, {}).get("constancia")
    if nombre:
        d = dict(_constancia(nombre, desde) or {})
        d.pop("fecha", None)
        if nombre == "calidad_medida":   # va aparte, en expectativas y cuarentena
            return {"reglas": len(d.get("reglas", [])), "errores_para_dba": d.get("total_errores")}
        return d
    if paso_id == "dbt_medir_y_oro":
        return _resumen_dbt("run", desde)
    if paso_id == "dbt_probar":
        return _resumen_dbt("test", desde)
    if paso_id == "dbt_frescura_del_origen":
        cuenta: dict[str, int] = {}
        for e in expectativas_frescura(desde):
            cuenta[e["estado"]] = cuenta.get(e["estado"], 0) + 1
        return {"resultados": cuenta} if cuenta else {}
    return {}


def _anterior_a(generado: str | None, desde: str | None, archivo: str) -> bool:
    """True si un resultado de dbt es de antes del paso (o sea, viejo). Si alguna fecha no
    se entiende, se avisa y se toma el resultado como actual: mejor mostrarlo con aviso
    que esconderlo."""
    if not (generado and desde):
        return False
    try:
        return datetime.fromisoformat(generado.replace("Z", "+00:00")) < datetime.fromisoformat(desde)
    except ValueError as e:
        print(f"[circuito] no entiendo la fecha de {archivo} ({e}); lo tomo como actual", file=sys.stderr)
        return False


def _resultados_dbt(cual: str, desde: str | None) -> dict | None:
    r = _leer(RESULTADOS_DBT)
    if not r or r.get("args", {}).get("which") != cual:
        return None
    generado = r.get("metadata", {}).get("generated_at")
    if _anterior_a(generado, desde, "run_results.json"):
        return None
    return r


def _resumen_dbt(cual: str, desde: str | None) -> dict:
    r = _resultados_dbt(cual, desde)
    if not r:
        return {}
    cuenta: dict[str, int] = {}
    for x in r["results"]:
        cuenta[x["status"]] = cuenta.get(x["status"], 0) + 1
    return {"resultados": cuenta}


def expectativas_dbt(desde: str | None = None) -> list[dict]:
    """Cada prueba de dbt como una expectativa: qué revisa, sobre qué, cómo salió y
    cuántas filas no la cumplen. Nunca los valores."""
    r = _resultados_dbt("test", desde)
    if not r:
        return []
    nodos = (_leer(MANIFIESTO_DBT) or {}).get("nodes", {})
    fuentes = (_leer(MANIFIESTO_DBT) or {}).get("sources", {})
    cuando = r.get("metadata", {}).get("generated_at")
    salida = []
    for x in r["results"]:
        n = nodos.get(x["unique_id"], {})
        meta = n.get("test_metadata") or {}
        kw = meta.get("kwargs") or {}
        sobre = _sobre(n, nodos, fuentes)
        nombre = n.get("name") or x["unique_id"].split(".")[2]
        salida.append({
            "tipo": "prueba_dbt",
            "nombre": nombre,
            "que_revisa": _que_revisa(meta.get("name"), kw, nombre),
            "sobre": sobre,
            "columna": kw.get("column_name") or n.get("column_name"),
            "severidad": (n.get("config") or {}).get("severity", "error").lower(),
            "estado": x["status"],
            "filas": x.get("failures"),
            "mensaje": (x.get("message") or "")[:200] or None,
            "cuando": cuando,
        })
    orden = {"error": 0, "fail": 1, "warn": 2}
    salida.sort(key=lambda e: (orden.get(e["estado"], 3), e["nombre"]))
    return salida


def _duracion(segundos: float | None) -> str:
    if segundos is None:
        return "?"
    if segundos < 3600:
        return f"{segundos / 60:.0f} min"
    if segundos < 2 * 86400:
        return f"{segundos / 3600:.0f} h"
    return f"{segundos / 86400:.0f} días"


def expectativas_frescura(desde: str | None = None) -> list[dict]:
    """Cada fuente con frescura configurada como una expectativa: hace cuánto entró
    el último dato y contra qué límites. Solo fechas y estados, nunca valores."""
    r = _leer(FRESCURA_DBT)
    if not r:
        return []
    cuando = r.get("metadata", {}).get("generated_at")
    if _anterior_a(cuando, desde, "sources.json"):
        return []
    salida = []
    for x in r.get("results", []):
        partes = x.get("unique_id", "").split(".")   # source.proyecto.fuente.tabla
        crit = x.get("criteria") or {}
        periodo = {"minute": "min", "hour": "h", "day": "días"}
        limites = ", ".join(f"{nombre} a los {c['count']} {periodo.get(c['period'], c['period'])}"
                            for nombre, c in (("aviso", crit.get("warn_after")), ("error", crit.get("error_after")))
                            if c and c.get("count"))
        estado = {"runtime error": "error"}.get(x.get("status"), x.get("status"))
        salida.append({
            "tipo": "frescura",
            "nombre": f"frescura_{partes[-1]}" if partes else "frescura",
            "que_revisa": "Que el origen siga mandando datos nuevos (hace cuánto entró el último a bronce)",
            "sobre": ".".join(partes[-2:]) if len(partes) >= 2 else None,
            "columna": None,
            "severidad": "error" if crit.get("error_after", {}).get("count") else "warn",
            "estado": estado,
            "filas": None,
            "mensaje": (f"último dato hace {_duracion(x.get('max_loaded_at_time_ago_in_s'))}"
                        + (f" ({limites})" if limites else ""))
                       if x.get("max_loaded_at_time_ago_in_s") is not None else (x.get("error") or "")[:200] or None,
            "cuando": cuando,
        })
    return salida


def _sobre(n: dict, nodos: dict, fuentes: dict) -> str | None:
    # La tabla que se prueba está en kwargs.model: "{{ get_where_subquery(source('plata', 'x')) }}".
    modelo = str(((n.get("test_metadata") or {}).get("kwargs") or {}).get("model", ""))
    m = re.search(r"source\('([^']+)',\s*'([^']+)'\)", modelo)
    if m:
        return f"{m.group(1)}.{m.group(2)}"
    m = re.search(r"ref\('([^']+)'\)", modelo)
    if m:
        for nodo in nodos.values():
            if nodo.get("name") == m.group(1) and nodo.get("resource_type") == "model":
                return f"{nodo.get('schema')}.{m.group(1)}"
    destino = n.get("attached_node")
    if destino and destino in nodos:
        m = nodos[destino]
        return f"{m.get('schema')}.{m.get('name')}"
    for dep in (n.get("depends_on") or {}).get("nodes", []):
        if dep in fuentes:
            s = fuentes[dep]
            return f"{s.get('source_name')}.{s.get('name')}"
    return None


def _que_revisa(prueba: str | None, kw: dict, nombre: str) -> str:
    if prueba == "not_null":
        return "No puede estar vacía"
    if prueba == "unique":
        return "No se puede repetir"
    if prueba == "relationships":
        a = str(kw.get("to", "")).replace("source('", "").replace("ref('", "").replace("')", "") \
            .replace("', '", ".")
        return f"Tiene que existir en {a}.{kw.get('field', '')}".strip(".")
    if prueba == "accepted_values":
        return "Solo los valores permitidos"
    if prueba == "no_negativo":
        return "No puede ser negativa"
    return PRUEBAS_PROPIAS.get(nombre, nombre.replace("_", " "))
