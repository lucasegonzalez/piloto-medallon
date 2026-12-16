# Camino a producción

Qué cambia cuando el piloto deje de ser un laboratorio y pase a trabajar con datos
reales. Es un plan, no algo hecho: cada fila dice cómo está hoy, cómo tiene que quedar y
qué hay que hacer. Cuando una fila se resuelve, se marca y se anota en `CHANGELOG.md`;
si la solución es una decisión importante, va también a `docs/decisiones/`.

Lo que **no** cambia es la arquitectura: capas (bronce, plata, oro), cuarentena con
motivo, reglas y métricas desde Vigía, compuertas, frescura, contrato, control de
volumen, log por corrida, enmascarado por rol y Circuito. Cambian las puntas: de dónde
salen los datos, quién corrige, dónde corre y quién entra.

Estado de cada fila: ⬜ pendiente · 🟨 en curso · ✅ hecho.

## 1. Origen de los datos

| | Hoy en el piloto | En producción | Qué hay que hacer |
|---|---|---|---|
| ⬜ | Base SQLite inventada (`origen_sql/`) | SQL Server de la institución | Usuario de **solo lectura**, idealmente sobre una réplica; nunca contra la base transaccional en horario pico |
| ⬜ | `extraer.py` exporta CSV | Lectura directa (JDBC/ODBC) | Reemplazar `extraer.py` por un extractor con conexión; credenciales desde el gestor de secretos |
| ⬜ | Incremental con marca de agua sobre `_alta` | **Change Tracking o CDC** de SQL Server | Traer altas, modificaciones y bajas; hoy una corrección o anulación de un pago ya extraído no se ve (ver `estandares.md`) |
| ⬜ | `contrato_origen.yml` escrito por nosotros | Contrato acordado con el equipo del sistema | Acordar aviso previo ante cambios de columnas; versión del contrato con fecha |
| ⬜ | Datos con errores sembrados | Datos reales | Nunca copiar datos reales a una máquina personal ni a un repositorio |

## 2. Quién corrige: del DBA imaginario a un proceso

| | Hoy en el piloto | En producción | Qué hay que hacer |
|---|---|---|---|
| ⬜ | `dba_imaginario.py` hace UPDATE en el origen | **El pipeline nunca escribe en el origen** | Sacar `dba/` del circuito productivo (queda como material de enseñanza) |
| ⬜ | Lista `errores_para_dba.xlsx` | Tickets por área dueña, con plazo | Mandar la lista al sistema de tickets o por mail a cada área (Tesorería, Alumnos); sin valores, como hoy |
| ⬜ | El DBA corrige con SQL | Cada área corrige en su sistema, por su circuito normal y con auditoría | Acordar el procedimiento con cada área; el DBA solo interviene en correcciones masivas aprobadas |
| ⬜ | `validar_plata` compara con los errores sembrados ("todo coincide") | No hay errores esperados | La compuerta queda en: conservación (igual), umbrales de Vigía y **tendencia de la cuarentena** (avisar si sube mucho respecto de lo normal) |
| ⬜ | `simular_dia.py` | No existe | Sacarlo del circuito productivo |

## 3. Dónde corre

| | Hoy en el piloto | En producción | Qué hay que hacer |
|---|---|---|---|
| ⬜ | En la Mac, a mano | Servidor o nube (AWS) | Terraform para crear y destruir la infraestructura (ya previsto en la etapa de AWS) |
| ⬜ | Airflow manual, sin reintentos | Airflow con horario (por ejemplo, de noche) | Reintentos en los pasos que dependen de la red (extraer, publicar); no en los de cálculo |
| ⬜ | El Circuito hay que ir a mirarlo | Alertas | Mail o Teams cuando falla un paso o una compuerta; el Circuito sigue siendo la pantalla para entender |
| ⬜ | Un solo ambiente | Desarrollo, prueba y producción | Cada uno con sus datos y sus permisos; nada llega a producción sin rama, pruebas y aprobación |
| 🟨 | Pruebas corridas por la IA de la Mac; GitHub Actions con pruebas unitarias, documentación, seguridad y Docker | Integración continua | Que cada rama corra sola el verificador, el guardián, `revisar_docs.py` y `dbt build` sobre datos de prueba |
| ⬜ | Delta en disco local, sin copias | Almacenamiento en la nube | Cifrado en reposo, copias de seguridad, política de retención del historial de Delta (`VACUUM`) |
| ⬜ | DuckDB en un archivo | Un motor con usuarios concurrentes | Decidir dónde vive oro (SQL Server, un almacén en la nube o Delta con un motor SQL) según quién lo consulta |

## 4. Seguridad y acceso

| | Hoy en el piloto | En producción | Qué hay que hacer |
|---|---|---|---|
| ⬜ | Roles en `politica_acceso.yml` | **Grupos de usuarios reales** (Active Directory / Google Workspace) | Cada grupo con permiso de lectura solo sobre su esquema `acceso_<rol>`; nadie de negocio lee `oro`, `plata` ni `bronce` |
| ⬜ | Copias de oro por rol | Lo que ofrezca el motor elegido | Si oro vive en SQL Server: Dynamic Data Masking + seguridad por filas; mantener la regla de que lo publicado no lleva nada personal |
| ⬜ | Sin filtro de filas | Seguridad por filas | Por ejemplo, que cada sede vea solo lo suyo |
| ⬜ | Clave de seudónimos en `~/.config` | Gestor de secretos | AWS Secrets Manager o Azure Key Vault; rotación con procedimiento (cambiar la clave cambia todos los seudónimos) |
| ⬜ | Publicado en una carpeta de Drive | Looker con cuenta de servicio | Compartido solo con los grupos que corresponde; nunca "cualquiera con el enlace" |
| ⬜ | Sin registro de accesos | Auditoría | Quién consultó qué y cuándo |
| ⬜ | Bronce guarda todo el historial | **Ley 25.326: derechos de acceso, rectificación y supresión** | Procedimiento para borrar o corregir los datos de una persona en todas las capas, incluido el historial de Delta. Resolverlo **antes** de producción |
| ⬜ | Clasificación sugerida por nombre | Clasificación revisada por el área | Toda columna clasificada en Vigía antes de pasar a producción (el control `columnas_sin_clasificar` tiene que dar 0) |

## 5. Gobierno y operación

| | Hoy en el piloto | En producción | Qué hay que hacer |
|---|---|---|---|
| ⬜ | Reglas y métricas en Vigía de prueba | Vigía con dueños reales | Cada regla, métrica y clasificación con responsable con nombre y apellido; cambios con aprobación |
| ⬜ | Documentación para aprender | Documentación para operar | Manual de operación: qué hacer cuando falla cada paso (base: `guia-de-uso.md` y `QUE_ES` de `circuito.py`) |
| ⬜ | Sin compromiso de horario | Acuerdo de servicio | A qué hora tienen que estar los datos listos (por ejemplo, 8 h) y quién responde fuera de horario |
| ⬜ | Sin costos | Costos en la nube | Alerta de presupuesto y revisión mensual |
| ⬜ | Volúmenes chicos | Volúmenes reales | Particionar las tablas grandes (pagos por mes), medir tiempos con el log por corrida |

## Antes de empezar

- Este plan es del piloto. El proyecto publicado en el trabajo no se toca sin acordarlo
  antes.
- Orden sugerido: 2 (quién corrige) y 4 (seguridad, sobre todo la Ley 25.326) se
  resuelven y se acuerdan antes de tocar datos reales; 1 y 3 son implementación.
