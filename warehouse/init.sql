-- CommerceIQ warehouse bootstrap: logical schemas + audit tables.
-- Idempotent: safe to run repeatedly (executed by docker-entrypoint and by `make db-init`).

CREATE SCHEMA IF NOT EXISTS raw;          -- landed source data (1:1 with validated source files)
CREATE SCHEMA IF NOT EXISTS staging;      -- dbt: cleaned, renamed, typed views
CREATE SCHEMA IF NOT EXISTS intermediate; -- dbt: reusable business transformations
CREATE SCHEMA IF NOT EXISTS warehouse;    -- dbt: star schema (dimensions + facts)
CREATE SCHEMA IF NOT EXISTS analytics;    -- dbt: business-facing marts
CREATE SCHEMA IF NOT EXISTS audit;        -- pipeline run metadata, ingestion audit, quarantine

CREATE TABLE IF NOT EXISTS audit.pipeline_runs (
    run_id        TEXT PRIMARY KEY,
    trigger       TEXT NOT NULL DEFAULT 'cli',
    started_at    TIMESTAMPTZ NOT NULL DEFAULT now(),
    finished_at   TIMESTAMPTZ,
    status        TEXT NOT NULL CHECK (status IN ('running', 'success', 'failed')),
    steps         JSONB NOT NULL DEFAULT '{}'::jsonb,
    error_message TEXT
);

CREATE TABLE IF NOT EXISTS audit.ingestion_file_audit (
    audit_id       BIGSERIAL PRIMARY KEY,
    run_id         TEXT NOT NULL REFERENCES audit.pipeline_runs (run_id),
    source_name    TEXT NOT NULL,
    source_file    TEXT NOT NULL,
    file_checksum  TEXT NOT NULL,
    started_at     TIMESTAMPTZ NOT NULL,
    finished_at    TIMESTAMPTZ,
    rows_read      BIGINT CHECK (rows_read >= 0),
    rows_loaded    BIGINT CHECK (rows_loaded >= 0),
    rows_rejected  BIGINT CHECK (rows_rejected >= 0),
    rows_inserted  BIGINT,
    rows_updated   BIGINT,
    rows_deleted   BIGINT,
    duration_s     NUMERIC(10, 3),
    status         TEXT NOT NULL CHECK (status IN ('running', 'success', 'skipped_unchanged', 'failed')),
    error_message  TEXT
);
CREATE INDEX IF NOT EXISTS ix_ingestion_audit_source ON audit.ingestion_file_audit (source_name, file_checksum, status);

CREATE TABLE IF NOT EXISTS audit.quarantine_records (
    source_name        TEXT NOT NULL,
    file_checksum      TEXT NOT NULL,
    source_row_number  BIGINT NOT NULL,
    reject_reason      TEXT NOT NULL,
    record             JSONB NOT NULL,
    run_id             TEXT NOT NULL,
    quarantined_at     TIMESTAMPTZ NOT NULL DEFAULT now(),
    PRIMARY KEY (source_name, file_checksum, source_row_number)
);

CREATE TABLE IF NOT EXISTS audit.dbt_results (
    invocation_id  TEXT NOT NULL,
    run_id         TEXT,
    command        TEXT NOT NULL,
    unique_id      TEXT NOT NULL,
    resource_type  TEXT NOT NULL,
    status         TEXT NOT NULL,
    failures       INTEGER,
    execution_time NUMERIC(10, 3),
    message        TEXT,
    generated_at   TIMESTAMPTZ NOT NULL,
    PRIMARY KEY (invocation_id, unique_id)
);
