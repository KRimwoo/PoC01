# CLAUDE.md — 지속 준수 규칙

이 저장소에서 작업하는 모든 에이전트와 개발자가 지켜야 할 핵심 규칙이다. 상세 설계는 `docs/`를 따른다.

## 1. 프로젝트 요약
- 목적: SentrySearch 영상 검색 + A2UI 동적 UI 기반 연구용 End-to-End 프로토타입 (`PROJECT_BRIEF.md`).
- 구조: React Renderer → ASP.NET Core Harness → (a2ui-service, sentrysearch-service: Python FastAPI) → vLLM / SentrySearch.
- 상세: `docs/ARCHITECTURE.md`, 계약: `docs/CONTRACTS.md`, 진행: `docs/PLAN.md`.

## 2. 아키텍처 규칙 (위반 시 검사가 실패해야 함)
1. Renderer(`frontend/`)는 Harness API만 호출한다. Python 서비스·vLLM·SentrySearch를 직접 호출하지 않는다.
2. Harness만 서비스(a2ui-service, sentrysearch-service)를 호출한다. 서비스끼리 서로 호출하지 않는다. (a2ui-service → LLM 호출은 예외)
3. 영상 파일 경로는 Harness 밖(브라우저)으로 노출하지 않는다. 브라우저는 `matchRef`만 안다.
4. 서비스 간 계약의 단일 원천은 `contracts/`다. 계약을 바꾸면 OpenAPI/Schema를 먼저 수정하고 양쪽 구현과 계약 테스트를 함께 갱신한다.
5. GPU 의존성(torch, CUDA, MLX)은 `services/sentrysearch-service/` 환경에만 둔다.
6. 공통 플랫폼 코드와 영상 검색 특화 코드를 분리한다. 공통 모듈이 영상 특화 모듈을 import하지 않는다.

## 3. Mock / Real 규칙
- Mock은 Real과 **동일한 HTTP 계약**을 따르는 provider 모드로만 구현한다.
- `gpu` 프로파일에서 mock provider가 감지되면 Harness는 기동을 실패해야 한다. 묵시적 Mock 대체 금지.
- sentrysearch-service는 기동 시 backend를 명시 초기화한다. 외부 API backend(gemini, qwen-cloud, litellm)는 명시적 허용 설정 없이는 기동을 거부한다.

## 3.1 AI 모델 설정 규칙 (ADR-006)
- 모델명·모델 경로·서버 주소·backend·device·추론 파라미터를 코드에 하드코딩하지 않는다. `config/llm/`, `config/embedding/` 설정으로만 받는다.
- Provider 기본값·자동 대체 체인을 만들지 않는다. 설정 누락이나 검증 실패는 기동 실패다.
- 외부 AI API 허용 여부는 실제 접속 호스트와 `AI_EGRESS_POLICY`로 판정한다.
- 임베딩 모델·차원·양자화·청크 설정을 바꾸면 재인덱싱이 필요하다. `index-manifest.json` 불일치를 우회하는 코드를 쓰지 않는다.
- vLLM 요청은 sampling 파라미터를 전부 명시한다.

## 4. 공식 SDK 사용 원칙
- 공식 SDK(`a2ui-agent-sdk`, `@a2ui/react`, `@a2ui/web_core`)가 제공하는 파싱·검증·컴파일·렌더링을 재구현하지 않는다.
- 실험 패키지(`a2ui-agent-experimental`)는 버전을 고정하고, 사용 지점을 어댑터 한 곳으로 모은다.
- 확인하지 않은 SDK 기능을 가정하지 않는다. 새로 확인한 사실은 `docs/references/`에 버전·commit과 함께 기록한다.

## 5. 코드 품질
- TypeScript strict, C# Nullable + TreatWarningsAsErrors, Python pyright strict.
- 외부에서 들어오는 JSON(LLM 출력, 서비스 응답, 브라우저 요청)은 반드시 런타임 스키마 검증.
- 존재하지 않는 근거 참조(matchRef 등)를 다른 참조로 임의 대체하지 않는다. 검증 실패는 오류로 처리한다.
- 초기부터 과도한 추상화를 도입하지 않는다. 두 번째 구현이 실제로 생길 때 인터페이스를 추출한다(Provider 경계는 예외: 처음부터 존재).

## 6. 보안·데이터
- 실제 시험영상, 내부 로그, 비밀정보, 모델 가중치, 실행 산출물(인덱스, 벤치마크 결과, DB)은 Git에 등록하지 않는다(`.gitignore`).
- 초기에는 합성 데이터와 공개 라이선스 자료만 사용한다.
- 서비스 주소·포트·모델명·경로는 설정 파일/환경변수로 관리하고 코드에 하드코딩하지 않는다.
- Linux 기존 환경(SentrySearch, vLLM, A2UI 관련 설치)은 승인 없이 변경하지 않는다. 조사는 읽기 전용으로만 한다.

## 7. 완료 조건 (Definition of Done)
각 작업 단위는 다음을 모두 만족해야 완료로 본다.
1. `scripts/verify.sh` 통과 (빌드, 린트, 타입검사, 단위·계약·아키텍처 테스트).
2. 변경된 동작에 대한 테스트 추가 (정상 + 최소 1개 오류 경로).
3. 계약 변경 시 `contracts/`와 `docs/CONTRACTS.md` 갱신.
4. `docs/PLAN.md` 진행 상태 갱신, 설계 변경 시 ADR 추가.
5. 측정하지 않은 수치를 결과로 기록하지 않는다.

## 7.1 명령
- 설치: `scripts/setup.sh` · 통합 검증: `scripts/verify.sh` · 계약 갱신: `scripts/export-contracts.sh`
- 도구 경로는 `scripts/lib/toolchain.sh`가 해결한다. 스크립트에 머신별 경로를 하드코딩하지 않는다.
- 계층 경계를 넘어 공유하는 C# 값은 `const`가 아닌 `static readonly`로 선언한다(NetArchTest가 인라인된 const를 볼 수 없음).

## 8. 문서 작성
- 문서와 응답은 한국어, 코드 식별자와 기술 용어는 영어 관례를 따른다.
- 확정 요구사항 / 설계 후보 / 연구 가설 / 추가 확인 사항을 구분해 표기한다.
