"""
GAIA (Meta, Hugging Face): questions a general assistant should answer with
the web, files and reasoning. The public validation split has 165 questions
in three levels; its answers are public, the test split's are not.

Gated: accept the terms on Hugging Face and set HF_TOKEN before `--fetch`.

Graded by the leaderboard's own `question_scorer` on the text after the last
`FINAL ANSWER:`. Princeton's HAL ran agents on exactly this split, so its
table is the comparison (`published.py`).

Attachments: text files (csv, txt, json, ...) go into the workspace. Others
(xlsx, pdf, images, audio) are not handed over yet, so those questions are
still asked and usually fail. That keeps the score comparable with HAL, which
counts all 165; the scorecard also gives the score without them.
"""
from __future__ import annotations

from pathlib import Path
from typing import Any

from .fetch import read_rows
from .sampling import sample_rows, source

SLUG = 'gaia'
REVISION = '682dd723ee1e1697e00360edccf2366dc8418dd9'
TEXT_EXTS = ('.txt', '.csv', '.json', '.jsonld', '.py', '.md', '.xml', '.pdb', '.tsv')
MAX_ATTACHMENT_CHARS = 200_000

# The answer-format rules from the GAIA paper's system prompt: the scorer
# compares strings, so these decide whether a right answer is scored right.
GAIA_FORMAT = (
    'Finish your answer with: FINAL ANSWER: [YOUR FINAL ANSWER]. '
    'YOUR FINAL ANSWER should be a number OR as few words as possible OR a comma '
    'separated list of numbers and/or strings. If you are asked for a number, '
    "don't use comma to write your number neither use units such as $ or percent "
    "sign unless specified otherwise. If you are asked for a string, don't use "
    'articles, neither abbreviations (e.g. for cities), and write the digits in '
    'plain text unless specified otherwise. If you are asked for a comma separated '
    'list, apply the above rules depending of whether the element to be put in '
    'the list is a number or a string.'
)


def prepare(fetch) -> list[dict[str, Any]]:
    import pyarrow.parquet as pq

    table = pq.read_table(fetch.hf('2023/validation/metadata.parquet')).to_pylist()
    rows = []
    for item in table:
        name = str(item.get('file_name') or '')
        text, kind = '', ''
        if name:
            kind = 'text' if name.lower().endswith(TEXT_EXTS) else 'unsupported'
            if kind == 'text':
                raw = Path(fetch.hf(f'2023/validation/{name}')).read_bytes()
                text = raw.decode('utf-8', errors='replace')[:MAX_ATTACHMENT_CHARS]
        rows.append({
            'task_id': item['task_id'], 'question': item['Question'],
            'level': int(item['Level']), 'answer': str(item['Final answer']),
            'file_name': name, 'file_kind': kind, 'file_text': text,
        })
    return rows


def load(cache_dir, *, sample: int = 30, seed: int = 0,
         filters: dict | None = None) -> list[dict[str, Any]]:
    rows = read_rows(SLUG, cache_dir)
    level = (filters or {}).get('level')
    if level:
        rows = [r for r in rows if int(r['level']) == int(level)]
    cases = []
    for row in sample_rows(rows, sample, seed):
        name, kind = row.get('file_name') or '', row.get('file_kind') or ''
        files = {name: row['file_text']} if kind == 'text' else {}
        if kind == 'text':
            where = f'\n\nThe attached file is {{workspace}}/{name}.'
            bare_file = f'\n\nThe attached file {name}:\n{row["file_text"]}'
        elif kind == 'unsupported':
            where = f'\n\n(The question refers to an attached file, {name}, which was not provided.)'
            bare_file = where
        else:
            where = bare_file = ''
        tags = ['external', SLUG, f"level-{row['level']}"]
        if kind == 'unsupported':
            tags.append('attachment-unsupported')
        cases.append({
            'name': f"GAIA {row['task_id']}",
            'goal': f"{row['question']}{where}\n\n{GAIA_FORMAT}",
            'input_data': {
                '__workspace__': {'root': 'bench/gaia', 'files': files},
                '__source__': source(SLUG, REVISION, row['task_id']),
                '__bare__': {'prompt': f"{row['question']}{bare_file}", 'system': GAIA_FORMAT},
            },
            'reference': row['answer'],
            'graders': [
                {'type': 'gaia_scorer', 'value': row['answer']},
                {'type': 'no_answer_key_lookup'},
            ],
            'tags': tags,
        })
    return cases


__all__ = ['REVISION', 'SLUG', 'load', 'prepare']
