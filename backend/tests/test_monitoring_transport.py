import asyncio
import socket

import httpx
import pytest

from app.monitoring.transport import DnsFailure, SecureHttpProbe, UnsafeTarget, public_address


@pytest.mark.parametrize("address", ["127.0.0.1", "10.0.0.1", "169.254.169.254", "224.0.0.1", "::1", "::ffff:8.8.8.8", "2002:7f00:1::", "64:ff9b::a00:1", "fec0::1", "2001:4860::1%eth0"])
def test_unsafe_address_fails_closed(address):
    with pytest.raises(UnsafeTarget):
        public_address(address)


@pytest.mark.parametrize("address", ["8.8.8.8", "2606:4700:4700::1111"])
def test_public_address_is_canonical(address):
    assert public_address(address) == address


@pytest.mark.parametrize("timeout", [0, -1, 31, float("inf"), float("nan")])
def test_request_timeout_must_be_bounded(timeout):
    with pytest.raises(ValueError):
        asyncio.run(SecureHttpProbe().get("https://example.com/", timeout))


@pytest.mark.parametrize("capacity,timeout", [(0, 1), (33, 1), (1, 0), (1, float("inf"))])
def test_dns_capacity_and_timeout_must_be_bounded(capacity, timeout):
    with pytest.raises(ValueError):
        SecureHttpProbe(max_dns_in_flight=capacity, dns_timeout=timeout)


def test_unknown_http_transport_fails_closed(monkeypatch):
    from app.monitoring.transport import _http_transport

    monkeypatch.setattr(httpx, "AsyncHTTPTransport", lambda **kwargs: object())
    with pytest.raises(RuntimeError, match="Unsupported HTTP transport"):
        _http_transport()


def test_dns_mixed_answers_rejected(monkeypatch):
    async def check():
        loop = asyncio.get_running_loop()

        async def resolve(*args, **kwargs):
            return [(socket.AF_INET, socket.SOCK_STREAM, 6, "", ("8.8.8.8", 443)),
                    (socket.AF_INET, socket.SOCK_STREAM, 6, "", ("10.0.0.1", 443))]

        monkeypatch.setattr(loop, "getaddrinfo", resolve)
        with pytest.raises(UnsafeTarget):
            await SecureHttpProbe().get("https://example.com/", 2)

    asyncio.run(check())


def test_dns_failure(monkeypatch):
    async def check():
        loop = asyncio.get_running_loop()

        async def resolve(*args, **kwargs):
            raise socket.gaierror("failed")

        monkeypatch.setattr(loop, "getaddrinfo", resolve)
        with pytest.raises(DnsFailure):
            await SecureHttpProbe().get("https://example.com/", 2)

    asyncio.run(check())


def test_request_pins_address_and_retains_host_and_sni(monkeypatch):
    seen = {}

    async def check():
        probe = SecureHttpProbe()

        async def resolve(host, port):
            seen["resolved"] = (host, port)
            return ["8.8.8.8"]

        def handle(request):
            seen["request"] = request
            return httpx.Response(302, headers={"Location": "http://127.0.0.1/"})

        original_client = httpx.AsyncClient

        def client(**kwargs):
            seen["options"] = kwargs
            kwargs.pop("transport")
            return original_client(transport=httpx.MockTransport(handle), **kwargs)

        monkeypatch.setattr(probe, "_resolve", resolve)
        monkeypatch.setattr(httpx, "AsyncClient", client)
        result = await probe.get("https://example.com/path?x=1", 2)
        assert result.status_code == 302

    asyncio.run(check())
    assert seen["resolved"] == ("example.com", 443)
    assert seen["request"].url.host == "8.8.8.8"
    assert seen["request"].headers["host"] == "example.com"
    assert seen["request"].extensions["sni_hostname"] == "example.com"
    assert seen["options"]["trust_env"] is False
    assert seen["options"]["follow_redirects"] is False
