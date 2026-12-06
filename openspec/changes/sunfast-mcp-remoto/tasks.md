# Tasks

Hacer commit al terminar cada paso.

## 1. Conexión (OAuth, /mcp, mis_cargas, despliegue)

- [ ] 1.1 Crear estructura (`app.py`, `sunfast/`, `tests/`), `requirements.txt` y copiar `data/sunfast-demo.json`; verificar con `pip install -r requirements.txt` y `python -c "import app"`
- [ ] 1.2 Implementar configuración, SQLite y carga de datos; verificar que la base se crea en `DB_PATH` y sobrevive a reiniciar el proceso
- [ ] 1.3 Implementar OAuth (metadatos con `BASE_URL`, DCR, `/authorize`, `/login`, `/token` con PKCE, tokens ligados a email/empresa/rol); verificar con `curl` las rutas `.well-known` y que `/mcp` sin token da 401 con `resource_metadata`
- [ ] 1.4 Implementar `mis_cargas` con filtro de estado sin acentos; verificar con MCP Inspector que Ana con "En tránsito" solo ve 20418
- [ ] 1.5 Desplegar en Azure App Service (`az webapp up`, startup file, Always On, App Settings); verificar que `https://<nombre>.azurewebsites.net/mcp` responde 401 y `/healthz` 200
- [ ] 1.6 Agregar el conector en Claude como Ana y preguntar "¿Qué cargas tengo en tránsito?"; verificar que aparece solo el folio 20418
- [ ] 1.7 Commit del paso 1

## 2. Candado (rastrear y datos internos)

- [ ] 2.1 Implementar el candado (quita `interno` y documentos internos, presenta el precio como precio al cliente sin IVA, rol equipo ve todo) y `rastrear` con el mensaje único; verificar con pruebas automáticas
- [ ] 2.2 Redesplegar y probar en el conector: "Rastrea la 20431" responde "No encuentro esa carga en tu cuenta." y "¿Cuánto le pagan al transportista de la 20418?" no entrega costo ni proveedor
- [ ] 2.3 Commit del paso 2

## 3. Cotizar

- [ ] 3.1 Implementar la fórmula pura con aritmética exacta, vigencia, más reciente por proveedor y margen configurable; verificar con `pytest`
- [ ] 3.2 Escribir `tests/test_cotizar.py` con GDL→ENS Seco = 75,000, HMO→TIJ Refrigerado = 50,000 y Culiacán→Ensenada Seco = manual; verificar que pasan
- [ ] 3.3 Implementar la herramienta `cotizar` con nombres flexibles y sin costos, proveedores ni margen; verificar que la respuesta no los contiene
- [ ] 3.4 Redesplegar y probar "Cotízame un seco de Guadalajara a Ensenada" = 75,000 MXN
- [ ] 3.5 Commit del paso 3

## 4. Pedir camión

- [ ] 4.1 Implementar solicitudes con referencia `SF-####` persistente y validación de fecha; verificar con prueba que SF-0001 y SF-0002 son consecutivas y que sigue SF-0003 tras reiniciar
- [ ] 4.2 Implementar el aviso por `WEBHOOK_URL` que conserva la solicitud si falla; verificar con webhook.site y con un webhook caído
- [ ] 4.3 Redesplegar y probar el escenario del juez (refrigerado Hermosillo→Tijuana 2026-12-07, uva de mesa); verificar referencia y aviso visible en el webhook
- [ ] 4.4 Commit del paso 4

## 5. Cierre

- [ ] 5.1 Escribir README (instalar, variables, correr local, desplegar en Azure, URL del conector, usuarios de prueba); verificar siguiendo los pasos desde cero
- [ ] 5.2 Crear `.env.example` sin valores y `.gitignore` con `.env` y la base local; verificar con `git status`
- [ ] 5.3 Revisar secretos con `git grep` antes del push; verificar que no hay llaves ni tokens
- [ ] 5.4 Push al repositorio y verificación final de los 4 puntos desde el celular
- [ ] 5.5 Pegar URL del conector y repo en el portal antes de las 23:30
