"""
Download each public dataset at a pinned revision, then write the normalised
`<slug>.jsonl` its adapter's `load` reads.

External datasets are never committed: their licences, and keeping benchmark
items out of anything a model is later trained on. Everything lands in the
data folder (`settings.EVAL_DATA_DIR`, default `Backend/.eval_data/`, which
`Backend/.gitignore` ignores). Point `EVAL_DATA_DIR` at another disk to keep
the ~500 MB of raw files off the system drive.

    raw/<slug>/...     the files as downloaded
    <slug>.jsonl       one normalised row per item (what `load` reads)
    nltk_data/         the sentence splitter IFEval's checker needs

Revisions are commit hashes, so a download is the same bytes every time; a
changed upstream file needs a deliberate bump in the adapter registry.
"""
from __future__ import annotations

import json
import os
from pathlib import Path

from django.conf import settings

#: Backend/ — the folder `.gitignore`'s `.eval_data/` rule applies under.
BACKEND_DIR = Path(__file__).resolve().parents[3]


def cache_dir() -> Path:
    path = Path(getattr(settings, 'EVAL_DATA_DIR', '') or '.eval_data')
    if not path.is_absolute():
        path = BACKEND_DIR / path
    path.mkdir(parents=True, exist_ok=True)
    return path


def nltk_dir() -> Path:
    return cache_dir() / 'nltk_data'


def use_nltk_data() -> None:
    """Let NLTK find the `punkt_tab` data in the data folder."""
    import nltk

    path = str(nltk_dir())
    if path not in nltk.data.path:
        nltk.data.path.insert(0, path)


def verify(path: Path, sha256: str) -> None:
    """Refuse on checksum mismatch."""
    import hashlib

    digest = hashlib.sha256(path.read_bytes()).hexdigest()
    if digest != sha256:
        raise ValueError(f'checksum mismatch for {path.name}: got {digest}, want {sha256}')


class Fetcher:
    """What an adapter's `prepare` uses to get its files, into `raw/<slug>/`."""

    def __init__(self, adapter, raw: Path):
        self.adapter = adapter
        self.raw = raw

    def hf(self, filename: str) -> Path:
        """One file of the adapter's Hugging Face dataset, at its revision."""
        adapter = self.adapter
        if adapter.gated and not os.environ.get('HF_TOKEN'):
            raise ValueError(
                f'{adapter.name} is gated: accept its terms on Hugging Face, put a '
                'read token in HF_TOKEN, and retry.'
            )
        dest = self.raw / filename
        if dest.exists():
            return dest
        try:
            from huggingface_hub import hf_hub_download
        except ImportError as exc:
            raise ValueError('huggingface_hub is required to fetch external data') from exc
        return Path(hf_hub_download(
            repo_id=adapter.hf_repo, filename=filename, repo_type='dataset',
            revision=adapter.revision or None, local_dir=str(self.raw),
        ))

    def url(self, url: str, name: str) -> Path:
        """A file from a fixed URL (a raw GitHub file at a commit)."""
        dest = self.raw / name
        if dest.exists():
            return dest
        import httpx

        dest.parent.mkdir(parents=True, exist_ok=True)
        response = httpx.get(url, follow_redirects=True, timeout=120)
        response.raise_for_status()
        dest.write_bytes(response.content)
        return dest


def fetch_hf(repo: str, filename: str, *, revision: str = '', gated: bool = False) -> Path:
    """One Hugging Face file into `raw/` (kept for the old call sites)."""
    from .base import Adapter

    adapter = Adapter(slug=repo.replace('/', '__'), name=repo, source_url='', licence='',
                      hf_repo=repo, revision=revision, gated=gated)
    return Fetcher(adapter, cache_dir() / 'raw' / adapter.slug).hf(filename)


def prepare(adapter, *, force: bool = False) -> tuple[Path, int]:
    """Download `adapter`'s files and write `<slug>.jsonl`. Returns (path, rows)."""
    out = cache_dir() / f'{adapter.slug}.jsonl'
    if out.exists() and not force:
        return out, sum(1 for line in out.read_text(encoding='utf-8').splitlines() if line.strip())
    if adapter.prepare is None:
        raise ValueError(f'{adapter.name} has no prepare step.')
    raw = cache_dir() / 'raw' / adapter.slug
    raw.mkdir(parents=True, exist_ok=True)
    rows = adapter.prepare(Fetcher(adapter, raw))
    tmp = out.with_suffix('.jsonl.tmp')
    with tmp.open('w', encoding='utf-8') as handle:
        for row in rows:
            handle.write(json.dumps(row, ensure_ascii=False) + '\n')
    tmp.replace(out)
    return out, len(rows)


def prepare_nltk() -> None:
    """IFEval's checker splits sentences with NLTK's `punkt_tab` (no pickle)."""
    import nltk

    nltk.download('punkt_tab', download_dir=str(nltk_dir()), quiet=True)


def read_rows(slug: str, cache=None) -> list[dict]:
    src = Path(str(cache or cache_dir())) / f'{slug}.jsonl'
    if not src.exists():
        return []
    return [json.loads(line) for line in src.read_text(encoding='utf-8').splitlines() if line.strip()]


__all__ = ['Fetcher', 'cache_dir', 'fetch_hf', 'nltk_dir', 'prepare', 'prepare_nltk',
           'read_rows', 'use_nltk_data', 'verify']
