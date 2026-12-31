BEGIN;

CREATE EXTENSION IF NOT EXISTS vector;

-- Store the latest version of each company.
CREATE TABLE IF NOT EXISTS companies (
    registration_number TEXT PRIMARY KEY,
    company_name TEXT,
    nature_of_business TEXT,
    industry TEXT,
    state TEXT,
    updated_at TIMESTAMPTZ NOT NULL,
    is_active BOOLEAN NOT NULL DEFAULT TRUE,
    embedding VECTOR(384),
    embedding_model TEXT,
    embedding_source TEXT,

    CHECK (registration_number ~ '^SYN-[0-9]{6}$'),

    CHECK (
        embedding_source IN (
            'description', 'industry', 'company_name'
        )
    ),

    CHECK (
        NOT is_active OR (
            company_name IS NOT NULL
            AND TRIM(company_name) <> ''
            AND embedding IS NOT NULL
            AND embedding_model IS NOT NULL
            AND embedding_source IS NOT NULL
        )
    ),

    CHECK (is_active OR embedding IS NULL)
);

-- Track messages we have conclusively handled.
CREATE TABLE IF NOT EXISTS processed_events (
    message_id TEXT PRIMARY KEY,
    registration_number TEXT
        REFERENCES companies(registration_number),
    status TEXT NOT NULL,
    processed_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),

    CHECK (status IN ('applied', 'stale', 'rejected')),

    CHECK (
        status = 'rejected'
        OR registration_number IS NOT NULL
    )
);

-- Preserve invalid messages for investigation.
CREATE TABLE IF NOT EXISTS rejected_events (
    message_id TEXT PRIMARY KEY
        REFERENCES processed_events(message_id),
    rejection_reason TEXT NOT NULL,
    raw_payload BYTEA NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_events_registration
    ON processed_events(registration_number);

COMMIT;