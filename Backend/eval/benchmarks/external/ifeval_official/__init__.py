"""
Google's official IFEval checker, vendored (Apache-2.0). See `evaluation.py`.

The three modules beside this file are the upstream code with import-only
changes, so a score here means what a published IFEval score means. The
upstream evaluation library is not vendored: `evaluation.py` repeats its two
scoring functions (strict and loose) without the file plumbing.

Needs `langdetect` and `nltk` (`pip install -r requirements-eval.txt`) and
NLTK's `punkt_tab` data, which `benchmark external --fetch` downloads into the
git-ignored data folder.
"""
