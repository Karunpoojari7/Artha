-- Enable pgcrypto extension for UUID generation and cryptographic helpers
CREATE EXTENSION IF NOT EXISTS pgcrypto;

-- Least-privilege application role (separate from migration owner 'artha')
DO $$
BEGIN
    IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'artha_app') THEN
        CREATE ROLE artha_app NOINHERIT LOGIN PASSWORD 'CHANGE_ME_APP_ROLE_PASSWORD';
    END IF;
END
$$;

GRANT CONNECT ON DATABASE artha_db TO artha_app;
GRANT USAGE ON SCHEMA public TO artha_app;
ALTER DEFAULT PRIVILEGES FOR ROLE artha IN SCHEMA public
    GRANT SELECT, INSERT, UPDATE, DELETE ON TABLES TO artha_app;
ALTER DEFAULT PRIVILEGES FOR ROLE artha IN SCHEMA public
    GRANT USAGE, SELECT ON SEQUENCES TO artha_app;
