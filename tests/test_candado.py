import json

from sunfast import datos

ANA = datos.buscar_usuario("ana@uno.example", "UNO-DEMO-2026")
BETO = datos.buscar_usuario("beto@dos.example", "DOS-DEMO-2026")
OPS = datos.buscar_usuario("ops@equipo.example", "EQUIPO-DEMO-2026")


def test_mis_cargas_estado():
    for est in ("En tránsito", "en transito", "tránsito", "TRANSITO"):
        assert [v["folio"] for v in datos.mis_cargas(ANA, est)] == ["20418"]
    assert [v["folio"] for v in datos.mis_cargas(ANA, "entregadas")] == ["20390"]


def test_folio_numerico():
    assert datos.rastrear(ANA, 20418)["folio"] == "20418"
    assert datos.rastrear(ANA, 20431) is None


def test_candado_falla_cerrado():
    """Un campo nuevo en los datos no llega al cliente si no está en la lista blanca."""
    viaje = dict(datos.cargar()["viajes"][0], margen_real=0.3, notas_internas="secreto")
    v = datos.para_cliente(viaje, ANA)
    assert "margen_real" not in v and "notas_internas" not in v
    assert all(set(d) == {"nombre", "url"} for d in v["documentos"])


def test_ana_no_ve_ajenos():
    assert datos.rastrear(ANA, "20431") is None
    assert datos.rastrear(ANA, "99999") is None


def test_ana_rastrear_sin_internos():
    v = datos.rastrear(ANA, "#20418")
    assert "interno" not in v and "precio_cliente" not in v
    assert v["precio_mxn_sin_iva"] == 75000
    assert "Factura del proveedor.pdf" not in [d["nombre"] for d in v["documentos"]]
    s = json.dumps(v, ensure_ascii=False)
    assert "Transportes Alfa" not in s and "64000" not in s


def test_beto():
    assert datos.rastrear(BETO, "20431") is not None
    assert datos.rastrear(BETO, "20418") is None


def test_ops():
    assert len(datos.mis_cargas(OPS, None)) == 6
    assert "interno" in datos.rastrear(OPS, "20418")


def test_login():
    assert datos.buscar_usuario("ana@uno.example", "malo") is None
    assert datos.buscar_usuario(" ANA@UNO.example ", "UNO-DEMO-2026") is not None
