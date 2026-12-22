-- JARV Coursework | Stage 3b | justified supplementary indexes
-- Note: existing (device_id, occurred_at) and (device_id, measured_at)
-- composite indexes remain untouched. These new indexes cover OTHER access paths.
\set ON_ERROR_STOP on
\pset pager off
\timing on
\echo '==== STAGE 3B: CREATE INDEX ===='
-- A: filter first by event category and then range by occurrence timestamp.
CREATE INDEX IF NOT EXISTS cw_events_type_time_idx
ON jarv_coursework.device_events (event_type, occurred_at);
-- B: query over field of object-relational composite type sensor_sample.
CREATE INDEX IF NOT EXISTS cw_telemetry_temperature_idx
ON jarv_coursework.device_telemetry (((reading).measured_value));
-- C: containment operator @> applied to current_state JSONB.
CREATE INDEX IF NOT EXISTS cw_events_payload_gin_idx
ON jarv_coursework.device_events USING GIN (current_state jsonb_path_ops);
ANALYZE jarv_coursework.device_events;
ANALYZE jarv_coursework.device_telemetry;
\echo '==== Stage-3 indexes and physical sizes ===='
SELECT indexname, pg_size_pretty(pg_relation_size(format('%I.%I', schemaname, indexname)::regclass)) AS index_size,
       indexdef
FROM pg_indexes
WHERE schemaname = 'jarv_coursework'
  AND indexname LIKE 'cw_%'
ORDER BY indexname;
\echo 'Stage 3B complete. Continue with 03c_indexes_after.sql.'
