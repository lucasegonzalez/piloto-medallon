#!/usr/bin/env python3
"""Genera los datos ficticios del pipeline medallón (etapa 2).

Universidad INVENTADA: Universidad Nacional de Río Esperanza (UNRE).
Nada de datos reales. Reproducible: misma semilla => mismos archivos.

Salidas (en ./origen/):
    carreras.csv        ~15 carreras
    alumnos.csv         ~2.000 alumnos (+ duplicados sembrados)
    facturas.csv        1 cuota por mes y por alumno durante 2025
    pagos.csv           pagos de enero a noviembre 2025
    pagos_2025_12.csv   pagos de diciembre 2025 (dato que "llega tarde")
    errores_sembrados.json  cuántos errores de cada tipo se inyectaron

Uso:
    .venv/bin/python generar_datos.py
"""
from __future__ import annotations

import csv
import json
import random
import unicodedata
from datetime import date, timedelta
from pathlib import Path

from faker import Faker

# --------------------------------------------------------------------------- #
# Configuración reproducible
# --------------------------------------------------------------------------- #
SEED = 20250101
UNIVERSIDAD = "Universidad Nacional de Río Esperanza"
N_ALUMNOS = 2000
PERIODOS = [f"2025-{m:02d}" for m in range(1, 13)]
N_FACTURAS = N_ALUMNOS * len(PERIODOS)  # 24.000

BASE_DIR = Path(__file__).resolve().parent
ORIGEN = BASE_DIR / "origen"
ORIGEN.mkdir(parents=True, exist_ok=True)

fake = Faker("es_AR")
Faker.seed(SEED)
fake.seed_instance(SEED)
rng = random.Random(SEED)

MESES = ["", "enero", "febrero", "marzo", "abril", "mayo", "junio", "julio",
         "agosto", "septiembre", "octubre", "noviembre", "diciembre"]
SEDES = ["Sede Central", "Sede Norte", "Sede Sur", "Sede Virtual"]
MEDIOS = ["Efectivo", "Transferencia", "Tarjeta de crédito",
          "Tarjeta de débito", "Mercado Pago"]
DOMINIOS = ["gmail.com", "hotmail.com", "outlook.com", "yahoo.com.ar",
            "estudiantes.unre.edu.ar"]

# 15 carreras ficticias: (nombre, facultad, duración años, cuota mensual ARS)
CARRERAS = [
    ("Abogacía", "Facultad de Derecho", 5, 95000),
    ("Medicina", "Facultad de Ciencias Médicas", 6, 160000),
    ("Contador Público", "Facultad de Ciencias Económicas", 5, 82000),
    ("Licenciatura en Administración", "Facultad de Ciencias Económicas", 4, 78000),
    ("Ingeniería en Sistemas", "Facultad de Ingeniería", 5, 110000),
    ("Ingeniería Civil", "Facultad de Ingeniería", 5, 105000),
    ("Licenciatura en Psicología", "Facultad de Psicología", 5, 85000),
    ("Arquitectura", "Facultad de Arquitectura", 5, 98000),
    ("Licenciatura en Enfermería", "Facultad de Ciencias de la Salud", 4, 70000),
    ("Licenciatura en Nutrición", "Facultad de Ciencias de la Salud", 4, 72000),
    ("Licenciatura en Comunicación Social", "Facultad de Ciencias Sociales", 4, 68000),
    ("Licenciatura en Economía", "Facultad de Ciencias Económicas", 5, 88000),
    ("Diseño Gráfico", "Facultad de Diseño", 4, 74000),
    ("Profesorado de Educación Física", "Facultad de Ciencias Sociales", 4, 60000),
    ("Tecnicatura en Desarrollo de Software", "Facultad de Ingeniería", 3, 65000),
]
CARRERAS_FAKE = ["Licenciatura en Astrología", "Ingeniería en Música",
                 "Carrera Fantasma", "Abogacía Digital", "Tecnicatura en Magia"]

# --------------------------------------------------------------------------- #
# Utilidades
# --------------------------------------------------------------------------- #
def slug(texto: str) -> str:
    """Normaliza a ascii minúsculas sin espacios (para emails)."""
    t = unicodedata.normalize("NFKD", texto)
    t = "".join(c for c in t if not unicodedata.combining(c))
    t = t.lower().replace(" ", "")
    return "".join(c for c in t if c.isalnum() or c in "._-")


def fecha_random(desde: date, hasta: date) -> date:
    return desde + timedelta(days=rng.randint(0, (hasta - desde).days))


