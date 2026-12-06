"""Cotización automática: promedio de los 3 costos vigentes más bajos + margen."""

from datetime import date, timedelta
from decimal import ROUND_CEILING, Decimal

from . import config, datos


def calcular_precio(costos, origen, destino, equipo, hoy: date, margen: Decimal) -> int | None:
    por_prov: dict[str, tuple[date, int]] = {}
    for c in costos:
        if c["origen"] != origen or c["destino"] != destino or c["equipo"] != equipo:
            continue
        f = date.fromisoformat(c["fecha"])
        if f + timedelta(days=int(c["vigencia_dias"])) < hoy:
            continue
        prev = por_prov.get(c["proveedor"])
        if prev is None or f > prev[0]:
            por_prov[c["proveedor"]] = (f, c["costo"])
    if len(por_prov) < 3:
        return None
    bajos = sorted(Decimal(str(v[1])) for v in por_prov.values())[:3]
    precio = (sum(bajos) / 3) / (1 - Decimal(margen))
    return int(precio.to_integral_value(rounding=ROUND_CEILING))


def cotizar(origen: str, destino: str, equipo: str) -> dict:
    o = datos.resolver_ciudad(origen)
    d = datos.resolver_ciudad(destino)
    for texto, canon in ((origen, o), (destino, d)):
        if canon is None:
            return {
                "ok": False,
                "mensaje": f"No reconozco la ciudad '{texto}'. Ciudades con servicio: "
                + ", ".join(datos.ciudades())
                + ".",
            }
    e = datos.resolver_equipo(equipo)
    if e is None:
        return {
            "ok": False,
            "mensaje": f"No reconozco el equipo '{equipo}'. Equipos disponibles: Seco o Refrigerado.",
        }
    precio = calcular_precio(
        datos.cargar().get("costos_proveedor", []), o, d, e, config.HOY, config.MARGEN
    )
    if precio is None:
        return {
            "ok": False,
            "mensaje": "No tengo precio automático para esa ruta y equipo. "
            "El equipo de Sunfast te enviará la cotización manualmente.",
        }
    return {
        "ok": True,
        "origen": o,
        "destino": d,
        "equipo": e,
        "precio_mxn": precio,
        "precio_texto": f"${precio:,} MXN por viaje, sin IVA",
    }
