#!/usr/bin/env python3
"""Avisos a las personas, como BORRADORES de mail (nada se manda solo).

Paso "Avisos" del pipeline (y `--fallo`, que lo llama pipeline.py cuando algo frena).
Arma un .eml por aviso en comunicaciones/<fecha-hora>/ y un LEEME.md con la lista. Un
.eml se abre con doble clic en Mail o Outlook, listo para revisar y mandar.

Tres canales, cada uno para algo (decisión 0011):
- el tablero (Looker) es para MIRAR: no hace falta avisar que hay datos nuevos;
- el mail es para AVISAR: solo cuando pasa algo que pide una acción;
- el kanban (más adelante) es para HACER: cada problema, una tarjeta con dueño.

Cuándo se arma un aviso:
- la métrica no quedó certificada → Tesorería y Equipo de datos;
- la métrica saltó más de lo esperado (prueba oro_salto_de_la_metrica) → Tesorería;
- registros para revisar en el origen → a cada área dueña (según Vigía), solo si la
  cuenta cambió desde el último aviso a esa área (así no llega lo mismo todos los días);
- el pipeline frenó (`--fallo`) → Equipo de datos, con el diagnóstico.

Sin valores de filas ni datos personales: solo conteos, tablas, columnas y motivos. La
lista con las claves (que pueden identificar personas) no se adjunta: se comparte por el
canal acordado con cada área.

Uso: .venv/bin/python gobierno/avisos.py [--fallo]
"""
from __future__ import annotations

import hashlib
import json
import sys
from datetime import datetime
from email.message import EmailMessage
from email.utils import formatdate
from pathlib import Path

import yaml

sys.path.insert(0, str(Path(__file__).resolve().parent))
import circuito  # noqa: E402
from leer_reglas import BASE  # noqa: E402

SALIDA = BASE / "comunicaciones"
ESTADO = BASE / "lakehouse" / "_estado"
ENVIADOS = ESTADO / "avisos_enviados.json"          # qué se avisó a cada área (para no repetir)
FIRMA = "\n\n—\nEquipo de datos · piloto medallón (datos inventados)\nEste aviso lo armó el pipeline; revisalo antes de mandarlo."


def leer(p: Path) -> dict:
    return json.loads(p.read_text(encoding="utf-8")) if p.is_file() else {}


def huella(x) -> str:
    return hashlib.sha256(json.dumps(x, sort_keys=True, ensure_ascii=False).encode()).hexdigest()[:16]


def planear(cfg: dict, circ: dict, calidad: dict, publicar: dict, reglas: dict, enviados: dict,
            fallo: str | None = None) -> tuple[list[dict], dict]:
    """Decide qué avisos armar. Sin archivos ni fechas: se puede probar con datos de mentira.
    Devuelve (avisos, enviados_actualizado)."""
    areas = cfg.get("areas", {})
    avisos: list[dict] = []
    nuevos = dict(enviados)

    if fallo is not None:
        avisos.append({"area": "Equipo de datos", "asunto": "El pipeline se detuvo",
                       "texto": "La corrida se detuvo y no publicó nada nuevo. El tablero sigue con el "
                                "último dato certificado.\n\n" + fallo})
        avisos[-1]["para"] = areas.get("Equipo de datos", "")
        return avisos, nuevos

    # Sin certificar: se avisa una vez por motivo; cuando vuelve a certificarse, se olvida.
    motivo = next((c.get("mensaje") for c in (publicar or {}).get("controles", [])), "")
    if publicar.get("certificada") is True:
        nuevos.pop("_certificacion", None)
    elif publicar.get("certificada") is False and enviados.get("_certificacion") != huella(motivo):
        nuevos["_certificacion"] = huella(motivo)
        for area in ("Tesorería", "Equipo de datos"):
            avisos.append({"area": area, "asunto": "La deuda vencida de hoy no quedó certificada",
                           "texto": "La corrida de hoy no certificó la métrica \"Deuda vencida por alumno\", "
                                    f"así que no se publicó un número nuevo ({motivo}).\n\nEl tablero sigue "
                                    "mostrando el último dato certificado, con la fecha arriba."})

    salto = [e for e in circ.get("expectativas", [])
             if e.get("nombre") == "oro_salto_de_la_metrica" and e.get("estado") in ("warn", "fail")]
    if salto:
        avisos.append({"area": "Tesorería", "asunto": "La deuda vencida cambió mucho respecto de la corrida anterior",
                       "texto": "La métrica certificada cambió más de lo esperado entre una corrida y otra. "
                                "No quiere decir que esté mal (puede haber entrado un mes nuevo de facturas), "
                                "pero conviene mirarla en el tablero antes de usarla en una decisión."})

    # Registros para revisar en el origen, agrupados por área dueña de la tabla.
    por_area: dict[str, list[dict]] = {}
    for g in calidad.get("errores_para_dba", []):
        dueno = (reglas.get(g["tabla"].replace("entrada_", "plata_"), {}).get("responsables", {}).get("dueno")
                 or reglas.get(g["tabla"], {}).get("responsables", {}).get("dueno") or "Equipo de datos")
        por_area.setdefault(dueno, []).append(g)
    for area, grupos in sorted(por_area.items()):
        h = huella(sorted((g["tabla"], g["columna"], g["motivo"], g["filas"]) for g in grupos))
        if enviados.get(area) == h:
            continue                                   # lo mismo que la última vez: no se repite
        total = sum(g["filas"] for g in grupos)
        lineas = "\n".join(f"  - {g['tabla']} · {g['columna']}: {g['filas']} ({g['motivo']})"
                           for g in sorted(grupos, key=lambda g: -g["filas"]))
        avisos.append({"area": area, "asunto": f"{total} registros para revisar en el sistema de origen",
                       "texto": f"Hay {total} registros que no cumplen las reglas acordadas en Vigía y quedaron "
                                f"fuera de la métrica hasta que se corrijan en el origen:\n\n{lineas}\n\n"
                                "La lista con cada clave se comparte por el canal acordado (no va en este mail "
                                "porque puede identificar personas). Cuando se corrijan, la próxima corrida "
                                "los vuelve a revisar sola."})
        nuevos[area] = h

    for a in avisos:
        a["para"] = areas.get(a["area"]) or areas.get("Equipo de datos", "")
    return avisos, nuevos


