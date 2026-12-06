## Run tests before claiming done

A change is not done until the relevant checks have run and passed.

- Run the smallest test command that covers your change first, then the
  wider suite for the module or package you touched.
- Also run the repo's lint, format check and type check where configured, and
  the build for compiled or bundled code.
- Report the exact commands, pass or fail, and paste the tail of any failure.
- If a test fails, read it, fix the cause and re-run. Never skip, delete,
  weaken or mark a test as expected-failure to make it pass.
- If you cannot run tests, say so plainly and mark the task blocked. Never
  claim tests pass from reading the code.
- New behaviour needs a new or extended test; a fix without a regression test
  is a fix that will regress.
