# Task Queue API

A production-ready distributed task queue system with REST API, built with FastAPI, Celery, and Redis. This project demonstrates modern Python backend development practices including async processing, rate limiting, authentication, comprehensive testing, and containerization.

## Features

- **RESTful API** with FastAPI for job submission and monitoring
- **Async Task Processing** with Celery workers
- **Multiple Task Types**:
  - Image resizing
  - CSV data export
  - Webhook HTTP calls
- **Authentication** via API keys
- **Rate Limiting** with Redis-based sliding window
- **Database** with PostgreSQL and async SQLAlchemy
- **Database Migrations** with Alembic
- **Monitoring** with Prometheus metrics and Flower
- **Comprehensive Testing** with pytest (70%+ coverage)
- **Docker** containerization with docker-compose
- **CI/CD** with GitHub Actions
- **Production-ready** error handling, logging, and validation

## Architecture

```
┌─────────────┐      ┌──────────────┐      ┌─────────────┐
│   Client    │─────▶│  FastAPI     │─────▶│  PostgreSQL │
│             │      │  (REST API)  │      │  (Database) │
└─────────────┘      └──────────────┘      └─────────────┘
                            │
                            ▼
                     ┌──────────────┐      ┌─────────────┐
                     │    Redis     │◀────▶│   Celery    │
                     │ (Broker/Cache│      │   Workers   │
                     └──────────────┘      └─────────────┘
```

## Tech Stack

- **FastAPI** - Modern async web framework
- **Celery** - Distributed task queue
- **Redis** - Message broker and caching
- **PostgreSQL** - Relational database
- **SQLAlchemy 2.0** - Async ORM
- **Alembic** - Database migrations
- **Pydantic** - Data validation
- **pytest** - Testing framework
- **Docker** - Containerization
- **GitHub Actions** - CI/CD

## Quick Start

### Using Docker (Recommended)

1. **Clone the repository**
```bash
git clone <your-repo-url>
cd github\ portfolio
```

2. **Copy environment file**
```bash
cp .env.example .env
```

3. **Start all services**
```bash
make docker-up
# Or: docker-compose up -d
```

4. **Access the services**
- API: http://localhost:8000
- API Docs: http://localhost:8000/docs
- Flower (Celery monitoring): http://localhost:5555
- Metrics: http://localhost:8000/metrics

### Local Development

1. **Install dependencies**
```bash
python -m venv venv
source venv/bin/activate  # On Windows: venv\Scripts\activate
pip install -r requirements.txt
```

2. **Set up environment**
```bash
cp .env.example .env
# Edit .env with your configuration
```

3. **Start PostgreSQL and Redis**
```bash
# Using Docker
docker-compose up -d db redis
```

4. **Run migrations**
```bash
alembic upgrade head
```

5. **Create a test user**
```bash
python -c "
from app.models.user import User
print('API Key:', User.generate_api_key())
"
```

6. **Start the API server**
```bash
uvicorn app.main:app --reload
```

7. **Start Celery worker** (in another terminal)
```bash
celery -A app.core.celery_app worker --loglevel=info
```

## API Usage

### Authentication

All endpoints (except health checks) require an API key via the `X-API-Key` header.

```bash
export API_KEY="your-api-key-here"
```

### Create API Key

Connect to the database and create a user:

```python
from app.core.database import AsyncSessionLocal
from app.models.user import User

async def create_user():
    async with AsyncSessionLocal() as session:
        user = User(api_key=User.generate_api_key(), rate_limit_tier=10)
        session.add(user)
        await session.commit()
        print(f"API Key: {user.api_key}")
```

### Submit a Job

**Image Resize:**
```bash
curl -X POST http://localhost:8000/api/v1/jobs \
  -H "X-API-Key: $API_KEY" \
  -H "Content-Type: application/json" \
  -d '{
    "task_type": "image_resize",
    "payload": {
      "image_url": "https://example.com/image.jpg",
      "width": 800,
      "height": 600
    }
  }'
```

**CSV Export:**
```bash
curl -X POST http://localhost:8000/api/v1/jobs \
  -H "X-API-Key: $API_KEY" \
  -H "Content-Type: application/json" \
  -d '{
    "task_type": "csv_export",
    "payload": {
      "data": [
        {"name": "Alice", "age": 30},
        {"name": "Bob", "age": 25}
      ],
      "filename": "users.csv"
    }
  }'
```

