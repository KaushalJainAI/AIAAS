"""
Published scores to compare our runs with: what "good" looks like elsewhere.

Every row says where it came from, when, under what setting, and how far to
trust it. Read the rules before adding one:

- **Primary sources only**: the benchmark's own paper or leaderboard, a model
  card, or an independent re-run (Princeton HAL, Epoch AI). Aggregator sites
  disagree with each other by tens of points, so none is used.
- **Same split and metric**, or the row says how it differs (`note`).
- **`compare`** says which of our two runs the row is comparable to:
  `bare` (the model alone, as most published numbers are measured) or
  `agent` (a system with tools, like AIAAS). A row is never compared across.
- **`trust`**: `official` (the benchmark's authors), `independent` (a third
  party re-ran it with a public method), `model-card` (a vendor or a person
  reporting their own run), `chart` (read off a published figure, about ±0.5).

Collected 2026-12-12. Numbers are percentages.
"""
from __future__ import annotations

from typing import TypedDict


class Reference(TypedDict, total=False):
    benchmark: str      # adapter slug
    system: str         # who/what produced the number
    model: str
    score: float
    metric: str
    compare: str        # 'bare' | 'agent'
    trust: str          # 'official' | 'independent' | 'model-card' | 'chart'
    date: str           # of the result, as the source gives it
    source: str
    note: str


HAL_GAIA = 'https://hal.cs.princeton.edu/gaia'
EPOCH_SQAV = 'https://epoch.ai/benchmarks/simpleqa-verified'
SQAV_PAPER = 'https://arxiv.org/abs/2509.07968'
LONGBENCH = 'https://longbench2.github.io/'
DABENCH_FIG = ('https://github.com/InfiAgent/InfiAgent/blob/main/examples/DA-Agent/'
               'figures/main_results.png')
DSV4_CARD = 'https://huggingface.co/trohrbaugh/DeepSeek-V4-Flash-0731-palimpsest-FP8'

_HAL = dict(benchmark='gaia', metric='accuracy, all 165 validation questions',
            compare='agent', trust='independent', source=HAL_GAIA,
            note='HAL paused new models; its cost column is flagged as overstated.')

