-- JARV Coursework | Stage 6 | PostgreSQL 16+
-- Three INOUT procedures, two user functions (including REFCURSOR), two triggers.
-- Creation is committed; all demonstration DML is rolled back.
\set ON_ERROR_STOP on
\pset pager off
\timing on

BEGIN;

-- 1/2. Trigger function: preserve a history of meaningful state changes.
CREATE OR REPLACE FUNCTION jarv_coursework.trg_log_state_change()
RETURNS TRIGGER LANGUAGE plpgsql AS $$
BEGIN
    IF ROW(OLD.is_on, OLD.brightness, OLD.color, OLD.state_payload)
       IS NOT DISTINCT FROM
       ROW(NEW.is_on, NEW.brightness, NEW.color, NEW.state_payload) THEN
        RETURN NEW;
    END IF;

    INSERT INTO jarv_coursework.device_events
      (device_id, event_type, previous_state, current_state, occurred_at)
    VALUES
      (NEW.device_id, 'state_change',
       jsonb_build_object('is_on', OLD.is_on, 'brightness', OLD.brightness,
                          'color', to_jsonb(OLD.color), 'payload', OLD.state_payload),
       jsonb_build_object('is_on', NEW.is_on, 'brightness', NEW.brightness,
                          'color', to_jsonb(NEW.color), 'payload', NEW.state_payload),
       NOW());
    RETURN NEW;
END;
$$;

DROP TRIGGER IF EXISTS trg_course_state_audit ON jarv_coursework.device_states;
CREATE TRIGGER trg_course_state_audit
AFTER UPDATE ON jarv_coursework.device_states
FOR EACH ROW EXECUTE FUNCTION jarv_coursework.trg_log_state_change();

-- 2/2. Trigger function: reflect ONLINE/OFFLINE events in the device registry.
CREATE OR REPLACE FUNCTION jarv_coursework.trg_sync_device_online()
RETURNS TRIGGER LANGUAGE plpgsql AS $$
BEGIN
    UPDATE jarv_coursework.devices
    SET is_online = (NEW.event_type = 'online')
    WHERE device_id = NEW.device_id;
    RETURN NEW;
END;
$$;

DROP TRIGGER IF EXISTS trg_course_event_online ON jarv_coursework.device_events;
CREATE TRIGGER trg_course_event_online
AFTER INSERT ON jarv_coursework.device_events
FOR EACH ROW
WHEN (NEW.event_type IN ('online', 'offline'))
EXECUTE FUNCTION jarv_coursework.trg_sync_device_online();

-- Procedure 1: register a device together with its initial state.
-- p_device_id is INOUT: caller may supply an id or receive a generated one.
CREATE OR REPLACE PROCEDURE jarv_coursework.register_device(
    IN p_owner_id TEXT,
    IN p_room_id BIGINT,
    IN p_device_name TEXT,
    IN p_device_type TEXT,
    INOUT p_device_id TEXT
)
LANGUAGE plpgsql AS $$
BEGIN
    IF NULLIF(BTRIM(p_device_name), '') IS NULL THEN
        RAISE EXCEPTION 'Device name cannot be empty' USING ERRCODE = '22023';
    END IF;
    IF NOT EXISTS (
        SELECT 1 FROM jarv_coursework.rooms
        WHERE room_id = p_room_id AND owner_id = p_owner_id
    ) THEN
        RAISE EXCEPTION 'Room % does not belong to user %', p_room_id, p_owner_id
            USING ERRCODE = '22023';
    END IF;
    p_device_id := COALESCE(NULLIF(BTRIM(p_device_id), ''),
                            'cw_' || replace(gen_random_uuid()::TEXT, '-', ''));
    INSERT INTO jarv_coursework.devices
        (device_id, owner_id, room_id, device_name, device_type, protocol, is_online)
    VALUES (p_device_id, p_owner_id, p_room_id, p_device_name, p_device_type,
            'mqtt', FALSE);
    INSERT INTO jarv_coursework.device_states
        (device_id, is_on, brightness, state_payload)
    VALUES (p_device_id, FALSE, 0, '{"origin":"coursework_register"}'::jsonb);
END;
$$;

