\set ON_ERROR_STOP on
\getenv identity_password IDENTITY_DB_PASSWORD
\getenv salon_password SALON_DB_PASSWORD
-- psql literal quoting plus format(%L) preserve raw passwords; never echo them.
SELECT format('CREATE ROLE identity_app LOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE PASSWORD %L', :'identity_password') \gexec
SELECT format('CREATE ROLE salon_app LOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE PASSWORD %L', :'salon_password') \gexec
CREATE DATABASE identity OWNER identity_app;
CREATE DATABASE salon OWNER salon_app;
-- Also protects the administrator's default database, not just postgres/template1.
SELECT format('REVOKE CONNECT ON DATABASE %I FROM PUBLIC', datname)
FROM pg_database \gexec
GRANT CONNECT ON DATABASE identity TO identity_app;
GRANT CONNECT ON DATABASE salon TO salon_app;
\connect identity
REVOKE ALL ON SCHEMA public FROM PUBLIC;
GRANT USAGE, CREATE ON SCHEMA public TO identity_app;
\connect salon
REVOKE ALL ON SCHEMA public FROM PUBLIC;
GRANT USAGE, CREATE ON SCHEMA public TO salon_app;
