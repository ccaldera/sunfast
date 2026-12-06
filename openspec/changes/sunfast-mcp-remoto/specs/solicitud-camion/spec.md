# Spec Delta

## Purpose
Registrar solicitudes de camión de los clientes con una referencia consecutiva y avisar al equipo de Sunfast por webhook, sin perder la solicitud si el aviso falla.

## ADDED Requirements

### Requirement: Referencia consecutiva persistente
Cada solicitud SHALL recibir una referencia con formato SF-0001, SF-0002, etc., consecutiva y sin repetirse aun después de reiniciar el servidor.

#### Scenario: Dos solicitudes seguidas
- **WHEN** se crean dos solicitudes
- **THEN** reciben SF-0001 y SF-0002 en ese orden

#### Scenario: Tras un reinicio
- **WHEN** el servidor se reinicia después de SF-0002 y se crea otra solicitud
- **THEN** la nueva referencia es SF-0003

### Requirement: Datos de la solicitud
La solicitud MUST capturar origen, destino, fecha (AAAA-MM-DD), equipo, producto y notas opcionales, junto con la empresa y el solicitante tomados del token.

#### Scenario: Solicitud del juez
- **WHEN** Ana pide un refrigerado de Hermosillo a Tijuana para el 2026-12-07 con uva de mesa
- **THEN** se guarda la solicitud con su empresa y correo, y la respuesta incluye la referencia

### Requirement: Fecha válida
El servidor MUST rechazar fechas que no tengan formato AAAA-MM-DD válido, pidiendo corregirla, sin crear la solicitud ni consumir referencia.

#### Scenario: Fecha mal formada
- **WHEN** se envía la fecha "lunes"
- **THEN** la respuesta pide una fecha AAAA-MM-DD y no se crea solicitud

### Requirement: Aviso por webhook
Tras guardar, el servidor SHALL enviar al webhook configurado un aviso legible con referencia, empresa, solicitante, ruta, fecha, equipo y producto.

#### Scenario: Aviso enviado
- **WHEN** se crea la solicitud SF-0001
- **THEN** el webhook recibe un mensaje con SF-0001, Agrícola Demo Uno, ana@uno.example, Hermosillo → Tijuana, 2026-12-07, Refrigerado y uva de mesa, y la respuesta confirma que el equipo ya fue avisado

### Requirement: Solicitud conservada si falla el webhook
Si el webhook no responde o devuelve error, la solicitud MUST quedar guardada y la respuesta SHALL informar la referencia y que el aviso no pudo enviarse.

#### Scenario: Webhook caído
- **WHEN** el webhook devuelve error al crear una solicitud
- **THEN** la solicitud queda guardada, se informa su referencia y se indica que el aviso al equipo falló
