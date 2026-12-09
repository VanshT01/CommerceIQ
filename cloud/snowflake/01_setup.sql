-- CommerceIQ optional Snowflake setup (NOT executed by the project author: requires a Snowflake
-- account owner's approval because it creates billable resources). Run as ACCOUNTADMIN once.
-- Cost guardrails: X-Small warehouse, 60 s auto-suspend, initially suspended, resource monitor.

use role sysadmin;
create warehouse if not exists COMMERCEIQ_XS
  warehouse_size = 'XSMALL' auto_suspend = 60 auto_resume = true initially_suspended = true
  comment = 'CommerceIQ dbt transformations (portfolio project)';
create database if not exists COMMERCEIQ;
create schema if not exists COMMERCEIQ.RAW;
create schema if not exists COMMERCEIQ.STAGING;
create schema if not exists COMMERCEIQ.INTERMEDIATE;
create schema if not exists COMMERCEIQ.WAREHOUSE;
create schema if not exists COMMERCEIQ.ANALYTICS;

use role accountadmin;
create resource monitor if not exists COMMERCEIQ_MONITOR with credit_quota = 5
  triggers on 80 percent do notify on 100 percent do suspend;
alter warehouse COMMERCEIQ_XS set resource_monitor = COMMERCEIQ_MONITOR;

-- Least-privilege roles: a loader that can only write RAW, a transformer that reads RAW and owns
-- the modelled schemas, and a read-only reporter for BI tools.
use role securityadmin;
create role if not exists COMMERCEIQ_LOADER;
create role if not exists COMMERCEIQ_TRANSFORMER;
create role if not exists COMMERCEIQ_REPORTER;
grant role COMMERCEIQ_LOADER to role sysadmin;
grant role COMMERCEIQ_TRANSFORMER to role sysadmin;
grant role COMMERCEIQ_REPORTER to role sysadmin;

grant usage on warehouse COMMERCEIQ_XS to role COMMERCEIQ_LOADER;
grant usage on warehouse COMMERCEIQ_XS to role COMMERCEIQ_TRANSFORMER;
grant usage on warehouse COMMERCEIQ_XS to role COMMERCEIQ_REPORTER;
grant usage on database COMMERCEIQ to role COMMERCEIQ_LOADER;
grant usage on database COMMERCEIQ to role COMMERCEIQ_TRANSFORMER;
grant usage on database COMMERCEIQ to role COMMERCEIQ_REPORTER;

grant usage, create table, create stage, create file format on schema COMMERCEIQ.RAW to role COMMERCEIQ_LOADER;
grant usage on schema COMMERCEIQ.RAW to role COMMERCEIQ_TRANSFORMER;
grant select on all tables in schema COMMERCEIQ.RAW to role COMMERCEIQ_TRANSFORMER;
grant select on future tables in schema COMMERCEIQ.RAW to role COMMERCEIQ_TRANSFORMER;
grant usage, create table, create view on schema COMMERCEIQ.STAGING to role COMMERCEIQ_TRANSFORMER;
grant usage, create table, create view on schema COMMERCEIQ.INTERMEDIATE to role COMMERCEIQ_TRANSFORMER;
grant usage, create table, create view on schema COMMERCEIQ.WAREHOUSE to role COMMERCEIQ_TRANSFORMER;
grant usage, create table, create view on schema COMMERCEIQ.ANALYTICS to role COMMERCEIQ_TRANSFORMER;
grant usage on schema COMMERCEIQ.ANALYTICS to role COMMERCEIQ_REPORTER;
grant select on future tables in schema COMMERCEIQ.ANALYTICS to role COMMERCEIQ_REPORTER;

-- Service users (key-pair auth recommended; set RSA_PUBLIC_KEY out of band, never commit keys).
create user if not exists COMMERCEIQ_DBT default_role = COMMERCEIQ_TRANSFORMER default_warehouse = COMMERCEIQ_XS;
grant role COMMERCEIQ_TRANSFORMER to user COMMERCEIQ_DBT;
