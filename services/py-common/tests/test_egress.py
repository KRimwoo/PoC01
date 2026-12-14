import pytest

from poc_common.egress import EgressMode, EgressPolicy, EgressPolicyError


def policy(mode: str, hosts: str = "") -> EgressPolicy:
    return EgressPolicy.from_env({"AI_EGRESS_POLICY": mode, "AI_ALLOWED_HOSTS": hosts})


def test_missing_policy_is_an_error_not_a_default() -> None:
    with pytest.raises(EgressPolicyError, match="설정되지 않았다"):
        EgressPolicy.from_env({})


def test_unknown_policy_is_rejected() -> None:
    with pytest.raises(EgressPolicyError, match="알 수 없는"):
        EgressPolicy.from_env({"AI_EGRESS_POLICY": "open"})


@pytest.mark.parametrize("host", ["localhost", "127.0.0.1", "::1", "10.1.2.3", "192.168.0.5", "gpu-host"])
def test_local_only_allows_loopback_private_and_listed_hosts(host: str) -> None:
    assert policy("local-only", "gpu-host").is_allowed_host(host)


@pytest.mark.parametrize(
    "host", ["api.openai.com", "8.8.8.8", "generativelanguage.googleapis.com", "169.254.1.1"]
)
def test_local_only_rejects_public_hosts(host: str) -> None:
    assert not policy("local-only").is_allowed_host(host)


def test_allowlist_rejects_private_ip_not_listed() -> None:
    p = policy("allowlist", "gpu-host")
    assert p.mode is EgressMode.ALLOWLIST
    assert p.is_allowed_host("gpu-host")
    assert p.is_allowed_host("127.0.0.1")
    assert not p.is_allowed_host("10.1.2.3")


def test_public_allows_any_host() -> None:
    assert policy("public").is_allowed_host("api.openai.com")


def test_check_url_reports_host_and_rejects_external() -> None:
    p = policy("local-only")
    assert p.check_url("http://127.0.0.1:11434/api", purpose="llm") == "127.0.0.1"
    with pytest.raises(EgressPolicyError, match=r"api\.example\.com"):
        p.check_url("https://api.example.com/v1", purpose="llm")


def test_check_url_without_host_is_an_error() -> None:
    with pytest.raises(EgressPolicyError, match="호스트를 찾을 수 없다"):
        policy("public").check_url("not a url", purpose="llm")


def test_external_service_hosts_are_checked() -> None:
    with pytest.raises(EgressPolicyError, match="generativelanguage"):
        policy("local-only").check_external_service(
            purpose="gemini", hosts=("generativelanguage.googleapis.com",)
        )
    policy("public").check_external_service(purpose="gemini", hosts=("generativelanguage.googleapis.com",))
