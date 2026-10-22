"""Run the backend suite in batches, and never let a killed run look green.

`make test` used to be `docker compose run --rm api pytest`, and that command
**has not finished in some time**. The suite is SIGKILLed by the OOM killer at
roughly 80% of 1,283 tests — `mem_limit: 640m` against a process that grows as
it goes. Exit code 137, no summary line, and the last ~250 tests never run.

**The dangerous part is not the kill, it is how the kill reads.** Piped through
`tail` — which is what anyone does with 1,283 lines of progress dots — the shell
reports the *pipeline's* exit code, so a killed run prints a plausible tail and
exits 0. It looks exactly like a pass. That is how this went unnoticed, and it
is why this script treats 137 as its own loud category rather than as a failure
among others.

**Batching is the fix rather than a workaround, and that was measured.** No
single file leaks: 402 tests in one process pass, 62 pass, and the same 464
together are killed. It is accumulation across a long-lived process, so bounding
the process is the actual answer. Raising `mem_limit` would move the cliff
without removing it, and would hide it again at the new height.

Usage (via `make test`, which is where this belongs):

    python scripts/run_tests.py                 # whole suite, in batches
    python scripts/run_tests.py --batch 200     # smaller batches
    python scripts/run_tests.py -k evidence     # pass anything through to pytest
    python scripts/run_tests.py --only tests/test_accounts.py   # these files only

`docs/` is mounted read-only at `/docs`, so the plan checks run here too
instead of skipping as they do in a bare `docker compose run`.
"""

from __future__ import annotations

import argparse
import re
import subprocess
import sys
from pathlib import Path

#: Tests per batch. **Measured, not guessed**: 402 in one process passes and 464
#: is killed, so the cliff sits between them. 250 leaves room for the suite to
#: grow before anyone has to think about this again.
DEFAULT_BATCH = 250

ROOT = Path(__file__).resolve().parent.parent
BACKEND = ROOT / "nigraan-backend"
COMPOSE = ["docker", "compose", "run", "--rm", "-T", "-v", f"{ROOT / 'docs'}:/docs:ro", "api"]

#: What the OOM killer leaves behind. 128 + SIGKILL(9); Docker reports it
#: verbatim, and it is indistinguishable from a normal failure unless you look.
SIGKILL_EXIT = 137

SUMMARY = re.compile(r"(\d+) (passed|failed|skipped|error|errors|xfailed|xpassed)")


def collect(only: list[str]) -> dict[str, int]:
    """How many tests each file holds, so batches are sized by tests not files.

    **File count is a bad proxy and that is not a guess either**: one four-file
    batch held 62 tests and one three-file batch held 402. Batching by files
    would put those in the same bucket and learn nothing.
    """
    result = subprocess.run(  # noqa: S603
        [
            *COMPOSE,
            "pytest",
            *only,
            "--collect-only",
            "-q",
            "--no-header",
            "-p",
            "no:cacheprovider",
        ],
        cwd=ROOT,
        capture_output=True,
        text=True,
    )
    counts: dict[str, int] = {}
    for line in result.stdout.splitlines():
        if "::" not in line or not line.startswith("tests/"):
            continue
        counts[line.split("::", 1)[0]] = counts.get(line.split("::", 1)[0], 0) + 1
    if not counts:
        print("could not collect any tests — is the stack up? (make up)", file=sys.stderr)
        print(result.stdout[-2000:] or result.stderr[-2000:], file=sys.stderr)
        raise SystemExit(2)
    return counts


def batches(counts: dict[str, int], limit: int) -> list[list[str]]:
    """Group files into runs of at most `limit` tests, keeping file order.

    A single file larger than the limit gets a batch of its own rather than
    being split — pytest can split it, but then a failure's reproduction command
    is no longer "run this file", which is the thing anyone actually wants.
    """
    out: list[list[str]] = []
    current: list[str] = []
    running = 0
    for name, size in counts.items():
        if current and running + size > limit:
            out.append(current)
            current, running = [], 0
        current.append(name)
        running += size
    if current:
        out.append(current)
    return out


def run(files: list[str], extra: list[str]) -> tuple[int, str, list[str]]:
    """One batch, returning its exit code, summary line and what went wrong.

    **`-rfE` is not optional here.** The first version of this script printed
    only the summary line, so a red batch said *"1 failed, 210 passed, 1 error"*
    and left you to re-run eleven files for nine minutes to find out which. A
    runner that makes you reproduce a failure to name it is barely better than
    the killed run it replaced.
    """
    proc = subprocess.run(  # noqa: S603
        [
            *COMPOSE,
            "pytest",
            *files,
            "-q",
            "--no-header",
            "-rfE",
            "--tb=line",
            "-p",
            "no:cacheprovider",
            *extra,
        ],
        cwd=ROOT,
        capture_output=True,
        text=True,
    )
    lines = proc.stdout.strip().splitlines() or ["(no output)"]
    named = [line for line in lines if line.startswith(("FAILED", "ERROR"))]
    return proc.returncode, lines[-1], named


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--batch", type=int, default=DEFAULT_BATCH, help="tests per batch")
    parser.add_argument("--only", nargs="+", default=[], help="run these test files only")
    args, extra = parser.parse_known_args()

    print(f"collecting from {BACKEND.name} ...")
    counts = collect(args.only)
    groups = batches(counts, args.batch)
    total = sum(counts.values())
    print(f"{total} tests in {len(counts)} files -> {len(groups)} batches of <= {args.batch}")
    print("-" * 78)

    passed = failed = skipped = 0
    killed: list[int] = []
    bad: list[int] = []

    for number, files in enumerate(groups, start=1):
        size = sum(counts[f] for f in files)
        print(f"[{number}/{len(groups)}] {len(files)} files, {size} tests ...", flush=True)
        code, tail, named = run(files, extra)

        if code == SIGKILL_EXIT:
            # Named explicitly, because the whole point of this script is that
            # this outcome stopped being invisible.
            killed.append(number)
            print(f"    KILLED (exit 137, out of memory) :: {tail}")
            print(f"    files: {' '.join(files)}")
            continue

        for count, kind in SUMMARY.findall(tail):
            if kind == "passed":
                passed += int(count)
            elif kind == "skipped":
                skipped += int(count)
            elif kind in ("failed", "error", "errors"):
                failed += int(count)
        if code != 0:
            bad.append(number)
        print(f"    {'ok  ' if code == 0 else 'FAIL'} :: {tail}")
        for line in named:
            print(f"      {line}")

    print("-" * 78)
    print(f"{passed} passed, {failed} failed, {skipped} skipped across {len(groups)} batches")

    if killed:
        print(f"\n{len(killed)} batch(es) were KILLED before reporting: {killed}")
        print("Those tests did not run. Lower --batch and try again.")
        print("This is exit 137, the OOM killer — not a test failure, and not a pass.")
        return 137
    if bad:
        print(f"\nfailing batches: {bad}")
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
