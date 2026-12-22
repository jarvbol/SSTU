-- JARV Coursework | Stage 4: verification and report screenshots
\set ON_ERROR_STOP on
\pset pager off
\timing on

\echo '===== A. All five views exist ====='
SELECT table_name
FROM information_schema.views
WHERE table_schema = 'jarv_coursework' AND table_name LIKE 'v0%'
ORDER BY table_name;

\echo '===== 1. ROLLUP: first rows + subtotal and overall total ====='
SELECT device_type, event_type, events_count, unique_devices,
       is_device_type_total, is_event_type_total
FROM jarv_coursework.v01_event_rollup
ORDER BY is_device_type_total DESC, device_type, is_event_type_total DESC, event_type
LIMIT 16;

SELECT events_count AS all_events_rollup
FROM jarv_coursework.v01_event_rollup
WHERE is_device_type_total = 1 AND is_event_type_total = 1;

\echo '===== 2. Ranking devices for first account ====='
SELECT owner_id, device_id, device_type, events_count, errors_count,
       rank_in_owner, row_number_in_owner, owner_events_total
FROM jarv_coursework.v02_device_activity_rank
WHERE owner_id = 'jarv_user_01'
ORDER BY rank_in_owner, device_id;

\echo '===== 3. Composite sensor_sample analytics ====='
SELECT owner_id, device_id, measurements_count, avg_temperature_c,
       min_temperature_c, max_temperature_c, temperature_rank_in_owner
FROM jarv_coursework.v03_sensor_temperature_rank
WHERE owner_id = 'jarv_user_01'
ORDER BY temperature_rank_in_owner, device_id;

\echo '===== 4. Recursive room hierarchy ====='
SELECT owner_id, room_id, parent_room_id, depth, room_path_names
FROM jarv_coursework.v04_room_hierarchy
WHERE owner_id IN ('jarv_user_01', 'jarv_user_02')
ORDER BY owner_id, room_path;

\echo '===== 5. Room, owner and grand totals ====='
SELECT owner_id, room_name, devices_count, online_devices,
       sensors_count, lights_count, is_grand_total, is_owner_total
FROM jarv_coursework.v05_room_device_summary
WHERE owner_id IN ('jarv_user_01', 'jarv_user_02', 'ВСЕ ПОЛЬЗОВАТЕЛИ')
ORDER BY is_grand_total DESC, owner_id, is_owner_total DESC, room_name;

\echo '===== B. Integrity checks: expected 120000, 120, 36, 48, 120 ====='
SELECT
  (SELECT events_count FROM jarv_coursework.v01_event_rollup
   WHERE is_device_type_total=1 AND is_event_type_total=1) AS events_rollup_total,
  (SELECT COUNT(*) FROM jarv_coursework.v02_device_activity_rank) AS ranked_devices,
  (SELECT COUNT(*) FROM jarv_coursework.v03_sensor_temperature_rank) AS ranked_sensors,
  (SELECT COUNT(*) FROM jarv_coursework.v04_room_hierarchy) AS traversed_rooms,
  (SELECT devices_count FROM jarv_coursework.v05_room_device_summary
   WHERE is_grand_total=1) AS devices_grand_total;

\echo '===== C. EXPLAIN: analytical device ranking ====='
EXPLAIN (ANALYZE, BUFFERS)
SELECT * FROM jarv_coursework.v02_device_activity_rank
WHERE owner_id='jarv_user_01'
ORDER BY rank_in_owner LIMIT 10;

\echo 'Stage 4 verification complete.'
