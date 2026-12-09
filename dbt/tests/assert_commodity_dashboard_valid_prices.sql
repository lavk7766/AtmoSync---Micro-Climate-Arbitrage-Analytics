select *

from {{ ref('mart_commodity_price_dashboard') }}

where current_price is null
    or current_price <= 0
    or previous_month_price <= 0
    or previous_year_price <= 0
    or commodity is null
    or price_month is null
    or unit is null