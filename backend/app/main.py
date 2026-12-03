"""HunarLink FastAPI Backend Application Entrypoint.

Wires together:
  - Strict CORS allowlist (never `*` with credentials)
  - Security headers + request correlation ID middleware
  - ASIGS Advanced Seller Input Guardrail System (`/api/v1/...`)
  - Razorpay Standard Checkout, Webhooks, Refunds, Admin Ops (`/api/v1/...`)
  - Safe health endpoints (`/healthz`, `/readyz`) with zero secret exposure
"""
from __future__ import annotations

import asyncio
from contextlib import asynccontextmanager
import logging
from datetime import datetime, timezone

from fastapi import Depends, FastAPI, Request, status
from fastapi.middleware.cors import CORSMiddleware
from fastapi.middleware.trustedhost import TrustedHostMiddleware
from fastapi.responses import JSONResponse
from sqlalchemy import text
from sqlalchemy.orm import Session

from app.core.config import Settings, get_settings
from app.core.database import get_db, get_session_factory
from app.core.security import CorrelationAndHeadersMiddleware
from app.modules.auth.router import router as auth_router
from app.modules.auth.webhook_router import clerk_webhook_router
from app.modules.craftproof.router import router as craftproof_router
from app.modules.demand_bridge.router import router as demand_bridge_router
from app.modules.guardrails.router import router as guardrails_router
from app.modules.media.cloudinary import router as cloudinary_media_router
from app.modules.payments.router import router as payments_router
from app.modules.payments.webhook_router import webhook_router as razorpay_webhook_router
from app.modules.storefront.moq_router import router as storefront_moq_router
from app.modules.storefront.router import router as storefront_router
from app.modules.trust.router import router as trust_router
from app.voice_gateway.routes import rest_voice_router, ws_voice_router

logger = logging.getLogger("hunarlink.backend")


def _build_lifespan(settings: Settings):
    @asynccontextmanager
    async def _lifespan(_app: FastAPI):
        task = None
        voice_warmup_task = None
        from app.voice_gateway.config import get_voice_settings
        from app.voice_gateway.runtime import VoiceGatewayRuntime

        voice_runtime = VoiceGatewayRuntime(settings=get_voice_settings())
        _app.state.voice_runtime = voice_runtime

        async def _warm_voice() -> None:
            try:
                await voice_runtime.warmup()
                logger.info("Voice gateway warmup completed.")
            except Exception:
                logger.exception("Voice gateway warmup failed; voice routes remain available for retry.")

        voice_warmup_task = asyncio.create_task(_warm_voice())
        if settings.retention_scheduler_enabled:
            async def _retention_loop() -> None:
                from pathlib import Path
                import sys

                backend_root = Path(__file__).resolve().parents[1]
                if str(backend_root) not in sys.path:
                    sys.path.insert(0, str(backend_root))
                from scripts.retention_purge import run_retention_purge

                interval = max(3600, int(settings.retention_purge_interval_hours) * 3600)
                while True:
                    try:
                        session_factory = get_session_factory()
                        with session_factory() as session:
                            lock_acquired = True
                            is_mysql = session.bind is not None and session.bind.dialect.name == "mysql"
                            if is_mysql:
                                lock_acquired = bool(
                                    session.execute(
                                        text("SELECT GET_LOCK('hunarlink_retention_purge', 0)")
                                    ).scalar()
                                )
                            if lock_acquired:
                                try:
                                    summary = run_retention_purge(session, execute=True)
                                    session.commit()
                                    logger.info("Scheduled DPDP retention purge completed: %s", summary)
                                finally:
                                    if is_mysql:
                                        try:
                                            session.execute(
                                                text("SELECT RELEASE_LOCK('hunarlink_retention_purge')")
                                            )
                                            session.commit()
                                        except Exception:
                                            pass
                            else:
                                logger.debug("Skipping scheduled retention purge; another worker holds lock.")
                    except Exception:
                        logger.warning("Scheduled DPDP retention purge failed.", exc_info=True)
                    await asyncio.sleep(interval)

            task = asyncio.create_task(_retention_loop())
        try:
            yield
        finally:
            for background_task in (task, voice_warmup_task):
                if background_task is not None:
                    background_task.cancel()
                    try:
                        await background_task
                    except asyncio.CancelledError:
                        pass
            await voice_runtime.aclose()

    return _lifespan


