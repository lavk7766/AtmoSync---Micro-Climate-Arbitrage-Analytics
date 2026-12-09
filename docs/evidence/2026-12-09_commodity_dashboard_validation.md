# Commodity Dashboard Migration and Validation Report

**Date:** 9 December 2026

**Author:** Manash Mandal

**Role:** Data Engineer

**Project:** AtmoSync – Micro-Climate Arbitrage Analytics

## 1. Objective

Develop and validate a PostgreSQL-backed commodity analytics mart to support the migration of legacy Snowflake commodity charts in Apache Superset.

## 2. PostgreSQL Data Sources

Raw table: `raw.raw_commodity_price_monthly`

Staging model: `staging.stg_commodity_price_monthly`

New analytical mart: `marts.mart_commodity_price_dashboard`

Source file: `CMO-Historical-Data-Monthly.xlsx`

## 3. Dataset Coverage

| Metric | Result |
|---|---:|
| Total source records | 50,518 |
| Valid price records | 50,514 |
| Non-positive price records | 4 |
| Commodity series | 71 |
| Historical months | 802 |
| Earliest month | January 1960 |
| Latest available month | October 2026 |
| Duplicate commodity-month combinations | 0 |
| Latest commodity records | 71 |

Invalid prices are excluded from the analytical mart without modifying the original raw data.

## 4. Commodity Dashboard Mart

The new dbt model provides the following columns:

- commodity
- price_month
- unit
- current_price
- price_per_kg
- previous_month_price
- previous_year_price
- mom_change_pct
- yoy_change_pct
- is_latest
- source_file

Month-over-month and year-over-year calculations use exact calendar-month comparisons rather than previous available rows.

Unavailable comparison prices remain NULL.

## 5. Cocoa Historical Validation

| Metric | Result |
|---|---:|
| Historical records | 802 |
| Valid records | 802 |
| Latest available month | October 2026 |
| Latest price | $5.75/kg |
| Previous month price | $5.92/kg |
| Previous year price | $5.95/kg |
| Month-over-month change | -2.87% |
| Year-over-year change | -3.36% |

The calculated percentage changes and latest-record flag were successfully verified in PostgreSQL.

## 6. Automated dbt Testing

| Test | Result |
|---|---|
| assert_commodity_dashboard_unique_month | PASS |
| assert_commodity_dashboard_valid_prices | PASS |
| assert_commodity_dashboard_latest_flag | PASS |

Total data tests: 3

Passed: 3

Failed: 0

The dbt build and permission hook also completed successfully.

## 7. BI Security and Permissions

The persistent BI permission macro was updated to include the new commodity dashboard mart.

All four analytical marts now provide SELECT access to the BI reader service account without INSERT, UPDATE, DELETE or TRUNCATE permissions.

Existing analytical marts remain available.

## 8. Supported Legacy Commodity Charts

The new PostgreSQL mart provides the required data and calculations for:

1. Cocoa Latest Price
2. Cocoa MoM Change
3. Cocoa YoY Change
4. Cocoa Historical Price Trend
5. Commodity Year-over-Year Change (%)
6. Commodity Month-over-Month Change (%)
7. Commodity Price Overview Table

Actual chart migration and dashboard validation must be completed by the BI developer.

## 9. Remaining Limitations

- The dataset contains historical commodity benchmark prices, not live local market prices.
- A dedicated market-name column is unavailable in the monthly commodity dataset.
- The Commodity Prices by Market chart requires an appropriate market-specific dataset.
- Historical telemetry expansion remains a separate task.
- Actual Superset reader connection and chart validation require BI developer confirmation.
- Full market arbitrage calculations require additional market prices and transportation cost data.

## 10. Validation Evidence

Text evidence:

- 2026-12-09_commodity_dashboard_build.txt
- 2026-12-09_commodity_dashboard_tests.txt

Screenshot evidence:

- commodity_dashboard_bi_permissions.png
- commodity_dashboard_cocoa_validation.png

## 11. Conclusion

The PostgreSQL commodity dashboard mart has been successfully implemented, populated and validated.

The mart contains 50,514 valid historical price records across 71 commodity series and supports historical trends, latest prices, month-over-month changes and year-over-year changes.

The database-side implementation is ready for BI integration and team review, subject to the documented limitations.