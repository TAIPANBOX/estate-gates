#!/usr/bin/env python3
"""C33: the copies of tokenfuse's fixtures in other repositories are tokenfuse's bytes.

WHY

`@decided 2026-12-29`, paraphrased: tokenfuse publishes one set of trace rows and
the cost per outcome it reduces them to, and verdryx and costcrew are held to the
same figures. Each holds a copy, and each copy's own test holds it to the hashes in
the SOURCE file beside it. Neither test can see tokenfuse, so a copy edited
together with its hashes, or one left behind when tokenfuse releases a changed
fixture, passes in its repository while the two sides count differently.

WHAT IS READ

  the copy      every file its SOURCE lists, and SOURCE itself: `repository:`,
                `commit:` (40 hex), `path:` and one `sha256  name` line per file,
                with or without a leading `sha256:`
  tokenfuse     the same file at the commit SOURCE names, and at the latest
                released tag (the highest vX.Y.Z)

A copy must equal both, byte for byte. A commit older than the latest release is
fine as long as no release has changed the file since, so a release alone turns
nothing red. A change on tokenfuse's main that no release holds is not judged.

COPIES below is the whole list: a new copy of a tokenfuse fixture is one more row.
A row names the files its copy must list, because a file that stops being listed
is otherwise no longer compared with anything. A file beside SOURCE that SOURCE
does not list and no row names is the repository's own and is printed.
"""

from __future__ import annotations

import argparse
import hashlib
import pathlib
import re
import sys
from typing import NamedTuple

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

import _estate as E  # noqa: E402


class Copy(NamedTuple):
    repo: str
    at: str  # the directory of the copy, with its SOURCE
    fixture: str  # the directory in tokenfuse it was copied from
    files: tuple[str, ...]  # what SOURCE must list at least


COPIES = (
    Copy("verdryx", "tests/parity", "contracts/fixtures/outcomes", ("calls.parquet", "expected.json")),
    Copy(
        "costcrew",
        "internal/finops/testdata/parity",
        "contracts/fixtures/outcomes",
        ("export-default.csv", "expected.json"),
    ),
)

PUBLISHER = "tokenfuse"
_RELEASE = re.compile(r"^v(\d+)\.(\d+)\.(\d+)$")
_HASH_LINE = re.compile(r"^(?:sha256:\s*)?([0-9a-f]{64})\s+([A-Za-z0-9][A-Za-z0-9._-]*)$")
# A line that looks like a hash line and does not read as one is never skipped.
_LOOKS_HASHED = re.compile(r"^sha256:|[0-9a-f]{32}")


class Source(NamedTuple):
    commit: str
    files: dict[str, str]  # name -> sha256


def _read_source(text: str, copy: Copy) -> Source | str:
    """SOURCE, or a sentence saying why it cannot be read."""
    fields: dict[str, str] = {}
    files: dict[str, str] = {}
    for n, raw in enumerate(text.splitlines(), 1):
        line = raw.strip()
        key, sep, value = line.partition(":")
        if sep and key in ("repository", "commit", "path"):
            if key in fields:
                return f"line {n} states `{key}:` a second time"
            fields[key] = value.strip()
            continue
        if line.startswith("#"):
            continue
        hit = _HASH_LINE.match(line)
        if hit:
            if hit.group(2) in files:
                return f"line {n} lists {hit.group(2)} a second time"
            files[hit.group(2)] = hit.group(1)
        elif _LOOKS_HASHED.search(line):
            return f"line {n} is not `<64 hex>  <file name>`"
    slug = fields.get("repository", "").removeprefix("https://github.com/")
    if slug != "TAIPANBOX/tokenfuse":
        return f"`repository:` is {slug or 'absent'}, not TAIPANBOX/tokenfuse"
    if fields.get("path") != copy.fixture:
        return f"`path:` is {fields.get('path') or 'absent'}, not {copy.fixture}"
    commit = fields.get("commit", "")
    if not re.fullmatch(r"[0-9a-f]{40}", commit):
        return "`commit:` is not a full 40 hex commit"
    if not files:
        return "it lists no file"
    return Source(commit, files)


