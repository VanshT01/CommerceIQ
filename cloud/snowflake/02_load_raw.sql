-- Load the validated Parquet exports into COMMERCEIQ.RAW (run as COMMERCEIQ_LOADER).
-- Files are first PUT from data/processed (or staged from S3 via a storage integration).
-- NOT executed by the project author.
use role COMMERCEIQ_LOADER;
use warehouse COMMERCEIQ_XS;
use schema COMMERCEIQ.RAW;

create file format if not exists parquet_ff type = parquet;
create stage if not exists olist_stage file_format = parquet_ff;

-- From a shell with SnowSQL:  PUT file://data/processed/*.parquet @olist_stage auto_compress=false;

-- One table per source, schema inferred from the Parquet files, then loaded idempotently:
-- COPY INTO skips files it has already loaded (load metadata is kept 64 days).
create table if not exists orders using template (
  select array_agg(object_construct(*)) from table(infer_schema(location => '@olist_stage/orders.parquet', file_format => 'parquet_ff')));
copy into orders from @olist_stage/orders.parquet file_format = (format_name = parquet_ff) match_by_column_name = case_insensitive;
-- Repeat for: customers, sellers, products, geolocation, order_items, payments, reviews, category_translation.
