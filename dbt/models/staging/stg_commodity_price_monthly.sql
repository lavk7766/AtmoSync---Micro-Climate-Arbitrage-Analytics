-- Preserve original prices and identify unusable values.
-- Only $/kg and $/mt support exact per-kg conversion.

with source as (

    select *
    from {{ source('raw', 'raw_commodity_price_monthly') }}

)

select
    price_month,
    lower(trim(commodity)) as commodity,
    trim(unit) as unit,
    price,

    case
        when price is null then 'MISSING_PRICE'
        when price <= 0 then 'NON_POSITIVE_PRICE'
        else 'VALID'
    end as price_quality_status,

    case
        when price is null or price <= 0 then null
        when trim(unit) = '$/kg' then price
        when trim(unit) = '$/mt' then price / 1000.0
        else null
    end as price_per_kg,

    source_file,
    loaded_at

from source