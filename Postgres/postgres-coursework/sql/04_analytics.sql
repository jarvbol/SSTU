-- JARV Coursework | Stage 4: analytical views | PostgreSQL 16+
-- Creates/replaces exactly five analytical views in the isolated coursework schema.
-- Does not modify input rows or stage-3 indexes.
\set ON_ERROR_STOP on
BEGIN;

-- 1: Aggregations with subtotals / grand total, ROLLUP and GROUPING.
CREATE OR REPLACE VIEW jarv_coursework.v01_event_rollup AS
SELECT
    CASE WHEN GROUPING(d.device_type) = 1 THEN 'ВСЕ ТИПЫ'
         ELSE d.device_type END AS device_type,
    CASE WHEN GROUPING(e.event_type) = 1 THEN 'ВСЕ СОБЫТИЯ'
         ELSE e.event_type END AS event_type,
    GROUPING(d.device_type) AS is_device_type_total,
    GROUPING(e.event_type) AS is_event_type_total,
    COUNT(*)::bigint AS events_count,
    COUNT(DISTINCT e.device_id)::bigint AS unique_devices,
    MIN(e.occurred_at) AS first_event,
    MAX(e.occurred_at) AS last_event
FROM jarv_coursework.device_events e
JOIN jarv_coursework.devices d ON d.device_id = e.device_id
GROUP BY ROLLUP (d.device_type, e.event_type);

-- 2: Ranking within each user account; ties broken by most recent event.
CREATE OR REPLACE VIEW jarv_coursework.v02_device_activity_rank AS
WITH activity AS (
    SELECT
        d.owner_id, d.device_id, d.device_name, d.device_type,
        COUNT(e.event_id)::bigint AS events_count,
        COUNT(e.event_id) FILTER (WHERE e.event_type = 'error')::bigint AS errors_count,
        MAX(e.occurred_at) AS last_event
    FROM jarv_coursework.devices d
    LEFT JOIN jarv_coursework.device_events e ON e.device_id = d.device_id
    GROUP BY d.owner_id, d.device_id, d.device_name, d.device_type
)
SELECT
    a.*,
    RANK() OVER (
        PARTITION BY a.owner_id
        ORDER BY a.events_count DESC, a.last_event DESC NULLS LAST
    ) AS rank_in_owner,
    ROW_NUMBER() OVER (
        PARTITION BY a.owner_id
        ORDER BY a.events_count DESC, a.last_event DESC NULLS LAST, a.device_id
    ) AS row_number_in_owner,
    SUM(a.events_count) OVER (PARTITION BY a.owner_id)::bigint AS owner_events_total
FROM activity a;

-- 3: Analytics using a composite data type and window functions.
CREATE OR REPLACE VIEW jarv_coursework.v03_sensor_temperature_rank AS
WITH sensor_stats AS (
    SELECT
        d.owner_id, d.device_id, d.device_name,
        COUNT(t.telemetry_id)::bigint AS measurements_count,
        ROUND(AVG((t.reading).measured_value)::numeric, 3) AS avg_temperature_c,
        MIN((t.reading).measured_value) AS min_temperature_c,
        MAX((t.reading).measured_value) AS max_temperature_c,
        MAX(t.measured_at) AS last_measured_at
    FROM jarv_coursework.devices d
    LEFT JOIN jarv_coursework.device_telemetry t ON t.device_id = d.device_id
    WHERE d.device_type = 'sensor'
    GROUP BY d.owner_id, d.device_id, d.device_name
)
SELECT
    s.*,
    DENSE_RANK() OVER (
        PARTITION BY s.owner_id
        ORDER BY s.avg_temperature_c DESC NULLS LAST
    ) AS temperature_rank_in_owner,
    ROUND(AVG(s.avg_temperature_c) OVER (PARTITION BY s.owner_id), 3)
        AS owner_avg_sensor_temperature_c
FROM sensor_stats s;

-- 4: Recursive room hierarchy with a cycle guard.
CREATE OR REPLACE VIEW jarv_coursework.v04_room_hierarchy AS
WITH RECURSIVE room_tree AS (
    SELECT
        r.owner_id, r.room_id, r.parent_room_id,
        r.room_name, r.floor_number,
        0::integer AS depth,
        ARRAY[r.room_id]::bigint[] AS room_path,
        r.room_name::text AS room_path_names
    FROM jarv_coursework.rooms r
    WHERE r.parent_room_id IS NULL

    UNION ALL

    SELECT
        child.owner_id, child.room_id, child.parent_room_id,
        child.room_name, child.floor_number,
        parent.depth + 1,
        parent.room_path || child.room_id,
        parent.room_path_names || ' / ' || child.room_name
    FROM jarv_coursework.rooms child
    JOIN room_tree parent
      ON parent.room_id = child.parent_room_id
     AND parent.owner_id = child.owner_id
    WHERE NOT (child.room_id = ANY(parent.room_path))
)
SELECT owner_id, room_id, parent_room_id, room_name,
       floor_number, depth, room_path_names, room_path
FROM room_tree;

-- 5: Per-room, per-user and overall device totals with GROUPING SETS.
-- Important: the room summary uses direct room membership, not all descendants.
CREATE OR REPLACE VIEW jarv_coursework.v05_room_device_summary AS
SELECT
    CASE WHEN GROUPING(u.user_id) = 1 THEN 'ВСЕ ПОЛЬЗОВАТЕЛИ'
         ELSE u.user_id END AS owner_id,
    CASE WHEN GROUPING(r.room_id) = 1 THEN NULL
         ELSE r.room_id END AS room_id,
    CASE WHEN GROUPING(r.room_id) = 1 THEN 'ВСЕ КОМНАТЫ'
         ELSE r.room_name END AS room_name,
    GROUPING(u.user_id) AS is_grand_total,
    GROUPING(r.room_id) AS is_owner_total,
    COUNT(d.device_id)::bigint AS devices_count,
    COUNT(d.device_id) FILTER (WHERE d.is_online)::bigint AS online_devices,
    COUNT(d.device_id) FILTER (WHERE d.device_type = 'sensor')::bigint AS sensors_count,
    COUNT(d.device_id) FILTER (WHERE d.device_type = 'light')::bigint AS lights_count
FROM jarv_coursework.users u
JOIN jarv_coursework.rooms r ON r.owner_id = u.user_id
LEFT JOIN jarv_coursework.devices d ON d.room_id = r.room_id
GROUP BY GROUPING SETS (
    (u.user_id, r.room_id, r.room_name),
    (u.user_id),
    ()
);

COMMIT;
\echo 'Created five analytical views: v01...v05. Run 04_verify_analytics.sql.'
