-- Run once when the development PostgreSQL container is first created (docker-compose.dev.yml):
-- a second database for the tests, which empty it on every run.
CREATE DATABASE sayeq_test OWNER sayeq;
