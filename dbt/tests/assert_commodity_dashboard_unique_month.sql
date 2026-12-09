select
    commodity,
    unit,
    price_month,
    count(*) as duplicate_count

from {{ ref('mart_commodity_price_dashboard') }}

group by commodity, unit, price_month

having count(*) > 1