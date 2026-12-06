"""Servidor de autorización OAuth 2.1 de Sunfast (DCR + PKCE), persistido en SQLite.

El SDK `mcp` implementa los endpoints (/register, /authorize, /token, /revoke y metadatos) y la
verificación PKCE; este módulo aporta el almacenamiento y la pantalla de login (correo + código).
Los tokens se guardan solo como HMAC-SHA256 con TOKEN_SECRET.
"""

import hashlib
import hmac
import html
import json
import logging
import secrets
import sqlite3
import time

from mcp.server.auth.middleware.auth_context import get_access_token
from mcp.server.auth.provider import (
    AccessToken,
    AuthorizationCode,
    AuthorizationParams,
    RefreshToken,
    TokenError,
    construct_redirect_uri,
)
from mcp.shared.auth import OAuthClientInformationFull, OAuthToken
from pydantic import AnyUrl
from starlette.requests import Request
from starlette.responses import HTMLResponse, RedirectResponse, Response

from sunfast import config, datos
from sunfast.db import conectar
from sunfast.modelos import Usuario

log = logging.getLogger("sunfast.auth")

ACCESS_TTL = 30 * 24 * 3600  # largo a propósito: el juez no debe tener que reconectar
REFRESH_TTL = 90 * 24 * 3600
REQ_TTL = 600
CODE_TTL = 300


def _hash(token: str) -> str:
    return hmac.new(config.TOKEN_SECRET.encode(), token.encode(), hashlib.sha256).hexdigest()


def _token_vigente(token: str, tipo: str) -> sqlite3.Row | None:
    """Fila del token si existe, es del tipo pedido y no ha expirado."""
    with conectar() as c:
        r = c.execute("SELECT * FROM tokens WHERE hash=? AND tipo=?", (_hash(token), tipo)).fetchone()
    return r if r and r["expires_at"] >= time.time() else None


class CodigoSF(AuthorizationCode):
    """Código de autorización ligado al usuario que inició sesión."""

    email: str = ""
    nombre: str = ""
    empresa: str | None = None
    rol: str = "cliente"


