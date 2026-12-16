"""Perfil de los datos (distribución), frescura y registro del circuito."""
import json

import circuito
import perfil_datos


def col(**k):
    return {"filas": 100, "nulos_pct": 0.0, "distintos": 50, **k}


def test_perfil_sin_cambios():
    a = {"plata_pagos.monto": col(promedio=100.0)}
    assert perfil_datos.comparar(a, a) == []


def test_perfil_avisa_nulos_distintos_y_promedio():
    antes = {"t.a": col(), "t.b": col(), "t.c": col(promedio=100.0)}
    ahora = {"t.a": col(nulos_pct=25.0), "t.b": col(distintos=10), "t.c": col(promedio=180.0)}
    avisos = {c["columna"]: c["mensaje"] for c in perfil_datos.comparar(ahora, antes)}
    assert set(avisos) == {"a", "b", "c"}
    assert "nulos" in avisos["a"] and "distintos" in avisos["b"] and "+80 %" in avisos["c"]


def test_id_de_paso_sin_acentos():
    assert circuito.id_de("Validación de plata") == "validacion_de_plata"
    assert circuito.id_de("dbt: frescura del origen") == "dbt_frescura_del_origen"


def test_frescura_como_expectativa(tmp_path, monkeypatch):
    f = tmp_path / "sources.json"
    f.write_text(json.dumps({"metadata": {"generated_at": "2026-12-16T12:00:00Z"}, "results": [{
        "unique_id": "source.piloto.bronce.bronce_pagos", "status": "warn",
        "max_loaded_at_time_ago_in_s": 9 * 86400,
        "criteria": {"warn_after": {"count": 7, "period": "day"}, "error_after": {"count": 30, "period": "day"}}}]}))
    monkeypatch.setattr(circuito, "FRESCURA_DBT", f)
    (e,) = circuito.expectativas_frescura()
    assert e["estado"] == "warn" and e["sobre"] == "bronce.bronce_pagos"
    assert e["mensaje"] == "último dato hace 9 días (aviso a los 7 días, error a los 30 días)"


def test_estimacion_de_costo():
    import estimar_costo
    p = {"computo": {"usd_por_hora": 0.1, "minutos_de_arranque": 0},
         "almacenamiento": {"s3_usd_por_gb_mes": 0.02, "s3_usd_por_1000_put": 0, "s3_usd_por_1000_get": 0,
                            "ebs_gb": 0, "ebs_usd_por_gb_mes": 0, "copias_por_historial": 1}}
    e = estimar_costo.estimar(3600, 10, 0, p, corridas_dia=1, escala=1)
    assert e["solo_al_correr"] == 30 * 0.1 + 10 * 0.02          # 30 horas de máquina + 10 GB
    assert e["siempre_prendida"] == round(730 * 0.1 + 10 * 0.02, 2)