def escribir(avisos: list[dict], cfg: dict) -> Path | None:
    if not avisos:
        return None
    carpeta = SALIDA / datetime.now().strftime("%Y%m%d-%H%M%S")
    carpeta.mkdir(parents=True, exist_ok=True)
    indice = [f"# Avisos para revisar ({carpeta.name})", "",
              "Borradores: abrí cada .eml (doble clic), revisalo y mandalo. Nada se mandó solo.", "",
              "| Archivo | Para | Asunto |", "|---|---|---|"]
    for i, a in enumerate(avisos, 1):
        m = EmailMessage()
        m["From"] = cfg.get("remitente", "")
        m["To"] = a["para"]
        m["Subject"] = f"[Piloto datos] {a['asunto']}"
        m["Date"] = formatdate(localtime=True)
        m["X-Unsent"] = "1"                  # Mail y Outlook lo abren como borrador
        m.set_content(a["texto"] + FIRMA)
        nombre = f"{i:02d}-{''.join(c if c.isalnum() else '-' for c in a['area'].lower())}.eml"
        (carpeta / nombre).write_bytes(bytes(m))
        indice.append(f"| {nombre} | {a['area']} ({a['para']}) | {a['asunto']} |")
    (carpeta / "LEEME.md").write_text("\n".join(indice) + "\n", encoding="utf-8")
    return carpeta


def main() -> int:
    fallo = None
    if "--fallo" in sys.argv:
        fallo = circuito.diagnostico() or "No hay detalle del fallo en lakehouse/_estado/circuito.json."
    cfg = yaml.safe_load((BASE / "gobierno" / "destinatarios.yml").read_text(encoding="utf-8"))
    reglas = leer(BASE / "gobierno" / "reglas_plata.json").get("vistas", {})
    enviados = leer(ENVIADOS)
    avisos, nuevos = planear(cfg, leer(ESTADO / "circuito.json"), leer(ESTADO / "calidad_medida.json"),
                             leer(ESTADO / "publicar_oro.json"), reglas, enviados, fallo)
    carpeta = escribir(avisos, cfg)
    ESTADO.mkdir(parents=True, exist_ok=True)
    ENVIADOS.write_text(json.dumps(nuevos, ensure_ascii=False, indent=1), encoding="utf-8")
    if carpeta:
        print(f"Avisos: {len(avisos)} borrador(es) en {carpeta.relative_to(BASE)}/ (LEEME.md tiene la lista).")
        for a in avisos:
            print(f"  - {a['area']}: {a['asunto']}")
    else:
        print("Avisos: nada para avisar (lo mismo que la última vez, o no pasó nada que pida una acción).")
    if not fallo:
        circuito.anotar("avisos", borradores=len(avisos), carpeta=carpeta.name if carpeta else None)
    return 0


if __name__ == "__main__":
    sys.exit(main())
