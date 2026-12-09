{#-
  Physical constraints for warehouse tables, applied as post-hooks (indexes use dbt-postgres'
  native `indexes` config instead).

  * Guards look constraints up by the table's OID (conrelid), not by name. dbt rebuilds a table by
    renaming the old one to a backup before dropping it, so a by-name lookup would wrongly see the
    backup's constraint.
  * Primary keys are auto-named by PostgreSQL, avoiding index-name collisions with that backup.
  * Foreign keys are DEFERRABLE INITIALLY DEFERRED so an incremental delete+insert of a parent fact
    (fact_orders) inside one transaction does not break child references (fact_payments ->
    fact_orders); integrity is checked at commit.
  * All statements are idempotent (safe for incremental models) and are no-ops on non-Postgres
    adapters such as Snowflake, where constraints are informational only.
-#}

{% macro primary_key(columns) -%}
{%- if target.type == 'postgres' -%}
{%- set cols = columns if columns is not string else [columns] -%}
DO $$
BEGIN
  IF NOT EXISTS (SELECT 1 FROM pg_constraint WHERE conrelid = '{{ this }}'::regclass AND contype = 'p') THEN
    SET CONSTRAINTS ALL IMMEDIATE;
    ALTER TABLE {{ this }} ADD PRIMARY KEY ({{ cols | join(', ') }});
  END IF;
END $$
{%- else -%}select 1{%- endif -%}
{%- endmacro %}

{% macro _named_constraint(name, ddl) -%}
DO $$
BEGIN
  IF NOT EXISTS (SELECT 1 FROM pg_constraint WHERE conrelid = '{{ this }}'::regclass AND conname = '{{ name }}') THEN
    -- fire pending deferred FK checks from this transaction's delete+insert before altering
    SET CONSTRAINTS ALL IMMEDIATE;
    ALTER TABLE {{ this }} ADD CONSTRAINT {{ name }} {{ ddl }};
  END IF;
END $$
{%- endmacro %}

{% macro foreign_key(column, ref_relation, ref_column) -%}
{%- if target.type == 'postgres' -%}
{{ _named_constraint('fk_' ~ column, 'FOREIGN KEY (' ~ column ~ ') REFERENCES ' ~ ref_relation ~ ' (' ~ ref_column ~ ') DEFERRABLE INITIALLY DEFERRED') }}
{%- else -%}select 1{%- endif -%}
{%- endmacro %}

{% macro check_constraint(name, expression) -%}
{%- if target.type == 'postgres' -%}
{{ _named_constraint('ck_' ~ name, 'CHECK (' ~ expression ~ ')') }}
{%- else -%}select 1{%- endif -%}
{%- endmacro %}
