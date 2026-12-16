# Tablero en Looker Studio: flujo, armado y comunicación

Guía práctica para llevar la métrica certificada a un tablero que Tesorería pueda mirar,
y para avisar a las personas solo cuando hace falta.

## El flujo

```
pipeline.py ──► publicado/*.csv ──► carpeta de Drive ──► Google Sheets ──► Looker Studio
 (solo si está     (rol "tablero":    (PUBLICAR_EN o      (Apps Script:      (lo mira
  certificado)      sin datos          subida a mano)      una pestaña por    Tesorería)
                    personales)                            CSV)
```

- **Solo se publica lo certificado.** Si una corrida no certifica la métrica,
  `publicar_oro.py` no pisa lo publicado: el tablero sigue con el último número bueno.
  `_estado_publicacion.csv` dice de cuándo es el dato y por qué no hay uno nuevo.
- **Nada personal sale de la Mac**: lo publicado es la copia del rol `tablero`, y la
  "Revisión de seguridad" frena si encuentra algo personal.
- **Looker no ve la base**: lee una hoja de cálculo con lo publicado, nada más.

## Tres canales, cada uno para algo

| Canal | Para qué | Cuándo | Quién |
|---|---|---|---|
| Tablero (Looker) | **Mirar** | Cuando la persona quiere | Tesorería y quien ella autorice |
| Mail (borradores en `comunicaciones/`) | **Avisar** | Solo si pasa algo que pide una acción | Tesorería, áreas dueñas, equipo de datos |
| Kanban (más adelante) | **Hacer** | Cada problema, una tarjeta con dueño hasta resolverse | Áreas que corrigen el origen |

Un aviso que llega todos los días aunque no pase nada se deja de leer. Por eso
`gobierno/avisos.py` avisa a cada área solo cuando cambia su cuenta de registros para
revisar, y a Tesorería solo si la métrica no quedó certificada o saltó mucho.

## 1. La carpeta de Drive

En Drive (cuenta personal), una carpeta `Piloto UNRE/publicado`. Para que los CSV
lleguen solos, dos caminos:

- **Google Drive para computadoras**: la carpeta aparece en la Mac; se define
  `PUBLICAR_EN` con esa ruta (por ejemplo
  `~/Library/CloudStorage/GoogleDrive-<tu cuenta>/Mi unidad/Piloto UNRE/publicado`).
  `publicar_oro.py` deja ahí una copia en cada corrida certificada.
- **A mano**: arrastrar los CSV de `publicado/` a la carpeta. Alcanza para un piloto que
  se corre de vez en cuando.

## 2. La hoja de cálculo

1. Una hoja de cálculo nueva, `Piloto UNRE · datos del tablero`.
2. Extensiones → Apps Script: pegar `tablero/importar_publicado.gs`, poner el ID de la
   carpeta `publicado` en `CARPETA_ID`, guardar y ejecutar `actualizar`.
3. Opcional: ejecutar `instalarActualizacionDiaria` (todos los días a las 8).

Queda una pestaña por CSV. Los números y las fechas se guardan como tales. La pestaña
`_historial_importaciones` suma una fila por importación: cuándo entró, de qué publicación,
si estaba certificada y si el estado y los datos coinciden. Si en Drive se subió un archivo
dos veces ("conservar ambos"), se usa el más reciente y queda el aviso en esa fila.

**Permisos mínimos.** Sin manifiesto, Google le pide al script leer *y modificar* todo tu
Drive. `tablero/appsscript.json` lo limita a lo que usa: leer Drive, escribir solo en
esta hoja, el menú y la actualización diaria. Para usarlo: en Apps Script, Configuración
del proyecto → "Mostrar el archivo de manifiesto appsscript.json" y pegar ese contenido.
La primera ejecución pide autorización: como el script es tuyo y no está verificado por
Google, aparece "Google no verificó esta app" → Configuración avanzada → Ir a … Revisá que
la lista de permisos coincida con la del manifiesto antes de aceptar.

