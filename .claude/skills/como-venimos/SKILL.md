---
name: como-venimos
description: Responde "¿cómo venimos?" sobre el pipeline - qué paso falló, cuándo, qué expectativa no se cumple y qué hacer - leyendo el registro del circuito. Usalo cuando Lucas pregunte por el estado, los errores o el próximo paso, aunque Vigía esté apagado.
---

# ¿Cómo venimos?

Es el mismo chequeo que la página **Circuito** de Vigía, pero desde la terminal.
Solo lectura: no corras el pipeline ni cambies archivos para responder.

## Qué leer

1. `lakehouse/_estado/circuito.json`: la última corrida.
   - `corrida`: id, origen (`pipeline.py` o `airflow`), inicio, fin, estado.
   - `pasos`: cada paso con estado (`ok`, `aviso`, `fallo`, `no_corrio`, `salteado`),
     horas, duración, motivo, `si_falla` (qué hacer) y `comando` (cómo reintentarlo).
   - `expectativas`: pruebas de dbt (`pass`, `warn`, `fail`, `error`) y reglas de Vigía
     (`ok`, `debajo`), con tabla, columna, filas que no cumplen y cuándo.
   - `cuarentena`: errores por tabla, columna y motivo (solo conteos).
2. `lakehouse/_estado/circuito-historial.jsonl`: las corridas anteriores, una por línea.
3. Si hace falta: `.venv/bin/python estado.py` (dice el próximo paso).

## Cómo responder

En este orden, corto:

1. **Qué pasó**: el paso que falló (o "todo bien"), cuándo, y las expectativas que no
   se cumplen con su tabla, columna y cantidad de filas.
2. **Por qué importa**, en una línea (por ejemplo: "hasta que pase, la métrica de oro
   no está certificada").
3. **Qué hacer**, en pasos numerados: usá el `si_falla` y el `comando` del paso.
4. Lo que queda pendiente de Lucas (por ejemplo, cargar la consulta 5 en Vigía).

Compará con la corrida anterior si ayuda ("ayer pasaba; hoy falla desde las 17:01").

## Reglas

- Nunca muestres valores de filas. Si hace falta ver filas, eso lo hace el DBA con la
  lista `gobierno/exportes/errores_para_dba.xlsx`, que tiene la clave y la regla.
- No inventes números: si algo no está en el registro, decilo.
