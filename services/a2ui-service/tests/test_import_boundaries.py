"""외부 라이브러리 import 위치 제한 (docs/ARCHITECTURE.md §7).

규칙: 키 모듈(또는 그 하위 모듈)은 값으로 지정된 파일에서만 import할 수 있다.
"""

import ast
from pathlib import Path

import pytest

SRC = Path(__file__).resolve().parents[1] / "src" / "a2ui_service"

RULES: dict[str, set[str]] = {
    # CLAUDE.md §4: SDK 사용 지점은 어댑터로 모은다 (파싱·검증을 재구현하지 않고 한 곳에서 호출)
    "a2ui": {"adapters/a2ui_sdk.py", "adapters/a2ui_experimental.py"},
    # CLAUDE.md §4: 실험 패키지 사용 지점은 어댑터 한 곳
    "a2ui.experimental": {"adapters/a2ui_experimental.py"},
    # ADR-006: LLM 서버 호출은 LLM 어댑터 패키지에서만
    "openai": {"adapters/llm/openai_compatible.py"},
    "ollama": {"adapters/llm/ollama.py"},
}


def _imported_modules(path: Path) -> set[str]:
    tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
    found: set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            found.update(alias.name for alias in node.names)
        elif isinstance(node, ast.ImportFrom) and node.module and node.level == 0:
            found.add(node.module)
    return found


@pytest.mark.parametrize("module", sorted(RULES))
def test_restricted_module_is_imported_only_from_allowed_files(module: str) -> None:
    violations: list[str] = []
    for path in SRC.rglob("*.py"):
        rel = path.relative_to(SRC).as_posix()
        if rel in RULES[module]:
            continue
        for name in _imported_modules(path):
            if name == module or name.startswith(module + "."):
                violations.append(f"{rel}: {name}")
    assert not violations, f"{module} import 위치 위반: {violations}"
