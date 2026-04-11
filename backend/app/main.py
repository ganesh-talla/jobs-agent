from __future__ import annotations

import logging
import time
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import Depends, FastAPI
from fastapi.middleware.cors import CORSMiddleware
from starlette.requests import Request

from alembic import command
from alembic.config import Config
from app.config import get_settings
from app.deps import verify_optional_api_token
from app.logging_setup import configure_logging
from app.routers import jobs, model_config, resume, stats

_settings_init = get_settings()
configure_logging(level=getattr(logging, _settings_init.log_level.upper(), logging.INFO))
logger = logging.getLogger(__name__)


def _run_migrations() -> None:
    backend_root = Path(__file__).resolve().parents[1]
    ini = backend_root / "alembic.ini"
    cfg = Config(str(ini))
    cfg.set_main_option("script_location", str(backend_root / "alembic"))
    command.upgrade(cfg, "head")


@asynccontextmanager
async def lifespan(_app: FastAPI):
    logger.info("Starting Jobs Agent API (running Alembic migrations)")
    try:
        _run_migrations()
    except Exception:
        logger.exception("Alembic migration failed")
        raise
    # Alembic's fileConfig() can reconfigure logging; restore our handlers.
    configure_logging(level=getattr(logging, get_settings().log_level.upper(), logging.INFO))
    logger.info("Migrations complete — API ready")
    yield
    logger.info("Shutting down Jobs Agent API")


app = FastAPI(title="Jobs Agent API", lifespan=lifespan)


@app.middleware("http")
async def log_requests(request: Request, call_next):
    start = time.perf_counter()
    response = await call_next(request)
    ms = (time.perf_counter() - start) * 1000
    logger.info(
        "http | %s %s | %s | %.1fms", request.method, request.url.path, response.status_code, ms
    )
    return response


_settings = get_settings()
_origins = [o.strip() for o in _settings.cors_origins.split(",") if o.strip()]
app.add_middleware(
    CORSMiddleware,
    allow_origins=_origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok"}


app.include_router(jobs.router, prefix="/api", dependencies=[Depends(verify_optional_api_token)])
app.include_router(stats.router, prefix="/api", dependencies=[Depends(verify_optional_api_token)])
app.include_router(
    model_config.router, prefix="/api", dependencies=[Depends(verify_optional_api_token)]
)
app.include_router(resume.router, prefix="/api", dependencies=[Depends(verify_optional_api_token)])
