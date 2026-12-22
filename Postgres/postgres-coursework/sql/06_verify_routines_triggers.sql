-- JARV Coursework | Stage 6 verification
\set ON_ERROR_STOP on
\pset pager off
\timing on
\echo '===== Three procedures and two user-facing functions ====='
SELECT p.proname AS routine_name,
       CASE p.prokind WHEN 'p' THEN 'PROCEDURE' WHEN 'f' THEN 'FUNCTION' END AS kind,
       pg_get_function_arguments(p.oid) AS parameters
FROM pg_proc p
JOIN pg_namespace n ON n.oid = p.pronamespace
WHERE n.nspname = 'jarv_coursework'
  AND p.proname IN ('register_device','set_light_state','execute_scenario',
                    'device_event_stats','open_device_events_cursor')
ORDER BY kind, routine_name;

\echo '===== Two installed triggers ====='
SELECT c.relname AS table_name, t.tgname AS trigger_name,
       pg_get_triggerdef(t.oid) AS definition
FROM pg_trigger t
JOIN pg_class c ON c.oid = t.tgrelid
JOIN pg_namespace n ON n.oid = c.relnamespace
WHERE n.nspname='jarv_coursework' AND NOT t.tgisinternal
  AND t.tgname IN ('trg_course_state_audit','trg_course_event_online')
ORDER BY table_name, trigger_name;

\echo '===== Functions: one of them returns refcursor ====='
SELECT p.proname, pg_get_function_result(p.oid) AS result_type
FROM pg_proc p JOIN pg_namespace n ON n.oid=p.pronamespace
WHERE n.nspname='jarv_coursework'
  AND p.proname IN ('device_event_stats','open_device_events_cursor');

\echo '===== Counts unchanged by rolled-back tests ====='
SELECT (SELECT COUNT(*) FROM jarv_coursework.users) AS users,
       (SELECT COUNT(*) FROM jarv_coursework.devices) AS devices,
       (SELECT COUNT(*) FROM jarv_coursework.device_states) AS states,
       (SELECT COUNT(*) FROM jarv_coursework.device_events) AS events,
       (SELECT COUNT(*) FROM jarv_coursework.device_telemetry) AS telemetry;
\echo '===== Original state unchanged ====='
SELECT device_id, brightness, is_on, color
FROM jarv_coursework.device_states
WHERE device_id IN ('jarv_dev_003','jarv_dev_007')
ORDER BY device_id;
\echo '===== Demo device was not persisted ====='
SELECT COUNT(*) AS demo_devices_remaining
FROM jarv_coursework.devices WHERE device_id='cw_demo_light_001';
