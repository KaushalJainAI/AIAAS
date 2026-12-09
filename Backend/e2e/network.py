"""
The e2e server's network guard: nothing leaves this machine.

The scripted model answers model calls on the shared client. Everything else
that would reach the internet is stopped here, at two heights:

* **httpx transports** (sync and async), which nearly all outbound code uses.
  A request to this machine passes through. A request to an embeddings
  endpoint (`inference/engine.py::RemoteEmbedder`) is answered locally with a
  deterministic vector, so an uploaded file is indexed and searchable without
  NVIDIA. Any other host raises `httpx.ConnectError` naming it.
* **Sockets**, for code that does not use httpx: `socket.connect` to a
  non-loopback address raises `ConnectionRefusedError`.

A flow that needs some outside service gets a local answer added here, never a
real call.
"""
from __future__ import annotations

import hashlib
import ipaddress
import json
import logging
import socket
from contextlib import ExitStack
from unittest import mock

import httpx

logger = logging.getLogger(__name__)

_LOCAL_NAMES = frozenset({"localhost", "testserver"})


def _is_local_host(host: str) -> bool:
    host = (host or "").strip("[]").lower()
    if host in _LOCAL_NAMES:
        return True
    try:
        return ipaddress.ip_address(host).is_loopback
    except ValueError:
        return False


def fake_embedding(text: str, dim: int) -> list[float]:
    """A unit vector that depends only on the text, so search is stable."""
    seed = hashlib.sha256(text.encode("utf-8", "replace")).digest()
    values: list[float] = []
    counter = 0
    while len(values) < dim:
        block = hashlib.sha256(seed + counter.to_bytes(4, "big")).digest()
        values.extend((b - 127.5) / 127.5 for b in block)
        counter += 1
    values = values[:dim]
    norm = sum(v * v for v in values) ** 0.5 or 1.0
    return [v / norm for v in values]


def _embeddings_response(request: httpx.Request) -> httpx.Response:
    from inference.engine import EMBEDDING_DIM

    body = json.loads(request.read() or b"{}")
    inputs = body.get("input") or []
    if isinstance(inputs, str):
        inputs = [inputs]
    data = [{"index": i, "embedding": fake_embedding(str(t), EMBEDDING_DIM)}
            for i, t in enumerate(inputs)]
    return httpx.Response(200, json={"data": data, "model": body.get("model", "")},
                          request=request)


def _refuse(request: httpx.Request) -> httpx.ConnectError:
    logger.error("[e2e] Blocked outbound request to %s", request.url.host)
    return httpx.ConnectError(
        f"e2e network guard: {request.url.host} is not reachable from a flow test",
        request=request,
    )


def install(stack: ExitStack) -> None:
    """Guard the network until `stack` closes."""
    real_sync = httpx.HTTPTransport.handle_request
    real_async = httpx.AsyncHTTPTransport.handle_async_request

    def handle_request(self, request: httpx.Request) -> httpx.Response:
        if _is_local_host(request.url.host):
            return real_sync(self, request)
        if request.url.path.endswith("/embeddings"):
            return _embeddings_response(request)
        raise _refuse(request)

    async def handle_async_request(self, request: httpx.Request) -> httpx.Response:
        if _is_local_host(request.url.host):
            return await real_async(self, request)
        if request.url.path.endswith("/embeddings"):
            await request.aread()
            return _embeddings_response(request)
        raise _refuse(request)

    real_connect = socket.socket.connect
    real_connect_ex = socket.socket.connect_ex

    def _check(address) -> None:
        if isinstance(address, tuple) and address and not _is_local_host(str(address[0])):
            logger.error("[e2e] Blocked socket connection to %s", address[0])
            raise ConnectionRefusedError(
                f"e2e network guard: {address[0]} is not reachable from a flow test")

    def connect(self, address):
        _check(address)
        return real_connect(self, address)

    def connect_ex(self, address):
        _check(address)
        return real_connect_ex(self, address)

    stack.enter_context(mock.patch.object(httpx.HTTPTransport, "handle_request", handle_request))
    stack.enter_context(mock.patch.object(
        httpx.AsyncHTTPTransport, "handle_async_request", handle_async_request))
    stack.enter_context(mock.patch.object(socket.socket, "connect", connect))
    stack.enter_context(mock.patch.object(socket.socket, "connect_ex", connect_ex))
