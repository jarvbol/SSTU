-- JARV Coursework | Stage 2 | PostgreSQL 16+
-- DANGER: resets DATA ONLY in the isolated jarv_coursework schema.
-- Does not alter public.* or lab1..lab11; do not run after entering your own
-- coursework data unless you intentionally want to replace it.
-- Expected: 12 users, 48 rooms, 120 devices, 120 states, 24 sessions,
-- 24 conversations, 96 messages, 24 scenarios, 48 actions,
-- 120000 events, 120000 telemetry records, 3 metadata records.
\set ON_ERROR_STOP on
BEGIN;
SET LOCAL search_path = jarv_coursework, public;

TRUNCATE TABLE
    jarv_coursework.chat_messages,
    jarv_coursework.conversations,
    jarv_coursework.sessions,
    jarv_coursework.scenario_actions,
    jarv_coursework.scenarios,
    jarv_coursework.device_events,
    jarv_coursework.device_telemetry,
    jarv_coursework.device_states,
    jarv_coursework.devices,
    jarv_coursework.rooms,
    jarv_coursework.system_meta,
    jarv_coursework.users
RESTART IDENTITY;

-- 1. Users, each with four nested rooms.
INSERT INTO jarv_coursework.users(user_id, username, email, created_at)
SELECT
    'jarv_user_' || LPAD(n::text, 2, '0'),
    'resident_' || LPAD(n::text, 2, '0'),
    'resident' || n || '@example.invalid',
    TIMESTAMPTZ '2026-01-01 00:00:00+00' + n * INTERVAL '1 hour'
FROM generate_series(1, 12) AS g(n);

INSERT INTO jarv_coursework.rooms(owner_id, room_name, floor_number)
SELECT u.user_id, r.name, r.floor_no
FROM jarv_coursework.users AS u
CROSS JOIN (VALUES
    ('Дом', 0), ('Гостиная', 0), ('Кухня', 0), ('Спальня', 1)
) AS r(name, floor_no);

UPDATE jarv_coursework.rooms AS child
SET parent_room_id = parent.room_id
FROM jarv_coursework.rooms AS parent
WHERE child.owner_id = parent.owner_id
  AND parent.room_name = 'Дом'
  AND child.room_name <> 'Дом';

-- 2. Devices: 10 per user; 3 sensors each, plus lights/switch/camera/controller.
WITH numbered_users AS (
    SELECT user_id, ROW_NUMBER() OVER (ORDER BY user_id) AS user_number
    FROM jarv_coursework.users
)
INSERT INTO jarv_coursework.devices(
    device_id, owner_id, room_id, device_name, device_type, protocol,
    mqtt_topic, is_online
)
SELECT
    'jarv_dev_' || LPAD(((u.user_number-1)*10+d.pos)::text, 3, '0'),
    u.user_id,
    r.room_id,
    CASE WHEN d.pos IN (2,5,8) THEN 'Датчик '
         WHEN d.pos IN (3,7) THEN 'Светильник '
         WHEN d.pos = 9 THEN 'Камера '
         WHEN d.pos = 10 THEN 'Контроллер '
         ELSE 'Устройство ' END || d.pos,
    CASE WHEN d.pos IN (2,5,8) THEN 'sensor'
         WHEN d.pos IN (3,7) THEN 'light'
         WHEN d.pos = 9 THEN 'camera'
         WHEN d.pos = 10 THEN 'controller'
         WHEN d.pos = 6 THEN 'switch'
         ELSE 'other' END,
    'mqtt',
    'home/' || u.user_id || '/device/' || d.pos || '/state',
    d.pos % 5 <> 0
FROM numbered_users AS u
CROSS JOIN generate_series(1, 10) AS d(pos)
JOIN jarv_coursework.rooms AS r
  ON r.owner_id = u.user_id
 AND r.room_name = (CASE (d.pos % 3)
                      WHEN 0 THEN 'Кухня'
                      WHEN 1 THEN 'Гостиная'
                      ELSE 'Спальня' END);

WITH numbered_devices AS (
    SELECT device_id, device_type,
           ROW_NUMBER() OVER (ORDER BY device_id) AS rn
    FROM jarv_coursework.devices
)
INSERT INTO jarv_coursework.device_states(
    device_id, is_on, brightness, color, state_payload, updated_at
)
SELECT d.device_id, d.rn % 3 <> 0,
       CASE WHEN d.device_type = 'light' THEN (d.rn * 7) % 101 ELSE 0 END,
       CASE WHEN d.device_type = 'light' THEN
           ROW((d.rn*3)%256, (d.rn*5)%256, (d.rn*7)%256)::jarv_coursework.rgb_color
           ELSE NULL END,
       jsonb_build_object('source','initial_seed','type',d.device_type),
       TIMESTAMPTZ '2026-02-01 10:00:00+00'
FROM numbered_devices AS d;

-- 3. Sessions and chats. These are synthetic accounts and token hashes.
INSERT INTO jarv_coursework.sessions(user_id, token_hash, created_at, expires_at)
SELECT u.user_id,
       md5(u.user_id || ':session:' || k.pos),
       TIMESTAMPTZ '2026-02-01 00:00:00+00' + k.pos * INTERVAL '1 hour',
       TIMESTAMPTZ '2026-03-01 00:00:00+00' + k.pos * INTERVAL '1 hour'