def create_app(settings_override: Settings | None = None) -> FastAPI:
    settings = settings_override or get_settings()
    settings.validate_production_readiness()

    application = FastAPI(
        title=settings.app_name,
        version="1.0.0",
        docs_url="/docs" if settings.app_env != "production" else None,
        redoc_url="/redoc" if settings.app_env != "production" else None,
        openapi_url="/openapi.json" if settings.app_env != "production" else None,
        lifespan=_build_lifespan(settings),
    )

    if settings_override is not None:
        application.dependency_overrides[get_settings] = lambda: settings_override

    is_prod = settings.app_env.strip().lower() == "production"
    allowed_hosts = list(settings.trusted_hosts_list or ["localhost", "127.0.0.1", "testserver"])
    if not is_prod and "*.e2b.app" not in allowed_hosts:
        allowed_hosts.append("*.e2b.app")
    if "*" not in allowed_hosts:
        application.add_middleware(
            TrustedHostMiddleware,
            allowed_hosts=allowed_hosts,
        )

    application.add_middleware(
        CorrelationAndHeadersMiddleware,
        allow_dev_iframe=(settings.app_env == "development"),
        is_production=is_prod,
    )
    application.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origins_list,
        allow_credentials=True,
        allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"],
        allow_headers=[
            "Authorization",
            "Content-Type",
            "X-Correlation-ID",
            "X-Idempotency-Key",
            "X-Razorpay-Signature",
            "x-razorpay-event-id",
        ],
    )

    @application.exception_handler(Exception)
    async def unhandled_exception_handler(request: Request, exc: Exception) -> JSONResponse:
        corr_id = getattr(request.state, "correlation_id", "unknown")
        logger.error("Unhandled backend error [%s]: %s", corr_id, type(exc).__name__)
        return JSONResponse(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            content={
                "detail": "An internal error occurred.",
                "correlation_id": corr_id,
            },
        )

    @application.get("/", tags=["Health"])
    def root() -> dict:
        return {
            "service": settings.app_name,
            "status": "ok",
            "environment": settings.app_env,
            "docs": "/docs" if settings.app_env != "production" else None,
            "healthz": "/healthz",
            "readyz": "/readyz",
            "api_prefix": settings.api_v1_prefix,
        }

    @application.get("/healthz", tags=["Health"])
    def healthz() -> dict:
        return {
            "status": "ok",
            "service": settings.app_name,
            "environment": settings.app_env,
            "timestamp": datetime.now(timezone.utc).isoformat(),
        }

    @application.get("/readyz", tags=["Health"])
    def readyz(db: Session = Depends(get_db)) -> JSONResponse:
        db_connected = False
        dialect_name = None
        try:
            db.execute(text("SELECT 1"))
            db_connected = True
            if db.bind is not None:
                dialect_name = db.bind.dialect.name
        except Exception:
            logger.warning("Readiness probe could not reach configured database.")

        payload = {
            "status": "ready" if db_connected else "degraded",
            "database": "connected" if db_connected else "unavailable",
            "database_dialect": dialect_name,
            "clerk_configured": bool(
                (settings.clerk_issuer or "").strip() and (settings.clerk_jwks_url or "").strip()
            ),
            "malware_scanner_mode": settings.malware_scanner_mode,
            "razorpay_configured": bool(
                settings.razorpay_key_id and settings.razorpay_key_secret.get_secret_value()
            ),
        }
        return JSONResponse(
            status_code=status.HTTP_200_OK if db_connected else status.HTTP_503_SERVICE_UNAVAILABLE,
            content=payload,
        )

    application.include_router(auth_router, prefix=settings.api_v1_prefix)
    application.include_router(clerk_webhook_router, prefix=settings.api_v1_prefix)
    application.include_router(storefront_router, prefix=settings.api_v1_prefix)
    application.include_router(storefront_moq_router, prefix=settings.api_v1_prefix)
    application.include_router(guardrails_router, prefix=settings.api_v1_prefix)
    application.include_router(cloudinary_media_router, prefix=settings.api_v1_prefix)
    application.include_router(payments_router, prefix=settings.api_v1_prefix)
    application.include_router(razorpay_webhook_router, prefix=settings.api_v1_prefix)
    application.include_router(craftproof_router, prefix=settings.api_v1_prefix)
    application.include_router(demand_bridge_router, prefix=settings.api_v1_prefix)
    application.include_router(trust_router, prefix=settings.api_v1_prefix)
    # Voice routes already carry /api/v1/voice and must not inherit the
    # marketplace API prefix a second time.
    application.include_router(rest_voice_router)
    application.include_router(ws_voice_router)

    return application


app = create_app()
