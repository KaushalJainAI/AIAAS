"""Cut a `git diff` into reviewable pieces, with nothing left out.

`split_diff` reads hunks by the line counts in their `@@` header, never by what
a line looks like, so file content cannot pose as a header. Every changed file
gives at least one piece: a binary file, a pure rename, a mode change and an
empty new file have no text hunk, and get an entry whose body is the lines git
printed about them. Anything this module does not understand raises
`DiffError`; it never skips it.

Pure text in, plain dicts out.
"""
from __future__ import annotations

import hashlib
import json
import re

_GIT_LINE = 'diff --git '
_HUNK = re.compile(
    r'@@ -([0-9]{1,9})(?:,([0-9]{1,9}))? \+([0-9]{1,9})(?:,([0-9]{1,9}))? @@[^\n]*')
_INDEX = re.compile(r'index ([0-9a-f]+)\.\.([0-9a-f]+)(?: [0-7]+)?')
#: The blob of a file with no content, under SHA-1 and SHA-256.
_EMPTY_BLOBS = (
    'e69de29bb2d1d6434b8b29ae775ad8c2e48c5391',
    '473a0f4c3be8a93681a267e3b1e9a7dcda1185436fe141f7749120a303721813',
)
_ESCAPES = {'a': 7, 'b': 8, 't': 9, 'n': 10, 'v': 11, 'f': 12, 'r': 13,
            '"': 34, '\\': 92}


class DiffError(ValueError):
    """The diff is malformed, cut short, or in a form this cannot read."""


def split_diff(text: str) -> list[dict]:
    """The hunks of a unified `git diff`, in order. See the module docstring."""
    if not isinstance(text, str):
        raise DiffError('The diff must be text.')
    if not text:
        return []
    if not text.endswith('\n'):
        raise DiffError('The diff is cut short.')
    lines = text[:-1].split('\n')
    hunks: list[dict] = []
    seen: dict[tuple, int] = {}
    i = 0
    while i < len(lines):
        if not lines[i].startswith(_GIT_LINE):
            raise DiffError(f'Unexpected text at line {i + 1} of the diff.')
        i = _read_file_section(lines, i, hunks, seen)
    return hunks


def _read_file_section(lines: list[str], i: int, hunks: list, seen: dict) -> int:
    """Read one `diff --git` section, append its pieces, return the next index."""
    git_line = lines[i]
    i += 1
    info: dict[str, str] = {}
    info_lines: list[str] = []
    old = new = None
    has_names = binary = False

    while i < len(lines):
        line = lines[i]
        if line.startswith(_GIT_LINE) or line.startswith('@@'):
            break
        for key in ('old mode ', 'new mode ', 'deleted file mode ', 'new file mode ',
                    'copy from ', 'copy to ', 'rename from ', 'rename to ',
                    'similarity index ', 'dissimilarity index ', 'index '):
            if line.startswith(key):
                info[key.strip()] = line[len(key):]
                info_lines.append(line)
                break
        else:
            if line.startswith('--- ') and i + 1 < len(lines) \
                    and lines[i + 1].startswith('+++ '):
                old = _side_path(line[4:], 'a/')
                new = _side_path(lines[i + 1][4:], 'b/')
                has_names = True
                i += 1
            elif line.startswith('Binary files ') and line.endswith(' differ'):
                binary = True
                info_lines.append(line)
            elif line == 'GIT binary patch':
                binary = True
                while i < len(lines) and not lines[i].startswith(_GIT_LINE):
                    info_lines.append(lines[i])
                    i += 1
                break
            else:
                raise DiffError(f'Unknown header at line {i + 1} of the diff.')
        i += 1

    path, old_path, kind = _identify(git_line, info, old, new, has_names)

    text_hunks = []
    while i < len(lines) and lines[i].startswith('@@'):
        hunk, i = _read_hunk(lines, i)
        text_hunks.append(hunk)
    if i < len(lines) and not lines[i].startswith(_GIT_LINE):
        raise DiffError(f'A hunk is longer than its header says (line {i + 1}).')

    def add(kind_, header, body, numbers=(0, 0, 0, 0), added=0, removed=0):
        key = (path, kind_, body)
        occurrence = seen.get(key, 0)
        seen[key] = occurrence + 1
        digest = hashlib.sha256(json.dumps([*key, occurrence]).encode('ascii'))
        hunks.append({
            'id': digest.hexdigest()[:16], 'path': path, 'old_path': old_path,
            'kind': kind_, 'old_start': numbers[0], 'old_lines': numbers[1],
            'new_start': numbers[2], 'new_lines': numbers[3], 'header': header,
            'body': body, 'added': added, 'removed': removed,
        })

    mode_change = 'old mode' in info or 'new mode' in info
    if mode_change and not ('old mode' in info and 'new mode' in info):
        raise DiffError(f'Half a mode change for {path}.')
    mode_body = ''.join(
        f'{key} {info[key]}\n' for key in ('old mode', 'new mode') if key in info)
    info_body = ''.join(f'{line}\n' for line in info_lines)

    if binary:
        if text_hunks:
            raise DiffError(f'{path} is both binary and text.')
        add('binary', git_line, info_body)
    elif text_hunks:
        if not has_names:
            raise DiffError(f'Hunks without file names for {path}.')
        for hunk in text_hunks:
            add(kind, hunk['header'], hunk['body'], hunk['numbers'],
                hunk['added'], hunk['removed'])
    else:
        _check_hunkless(path, kind, info, has_names, mode_change)
        if kind == 'mode':
            add('mode', git_line, mode_body)
            return i
        add(kind, git_line, info_body)
    if mode_change:
        add('mode', git_line, mode_body)
    return i


