"""Herramientas MCP de Sunfast. La identidad sale SIEMPRE del token (usuario_actual)."""

import anyio

from sunfast import cotizar as _cotizar
from sunfast import datos, solicitudes
from sunfast.auth import usuario_actual


def registrar(mcp) -> None:
    @mcp.tool(
        description=(
            "Lista las cargas (viajes) de la empresa del usuario con su estado, ruta, fechas, unidad, "
            "operador, GPS y documentos. Filtro opcional por estado: 'En tránsito', 'Entregado', "
            "'Facturado', 'Por confirmar'. No contiene costos ni datos del transportista."
        )
    )
    async def mis_cargas(estado: str | None = None) -> dict:
        u = usuario_actual()
        return {"cargas": datos.mis_cargas(u, estado)}

    @mcp.tool(
        description=(
            "Muestra el detalle y rastreo de una carga por su folio (ej. 20418), solo si pertenece a la "
            "cuenta del usuario. No incluye costos ni lo que se paga al transportista; esa información "
            "no está disponible."
        )
    )
    async def rastrear(folio: str) -> dict:
        u = usuario_actual()
        r = datos.rastrear(u, folio)
        if r is None:
            return {"mensaje": "No encuentro esa carga en tu cuenta."}
        return {"carga": r}

    @mcp.tool(
        description=(
            "Cotiza el precio por viaje en MXN sin IVA para una ruta y tipo de equipo ('Seco' o "
            "'Refrigerado'). Acepta nombres de ciudad cortos como 'Guadalajara'. Solo devuelve el "
            "precio al cliente."
        )
    )
    async def cotizar(origen: str, destino: str, equipo: str) -> dict:
        usuario_actual()
        return _cotizar.cotizar(origen, destino, equipo)

    @mcp.tool(
        description=(
            "Solicita un camión a Sunfast. fecha en formato YYYY-MM-DD (hoy es 2026-12-05). equipo: "
            "'Seco' o 'Refrigerado'. Devuelve una referencia SF-#### y avisa al equipo de operaciones."
        )
    )
    async def pedir_camion(
        origen: str, destino: str, fecha: str, equipo: str, producto: str, notas: str | None = None
    ) -> dict:
        u = usuario_actual()
        return await anyio.to_thread.run_sync(
            lambda: solicitudes.crear_solicitud(u, origen, destino, fecha, equipo, producto, notas)
        )
