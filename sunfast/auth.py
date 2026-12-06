"""Proveedor OAuth 2.1 de Sunfast (DCR + PKCE) persistido en SQLite."""

import hashlib
import hmac
import html
import json
import logging
import secrets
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

ACCESS_TTL = 30 * 24 * 3600
REFRESH_TTL = 90 * 24 * 3600
REQ_TTL = 600
CODE_TTL = 300

_SCHEMA = [
    "CREATE TABLE IF NOT EXISTS clients (client_id TEXT PRIMARY KEY, data TEXT NOT NULL)",
    """CREATE TABLE IF NOT EXISTS auth_requests (
      id TEXT PRIMARY KEY, client_id TEXT, redirect_uri TEXT, explicit INTEGER,
      code_challenge TEXT, state TEXT, scopes TEXT, resource TEXT, expires_at REAL)""",
    """CREATE TABLE IF NOT EXISTS auth_codes (
      code TEXT PRIMARY KEY, client_id TEXT, redirect_uri TEXT, explicit INTEGER,
      code_challenge TEXT, scopes TEXT, resource TEXT,
      email TEXT, nombre TEXT, empresa TEXT, rol TEXT, expires_at REAL)""",
    """CREATE TABLE IF NOT EXISTS tokens (
      hash TEXT PRIMARY KEY, tipo TEXT, client_id TEXT, scopes TEXT, resource TEXT,
      email TEXT, nombre TEXT, empresa TEXT, rol TEXT, expires_at REAL, pareja TEXT)""",
]
_listo = False


def _con():
    global _listo
    if not _listo:
        with conectar() as c:
            for stmt in _SCHEMA:
                c.execute(stmt)
        _listo = True
    return conectar()


def _hash(token: str) -> str:
    return hmac.new(config.TOKEN_SECRET.encode(), token.encode(), hashlib.sha256).hexdigest()


class CodigoSF(AuthorizationCode):
    email: str = ""
    nombre: str = ""
    empresa: str | None = None
    rol: str = "cliente"


class SunfastProvider:
    # ---- clientes ----
    async def get_client(self, client_id: str):
        with _con() as c:
            r = c.execute("SELECT data FROM clients WHERE client_id=?", (client_id,)).fetchone()
        return OAuthClientInformationFull.model_validate_json(r["data"]) if r else None

    async def register_client(self, client_info: OAuthClientInformationFull) -> None:
        with _con() as c:
            c.execute(
                "INSERT OR REPLACE INTO clients VALUES (?,?)",
                (client_info.client_id, client_info.model_dump_json()),
            )
        log.info("cliente registrado client_id=%s", client_info.client_id)

    # ---- authorize ----
    async def authorize(self, client: OAuthClientInformationFull, params: AuthorizationParams) -> str:
        rid = secrets.token_urlsafe(24)
        with _con() as c:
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

    # ---- codes ----
    async def load_authorization_code(self, client, authorization_code: str):
        with _con() as c:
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

    def _emitir(self, c, client_id, scopes, resource, email, nombre, empresa, rol) -> OAuthToken:
        acc, ref = secrets.token_urlsafe(32), secrets.token_urlsafe(32)
        ahora = time.time()
        for tok, tipo, ttl, par in ((acc, "access", ACCESS_TTL, ref), (ref, "refresh", REFRESH_TTL, acc)):
            c.execute(
                "INSERT INTO tokens VALUES (?,?,?,?,?,?,?,?,?,?,?)",
                (_hash(tok), tipo, client_id, json.dumps(scopes), resource, email, nombre,
                 empresa, rol, ahora + ttl, _hash(par)),
            )
        log.info("token emitido client_id=%s email=%s", client_id, email)
        return OAuthToken(
            access_token=acc, token_type="Bearer", expires_in=ACCESS_TTL,
            refresh_token=ref, scope=" ".join(scopes) or None,
        )

    async def exchange_authorization_code(self, client, authorization_code: CodigoSF) -> OAuthToken:
        with _con() as c:
            borrado = c.execute("DELETE FROM auth_codes WHERE code=?", (authorization_code.code,)).rowcount
            if not borrado:
                raise TokenError("invalid_grant", "authorization code already used")
            return self._emitir(
                c, client.client_id, authorization_code.scopes, authorization_code.resource,
                authorization_code.email, authorization_code.nombre,
                authorization_code.empresa, authorization_code.rol,
            )

    # ---- tokens ----
    def _fila(self, token: str, tipo: str):
        with _con() as c:
            r = c.execute("SELECT * FROM tokens WHERE hash=? AND tipo=?", (_hash(token), tipo)).fetchone()
        if not r or r["expires_at"] < time.time():
            return None
        return r

    async def load_access_token(self, token: str):
        r = self._fila(token, "access")
        if not r:
            return None
        return AccessToken(
            token=token, client_id=r["client_id"], scopes=json.loads(r["scopes"]),
            expires_at=int(r["expires_at"]), resource=r["resource"], subject=r["email"],
        )

    async def load_refresh_token(self, client, refresh_token: str):
        r = self._fila(refresh_token, "refresh")
        if not r or r["client_id"] != client.client_id:
            return None
        return RefreshToken(
            token=refresh_token, client_id=r["client_id"], scopes=json.loads(r["scopes"]),
            expires_at=int(r["expires_at"]), resource=r["resource"], subject=r["email"],
        )

    async def exchange_refresh_token(self, client, refresh_token: RefreshToken, scopes: list[str]) -> OAuthToken:
        h = _hash(refresh_token.token)
        with _con() as c:
            r = c.execute("SELECT * FROM tokens WHERE hash=?", (h,)).fetchone()
            if not r:
                raise TokenError("invalid_grant", "refresh token revoked")
            c.execute("DELETE FROM tokens WHERE hash IN (?,?)", (h, r["pareja"]))
            return self._emitir(
                c, client.client_id, scopes or refresh_token.scopes, r["resource"],
                r["email"], r["nombre"], r["empresa"], r["rol"],
            )

    async def revoke_token(self, token) -> None:
        h = _hash(token.token)
        with _con() as c:
            r = c.execute("SELECT pareja FROM tokens WHERE hash=?", (h,)).fetchone()
            c.execute("DELETE FROM tokens WHERE hash=?", (h,))
            if r:
                c.execute("DELETE FROM tokens WHERE hash=?", (r["pareja"],))


