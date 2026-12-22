"""
Our public-benchmark results beside the published ones, for the scorecard.

Kept apart from `report.py` because it is the one place that knows each
benchmark's extra metrics (IFEval loose, SimpleQA's three labels, GAIA without
the attachments we cannot hand over) and the rules for an honest comparison:

- A score is shown with its 95% interval (Wilson). With 30 questions the
  interval is about ±17 points, so "we beat X" is only said when the whole
  interval is above X.
- Our **bare** run is compared only with published bare-model numbers, our
  **agent** run only with published agent numbers (`published.py::compare`).
"""
from __future__ import annotations

import math
import re
from collections import defaultdict

from . import ADAPTERS
from .published import NOT_INCLUDED, for_benchmark


def wilson(k: int, n: int, z: float = 1.96) -> tuple[float, float]:
    """95% interval for k successes in n, as fractions."""
    if n <= 0:
        return 0.0, 0.0
    p = k / n
    centre = (p + z * z / (2 * n)) / (1 + z * z / n)
    half = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / (1 + z * z / n)
    return max(0.0, centre - half), min(1.0, centre + half)


def slug_of(row: dict) -> str:
    """The adapter slug of a scorecard row (`ext-<slug>` is the suite's third tag)."""
    tags = list(getattr(row.get('run') and row['run'].suite, 'tags', None) or [])
    for tag in tags:
        if str(tag).startswith('ext-'):
            return str(tag)[4:]
    return ''


def _detail(result, grader: str) -> str:
    for grade in result.grades or []:
        if grade.get('type') == grader:
            return str(grade.get('detail') or '')
    return ''


def _kv(text: str, key: str) -> str | None:
    match = re.search(rf'\b{key}=(\S+)', text or '')
    return match.group(1) if match else None


def _passed(result) -> bool:
    return bool(getattr(result, 'final_passed', None))


def _case_tags(result) -> list[str]:
    case = getattr(result, 'case', None)
    return list(getattr(case, 'tags', None) or [])


def measure(slug: str, results: list) -> dict:
    """The numbers one run (or several attempts) of one benchmark produced."""
    n = len(results)
    k = sum(1 for r in results if _passed(r))
    out: dict = {'n': n, 'k': k, 'score': (k / n) if n else 0.0, 'ci': wilson(k, n),
                 'errors': sum(1 for r in results if r.status == 'error'),
                 'key_lookups': sum(1 for r in results
                                    if 'answer-key host' in _detail(r, 'no_answer_key_lookup'))}
    if slug == 'ifeval':
        loose = sum(1 for r in results if _kv(_detail(r, 'ifeval_official'), 'loose') == '1')
        out['extra'] = f'loose {loose / n:.0%}' if n else ''
    elif slug == 'simpleqa-verified':
        labels = [(_kv(_detail(r, 'simpleqa_grade'), 'label') or 'UNGRADED') for r in results]
        correct = labels.count('CORRECT')
        wrong = labels.count('INCORRECT')
        skipped = labels.count('NOT_ATTEMPTED')
        attempted = correct + wrong
        given = correct / attempted if attempted else 0.0
        share = correct / n if n else 0.0
        f1 = 2 * given * share / (given + share) if given + share else 0.0
        out.update(correct=correct, incorrect=wrong, not_attempted=skipped, f1=f1)
        out['extra'] = (f'correct {correct}, **wrong {wrong}**, declined {skipped}, '
                        f'F1 {f1:.0%}, wrong when it answered {wrong / attempted:.0%}'
                        if attempted else f'declined {skipped}')
    elif slug == 'gaia':
        usable = [r for r in results if 'attachment-unsupported' not in _case_tags(r)]
        k_usable = sum(1 for r in usable if _passed(r))
        levels = defaultdict(lambda: [0, 0])
        for r in results:
            for tag in _case_tags(r):
                if tag.startswith('level-'):
                    levels[tag][1] += 1
                    levels[tag][0] += int(_passed(r))
        parts = [f'{lvl.replace("level-", "L")} {a}/{b}' for lvl, (a, b) in sorted(levels.items())]
        if len(usable) != n:
            parts.append(f'without unreadable attachments {k_usable}/{len(usable)}')
        out['extra'] = ', '.join(parts)
    elif slug == 'dabench':
        sub_right = sub_total = 0
        for r in results:
            frac = _kv(_detail(r, 'dabench_answers'), 'sub') or '0/0'
            a, _, b = frac.partition('/')
            sub_right += int(a or 0)
            sub_total += int(b or 0)
        out['extra'] = f'by sub-question {sub_right / sub_total:.0%}' if sub_total else ''
    elif slug == 'longbench-v2':
        unanswered = sum(1 for r in results if _kv(_detail(r, 'choice_match'), 'pred') == 'none')
        out['extra'] = f'no letter given {unanswered}'
    else:
        out['extra'] = ''
    return out


