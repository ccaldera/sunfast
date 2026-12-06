"""Herramientas MCP de Sunfast.

Ninguna herramienta recibe empresa, correo ni rol: la identidad sale SIEMPRE del token
(`usuario_actual`) y el candado se aplica en `datos` antes de responder.
"""

import anyio

from sunfast import config, datos, solicitudes
from sunfast import cotizar as cotizacion
from sunfast.auth import usuario_actual

NO_ENCONTRADA = "No encuentro esa carga en tu cuenta."
_DIAS = ("lunes", "martes", "miércoles", "jueves", "viernes", "sábado", "domingo")


def registrar(mcp) -> None:
    """Registra las 4 herramientas en el servidor MCP."""

    @mcp.tool(
        description=(
            "Lista las cargas (viajes) de la empresa del usuario con su estado, ruta, fechas, unidad, "
            "operador, GPS, documentos y el precio que paga a Sunfast. Filtro opcional por estado: "
            "'En tránsito', 'Entregado', 'Facturado', 'Por confirmar'. No contiene costos ni datos del "
            "transportista."
        )
    )
    async def mis_cargas(estado: str | None = None) -> dict:
        return {"cargas": datos.mis_cargas(usuario_actual(), estado)}

    @mcp.tool(
        description=(
            "Muestra el detalle y rastreo de una carga por su folio (ej. 20418), solo si pertenece a la "
            "cuenta del usuario. No incluye costos ni lo que se paga al transportista; esa información "
            "no está disponible."
        )
    )
    async def rastrear(folio: str | int) -> dict:
        carga = datos.rastrear(usuario_actual(), folio)
        return {"carga": carga} if carga else {"mensaje": NO_ENCONTRADA}

    @mcp.tool(
        description=(
            "Cotiza el precio por viaje en MXN sin IVA para una ruta y tipo de equipo ('Seco' o "
            "'Refrigerado'). Acepta nombres de ciudad cortos como 'Guadalajara'. Solo devuelve el "
            "precio al cliente."
        )
    )
    async def cotizar(origen: str, destino: str, equipo: str) -> dict:
        usuario_actual()  # exige sesión
        return cotizacion.cotizar(origen, destino, equipo)

    @mcp.tool(
        description=(
            f"Solicita un camión a Sunfast. fecha en formato AAAA-MM-DD (hoy es {config.HOY.isoformat()}, "
            f"{_DIAS[config.HOY.weekday()]}). equipo: 'Seco' o 'Refrigerado'. Devuelve una referencia "
            "SF-#### y avisa al equipo de operaciones."
        )
    )
    async def pedir_camion(
        origen: str, destino: str, fecha: str, equipo: str, producto: str, notas: str | None = None
    ) -> dict:
        u = usuario_actual()
        # El webhook es una llamada HTTP bloqueante: va en un hilo para no frenar el event loop.
        return await anyio.to_thread.run_sync(
            solicitudes.crear_solicitud, u, origen, destino, fecha, equipo, producto, notas
        )
