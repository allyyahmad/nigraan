"""Pick the backend tests a change can affect, and run only those.

    python scripts/select_tests.py                # list what changed and what it selects
    python scripts/select_tests.py --run          # and run them (make test-changed)
    python scripts/select_tests.py --base main    # everything since main, not just uncommitted

**Why.** `make test` runs about 1,500 tests in seven sequential batches and
takes most of an hour, mostly because the live tests sign in through cost-12
bcrypt on a host that is also running the demo stack. Most changes touch a
corner of that.

**How a test is chosen, and why it does not miss what it should catch.** A
change reaches a test in one of two ways, and both are followed:

1. **By import.** Every module under `app/` and `tests/` is parsed, and a test
   is selected if it imports a changed module directly or through any chain of
   imports. A unit test of a helper is found this way.
2. **By HTTP.** A live test imports nothing from the server it calls, so the
   import graph alone would miss it. For every router that imports a changed
   module (directly or through a chain), its URL prefix is taken, and every
   test that names that prefix is selected. A change deep in `app/auth/` reaches
   `/auth` and `/admin/users` this way.
3. **By name.** A console command is run as `python -m app.unlock`, which is
   neither an import nor a route; a test that names a reached module in full
   is selected.

**When it refuses to choose.** A change to something every request or test
passes through (models, migrations, the database layer, core configuration, the
app's assembly, the auth dependency, the realtime server, the test fixtures, the
dependencies) selects the whole suite, because there the subset would be a
guess. So does a change it cannot place.

The full suite still runs at each phase's exit; this is for the steps between.
"""

from __future__ import annotations

import argparse
import ast
import re
import subprocess
import sys
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
BACKEND = ROOT / "nigraan-backend"

#: Changes that every request or test passes through: the whole suite runs.
EVERYTHING = (
    "app/models/",
    "app/db/",
    "app/core/",
    "app/main.py",
    "app/auth/deps.py",
    "app/auth/socket_auth.py",
    "app/realtime/",
    "alembic/",
    "tests/conftest.py",
    "pyproject.toml",
    "requirements",
    "Dockerfile",
    "alembic.ini",
)

#: The plan checks read these documents.
DOC_TESTS = {
    "docs/IMPLEMENTATION_PLAN.md": [
        "tests/test_plan_parity.py",
        "tests/test_frontend_plan_coverage.py",
    ],
    "docs/FRONTEND_PLAN.md": ["tests/test_frontend_plan_coverage.py"],
    "docs/SRS_v2.md": ["tests/test_frontend_plan_coverage.py"],
}

PREFIX = re.compile(r"APIRouter\([^)]*prefix\s*=\s*[\"']([^\"']+)[\"']")
ROUTE = re.compile(r"@router\.(?:get|post|put|patch|delete|websocket)\(\s*[\"'](/[^\"'/{]*)")


def changed_files(base: str) -> list[str]:
    """Files changed against `base` in the working tree, plus untracked ones."""

    def git(*args: str) -> list[str]:
        out = subprocess.run(  # noqa: S603 — git, with arguments written here
            ["git", *args],  # noqa: S607 — whichever git is on PATH, as a developer runs it
            cwd=ROOT,
            capture_output=True,
            text=True,
            check=True,
        )
        return [line.strip() for line in out.stdout.splitlines() if line.strip()]

    return sorted(
        set(git("diff", "--name-only", base))
        | set(git("ls-files", "--others", "--exclude-standard"))
    )


def module_name(path: Path) -> str:
    parts = list(path.relative_to(BACKEND).with_suffix("").parts)
    if parts[-1] == "__init__":
        parts.pop()
    return ".".join(parts)


def import_graph() -> tuple[dict[str, Path], dict[str, set[str]]]:
    """Every module under app/ and tests/, and who imports whom (reversed)."""
    files = {module_name(p): p for d in ("app", "tests") for p in (BACKEND / d).rglob("*.py")}
    importers: dict[str, set[str]] = defaultdict(set)
    for name, path in files.items():
        tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
        package = name if path.name == "__init__.py" else name.rpartition(".")[0]
        for node in ast.walk(tree):
            targets: list[str] = []
            if isinstance(node, ast.Import):
                targets = [a.name for a in node.names]
            elif isinstance(node, ast.ImportFrom):
                base = node.module or ""
                if node.level:
                    anchor = package.split(".")
                    anchor = anchor[: len(anchor) - (node.level - 1)]
                    base = ".".join([*anchor, base] if base else anchor)
                targets = [f"{base}.{a.name}" for a in node.names] + [base]
            for target in targets:
                # `import app.a.b` runs app.a too; count the deepest module that exists.
                while target and target not in files:
                    target = target.rpartition(".")[0]
                if target and target != name:
                    importers[target].add(name)
    return files, importers