class SunfastProvider:
    """Implementa OAuthAuthorizationServerProvider del SDK sobre SQLite."""

    # ---- clientes (registro dinámico) ----
    async def get_client(self, client_id: str) -> OAuthClientInformationFull | None:
        with conectar() as c:
            r = c.execute("SELECT data FROM clients WHERE client_id=?", (client_id,)).fetchone()
        return OAuthClientInformationFull.model_validate_json(r["data"]) if r else None

    async def register_client(self, client_info: OAuthClientInformationFull) -> None:
        with conectar() as c:
            c.execute(
                "INSERT OR REPLACE INTO clients VALUES (?,?)",
                (client_info.client_id, client_info.model_dump_json()),
            )
        log.info("cliente registrado client_id=%s", client_info.client_id)

    # ---- /authorize: guarda la petición y manda al formulario de login ----
    async def authorize(self, client: OAuthClientInformationFull, params: AuthorizationParams) -> str:
        rid = secrets.token_urlsafe(24)
        with conectar() as c:
            c.execute("DELETE FROM auth_requests WHERE expires_at<?", (time.time(),))
            c.execute(
                "INSERT INTO auth_requests VALUES (?,?,?,?,?,?,?,?,?)",
                (rid, client.client_id, str(params.redirect_uri),
                 int(params.redirect_uri_provided_explicitly), params.code_challenge,
                 params.state, json.dumps(params.scopes or []), params.resource,
                 time.time() + REQ_TTL),
            )
        log.info("authorize client_id=%s redirect_uri=%s", client.client_id, params.redirect_uri)
        return f"{config.BASE_URL}/login?req={rid}"

    # ---- códigos de autorización ----
    async def load_authorization_code(self, client, authorization_code: str) -> CodigoSF | None:
        with conectar() as c:
            r = c.execute("SELECT * FROM auth_codes WHERE code=?", (authorization_code,)).fetchone()
        if not r or r["client_id"] != client.client_id or r["expires_at"] < time.time():
            return None
        return CodigoSF(
            code=r["code"], scopes=json.loads(r["scopes"]), expires_at=r["expires_at"],
            client_id=r["client_id"], code_challenge=r["code_challenge"],
            redirect_uri=AnyUrl(r["redirect_uri"]),
            redirect_uri_provided_explicitly=bool(r["explicit"]), resource=r["resource"],
            subject=r["email"], email=r["email"], nombre=r["nombre"], empresa=r["empresa"], rol=r["rol"],
        )

    async def exchange_authorization_code(self, client, authorization_code: CodigoSF) -> OAuthToken:
        with conectar() as c:
            if not c.execute("DELETE FROM auth_codes WHERE code=?", (authorization_code.code,)).rowcount:
                raise TokenError("invalid_grant", "authorization code already used")
            a = authorization_code
            return self._emitir(c, client.client_id, a.scopes, a.resource, a.email, a.nombre, a.empresa, a.rol)

    # ---- tokens ----
    @staticmethod
    def _emitir(c, client_id, scopes, resource, email, nombre, empresa, rol) -> OAuthToken:
        """Emite un par access/refresh ligado al usuario (email, empresa, rol)."""
        acc, ref = secrets.token_urlsafe(32), secrets.token_urlsafe(32)
        ahora = time.time()
        for tok, tipo, ttl, pareja in ((acc, "access", ACCESS_TTL, ref), (ref, "refresh", REFRESH_TTL, acc)):
            c.execute(
                "INSERT INTO tokens VALUES (?,?,?,?,?,?,?,?,?,?,?)",
                (_hash(tok), tipo, client_id, json.dumps(scopes), resource, email, nombre,
                 empresa, rol, ahora + ttl, _hash(pareja)),
            )
        log.info("token emitido client_id=%s email=%s", client_id, email)
        return OAuthToken(
            access_token=acc, token_type="Bearer", expires_in=ACCESS_TTL,
            refresh_token=ref, scope=" ".join(scopes) or None,
        )

    async def load_access_token(self, token: str) -> AccessToken | None:
        r = _token_vigente(token, "access")
        if not r:
            return None
        return AccessToken(
            token=token, client_id=r["client_id"], scopes=json.loads(r["scopes"]),
            expires_at=int(r["expires_at"]), resource=r["resource"], subject=r["email"],
        )

    async def load_refresh_token(self, client, refresh_token: str) -> RefreshToken | None:
        r = _token_vigente(refresh_token, "refresh")
        if not r or r["client_id"] != client.client_id:
            return None
        return RefreshToken(
            token=refresh_token, client_id=r["client_id"], scopes=json.loads(r["scopes"]),
            expires_at=int(r["expires_at"]), resource=r["resource"], subject=r["email"],
        )

    async def exchange_refresh_token(self, client, refresh_token: RefreshToken, scopes: list[str]) -> OAuthToken:
        """Rota el par completo: el refresh usado y su access dejan de servir."""
        h = _hash(refresh_token.token)
        with conectar() as c:
            r = c.execute("SELECT * FROM tokens WHERE hash=?", (h,)).fetchone()
            if not r:
                raise TokenError("invalid_grant", "refresh token revoked")
            c.execute("DELETE FROM tokens WHERE hash IN (?,?)", (h, r["pareja"]))
            return self._emitir(
                c, client.client_id, scopes or refresh_token.scopes, r["resource"],
                r["email"], r["nombre"], r["empresa"], r["rol"],
            )

    async def revoke_token(self, token: AccessToken | RefreshToken) -> None:
        h = _hash(token.token)
        with conectar() as c:
            r = c.execute("SELECT pareja FROM tokens WHERE hash=?", (h,)).fetchone()
            c.execute("DELETE FROM tokens WHERE hash IN (?,?)", (h, r["pareja"] if r else h))


provider = SunfastProvider()


def usuario_actual() -> Usuario:
    """Usuario dueño del token de la petición en curso. La empresa sale SOLO de aquí."""
    at = get_access_token()
    r = _token_vigente(at.token, "access") if at else None
    if r is None:
        raise PermissionError("No autenticado")
    return Usuario(email=r["email"], nombre=r["nombre"], empresa=r["empresa"], rol=r["rol"])


