"""
Public benchmarks, run through AIAAS and scored the way their authors score
them, so our numbers can be set beside published ones (`published.py`).

Registration is the schema: one entry per dataset, no second list. Each entry
pins the dataset to a commit, names the agent that answers it, and says which
metric the published numbers use. `fetch.py` downloads and prepares the data
(never committed); `scoring.py` holds the official scorers.
"""
from __future__ import annotations

from . import dabench, gaia, ifeval, longbench_v2, simpleqa_verified
from .base import Adapter

ADAPTERS: dict[str, Adapter] = {
    'ifeval': Adapter(
        slug='ifeval', name='IFEval',
        source_url='https://github.com/google-research/google-research/tree/master/instruction_following_eval',
        licence='Apache-2.0', hf_repo='google/IFEval', revision=ifeval.REVISION,
        agent='assistant', default_sample=541,
        metric='prompt-level strict accuracy (all instructions in a prompt followed)',
        est_tokens=(9_000, 900), prepare=ifeval.prepare, load=ifeval.load,
    ),
    'simpleqa-verified': Adapter(
        slug='simpleqa-verified', name='SimpleQA Verified',
        source_url='https://www.kaggle.com/benchmarks/deepmind/simpleqa-verified',
        licence='see source (Google DeepMind)', hf_repo='google/simpleqa-verified',
        revision=simpleqa_verified.REVISION, agent='researcher', default_sample=200,
        metric='correct / incorrect / not attempted; F1; share correct',
        est_tokens=(30_000, 600), prepare=simpleqa_verified.prepare, load=simpleqa_verified.load,
    ),
    'gaia': Adapter(
        slug='gaia', name='GAIA (validation)',
        source_url='https://huggingface.co/datasets/gaia-benchmark/GAIA',
        licence='gated: accept the terms on Hugging Face', hf_repo='gaia-benchmark/GAIA',
        revision=gaia.REVISION, agent='generalist', default_sample=165, gated=True,
        metric='accuracy, official question_scorer, all 165 validation questions',
        est_tokens=(120_000, 2_000), pass_threshold=0.3, prepare=gaia.prepare, load=gaia.load,
    ),
    'dabench': Adapter(
        slug='dabench', name='InfiAgent-DABench',
        source_url='https://github.com/InfiAgent/InfiAgent/tree/main/examples/DA-Agent',
        licence='see source', revision=dabench.REVISION, agent='dataanalyst',
        default_sample=100, metric='accuracy by question (every @name[value] right)',
        est_tokens=(40_000, 9_000), prepare=dabench.prepare, load=dabench.load,
    ),
    'longbench-v2': Adapter(
        slug='longbench-v2', name='LongBench v2 (short)',
        source_url='https://github.com/THUDM/LongBench',
        licence='MIT (see source)', hf_repo='THUDM/LongBench-v2',
        revision=longbench_v2.REVISION, agent='reader', default_sample=60,
        metric='accuracy, four choices (random guess = 25%)',
        est_tokens=(60_000, 30_000), pass_threshold=0.4,
        prepare=longbench_v2.prepare, load=longbench_v2.load,
    ),
}

__all__ = ['ADAPTERS', 'Adapter']
