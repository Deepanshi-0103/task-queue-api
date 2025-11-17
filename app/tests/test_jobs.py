import pytest
from httpx import AsyncClient
from unittest.mock import patch, MagicMock, AsyncMock


@pytest.mark.asyncio
async def test_create_job_unauthorized(client: AsyncClient):
    """Test job creation without authentication."""
    response = await client.post(
        "/api/v1/jobs",
        json={
            "task_type": "csv_export",
            "payload": {"data": [{"name": "test"}], "filename": "test.csv"}
        }
    )
    assert response.status_code == 401


@pytest.mark.asyncio
async def test_create_job_invalid_api_key(client: AsyncClient):
    """Test job creation with invalid API key."""
    response = await client.post(
        "/api/v1/jobs",
        json={
            "task_type": "csv_export",
            "payload": {"data": [{"name": "test"}], "filename": "test.csv"}
        },
        headers={"X-API-Key": "invalid-key"}
    )
    assert response.status_code == 401


@pytest.mark.asyncio
@patch("app.api.jobs.celery_app")
@patch("app.core.rate_limiter.get_redis")
async def test_create_job_success(mock_redis, mock_celery, client: AsyncClient, test_user, auth_headers):
    """Test successful job creation."""
    # Mock Redis for rate limiting
    mock_redis_instance = AsyncMock()
    mock_redis_instance.zremrangebyscore = AsyncMock()
    mock_redis_instance.zcard = AsyncMock(return_value=0)
    mock_redis_instance.zadd = AsyncMock()
    mock_redis_instance.expire = AsyncMock()
    mock_redis.return_value = mock_redis_instance

    # Mock Celery task
    mock_task = MagicMock()
    mock_task.id = "test-task-id-123"
    mock_celery.send_task.return_value = mock_task

    response = await client.post(
        "/api/v1/jobs",
        json={
            "task_type": "csv_export",
            "payload": {"data": [{"name": "test"}], "filename": "test.csv"}
        },
        headers=auth_headers
    )

    assert response.status_code == 201
    data = response.json()
    assert data["task_type"] == "csv_export"
    assert data["status"] == "pending"
    assert "id" in data


@pytest.mark.asyncio
async def test_get_job_not_found(client: AsyncClient, auth_headers):
    """Test getting non-existent job."""
    response = await client.get("/api/v1/jobs/999", headers=auth_headers)
    assert response.status_code == 404


@pytest.mark.asyncio
async def test_list_jobs_empty(client: AsyncClient, auth_headers):
    """Test listing jobs when none exist."""
    response = await client.get("/api/v1/jobs", headers=auth_headers)
    assert response.status_code == 200
    data = response.json()
    assert data["jobs"] == []
    assert data["total"] == 0


@pytest.mark.asyncio
async def test_list_jobs_pagination(client: AsyncClient, auth_headers):
    """Test jobs list pagination."""
    response = await client.get(
        "/api/v1/jobs?page=1&page_size=5",
        headers=auth_headers
    )
    assert response.status_code == 200
    data = response.json()
    assert "jobs" in data
    assert "total" in data
    assert "page" in data
    assert "page_size" in data
    assert data["page"] == 1
    assert data["page_size"] == 5
