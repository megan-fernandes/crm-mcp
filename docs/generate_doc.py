#!/usr/bin/env python3
"""Generate the next incremented repo-documentation snapshot under docs/.

Finds the highest-numbered document_<n>_<timestamp>.md in this directory, then
runs a prompt against the `claude` CLI asking it to read that file as a base,
inspect what has changed in the repo since, and write a new
document_<n+1>_<timestamp>.md following the same structure -- a fresh, complete,
standalone snapshot (not just a changelog), with a short "what's new" summary
at the top.

Usage:
    uv run python docs/generate_doc.py
"""

import re
import subprocess
import sys
from datetime import datetime
from pathlib import Path

DOCS_DIR = Path(__file__).resolve().parent
REPO_ROOT = DOCS_DIR.parent
DOC_PATTERN = re.compile(r"^document_(\d+)_.+\.md$")


def find_latest_doc() -> tuple[int, Path]:
    candidates: list[tuple[int, Path]] = []
    for path in DOCS_DIR.glob("document_*.md"):
        match = DOC_PATTERN.match(path.name)
        if match:
            candidates.append((int(match.group(1)), path))
    if not candidates:
        sys.exit(f"No existing document_<n>_<timestamp>.md found in {DOCS_DIR}. Create document_1 first.")
    candidates.sort(key=lambda pair: pair[0])
    return candidates[-1]


def build_prompt(latest_doc: Path, new_doc: Path) -> str:
    return f"""Read {latest_doc} -- it documents this repository's full functionality as of its own timestamp.

Inspect the current state of the repository (git log, git diff, and the current code -- not just
your memory of past conversations) to find what has changed or been added since that document was
written.

Write a new file at {new_doc} that follows the exact same structure and section pattern as
{latest_doc.name}, but describes the repository's CURRENT full functionality. It should read as a
complete, standalone snapshot -- like {latest_doc.name} did -- not merely a diff or changelog.

At the very top, before the main body, include a short "## Changes since {latest_doc.name}"
section summarizing what's new or different.

Do not modify {latest_doc} or any other existing file -- only create {new_doc}."""


def main() -> None:
    latest_number, latest_doc = find_latest_doc()
    next_number = latest_number + 1
    timestamp = datetime.now().strftime("%Y%m%d-%H%M%S")
    new_doc = DOCS_DIR / f"document_{next_number}_{timestamp}.md"

    prompt = build_prompt(latest_doc, new_doc)

    print(f"Generating {new_doc.name} from {latest_doc.name} ...")
    subprocess.run(
        ["claude", "-p", prompt, "--permission-mode", "acceptEdits"],
        cwd=REPO_ROOT,
        check=True,
    )

    if new_doc.exists():
        print(f"Done: {new_doc}")
    else:
        sys.exit(f"claude finished but {new_doc} was not created -- check its output above.")


if __name__ == "__main__":
    main()
