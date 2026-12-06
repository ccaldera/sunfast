import sqlite3

import httpx
import pytest

from sunfast import config, db, solicitudes
from sunfast.modelos import Usuario

ANA = Usuario("ana@uno.example", "Ana Ríos", "Agrícola Demo Uno", "cliente")
OPS = Usuario("ops@equipo.example", "Operaciones", None, "equipo")


class Resp:
    def __init__(self, status=200):
        self.status_code = status


@pytest.fixture
def avisos(monkeypatch, tmp_path):
    """Base temporal + webhook falso. Devuelve la lista de avisos enviados."""
    monkeypatch.setattr(config, "DB_PATH", str(tmp_path / "t.db"))
    monkeypatch.setattr(config, "WEBHOOK_URL", "https://example.test/hook")
    db.inicializar()
    enviados = []

    def fake_post(url, json=None, timeout=None):
        enviados.append((url, json))
        return Resp(200)

    monkeypatch.setattr(httpx, "post", fake_post)
    return enviados


def _pedir(u=ANA, fecha="2026-12-07", producto="Uva de mesa", notas=None, origen="Hermosillo"):
    return solicitudes.crear_solicitud(u, origen, "Tijuana", fecha, "refrigerado", producto, notas)


def test_caso_del_juez(avisos):
    r = _pedir()
    assert r["ok"] and r["referencia"] == "SF-0001" and r["aviso_enviado"] is True
    url, p = avisos[0]
    assert url == "https://example.test/hook"
    assert p["empresa"] == "Agrícola Demo Uno"
    assert p["ruta"] == "Hermosillo, Son. → Tijuana, B.C."
    assert (p["fecha"], p["equipo"], p["producto"]) == ("2026-12-07", "Refrigerado", "Uva de mesa")
    assert p["content"] == p["text"] and "SF-0001" in p["content"]


def test_referencias_consecutivas(avisos):
    assert [_pedir()["referencia"] for _ in range(3)] == ["SF-0001", "SF-0002", "SF-0003"]


def test_webhook_caido_guarda_igual(avisos, monkeypatch):
    def caido(*a, **k):
        raise httpx.ConnectError("sin red")

    monkeypatch.setattr(httpx, "post", caido)
    r = _pedir()
    assert r["ok"] and r["aviso_enviado"] is False
    fila = sqlite3.connect(config.DB_PATH).execute("SELECT referencia, webhook_ok FROM solicitudes").fetchone()
    assert fila == ("SF-0001", 0)


def test_webhook_no_2xx(avisos, monkeypatch):
    monkeypatch.setattr(httpx, "post", lambda *a, **k: Resp(500))
    assert _pedir()["aviso_enviado"] is False


def test_fecha_con_formato_invalido(avisos):
    r = _pedir(fecha="7 de diciembre")
    assert r["ok"] is False and "AAAA-MM-DD" in r["mensaje"]


def test_fecha_pasada_rechazada(avisos):
    r = _pedir(fecha="2025-12-07")
    assert r["ok"] is False and "ya pasó" in r["mensaje"]
    assert avisos == []


def test_equipo_invalido(avisos):
    r = solicitudes.crear_solicitud(ANA, "Hermosillo", "Tijuana", "2026-12-07", "xyz", "Uva")
    assert r["ok"] is False


def test_equipo_sin_empresa(avisos):
    assert _pedir(OPS)["empresa"] == "Sunfast (equipo)"


def test_ciudad_con_estado(avisos):
    assert _pedir(origen="Hermosillo, Sonora")["origen"] == "Hermosillo, Son."


def test_aviso_sin_menciones_y_acotado(avisos):
    _pedir(producto="@everyone urgente", notas="x" * 5000)
    _, p = avisos[0]
    assert p["allowed_mentions"] == {"parse": []}
    assert len(p["content"]) <= solicitudes.LIMITE_DISCORD
