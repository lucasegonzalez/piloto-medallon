"""Contrato con el origen: bronce rechaza un archivo con otras columnas."""
import pytest

bronce = pytest.importorskip("bronce")   # necesita pyspark instalado (no Java)

CONTRATO = {"archivos": [{"patron": "carreras.csv", "columnas": ["id", "nombre", "cuota_mensual"]},
                         {"patron": "pagos*.csv", "columnas": ["nro_pago", "monto"]}]}


@pytest.fixture
def origen(tmp_path, monkeypatch):
    monkeypatch.setattr(bronce, "ORIGEN", tmp_path)
    return tmp_path


def test_columnas_como_en_el_contrato(origen):
    (origen / "carreras.csv").write_text("id,nombre,cuota_mensual\n1,X,10\n")
    assert bronce.revisar_contrato("carreras.csv", CONTRATO) is None


def test_columna_renombrada(origen):
    (origen / "carreras.csv").write_text("id,nombre,cuota\n1,X,10\n")
    assert bronce.revisar_contrato("carreras.csv", CONTRATO) == "faltan cuota_mensual; sobran cuota"


def test_patron_para_incrementales(origen):
    (origen / "pagos_inc_20261216.csv").write_text("nro_pago,monto\nP1,10\n")
    assert bronce.revisar_contrato("pagos_inc_20261216.csv", CONTRATO) is None


def test_archivo_sin_contrato(origen):
    (origen / "becas.csv").write_text("a\n1\n")
    assert "no está en el contrato" in bronce.revisar_contrato("becas.csv", CONTRATO)
