{#
  CERTIFICACIÓN: la métrica tiene que estar "acordada" con el área en el
  glosario de Vigía. Si está "propuesta", el número existe pero no está
  certificado: esta prueba falla.
#}
{% set m = metrica_vigia('deuda-vencida-por-alumno') %}
select '{{ m.nombre }}' as metrica, '{{ m.estado }}' as estado
where '{{ m.estado }}' <> 'acordado'