def sample_indices(n: int, k: int, used: set[int]) -> list[int]:
    """Elige k índices distintos de range(n), excluyendo los ya usados."""
    pool = [i for i in range(n) if i not in used]
    chosen = rng.sample(pool, k)
    used.update(chosen)
    return chosen


def dni_con_puntos(dni: str) -> str:
    """'20123456' -> '20.123.456' (8 dígitos)."""
    return f"{dni[:2]}.{dni[2:5]}.{dni[5:]}"


def mal_escrito(texto: str) -> str:
    """Intercambia dos letras adyacentes para simular un typo."""
    if len(texto) < 3:
        return texto + "x"
    i = rng.randint(1, len(texto) - 2)
    return texto[:i] + texto[i + 1] + texto[i] + texto[i + 2:]


def fecha_mal(iso: str) -> str:
    d = date.fromisoformat(iso)
    estilo = rng.choice(["otro_formato", "mes_texto", "invalida"])
    if estilo == "otro_formato":
        return f"{d.day:02d}/{d.month:02d}/{d.year}"
    if estilo == "mes_texto":
        return f"{d.day} de {MESES[d.month]} de {d.year}"
    # Inválidas y además con forma no-ISO (para que fallen tanto el parseo como
    # un chequeo de formato ISO).
    return rng.choice(["31/02/1999", "32/01/2000", "13/13/1999",
                       "00/00/0000", "30/02/1999", "abc-def-ghi"])


def email_mal() -> str:
    # Todos fallan un validador razonable (no-@, @@, espacio, sin dominio,
    # sin TLD, doble @, punto tras @, etc.).
    return rng.choice([
        "sin-arroba.gmail.com",
        "juan.perez@@gmail.com",
        "nombre apellido@gmail.com",
        "@dominio.com",
        "correo@",
        "usuario@dominio.",
        "a@b@c.com",
        "usuario@.com",
    ])


