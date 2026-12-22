-- JARV Coursework | Stage 2 verification
-- Every result should be inspected or saved for the course report.
\set ON_ERROR_STOP on
SELECT 'users' AS table_name, count(*) AS row_count FROM jarv_coursework.users
UNION ALL SELECT 'rooms',count(*) FROM jarv_coursework.rooms
UNION ALL SELECT 'devices',count(*) FROM jarv_coursework.devices
UNION ALL SELECT 'device_states',count(*) FROM jarv_coursework.device_states
UNION ALL SELECT 'sessions',count(*) FROM jarv_coursework.sessions
UNION ALL SELECT 'conversations',count(*) FROM jarv_coursework.conversations
UNION ALL SELECT 'chat_messages',count(*) FROM jarv_coursework.chat_messages
UNION ALL SELECT 'scenarios',count(*) FROM jarv_coursework.scenarios
UNION ALL SELECT 'scenario_actions',count(*) FROM jarv_coursework.scenario_actions
UNION ALL SELECT 'device_events',count(*) FROM jarv_coursework.device_events
UNION ALL SELECT 'device_telemetry',count(*) FROM jarv_coursework.device_telemetry
UNION ALL SELECT 'system_meta',count(*) FROM jarv_coursework.system_meta
ORDER BY table_name;

SELECT d.device_type, count(*) AS devices,
       count(*) FILTER (WHERE d.is_online) AS online_devices
FROM jarv_coursework.devices AS d
GROUP BY d.device_type ORDER BY d.device_type;

SELECT e.event_type, count(*) AS events_count
FROM jarv_coursework.device_events AS e
GROUP BY e.event_type ORDER BY e.event_type;

SELECT (SELECT count(*) FROM jarv_coursework.device_events) AS events_total,
       (SELECT count(*) FROM jarv_coursework.device_telemetry) AS telemetry_total,
       (SELECT count(DISTINCT device_id) FROM jarv_coursework.device_telemetry) AS sensors_total,
       (SELECT count(*) FROM jarv_coursework.devices AS d
        WHERE NOT EXISTS (SELECT 1 FROM jarv_coursework.device_states AS s
                          WHERE s.device_id=d.device_id)) AS devices_without_state,
       (SELECT count(*) FROM jarv_coursework.rooms AS r
        WHERE r.room_name <> 'Дом' AND r.parent_room_id IS NULL) AS rooms_without_parent;

SELECT d.device_id, d.device_name, d.device_type, r.room_name,
       s.brightness, s.color
FROM jarv_coursework.devices AS d
JOIN jarv_coursework.rooms AS r ON r.room_id = d.room_id
JOIN jarv_coursework.device_states AS s ON s.device_id = d.device_id
ORDER BY d.device_id LIMIT 10;

SELECT s.scenario_name, a.execution_order, d.device_name, a.action_type
FROM jarv_coursework.scenarios AS s
JOIN jarv_coursework.scenario_actions AS a ON a.scenario_id=s.scenario_id
JOIN jarv_coursework.devices AS d ON d.device_id=a.device_id
ORDER BY s.scenario_id,a.execution_order LIMIT 12;

SELECT pg_size_pretty(pg_total_relation_size('jarv_coursework.device_events')) AS events_storage,
       pg_size_pretty(pg_total_relation_size('jarv_coursework.device_telemetry')) AS telemetry_storage;
