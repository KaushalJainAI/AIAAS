"""
A person's edit to a paused tool call, checked before it is approved (B3).

The approval card used to offer two answers to "the assistant wants to send
this email": yes as written, or no. A typo in the subject meant declining and
asking the model to try again. This module lets the person change the
arguments and approve the changed call instead.

What an edit may do is narrow on purpose:

* **The same tool, never another.** Only `arguments` are taken; the name is
  read from the paused call in the checkpoint, never from the client.
* **Only arguments the tool takes.** A key must be one the model already sent
  or one the tool's own schema declares. An MCP tool has no schema here, so
  its edit may only change the values the model sent.
* **The same kinds of value.** A string stays a string, a list a list: by the
  schema's declared type where there is one, by the original value's type
  where there is not. An `enum` is honoured. A required argument cannot be
  removed.
* **Bounded.** An edit is refused, never cut, when it is over `MAX_EDIT_BYTES`
  (the same rule as model-written input).
* **Approved once.** An edit is a decision about this one call, so it cannot
  ride with `session`/`always` or a narrowed `match`, which are standing rules
  about calls nobody has seen yet.

What this module does *not* decide is whether the edited call may run. That is
the job of the two doors every call already passes (`AgentToolbox.dispatch` /
`execute_chat_tool` and the tool's own checks of its scope: write paths,
command scope, browser domains, the file scope). The edited arguments are
substituted into the call *before* those doors, in `tools_node`, so an edit can
never reach further than the agent's grants and scopes allow: a path outside
`writePaths` is refused at dispatch exactly as it would have been had the model
written it.

Pure: no I/O, no Django. `agent.approve_tool_call` reads the paused call out of
the checkpoint and hands it here.
"""
from __future__ import annotations

import json
from typing import Any, Mapping

#: Largest edit accepted, as serialised JSON. Bigger than any real email or
#: message body; small enough that an edit cannot smuggle a document into
#: graph state.
MAX_EDIT_BYTES = 64_000

#: Tools whose arguments are not the person's to edit: a question is answered
#: on its own card, and a manager's answer to its worker carries a decision the
#: card already makes (`answer_subagent`).
NOT_EDITABLE = frozenset({"ask_user", "answer_subagent"})


class EditRefused(ValueError):
    """An edit that cannot be approved as sent. Nothing has been written."""


_JSON_TYPES: dict[str, tuple[type, ...]] = {
    "string": (str,),
    "integer": (int,),
    "number": (int, float),
    "boolean": (bool,),
    "array": (list,),
    "object": (dict,),
}


def _matches_type(value: Any, declared: Any) -> bool:
    """Whether `value` is one of the JSON types the schema declares."""
    names = declared if isinstance(declared, list) else [declared]
    for name in names:
        if name == "null" and value is None:
            return True
        kinds = _JSON_TYPES.get(name)
        if kinds is None:
            # A type this check does not know: do not guess, let the tool judge.
            return True
        # `True` is an `int` in Python; a yes/no is never a count.
        if isinstance(value, bool) and name in ("integer", "number"):
            continue
        if isinstance(value, kinds):
            return True
    return False


def _same_kind(value: Any, original: Any) -> bool:
    """With no schema: the edited value must be the same JSON kind as before."""
    if isinstance(original, bool) or isinstance(value, bool):
        return isinstance(original, bool) and isinstance(value, bool)
    if isinstance(original, (int, float)):
        return isinstance(value, (int, float))
    if original is None:
        return value is None or isinstance(value, str)
    return type(value) is type(original)


def tool_schema(name: str) -> Mapping[str, Any] | None:
    """The `parameters` schema a built-in tool declares, or None (MCP, unknown)."""
    try:
        from chat.tools.registry import get

        entry = get(name)
    except Exception:  # noqa: BLE001 - no registry means no schema, not an error
        return None
    if entry is None:
        return None
    params = (entry.schema.get("function") or {}).get("parameters")
    return params if isinstance(params, Mapping) else None