def write_csv(path: Path, rows: list[dict], fieldnames: list[str]) -> None:
    with open(path, "w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=fieldnames)
        w.writeheader()
        for row in rows:
            w.writerow({k: row[k] for k in fieldnames})


# --------------------------------------------------------------------------- #
# 1) Carreras
# --------------------------------------------------------------------------- #
carreras = []
for idx, (nombre, facultad, dur, cuota) in enumerate(CARRERAS, start=1):
    carreras.append({
        "id": idx,
        "nombre": nombre,
        "facultad": facultad,
        "duracion_anios": dur,
        "cuota_mensual": f"{cuota:.2f}",
    })
cuota_por_carrera = {c[0]: c[3] for c in CARRERAS}

# --------------------------------------------------------------------------- #
# 2) Alumnos (limpios, 2.000)
# --------------------------------------------------------------------------- #
dnis_usados: set[int] = set()


def nuevo_dni() -> str:
    while True:
        d = rng.randint(20000000, 45999999)
        if d not in dnis_usados:
            dnis_usados.add(d)
            return str(d)


alumnos: list[dict] = []
for i in range(N_ALUMNOS):
    nombre = fake.first_name()
    apellido = fake.last_name()
    alumnos.append({
        "legajo": str(100001 + i),
        "dni": nuevo_dni(),
        "nombre": nombre,
        "apellido": apellido,
        "email": f"{slug(nombre)}.{slug(apellido)}@{rng.choice(DOMINIOS)}",
        "fecha_nacimiento": fecha_random(date(1995, 1, 1), date(2007, 12, 31)).isoformat(),
        "carrera": rng.choice([c[0] for c in CARRERAS]),
        "sede": rng.choice(SEDES),
        "fecha_ingreso": fecha_random(date(2019, 1, 1), date(2025, 3, 1)).isoformat(),
    })

# --------------------------------------------------------------------------- #
# 3) Facturas (1 cuota por mes y por alumno, 2025)
# --------------------------------------------------------------------------- #
facturas: list[dict] = []
seq_factura = 0
for alu in alumnos:  # 2.000 limpios
    cuota = cuota_por_carrera[alu["carrera"]]
    for m in range(1, 13):
        seq_factura += 1
        facturas.append({
            "nro_factura": f"F-2025-{seq_factura:06d}",
            "legajo": alu["legajo"],
            "periodo": f"2025-{m:02d}",
            "fecha_emision": date(2025, m, 1).isoformat(),
            "vencimiento": date(2025, m, 10).isoformat(),
            "monto": f"{cuota:.2f}",
        })

# --------------------------------------------------------------------------- #
# 4) Pagos base (algunos parciales, tardíos o inexistentes)
# --------------------------------------------------------------------------- #
pagos: list[dict] = []
seq_pago = 0
for f in facturas:
    r = rng.random()
    if r < 0.12:            # 12%: no paga (factura impaga)
        continue
    parcial = r < 0.22      # 10%: pago parcial
    monto_factura = float(f["monto"])
    if parcial:
        monto = round(monto_factura * rng.uniform(0.40, 0.90), 2)
        tardio = rng.random() < 0.30
    else:                   # 78%: pago total
        monto = monto_factura
        tardio = rng.random() < 0.15
    emision = date.fromisoformat(f["fecha_emision"])
    vencimiento = date.fromisoformat(f["vencimiento"])
    if tardio:
        fecha_pago = vencimiento + timedelta(days=rng.randint(1, 40))
    else:
        fecha_pago = emision + timedelta(days=rng.randint(0, 9))
    seq_pago += 1
    pagos.append({
        "nro_pago": f"P-{seq_pago:07d}",
        "nro_factura": f["nro_factura"],
        "fecha": fecha_pago.isoformat(),
        "monto": f"{monto:.2f}",
        "medio_pago": rng.choice(MEDIOS),
        "_periodo": f["periodo"],
    })

n_pagos_base = len(pagos)

# --------------------------------------------------------------------------- #
# 5) Sembrar errores (cantidades exactas, 1-3% de las filas base)
# --------------------------------------------------------------------------- #
n_vacios = round(0.020 * N_ALUMNOS)      # 40  (2%)
n_fechas = round(0.020 * N_ALUMNOS)      # 40  (2%)
n_emails = round(0.020 * N_ALUMNOS)      # 40  (2%)
n_carrera = round(0.020 * N_ALUMNOS)     # 40  (2%)
n_splink = round(0.010 * N_ALUMNOS)      # 20  (1%)
n_neg = round(0.015 * N_FACTURAS)        # 360 (1.5%)
n_dup = round(0.010 * N_FACTURAS)        # 240 (1%)
n_fake = round(0.020 * n_pagos_base)     # 2% de los pagos base

# --- alumnos: conjuntos disjuntos de índices ---
used_a: set[int] = set()
idx_vacios = sample_indices(N_ALUMNOS, n_vacios, used_a)
idx_fechas = sample_indices(N_ALUMNOS, n_fechas, used_a)
idx_emails = sample_indices(N_ALUMNOS, n_emails, used_a)
idx_carrera = sample_indices(N_ALUMNOS, n_carrera, used_a)
idx_splink = sample_indices(N_ALUMNOS, n_splink, used_a)

for i in idx_vacios:
    alumnos[i]["apellido"] = ""
for i in idx_fechas:
    alumnos[i]["fecha_nacimiento"] = fecha_mal(alumnos[i]["fecha_nacimiento"])
for i in idx_emails:
    alumnos[i]["email"] = email_mal()
for i in idx_carrera:
    alumnos[i]["carrera"] = rng.choice(CARRERAS_FAKE)

# duplicado "Splink": mismo alumno, otro legajo, nombre mal escrito, DNI con puntos
for k, i in enumerate(idx_splink):
    src = alumnos[i]
    alumnos.append({
        **src,
        "legajo": str(102001 + k),
        "dni": dni_con_puntos(src["dni"]),
        "nombre": mal_escrito(src["nombre"]),
    })

# --- facturas: montos negativos + filas duplicadas exactas ---
used_f: set[int] = set()
idx_neg = sample_indices(N_FACTURAS, n_neg, used_f)
idx_dup = sample_indices(N_FACTURAS, n_dup, used_f)
for i in idx_neg:
    facturas[i]["monto"] = f"{-abs(float(facturas[i]['monto'])):.2f}"
for i in idx_dup:
    facturas.append(dict(facturas[i]))

# --- pagos: pagos de facturas inexistentes ---
for k in range(n_fake):
    seq_pago += 1
    pagos.append({
        "nro_pago": f"P-{seq_pago:07d}",
        "nro_factura": f"F-9999-{k + 1:06d}",  # no existe en facturas.csv
        "fecha": fecha_random(date(2025, 1, 1), date(2025, 11, 30)).isoformat(),
        "monto": f"{rng.uniform(20000, 120000):.2f}",
        "medio_pago": rng.choice(MEDIOS),
        "_periodo": f"2025-{rng.randint(1, 11):02d}",
    })

# --------------------------------------------------------------------------- #
# 6) Separar pagos de diciembre (llegan "tarde" en otro archivo)
# --------------------------------------------------------------------------- #
pagos_csv = [p for p in pagos if p["_periodo"] != "2025-12"]
pagos_dic = [p for p in pagos if p["_periodo"] == "2025-12"]

# --------------------------------------------------------------------------- #
# 7) Escribir archivos
# --------------------------------------------------------------------------- #
write_csv(ORIGEN / "carreras.csv", carreras,
          ["id", "nombre", "facultad", "duracion_anios", "cuota_mensual"])
write_csv(ORIGEN / "alumnos.csv", alumnos,
          ["legajo", "dni", "nombre", "apellido", "email", "fecha_nacimiento",
           "carrera", "sede", "fecha_ingreso"])
write_csv(ORIGEN / "facturas.csv", facturas,
          ["nro_factura", "legajo", "periodo", "fecha_emision", "vencimiento", "monto"])
write_csv(ORIGEN / "pagos.csv", pagos_csv,
          ["nro_pago", "nro_factura", "fecha", "monto", "medio_pago"])
write_csv(ORIGEN / "pagos_2025_12.csv", pagos_dic,
          ["nro_pago", "nro_factura", "fecha", "monto", "medio_pago"])

# --------------------------------------------------------------------------- #
# 8) errores_sembrados.json
# --------------------------------------------------------------------------- #
errores = {
    "generado_por": "generar_datos.py",
    "semilla": SEED,
    "universidad_ficticia": UNIVERSIDAD,
    "archivos": {
        "carreras.csv": len(carreras),
        "alumnos.csv": len(alumnos),
        "facturas.csv": len(facturas),
        "pagos.csv": len(pagos_csv),
        "pagos_2025_12.csv": len(pagos_dic),
    },
    "filas_base_para_porcentajes": {
        "alumnos": N_ALUMNOS,
        "facturas": N_FACTURAS,
        "pagos": n_pagos_base,
    },
    "errores_sembrados": {
        "vacios_en_campos_obligatorios": {
            "archivo": "alumnos.csv", "campo": "apellido",
            "filas": n_vacios, "porcentaje_sobre_base": round(100 * n_vacios / N_ALUMNOS, 2),
        },
        "filas_duplicadas_exactas": {
            "archivo": "facturas.csv",
            "filas": n_dup, "porcentaje_sobre_base": round(100 * n_dup / N_FACTURAS, 2),
        },
        "fechas_mal_formateadas": {
            "archivo": "alumnos.csv", "campo": "fecha_nacimiento",
            "filas": n_fechas, "porcentaje_sobre_base": round(100 * n_fechas / N_ALUMNOS, 2),
        },
        "montos_negativos": {
            "archivo": "facturas.csv", "campo": "monto",
            "filas": n_neg, "porcentaje_sobre_base": round(100 * n_neg / N_FACTURAS, 2),
        },
        "pagos_factura_inexistente": {
            "archivo": "pagos.csv",
            "filas": n_fake, "porcentaje_sobre_base": round(100 * n_fake / n_pagos_base, 2),
        },
        "emails_mal_formados": {
            "archivo": "alumnos.csv", "campo": "email",
            "filas": n_emails, "porcentaje_sobre_base": round(100 * n_emails / N_ALUMNOS, 2),
        },
        "alumnos_carrera_inexistente": {
            "archivo": "alumnos.csv", "campo": "carrera",
            "filas": n_carrera, "porcentaje_sobre_base": round(100 * n_carrera / N_ALUMNOS, 2),
        },
        "alumno_duplicado_splink": {
            "archivo": "alumnos.csv",
            "filas": n_splink, "porcentaje_sobre_base": round(100 * n_splink / N_ALUMNOS, 2),
            "nota": "n alumnos cargados dos veces: original + copia con nombre mal "
                    "escrito y DNI con puntos (para deduplicar con Splink)",
        },
    },
}

# Garantía: cada error está entre 1% y 3% de su base.
for nombre, info in errores["errores_sembrados"].items():
    base = (N_ALUMNOS if "alumnos.csv" == info["archivo"]
            else N_FACTURAS if "facturas.csv" == info["archivo"]
            else n_pagos_base)
    pct = info["filas"] / base
    assert 0.01 <= pct <= 0.03, f"{nombre}: {pct:.3%} fuera de [1%,3%]"

with open(ORIGEN / "errores_sembrados.json", "w", encoding="utf-8") as fh:
    json.dump(errores, fh, ensure_ascii=False, indent=2)

# --------------------------------------------------------------------------- #
# 9) Resumen
# --------------------------------------------------------------------------- #
print(f"Universidad ficticia: {UNIVERSIDAD}  (semilla {SEED})")
print(f"Salida: {ORIGEN}")
for archivo, n in errores["archivos"].items():
    print(f"  {archivo:<20} {n:>6} filas")
print("Errores sembrados:")
for nombre, info in errores["errores_sembrados"].items():
    print(f"  {nombre:<32} {info['filas']:>4}  ({info['porcentaje_sobre_base']}%)")
