"""
Install the scripted model and the network guard into a long-running process.

`install()` is what `e2e_serve` and `seed_e2e` call before anything else. It
puts two things in place for the life of the process:

1. **The scripted model** (`llm/testing.py`), with one `always(respond)` step
   from `e2e/script.py`, on the shared HTTP client every model call uses. The
   kit patches every module that already imported `shared_client`, and
   `workflow_backend.httpclient.shared_client` itself, so a module imported
   later picks up the scripted one too.
2. **The network guard** (`e2e/network.py`): no connection leaves this machine.
   A call that is not a model call, such as the embeddings API, is answered
   locally or refused, never sent.

Both refuse to install outside `settings/e2e.py` (`e2e/safety.py`).
"""
from __future__ import annotations

import asyncio
import json
import logging
from contextlib import ExitStack

import httpx

from llm.testing import ScriptedModel, always

from . import network, safety, script

logger = logging.getLogger(__name__)


class FlowModel(ScriptedModel):
    """The scripted model, with the slow replies `script.delay_for` asks for."""

    async def _handle(self, request: httpx.Request) -> httpx.Response:
        await request.aread()
        if request.url.path.endswith("/chat/completions"):
            try:
                body = json.loads(request.content or b"{}")
            except ValueError:
                body = {}
            delay = script.delay_for(body)
            if delay:
                await asyncio.sleep(delay)
        response = await super()._handle(request)
        # A long-running server must not stop answering because one call went
        # wrong: forget the problem once it is logged, so the next flow starts
        # clean. (In a unit test the kit keeps it and fails the test.)
        if self._problem:
            logger.error("[e2e] scripted model: %s", self._problem)
            self._problem = None
        return response


def install(stack: ExitStack) -> FlowModel:
    """Install the guard and the scripted model until `stack` closes."""
    safety.require_e2e_settings()
    network.install(stack)
    model = FlowModel([always(script.respond)])
    stack.enter_context(model.installed())
    logger.warning("[e2e] Scripted model installed: no provider will be called.")
    return model
