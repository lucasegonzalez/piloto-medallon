---
name: nuevo-proyecto
description: Arma un proyecto nuevo con el mismo ecosistema (pipeline medallón + Vigía + Circuito) para otro cliente o área, con sus propias tablas, reglas y métrica. Usalo cuando Lucas diga "nuevo proyecto", "nuevo cliente" o "replicar el piloto".
---

# Nuevo proyecto con la plantilla

El piloto (`piloto-medallon`) es la plantilla. Un proyecto nuevo es **un cliente nuevo
en Vigía + una copia del pipeline** con otras tablas, reglas y métrica. Lo que no cambia:
el circuito, las compuertas, el registro (`gobierno/circuito.py`), Airflow, la página
Circuito y los agentes.

Antes de empezar, preguntale a Lucas (una sola vez, todo junto):

1. Nombre corto del proyecto, sin nombres reales de la organización (ej. `area-compras`).
2. Qué tablas llegan de origen (nombres y clave de cada una) y de dónde salen los CSV.
   Para practicar: datos inventados, nunca reales.
3. La métrica que hay que certificar (ej. "pedidos vencidos por proveedor") y quién es
   el área dueña.
4. Puerto para su Vigía (no 4180, que es el del piloto).

## Paso 1. Cliente nuevo en Vigía (sus reglas y su glosario, aparte)

```bash
cd ~/Developer/vigia-datos/local
npm run cliente -- <proyecto> --puerto <puerto>
```

Crea `datos/clientes/<proyecto>/privado`. En esa Vigía, el área carga la estructura
(consultas 1, 2 y 3), escribe las reglas de calidad por columna en **Catálogo de datos**
y acuerda la métrica en **Glosario**. Verificá: `curl -s localhost:<puerto>/api/health`.

## Paso 2. Copia del pipeline, sin datos

```bash
cd ~/Developer
git clone https://github.com/lucasegonzalez/piloto-medallon <proyecto>-pipeline
cd <proyecto>-pipeline && git remote remove origin
rm -rf lakehouse target gobierno/exportes *.duckdb origen/*.csv
```

Preparar los entornos como dice el README (`.venv`, `.jdk`, `.venv-airflow`).

## Paso 3. Lo que se adapta (y solo esto)

| Archivo | Qué cambia |
|---|---|
| `origen/` y el generador | Los CSV del proyecto (inventados para practicar) |
| `spark/bronce.py` | `ORDEN` y `TABLAS`: los archivos y tablas del proyecto |
| `spark/plata.py` | Una función `procesar_<tabla>` por tabla: tipos, clave, cruces |
| `spark/validar_plata.py` | `ESPERADOS`: los errores sembrados de los datos de prueba |
| `models/fuentes.yml` y `models/entrada/` | Las tablas de plata del proyecto y sus pruebas |
| `models/oro/` | La métrica del glosario del proyecto |
| `gobierno/leer_reglas.py` y `leer_glosario.py` | Nada: leen la carpeta de Vigía que les digas |
| `origen_sql/extraer.py` | Qué tablas son foto completa y cuáles incrementales (clave, columna de marca de agua, solape) |
| `models/fuentes.yml` (`freshness`) | Cada cuánto tiene que llegar algo nuevo de cada fuente |
| `gobierno/contrato_origen.yml` | Qué archivos y columnas manda el origen del cliente |
| `gobierno/politica_acceso.yml` | Qué roles tiene el cliente y qué ve cada uno; qué rol se publica |
| `meta.origen` en el `.yml` de oro | De qué columna de plata viene cada columna de oro (para el enmascarado) |

Antes de adaptar, leé `docs/estandares.md`: lo que dice vale igual para el proyecto nuevo
(ingesta idempotente, conservación, pruebas, frescura, log por corrida). Lo que cambia por
cliente son las reglas de negocio, y esas van en su Vigía.

Se corre con la carpeta de **su** Vigía:

```bash
VIGIA_PRIVADO=~/Developer/vigia-datos/datos/clientes/<proyecto>/privado .venv/bin/python pipeline.py
```

## Paso 4. Conectar el Circuito

Abrir su Vigía con `FARO_CIRCUITO=~/Developer/<proyecto>-pipeline/lakehouse/_estado`
(y, si querés el chat, `FARO_COPILOTO=opencode`). En **Control → Circuito** aparece su
caminito. Si agregaste pasos, sumalos a `QUE_ES` en `gobierno/circuito.py`, con su
herramienta, qué hacen y qué hacer si fallan.

## Paso 5. Verificar

- Correr el agente `verificador`, con los números esperados **del proyecto nuevo**:
  primero anotalos en su `.opencode/agents/verificador.md`.
- Correr el agente `guardian` antes de publicar nada.
- Contarle a Lucas qué quedó y qué falta, con los números.

## No hacer

- No usar datos reales para practicar, ni el nombre de la organización.
- No tocar el piloto ni su Vigía (`vigia-prueba`, puerto 4180).
- No subir nada a GitHub sin que Lucas lo pida.
