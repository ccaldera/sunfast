"""Solicitudes de camión: se guardan en SQLite y se avisa al equipo por webhook."""

import logging
from datetime import date, datetime, timezone

import httpx

from sunfast import config, db
from sunfast.modelos import Usuario

log = logging.getLogger(__name__)

_SCHEMA = """CREATE TABLE IF NOT EXISTS solicitudes (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    referencia TEXT UNIQUE,
    empresa TEXT, solicitante_nombre TEXT, solicitante_email TEXT,
    origen TEXT, destino TEXT, fecha TEXT, equipo TEXT, producto TEXT,
    notas TEXT, creado_en TEXT, webhook_ok INTEGER)"""


def _enviar_webhook(payload: dict) -> bool:
    url = config.WEBHOOK_URL
    if not url:
        log.warning("WEBHOOK_URL vacío: no se envió el aviso de %s", payload["referencia"])
        return False
    try:
        r = httpx.post(url, json=payload, timeout=5)
        if 200 <= r.status_code < 300:
            return True
        log.warning("Webhook respondió %s para %s", r.status_code, payload["referencia"])
    except Exception as e:  # noqa: BLE001
        log.warning("Falló el webhook para %s: %s", payload["referencia"], e)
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
    from sunfast import datos

    eq = datos.resolver_equipo(equipo or "")
    if eq is None:
        return {"ok": False, "mensaje": "Indica el equipo: 'Seco' o 'Refrigerado'."}
    try:
        f = date.fromisoformat((fecha or "").strip())
    except ValueError:
        return {"ok": False, "mensaje": "Indica la fecha en formato AAAA-MM-DD."}
    producto = (producto or "").strip()
    if not producto:
        return {"ok": False, "mensaje": "Indica qué producto vas a mover."}
    org = datos.resolver_ciudad(origen or "") or (origen or "").strip()
    dst = datos.resolver_ciudad(destino or "") or (destino or "").strip()
    if not org or not dst:
        return {"ok": False, "mensaje": "Indica origen y destino."}
    notas = (notas or "").strip() or None
    empresa = usuario.empresa or "Sunfast (equipo)"
    fecha_iso = f.isoformat()

    with db.conectar() as con:
        con.execute(_SCHEMA)
        cur = con.execute(
            "INSERT INTO solicitudes (empresa, solicitante_nombre, solicitante_email, origen,"
            " destino, fecha, equipo, producto, notas, creado_en, webhook_ok)"
            " VALUES (?,?,?,?,?,?,?,?,?,?,0)",
            (empresa, usuario.nombre, usuario.email, org, dst, fecha_iso, eq, producto, notas,
             datetime.now(timezone.utc).isoformat()),
        )
        rowid = cur.lastrowid
        ref = f"SF-{rowid:04d}"
        con.execute("UPDATE solicitudes SET referencia=? WHERE id=?", (ref, rowid))

    ruta = f"{org} → {dst}"
    texto = (
        f"🚚 Nueva solicitud {ref}\nEmpresa: {empresa}\n"
        f"Solicitante: {usuario.nombre} ({usuario.email})\nRuta: {ruta}\n"
        f"Fecha: {fecha_iso}\nEquipo: {eq}\nProducto: {producto}"
    )
    if notas:
        texto += f"\nNotas: {notas}"
    payload = {
        "content": texto, "text": texto, "referencia": ref, "empresa": empresa,
        "solicitante": usuario.nombre, "email": usuario.email, "origen": org,
        "destino": dst, "ruta": ruta, "fecha": fecha_iso, "equipo": eq,
        "producto": producto, "notas": notas,
    }
    ok = _enviar_webhook(payload)
    if ok:
        with db.conectar() as con:
            con.execute("UPDATE solicitudes SET webhook_ok=1 WHERE id=?", (rowid,))

    if ok:
        msg = f"Solicitud {ref} registrada. El equipo de Sunfast ya recibió el aviso y te confirmará el camión."
    else:
        msg = f"Solicitud {ref} registrada. No pude avisar al equipo automáticamente; quedó guardada y la revisarán."
    return {
        "ok": True, "referencia": ref, "empresa": empresa, "origen": org, "destino": dst,
        "fecha": fecha_iso, "equipo": eq, "producto": producto, "aviso_enviado": ok,
        "mensaje": msg,
    }
