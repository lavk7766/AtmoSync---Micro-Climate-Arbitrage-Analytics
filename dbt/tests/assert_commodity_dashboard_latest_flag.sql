select
    commodity,
    unit,
    sum(
        case when is_latest then 1 else 0 end
    ) as latest_record_count

from {{ ref('mart_commodity_price_dashboard') }}

group by commodity, unit

having sum(
    case when is_latest then 1 else 0 end
) <> 1

or max(
    case when is_latest then price_month end
) is distinct from max(price_month)