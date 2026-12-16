# Ontología del piloto

**Generado por `gobierno/base_conocimiento.py` desde `gobierno/ontologia.yml`. No editar a mano.**

De qué cosas habla el negocio, cómo se relacionan y dónde están en los datos. Los dominios son la taxonomía; las entidades y relaciones, la ontología.

```mermaid
erDiagram
    CARRERA ||--o{ ALUMNO : "cursa"
    ALUMNO ||--o{ FACTURA : "se le cobra a"
    FACTURA ||--o{ PAGO : "cancela"
```

## Dominios (taxonomía)

| Dominio | Qué incluye | Responde |
|---|---|---|
| Académico | Alumno, Carrera | Secretaría Académica |
| Finanzas y Tesorería | Factura, Pago | Tesorería |

## Entidades

### Alumno

Persona inscripta en una carrera de la universidad. Se identifica por su legajo. También: estudiante, inscripto. Tabla `plata_alumnos`, clave `legajo`.

| Columna | Qué es | Clasificación |
|---|---|---|
| `legajo` | Número que identifica al alumno en la universidad. | personal |
| `dni` | Documento nacional de identidad, solo números. | personal |
| `nombre` | Nombre de pila. | personal |
| `apellido` | Apellido. | personal |
| `email` | Correo institucional. | personal |
| `fecha_nacimiento` | Fecha de nacimiento. | personal |
| `carrera_id` | Carrera en la que está inscripto. | interno |
| `sede` | Sede donde cursa. | publico |
| `fecha_ingreso` | Fecha en que ingresó a la carrera. | interno |

### Carrera

Programa de estudios que ofrece la universidad, con su facultad, duración y cuota. También: programa, plan de estudios. Tabla `plata_carreras`, clave `carrera_id`.

| Columna | Qué es | Clasificación |
|---|---|---|
| `carrera_id` | Identificador de la carrera. | interno (sin clasificar en Vigía) |
| `nombre` | Nombre de la carrera. | personal (sin clasificar en Vigía) |
| `facultad` | Facultad a la que pertenece. | interno (sin clasificar en Vigía) |
| `duracion_anios` | Duración teórica en años. | interno (sin clasificar en Vigía) |
| `cuota_mensual` | Cuota mensual vigente, en pesos. | interno (sin clasificar en Vigía) |

### Factura

Cuota mensual que se le cobra a un alumno, con su vencimiento y monto. También: cuota, boleta, cargo. Tabla `plata_facturas`, clave `nro_factura`.

| Columna | Qué es | Clasificación |
|---|---|---|
| `nro_factura` | Número de la factura. | interno |
| `legajo` | Alumno al que se le factura. | personal |
| `periodo` | Mes que se factura (AAAA-MM). | interno |
| `fecha_emision` | Fecha en que se emitió. | interno |
| `vencimiento` | Fecha límite de pago. | interno |
| `monto` | Importe facturado, en pesos. | interno |

### Pago

Dinero recibido para cancelar, total o parcialmente, una factura. También: cobro, cobranza, abono. Tabla `plata_pagos`, clave `nro_pago`.

| Columna | Qué es | Clasificación |
|---|---|---|
| `nro_pago` | Número del pago. | interno |
| `nro_factura` | Factura que cancela. | interno |
| `fecha` | Fecha en que se recibió. | interno |
| `monto` | Importe pagado, en pesos. | interno |
| `medio_pago` | Efectivo, transferencia, tarjeta o billetera virtual. | interno |

## Relaciones

| Relación | Cardinalidad | Columnas |
|---|---|---|
| Alumno cursa Carrera | muchos a uno | `plata_alumnos.carrera_id` → `plata_carreras.carrera_id` |
| Factura se le cobra a Alumno | muchos a uno | `plata_facturas.legajo` → `plata_alumnos.legajo` |
| Pago cancela Factura | muchos a uno | `plata_pagos.nro_factura` → `plata_facturas.nro_factura` |
