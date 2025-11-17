from sqlalchemy import String, Integer
from sqlalchemy.orm import Mapped, mapped_column
from app.core.database import Base
import secrets


class User(Base):
    """User model for API authentication."""

    __tablename__ = "users"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    api_key: Mapped[str] = mapped_column(String(64), unique=True, index=True)
    rate_limit_tier: Mapped[int] = mapped_column(Integer, default=10)  # requests per minute

    @staticmethod
    def generate_api_key() -> str:
        """Generate a secure API key."""
        return secrets.token_urlsafe(32)
