"""Ontología controlada contra los datos y documentación según el estándar."""
import base_conocimiento
import revisar_docs

ONTO = {
    "dominios": [{"id": "finanzas"}],
    "entidades": [
        {"id": "factura", "dominio": "finanzas", "tabla": "plata_facturas", "clave": "nro_factura",
         "atributos": [{"columna": "nro_factura"}, {"columna": "monto"}]},
        {"id": "pago", "dominio": "finanzas", "tabla": "plata_pagos", "clave": "nro_pago",
         "atributos": [{"columna": "nro_factura"}]},
    ],
    "relaciones": [{"id": "pago_cancela_factura", "desde": "pago", "hacia": "factura",
                    "columna_desde": "nro_factura", "columna_hacia": "nro_factura"}],
}
COLUMNAS = {"plata_facturas": {"nro_factura", "monto"}, "plata_pagos": {"nro_pago", "nro_factura"}}
PROBADAS = {("plata_pagos", "nro_factura", "plata_facturas", "nro_factura")}


def test_ontologia_consistente(monkeypatch):
    monkeypatch.setattr(base_conocimiento, "columnas_de_plata", lambda: COLUMNAS)
    monkeypatch.setattr(base_conocimiento, "relaciones_probadas", lambda: PROBADAS)
    assert base_conocimiento.controlar(ONTO) == []


def test_ontologia_detecta_columna_y_relacion_sin_prueba(monkeypatch):
    monkeypatch.setattr(base_conocimiento, "columnas_de_plata",
                        lambda: {**COLUMNAS, "plata_facturas": {"nro_factura"}})
    monkeypatch.setattr(base_conocimiento, "relaciones_probadas", lambda: set())
    problemas = base_conocimiento.controlar(ONTO)
    assert any("factura.monto" in p for p in problemas)
    assert any("pago_cancela_factura" in p and "prueba" in p for p in problemas)


def test_la_documentacion_sigue_el_estandar():
    assert revisar_docs.main() == 0
