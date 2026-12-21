"""Set Nigraan up on a machine, in one command, and say what is missing.

    python scripts/setup.py                  # set up for development, asking for what it needs
    python scripts/setup.py --demo           # then start demo mode, as for a recording
    python scripts/setup.py --check          # only check: change nothing
    python scripts/setup.py --models-zip PATH --yes

Windows, macOS and Linux alike: standard-library Python, no `make` needed.
**Safe to run again.** Each step does nothing when its work is already done, and
it never changes an account: every seeded account keeps the development password
and the authenticator key it has. Only on a brand-new machine, with no Nigraan
data in Docker yet, does it give the database and MinIO random internal
passwords of their own (in `.env`); a machine already set up keeps the ones its
data was made with.

The steps, in order: the tools this needs; the AI models, restored from the
team's zip and checked against known checksums; the settings files; the
JavaScript packages; the stack (built, started, migrated, the signing keys made,
the estate seeded); and, with `--demo`, demo mode with the console built.
"""

from __future__ import annotations

import argparse
import csv
import hashlib
import io
import os
import re
import secrets
import shutil
import socket
import subprocess
import sys
import time
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent

OK, WARN, FAIL = "ok", "warn", "fail"
MARK = {OK: "[ OK ]", WARN: "[WARN]", FAIL: "[FAIL]"}

#: What the system loads, with the SHA-256 of the copy that was measured. The
#: Tier-1 and Tier-2 models exist only in the team's zip; the others it holds
#: too, and `make weights` can also build them.
MODELS = {
    "models/tier1/tier1_v3.onnx": (
        "447b366b3121d57ca250b4a46b4808c934c4856afc4b235cb7da5a18b986122e",
        "Tier-1 v4 (the file keeps v3's name)",
    ),
    "models/tier2/tier2_videomae_int8.onnx": (
        "9f945f3e28b74b80eba4a7df0cc8968a30b56c720e8dcbc170d0df8ab6d5f852",
        "Tier-2 VideoMAE, int8",
    ),
    "models/yolov8n.onnx": (
        "87ebe80ac69fa7767997346e38110dc83be2b3a47fde2b64a5867fc6cee30ae4",
        "person detector",
    ),
    "models/face_detection_yunet_2023mar.onnx": (
        "8f2383e4dd3cfbb4553ea8718107fc0423210dc964f9f4280604804ed2552fa4",
        "face detector, for blurring",
    ),
    "models/osnet_x0_25_msmt17.onnx": (
        "446b51791db7234d84b2ff224cd2198429860592f839fa12142be5a6420db63c",
        "re-identification",
    ),
    "models/osnet_ain_x1_0_msmt17.onnx": (
        "ecc86fc6107986dd3f7d9be1223e7ad0c5d389a9a2ebe8abe6e1a1ca0724173a",
        "re-identification, the second check",
    ),
}
#: Played by the switched-off Recorded footage camera; optional.
FOOTAGE = "rtsp/fixtures/cam-04.mp4"
ZIP_NAME = "nigraan-unpushed-files.zip"
PORTS = {8000: "API", 8080: "console", 5432: "Postgres", 6379: "Redis", 9000: "MinIO"}


# ── output and running things ────────────────────────────────────────────────


def say(text: str = "") -> None:
    print(text, flush=True)


def line(state: str, text: str) -> None:
    say(f"  {MARK[state]} {text}")


def tool(name: str) -> str | None:
    """A program's full path (pnpm is `pnpm.cmd` on Windows), or None."""
    return shutil.which(name)


