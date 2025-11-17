import pytest
from unittest.mock import patch, MagicMock
from app.tasks.tasks import csv_export_task, webhook_call_task


def test_csv_export_task_success():
    """Test CSV export task with valid data."""
    data = [
        {"name": "Alice", "age": 30},
        {"name": "Bob", "age": 25}
    ]

    result = csv_export_task(data, "test.csv")

    assert result["success"] is True
    assert result["row_count"] == 2
    assert result["column_count"] == 2
    assert "test.csv" in result["filename"]


def test_csv_export_task_empty_data():
    """Test CSV export with empty data."""
    result = csv_export_task([], "test.csv")

    assert result["success"] is False
    assert "error" in result


@patch("app.tasks.tasks.httpx.Client")
def test_webhook_call_task_success(mock_client):
    """Test successful webhook call."""
    mock_response = MagicMock()
    mock_response.status_code = 200
    mock_response.text = "Success"
    mock_response.headers = {"Content-Type": "application/json"}

    mock_client_instance = MagicMock()
    mock_client_instance.__enter__.return_value.request.return_value = mock_response
    mock_client.return_value = mock_client_instance

    result = webhook_call_task(
        url="https://example.com/webhook",
        method="POST",
        body={"test": "data"}
    )

    assert result["success"] is True
    assert result["status_code"] == 200
