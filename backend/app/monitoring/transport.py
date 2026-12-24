"""Destination-pinned HTTP probes; no caller-provided headers or response bodies."""
import asyncio
import ipaddress
import math
import socket
import ssl
from dataclasses import dataclass
from urllib.parse import urlsplit

import anyio
import httpcore
import httpx

from app.schemas.service import validate_target


class UnsafeTarget(Exception):
    pass


class DnsFailure(Exception):
    pass


@dataclass(frozen=True)
class ProbeResult:
    status_code: int


class _ClosingStream(httpcore.AsyncNetworkStream):
    """Close the underlying socket if cancellation interrupts a TLS handshake."""

    def __init__(self, stream: httpcore.AsyncNetworkStream):
        self._stream = stream

    async def read(self, max_bytes: int, timeout: float | None = None) -> bytes:
        return await self._stream.read(max_bytes, timeout)

    async def write(self, buffer: bytes, timeout: float | None = None) -> None:
        await self._stream.write(buffer, timeout)

    async def aclose(self) -> None:
        await self._stream.aclose()

    def get_extra_info(self, info: str):
        return self._stream.get_extra_info(info)

    async def start_tls(self, ssl_context: ssl.SSLContext, server_hostname: str | None = None,
                        timeout: float | None = None) -> httpcore.AsyncNetworkStream:
        try:
            return _ClosingStream(await self._stream.start_tls(ssl_context, server_hostname, timeout))
        except BaseException:
            # httpcore 1.0.9's AnyIO backend does not close on CancelledError.
            # Shield and bound cleanup before propagating the original failure.
            with anyio.move_on_after(1, shield=True):
                try:
                    await self._stream.aclose()
                except Exception:
                    pass
            raise


class _ClosingBackend(httpcore.AsyncNetworkBackend):
    def __init__(self):
        self._backend = httpcore.AnyIOBackend()

    async def connect_tcp(self, host, port, timeout=None, local_address=None, socket_options=None):
        stream = await self._backend.connect_tcp(host, port, timeout, local_address, socket_options)
        return _ClosingStream(stream)

    async def connect_unix_socket(self, path, timeout=None, socket_options=None):
        raise RuntimeError("Unix sockets are not supported")

    async def sleep(self, seconds):
        await self._backend.sleep(seconds)


def _http_transport() -> httpx.AsyncHTTPTransport:
    transport = httpx.AsyncHTTPTransport(trust_env=False)
    # This private integration point is pinned to the tested HTTPX/httpcore
    # versions. Fail closed if their pool layout changes.
    pool = getattr(transport, "_pool", None)
    if not isinstance(pool, httpcore.AsyncConnectionPool) or not hasattr(pool, "_network_backend"):
        raise RuntimeError("Unsupported HTTP transport implementation")
    pool._network_backend = _ClosingBackend()
    return transport


def public_address(value: str) -> str:
    if "%" in value:
        raise UnsafeTarget("Scoped destination addresses are not allowed")
    try:
        address = ipaddress.ip_address(value)
    except ValueError:
        raise UnsafeTarget("Invalid destination address") from None
    if isinstance(address, ipaddress.IPv6Address):
        # Transition mechanisms can conceal an IPv4 destination from IPv6 policy.
        if (address.ipv4_mapped or address.sixtofour or address.teredo or address.is_site_local
                or address in ipaddress.ip_network("64:ff9b::/96")
                or address in ipaddress.ip_network("64:ff9b:1::/48")):
            raise UnsafeTarget("IPv6 transition addresses are not allowed")
    if not address.is_global or address.is_multicast or address.is_reserved or address.is_unspecified:
        raise UnsafeTarget("Non-public destination is not allowed")
    return str(address)


class SecureHttpProbe:
    def __init__(self, max_dns_in_flight: int = 4, dns_timeout: float = 3.0):
        if not 1 <= max_dns_in_flight <= 32 or not math.isfinite(dns_timeout) or not 0 < dns_timeout <= 30:
            raise ValueError("Invalid DNS capacity or timeout")
        self._dns_slots = asyncio.Semaphore(max_dns_in_flight)
        self._dns_timeout = dns_timeout

    async def _resolve(self, host: str, port: int) -> list[str]:
        try:
            return [public_address(host)] if ipaddress.ip_address(host) else []
        except ValueError:
            pass
        loop = asyncio.get_running_loop()
        try:
            await asyncio.wait_for(self._dns_slots.acquire(), timeout=self._dns_timeout)
        except TimeoutError:
            raise DnsFailure("DNS resolution capacity unavailable") from None
        try:
            pending = asyncio.ensure_future(loop.getaddrinfo(host, port, type=socket.SOCK_STREAM))
        except BaseException:
            self._dns_slots.release()
            raise
        # A timed-out system resolver may continue in a thread. Retain the slot until
        # it actually finishes, so repeated timeouts cannot queue unbounded work.
        def release_slot(future):
            self._dns_slots.release()
            if not future.cancelled():
                future.exception()

        pending.add_done_callback(release_slot)
        try:
            answers = await asyncio.wait_for(asyncio.shield(pending), timeout=self._dns_timeout)
        except (TimeoutError, socket.gaierror, OSError):
            raise DnsFailure("DNS resolution failed") from None
        addresses = list(dict.fromkeys(public_address(answer[4][0]) for answer in answers))
        if not addresses:
            raise DnsFailure("DNS returned no addresses")
        return addresses

    async def get(self, target_url: str, timeout: float) -> ProbeResult:
        if not math.isfinite(timeout) or not 0 < timeout <= 30:
            raise ValueError("Timeout must be greater than zero and at most 30 seconds")
        try:
            validate_target(target_url)
        except ValueError:
            raise UnsafeTarget("Invalid target") from None
        parsed = urlsplit(target_url)
        host = parsed.hostname
        assert host is not None
        port = parsed.port or (443 if parsed.scheme == "https" else 80)
        async with asyncio.timeout(timeout):
            addresses = await self._resolve(host, port)
            # URL host is the validated numeric address. HTTPX cannot resolve the
            # original name again; Host and TLS SNI retain the original hostname.
            address = addresses[0]
            numeric_host = f"[{address}]" if ":" in address else address
            host_header = f"[{host}]" if ":" in host else host
            if parsed.port is not None:
                host_header += f":{parsed.port}"
            path = parsed.path or "/"
            if parsed.query:
                path += "?" + parsed.query
            url = f"{parsed.scheme}://{numeric_host}:{port}{path}"
            async with httpx.AsyncClient(transport=_http_transport(), trust_env=False, follow_redirects=False, timeout=timeout) as client:
                async with client.stream("GET", url, headers={"Host": host_header}, extensions={"sni_hostname": host}) as response:
                    return ProbeResult(status_code=response.status_code)