def upstream(start: set[str], importers: dict[str, set[str]]) -> set[str]:
    """`start` and everything that imports any of it, however indirectly."""
    seen, todo = set(start), list(start)
    while todo:
        for parent in importers.get(todo.pop(), ()):
            if parent not in seen:
                seen.add(parent)
                todo.append(parent)
    return seen


def select(changes: list[str]) -> tuple[list[str] | None, list[str]]:
    """The test files to run (None for all of them), and why."""
    why: list[str] = []
    backend = [
        c.removeprefix("nigraan-backend/") for c in changes if c.startswith("nigraan-backend/")
    ]

    for c in backend:
        if c.startswith(EVERYTHING):
            return None, [f"{c} is shared by everything: the whole suite"]

    files, importers = import_graph()
    by_path = {str(p.relative_to(BACKEND)).replace("\\", "/"): n for n, p in files.items()}
    changed: set[str] = set()
    tests: set[str] = set()
    for c in backend:
        if c in by_path:
            if c.startswith("tests/"):
                tests.add(c)
            else:
                changed.add(by_path[c])
        elif c.startswith("app/") and (BACKEND / c).exists():
            # A data file (a word list, a template): its directory's modules.
            folder = c.rpartition("/")[0]
            near = {
                n
                for p, n in by_path.items()
                if p.startswith(f"{folder}/") and p.count("/") == c.count("/")
            }
            changed |= near
            why.append(f"{c}: counted as a change to {', '.join(sorted(near)) or 'nothing'}")
        elif c.startswith("app/") and not (BACKEND / c).exists():
            # Whatever imported it is now broken, and nothing names it any more.
            return None, [f"{c} was removed: the whole suite"]
        elif c.startswith("app/"):
            return None, [f"{c} could not be placed: the whole suite"]
    for c in changes:
        for doc, doc_tests in DOC_TESTS.items():
            if c == doc:
                tests |= set(doc_tests)
                why.append(f"{c}: the plan checks")

    reached = upstream(changed, importers)
    for name in sorted(reached):
        if name.startswith("tests."):
            tests.add(str(files[name].relative_to(BACKEND)).replace("\\", "/"))
    imported = len(tests)

    prefixes: set[str] = set()
    for name in reached:
        if name.startswith("app."):
            source = files[name].read_text(encoding="utf-8")
            if "APIRouter(" in source:
                prefixes |= set(PREFIX.findall(source)) or {
                    p for p in ROUTE.findall(source) if len(p) > 1
                }
    named = {n for n in reached if n.startswith("app.") and n.count(".") >= 1}
    for name, path in files.items():
        if name.startswith("tests.") and path.name.startswith("test_"):
            text = path.read_text(encoding="utf-8")
            if any(p in text for p in prefixes) or any(f'"{n}"' in text for n in named):
                tests.add(str(path.relative_to(BACKEND)).replace("\\", "/"))
    if prefixes:
        why.append(f"routes reached: {', '.join(sorted(prefixes))}")
    why.append(
        f"{len(changed)} changed modules; {imported} tests by import, {len(tests) - imported} more by route or name"
    )
    return sorted(t for t in tests if Path(t).name.startswith("test_")), why


def main() -> int:
    parser = argparse.ArgumentParser(description="Run the backend tests a change can affect.")
    parser.add_argument("--base", default="HEAD", help="compare against this ref (default: HEAD)")
    parser.add_argument("--run", action="store_true", help="run the selected tests")
    args, extra = parser.parse_known_args()

    changes = changed_files(args.base)
    print(f"{len(changes)} files changed against {args.base}")
    selected, why = select(changes)
    for line in why:
        print(f"  {line}")
    runner = [sys.executable, str(ROOT / "scripts" / "run_tests.py")]
    if selected is None:
        print("-> the whole suite")
        return subprocess.call([*runner, *extra]) if args.run else 0  # noqa: S603
    if not selected:
        print("-> no backend test can be affected")
        return 0
    print(f"-> {len(selected)} test files:")
    for t in selected:
        print(f"     {t}")
    return subprocess.call([*runner, "--only", *selected, *extra]) if args.run else 0  # noqa: S603


if __name__ == "__main__":
    raise SystemExit(main())
