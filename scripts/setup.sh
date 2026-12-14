#!/usr/bin/env bash
# lockfile 기준으로 의존성을 설치한다. lockfile을 갱신하지 않는다(재현성).
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
source "$ROOT/scripts/lib/toolchain.sh"

echo "== harness (dotnet restore, locked)"
(cd "$ROOT/harness" && dotnet restore Harness.slnx --locked-mode)

for svc in py-common sentrysearch-service a2ui-service; do
  echo "== services/$svc (uv sync, frozen)"
  extras=()
  # 실제 SentrySearch(MLX backend)는 Apple Silicon macOS에서만 설치한다 (pyproject optional extra "mlx").
  if [[ "$svc" == "sentrysearch-service" && "$(uname -s)" == "Darwin" && "$(uname -m)" == "arm64" ]]; then
    extras=(--extra mlx)
  fi
  (cd "$ROOT/services/$svc" && uv sync --frozen ${extras[@]+"${extras[@]}"})
done

echo "== frontend (pnpm install, frozen lockfile)"
(cd "$ROOT/frontend" && pnpm install --frozen-lockfile)

echo "== frontend E2E 브라우저 (Playwright가 버전을 고정한 Chromium, 이미 있으면 건너뜀)"
# Linux에서는 브라우저 실행에 필요한 OS 라이브러리도 함께 설치한다(--with-deps, 관리자 권한 필요할 수 있음).
if [[ "$(uname -s)" == "Linux" ]]; then
  (cd "$ROOT/frontend" && node_modules/.bin/playwright install --with-deps chromium)
else
  (cd "$ROOT/frontend" && node_modules/.bin/playwright install chromium)
fi
