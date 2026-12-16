"""Certificación (una sola regla) y avisos: cuándo se avisa, a quién y sin repetir."""
import avisos
import certificacion

PRUEBAS_OK = {"results": [{"unique_id": "test.piloto.not_null_oro_metrica_x", "status": "pass"}]}
CFG = {"areas": {"Tesorería": "t@example.com", "Secretaría Académica": "a@example.com",
                 "Equipo de datos": "d@example.com"}}
REGLAS = {"plata_pagos": {"responsables": {"dueno": "Tesorería"}},
          "plata_alumnos": {"responsables": {"dueno": "Secretaría Académica"}}}
CALIDAD = {"errores_para_dba": [
    {"tabla": "plata_pagos", "columna": "nro_factura", "motivo": "La factura no existe", "filas": 423},
    {"tabla": "plata_alumnos", "columna": "email", "motivo": "Regla de Vigía: formato", "filas": 40}]}


def test_certificada():
    assert certificacion.evaluar("acordado", PRUEBAS_OK)["certificada"] is True


def test_no_certificada_por_glosario_o_por_pruebas():
    assert certificacion.evaluar("borrador", PRUEBAS_OK)["certificada"] is False
    assert certificacion.evaluar("acordado", {"results": []})["certificada"] is False
    falla = {"results": [{"unique_id": "test.piloto.x_oro_y", "status": "fail"}]}
    r = certificacion.evaluar("acordado", falla)
    assert r["certificada"] is False and "fallan 1" in r["motivo"]


def test_avisa_a_cada_area_y_no_repite():
    av, enviados = avisos.planear(CFG, {}, CALIDAD, {}, REGLAS, {})
    assert {a["area"] for a in av} == {"Tesorería", "Secretaría Académica"}
    assert all("@" in a["para"] for a in av)
    otra_vez, _ = avisos.planear(CFG, {}, CALIDAD, {}, REGLAS, enviados)
    assert otra_vez == []                                    # misma cuenta: no se repite


def test_avisa_de_nuevo_si_la_cuenta_cambia():
    _, enviados = avisos.planear(CFG, {}, CALIDAD, {}, REGLAS, {})
    cambio = {"errores_para_dba": [{**CALIDAD["errores_para_dba"][0], "filas": 100}]}
    av, _ = avisos.planear(CFG, {}, cambio, {}, REGLAS, enviados)
    assert [a["area"] for a in av] == ["Tesorería"]


def test_metrica_sin_certificar_avisa_a_tesoreria_y_datos():
    pub = {"certificada": False, "controles": [{"mensaje": "no se publicó: fallan 1 pruebas de oro"}]}
    av, _ = avisos.planear(CFG, {}, {}, pub, REGLAS, {})
    assert {a["area"] for a in av} == {"Tesorería", "Equipo de datos"}
    assert all("último dato certificado" in a["texto"] for a in av)


def test_los_avisos_no_llevan_valores_de_filas():
    av, _ = avisos.planear(CFG, {}, CALIDAD, {}, REGLAS, {})
    texto = " ".join(a["texto"] for a in av)
    assert "@" not in texto and "legajo" not in texto.lower()


def test_sin_certificar_no_se_repite_y_se_olvida_al_certificar():
    pub = {"certificada": False, "controles": [{"mensaje": "no se publicó: fallan 1 pruebas de oro"}]}
    _, enviados = avisos.planear(CFG, {}, {}, pub, REGLAS, {})
    otra_vez, enviados = avisos.planear(CFG, {}, {}, pub, REGLAS, enviados)
    assert otra_vez == []
    _, enviados = avisos.planear(CFG, {}, {}, {"certificada": True}, REGLAS, enviados)
    assert "_certificacion" not in enviados


def test_fallo_avisa_solo_al_equipo_de_datos():
    av, _ = avisos.planear(CFG, {}, CALIDAD, {}, REGLAS, {}, fallo="Dónde se rompió: Bronce")
    assert [a["area"] for a in av] == ["Equipo de datos"] and "Bronce" in av[0]["texto"]
    assert av[0]["para"] == "d@example.com"
