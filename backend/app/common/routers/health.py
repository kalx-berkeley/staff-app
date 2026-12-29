"""A public health check, for an uptime monitor outside the server."""

import logging
from typing import Literal

from fastapi import APIRouter, Depends, Response, status
from pydantic import BaseModel
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from app.common.services import job_health
from app.database import get_db
from app.models.staff import Staff

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/api", tags=["health"])


class HealthResponse(BaseModel):
    """Whether the site works. Public, so it never says what's wrong."""

    status: Literal["ok", "failing"]


# Some uptime monitors send HEAD
@router.head("/health", include_in_schema=False)
@router.get("/health", response_model=HealthResponse)
def get_health(response: Response, db: Session = Depends(get_db)) -> HealthResponse:
    """
    Check that the database answers and the scheduler is running jobs.

    The only API route open to everyone, with no login or trusted network. The
    scheduler matters because it sends the problem emails, so nothing on the
    server can report that it has stopped.

    :param response: Gets status 503 when something is wrong
    :param db: Database session
    :return: "ok", or "failing" with a 503. The log says why.
    """
    response.headers["Cache-Control"] = "no-store"
    try:
        # A real table: "SELECT 1" succeeds without reading the database file
        db.query(Staff.id).first()
        healthy = job_health.scheduler_is_running()
        if not healthy:
            logger.error("Health check failed: the scheduler isn't running jobs")
    except SQLAlchemyError:
        logger.error("Health check failed: the database isn't working", exc_info=True)
        healthy = False
    if not healthy:
        response.status_code = status.HTTP_503_SERVICE_UNAVAILABLE
    return HealthResponse(status="ok" if healthy else "failing")
