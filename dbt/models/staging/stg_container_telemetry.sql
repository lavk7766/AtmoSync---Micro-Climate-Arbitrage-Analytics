
{{ config(materialized='view') }}

WITH source_data AS (

    SELECT *
    FROM {{ source('atmosync_raw', 'raw_product_spoilage_reference') }}

),

staged AS (

    SELECT
        TRIM(PRODUCT_NAME) AS PRODUCT_NAME,
        TRIM(PRODUCT_STAGE_OR_VARIETY) AS PRODUCT_STAGE_OR_VARIETY,

        RECOMMENDED_TEMP_MIN_C,
        RECOMMENDED_TEMP_MAX_C,
        BEST_TEMP_C,

        HUMIDITY_MIN_PCT,
        HUMIDITY_MAX_PCT,

        SHELF_LIFE_MIN_HOURS,
        SHELF_LIFE_MAX_HOURS,

        TRIM(DATA_SOURCE) AS DATA_SOURCE,

        -- Extract the plain URL from the stored Markdown link.
        CASE
            WHEN SOURCE_URL LIKE '[%' THEN
                SPLIT_PART(
                    SPLIT_PART(SOURCE_URL, ']', 1),
                    '[',
                    2
                )
            ELSE TRIM(SOURCE_URL)
        END AS SOURCE_URL,

        TRIM(NOTES) AS NOTES

    FROM source_data

)

SELECT *
FROM staged
