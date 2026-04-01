"""
Kimball Dimensional Model — Snowflake DDL definitions.
Star schema for financial/enterprise data warehouse.
Tables: fact_transactions, dim_account (SCD2), dim_instrument (SCD2), dim_date, dim_org.
"""

# --- Staging layer ---
DDL_STAGING_TRANSACTIONS = """
CREATE OR REPLACE TABLE staging.stg_transactions (
    source_id           VARCHAR(100)    NOT NULL,
    account_nk          VARCHAR(50)     NOT NULL,
    instrument_nk       VARCHAR(50),
    transaction_date    DATE            NOT NULL,
    transaction_type    VARCHAR(20)     NOT NULL,
    quantity            DECIMAL(18, 6),
    price               DECIMAL(18, 6),
    notional_value      DECIMAL(18, 2),
    settlement_date     DATE,
    org_code            VARCHAR(20),
    source_system       VARCHAR(50)     DEFAULT 'UNKNOWN',
    load_ts             TIMESTAMP_NTZ   DEFAULT CURRENT_TIMESTAMP(),
    row_hash            VARCHAR(64)
);
"""

# --- Dimension tables (SCD Type 2) ---
DDL_DIM_ACCOUNT = """
CREATE TABLE IF NOT EXISTS warehouse.dim_account (
    account_sk          BIGINT          NOT NULL AUTOINCREMENT PRIMARY KEY,
    account_nk          VARCHAR(50)     NOT NULL,
    account_name        VARCHAR(200),
    account_type        VARCHAR(50),
    currency            CHAR(3),
    legal_entity        VARCHAR(100),
    client_segment      VARCHAR(50),
    -- SCD Type 2 tracking columns
    effective_from      DATE            NOT NULL,
    effective_to        DATE            NOT NULL DEFAULT '9999-12-31',
    is_current          BOOLEAN         DEFAULT TRUE,
    row_hash            VARCHAR(64)
);
"""

DDL_DIM_INSTRUMENT = """
CREATE TABLE IF NOT EXISTS warehouse.dim_instrument (
    instrument_sk       BIGINT          NOT NULL AUTOINCREMENT PRIMARY KEY,
    instrument_nk       VARCHAR(50)     NOT NULL,
    instrument_name     VARCHAR(200),
    asset_class         VARCHAR(50),
    currency            CHAR(3),
    isin                CHAR(12),
    sedol               CHAR(7),
    exchange            VARCHAR(50),
    -- SCD Type 2
    effective_from      DATE            NOT NULL,
    effective_to        DATE            NOT NULL DEFAULT '9999-12-31',
    is_current          BOOLEAN         DEFAULT TRUE,
    row_hash            VARCHAR(64)
);
"""

DDL_DIM_DATE = """
CREATE TABLE IF NOT EXISTS warehouse.dim_date (
    date_sk             INT             NOT NULL PRIMARY KEY,  -- YYYYMMDD
    full_date           DATE            NOT NULL,
    day_of_week         TINYINT,        -- 1=Monday
    day_name            VARCHAR(9),
    week_of_year        TINYINT,
    month_number        TINYINT,
    month_name          VARCHAR(9),
    quarter_number      TINYINT,
    year_number         SMALLINT,
    is_weekday          BOOLEAN,
    is_month_end        BOOLEAN,
    is_quarter_end      BOOLEAN,
    is_year_end         BOOLEAN,
    fiscal_quarter      VARCHAR(6)      -- e.g. 'FY26Q1'
);
"""

DDL_DIM_ORG = """
CREATE TABLE IF NOT EXISTS warehouse.dim_org (
    org_sk              BIGINT          NOT NULL AUTOINCREMENT PRIMARY KEY,
    org_code            VARCHAR(20)     NOT NULL,
    org_name            VARCHAR(200),
    org_type            VARCHAR(50),
    region              VARCHAR(50),
    country_code        CHAR(2),
    -- SCD Type 1 (org structure rarely needs history)
    row_hash            VARCHAR(64)
);
"""

# --- Fact table ---
DDL_FACT_TRANSACTIONS = """
CREATE TABLE IF NOT EXISTS warehouse.fact_transactions (
    transaction_sk      BIGINT          NOT NULL AUTOINCREMENT PRIMARY KEY,
    account_sk          BIGINT          NOT NULL REFERENCES warehouse.dim_account(account_sk),
    instrument_sk       BIGINT          REFERENCES warehouse.dim_instrument(instrument_sk),
    date_sk             INT             NOT NULL REFERENCES warehouse.dim_date(date_sk),
    org_sk              BIGINT          REFERENCES warehouse.dim_org(org_sk),
    -- Degenerate dimensions
    source_transaction_id VARCHAR(100),
    transaction_type    VARCHAR(20),
    -- Measures
    quantity            DECIMAL(18, 6),
    price               DECIMAL(18, 6),
    notional_value      DECIMAL(18, 2),
    -- Junk dimensions
    settlement_date_sk  INT,
    source_system       VARCHAR(50),
    -- Audit
    load_ts             TIMESTAMP_NTZ   DEFAULT CURRENT_TIMESTAMP()
);
"""

# --- RBAC DDL ---
DDL_RBAC = """
-- Role hierarchy for data warehouse access control
USE ROLE SECURITYADMIN;

-- Warehouse roles
CREATE ROLE IF NOT EXISTS DWH_ADMIN;
CREATE ROLE IF NOT EXISTS DWH_ENGINEER;
CREATE ROLE IF NOT EXISTS DWH_ANALYST;
CREATE ROLE IF NOT EXISTS DWH_READER;

-- Role hierarchy
GRANT ROLE DWH_ANALYST  TO ROLE DWH_ENGINEER;
GRANT ROLE DWH_ENGINEER TO ROLE DWH_ADMIN;
GRANT ROLE DWH_READER   TO ROLE DWH_ANALYST;

-- DWH_READER: SELECT on warehouse schema only
GRANT USAGE ON SCHEMA warehouse TO ROLE DWH_READER;
GRANT SELECT ON ALL TABLES IN SCHEMA warehouse TO ROLE DWH_READER;
GRANT SELECT ON FUTURE TABLES IN SCHEMA warehouse TO ROLE DWH_READER;

-- DWH_ANALYST: also access staging for troubleshooting
GRANT USAGE ON SCHEMA staging TO ROLE DWH_ANALYST;
GRANT SELECT ON ALL TABLES IN SCHEMA staging TO ROLE DWH_ANALYST;

-- DWH_ENGINEER: full DML on staging, warehouse
GRANT INSERT, UPDATE, DELETE ON ALL TABLES IN SCHEMA staging TO ROLE DWH_ENGINEER;
GRANT INSERT, UPDATE, DELETE ON ALL TABLES IN SCHEMA warehouse TO ROLE DWH_ENGINEER;

-- DWH_ADMIN: DDL rights
GRANT CREATE TABLE ON SCHEMA staging TO ROLE DWH_ADMIN;
GRANT CREATE TABLE ON SCHEMA warehouse TO ROLE DWH_ADMIN;
GRANT CREATE VIEW  ON SCHEMA warehouse TO ROLE DWH_ADMIN;
"""

ALL_DDL = [
    DDL_STAGING_TRANSACTIONS,
    DDL_DIM_ACCOUNT,
    DDL_DIM_INSTRUMENT,
    DDL_DIM_DATE,
    DDL_DIM_ORG,
    DDL_FACT_TRANSACTIONS,
]
