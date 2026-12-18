#!/usr/bin/env bash
# 통합 검증 (CLAUDE.md §7). 하나라도 실패하면 0이 아닌 코드로 종료한다.
# 검사: 빌드·린트·포맷·타입·단위/통합·아키텍처·계약 드리프트
set -uo pipefail
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
source "$ROOT/scripts/lib/toolchain.sh" || exit 1

declare -a RESULTS=()
FAILED=0

step() {
  local name="$1"; shift
  echo
  echo "━━ $name"
  if "$@"; then
    RESULTS+=("PASS  $name")
  else
    RESULTS+=("FAIL  $name")
    FAILED=1
  fi
}

in_dir() { local d="$1"; shift; (cd "$d" && "$@"); }

# --- Harness (C#) ---
H="$ROOT/harness"
step "harness: restore (locked)"        in_dir "$H" dotnet restore Harness.slnx --locked-mode --verbosity quiet
step "harness: build (warnings=errors)" in_dir "$H" dotnet build Harness.slnx --no-restore --nologo --verbosity quiet
step "harness: format check"            in_dir "$H" dotnet format Harness.slnx --verify-no-changes --no-restore --verbosity quiet
step "harness: tests (unit·integration·architecture)" in_dir "$H" dotnet test Harness.slnx --no-restore --nologo --verbosity quiet

# --- Python 공통 (poc_common: egress 정책) ---
P="$ROOT/services/py-common"
step "py-common: lockfile"       in_dir "$P" uv lock --check
step "py-common: ruff lint"      in_dir "$P" uv run --frozen ruff check .
step "py-common: ruff format"    in_dir "$P" uv run --frozen ruff format --check .
step "py-common: pyright strict" in_dir "$P" uv run --frozen pyright
step "py-common: pytest"         in_dir "$P" uv run --frozen pytest

# --- Python services ---
for svc in sentrysearch-service a2ui-service; do
  S="$ROOT/services/$svc"
  step "$svc: lockfile"        in_dir "$S" uv lock --check
  step "$svc: ruff lint"       in_dir "$S" uv run --frozen ruff check .
  step "$svc: ruff format"     in_dir "$S" uv run --frozen ruff format --check .
  step "$svc: pyright strict"  in_dir "$S" uv run --frozen pyright
  step "$svc: import-linter"   in_dir "$S" uv run --frozen lint-imports
  step "$svc: pytest (incl. contract drift, import boundaries)" in_dir "$S" uv run --frozen pytest
done

# --- 스크립트 ---
step "scripts: ruff (Python 스크립트)" in_dir "$ROOT/services/sentrysearch-service" \
  uv run --frozen ruff check --no-cache "$ROOT/scripts/fetch_public_videos.py" "$ROOT/scripts/build_video_library.py" "$ROOT/scripts/fetch_models.py" "$ROOT/scripts/bench_layout.py"
step "scripts: bash syntax" bash -c 'for f in "$0"/scripts/*.sh "$0"/scripts/lib/*.sh "$0"/deploy/poc "$0"/poc; do bash -n "$f" || exit 1; done' "$ROOT"

# --- 배포 실행기 (ADR-021): 표준 라이브러리만 쓰는 Python 3.12 스크립트 ---
step "deploy: launcher ruff" in_dir "$ROOT/services/py-common" \
  uv run --frozen ruff check --no-cache --config "$ROOT/deploy/ruff.toml" "$ROOT/deploy/launcher"
step "deploy: launcher pytest" in_dir "$ROOT/services/py-common" \
  uv run --frozen pytest -q -p no:cacheprovider "$ROOT/deploy/launcher/tests"

# --- Frontend ---
F="$ROOT/frontend"
step "frontend: typecheck (strict)"  in_dir "$F" pnpm --silent typecheck
step "frontend: oxlint"              in_dir "$F" pnpm --silent lint
step "frontend: dependency-cruiser"  in_dir "$F" pnpm --silent depcruise
step "frontend: vitest"              in_dir "$F" pnpm --silent test

echo
echo "━━━━━━━━ 요약"
printf '%s\n' "${RESULTS[@]}"
if [[ $FAILED -ne 0 ]]; then
  echo "verify: FAILED"
  exit 1
fi
echo "verify: OK"
