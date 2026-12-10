# Etapa 5: el ciclo con Vigía datos (gobernanza → pipeline)

## Qué se hizo

Las reglas de calidad dejaron de estar escritas a mano en `spark/plata.py`. Ahora se
definen en **Vigía datos**, la herramienta de gobernanza, y el pipeline las lee.

```
lakehouse (Spark)  --exportar_estructura.py-->  Consulta 1 y 2 (.xlsx)  --Cargar archivo-->  Vigía datos
                                                                                                 |
                                                         el área define dueños, clasificación y reglas
                                                                                                 |
plata.py  <--reglas_plata.json--  leer_reglas.py  <--metadatos.json (solo lectura)-------------  +
```

1. `gobierno/exportar_estructura.py` registra las tablas Delta en DuckDB y exporta su
   estructura en el formato de las consultas 1 (tablas y columnas) y 2 (linaje) de Vigía.
2. En Vigía se cargan esos archivos y una persona define, sobre las vistas de plata,
   dueño, referente, custodio, clasificación (Ley 25.326) y reglas de calidad.
3. `gobierno/leer_reglas.py` lee `metadatos.json` de la carpeta de prueba de Vigía
   (nunca escribe ahí) y genera `gobierno/reglas_plata.json`, que se versiona.
4. `spark/plata.py` aplica esas reglas para decidir qué va a cuarentena.

## Conceptos

- **Metadatos como código.** Las reglas son datos que viven en un sistema de
  gobierno, no líneas de código. Cambiar una regla es cambiarla en Vigía y volver a
  correr el pipeline. Cambiar de rubro es definir otras reglas, sin tocar plata.
- **Dos clases de reglas.**
  - De **negocio** (en Vigía): "el email tiene que tener formato de correo",
    "el monto tiene que ser mayor que cero", "el apellido es obligatorio".
  - **Mecánicas** (en el código): convertir texto a fecha o número, claves sin las
    que una fila no se puede procesar, cruces entre tablas y duplicados exactos.
- **Ida y vuelta con archivos.** Vigía no se conecta al pipeline ni el pipeline a
  Vigía: se pasan archivos. Es lo mismo que pasa en un trabajo real con el DBA.
- **Trazabilidad.** En la cuarentena, `dq_errors` dice qué regla falló:
  `vigia:email:formato` viene de Vigía, `fecha_nacimiento_no_convertible` es mecánica.

## Decisiones de diseño

| Tema | Decisión | Por qué |
|---|---|---|
| Formato de email | Expresión regular, más estricta que el `LIKE` de Vigía | Vigía corre en SQL Server sin expresiones regulares; su patrón deja pasar `a@@b.com` |
| Vacíos | No cuentan como falla de rango ni de formato | Igual que en Vigía: los vacíos los mide la completitud |
| "Obligatorio" | Una condición: `apellido IS NOT NULL AND apellido <> ''` | En Vigía "obligatorio" no es un tipo de regla |
| Monto | Condición `monto > 0`, no rango "desde 0" | Un rango desde 0 deja pasar el cero |
| Umbral (%) | No se usa en plata | Plata decide fila por fila; el umbral es para medir (etapa 6) |
| Seguridad | `leer_reglas.py` solo lee una carpeta `vigia-prueba` | Nunca leer la carpeta de datos de otra instalación |

## Errores encontrados en el camino

- **Un CSV que empieza con "TABLE" se lee vacío en Vigía**: la librería de planillas
  lo confunde con otro formato (DIF). Por eso la exportación va en Excel.
- **DuckDB 2.x no tiene extensión `delta` para macOS Intel**: se fija DuckDB 1.4.3.
- **Vigía vuelve a sugerir una regla que se quitó** si la columna tiene otra regla de
  distinto tipo. Queda anotado como mejora de Vigía.

## Cómo comprobarlo

```bash
.venv/bin/python gobierno/leer_reglas.py      # 10 reglas -> gobierno/reglas_plata.json
.venv/bin/python spark/plata.py               # mismos conteos que antes: 160 / 600 / 423
.venv/bin/python spark/validar_plata.py       # "todo coincide"
```

Prueba de que la gobernanza manda: quitar en Vigía la regla de `apellido`, volver a
correr los tres comandos y ver que 40 alumnos sin apellido pasan a plata y que la
validación falla (`vigia:apellido:condicion esperado 40 | en cuarentena 0`). Después,
volver a poner la regla.
