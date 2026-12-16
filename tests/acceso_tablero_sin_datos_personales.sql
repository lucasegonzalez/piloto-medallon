{#
  Lo que ve el rol que se publica (tablero) no tiene columnas personales ni sensibles,
  ni por la clasificación de Vigía ni por el nombre. Si falla, publicar_oro.py igual
  frena en "Revisión de seguridad", pero acá se ve antes y desde dbt.
#}
{%- set clases = clasificacion_vigia() -%}
{%- set prohibidas = [] -%}
{%- for clave, clase in clases.items() if clase in ['personal', 'sensible'] -%}
  {%- do prohibidas.append(clave) -%}
{%- endfor %}
select table_name, column_name
from information_schema.columns
where table_schema = 'acceso_tablero'
  and (
    lower(column_name) in ('legajo', 'dni', 'cuil', 'cuit', 'email', 'mail', 'nombre', 'apellido',
                           'nombre_completo', 'telefono', 'celular', 'direccion', 'domicilio', 'fecha_nacimiento')
    {%- if prohibidas %}
    or table_name || '.' || column_name in ({% for p in prohibidas %}'{{ p }}'{{ ', ' if not loop.last }}{% endfor %})
    {%- endif %}
  )
