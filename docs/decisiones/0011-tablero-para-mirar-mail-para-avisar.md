# 0011 — Tablero para mirar, mail para avisar, kanban para hacer; solo se publica lo certificado

- **Estado:** aceptada
- **Fecha:** 2026-12-16
- **Quién decide:** Lucas (y Tesorería, dueña de la métrica)

## Contexto

La métrica certificada tiene que llegar a Tesorería, y los problemas tienen que llegar
a quien los puede arreglar. Hasta ahora el pipeline publicaba los CSV aunque la métrica
no quedara certificada, y nadie se enteraba de nada si no corría `estado.py`. Un tablero
que muestra un número sin certificar, o un mail que llega todos los días igual, terminan
en lo mismo: la gente deja de creer en el dato.

## Opciones consideradas

1. Publicar siempre y marcar en el tablero si está certificado. A favor: siempre hay un
   número nuevo. En contra: quien mira rápido usa el número malo.
2. **Publicar solo lo certificado** y, si no, dejar el último bueno con la fecha y el
   motivo a la vista. A favor: lo que se ve siempre es confiable. En contra: el tablero
   puede quedar un día atrasado (y lo dice).
3. Avisos por mail que se mandan solos (Gmail con contraseña de aplicación o API). A
   favor: automático. En contra: credenciales en la Mac, y un error de destinatario
   manda datos a quien no debe.
4. **Avisos como borradores** (`.eml`) que una persona revisa y manda. A favor: sin
   credenciales, sin riesgo de mandar algo mal mientras se aprende. En contra: hay que
   abrirlos.

## Decisión

Opciones 2 y 4. Cada canal tiene un uso: el **tablero** (Looker Studio, vía una hoja de
Google con lo publicado) es para **mirar**; el **mail** es para **avisar**, y solo cuando
pasa algo que pide una acción (métrica sin certificar, salto grande, registros por
revisar que cambiaron, pipeline frenado); el **kanban**, más adelante, para **hacer**
(cada problema, una tarjeta con dueño). La regla de certificación vive en un solo lugar
(`gobierno/certificacion.py`) y la usan `estado.py` y `publicar_oro.py`.

## Consecuencias

- Lo publicado siempre es certificado; `_estado_publicacion.csv` dice de cuándo es.
- Los avisos no llevan valores de filas ni datos personales: solo conteos y motivos.
- No se repite un aviso a un área si su cuenta no cambió.
- Pendiente: mandar solos (cuando corra en un servidor, con una cuenta del equipo) y
  las tarjetas en una copia del kanban para el piloto.
