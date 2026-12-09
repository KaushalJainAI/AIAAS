# API contract

One generated contract, three committed copies. This folder is the
repo-level source of truth that the backend generates and both frontends
consume. (Modelled on the ExamSetu `contract:sync` practice: the backend
owns the contract, the frontends receive a generated copy, and nobody
hand-edits either side into agreement.)

| File | Generated from | By |
| --- | --- | --- |
| `contract/openapi.json` | Django views/serializers via drf-spectacular | `contract/sync_contract.py` |
| `better-n8n-frontend/src/api/generated.ts` | `contract/openapi.json` | openapi-typescript |
| `mobile-native/src/api/generated.ts` | same (identical copy) | copied by the sync script |

## Regenerate

```bash
python contract/sync_contract.py           # from the repo root, any shell
npm run contract:sync                      # same thing, from either frontend
```

Needs the Backend venv (auto-detected) and `npm install` done once in
`better-n8n-frontend/` (openapi-typescript is its devDependency). Output
is deterministic: re-running with no API changes produces no diff.

## Rules

1. **Never hand-edit** `openapi.json` or either `generated.ts`. If a type
   is wrong, fix the serializer/view/`extend_schema` and regenerate.
2. **Regenerate in the same change** as any route, serializer, permission,
   or query/response-shape change — the same moment `Backend/docs/API.md`
   gets its row. A contract diff in review is expected, not noise.
3. **New API code types against `generated.ts`**, not a fresh hand-written
   copy: `components["schemas"]["AgentConfig"]`,
   `paths["/api/orchestrator/agents/"]["get"]`, etc. Existing hand-written
   types in `src/api/` (web) and `mobile-native/src/api/` migrate to the
   generated ones when their module is next touched — do not mass-rewrite
   them in passing.
4. **Drift fails CI.** The backend workflow runs
   `sync_contract.py --check --schema-only` (no Node needed there) so a
   backend change without a regenerated `openapi.json` cannot merge.
   Full `--check` (including the TS copies) is a local step:
   `python contract/sync_contract.py --check`.
5. The hand-kept "pinned twins" this replaces over time — cron wording
   (`lib/cron.ts` ↔ `agents/triggers.py`), the effort ladder, the shipped
   default model in three places — stay pinned by their tests until their
   values live in the schema; when one moves into the contract, delete the
   twin and its pinning test together.

## Known limits

- **Schema coverage is partial.** drf-spectacular warns on generation
  (colliding operationIds, undocumented `@api_view` functions without
  `extend_schema`). Endpoints missing from `openapi.json` are missing
  from `generated.ts` too — the contract is only as complete as the
  `extend_schema` annotations. Widening coverage is ordinary, welcome
  work; shrinking it is a regression the drift check will not catch, so
  review contract diffs for deleted paths.
- `Backend/tests/e2e/contract_audit.py` still reads its schema from
  `Backend/test-reports/openapi.json`; point it at
  `contract/openapi.json` when next touched.
- The live `/api/schema/` endpoint stays admin-only
  (`Backend/workflow_backend/urls.py`) — committing the generated schema
  to the repo does not publish it.
