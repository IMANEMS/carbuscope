{# Les modèles vont dans le dataset demandé (nettoye, metier...) et pas « nettoye_metier ». #}
{% macro generate_schema_name(custom_schema_name, node) -%}
  {{ custom_schema_name | trim if custom_schema_name else target.schema }}
{%- endmacro %}
