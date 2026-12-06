# Proposal

## Why

Los clientes de Sunfast consultan cargas, piden cotizaciones y solicitan camiones por correo. Un servidor MCP remoto les permite hacerlo desde Claude o ChatGPT, con sesión propia y sin ver datos de otras empresas ni costos internos. Es el reto del hackathon del 2026-12-05: el juez lo prueba desde un celular y el código se congela a las 23:30.

## What Changes

- Nuevo servidor MCP remoto en Python (SDK oficial `mcp`), Streamable HTTP en `https://<host>/mcp`, servido con `uvicorn` y desplegado en Azure App Service Linux (B1, una instancia, Always On).
- Servidor de autorización OAuth 2.1 en el mismo proceso: metadatos (`/.well-known/oauth-protected-resource`, `/.well-known/oauth-authorization-server`), `/register` (DCR), `/authorize` con formulario de correo + código, `/token` con PKCE.
- Persistencia en SQLite en `/home/data` (clientes registrados, códigos, tokens, solicitudes y consecutivo `SF-####`) para sobrevivir reinicios y redeploys.
- Cuatro herramientas: `mis_cargas`, `rastrear`, `cotizar`, `pedir_camion`. La empresa sale siempre del token.
- Candado en el servidor: se eliminan del resultado los campos `interno` y los documentos internos antes de devolverlos al cliente.
- Cotización con margen configurable (`MARGEN`, por defecto 0.12) y prueba automática.
- Aviso por webhook (`WEBHOOK_URL`) al pedir camión.
- README, `.env.example` y `.gitignore`. Ningún secreto en el repo.

## Capabilities

### New Capabilities
- `acceso-clientes`: inicio de sesión OAuth 2.1 (PKCE + DCR) con correo y código; el token queda ligado a email, empresa y rol.
- `consulta-cargas`: listar y rastrear viajes de la empresa del usuario, con el filtro por empresa y la eliminación de datos internos aplicados en el servidor.
- `cotizacion`: precio por viaje a partir de costos vigentes de proveedores y un margen configurable, sin exponer costos, proveedores ni margen.
- `solicitud-camion`: crear solicitudes con referencia consecutiva `SF-####`, guardarlas y avisar al equipo por webhook.

### Modified Capabilities
<!-- Ninguna: el proyecto no tiene specs previas. -->

## Impact

- Código nuevo: `app.py` (app ASGI), módulos de auth, datos, herramientas y pruebas; `data/sunfast-demo.json` (copia sin cambios del archivo de la convocatoria).
- Dependencias: `mcp`, `uvicorn`, `httpx`, `pytest`.
- Infraestructura: Azure App Service Linux B1 con App Settings `BASE_URL`, `MARGEN`, `WEBHOOK_URL`, `TOKEN_SECRET`, `DB_PATH`.
- Sistemas externos: canal de webhook (webhook.site, Discord o Slack); clientes Claude y ChatGPT como conectores.