provider = SunfastProvider()


def usuario_actual() -> Usuario:
    """Usuario dueño del token de la petición en curso. La empresa sale SOLO de aquí."""
    at = get_access_token()
    if at is None:
        raise PermissionError("No autenticado")
    with _con() as c:
        r = c.execute("SELECT * FROM tokens WHERE hash=? AND tipo='access'", (_hash(at.token),)).fetchone()
    if not r or r["expires_at"] < time.time():
        raise PermissionError("Token inválido")
    return Usuario(email=r["email"], nombre=r["nombre"], empresa=r["empresa"], rol=r["rol"])


# ---- /login ----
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


def _solicitud(req: str):
    with _con() as c:
        r = c.execute("SELECT * FROM auth_requests WHERE id=?", (req,)).fetchone()
    if not r or r["expires_at"] < time.time():
        return None
    return r


def _expirada() -> Response:
    return HTMLResponse("Solicitud expirada o inválida. Vuelve a conectar desde tu aplicación.", status_code=400)


async def login_get(request: Request) -> Response:
    req = request.query_params.get("req", "")
    if not _solicitud(req):
        return _expirada()
    return _pagina(req)


async def login_post(request: Request) -> Response:
    form = await request.form()
    req = str(form.get("req", ""))
    email = str(form.get("email", "")).strip()
    codigo = str(form.get("codigo", ""))
    r = _solicitud(req)
    if not r:
        return _expirada()
    usuario = datos.buscar_usuario(email, codigo)
    if usuario is None:
        log.info("login fallo email=%s", email)
        return _pagina(req, email, error=True, status=401)
    log.info("login ok email=%s", usuario.email)
    code = secrets.token_urlsafe(32)
    with _con() as c:
        c.execute("DELETE FROM auth_requests WHERE id=?", (req,))
        c.execute("DELETE FROM auth_codes WHERE expires_at<?", (time.time(),))
        c.execute(
            "INSERT INTO auth_codes VALUES (?,?,?,?,?,?,?,?,?,?,?,?)",
            (code, r["client_id"], r["redirect_uri"], r["explicit"], r["code_challenge"],
             r["scopes"], r["resource"], usuario.email, usuario.nombre, usuario.empresa,
             usuario.rol, time.time() + CODE_TTL),
        )
    extra = {"state": r["state"]} if r["state"] else {}
    return RedirectResponse(
        construct_redirect_uri(r["redirect_uri"], code=code, **extra),
        status_code=302, headers={"Cache-Control": "no-store"},
    )
