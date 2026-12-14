#!/usr/bin/env bash
# 도구 경로를 찾아 PATH에 등록하고 최소 버전을 검증한다. 다른 스크립트가 source한다.
# 머신별 경로를 하드코딩하지 않기 위해 환경변수 → 표준 설치 위치 순으로 탐색한다.
set -euo pipefail

_die() { echo "[toolchain] $*" >&2; exit 1; }

_major() { "$1" "${@:2}" 2>/dev/null | sed -E 's/^[^0-9]*([0-9]+).*/\1/' | head -1; }

# --- .NET SDK (global.json이 정확한 SDK를 고정) ---
for d in "${DOTNET_ROOT:-}" "$HOME/.dotnet" "/usr/local/share/dotnet" "/usr/share/dotnet"; do
  if [[ -n "$d" && -x "$d/dotnet" ]] && "$d/dotnet" --list-sdks 2>/dev/null | grep -q '^10\.'; then
    export DOTNET_ROOT="$d"; export PATH="$d:$PATH"; break
  fi
done
command -v dotnet >/dev/null && dotnet --list-sdks | grep -q '^10\.' || _die ".NET 10 SDK를 찾을 수 없음 (DOTNET_ROOT 지정 또는 설치 필요)"
export DOTNET_CLI_TELEMETRY_OPTOUT=1 DOTNET_NOLOGO=1

# --- Node 22+ ---
if [[ "$(_major node -v)" -lt 22 ]] 2>/dev/null || ! command -v node >/dev/null; then
  for d in "${NODE22_HOME:-}/bin" "/opt/homebrew/opt/node@22/bin" "/usr/local/opt/node@22/bin"; do
    if [[ -x "$d/node" ]]; then export PATH="$d:$PATH"; break; fi
  done
fi
[[ "$(_major node -v)" -ge 22 ]] || _die "Node 22 이상 필요 (현재: $(node -v 2>/dev/null || echo 없음)). NODE22_HOME 지정 가능"

command -v pnpm >/dev/null || _die "pnpm 필요"
command -v uv >/dev/null || _die "uv 필요"
