"""Send incremental, size-bounded releases through Retiehe's official CLI."""
import json
import os
from pathlib import Path
import shutil
import subprocess
import tempfile

SITE = "georgegroupbma-sales"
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


def page_payload(name, runtime):
    content = name.read_bytes()
    if name.name == "index.html":
        marker = b'<script id="site-language-runtime" src="/assets/language.js"></script>'
        if content.count(marker) != 1 or b"</script" in runtime.lower():
            raise ValueError(f"Invalid inline language entry point: {name}")
        content = content.replace(marker, b'<script id="site-language-runtime">' + runtime + b"</script>")
    return content


def send_batch(stage, names, changes):
    for name in names:
        destination = stage / name
        destination.parent.mkdir(parents=True, exist_ok=True)
        destination.write_bytes(changes[name])
    print(f"Publishing a batch of {len(names)} changed files", flush=True)
    publish(stage)
    # Only a confirmed release may become the baseline for the next attempt.
    for name in names:
        write_file(stage / name, STATE / name)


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
    changes = {}
    runtime = Path("assets/language.js").read_bytes()
    # On a new site the entry pages go online after resources and subpages.
    for name in sorted(wanted, key=lambda p: (p.name.startswith("index") and p.parent == Path("."), str(p))):
        content = page_payload(name, runtime)
        if (STATE / name).is_file() and (STATE / name).read_bytes() == content:
            continue
        changes[name] = content
        if ".min." in name.name or name.suffix.lower() not in TEXT:
            binaries.append(name)
        else:
            texts.append(name)
    # Binary assets are sent individually by the CLI; it already compares server hashes.
    if len(wanted) > MAX_STAGE_FILES:
        raise RuntimeError("Site exceeds the Retiehe CLI file count limit")
    previous_files = {p.relative_to(stage) for p in stage.rglob("*") if p.is_file()}
    if len(previous_files | wanted) > MAX_STAGE_FILES:
        # The CLI removes old paths only after uploads. Make room first when
        # two generations of static assets would not fit in one site.
        obsolete_assets = {p for p in previous_files - wanted if p.parts[0] == "assets"}
        if len((previous_files - obsolete_assets) | wanted) > MAX_STAGE_FILES:
            raise RuntimeError("Site migration exceeds the file limit even after retiring old assets")
        for name in obsolete_assets:
            (stage / name).unlink()
        print(f"Retiring {len(obsolete_assets)} superseded assets before upload", flush=True)
        publish(stage)
        for name in obsolete_assets:
            (STATE / name).unlink()
    if binaries:
        send_batch(stage, binaries, changes)
    batch, used = [], 0
    for name in texts:
        cost = len(json.dumps({"operation":"write","path":str(name),"content":changes[name].decode("utf-8")},
                              ensure_ascii=False).encode()) + 1
        if batch and used + cost > BUDGET:
            send_batch(stage, batch, changes)
            batch, used = [], 0
        batch.append(name)
        used += cost
    if batch:
        send_batch(stage, batch, changes)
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
