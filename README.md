# Sunfast MCP

Servidor MCP remoto de Sunfast (Python, SDK oficial `mcp`) con Streamable HTTP en `/mcp`. Incluye OAuth 2.1 con PKCE y registro dinámico de clientes en el mismo proceso, con login por correo + código. Permite a un cliente consultar sus cargas, rastrearlas, cotizar y pedir un camión desde Claude o ChatGPT.

## Herramientas

- `mis_cargas`: lista las cargas de la empresa del usuario autenticado.
- `rastrear`: estado y seguimiento de una carga de la empresa.
- `cotizar`: precio de un flete (origen, destino, tipo de equipo) calculado con el margen configurado.
- `pedir_camion`: registra una solicitud de camión y avisa por webhook.

## Seguridad

- La empresa sale del token, nunca de los argumentos de la herramienta.
- Un candado en el servidor elimina `interno` y los documentos internos antes de responder.
- No existe herramienta de costos.
- Sin secretos en el repo: `TOKEN_SECRET` y `WEBHOOK_URL` viven solo en el entorno.

## Instalar

```
python -m venv .venv
.venv\Scripts\activate        # Linux/macOS: source .venv/bin/activate
pip install -r requirements.txt -r requirements-dev.txt
```

## Variables

| Variable | Descripción | Por defecto |
|---|---|---|
| `BASE_URL` | URL pública HTTPS sin barra final; base de todas las URLs OAuth | `http://localhost:8000` |
| `MARGEN` | Margen de cotización, en `[0, 1)` (se valida al arrancar) | `0.12` |
| `WEBHOOK_URL` | Canal que recibe el aviso de `pedir_camion` | vacío |
| `TOKEN_SECRET` | Secreto de tokens (obligatorio en producción) | valor solo para desarrollo |
| `DB_PATH` | Ruta de SQLite | `data/local.db` (Azure: `/home/data/sunfast.db`) |
| `DATA_PATH` | JSON de datos | `data/sunfast-demo.json` |
| `HOY` | Fecha de referencia `YYYY-MM-DD` | el `hoy` del JSON |

Genera un secreto: `python -c "import secrets;print(secrets.token_urlsafe(32))"`. Copia `.env.example` a `.env` para local.

## Correr local

```
uvicorn app:app --port 8000
```

Con `BASE_URL=http://localhost:8000`. El endpoint MCP queda en `http://localhost:8000/mcp`.

## Pruebas

```
pytest
python scripts/smoke_oauth.py [BASE_URL]
```

El smoke prueba el flujo OAuth completo como Ana.

## Fórmula de cotización

`precio = ceil( promedio de los 3 costos vigentes más bajos / (1 − MARGEN) )`

Se toma un costo por proveedor (el más reciente), solo del mismo equipo, y se promedian los 3 más bajos. Ejemplo: Guadalajara → Ensenada, Seco = 75,000 MXN.

## Desplegar en Azure

App Service Linux, Python 3.12, B1, una instancia, Always On.

```
.\deploy\azure.ps1 -Name <nombre> -WebhookUrl <url>
.\deploy\azure.ps1 -Name <nombre> -RedeployOnly   # solo sube el último commit
```

Equivalente manual (el código se sube con `git archive`, así nunca viajan `.env`, `.venv` ni bases locales):

```
az group create -n sunfast-rg -l westus2
az appservice plan create -g sunfast-rg -n <nombre>-plan --is-linux --sku B1 --number-of-workers 1
az webapp create -g sunfast-rg -p <nombre>-plan -n <nombre> --runtime PYTHON:3.12
az webapp config appsettings set -g sunfast-rg -n <nombre> --settings BASE_URL=https://<nombre>.azurewebsites.net MARGEN=0.12 WEBHOOK_URL=<url> TOKEN_SECRET=<secreto> DB_PATH=/home/data/sunfast.db SCM_DO_BUILD_DURING_DEPLOYMENT=true WEBSITES_PORT=8000
az webapp config set -g sunfast-rg -n <nombre> --startup-file "uvicorn app:app --host 0.0.0.0 --port 8000" --always-on true
az webapp log config -g sunfast-rg -n <nombre> --application-logging filesystem --docker-container-logging filesystem --level information
git archive --format=zip -o app.zip HEAD
az webapp deploy -g sunfast-rg -n <nombre> --src-path app.zip --type zip
az webapp log tail -g sunfast-rg -n <nombre>
```

Para cambiar el webhook o el margen sin redesplegar: `az webapp config appsettings set -g sunfast-rg -n <nombre> --settings WEBHOOK_URL=<url>`.

El script conserva el `TOKEN_SECRET` existente en redeploys para no invalidar tokens.

## Conectar en Claude / ChatGPT

URL del conector: `https://<nombre>.azurewebsites.net/mcp`. Agrégala como conector personalizado y completa el login con correo + código.

## Usuarios de prueba

Datos de prueba públicos de la convocatoria.

| Correo | Código | Empresa | Rol |
|---|---|---|---|
| ana@uno.example | UNO-DEMO-2026 | Agrícola Demo Uno | cliente |
| beto@dos.example | DOS-DEMO-2026 | Empaques Demo Dos | cliente |
| ops@equipo.example | EQUIPO-DEMO-2026 | (equipo) | equipo |

## Revisión de secretos antes de push

```
git grep -nE "(sk-|ghp_|xox|https://discord(app)?\.com/api/webhooks|hooks\.slack\.com|webhook\.site/)"
```

Debe salir vacío.
