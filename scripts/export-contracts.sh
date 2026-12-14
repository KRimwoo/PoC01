#!/usr/bin/env bash
# 구현에서 OpenAPI 계약을 다시 생성한다. 결과 diff를 검토한 뒤 커밋한다.
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
source "$ROOT/scripts/lib/toolchain.sh"
for pair in "sentrysearch-service:sentrysearch_service" "a2ui-service:a2ui_service"; do
  svc="${pair%%:*}"; pkg="${pair##*:}"
  (cd "$ROOT/services/$svc" && uv run --frozen python -m "$pkg.export_openapi") > "$ROOT/contracts/$svc.openapi.json"
  echo "updated contracts/$svc.openapi.json"
done
(cd "$ROOT/services/sentrysearch-service" && uv run --frozen python -m sentrysearch_service.ingest_media --print-schema) \
  > "$ROOT/contracts/media-manifest.schema.json"
echo "updated contracts/media-manifest.schema.json"
(cd "$ROOT/harness" && HARNESS_UPDATE_CONTRACT=1 dotnet test Harness.slnx --nologo --verbosity quiet \
  --filter "FullyQualifiedName~ContractDriftTests" >/dev/null)
echo "updated contracts/harness.openapi.json"
