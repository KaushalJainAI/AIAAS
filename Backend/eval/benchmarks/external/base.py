"""Adapter dataclass. Registration is the schema."""
from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Callable


@dataclass(frozen=True, slots=True)
class Adapter:
    slug: str
    name: str
    source_url: str
    licence: str
    hf_repo: str = ''
    #: A commit hash: the same bytes on every download.
    revision: str = ''
    agent: str = 'assistant'
    group: str = 'external'
    default_sample: int = 30
    #: Needs HF_TOKEN and accepted terms.
    gated: bool = False
    #: Never print the item or its answer in a committed scorecard (every
    #: external set is treated this way; GAIA asks for it explicitly).
    redact_gold: bool = True
    #: The metric the published numbers use, in words, for the scorecard.
    metric: str = ''
    #: Rough tokens one case costs (agent, bare), for the cost estimate.
    est_tokens: tuple[int, int] = (20_000, 1_000)
    #: Pass bar for the suite verdict. External suites are measured, not gated.
    pass_threshold: float = 0.5
    #: `prepare(fetcher) -> rows`: download + normalise (see `fetch.py`).
    prepare: Callable[..., list[dict[str, Any]]] | None = None
    #: `load(cache_dir, *, sample, seed, filters) -> cases`.
    load: Callable[..., list[dict[str, Any]]] | None = None


__all__ = ['Adapter']