def checked_edit(
    arguments: Any, *, tool: str, original: Mapping[str, Any],
    schema: Mapping[str, Any] | None, scope: str, match: Any = None,
) -> dict[str, Any] | None:
    """The edited arguments, ready to run, or EditRefused.

    Returns None when nothing was edited (no arguments sent, or the same ones
    the model sent), so the caller approves the call exactly as asked.
    """
    if arguments is None:
        return None
    if not isinstance(arguments, dict):
        raise EditRefused("'edited_arguments' must be an object of argument names and values.")
    if dict(arguments) == dict(original):
        return None
    if tool in NOT_EDITABLE:
        raise EditRefused("This request cannot be edited; answer it on its card.")
    if scope != "once":
        raise EditRefused(
            "An edited call is approved for this time only. Approve it once, "
            "or approve the original call for longer.")
    if match:
        raise EditRefused("An edited call cannot also be narrowed with 'match'.")
    try:
        size = len(json.dumps(arguments, ensure_ascii=False).encode("utf-8"))
    except (TypeError, ValueError) as exc:
        raise EditRefused("The edited arguments are not plain JSON.") from exc
    if size > MAX_EDIT_BYTES:
        raise EditRefused(
            f"The edited arguments are {size:,} bytes; the limit is {MAX_EDIT_BYTES:,}.")

    properties: Mapping[str, Any] = {}
    required: set[str] = set()
    if schema is not None:
        properties = schema.get("properties") or {}
        required = {str(k) for k in (schema.get("required") or [])}

    for key, value in arguments.items():
        if not isinstance(key, str):
            raise EditRefused("Argument names must be text.")
        spec = properties.get(key)
        if key not in original and not isinstance(spec, Mapping):
            raise EditRefused(f"'{key}' is not an argument this tool takes.")
        if isinstance(spec, Mapping):
            if "type" in spec and not _matches_type(value, spec["type"]):
                raise EditRefused(f"'{key}' must be {_describe(spec['type'])}.")
            enum = spec.get("enum")
            if isinstance(enum, list) and enum and value not in enum:
                raise EditRefused(
                    f"'{key}' must be one of: {', '.join(str(e) for e in enum)}.")
        elif not _same_kind(value, original[key]):
            raise EditRefused(f"'{key}' must stay the same kind of value it was.")

    for key in original:
        if key in arguments:
            continue
        # With no schema nothing is known to be optional, so nothing goes.
        if schema is None or key in required:
            raise EditRefused(f"'{key}' is required and cannot be removed.")
    return dict(arguments)


def _describe(declared: Any) -> str:
    names = declared if isinstance(declared, list) else [declared]
    words = {"string": "text", "integer": "a whole number", "number": "a number",
             "boolean": "yes or no", "array": "a list", "object": "an object",
             "null": "empty"}
    return " or ".join(words.get(n, str(n)) for n in names)


def changed_keys(original: Mapping[str, Any], edited: Mapping[str, Any]) -> list[str]:
    """The argument names whose value the person changed, added or removed."""
    keys = list(dict.fromkeys([*original.keys(), *edited.keys()]))
    return [k for k in keys if original.get(k, _MISSING) != edited.get(k, _MISSING)]


_MISSING = object()


def model_note(original: Mapping[str, Any], edited: Mapping[str, Any]) -> str:
    """What the model is told before the result of a call the person edited.

    The transcript still shows the arguments the model proposed; without this
    it would read a result for arguments it never sent and could report the
    wrong recipient or subject back to the person.
    """
    changed = changed_keys(original, edited)
    shown = {k: edited.get(k) for k in changed if k in edited}
    removed = [k for k in changed if k not in edited]
    text = json.dumps(shown, ensure_ascii=False, default=str)
    if len(text) > 2000:
        text = text[:2000] + "…"
    note = ("The person edited this call before approving it, so it ran with "
            f"different arguments from the ones you proposed. Changed: {text}.")
    if removed:
        note += f" Removed: {', '.join(removed)}."
    return note + " Report what actually ran."
