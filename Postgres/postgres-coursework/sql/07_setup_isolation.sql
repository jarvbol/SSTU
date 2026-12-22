-- JARV coursework, stage 7: independent experimental data for isolation tests.
-- Run once before experiments; safe to repeat to reset. No original JARV data changed.
\set ON_ERROR_STOP on
BEGIN;
CREATE SCHEMA IF NOT EXISTS jarv_coursework_tx;
CREATE TABLE IF NOT EXISTS jarv_coursework_tx.light_levels (
    device_id text PRIMARY KEY REFERENCES jarv_coursework.devices(device_id),
    brightness integer NOT NULL CHECK (brightness BETWEEN 0 AND 100),
    updated_at timestamptz NOT NULL DEFAULT now()
);
INSERT INTO jarv_coursework_tx.light_levels(device_id,brightness)
VALUES ('jarv_dev_003',40),('jarv_dev_007',40)
ON CONFLICT (device_id) DO UPDATE
SET brightness=EXCLUDED.brightness, updated_at=now();
COMMIT;
SELECT device_id, brightness FROM jarv_coursework_tx.light_levels ORDER BY device_id;
