"""Socket-level transport tests. Loopback exceptions are confined to this module."""
import asyncio
import datetime
import socket
import ssl
import time
from contextlib import asynccontextmanager

import httpx
import pytest
from cryptography import x509
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import rsa
from cryptography.x509.oid import NameOID

import app.monitoring.transport as transport
from app.monitoring.transport import DnsFailure, SecureHttpProbe


@pytest.fixture(scope="module")
def certificates(tmp_path_factory, request):
    directory = tmp_path_factory.mktemp("ephemeral-tls")
    def remove_certificates():
        for filename in ("monitor.example.pem", "monitor.example.key", "unrelated.example.pem", "unrelated.example.key", "ca.pem"):
            (directory / filename).unlink(missing_ok=True)
        directory.rmdir()
    request.addfinalizer(remove_certificates)
    now = datetime.datetime.now(datetime.timezone.utc)
    ca_key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    ca_name = x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, "DeployWatch test CA")])
    ca = (x509.CertificateBuilder().subject_name(ca_name).issuer_name(ca_name)
          .public_key(ca_key.public_key()).serial_number(x509.random_serial_number())
          .not_valid_before(now - datetime.timedelta(minutes=1))
          .not_valid_after(now + datetime.timedelta(days=1))
          .add_extension(x509.BasicConstraints(ca=True, path_length=0), critical=True)
          .sign(ca_key, hashes.SHA256()))
    contexts = {}
    for hostname in ("monitor.example", "unrelated.example"):
        key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
        cert = (x509.CertificateBuilder()
                .subject_name(x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, hostname)]))
                .issuer_name(ca_name).public_key(key.public_key())
                .serial_number(x509.random_serial_number())
                .not_valid_before(now - datetime.timedelta(minutes=1))
                .not_valid_after(now + datetime.timedelta(days=1))
                .add_extension(x509.SubjectAlternativeName([x509.DNSName(hostname)]), critical=False)
                .sign(ca_key, hashes.SHA256()))
        cert_file = directory / (hostname + ".pem")
        key_file = directory / (hostname + ".key")
        cert_file.write_bytes(cert.public_bytes(serialization.Encoding.PEM))
        key_file.write_bytes(key.private_bytes(serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8, serialization.NoEncryption()))
        server_context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
        server_context.load_cert_chain(str(cert_file), str(key_file))
        contexts[hostname] = server_context
    ca_file = directory / "ca.pem"
    ca_file.write_bytes(ca.public_bytes(serialization.Encoding.PEM))
    contexts["client"] = ssl.create_default_context(cafile=str(ca_file))
    return contexts


@asynccontextmanager
async def server(handler, ssl_context=None):
    writers = set()

    async def tracked_handler(reader, writer):
        writers.add(writer)
        try:
            await handler(reader, writer)
        finally:
            writers.discard(writer)

    listener = await asyncio.start_server(tracked_handler, "127.0.0.1", 0, ssl=ssl_context)
    try:
        yield listener.sockets[0].getsockname()[1]
    finally:
        listener.close()
        for writer in list(writers):
            writer.close()
        await asyncio.wait_for(listener.wait_closed(), 2)


def allow_test_loopback(monkeypatch):
    """Permit exactly our listener only within a test, not via app configuration."""
    original = transport.public_address
    monkeypatch.setattr(transport, "public_address", lambda value: value if value == "127.0.0.1" else original(value))


def test_real_http_pin_no_reresolution_redirect_proxy_and_cleanup(monkeypatch):
    async def check():
        allow_test_loopback(monkeypatch)
        monkeypatch.setenv("HTTP_PROXY", "http://127.0.0.1:1")
        monkeypatch.setenv("ALL_PROXY", "http://127.0.0.1:1")
        monkeypatch.setenv("NO_PROXY", "")
        monkeypatch.setenv("no_proxy", "")
        received = []
        closed = asyncio.Event()

        async def handler(reader, writer):
            try:
                received.append(await reader.readuntil(b"\r\n\r\n"))
                writer.write(b"HTTP/1.1 302 Found\r\nLocation: http://127.0.0.1:1/\r\nContent-Length: 100000000\r\n\r\n")
                await writer.drain()
                await reader.read()
                closed.set()
            finally:
                writer.close()
                await writer.wait_closed()

        async with server(handler) as port:
            loop = asyncio.get_running_loop()
            original_resolver = loop.getaddrinfo
            resolutions = []

            async def changing_dns(host, port, *args, **kwargs):
                if host == "monitor.example":
                    resolutions.append(host)
                    address = "127.0.0.1" if len(resolutions) == 1 else "127.0.0.2"
                    return [(socket.AF_INET, socket.SOCK_STREAM, 6, "", (address, port))]
                return await original_resolver(host, port, *args, **kwargs)

            monkeypatch.setattr(loop, "getaddrinfo", changing_dns)
            result = await SecureHttpProbe().get(f"http://monitor.example:{port}/health", 3)
            assert result.status_code == 302
            await asyncio.wait_for(closed.wait(), 2)
            assert resolutions == ["monitor.example"]
            assert len(received) == 1
            assert b"GET /health HTTP/1.1\r\n" in received[0]
            assert f"host: monitor.example:{port}\r\n".encode() in received[0].lower()

    asyncio.run(check())


