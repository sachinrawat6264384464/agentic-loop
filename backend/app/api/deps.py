"""FastAPI dependencies (DB session, optional JWT user resolution)."""

from __future__ import annotations

from fastapi import Depends, Header
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.security import decode_access_token
from app.db.models import User
from app.db.repository import ensure_default_user
from app.db.session import get_db


async def get_current_user(
    authorization: str | None = Header(default=None),
    db: AsyncSession = Depends(get_db),
) -> User:
    """Resolve authenticated JWT user or fall back to local default user in dev mode."""
    if authorization and authorization.lower().startswith("bearer "):
        token = authorization.split(" ", 1)[1].strip()
        payload = decode_access_token(token)
        email = payload.get("sub")
        if email:
            res = await db.execute(select(User).where(User.email == email))
            user = res.scalar_one_or_none()
            if user is not None:
                return user
    return await ensure_default_user(db)
