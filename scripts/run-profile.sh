#!/usr/bin/env bash
# 프로파일 실행: scripts/run-profile.sh mock|local-ai|gpu   (Ctrl-C로 종료)
set -euo pipefail
POC_ROOT="$(cd "$(dirname "$0")/.." && pwd)"
source "$POC_ROOT/scripts/lib/toolchain.sh"
source "$POC_ROOT/scripts/lib/stack.sh"
[[ $# -eq 1 ]] || { echo "사용법: $0 <mock|local-ai|gpu>" >&2; exit 2; }

stack_load_profile "$1"
trap stack_stop EXIT
trap 'exit 130' INT TERM
stack_start
echo
echo "열기: $STACK_URL   (mock 시나리오 예: $STACK_URL/?search=empty&llm=malformed)"
wait
