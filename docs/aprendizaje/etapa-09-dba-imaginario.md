# Etapa 9: el DBA imaginario cierra el circuito (y oro llega al tablero)

## Qué se hizo

- **Sistema de origen de mentira** (`origen_sql/crear_base.py`): una base SQLite que
  hace de SQL Server de la institución inventada, con los datos sucios de siempre.
- **Paso nuevo "Extraer del origen"** (`origen_sql/extraer.py`): saca los CSV de esa
  base, como el export nocturno de un sistema real. Si nada cambió, los archivos quedan
  byte por byte iguales y bronce no los vuelve a cargar.
- **El DBA imaginario** (`dba/dba_imaginario.py`): toma la lista de errores que le pasa
  el pipeline (clave, columna, regla; sin valores), decide qué puede corregir y cómo,
  escribe el SQL y lo aplica en el origen. Lo que no depende de él queda pendiente,
  con el área que lo tiene que resolver.
- **Paso nuevo "Publicar oro"** (`gobierno/publicar_oro.py`): deja oro en CSV en
  `publicado/` (y en la carpeta de `PUBLICAR_EN`, por ejemplo Google Drive) para que
  lo lea Looker Studio.
- Vigía muestra todo en **Control → Circuito**: el origen, lo que hizo el DBA (por
  motivo) y el tablero.

## Por qué

Faltaba la mitad del ciclo. El pipeline detectaba y avisaba, pero nadie corregía, y
en una institución el único que puede corregir en la fuente es el DBA. Ahora el
círculo se ve entero: **detectar → avisar → corregir en el origen → volver a medir**.

El pipeline nunca toca el dato de origen: lo copia (bronce), separa lo malo
(cuarentena) y le pasa la lista al DBA. Si el pipeline "arreglara" datos, se perdería
la trazabilidad, que es lo que hace confiable el número de oro.

## Cómo corrige el DBA (cada motivo, como una persona)

| Error | Qué hace | Por qué |
|---|---|---|
| Fila repetida exacta | Borra la copia (DELETE) | Llegó dos veces |
| Monto negativo | Lo deja en positivo (UPDATE) | El signo estaba mal |
| Fecha mal escrita | La reescribe AAAA-MM-DD; si es imposible (31/02), pendiente | Hay que pedir el documento |
| Email mal formado | Le asigna el mail institucional | El del sistema estaba roto |
| Apellido vacío | Lo completa desde el legajo en papel | Es dato obligatorio |
| Carrera inexistente | La deduce por la cuota que se le factura, si hay una sola | Cruzando con facturación |
| Pago de factura inexistente | No lo toca: pendiente | Lo tiene que aclarar Tesorería |

`--porcentaje 60` simula un día de trabajo (no corrige todo de una vez).
`--mostrar` dice qué haría sin tocar nada.

## Conceptos

- **Corrección en la fuente**: el dato se arregla donde nace, no en el pipeline.
- **Entrega nueva, no pisada**: el archivo corregido entra a bronce como un batch
  nuevo; el anterior queda (historia y time travel). Plata usa el último de cada
  archivo.
- **Lo que depende de otras áreas**: no todo error es técnico. Algunos los tiene que
  resolver el negocio (Tesorería, Alumnos). El circuito lo muestra para que no se
  pierda.
- **Capa de consumo**: el tablero lee solo oro, publicado. Nunca bronce ni plata.

## Cómo comprobarlo

```bash
.venv/bin/python origen_sql/crear_base.py           # una vez
.venv/bin/python pipeline.py                        # corrida 1: los números de siempre
.venv/bin/python dba/dba_imaginario.py --porcentaje 60
.venv/bin/python pipeline.py                        # corrida 2: lo corregido entra por el origen
```

Esperado (datos de prueba):

| Qué | Corrida 1 | Después del DBA (60 %) |
|---|---|---|
| Extraer del origen | 5 archivos iguales | alumnos.csv y facturas.csv con cambios |
| Validación de plata | todo coincide | todo coincide |
| Lista para el DBA | 1.183 errores | 737 |
| Avisos de dbt | 1893 · 321 · 20 | 858 · 121 · 20 |
| Oro | $ 301.368.097 · 1.743 de 1.860 | $ 317.371.464 · 1.832 de 1.948 |
| DBA | — | corrigió 446; 439 pendientes de otras áreas |

En Vigía (Control → Circuito), la parada **Lista al DBA** muestra lo que hizo por
motivo, el chequeo del día dice qué quedó pendiente y de qué área, y el histórico de
oro (`oro_historico_deuda_vencida`) tiene una fila por corrida: antes y después.