def run(args: list[str], cwd: Path = ROOT, quiet: bool = False, timeout: int = 1800) -> bool:
    """Run a command, showing its output unless `quiet`; True when it succeeded."""
    path = tool(args[0]) or args[0]
    try:
        done = subprocess.run(  # noqa: S603 — commands are this script's own
            [path, *args[1:]],
            cwd=cwd,
            capture_output=quiet,
            # Docker prints UTF-8; Windows would read it as its old code page and
            # fail on the first character outside it.
            encoding="utf-8",
            errors="replace",
            timeout=timeout,
            check=False,
        )
    except (OSError, subprocess.SubprocessError) as err:
        line(FAIL, f"{' '.join(args[:3])}: {err}")
        return False
    if done.returncode != 0 and quiet:
        tail = (done.stderr or done.stdout or "").strip().splitlines()[-3:]
        for text in tail:
            say(f"         {text}")
    return done.returncode == 0


def output(args: list[str]) -> str:
    path = tool(args[0])
    if not path:
        return ""
    try:
        return subprocess.run(  # noqa: S603
            [path, *args[1:]],
            capture_output=True,
            encoding="utf-8",
            errors="replace",
            timeout=60,
            check=False,
        ).stdout.strip()
    except (OSError, subprocess.SubprocessError):
        return ""


def version(text: str) -> tuple[int, ...]:
    found = re.search(r"(\d+)\.(\d+)(?:\.(\d+))?", text)
    return tuple(int(n) for n in found.groups() if n) if found else ()


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for block in iter(lambda: handle.read(1 << 20), b""):
            digest.update(block)
    return digest.hexdigest()


# ── 1. tools ─────────────────────────────────────────────────────────────────


def check_tools() -> bool:
    say("\n1. TOOLS")
    good = True
    py = sys.version_info
    line(OK if py >= (3, 10) else FAIL, f"Python {py.major}.{py.minor}")
    good &= py >= (3, 10)

    if not tool("docker"):
        line(FAIL, "Docker is not installed: Docker Desktop, https://docs.docker.com/get-docker/")
        return False
    if not output(["docker", "info", "--format", "{{.ServerVersion}}"]):
        line(FAIL, "Docker is installed but not running: start Docker Desktop")
        return False
    compose = version(output(["docker", "compose", "version", "--short"]))
    line(
        OK if compose >= (2, 24) else FAIL,
        f"Docker Compose {'.'.join(map(str, compose)) or 'missing'}"
        + ("" if compose >= (2, 24) else ": 2.24 or newer is needed"),
    )
    good &= compose >= (2, 24)

    node = version(output(["node", "--version"]))
    line(
        OK if node >= (20,) else FAIL,
        f"Node.js {'.'.join(map(str, node)) or 'missing'}"
        + ("" if node >= (20,) else ": 20 or newer, https://nodejs.org"),
    )
    good &= node >= (20,)
    pnpm = version(output(["pnpm", "--version"]))
    if pnpm:
        line(OK, f"pnpm {'.'.join(map(str, pnpm))}")
    else:
        line(FAIL, "pnpm is missing: run `corepack enable` (it comes with Node.js)")
        good = False

    ours = output(["docker", "compose", "ps", "-q"])
    for port, what in PORTS.items():
        with socket.socket() as probe:
            probe.settimeout(0.5)
            busy = probe.connect_ex(("127.0.0.1", port)) == 0
        if busy and not ours:
            line(WARN, f"port {port} ({what}) is taken by another program; stop it first")
    return good


# ── 2. models ────────────────────────────────────────────────────────────────


def find_zip(given: str | None) -> Path | None:
    if given:
        return Path(given).expanduser()
    for place in (Path.home() / "Downloads", ROOT, ROOT.parent):
        candidate = place / ZIP_NAME
        if candidate.exists():
            return candidate
    return None


def restore_from_zip(archive: Path, wanted: list[str], root: Path = ROOT) -> list[str]:
    """Copy the wanted files out of the team's zip, checked against its manifest."""
    restored = []
    with zipfile.ZipFile(archive) as z:
        manifest = list(csv.DictReader(io.StringIO(z.read("MANIFEST.csv").decode("utf-8"))))
        for row in manifest:
            if row["destination"] not in wanted:
                continue
            target = root / row["destination"]
            target.parent.mkdir(parents=True, exist_ok=True)
            with z.open(row["stored_as"]) as src, target.open("wb") as dst:
                shutil.copyfileobj(src, dst, 1 << 20)
            if sha256(target) != row["sha256"]:
                target.unlink()
                raise ValueError(f"{row['destination']}: the copy in the zip is damaged")
            restored.append(row["destination"])
    return restored


