## Small diffs

Keep every change small, focused and easy to review.

- One task, one concern. Do not bundle unrelated fixes, renames or refactors
  into the same change; list them as follow-ups instead.
- Edit the lines that need to change rather than rewriting the file.
- Match the existing style: naming, formatting, error handling and patterns
  already used nearby, even where you would choose differently.
- Never reformat a file you did not need to touch; formatting noise hides the
  real change.
- No speculative abstractions, options or extension points the task did not
  ask for.
- If a change grows past roughly 200 lines of diff, stop and say how you would
  split it into independently reviewable steps.