REFERENCES: list[Reference] = [
    # ---------------------------------------------------------------- GAIA
    {**_HAL, 'system': 'HAL Generalist Agent', 'model': 'Claude Sonnet 4.5', 'score': 74.55, 'date': '2025-09'},
    {**_HAL, 'system': 'HF Open Deep Research', 'model': 'GPT-5 Medium', 'score': 62.80, 'date': '2025-08'},
    {**_HAL, 'system': 'HAL Generalist Agent', 'model': 'GPT-5 Medium', 'score': 59.39, 'date': '2025-08'},
    {**_HAL, 'system': 'HAL Generalist Agent', 'model': 'o4-mini Low', 'score': 58.18, 'date': '2025-04'},
    {**_HAL, 'system': 'HAL Generalist Agent', 'model': 'DeepSeek R1', 'score': 30.30, 'date': '2025-01'},
    {**_HAL, 'system': 'HAL Generalist Agent', 'model': 'DeepSeek V3', 'score': 29.39, 'date': '2025-03'},

    # ---------------------------------------------------- SimpleQA Verified
    {'benchmark': 'simpleqa-verified', 'system': 'paper (bare model)', 'model': 'Gemini 2.5 Pro',
     'score': 55.6, 'metric': 'F1 (correct and correct-given-attempted)', 'compare': 'bare',
     'trust': 'official', 'date': '2025-09', 'source': SQAV_PAPER,
     'note': 'The best score in the paper.'},
    {'benchmark': 'simpleqa-verified', 'system': 'Epoch AI (bare model)', 'model': 'Gemini 3.1 Pro (high)',
     'score': 75.2, 'metric': 'share correct (not attempted counts as wrong)', 'compare': 'bare',
     'trust': 'independent', 'date': '2026-08', 'source': EPOCH_SQAV,
     'note': 'Epoch adds an instruction against declining; our bare run does not.'},
    {'benchmark': 'simpleqa-verified', 'system': 'Epoch AI (bare model)', 'model': 'Claude Fable 5 (xhigh)',
     'score': 69.2, 'metric': 'share correct (not attempted counts as wrong)', 'compare': 'bare',
     'trust': 'independent', 'date': '2026-08', 'source': EPOCH_SQAV,
     'note': 'Declined 11% of questions; 77.8% correct of those attempted.'},

    # ---------------------------------------------------------------- IFEval
    *({'benchmark': 'ifeval', 'system': f'third-party run, reasoning {level}', 'model': 'DeepSeek V4 Flash',
       'score': score, 'metric': 'prompt-level strict accuracy, all 541', 'compare': 'bare',
       'trust': 'model-card', 'date': '2026', 'source': DSV4_CARD,
       'note': 'A person\'s own run reported on a model card, of V4 (not V4.1).'}
      for level, score in (('off', 85.6), ('default', 90.4), ('high', 93.3))),

    # ------------------------------------------------------------- DABench
    *({'benchmark': 'dabench', 'system': system, 'model': model, 'score': score,
       'metric': 'accuracy (the paper\'s headline figure)', 'compare': 'agent', 'trust': 'chart',
       'date': '2024-01', 'source': DABENCH_FIG,
       'note': 'Read off the paper\'s main results chart; 2023-era models.'}
      for system, model, score in (
          ('paper', 'gpt-4-0613', 79.0),
          ('AutoGen', 'gpt-4-0613', 71.5),
          ('paper', 'gpt-3.5-turbo-0613', 61.0),
          ('paper', 'gemini-pro', 56.5),
          ('paper', 'claude-2.1', 47.5),
      )),

    # ---------------------------------------------------------- LongBench v2
    *({'benchmark': 'longbench-v2', 'system': f'leaderboard ({setting})', 'model': model, 'score': score,
       'metric': 'accuracy, "short" set (180 questions)', 'compare': 'bare', 'trust': 'official',
       'date': date, 'source': LONGBENCH,
       'note': 'Whole text in the prompt. Our agent reads it from a file instead.'}
      for model, setting, score, date in (
          ('Gemini-2.5-Flash', 'with reasoning', 68.3, '2025-04'),
          ('Gemini-2.5-Pro', 'with reasoning', 67.2, '2025-03'),
          ('DeepSeek-R1-0528', 'with reasoning', 66.7, '2025-05'),
          ('o1-preview', 'with reasoning', 62.6, '2024-09'),
          ('DeepSeek-R1', 'with reasoning', 62.2, '2025-01'),
          ('GPT-4o (2024-11-20)', 'with CoT', 59.6, '2024-11'),
          ('GPT-4o (2024-11-20)', 'direct', 47.5, '2024-11'),
          ('Human experts, 15 minutes', 'n/a', 47.2, '2024-12'),
          ('Random guess', 'n/a', 25.0, '2024-12'),
      )),
]

#: Benchmarks considered and left out, with the reason, so nobody re-adds
#: them without the fix.
NOT_INCLUDED = {
    'dabstep': ('Its hidden test answers are scored only by leaderboard submission, and a '
                'public "reference answers" file in its repo is in effect the answer key; '
                'grading against it would make the score meaningless. Its 10 dev tasks '
                'need a 23 MB payments file. Submit to the leaderboard instead.'),
    'tau2-bench': ('Needs its own simulated-user harness and environments; scores move by up '
                   'to 24 points with the user simulator alone. Planned separately.'),
    'simpleqa (original)': 'Superseded by SimpleQA Verified, which fixed its noisy labels.',
}


def for_benchmark(slug: str) -> list[Reference]:
    return sorted((r for r in REFERENCES if r['benchmark'] == slug),
                  key=lambda r: -r['score'])


__all__ = ['NOT_INCLUDED', 'REFERENCES', 'Reference', 'for_benchmark']
