-- Verify Stage 1, run in jarv_lab after 01_schema.sql
SELECT current_database() AS database_name;
SELECT table_name
FROM information_schema.tables
WHERE table_schema = 'jarv_coursework' AND table_type = 'BASE TABLE'
ORDER BY table_name;

SELECT COUNT(*) AS table_count
FROM information_schema.tables
WHERE table_schema = 'jarv_coursework' AND table_type = 'BASE TABLE';

SELECT c.contype, COUNT(*) AS constraint_count
FROM pg_constraint c
JOIN pg_namespace ns ON ns.oid = c.connamespace
WHERE ns.nspname = 'jarv_coursework'
GROUP BY c.contype
ORDER BY c.contype;

SELECT n.nspname AS schema_name, t.typname AS type_name
FROM pg_type t
JOIN pg_namespace n ON n.oid = t.typnamespace
WHERE n.nspname = 'jarv_coursework'
  AND t.typtype = 'c'
  AND t.typname IN ('rgb_color', 'sensor_sample')
ORDER BY t.typname;
