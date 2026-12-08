# Diccionario de datos — piloto medallón

Datos **100% ficticios** de una universidad inventada: **Universidad Nacional de Río Esperanza (UNRE)**. No hay datos reales ni de ninguna institución existente.

Todo se genera con `generar_datos.py` usando **semilla fija (`20250101`)**, así que el resultado es reproducible: la misma corrida produce siempre los mismos archivos.

Los CSV viven en `origen/` y **no se versionan** (ver `.gitignore`). Sí se versionan el script, el diccionario y `origen/errores_sembrados.json`.

Regenerar:

```bash
.venv/bin/python generar_datos.py
```

---

## carreras.csv (~15 filas)

| columna | tipo | descripción |
|---|---|---|
| `id` | entero | Identificador de la carrera (1–15). |
| `nombre` | texto | Nombre de la carrera. |
| `facultad` | texto | Facultad a la que pertenece. |
| `duracion_anios` | entero | Duración nominal de la carrera en años. |
| `cuota_mensual` | decimal (ARS) | Cuota mensual de la carrera. |

## alumnos.csv (~2.000 filas + duplicados sembrados)

| columna | tipo | descripción |
|---|---|---|
| `legajo` | texto | Identificador del alumno (único en los datos limpios). |
| `dni` | texto | Documento, 8 dígitos sin puntos. En el duplicado sembrado aparece con puntos (ej. `20.123.456`). |
| `nombre` | texto | Nombre de pila. |
| `apellido` | texto | Apellido. |
| `email` | texto | Correo electrónico (algunos mal formados a propósito). |
| `fecha_nacimiento` | fecha (ISO `YYYY-MM-DD`) | Fecha de nacimiento (algunas mal formateadas a propósito). |
| `carrera` | texto | Nombre de la carrera; debe existir en `carreras.csv` (algunas inexistentes a propósito). |
| `sede` | texto | `Sede Central`, `Sede Norte`, `Sede Sur` o `Sede Virtual`. |
| `fecha_ingreso` | fecha (ISO `YYYY-MM-DD`) | Fecha de ingreso a la universidad. |

## facturas.csv (1 cuota por mes y por alumno, 2025)

| columna | tipo | descripción |
|---|---|---|
| `nro_factura` | texto | Número de factura, formato `F-2025-NNNNNN`. |
| `legajo` | texto | Referencia a `alumnos.legajo`. |
| `periodo` | texto | Período facturado, `YYYY-MM` (`2025-01` … `2025-12`). |
| `fecha_emision` | fecha (ISO) | Primer día del mes del período. |
| `vencimiento` | fecha (ISO) | Día 10 del mes del período. |
| `monto` | decimal (ARS) | Monto de la cuota (algunos negativos a propósito). |

## pagos.csv (pagos de enero a noviembre 2025)

| columna | tipo | descripción |
|---|---|---|
| `nro_pago` | texto | Número de pago, formato `P-NNNNNNN`. |
| `nro_factura` | texto | Referencia a `facturas.nro_factura` (algunos inexistentes a propósito). |
| `fecha` | fecha (ISO) | Fecha del pago (puede ser posterior al vencimiento: pago tardío). |
| `monto` | decimal (ARS) | Monto pagado (puede ser **parcial**, menor al de la factura). |
| `medio_pago` | texto | `Efectivo`, `Transferencia`, `Tarjeta de crédito`, `Tarjeta de débito` o `Mercado Pago`. |

## pagos_2025_12.csv (pagos de diciembre 2025 — dato que llega tarde)

Mismo esquema que `pagos.csv`, pero contiene **solo** los pagos de diciembre 2025. Existe para practicar el escenario de datos que llegan tarde en un archivo separado.

---

## Relaciones entre archivos

- `alumnos.legajo` ← `facturas.legajo`
- `facturas.nro_factura` ← `pagos.nro_factura`
- `alumnos.carrera` → `carreras.nombre`

## Errores sembrados a propósito

Las cantidades exactas están en `origen/errores_sembrados.json` (cada una entre 1% y 3% de las filas base). Sirven para comprobar, en la etapa de calidad, que las pruebas detectan todo.

| error | archivo | campo | cómo se manifiesta |
|---|---|---|---|
| vacíos en campos obligatorios | `alumnos.csv` | `apellido` | apellido vacío |
| filas duplicadas exactas | `facturas.csv` | (fila completa) | filas idénticas repetidas |
| fechas mal formateadas | `alumnos.csv` | `fecha_nacimiento` | `DD/MM/YYYY`, mes en texto o fechas inválidas |
| montos negativos | `facturas.csv` | `monto` | monto < 0 |
| pagos de facturas inexistentes | `pagos.csv` | `nro_factura` | factura que no está en `facturas.csv` |
| emails mal formados | `alumnos.csv` | `email` | sin `@`, doble `@`, espacios, etc. |
| alumnos de carrera inexistente | `alumnos.csv` | `carrera` | carrera que no está en `carreras.csv` |
| alumno duplicado (Splink) | `alumnos.csv` | (fila) | mismo alumno dos veces: copia con nombre mal escrito y DNI con puntos |

Los porcentajes se calculan sobre las filas **base limpias** (2.000 alumnos, 24.000 facturas, N pagos base), no sobre los totales finales con duplicados.
