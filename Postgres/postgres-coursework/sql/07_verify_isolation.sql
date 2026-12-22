-- Run only after both test sessions have completed all transactions.
\set ON_ERROR_STOP on
SELECT device_id, brightness, updated_at
FROM jarv_coursework_tx.light_levels ORDER BY device_id;
SELECT COUNT(*) AS test_rows, SUM(brightness) AS brightness_sum
FROM jarv_coursework_tx.light_levels;
SELECT (SELECT COUNT(*) FROM jarv_coursework.devices) AS original_devices,
       (SELECT COUNT(*) FROM jarv_coursework.device_events) AS original_events,
       (SELECT COUNT(*) FROM jarv_coursework.device_telemetry) AS original_telemetry;
