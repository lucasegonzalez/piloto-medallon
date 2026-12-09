# Etapa 4: plata y cuarentena con Spark

## Qué hace

`spark/plata.py` lee bronce (todo texto, tal cual llegó) y deja cada fila en uno de
dos lugares:

- `plata_<tabla>`: filas válidas, con tipos correctos (fechas, enteros, decimales).
- `cuarentena_<tabla>`: filas inválidas, **tal cual vinieron**, con `dq_errors`
  (la lista de reglas que fallaron), `is_valid = false` y el origen de cada fila.

`spark/validar_plata.py` comprueba el resultado contra `origen/errores_sembrados.json`.

## Conceptos

- **Plata se rearma completa desde bronce.** Si cambia una regla, se vuelve a
  correr y listo. Delta guarda las versiones anteriores, así que no se pierde
  historial (`DESCRIBE HISTORY` muestra la versión 0, 1, ...).
- **Solo el último batch de cada archivo.** Bronce guarda todo; plata toma la
  versión más reciente de cada archivo de origen.
- **Conversión segura de tipos (`try_cast`).** Un valor que no se puede convertir
  queda en null y una regla marca la fila. La corrida nunca se rompe por un dato malo.
- **Fechas solo en ISO (`AAAA-MM-DD`).** "07/09/2007" puede ser 7 de septiembre o
  9 de julio: plata no adivina, lo manda a cuarentena.
- **Patrón de cuarentena.** No se borra nada. Lo inválido queda guardado con el
  motivo, para revisarlo o corregirlo en el origen.
- **Conservación de filas.** Bronce = plata + cuarentena, siempre. Si no da, se
  perdieron filas en el camino.
- **El que procesa no se califica a sí mismo.** La validación es un script aparte
  que además busca **falsos positivos** (reglas que atrapan filas buenas) y sale
  con error si algo no cierra. Airflow lo va a usar para frenar el pipeline.

## Reglas por tabla

| Tabla | Reglas |
|---|---|
| carreras | id entero, nombre obligatorio, duración > 0, cuota > 0 |
| alumnos | legajo, nombre y apellido obligatorios; DNI de 7-8 dígitos (se normaliza: `20.123.456` → `20123456`); email válido; fechas ISO válidas; carrera existente |
| facturas | período `AAAA-MM`, fechas válidas, monto numérico y > 0 |
| pagos | fecha válida, monto > 0, medio de pago obligatorio, factura existente |
| todas | duplicados exactos: queda la primera copia, las demás van a cuarentena |

## Decisiones que cambian los números

- **Pago huérfano = factura que no existe en ningún lado.** Los pagos de facturas
  que existen pero están en cuarentena (monto negativo) siguen en plata: ese cruce
  se prueba en dbt. Si se marcaran acá, la cuarentena tendría más de los 423 sembrados.
- **Duplicados tipo Splink quedan en plata.** Mismo alumno con otro legajo y el
  nombre mal escrito ("Francesco" / "Frnacesco"). Acá solo se normaliza el DNI; se
  resuelven en la etapa opcional de Splink.
- **`carrera_id` en `plata_alumnos`.** Se agrega el id de la carrera, que usa el
  modelo estrella de la capa oro.

## Números esperados

| Tabla | Bronce | Plata | Cuarentena | Error sembrado |
|---|---:|---:|---:|---|
| carreras | 15 | 15 | 0 | — |
| alumnos | 2020 | 1860 | 160 | 40 apellido vacío, 40 fecha, 40 email, 40 carrera |
| facturas | 24240 | 23640 | 600 | 360 monto negativo, 240 duplicadas |
| pagos | 21562 | 21139 | 423 | 423 factura inexistente |

Más: 20 DNI repetidos en `plata_alumnos` (los duplicados tipo Splink).

## Cómo comprobarlo

```bash
.venv/bin/python spark/plata.py
.venv/bin/python spark/validar_plata.py ; echo "exit=$?"   # "todo coincide", exit=0
```
