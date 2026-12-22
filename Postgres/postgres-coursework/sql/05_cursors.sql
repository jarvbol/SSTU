-- JARV Coursework | Stage 5 | Three distinct PostgreSQL cursor mechanisms.
-- Existing schema/data are unchanged after execution.
\set ON_ERROR_STOP on
\pset pager off
\timing on

\echo '===== 1. Parameterized explicit cursor: devices by owner ====='
DO $block$
DECLARE
    r RECORD;
    v_count INTEGER := 0;
    c_devices CURSOR (p_owner TEXT) FOR
        SELECT device_id, device_name, device_type, is_online
        FROM jarv_coursework.devices
        WHERE owner_id = p_owner
        ORDER BY device_id;
BEGIN
    FOR r IN c_devices('jarv_user_01') LOOP
        v_count := v_count + 1;
        RAISE NOTICE '% | % | % | online=%',
            r.device_id, r.device_name, r.device_type, r.is_online;
    END LOOP;
    RAISE NOTICE 'Parameterized cursor: owner=%, devices=%',
        'jarv_user_01', v_count;
    IF v_count <> 10 THEN
        RAISE EXCEPTION 'Expected 10 devices, received %', v_count;
    END IF;
END;
$block$;

\echo '===== 2. REFCURSOR: open / FETCH / CLOSE within one transaction ====='
BEGIN;
DO $block$
DECLARE
    v_events_cursor REFCURSOR := 'cw_recent_error_cursor';
BEGIN
    OPEN v_events_cursor FOR
        SELECT event_id, device_id, event_type, occurred_at
        FROM jarv_coursework.device_events
        WHERE device_id = 'jarv_dev_009' AND event_type = 'error'
        ORDER BY occurred_at DESC, event_id DESC
        LIMIT 5;
    RAISE NOTICE 'Opened REFCURSOR: %', v_events_cursor;
END;
$block$;
FETCH ALL FROM cw_recent_error_cursor;
CLOSE cw_recent_error_cursor;
COMMIT;

\echo '===== 3. Updatable cursor: WHERE CURRENT OF, then ROLLBACK ====='
\echo 'Brightness BEFORE:'
SELECT s.device_id, s.brightness
FROM jarv_coursework.device_states AS s
WHERE s.device_id IN (
    SELECT d.device_id FROM jarv_coursework.devices AS d
    WHERE d.owner_id = 'jarv_user_01' AND d.device_type = 'light'
)
ORDER BY s.device_id;

BEGIN;
DO $block$
DECLARE
    r RECORD;
    v_updated INTEGER := 0;
    c_light_states CURSOR FOR
        SELECT device_id, brightness
        FROM jarv_coursework.device_states
        WHERE device_id IN (
            SELECT device_id FROM jarv_coursework.devices
            WHERE owner_id = 'jarv_user_01' AND device_type = 'light'
        )
        ORDER BY device_id
        FOR UPDATE;
BEGIN
    OPEN c_light_states;
    LOOP
        FETCH c_light_states INTO r;
        EXIT WHEN NOT FOUND;
        UPDATE jarv_coursework.device_states
        SET brightness = LEAST(r.brightness + 10, 100),
            updated_at = NOW()
        WHERE CURRENT OF c_light_states;
        v_updated := v_updated + 1;
        RAISE NOTICE 'Updated current row: %, brightness % -> %',
            r.device_id, r.brightness, LEAST(r.brightness + 10, 100);
    END LOOP;
    CLOSE c_light_states;
    RAISE NOTICE 'WHERE CURRENT OF updated % rows in demonstration transaction', v_updated;
    IF v_updated <> 2 THEN
        RAISE EXCEPTION 'Expected 2 lights, received %', v_updated;
    END IF;
END;
$block$;
\echo 'Brightness DURING transaction:'
SELECT s.device_id, s.brightness
FROM jarv_coursework.device_states AS s
WHERE s.device_id IN (
    SELECT d.device_id FROM jarv_coursework.devices AS d
    WHERE d.owner_id = 'jarv_user_01' AND d.device_type = 'light'
)
ORDER BY s.device_id;
ROLLBACK;
\echo 'Brightness AFTER rollback:'
SELECT s.device_id, s.brightness
FROM jarv_coursework.device_states AS s
WHERE s.device_id IN (
    SELECT d.device_id FROM jarv_coursework.devices AS d
    WHERE d.owner_id = 'jarv_user_01' AND d.device_type = 'light'
)
ORDER BY s.device_id;
\echo 'Stage 5 complete.'
