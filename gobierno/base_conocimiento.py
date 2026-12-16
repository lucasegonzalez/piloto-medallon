#!/usr/bin/env python3
"""Base de conocimiento: une ontología, glosario, reglas, clasificación, operación y
documentación en un solo formato, para personas y para máquinas.

Paso "Base de conocimiento" del pipeline. Hace dos cosas:

1. CONTROLA la ontología (gobierno/ontologia.yml), y frena si algo no cierra:
   - cada entidad apunta a una tabla de plata que existe y cada atributo, a una columna
     que existe (se mira en las vistas entrada_* de DuckDB);
   - cada relación tiene su prueba de relaciones en dbt (target/manifest.json);
   - cada entidad pertenece a un dominio de la taxonomía.

2. ESCRIBE dos salidas:
   - gobierno/exportes/conocimiento.jsonl: un registro por cosa (dominio, entidad,
     atributo, relación, métrica, regla, paso, decisión, trozo de documentación), todos
     con el mismo formato: id, tipo, título, texto (una explicación en castellano, lista
     para un buscador o un RAG), dominio, sensibilidad, fuente, vínculos y datos. Los
     pasos llevan su duración media y los volúmenes, para calcular costos y buscar mejoras.
   - docs/ontologia.md: la misma ontología para leer, con un diagrama.

Nunca lleva valores de filas: solo definiciones, nombres, conteos, totales agregados,
fechas y estados (decisión 0003). Cada registro dice su sensibilidad: un RAG puede
filtrar por ahí antes de contestar.

Uso: .venv/bin/python gobierno/base_conocimiento.py
"""
from __future__ import annotations

import json
import re
import statistics
import sys
from datetime import datetime, timezone
from pathlib import Path

import yaml

sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(1, str(Path(__file__).resolve().parent.parent))   # para leer pipeline.PASOS
import circuito  # noqa: E402
from leer_clasificacion import por_nombre  # noqa: E402
from leer_reglas import BASE  # noqa: E402

ONTOLOGIA = BASE / "gobierno" / "ontologia.yml"
SALIDA = BASE / "gobierno" / "exportes" / "conocimiento.jsonl"
DOC = BASE / "docs" / "ontologia.md"
BD = BASE / "piloto_medallon.duckdb"
MANIFIESTO = BASE / "target" / "manifest.json"
LOGS = BASE / "lakehouse" / "_estado" / "logs"
TIPO_DOC = {  # Diátaxis
    "aprendizaje": "tutorial", "guia-de-uso.md": "guía", "camino-a-produccion.md": "guía",
    "manual-desde-cero.md": "guía", "como-resolver-problemas.md": "guía",
    "estandares.md": "referencia", "datos.md": "referencia", "ontologia.md": "referencia",
    "decisiones": "explicación", "README.md": "referencia",
}


def leer_json(p: Path) -> dict:
    return json.loads(p.read_text(encoding="utf-8")) if p.is_file() else {}


def columnas_de_plata() -> dict[str, set[str]] | None:
    """{plata_x: {columnas}} desde las vistas entrada_x de DuckDB (mismas columnas que plata)."""
    if not BD.is_file():
        return None
    import duckdb
    con = duckdb.connect(str(BD), read_only=True)
    filas = con.execute("select table_name, column_name from information_schema.columns "
                        "where table_schema = 'entrada'").fetchall()
    con.close()
    salida: dict[str, set[str]] = {}
    for t, c in filas:
        salida.setdefault(t.replace("entrada_", "plata_", 1), set()).add(c)
    return salida


def relaciones_probadas() -> set[tuple[str, str, str, str]] | None:
    """{(tabla, columna, tabla_destino, columna_destino)} con prueba relationships en dbt."""
    m = leer_json(MANIFIESTO)
    if not m:
        return None
    salida = set()
    for n in m.get("nodes", {}).values():
        meta = n.get("test_metadata") or {}
        if meta.get("name") != "relationships":
            continue
        kw = meta.get("kwargs", {})
        destino = re.search(r"source\('[^']+',\s*'([^']+)'\)|ref\('([^']+)'\)", str(kw.get("to", "")))
        origen = re.search(r"source\('[^']+',\s*'([^']+)'\)|ref\('([^']+)'\)", str(kw.get("model", "")))
        if destino and origen:
            salida.add(((origen.group(1) or origen.group(2)), kw.get("column_name"),
                        (destino.group(1) or destino.group(2)), kw.get("field")))
    return salida


