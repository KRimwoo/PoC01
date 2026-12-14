"""contracts/ 의 OpenAPI 문서가 구현과 일치하는지 검사한다 (CLAUDE.md §2-4).

불일치 시: scripts/export-contracts.sh 로 갱신하고 docs/CONTRACTS.md 를 함께 수정한다.
"""

from pathlib import Path

from sentrysearch_service.export_openapi import render

CONTRACT = Path(__file__).resolve().parents[3] / "contracts" / "sentrysearch-service.openapi.json"


def test_openapi_matches_committed_contract() -> None:
    assert CONTRACT.exists(), f"계약 파일 없음: {CONTRACT}"
    assert render() == CONTRACT.read_text(encoding="utf-8"), (
        "OpenAPI 계약 드리프트: scripts/export-contracts.sh 실행 후 변경 내용을 검토하라"
    )
