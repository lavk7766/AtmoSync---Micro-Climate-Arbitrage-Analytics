with ranked as (

    select *,
        row_number() over (
            partition by container_id
            order by event_ts desc nulls last,
                     event_id desc
        ) as rn

    from {{ ref('stg_container_telemetry') }}

)

select
    event_id,
    container_id,
    event_ts,
    temperature_c,
    humidity_pct,
    vibration_g,
    latitude,
    longitude,
    source_type,
    kafka_topic,
    kafka_partition,
    kafka_offset,
    ingested_at

from ranked
where rn = 1