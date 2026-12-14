"""OpenAPI 문서를 contracts/로 내보낸다.

사용: scripts/export-contracts.sh (저장소 루트)
"""

import json
import sys

from sentrysearch_service.main import create_app


def render() -> str:
    return json.dumps(create_app().openapi(), indent=2, ensure_ascii=False, sort_keys=True) + "\n"


if __name__ == "__main__":
    sys.stdout.write(render())
