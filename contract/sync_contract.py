#!/usr/bin/env python
"""Regenerate the API contract from the Django backend.

The contract is the single source of truth both frontends type against:

    Backend serializers/views (drf-spectacular)
        -> contract/openapi.json                      (this script, step 1)
        -> better-n8n-frontend/src/api/generated.ts   (openapi-typescript)
        -> mobile-native/src/api/generated.ts         (identical copy)

Run from anywhere (paths resolve from this file's location):

    python contract/sync_contract.py            # regenerate everything
    python contract/sync_contract.py --check    # fail if committed files drift
    python contract/sync_contract.py --check --schema-only
                                                # drift-check openapi.json only
                                                # (no Node needed; used by CI)

Rules (see contract/README.md):
- Never hand-edit openapi.json or either generated.ts. Regenerate.
- A route/serializer/permission change lands with its regenerated contract
  in the same change, exactly like its Backend/docs/API.md row.
- New frontend/mobile API code types against generated.ts
  (`components["schemas"]["..."]`, `paths["/api/..."]`) instead of
  hand-declaring a second copy of a response shape. Existing hand-written
  types in src/api/ migrate when their module is next touched.

Python discovery for the Django step: $CONTRACT_PYTHON, then
Backend/venv (Scripts/python.exe on Windows, bin/python elsewhere), then
the interpreter running this script. In CI the backend job installs
requirements into the runner python, so sys.executable is correct there.
"""
from __future__ import annotations

import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
BACKEND = ROOT / "Backend"
SCHEMA = ROOT / "contract" / "openapi.json"
TS_TARGETS = [
    ROOT / "better-n8n-frontend" / "src" / "api" / "generated.ts",
    ROOT / "mobile-native" / "src" / "api" / "generated.ts",
]
BIN_CANDIDATES = [
    ROOT / "better-n8n-frontend" / "node_modules" / ".bin" / "openapi-typescript.cmd",
    ROOT / "better-n8n-frontend" / "node_modules" / ".bin" / "openapi-typescript",
]


def backend_python() -> str:
    env = os.environ.get("CONTRACT_PYTHON")
    if env:
        return env
    venv = BACKEND / "venv"
    for candidate in (venv / "Scripts" / "python.exe", venv / "bin" / "python"):
        if candidate.exists():
            return str(candidate)
    return sys.executable


def generate_schema(dest: Path) -> None:
    env = dict(os.environ, DJANGO_SETTINGS_MODULE="workflow_backend.settings.test")
    result = subprocess.run(
        [backend_python(), "manage.py", "spectacular", "--file", str(dest)],
        cwd=BACKEND, env=env, capture_output=True, text=True,
    )
    if result.returncode != 0:
        sys.stderr.write(result.stdout[-2000:])
        sys.stderr.write(result.stderr[-4000:])
        raise SystemExit(f"spectacular failed (exit {result.returncode}); see above")


def openapi_typescript_bin() -> str:
    for candidate in BIN_CANDIDATES:
        if candidate.exists():
            return str(candidate)
    found = shutil.which("openapi-typescript")
    if found:
        return found
    raise SystemExit(
        "openapi-typescript not found. Run `npm install` in better-n8n-frontend/ "
        "(it is a devDependency there), then re-run this script."
    )


def generate_ts(schema: Path, dest: Path) -> None:
    result = subprocess.run(
        [openapi_typescript_bin(), str(schema), "-o", str(dest)],
        capture_output=True, text=True,
    )
    if result.returncode != 0:
        sys.stderr.write(result.stdout[-2000:])
        sys.stderr.write(result.stderr[-4000:])
        raise SystemExit(f"openapi-typescript failed (exit {result.returncode}); see above")


def same_bytes(a: Path, b: Path) -> bool:
    return a.exists() and b.exists() and a.read_bytes() == b.read_bytes()


def main() -> int:
    args = sys.argv[1:]
    check = "--check" in args
    schema_only = "--schema-only" in args

    with tempfile.TemporaryDirectory() as tmp:
        tmp_schema = Path(tmp) / "openapi.json"
        generate_schema(tmp_schema)

        if check:
            drift = []
            if not same_bytes(tmp_schema, SCHEMA):
                drift.append("contract/openapi.json")
            if not schema_only:
                tmp_ts = Path(tmp) / "generated.ts"
                generate_ts(tmp_schema, tmp_ts)
                drift += [str(p.relative_to(ROOT)) for p in TS_TARGETS
                          if not same_bytes(tmp_ts, p)]
            if drift:
                print("Contract drift — regenerate and commit:")
                for path in drift:
                    print(f"  {path}")
                print("Run: python contract/sync_contract.py")
                return 1
            print("Contract is in sync.")
            return 0

        shutil.copyfile(tmp_schema, SCHEMA)
        print(f"wrote {SCHEMA.relative_to(ROOT)}")
        if schema_only:
            return 0
        tmp_ts = Path(tmp) / "generated.ts"
        generate_ts(SCHEMA, tmp_ts)
        for target in TS_TARGETS:
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(tmp_ts, target)
            print(f"wrote {target.relative_to(ROOT)}")
        return 0


if __name__ == "__main__":
    raise SystemExit(main())
