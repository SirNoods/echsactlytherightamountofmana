#!/usr/bin/env python3
"""Sets the version and writes its changelog section. The Release workflow runs this.

    python tools/release.py 0.2.0 [notes-file]

The section is built from the commits since the last release (for a full release, since the last
full one). Commits that start with "feat:" go
under Added, "fix:" under Fixed, and chore, ci, docs, test, build, refactor and style are left
out. Everything else goes under Changed. If CHANGELOG.md already has a section for the version,
it is used as it is, so you can write one by hand first.
"""
import datetime
import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
PROJECT = ROOT / "client" / "project.godot"
CHANGELOG = ROOT / "CHANGELOG.md"
NUM = r"(?:0|[1-9]\d*)"
SEMVER = re.compile(rf"({NUM})\.({NUM})\.({NUM})(?:-((?:{NUM}|\d*[A-Za-z-][\dA-Za-z-]*)"
                    rf"(?:\.(?:{NUM}|\d*[A-Za-z-][\dA-Za-z-]*))*))?")
HIDDEN = {"chore", "ci", "docs", "test", "build", "refactor", "style"}


def order(version):
    """Sort key for semantic versions: a beta comes before its release."""
    m = SEMVER.fullmatch(version)
    if not m:
        sys.exit(f"{version!r} is not a semantic version like 0.2.0 or 0.2.0-beta.1")
    pre = [(0, int(p), "") if p.isdigit() else (1, 0, p) for p in (m[4] or "").split(".") if p]
    return [int(n) for n in m.groups()[:3]], not pre, pre


def git(*args):
    return subprocess.run(["git", *args], cwd=ROOT, check=True, capture_output=True,
                          text=True).stdout.splitlines()


def section(subjects):
    groups = {"Added": [], "Changed": [], "Fixed": []}
    for subject in subjects:
        m = re.match(r"(\w+)(?:\([^)]*\))?(!?): *(.+)", subject)
        kind, breaking, text = (m[1].lower(), m[2], m[3]) if m else ("", "", subject)
        if kind in HIDDEN and not breaking:
            continue
        group = {"feat": "Added", "fix": "Fixed"}.get(kind, "Changed")
        groups[group].append(f"- {text[0].upper()}{text[1:]}")
    parts = [f"### {g}\n\n" + "\n".join(lines) for g, lines in groups.items() if lines]
    return "\n\n".join(parts) or "No changes to the game itself."


def main():
    version = sys.argv[1].removeprefix("v")
    order(version)
    tags = [t for t in git("tag", "--list", "v*") if SEMVER.fullmatch(t[1:])]
    latest = max(tags, key=lambda t: order(t[1:]), default=None)
    if latest and order(version) <= order(latest[1:]):
        sys.exit(f"{version} is not newer than {latest}")

    log = CHANGELOG.read_text()
    heading = re.compile(rf"^## {re.escape(version)}( .*)?\n", re.M)
    if not heading.search(log):
        # A full release also lists what its betas brought.
        since = latest if "-" in version else max((t for t in tags if "-" not in t),
                                                  key=lambda t: order(t[1:]), default=None)
        subjects = git("log", "--no-merges", "--reverse", "--format=%s",
                       *([f"{since}..HEAD"] if since else []))
        new = f"## {version} ({datetime.date.today()})\n\n{section(subjects)}\n\n"
        at = log.find("\n## ") + 1 or len(log)
        log = log[:at] + new + log[at:]
        CHANGELOG.write_text(log)

    text, n = re.subn(r'^config/version=".*"$', f'config/version="{version}"',
                      PROJECT.read_text(), flags=re.M)
    if n != 1:
        sys.exit("No config/version in client/project.godot")
    PROJECT.write_text(text)

    if len(sys.argv) > 2:
        body = log[heading.search(log).end():]
        Path(sys.argv[2]).write_text(body.split("\n## ")[0].strip() + "\n")


if __name__ == "__main__":
    main()
