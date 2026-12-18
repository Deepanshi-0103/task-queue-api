from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, func, desc
from app.core.database import get_db
from app.core.auth import get_current_user
from app.core.rate_limiter import check_rate_limit
from app.models.user import User
from app.models.job import Job, JobStatus, JobType
from app.schemas.job import JobCreate, JobResponse, JobList
from app.core.celery_app import celery_app
from datetime import datetime, timezone
import math
import logging

router = APIRouter()
logger = logging.getLogger(__name__)


@router.post("", response_model=JobResponse, status_code=status.HTTP_201_CREATED)
async def create_job(
    job_data: JobCreate,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """
    Submit a new job for async processing.

    Requires authentication via X-API-Key header.
    Subject to rate limiting based on user tier.
    """
    # Check rate limit
    await check_rate_limit(current_user)

    # Map job type to Celery task
    task_map = {
        JobType.IMAGE_RESIZE: "tasks.image_resize",
        JobType.CSV_EXPORT: "tasks.csv_export",
        JobType.WEBHOOK_CALL: "tasks.webhook_call",
    }

    task_name = task_map.get(job_data.task_type)
    if not task_name:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Unknown task type: {job_data.task_type}"
        )

    # Submit to Celery
    try:
        celery_task = celery_app.send_task(
            task_name,
            kwargs=job_data.payload,
        )
    except Exception as e:
        logger.error(f"Failed to submit task: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to submit job"
        )

    # Create job record in database
    job = Job(
        user_id=current_user.id,
        task_id=celery_task.id,
        task_type=job_data.task_type,
        status=JobStatus.PENDING,
        payload=job_data.payload,
    )

    db.add(job)
    await db.commit()
    await db.refresh(job)

    logger.info(f"Job {job.id} created for user {current_user.id}")

    return job


@router.get("/{job_id}", response_model=JobResponse)
async def get_job(
    job_id: int,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """
    Get job status and details by ID.

    Users can only access their own jobs.
    """
    result = await db.execute(
        select(Job).where(Job.id == job_id, Job.user_id == current_user.id)
    )
    job = result.scalar_one_or_none()

    if not job:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Job not found"
        )

    # Update job status from Celery
    await update_job_status(job, db)

    return job


@router.get("", response_model=JobList)
async def list_jobs(
    page: int = Query(1, ge=1, description="Page number"),
    page_size: int = Query(10, ge=1, le=100, description="Items per page"),
    status_filter: JobStatus = Query(None, description="Filter by status"),
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """
    List all jobs for the current user with pagination.

    Supports filtering by status.
    """
    # Build query
    query = select(Job).where(Job.user_id == current_user.id)

    if status_filter:
        query = query.where(Job.status == status_filter)

    # Get total count
    count_query = select(func.count()).select_from(query.subquery())
    total_result = await db.execute(count_query)
    total = total_result.scalar()

    # Get paginated results
    query = query.order_by(desc(Job.created_at))
    query = query.offset((page - 1) * page_size).limit(page_size)

    result = await db.execute(query)
    jobs = result.scalars().all()

    # Update job statuses from Celery
    for job in jobs:
        await update_job_status(job, db)

    total_pages = math.ceil(total / page_size)

    return JobList(
        jobs=jobs,
        total=total,
        page=page,
        page_size=page_size,
        total_pages=total_pages,
    )


@router.delete("/{job_id}", status_code=status.HTTP_204_NO_CONTENT)
async def cancel_job(
    job_id: int,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """
    Cancel a pending or processing job.

    Only jobs that are pending or processing can be cancelled.
    """
    result = await db.execute(
        select(Job).where(Job.id == job_id, Job.user_id == current_user.id)
    )
    job = result.scalar_one_or_none()

    if not job:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Job not found"
        )

    if job.status not in [JobStatus.PENDING, JobStatus.PROCESSING]:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Cannot cancel job with status: {job.status}"
        )

    # Revoke Celery task
    celery_app.control.revoke(job.task_id, terminate=True)

    # Update job status
    job.status = JobStatus.CANCELLED
    job.completed_at = datetime.now(timezone.utc)

    await db.commit()

    logger.info(f"Job {job.id} cancelled by user {current_user.id}")


async def update_job_status(job: Job, db: AsyncSession):
    """
    Update job status from Celery task state.

    Args:
        job: Job object to update
        db: Database session
    """
    task_result = celery_app.AsyncResult(job.task_id)

    status_map = {
        "PENDING": JobStatus.PENDING,
        "STARTED": JobStatus.PROCESSING,
        "SUCCESS": JobStatus.COMPLETED,
        "FAILURE": JobStatus.FAILED,
        "REVOKED": JobStatus.CANCELLED,
    }

    new_status = status_map.get(task_result.state, job.status)

    # Update if status changed
    if new_status != job.status:
        job.status = new_status

        if new_status == JobStatus.PROCESSING and not job.started_at:
            job.started_at = datetime.now(timezone.utc)

        if new_status in [JobStatus.COMPLETED, JobStatus.FAILED, JobStatus.CANCELLED]:
            job.completed_at = datetime.now(timezone.utc)

            if new_status == JobStatus.COMPLETED:
                job.result = task_result.result
            elif new_status == JobStatus.FAILED:
                job.error_message = str(task_result.info)

        await db.commit()
