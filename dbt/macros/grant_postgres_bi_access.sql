{% macro grant_postgres_bi_access() %}

    {% if target.type == 'postgres' %}

        {% set approved_models = [
            ('staging', 'stg_container_telemetry'),
            ('staging', 'stg_container_metadata'),
            ('staging', 'stg_product_spoilage_reference'),
            ('staging', 'stg_commodity_price_monthly'),
            ('intermediate', 'int_commodity_price_latest'),
            ('marts', 'mart_container_latest'),
            ('marts', 'mart_product_price_status'),
            ('marts', 'mart_spoilage_risk'),
            ('marts', 'mart_commodity_price_dashboard')
        ] %}

        {% if execute %}

            {% for schema_name, model_name in approved_models %}

                {% set relation = adapter.get_relation(
                    database=target.database,
                    schema=schema_name,
                    identifier=model_name
                ) %}

                {% if relation is not none %}

                    {% do run_query(
                        "grant select on " ~ relation
                        ~ " to atmosync_reader"
                    ) %}

                {% endif %}

            {% endfor %}

        {% endif %}

    {% endif %}

    {{ return('select 1') }}

{% endmacro %}