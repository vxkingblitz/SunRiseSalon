#!/usr/bin/env bash
set -euo pipefail

lab_dir=${1:?Supply a new directory for the lab environment}
project=${2:?Supply a sunrise-test-* project name}

[[ $lab_dir == /* && $lab_dir != *[[:space:]]* && $project =~ ^sunrise-test-[a-z0-9][a-z0-9-]*$ ]]
umask 077
mkdir "$lab_dir"
mkdir "$lab_dir/certs"

openssl req -x509 -newkey rsa:2048 -sha256 -nodes -days 7 -subj '/CN=localhost' \
    -addext 'subjectAltName=DNS:localhost,IP:127.0.0.1' \
    -keyout "$lab_dir/certs/localhost.key" -out "$lab_dir/certs/localhost.crt" 2>/dev/null

{
    printf 'LAB_CERT_DIR=%s/certs\nLAB_PROJECT=%s\n' "$lab_dir" "$project"
    printf 'PRODUCTION_HTTP_PORT=%s\nPRODUCTION_HTTPS_PORT=%s\n' "${3:-18880}" "${4:-18443}"
    printf 'POSTGRES_ADMIN_USER=postgres\nPROMETHEUS_PORT=19090\nGRAFANA_PORT=13000\n'
    for key in POSTGRES_ADMIN_PASSWORD IDENTITY_DB_PASSWORD SALON_DB_PASSWORD IDENTITY_SERVICE_TOKEN GRAFANA_ADMIN_PASSWORD; do
        printf '%s=%s\n' "$key" "$(openssl rand -hex 24)"
    done
} > "$lab_dir/.env"
