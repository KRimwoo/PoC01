#!/usr/bin/env bash
# 프로파일 설정으로 4개 프로세스(sentrysearch-service, a2ui-service, Harness, Vite)를 띄우고 정리한다.
# scripts/run-profile.sh, scripts/e2e.sh 가 source한다. toolchain.sh를 먼저 source해야 한다.
# macOS 기본 bash 3.2와 호환되게 작성한다 (음수 배열 인덱스, 연관 배열 사용 금지).

STACK_PIDS=()

stack_load_profile() {
  local profile="$1" file="$POC_ROOT/config/profiles/$1.env"
  [[ -f "$file" ]] || { echo "[stack] 프로파일 설정 없음: $file (템플릿: $file.example)" >&2; return 1; }
  export POC_ROOT
  set -a
  # shellcheck disable=SC1090
  source "$file"
  set +a
  STACK_PROFILE="$profile"
  local required=(POC_DATA_DIR VIDEO_ROOT SENTRYSEARCH_PORT A2UI_PORT HARNESS_PORT FRONTEND_PORT AI_EGRESS_POLICY
    MEDIA_WORK_DIR MEDIA_CONFIG MEDIA_MANIFEST EMBEDDING_CONFIG LLM_CONFIG A2UI_CATALOGS Harness__Profile Harness__EgressPolicy Services__SentrySearchService
    Services__A2uiService Storage__DatabasePath Media__VideoRoot Media__WorkRoot Media__ManifestPath)
  local name missing=0
  for name in "${required[@]}"; do
    if [[ -z "${!name:-}" ]]; then echo "[stack] 필수 설정 누락: $name ($file)" >&2; missing=1; fi
  done
  [[ $missing -eq 0 ]] || return 1
  [[ "$Harness__Profile" == "$profile" ]] || { echo "[stack] Harness__Profile($Harness__Profile) ≠ $profile" >&2; return 1; }
  STACK_LOG_DIR="$POC_DATA_DIR/logs"
  mkdir -p "$POC_DATA_DIR" "$STACK_LOG_DIR"
}

_stack_spawn() {
  local name="$1" dir="$2"; shift 2
  (cd "$dir" && exec "$@") >"$STACK_LOG_DIR/$name.log" 2>&1 &
  STACK_LAST_PID=$!
  STACK_PIDS+=("$STACK_LAST_PID")
  echo "[stack] $name 시작 (pid $STACK_LAST_PID, log $STACK_LOG_DIR/$name.log)"
}

_stack_wait_http() {
  local name="$1" url="$2" pid="$3" deadline=$((SECONDS + ${4:-120}))
  until curl -fsS -o /dev/null "$url" 2>/dev/null; do
    if ! kill -0 "$pid" 2>/dev/null; then
      echo "[stack] $name 기동 실패. 로그 마지막 줄:" >&2; tail -20 "$STACK_LOG_DIR/$name.log" >&2; return 1
    fi
    if ((SECONDS > deadline)); then echo "[stack] $name 준비 시간 초과: $url" >&2; return 1; fi
    sleep 0.5
  done
  echo "[stack] $name 준비됨: $url"
}

_stack_python() {
  local svc="$1" pkg="$2" port="$3" dir="$POC_ROOT/services/$1"
  [[ -x "$dir/.venv/bin/python" ]] || { echo "[stack] $svc 가상환경 없음 (scripts/setup.sh 실행)" >&2; return 1; }
  # worker는 1개로 고정한다: 모델을 프로세스당 한 번만 로딩한다 (ARCHITECTURE §4.1).
  _stack_spawn "$svc" "$dir" "$dir/.venv/bin/python" -m uvicorn --factory "$pkg.main:create_app" \
    --host 127.0.0.1 --port "$port" --workers 1 --log-level info
  _stack_wait_http "$svc" "http://127.0.0.1:$port/health/ready" "$STACK_LAST_PID" 300
}

stack_start() {
  echo "[stack] 프로파일: $STACK_PROFILE"
  # 이미 떠 있는 다른 스택에 붙어 엉뚱한 코드를 검증하지 않도록, 포트가 하나라도 사용 중이면 시작하지 않는다.
  local port busy=()
  for port in "$SENTRYSEARCH_PORT" "$A2UI_PORT" "$HARNESS_PORT" "$FRONTEND_PORT"; do
    if lsof -nP -iTCP:"$port" -sTCP:LISTEN -t >/dev/null 2>&1; then busy+=("$port"); fi
  done
  if [[ ${#busy[@]} -gt 0 ]]; then
    echo "[stack] 포트 사용 중: ${busy[*]}. 실행 중인 스택을 먼저 종료한다." >&2
    return 1
  fi
  (cd "$POC_ROOT/harness" && dotnet build src/Harness.Api/Harness.Api.csproj --nologo --verbosity quiet) || return 1
  _stack_python sentrysearch-service sentrysearch_service "$SENTRYSEARCH_PORT" || return 1
  _stack_python a2ui-service a2ui_service "$A2UI_PORT" || return 1

  # Harness 썸네일용 ffmpeg (ADR-011): 수집·인덱싱과 같은 패키지 엔진(imageio-ffmpeg)의 실행 파일을 쓴다.
  # 그 엔진은 미디어 엔진 환경(sentrysearch-service venv, ADR-009)에만 설치되어 있으므로 그 경로를 조회한다.
  # 시스템 ffmpeg로 대체하지 않는다. Harness는 기동 시 절대 경로·존재 여부를 다시 검사한다.
  if [[ -z "${Media__FfmpegPath:-}" ]]; then
    Media__FfmpegPath=$("$POC_ROOT/services/sentrysearch-service/.venv/bin/python" -I -c \
      'from imageio_ffmpeg import get_ffmpeg_exe; print(get_ffmpeg_exe())') \
      || { echo "[stack] 패키지 ffmpeg 경로를 찾지 못했다. scripts/setup.sh를 먼저 실행한다." >&2; return 1; }
    export Media__FfmpegPath
  fi
  local api="$POC_ROOT/harness/src/Harness.Api"
  ASPNETCORE_URLS="http://127.0.0.1:$HARNESS_PORT" ASPNETCORE_ENVIRONMENT=Production \
    _stack_spawn harness "$api" dotnet "$api/bin/Debug/net10.0/Harness.Api.dll"
  _stack_wait_http harness "http://127.0.0.1:$HARNESS_PORT/health/ready" "$STACK_LAST_PID" 120 || return 1

  HARNESS_URL="http://127.0.0.1:$HARNESS_PORT" \
    _stack_spawn frontend "$POC_ROOT/frontend" "$POC_ROOT/frontend/node_modules/.bin/vite" \
    --host 127.0.0.1 --port "$FRONTEND_PORT" --strictPort
  _stack_wait_http frontend "http://127.0.0.1:$FRONTEND_PORT/" "$STACK_LAST_PID" 60 || return 1
  STACK_URL="http://127.0.0.1:$FRONTEND_PORT"
}

# 이 스크립트가 띄운 프로세스만 종료한다.
stack_stop() {
  local pid
  [[ ${#STACK_PIDS[@]} -gt 0 ]] || return 0
  for pid in "${STACK_PIDS[@]}"; do kill "$pid" 2>/dev/null || true; done
  for pid in "${STACK_PIDS[@]}"; do wait "$pid" 2>/dev/null || true; done
  STACK_PIDS=()
}
