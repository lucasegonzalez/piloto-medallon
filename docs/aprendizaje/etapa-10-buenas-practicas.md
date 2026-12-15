# Etapa 10: buenas prácticas (estándares, ingesta incremental, frescura y logging)

## Qué se hizo

1. **`docs/estandares.md`**: las reglas de plataforma de cada etapa, con cómo se cumplen
   acá, cómo se comprueban y la fuente (documentación de dbt, Airflow, Databricks,
   Microsoft y AWS). Separa las reglas de plataforma (las cambia el equipo de datos, con
   una rama) de las de negocio (las cambia el área, en Vigía).
2. **Ingesta incremental de pagos**: "Extraer del origen" ya no exporta solo fotos
   completas. Los pagos nuevos se traen desde la **marca de agua**, con una **ventana de
   solape** de 48 h, y se descarta lo que ya había entrado. Para probarlo,
   `origen_sql/simular_dia.py` agrega pagos inventados a la base de origen.
3. **Red de seguridad en plata**: un pago cuya clave ya llegó en otra carga va a
   cuarentena (`clave_repetida`), y `validar_plata.py` tiene un control 5 que exige
   cero `nro_pago` repetidos en plata.
4. **Frescura de dbt**: un paso nuevo, "dbt: frescura del origen" (`dbt source
   freshness`), mide hace cuánto entró el último dato a bronce. Aparece como expectativa
   en el Circuito de Vigía y en `estado.py`.
5. **Log por corrida**: `lakehouse/_estado/logs/<corrida>.jsonl`, una línea JSON por
   evento con el id de la corrida.

## Por qué

- Traer la tabla entera todos los días funciona con 20 mil pagos, no con 20 millones. Los
  pagos son hechos que solo se agregan: alcanza con traer lo nuevo.
- Una carga que se puede repetir sin duplicar (idempotente) es lo que permite reintentar
  sin miedo, sea a mano o desde Airflow.
- Si el origen deja de mandar datos, nada falla, pero el tablero muestra números viejos.
  La frescura convierte ese silencio en un aviso.
- Con un log en texto hay que leer la consola. Con un log estructurado se puede preguntar
  cuánto tarda cada paso o cuántas corridas fallaron esta semana.

## Conceptos

- **Foto completa vs. incremental**: carreras, alumnos y facturas siguen como foto
  completa, porque son chicas o cambian. Los pagos son incrementales.
- **Marca de agua** (`lakehouse/_estado/marca_de_agua.json`): la hora de registro
  (`_alta`) del pago más nuevo que se trajo. Avanza recién después de escribir el
  archivo.
- **Ventana de solape**: se pide desde la marca menos 48 h (`SOLAPE_HORAS`), para no
  perder pagos que se confirmaron con una hora anterior.
- **Zona de aterrizaje**: los `origen/pagos_inc_*.csv`. Lo que ya está ahí no se vuelve a
  extraer, aunque se pierda la marca.
- **Frescura** (`loaded_at_field: _ingested_at`, `warn_after`, `error_after` en
  `models/fuentes.yml`): pagos avisa a los 7 días sin nada nuevo y da error a los 30;
  facturas avisa a los 30.
- **Log estructurado**: una línea JSON por evento con hora, nivel, id de corrida, paso,
  duración y conteos. Nunca valores de filas.

## Cómo comprobarlo

```bash
.venv/bin/python pipeline.py                                    # igual que antes: los mismos números
.venv/bin/python origen_sql/simular_dia.py --pagos 25
.venv/bin/python pipeline.py                                    # "nuevos 25 -> pagos_inc_...csv"; control 5: 25 incrementales, 0 repetidos
.venv/bin/python origen_sql/simular_dia.py --pagos 10 --atrasados 3
.venv/bin/python pipeline.py                                    # "en la ventana 35, ya habían entrado 25, nuevos 10"
.venv/bin/python pipeline.py                                    # "nuevos 0": no se duplica nada
.venv/bin/python estado.py                                      # líneas de marca de agua y frescura
```

Prueba de la red de seguridad: borrar `lakehouse/_estado/marca_de_agua.json` y correr
`pipeline.py`. Dice `ya habían entrado 20, nuevos 0`, porque la zona de aterrizaje
alcanza para no duplicar.

En Vigía → Control → Circuito, la parada **Entrada (dbt)** incluye la frescura, y la
tabla de expectativas muestra "último dato hace … (aviso a los 7 días, error a los 30
días)".

Lo que no cubre: cambios o borrados de pagos que ya entraron (eso es CDC). Ver
`docs/estandares.md`.
