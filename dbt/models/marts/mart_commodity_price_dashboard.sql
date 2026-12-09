{{ config(materialized='table') }}

-- Historical commodity benchmark analytics.
-- Exclude invalid prices without modifying raw data.
-- Compare exact calendar months rather than previous rows.

with valid_prices as (

    select
        commodity,
        price_month,
        unit,
        price,
        price_per_kg,
        source_file

    from {{ ref('stg_commodity_price_monthly') }}

    where price_quality_status = 'VALID'
        and price > 0

),

price_comparisons as (

    select
        c.commodity,
        c.price_month,
        c.unit,
        c.price as current_price,
        c.price_per_kg,

        p.price as previous_month_price,
        y.price as previous_year_price,

        c.source_file

    from valid_prices c

    left join valid_prices p
        on c.commodity = p.commodity
        and c.unit = p.unit
        and p.price_month =
            {{ dbt.dateadd('month', -1, 'c.price_month') }}

    left join valid_prices y
        on c.commodity = y.commodity
        and c.unit = y.unit
        and y.price_month =
            {{ dbt.dateadd('year', -1, 'c.price_month') }}

),

calculated as (

    select
        commodity,
        price_month,
        unit,
        current_price,
        price_per_kg,
        previous_month_price,
        previous_year_price,

        round(
            cast(
                (current_price - previous_month_price)
                / nullif(previous_month_price, 0)
                * 100 as numeric(30, 10)
            ),
            2
        ) as mom_change_pct,

        round(
            cast(
                (current_price - previous_year_price)
                / nullif(previous_year_price, 0)
                * 100 as numeric(30, 10)
            ),
            2
        ) as yoy_change_pct,

        row_number() over (
            partition by commodity, unit
            order by price_month desc
        ) as latest_rank,

        source_file

    from price_comparisons

)

select
    commodity,
    price_month,
    unit,
    current_price,
    price_per_kg,
    previous_month_price,
    previous_year_price,
    mom_change_pct,
    yoy_change_pct,

    case
        when latest_rank = 1 then true
        else false
    end as is_latest,

    source_file

from calculated