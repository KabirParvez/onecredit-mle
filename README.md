# OneCredit — Company Recommendation System

A company recommendation backend built for the OneCredit
Machine Learning Engineer take-home assessment (2026.11).

The system consumes company registry events from RabbitMQ,
generates multilingual text embeddings, stores company data
in PostgreSQL with pgvector, and serves ranked recommendations
through a FastAPI service.

## Architecture

```mermaid
flowchart LR
    A[Registry feed] --> B[RabbitMQ]
    B --> C[Python consumer]
    C --> D[Validation and normalization]
    D --> E[Embedding model]
    E --> F[(PostgreSQL + pgvector)]
    G[FastAPI] --> F
    H[API client] --> G
```

## Technology stack

- Python 3.14 and uv
- RabbitMQ and aio-pika
- FastEmbed with multilingual MiniLM
- PostgreSQL 16 and pgvector
- Psycopg
- FastAPI and Uvicorn
- Docker Compose
- unittest and HTTPX

## Getting started

### Prerequisites

- Docker with Docker Compose
- uv
- just

### Initialize the application

From the repository root:

```bash
just setup
just up
just db-init
just publish
```

Start the consumer:

```bash
just consume
```

The consumer downloads the pretrained embedding model on its
first run and then processes the registry feed.

In a separate terminal, verify that ingestion has completed:

```bash
just queue-status
```

Both the ready and unacknowledged message counts should be zero.

Start the API in a separate terminal:

```bash
just serve
```

The API will be available at http://localhost:8001.
Interactive API documentation is at http://localhost:8001/docs.

### Configuration

The default local ports are:

| Service | Port |
|---|---:|
| PostgreSQL | 5432 |
| RabbitMQ | 5672 |
| RabbitMQ management | 15672 |
| FastAPI | 8001 |

If these ports are occupied, export alternative values before
starting the services:

```bash
export POSTGRES_PORT=5434
export RABBITMQ_PORT=5673
export RABBITMQ_UI_PORT=15673
export API_PORT=8001
```

Use the same environment variables in each terminal.

The application also supports `DATABASE_URL` and `RABBITMQ_URL`
for customized connection strings.

The default credentials are for the local assessment
environment only.

## API endpoints

| Method | Endpoint |
|---|---|
| GET | `/health` |
| GET | `/companies/{registration_number}` |
| GET | `/companies/{registration_number}/similar` |

The recommendation endpoint accepts a `limit` parameter
between 1 and 50, defaulting to 10.

Example:

```bash
curl "http://localhost:8001/companies/SYN-001550/similar?limit=5"
```

Recommendations include registration number, company name,
industry, state, cosine similarity score and embedding source.

## Testing

After starting the infrastructure, initializing the schema
and processing the complete feed:

```bash
just test
```

The test suite covers event parsing, normalization,
database integrity, duplicate processing, stale updates,
rollback, struck-off companies and API behaviour.

## Evaluation

```bash
just evaluate
```

Observed results on the supplied synthetic dataset:

| Metric | Result |
|---|---:|
| Total incoming messages | 2,518 |
| Unique companies retained | 2,000 |
| Active companies with embeddings | 1,992 |
| Inactive companies | 8 |
| Evaluated companies | 110 |
| Industry match@5 | 92.18% |
| Random industry-match baseline | 8.58% |
| Median in-process API latency | 18.05 ms |
| P95 in-process API latency | 22.72 ms |

Industry agreement is used as a proxy for recommendation
relevance, not ground-truth model accuracy. Latency was measured
locally under sequential requests.

## Stopping the application

Stop the consumer and API using Ctrl+C.

To remove the local Docker services and their stored data:

```bash
just down
```

Warning: this deletes the assessment's local database and queue
data. The original feed can be published again after setup.

## Further reading

- [Design decisions and limitations](DESIGN.md)
- [Original assessment instructions](ASSESSMENT.md)