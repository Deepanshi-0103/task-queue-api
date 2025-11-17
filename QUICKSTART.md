# Quick Start Guide

Get the Task Queue API up and running in 5 minutes.

## Prerequisites

- Docker and Docker Compose installed
- OR Python 3.11+ with PostgreSQL and Redis

## Option 1: Docker (Easiest)

```bash
# 1. Start all services
docker-compose up -d

# 2. Check services are running
docker-compose ps

# 3. Create an API user
docker-compose exec api python scripts/create_user.py

# 4. Copy the API key from the output and test
export API_KEY="your-api-key-here"

curl -X POST http://localhost:8000/api/v1/jobs \
  -H "X-API-Key: $API_KEY" \
  -H "Content-Type: application/json" \
  -d '{
    "task_type": "csv_export",
    "payload": {
      "data": [{"name": "Alice", "age": 30}],
      "filename": "test.csv"
    }
  }'

# 5. Get the job ID from response and check status
curl http://localhost:8000/api/v1/jobs/1 -H "X-API-Key: $API_KEY"
```

## Option 2: Local Development

```bash
# 1. Create virtual environment
python -m venv venv
source venv/bin/activate  # Windows: venv\Scripts\activate

# 2. Install dependencies
pip install -r requirements.txt

# 3. Start PostgreSQL and Redis
docker-compose up -d db redis

# 4. Set up environment
cp .env.example .env

# 5. Run migrations
alembic upgrade head

# 6. Create a user
python scripts/create_user.py

# 7. Start API server (Terminal 1)
uvicorn app.main:app --reload

# 8. Start Celery worker (Terminal 2)
celery -A app.core.celery_app worker --loglevel=info

# 9. Test the API (Terminal 3)
export API_KEY="your-api-key-here"
curl http://localhost:8000/api/v1/jobs -H "X-API-Key: $API_KEY"
```

## Access Points

- API Documentation: http://localhost:8000/docs
- Flower (Celery Monitor): http://localhost:5555
- Prometheus Metrics: http://localhost:8000/metrics
- Health Check: http://localhost:8000/health

## Next Steps

1. Read the full README.md for detailed documentation
2. Explore the API docs at /docs
3. Run tests: `pytest`
4. Try different task types (image_resize, webhook_call)
5. Monitor jobs in Flower UI

## Stopping Services

```bash
# Docker
docker-compose down

# Local (Ctrl+C in each terminal)
```

## Troubleshooting

**Port conflicts:**
- API (8000), PostgreSQL (5432), Redis (6379), Flower (5555)
- Change ports in docker-compose.yml if needed

**Database connection errors:**
- Wait for PostgreSQL to be ready (check with `docker-compose logs db`)
- Run migrations: `alembic upgrade head`

**Celery worker not processing:**
- Check Redis is running
- Check worker logs: `docker-compose logs worker`

**Authentication errors:**
- Ensure you created a user with `create_user.py`
- Verify API key is correct in X-API-Key header
