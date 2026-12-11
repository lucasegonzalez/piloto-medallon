# Etapa 7: oro y la métrica certificada "Deuda vencida por alumno"

## Qué se hizo

Oro es la capa para decidir: pocas tablas, con números que alguien va a mirar en un
tablero. Acá se armó la primera métrica **certificada**: su definición la escribió el
área dueña en Vigía, el pipeline la calcula tal cual y dbt prueba que el número cierra.

```
Glosario de Vigía ──glosario.json──> leer_glosario.py ──> metricas_oro.json (versionado)
 (Tesorería define                         │
  y acuerda el término)                    ├──> macros/generado_metricas_vigia.sql
                                           └──> models/oro/generado_metricas.md (dbt docs)
                                                         │
plata (Spark) ──────────────────────────────> dbt run: models/oro/  ──> dbt test: tests/oro_*.sql
```

| Tabla de oro | Qué tiene |
|---|---|
| `oro.oro_deuda_vencida_por_alumno` | Una fila por alumno validado: facturas vencidas impagas, deuda, vencimiento más antiguo y días de atraso |
| `oro.oro_deuda_excluida` | Lo que la definición deja afuera, informado aparte |
| `oro.oro_metrica_deuda_vencida` | Una fila: el número del tablero, con su área dueña y su estado en el glosario |

## La definición (glosario de Vigía)

- **Deuda de una factura** = máx(monto − pagado hasta la fecha de corte, 0), solo si el
  vencimiento es anterior a la fecha de corte. Cuentan los pagos parciales, y pagar de
  más no resta deuda de otras facturas.
- **Fecha de corte**: parámetro de dbt (`fecha_corte`, por defecto 31/12/2025). Así el
  número no cambia solo con el paso de los días.
- **Afuera de la métrica, pero informado**: facturas de alumnos en cuarentena y pagos
  de facturas en cuarentena.
- **Grano**: un alumno (legajo) a una fecha de corte. **Semi sumable**: se suma entre
  alumnos, no entre fechas de corte (sería contar dos veces la misma deuda).

## Conceptos

- **Métrica certificada.** Un número que la organización acepta como oficial. Tiene
  que cumplir tres cosas: una definición escrita y acordada con el dueño, un cálculo
  que la sigue y pruebas que demuestran que el número cierra. Si falta una, el
  número existe pero no está certificado.
- **Capa semántica (en chico).** La definición vive en un solo lugar (el glosario) y
  todo lo demás la lee: el código, la documentación de dbt y el tablero. Si alguien
  pregunta "¿qué es deuda vencida?", hay una sola respuesta.
- **Grano y aditividad.** Decir qué es "uno" evita contar dos veces al cruzar tablas.
  Decir si se puede sumar evita que alguien sume saldos de distintos meses.
- **Fecha de corte.** Las métricas de saldo (stock) se calculan "a una fecha"; las de
  flujo (cobranzas del mes) se calculan "en un período".
- **Lo excluido se informa, no se esconde.** Si la métrica deja algo afuera por una
  regla, el tablero tiene que mostrar cuánto quedó afuera.

## Las pruebas de oro

| Prueba | Qué garantiza |
|---|---|
| `oro_conservacion_deuda` | Toda la deuda vencida de plata está en oro o en lo excluido: no se perdió ni se duplicó nada en los cruces |
| `oro_metrica_acordada` | La métrica está "acordada" en el glosario. Si el área la vuelve a "propuesto", falla |
| `oro_columnas_del_glosario` | Oro usa exactamente las columnas que el área declaró en el glosario (linaje acordado) |
| `unique` / `not_null` / `no_negativo` | Un registro por legajo, sin vacíos y sin deuda negativa |

## Lo que mostró

Al 31/12/2025:

- **Deuda vencida certificada:** $ 301.368.097, en 1.743 de 1.860 alumnos validados
  (4.855 facturas vencidas impagas).
- **Fuera de la métrica:** $ 25.383.467 en 426 facturas vencidas impagas de alumnos en
  cuarentena, y 318 pagos ($ 26.931.308) de facturas en cuarentena.
- **Casi todos los alumnos deben algo.** Es por cómo se inventaron los datos: el
  generador reparte al azar un 12 % de facturas impagas y un 10 % de pagos parciales
  entre todos los alumnos. No hay patrones (por carrera, sede o medio de pago). Para
  la etapa de ML hay que sembrar patrones en el generador: si no, no hay nada que
  aprender.

## Decisiones de diseño

| Tema | Decisión | Por qué |
|---|---|---|
| Dónde vive oro | Tablas de dbt en DuckDB (esquema `oro`), no en el lakehouse | Es el patrón habitual: Spark arma bronce y plata, y el warehouse arma las métricas. En AWS se puede mover. |
| Dónde vive la definición | Glosario de Vigía, leído por `leer_glosario.py` | Una sola definición; el código no la reescribe |
| Certificación | Acordada en el glosario + pruebas de oro | Ni el código solo ni el papel solo alcanzan |
| Oro en Vigía | `exportar_estructura.py` exporta el esquema `oro` y su linaje | Para que Vigía lo muestre en la capa oro y en el linaje |

## Cómo comprobarlo

```bash
.venv/bin/python pipeline.py      # ahora son 9 pasos
.venv/bin/python estado.py        # paso "Oro: métrica" → CERTIFICADA y el número
```

Esperado: `dbt run` PASS=13 y `dbt test` PASS=28 WARN=3 ERROR=0.

**Experimento: sacarle la certificación.** En Vigía, en el glosario, desmarcá "Acordado
con el área" del término y corré `pipeline.py`: el número se sigue calculando, pero
`oro_metrica_acordada` falla y `estado.py` muestra "NO certificada". Volvé a marcarlo.

**Experimento: otra fecha de corte.**
`.venv/bin/dbt run --select oro --vars '{fecha_corte: "2025-06-30"}'` y consultá
`oro.oro_metrica_deuda_vencida`: a mitad de año hay menos facturas vencidas.
