"""Servidor MCP remoto de Sunfast (Streamable HTTP en /mcp) con OAuth 2.1 en el mismo proceso.

Correr: `uvicorn app:app --host 0.0.0.0 --port 8000`
"""

import logging
from urllib.parse import urlparse

from mcp.server.auth.handlers.metadata import ProtectedResourceMetadataHandler
from mcp.server.auth.settings import AuthSettings, ClientRegistrationOptions, RevocationOptions
from mcp.server.mcpserver import MCPServer
from mcp.server.transport_security import TransportSecuritySettings
from mcp.shared.auth import ProtectedResourceMetadata
from starlette.requests import Request
from starlette.responses import PlainTextResponse

from sunfast import auth, config, db, tools

logging.basicConfig(level=logging.INFO)

RECURSO = f"{config.BASE_URL}/mcp"

db.inicializar()

mcp = MCPServer(
    "Sunfast",
    instructions=(
        "Servidor de Sunfast para clientes de transporte de carga: consultar sus cargas, rastrear un "
        "folio, cotizar un viaje y pedir un camión. Responde en español. Los costos de proveedores no "
        "están disponibles para clientes."
    ),
    auth_server_provider=auth.provider,
    auth=AuthSettings(
        issuer_url=config.BASE_URL,
        resource_server_url=RECURSO,
        client_registration_options=ClientRegistrationOptions(enabled=True),
        revocation_options=RevocationOptions(enabled=True),
        validate_token_resource=False,  # un solo recurso: /mcp
    ),
)
tools.registrar(mcp)


@mcp.custom_route("/healthz", methods=["GET"])
async def healthz(request: Request) -> PlainTextResponse:
    return PlainTextResponse("ok")


# El SDK publica los metadatos en /.well-known/oauth-protected-resource/mcp (RFC 9728). Algunos
# clientes los buscan en la raíz: se sirven ahí con el mismo modelo y handler del SDK.
_metadatos_recurso = ProtectedResourceMetadataHandler(
    ProtectedResourceMetadata(resource=RECURSO, authorization_servers=[config.BASE_URL])
)
mcp.custom_route("/.well-known/oauth-protected-resource", methods=["GET"])(_metadatos_recurso.handle)
mcp.custom_route("/login", methods=["GET"])(auth.login_get)
mcp.custom_route("/login", methods=["POST"])(auth.login_post)

# Protección de Host/Origin (DNS rebinding) con el host público real, más localhost para desarrollo.
_host = urlparse(config.BASE_URL).netloc
_seguridad = TransportSecuritySettings(
    enable_dns_rebinding_protection=True,
    allowed_hosts=[_host, f"{_host}:*", "localhost:*", "127.0.0.1:*"],
    allowed_origins=[
        config.BASE_URL, "https://claude.ai", "https://chatgpt.com", "https://chat.openai.com",
        "http://localhost:*", "http://127.0.0.1:*",
    ],
)

app = mcp.streamable_http_app(
    streamable_http_path="/mcp",
    json_response=True,
    stateless_http=True,
    host="0.0.0.0",
    transport_security=_seguridad,
)
