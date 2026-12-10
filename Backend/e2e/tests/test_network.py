"""The network guard (`e2e/network.py`): local hosts pass, embeddings are
answered locally, everything else is refused — and no paid call can leave
the machine through the transports the guard patches."""
import math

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
