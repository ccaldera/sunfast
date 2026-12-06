"""Cotización automática: promedio de los 3 costos vigentes más bajos dividido entre (1 - margen).

Solo devuelve el precio al cliente: nunca costos, proveedores ni el margen.
"""

from datetime import date, timedelta
from decimal import ROUND_CEILING, Decimal

from sunfast import config, datos

MINIMO_COSTOS = 3


def calcular_precio(
    costos: list[dict], origen: str, destino: str, equipo: str, hoy: date, margen: Decimal | str
) -> int | None:
    """Función pura. `precio = ceil(promedio(3 costos más bajos) / (1 - margen))`.

    - Solo costos del mismo origen, destino y equipo.
    - Solo vigentes: `fecha + vigencia_dias >= hoy`.
    - De cada proveedor, solo su costo más reciente.
    - Con menos de 3 costos no hay precio automático (None).
    """
    margen = Decimal(str(margen))
    if not Decimal(0) <= margen < Decimal(1):
        raise ValueError(f"margen fuera de rango [0, 1): {margen}")

    reciente: dict[str, tuple[date, int]] = {}
    for c in costos:
        if (c["origen"], c["destino"], c["equipo"]) != (origen, destino, equipo):
            continue
        fecha = date.fromisoformat(c["fecha"])
        if fecha + timedelta(days=int(c["vigencia_dias"])) < hoy:
            continue
        previo = reciente.get(c["proveedor"])
        if previo is None or fecha > previo[0]:
            reciente[c["proveedor"]] = (fecha, c["costo"])

    if len(reciente) < MINIMO_COSTOS:
        return None
    bajos = sorted(Decimal(costo) for _, costo in reciente.values())[:MINIMO_COSTOS]
    precio = sum(bajos) / MINIMO_COSTOS / (1 - margen)
    return int(precio.to_integral_value(rounding=ROUND_CEILING))


def cotizar(origen: str, destino: str, equipo: str) -> dict:
    """Cotiza con nombres flexibles ('Guadalajara', 'seco', 'refri') y el MARGEN configurado."""
    o, d = datos.resolver_ciudad(origen), datos.resolver_ciudad(destino)
    for texto, canon in ((origen, o), (destino, d)):
        if canon is None:
            return {
                "ok": False,
                "mensaje": f"No reconozco la ciudad '{texto}'. "
                f"Ciudades con servicio: {', '.join(datos.ciudades())}.",
            }
    e = datos.resolver_equipo(equipo)
    if e is None:
        return {"ok": False, "mensaje": f"No reconozco el equipo '{equipo}'. Usa 'Seco' o 'Refrigerado'."}

    precio = calcular_precio(datos.cargar().get("costos_proveedor", []), o, d, e, config.HOY, config.MARGEN)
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
