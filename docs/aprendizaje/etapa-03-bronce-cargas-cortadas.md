# Etapa 3 (arreglo): reparar cargas cortadas en bronce

## El problema

Cargar un archivo en bronce son **dos escrituras separadas**:

1. Agregar las filas a la tabla (`bronce_alumnos`, etc.).
2. Registrar el archivo en el manifiesto (`_manifiesto`) con su huella SHA-256.

Delta Lake hace que **cada escritura sea atómica**: entra completa o no entra nada.
Pero son dos transacciones distintas. Si la corrida se corta entre la 1 y la 2, la
tabla tiene los datos y el manifiesto no lo sabe. Al reintentar, como el manifiesto
no tiene el archivo, se volvería a cargar y las filas quedarían **duplicadas**.

## La solución

Antes de cargar, `bronce.py` mira la propia tabla: si ya hay filas con ese
`_file_sha256` pero el archivo no está en el manifiesto, **no vuelve a agregarlas**.
Completa el manifiesto con esas filas y avisa `REPARADO`.

Es seguro confiar en eso gracias a la atomicidad: si hay filas con ese sha256,
el archivo entró entero (no puede haber entrado "a medias").

Los datos mismos son la fuente de verdad para reconciliar. El manifiesto es un
índice que se puede reconstruir.

## Conceptos

- **Transacción atómica**: una operación que se aplica completa o no se aplica.
- **Idempotencia**: correr el proceso dos veces deja el mismo resultado que una.
- **Reconciliación**: comparar dos registros (tabla y manifiesto) y corregir el
  que quedó atrasado.
- **Inyección de fallas**: romper el proceso a propósito para probar que se
  recupera. Acá: `BRONCE_SIMULAR_CORTE=<archivo>`.

## Cómo comprobarlo

```bash
rm -rf lakehouse
BRONCE_SIMULAR_CORTE=alumnos.csv .venv/bin/python spark/bronce.py   # se corta
.venv/bin/python spark/bronce.py   # REPARADO alumnos (2020 filas), carga el resto
.venv/bin/python spark/bronce.py   # todo SALTEADO
```

Resultado esperado: `bronce_alumnos` con 2020 filas, no 4040.
