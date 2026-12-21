-- Migration 001 (DOWN): Rollback Caliber Auth, Tenancy & Audit Schema
-- Destructive rollback: drops private multi-tenant tables in reverse FK order.

DROP TABLE IF EXISTS audit_logs;
DROP TABLE IF EXISTS user_experiments;
DROP TABLE IF EXISTS user_datasets;
DROP TABLE IF EXISTS one_time_tokens;
DROP TABLE IF EXISTS sessions;
DROP TABLE IF EXISTS users;
