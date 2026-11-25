from typing import Optional
from fastapi import Header, HTTPException
from core.config import settings


async def verify_admin(x_admin_token: Optional[str] = Header(None)) -> None:
    """Validate the X-Admin-Token header against the configured admin API key."""
    if not x_admin_token or x_admin_token != settings.ADMIN_API_KEY:
        raise HTTPException(status_code=401, detail="Unauthorized: Invalid Admin Token")
