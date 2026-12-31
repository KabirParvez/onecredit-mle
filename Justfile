set shell := ["bash", "-euo", "pipefail", "-c"]

default: setup

# Install the producer's dependencies.
setup:
    uv sync --locked

# Start Postgres (with pgvector) and RabbitMQ, and wait until both are healthy.
up:
    docker compose up -d --wait

# Stop everything and delete the volumes.
down:
    docker compose down -v

# Replay the registry feed onto the company-events queue.
publish:
    uv run python -m producer.publish
# Initialize the application database.
db-init:
    docker compose exec -T postgres psql -U postgres -d companies -v ON_ERROR_STOP=1 < migrations/001_initial_schema.sql

# Start the company event consumer.
consume:
    uv run python -m app.consumer

# Start the recommendation API.
serve:
    uv run uvicorn app.api:app --host 127.0.0.1 --port "${API_PORT:-8001}"

# Inspect the registry queue.
queue-status:
    docker compose exec -T rabbitmq rabbitmqctl list_queues name messages_ready messages_unacknowledged durable

# Run database integrity and Python integration tests.
test:
    docker compose exec -T postgres psql -U postgres -d companies -v ON_ERROR_STOP=1 < tests/schema_smoke.sql
    uv run python -m unittest discover -s tests -v

# Evaluate recommendation quality and latency.
evaluate:
    uv run python -m scripts.evaluate