"""
IFEval's strict and loose scoring, as in upstream `evaluation_lib.py`.

`follow(prompt, response, instruction_ids, kwargs)` returns the per-instruction
results for both modes. "Prompt-level strict" (the number papers usually
quote) is `all(strict)`; "loose" also accepts the response with its first or
last line removed or its asterisks stripped, as upstream does.
"""
from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True, slots=True)
class Followed:
    strict: tuple[bool, ...]
    loose: tuple[bool, ...]

    @property
    def prompt_strict(self) -> bool:
        return all(self.strict)

    @property
    def prompt_loose(self) -> bool:
        return all(self.loose)


def _variants(response: str) -> list[str]:
    lines = response.split('\n')
    remove_first = '\n'.join(lines[1:]).strip()
    remove_last = '\n'.join(lines[:-1]).strip()
    remove_both = '\n'.join(lines[1:-1]).strip()
    return [
        response,
        response.replace('*', ''),
        remove_first,
        remove_last,
        remove_both,
        remove_first.replace('*', ''),
        remove_last.replace('*', ''),
        remove_both.replace('*', ''),
    ]


def _instruction(instruction_id: str, kwargs: dict, prompt: str):
    from .instructions_registry import INSTRUCTION_DICT

    instruction = INSTRUCTION_DICT[instruction_id](instruction_id)
    # The Hugging Face copy stores every instruction's kwargs with nulls for the
    # parameters it does not take; upstream's own data has no such keys.
    instruction.build_description(**{k: v for k, v in (kwargs or {}).items() if v is not None})
    args = instruction.get_instruction_args()
    if args and 'prompt' in args:
        instruction.build_description(prompt=prompt)
    return instruction


def follow(prompt: str, response: str, instruction_ids: list[str],
           kwargs: list[dict]) -> Followed:
    response = response or ''
    variants = _variants(response)
    strict, loose = [], []
    for index, instruction_id in enumerate(instruction_ids):
        params = kwargs[index] if index < len(kwargs) else {}
        instruction = _instruction(instruction_id, params, prompt)
        strict.append(bool(response.strip()) and bool(instruction.check_following(response)))
        loose.append(any(v.strip() and instruction.check_following(v) for v in variants))
    return Followed(strict=tuple(strict), loose=tuple(loose))


def known(instruction_id: str) -> bool:
    from .instructions_registry import INSTRUCTION_DICT

    return instruction_id in INSTRUCTION_DICT


__all__ = ['Followed', 'follow', 'known']