def _latest_release(estate: E.Estate) -> str | None:
    found = [(tuple(map(int, m.groups())), t) for t in estate.tags(PUBLISHER) if (m := _RELEASE.match(t))]
    return max(found)[1] if found else None


def _judge(c: E.Check, estate: E.Estate, copy: Copy, release: str) -> None:
    source_path = f"{copy.at}/SOURCE"
    where = estate.where(copy.repo, source_path)
    try:
        text = estate.read_text(copy.repo, source_path)
    except E.Missing:
        c.missing("c33.file-missing", f"{where} is gone, so the copy in {copy.repo} was not compared with anything.")
        return
    source = _read_source(text, copy)
    if isinstance(source, str):
        c.drift("c33.source-unreadable", f"{where}: {source}, so the copy in {copy.repo} was not compared.")
        return
    faults = 0
    for name in copy.files:
        if name not in source.files:
            faults += 1
            c.drift("c33.unlisted", f"{where} does not list {name}, so that copy is compared with nothing.")
    if not estate.has_commit(PUBLISHER, source.commit):
        c.missing(
            "c33.commit-unknown",
            f"{where} names commit {source.commit}, which {PUBLISHER} does not have, "
            f"so the copy in {copy.repo} was not compared.",
        )
        return
    for name, stated in sorted(source.files.items()):
        path = f"{copy.at}/{name}"
        place = estate.where(copy.repo, path)
        try:
            data = estate.read_bytes(copy.repo, path)
        except E.Missing:
            faults += 1
            c.missing("c33.file-missing", f"{place} is listed in SOURCE and is gone.")
            continue
        if hashlib.sha256(data).hexdigest() != stated:
            faults += 1
            c.drift("c33.hash-differs", f"{place} does not have the sha256 that SOURCE states for it.")
        published = f"{copy.fixture}/{name}"
        for rev, what in ((source.commit, "commit"), (release, "release")):
            try:
                original = estate.read_bytes_at(PUBLISHER, rev, published)
            except E.Missing:
                faults += 1
                c.missing("c33.not-published", f"{PUBLISHER} has no {published} at {rev}, so {place} was not compared.")
                continue
            if data == original:
                continue
            faults += 1
            if what == "commit":
                c.drift(
                    "c33.differs-from-commit",
                    f"{place} is not the bytes of {PUBLISHER}:{published} at the commit SOURCE names, {rev}.",
                )
            else:
                c.drift(
                    "c33.behind-release",
                    f"{place} is not the bytes of {PUBLISHER}:{published} at the latest release, {rev}. "
                    f"Copy the released file and name its commit and sha256 in SOURCE.",
                )
    own = sorted(
        n.removeprefix(f"{copy.at}/")
        for n in estate.list_files(copy.repo)
        if n.startswith(f"{copy.at}/") and n.removeprefix(f"{copy.at}/") not in {"SOURCE", *source.files, *copy.files}
    )
    if own:
        c.note(f"beside {where} and not named by it, so not judged: {', '.join(own)}")
    if not faults:
        c.ok(
            "c33.copy",
            f"{copy.repo}:{copy.at} ({', '.join(sorted(source.files))}) is {PUBLISHER}'s bytes at "
            f"{source.commit[:12]} and at {release}.",
        )


def run(estate: E.Estate) -> E.Check:
    c = E.Check("C33", "the copies of tokenfuse's fixtures are tokenfuse's bytes", estate)
    try:
        release = _latest_release(estate)
        if release is None:
            c.missing(
                "c33.no-release",
                f"{PUBLISHER} has no vX.Y.Z tag this run can see, so no copy was compared.",
            )
            return c
    except E.Unavailable as u:
        c.unavailable(f"c33.unavailable:{PUBLISHER}", str(u))
        return c
    for copy in COPIES:
        try:
            _judge(c, estate, copy, release)
        except E.Unavailable as u:
            c.unavailable(f"c33.unavailable:{copy.repo}", str(u))
    return c


def main() -> int:
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    E.add_common_args(p)
    args = p.parse_args()
    estate = E.estate_from_args(args)
    return run(estate).render()


if __name__ == "__main__":
    sys.exit(main())
