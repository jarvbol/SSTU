-- JARV Coursework | Stage 5 | Verification, rerunnable, no writes.
\set ON_ERROR_STOP on
\pset pager off
\timing on
\echo '===== Control counts for cursor scenarios ====='
SELECT
    (SELECT COUNT(*) FROM jarv_coursework.devices
     WHERE owner_id='jarv_user_01') AS owner_devices,
    (SELECT COUNT(*) FROM jarv_coursework.devices
     WHERE owner_id='jarv_user_01' AND device_type='light') AS owner_lights,
    (SELECT COUNT(*) FROM jarv_coursework.device_events
     WHERE device_id='jarv_dev_009' AND event_type='error') AS camera_errors;
\echo '===== Stable brightness after explicit ROLLBACK ====='
SELECT d.device_id, d.device_name, s.brightness, s.updated_at
FROM jarv_coursework.devices d
JOIN jarv_coursework.device_states s USING (device_id)
WHERE d.owner_id='jarv_user_01' AND d.device_type='light'
ORDER BY d.device_id;
\echo '===== Check dataset counts unchanged ====='
SELECT
  (SELECT COUNT(*) FROM jarv_coursework.devices) AS devices,
  (SELECT COUNT(*) FROM jarv_coursework.device_events) AS events,
  (SELECT COUNT(*) FROM jarv_coursework.device_telemetry) AS telemetry;
