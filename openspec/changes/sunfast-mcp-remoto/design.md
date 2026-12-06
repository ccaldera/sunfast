# Design

## Context

Repositorio vacío. Motivación y alcance en `proposal.md`. Restricciones que dan forma al diseño:

- El juez conecta desde Claude/ChatGPT en un celular: la URL debe ser pública, HTTPS y terminar en `/mcp`.
- Claude y ChatGPT esperan OAuth 2.1 con PKCE y registro dinámico de clientes (DCR), y descubren todo a partir del `401` de `/mcp`.
- Azure App Service termina TLS en un proxy: la app recibe `http`.
- Cada redeploy reinicia el proceso; el estado en memoria se pierde.
- Datos: un solo archivo `data/sunfast-demo.json` (copia sin cambios de la convocatoria) con `usuarios`, `viajes` y `costos_proveedor`.

## Goals / Non-Goals

**Goals:**
- Un solo proceso ASGI que sea a la vez servidor de autorización y servidor de recurso MCP.
- Que el login del juez sobreviva a cualquier redeploy hecho durante la noche.
- Que el aislamiento por empresa y la eliminación de datos internos sean imposibles de saltar desde los argumentos de una herramienta.

**Non-Goals:**
- Escalar a varias instancias.
- Refresh tokens con rotación sofisticada, revocación o gestión de usuarios: los usuarios son los del JSON.
- Editar o crear viajes en el JSON: las solicitudes viven en SQLite.

## Decisions

### 1. SDK oficial `mcp` (FastMCP) con su soporte de auth
`FastMCP(auth_server_provider=SunfastProvider, auth=AuthSettings(issuer_url=BASE_URL, resource_server_url=BASE_URL + "/mcp", client_registration_options=ClientRegistrationOptions(enabled=True), required_scopes=[...]))`. El SDK ya implementa `/register`, `/authorize`, `/token`, PKCE y los dos documentos de metadatos; solo hay que escribir el *provider* (almacenamiento y emisión de códigos/tokens). Se parte del ejemplo `simple-auth` del SDK.
- Alternativa: implementar OAuth a mano en Starlette. Descartada: más superficie de error en el punto que más pesa (conectar).

### 2. URLs públicas desde `BASE_URL`, nunca desde la petición
`issuer_url` y `resource_server_url` salen de `BASE_URL` (https). La redirección de `/authorize` al formulario de login y la del formulario al `redirect_uri` del cliente también se construyen con `BASE_URL`. Así el proxy HTTP de Azure no contamina los metadatos.

### 3. Login: `/authorize` → `/login` propio
`provider.authorize()` guarda los parámetros de la petición (client_id, redirect_uri, code_challenge, state, scopes) bajo un id aleatorio y redirige a `BASE_URL/login?req=<id>`. `GET /login` muestra el formulario (correo + código, móvil-friendly). `POST /login` valida contra `usuarios` del JSON (comparación de correo sin mayúsculas, código en tiempo constante), emite un código de autorización ligado a `{email, empresa, rol}` y redirige al `redirect_uri` con `code` y `state`. Con credenciales malas vuelve a mostrar el formulario con un error genérico.

### 4. Persistencia: SQLite en `/home/data`
`DB_PATH` (por defecto `./data/local.db`; en Azure `/home/data/sunfast.db`). Tablas: `clients`, `auth_requests`, `auth_codes`, `tokens`, `solicitudes`. `/home` en App Service Linux es almacenamiento persistente entre reinicios y redeploys; `wwwroot` no se usa porque se reemplaza en cada deploy. Sin WAL (el disco es de red). Una conexión por operación, sin pool.
- Alternativa: Azure SQL free/serverless. Descartada: pausa automática (arranque en frío de ~1 min justo cuando el juez conecta), driver ODBC y cadena de conexión secreta extra, sin beneficio con una sola instancia.
- Alternativa: memoria. Descartada: cada redeploy obligaría al juez a reconectar.

### 5. Tokens opacos aleatorios
Access token = `secrets.token_urlsafe(32)` guardado en `tokens` con email, empresa, rol, client_id, scopes y expiración. Se guarda el hash HMAC-SHA256 del token con `TOKEN_SECRET`, no el token en claro, para que una copia de la base no sirva para autenticarse. Expiración larga (p. ej. 30 días) para que el juez no tenga que reconectar; se emite refresh token por si el cliente lo pide.
- Alternativa: JWT firmados. Descartada por ahora: con SQLite persistente no hace falta y los opacos se revocan borrando una fila.

### 6. Streamable HTTP sin estado y app raíz
`stateless_http=True` y `json_response=True`: un reinicio no rompe conversaciones abiertas. Se usa `mcp.streamable_http_app()` como app raíz (ruta `/mcp` exacta) y se le agregan las rutas `/login` y `/healthz`; así se evita el `307` de `/mcp` a `/mcp/` que provoca un `Mount` de Starlette. Se verifica que responda también `/.well-known/oauth-protected-resource/mcp` (variante con sufijo de RFC 9728).

