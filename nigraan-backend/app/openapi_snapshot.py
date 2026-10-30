"""Print the API's OpenAPI schema: the snapshot the frontend's types are generated from.

    make openapi    # writes nigraan-frontend/src/types/openapi.json, then regenerates api.ts

Two tests keep the chain honest, and neither needs a running server:
``tests/test_openapi_snapshot.py`` fails when the API changes and the snapshot
does not, and the frontend's ``api.drift.test.ts`` fails when ``api.ts`` falls
behind the snapshot (FRONTEND_PLAN.md F1, the drift check).

The output is ASCII-only, so a redirect through cmd.exe on Windows cannot
re-encode it. Import-time logging goes to stderr, so stdout is the schema alone.
"""

from __future__ import annotations

import json
import sys

from app.main import app


def main() -> None:
    json.dump(app.openapi(), sys.stdout, indent=2, ensure_ascii=True)
    sys.stdout.write("\n")


if __name__ == "__main__":
    main()
