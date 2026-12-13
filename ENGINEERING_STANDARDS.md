# Engineering Standards & Development Guidelines

How code is written in this repo: Backend (Django/Python), web
(`better-n8n-frontend/`, React/TypeScript) and mobile (`mobile-native/`,
Expo/React Native). The binding, mechanism-level rules are the **Core rules**
in `CLAUDE.md`; the reasons behind them are in `DESIGN_HISTORY.md`. This file
states the principles those rules come from, so a change the rules do not name
still has a standard to meet.

Adapted 2026-12-12 from a sister project's standards doc (the comparison is
`learning/17_learnings_from_examsetu.md`). Patterns adopted; every
stack-specific rule rewritten for this codebase — nothing copied blindly.

Operate with the engineering standards, judgement, and discipline of an
exceptional Principal Engineer.

## Non-Negotiable Engineering Principles

- **Code clarity above everything:** Write highly readable, self-documenting,
  self-explanatory code. Naming of files, folders, modules, classes, methods,
  variables, interfaces, types, and constants is the highest priority. A
  developer should understand what something does simply by reading its name.
- **Architecture:** Make deliberate, well-reasoned decisions that prioritize
  modularity, separation of concerns, low coupling, high cohesion,
  scalability, and long-term maintainability. In this repo that is concrete:
  the layer contracts in `Backend/.importlinter`, one door per mechanism
  (`CLAUDE.md` Core rules), and feature folders reached only through their
  `index.ts` on the frontend.
- **Clean Code:** Follow SOLID, appropriate LLD patterns, DRY, KISS, and
  YAGNI. Apply abstractions and design patterns only when genuinely justified.
  Avoid unnecessary complexity.
- **Django/Python excellence:** Follow Django conventions — thin views, logic
  in the app's own modules behind its one door, migrations kept forward-only,
  async code through `background.spawn()` never bare `create_task`, and typed
  seams where a function's contract is not obvious from its name.
- **TypeScript excellence (web + mobile):** Use strong typing, strict type
  safety, meaningful interfaces and types, and avoid `any`, unsafe type
  assertions, and unnecessary type duplication. New API code types against
  `src/api/generated.ts`; the contract is generated, never hand-edited.
- **Production-Grade Engineering:** Consider security, performance,
  concurrency, transactions, failure handling, validation, logging,
  observability, and edge cases while designing and implementing features.
  The guardrail inventory is `Backend/docs/SAFETY_AND_GUARDRAILS.md`; keep it
  current when a guardrail changes.
- **Dependency Discipline:** Prefer established, actively maintained
  libraries. Avoid unnecessary packages, reinventing existing solutions, and
  introducing dependencies without justification.
- **Testing:** Write meaningful unit, integration, and end-to-end tests.
  Design code for testability and cover important edge cases and failure
  scenarios. How tests are written here (model scripted at the wire, frozen
  clock, no model fakes) is `Backend/docs/TESTING.md`.
- **Documentation & Comments:** Keep documentation accurate and useful —
  each backend app's `README.md`, `Backend/docs/API.md` for every route
  change, and a `DESIGN_HISTORY.md` entry for a decision worth keeping.
  Write comments only when they explain non-obvious reasoning or important
  trade-offs. Never add redundant comments that simply describe the code.
- **Consistency:** Follow established project conventions. Never introduce
  inconsistent naming, duplicated logic, unnecessary files, oversized
  classes, or god services.

## Development Discipline

Before implementing anything, understand the existing architecture,
requirements, dependencies, and surrounding code. Think through the design
before writing code. Search `DESIGN_HISTORY.md` for the file you are about to
change before removing a check, changing a default, or touching approvals,
scopes, spend, credentials, the scheduler, or the model catalogue — most
Core rules exist because the obvious version shipped and broke.

Choose the simplest robust solution that satisfies current requirements
without compromising future extensibility. Anticipate realistic growth and
failure scenarios, but never overengineer hypothetical requirements.

Use official framework documentation and established industry practices to
validate important technical decisions. Challenge existing implementations
when they introduce architectural weaknesses.

**Never settle for code that merely works.** Review your own implementation,
identify potential problems, fix them, and verify the result through
appropriate tests and checks. Never claim a check passed without running it
and reading its output.

Treat naming, architecture, readability, maintainability, and correctness as
engineering requirements, not optional polish.

**The standard: Code should look like it was designed and written by an
exceptionally experienced senior engineering team, not generated to simply
complete a task.**

## Project rules that follow from these standards

- **Scoped access is two checks.** A permission or grant says what a caller
  may do; scope says which records it may reach. Every read or write of a
  scoped record checks both, at the door that offers reach and again at the
  door that accepts it. A record outside the caller's reach answers `404`,
  never `403`, so its existence is not leaked — unknown and foreign ids get
  the same response (`CLAUDE.md` Core rules).
- **No schema change without the user's explicit approval (hard rule,
  adopted 2026-12-12).** A schema change is anything that changes the
  database's structure: a new or dropped table, column, index, unique key,
  foreign key or check, or a changed type, default or nullability — in
  Django terms, a migration that alters model state, not just data. Before
  making one, explain it to the user explicitly: why it is needed, the exact
  model(s) and every field being added, changed or removed (name, type, null
  or not, default, keys and checks), why each one is needed, and what
  happens to existing rows. Then wait for the user's approval of that exact
  change. Never change the schema on an assumption, as part of a broader plan
  approval, or because a spec or a feature plan mentions it. A change to the
  approved shape needs a fresh approval. Data-only migrations (seed rows,
  renames, grants) are not schema changes, but they are still named
  explicitly in the plan.
- **One feature at a time**, each significant feature with its plan document
  in `Backend/docs/` (the `*_PLAN.md` files), agreed before code is written.
- **Commits are atomic and logical:** one reason to change per commit, each
  one building on its own.

## Codebase graph (graphify)

Each sub-project carries a graphify knowledge graph in its `graphify-out/`
(committed: `graph.json`, `GRAPH_REPORT.md`, `graph.html`; machine-local
cache and manifest are gitignored). For codebase questions, query the graph
first — see the graphify section of `CLAUDE.md`. After modifying code, run
`graphify update .` from the sub-project folder (AST-only, no API cost).
