{{ config(materialized='view', schema='intermediate') }}

with ranked as (

    select
        commodity,
        unit,
        price_month,
        price,
        price_per_kg,

        row_number() over (
            partition by commodity
            order by price_month desc,
                     loaded_at desc,
                     price desc,
                     unit
        ) as rn

    from {{ ref('stg_commodity_price_monthly') }}

    where price_quality_status = 'VALID'

)

select
    commodity,
    unit,
    price_month as latest_price_month,
    price as latest_price,
    price_per_kg as latest_price_per_kg

from ranked
where rn = 1