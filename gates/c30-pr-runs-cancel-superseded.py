#!/usr/bin/env python3
"""C30: a pull-request workflow cancels its own superseded run, and nothing else.

WHY THIS EXISTS

@decided 2026-12-09, paraphrased: every GitHub Actions workflow in the estate
that runs on pull requests cancels the older run of the same pull request when
a new commit lands in its branch, and runs on main and on tags are never
cancelled. It is an estate rule, not a one-off edit, so it is held here.

The cause, measured the same day with `gh run list` over every repository:
33 runs queued and 2 running. The account runs at most 20 jobs at once on
standard runners, one tokenfuse or stack-k8s run takes 8 to 19 of them, and
every fix pushed during the step-0 wave left the run on the commit it replaced
in the queue, finishing a verdict nobody would read. On that day 6 of the 94
pull-request workflows had a concurrency block at all.

THE SHAPE EVERY SUBJECT MUST HOLD

A top-level `concurrency:` block (indentation 0, so it governs the whole
workflow, not one job) with:

1. `cancel-in-progress:` whose value cancels on a pull request and on nothing
   else. Accepted: an expression containing `github.event_name ==
   'pull_request'` (either quote). Refused: `true` (it cancels a run on main the
   moment the next merge lands, which is the after-merge check lost), `false`
   or no key at all (nothing is cancelled, the queue problem stays).

2. `group:` that gives every run outside a pull request a group of its own,
   read as: the expression names `github.run_id`. GitHub keeps one running and
   one pending run per group and REPLACES a pending run with the newer one even
   when cancel-in-progress is false, so a group keyed on `github.ref` alone
   would silently skip the check of a merge that queued behind another. And it
   names the pull request, so two PRs never cancel each other: one of
   `github.event.pull_request.number`, `github.head_ref` or `github.ref`.

   The estate's form:

     concurrency:
       group: ${{ github.workflow }}-${{ github.event_name == 'pull_request' && github.event.pull_request.number || github.run_id }}
       cancel-in-progress: ${{ github.event_name == 'pull_request' }}

WHAT IS A SUBJECT

Every `.github/workflows/*.yml|*.yaml` of every repository estate.json names,
read at origin/main, whose `on` holds `pull_request`: block form (`on:` then a
`pull_request:` key), flow list (`on: [push, pull_request]`) or scalar
(`on: pull_request`). `pull_request_target` is not a subject: it runs the base
branch's code for forks and is not what fills the queue here.

HOW IT READS YAML

As C17 does, without a YAML library (CLAUDE.md invariant 8): blocks by
indentation, never a parser. A block written through an anchor or split
across a form these patterns do not read is not passed silently: its file
fails requirement 1 or 2 and a person looks.

WHAT IT DOES NOT CATCH

A job-level `concurrency:` used instead of the top-level one: this gate
requires the top level, because a job-level group leaves every other job of the
superseded run in the queue. And an expression that is logically equivalent to
the accepted ones but spelled differently fails here and is fixed to the
estate's form rather than taught to the reader.
"""

from __future__ import annotations

import argparse
import pathlib
import re
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

import _estate as E  # noqa: E402

_WORKFLOW_PATH = re.compile(r"^\.github/workflows/[^/]+\.ya?ml$")


def _indented_block(text: str, header: str, indent: int | None = None) -> str | None:
    """Text under a `header:` line (at `indent` exactly, when given), up to the
    next sibling at the same or a shallower indentation. Comment and blank
    lines never end a block."""
    lead = r"[ \t]*" if indent is None else " " * indent
    m = re.search(rf"^({lead}){re.escape(header)}:[ \t]*(?:#.*)?$", text, re.M)
    if not m:
        return None
    own = len(m.group(1))
    start = m.end()
    pos = start
    for line in text[start:].splitlines(keepends=True):
        stripped = line.strip()
        if stripped and not stripped.startswith("#"):
            if len(line) - len(line.lstrip(" ")) <= own:
                break
        pos += len(line)
    return text[start:pos]


def runs_on_pull_request(text: str) -> bool:
    """`on` names `pull_request` in any of the three shapes the estate could use."""
    m = re.search(r"^(?:on|\"on\"|'on'):[ \t]*(\S.*?)[ \t]*(?:#.*)?$", text, re.M)
    if m:
        inline = m.group(1)
        if inline.startswith("["):
            items = [i.strip(" '\"") for i in inline.strip("[]").split(",")]
            return "pull_request" in items
        return inline.strip(" '\"") == "pull_request"
    on_block = _indented_block(text, "on", indent=0)
    if on_block is None:
        return False
    return re.search(r"^[ \t]+pull_request:", on_block, re.M) is not None


