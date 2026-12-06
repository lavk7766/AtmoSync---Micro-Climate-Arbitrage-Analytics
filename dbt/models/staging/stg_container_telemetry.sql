with source as (

    select *
    from {{ source('raw', 'raw_container_telemetry') }}

),

extracted as (

    select

        {% if target.type == 'postgres' %}

        event_payload ->> 'event_id' as event_id,
        event_payload ->> 'container_id' as container_id,
        (event_payload ->> 'timestamp')::timestamptz as event_ts,
        (event_payload ->> 'temperature_c')::double precision as temperature_c,
        (event_payload ->> 'humidity_pct')::double precision as humidity_pct,
        (event_payload ->> 'vibration_g')::double precision as vibration_g,
        (event_payload ->> 'latitude')::double precision as latitude,
        (event_payload ->> 'longitude')::double precision as longitude,
        event_payload ->> 'source_type' as source_type,

        {% else %}

        event_payload:event_id::string as event_id,
        event_payload:container_id::string as container_id,
        event_payload:timestamp::timestamp_tz as event_ts,
        event_payload:temperature_c::float as temperature_c,
        event_payload:humidity_pct::float as humidity_pct,
        event_payload:vibration_g::float as vibration_g,
        event_payload:latitude::float as latitude,
        event_payload:longitude::float as longitude,
        event_payload:source_type::string as source_type,

        {% endif %}

        kafka_topic,
        kafka_partition,
        kafka_offset,
        ingested_at

    from source

),

deduped as (

    select *,
        row_number() over (
            partition by event_id
            order by ingested_at desc,
                     kafka_topic desc,
                     kafka_partition desc,
                     kafka_offset desc
        ) as rn

    from extracted
    where container_id is not null
      and event_id is not null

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

from deduped
where rn = 1