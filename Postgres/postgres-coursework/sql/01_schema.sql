-- JARV Coursework | Stage 1 | PostgreSQL 16+
-- Run against the existing lab database jarv_lab.
-- Creates a new schema; never modifies public.* or lab1..lab11 schemas.
BEGIN;
CREATE SCHEMA IF NOT EXISTS jarv_coursework;

-- Object-relational composite types.
DO $$
BEGIN
    IF NOT EXISTS (
        SELECT 1 FROM pg_type t JOIN pg_namespace n ON n.oid = t.typnamespace
        WHERE n.nspname = 'jarv_coursework' AND t.typname = 'rgb_color'
    ) THEN
        CREATE TYPE jarv_coursework.rgb_color AS (
            r INTEGER, g INTEGER, b INTEGER
        );
    END IF;
    IF NOT EXISTS (
        SELECT 1 FROM pg_type t JOIN pg_namespace n ON n.oid = t.typnamespace
        WHERE n.nspname = 'jarv_coursework' AND t.typname = 'sensor_sample'
    ) THEN
        CREATE TYPE jarv_coursework.sensor_sample AS (
            measured_value DOUBLE PRECISION,
            unit TEXT
        );
    END IF;
END $$;

-- 1. Account holders.
CREATE TABLE IF NOT EXISTS jarv_coursework.users (
    user_id TEXT PRIMARY KEY,
    username TEXT NOT NULL UNIQUE,
    email TEXT NOT NULL UNIQUE,
    is_active BOOLEAN NOT NULL DEFAULT TRUE,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    CONSTRAINT users_email_format_chk CHECK (POSITION('@' IN email) > 1)
);

-- 2. Hierarchical rooms; UNIQUE enables composite owner-aware FK from devices.
CREATE TABLE IF NOT EXISTS jarv_coursework.rooms (
    room_id BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    owner_id TEXT NOT NULL REFERENCES jarv_coursework.users(user_id),
    parent_room_id BIGINT REFERENCES jarv_coursework.rooms(room_id),
    room_name TEXT NOT NULL,
    floor_number INTEGER NOT NULL DEFAULT 0,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    CONSTRAINT rooms_owner_id_unique UNIQUE (room_id, owner_id),
    CONSTRAINT rooms_no_self_parent_chk CHECK (parent_room_id IS NULL OR parent_room_id <> room_id),
    CONSTRAINT rooms_owner_name_unique UNIQUE (owner_id, room_name)
);

