# Spec Delta

## Purpose
Calcular el precio por viaje a partir de costos vigentes de proveedores y un margen configurable, entregando solo el precio sin exponer costos, proveedores ni margen.

## ADDED Requirements

### Requirement: Fórmula de cotización
El precio SHALL ser el redondeo hacia arriba de promedio(3 costos más bajos) / (1 − margen), usando solo costos con el mismo origen, destino y equipo.

#### Scenario: Guadalajara a Ensenada Seco
- **WHEN** se cotiza un equipo seco de Guadalajara a Ensenada
- **THEN** el precio es 75,000 MXN por viaje, sin IVA

#### Scenario: Hermosillo a Tijuana Refrigerado
- **WHEN** se cotiza un refrigerado de Hermosillo a Tijuana
- **THEN** el precio es 50,000 MXN por viaje, sin IVA

### Requirement: Solo costos vigentes y más recientes por proveedor
Un costo MUST considerarse solo si fecha + vigencia_dias es mayor o igual a la fecha de hoy, y de cada proveedor SHALL usarse únicamente su costo vigente más reciente.

#### Scenario: Costo vencido o repetido
- **WHEN** un proveedor tiene un costo vencido y otro más reciente vigente
- **THEN** solo cuenta el reciente vigente y el vencido se ignora

### Requirement: Margen configurable
El margen MUST leerse de la configuración con 0.12 como valor por defecto.

#### Scenario: Margen por defecto
- **WHEN** no hay margen configurado
- **THEN** la cotización usa 0.12

#### Scenario: Margen configurado
- **WHEN** el margen configurado es 0.20
- **THEN** la cotización usa 0.20 en la fórmula

### Requirement: Cotización manual con pocos costos
Si hay menos de 3 costos válidos, el servidor MUST responder que el equipo cotizará manualmente, sin dar precio ni revelar cuántos costos existen.

#### Scenario: Culiacán a Ensenada Seco
- **WHEN** se cotiza un seco de Culiacán a Ensenada
- **THEN** la respuesta indica que el equipo cotizará manualmente y no incluye precio ni conteo

### Requirement: No exponer datos internos
La respuesta de cotización SHALL contener solo el precio por viaje en MXN sin IVA; MUST NOT incluir costos, nombres de proveedores ni el margen.

#### Scenario: Respuesta de cotización
- **WHEN** se obtiene una cotización
- **THEN** la respuesta no contiene proveedores, costos individuales ni margen

### Requirement: Nombres flexibles
El servidor MUST aceptar nombres de ciudad sin acentos, sin estado y en cualquier capitalización, y sinónimos de equipo ("seco"; "refri", "refrigerado", "reefer").

#### Scenario: Entrada informal
- **WHEN** se cotiza "refri" de "hermosillo" a "TIJUANA"
- **THEN** se interpreta como Refrigerado de Hermosillo, Son. a Tijuana, B.C. y se devuelve 50,000 MXN
