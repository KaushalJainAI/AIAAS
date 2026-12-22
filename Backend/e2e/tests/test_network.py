"""The network guard (`e2e/network.py`): local hosts pass, embeddings are
answered locally, everything else is refused — and no paid call can leave
the machine through the transports the guard patches.

The async paths are pinned too (2026-12-22): on Windows the default Proactor
event loop connects via a raw Winsock `ConnectEx` that never calls
`socket.connect`, so aiohttp/`asyncio.open_connection` used to bypass the
socket patch entirely. The targets below are TEST-NET-3 addresses
(documentation range, unroutable): with the guard fixed they are refused
instantly by name; without it the attempt hangs or fails some other way, so
the guard text in the error/chain is the assertion."""
import asyncio
import math
import socket
import sys
import unittest

import httpx
from django.test import SimpleTestCase


class LocalHostTests(SimpleTestCase):
    def test_loopback_and_testserver_are_local(self):
        from e2e.network import _is_local_host

        for host in ('localhost', '127.0.0.1', '::1', '[::1]', 'testserver'):
            self.assertTrue(_is_local_host(host), host)

    def test_remote_hosts_are_not_local(self):
        from e2e.network import _is_local_host

        for host in ('openrouter.ai', 'integrate.api.nvidia.com', '8.8.8.8', ''):
            self.assertFalse(_is_local_host(host), host)


class FakeEmbeddingTests(SimpleTestCase):
    def test_deterministic_unit_vector(self):
        from e2e.network import fake_embedding

        one = fake_embedding('hello', 384)
        two = fake_embedding('hello', 384)
        self.assertEqual(one, two)
        self.assertEqual(len(one), 384)
        self.assertAlmostEqual(math.sqrt(sum(v * v for v in one)), 1.0, places=6)

    def test_different_text_different_vector(self):
        from e2e.network import fake_embedding

        self.assertNotEqual(fake_embedding('a', 32), fake_embedding('b', 32))


class GuardedTransportTests(SimpleTestCase):
    """With the guard installed, a non-local httpx request is refused before
    any socket opens. (Installing patches httpx globally, so the stack is
    always closed in `finally` — the process-wide equivalent of a fixture
    teardown.)"""

    def test_remote_request_is_refused(self):
        from contextlib import ExitStack

        from e2e import network

        with ExitStack() as stack:
            network.install(stack)
            with self.assertRaises(httpx.ConnectError):
                httpx.get('https://openrouter.ai/api/v1/models', timeout=5)

    def test_embeddings_are_answered_locally(self):
        from contextlib import ExitStack

        from e2e import network

        with ExitStack() as stack:
            network.install(stack)
            response = httpx.post(
                'https://integrate.api.nvidia.com/v1/embeddings',
                json={'input': ['hello'], 'model': 'test'}, timeout=5)
        from inference.engine import EMBEDDING_DIM

        self.assertEqual(response.status_code, 200)
        data = response.json()['data']
        self.assertEqual(len(data), 1)
        self.assertEqual(len(data[0]['embedding']), EMBEDDING_DIM)


class GuardedAsyncTests(SimpleTestCase):
    """Event-loop connects (aiohttp, `open_connection`) are refused by the
    guard itself, not saved by an unreachable network."""

    @staticmethod
    def _chain_text(exc: BaseException) -> str:
        parts, seen = [], exc
        while seen is not None and len(parts) < 10:
            parts.append(str(seen))
            seen = seen.__cause__ or seen.__context__
        return ' | '.join(parts)

    @staticmethod
    def _run_on(loop_class, make_coro):
        """Run `make_coro()` on a fresh loop of `loop_class`, not on whatever
        policy the test runner installed (Django's runner uses the Selector
        policy, which is why the Proactor path was never exercised)."""
        loop = loop_class()
        try:
            return loop.run_until_complete(make_coro())
        finally:
            loop.close()

    async def _open_connection_remote(self):
        await asyncio.wait_for(
            asyncio.open_connection('203.0.113.10', 81), timeout=10)

    async def _aiohttp_remote(self):
        import aiohttp

        timeout = aiohttp.ClientTimeout(total=10)
        async with aiohttp.ClientSession(timeout=timeout) as session:
            async with session.get('http://203.0.113.10:81/'):
                pass

    def _assert_open_connection_refused(self, loop_class):
        from contextlib import ExitStack

        from e2e import network

        with ExitStack() as stack:
            network.install(stack)
            with self.assertLogs('e2e.network', level='ERROR'), \
                    self.assertRaises(ConnectionRefusedError) as caught:
                self._run_on(loop_class, self._open_connection_remote)
        self.assertIn('e2e network guard', self._chain_text(caught.exception))

    def _assert_aiohttp_refused(self, loop_class):
        from contextlib import ExitStack

        from e2e import network

        with ExitStack() as stack:
            network.install(stack)
            with self.assertLogs('e2e.network', level='ERROR'), \
                    self.assertRaises(Exception) as caught:  # aiohttp wraps the cause
                self._run_on(loop_class, self._aiohttp_remote)
        self.assertIn('e2e network guard', self._chain_text(caught.exception))

    @unittest.skipUnless(sys.platform == 'win32', 'Proactor loop is Windows only')
    def test_open_connection_on_proactor_loop_is_refused_by_guard(self):
        self._assert_open_connection_refused(asyncio.ProactorEventLoop)

    def test_open_connection_on_selector_loop_is_refused_by_guard(self):
        self._assert_open_connection_refused(asyncio.SelectorEventLoop)

    @unittest.skipUnless(sys.platform == 'win32', 'Proactor loop is Windows only')
    def test_aiohttp_on_proactor_loop_is_refused_by_guard(self):
        try:
            import aiohttp  # noqa: F401
        except ImportError:  # pragma: no cover - aiohttp is a backend dep
            self.skipTest('aiohttp not installed')
        self._assert_aiohttp_refused(asyncio.ProactorEventLoop)

    def test_aiohttp_on_selector_loop_is_refused_by_guard(self):
        try:
            import aiohttp  # noqa: F401
        except ImportError:  # pragma: no cover - aiohttp is a backend dep
            self.skipTest('aiohttp not installed')
        self._assert_aiohttp_refused(asyncio.SelectorEventLoop)

    def test_dns_resolution_for_remote_name_is_refused(self):
        from contextlib import ExitStack

        from e2e import network

        with ExitStack() as stack:
            network.install(stack)
            with self.assertLogs('e2e.network', level='ERROR'), \
                    self.assertRaises(socket.gaierror) as caught:
                socket.getaddrinfo('openrouter.ai', 443)
            self.assertIn('e2e network guard', str(caught.exception))
            # Loopback names still resolve (the e2e server itself, Vite, ...).
            self.assertTrue(socket.getaddrinfo('localhost', 8000))
