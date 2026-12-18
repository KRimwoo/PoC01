#!/usr/bin/env bash
# 배포 묶음 만들기 (ADR-021): scripts/package.sh <linux-x86_64|darwin-arm64> [--out <폴더>]
#   → dist/sentrysearch-poc-<target>-<version>.tar.gz
#   --out: 압축하지 않고 지정한 폴더에 묶음을 만든다 (저장소 루트의 ./poc가 쓴다).
# 묶음에 미리 넣는 것: Harness(.NET 런타임 포함 단일 실행 파일), 빌드된 화면(web/), 서비스 소스와 uv.lock, 설정 템플릿.
# 대상 장비에서 첫 실행 때 받는 것: uv, Python 3.12, 서비스 의존성(잠금 파일 그대로). 모델 가중치와 영상은 넣지 않는다.
set -euo pipefail
POC_ROOT="$(cd "$(dirname "$0")/.." && pwd)"
source "$POC_ROOT/scripts/lib/toolchain.sh"

target="${1:-}"
out=""
if [[ "${2:-}" == "--out" && -n "${3:-}" ]]; then out="$3"; elif [[ $# -ne 1 ]]; then target=""; fi
case "$target" in
  linux-x86_64) rid=linux-x64; backend=local; extra=cuda; profile=gpu; device=cuda; cuda_devices=0 ;;
  darwin-arm64) rid=osx-arm64; backend=mlx; extra=mlx; profile=local-ai; device=any; cuda_devices= ;;
  *) echo "사용법: $0 <linux-x86_64|darwin-arm64> [--out <폴더>]" >&2; exit 2 ;;
esac

version="$(git -C "$POC_ROOT" describe --always --dirty)"
uv_version="$(uv --version | awk '{print $2}')"
name="sentrysearch-poc-$target"
dist="$POC_ROOT/dist"
stage="${out:-$dist/$name}"
rm -rf "$stage"
mkdir -p "$stage"
echo "[package] $name ($version)"

# 폴더 복사(제외 목록 포함). rsync는 Linux 서버에 없는 경우가 많아 tar만 쓴다.
copy_tree() {
  local src="$1" dst="$2"; shift 2
  local excludes=() pattern
  for pattern in "$@"; do excludes+=("--exclude=$pattern"); done
  mkdir -p "$dst"
  tar -C "$src" "${excludes[@]}" -cf - . | tar -C "$dst" -xf -
}

echo "[package] Harness: dotnet publish ($rid, self-contained, single file)"
# RID를 지정한 publish는 packages.lock.json을 다시 쓴다. 저장소의 잠금 파일을 건드리지 않도록 사본에서 빌드한다.
build="$dist/.build-harness-$target"
rm -rf "$build"
copy_tree "$POC_ROOT/harness" "$build" bin obj
(cd "$build" && dotnet publish src/Harness.Api/Harness.Api.csproj -c Release -r "$rid" \
  --self-contained true -p:PublishSingleFile=true -p:DebugType=none --nologo --verbosity quiet \
  -o "$stage/harness")
rm -rf "$build"

echo "[package] 화면: vite build"
(cd "$POC_ROOT/frontend" && pnpm install --frozen-lockfile --silent && pnpm run --silent build >/dev/null)
cp -R "$POC_ROOT/frontend/dist" "$stage/web"

echo "[package] 서비스 소스와 잠금 파일"
mkdir -p "$stage/services"
for svc in py-common a2ui-service sentrysearch-service; do
  copy_tree "$POC_ROOT/services/$svc" "$stage/services/$svc" .venv tests __pycache__ '.*_cache' .pytest_cache
done

echo "[package] 설정 템플릿"
mkdir -p "$stage/config" "$stage/catalogs/video/v1" "$stage/launcher"
# 실행기는 표준 라이브러리만 쓰므로 수집 설정을 JSON으로 바꿔 넣는다 (JSON은 YAML이기도 해서 서비스도 그대로 읽는다).
uv run --quiet --no-project --no-config --python 3.12 --with pyyaml==6.0.4 python -I -c \
  'import json, sys, yaml; json.dump(yaml.safe_load(open(sys.argv[1])), open(sys.argv[2], "w"), indent=2, ensure_ascii=False)' \
  "$POC_ROOT/config/media/default.yaml" "$stage/config/media.json"
cp "$POC_ROOT/catalogs/video/v1/catalog.json" "$stage/catalogs/video/v1/"
cp "$POC_ROOT/deploy/launcher/poc_launcher.py" "$POC_ROOT/deploy/launcher/setup.html" "$stage/launcher/"
cp "$POC_ROOT/deploy/poc" "$stage/poc"
cp "$POC_ROOT/deploy/README.md" "$stage/README.md"
sed -e "s/@EMBEDDING_DEVICE@/$device/" -e "s/@CUDA_VISIBLE_DEVICES@/$cuda_devices/" \
  "$POC_ROOT/deploy/poc.example.toml" > "$stage/poc.example.toml"
cat > "$stage/bundle.json" <<JSON
{
  "target": "$target",
  "version": "$version",
  "uvVersion": "$uv_version",
  "embeddingBackend": "$backend",
  "pythonExtra": "$extra",
  "harnessProfile": "$profile"
}
JSON

if [[ -n "$out" ]]; then
  echo "[package] 완료: $stage"
  exit 0
fi
tarball="$dist/$name-$version.tar.gz"
tar -C "$dist" -czf "$tarball" "$name"
echo "[package] 완료: $tarball ($(du -h "$tarball" | cut -f1))"
