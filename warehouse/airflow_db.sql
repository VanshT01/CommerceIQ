-- Separate metadata database for Airflow (keeps orchestration state out of the analytics DB).
CREATE ROLE airflow LOGIN PASSWORD 'airflow';
CREATE DATABASE airflow OWNER airflow;
