"""외부 AI 접속(egress) 정책 판정 (ADR-006, DEPLOYMENT §3).

판정 기준은 backend나 provider 이름이 아니라 실제로 접속할 호스트다.
- local-only: loopback, 사설 IP 리터럴, AI_ALLOWED_HOSTS에 명시한 사내 호스트만 허용
- allowlist:  loopback과 AI_ALLOWED_HOSTS에 명시한 호스트만 허용
- public:     모든 호스트 허용 (명시적으로 설정한 경우에만)
정책이 설정되지 않으면 기본값 없이 오류다.
"""

from __future__ import annotations

import ipaddress
import os
from collections.abc import Mapping
from dataclasses import dataclass
from enum import StrEnum
from urllib.parse import urlsplit


class EgressPolicyError(ValueError):
    """정책 설정 오류 또는 정책 위반."""


class EgressMode(StrEnum):
    LOCAL_ONLY = "local-only"
    ALLOWLIST = "allowlist"
    PUBLIC = "public"


_LOOPBACK_NAMES = frozenset({"localhost"})


@dataclass(frozen=True)
class EgressPolicy:
    mode: EgressMode
    allowed_hosts: frozenset[str]

    @classmethod
    def from_env(cls, env: Mapping[str, str] | None = None) -> EgressPolicy:
        source = os.environ if env is None else env
        raw_mode = source.get("AI_EGRESS_POLICY", "").strip()
        if not raw_mode:
            raise EgressPolicyError("AI_EGRESS_POLICY가 설정되지 않았다 (local-only | allowlist | public).")
        try:
            mode = EgressMode(raw_mode)
        except ValueError as exc:
            raise EgressPolicyError(f"알 수 없는 AI_EGRESS_POLICY: {raw_mode!r}") from exc
        hosts = frozenset(
            h.strip().lower() for h in source.get("AI_ALLOWED_HOSTS", "").split(",") if h.strip()
        )
        return cls(mode=mode, allowed_hosts=hosts)

    def is_allowed_host(self, host: str) -> bool:
        normalized = host.strip().lower().rstrip(".")
        if not normalized:
            return False
        if self.mode is EgressMode.PUBLIC:
            return True
        if _is_loopback(normalized) or normalized in self.allowed_hosts:
            return True
        return self.mode is EgressMode.LOCAL_ONLY and _is_private_ip(normalized)

    def check_url(self, url: str, *, purpose: str) -> str:
        """URL의 호스트가 허용되면 호스트를 반환하고, 아니면 EgressPolicyError."""
        host = urlsplit(url).hostname
        if host is None:
            raise EgressPolicyError(f"{purpose}: URL에서 호스트를 찾을 수 없다: {url!r}")
        if not self.is_allowed_host(host):
            raise EgressPolicyError(
                f"{purpose}: 호스트 {host!r}는 AI_EGRESS_POLICY={self.mode.value}에서 허용되지 않는다."
            )
        return host

    def check_external_service(self, *, purpose: str, hosts: tuple[str, ...]) -> None:
        """URL 없이 고정된 외부 호스트로 접속하는 backend(gemini 등)를 검사한다."""
        denied = [h for h in hosts if not self.is_allowed_host(h)]
        if denied:
            raise EgressPolicyError(
                f"{purpose}: 외부 호스트 {denied}는 AI_EGRESS_POLICY={self.mode.value}에서 허용되지 않는다."
            )


def _parse_ip(host: str) -> ipaddress.IPv4Address | ipaddress.IPv6Address | None:
    try:
        return ipaddress.ip_address(host.strip("[]"))
    except ValueError:
        return None


def _is_loopback(host: str) -> bool:
    if host in _LOOPBACK_NAMES:
        return True
    ip = _parse_ip(host)
    return ip is not None and ip.is_loopback


def _is_private_ip(host: str) -> bool:
    ip = _parse_ip(host)
    return ip is not None and ip.is_private and not ip.is_unspecified and not ip.is_link_local
