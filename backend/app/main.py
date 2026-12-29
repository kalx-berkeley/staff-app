from fastapi import Depends, FastAPI, Request, status
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from fastapi.encoders import jsonable_encoder
from fastapi.exceptions import RequestValidationError
from contextlib import asynccontextmanager
from sqlalchemy.exc import SQLAlchemyError, IntegrityError
from pathlib import Path
import ipaddress
import logging
import re

from app.common import analytics as common_analytics
from app.common import jobs as common_jobs
from app.common.routers import analytics as common_analytics_router
from app.common.routers import admin as common_admin
from app.common.routers import health as common_health
from app.common.routers import users
from app.common.routers import version
from app.directory.routers import admin as directory_admin
from app.directory.routers import directory
from app.directory import jobs as directory_jobs
from app.short_links import analytics as short_links_analytics
from app.short_links.routers import admin as short_links_admin
from app.short_links.routers import redirect as short_links_redirect
from app.workforms.routers import review as workforms_review
from app.workforms.routers import workforms
from app.workforms import jobs as workforms_jobs
from app.pass_giveaway.routers import (
    caller_id,
    callers,
    prohibited_callers,
    station_ids,
    venues,
    shows,
    passes,
    admin,
    promoters,
    lottery,
    alternates,
    specialty_shows,
    on_air,
    preferences,
)
from app.pass_giveaway import analytics as pass_giveaway_analytics
from app.pass_giveaway import calls_analytics as pass_giveaway_calls_analytics
from app.pass_giveaway import jobs as pass_giveaway_jobs
from app.pass_giveaway.routers import analytics as pass_giveaway_analytics_router
from app.scheduler import (
    start_scheduler,
    shutdown_scheduler,
    bootstrap_users_if_empty,
    bootstrap_workforms_if_empty,
    bootstrap_feature_bin_if_stale,
    bootstrap_kalx_live_if_stale,
    bootstrap_spinitron_schedule,
    bootstrap_spinitron_personas_if_empty,
)
from app.auth import check_apache_auth_layer
from app.config import settings, unknown_env_file_keys
from app.rate_limiter import RateLimitExceeded
from app.request_logging import (
    APP_LOG_FORMAT,
    RequestUserMiddleware,
    configure_request_logging,
)
from app.common.services import problem_alerts
from app.common.services.analytics_registry import register_metric_group
from app.common.services.job_registry import register_job
from app.common.services.profile_providers import (
    register_monthly_hours_provider,
    register_specialty_show_ids_provider,
)
from app.common.services.user_service import register_post_sync_hook
from app.pass_giveaway.services.specialty_show_spinitron import specialty_show_ids
from app.workforms.services.departments import (
    after_staff_sync as workforms_after_staff_sync,
)
from app.workforms.services.summary import monthly_hours as workforms_monthly_hours

# Department heads and other workforms data are refreshed with the staff sync
if settings.workforms_enabled:
    register_post_sync_hook(workforms_after_staff_sync)

# The Staff Directory's profile page reads specialty shows (to tell them from
# DJ shifts) and workforms hours through these
if settings.directory_enabled:
    register_specialty_show_ids_provider(specialty_show_ids)
    if settings.workforms_enabled:
        register_monthly_hours_provider(workforms_monthly_hours)

# Every sub-site's scheduled jobs are listed in KALX Staff Admin
for job in (
    common_jobs.ADMIN_JOBS
    + pass_giveaway_jobs.ADMIN_JOBS
    + (directory_jobs.ADMIN_JOBS if settings.directory_enabled else [])
    + (workforms_jobs.ADMIN_JOBS if settings.workforms_enabled else [])
):
    register_job(job)

# Every sub-site's metrics are shown in KALX Staff Analytics
for group in (
    pass_giveaway_analytics.METRIC_GROUPS
    + pass_giveaway_calls_analytics.METRIC_GROUPS
    + short_links_analytics.METRIC_GROUPS
    + common_analytics.METRIC_GROUPS
):
    register_metric_group(group)

# Configure logging
configure_request_logging()
# force=True in case an imported library has already called basicConfig
logging.basicConfig(level=logging.INFO, format=APP_LOG_FORMAT, force=True)
logging.getLogger("musicbrainzngs").setLevel(logging.WARNING)
logger = logging.getLogger(__name__)


