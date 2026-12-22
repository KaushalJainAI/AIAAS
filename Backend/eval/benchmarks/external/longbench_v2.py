"""
LongBench v2 (Tsinghua, 2024): 503 four-choice questions over long texts
(8k to 2M words). The "short" set (180 questions, under ~32k words) is the
default here.

This tests context handling. The agent gets the text as a file in its
workspace and must read it (by range, or with code), the way a person would
hand AIAAS a long document. The bare control gets the whole text inline, as
the published runs do.

Graded by the paper's own `extract_answer`: the letter after "The correct
answer is".
"""
from __future__ import annotations

from pathlib import Path
from typing import Any

from .fetch import cache_dir as _cache_dir
from .fetch import read_rows
from .sampling import sample_rows, source
from .scoring import LONGBENCH_BARE, LONGBENCH_QUESTION

SLUG = 'longbench-v2'
REVISION = '2b48e494f2c7a2f0af81aae178e05c7e1dde0fe9'


def prepare(fetch) -> list[dict[str, Any]]:
    import json

    items = json.loads(Path(fetch.hf('data.json')).read_text(encoding='utf-8'))
    contexts = fetch.raw / 'contexts'
    contexts.mkdir(parents=True, exist_ok=True)
    rows = []
    for item in items:
        (contexts / f"{item['_id']}.txt").write_text(item['context'], encoding='utf-8')
        rows.append({
            'id': item['_id'], 'domain': item['domain'], 'sub_domain': item['sub_domain'],
            'difficulty': item['difficulty'], 'length': item['length'],
            'question': item['question'], 'answer': item['answer'],
            'choices': {k: item[f'choice_{k}'] for k in 'ABCD'},
            'context_chars': len(item['context']),
        })
    return rows


def load(cache_dir=None, *, sample: int = 30, seed: int = 0,
         filters: dict | None = None) -> list[dict[str, Any]]:
    cache = cache_dir or _cache_dir()
    length = (filters or {}).get('length', 'short')
    rows = [r for r in read_rows(SLUG, cache) if not length or r['length'] == length]
    cases = []
    for row in sample_rows(rows, sample, seed):
        path = Path(str(cache)) / 'raw' / SLUG / 'contexts' / f"{row['id']}.txt"
        if not path.exists():
            continue
        context = path.read_text(encoding='utf-8')
        question = LONGBENCH_QUESTION.format(question=row['question'], **row['choices'])
        cases.append({
            'name': f"LongBench-v2 {row['id']}",
            'goal': (f'The text for this question is in {{workspace}}/document.txt. '
                     f'Read it before answering.\n\n{question}'),
            'input_data': {
                '__workspace__': {'root': 'bench/longbench', 'files': {'document.txt': context}},
                '__source__': source(SLUG, REVISION, row['id']),
                '__bare__': {'prompt': LONGBENCH_BARE.format(
                    context=context, question=row['question'], **row['choices']), 'system': None},
            },
            'reference': '',
            'graders': [{'type': 'choice_match', 'answer': row['answer']}],
            'tags': ['external', SLUG, row['length'], row['difficulty']],
        })
    return cases


__all__ = ['REVISION', 'SLUG', 'load', 'prepare']
