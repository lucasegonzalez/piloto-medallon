<!-- GENERADO por gobierno/leer_glosario.py desde el glosario de Vigía. NO EDITAR A MANO. -->

{% docs deuda_vencida_por_alumno %}
**Deuda vencida por alumno** · acordado con Tesorería (referente: Cobranzas; custodio: Equipo de datos).

Saldo impago de las cuotas facturadas a un alumno cuyo vencimiento ya pasó a la fecha de corte. Saldo = monto de la factura menos lo pagado hasta la fecha de corte (cuentan los pagos parciales). Solo facturas y pagos validados en plata, de alumnos validados. Las facturas de alumnos en cuarentena y los pagos de facturas en cuarentena no entran: se informan aparte. Mientras no se resuelvan los alumnos duplicados, se cuenta por legajo.

Fórmula: Por legajo: suma de máx(monto − pagado hasta el corte, 0) de sus facturas con vencimiento anterior a la fecha de corte. Fecha de corte por defecto: 31/12/2025.

Grano: Un alumno (legajo) a una fecha de corte.
{% enddocs %}
