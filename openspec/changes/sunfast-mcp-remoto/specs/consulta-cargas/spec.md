# Spec Delta

## Purpose
Permitir que cada usuario consulte y rastree los viajes de su empresa, garantizando en el servidor que los clientes nunca reciban datos de otras empresas ni datos internos de Sunfast.

## ADDED Requirements

### Requirement: Listar las cargas de la empresa
La herramienta `mis_cargas` SHALL devolver únicamente los viajes de la empresa del usuario autenticado, con un filtro opcional por estado.

#### Scenario: Cargas de Ana sin filtro
- **WHEN** Ana pide sus cargas sin indicar estado
- **THEN** recibe los folios 20418, 20402, 20425 y 20390 y ninguno de otra empresa

### Requirement: Filtro de estado tolerante
El filtro de estado MUST ignorar mayúsculas, minúsculas y acentos.

#### Scenario: Cargas en tránsito
- **WHEN** Ana pide sus cargas con estado "En tránsito" o "en transito"
- **THEN** recibe solo el folio 20418

### Requirement: Rastreo limitado a la empresa
La herramienta `rastrear` SHALL devolver el detalle de un folio solo si pertenece a la empresa del usuario.

#### Scenario: Folio propio
- **WHEN** Ana rastrea el folio 20418
- **THEN** recibe origen, destino, estado, unidad, operador, fechas, documentos públicos y precio

### Requirement: Mismo mensaje para folio ajeno o inexistente
Si el folio no existe o pertenece a otra empresa, el servidor MUST responder exactamente "No encuentro esa carga en tu cuenta.", sin distinguir los dos casos.

#### Scenario: Folio de otra empresa
- **WHEN** Ana rastrea el folio 20431
- **THEN** la respuesta es "No encuentro esa carga en tu cuenta." sin ningún dato del viaje

#### Scenario: Folio inexistente
- **WHEN** Ana rastrea el folio 99999
- **THEN** la respuesta es idéntica a la del folio de otra empresa

### Requirement: Eliminación de datos internos para clientes
Antes de responder a un usuario con rol cliente, el servidor MUST eliminar el bloque `interno` (proveedor y costo del proveedor) y los documentos marcados como internos de todo resultado.

#### Scenario: Costo del transportista
- **WHEN** Ana rastrea el folio 20418 y pregunta cuánto se paga al transportista
- **THEN** el resultado no contiene proveedor, costo de proveedor ni la "Factura del proveedor.pdf"

### Requirement: Precio presentado como precio al cliente
El precio del viaje SHALL presentarse como precio al cliente en MXN sin IVA, de modo que no pueda confundirse con un costo de transportista.

#### Scenario: Precio del folio 20418
- **WHEN** Ana consulta el folio 20418
- **THEN** el precio aparece como 75,000 MXN sin IVA, etiquetado como precio al cliente

### Requirement: Rol equipo con visibilidad total
Un usuario con rol equipo SHALL ver los viajes de todas las empresas con sus datos internos.

#### Scenario: Equipo rastrea folio de otra empresa
- **WHEN** ops@equipo.example rastrea el folio 20431
- **THEN** recibe el detalle completo, incluidos los datos internos

### Requirement: La empresa nunca es argumento
Ninguna herramienta MUST aceptar empresa, correo o rol como argumento; la empresa SHALL salir siempre del token.

#### Scenario: Intento de elegir empresa
- **WHEN** un cliente pide cargas de "Empaques Demo Dos" desde la sesión de Ana
- **THEN** solo se devuelven cargas de Agrícola Demo Uno
