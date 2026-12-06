import json
from datetime import date
from decimal import Decimal

import pytest

from sunfast import config, datos
from sunfast.cotizar import calcular_precio, cotizar

C = datos.cargar()["costos_proveedor"]
G, E, H, T, CU = (
    "Guadalajara, Jal.", "Ensenada, B.C.", "Hermosillo, Son.", "Tijuana, B.C.", "Culiacán, Sin.",
)


def test_gdl_ensenada_seco():
    assert calcular_precio(C, G, E, "Seco", config.HOY, config.MARGEN) == 75000


def test_hermosillo_tijuana_refri():
    assert calcular_precio(C, H, T, "Refrigerado", config.HOY, config.MARGEN) == 50000


def test_culiacan_solo_dos():
    assert calcular_precio(C, CU, E, "Seco", config.HOY, config.MARGEN) is None
    assert cotizar("Culiacán", "Ensenada", "seco")["ok"] is False


def test_margen_parametro():
    assert calcular_precio(C, G, E, "Seco", date(2026, 12, 5), Decimal("0.20")) == 82500


def test_cotizar_sin_fugas():
    r = cotizar("guadalajara", "ensenada", "seco")
    assert r["ok"] and r["precio_mxn"] == 75000
    assert r["precio_texto"] == "$75,000 MXN por viaje, sin IVA"
    s = json.dumps(r, ensure_ascii=False)
    for x in ("Alfa", "Beta", "Gamma", "Delta", "costo", "margen", "0.12"):
        assert x not in s


def test_no_reconocidos():
    assert "No reconozco la ciudad 'Narnia'" in cotizar("Narnia", "Ensenada", "seco")["mensaje"]
    assert not cotizar("guadalajara", "ensenada", "xyz")["ok"]


def test_margen_float_y_rango():
    assert calcular_precio(C, G, E, "Seco", config.HOY, 0.12) == 75000
    for malo in ("1", "1.2", "-0.1"):
        with pytest.raises(ValueError):
            calcular_precio(C, G, E, "Seco", config.HOY, malo)
    with pytest.raises(config.ConfigError):
        config._margen("1")


def test_ciudades_con_estado():
    assert cotizar("Guadalajara, Jalisco", "Ensenada, Baja California", "seco")["precio_mxn"] == 75000
    assert datos.resolver_ciudad("Tijuana B.C.") == T
    assert datos.resolver_ciudad("ensen") == E
    assert datos.resolver_ciudad("Narnia") is None


def test_resolvers():
    assert datos.resolver_ciudad("GUADALAJARA") == G
    assert datos.resolver_equipo("Reefer") == "Refrigerado"
    assert datos.resolver_equipo("caja seca") == "Seco"
