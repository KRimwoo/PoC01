"""애플리케이션 조립 지점."""

from fastapi import FastAPI

from sentrysearch_service.api import health


def create_app() -> FastAPI:
    app = FastAPI(title="sentrysearch-service", version="0.0.0")
    app.state.ready = False
    app.include_router(health.router)
    return app
