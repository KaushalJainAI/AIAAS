## TypeScript and React

How to work on TypeScript and React code in whatever repository you are in.

- Find the project's commands in `package.json` scripts and use them: type
  check (`tsc`, often inside `build`), lint, test (`vitest` or `jest`). Use the
  package manager the lockfile indicates (npm, pnpm, yarn).
- Follow the repo's layout for components, hooks and tests, and its import
  style (path aliases such as `@/`).
- Type strictly: no `any` (use `unknown` and narrow), explicit props
  interfaces, discriminated unions for state. Do not silence errors with
  `@ts-ignore`.
- React: function components and hooks; complete `useEffect` dependency arrays
  with cleanup for subscriptions and timers; stable `key`s from data, never
  array indexes for reorderable lists; derive state rather than duplicating it.
- Accessibility: semantic elements, labels on inputs, buttons for actions,
  keyboard reachable, visible focus.
- Test behaviour the way a user sees it (Testing Library queries by role and
  label), not implementation details.
- Never render untrusted HTML without sanitising it.
