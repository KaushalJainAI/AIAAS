"""
InfiAgent-DABench: 257 data-analysis questions over 52 real CSV files, each
with closed-form answers in `@name[value]` form.

Graded by the paper's own matcher (`eval_closed_form.py`): every named value
must match exactly, or as a float within 1e-6. "Accuracy by question" (all of
a question's values right) is the headline metric.

The agent gets the CSV in its workspace and works on it with
`run_python_on_files`. The bare control gets the first 30,000 characters of the
CSV inline: that is what a model without tools can see.
"""
from __future__ import annotations

from typing import Any

from .fetch import cache_dir as _cache_dir
from .fetch import read_rows
from .sampling import sample_rows, source

SLUG = 'dabench'
REVISION = '3d6c4a70198e0a41fadf539f5b43c88b8c1a2d9c'  # InfiAgent/InfiAgent main
BASE = f'https://raw.githubusercontent.com/InfiAgent/InfiAgent/{REVISION}/examples/DA-Agent/data'
BARE_CSV_CHARS = 30_000


def _jsonl(path) -> list[dict]:
    import json

    return [json.loads(line) for line in path.read_text(encoding='utf-8').splitlines() if line.strip()]


def prepare(fetch) -> list[dict[str, Any]]:
    from urllib.parse import quote

    questions = _jsonl(fetch.url(f'{BASE}/da-dev-questions.jsonl', 'da-dev-questions.jsonl'))
    labels = {row['id']: row['common_answers']
              for row in _jsonl(fetch.url(f'{BASE}/da-dev-labels.jsonl', 'da-dev-labels.jsonl'))}
    for name in sorted({q['file_name'] for q in questions}):
        fetch.url(f'{BASE}/da-dev-tables/{quote(name)}', f'tables/{name}')
    return [{
        'id': q['id'], 'question': q['question'], 'constraints': q.get('constraints', ''),
        'format': q.get('format', ''), 'file_name': q['file_name'], 'level': q.get('level', ''),
        'concepts': q.get('concepts', []), 'labels': labels[q['id']],
    } for q in questions if q['id'] in labels]


def _table(cache, name: str) -> str:
    from pathlib import Path

    raw = (Path(str(cache)) / 'raw' / SLUG / 'tables' / name).read_bytes()
    try:
        return raw.decode('utf-8')
    except UnicodeDecodeError:
        # Lossless for any byte string; the characters are what pandas reads.
        return raw.decode('latin-1')


def load(cache_dir=None, *, sample: int = 30, seed: int = 0,
         filters: dict | None = None) -> list[dict[str, Any]]:
    cache = cache_dir or _cache_dir()
    cases = []
    for row in sample_rows(read_rows(SLUG, cache), sample, seed):
        try:
            table = _table(cache, row['file_name'])
        except FileNotFoundError:
            continue
        ask = (f"Question: {row['question']}\nConstraints: {row['constraints']}\n"
               f"Format: {row['format']}")
        cases.append({
            'name': f"DABench {row['id']}",
            'goal': (f"{ask}\n\nThe data is in {{workspace}}/{row['file_name']}. "
                     'Give your final answer in exactly the format above.'),
            'input_data': {
                '__workspace__': {'root': 'bench/dabench', 'files': {row['file_name']: table}},
                '__source__': source(SLUG, REVISION, row['id']),
                '__bare__': {
                    'prompt': (f"{ask}\n\nThe data file {row['file_name']} "
                               f"(first {BARE_CSV_CHARS:,} characters):\n{table[:BARE_CSV_CHARS]}"),
                    'system': None,
                },
            },
            'reference': '',
            'graders': [{'type': 'dabench_answers', 'labels': row['labels']}],
            'tags': ['external', SLUG, f"level-{row.get('level') or '?'}"],
        })
    return cases


__all__ = ['REVISION', 'SLUG', 'load', 'prepare']