-- Procedure 2: set a light state. The RGB composite type is a real parameter.
-- p_previous_brightness is an OUT result through INOUT.
CREATE OR REPLACE PROCEDURE jarv_coursework.set_light_state(
    IN p_device_id TEXT,
    IN p_is_on BOOLEAN,
    IN p_brightness INTEGER,
    IN p_color jarv_coursework.rgb_color,
    INOUT p_previous_brightness INTEGER
)
LANGUAGE plpgsql AS $$
BEGIN
    IF p_is_on IS NULL OR p_brightness IS NULL
       OR p_brightness NOT BETWEEN 0 AND 100 THEN
        RAISE EXCEPTION 'Power and brightness (0..100) are required'
            USING ERRCODE = '23514';
    END IF;
    IF p_color IS NOT NULL AND (
        (p_color).r IS NULL OR (p_color).g IS NULL OR (p_color).b IS NULL
        OR (p_color).r NOT BETWEEN 0 AND 255
        OR (p_color).g NOT BETWEEN 0 AND 255
        OR (p_color).b NOT BETWEEN 0 AND 255
    ) THEN
        RAISE EXCEPTION 'RGB channels must be in range 0..255'
            USING ERRCODE = '23514';
    END IF;
    SELECT s.brightness INTO p_previous_brightness
    FROM jarv_coursework.device_states AS s
    JOIN jarv_coursework.devices AS d USING (device_id)
    WHERE s.device_id = p_device_id AND d.device_type = 'light'
    FOR UPDATE OF s;
    IF NOT FOUND THEN
        RAISE EXCEPTION 'Light % not found', p_device_id USING ERRCODE = '22023';
    END IF;
    UPDATE jarv_coursework.device_states
    SET is_on = p_is_on,
        brightness = p_brightness,
        color = COALESCE(p_color, color),
        state_payload = state_payload || '{"origin":"set_light_state"}'::jsonb,
        updated_at = NOW()
    WHERE device_id = p_device_id;
END;
$$;

-- Procedure 3: execute all actions from a scenario for its owner.
-- Returns number of performed actions via INOUT.
CREATE OR REPLACE PROCEDURE jarv_coursework.execute_scenario(
    IN p_scenario_id BIGINT,
    INOUT p_actions_done INTEGER
)
LANGUAGE plpgsql AS $$
DECLARE
    v_owner_id TEXT;
    v_action RECORD;
BEGIN
    SELECT owner_id INTO v_owner_id
    FROM jarv_coursework.scenarios
    WHERE scenario_id = p_scenario_id AND is_enabled
    FOR UPDATE;
    IF NOT FOUND THEN
        RAISE EXCEPTION 'Scenario % does not exist or is disabled', p_scenario_id
            USING ERRCODE = '22023';
    END IF;

    p_actions_done := 0;
    FOR v_action IN
        SELECT a.action_type, a.action_payload, a.device_id, d.device_type
        FROM jarv_coursework.scenario_actions AS a
        JOIN jarv_coursework.devices AS d ON d.device_id = a.device_id
        WHERE a.scenario_id = p_scenario_id AND d.owner_id = v_owner_id
        ORDER BY a.execution_order
    LOOP
        IF v_action.device_type <> 'light'
           OR v_action.action_type NOT IN ('turn_on', 'turn_off', 'set_brightness') THEN
            RAISE EXCEPTION 'Unsupported scenario action % for device %',
                v_action.action_type, v_action.device_id USING ERRCODE = '22023';
        END IF;
        UPDATE jarv_coursework.device_states AS s
        SET is_on = CASE v_action.action_type
                        WHEN 'turn_on' THEN TRUE
                        WHEN 'turn_off' THEN FALSE
                        ELSE s.is_on END,
            brightness = CASE v_action.action_type
                        WHEN 'set_brightness' THEN
                            (v_action.action_payload->>'brightness')::INTEGER
                        ELSE s.brightness END,
            state_payload = s.state_payload ||
                            jsonb_build_object('origin', 'scenario', 'scenario_id', p_scenario_id),
            updated_at = NOW()
        WHERE s.device_id = v_action.device_id;
        IF NOT FOUND THEN
            RAISE EXCEPTION 'Missing device state for %', v_action.device_id;
        END IF;
        p_actions_done := p_actions_done + 1;
    END LOOP;
END;
$$;

-- Function 1: aggregate activity of one device.
CREATE OR REPLACE FUNCTION jarv_coursework.device_event_stats(p_device_id TEXT)
RETURNS TABLE(total_events BIGINT, error_events BIGINT, last_event TIMESTAMPTZ)
LANGUAGE plpgsql STABLE AS $$
BEGIN
    RETURN QUERY
    SELECT COUNT(*)::BIGINT,
           COUNT(*) FILTER (WHERE event_type = 'error')::BIGINT,
           MAX(occurred_at)
    FROM jarv_coursework.device_events
    WHERE device_id = p_device_id;
END;
$$;

-- Function 2: actual cursor-variable return; FETCH must use same transaction.
CREATE OR REPLACE FUNCTION jarv_coursework.open_device_events_cursor(
    p_device_id TEXT,
    p_limit INTEGER,
    p_cursor_name TEXT DEFAULT 'cw_function_events_cursor'
)
RETURNS REFCURSOR LANGUAGE plpgsql AS $$
DECLARE
    v_cursor REFCURSOR := p_cursor_name;
BEGIN
    IF p_limit IS NULL OR p_limit NOT BETWEEN 1 AND 1000 THEN
        RAISE EXCEPTION 'Cursor limit must be between 1 and 1000'
            USING ERRCODE = '22023';
    END IF;
    OPEN v_cursor FOR
        SELECT event_id, device_id, event_type, occurred_at
        FROM jarv_coursework.device_events
        WHERE device_id = p_device_id
        ORDER BY occurred_at DESC, event_id DESC
        LIMIT p_limit;
    RETURN v_cursor;