def controlar(onto: dict) -> list[str]:
    problemas = []
    dominios = {d["id"] for d in onto.get("dominios", [])}
    entidades = {e["id"]: e for e in onto.get("entidades", [])}
    cols = columnas_de_plata()
    for e in entidades.values():
        if e.get("dominio") not in dominios:
            problemas.append(f"la entidad {e['id']} no tiene un dominio de la taxonomía")
        if cols is None:
            continue
        if e["tabla"] not in cols:
            problemas.append(f"la entidad {e['id']} apunta a {e['tabla']}, que no existe")
            continue
        for a in e.get("atributos", []) + [{"columna": e["clave"]}]:
            if a["columna"] not in cols[e["tabla"]]:
                problemas.append(f"{e['id']}.{a['columna']}: la columna no existe en {e['tabla']}")
    probadas = relaciones_probadas()
    for r in onto.get("relaciones", []):
        if r["desde"] not in entidades or r["hacia"] not in entidades:
            problemas.append(f"la relación {r['id']} usa una entidad que no existe")
            continue
        clave = (entidades[r["desde"]]["tabla"], r["columna_desde"],
                 entidades[r["hacia"]]["tabla"], r["columna_hacia"])
        if probadas is not None and clave not in probadas:
            problemas.append(f"la relación {r['id']} no tiene prueba de relaciones en dbt "
                             f"({clave[0]}.{clave[1]} -> {clave[2]}.{clave[3]}, en models/fuentes.yml)")
    return problemas


def registro(id_: str, tipo: str, titulo: str, texto: str, *, dominio: str | None = None,
             sensibilidad: str = "interno", fuente: str, vinculos: list[str] | None = None,
             datos: dict | None = None) -> dict:
    return {"id": id_, "tipo": tipo, "titulo": titulo, "texto": texto, "dominio": dominio,
            "sensibilidad": sensibilidad, "fuente": fuente, "vinculos": vinculos or [],
            "datos": datos or {}}


def operacion() -> dict[str, dict]:
    """Por paso: duración media y última, de las últimas corridas (para costos y eficiencia)."""
    duraciones: dict[str, list[float]] = {}
    for f in sorted(LOGS.glob("*.jsonl"))[-30:]:
        for linea in f.read_text(encoding="utf-8").splitlines():
            try:
                ev = json.loads(linea)
            except ValueError:
                continue
            if ev.get("evento") == "paso_termina" and ev.get("segundos") is not None:
                duraciones.setdefault(ev["paso"], []).append(float(ev["segundos"]))
    return {p: {"corridas": len(v), "segundos_promedio": round(statistics.mean(v), 1),
                "segundos_ultima": v[-1]} for p, v in duraciones.items()}


def tamano(p: Path) -> int:
    return sum(f.stat().st_size for f in p.rglob("*") if f.is_file()) if p.exists() else 0


def trozos_de_documentacion() -> list[dict]:
    salida = []
    for p in sorted((BASE / "docs").rglob("*.md")):
        rel = p.relative_to(BASE).as_posix()
        if p.name == "plantilla.md":
            continue
        tipo = next((v for k, v in TIPO_DOC.items() if k in rel.split("/")), None) or TIPO_DOC.get(p.name, "referencia")
        texto = p.read_text(encoding="utf-8")
        titulo_doc = next((l[2:].strip() for l in texto.splitlines() if l.startswith("# ")), p.stem)
        partes = re.split(r"^## ", texto, flags=re.M)
        for i, parte in enumerate(partes):
            encabezado = titulo_doc if i == 0 else parte.splitlines()[0].strip()
            cuerpo = parte if i == 0 else "\n".join(parte.splitlines()[1:])
            cuerpo = cuerpo.strip()
            if len(cuerpo) < 40:
                continue
            salida.append(registro(f"doc:{rel}#{i}", "documento", f"{titulo_doc} — {encabezado}" if i else titulo_doc,
                                   cuerpo[:4000], fuente=rel,
                                   datos={"tipo_diataxis": tipo, "seccion": encabezado}))
    return salida