def _value(block: str, key: str) -> str | None:
    m = re.search(rf"^[ \t]+{re.escape(key)}:[ \t]*(.*?)[ \t]*$", block, re.M)
    return None if m is None else m.group(1)


_PR_EVENT = re.compile(r"github\.event_name\s*==\s*['\"]pull_request['\"]")
_PR_KEY = re.compile(r"github\.(event\.pull_request\.number|head_ref|ref)\b")


def judge(text: str) -> list[tuple[str, str]]:
    """[(finding, what is wrong)] for one pull-request workflow; empty when it
    holds the estate's shape."""
    block = _indented_block(text, "concurrency", indent=0)
    if block is None:
        return [("no-concurrency", "no top-level `concurrency:` block")]
    out: list[tuple[str, str]] = []
    cancel = _value(block, "cancel-in-progress")
    if cancel is None or not _PR_EVENT.search(cancel):
        out.append((
            "cancels-beyond-pr",
            f"cancel-in-progress is {cancel!r}; it must cancel on a pull request and nothing else",
        ))
    group = _value(block, "group")
    if group is None or "github.run_id" not in group or not _PR_KEY.search(group):
        out.append((
            "group-shared-off-pr",
            f"group is {group!r}; it must name github.run_id (a group of its own off a pull request) "
            "and the pull request (github.event.pull_request.number, github.head_ref or github.ref)",
        ))
    return out


def pull_request_workflows(estate: E.Estate, c: E.Check) -> tuple[list[tuple[str, str, str]], int]:
    out: list[tuple[str, str, str]] = []
    searched = 0
    for repo in sorted(estate.repos):
        try:
            files = estate.list_files(repo)
        except E.Unavailable as u:
            c.unavailable(
                f"c30.repo-unavailable:{repo}",
                f"{repo} could not be read in this run ({u.reason}), so its workflows were not searched.",
            )
            continue
        except E.Missing:
            continue
        searched += 1
        for path in files:
            if not _WORKFLOW_PATH.match(path):
                continue
            try:
                text = estate.read_text(repo, path)
            except E.Missing:
                continue
            if runs_on_pull_request(text):
                out.append((repo, path, text))
    return out, searched


_FIX = [
    "  The estate's form, at the top level of the workflow:",
    "    concurrency:",
    "      group: ${{ github.workflow }}-${{ github.event_name == 'pull_request' && github.event.pull_request.number || github.run_id }}",
    "      cancel-in-progress: ${{ github.event_name == 'pull_request' }}",
]


def run(estate: E.Estate) -> E.Check:
    c = E.Check("C30", "a pull-request workflow cancels its own superseded run, and nothing else", estate)

    subjects, searched = pull_request_workflows(estate, c)
    if not subjects:
        if searched == 0:
            return c
        c.missing(
            "c30.no-subjects",
            "no workflow in any repository estate.json names runs on `pull_request`, so this gate "
            "measured nothing. Either every such trigger was removed, or it is written in a form "
            "this reader does not recognise, and both need a person rather than a green run.",
        )
        return c

    c.note(f"{len(subjects)} pull-request workflow(s) across {len({r for r, _, _ in subjects})} repositor(y/ies).")

    for repo, path, text in sorted(subjects):
        problems = judge(text)
        # One literal finding id per call: selftest reads the ids out of this
        # file with ast, and an id assembled at run time would be invisible to it.
        for finding, what in problems:
            detail = [f"  file: {estate.where(repo, path)}"] + _FIX
            if finding == "no-concurrency":
                c.drift(f"c30.no-concurrency:{repo}/{path}", f"{repo}/{path}: {what}.", detail)
            elif finding == "cancels-beyond-pr":
                c.drift(f"c30.cancels-beyond-pr:{repo}/{path}", f"{repo}/{path}: {what}.", detail)
            else:
                c.drift(f"c30.group-shared-off-pr:{repo}/{path}", f"{repo}/{path}: {what}.", detail)
        if not problems:
            c.ok(
                f"c30.cancels-superseded:{repo}/{path}",
                f"{repo}/{path} cancels its superseded pull-request run and gives every other run a group of its own.",
            )
    return c


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    E.add_common_args(parser)
    args = parser.parse_args()
    return run(E.estate_from_args(args)).render()


if __name__ == "__main__":
    raise SystemExit(main())