### 7. Identidad solo desde el token
Cada herramienta obtiene el usuario con `get_access_token()` del SDK y lo busca en `tokens`. Ninguna herramienta recibe empresa, correo ni rol como argumento.

### 8. Candado en una sola función
`para_cliente(viaje, usuario)` devuelve una copia del viaje sin `interno`, sin documentos con `interno: true` y con `precio_cliente` renombrado a `precio_mxn_sin_iva` (para que el modelo no lo confunda con lo que se paga al transportista). Rol `equipo` recibe el viaje completo. `mis_cargas` y `rastrear` pasan siempre por esta función. Las descripciones de las herramientas dicen explícitamente que no hay datos de transportista ni costos.

### 9. Mismo mensaje para "no existe" y "no es tuyo"
`rastrear` busca primero filtrando por empresa; si no hay coincidencia responde `No encuentro esa carga en tu cuenta.` sin distinguir el motivo.

### 10. Cotización con aritmética exacta
`MARGEN` desde entorno (por defecto `0.12`) convertido a `Decimal`. Filtro por origen, destino y equipo normalizados; vigencia `fecha + vigencia_dias >= HOY`; más reciente por proveedor; 3 más bajos; `ceil(promedio / (1 - margen))`. `HOY` desde entorno (por defecto el `hoy` del JSON, `2026-12-05`). La función de cálculo es pura y es la que cubre la prueba automática.

### 11. Normalización de nombres
Quitar acentos, minúsculas, recortar, tomar lo anterior a la coma. Ciudades conocidas = las que aparecen en `viajes` y `costos_proveedor`; se acepta coincidencia exacta normalizada o prefijo único. Equipo: `seco` → `Seco`; `refri`, `refrigerado`, `reefer`, `refrigerada` → `Refrigerado`. Estados de `mis_cargas` con la misma normalización ("en transito" = "En tránsito").

### 12. Webhook después de guardar
`pedir_camion` reserva la referencia (`SF-%04d` a partir del máximo id en `solicitudes`, dentro de una transacción), guarda y después hace `POST` a `WEBHOOK_URL` con `httpx` (timeout 5 s). El payload trae campos estructurados y un texto legible (`content` para Discord, `text` para Slack, ambos sirven en webhook.site). Si el webhook falla, la solicitud queda guardada y la respuesta lo dice; no se pierde la referencia. Usuario `equipo` sin empresa → `empresa = "Sunfast (equipo)"`.

### 13. Estructura
```
app.py            # crea FastMCP, rutas /login /healthz, expone `app`
sunfast/config.py # lee entorno: BASE_URL, MARGEN, WEBHOOK_URL, TOKEN_SECRET, DB_PATH, HOY
sunfast/db.py     # SQLite: esquema y acceso
sunfast/auth.py   # SunfastProvider + formulario de login
sunfast/datos.py  # carga JSON, normalización, candado
sunfast/cotizar.py# fórmula pura
sunfast/tools.py  # mis_cargas, rastrear, cotizar, pedir_camion
tests/test_cotizar.py
```

## Risks / Trade-offs

- [El cliente no encuentra los metadatos o rechaza el `issuer`] → `BASE_URL` sin barra final; probar con `curl` las tres rutas de `.well-known` y con MCP Inspector antes de desplegar; `az webapp log tail` durante la primera conexión real.
- [El `redirect_uri` de Claude/ChatGPT no coincide con el registrado] → validar con la lista registrada vía DCR, sin reescribir; loguear el valor recibido.
- [El modelo deduce el costo a partir del precio] → el candado quita los datos; además las descripciones aclaran que no hay datos del transportista. Lo que no está en la respuesta no se puede filtrar.
- [SQLite en Azure Files con bloqueos] → tráfico mínimo, sin WAL, transacciones cortas, una sola instancia.
- [Se reinicia la app justo antes de la prueba] → todo el estado está en `/home`; Always On activado.
- [Secretos en el repo] → `.env` en `.gitignore`, `.env.example` sin valores, revisión con `git grep` antes de cada push.

## Migration Plan

1. Local: `uvicorn app:app --port 8000`, `BASE_URL=http://localhost:8000`, probar con MCP Inspector.
2. Primer deploy: `az webapp up --runtime PYTHON:3.12 --sku B1 --name <nombre>`; `az webapp config set --startup-file "uvicorn app:app --host 0.0.0.0 --port 8000"`; `az webapp config set --always-on true`; App Settings con `BASE_URL=https://<nombre>.azurewebsites.net`, `DB_PATH=/home/data/sunfast.db`, `MARGEN`, `WEBHOOK_URL`, `TOKEN_SECRET`.
3. Redeploy con `az webapp up` por cada paso sellado. Rollback: volver a desplegar el commit anterior; la base en `/home` no se toca.