def check_models(zip_path: str | None, change: bool) -> bool:
    say("\n2. AI MODELS")
    missing, wrong = [], []
    for rel, (digest, what) in MODELS.items():
        path = ROOT / rel
        if not path.exists():
            missing.append(rel)
        elif sha256(path) != digest:
            wrong.append(rel)
            line(WARN, f"{rel} ({what}) differs from the measured copy")
        else:
            line(OK, f"{what}")
    footage = (ROOT / FOOTAGE).exists()
    if missing and change:
        archive = find_zip(zip_path)
        if archive and archive.exists():
            say(f"  restoring {len(missing)} file(s) from {archive.name} ...")
            try:
                for rel in restore_from_zip(archive, [*missing, *([] if footage else [FOOTAGE])]):
                    line(OK, f"restored {rel}")
            except (ValueError, KeyError, zipfile.BadZipFile) as err:
                line(FAIL, str(err))
            missing = [rel for rel in missing if not (ROOT / rel).exists()]
            footage = (ROOT / FOOTAGE).exists()
        else:
            line(FAIL, f"{ZIP_NAME} not found: put it in Downloads, or pass --models-zip PATH")
    for rel in missing:
        line(FAIL, f"missing: {rel} ({MODELS[rel][1]})")
    line(
        OK if footage else WARN,
        "the Recorded footage camera's clip"
        + ("" if footage else f" is missing ({FOOTAGE}): that camera will show nothing"),
    )
    return not missing


# ── 3. settings ──────────────────────────────────────────────────────────────

DEMO_FIELDS = [
    ("SMTP_USERNAME", "Gmail address that sends the alerts (blank: no real email)", False),
    ("SMTP_PASSWORD", "its 16-letter app password", True),
    ("MAIL_REDIRECTS", "real inboxes for command and manager (login=inbox,login=inbox)", False),
    ("DEMO_CAMERA_1_URL", "first phone camera's RTSP address (blank to add later)", False),
    ("DEMO_CAMERA_2_URL", "second phone camera's RTSP address (optional)", False),
]


#: What the services use to reach Postgres and MinIO; nobody signs in with them.
#: A new machine gets its own; the people's passwords live in the database and
#: are never touched.
INTERNAL_SECRETS = (
    "POSTGRES_PASSWORD",
    "NIGRAAN_APP_PASSWORD",
    "NIGRAAN_READONLY_PASSWORD",
    "MINIO_SECRET_KEY",
)
#: Postgres keeps the password it was created with, so these existing means
#: the passwords are already decided.
DATA_VOLUMES = ("nigraan_pgdata", "nigraan_miniodata")
ENV_HEADER = """\
# Written by scripts/setup.py for this machine (git ignores it).
# The internal passwords the services use to reach the database and MinIO: not
# anyone's sign-in. Never change them while the data exists. Postgres keeps the
# password it was created with, and every service would be locked out.
"""


def existing_data() -> set[str] | None:
    """Which of Nigraan's data volumes Docker holds; None when Docker cannot say."""
    path = tool("docker")
    if not path:
        return None
    try:
        done = subprocess.run(  # noqa: S603
            [path, "volume", "ls", "-q"],
            capture_output=True,
            encoding="utf-8",
            errors="replace",
            timeout=60,
            check=False,
        )
    except (OSError, subprocess.SubprocessError):
        return None
    return set(done.stdout.split()) & set(DATA_VOLUMES) if done.returncode == 0 else None


