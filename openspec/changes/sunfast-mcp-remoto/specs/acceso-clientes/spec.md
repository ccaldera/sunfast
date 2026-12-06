# Spec Delta

## Purpose
Permitir que Claude y ChatGPT se conecten al servidor con OAuth 2.1 (PKCE y registro dinámico) usando correo y código, dejando cada sesión ligada a un usuario, su empresa y su rol.

## ADDED Requirements

### Requirement: Metadatos OAuth basados en la URL pública
El servidor MUST publicar los metadatos de recurso protegido y de servidor de autorización, y todas las URLs que contengan (emisor, authorize, token, register, recurso) SHALL construirse con la URL pública HTTPS configurada, no con la petición recibida.

#### Scenario: Metadatos tras un proxy HTTP
- **WHEN** un cliente pide los metadatos y la petición llega al servidor por HTTP desde un proxy
- **THEN** todas las URLs devueltas empiezan con la URL pública HTTPS configurada y el recurso termina en `/mcp`

### Requirement: Registro dinámico de clientes
El servidor MUST permitir que un cliente se registre por sí mismo y reciba un identificador, conservando sus redirecciones permitidas.

#### Scenario: Registro de un conector nuevo
- **WHEN** un cliente envía su registro con sus URIs de redirección
- **THEN** el servidor responde con un identificador de cliente y lo reconoce en autorizaciones posteriores

### Requirement: Autorización con PKCE y formulario de correo y código
El servidor SHALL mostrar un formulario de correo y código al autorizar, exigir PKCE y, si las credenciales coinciden con un usuario conocido (correo sin distinguir mayúsculas), redirigir al cliente con un código de autorización y su `state`.

#### Scenario: Inicio de sesión válido
- **WHEN** Ana envía `ana@uno.example` y `UNO-DEMO-2026` en el formulario
- **THEN** el navegador es redirigido a la URI del cliente con un código de autorización y el mismo `state`

#### Scenario: Intercambio sin verificador correcto
- **WHEN** el cliente canjea el código con un verificador PKCE que no corresponde
- **THEN** el servidor rechaza el canje y no emite token

### Requirement: Credenciales inválidas sin pistas
Cuando el correo o el código no sean válidos, el servidor MUST volver a mostrar el formulario con el mismo mensaje genérico, sin indicar si falló el correo o el código.

#### Scenario: Código incorrecto
- **WHEN** se envía un correo existente con un código incorrecto
- **THEN** se muestra el formulario con un error genérico idéntico al de un correo inexistente y no se emite código

### Requirement: Token ligado a usuario
Cada token emitido SHALL quedar asociado al correo, la empresa y el rol del usuario autenticado, y estas tres cosas MUST obtenerse siempre del token.

#### Scenario: Token de Ana
- **WHEN** Ana completa el inicio de sesión y usa su token
- **THEN** el servidor la identifica con su correo, la empresa "Agrícola Demo Uno" y el rol cliente

### Requirement: Acceso protegido a /mcp
El servidor MUST responder 401 a cualquier petición a `/mcp` sin token válido, indicando en `WWW-Authenticate` la URL `resource_metadata` para que el cliente descubra cómo autenticarse.

#### Scenario: Petición sin token
- **WHEN** se llama a `/mcp` sin encabezado de autorización
- **THEN** la respuesta es 401 con `WWW-Authenticate` que incluye `resource_metadata`

### Requirement: Sesión persistente ante reinicios
Los clientes registrados, códigos y tokens SHALL conservarse tras un reinicio o nuevo despliegue del servidor.

#### Scenario: Reinicio del servidor
- **WHEN** el servidor se reinicia después de que Ana inició sesión
- **THEN** el mismo token de Ana sigue siendo válido sin volver a iniciar sesión