def check_network_config(
    apache_conf_path: str = "/etc/apache2/conf-enabled/kalx-variables.conf",
) -> None:
    """
    Validate DJ studio network configuration consistency at startup.

    Compares DJ_STUDIO_NETWORK env var against the matching Apache Define
    directive, and verifies that DJ_STUDIO_NETWORK is a subnet of
    STATION_OFFICE_NETWORK (required by authentication logic).

    :param apache_conf_path: Path to the Apache variables conf file.
    """
    define_name = (
        "KALXSTAGE_DJ_STUDIO_NETWORK"
        if settings.environment == "staging"
        else "KALX_DJ_STUDIO_NETWORK"
    )
    conf = Path(apache_conf_path)
    if conf.exists():
        text = conf.read_text()
        match = re.search(
            rf"^\s*Define\s+{re.escape(define_name)}\s+(\S+)",
            text,
            re.MULTILINE,
        )
        if match:
            apache_value = match.group(1)
            if apache_value != settings.dj_studio_network:
                logger.critical(
                    "NETWORK CONFIG MISMATCH: Apache %s=%r differs from "
                    "DJ_STUDIO_NETWORK env var %r. Update one to match the other.",
                    define_name,
                    apache_value,
                    settings.dj_studio_network,
                )
            else:
                logger.info(
                    "Network config check passed: %s matches DJ_STUDIO_NETWORK (%s).",
                    define_name,
                    settings.dj_studio_network,
                )
        else:
            logger.warning(
                "Could not find %s in %s; skipping Apache/env mismatch check.",
                define_name,
                apache_conf_path,
            )
    else:
        logger.warning(
            "%s not found; skipping Apache/env DJ studio network mismatch check.",
            apache_conf_path,
        )

    try:
        dj_net = ipaddress.ip_network(settings.dj_studio_network, strict=False)
        office_net = ipaddress.ip_network(settings.station_office_network, strict=False)
        if not dj_net.subnet_of(office_net):
            logger.critical(
                "NETWORK CONFIG ERROR: DJ_STUDIO_NETWORK %r is not a subnet of"
                " STATION_OFFICE_NETWORK %r. Authentication logic relies on this"
                " relationship.",
                settings.dj_studio_network,
                settings.station_office_network,
            )
        else:
            logger.info(
                "Network config check passed: DJ_STUDIO_NETWORK (%s) is a subnet of "
                "STATION_OFFICE_NETWORK (%s).",
                settings.dj_studio_network,
                settings.station_office_network,
            )
    except ValueError as exc:
        logger.critical("NETWORK CONFIG ERROR: Invalid CIDR network value: %s", exc)


def check_env_file() -> None:
    """Log an error for each .env key that isn't a setting, since it's ignored."""
    for key in unknown_env_file_keys():
        logger.error(
            "Unknown setting %s in .env is ignored. Remove it, or check its spelling.",
            key,
        )


@asynccontextmanager
async def lifespan(app: FastAPI):
    """
    Lifespan context manager for startup and shutdown events.
    """
    # Startup
    problem_alerts.install()
    check_env_file()
    check_network_config()
    start_scheduler()
    await bootstrap_users_if_empty()
    if settings.workforms_enabled:
        await bootstrap_workforms_if_empty()
    await bootstrap_feature_bin_if_stale()
    await bootstrap_kalx_live_if_stale()
    await bootstrap_spinitron_schedule()
    bootstrap_spinitron_personas_if_empty()
    yield
    # Shutdown
    shutdown_scheduler()


app = FastAPI(
    title="KALX Staff App API",
    description="API for managing radio station pass giveaways",
    version="1.0.0",
    lifespan=lifespan,
)

# Configure CORS - origins loaded from environment variable
# In production, this should be set to your actual domain(s)
cors_origins = [origin.strip() for origin in settings.cors_origins.split(",")]
app.add_middleware(
    CORSMiddleware,
    allow_origins=cors_origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)
# Added last so it runs first, and log lines from the middleware above show the user
app.add_middleware(RequestUserMiddleware)


# Global exception handlers


@app.exception_handler(RateLimitExceeded)
async def rate_limit_handler(request: Request, exc: RateLimitExceeded):
    return JSONResponse(
        status_code=status.HTTP_429_TOO_MANY_REQUESTS,
        content={
            "detail": (
                f"Too many requests. Please wait {exc.retry_after} second"
                f"{'s' if exc.retry_after != 1 else ''} before trying again."
            ),
            "retry_after": exc.retry_after,
        },
        headers={"Retry-After": str(exc.retry_after)},
    )


