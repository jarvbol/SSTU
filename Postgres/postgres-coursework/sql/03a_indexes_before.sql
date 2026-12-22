-- JARV Coursework | Stage 3a | BASELINE before supplementary indexes
-- Run in jarv_lab AFTER 02_seed_data.sql.
-- Idempotent with respect to supplementary stage-3 indexes only.
\set ON_ERROR_STOP on
\pset pager off
\timing on
\echo '==== STAGE 3A: baseline / removing ONLY stage-3 experimental indexes ===='
DROP INDEX IF EXISTS jarv_coursework.cw_events_type_time_idx;
DROP INDEX IF EXISTS jarv_coursework.cw_telemetry_temperature_idx;
DROP INDEX IF EXISTS jarv_coursework.cw_events_payload_gin_idx;
ANALYZE jarv_coursework.device_events;
ANALYZE jarv_coursework.device_telemetry;
\echo '==== Test A: errors during 2-hour window (event_type + occurred_at) ===='
EXPLAIN (ANALYZE, BUFFERS, SETTINGS)
SELECT event_id, device_id, event_type, occurred_at
FROM jarv_coursework.device_events
WHERE event_type = 'error'
  AND occurred_at >= TIMESTAMPTZ '2026-01-10 12:00:00+00'
  AND occurred_at <  TIMESTAMPTZ '2026-01-10 14:00:00+00';
\echo '==== Test B: hot sensor readings (composite field expression) ===='
EXPLAIN (ANALYZE, BUFFERS, SETTINGS)
SELECT telemetry_id, device_id, measured_at, (reading).measured_value AS temperature
FROM jarv_coursework.device_telemetry
WHERE (reading).measured_value >= 32.3;
\echo '==== Test C: event JSONB brightness filter ===='
EXPLAIN (ANALYZE, BUFFERS, SETTINGS)
SELECT event_id, device_id, occurred_at
FROM jarv_coursework.device_events
WHERE current_state @> '{"brightness": 42}'::jsonb;
\echo '==== Baseline control counts ===='
SELECT 'A_error_window' AS test, COUNT(*) AS rows_found
FROM jarv_coursework.device_events
WHERE event_type = 'error'
  AND occurred_at >= TIMESTAMPTZ '2026-01-10 12:00:00+00'
  AND occurred_at <  TIMESTAMPTZ '2026-01-10 14:00:00+00'
UNION ALL
SELECT 'B_hot_sensor', COUNT(*)
FROM jarv_coursework.device_telemetry
WHERE (reading).measured_value >= 32.3
UNION ALL
SELECT 'C_jsonb_brightness', COUNT(*)
FROM jarv_coursework.device_events
WHERE current_state @> '{"brightness": 42}'::jsonb;
\echo 'Stage 3A complete. Save EXPLAIN outputs or screenshots.'