**Webhook Call:**
```bash
curl -X POST http://localhost:8000/api/v1/jobs \
  -H "X-API-Key: $API_KEY" \
  -H "Content-Type: application/json" \
  -d '{
    "task_type": "webhook_call",
    "payload": {
      "url": "https://webhook.site/unique-id",
      "method": "POST",
      "body": {"event": "test"}
    }
  }'
```

### Get Job Status

```bash
curl -X GET http://localhost:8000/api/v1/jobs/{job_id} \
  -H "X-API-Key: $API_KEY"
```

### List Jobs

```bash
curl -X GET "http://localhost:8000/api/v1/jobs?page=1&page_size=10" \
  -H "X-API-Key: $API_KEY"
```

### Cancel Job

```bash
curl -X DELETE http://localhost:8000/api/v1/jobs/{job_id} \
  -H "X-API-Key: $API_KEY"
```

## Testing

Run tests with coverage:

```bash
make test
# Or: pytest --cov=app
```

Run specific test file:
```bash
pytest app/tests/test_jobs.py -v
```

## Code Quality

**Linting:**
```bash
make lint
# Or: ruff check app/
```

**Formatting:**
```bash
make format
# Or: black app/
```

**Type Checking:**
```bash
mypy app/ --ignore-missing-imports
```

## Database Migrations

**Create new migration:**
```bash
alembic revision --autogenerate -m "Description"
```

**Apply migrations:**
```bash
alembic upgrade head
```

**Rollback:**
```bash
alembic downgrade -1
```

## Project Structure

```
.
├── app/
│   ├── api/                 # API endpoints
│   │   ├── health.py
│   │   └── jobs.py
│   ├── core/                # Core configuration
│   │   ├── auth.py
│   │   ├── celery_app.py
│   │   ├── config.py
│   │   ├── database.py
│   │   ├── rate_limiter.py
│   │   └── redis.py
│   ├── models/              # Database models
│   │   ├── job.py
│   │   └── user.py
│   ├── schemas/             # Pydantic schemas
│   │   └── job.py
│   ├── tasks/               # Celery tasks
│   │   └── tasks.py
│   ├── tests/               # Test suite
│   │   ├── conftest.py
│   │   ├── test_health.py
│   │   ├── test_jobs.py
│   │   └── test_tasks.py
│   └── main.py              # FastAPI application
├── alembic/                 # Database migrations
├── .github/workflows/       # CI/CD pipelines
├── docker-compose.yml       # Docker services
├── Dockerfile               # Container image
├── requirements.txt         # Python dependencies
├── pytest.ini               # Test configuration
├── pyproject.toml           # Tool configuration
├── Makefile                 # Development commands
└── README.md
```

## Monitoring

### Prometheus Metrics

Access metrics at: http://localhost:8000/metrics

### Flower (Celery Monitoring)

Access Flower UI at: http://localhost:5555

- View active workers
- Monitor task execution
- See task history and stats
- Retry failed tasks

## Security Considerations

- API keys stored securely in database
- Rate limiting prevents abuse
- Input validation with Pydantic
- SQL injection protection via ORM
- Environment variables for secrets
- Docker image security scanning

## Performance

- Async/await for non-blocking I/O
- Connection pooling for database
- Redis caching for rate limits
- Celery worker concurrency
- Task retry with exponential backoff
- Efficient database indexing

## Deployment

### Environment Variables

Key environment variables for production:

```env
DATABASE_URL=postgresql+asyncpg://user:pass@host:5432/db
REDIS_URL=redis://host:6379/0
SECRET_KEY=your-secret-key
DEBUG=False
RATE_LIMIT_PER_MINUTE=60
```

### Production Checklist

- [ ] Change `SECRET_KEY` in production
- [ ] Set `DEBUG=False`
- [ ] Use production-grade database
- [ ] Set up database backups
- [ ] Configure logging aggregation
- [ ] Set up monitoring and alerts
- [ ] Enable HTTPS/TLS
- [ ] Configure CORS properly
- [ ] Set up CI/CD pipeline
- [ ] Review rate limits

## Contributing

1. Fork the repository
2. Create a feature branch
3. Make your changes
4. Add tests
5. Run linting and tests
6. Submit a pull request

## License

MIT License - See LICENSE file for details

## Contact

For questions or support, please open an issue on GitHub.

---

**Built with Python, FastAPI, and Celery**