def create_env(env: Path) -> None:
    """A brand-new machine gets random internal passwords; any other, the defaults."""
    found = existing_data()
    if found == set():
        values = "".join(f"{key}={secrets.token_hex(16)}\n" for key in INTERNAL_SECRETS)
        env.write_text(ENV_HEADER + values, encoding="utf-8", newline="\n")
        line(OK, ".env created with new internal passwords for the database and MinIO")
        return
    env.write_text("", encoding="utf-8", newline="\n")
    line(OK, ".env created (empty: every default applies)")
    if found:
        line(
            WARN,
            "this machine already has Nigraan data, so it keeps the passwords that data was "
            "made with: if an earlier .env set its own, put that file back",
        )


def check_settings(change: bool, ask: bool) -> bool:
    say("\n3. SETTINGS")
    env = ROOT / ".env"
    if not env.exists() and change:
        create_env(env)
    else:
        line(OK if env.exists() else WARN, ".env" + ("" if env.exists() else " missing"))
    if env.exists():
        own = re.search(r"^POSTGRES_PASSWORD=(?!nigraan\s*$)\S", env.read_text("utf-8"), re.M)
        line(
            OK,
            "internal passwords: "
            + ("this machine's own" if own else "the development defaults (fine on one laptop)"),
        )

    demo = ROOT / ".env.demo"
    template = ROOT / ".env.demo.example"
    if demo.exists():
        values = dict(
            entry.split("=", 1)
            for entry in demo.read_text(encoding="utf-8").splitlines()
            if "=" in entry and not entry.startswith("#")
        )
        line(OK, ".env.demo present")
        line(
            OK if values.get("SMTP_USERNAME") else WARN,
            "real email "
            + (
                "set up" if values.get("SMTP_USERNAME") else "not set up: alerts go to Mailpit only"
            ),
        )
        line(
            OK if values.get("DEMO_CAMERA_1_URL") else WARN,
            "camera 1 "
            + (
                "set"
                if values.get("DEMO_CAMERA_1_URL")
                else "not set: add DEMO_CAMERA_1_URL to .env.demo"
            ),
        )
        return True
    if not change:
        line(WARN, ".env.demo missing: run without --check to create it")
        return True
    text = template.read_text(encoding="utf-8")
    if ask:
        say("  .env.demo holds what only demo mode uses. Press Enter to leave any blank.")
        for key, prompt, secret in DEMO_FIELDS:
            if secret:
                import getpass  # noqa: PLC0415

                value = getpass.getpass(f"  {prompt}: ").strip()
            else:
                value = input(f"  {prompt}: ").strip()
            if value:
                text = re.sub(rf"^{key}=.*$", f"{key}={value}", text, flags=re.M)
        if re.search(r"^SMTP_USERNAME=\S", text, flags=re.M):
            username = re.search(r"^SMTP_USERNAME=(\S+)", text, flags=re.M).group(1)
            text = re.sub(r"^SMTP_HOST=.*$", "SMTP_HOST=smtp.gmail.com", text, flags=re.M)
            text = re.sub(r"^MAIL_FROM=.*$", f"MAIL_FROM={username}", text, flags=re.M)
    demo.write_text(text, encoding="utf-8", newline="\n")
    line(OK, ".env.demo created from .env.demo.example (git ignores it)")
    return True


# ── 4. packages ──────────────────────────────────────────────────────────────


def install_packages(change: bool) -> bool:
    say("\n4. JAVASCRIPT PACKAGES")
    good = True
    for folder in (".", "nigraan-frontend", "nigraan-mobile"):
        here = ROOT / folder
        name = "repository tools" if folder == "." else folder
        if not change:
            present = (here / "node_modules").exists()
            line(OK if present else WARN, f"{name}" + ("" if present else ": not installed yet"))
            continue
        ok = run(["pnpm", "install", "--frozen-lockfile"], cwd=here, quiet=True)
        line(OK if ok else FAIL, f"{name} installed")
        good &= ok
    return good


# ── 5. the stack ─────────────────────────────────────────────────────────────

COMPOSE = ["docker", "compose"]
DEMO = [
    "docker", "compose", "--env-file", ".env", "--env-file", ".env.demo", "--env-file", ".env.lan",
    "-f", "docker-compose.yml", "-f", "docker-compose.demo.yml", "--profile", "public",
]  # fmt: skip
CORE = ["api", "worker", "triage"]


