from celery import Task
from app.core.celery_app import celery_app
from PIL import Image
import io
import csv
import httpx
from typing import Dict, Any, List
import logging

logger = logging.getLogger(__name__)


class CallbackTask(Task):
    """Base task with callbacks for status updates."""

    def on_success(self, retval, task_id, args, kwargs):
        """Called on task success."""
        logger.info(f"Task {task_id} completed successfully")

    def on_failure(self, exc, task_id, args, kwargs, einfo):
        """Called on task failure."""
        logger.error(f"Task {task_id} failed: {exc}")

    def on_retry(self, exc, task_id, args, kwargs, einfo):
        """Called on task retry."""
        logger.warning(f"Task {task_id} retrying: {exc}")


@celery_app.task(base=CallbackTask, bind=True, name="tasks.image_resize")
def image_resize_task(self, image_url: str, width: int, height: int) -> Dict[str, Any]:
    """
    Resize an image from a URL.

    Args:
        image_url: URL of the image to download
        width: Target width in pixels
        height: Target height in pixels

    Returns:
        Dictionary with result information

    Raises:
        Exception: If image processing fails
    """
    try:
        # Download image
        response = httpx.get(image_url, timeout=30.0)
        response.raise_for_status()

        # Open and resize image
        img = Image.open(io.BytesIO(response.content))
        original_size = img.size

        # Resize
        resized_img = img.resize((width, height), Image.Resampling.LANCZOS)

        # Convert to bytes (for demonstration, in production you'd upload to S3/storage)
        output = io.BytesIO()
        resized_img.save(output, format=img.format or 'PNG')
        size_bytes = output.tell()

        return {
            "success": True,
            "original_size": original_size,
            "new_size": (width, height),
            "format": img.format,
            "output_size_bytes": size_bytes,
            "message": f"Image resized from {original_size} to {width}x{height}"
        }

    except httpx.HTTPError as e:
        logger.error(f"Failed to download image: {e}")
        raise self.retry(exc=e, countdown=60, max_retries=3)
    except Exception as e:
        logger.error(f"Image resize failed: {e}")
        raise


@celery_app.task(base=CallbackTask, bind=True, name="tasks.csv_export")
def csv_export_task(self, data: List[Dict[str, Any]], filename: str) -> Dict[str, Any]:
    """
    Export data to CSV format.

    Args:
        data: List of dictionaries to export
        filename: Output filename

    Returns:
        Dictionary with export information
    """
    try:
        if not data:
            return {
                "success": False,
                "error": "No data provided"
            }

        # Create CSV in memory
        output = io.StringIO()
        fieldnames = list(data[0].keys())
        writer = csv.DictWriter(output, fieldnames=fieldnames)

        writer.writeheader()
        writer.writerows(data)

        csv_content = output.getvalue()
        row_count = len(data)
        size_bytes = len(csv_content.encode('utf-8'))

        # In production, you would upload to S3 or similar storage
        return {
            "success": True,
            "filename": filename,
            "row_count": row_count,
            "column_count": len(fieldnames),
            "size_bytes": size_bytes,
            "message": f"CSV exported with {row_count} rows"
        }

    except Exception as e:
        logger.error(f"CSV export failed: {e}")
        raise


@celery_app.task(base=CallbackTask, bind=True, name="tasks.webhook_call")
def webhook_call_task(
    self,
    url: str,
    method: str = "POST",
    headers: Dict[str, str] = None,
    body: Dict[str, Any] = None
) -> Dict[str, Any]:
    """
    Make an HTTP request to a webhook URL.

    Args:
        url: Webhook URL to call
        method: HTTP method (GET, POST, PUT, etc.)
        headers: Optional HTTP headers
        body: Optional request body

    Returns:
        Dictionary with webhook response information

    Raises:
        Exception: If webhook call fails after retries
    """
    try:
        with httpx.Client(timeout=30.0) as client:
            response = client.request(
                method=method.upper(),
                url=url,
                headers=headers or {},
                json=body
            )

            return {
                "success": True,
                "status_code": response.status_code,
                "response_body": response.text[:500],  # Limit response size
                "headers": dict(response.headers),
                "message": f"Webhook called successfully: {response.status_code}"
            }

    except httpx.HTTPError as e:
        logger.error(f"Webhook call failed: {e}")
        # Retry on HTTP errors
        raise self.retry(exc=e, countdown=60, max_retries=3)
    except Exception as e:
        logger.error(f"Webhook call failed: {e}")
        raise
