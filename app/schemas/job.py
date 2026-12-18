from pydantic import BaseModel, ConfigDict, Field
from datetime import datetime
from typing import Optional, Dict, Any
from app.models.job import JobStatus, JobType


class JobCreate(BaseModel):
    """Schema for creating a new job."""
    task_type: JobType
    payload: Dict[str, Any] = Field(..., description="Task-specific payload")


class JobResponse(BaseModel):
    """Schema for job response."""
    id: int
    task_id: str
    task_type: JobType
    status: JobStatus
    payload: Dict[str, Any]
    result: Optional[Dict[str, Any]] = None
    error_message: Optional[str] = None
    created_at: datetime
    started_at: Optional[datetime] = None
    completed_at: Optional[datetime] = None

    model_config = ConfigDict(from_attributes=True)


class JobList(BaseModel):
    """Schema for paginated job list."""
    jobs: list[JobResponse]
    total: int
    page: int
    page_size: int
    total_pages: int


class ImageResizePayload(BaseModel):
    """Payload schema for image resize task."""
    image_url: str = Field(..., description="URL of the image to resize")
    width: int = Field(..., gt=0, le=4000, description="Target width in pixels")
    height: int = Field(..., gt=0, le=4000, description="Target height in pixels")


class CSVExportPayload(BaseModel):
    """Payload schema for CSV export task."""
    data: list[Dict[str, Any]] = Field(..., description="Data to export as CSV")
    filename: str = Field(..., description="Output filename")


class WebhookCallPayload(BaseModel):
    """Payload schema for webhook call task."""
    url: str = Field(..., description="Webhook URL to call")
    method: str = Field(default="POST", description="HTTP method")
    headers: Optional[Dict[str, str]] = Field(default=None, description="HTTP headers")
    body: Optional[Dict[str, Any]] = Field(default=None, description="Request body")