def _pct(x: float) -> str:
    return f'{x * 100:.1f}%'


def _verdict(ours: dict, refs: list[dict]) -> str:
    if not refs or not ours['n']:
        return ''
    low, high = ours['ci']
    best = refs[0]
    above = [r for r in refs if low * 100 > r['score']]
    below = [r for r in refs if high * 100 < r['score']]
    if low * 100 > best['score']:
        return f"above every published row here, including {best['model']} ({best['score']:.1f})"
    parts = []
    if above:
        top = max(above, key=lambda r: r['score'])
        parts.append(f"above {top['model']} ({top['score']:.1f})")
    if below:
        bottom = min(below, key=lambda r: r['score'])
        parts.append(f"below {bottom['model']} ({bottom['score']:.1f})")
    within = [r for r in refs if r not in above and r not in below]
    if within:
        parts.append('too close to call against ' + ', '.join(
            f"{r['model']} ({r['score']:.1f})" for r in within[:3]))
    return '; '.join(parts)


def section(rows: list[dict]) -> list[str]:
    """Markdown for the scorecard's 'Public benchmarks' section."""
    by_slug: dict[str, dict[str, list]] = defaultdict(lambda: defaultdict(list))
    models: dict[tuple[str, str], str] = {}
    for row in rows:
        slug = slug_of(row)
        if not slug:
            continue
        mode = row.get('mode') or 'agent'
        by_slug[slug][mode].extend(row['results'])
        models[(slug, mode)] = row.get('model', '-')
    if not by_slug:
        return []
    out = [
        '## Public benchmarks, against published results', '',
        'Each benchmark is scored with its authors\' own scorer. **Bare** is the model '
        'alone, with the prompt the published runs used; **agent** is the same model '
        'inside AIAAS. Bare is compared only with published bare-model numbers, agent '
        'only with published agent numbers. Intervals are 95% (Wilson): a difference '
        'inside them is noise, not a result.', '',
    ]
    for slug, modes in by_slug.items():
        adapter = ADAPTERS.get(slug)
        name = adapter.name if adapter else slug
        out += [f'### {name}', '', f"*Metric:* {adapter.metric if adapter else '-'}", '',
                '| Run | Model | n | Score | 95% interval | More | Errors | Answer-key lookups |',
                '|---|---|---|---|---|---|---|---|']
        measured = {}
        for mode in ('agent', 'bare'):
            if mode not in modes:
                continue
            m = measure(slug, modes[mode])
            measured[mode] = m
            low, high = m['ci']
            out.append(f"| {mode} | `{models[(slug, mode)]}` | {m['n']} | **{_pct(m['score'])}** | "
                       f"{_pct(low)} to {_pct(high)} | {m['extra'] or '-'} | {m['errors']} | "
                       f"{m['key_lookups']} |")
        refs = for_benchmark(slug)
        if refs:
            out += ['', '| Published | Model | Score | Metric | Compare with | Trust | Date |',
                    '|---|---|---|---|---|---|---|']
            for r in refs:
                out.append(f"| [{r['system']}]({r['source']}) | {r['model']} | {r['score']:.1f} | "
                           f"{r['metric']} | {r['compare']} | {r['trust']} | {r['date']} |")
            notes = sorted({r['note'] for r in refs if r.get('note')})
            if notes:
                out += [''] + [f'- {note}' for note in notes]
        else:
            out += ['', '*No published number from a primary source yet.*']
        for mode, m in measured.items():
            # Only rows on our headline metric decide the verdict (SimpleQA's
            # paper reports F1; it stays in the table, beside our F1 above).
            same = [r for r in refs if r['compare'] == mode and not r['metric'].startswith('F1')]
            line = _verdict(m, same)
            if line:
                out.append(f'- **Our {mode} run:** {line}.')
        out.append('')
    out += ['### Not included, and why', '']
    out += [f'- **{name}:** {why}' for name, why in NOT_INCLUDED.items()]
    return out + ['']


__all__ = ['measure', 'section', 'slug_of', 'wilson']