def test_distinct_hosts_use_separate_connections(monkeypatch):
    async def check():
        connections = []

        async def handler(reader, writer):
            try:
                connections.append(await reader.readuntil(b"\r\n\r\n"))
                writer.write(b"HTTP/1.1 200 OK\r\nContent-Length: 0\r\n\r\n")
                await writer.drain()
                await reader.read()
            finally:
                writer.close()
                await writer.wait_closed()

        async with server(handler) as port:
            probe = SecureHttpProbe()

            async def resolve(host, port):
                return ["127.0.0.1"]

            monkeypatch.setattr(probe, "_resolve", resolve)
            assert (await probe.get(f"http://first.example:{port}/", 3)).status_code == 200
            assert (await probe.get(f"http://second.example:{port}/", 3)).status_code == 200
            assert len(connections) == 2
            assert f"host: first.example:{port}\r\n".encode() in connections[0].lower()
            assert f"host: second.example:{port}\r\n".encode() in connections[1].lower()

    asyncio.run(check())


@pytest.mark.parametrize("certificate,trusted,success", [
    ("monitor.example", True, True),
    ("unrelated.example", True, False),
    ("monitor.example", False, False),
])
def test_real_tls_sni_hostname_and_trust(monkeypatch, certificates, certificate, trusted, success):
    async def check():
        allow_test_loopback(monkeypatch)
        monkeypatch.setenv("HTTPS_PROXY", "http://127.0.0.1:1")
        monkeypatch.setenv("NO_PROXY", "")
        monkeypatch.setenv("no_proxy", "")
        seen_sni = []
        server_context = certificates[certificate]
        server_context.set_servername_callback(lambda ssl_object, name, context: seen_sni.append(name))
        client_context = certificates["client"]
        assert client_context.check_hostname and client_context.verify_mode == ssl.CERT_REQUIRED
        if trusted:
            def verified_test_context(verify, cert, trust_env):
                assert verify is True and trust_env is False
                return client_context
            monkeypatch.setattr("httpx._transports.default.create_ssl_context", verified_test_context)

        async def handler(reader, writer):
            try:
                await reader.readuntil(b"\r\n\r\n")
                writer.write(b"HTTP/1.1 200 OK\r\nContent-Length: 0\r\nConnection: close\r\n\r\n")
                await writer.drain()
            finally:
                writer.close()
                await writer.wait_closed()

        async with server(handler, server_context) as port:
            loop = asyncio.get_running_loop()
            original = loop.getaddrinfo
            names = []

            async def resolve(host, port, *args, **kwargs):
                if host == "monitor.example":
                    names.append(host)
                    return [(socket.AF_INET, socket.SOCK_STREAM, 6, "", ("127.0.0.1", port))]
                return await original(host, port, *args, **kwargs)

            monkeypatch.setattr(loop, "getaddrinfo", resolve)
            if success:
                assert (await SecureHttpProbe().get(f"https://monitor.example:{port}/", 3)).status_code == 200
            else:
                with pytest.raises(httpx.ConnectError) as error:
                    await SecureHttpProbe().get(f"https://monitor.example:{port}/", 3)
                assert "certificate verify failed" in str(error.value).lower()
            assert names == ["monitor.example"]
            assert seen_sni == ["monitor.example"]

    asyncio.run(check())


