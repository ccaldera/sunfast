import sqlite3
import sys
from pathlib import Path

import httpx
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from sunfast import config, solicitudes  # noqa: E402
from sunfast.modelos import Usuario  # noqa: E402

ANA = Usuario("ana@uno.example", "Ana Ríos", "Agrícola Demo Uno", "cliente")
OPS = Usuario("ops@sunfast.example", "Ops", None, "equipo")


class Resp:
    def __init__(self, status=200):
        self.status_code = status


@pytest.fixture
def env(monkeypatch, tmp_path):
    try:
        from sunfast import datos  # noqa: F401
    except ImportError:  # respaldo mientras datos.py no exista
        import types

        falso = types.ModuleType("sunfast.datos")
        ciudades = {"hermosillo": "Hermosillo, Son.", "tijuana": "Tijuana, B.C."}
        equipos = {"refrigerado": "Refrigerado", "seco": "Seco"}
        falso.resolver_ciudad = lambda t: ciudades.get(t.strip().lower())
        falso.resolver_equipo = lambda t: equipos.get(t.strip().lower())
        monkeypatch.setitem(sys.modules, "sunfast.datos", falso)
        import sunfast

        monkeypatch.setattr(sunfast, "datos", falso, raising=False)
    monkeypatch.setattr(config, "DB_PATH", str(tmp_path / "t.db"))
    monkeypatch.setattr(config, "WEBHOOK_URL", "https://example.test/hook")
    llamadas = []

    def fake_post(url, json=None, timeout=None):
        llamadas.append((url, json))
        return Resp(200)

    monkeypatch.setattr(httpx, "post", fake_post)
    return llamadas


def _pedir(u=ANA, fecha="2026-12-07"):
    return solicitudes.crear_solicitud(
        u, "Hermosillo", "Tijuana", fecha, "refrigerado", "Uva de mesa"
    )


def test_primera_solicitud(env):
    r = _pedir()
    assert r["ok"] and r["referencia"] == "SF-0001" and r["aviso_enviado"] is True
    assert r["equipo"] == "Refrigerado"
    url, p = env[0]
    assert url == "https://example.test/hook"
    assert p["empresa"] == "Agrícola Demo Uno"
    assert p["ruta"] == "Hermosillo, Son. → Tijuana, B.C."
    assert p["equipo"] == "Refrigerado" and p["producto"] == "Uva de mesa"
    assert p["fecha"] == "2026-12-07" and p["content"] == p["text"]
    assert "SF-0001" in p["content"]


def test_consecutivas(env):
    assert _pedir()["referencia"] == "SF-0001"
    assert _pedir()["referencia"] == "SF-0002"


def test_webhook_falla(env, monkeypatch):
    def boom(*a, **k):
        raise httpx.ConnectError("sin red")

    monkeypatch.setattr(httpx, "post", boom)
    r = _pedir()
    assert r["ok"] and r["aviso_enviado"] is False
    row = sqlite3.connect(config.DB_PATH).execute(
        "SELECT referencia, webhook_ok FROM solicitudes"
    ).fetchone()
    assert row == ("SF-0001", 0)


def test_webhook_no_2xx(env, monkeypatch):
    monkeypatch.setattr(httpx, "post", lambda *a, **k: Resp(500))
    assert _pedir()["aviso_enviado"] is False


def test_fecha_invalida(env):
    r = _pedir(fecha="7 de diciembre")
    assert r["ok"] is False and "AAAA-MM-DD" in r["mensaje"]


def test_equipo_invalido(env):
    r = solicitudes.crear_solicitud(ANA, "Hermosillo", "Tijuana", "2026-12-07", "xyz", "Uva")
    assert r["ok"] is False


def test_ops_sin_empresa(env):
    assert _pedir(OPS)["empresa"] == "Sunfast (equipo)"