# ---------- pantalla de login (/login) ----------

_PAGINA = """<!doctype html><html lang="es"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Sunfast · Inicia sesión</title>
<style>
body{{font-family:system-ui,sans-serif;background:#f4f6f8;margin:0;display:flex;min-height:100vh;align-items:center;justify-content:center}}
form{{background:#fff;padding:28px;border-radius:14px;width:min(92vw,380px);box-shadow:0 2px 12px #0002}}
h1{{font-size:22px;margin:0 0 18px}}label{{display:block;font-size:15px;margin:14px 0 6px}}
input{{width:100%;box-sizing:border-box;font-size:18px;padding:14px;border:1px solid #bbb;border-radius:10px}}
button{{width:100%;margin-top:22px;font-size:18px;padding:14px;border:0;border-radius:10px;background:#f59e0b;color:#000;font-weight:600}}
.e{{color:#b00020;margin:0 0 8px}}
</style></head><body><form method="post" action="/login">
<h1>Sunfast · Inicia sesión</h1>{error}
<input type="hidden" name="req" value="{req}">
<label for="email">Correo</label><input id="email" name="email" type="email" autocomplete="username" required value="{email}">
<label for="codigo">Código</label><input id="codigo" name="codigo" type="password" autocomplete="current-password" required>
<button type="submit">Entrar</button></form></body></html>"""


def _pagina(req: str, email: str = "", error: bool = False, status: int = 200) -> HTMLResponse:
    msg = '<p class="e">Correo o código incorrectos.</p>' if error else ""
    return HTMLResponse(
        _PAGINA.format(req=html.escape(req, quote=True), email=html.escape(email, quote=True), error=msg),
        status_code=status, headers={"Cache-Control": "no-store"},
    )


def _expirada() -> Response:
    return HTMLResponse("Solicitud expirada o inválida. Vuelve a conectar desde tu aplicación.", status_code=400)


def _solicitud_vigente(req: str) -> bool:
    with conectar() as c:
        r = c.execute("SELECT expires_at FROM auth_requests WHERE id=?", (req,)).fetchone()
    return bool(r) and r["expires_at"] >= time.time()


async def login_get(request: Request) -> Response:
    req = request.query_params.get("req", "")
    return _pagina(req) if _solicitud_vigente(req) else _expirada()


async def login_post(request: Request) -> Response:
    form = await request.form()
    req = str(form.get("req", ""))
    email = str(form.get("email", "")).strip()
    usuario = datos.buscar_usuario(email, str(form.get("codigo", "")))
    if usuario is None:
        if not _solicitud_vigente(req):
            return _expirada()
        log.info("login fallo email=%s", email)
        return _pagina(req, email, error=True, status=401)

    code = secrets.token_urlsafe(32)
    with conectar() as c:
        # Consumir la petición y emitir el código en la MISMA transacción: un doble envío del
        # formulario no puede generar dos códigos.
        r = c.execute("SELECT * FROM auth_requests WHERE id=?", (req,)).fetchone()
        if not r or r["expires_at"] < time.time():
            return _expirada()
        c.execute("DELETE FROM auth_requests WHERE id=?", (req,))
        c.execute("DELETE FROM auth_codes WHERE expires_at<?", (time.time(),))
        c.execute(
            "INSERT INTO auth_codes VALUES (?,?,?,?,?,?,?,?,?,?,?,?)",
            (code, r["client_id"], r["redirect_uri"], r["explicit"], r["code_challenge"],
             r["scopes"], r["resource"], usuario.email, usuario.nombre, usuario.empresa,
             usuario.rol, time.time() + CODE_TTL),
        )
    log.info("login ok email=%s", usuario.email)
    extra = {"state": r["state"]} if r["state"] else {}
    return RedirectResponse(
        construct_redirect_uri(r["redirect_uri"], code=code, **extra),
        status_code=302, headers={"Cache-Control": "no-store"},
    )
