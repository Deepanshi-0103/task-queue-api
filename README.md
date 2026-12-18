# Task Queue API

A distributed task queue system built with **FastAPI · Celery · Redis · PostgreSQL**.  
Submit long-running jobs via REST, let workers handle them in the background, and poll for results.

---

## Table of Contents

- [How It Works](#how-it-works)
- [Task Types](#task-types)
- [API Reference](#api-reference)
- [Quick Start](#quick-start)
- [Project Structure](#project-structure)
- [Tech Stack](#tech-stack)

---

## How It Works

Normal APIs are synchronous — the client sends a request and waits for the server to finish. This fails for slow tasks like image processing, CSV exports, or external webhook calls that can take seconds or minutes.

This project uses an **async task queue pattern** to solve that:

1. The client sends a `POST /api/v1/jobs` request with the task details.
2. The API saves the job to the database, pushes the task onto a Redis queue, and immediately returns a job ID.
3. A Celery worker running in the background picks up the task and executes it.
4. The client polls `GET /api/v1/jobs/{id}` to check status and retrieve the result when done.

**Components and their roles:**

- **FastAPI** — handles HTTP requests, authentication, rate limiting, and job management.
- **Redis** — acts as the message broker (holds the task queue) and result backend (stores task outcomes).
- **Celery** — the worker that runs tasks asynchronously. Multiple workers can run in parallel.
- **PostgreSQL** — persistent storage for users and job records.

**Job states:**

| Status | Meaning |
|---|---|
| `pending` | Job saved, task waiting in the Redis queue |
| `processing` | A Celery worker has picked it up |
| `completed` | Done — `result` field is populated |
| `failed` | Errored after all retries — `error_message` is populated |
| `cancelled` | Revoked by the client |

**Authentication & rate limiting:**  
Every request (except `/health`) requires an `X-API-Key` header. Keys are stored in the database and validated on each request. Rate limits are enforced per user using a Redis sliding-window counter.

**Retries:**  
`image_resize` and `webhook_call` tasks auto-retry up to 3 times on HTTP errors, with a 60-second wait between attempts. After 3 failures the job is marked `failed`.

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

Result: `{ "success": true, "original_size": [1920, 1080], "new_size": [800, 600], "format": "JPEG" }`

---

### `csv_export`

Converts a list of JSON objects into CSV and returns statistics.

```json
{
  "task_type": "csv_export",
  "payload": {
    "data": [{ "name": "Alice", "age": 30 }, { "name": "Bob", "age": 25 }],
    "filename": "users.csv"
  }
}
```

Result: `{ "success": true, "filename": "users.csv", "row_count": 2, "size_bytes": 34 }`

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

Result: `{ "success": true, "status_code": 200, "response_body": "..." }`

---

## API Reference

All endpoints except `/health*` require the `X-API-Key` header.

| Method | Endpoint | Description |
|---|---|---|
| `GET` | `/health` | Full health check — DB + Redis |
| `GET` | `/health/ready` | Readiness probe |
| `GET` | `/health/live` | Liveness probe |
| `POST` | `/api/v1/jobs` | Submit a new job |
| `GET` | `/api/v1/jobs` | List your jobs (paginated) |
| `GET` | `/api/v1/jobs/{id}` | Get job status and result |
| `DELETE` | `/api/v1/jobs/{id}` | Cancel a job |

`GET /api/v1/jobs` supports `page`, `page_size` (max 100), and `status_filter` query params.

**Job object shape:**

```json
{
  "id": 42,
  "task_type": "csv_export",
  "status": "completed",
  "payload": { "filename": "out.csv" },
  "result": { "success": true, "row_count": 100 },
  "error_message": null,
  "created_at": "2024-01-15T10:00:00Z",
  "completed_at": "2024-01-15T10:00:02Z"
}
```

---

## Quick Start

### Option 1 — Docker (recommended)

```bash
git clone <your-repo-url> && cd task-queue-api
cp .env.example .env
docker-compose up -d
docker-compose exec api python scripts/create_user.py

export API_KEY="paste-key-here"
curl http://localhost:8000/health
```

### Option 2 — Local Development

```bash
python -m venv venv && source venv/bin/activate   # Windows: venv\Scripts\activate
pip install -r requirements.txt
cp .env.example .env

docker-compose up -d db redis    # backing services only
alembic upgrade head
python scripts/create_user.py

# Terminal 1
uvicorn app.main:app --reload

# Terminal 2
celery -A app.core.celery_app worker --loglevel=info
```

**Service URLs:**

| Service | URL |
|---|---|
| API | http://localhost:8000 |
| Swagger docs | http://localhost:8000/docs |
| Flower monitor | http://localhost:5555 |
| Prometheus metrics | http://localhost:8000/metrics |

**Required environment variables:**

```env
DATABASE_URL=postgresql+asyncpg://user:pass@host:5432/db
REDIS_URL=redis://host:6379/0
SECRET_KEY=change-this-in-production
```

---

## Project Structure

```
task-queue-api/
├── app/
│   ├── main.py               # FastAPI app, middleware setup
│   ├── api/
│   │   ├── health.py         # Health check endpoints
│   │   └── jobs.py           # Job CRUD + status polling
│   ├── core/
│   │   ├── auth.py           # API key validation
│   │   ├── rate_limiter.py   # Redis sliding-window limiter
│   │   ├── database.py       # Async SQLAlchemy setup
│   │   ├── redis.py          # Redis connection helper
│   │   └── celery_app.py     # Celery configuration
│   ├── models/
│   │   ├── user.py           # User table
│   │   └── job.py            # Job table + status enums
│   ├── schemas/job.py        # Pydantic request/response schemas
│   ├── tasks/tasks.py        # Celery task definitions
│   └── tests/                # pytest suite (81% coverage)
├── alembic/                  # DB migrations
├── scripts/create_user.py    # CLI to create API users
├── docker-compose.yml
├── Dockerfile
└── Makefile                  # make test, make lint, etc.
```

**Running tests** (no running services needed — uses in-memory SQLite):

```bash
pytest
pytest --cov=app --cov-report=term-missing
```

---

## Tech Stack

| Component | Technology |
|---|---|
| API | FastAPI |
| Task queue | Celery |
| Broker & cache | Redis |
| Database | PostgreSQL + SQLAlchemy 2.0 (async) |
| Migrations | Alembic |
| Validation | Pydantic v2 |
| Testing | pytest + pytest-asyncio |
| Containers | Docker + Compose |
| CI/CD | GitHub Actions |
| Monitoring | Flower + Prometheus |

---

## License

MIT — see [LICENSE](LICENSE)
