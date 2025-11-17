# System Architecture

## Overview

The Task Queue API is a distributed system designed for asynchronous task processing with a RESTful API interface.

## Components

### 1. FastAPI Application (app/main.py)
- **Purpose**: REST API server for job submission and monitoring
- **Technology**: FastAPI with async/await
- **Port**: 8000
- **Responsibilities**:
  - Accept job submissions
  - Authenticate requests via API keys
  - Enforce rate limiting
  - Store job metadata in database
  - Query job status from Celery

### 2. Celery Workers (app/tasks/tasks.py)
- **Purpose**: Execute async tasks
- **Technology**: Celery with Redis broker
- **Responsibilities**:
  - Process jobs from queue
  - Execute task logic (image resize, CSV export, webhooks)
  - Update task status
  - Handle retries on failure
  - Report results back to backend

### 3. PostgreSQL Database
- **Purpose**: Persistent storage
- **Technology**: PostgreSQL with async SQLAlchemy
- **Responsibilities**:
  - Store user accounts and API keys
  - Store job records and metadata
  - Maintain job history
  - Support complex queries with indexes

### 4. Redis
- **Purpose**: Message broker and cache
- **Technology**: Redis
- **Responsibilities**:
  - Celery message broker
  - Celery result backend
  - Rate limiting data (sliding window)
  - Caching layer

### 5. Flower
- **Purpose**: Celery monitoring
- **Technology**: Flower web UI
- **Port**: 5555
- **Responsibilities**:
  - Monitor worker health
  - View task execution stats
  - Manage task queues
  - Debug task failures

## Data Flow

### Job Submission Flow
```
1. Client → API: POST /api/v1/jobs
2. API: Authenticate via API key
3. API: Check rate limit in Redis
4. API: Create job record in PostgreSQL
5. API: Submit task to Celery via Redis
6. API → Client: Return job ID
7. Worker: Pick up task from Redis
8. Worker: Execute task logic
9. Worker: Store result in Redis
10. API: Update job status when queried
```

### Job Status Query Flow
```
1. Client → API: GET /api/v1/jobs/{id}
2. API: Authenticate via API key
3. API: Query job from PostgreSQL
4. API: Check Celery task status in Redis
5. API: Update job status if changed
6. API → Client: Return job details
```

## Database Schema

### Users Table
```sql
CREATE TABLE users (
    id SERIAL PRIMARY KEY,
    api_key VARCHAR(64) UNIQUE NOT NULL,
    rate_limit_tier INTEGER DEFAULT 10
);
CREATE INDEX idx_users_api_key ON users(api_key);
```

### Jobs Table
```sql
CREATE TABLE jobs (
    id SERIAL PRIMARY KEY,
    user_id INTEGER REFERENCES users(id),
    task_id VARCHAR(255) UNIQUE NOT NULL,
    task_type VARCHAR(50) NOT NULL,
    status VARCHAR(50) DEFAULT 'pending',
    payload JSONB NOT NULL,
    result JSONB,
    error_message TEXT,
    created_at TIMESTAMP DEFAULT NOW(),
    started_at TIMESTAMP,
    completed_at TIMESTAMP
);
CREATE INDEX idx_jobs_user_id ON jobs(user_id);
CREATE INDEX idx_jobs_status ON jobs(status);
CREATE INDEX idx_jobs_created_at ON jobs(created_at);
```

## Security Architecture

### Authentication
- API key-based authentication
- Keys stored in database
- Keys passed via X-API-Key header
- No session state (stateless)

### Rate Limiting
- Sliding window algorithm
- Per-user limits stored in Redis
- Configurable tier-based limits
- Returns 429 on limit exceeded

### Input Validation
- Pydantic schemas for all inputs
- Type checking and validation
- SQL injection prevention via ORM
- XSS prevention in responses

## Scalability Considerations

### Horizontal Scaling
- **API servers**: Stateless, can scale horizontally
- **Celery workers**: Can add more workers easily
- **Database**: Can use read replicas
- **Redis**: Can use Redis Cluster

### Performance Optimizations
- Async I/O throughout
- Database connection pooling
- Redis caching
- Indexed database queries
- Task result expiration

### Monitoring
- Prometheus metrics endpoint
- Structured logging
- Health check endpoints
- Celery task monitoring via Flower

## Error Handling

### API Errors
- 401: Authentication failed
- 404: Resource not found
- 422: Validation error
- 429: Rate limit exceeded
- 500: Internal server error

### Task Errors
- Automatic retry with exponential backoff
- Dead letter queue for permanent failures
- Error messages stored in database
- Task timeout handling

## Deployment Architecture

### Development
```
Local Machine:
  ├── FastAPI (port 8000)
  ├── Celery Worker
  ├── PostgreSQL (Docker)
  └── Redis (Docker)
```

### Production (Docker Compose)
```
Docker Network:
  ├── API Container (replicas: N)
  ├── Worker Container (replicas: M)
  ├── PostgreSQL Container
  ├── Redis Container
  └── Flower Container
```

### Cloud Deployment (Example)
```
Kubernetes Cluster:
  ├── API Deployment (HPA)
  ├── Worker Deployment (HPA)
  ├── PostgreSQL StatefulSet (or RDS)
  ├── Redis StatefulSet (or ElastiCache)
  ├── Ingress (HTTPS/TLS)
  └── ConfigMaps & Secrets
```

## Future Enhancements

1. **Webhook notifications** when jobs complete
2. **Job scheduling** (cron-like syntax)
3. **Job dependencies** (DAG support)
4. **Result storage** in S3/object storage
5. **GraphQL API** alongside REST
6. **WebSocket** for real-time updates
7. **Multi-tenancy** with organizations
8. **Job priority queues**
9. **Circuit breaker** for external calls
10. **Distributed tracing** (OpenTelemetry)