def start_stack(change: bool, rebuild: bool = False) -> bool:
    say("\n5. THE STACK")
    if not change:
        up = output([*COMPOSE, "ps", "--format", "{{.Service}} {{.Status}}"]).splitlines()
        line(OK if up else WARN, f"{len(up)} service(s) running" if up else "not running")
        return True
    steps = [
        # Docker builds an image that is missing by itself; `--rebuild` forces every
        # one again (after a dependency change), which took 20 minutes on a re-run.
        (
            "built and started (the first time takes a while)",
            [*COMPOSE, "up", "-d", *(["--build"] if rebuild else [])],
        ),
        ("core services healthy", [*COMPOSE, "up", "-d", "--wait", *CORE]),
        ("database migrated", [*COMPOSE, "run", "--rm", "api", "alembic", "upgrade", "head"]),
        (
            "signing keys ready",
            [*COMPOSE, "run", "--rm", "api", "python", "-m", "app.auth.keys", "ensure"],
        ),
        (
            "estate seeded (left alone if it has data)",
            [*COMPOSE, "run", "--rm", "api", "python", "-m", "app.seed"],
        ),
    ]
    for label, args in steps:
        ok = run(args, quiet=True)
        line(OK if ok else FAIL, label)
        if not ok:
            return False
    return True


def start_demo() -> bool:
    say("\n6. DEMO MODE")
    if not run(["pnpm", "-C", "nigraan-frontend", "build"], quiet=True):
        line(FAIL, "the console did not build")
        return False
    line(OK, "console built")
    run([sys.executable, "scripts/lan_address.py", "--write", ".env.lan"], quiet=False)
    for label, args in (
        ("demo mode started", [*DEMO, "up", "-d"]),
        ("core services healthy", [*DEMO, "up", "-d", "--wait", *CORE, "web"]),
    ):
        ok = run(args, quiet=True)
        line(OK if ok else FAIL, label)
        if not ok:
            return False
    say(
        "  Next: make demo-reset-real (or the same command from deploy/README.md), then make demo-check."
    )
    return True


def main() -> int:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--check", action="store_true", help="only check; change nothing")
    parser.add_argument("--demo", action="store_true", help="finish in demo mode")
    parser.add_argument("--models-zip", help=f"the team's {ZIP_NAME} (default: Downloads)")
    parser.add_argument(
        "--yes", action="store_true", help="ask nothing; leave .env.demo's values blank"
    )
    parser.add_argument(
        "--rebuild", action="store_true", help="rebuild every image (after a dependency change)"
    )
    args = parser.parse_args()
    change = not args.check
    os.chdir(ROOT)
    started = time.monotonic()

    say("NIGRAAN SETUP" + ("  (check only)" if args.check else ""))
    if not check_tools():
        say("\nInstall what is marked [FAIL], then run this again.")
        return 1
    models = check_models(args.models_zip, change)
    check_settings(change, ask=change and not args.yes and sys.stdin.isatty())
    packages = install_packages(change)
    stack = start_stack(change, args.rebuild) if models else False
    if not models:
        say("\n5. THE STACK\n  [WARN] not started: the models above are needed first")
    demo = start_demo() if args.demo and stack and packages else None

    say(f"\nDONE in {int(time.monotonic() - started)} s")
    if args.check:
        return 0 if models else 1
    if stack:
        say(
            "  Development: the console with `pnpm -C nigraan-frontend dev` at http://127.0.0.1:5173"
        )
        if demo is None:
            say(
                "  Demo mode:   python scripts/setup.py --demo (or make demo-up), console at http://localhost:8080"
            )
        say(
            "  Every account's password: nigraan-dev-1234 (admin@, operator@, command@, guard@ … nigraan.example)"
        )
    return 0 if stack and packages and demo is not False else 1


if __name__ == "__main__":
    sys.exit(main())
