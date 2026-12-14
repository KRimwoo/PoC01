"""생존·준비 상태 엔드포인트 (docs/CONTRACTS.md)."""

from fastapi import APIRouter, Request, Response, status

router = APIRouter(tags=["health"])


@router.get("/health/live")
def live() -> dict[str, str]:
    return {"status": "live"}


@router.get("/health/ready")
def ready(request: Request, response: Response) -> dict[str, str]:
    # 기동 검증(ADR-006)을 모두 통과해야만 ready가 된다. 단계 1에는 검증 로직이 없으므로 항상 not_ready.
    if getattr(request.app.state, "ready", False):
        return {"status": "ready"}
    response.status_code = status.HTTP_503_SERVICE_UNAVAILABLE
    return {"status": "not_ready"}
