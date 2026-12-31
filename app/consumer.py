import asyncio
import hashlib
import logging
import os
from collections import Counter

import aio_pika
import psycopg

from app.database import connect
from app.embeddings import CompanyEmbedder
from app.repository import process_message


QUEUE_NAME = "company-events"

logger = logging.getLogger(__name__)


def get_rabbitmq_url() -> str:
    port = os.getenv("RABBITMQ_PORT", "5672")

    return os.getenv(
        "RABBITMQ_URL",
        f"amqp://guest:guest@localhost:{port}/",
    )


def handle_message(
    message_id: str,
    payload: bytes,
    embedder: CompanyEmbedder,
) -> str:

    with connect() as conn:
        return process_message(
            conn, message_id, payload, embedder
        )


async def process_with_retry(
    message_id: str,
    payload: bytes,
    embedder: CompanyEmbedder,
) -> str:

    for attempt in range(3):
        try:
            return await asyncio.to_thread(
                handle_message,
                message_id,
                payload,
                embedder,
            )

        except psycopg.OperationalError:
            if attempt == 2:
                raise

            delay = 2 ** attempt

            logger.warning(
                "Database unavailable. Retrying in %s seconds.",
                delay,
            )

            await asyncio.sleep(delay)


async def main():
    logger.info("Loading embedding model")

    embedder = await asyncio.to_thread(CompanyEmbedder)

    counters = Counter()

    connection = await aio_pika.connect_robust(
        get_rabbitmq_url()
    )

    try:
        async with connection:

            channel = await connection.channel()

            await channel.set_qos(prefetch_count=1)

            queue = await channel.declare_queue(
                QUEUE_NAME,
                durable=True,
            )

            logger.info("Listening on queue: %s", QUEUE_NAME)

            async with queue.iterator() as iterator:

                async for message in iterator:

                    message_id = (
                        message.message_id
                        or hashlib.sha256(message.body).hexdigest()
                    )

                    try:
                        status = await process_with_retry(
                            message_id,
                            message.body,
                            embedder,
                        )

                    except Exception:
                        logger.exception(
                            "Processing failed for %s",
                            message_id,
                        )

                        await message.nack(requeue=True)
                        raise

                    # Acknowledge only after the database commit.
                    await message.ack()

                    counters[status] += 1

                    total = sum(counters.values())

                    if total % 100 == 0:
                        logger.info(
                            "Processed %s messages: %s",
                            total,
                            dict(counters),
                        )

    finally:
        logger.info("Final processing totals: %s", dict(counters))


if __name__ == "__main__":
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s %(levelname)s %(message)s",
    )

    try:
        asyncio.run(main())

    except KeyboardInterrupt:
        logger.info("Consumer stopped")