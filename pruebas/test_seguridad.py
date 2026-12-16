"""Clasificación por nombre, política de acceso, clave de seudónimos y detección de secretos."""
import stat

import pytest

import leer_clasificacion
import revisar_seguridad
import secreto


@pytest.mark.parametrize("columna,clase", [
    ("dni", "personal"), ("email", "personal"), ("fecha_nacimiento", "personal"),
    ("carrera_nombre", "interno"), ("monto", "interno"), ("diagnostico_salud", "sensible"),
])
def test_clasificacion_por_nombre(columna, clase):
    assert leer_clasificacion.por_nombre(columna) == clase


def test_politica_con_tratamiento_invalido_frena(tmp_path, monkeypatch):
    p = tmp_path / "politica.yml"
    p.write_text("roles:\n  tablero: {personal: mostrar}\npublicar: tablero\n")
    monkeypatch.setattr(leer_clasificacion, "POLITICA", p)
    with pytest.raises(SystemExit):
        leer_clasificacion.leer_politica()


def test_politica_por_defecto_cerrada(tmp_path, monkeypatch):
    p = tmp_path / "politica.yml"
    p.write_text("roles:\n  tablero: {publico: ver}\npublicar: tablero\n")
    monkeypatch.setattr(leer_clasificacion, "POLITICA", p)
    roles = leer_clasificacion.leer_politica()["roles"]
    assert roles["tablero"]["personal"] == "ocultar" and roles["tablero"]["sensible"] == "ocultar"


def test_clave_nueva_con_permisos_600(tmp_path, monkeypatch):
    monkeypatch.delenv("CLAVE_SEUDONIMO", raising=False)
    monkeypatch.setattr(secreto, "ARCHIVO", tmp_path / "clave")
    k = secreto.clave()
    assert len(k) == 64 and secreto.clave() == k                      # estable
    assert stat.S_IMODE((tmp_path / "clave").stat().st_mode) == 0o600


@pytest.mark.parametrize("texto", [
    "aws_access_key_id = AKIA" + "ABCDEFGHIJKLMNOP",
    "-----BEGIN RSA " + "PRIVATE KEY-----",
    "pass" + "word = " + '"' + "supersecreta" + '"',   # armado en partes para no ser él mismo un hallazgo
    "gh" + "p_" + "a" * 36,
])
def test_detecta_secretos(texto):
    assert any(p.search(texto) for _, p in revisar_seguridad.SECRETOS)


@pytest.mark.parametrize("ruta,es_secreto", [
    (".env", True), ("config/.env.prod", True), ("certs/clave.pem", True),
    (".env.example", False), ("docs/estandares.md", False),
])
def test_archivos_de_secretos(ruta, es_secreto):
    assert bool(revisar_seguridad.ARCHIVOS_SECRETOS.search(ruta)) is es_secreto
