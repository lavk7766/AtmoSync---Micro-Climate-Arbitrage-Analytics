-- Non-positive or missing prices must not produce usable prices.
-- Valid $/kg and $/mt prices must follow exact conversion rules.

select *
from {{ ref('stg_commodity_price_monthly') }}

where

    (
        (price is null or price <= 0)
        and price_per_kg is not null
    )

    or

    (
        price > 0
        and unit = '$/kg'
        and (
            price_per_kg is null
            or price_per_kg != price
        )
    )

    or

    (
        price > 0
        and unit = '$/mt'
        and (
            price_per_kg is null
            or abs(price_per_kg - price / 1000.0) > 0.000000001
        )
    )

    or

    (
        (unit is null or unit not in ('$/kg', '$/mt'))
        and price_per_kg is not null
    )