@app.exception_handler(RequestValidationError)
async def validation_exception_handler(request: Request, exc: RequestValidationError):
    """
    Handle validation errors (422 Unprocessable Entity).

    Returns detailed field-level validation errors.
    """
    logger.warning(f"Validation error on {request.url}: {exc.errors()}")
    return JSONResponse(
        status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
        content={
            "detail": "Validation error",
            # A validator's ValueError sits in the errors' ctx, which plain JSON
            # can't serialize
            "errors": jsonable_encoder(exc.errors()),
        },
    )


@app.exception_handler(IntegrityError)
async def integrity_error_handler(request: Request, exc: IntegrityError):
    """
    Handle database integrity errors (400 Bad Request).

    These typically indicate constraint violations like duplicate keys.
    """
    logger.error(f"Database integrity error on {request.url}: {str(exc)}")
    return JSONResponse(
        status_code=status.HTTP_400_BAD_REQUEST,
        content={
            "detail": (
                "Database constraint violation. The operation could not be completed due to"
                " data integrity requirements."
            )
        },
    )


@app.exception_handler(SQLAlchemyError)
async def sqlalchemy_error_handler(request: Request, exc: SQLAlchemyError):
    """
    Handle general database errors (500 Internal Server Error).

    These are unexpected database errors that should be logged for investigation.
    """
    logger.error(f"Database error on {request.url}: {str(exc)}", exc_info=True)
    return JSONResponse(
        status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
        content={"detail": "An internal database error occurred. Please try again later."},
    )


@app.exception_handler(Exception)
async def general_exception_handler(request: Request, exc: Exception):
    """
    Handle unexpected errors (500 Internal Server Error).

    This is a catch-all for any unhandled exceptions.
    """
    logger.error(f"Unexpected error on {request.url}: {str(exc)}", exc_info=True)
    return JSONResponse(
        status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
        content={"detail": "An unexpected error occurred. Please try again later."},
    )


# Include routers — apply check_apache_auth_layer to all API routes as a
# defense-in-depth check that Apache's authentication layer was in effect.
# GET / and GET /health (defined below) are excluded: they are internal
# backend endpoints not proxied through Apache. GET /api/health is excluded
# because it's public, for an uptime monitor outside the server.
_auth_check = [Depends(check_apache_auth_layer)]
app.include_router(common_health.router)
app.include_router(venues.router, dependencies=_auth_check)
app.include_router(users.router, dependencies=_auth_check)
app.include_router(common_admin.router, dependencies=_auth_check)
app.include_router(version.router, dependencies=_auth_check)
app.include_router(preferences.router, dependencies=_auth_check)
app.include_router(shows.router, dependencies=_auth_check)
app.include_router(passes.router, dependencies=_auth_check)
app.include_router(admin.router, dependencies=_auth_check)
app.include_router(callers.router, dependencies=_auth_check)
app.include_router(prohibited_callers.dj_router, dependencies=_auth_check)
app.include_router(prohibited_callers.admin_router, dependencies=_auth_check)
app.include_router(caller_id.dj_router, dependencies=_auth_check)
app.include_router(caller_id.admin_router, dependencies=_auth_check)
app.include_router(station_ids.router, dependencies=_auth_check)
app.include_router(promoters.router, dependencies=_auth_check)
app.include_router(lottery.router, dependencies=_auth_check)
app.include_router(alternates.router, dependencies=_auth_check)
app.include_router(specialty_shows.router, dependencies=_auth_check)
app.include_router(on_air.router, dependencies=_auth_check)
app.include_router(pass_giveaway_analytics_router.router, dependencies=_auth_check)
app.include_router(common_analytics_router.router, dependencies=_auth_check)
if settings.directory_enabled:
    app.include_router(directory.router, dependencies=_auth_check)
    app.include_router(directory_admin.router, dependencies=_auth_check)
if settings.workforms_enabled:
    app.include_router(workforms_review.router, dependencies=_auth_check)
    app.include_router(workforms.router, dependencies=_auth_check)
app.include_router(short_links_admin.router, dependencies=_auth_check)
# /go/ is proxied by Apache like /api/, so it gets the same check
app.include_router(short_links_redirect.router, dependencies=_auth_check)


@app.get("/")
async def root():
    return {"message": "KALX Staff App API"}


@app.get("/health")
async def health():
    return {"status": "healthy"}
