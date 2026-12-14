"""애플리케이션 조립 지점."""

from fastapi import FastAPI

from a2ui_service.api import health


def create_app() -> FastAPI:
    app = FastAPI(title="a2ui-service", version="0.0.0")
    app.state.ready = False
    app.include_router(health.router)
    return app
