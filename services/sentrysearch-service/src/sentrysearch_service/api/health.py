"""생존·준비 상태 엔드포인트 (docs/CONTRACTS.md)."""

from fastapi import APIRouter, Request, Response, status

router = APIRouter(tags=["health"])


@router.get("/health/live")
def live() -> dict[str, str]:
    return {"status": "live"}


@router.get("/health/ready")
def ready(request: Request, response: Response) -> dict[str, str]:
    # 기동 검증(ADR-006)을 모두 통과해 runtime이 만들어진 뒤에만 ready다.
    if getattr(request.app.state, "runtime", None) is not None:
        return {"status": "ready"}
    response.status_code = status.HTTP_503_SERVICE_UNAVAILABLE
    return {"status": "not_ready"}
