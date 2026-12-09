# Optional cloud integrations

Neither integration is required. The default platform runs entirely on the local PostgreSQL
warehouse. **Neither has been executed against a real cloud account.** No AWS bucket or Snowflake
account was created, because that needs the owner's approval, credentials and spend.

| Integration | What exists | Verified how |
|---|---|---|
| AWS S3 (`cloud/s3_storage.py`) | Checksum-idempotent upload/download/verify of raw CSVs and Parquet exports, with SSE-S3 encryption | Unit tests using botocore `Stubber` (`tests/unit/test_s3_storage.py`) |
| Snowflake (`cloud/snowflake/*.sql`, dbt `snowflake` target) | Warehouse/role/resource-monitor setup, Parquet stage + `COPY INTO`, dbt profile | dbt macros are adapter-aware (constraint macros no-op off Postgres); SQL not run |

## Using S3
```bash
pip install -r requirements-cloud.txt
export COMMERCEIQ_S3_BUCKET=<your-bucket> AWS_PROFILE=<profile>
python -m cloud.s3_storage upload --what processed --dry-run
python -m cloud.s3_storage upload --what processed
```
Cost: S3 Standard storage for about 120 MB is a few cents per month. Delete the prefix when you are done.

## Using Snowflake
1. Run `cloud/snowflake/01_setup.sql` as ACCOUNTADMIN. It creates an X-Small warehouse with 60 s auto-suspend and a 5-credit resource monitor.
2. Stage and load the Parquet files with `02_load_raw.sql`.
3. Set the `SNOWFLAKE_*` variables (see `.env.example`), then run `dbt build --target snowflake`.

Some Postgres-specific SQL (for example `percentile_cont ... within group`, `::` casts, the `haversine_km` macro) is
written to be portable. Even so, a Snowflake run should be treated as unverified until it has actually been executed.