## 3. El tablero

En [Looker Studio](https://lookerstudio.google.com/): Crear → Informe → Hojas de cálculo
de Google → la hoja → una fuente de datos por pestaña.

**Página 1 · Deuda vencida**

| Qué | Gráfico | Fuente | Campos |
|---|---|---|---|
| De cuándo es el dato | Tabla de una fila, arriba de todo | `_estado_publicacion` | `dato_certificado_al`, `certificada`, `motivo` |
| El número | Tarjeta de resultados (moneda ARS) | `oro_metrica_deuda_vencida` | `deuda_vencida_total` |
| A cuántos alumnos | Dos tarjetas y un campo calculado | `oro_metrica_deuda_vencida` | `alumnos_con_deuda`, `alumnos_validados`; `% con deuda = alumnos_con_deuda / alumnos_validados` |
| Por carrera | Barras horizontales, ordenadas | `oro_deuda_vencida_por_alumno` | dimensión `carrera_nombre`, métrica SUMA(`deuda_vencida`) |
| Por sede | Barras o tabla | `oro_deuda_vencida_por_alumno` | `sede`, SUMA(`deuda_vencida`), RECUENTO |
| Antigüedad de la deuda | Barras | `oro_deuda_vencida_por_alumno` | campo calculado `tramo` (abajo) |
| Cómo viene | Serie temporal | `oro_historico_deuda_vencida` | `medido_en`, `deuda_vencida_total` |
| Lo que quedó afuera y por qué | Tabla | `oro_deuda_excluida` | `motivo`, `cantidad`, `monto` |

Filtros arriba: `carrera_nombre` y `sede`.

Campo calculado `tramo`, en la fuente `oro_deuda_vencida_por_alumno`:

```
CASE
  WHEN dias_de_atraso <= 30 THEN "1. hasta 30 días"
  WHEN dias_de_atraso <= 90 THEN "2. 31 a 90 días"
  WHEN dias_de_atraso <= 180 THEN "3. 91 a 180 días"
  ELSE "4. más de 180 días"
END
```

**Página 2 · Cómo leer este tablero**: un texto con la definición de la métrica (la del
glosario de Vigía), quién es la dueña (Tesorería), de cuándo son los datos, qué no
incluye (lo de la tabla "lo que quedó afuera") y a quién preguntar.

**Buenas prácticas del tablero**
- El título dice la conclusión, no el nombre del gráfico ("La deuda vencida se concentra
  en tres carreras", no "Deuda por carrera").
- La fecha del dato y si está certificado van arriba, siempre visibles.
- Un número sin definición no se publica: la página 2 es parte del tablero.

## 4. Compartir

- Compartir el informe con personas puntuales, como **lectores**. Nunca "cualquiera con
  el enlace".
- Las fuentes de datos con las **credenciales del propietario**: así los lectores ven el
  tablero sin tener acceso a la hoja de cálculo ni a la carpeta.
- La hoja de cálculo y la carpeta quedan solo para vos.

## 5. Los avisos

Después de cada corrida, `comunicaciones/<fecha-hora>/` tiene un `.eml` por aviso y un
`LEEME.md` con la lista. Doble clic abre el borrador en Mail o Outlook. Los destinatarios
están en `gobierno/destinatarios.yml`, con direcciones de prueba (`example.com`): para
probar, cambialas por tuyas. Los avisos nunca llevan valores de filas: la lista con las
claves se comparte por el canal que se acuerde con cada área.

## Qué falta (anotado en `pendientes.md`)

- Que los avisos se manden solos (Gmail con una cuenta del equipo, o el kanban), cuando
  el piloto corra en un servidor.
- Tarjetas en una copia del kanban para el piloto: cada aviso a un área como tarjeta que
  el pipeline cierra cuando los errores bajan.
