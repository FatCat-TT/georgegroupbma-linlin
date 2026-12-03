"""Send incremental, size-bounded releases through Retiehe's official CLI."""
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import tempfile

SITE = "georgegroupbma-linlin"
BUDGET = 1_500_000
MAX_STAGE_FILES = 1000
STATE = Path(".retiehe-published")
TEXT = {".html", ".htm", ".css", ".js", ".mjs", ".cjs", ".json", ".xml", ".txt", ".md", ".webmanifest"}


def publish(stage):
    subprocess.run(
        ["deno", "run", "-A", "https://host.retiehe.com/cli", "deploy",
         "--site", SITE, "--outdir", os.path.relpath(stage)],
        check=True,
    )


def write_file(source, dest):
    dest.parent.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(source, dest)


def send_batch(stage, names):
    for name in names:
        write_file(name, stage / name)
    print(f"Publishing a batch of {len(names)} changed files", flush=True)
    publish(stage)
    # Only a confirmed release may become the baseline for the next attempt.
    for name in names:
        write_file(name, STATE / name)


def publish_site(stage):
    raw = subprocess.check_output(["git", "ls-files", "-z", "--", "*.html", "assets"])
    wanted = {Path(s.decode()) for s in raw.split(b"\0") if s}
    if not {Path("404.html"), Path("index.html"), Path("index.zh.html")} <= wanted:
        raise RuntimeError("Required site pages are missing")
    STATE.mkdir(exist_ok=True)
    if not (STATE / "404.html").is_file():
        previous = os.environ.get("LAST_PUBLISHED_SHA", "")
        if previous:
            # A cache can expire. Restore the last successful version from Git.
            with tempfile.TemporaryFile() as archive:
                subprocess.run(["git", "archive", previous, "--", "*.html", "assets"], stdout=archive, check=True)
                archive.seek(0)
                subprocess.run(["tar", "-xf", "-", "-C", str(STATE)], stdin=archive, check=True)
        else:
            # This site's only pre-existing page before the initial release.
            write_file(Path("404.html"), STATE / "404.html")
    shutil.copytree(STATE, stage, dirs_exist_ok=True)
    binaries, texts = [], []
    # On a new site the entry pages go online after resources and subpages.
    for name in sorted(wanted, key=lambda p: (p.name.startswith("index") and p.parent == Path("."), str(p))):
        if (STATE / name).is_file() and (STATE / name).read_bytes() == name.read_bytes():
            continue
        if ".min." in name.name or name.suffix.lower() not in TEXT:
            binaries.append(name)
        else:
            texts.append(name)
    # Binary assets are sent individually by the CLI; it already compares server hashes.
    if len(wanted) > MAX_STAGE_FILES:
        raise RuntimeError("Site exceeds the Retiehe CLI file count limit")
    # During a large directory migration, retire identical old copies after their
    # replacements are uploaded. Otherwise the temporary tree can exceed the CLI cap.
    previous_files = {p.relative_to(stage) for p in stage.rglob("*") if p.is_file()}
    excess = len(previous_files | wanted) - MAX_STAGE_FILES
    retired = []
    if excess > 0:
        replacement_hashes = {hashlib.sha256(p.read_bytes()).digest() for p in binaries}
        for old in sorted(previous_files - wanted):
            if hashlib.sha256((stage / old).read_bytes()).digest() in replacement_hashes:
                retired.append(old)
            if len(retired) == excess:
                break
        if len(retired) != excess:
            raise RuntimeError("Not enough superseded duplicate files for a safe staged migration")
        for old in retired:
            (stage / old).unlink()
    if binaries:
        send_batch(stage, binaries)
        for old in retired:
            (STATE / old).unlink()
    batch, used = [], 0
    for name in texts:
        cost = len(json.dumps({"operation":"write","path":str(name),"content":name.read_text()},
                              ensure_ascii=False).encode()) + 1
        if batch and used + cost > BUDGET:
            send_batch(stage, batch)
            batch, used = [], 0
        batch.append(name)
        used += cost
    if batch:
        send_batch(stage, batch)
    stale = {p.relative_to(stage) for p in stage.rglob("*") if p.is_file()} - wanted
    for name in stale:
        (stage / name).unlink()
    # Also reconcile unchanged runs against the server.
    if stale or not (binaries or texts):
        publish(stage)
    for name in stale:
        (STATE / name).unlink()


if __name__ == "__main__":
    if not os.environ.get("RTH_API_KEY"):
        raise SystemExit("RTH_API_KEY is missing")
    with tempfile.TemporaryDirectory(prefix=".retiehe-dist.", dir=".") as path:
        publish_site(Path(path))