def test_oversized_incomplete_response_headers_are_rejected(monkeypatch):
    async def check():
        allow_test_loopback(monkeypatch)
        closed = asyncio.Event()

        async def handler(reader, writer):
            try:
                await reader.readuntil(b"\r\n\r\n")
                writer.write(b"HTTP/1.1 200 OK\r\nX-Large: " + b"x" * (110 * 1024))
                await writer.drain()
                await reader.read()
            except (ConnectionError, OSError):
                pass
            finally:
                writer.close()
                try:
                    await writer.wait_closed()
                except (ConnectionError, OSError):
                    pass
                closed.set()

        async with server(handler) as port:
            probe = SecureHttpProbe()

            async def resolve(host, port):
                return ["127.0.0.1"]

            monkeypatch.setattr(probe, "_resolve", resolve)
            with pytest.raises(httpx.RemoteProtocolError):
                await probe.get(f"http://monitor.example:{port}/", 3)
            await asyncio.wait_for(closed.wait(), 2)

    asyncio.run(check())


@pytest.mark.parametrize("tls_stall", [False, True])
def test_real_socket_stalls_obey_total_timeout(monkeypatch, tls_stall):
    async def check():
        allow_test_loopback(monkeypatch)
        closed = asyncio.Event()

        async def handler(reader, writer):
            try:
                await reader.read()
            finally:
                writer.close()
                await writer.wait_closed()
                closed.set()

        async with server(handler) as port:
            probe = SecureHttpProbe()

            async def resolve(host, port):
                return ["127.0.0.1"]

            monkeypatch.setattr(probe, "_resolve", resolve)
            scheme = "https" if tls_stall else "http"
            started = time.monotonic()
            with pytest.raises((TimeoutError, httpx.TimeoutException)):
                await probe.get(f"{scheme}://monitor.example:{port}/", 0.4)
            assert time.monotonic() - started < 3
            await asyncio.wait_for(closed.wait(), 2)

    asyncio.run(check())


def test_dns_timeout_retains_capacity_until_resolver_finishes(monkeypatch):
    async def check():
        loop = asyncio.get_running_loop()
        release = asyncio.Event()
        calls = 0

        async def stalled(*args, **kwargs):
            nonlocal calls
            calls += 1
            await release.wait()
            return [(socket.AF_INET, socket.SOCK_STREAM, 6, "", ("8.8.8.8", 443))]

        monkeypatch.setattr(loop, "getaddrinfo", stalled)
        probe = SecureHttpProbe(max_dns_in_flight=1, dns_timeout=0.05)
        with pytest.raises(DnsFailure):
            await probe._resolve("monitor.example", 443)
        with pytest.raises(DnsFailure):
            await probe._resolve("monitor.example", 443)
        assert calls == 1
        release.set()
        await asyncio.sleep(0.05)
        assert await probe._resolve("monitor.example", 443) == ["8.8.8.8"]

    asyncio.run(check())


def test_stalled_connect_is_cancelled(monkeypatch):
    async def check():
        cancelled = asyncio.Event()

        async def stalled_connect(self, *args, **kwargs):
            try:
                await asyncio.Event().wait()
            finally:
                cancelled.set()

        probe = SecureHttpProbe()

        async def resolve(host, port):
            return ["8.8.8.8"]

        monkeypatch.setattr(probe, "_resolve", resolve)
        monkeypatch.setattr("httpcore._backends.anyio.AnyIOBackend.connect_tcp", stalled_connect)
        started = time.monotonic()
        with pytest.raises((TimeoutError, httpx.TimeoutException)):
            await probe.get("http://monitor.example/", 0.2)
        assert time.monotonic() - started < 3
        assert cancelled.is_set()

    asyncio.run(check())


def test_external_cancellation_closes_socket_during_tls(monkeypatch):
    async def check():
        handshake_started = asyncio.Event()
        closed = asyncio.Event()

        async def handler(reader, writer):
            try:
                await reader.read(1)
                handshake_started.set()
                await reader.read()
                closed.set()
            finally:
                writer.close()
                await writer.wait_closed()

        async with server(handler) as port:
            probe = SecureHttpProbe()

            async def resolve(host, port):
                return ["127.0.0.1"]

            monkeypatch.setattr(probe, "_resolve", resolve)
            task = asyncio.create_task(probe.get(f"https://monitor.example:{port}/", 10))
            await asyncio.wait_for(handshake_started.wait(), 3)
            task.cancel()
            with pytest.raises(asyncio.CancelledError):
                await task
            await asyncio.wait_for(closed.wait(), 2)

    asyncio.run(check())
