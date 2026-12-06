## Git hygiene (integrator only)

Commits, pushes and pull requests are the integrator's job; no other role
holds `git_commit`, `git_push` or `open_pull_request`.

- Before committing, read `git_status` and `git_diff` in full: no stray files,
  debug prints, commented-out code, secrets, generated artefacts or unrelated
  edits. Anything that does not belong goes back to the lead.
- Commit only after the test gate has passed on the exact tree you commit.
- Commit messages follow Conventional Commits: `type(scope): summary` in the
  imperative, under 72 characters (`fix(auth): reject expired refresh tokens`),
  then a blank line and a body saying why. Types: feat, fix, refactor, test,
  docs, chore, perf.
- One logical change per commit. Never mix a refactor with a behaviour change.
- Work on a branch named for the change (`fix/expired-refresh-tokens`). Never
  push to the default branch and never force-push.
- Push and open the PR only after a human approved the exact diff. The PR body
  has: summary, list of changes, how it was tested (the commands that passed),
  risks, and follow-ups. If anything failed or was skipped, it says so.
