#!/bin/sh

(
    set -eu
    export ATLASAI_OLIST_DIR="${ATLASAI_OLIST_DIR:-/atlasai/olist}"
    atlas_schema_file="${ATLASAI_SCHEMA_FILE:-/atlasai/schema.sql}"
    : "${ATLASAI_DB_PASSWORD:?Set ATLASAI_DB_PASSWORD}"

    psql -X --set=ON_ERROR_STOP=1 --single-transaction \
        --username "$POSTGRES_USER" --dbname "$POSTGRES_DB" \
        --file "$atlas_schema_file" --file - <<'SQL'
\getenv atlas_olist_dir ATLASAI_OLIST_DIR
\getenv atlas_app_password ATLASAI_DB_PASSWORD
\getenv atlas_database POSTGRES_DB
\cd :atlas_olist_dir
\copy customers FROM 'olist_customers_dataset.csv' WITH (FORMAT csv, HEADER true)
\copy orders FROM 'olist_orders_dataset.csv' WITH (FORMAT csv, HEADER true)
\copy order_payments FROM 'olist_order_payments_dataset.csv' WITH (FORMAT csv, HEADER true)

CREATE ROLE atlasai_app LOGIN PASSWORD :'atlas_app_password';
CREATE SCHEMA atlasai_documents AUTHORIZATION atlasai_app;
REVOKE CREATE ON SCHEMA public FROM PUBLIC;
GRANT USAGE ON SCHEMA public TO atlasai_app;
GRANT SELECT ON ALL TABLES IN SCHEMA public TO atlasai_app;
ALTER ROLE atlasai_app IN DATABASE :"atlas_database" SET search_path TO atlasai_documents, public;
SQL
)