def _check_hunkless(path, kind, info, has_names, mode_change) -> None:
    """A file with no hunks must be a change that really has none."""
    cut = DiffError(f'The diff for {path} is cut short.')
    if has_names:
        raise cut
    index = _INDEX.fullmatch(f"index {info['index']}") if 'index' in info else None
    if kind in ('added', 'deleted'):
        blob = index and index.group(2 if kind == 'added' else 1)
        if not blob or not any(empty.startswith(blob) for empty in _EMPTY_BLOBS):
            raise cut
    elif kind == 'renamed':
        if info.get('similarity index') != '100%' or index:
            raise cut
    elif kind != 'mode' or index or not mode_change:
        raise cut


def _identify(git_line, info, old, new, has_names):
    """`(path, old_path, kind)` for one file section."""
    moved = None
    for verb in ('rename', 'copy'):
        source, target = info.get(f'{verb} from'), info.get(f'{verb} to')
        if (source is None) != (target is None):
            raise DiffError('Half a rename in the diff.')
        if source is not None:
            moved = verb, _unquote(source), _unquote(target)

    if moved:
        verb, old_path, path = moved
        kind = 'renamed' if verb == 'rename' else 'added'
    else:
        if has_names:
            path = new if new is not None else old
        else:
            path = _same_name(git_line[len(_GIT_LINE):])
        old_path = path
        if 'new file mode' in info:
            kind, old_path = 'added', None
        elif 'deleted file mode' in info:
            kind = 'deleted'
        elif 'old mode' in info and not has_names and 'index' not in info:
            kind = 'mode'
        else:
            kind = 'modified'
    if not path:
        raise DiffError('A file in the diff has no name.')
    return path, old_path, kind


def _side_path(text: str, prefix: str) -> str | None:
    """The path on a `---` or `+++` line, or None for `/dev/null`."""
    if text.endswith('\t'):  # git adds a tab after a name with spaces
        text = text[:-1]
    if text == '/dev/null':
        return None
    name = _unquote(text)
    if not name.startswith(prefix):
        raise DiffError('A file name in the diff lacks its a/ or b/ prefix.')
    return name[len(prefix):]


def _same_name(rest: str) -> str:
    """The name in `a/<name> b/<name>`, for sections that print it nowhere else."""
    if rest.startswith('"'):
        half = (len(rest) - 1) // 2
        first, second = _unquote(rest[:half]), _unquote(rest[half + 1:])
    else:
        half = (len(rest) - 1) // 2
        first, second = rest[:half], rest[half + 1:]
    if (len(rest) % 2 == 0 or rest[half] != ' ' or not first.startswith('a/')
            or second != 'b/' + first[2:]):
        raise DiffError('Cannot read the file name in the diff.')
    return first[2:]


def _unquote(text: str) -> str:
    """Undo git's C-style quoting (`"a/\\303\\251"`). Unquoted text is unchanged."""
    if not text.startswith('"'):
        return text
    if len(text) < 2 or not text.endswith('"'):
        raise DiffError('Unfinished quoted file name in the diff.')
    out = bytearray()
    inner = text[1:-1]
    i = 0
    while i < len(inner):
        char = inner[i]
        if char == '"':
            raise DiffError('Stray quote in a file name.')
        if char != '\\':
            out += char.encode('utf-8', errors='surrogatepass')
            i += 1
            continue
        octal = inner[i + 1:i + 4]
        if len(octal) == 3 and octal[0] in '0123' and all(c in '01234567' for c in octal):
            out.append(int(octal, 8))
            i += 4
        elif inner[i + 1:i + 2] in _ESCAPES:
            out.append(_ESCAPES[inner[i + 1]])
            i += 2
        else:
            raise DiffError('Unknown escape in a file name.')
    return out.decode('utf-8', errors='backslashreplace')


def _read_hunk(lines: list[str], i: int) -> tuple[dict, int]:
    header = lines[i]
    match = _HUNK.fullmatch(header)
    if match is None:
        raise DiffError(f'Bad hunk header at line {i + 1} of the diff.')
    old_start, old_lines, new_start, new_lines = (
        1 if value is None else int(value) for value in match.groups())
    old_left, new_left = old_lines, new_lines
    added = removed = 0
    body: list[str] = []
    i += 1
    while i < len(lines):
        line = lines[i]
        mark = line[:1]
        if mark == '\\' and body:  # "\ No newline at end of file"
            pass
        elif old_left == 0 and new_left == 0:
            break
        elif mark == ' ':
            old_left -= 1
            new_left -= 1
        elif mark == '-':
            old_left -= 1
            removed += 1
        elif mark == '+':
            new_left -= 1
            added += 1
        else:
            raise DiffError(f'A hunk ends early at line {i + 1} of the diff.')
        if old_left < 0 or new_left < 0:
            raise DiffError(f'A hunk does not match its header (line {i + 1}).')
        body.append(line)
        i += 1
    if old_left or new_left or not (added or removed):
        raise DiffError('The diff is cut short, or a hunk changes nothing.')
    return {
        'header': header, 'body': ''.join(f'{line}\n' for line in body),
        'numbers': (old_start, old_lines, new_start, new_lines),
        'added': added, 'removed': removed,
    }, i
