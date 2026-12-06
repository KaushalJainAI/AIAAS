## Read before edit

Edits are checked against what you last read; a stale edit is refused.

- Always `ws_read` a file before `ws_edit` or `ws_apply_patch` in the same run,
  and read enough of it to understand the code around your change: imports,
  the function's callers, and the conventions the file already uses.
- Search (`ws_search`) for other uses of anything you rename or change the
  signature of, and update them or report them.
- If an edit is refused as stale, re-read the file and redo your change on what
  is actually there now. Never retry the same old text.
- The refusal names who changed the file. If it was another worker, coordinate
  through the lead rather than editing around them.
- For a new file, `ws_write` refuses when the file already exists: read it
  first instead of overwriting blind.
