# Etapa 13: oficio de software (pruebas, integración continua, Docker y costos)

## Qué se hizo

1. **Pruebas unitarias** (`pruebas/`, con pytest), 35 en total. Cubren:
   - la marca de agua y el solape;
   - el contrato con el origen;
   - la clasificación y la política de acceso;
   - la clave de los seudónimos;
   - la detección de secretos;
   - el perfil de distribución;
   - la frescura;
   - la ontología;
   - la documentación;
   - la estimación de costos.

   No necesitan Java, Spark corriendo ni datos.
2. **Sin errores silenciosos**: una prueba recorre todo el código y falla si un `except`
   se traga un error con `pass` o atrapa `Exception` sin justificarlo. Se corrigieron
   siete lugares que escondían el motivo de un problema.
3. **Integración continua** (`.github/workflows/pruebas.yml`): en cada rama, GitHub corre
   en una máquina limpia:
   - las pruebas;
   - la revisión de documentación;
   - la revisión de seguridad;
   - `dbt parse`;
   - y construye la imagen de Docker.
4. **Docker** (`Dockerfile`): Python 3.12, Java 17 y las versiones del piloto, para que
   corra igual en cualquier máquina. Vigía se monta en solo lectura y la clave nunca va
   en la imagen.
5. **Estimación de costos** (`gobierno/estimar_costo.py` y `gobierno/costos.yml`):
   costo mensual en AWS a partir de lo que el piloto ya mide (duración de cada corrida y
   tamaño del lakehouse). Compara dos escenarios: la máquina prendida todo el mes y la
   máquina prendida solo para correr.
6. **`docs/pendientes.md`**: todo lo que falta, en un solo lugar.

## Por qué

- En una entrevista o en un trabajo no alcanza con "anda en mi máquina": hay que mostrar
  que está probado, que corre en otra máquina y cuánto cuesta.
- Un error escondido es peor que uno que frena. En la vida real, un `try/except` que se
  traga el error deja datos mal sin que nadie se entere.
- Las pruebas encontraron en el acto un error real: la revisión de seguridad marcaba
  `.env.example` (que sí se puede versionar) como archivo de secretos.

## Conceptos

- **Prueba unitaria**: prueba una pieza chica, aislada, con datos armados a mano.
- **Integración continua (CI)**: cada cambio se prueba solo, en una máquina limpia, antes
  de unirlo.
- **Contenedor (Docker)**: el programa con todo lo que necesita (versiones, Java), igual
  en cualquier máquina.
- **FinOps**: pensar el costo como parte del diseño. Una carga diaria no necesita una
  máquina prendida todo el mes.

## Cómo comprobarlo

```bash
.venv/bin/python -m pip install -r requirements-dev.txt
.venv/bin/python -m pytest pruebas -q                       # 35 passed
.venv/bin/python gobierno/estimar_costo.py                  # costo con lo medido
.venv/bin/python gobierno/estimar_costo.py --escala 100     # para un cliente 100 veces más grande
```

En GitHub: la pestaña **Actions** del repositorio muestra cada corrida, en verde o en
rojo.
