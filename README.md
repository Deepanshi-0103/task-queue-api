# Task Queue API

> A production-ready distributed task queue system — submit long-running jobs via REST, let workers handle them asynchronously, and poll for results.

Built with **FastAPI · Celery · Redis · PostgreSQL** · Python 3.12

---

## Table of Contents

- [What This Does](#what-this-does)
- [System Architecture](#system-architecture)
- [Job Lifecycle](#job-lifecycle)
- [Request Flow](#request-flow)
- [Task Types](#task-types)
- [API Reference](#api-reference)
- [Quick Start](#quick-start)
- [Project Structure](#project-structure)
- [Testing](#testing)
- [Database Schema](#database-schema)
- [Monitoring](#monitoring)
- [Security](#security)
- [Deployment](#deployment)
- [Production Checklist](#production-checklist)

---

## What This Does

Most APIs process requests synchronously — the client waits for the server to finish before getting a response. This breaks down for tasks that take seconds or minutes (resizing images, exporting large CSVs, calling slow webhooks).

This API solves that with a **task queue pattern**:

1. Client submits a job → gets back a job ID immediately
2. A background Celery worker picks up and executes the job
3. Client polls the job ID to check status and retrieve results

```
Without task queue:  Client ──── waits 30s ──── gets response
With task queue:     Client ── gets ID in <100ms ──▶ polls later
```

---

## System Architecture

```mermaid
graph TB
    Client(["👤 Client"])

    subgraph API["FastAPI Server (port 8000)"]
        Auth["🔑 Auth Middleware\n(API Key)"]
        RL["🚦 Rate Limiter\n(sliding window)"]
        Jobs["📋 Jobs Router\n/api/v1/jobs"]
        Health["❤️ Health Router\n/health"]
    end

    subgraph Queue["Message Queue"]
        Redis[("🔴 Redis\nBroker + Result Backend\n+ Rate Limit Store")]
    end

    subgraph Workers["Background Workers"]
        W1["⚙️ Celery Worker\nimage_resize"]
        W2["⚙️ Celery Worker\ncsv_export"]
        W3["⚙️ Celery Worker\nwebhook_call"]
    end

    subgraph Storage["Persistent Storage"]
        PG[("🐘 PostgreSQL\nUsers + Jobs")]
    end

    Monitor["🌸 Flower UI\n(port 5555)"]
    Metrics["📊 Prometheus\n/metrics"]

    Client -->|"POST /api/v1/jobs\nX-API-Key header"| Auth
    Auth --> RL
    RL --> Jobs
    Client -->|"GET /health"| Health
    Health --> PG
    Health --> Redis

    Jobs -->|"Save job record"| PG
    Jobs -->|"Enqueue task"| Redis

    Redis -->|"Dequeue task"| W1
    Redis -->|"Dequeue task"| W2
    Redis -->|"Dequeue task"| W3

    W1 -->|"Store result"| Redis
    W2 -->|"Store result"| Redis
    W3 -->|"Store result"| Redis

    Jobs -->|"Poll task result"| Redis
    Jobs -->|"Update job status"| PG

    Workers -.->|"Worker stats"| Monitor
    API -.->|"Request metrics"| Metrics
```

---

## Job Lifecycle

Every job moves through these states:

```mermaid
stateDiagram-v2
    [*] --> PENDING : POST /api/v1/jobs\n(job created, task enqueued)

    PENDING --> PROCESSING : Celery worker\npicks up the task

    PROCESSING --> COMPLETED : Task finishes\nsuccessfully

    PROCESSING --> FAILED : Unrecoverable\nerror after retries

    PROCESSING --> CANCELLED : Client calls\nDELETE /api/v1/jobs/{id}

    PENDING --> CANCELLED : Client cancels\nbefore worker picks up

    COMPLETED --> [*]
    FAILED --> [*]
    CANCELLED --> [*]
```

| Status | Meaning |
|---|---|
| `pending` | Job saved to DB, task waiting in Redis queue |
| `processing` | A Celery worker has picked up the task |
| `completed` | Task finished — `result` field is populated |
| `failed` | Task threw an error after all retries — `error_message` is populated |
| `cancelled` | Revoked by client before or during processing |

---

## Request Flow

### Submitting a Job

```mermaid
sequenceDiagram
    participant C as Client
    participant API as FastAPI
    participant DB as PostgreSQL
    participant R as Redis
    participant W as Celery Worker

    C->>API: POST /api/v1/jobs\nX-API-Key: <key>
    API->>DB: SELECT user WHERE api_key = ?
    DB-->>API: user record

    API->>R: INCR rate_limit:<user_id>
    R-->>API: current count

    alt Rate limit exceeded
        API-->>C: 429 Too Many Requests
    else Within limit
        API->>R: LPUSH celery queue (task payload)
        R-->>API: task_id
        API->>DB: INSERT INTO jobs (task_id, status=pending, ...)
        DB-->>API: job record
        API-->>C: 201 Created { id, status: "pending" }

        W->>R: BRPOP celery queue
        R-->>W: task payload
        W->>W: execute task logic
        W->>R: SET celery-task-result:<task_id>
    end
```

### Polling Job Status

```mermaid
sequenceDiagram
    participant C as Client
    participant API as FastAPI
    participant DB as PostgreSQL
    participant R as Redis

    C->>API: GET /api/v1/jobs/{id}\nX-API-Key: <key>
    API->>DB: SELECT job WHERE id=? AND user_id=?
    DB-->>API: job record

    API->>R: GET celery-task-result:<task_id>
    R-->>API: task state + result

    alt Status changed
        API->>DB: UPDATE jobs SET status=?, result=?
    end

    API-->>C: 200 OK { id, status, result, ... }
```

---

## Task Types

### `image_resize`

Downloads an image from a URL, resizes it using Pillow, and returns metadata.

```json
{
  "task_type": "image_resize",
  "payload": {
    "image_url": "https://example.com/photo.jpg",
    "width": 800,
    "height": 600
  }
}
```

**Result:**
```json
{
  "success": true,
  "original_size": [1920, 1080],
  "new_size": [800, 600],
  "format": "JPEG",
  "output_size_bytes": 48200,
  "message": "Image resized from (1920, 1080) to 800x600"
}
```

---

### `csv_export`

Converts a list of JSON objects into CSV format and returns statistics.

```json
{
  "task_type": "csv_export",
  "payload": {
    "data": [
      { "name": "Alice", "age": 30 },
      { "name": "Bob",   "age": 25 }
    ],
    "filename": "users.csv"
  }
}
```

**Result:**
```json
{
  "success": true,
  "filename": "users.csv",
  "row_count": 2,
  "column_count": 2,
  "size_bytes": 34,
  "message": "CSV exported with 2 rows"
}
```

---

### `webhook_call`

Makes an HTTP request to any URL and returns the response.

```json
{
  "task_type": "webhook_call",
  "payload": {
    "url": "https://webhook.site/your-id",
    "method": "POST",
    "headers": { "X-Source": "task-queue" },
    "body": { "event": "job_done" }
  }
}
```

**Result:**
```json
{
  "success": true,
  "status_code": 200,
  "response_body": "...",
  "message": "Webhook called successfully: 200"
}
```

---

### Retry Behaviour

`image_resize` and `webhook_call` both auto-retry on HTTP errors:

```mermaid
flowchart LR
    A[Task starts] --> B{HTTP error?}
    B -- No --> C[✅ Return result]
    B -- Yes --> D{Retry count\n< 3?}
    D -- Yes --> E[Wait 60s] --> A
    D -- No --> F[❌ Mark FAILED]
```

---

## API Reference

All endpoints except `/health*` require the `X-API-Key` header.

| Method | Endpoint | Description |
|---|---|---|
| `GET` | `/health` | Full health check — DB + Redis connectivity |
| `GET` | `/health/ready` | Readiness probe (Kubernetes) |
| `GET` | `/health/live` | Liveness probe (Kubernetes) |
| `POST` | `/api/v1/jobs` | Submit a new job |
| `GET` | `/api/v1/jobs` | List your jobs (paginated) |
| `GET` | `/api/v1/jobs/{id}` | Get job status and result |
| `DELETE` | `/api/v1/jobs/{id}` | Cancel a pending/processing job |

### Query Parameters — `GET /api/v1/jobs`

| Param | Type | Default | Description |
|---|---|---|---|
| `page` | int | 1 | Page number |
| `page_size` | int | 10 | Items per page (max 100) |
| `status_filter` | string | — | Filter by status (`pending`, `completed`, etc.) |

### Response Shape — Job Object

```json
{
  "id": 42,
  "task_type": "csv_export",
  "status": "completed",
  "payload": { "data": [...], "filename": "out.csv" },
  "result": { "success": true, "row_count": 100 },
  "error_message": null,
  "created_at": "2024-01-15T10:00:00Z",
  "started_at": "2024-01-15T10:00:01Z",
  "completed_at": "2024-01-15T10:00:02Z"
}
```

---

## Quick Start

### Option 1 — Docker (recommended)

```bash
# 1. Clone and configure
git clone <your-repo-url>
cd task-queue-api
cp .env.example .env

# 2. Start all services (API + Worker + DB + Redis + Flower)
docker-compose up -d

# 3. Verify everything is running
docker-compose ps

# 4. Create an API user
docker-compose exec api python scripts/create_user.py

# 5. Copy the API key and test
export API_KEY="paste-key-here"
curl http://localhost:8000/health
```

### Option 2 — Local Development

```bash
# 1. Create virtual environment
python -m venv venv
source venv/bin/activate      # Windows: venv\Scripts\activate
pip install -r requirements.txt

# 2. Start backing services only
cp .env.example .env
docker-compose up -d db redis

# 3. Run migrations and create a user
alembic upgrade head
python scripts/create_user.py

# 4. Terminal 1 — API server
uvicorn app.main:app --reload

# 5. Terminal 2 — Celery worker
celery -A app.core.celery_app worker --loglevel=info
```

### Access Points

| Service | URL |
|---|---|
| API | http://localhost:8000 |
| Interactive docs (Swagger) | http://localhost:8000/docs |
| Celery Flower monitor | http://localhost:5555 |
| Prometheus metrics | http://localhost:8000/metrics |

---

## Project Structure

```
task-queue-api/
│
├── app/
│   ├── main.py               # FastAPI app, router registration, middleware
│   │
│   ├── api/
│   │   ├── health.py         # /health, /health/ready, /health/live
│   │   └── jobs.py           # CRUD for jobs + status polling from Celery
│   │
│   ├── core/
│   │   ├── config.py         # Settings loaded from .env via Pydantic
│   │   ├── auth.py           # API key extraction and user lookup
│   │   ├── rate_limiter.py   # Redis sliding-window rate limiting
│   │   ├── database.py       # Async SQLAlchemy engine + session factory
│   │   ├── redis.py          # Async Redis connection helper
│   │   └── celery_app.py     # Celery app instance and configuration
│   │
│   ├── models/
│   │   ├── user.py           # User table (id, api_key, rate_limit_tier)
│   │   └── job.py            # Job table + JobStatus/JobType enums
│   │
│   ├── schemas/
│   │   └── job.py            # Pydantic request/response schemas
│   │
│   ├── tasks/
│   │   └── tasks.py          # Celery task definitions (image, csv, webhook)
│   │
│   └── tests/
│       ├── conftest.py       # Fixtures: in-memory SQLite DB, test client, test user
│       ├── test_health.py    # Health endpoint tests
│       ├── test_jobs.py      # Job CRUD + auth + pagination tests
│       └── test_tasks.py     # Task logic unit tests
│
├── alembic/                  # Database migration scripts
├── scripts/
│   └── create_user.py        # CLI helper to create API users
├── .github/workflows/
│   ├── ci.yml                # Test + lint on every push
│   └── docker-publish.yml    # Build and push Docker image on release
│
├── docker-compose.yml        # All services: api, worker, db, redis, flower
├── Dockerfile
├── requirements.txt
├── pytest.ini
├── pyproject.toml            # Ruff + Black + mypy config
├── Makefile                  # Shorthand commands (make test, make lint, ...)
└── alembic.ini
```

---

## Testing

Tests use an **in-memory SQLite database** and mock the Celery broker — no running services needed.

```bash
# Run all tests with coverage
pytest

# Run a specific file
pytest app/tests/test_jobs.py -v

# Run with coverage report in terminal
pytest --cov=app --cov-report=term-missing
```

**Current coverage: 81%** (required minimum: 70%)

| File | Coverage |
|---|---|
| `app/core/config.py` | 100% |
| `app/models/job.py` | 100% |
| `app/models/user.py` | 100% |
| `app/core/celery_app.py` | 100% |
| `app/core/rate_limiter.py` | 93% |
| `app/api/health.py` | 86% |
| `app/api/jobs.py` | 45% |

---

## Database Schema

```mermaid
erDiagram
    USERS {
        int id PK
        varchar api_key UK
        int rate_limit_tier
    }

    JOBS {
        int id PK
        int user_id FK
        varchar task_id UK
        enum task_type
        enum status
        jsonb payload
        jsonb result
        text error_message
        timestamp created_at
        timestamp started_at
        timestamp completed_at
    }

    USERS ||--o{ JOBS : "owns"
```

**Indexes:** `users.api_key`, `jobs.user_id`, `jobs.status`, `jobs.task_id`, `jobs.created_at`

---

## Monitoring

### Health Check

```bash
curl http://localhost:8000/health
# {"status":"healthy","database":"connected","redis":"connected"}
```

### Flower — Celery Task Monitor

Flower at **http://localhost:5555** shows:
- Active workers and their concurrency
- Tasks currently running / queued / completed / failed
- Per-task execution time and retry history
- Manual task retry UI

### Prometheus Metrics

Exposed at **http://localhost:8000/metrics** — integrates with any Prometheus + Grafana setup.

---

## Security

```mermaid
flowchart TD
    Request["Incoming Request"] --> H{"Has\nX-API-Key?"}
    H -- No --> U1["401 Unauthorized\nMissing API key"]
    H -- Yes --> DB{"Key exists\nin DB?"}
    DB -- No --> U2["401 Unauthorized\nInvalid API key"]
    DB -- Yes --> RL{"Within\nrate limit?"}
    RL -- No --> U3["429 Too Many Requests"]
    RL -- Yes --> Handler["Route Handler\n(validated by Pydantic)"]
    Handler --> Resp["Response"]
```

| Layer | Mechanism |
|---|---|
| **Authentication** | API key in `X-API-Key` header, stored in DB |
| **Rate limiting** | Redis sliding-window counter, per-user tier |
| **Input validation** | Pydantic schemas on all request bodies |
| **SQL injection** | Prevented by SQLAlchemy ORM (no raw SQL) |
| **Secrets** | All credentials in environment variables only |

---

## Deployment

### Environment Variables

```env
# Required
DATABASE_URL=postgresql+asyncpg://user:pass@host:5432/db
REDIS_URL=redis://host:6379/0
SECRET_KEY=change-this-in-production

# Optional
DEBUG=False
RATE_LIMIT_PER_MINUTE=60
API_TITLE="Task Queue API"
API_VERSION="1.0.0"
```

### Scaling

The API and workers are stateless — scale them independently:

```
                     ┌─────────────────────────────┐
                     │        Load Balancer         │
                     └──────┬──────────┬────────────┘
                            │          │
                     ┌──────▼──┐  ┌────▼────┐
                     │ API (1) │  │ API (2) │   ← scale horizontally
                     └──────┬──┘  └────┬────┘
                            └────┬─────┘
                                 │
                    ┌────────────▼──────────────┐
                    │          Redis             │
                    └────────────┬──────────────┘
                 ┌───────────────┼───────────────┐
           ┌─────▼──┐     ┌──────▼─┐     ┌──────▼─┐
           │Worker 1│     │Worker 2│     │Worker 3│  ← scale horizontally
           └────────┘     └────────┘     └────────┘
```

### Database Migrations

```bash
# Apply all pending migrations
alembic upgrade head

# Create a new migration after model changes
alembic revision --autogenerate -m "add email to users"

# Roll back one step
alembic downgrade -1
```

---

## Production Checklist

- [ ] Set a strong `SECRET_KEY` (not the example value)
- [ ] Set `DEBUG=False`
- [ ] Use a managed PostgreSQL instance with daily backups
- [ ] Enable HTTPS/TLS at the load balancer or proxy layer
- [ ] Set `RATE_LIMIT_PER_MINUTE` appropriate for your traffic
- [ ] Configure CORS origins in `app/main.py`
- [ ] Set up log aggregation (Datadog, CloudWatch, etc.)
- [ ] Configure Prometheus + Grafana alerting
- [ ] Scan Docker image for vulnerabilities in CI
- [ ] Store secrets in a vault (AWS Secrets Manager, etc.) — not in `.env` files

---

## Code Quality

```bash
# Lint
ruff check app/

# Format
black app/

# Type check
mypy app/ --ignore-missing-imports

# All at once
make lint
```

---

## Tech Stack

| Component | Technology | Purpose |
|---|---|---|
| API framework | FastAPI | Async REST endpoints, automatic OpenAPI docs |
| Task queue | Celery | Distributed background job execution |
| Message broker | Redis | Celery task queue + result backend |
| Rate limiting | Redis | Sliding-window counter per user |
| Database | PostgreSQL | Persistent job + user storage |
| ORM | SQLAlchemy 2.0 (async) | Database access with connection pooling |
| Migrations | Alembic | Schema version control |
| Validation | Pydantic v2 | Request/response schemas |
| Testing | pytest + pytest-asyncio | Unit + integration tests with SQLite |
| Containerisation | Docker + Compose | Reproducible local and production environments |
| CI/CD | GitHub Actions | Test, lint, and publish on push |
| Monitoring | Flower + Prometheus | Task and request observability |

---

## License

MIT — see [LICENSE](LICENSE)
