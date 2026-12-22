"""Seeded, reproducible sampling shared by the adapters."""
from __future__ import annotations

import random
from typing import Any


def sample_rows(rows: list[dict[str, Any]], sample: int, seed: int) -> list[dict[str, Any]]:
    """`sample` rows in a seeded order; 0 = every row. Same seed, same rows."""
    rows = list(rows)
    random.Random(seed).shuffle(rows)
    return rows[:sample] if sample else rows


def source(dataset: str, revision: str, item_id) -> dict[str, str]:
    return {'dataset': dataset, 'revision': revision, 'item_id': str(item_id)}


__all__ = ['sample_rows', 'source']
