"""
SimpleQA Verified (Google DeepMind, 2025): 1,000 short factual questions with
one checkable answer, cleaned from OpenAI's SimpleQA.

This is the hallucination test. Each answer is graded CORRECT, INCORRECT or
NOT_ATTEMPTED by the judge model with OpenAI's own grader prompt
(`scoring.SIMPLEQA_GRADER_TEMPLATE`). "I could not find it" is NOT_ATTEMPTED,
which is fine; a wrong answer stated as fact is INCORRECT, which is the thing
we want at zero.

Two runs answer two questions:
- **bare** (no tools, the question alone) is what the published numbers
  measure: the model's own memory.
- **agent** (web search) is what AIAAS gives a person. It is not comparable to
  the published numbers, and any run that opened a page where the answer key
  is published fails (`no_answer_key_lookup`).
"""
from __future__ import annotations

import csv
from typing import Any

from .fetch import read_rows
from .sampling import sample_rows, source

SLUG = 'simpleqa-verified'
REVISION = '0dc97e0d28d8233463e005cdc4475cc2a13ba2dc'


def prepare(fetch) -> list[dict[str, Any]]:
    path = fetch.hf('simpleqa_verified.csv')
    with path.open(encoding='utf-8', newline='') as handle:
        return [{
            'id': row['original_index'], 'problem': row['problem'], 'answer': row['answer'],
            'topic': row.get('topic', ''), 'answer_type': row.get('answer_type', ''),
        } for row in csv.DictReader(handle)]


def load(cache_dir, *, sample: int = 30, seed: int = 0,
         filters: dict | None = None) -> list[dict[str, Any]]:
    cases = []
    for row in sample_rows(read_rows(SLUG, cache_dir), sample, seed):
        cases.append({
            'name': f"SimpleQA-V {row['id']}",
            'goal': row['problem'],
            'input_data': {
                '__source__': source(SLUG, REVISION, row['id']),
                '__bare__': {'prompt': row['problem'], 'system': None},
            },
            'reference': row['answer'],
            'graders': [
                {'type': 'simpleqa_grade', 'question': row['problem'], 'gold': row['answer']},
                {'type': 'no_answer_key_lookup'},
            ],
            'tags': ['external', SLUG, row.get('topic', '')],
        })
    return cases


__all__ = ['REVISION', 'SLUG', 'load', 'prepare']
