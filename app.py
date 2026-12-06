"""ASGI: `uvicorn app:app`. Servidor MCP remoto de Sunfast con OAuth 2.1."""

import logging

from mcp.server.auth.settings import AuthSettings, ClientRegistrationOptions, RevocationOptions
from mcp.server.mcpserver import MCPServer
from starlette.requests import Request
from starlette.responses import JSONResponse, PlainTextResponse

from sunfast import auth, config, tools

logging.basicConfig(level=logging.INFO)

mcp = MCPServer(
    "Sunfast",
    auth_server_provider=auth.provider,
    auth=AuthSettings(
        issuer_url=config.BASE_URL,
        resource_server_url=f"{config.BASE_URL}/mcp",
        client_registration_options=ClientRegistrationOptions(enabled=True),
        revocation_options=RevocationOptions(enabled=True),
        validate_token_resource=False,
    ),
)
tools.registrar(mcp)


@mcp.custom_route("/healthz", methods=["GET"])
async def healthz(request: Request):
    return PlainTextResponse("ok")


@mcp.custom_route("/.well-known/oauth-protected-resource", methods=["GET"])
async def prm_raiz(request: Request):
    return JSONResponse(
        {
            "resource": f"{config.BASE_URL}/mcp",
            "authorization_servers": [config.BASE_URL],
            "bearer_methods_supported": ["header"],
        }
    )


mcp.custom_route("/login", methods=["GET"])(auth.login_get)
mcp.custom_route("/login", methods=["POST"])(auth.login_post)

# host distinto de localhost: desactiva la validación de Host pensada para localhost
app = mcp.streamable_http_app(
    streamable_http_path="/mcp", json_response=True, stateless_http=True, host="0.0.0.0"
)