END;
$$;

COMMIT;
\echo 'Stage 6 objects created: 3 procedures, 2 user functions, 2 triggers.'

-- All test writes are intentionally rolled back.
\echo '===== Baseline: JARV light and event count ====='
SELECT s.device_id, s.brightness, s.is_on,
       (SELECT COUNT(*) FROM jarv_coursework.device_events) AS events_total
FROM jarv_coursework.device_states AS s
WHERE s.device_id = 'jarv_dev_003';

BEGIN;
\echo '===== Demo 1: INOUT device registration ====='
DO $$
DECLARE
    v_room BIGINT;
    v_device_id TEXT := 'cw_demo_light_001';
BEGIN
    SELECT room_id INTO STRICT v_room FROM jarv_coursework.rooms
    WHERE owner_id = 'jarv_user_01' AND room_name = 'Кухня';
    CALL jarv_coursework.register_device(
        'jarv_user_01', v_room, 'Демонстрационный светильник', 'light', v_device_id);
    RAISE NOTICE 'Registered device (INOUT): %', v_device_id;
END $$;
SELECT device_id, device_type FROM jarv_coursework.devices
WHERE device_id = 'cw_demo_light_001';

\echo '===== Demo 2: composite RGB parameter + INOUT prior brightness ====='
DO $$
DECLARE
    v_old INTEGER := NULL;
BEGIN
    CALL jarv_coursework.set_light_state(
        'jarv_dev_003', TRUE, 66,
        ROW(120, 80, 220)::jarv_coursework.rgb_color, v_old);
    RAISE NOTICE 'set_light_state previous brightness = %', v_old;
END $$;
SELECT device_id, is_on, brightness, color
FROM jarv_coursework.device_states WHERE device_id = 'jarv_dev_003';

\echo '===== Demo 3: executing a morning scenario ====='
DO $$
DECLARE
    v_scenario BIGINT;
    v_done INTEGER := 0;
BEGIN
    SELECT scenario_id INTO STRICT v_scenario FROM jarv_coursework.scenarios
    WHERE owner_id = 'jarv_user_01' AND scenario_name = 'Доброе утро';
    CALL jarv_coursework.execute_scenario(v_scenario, v_done);
    RAISE NOTICE 'Scenario executed, actions = %', v_done;
END $$;

\echo '===== Demo 4: state-audit trigger and online-sync trigger ====='
SELECT event_id, device_id, event_type, current_state->>'brightness' AS new_brightness
FROM jarv_coursework.device_events
WHERE device_id = 'jarv_dev_003'
ORDER BY event_id DESC LIMIT 3;
SELECT device_id, is_online AS before_online
FROM jarv_coursework.devices WHERE device_id = 'jarv_dev_010';
INSERT INTO jarv_coursework.device_events(device_id, event_type, current_state)
VALUES ('jarv_dev_010', 'online', '{"source":"coursework_stage6"}'::jsonb);
SELECT device_id, is_online AS after_online
FROM jarv_coursework.devices WHERE device_id = 'jarv_dev_010';

\echo '===== Demo 5: user statistics function ====='
SELECT * FROM jarv_coursework.device_event_stats('jarv_dev_009');

\echo '===== Demo 6: function returning REFCURSOR ====='
SELECT jarv_coursework.open_device_events_cursor(
    'jarv_dev_009', 3, 'cw_function_events_cursor');
FETCH ALL FROM cw_function_events_cursor;
CLOSE cw_function_events_cursor;

\echo '===== Demo 7: handled exception (invalid brightness) ====='
DO $$
DECLARE v_old INTEGER;
BEGIN
    BEGIN
        CALL jarv_coursework.set_light_state('jarv_dev_003', TRUE, 150, NULL, v_old);
        RAISE EXCEPTION 'Expected brightness error was not raised';
    EXCEPTION WHEN check_violation THEN
        RAISE NOTICE 'Invalid brightness rejected: SQLSTATE %, %', SQLSTATE, SQLERRM;
    END;
END $$;

\echo '===== State and counts DURING transaction ====='
SELECT (SELECT COUNT(*) FROM jarv_coursework.devices) AS devices_during,
       (SELECT COUNT(*) FROM jarv_coursework.device_events) AS events_during,
       (SELECT brightness FROM jarv_coursework.device_states WHERE device_id='jarv_dev_003') AS light_brightness_during;
ROLLBACK;

\echo '===== All demonstration DML rolled back ====='
SELECT (SELECT COUNT(*) FROM jarv_coursework.devices) AS devices_after,
       (SELECT COUNT(*) FROM jarv_coursework.device_events) AS events_after,
       (SELECT brightness FROM jarv_coursework.device_states WHERE device_id='jarv_dev_003') AS light_brightness_after,
       (SELECT is_online FROM jarv_coursework.devices WHERE device_id='jarv_dev_010') AS controller_online_after;
