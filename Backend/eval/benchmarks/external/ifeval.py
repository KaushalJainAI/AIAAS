"""
IFEval (Google): 541 prompts with instructions a program can check ("no
commas", "at least 300 words", "wrap the answer in JSON").

Graded by Google's own checker (`ifeval_official/`), so prompt-level strict
accuracy here is the number papers and model cards quote. The bare control
sends the prompt alone, as the published runs do.
"""
from __future__ import annotations

from typing import Any

from .fetch import read_rows
from .sampling import sample_rows, source

SLUG = 'ifeval'
REVISION = '966cd89545d6b6acfd7638bc708b98261ca58e84'


def prepare(fetch) -> list[dict[str, Any]]:
    import json

    path = fetch.hf('ifeval_input_data.jsonl')
    rows = []
    for line in path.read_text(encoding='utf-8').splitlines():
        if not line.strip():
            continue
        item = json.loads(line)
        rows.append({
            'key': item['key'], 'prompt': item['prompt'],
            'instruction_id_list': item['instruction_id_list'],
            'kwargs': item['kwargs'],
        })
    return rows


def load(cache_dir, *, sample: int = 30, seed: int = 0,
         filters: dict | None = None) -> list[dict[str, Any]]:
    cases = []
    for row in sample_rows(read_rows(SLUG, cache_dir), sample, seed):
        if not row.get('prompt') or not row.get('instruction_id_list'):
            continue
        cases.append({
            'name': f"IFEval {row['key']}",
            'goal': row['prompt'],
            'input_data': {
                '__source__': source(SLUG, REVISION, row['key']),
                '__bare__': {'prompt': row['prompt'], 'system': None},
            },
            'reference': '',
            'graders': [{
                'type': 'ifeval_official',
                'instruction_ids': list(row['instruction_id_list']),
                'kwargs': list(row.get('kwargs') or []),
                'prompt': row['prompt'],
            }],
            'tags': ['external', SLUG],
        })
    return cases


__all__ = ['REVISION', 'SLUG', 'load', 'prepare']
