#!/usr/bin/env python3
"""
Script to create a new API user.
Usage: python scripts/create_user.py [--rate-limit N]
"""

import asyncio
import argparse
from sqlalchemy.ext.asyncio import create_async_engine, AsyncSession, async_sessionmaker
from app.core.config import get_settings
from app.models.user import User
from app.core.database import Base

settings = get_settings()


async def create_user(rate_limit: int = 10):
    """Create a new user with an API key."""
    # Create engine
    engine = create_async_engine(settings.DATABASE_URL, echo=False)

    # Create tables if they don't exist
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)

    # Create session
    async_session = async_sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)

    async with async_session() as session:
        # Create new user
        user = User(
            api_key=User.generate_api_key(),
            rate_limit_tier=rate_limit
        )

        session.add(user)
        await session.commit()
        await session.refresh(user)

        print(f"\n✅ User created successfully!")
        print(f"User ID: {user.id}")
        print(f"API Key: {user.api_key}")
        print(f"Rate Limit: {user.rate_limit_tier} requests/minute")
        print(f"\nUse this API key in the X-API-Key header for authentication.")
        print(f"Example: curl -H 'X-API-Key: {user.api_key}' http://localhost:8000/api/v1/jobs\n")

    await engine.dispose()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Create a new API user")
    parser.add_argument(
        "--rate-limit",
        type=int,
        default=10,
        help="Rate limit in requests per minute (default: 10)"
    )

    args = parser.parse_args()
    asyncio.run(create_user(args.rate_limit))
