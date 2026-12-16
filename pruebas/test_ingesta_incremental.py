"""Marca de agua, ventana de solape y deduplicación de los pagos nuevos."""
import json
import sqlite3
from datetime import datetime, timedelta, timezone

import pytest

import extraer

COLS = ["nro_pago", "nro_factura", "fecha", "monto", "medio_pago"]
INICIAL = "2026-01-01T00:00:00+00:00"


@pytest.fixture
def origen(tmp_path, monkeypatch):
    monkeypatch.setattr(extraer, "ORIGEN", tmp_path / "origen")
    monkeypatch.setattr(extraer, "MARCA", tmp_path / "marca.json")
    (tmp_path / "origen").mkdir()
    con = sqlite3.connect(tmp_path / "base.sqlite")
    con.execute(f"CREATE TABLE pagos (_fila INTEGER PRIMARY KEY, {', '.join(c + ' TEXT' for c in COLS)}, "
                "_archivo TEXT, _alta TEXT)")
    con.execute("INSERT INTO pagos (nro_pago, nro_factura, fecha, monto, medio_pago, _archivo, _alta) "
                "VALUES ('P1', 'F1', '2025-01-05', '100', 'Efectivo', 'pagos.csv', ?)", [INICIAL])
    con.commit()
    yield con
    con.close()


def alta(con, nro, cuando):
    con.execute("INSERT INTO pagos (nro_pago, nro_factura, fecha, monto, medio_pago, _alta) "
                "VALUES (?, 'F1', '2025-12-30', '50', 'Efectivo', ?)", [nro, cuando.isoformat()])
    con.commit()


def test_primera_vez_no_trae_nada_y_fija_la_marca(origen):
    r = extraer.extraer_pagos_incrementales(origen)
    assert r["nuevos"] == 0 and r["archivo"] is None
    assert json.loads(extraer.MARCA.read_text())["pagos"]["marca"] == INICIAL


def test_trae_solo_lo_nuevo_y_no_duplica_si_se_repite(origen):
    extraer.extraer_pagos_incrementales(origen)
    ahora = datetime.now(timezone.utc)
    alta(origen, "P2", ahora)
    alta(origen, "P3", ahora)
    r = extraer.extraer_pagos_incrementales(origen)
    assert r["nuevos"] == 2 and r["archivo"]
    r2 = extraer.extraer_pagos_incrementales(origen)       # misma corrida otra vez
    assert r2["nuevos"] == 0 and r2["descartados_por_solape"] == 2


def test_un_pago_atrasado_entra_por_la_ventana_de_solape(origen):
    extraer.extraer_pagos_incrementales(origen)
    ahora = datetime.now(timezone.utc)
    alta(origen, "P2", ahora)
    extraer.extraer_pagos_incrementales(origen)
    alta(origen, "P3", ahora - timedelta(hours=5))          # registrado antes de la marca
    r = extraer.extraer_pagos_incrementales(origen)
    assert r["nuevos"] == 1


def test_si_se_pierde_la_marca_no_se_duplica(origen):
    extraer.extraer_pagos_incrementales(origen)
    alta(origen, "P2", datetime.now(timezone.utc))
    extraer.extraer_pagos_incrementales(origen)
    extraer.MARCA.unlink()
    r = extraer.extraer_pagos_incrementales(origen)
    assert r["nuevos"] == 0
    assert len(list(extraer.ORIGEN.glob("pagos_inc_*.csv"))) == 1
