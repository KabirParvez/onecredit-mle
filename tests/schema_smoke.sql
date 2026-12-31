BEGIN;

-- A valid company with a temporary test vector.
INSERT INTO companies (
    registration_number,
    company_name,
    updated_at,
    embedding,
    embedding_model,
    embedding_source
)
VALUES (
    'SYN-999999',
    'Test Cafe',
    NOW(),
    array_fill(0.1::real, ARRAY[384])::vector,
    'test-model',
    'description'
);

INSERT INTO processed_events (
    message_id, registration_number, status
)
VALUES (
    'test-message-1', 'SYN-999999', 'applied'
);

DO $$
BEGIN
    -- Test 1: Duplicate messages must fail.
    BEGIN
        INSERT INTO processed_events (
            message_id, registration_number, status
        )
        VALUES (
            'test-message-1', 'SYN-999999', 'applied'
        );

        RAISE EXCEPTION 'Duplicate message was accepted';
    EXCEPTION
        WHEN unique_violation THEN
            RAISE NOTICE 'PASS: Duplicate message blocked';
    END;

    -- Test 2: Nonexistent company references must fail.
    BEGIN
        INSERT INTO processed_events (
            message_id, registration_number, status
        )
        VALUES (
            'test-message-2', 'SYN-999998', 'applied'
        );

        RAISE EXCEPTION 'Invalid foreign key was accepted';
    EXCEPTION
        WHEN foreign_key_violation THEN
            RAISE NOTICE 'PASS: Invalid foreign key blocked';
    END;

    -- Test 3: Active companies require embeddings.
    BEGIN
        INSERT INTO companies (
            registration_number, company_name, updated_at
        )
        VALUES (
            'SYN-999997', 'Invalid Company', NOW()
        );

        RAISE EXCEPTION 'Missing embedding was accepted';
    EXCEPTION
        WHEN check_violation THEN
            RAISE NOTICE 'PASS: Missing embedding blocked';
    END;
END $$;

ROLLBACK;