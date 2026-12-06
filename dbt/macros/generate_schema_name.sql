{% macro generate_schema_name(custom_schema_name, node) -%}

    {%- if custom_schema_name is none -%}
        {{ target.schema }}

    {%- elif target.type == 'postgres' -%}
        {{ custom_schema_name | trim | lower }}

    {%- else -%}
        {{ custom_schema_name | trim | upper }}

    {%- endif -%}

{%- endmacro %}