def main() -> int:
    onto = yaml.safe_load(ONTOLOGIA.read_text(encoding="utf-8"))
    problemas = controlar(onto)
    print("Base de conocimiento")
    for x in problemas:
        print(f"  ✗ {x}")

    clasif = leer_json(BASE / "gobierno" / "clasificacion.json").get("columnas", {})
    reglas = leer_json(BASE / "gobierno" / "reglas_plata.json").get("vistas", {})
    metricas = leer_json(BASE / "gobierno" / "metricas_oro.json").get("metricas", {})
    entidades = {e["id"]: e for e in onto.get("entidades", [])}
    regs: list[dict] = []

    for d in onto.get("dominios", []):
        miembros = [e["id"] for e in entidades.values() if e.get("dominio") == d["id"]]
        regs.append(registro(f"dominio:{d['id']}", "dominio", d["nombre"],
                             f"{d['nombre']}: {d['definicion']} Responde {d['area_responsable']}. "
                             f"Incluye: {', '.join(entidades[m]['nombre'] for m in miembros)}.",
                             dominio=d["id"], fuente="gobierno/ontologia.yml",
                             vinculos=[f"entidad:{m}" for m in miembros],
                             datos={"area_responsable": d["area_responsable"]}))

    for e in entidades.values():
        resp = reglas.get(e["tabla"], {}).get("responsables", {})
        regs.append(registro(
            f"entidad:{e['id']}", "entidad", e["nombre"],
            f"{e['nombre']} ({', '.join(e.get('sinonimos', []))}): {e['definicion']} "
            f"Está en la tabla {e['tabla']}, una fila por {e['nombre'].lower()}, con clave {e['clave']}. "
            + (f"Dueño: {resp.get('dueno')}." if resp.get("dueno") else ""),
            dominio=e["dominio"], fuente="gobierno/ontologia.yml",
            vinculos=[f"dominio:{e['dominio']}"] + [f"atributo:{e['id']}.{a['columna']}" for a in e.get("atributos", [])],
            datos={"tabla": e["tabla"], "clave": e["clave"], "sinonimos": e.get("sinonimos", []),
                   "responsables": resp}))
        for a in e.get("atributos", []):
            c = clasif.get(f"{e['tabla']}.{a['columna']}") or {}
            clase = c.get("clasificacion") or por_nombre(a["columna"])
            rs = reglas.get(e["tabla"], {}).get("columnas", {}).get(a["columna"], [])
            regs.append(registro(
                f"atributo:{e['id']}.{a['columna']}", "atributo", f"{e['nombre']}: {a['columna']}",
                f"{a['columna']} de {e['nombre']}: {a['definicion']} Clasificación: {clase}"
                + (" (por el nombre: falta clasificarla en Vigía)" if c.get("fuente") != "vigia" else "")
                + "." + (" Reglas: " + "; ".join(f"{r['descripcion']} (umbral {r['umbral']} %)" for r in rs) + "." if rs else ""),
                dominio=e["dominio"], sensibilidad="interno", fuente="gobierno/ontologia.yml + Vigía",
                vinculos=[f"entidad:{e['id']}"] + [f"regla:{r['id']}" for r in rs],
                datos={"tabla": e["tabla"], "columna": a["columna"], "clasificacion": clase,
                       "clasificada_en_vigia": c.get("fuente") == "vigia"}))
            for r in rs:
                regs.append(registro(f"regla:{r['id']}", "regla", f"Regla sobre {e['tabla']}.{a['columna']}",
                                     f"Regla de calidad de Vigía sobre {a['columna']} de {e['nombre']}: "
                                     f"{r['descripcion']}. Tiene que cumplirse en al menos el {r['umbral']} % de las filas; "
                                     "las que no cumplen van a cuarentena y a la lista para el DBA.",
                                     dominio=e["dominio"], fuente="Vigía (gobierno/reglas_plata.json)",
                                     vinculos=[f"atributo:{e['id']}.{a['columna']}"],
                                     datos={"tipo": r["tipo"], "umbral": r["umbral"]}))

    for r in onto.get("relaciones", []):
        d, h = entidades.get(r["desde"]), entidades.get(r["hacia"])
        if not d or not h:
            continue
        regs.append(registro(
            f"relacion:{r['id']}", "relacion", f"{d['nombre']} {r['verbo']} {h['nombre']}",
            f"Relación {d['nombre']} {r['verbo']} {h['nombre']} ({r['cardinalidad']}): "
            f"{d['tabla']}.{r['columna_desde']} apunta a {h['tabla']}.{r['columna_hacia']}. "
            "dbt prueba que la relación se cumpla.",
            dominio=d["dominio"], fuente="gobierno/ontologia.yml",
            vinculos=[f"entidad:{r['desde']}", f"entidad:{r['hacia']}"],
            datos={"cardinalidad": r["cardinalidad"]}))

    # Métricas del glosario y su último valor certificado (un total agregado, no filas).
    certificado = {}
    if BD.is_file():
        import duckdb
        con = duckdb.connect(str(BD), read_only=True)
        try:
            fila = con.execute("select fecha_corte, deuda_vencida_total, alumnos_con_deuda, alumnos_validados "
                               "from oro.oro_metrica_deuda_vencida").fetchone()
            if fila:
                certificado = {"fecha_corte": str(fila[0]), "total": float(fila[1]),
                               "alumnos_con_deuda": fila[2], "alumnos_validados": fila[3]}
        except duckdb.Error as e:
            # Sin la métrica certificada la base se arma igual, pero se dice por qué falta.
            print(f"  ! no pude leer la métrica certificada de oro ({type(e).__name__}: {e}); "
                  "la base de conocimiento va sin el último valor")
        con.close()
    for mid, m in metricas.items():
        usadas = sorted({t for t, _ in m.get("columnas", [])})
        ents = [e["id"] for e in entidades.values() if e["tabla"] in usadas]
        regs.append(registro(
            f"metrica:{mid}", "metrica", m["nombre"],
            f"{m['nombre']} (estado: {m.get('estado')}; área dueña: {m.get('area')}): {m.get('definicion')} "
            f"Fórmula: {m.get('formula')} Grano: {m.get('grano')}."
            + (f" Último valor certificado: $ {certificado['total']:,.0f} al {certificado['fecha_corte']}, "
               f"{certificado['alumnos_con_deuda']} de {certificado['alumnos_validados']} alumnos con deuda."
               .replace(",", ".") if certificado and mid == "deuda-vencida-por-alumno" else ""),
            dominio="finanzas", fuente="Vigía (glosario) + oro.oro_metrica_deuda_vencida",
            vinculos=[f"entidad:{x}" for x in ents],
            datos={"estado": m.get("estado"), "area": m.get("area"), "aditividad": m.get("aditividad"),
                   **({"ultimo_certificado": certificado} if mid == "deuda-vencida-por-alumno" else {})}))

    # Operación: cada paso, cuánto tarda y cuánto mueve (para costos y eficiencia).
    import pipeline
    ops = operacion()
    bronce = leer_json(BASE / "lakehouse" / "_estado" / "bronce.json").get("filas", {})
    tamanos = {capa: tamano(BASE / "lakehouse" / capa) for capa in ("bronce", "plata", "cuarentena")}
    for i, (nombre, _cmd, modo) in enumerate(pipeline.PASOS, 1):
        pid = circuito.id_de(nombre)
        q = circuito.QUE_ES.get(pid, {})
        o = ops.get(pid, {})
        regs.append(registro(
            f"paso:{pid}", "paso", f"Paso {i}: {nombre}",
            f"Paso {i} del pipeline, {nombre} ({q.get('herramienta')}): {q.get('que_hace')} "
            f"Si falla: {' '.join(q.get('si_falla', []))} "
            + ("Si falla, la corrida se detiene." if modo == "frena" else "Si falla, avisa y la corrida sigue.")
            + (f" Tarda en promedio {o['segundos_promedio']} s ({o['corridas']} corridas)." if o else ""),
            fuente="pipeline.py + gobierno/circuito.py + lakehouse/_estado/logs",
            datos={"orden": i, "herramienta": q.get("herramienta"), "zona": q.get("zona"), "si_falla": modo, **o}))
    regs.append(registro("operacion:volumenes", "operacion", "Volúmenes y tamaño del lakehouse",
                         "Filas por tabla de bronce y tamaño en disco de cada capa, para estimar costos "
                         "de almacenamiento y procesamiento: "
                         + "; ".join(f"{t}: {n} filas" for t, n in bronce.items()) + ". "
                         + "; ".join(f"{c}: {b / 1e6:.1f} MB" for c, b in tamanos.items()) + ".",
                         fuente="lakehouse/_estado/bronce.json + lakehouse/",
                         datos={"filas_bronce": bronce, "bytes_por_capa": tamanos}))

    # Decisiones y documentación.
    for p in sorted((BASE / "docs" / "decisiones").glob("[0-9][0-9][0-9][0-9]-*.md")):
        t = p.read_text(encoding="utf-8")
        titulo = t.splitlines()[0].lstrip("# ").strip()
        estado = re.search(r"\*\*Estado:\*\* *(.+)", t)
        decision = re.search(r"^## Decisión\s+(.+?)(?=^## |\Z)", t, re.M | re.S)
        regs.append(registro(f"decision:{p.stem[:4]}", "decision", titulo,
                             f"Decisión {titulo}: {decision.group(1).strip() if decision else ''}",
                             fuente=p.relative_to(BASE).as_posix(),
                             datos={"estado": estado.group(1).strip() if estado else None}))
    regs += trozos_de_documentacion()

    ahora = datetime.now(timezone.utc).isoformat(timespec="seconds")
    SALIDA.parent.mkdir(parents=True, exist_ok=True)
    with SALIDA.open("w", encoding="utf-8") as f:
        for r in regs:
            f.write(json.dumps({**r, "actualizado": ahora}, ensure_ascii=False) + "\n")

    escribir_doc(onto, entidades, clasif)

    cuenta: dict[str, int] = {}
    for r in regs:
        cuenta[r["tipo"]] = cuenta.get(r["tipo"], 0) + 1
    print("  " + ", ".join(f"{n} {t}" for t, n in sorted(cuenta.items())))
    print(f"  {len(regs)} registros -> {SALIDA.relative_to(BASE)}; ontología para leer -> {DOC.relative_to(BASE)}")
    controles = [{"nombre": "ontologia_consistente", "que_revisa": "La ontología coincide con los datos y las pruebas de dbt",
                  "sobre": "gobierno/ontologia.yml", "estado": "fail" if problemas else "pass", "severidad": "error",
                  "mensaje": "; ".join(problemas)[:200] if problemas else
                  f"{len(entidades)} entidades y {len(onto.get('relaciones', []))} relaciones verificadas"}]
    circuito.anotar("base_conocimiento", registros=len(regs), entidades=len(entidades),
                    relaciones=len(onto.get("relaciones", [])), por_tipo=cuenta, controles=controles)
    print("RESULTADO: " + ("ontología consistente" if not problemas else f"{len(problemas)} problema(s) en la ontología"))
    return 1 if problemas else 0


