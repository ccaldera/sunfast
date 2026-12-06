"""Solicitudes de camión: se guardan con referencia consecutiva y se avisa al equipo por webhook."""

import logging
from datetime import date, datetime, timezone

import httpx

from sunfast import config, datos, db
from sunfast.modelos import Usuario

log = logging.getLogger(__name__)

EMPRESA_EQUIPO = "Sunfast (equipo)"
LIMITE_DISCORD = 2000  # caracteres máximos de `content` en un webhook de Discord


def _validar(origen: str, destino: str, fecha: str, equipo: str, producto: str) -> dict | str:
    """Normaliza los datos de la solicitud. Devuelve un dict limpio o un mensaje de error."""
    eq = datos.resolver_equipo(equipo)
    if eq is None:
        return "Indica el equipo: 'Seco' o 'Refrigerado'."
    try:
        f = date.fromisoformat(fecha.strip())
    except ValueError:
        return "Indica la fecha en formato AAAA-MM-DD."
    if f < config.HOY:
        return f"La fecha {f.isoformat()} ya pasó; hoy es {config.HOY.isoformat()}."
    producto = producto.strip()
    if not producto:
        return "Indica qué producto vas a mover."
    org = datos.resolver_ciudad(origen) or origen.strip()  # se permiten rutas nuevas
    dst = datos.resolver_ciudad(destino) or destino.strip()
    if not org or not dst:
        return "Indica origen y destino."
    return {"origen": org, "destino": dst, "fecha": f.isoformat(), "equipo": eq, "producto": producto}


def _guardar(usuario: Usuario, empresa: str, s: dict, notas: str | None) -> tuple[int, str]:
    """Inserta la solicitud y le asigna la referencia SF-#### dentro de la misma transacción."""
    with db.conectar() as con:
        cur = con.execute(
            "INSERT INTO solicitudes (empresa, solicitante_nombre, solicitante_email, origen, destino,"
            " fecha, equipo, producto, notas, creado_en, webhook_ok) VALUES (?,?,?,?,?,?,?,?,?,?,0)",
            (empresa, usuario.nombre, usuario.email, s["origen"], s["destino"], s["fecha"],
             s["equipo"], s["producto"], notas, datetime.now(timezone.utc).isoformat()),
        )
        rowid = cur.lastrowid
        referencia = f"SF-{rowid:04d}"
        con.execute("UPDATE solicitudes SET referencia=? WHERE id=?", (referencia, rowid))
    return rowid, referencia


def _payload(referencia: str, empresa: str, usuario: Usuario, s: dict, notas: str | None) -> dict:
    """Aviso legible para Discord (`content`), Slack (`text`) y webhook.site (campos sueltos)."""
    ruta = f"{s['origen']} → {s['destino']}"
    texto = (
        f"🚚 Nueva solicitud {referencia}\nEmpresa: {empresa}\n"
        f"Solicitante: {usuario.nombre} ({usuario.email})\nRuta: {ruta}\n"
        f"Fecha: {s['fecha']}\nEquipo: {s['equipo']}\nProducto: {s['producto']}"
    )
    if notas:
        texto += f"\nNotas: {notas}"
    texto = texto[:LIMITE_DISCORD]
    return {
        "content": texto,
        "text": texto,
        "allowed_mentions": {"parse": []},  # el texto del cliente no puede hacer @everyone
        "referencia": referencia,
        "empresa": empresa,
        "solicitante": usuario.nombre,
        "email": usuario.email,
        "ruta": ruta,
        **s,
        "notas": notas,
    }


def _enviar_webhook(payload: dict) -> bool:
    if not config.WEBHOOK_URL:
        log.warning("WEBHOOK_URL vacío: no se envió el aviso de %s", payload["referencia"])
        return False
    try:
        r = httpx.post(config.WEBHOOK_URL, json=payload, timeout=5)
    except Exception as e:  # noqa: BLE001 — un aviso fallido nunca debe tumbar la solicitud
        log.warning("Falló el webhook para %s: %s", payload["referencia"], e)
        return False
    if 200 <= r.status_code < 300:
        return True
    log.warning("El webhook respondió %s para %s", r.status_code, payload["referencia"])
    return False


def crear_solicitud(
    usuario: Usuario,
    origen: str,
    destino: str,
    fecha: str,
    equipo: str,
    producto: str,
    notas: str | None = None,
) -> dict:
    """Valida, guarda (SF-0001, SF-0002...) y después avisa al equipo. Si el aviso falla, la
    solicitud queda guardada igual y la respuesta lo dice."""
    s = _validar(origen, destino, fecha, equipo, producto)
    if isinstance(s, str):
        return {"ok": False, "mensaje": s}
    notas = (notas or "").strip() or None
    empresa = usuario.empresa or EMPRESA_EQUIPO

    rowid, referencia = _guardar(usuario, empresa, s, notas)
    aviso = _enviar_webhook(_payload(referencia, empresa, usuario, s, notas))
    if aviso:
        with db.conectar() as con:
            con.execute("UPDATE solicitudes SET webhook_ok=1 WHERE id=?", (rowid,))
        mensaje = f"Solicitud {referencia} registrada. El equipo de Sunfast ya recibió el aviso y te confirmará el camión."
    else:
        mensaje = f"Solicitud {referencia} registrada. No pude avisar al equipo automáticamente; quedó guardada y la revisarán."
    return {"ok": True, "referencia": referencia, "empresa": empresa, **s, "aviso_enviado": aviso, "mensaje": mensaje}