FROM jarv_coursework.users AS u
CROSS JOIN generate_series(1, 2) AS k(pos);

INSERT INTO jarv_coursework.conversations(user_id, title, started_at)
SELECT u.user_id, 'Диалог об умном доме ' || k.pos,
       TIMESTAMPTZ '2026-02-01 10:00:00+00' + k.pos * INTERVAL '1 hour'
FROM jarv_coursework.users AS u
CROSS JOIN generate_series(1, 2) AS k(pos);

INSERT INTO jarv_coursework.chat_messages(
    conversation_id, sender_role, message_text, created_at
)
SELECT c.conversation_id,
       CASE WHEN k.pos % 2 = 0 THEN 'assistant' ELSE 'user' END,
       CASE WHEN k.pos % 2 = 0 THEN 'Команда принята, состояние обновлено.'
            ELSE 'Покажи состояние устройств.' END,
       c.started_at + k.pos * INTERVAL '20 seconds'
FROM jarv_coursework.conversations AS c
CROSS JOIN generate_series(1, 4) AS k(pos);

-- 4. Two automation scenarios per user and two ordered actions per scenario.
INSERT INTO jarv_coursework.scenarios(owner_id, scenario_name, is_enabled)
SELECT u.user_id, x.scenario_name, TRUE
FROM jarv_coursework.users AS u
CROSS JOIN (VALUES ('Доброе утро'), ('Спокойной ночи')) AS x(scenario_name);

WITH numbered_devices AS (
    SELECT d.owner_id, d.device_id,
           ROW_NUMBER() OVER (PARTITION BY owner_id ORDER BY device_id) AS rn
    FROM jarv_coursework.devices AS d
    WHERE d.device_type = 'light'
)
INSERT INTO jarv_coursework.scenario_actions(
    scenario_id, device_id, execution_order, action_type, action_payload
)
SELECT s.scenario_id, d.device_id, d.rn,
       CASE WHEN s.scenario_name = 'Доброе утро' THEN 'turn_on' ELSE 'turn_off' END,
       jsonb_build_object('origin','coursework_seed', 'scenario', s.scenario_name)
FROM jarv_coursework.scenarios AS s
JOIN numbered_devices AS d ON d.owner_id = s.owner_id
WHERE d.rn <= 2;

-- 5. Large event history. All 120 devices have exactly 1000 records.
WITH events AS (
    SELECT n, ((n-1) % 120)+1 AS device_no,
           CASE n % 5 WHEN 0 THEN 'state_change'
                      WHEN 1 THEN 'online'
                      WHEN 2 THEN 'offline'
                      WHEN 3 THEN 'command'
                      ELSE 'error' END AS event_type
    FROM generate_series(1, 120000) AS g(n)
)
INSERT INTO jarv_coursework.device_events(
    device_id, actor_user_id, event_type, previous_state, current_state, occurred_at
)
SELECT d.device_id,
       CASE WHEN e.event_type IN ('state_change','command') THEN d.owner_id ELSE NULL END,
       e.event_type,
       jsonb_build_object('is_on', e.n % 2 = 0),
       jsonb_build_object('is_on', e.n % 2 <> 0, 'brightness', e.n % 101,
                          'source', 'simulator', 'seq', e.n),
       TIMESTAMPTZ '2026-01-01 00:00:00+00' + e.n * INTERVAL '15 seconds'
FROM events AS e
JOIN jarv_coursework.devices AS d
  ON d.device_id = 'jarv_dev_' || LPAD(e.device_no::text, 3, '0');

-- 6. Large telemetry history. Exactly 36 sensor devices, roughly 3333 readings each.
WITH sensors AS (
    SELECT device_id, ROW_NUMBER() OVER (ORDER BY device_id) AS rn
    FROM jarv_coursework.devices
    WHERE device_type = 'sensor'
), samples AS (
    SELECT n, ((n-1) % 36)+1 AS sensor_no
    FROM generate_series(1, 120000) AS g(n)
)
INSERT INTO jarv_coursework.device_telemetry(device_id, reading, measured_at)
SELECT s.device_id,
       ROW(18.0 + (x.n % 145)::double precision / 10.0, '°C')::jarv_coursework.sensor_sample,
       TIMESTAMPTZ '2026-01-01 00:00:00+00' + x.n * INTERVAL '20 seconds'
FROM samples AS x
JOIN sensors AS s ON s.rn = x.sensor_no;

INSERT INTO jarv_coursework.system_meta(meta_key, meta_value)
VALUES
    ('project', '{"name":"JARV Coursework","environment":"training"}'::jsonb),
    ('schema_version', '{"version":1}'::jsonb),
    ('data_generation', '{"synthetic":true,"events":120000,"telemetry":120000}'::jsonb);

COMMIT;

ANALYZE jarv_coursework.users;
ANALYZE jarv_coursework.rooms;
ANALYZE jarv_coursework.devices;
ANALYZE jarv_coursework.device_states;
ANALYZE jarv_coursework.device_events;
ANALYZE jarv_coursework.device_telemetry;
ANALYZE jarv_coursework.scenario_actions;

\echo 'Seed complete: run 02_verify_data.sql to validate row counts and relations.'