def escribir_doc(onto: dict, entidades: dict, clasif: dict) -> None:
    lineas = ["# Ontología del piloto", "",
              "**Generado por `gobierno/base_conocimiento.py` desde `gobierno/ontologia.yml`. No editar a mano.**", "",
              "De qué cosas habla el negocio, cómo se relacionan y dónde están en los datos. "
              "Los dominios son la taxonomía; las entidades y relaciones, la ontología.", "",
              "```mermaid", "erDiagram"]
    for r in onto.get("relaciones", []):
        d, h = entidades[r["desde"]], entidades[r["hacia"]]
        lineas.append(f'    {h["nombre"].upper()} ||--o{{ {d["nombre"].upper()} : "{r["verbo"]}"')
    lineas += ["```", "", "## Dominios (taxonomía)", "", "| Dominio | Qué incluye | Responde |", "|---|---|---|"]
    for d in onto.get("dominios", []):
        miembros = ", ".join(e["nombre"] for e in entidades.values() if e["dominio"] == d["id"])
        lineas.append(f"| {d['nombre']} | {miembros} | {d['area_responsable']} |")
    lineas += ["", "## Entidades", ""]
    for e in entidades.values():
        lineas += [f"### {e['nombre']}", "", f"{e['definicion']} También: {', '.join(e.get('sinonimos', []))}. "
                   f"Tabla `{e['tabla']}`, clave `{e['clave']}`.", "",
                   "| Columna | Qué es | Clasificación |", "|---|---|---|"]
        for a in e.get("atributos", []):
            c = clasif.get(f"{e['tabla']}.{a['columna']}") or {}
            clase = c.get("clasificacion") or por_nombre(a["columna"])
            lineas.append(f"| `{a['columna']}` | {a['definicion']} | {clase}{'' if c.get('fuente') == 'vigia' else ' (sin clasificar en Vigía)'} |")
        lineas.append("")
    lineas += ["## Relaciones", "", "| Relación | Cardinalidad | Columnas |", "|---|---|---|"]
    for r in onto.get("relaciones", []):
        d, h = entidades[r["desde"]], entidades[r["hacia"]]
        lineas.append(f"| {d['nombre']} {r['verbo']} {h['nombre']} | {r['cardinalidad']} | "
                      f"`{d['tabla']}.{r['columna_desde']}` → `{h['tabla']}.{r['columna_hacia']}` |")
    DOC.write_text("\n".join(lineas) + "\n", encoding="utf-8")


if __name__ == "__main__":
    sys.exit(main())