-- 3. Connected devices (text IDs compatible with the lab's JARV examples).
CREATE TABLE IF NOT EXISTS jarv_coursework.devices (
    device_id TEXT PRIMARY KEY,
    owner_id TEXT NOT NULL REFERENCES jarv_coursework.users(user_id),
    room_id BIGINT,
    device_name TEXT NOT NULL,
    device_type TEXT NOT NULL,
    protocol TEXT NOT NULL DEFAULT 'mqtt',
    mqtt_topic TEXT UNIQUE,
    is_online BOOLEAN NOT NULL DEFAULT FALSE,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    CONSTRAINT devices_type_chk CHECK (device_type IN ('light','sensor','camera','switch','controller','other')),
    CONSTRAINT devices_protocol_chk CHECK (protocol IN ('mqtt','http','zigbee','wifi','other')),
    CONSTRAINT devices_room_owner_fk FOREIGN KEY (room_id, owner_id)
        REFERENCES jarv_coursework.rooms(room_id, owner_id)
);

-- 4. Current state; rgb_color demonstrates a composite value stored in a row.
CREATE TABLE IF NOT EXISTS jarv_coursework.device_states (
    device_id TEXT PRIMARY KEY REFERENCES jarv_coursework.devices(device_id) ON DELETE CASCADE,
    is_on BOOLEAN NOT NULL DEFAULT FALSE,
    brightness INTEGER NOT NULL DEFAULT 0,
    color jarv_coursework.rgb_color,
    state_payload JSONB NOT NULL DEFAULT '{}'::JSONB,
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    CONSTRAINT states_brightness_chk CHECK (brightness BETWEEN 0 AND 100),
    CONSTRAINT states_color_channels_chk CHECK (
        color IS NULL OR (
            (color).r IS NOT NULL AND
            (color).g IS NOT NULL AND
            (color).b IS NOT NULL AND
            (color).r BETWEEN 0 AND 255 AND
            (color).g BETWEEN 0 AND 255 AND
            (color).b BETWEEN 0 AND 255
        )
    ),
    CONSTRAINT states_payload_object_chk CHECK (jsonb_typeof(state_payload) = 'object')
);

-- 5. Authorization sessions.
CREATE TABLE IF NOT EXISTS jarv_coursework.sessions (
    session_id BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    user_id TEXT NOT NULL REFERENCES jarv_coursework.users(user_id) ON DELETE CASCADE,
    token_hash TEXT NOT NULL UNIQUE,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    expires_at TIMESTAMPTZ NOT NULL,
    revoked_at TIMESTAMPTZ,
    CONSTRAINT sessions_expiration_chk CHECK (expires_at > created_at)
);

-- 6. User-to-assistant conversations.
CREATE TABLE IF NOT EXISTS jarv_coursework.conversations (
    conversation_id BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    user_id TEXT NOT NULL REFERENCES jarv_coursework.users(user_id) ON DELETE CASCADE,
    title TEXT NOT NULL DEFAULT 'Новый диалог',
    started_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

-- 7. Messages in conversations.
CREATE TABLE IF NOT EXISTS jarv_coursework.chat_messages (
    message_id BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    conversation_id BIGINT NOT NULL REFERENCES jarv_coursework.conversations(conversation_id) ON DELETE CASCADE,
    sender_role TEXT NOT NULL,
    message_text TEXT NOT NULL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    CONSTRAINT message_role_chk CHECK (sender_role IN ('user','assistant','system'))
);

-- 8. Automation scenarios.
CREATE TABLE IF NOT EXISTS jarv_coursework.scenarios (
    scenario_id BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    owner_id TEXT NOT NULL REFERENCES jarv_coursework.users(user_id),
    scenario_name TEXT NOT NULL,
    is_enabled BOOLEAN NOT NULL DEFAULT TRUE,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    CONSTRAINT scenario_owner_name_unique UNIQUE (owner_id, scenario_name)
);

-- 9. Ordered actions inside a scenario.
CREATE TABLE IF NOT EXISTS jarv_coursework.scenario_actions (
    action_id BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    scenario_id BIGINT NOT NULL REFERENCES jarv_coursework.scenarios(scenario_id) ON DELETE CASCADE,
    device_id TEXT NOT NULL REFERENCES jarv_coursework.devices(device_id),
    execution_order INTEGER NOT NULL,
    action_type TEXT NOT NULL,
    action_payload JSONB NOT NULL DEFAULT '{}'::JSONB,
    CONSTRAINT action_order_chk CHECK (execution_order > 0),
    CONSTRAINT action_order_unique UNIQUE (scenario_id, execution_order),
    CONSTRAINT action_type_chk CHECK (action_type IN ('turn_on','turn_off','set_brightness','set_color','custom')),
    CONSTRAINT action_payload_object_chk CHECK (jsonb_typeof(action_payload) = 'object')
);

-- 10. Device change log. A trigger will write to it in a later course stage.
CREATE TABLE IF NOT EXISTS jarv_coursework.device_events (
    event_id BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    device_id TEXT NOT NULL REFERENCES jarv_coursework.devices(device_id),
    actor_user_id TEXT REFERENCES jarv_coursework.users(user_id),
    event_type TEXT NOT NULL,
    previous_state JSONB,
    current_state JSONB NOT NULL DEFAULT '{}'::JSONB,
    occurred_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    CONSTRAINT event_type_chk CHECK (event_type IN ('state_change','online','offline','command','error')),
    CONSTRAINT event_state_object_chk CHECK (jsonb_typeof(current_state) = 'object')
);

-- 11. History of sensor readings; composite type is stored in the table.
CREATE TABLE IF NOT EXISTS jarv_coursework.device_telemetry (
    telemetry_id BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    device_id TEXT NOT NULL REFERENCES jarv_coursework.devices(device_id),
    reading jarv_coursework.sensor_sample NOT NULL,
    measured_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    CONSTRAINT telemetry_unit_chk CHECK (
        (reading).measured_value IS NOT NULL AND
        (reading).unit IS NOT NULL AND
        LENGTH(TRIM((reading).unit)) > 0
    )
);

-- 12. Service metadata; intentionally a standalone key/value dictionary.
CREATE TABLE IF NOT EXISTS jarv_coursework.system_meta (
    meta_key TEXT PRIMARY KEY,
    meta_value JSONB NOT NULL,
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

-- Minimal, justified indexes for the first stage; the index experiment later
-- will add additional ones, with EXPLAIN plans before and after.
CREATE INDEX IF NOT EXISTS device_events_device_time_idx
    ON jarv_coursework.device_events(device_id, occurred_at DESC);
CREATE INDEX IF NOT EXISTS telemetry_device_time_idx
    ON jarv_coursework.device_telemetry(device_id, measured_at DESC);
CREATE INDEX IF NOT EXISTS chat_messages_conversation_time_idx
    ON jarv_coursework.chat_messages(conversation_id, created_at DESC);

COMMIT;
