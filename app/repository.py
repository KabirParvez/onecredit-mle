from pgvector import Vector

from app.embeddings import CompanyEmbedder
from app.events import InvalidEvent, parse_event


def process_message(
    conn,
    message_id: str,
    payload: bytes,
    embedder: CompanyEmbedder,
) -> str:

    with conn.transaction():

        # Claim the message ID within this transaction.
        claimed = conn.execute(
            """
            INSERT INTO processed_events (message_id, status)
            VALUES (%s, 'rejected')
            ON CONFLICT (message_id) DO NOTHING
            RETURNING message_id
            """,
            (message_id,),
        ).fetchone()

        if claimed is None:
            return "duplicate"

        # Validate incoming data.
        try:
            event = parse_event(payload)

        except InvalidEvent as exc:
            conn.execute(
                """
                INSERT INTO rejected_events (
                    message_id, rejection_reason, raw_payload
                )
                VALUES (%s, %s, %s)
                """,
                (message_id, str(exc), payload),
            )
            return "rejected"

        # Avoid embedding an event that is already outdated.
        existing = conn.execute(
            """
            SELECT updated_at
            FROM companies
            WHERE registration_number = %s
            """,
            (event.registration_number,),
        ).fetchone()

        if (
            existing is not None
            and existing["updated_at"] >= event.updated_at
        ):
            record_status(
                conn, message_id,
                event.registration_number, "stale"
            )
            return "stale"

        # Retain inactive companies as tombstones.
        if event.event_type == "company-struck-off":

            result = conn.execute(
                """
                INSERT INTO companies (
                    registration_number, updated_at, is_active
                )
                VALUES (%s, %s, FALSE)

                ON CONFLICT (registration_number)
                DO UPDATE SET
                    updated_at = EXCLUDED.updated_at,
                    is_active = FALSE,
                    embedding = NULL,
                    embedding_model = NULL,
                    embedding_source = NULL

                WHERE companies.updated_at < EXCLUDED.updated_at

                RETURNING registration_number
                """,
                (
                    event.registration_number,
                    event.updated_at,
                ),
            ).fetchone()

        else:
            data = event.data
            embedding = embedder.embed_company(data)

            result = conn.execute(
                """
                INSERT INTO companies (
                    registration_number,
                    company_name,
                    nature_of_business,
                    industry,
                    state,
                    updated_at,
                    is_active,
                    embedding,
                    embedding_model,
                    embedding_source
                )
                VALUES (
                    %s, %s, %s, %s, %s,
                    %s, TRUE, %s, %s, %s
                )

                ON CONFLICT (registration_number)
                DO UPDATE SET
                    company_name = EXCLUDED.company_name,
                    nature_of_business = EXCLUDED.nature_of_business,
                    industry = EXCLUDED.industry,
                    state = EXCLUDED.state,
                    updated_at = EXCLUDED.updated_at,
                    is_active = TRUE,
                    embedding = EXCLUDED.embedding,
                    embedding_model = EXCLUDED.embedding_model,
                    embedding_source = EXCLUDED.embedding_source

                WHERE companies.updated_at < EXCLUDED.updated_at

                RETURNING registration_number
                """,
                (
                    event.registration_number,
                    data.company_name,
                    data.nature_of_business,
                    data.industry,
                    data.state,
                    event.updated_at,
                    Vector(list(embedding.vector)),
                    embedding.model_name,
                    embedding.source,
                ),
            ).fetchone()

        status = "applied" if result else "stale"

        record_status(
            conn, message_id,
            event.registration_number, status
        )

        return status


def record_status(
    conn,
    message_id: str,
    registration_number: str,
    status: str,
) -> None:

    conn.execute(
        """
        UPDATE processed_events
        SET registration_number = %s,
            status = %s
        WHERE message_id = %s
        """,
        (registration_number, status, message_id),
    )
