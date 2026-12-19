from datetime import datetime
from typing import Literal

from pydantic import BaseModel


class HealthResponse(BaseModel):
    """Response schema for the API health check endpoint."""

    status: Literal["ok", "degraded"]
    database: Literal["connected", "disconnected", "not_configured"]
    app_name: str
    version: str
    environment: str
    timestamp: datetime
