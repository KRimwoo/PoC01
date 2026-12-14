#!/usr/bin/env bash
# lockfile 기준으로 의존성을 설치한다. lockfile을 갱신하지 않는다(재현성).
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
source "$ROOT/scripts/lib/toolchain.sh"

echo "== harness (dotnet restore, locked)"
(cd "$ROOT/harness" && dotnet restore Harness.slnx --locked-mode)

for svc in py-common sentrysearch-service a2ui-service; do
  echo "== services/$svc (uv sync, frozen)"
  (cd "$ROOT/services/$svc" && uv sync --frozen)
done

echo "== frontend (pnpm install, frozen lockfile)"
(cd "$ROOT/frontend" && pnpm install --frozen-lockfile)

echo "== frontend E2E 브라우저 (Playwright Chromium, 이미 있으면 건너뜀)"
(cd "$ROOT/frontend" && node_modules/.bin/playwright install chromium)
