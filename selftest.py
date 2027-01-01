#!/usr/bin/env python3
"""Prove every check in this repository can go red.

THIS IS THE POINT OF THE REPOSITORY

A check that cannot fail is worse than no check, because it reports green
forever and somebody trusts it. The estate got into its current state with
sixteen repositories of good per-repo gates, every one of them green, while
seven of nine wire strings, three weeks of schema drift and a whole
unregistered event source sat between them unnoticed.

So: nothing here is allowed to be a label. Every path in every gate that can
print FAIL has a mutation below that makes it print FAIL, and the AST of the
gate modules is read to guarantee no such path exists without one.

HOW IT WORKS

`selftest/fixture.py` describes a miniature estate, small enough to read in
one sitting and wired so every check agrees. This script materialises it as
real git repositories in a temporary directory, proves they all pass, then
applies one mutation at a time to a fresh copy and requires the matching
finding to fire.

Three properties of the checks are proved, and they are not the same
property:

  1. THE BASELINE IS GREEN. A check that is always red is as useless as one
     that is always green, and rather more annoying.
  2. EACH RED PATH FIRES. One mutation per finding ID.
  3. NO RED PATH IS UNCOVERED. The finding IDs are read out of the gates with
     ast, so a new FAIL added tomorrow without a mutation fails this script
     rather than joining the suite unexamined. A mutation left behind for a
     finding that no longer exists fails it too.

And one more that belongs to rule 2 rather than rule 1:

  4. AN UNREADABLE REPOSITORY IS NOT A PASS. A repo estate.json records as
     having no public remote is removed, and the run must come back PARTIAL
     with the repo named, never clean.
  5. THE EXIT CODES ARE REAL. All four of run-gates.py's exit codes are
     produced by an actual run. Until this was written, exit 3 had never once
     been returned by anything, because every real run so far also found
     drift, and CI reads the exit code and nothing else.
  6. A PRICE IS A CLAIM WITH A DATE. C23 reads vendor pages, not repositories:
     the fixture pins "today", a dated change ahead is printed as a warning,
     the day it takes effect a row at the old price is red, and a page nobody
     could fetch is NOT MEASURED and ends the run incomplete. A tier row C23
     cannot judge and no exception declares is counted, and the summary says
     PARTIAL with the number: exit 2 in a repository with a public remote, exit 3
     in one with none. The summary never says every subject was measured while
     one is counted. A row no source prices, and a Vertex model no table prices,
     must be declared by cause (expectations/model-prices.json, its explicit
     row ids); one no cause declares is counted the same way, and the two
     teeth cases c23.undeclared-not-judged-row-public and
     c23.undeclared-not-judged-vertex prove it.
  7. THE PAGE READERS SURVIVE THE PAGES. The readers are run against the
     vendor pages as saved on 2026-10-13 and on 2026-10-28 (the day Anthropic
     wrote its regional premium as "10 percent" and OpenAI split its standard
     text-token prices over two tables) and against a seeded sweep of hostile
     bytes (selftest/price_pages.py).
  8. THE LAUNCHER READER READS EVERY SHAPE OF THE CALL. C15's reader of the
     health path stack-up polls is run against every `wait_health` call in
     stack-up's up.sh as it stood on 2026-10-28 and against the shapes that
     follow the third argument: `; then`, `||`, `&&`, a backslash, a comment,
     an explicit path (selftest/probe_shapes.py).

EXPECTED COUNTS

@measured `./selftest.py` 2026-10-13, at 4c77aeb: 260 broken estates and 156 FAIL
paths. The same command at ab876a4 gave 257 and 155. The difference is the
OpenRouter /endpoints rule and the exact-match cases beside it: c23.no-endpoints
is a new FAIL path with two mutations, and the c23.price-differs cases changed
(one retired, two added, net +1). A later change to either number must name the
cases it adds or removes here, rather than move the number silently.

@measured `./selftest.py` 2026-10-13, on feat/price-drift after the PARTIAL
routing change (#131): 261 broken estates and 156 FAIL paths. The same command
gave 260 and 156 at 7398ea8. The one new case is c23.stale-exception for a
tier recorded off the page that the page does show. The two teeth cases,
c23.unmeasured-row-public and c23.unmeasured-row-private, are not MUTATIONS and
are not counted in that number.

@measured `./selftest.py` 2026-10-13, at c22bf2a (feat/price-drift merged with origin/main at
607fc74): 271 broken estates and 158 FAIL paths, exit 0. The same command at 490d347 gave 261
and 156, the same day. The difference is this change's three c23.stale-exception mutations (a
not-judged cause that names a row no table has, one that names a row the table now prices, and
one whose id is not repo:row) and origin/main's C3 argument-cap cases (seven mutations, and the
finding ids c3.argcap-differ and c3.argcap-unreadable). The two new teeth cases,
c23.undeclared-not-judged-row-public and c23.undeclared-not-judged-vertex, are not counted.
Only a docstring line changed after that run.

@measured `./selftest.py` on forge, exit 0, 2026-11-07, on feat/tool-hold-tails: 361 entries in MUTATIONS over
191 FAIL paths across 27 gates. The fourteen entries and six finding ids of C27 are this change's.

`@claude` 2026-12-29: C32 adds nineteen entries in MUTATIONS and six finding ids (c32.signer-differs,
c32.unreadable, c32.anchor-missing, c32.table-empty, c32.no-common, c32.file-missing), and one non-fault
outside them, `reordered_signer_tables_pass`.

`@claude` 2026-12-29: C33 adds seventeen entries in MUTATIONS and nine finding ids (c33.*), and outside them
`outcome_copies_from_an_old_commit_pass`, `outcome_copies_without_a_repository_are_not_clean` and
`a_shallow_clone_reads_the_named_commit`.

`@claude` 2027-01-01: C23's dated prices add seventeen entries in MUTATIONS and no finding id, and outside
them `dated_prices_are_read_by_day`.

WHAT THIS DOES NOT PROVE

That the fixture still looks like the real estate. It cannot: the fixture is
written here and the real anchors live in sixteen other repositories. What
catches an anchor going stale there is the nightly run against the real
estate, where an anchor that stops matching is a FAIL by construction. This
script proves the machinery; the nightly run proves the aim.

Needs nothing but python3 and git. Takes a couple of seconds.
"""

from __future__ import annotations

import ast
import copy
import io
import json
import pathlib
import os
import re
import shutil
import subprocess
import sys
import tempfile

HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE / "gates"))
sys.path.insert(0, str(HERE / "selftest"))

import _estate as E  # noqa: E402
import fixture  # noqa: E402
import price_pages  # noqa: E402
import probe_shapes  # noqa: E402

#: Where each case keeps C23's vendor pages: inside the case, so a mutation can
#: edit a page the way the others edit a repository.
PRICE_DIR = "_price-sources"

#: C25's expectations, written into each case root so a mutation can edit them
#: the way it edits a repository, and so the runner's own subprocess finds them
#: through the same root.
POSTURE_FILE = "deployment-posture.json"

def _gate_files() -> list[str]:
    """The gate list, read out of `run-gates.py` rather than kept beside it.

    This file held its own copy until 2026-08-26, and the runner held a literal
    `GATES` list until later the same day. Two lists that must agree, with
    nothing comparing them, is the exact defect shape this suite exists to find
    in other repositories, and the failure it invites is the quiet one: a gate
    in one list and not the other ships UNPROVEN while the summary reports green
    about the gates it knew about.

    So neither place has a list any more. The runner DISCOVERS the gate files in
    `gates/`, and this reads the same directory the same way, which is the only
    arrangement where the two cannot disagree.

    Read by globbing rather than by importing the runner, because its filename
    carries a hyphen and cannot be imported by name. An empty directory raises
    here rather than silently reading as "nothing to prove".
    """
    found = sorted(
        (HERE / "gates").glob("c*.py"),
        key=lambda p: (int(re.match(r"c(\d+)", p.stem).group(1)), p.stem),
    )
    names = [p.name for p in found if re.match(r"c\d+-", p.stem)]
    if not names:
        raise SystemExit(
            "no gate was found in gates/, so this self-test would prove nothing"
        )
    return names


GATE_FILES = _gate_files()


# --------------------------------------------------------- building the estate


def git(repo: pathlib.Path, *args: str) -> None:
    subprocess.run(
        ["git", "-C", str(repo), *args],
        check=True,
        capture_output=True,
        env={
            "PATH": "/usr/bin:/bin:/usr/local/bin",
            "HOME": str(repo),
            "GIT_AUTHOR_NAME": "estate-gates selftest",
            "GIT_AUTHOR_EMAIL": "selftest@localhost",
            "GIT_COMMITTER_NAME": "estate-gates selftest",
            "GIT_COMMITTER_EMAIL": "selftest@localhost",
        },
    )


def build_estate(root: pathlib.Path) -> None:
    """Materialise selftest/fixture.py into real git repositories."""
    for repo, files in fixture.ESTATE.items():
        d = root / repo
        d.mkdir(parents=True)
        rendered = dict(files)
        if "_render" in files:
            rendered.update(files["_render"](root))
        for relpath, contents in rendered.items():
            if relpath.startswith("_"):
                continue
            p = d / relpath
            p.parent.mkdir(parents=True, exist_ok=True)
            p.write_text(contents, encoding="utf-8")
        git(d, "init", "--quiet", "-b", "main")
        git(d, "add", "-A")
        git(d, "commit", "--quiet", "-m", "fixture")
        for tag in files.get("_tags", []):
            git(d, "tag", tag)


def fresh_copy(source: pathlib.Path, work: pathlib.Path, n: int) -> pathlib.Path:
    dest = work / f"case{n}"
    shutil.copytree(source, dest)
    return dest


def run_checks(
    root: pathlib.Path, registry: pathlib.Path, expectations: pathlib.Path
) -> tuple[dict[str, str], list[str], str]:
    """Run every gate against `root`.

    Returns (finding id -> worst verdict seen, per-check verdicts, full text).
    """
    import importlib.util
    import os

    os.environ["ESTATE_GATES_EXPECTATIONS"] = str(expectations)
    os.environ["ESTATE_GATES_PRICE_SOURCES"] = str(root / PRICE_DIR)
    os.environ["ESTATE_GATES_PRICE_EXCEPTIONS"] = str(root / fixture.PRICE_EXCEPTIONS_FILE)
    os.environ["ESTATE_GATES_POSTURE_EXPECTATIONS"] = str(root / POSTURE_FILE)
    # A case may carry its own registry. The shared one is a single file for
    # every case, so a mutation that edited it would leak into every case run
    # after it; a case-local copy is the only way to plant a fault in the
    # registry itself, which is where the `runs` field lives.
    case_registry = root / "estate.json"
    registry = case_registry if case_registry.exists() else registry
    estate = E.Estate(
        json.loads(registry.read_text(encoding="utf-8")),
        mode="worktree",
        root=root,
    )
    seen: dict[str, str] = {}
    verdicts: list[str] = []
    buffer = io.StringIO()
    for name in GATE_FILES:
        path = HERE / "gates" / name
        spec = importlib.util.spec_from_file_location(name.replace("-", "_")[:-3], path)
        module = importlib.util.module_from_spec(spec)  # type: ignore[arg-type]
        spec.loader.exec_module(module)  # type: ignore[union-attr]
        check = module.run(estate)
        for kind, ident, _msg, _detail in check.findings:
            if kind in (E.DRIFT, E.MISSING):
                seen[ident] = E.DRIFT
            else:
                seen.setdefault(ident, kind)
        verdicts.append(f"{check.key}={check.verdict()}")
        check.render(buffer)
    return seen, verdicts, buffer.getvalue()


def run_runner_proc(
    root: pathlib.Path,
    registry: pathlib.Path,
    expectations: pathlib.Path,
    only: str | None = None,
    sources: pathlib.Path | None = None,
) -> subprocess.CompletedProcess:
    """`run-gates.py` as a subprocess: its exit code, stdout and stderr."""
    import os

    args = [
        sys.executable,
        str(HERE / "run-gates.py"),
        "--root",
        str(root),
        "--registry",
        str(registry),
    ]
    if only:
        args += ["--only", only]
    env = dict(os.environ, ESTATE_GATES_EXPECTATIONS=str(expectations))
    if sources is None:
        sources = root / PRICE_DIR
    env["ESTATE_GATES_PRICE_SOURCES"] = str(sources)
    env["ESTATE_GATES_PRICE_EXCEPTIONS"] = str(sources.parent / fixture.PRICE_EXCEPTIONS_FILE)
    env["ESTATE_GATES_POSTURE_EXPECTATIONS"] = str(sources.parent / POSTURE_FILE)
    # C29 reads data of this repository's own, not a checkout, so a run pointed
    # at an unreadable estate root must still find it, or the gate would report
    # its own subject missing and turn exit 2 into exit 1.
    env["ESTATE_GATES_CBOM_BASELINE"] = str(sources.parent / "_cbom-baseline")
    env["ESTATE_GATES_CBOM_LIFETIMES"] = str(sources.parent / "_cbom-lifetimes.json")
    return subprocess.run(args, capture_output=True, text=True, env=env)


def run_runner(
    root: pathlib.Path,
    registry: pathlib.Path,
    expectations: pathlib.Path,
    only: str | None = None,
    sources: pathlib.Path | None = None,
) -> int:
    """`run-gates.py` as a subprocess, for its exit code and nothing else."""
    return run_runner_proc(root, registry, expectations, only, sources).returncode


#: The teeth cases for an undeclared row C23 cannot judge. Named here, so that
#: features/c23-model-prices-match-the-vendors.feature can bind a scenario to
#: each one (scripts/features-are-bound.sh reads this tuple), and TEETH_RAN
#: proves main() actually ran every name it lists.
TEETH_CASES = (
    "c23.unmeasured-row-public",
    "c23.unmeasured-row-private",
    "c23.undeclared-not-judged-row-public",
    "c23.undeclared-not-judged-vertex",
    "c23.dated-prices-by-day",
    "c4.wardryx-measured-nothing",
    "c4.go-measured-nothing",
    "c4.python-measured-nothing",
    "c4.rust-measured-nothing",
)
TEETH_RAN: list[str] = []


def producer_without_emits_says_measured_nothing(
    base: pathlib.Path,
    work: pathlib.Path,
    registry: pathlib.Path,
    name: str,
    repo: str,
    variants,
    case_no: int,
) -> list[str]:
    """A producer that reads nothing it can compare must say it measured nothing.

    Two ways to reach that, and each is its own variant, because the code paths
    differ: a tracked emitting file that cannot be read (the read itself fails),
    and every emit renamed away from files that do read (the scan finds no
    type). One per language family. `variants` is a list of (label, mutate),
    each applied to a fresh copy.
    """
    TEETH_RAN.append(name)
    import importlib.util as _ilu

    spec = _ilu.spec_from_file_location("c4_teeth", HERE / "gates" / "c4-event-registry.py")
    module = _ilu.module_from_spec(spec)  # type: ignore[arg-type]
    spec.loader.exec_module(module)  # type: ignore[union-attr]
    problems: list[str] = []
    for offset, (label, mutate) in enumerate(variants):
        case = fresh_copy(base, work, case_no + offset)
        mutate(case)
        estate = E.Estate(
            json.loads(registry.read_text(encoding="utf-8")), mode="worktree", root=case
        )
        check = module.run(estate)
        texts = [
            msg for kind, ident, msg, _detail in check.findings
            if ident == "c4.producer-unreadable" and f"{repo}:" in msg
        ]
        if not texts:
            problems.append(f"{name} ({label}): C4 raised no c4.producer-unreadable for {repo}.")
        elif not any("measured nothing" in t for t in texts):
            problems.append(
                f"{name} ({label}): C4 reports {repo} unreadable without saying it "
                f"measured nothing: {texts[0][:200]!r}"
            )
    return problems


def wardryx_without_emits_says_measured_nothing(
    base: pathlib.Path, work: pathlib.Path, registry: pathlib.Path
) -> list[str]:
    """A wardryx tree with no emit left in it must say it measured nothing.

    The mutation table only proves that c4.producer-unreadable FIRES. This
    proves what it SAYS: the finding has to carry the words "measured nothing",
    because a reader who sees a red line that only says "could not be read"
    cannot tell an unread producer from an empty one. Two ways to have no emit
    to read, and each must say it:

      a. the emitting files are gone from disk, so the read itself fails;
      b. the files are there, and every emit call in them has been renamed
         away, so the read succeeds and the scan finds no type at all.

    C4 is run directly so the finding text can be read without rendering the
    whole run.
    """
    name = "c4.wardryx-measured-nothing"
    TEETH_RAN.append(name)
    import importlib.util as _ilu

    spec = _ilu.spec_from_file_location("c4_teeth", HERE / "gates" / "c4-event-registry.py")
    module = _ilu.module_from_spec(spec)  # type: ignore[arg-type]
    spec.loader.exec_module(module)  # type: ignore[union-attr]
    emitting = ("wardryx/internal/api/api.go", "wardryx/internal/api/agent_token.go")

    def gate_messages(case: pathlib.Path) -> list[str]:
        estate = E.Estate(
            json.loads(registry.read_text(encoding="utf-8")), mode="worktree", root=case
        )
        check = module.run(estate)
        return [
            msg for kind, ident, msg, _detail in check.findings
            if ident == "c4.producer-unreadable" and "wardryx" in msg
        ]

    problems: list[str] = []
    gone = fresh_copy(base, work, 9001)
    for rel in emitting:
        drop(gone, rel)
    renamed = fresh_copy(base, work, 9002)
    for rel in emitting:
        edit(renamed, rel, "s.emit(", "s.dispatch(", every=True)
    edit(renamed, emitting[0], "s.recordDecision(", "s.record(", every=True)
    for label, case in (("the emitting files gone", gone), ("every emit call renamed away", renamed)):
        texts = gate_messages(case)
        if not texts:
            problems.append(f"{name}: with {label}, C4 raised no c4.producer-unreadable for wardryx.")
        elif not any("measured nothing" in t for t in texts):
            problems.append(
                f"{name}: with {label}, C4 reports wardryx unreadable without saying "
                f"it measured nothing: {texts[0][:200]!r}"
            )
    return problems


def unmeasured_row_is_counted(
    base: pathlib.Path,
    work: pathlib.Path,
    registry: pathlib.Path,
    expectations: pathlib.Path,
    name: str,
    public: bool,
) -> list[str]:
    """An undeclared row C23 cannot judge is NOT MEASURED, counted, and PARTIAL.

    The planted row is a long-context tier for gpt-4o on tokenfuse's gateway
    book, above 128,000 prompt tokens. OpenAI's page states no long-context
    price for gpt-4o and no exception declares it, so C23 prints the row NOT
    MEASURED and counts it. Which exit code that earns depends on the
    repository it sits in (invariant 3, run-gates.py): tokenfuse has a public
    remote in the fixture, so the run is an UNEXPECTED partial and exits 2; the
    same row with tokenfuse recorded as having no public remote is the EXPECTED
    partial and exits 3, which CI reads as success. Either way the summary
    names the count and never says "every subject was measured".
    The untouched fixture is run first, so the planted row is the only reason
    for the PARTIAL line.
    """
    TEETH_RAN.append(name)
    problems: list[str] = []
    clean = run_runner_proc(base, registry, expectations, "c23")
    if clean.returncode != 0:
        return [
            f"{name}: C23 on the untouched fixture did not come back clean through "
            f"run-gates.py (exit {clean.returncode}). The planted row cannot be the "
            f"only cause of what follows until it does.\n{clean.stdout[-600:]}"
        ]
    case = work / name
    shutil.copytree(base, case)
    path = case / TF_ART
    book = json.loads(path.read_text(encoding="utf-8"))
    book["price_book"]["long_context"].append({
        "model": "gpt-4o",
        "above_prompt_tokens": 128000,
        "input_per_mtok_microusd": 5000000,
        "output_per_mtok_microusd": 20000000,
        "cache_read_per_mtok_microusd": 2500000,
        "cache_write_per_mtok_microusd": 5000000,
    })
    path.write_text(json.dumps(book, indent=2) + "\n", encoding="utf-8")
    case_registry, expect, where = registry, 2, "a repository with a public remote"
    if not public:
        reg = json.loads(registry.read_text(encoding="utf-8"))
        reg["repos"]["tokenfuse"]["github"] = None
        case_registry = work / f"{name}.estate.json"
        case_registry.write_text(json.dumps(reg, indent=2) + "\n", encoding="utf-8")
        expect, where = 3, "a repository with no public remote"
    done = run_runner_proc(case, case_registry, expectations, "c23")
    out = done.stdout
    if done.returncode != expect:
        problems.append(
            f"{name}: with a gpt-4o tier row C23 cannot judge, in {where}, run-gates.py "
            f"exited {done.returncode}, and the code for that case is {expect}. An "
            f"undeclared row is never clean: exit 2 for a public repository, exit 3 for "
            f"one with no public remote."
        )
    if "every subject was measured" in out:
        problems.append(
            f"{name}: with a gpt-4o tier row C23 cannot judge, run-gates.py still printed "
            f"'every subject was measured'. That sentence is false for that run: the row "
            f"was NOT MEASURED, and the count did not stop it."
        )
    if "NOT MEASURED" not in out or "gpt-4o" not in out:
        problems.append(f"{name}: the planted gpt-4o tier row was not named as NOT MEASURED in the run's output.")
    if "PARTIAL: 1 " not in out:
        problems.append(
            f"{name}: with one unjudged tier row, the summary did not say PARTIAL with the "
            f"number 1. The summary ends:\n{out[-600:]}"
        )
    return problems


def plant_undeclared_row(case: pathlib.Path) -> None:
    """A base row in the gateway's book for an id no source here reads: a
    row that is not judged and that no recorded cause declares."""
    path = case / TF_ART
    book = json.loads(path.read_text(encoding="utf-8"))
    book["price_book"]["models"].append({
        "model": "qwen-probe-9",
        "input_per_mtok_microusd": 1000000,
        "output_per_mtok_microusd": 2000000,
        "cache_read_per_mtok_microusd": 100000,
        "cache_write_per_mtok_microusd": 1250000,
    })
    book["price_book"]["schedule"].append(
        {"model": "qwen-probe-9", "status": "not_announced", "via": None, "price_ends": None, "steps": []})
    path.write_text(json.dumps(book, indent=2) + "\n", encoding="utf-8")


def plant_undeclared_vertex_model(case: pathlib.Path) -> None:
    """Take Gemini 3.8 Flash out of the gateway's book AND the mirror: the
    fixture's Vertex page still lists it, and no table then prices it, so it
    is a Vertex model not judged that no recorded cause declares."""
    path = case / TF_ART
    book = json.loads(path.read_text(encoding="utf-8"))
    book["price_book"]["models"] = [
        m for m in book["price_book"]["models"] if m.get("model") != "google/gemini-3.8-flash"
    ]
    path.write_text(json.dumps(book, indent=2) + "\n", encoding="utf-8")
    mirror = case / "verdryx" / "verdryx" / "pricing.py"
    lines = mirror.read_text(encoding="utf-8").splitlines(keepends=True)
    # The row and the loop that dates it: the mirror refuses a dated id with no row.
    gone = ('with_price("google/gemini-3.8-flash"', "for vertex_flash in", "with_schedule(vertex_flash")
    kept = [ln for ln in lines if not any(g in ln for g in gone)]
    mirror.write_text("".join(kept), encoding="utf-8")


def undeclared_not_judged_is_counted(
    base: pathlib.Path,
    work: pathlib.Path,
    registry: pathlib.Path,
    expectations: pathlib.Path,
    name: str,
    plant,
    subject: str,
) -> list[str]:
    """An undeclared subject C23 cannot judge is counted, and the run is PARTIAL.

    Until 2026-10-13 a row no source priced (or whose vendor listed no such
    model) was printed as "not judged" and counted nowhere: exit 0, and the
    summary still said the run did not claim full coverage without making it
    red. Now a not-judged subject must be declared by a cause in
    expectations/model-prices.json with its explicit id; an undeclared one is
    NOT MEASURED, counted against its repository, and ends the run as PARTIAL
    with exit 2 in a repository with a public remote. `plant` makes exactly
    one such subject in a copy of the fixture, and `subject` is the id the
    run must name. The untouched fixture is run first, so the planted subject
    is the only reason for what follows.
    """
    TEETH_RAN.append(name)
    problems: list[str] = []
    clean = run_runner_proc(base, registry, expectations, "c23")
    if clean.returncode != 0:
        return [
            f"{name}: C23 on the untouched fixture did not come back clean through "
            f"run-gates.py (exit {clean.returncode}). The planted subject cannot be the "
            f"only cause of what follows until it does.\n{clean.stdout[-600:]}"
        ]
    case = work / name
    shutil.copytree(base, case)
    plant(case)
    done = run_runner_proc(case, registry, expectations, "c23")
    out = done.stdout
    if done.returncode != 2:
        problems.append(
            f"{name}: with {subject} not judged and declared by no cause, run-gates.py exited "
            f"{done.returncode}, not 2. An undeclared not-judged subject is never clean: exit 2 "
            f"for a repository with a public remote."
        )
    if "every subject was measured" in out:
        problems.append(
            f"{name}: with {subject} not judged and declared by no cause, run-gates.py still "
            f"printed 'every subject was measured'."
        )
    if "NOT MEASURED" not in out or subject not in out:
        problems.append(f"{name}: {subject} was not named as NOT MEASURED in the run's output.")
    if "PARTIAL: 1 " not in out:
        problems.append(
            f"{name}: with one undeclared not-judged subject, the summary did not say PARTIAL "
            f"with the number 1. The summary ends:\n{out[-600:]}"
        )
    return problems


def _release(root: pathlib.Path, repo: str, tag: str) -> None:
    """Commit what the case staged in a fixture repository and tag it."""
    git(root / repo, "add", "-A")
    git(root / repo, "commit", "--quiet", "-m", "release")
    git(root / repo, "tag", tag)


def _release_changed(root: pathlib.Path, tag: str, rel: str = "expected.json") -> None:
    """tokenfuse changes one published fixture file and releases it."""
    p = root / "tokenfuse/contracts/fixtures/outcomes" / rel
    p.write_text(p.read_text(encoding="utf-8") + "changed\n", encoding="utf-8")
    _release(root, "tokenfuse", tag)


def _source_commit_line(root: pathlib.Path, repo: str, new: str) -> None:
    path = root / repo / _SOURCES[repo]
    text = path.read_text(encoding="utf-8")
    text, n = re.subn(r"^commit: .*$", new, text, count=1, flags=re.M)
    if not n:
        raise AssertionError(f"selftest mutation is stale: no commit line in {repo}'s SOURCE")
    path.write_text(text, encoding="utf-8")


_SOURCES = {
    "verdryx": "tests/parity/SOURCE",
    "costcrew": "internal/finops/testdata/parity/SOURCE",
}


def _changed_copy(root: pathlib.Path, repo: str, rel: str, extra: str) -> None:
    """A copy changed, its own SOURCE hash changed with it: the repository's own
    test would pass, and only the comparison with tokenfuse can see it."""
    d = root / repo / _SOURCES[repo].rsplit("/", 1)[0]
    before = (d / rel).read_text(encoding="utf-8")
    (d / rel).write_text(before + extra, encoding="utf-8")
    old = fixture._sha(before)
    edit(root, f"{repo}/{_SOURCES[repo]}", old, fixture._sha(before + extra))


def fired(seen: dict[str, str], ident: str) -> bool:
    """Whether a red finding with this ID (or this ID plus a `:subject`
    suffix) was reported."""
    for key, kind in seen.items():
        if kind != E.DRIFT:
            continue
        if key == ident or key.startswith(ident + ":"):
            return True
    return False


# -------------------------------------------------------------- the mutations
#
# One entry per finding ID a gate can print FAIL with, and a LIST of broken
# estates per entry, because one case per ID is not enough where a check ANDs
# or claims to be stricter than the obvious comparison.
#
# That lesson is borrowed and then paid for again. bank-in-a-box learned it as
# "where a check ANDs, so must the mutations". This script learned the second
# half of it the hard way: C2's single mutation renamed a FIELD, so rewriting
# C2 to compare tokens instead of bytes (`copy.split() == canonical.split()`)
# left every mutation firing and the self-test green, while the check had
# quietly stopped enforcing the byte-identity its own docstring argues for. A
# mutation that a WEAKENED check still catches proves the check runs, not that
# it checks. Hence the whitespace-only case beside the field-rename one, and
# the same treatment wherever a comparison has more than one way to be wrong.
#
# Where a mutation trips a second finding as well, that is fine and expected:
# the requirement is that this mutation makes THIS finding fire, not that it
# makes only this one fire.


def posture_expectations(root: pathlib.Path, change) -> None:
    """Edit C25's expectations file as data, so a mutation names the field it
    changes and not the byte layout json.dumps happened to produce."""
    p = root / POSTURE_FILE
    data = json.loads(p.read_text(encoding="utf-8"))
    change(data)
    p.write_text(json.dumps(data, indent=2), encoding="utf-8")


def edit(root: pathlib.Path, rel: str, old: str, new: str, every: bool = False) -> None:
    """Replace the first occurrence, or all of them with `every`.

    `every` matters more than it looks. Renaming ONE of five constants a check
    collects leaves the check reading four and reporting a difference rather
    than an unreadable mirror, so the mutation proves the wrong finding. Each
    use of `every` below is a case where that happened.
    """
    p = root / rel
    text = p.read_text(encoding="utf-8")
    if old not in text:
        raise AssertionError(
            f"selftest mutation is stale: {old!r} is not in {rel}. The fixture "
            f"changed under a mutation, so that mutation proves nothing."
        )
    p.write_text(text.replace(old, new, -1 if every else 1), encoding="utf-8")


def drop(root: pathlib.Path, rel: str) -> None:
    p = root / rel
    if not p.exists():
        raise AssertionError(f"selftest mutation is stale: {rel} is not in the fixture")
    p.unlink()


def plant(root: pathlib.Path, rel: str, contents: str) -> None:
    """Add a NEW tracked file to a fixture repository.

    `git add` and not just a write, because the checks read what git tracks. An
    untracked file is invisible to them, so planting one and calling it a
    mutation would prove nothing.
    """
    p = root / rel
    if p.exists():
        raise AssertionError(f"selftest mutation is stale: {rel} is already in the fixture")
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(contents, encoding="utf-8")
    git(root / rel.split("/", 1)[0], "add", rel.split("/", 1)[1])


def _commit_code(root: pathlib.Path, repo: str, rel: str, contents: str) -> None:
    """A COMMITTED code change on the fixture repository's main. C18 counts
    commits, so a planted-but-uncommitted file proves nothing about it."""
    p = root / repo / rel
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(contents, encoding="utf-8")
    git(root / repo, "add", rel)
    git(root / repo, "commit", "--quiet", "-m", "code after verification")


def _side_branch_sha(root: pathlib.Path, repo: str) -> str:
    """Commit on a branch that main does not contain, point the service file
    at it, and return to main."""
    d = root / repo
    git(d, "checkout", "--quiet", "-b", "side")
    (d / "side.go").write_text("package side\n", encoding="utf-8")
    git(d, "add", "side.go")
    git(d, "commit", "--quiet", "-m", "side")
    sha = subprocess.run(["git", "-C", str(d), "rev-parse", "HEAD"], capture_output=True, text=True, check=True).stdout.strip()
    git(d, "checkout", "--quiet", "main")
    edit(root, f"architecture/services/{repo}.md", fixture._head(root, repo), sha)
    return sha


#: Every fixture file that declares the member C13 bounds, found by reading the
#: fixture rather than by being listed here. `c13.no-schema-bounds` renames the
#: member out of all of them, and a list left behind by a new vendored copy
#: would leave one standing and prove nothing.
_ON_BEHALF_SCHEMAS = sorted(
    f"{repo}/{rel}"
    for repo, files in fixture.ESTATE.items()
    for rel, body in files.items()
    if not rel.startswith("_")
    and rel.endswith(".json")
    and isinstance(body, str)
    and '"on_behalf_of"' in body
)


def gomod_pin(root: pathlib.Path, repo: str, pin: str) -> None:
    edit(root, f"{repo}/go.mod", "agent-stack-go v0.5.1", f"agent-stack-go {pin}")


def _case_registry(root: pathlib.Path) -> tuple[pathlib.Path, dict]:
    """The case's own copy of the registry, seeded from the fixture's."""
    path = root / "estate.json"
    reg = json.loads(path.read_text()) if path.exists() else copy.deepcopy(fixture.REGISTRY)
    return path, reg


def manifest_edit(root: pathlib.Path, repo: str, fn) -> None:
    """Rewrite a fixture repository's components.json through `fn`."""
    path = root / repo / "components.json"
    m = json.loads(path.read_text())
    fn(m)
    path.write_text(json.dumps(m, indent=2) + "\n")


def registry_runs(root: pathlib.Path, repo: str, kinds: list[str]) -> None:
    """Make the registry claim `repo` contributes `kinds`."""
    path, reg = _case_registry(root)
    reg["repos"][repo]["runs"] = kinds
    path.write_text(json.dumps(reg, indent=2) + "\n")


def registry_ahead(root: pathlib.Path, repo: str, kinds: list[str]) -> None:
    """Make the registry say 6.2 lists `kinds` ahead of `repo` writing them (C4)."""
    path, reg = _case_registry(root)
    reg["repos"][repo]["events_ahead"] = {k: "planted" for k in kinds}
    path.write_text(json.dumps(reg, indent=2) + "\n")


def registry_del(root: pathlib.Path, repo: str, key: str) -> None:
    """Take one field off one registry entry."""
    path, reg = _case_registry(root)
    del reg["repos"][repo][key]
    path.write_text(json.dumps(reg, indent=2) + "\n")


def registry_images(root: pathlib.Path, repo: str, images: list[str]) -> None:
    """Make the registry declare that `repo` publishes `images` (C20)."""
    path, reg = _case_registry(root)
    reg["repos"][repo]["images"] = images
    path.write_text(json.dumps(reg, indent=2) + "\n")


def registry_price(root: pathlib.Path, repo: str, fn) -> None:
    """Rewrite one registry entry's `price_table` declaration through `fn`."""
    path, reg = _case_registry(root)
    fn(reg["repos"][repo])
    path.write_text(json.dumps(reg, indent=2) + "\n")


def run_c23(root: pathlib.Path, registry: pathlib.Path, **env: str):
    """C23 alone, with environment overrides: (verdict, finding ids, text)."""
    import importlib.util

    saved = {k: os.environ.get(k) for k in env}
    os.environ.update(env)
    try:
        estate = E.Estate(json.loads(registry.read_text(encoding="utf-8")), mode="worktree", root=root)
        path = HERE / "gates" / "c23-model-prices-match-the-vendors.py"
        spec = importlib.util.spec_from_file_location("c23_alone", path)
        module = importlib.util.module_from_spec(spec)  # type: ignore[arg-type]
        spec.loader.exec_module(module)  # type: ignore[union-attr]
        check = module.run(estate)
        buffer = io.StringIO()
        check.render(buffer)
        return check.verdict(), {(k, i) for k, i, _m, _d in check.findings}, buffer.getvalue(), estate
    finally:
        for k, v in saved.items():
            if v is None:
                os.environ.pop(k, None)
            else:
                os.environ[k] = v


def price_exceptions(root: pathlib.Path, fn) -> None:
    """Rewrite the case's C23 exceptions file through `fn`."""
    path = root / fixture.PRICE_EXCEPTIONS_FILE
    data = json.loads(path.read_text())
    fn(data["exceptions"])
    path.write_text(json.dumps(data, indent=2) + "\n")


def registry_drop_runs(root: pathlib.Path, repo: str) -> None:
    """Take the required `runs` field off one registry entry."""
    path, reg = _case_registry(root)
    del reg["repos"][repo]["runs"]
    path.write_text(json.dumps(reg, indent=2) + "\n")


TF_ART = "tokenfuse/contracts/tokenfuse-constants.json"


def tf_step(root: pathlib.Path, model: str, day: str, input_: int, output: int = 4_125_000,
            cache_read: int = 82_500, write: int | None = None) -> None:
    """Give one row of the gateway's book a dated step, in the artifact's shape.
    The defaults are the rates of the fixture's google/gemini-3.8-flash row."""
    write = 825_000 if write is None else write
    step = json.dumps({
        "from": day,
        "rates": {
            "input_per_mtok_microusd": input_,
            "cache_read_per_mtok_microusd": cache_read,
            "cache_write_per_mtok_microusd": write,
            "cache_write_1h_per_mtok_microusd": write,
            "output_per_mtok_microusd": output,
            "step": 1,
        },
        "long_context": None,
    })
    edit(root, TF_ART,
         f'{{"model": "{model}", "status": "not_announced", "via": null, "price_ends": null, "steps": []}}',
         f'{{"model": "{model}", "status": "steps", "via": null, "price_ends": null, "steps": [{step}]}}')


#: A Gemini 4 table as the real page writes it: a cache-write column whose price
#: a footnote dates.
_NEON_TABLE = (
    "<table>\n<tr><th>Model</th><th>Type</th><th>Region</th><th>Price (/1M tokens)</th>"
    "<th>Price (/1M tokens) * Cache read</th><th>Price (/1M tokens) Cache write</th></tr>\n"
    "<tr><td>Gemini 4 Neon</td><td>Input (text, image, video, audio)</td><td>Global</td>"
    "<td>$3.00</td><td>$0.15</td><td>$3.75 ***</td></tr>\n"
    "<tr><td></td><td></td><td>Non-global</td><td>$3.30</td><td>$0.165</td><td>$4.125 ***</td></tr>\n"
    "<tr><td></td><td>Text output (response and reasoning)</td><td>Global</td>"
    "<td>$15.00</td><td>N/A</td><td>N/A</td></tr>\n"
    "<tr><td></td><td></td><td>Non-global</td><td>$16.50</td><td>N/A</td><td>N/A</td></tr>\n"
    "</table><p>*** Pricing for cache write effective {effective}</p>\n"
)


def gemini_4_neon(root: pathlib.Path, write: int, effective: str = "October 1, 2026",
                  day: str = "2026-10-01") -> None:
    """A google/gemini-4-neon row in the gateway's book with a step for the
    cache write the page dates, and that table on the page."""
    edit(root, f"{PRICE_DIR}/vertex.html", "</table></div></div>\n",
         "</table>" + _NEON_TABLE.replace("{effective}", effective).removesuffix("</table>") + "</div></div>\n")
    edit(root, TF_ART, '"models": [\n',
         '"models": [\n      { "model": "google/gemini-4-neon", "input_per_mtok_microusd": 3300000, '
         '"output_per_mtok_microusd": 16500000, "cache_read_per_mtok_microusd": 165000, '
         '"cache_write_per_mtok_microusd": 3300000, "cache_write_1h_per_mtok_microusd": 3300000 },\n')
    edit(root, TF_ART, '"schedule": [\n',
         '"schedule": [\n      {"model": "google/gemini-4-neon", "status": "not_announced", "via": null, '
         '"price_ends": null, "steps": []},\n')
    tf_step(root, "google/gemini-4-neon", day, 3_300_000, 16_500_000, 165_000, write)


def _baseline_edit(root: pathlib.Path, repo: str, fn) -> None:
    path = root / "_cbom-baseline" / f"{repo}.json"
    doc = json.loads(path.read_text(encoding="utf-8"))
    fn(doc)
    path.write_text(json.dumps(doc, indent=1) + "\n", encoding="utf-8")


def cbom_add(root: pathlib.Path, repo: str, name: str, prim: str, risk: str) -> None:
    def go(doc: dict) -> None:
        doc["cbom"]["components"] = (doc["cbom"]["components"] or []) + [fixture._cbom_component(name, prim, risk)]
    _baseline_edit(root, repo, go)


def cbom_remove(root: pathlib.Path, repo: str, name: str) -> None:
    def go(doc: dict) -> None:
        kept = [c for c in doc["cbom"]["components"] if c["name"] != name]
        assert len(kept) < len(doc["cbom"]["components"]), f"{repo} baseline had no {name} to remove"
        doc["cbom"]["components"] = kept
    _baseline_edit(root, repo, go)


def cnsa_status(root: pathlib.Path, repo: str, algo: str, status: str) -> None:
    def go(doc: dict) -> None:
        hit = [a for a in doc["cnsa"]["assets"] if a["algorithm"] == algo]
        assert hit, f"{repo} cnsa grading had no {algo}"
        hit[0]["status"] = status
    _baseline_edit(root, repo, go)


def cnsa_add(root: pathlib.Path, repo: str, algo: str, status: str) -> None:
    _baseline_edit(root, repo, lambda doc: doc["cnsa"]["assets"].append({"algorithm": algo, "status": status}))


def lifetimes_edit(root: pathlib.Path, fn) -> None:
    path = root / "_cbom-lifetimes.json"
    doc = json.loads(path.read_text(encoding="utf-8"))
    fn(doc)
    path.write_text(json.dumps(doc, indent=2) + "\n", encoding="utf-8")


def registry_no_public_remotes(root: pathlib.Path) -> None:
    """Record every repository as having no public GitHub remote (C24's subjects)."""
    path, reg = _case_registry(root)
    for entry in reg["repos"].values():
        entry["github"] = None
    path.write_text(json.dumps(reg, indent=2) + "\n")


MUTATIONS: dict[str, list[tuple[str, callable]]] = {
    # ---- C1
    "c1.no-tags": [(
        "agent-stack-go has no tags",
        lambda r: git(r / "agent-stack-go", "tag", "-d", "v0.1.0", "v0.5.1"),
    )],
    "c1.repo-unreadable": [(
        "a consumer's directory is not a git repo",
        lambda r: shutil.rmtree(r / "qryx" / ".git"),
    )],
    "c1.gomod-vanished": [(
        "go.mod is in the index and gone from disk",
        lambda r: drop(r, "qryx/go.mod"),
    )],
    "c1.require-unparsed": [(
        "go.mod names the module with no require line",
        lambda r: edit(
            r,
            "qryx/go.mod",
            "require github.com/TAIPANBOX/agent-stack-go v0.5.1",
            "// see github.com/TAIPANBOX/agent-stack-go",
        ),
    )],
    "c1.replace-directive": [(
        "a replace points the module at a local path",
        lambda r: (r / "qryx" / "go.mod").write_text(
            (r / "qryx" / "go.mod").read_text()
            + "\nreplace github.com/TAIPANBOX/agent-stack-go => ../agent-stack-go\n"
        ),
    )],
    "c1.no-consumers": [(
        "no repository requires the module at all",
        lambda r: [
            edit(r, f"{repo}/go.mod", "require github.com/TAIPANBOX/agent-stack-go v0.5.1", "")
            # Every consumer, and the list must grow with the fixture: scopyx
            # joined it in G4.4, and until it was added here the mutation left
            # one consumer standing and c1.no-consumers could not fire.
            for repo in ("idryx", "qryx", "wardryx", "mockryx", "heraldyx",
                         "scopyx", "typryx", "terraform-provider-taipan")
        ],
    )],
    "c1.unparseable-pin": [(
        "a consumer requires the /v2 path at a pseudo-version, which is not a release",
        lambda r: edit(
            r,
            "qryx/go.mod",
            "require github.com/TAIPANBOX/agent-stack-go v0.5.1",
            "require github.com/TAIPANBOX/agent-stack-go/v2 v2.0.0-20261018142823-b1f430dea8fd",
        ),
    ),
    (
        "a consumer pins a pseudo-version",
        lambda r: gomod_pin(r, "qryx", "v0.0.0-20260101000000-abcdef123456"),
    )],
    "c1.ahead-of-module": [(
        "a consumer pins ahead of the newest tag",
        lambda r: gomod_pin(r, "qryx", "v9.9.9"),
    )],
    "c1.major-behind": [(
        # The estate on 2026-09-12: agent-stack-go cut v1.0.0 and every
        # consumer still pinned 0.x. Red for all of them by design until each
        # re-pins, and the finding must say "major", not "a minor or more".
        "the module cut 1.0 and a consumer is still on 0.x",
        lambda r: git(r / "agent-stack-go", "tag", "v1.0.0"),
    )],
    "c1.minor-behind": [
        (
            "a consumer is a minor behind a pre-1.0 module",
            lambda r: gomod_pin(r, "qryx", "v0.1.0"),
        ),
        (
            # Past 1.0 a minor is additive, so this is the mild reading and the
            # finding must still fire: the support sentence gives fixes to the
            # newest minor only.
            "the module is past 1.0 and a consumer is one minor behind it",
            lambda r: [
                git(r / "agent-stack-go", "tag", "v1.0.0"),
                git(r / "agent-stack-go", "tag", "v1.1.0"),
                gomod_pin(r, "qryx", "v1.0.0"),
            ],
        ),
    ],
    "c1.patch-behind": [(
        "a consumer is a patch behind",
        lambda r: gomod_pin(r, "qryx", "v0.5.0"),
    )],
    # ---- C19
    "c19.manifest-missing": [(
        "the declared compatibility manifest is gone",
        lambda r: drop(r, "agent-passport/SPEC.md"),
    )],
    "c19.gate-missing": [(
        "the declared surface gate is gone",
        lambda r: drop(r, "agent-passport/scripts/version-compatibility.sh"),
    )],
    "c19.gate-not-in-ci": [(
        "no workflow names the surface gate",
        lambda r: edit(
            r,
            "agent-passport/.github/workflows/ci.yml",
            "      - run: ./scripts/version-compatibility.sh\n",
            "      - run: echo gates\n",
        ),
    )],
    "c19.tag-major-mismatch": [(
        "a major is declared and the newest tag is below it",
        lambda r: [
            git(r / "agent-passport", "tag", "-d", "v1.0.0"),
            git(r / "agent-passport", "tag", "v0.9.0"),
        ],
    )],
    "c19.no-tags": [(
        "a major is declared and no tag exists",
        lambda r: git(r / "agent-passport", "tag", "-d", "v1.0.0"),
    )],
    "c19.undeclared-major": [(
        # The failure the gate exists for: a 1.0 cut with no surface behind it.
        "a 1.0 tag with no declaration in estate.json",
        lambda r: git(r / "agent-stack-go", "tag", "v1.0.0"),
    )],
    "c19.no-subjects": [(
        "no repository declares a major or carries a 1.0 tag",
        lambda r: [
            registry_del(r, "agent-passport", "major"),
            registry_del(r, "agent-passport", "compat"),
            git(r / "agent-passport", "tag", "-d", "v1.0.0"),
        ],
    )],
    # ---- C20
    "c20.image-unpinned": [(
        # The July build: an image with no tag pulls whatever latest is.
        "a README names an image with no tag",
        lambda r: edit(r, "idryx/README.md", "ghcr.io/taipanbox/idryx:v0.3.1", "ghcr.io/taipanbox/idryx"),
    ), (
        # A digest pin counts only when it is a whole sha256 digest; a cut one is no pin.
        "a README names an image with a malformed digest and no tag",
        lambda r: edit(r, "idryx/README.md", "ghcr.io/taipanbox/idryx:v0.3.1", "ghcr.io/taipanbox/idryx@sha256:abc"),
    )],
    "c20.image-unowned": [
        (
            "a README names an image no repository owns",
            lambda r: edit(r, "idryx/README.md", "ghcr.io/taipanbox/idryx:v0.3.1", "ghcr.io/taipanbox/nonesuch:v0.3.1"),
        ),
        (
            # agent-conform is owned by DECLARATION only: no repository is named
            # for it. Taking the declaration away must leave it nobody's, which
            # also proves the baseline's green is the declaration's doing and
            # not a prefix match.
            "an image no repository name prefixes loses its declaration",
            lambda r: registry_del(r, "agent-stack-go", "images"),
        ),
    ],
    "c20.image-ambiguous": [
        (
            "two repositories declare the same image",
            lambda r: registry_images(r, "idryx", ["agent-conform"]),
        ),
        (
            # A declaration must not quietly take an image from its prefix
            # owner: `idryx` is idryx's by name.
            "a repository declares an image another repository owns by prefix",
            lambda r: registry_images(r, "agent-stack-go", ["agent-conform", "idryx"]),
        ),
    ],
    "c20.tag-unknown": [(
        "a README pins a tag the repository never cut",
        lambda r: edit(r, "idryx/README.md", "ghcr.io/taipanbox/idryx:v0.3.1", "ghcr.io/taipanbox/idryx:v9.9.9"),
    )],
    "c20.repo-unknown": [(
        "a README links a release of a repository estate.json does not name",
        lambda r: edit(r, "idryx/README.md", "TAIPANBOX/idryx/releases/download", "TAIPANBOX/nonesuch/releases/download"),
    )],
    "c20.release-missing": [(
        # v0.3.0 is a git tag of the fixture's idryx and has no Release: the
        # bare-tag shape wardryx, scopyx, heraldyx, costcrew and stack-k8s had
        # until 2026-09-12.
        "a README links a download for a tag with no Release",
        lambda r: edit(r, "idryx/README.md", "releases/download/v0.3.1/", "releases/download/v0.3.0/"),
    )],
    "c20.no-releases": [(
        "a README links releases/latest in a repository with no Release",
        lambda r: plant(
            r,
            "qryx/README.md",
            "# qryx (fixture)\n\nhttps://github.com/TAIPANBOX/qryx/releases/latest/download/qryx_darwin_arm64.tar.gz\n",
        ),
    )],
    "c20.no-subjects": [(
        # Every README that carries an install line, and the list must grow
        # with the fixture: agent-stack-go's joined it with agent-conform, and
        # until it was added here this left one subject standing.
        "no README carries an install line",
        lambda r: [drop(r, "idryx/README.md"), drop(r, "agent-stack-go/README.md")],
    )],
    # ---- C21
    "c21.tag-object": [(
        # The 2026-09-12 fault: the SHA is real, the workflow runs, and the
        # Scorecard service refuses the upload as an "imposter commit".
        "a workflow pins an action to the SHA of an annotated tag object",
        lambda r: edit(
            r,
            "tokenfuse/.github/workflows/release.yml",
            "actions/checkout@1111111111111111111111111111111111111111",
            "actions/checkout@3333333333333333333333333333333333333333",
        ),
    )],
    "c21.unpinned": [(
        "a workflow uses an action by a tag name that moves",
        lambda r: edit(
            r,
            "tokenfuse/.github/workflows/release.yml",
            "actions/checkout@1111111111111111111111111111111111111111 # v4.2.2",
            "actions/checkout@v4",
        ),
    )],
    "c21.no-subjects": [(
        # Every `uses:` in the fixture is in this one file (agent-passport's
        # ci.yml runs a script and uses no action), so dropping it leaves
        # nothing to judge, and the gate must say so rather than report OK.
        "no workflow in the estate uses an action",
        lambda r: drop(r, "tokenfuse/.github/workflows/release.yml"),
    )],
    # ---- C22
    "c22.core-names-an-addon": [
        (
            # The shape the decision exists to stop: a docs page in the money
            # plane describing how to call the add-on on the request path.
            "a request-path repository gains a page naming the add-on",
            lambda r: plant(
                r,
                "tokenfuse/docs/typed-answers.md",
                "# Typed answers\n\nBefore forwarding, the gateway asks typryx whether the call looks safe.\n",
            ),
        ),
        (
            # Any spelling, and in the other request-path repository: a check
            # that matched one exact case, or read only the first repository,
            # would pass this.
            "the policy plane names the add-on in another case, in code",
            lambda r: plant(
                r,
                "wardryx/internal/typed/typed.go",
                "package typed\n\n// Ask TypRyx for a probability before deciding.\nconst Upstream = \"http://TYPRYX:4320\"\n",
            ),
        ),
    ],
    "c22.no-addons": [(
        "the registry stops marking the add-on",
        lambda r: registry_del(r, "typryx", "addon"),
    )],
    "c22.no-request-path": [(
        "the registry stops marking any repository as on the request path",
        lambda r: [
            registry_del(r, "tokenfuse", "request_path"),
            registry_del(r, "wardryx", "request_path"),
        ],
    )],
    # ---- C24
    # The four shapes an owner quote takes, each planted into a public fixture
    # repository. The name and the marker are assembled, so this file does not
    # carry them. The baseline's NOTICE, Go test and Python test are the
    # non-faults: they must stay green with the same shapes present in quotes.
    "c24.marker": [(
        "a public repository carries the old provenance marker",
        lambda r: plant(
            r, "tokenfuse/DECISIONS.md",
            "Decided 2026-10-13 " + "@" + "yurii" + ", paraphrased below.\n",
        ),
    )],
    "c24.guillemet": [(
        "a quotation in guillemets, in Ukrainian, in a public repository's prose",
        lambda r: plant(r, "tokenfuse/QUOTES.md", "Текст: «тест».\n"),
    )],
    "c24.cyrillic-prose": [
        (
            "Ukrainian prose in a Go comment, outside any string literal",
            lambda r: plant(
                r, "wardryx/internal/api/note.go",
                "package api\n\n// тест коментар\nvar _ = 1\n",
            ),
        ),
        (
            "Ukrainian prose in a Markdown file",
            lambda r: plant(r, "wardryx/NOTES.md", "Текст без лапок.\n"),
        ),
    ],
    "c24.owner-named": [
        (
            "the owner named as the one who found something, in prose",
            lambda r: plant(
                r, "tokenfuse/FINDINGS.md",
                "Y" + "urii found the parser bug.\n",
            ),
        ),
        (
            "the owner named inside a Go string literal, which does not exempt it",
            lambda r: plant(
                r, "wardryx/internal/api/who_test.go",
                'package api\n\nvar who = "Y' + 'urii"\n',
            ),
        ),
    ],
    "c24.no-subjects": [(
        "no repository records a public GitHub remote",
        lambda r: registry_no_public_remotes(r),
    )],
    "c24.file-unreadable": [(
        "a tracked file is deleted from disk and is still in git's index",
        lambda r: drop(r, "verdryx/verdryx/costper.py"),
    )],
    "c24.nothing-scanned": [(
        "a public repository tracks no file at all",
        lambda r: git(r / "wardryx", "rm", "-r", "-q", "--", "."),
    )],
    # ---- C25
    # Each posture is broken on one launcher at a time, in the shape it has in
    # that launcher's own file (compose, a Kubernetes manifest, up.sh). The
    # baseline holds every posture, except the one recorded as a deliberate
    # divergence in the fixture's expectations, so each mutation below is the
    # only thing that can make its finding fire.
    "c25.client-keys": [
        (
            "compose stops refusing a gateway with no client keys (an empty default)",
            lambda r: edit(
                r, "stack-single/compose.yaml",
                "TOKENFUSE_CLIENT_KEYS: ${GATEWAY_CLIENT_KEYS:?set by install.sh, which mints them when no keys file is given}",
                "TOKENFUSE_CLIENT_KEYS: ${GATEWAY_CLIENT_KEYS:-}",
            ),
        ),
        (
            "the Kubernetes client-keys Secret becomes optional",
            lambda r: edit(
                r, "stack-k8s/manifests/10-planes.yaml",
                "valueFrom: { secretKeyRef: { name: gateway-client-keys, key: client_keys } }",
                "valueFrom: { secretKeyRef: { name: gateway-client-keys, key: client_keys, optional: true } }",
            ),
        ),
        (
            "up.sh mints the client key but no longer refuses to start when it is empty",
            lambda r: edit(r, "stack-up/up.sh", '[ -n "$GATEWAY_CLIENT_KEYS" ] \\', '[ -n "" ] \\'),
        ),
    ],
    "c25.identity-strict": [
        (
            "compose sets identity strict to off",
            lambda r: edit(r, "stack-single/compose.yaml", "TOKENFUSE_IDENTITY_STRICT: enforce", "TOKENFUSE_IDENTITY_STRICT: off"),
        ),
        (
            "the Kubernetes gateway sets identity strict to off",
            lambda r: edit(
                r, "stack-k8s/manifests/10-planes.yaml",
                '{ name: TOKENFUSE_IDENTITY_STRICT, value: "enforce" }',
                '{ name: TOKENFUSE_IDENTITY_STRICT, value: "off" }',
            ),
        ),
    ],
    "c25.firewall": [
        (
            "compose defaults the agent firewall to shadow",
            lambda r: edit(r, "stack-single/compose.yaml", "TOKENFUSE_FIREWALL: ${TOKENFUSE_FIREWALL:-enforce}", "TOKENFUSE_FIREWALL: ${TOKENFUSE_FIREWALL:-shadow}"),
        ),
        (
            "up.sh defaults the agent firewall to shadow",
            lambda r: edit(r, "stack-up/up.sh", 'FIREWALL_MODE="enforce"', 'FIREWALL_MODE="shadow"'),
        ),
    ],
    "c25.pep-mode": [
        (
            "compose sets the gateway's wardryx mode to shadow",
            lambda r: edit(r, "stack-single/compose.yaml", "TOKENFUSE_WARDRYX_MODE: enforce", "TOKENFUSE_WARDRYX_MODE: shadow"),
        ),
        (
            "the Kubernetes gateway sets its wardryx mode to shadow",
            lambda r: edit(
                r, "stack-k8s/manifests/10-planes.yaml",
                '{ name: TOKENFUSE_WARDRYX_MODE, value: "enforce" }',
                '{ name: TOKENFUSE_WARDRYX_MODE, value: "shadow" }',
            ),
        ),
        (
            "up.sh's wardryx-wired gateway start runs wardryx in shadow",
            lambda r: edit(r, "stack-up/up.sh", 'TOKENFUSE_WARDRYX_MODE="enforce" \\', 'TOKENFUSE_WARDRYX_MODE="shadow" \\'),
        ),
    ],
    "c25.pep-failmode": [
        (
            "compose's gateway fails open when wardryx is silent",
            lambda r: edit(r, "stack-single/compose.yaml", "TOKENFUSE_WARDRYX_FAILMODE: closed\n    ports:", "TOKENFUSE_WARDRYX_FAILMODE: open\n    ports:"),
        ),
        (
            "the Kubernetes gateway fails open when wardryx is silent",
            lambda r: edit(
                r, "stack-k8s/manifests/10-planes.yaml",
                '{ name: TOKENFUSE_WARDRYX_FAILMODE, value: "closed" }',
                '{ name: TOKENFUSE_WARDRYX_FAILMODE, value: "open" }',
            ),
        ),
        (
            "up.sh's wardryx-wired gateway start fails open",
            lambda r: edit(r, "stack-up/up.sh", 'TOKENFUSE_WARDRYX_FAILMODE="closed" \\', 'TOKENFUSE_WARDRYX_FAILMODE="open" \\'),
        ),
    ],
    "c25.pep-key-role": [
        (
            "compose's installer mints the gateway's policy-plane key as a viewer",
            lambda r: edit(r, "stack-single/install.sh", "$WARDRYX_GATEWAY_SECRET:default:pep", "$WARDRYX_GATEWAY_SECRET:default:viewer"),
        ),
        (
            "the Kubernetes installer mints the gateway's policy-plane key as a viewer",
            lambda r: edit(r, "stack-k8s/install.sh", "$WARDRYX_GATEWAY_SECRET:default:pep", "$WARDRYX_GATEWAY_SECRET:default:viewer"),
        ),
        (
            "up.sh hands wardryx the built-in devkey literal",
            lambda r: edit(r, "stack-up/up.sh", 'TOKENFUSE_WARDRYX_KEY="$GATEWAY_WARDRYX_KEY" \\', 'TOKENFUSE_WARDRYX_KEY="devkey" \\'),
        ),
    ],
    "c25.declassify-key": [
        (
            "compose lets the declassify key be empty",
            lambda r: edit(r, "stack-single/compose.yaml", "TOKENFUSE_DECLASSIFY_KEY: ${GATEWAY_DECLASSIFY_KEY:?set by install.sh}", "TOKENFUSE_DECLASSIFY_KEY: ${GATEWAY_DECLASSIFY_KEY:-}"),
        ),
        (
            "up.sh mints the declassify key but no longer refuses an empty one",
            lambda r: edit(r, "stack-up/up.sh", '[ -n "$GATEWAY_DECLASSIFY_KEY" ] \\', '[ -n "" ] \\'),
        ),
    ],
    "c25.broker-dlp": [
        (
            "compose's broker runs its DLP in shadow",
            lambda r: edit(r, "stack-single/compose.yaml", "TOKENFUSE_MCP_DLP: block", "TOKENFUSE_MCP_DLP: shadow"),
        ),
        (
            "up.sh's broker start sets no DLP block at all",
            lambda r: edit(r, "stack-up/up.sh", '  TOKENFUSE_MCP_DLP="block" \\\n', ""),
        ),
    ],
    "c25.broker-scan": [
        (
            "compose's broker scans in shadow, so it warns and does not block",
            lambda r: edit(r, "stack-single/compose.yaml", "TOKENFUSE_MCP_SCAN: block", "TOKENFUSE_MCP_SCAN: shadow"),
        ),
        (
            "the Kubernetes broker scans in shadow",
            lambda r: edit(
                r, "stack-k8s/manifests/52-tokenfuse-mcp-broker.yaml",
                '{ name: TOKENFUSE_MCP_SCAN, value: "block" }',
                '{ name: TOKENFUSE_MCP_SCAN, value: "shadow" }',
            ),
        ),
    ],
    "c25.broker-pep-mode": [
        (
            "compose's broker runs wardryx in shadow by default",
            lambda r: edit(r, "stack-single/compose.yaml", "${TYPED_RISK_WARDRYX_MODE:-enforce}", "${TYPED_RISK_WARDRYX_MODE:-shadow}"),
        ),
        (
            "up.sh's broker is handed wardryx in shadow",
            lambda r: edit(r, "stack-up/up.sh", '"TOKENFUSE_WARDRYX_MODE=enforce"', '"TOKENFUSE_WARDRYX_MODE=shadow"'),
        ),
    ],
    "c25.broker-pep-failmode": [
        (
            "compose's broker fails open when wardryx is silent",
            lambda r: edit(r, "stack-single/compose.yaml", "TOKENFUSE_WARDRYX_FAILMODE: closed\n    profiles", "TOKENFUSE_WARDRYX_FAILMODE: open\n    profiles"),
        ),
        (
            "up.sh's broker is handed a fail-open wardryx hook",
            lambda r: edit(r, "stack-up/up.sh", '"TOKENFUSE_WARDRYX_FAILMODE=closed"', '"TOKENFUSE_WARDRYX_FAILMODE=open"'),
        ),
    ],
    "c25.admin-keys": [
        (
            "compose lets the gateway's admin key be empty",
            lambda r: edit(r, "stack-single/compose.yaml", "TOKENFUSE_ADMIN_KEYS: ${GATEWAY_ADMIN:?set by install.sh}", "TOKENFUSE_ADMIN_KEYS: ${GATEWAY_ADMIN:-}"),
        ),
        (
            "the Kubernetes admin Secret becomes optional",
            lambda r: edit(
                r, "stack-k8s/manifests/10-planes.yaml",
                "valueFrom: { secretKeyRef: { name: stack-keys, key: gateway_admin } }",
                "valueFrom: { secretKeyRef: { name: stack-keys, key: gateway_admin, optional: true } }",
            ),
        ),
        (
            "up.sh mints the admin key but no longer refuses an empty one",
            lambda r: edit(r, "stack-up/up.sh", '[ -n "$GATEWAY_ADMIN_KEY" ] \\', '[ -n "" ] \\'),
        ),
    ],
    # The subject itself vanishes: a launcher file is gone, a service is renamed
    # out from under the check, a wardryx-wired start loses its `else`, and the
    # installer stops writing the role line. Each must read red, naming what
    # disappeared, and never pass.
    "c25.launcher-missing": [(
        "up.sh is gone from stack-up, the launcher that is a fresh checkout's only gateway start",
        lambda r: drop(r, "stack-up/up.sh"),
    )],
    "c25.anchor-missing": [
        (
            "compose renames the gateway service, so no posture can be read from it",
            lambda r: edit(r, "stack-single/compose.yaml", "\n  tokenfuse-gateway:\n", "\n  tokenfuse-gateway-retired:\n"),
        ),
        (
            "up.sh loses the `else` that closes its wardryx-wired gateway start",
            lambda r: edit(r, "stack-up/up.sh", "\nelse\n  TOKENFUSE_ADDR=", "\n# else\n  TOKENFUSE_ADDR="),
        ),
        (
            "compose's installer stops writing the gateway's wardryx role at all",
            lambda r: edit(
                r, "stack-single/install.sh",
                "WARDRYX_KEYS=$WARDRYX_ADMIN_SECRET:default:admin,$WARDRYX_GATEWAY_SECRET:default:pep\n",
                "",
            ),
        ),
    ],
    # The expectations file is a decision record, and it is read in both
    # directions: an exception with no reason is a gap nobody wrote down, an
    # exception for a posture the launcher now holds excuses nothing, and a file
    # that is gone cannot excuse anything at all.
    "c25.expectation-stale": [(
        "a divergence is recorded for a posture the launcher holds",
        lambda r: posture_expectations(
            r,
            lambda d: d["divergences"].update({
                "client-keys:stack-single": {
                    "recorded": "2026-10-18",
                    "provenance": "@claude",
                    "why": "Recorded for a posture that is in fact held, so it must be removed.",
                },
            }),
        ),
    )],
    "c25.expectation-unreasoned": [(
        "a recorded divergence has an empty reason",
        lambda r: posture_expectations(
            r, lambda d: d["divergences"]["broker-scan:stack-up"].update({"why": ""}),
        ),
    )],
    "c25.expectations-missing": [(
        "the expectations file is gone, so no divergence can be excused",
        lambda r: drop(r, POSTURE_FILE),
    )],
    # ---- C7
    # ---- C9
    # ---- C10
    "c10.mapping-disagrees-across-languages": [
        (
            "the Rust side reverses the chain and nothing in Rust notices",
            lambda r: edit(
                r,
                "tokenfuse/crates/delegation/src/lib.rs",
                '"user://acme/alice",\n                "agent://acme/triage",\n                "agent://acme/runbook"',
                '"agent://acme/runbook",\n                "agent://acme/triage",\n                "user://acme/alice"',
            ),
        ),
        (
            # The two actors swapped, which is the direction failure and the
            # one no signature check can catch: three principals, a human at
            # the root, and the wrong agent named as the immediate actor.
            #
            # NOT "the subject is dropped": that leaves two principals and
            # exercises c10.vector-too-short instead, which is a different red
            # path and has its own mutation. The self-test caught that
            # mislabelling.
            "the Go side swaps the two actors, inverting who delegated to whom",
            lambda r: edit(
                r,
                "agent-stack-go/delegation/chain_test.go",
                'want := "user://acme/alice,agent://acme/triage,agent://acme/runbook"',
                'want := "user://acme/alice,agent://acme/runbook,agent://acme/triage"',
            ),
        ),
    ],
    "c10.vector-has-no-human-at-its-root": [(
        "both sides agree on a vector with no person in it, so the worst failure cannot show",
        lambda r: (
            edit(
                r,
                "agent-stack-go/delegation/chain_test.go",
                'want := "user://acme/alice,agent://acme/triage,agent://acme/runbook"',
                'want := "agent://acme/cron,agent://acme/triage,agent://acme/runbook"',
            ),
            edit(
                r,
                "tokenfuse/crates/delegation/src/lib.rs",
                '"user://acme/alice",\n                "agent://acme/triage",',
                '"agent://acme/cron",\n                "agent://acme/triage",',
            ),
        ),
    )],
    "c10.no-assertion-to-read": [(
        "the Go vector stops asserting anything, leaving only the token's own literals",
        lambda r: edit(
            r,
            "agent-stack-go/delegation/chain_test.go",
            'want := "user://acme/alice,agent://acme/triage,agent://acme/runbook"',
            'noAssertionHere := 1',
        ),
    )],
    "c10.no-implementation-to-read": [(
        "the Rust implementation is gone",
        lambda r: drop(r, "tokenfuse/crates/delegation/src/lib.rs"),
    )],
    "c10.no-vector-to-read": [(
        "the Go vector's test is renamed away, so nothing asserts the mapping",
        lambda r: edit(
            r,
            "agent-stack-go/delegation/chain_test.go",
            "func TestTheEstateChainCarriesTheSubjectAndTheRfcsActDoesNot",
            "func TestSomethingElseEntirely",
        ),
    )],
    "c10.vector-too-short": [(
        "the Go vector shrinks below a subject and two actors",
        lambda r: edit(
            r,
            "agent-stack-go/delegation/chain_test.go",
            'want := "user://acme/alice,agent://acme/triage,agent://acme/runbook"',
            'want := "user://acme/alice"',
        ),
    )],
    "c9.foreign-git-keeps-the-environment": [
        (
            "a foreign-target git call stops clearing the hook's variables",
            lambda r: edit(
                r,
                "trailryx/scripts/audit.sh",
                'env -u GIT_DIR -u GIT_WORK_TREE -u GIT_INDEX_FILE git -C "$db"',
                'git -C "$db"',
            ),
        ),
        (
            "it clears something else and leaves GIT_DIR set, which is the one that bites",
            lambda r: edit(
                r,
                "trailryx/scripts/audit.sh",
                "env -u GIT_DIR -u GIT_WORK_TREE -u GIT_INDEX_FILE git",
                "env -u GIT_WORK_TREE -u GIT_INDEX_FILE git",
            ),
        ),
        (
            # The self-exclusion is not blanket: point the same call somewhere
            # else and it must fire. Without this the exclusion could be a
            # wildcard nobody noticed.
            "the call that names this repository is pointed at a sibling",
            lambda r: edit(
                r,
                "trailryx/scripts/audit.sh",
                'git -C "$(git rev-parse --show-toplevel)" status',
                'git -C ../agent-passport status',
            ),
        ),
    ],
    "c9.nothing-scanned": [(
        # Every script under a scanned directory in the fixture, or the gate
        # still has a subject and the case reads as toothless: adding
        # agent-passport's surface gate for C19 did exactly that on
        # 2026-09-12, the same way the v1.0 schema copy did to c12.schemas,
        # and c18's own scripts/present.sh (added 2026-09-17 so its dossier's
        # gate marker is not itself dangling) did it again the same way: every
        # repository below carries that stub now, so "the two named scripts
        # are gone" stopped meaning "nothing is left to scan".
        "every script the check reads is gone",
        lambda r: [
            drop(r, "trailryx/scripts/audit.sh"),
            drop(r, "agent-passport/scripts/version-compatibility.sh"),
            drop(r, "stack-single/scripts/a-key-speaks-for-one-agent.sh"),
        ] + [drop(r, f"{repo}/scripts/present.sh") for repo in fixture.ESTATE if repo != "architecture"],
    )],
    # ---- C8
    "c8.type-unanswered": [
        (
            "a registered type loses its mapping arm and nobody names it refused",
            lambda r: edit(
                r,
                "trailryx/crates/trailryx-agentevent/src/lib.rs",
                '        "run_killed" => m(EventType::RunCompleted),\n',
                "",
            ),
        ),
        (
            "a type named as refused drops out of the passage that names it",
            lambda r: edit(
                r,
                "trailryx/crates/trailryx-agentevent/src/lib.rs",
                "`crypto_finding`, `eval_run`,\n//! `sim_run`",
                "`eval_run`,\n//! `sim_run`",
            ),
        ),
        (
            "the registry grows a type the record plane has never heard of",
            lambda r: edit(
                r,
                "agent-passport/SPEC.md",
                "| `wardryx` | `policy_allow` . `policy_deny` |",
                "| `wardryx` | `policy_allow` . `policy_deny` . `policy_updated` |",
            ),
        ),
    ],
    "c8.registry-unparsed": [(
        # The same fault C4 plants, and deliberately so: both gates read one
        # parser now, and a mutation that fires only one of them would leave
        # the other's unparsed path unproven the day the parser changes.
        "SPEC.md loses its 6.2 heading",
        lambda r: edit(r, "agent-passport/SPEC.md", "### 6.2 Initial", "### 6.9 Initial"),
    )],
    "c8.mapper-file-gone": [(
        "the record plane's ingest door is deleted",
        lambda r: drop(r, "trailryx/crates/trailryx-agentevent/src/lib.rs"),
    )],
    "c8.mapper-unreadable": [
        (
            "the mapping function is renamed, so the arms cannot be found",
            lambda r: edit(
                r,
                "trailryx/crates/trailryx-agentevent/src/lib.rs",
                "fn mapping_for",
                "fn record_type_for",
            ),
        ),
        (
            "the fallback arm goes, so the extractor has nowhere to stop",
            lambda r: edit(
                r,
                "trailryx/crates/trailryx-agentevent/src/lib.rs",
                "        _ => None,\n",
                "",
            ),
        ),
        (
            "the passage naming deliberate refusals loses its own anchor",
            lambda r: edit(
                r,
                "trailryx/crates/trailryx-agentevent/src/lib.rs",
                "Refused today",
                "Not mapped at present",
            ),
        ),        # 2026-09-25. Before this, a list whose end could not be found was read
        # through a fixed 4000-character window and nothing said so. Both
        # kinds of end go, blank doc lines and headings, because either alone
        # still ends the list.
        (
            "the refused list has no end, no blank doc line and no heading after it",
            lambda r: [
                edit(r, "trailryx/crates/trailryx-agentevent/src/lib.rs",
                     "//!\n", "", every=True),
                edit(r, "trailryx/crates/trailryx-agentevent/src/lib.rs",
                     "//! # ", "//! ", every=True),
            ],
        ),
    ],
    "c7.canonical-gone": [(
        "agent-passport's v0.2 schema is deleted",
        lambda r: drop(r, "agent-passport/schemas/agent-event.v0.2.schema.json"),
    )],
    "c7.canonical-unusable": [
        (
            "the canonical schema stops stating an agent_id pattern",
            lambda r: edit(
                r,
                "agent-passport/schemas/agent-event.v0.2.schema.json",
                '"pattern": "^agent://[a-z0-9.-]+/[a-z0-9._/-]+$", ',
                "",
            ),
        ),
        (
            "the canonical schema stops stating the cap, which is half the rule",
            lambda r: edit(
                r,
                "agent-passport/schemas/agent-event.v0.2.schema.json",
                ', "maxLength": 255',
                "",
            ),
        ),
    ],
    "c7.copy-gone": [(
        "a repository that carried the rule loses the file it lived in",
        lambda r: drop(r, "engram/engram/events.py"),
    )],
    "c7.anchor-gone": [
        (
            "the python copy's constant is renamed",
            lambda r: edit(r, "verdryx/verdryx/events.py", "AGENT_ID_PATTERN =", "AGENT_URI_RE ="),
        ),
        (
            "the go copy's variable is renamed",
            lambda r: edit(
                r, "agent-stack-go/passport/passport.go", "agentURIPattern =", "uriRe ="
            ),
        ),
    (
            # The rust copy anchors on a FUNCTION rather than a constant, which
            # is a shape none of the other three have. It gets its own case.
            "the rust copy's function is renamed",
            lambda r: edit(
                r,
                "tokenfuse/crates/core/src/agent_event.rs",
                "fn is_canonical_agent_id",
                "fn agent_id_is_canonical",
            ),
        ),
    ],
    "c7.pattern-differs": [
        (
            "a copy loosens the grammar",
            lambda r: edit(
                r,
                "engram/engram/events.py",
                r"^agent://[a-z0-9.-]+/[a-z0-9._/-]+$",
                r"^agent://.+$",
            ),
        ),
        (
            "the go copy in the module six repos import drifts",
            lambda r: edit(
                r,
                "agent-stack-go/passport/passport.go",
                r"^agent://[a-z0-9.-]+/[a-z0-9._/-]+$",
                r"^agent://[A-Za-z0-9.-]+/[a-z0-9._/-]+$",
            ),
        ),
    (
            "the rust copy loosens the grammar",
            lambda r: edit(
                r,
                "tokenfuse/crates/core/src/agent_event.rs",
                r"^agent://[a-z0-9.-]+/[a-z0-9._/-]+$",
                r"^agent://.+$",
            ),
        ),
    ],
    "c7.cap-anchor-gone": [(
        "a copy stops naming a cap at all",
        lambda r: edit(r, "engram/engram/events.py", "AGENT_ID_MAX_LENGTH = 255", ""),
    )],
    "c7.cap-differs": [
        (
            "a python copy caps lower than the envelope",
            lambda r: edit(
                r, "verdryx/verdryx/events.py", "AGENT_ID_MAX_LENGTH = 255", "AGENT_ID_MAX_LENGTH = 128"
            ),
        ),
        (
            "the go copy caps higher than the envelope",
            lambda r: edit(
                r, "agent-stack-go/passport/passport.go", "maxURIBytes = 255", "maxURIBytes = 1024"
            ),
        ),
    (
            "the rust copy caps lower than the envelope",
            lambda r: edit(
                r,
                "tokenfuse/crates/core/src/agent_event.rs",
                "AGENT_ID_MAX_LENGTH: usize = 255",
                "AGENT_ID_MAX_LENGTH: usize = 64",
            ),
        ),
    ],
    # ---- C11
    "c14.copy-drifted": [
        (
            # The whole reason the gate exists: a copy that says something the
            # canonical does not. One vector's verdict flipped, which is the
            # smallest possible drift and the one a reviewer would miss.
            "a vendored copy answers a case differently from the canonical",
            lambda r: edit(
                r,
                "tokenfuse/crates/delegation/testdata/chain-verdict-vectors.json",
                '"verdict": "cycle"',
                '"verdict": "accept"',
            ),
        ),
        (
            # Drift that changes no verdict, which still matters: a copy that
            # has drifted at all is a copy nobody is maintaining, and the next
            # drift will be the one that counts.
            "a vendored copy drifts in a way that changes no answer",
            lambda r: edit(
                r,
                "tokenfuse/crates/delegation/testdata/chain-verdict-vectors.json",
                "the shape every real token has",
                "the shape every real token takes",
            ),
        ),
    ],
    "c14.copy-unexercised": [
        (
            # The shape that actually happens: a table vendored during a
            # migration, wired to nothing, kept byte-perfect by this very gate,
            # and read by a reviewer as proof of agreement it never had.
            "a vendored table no suite in that repository reads",
            lambda r: edit(
                r,
                "tokenfuse/crates/delegation/src/lib.rs",
                "chain-verdict-vectors.json",
                "chain-verdict-vectors.json.disabled",
            ),
        ),
        (
            # Referenced, but from a file with no test declaration in it. A
            # path proves where a file sits; a declaration proves a suite
            # enters it, which is why the marker is the declaration form.
            "the only file naming the table has no test in it",
            lambda r: edit(
                r,
                "tokenfuse/crates/delegation/src/lib.rs",
                "#[test]",
                "#[allow(dead_code)]",
                every=True,
            ),
        ),
    ],
    "c14.canonical-missing": [(
        # A copy whose canonical moved away. Every implementation then passes
        # its own reading of a table that no longer exists anywhere.
        "the canonical table moves and the copies point at nothing",
        lambda r: edit(
            r,
            "agent-stack-go/chain/testdata/chain-verdict-vectors.json",
            '"$source": "agent-stack-go/chain/testdata/chain-verdict-vectors.json"',
            '"$source": "agent-stack-go/chain/testdata/verdict-vectors.json"',
        ),
    )],
    "c14.no-tables": [(
        # The subjects are DISCOVERED by `$source`. A gate that can no longer
        # find one must say it measured nothing rather than agree over an empty
        # set.
        "nothing in the estate carries the marker any more",
        lambda r: edit(
            r,
            "agent-stack-go/chain/testdata/chain-verdict-vectors.json",
            '"$source"',
            '"$origin"',
        )
        or edit(
            r,
            "tokenfuse/crates/delegation/testdata/chain-verdict-vectors.json",
            '"$source"',
            '"$origin"',
        ),
    )],
    "c12.member": [
        (
            # The real finding, planted: a spec envelope member the store never
            # heard of. It is not refused and not counted; it lands in the
            # payload plane, which a per-event key erases, and SPEC 5.2 reads a
            # chain with no proof beside it as NOT proven. A routine erasure
            # then downgrades a proven chain to an unproven one, silently.
            "the record plane has no decision about a spec envelope member",
            lambda r: edit(
                r,
                "trailryx/crates/trailryx-agentevent/src/lib.rs",
                '    "delegation_proof",\n',
                "",
            ),
        ),
        (
            # The same hole one step subtler: the member is named in the doc but
            # OUTSIDE the passage that argues the plane boundary. Prose that
            # mentions a member is not prose that decides about it, and an
            # extractor scanning the whole module doc would call this an answer.
            "a member mentioned in the doc but outside the plane-boundary passage",
            lambda r: edit(
                r,
                "trailryx/crates/trailryx-agentevent/src/lib.rs",
                '    "delegation_proof",\n',
                "",
            )
            or edit(
                r,
                "trailryx/crates/trailryx-agentevent/src/lib.rs",
                "//! # Rule two: nothing is invented",
                "//! # Rule two: nothing is invented\n//!\n//! `delegation_proof` is mentioned here and decided nowhere.",
            ),
        ),
    ],
    "c12.mapper-unreadable": [(
        # The anchors this gate reads the mapper through are its subject list.
        # An anchor that stops matching must be a finding, never a skip: a gate
        # that quietly reads an empty list of consumed members would report that
        # every member is in the payload plane and pass.
        "the mapper's own list of typed members is gone",
        lambda r: edit(
            r,
            "trailryx/crates/trailryx-agentevent/src/lib.rs",
            "const CONSUMED: &[&str] = &[",
            "const KEPT_MEMBERS: &[&str] = &[",
        ),
    )],
    "c12.schemas": [(
        # The subjects are DISCOVERED from the schema files. A gate that can no
        # longer find one must say it measured nothing rather than report that
        # every member it knows about has a plane.
        "the envelope schemas it reads its subjects from are gone",
        lambda r: edit(
            r,
            "agent-stack-go/cmd/agent-conform/schemas/agent-event.schema.json",
            '"properties"',
            '"disabled_properties"',
            every=True,
        )
        or edit(
            r,
            "agent-stack-go/cmd/agent-conform/schemas/agent-event.v0.2.schema.json",
            '"properties"',
            '"disabled_properties"',
            every=True,
        )
        or edit(
            r,
            "agent-stack-go/cmd/agent-conform/schemas/agent-event.v0.3.schema.json",
            '"properties"',
            '"disabled_properties"',
            every=True,
        )
        # Every version the fixture carries, or the gate still has a subject
        # and the case reads as toothless: adding the v1.0 copy without this
        # line did exactly that on 2026-09-12.
        or edit(
            r,
            "agent-stack-go/cmd/agent-conform/schemas/agent-event.v1.0.schema.json",
            '"properties"',
            '"disabled_properties"',
            every=True,
        ),
    )],
    "c11.asserted-not-verified": [
        (
            # The rubber stamp: a producer that tells the PDP a chain was proved
            # with no verification anywhere in the file. wardryx believes it, and
            # `deny_if_chain_unproven` then never fires.
            "an enforcement point asserts a proved chain without verifying one",
            lambda r: edit(
                r,
                "tokenfuse/crates/gateway/src/chainproof.rs",
                "match crate::chainproof::resolve(&req.cfg, req.token(), req.proof()) {",
                "match req.declared_chain() {",
            ),
        ),
        (
            # The same thing one layer subtler: the import survives and the call
            # does not, which is what a refactor leaves behind.
            "the verifier is imported, mentioned in a comment, and never called",
            lambda r: edit(
                r,
                "tokenfuse/crates/gateway/src/chainproof.rs",
                "crate::chainproof::resolve(&req.cfg, req.token(), req.proof())",
                "req.declared_chain() /* verify_delegation was here */",
            ),
        ),
        (
            # The door every tokenfuse door calls since its invariant 147. Named in
            # VERIFIERS because it verifies; taken out of the broker's door here, the
            # same literal `true` must be refused, so the name counts only as a call.
            "the broker's door asserts a proved chain and its resolver call is gone",
            lambda r: edit(
                r,
                "tokenfuse/crates/gateway/src/mcpbroker.rs",
                "crate::chainproof::resolve_at_door(&req.cfg, agent, &req.presented())",
                "req.declared_chain() /* resolve_at_door was here */",
            ),
        ),
    ],
    "c11.no-producer": [(
        # The field is RENAMED, so it exists nowhere. That is the case worth
        # catching: a rename leaves this gate looking for a string that no
        # longer exists, which would make it permanently and quietly green.
        #
        # It used to plant `chain_proven: proved` instead, back when this gate
        # counted literal assertions rather than mentions. That version of the
        # gate reported `measured nothing` about the real estate, whose two
        # doors set the value from a match arm and never write the literal at
        # all. Counting mentions fixed the gate and made that mutation useless,
        # which is the mutation doing its job in reverse.
        "the field the PDP decides on is renamed away",
        # In every fixture file that carries it: both doors, chainproof.rs and
        # mcpbroker.rs. A rename in one leaves the other mentioning the field.
        lambda r: (
            edit(r, "tokenfuse/crates/gateway/src/chainproof.rs",
                 "chain_proven", "chain_was_proved", every=True),
            edit(r, "tokenfuse/crates/gateway/src/mcpbroker.rs",
                 "chain_proven", "chain_was_proved", every=True),
        ),
    )],
    "c4.producer-undeclared": [
        (
            # A new service starts writing events and nobody adds it to
            # PRODUCERS, which is what happened to vouchryx: it wrote three
            # types from the day it existed and this gate reported clean on the
            # eight it knew. The repository is arbitrary; what matters is a
            # writer where the declared list has no entry.
            "a service writes events and PRODUCERS has no entry for it",
            lambda r: plant(
                r,
                "catalog/cmd/emitter/main.go",
                'package main\n\nfunc main() {\n\tw, _ := event.NewChainedWriter("e.ndjson")\n\t_ = w\n}\n',
            ),
        ),
        (
            # And the Python spelling, because two of the estate's producers are
            # Python and a search that only knew Go would be half a check.
            "a Python service writes events and PRODUCERS has no entry for it",
            lambda r: plant(
                r,
                "catalog/emitter/events.py",
                'class EventLog:\n    def emit(self, kind):\n        pass\n',
            ),
        ),
    ],
    # ---- C2
    "c2.canonical-gone": [(
        "the canonical schema is deleted",
        lambda r: drop(r, "agent-passport/schemas/agent-event.schema.json"),
    )],
    "c2.copy-gone": [(
        "a vendored copy is deleted",
        lambda r: drop(r, "engram/tests/fixtures/agent-event.v0.2.schema.json"),
    )],
    "c2.copy-unwatched": [
        (
            # The defect exactly as it happened on 2026-08-26: a repository
            # keeps a copy of a canonical schema at a path COPIES never
            # mentioned, so nothing ever compared it and it drifted in silence.
            "a repository vendors a copy nobody declared",
            lambda r: plant(
                r,
                "tokenfuse/crates/core/src/schemas/agent-event.v0.2.schema.json",
                fixture.EVENT_V02,
            ),
        ),
        (
            # And the case that catches discovery being keyed on the filename
            # instead of on what the file CLAIMS. A copy under any name is a
            # copy, and a renamed one is the easiest kind to forget.
            "an undeclared copy is filed under a name no schema uses",
            lambda r: plant(r, "engram/tests/fixtures/envelope.json", fixture.EVENT_V02),
        ),
    ],
    "c2.canonical-has-no-id": [(
        "the canonical schema stops saying what it is",
        lambda r: edit(
            r,
            "agent-passport/schemas/agent-event.v0.2.schema.json",
            '  "$id": "https://taipanbox.dev/agent-passport/v0.2/agent-event.schema.json",\n',
            "",
        ),
    )],
    "c2.bytes-differ": [
        (
            "a vendored copy differs by one field",
            lambda r: edit(
                r,
                "genaryx/crates/core/src/schemas/agent-event.v0.2.schema.json",
                '"prev_hash"',
                '"previous_hash"',
            ),
        ),
        (
            # The case that catches C2 being rewritten to compare tokens or
            # parsed JSON instead of bytes. Nothing about this copy's MEANING
            # changed, and C2 claims to fail on it anyway.
            "a vendored copy differs only in whitespace",
            lambda r: edit(
                r,
                "genaryx/crates/core/src/schemas/agent-event.v0.2.schema.json",
                '  "type": "object",',
                '    "type":     "object",',
            ),
        ),
        (
            # And the case that catches it being rewritten to compare parsed
            # JSON: same keys, same values, different order on the wire.
            "a vendored copy differs only in key order",
            lambda r: edit(
                r,
                "genaryx/crates/core/src/schemas/agent-event.v0.1.schema.json",
                '  "type": "object",\n  "required"',
                '  "required"',
            ),
        ),
    ],
    # ---- C3
    "c3.tokenfuse-unreadable": [(
        "both the artifact and the Rust it falls back to are gone",
        lambda r: (
            drop(r, "tokenfuse/contracts/tokenfuse-constants.json"),
            drop(r, "tokenfuse/crates/core/src/breaker.rs"),
        ),
    )],
    "c3.verdryx-blocked-unreadable": [(
        "the mirror constant is renamed",
        lambda r: edit(r, "verdryx/verdryx/costper.py", "_BLOCKED_DECISIONS = frozenset", "_BLOCKED = frozenset"),
    )],
    "c3.blocked-differ": [
        (
            # tokenfuse has one verdryx does not: verdryx counts an avoided
            # estimate as real spend.
            "the mirror loses one wire string",
            lambda r: edit(r, "verdryx/verdryx/costper.py", '        "dlp_blocked",\n', ""),
        ),
        (
            # And the other direction, which costs the opposite error: verdryx
            # excludes rows tokenfuse no longer blocks.
            "the mirror gains a wire string tokenfuse does not have",
            lambda r: edit(
                r, "verdryx/verdryx/costper.py", '        "dlp_blocked",',
                '        "dlp_blocked",\n        "loop_detected",'
            ),
        ),
    ],
    "c3.verdryx-prices-unreadable": [(
        "the price builder is renamed",
        lambda r: edit(r, "verdryx/verdryx/pricing.py", ".with_price(", ".with_p(", every=True),
    )],
    "c3.prices-differ": [
        (
            "one model's input price differs",
            lambda r: edit(
                r, "verdryx/verdryx/pricing.py",
                "ModelPrice(2.50, 10.00", "ModelPrice(3.50, 10.00"
            ),
        ),
        (
            "a model tokenfuse prices is missing from the mirror",
            lambda r: edit(
                r, "verdryx/verdryx/pricing.py",
                '.with_price("gpt-4o", ModelPrice(2.50, 10.00, 1.25, 2.50))\n            ',
                "",
            ),
        ),
        (
            "the mirror prices a model tokenfuse does not",
            lambda r: edit(
                r, "verdryx/verdryx/pricing.py",
                '.with_price("gpt-4o"',
                '.with_price("o1", ModelPrice(15.0, 60.0, 7.5, 15.0))\n            .with_price("gpt-4o"',
            ),
        ),
    ],
    "c3.verdryx-fallback-missing": [(
        "the mirror has no fallback price",
        lambda r: edit(
            r,
            "verdryx/verdryx/pricing.py",
            ".with_fallback(ModelPrice(15.0, 75.0, 1.5, 18.75))",
            "",
        ),
    )],
    "c3.fallback-differs": [(
        "the fallback price differs",
        lambda r: edit(r, "verdryx/verdryx/pricing.py", "ModelPrice(15.0, 75.0", "ModelPrice(16.0, 75.0"),
    )],
    "c3.verdryx-columns-unreadable": [(
        "the column constants are renamed",
        lambda r: edit(r, "verdryx/verdryx/costper.py", "_PARQUET_", "_PQ_", every=True),
    )],
    "c3.column-absent": [(
        "the mirror reads a column tokenfuse does not write",
        lambda r: edit(
            r, "verdryx/verdryx/costper.py", '_PARQUET_OUTCOME_COLUMN = "outcome"',
            '_PARQUET_OUTCOME_COLUMN = "outcome_tag"'
        ),
    )],
    # The fourth mirror, the tool-call argument cap. The fixture's comment lines
    # quote the old 16 KiB value, so a reader that matched comments would fail
    # the baseline; that is the non-fault, and step 1 proves it stays green.
    "c3.argcap-differ": [
        (
            # The shipped defect: tokenfuse at 16 KiB, wardryx refusing above 12.
            # tokenfuse's bound is above wardryx's: calls between them get no verdict.
            "tokenfuse at 16 * 1024 against wardryx's 12 << 10",
            lambda r: edit(
                r, "tokenfuse/crates/gateway/src/wardryx.rs",
                "= 12 * 1024;", "= 16 * 1024;",
            ),
        ),
        (
            # The other direction: tokenfuse below wardryx hides arguments from
            # the policy plane, which then decides without them.
            "tokenfuse at 8 * 1024, below wardryx's 12 << 10",
            lambda r: edit(
                r, "tokenfuse/crates/gateway/src/wardryx.rs",
                "= 12 * 1024;", "= 8 * 1024;",
            ),
        ),
    ],
    "c3.argcap-unreadable": [
        (
            # Remove the constant line: no agreement may be reported.
            "wardryx's MaxToolArgumentsBytes line is removed",
            lambda r: edit(
                r, "wardryx/internal/pdp/signal.go",
                "MaxToolArgumentsBytes = 12 << 10\n", "",
            ),
        ),
        (
            "wardryx's name is changed, so the anchor matches nothing",
            lambda r: edit(
                r, "wardryx/internal/pdp/signal.go",
                "MaxToolArgumentsBytes = 12 << 10", "MaxToolArgBytes = 12 << 10",
            ),
        ),
        (
            "tokenfuse's constant line is removed",
            lambda r: edit(
                r, "tokenfuse/crates/gateway/src/wardryx.rs",
                "pub const TOOL_CALL_ARGUMENTS_CAP_BYTES: usize = 12 * 1024;\n", "",
            ),
        ),
        (
            # An expression the check does not evaluate is refused by its text.
            "tokenfuse's cap is an expression the check does not evaluate",
            lambda r: edit(
                r, "tokenfuse/crates/gateway/src/wardryx.rs",
                "= 12 * 1024;", "= 12 * 1024 + 1;",
            ),
        ),
        (
            "wardryx's cap is an expression the check does not evaluate",
            lambda r: edit(
                r, "wardryx/internal/pdp/signal.go",
                "MaxToolArgumentsBytes = 12 << 10", "MaxToolArgumentsBytes = twelveKiB",
            ),
        ),
    ],
    # ---- C4
    "c4.registry-unparsed": [(
        "SPEC.md loses its 6.2 heading",
        lambda r: edit(r, "agent-passport/SPEC.md", "### 6.2 Initial", "### 6.9 Initial"),
    )],
    "c4.writer-file-gone": [
        (
            "a producer's writer file is deleted",
            lambda r: drop(r, "qryx/internal/exporter/exporter.go"),
        ),
        (
            # The on-box verifier's own file. This is also the state of the
            # estate between the PRODUCERS entry merging and the command
            # landing in the module: red by design, never a quiet skip.
            "the on-box verifier's command file is not in the module",
            lambda r: drop(r, "agent-stack-go/cmd/agent-conform/watchdir.go"),
        ),
    ],
    "c4.writer-anchor-gone": [
        (
            "the writer call is renamed, so nothing proves the path exists",
            lambda r: edit(
                r, "mockryx/internal/events/events.go",
                "event.NewChainedWriter(path)", "event.OpenWriter(path)"
            ),
        ),
        (
            "keyryx's shared open stops making a chained writer",
            lambda r: edit(
                r, "keyryx/internal/announce/bus.go",
                "event.NewChainedWriter(path)", "event.OpenWriter(path)"
            ),
        ),
        (
            "the on-box verifier stops opening a chained writer",
            lambda r: edit(
                r, "agent-stack-go/cmd/agent-conform/watchdir.go",
                "event.NewChainedWriter(path)", "event.OpenWriter(path)"
            ),
        ),
    ],
    "c4.producer-unreadable": [
        (
            "idryx writes an event whose type is computed at runtime",
            lambda r: plant(
                r,
                "idryx/internal/events/computed.go",
                'package events\n\nimport "github.com/TAIPANBOX/agent-stack-go/event"\n\n'
                'func (s *Sink) computed(kind, agentID string) error {\n'
                '\te := event.Event{Source: Source, Type: kind, AgentID: agentID}\n'
                '\treturn s.w.Write(e)\n}\n',
            ),
        ),
        (
            "engram emits a type computed at runtime, which nothing can read",
            lambda r: plant(
                r,
                "engram/engram/computed.py",
                'class Computed:\n    def go(self, kind, agent_id):\n'
                '        self._events.emit(kind, agent_id, {})\n',
            ),
        ),
        # The const block carries a chain-type constant this extractor does not
        # name. That is the failure that hid chain_restarted: a hand-kept list
        # goes stale silently, so an unlisted typeChain* constant is refused.
        (
            "the verifier declares a chain-type constant the extractor does not read",
            lambda r: edit(
                r,
                "agent-stack-go/cmd/agent-conform/watchdir.go",
                'typeChainRestarted = "chain_restarted"\n',
                'typeChainRestarted = "chain_restarted"\n\ttypeChainQuiet    = "chain_quiet"\n',
            ),
        ),
        (
            "a producer's emit sites stop parsing",
            lambda r: [
                edit(
                    r, "wardryx/internal/api/api.go", "s.emit(", "s.dispatch(", every=True
                ),
                # Both helpers, or the second one keeps the producer readable.
                edit(
                    r, "wardryx/internal/api/api.go", "s.recordDecision(", "s.record(", every=True
                ),
                # The second emitting file too: a reader that reads it still
                # finds api.go's emits, so every file has to be renamed for the
                # producer to stop parsing.
                edit(
                    r, "wardryx/internal/api/agent_token.go", "s.emit(", "s.dispatch(", every=True
                ),
            ],
        ),
        (
            # A file under internal/ that names a constant nothing declares. The
            # first wardryx version of this check read api.go alone, so this
            # file was never opened and the hole it makes was never seen.
            "a second wardryx file emits through a constant no file declares",
            lambda r: plant(
                r,
                "wardryx/internal/api/undeclared.go",
                'package api\n\nfunc (s *Server) orphan() {\n'
                '\ts.emit(evNeverDeclared, "high", "", "", nil, nil)\n}\n',
            ),
        ),
        (
            # Every file that emits is gone, and the writer file stays. Nothing
            # is compared, so the run must say it measured nothing.
            "wardryx's emitting files are gone, leaving the writer file alone",
            lambda r: [
                drop(r, "wardryx/internal/api/api.go"),
                drop(r, "wardryx/internal/api/agent_token.go"),
            ],
        ),
        # G4.4. Both of these were CLEAN before the fix: the identifier was
        # dropped, the anchor still matched the file, and the run said "every
        # subject was measured" about a producer whose types it never read.
        (
            "a producer computes its event type instead of naming a constant",
            lambda r: edit(
                r,
                "scopyx/internal/record/record.go",
                "return j.emit(TypeFetch, agentID)",
                "return j.emit(chooseType(), agentID)",
            ),
        ),
        (
            "a producer's type constant is renamed out from under the emit site",
            lambda r: edit(
                r,
                "scopyx/internal/record/record.go",
                '\tTypeBlocked = "web_blocked"',
                '\tTypeRefused = "web_blocked"',
            ),
        ),
        # The on-box verifier is read from a const block and then required to
        # be USED. Three ways to break that, each a different line of the
        # extractor.
        (
            "the verifier's const block loses a type constant",
            lambda r: edit(
                r,
                "agent-stack-go/cmd/agent-conform/watchdir.go",
                '\ttypeChainUnchained = "chain_unchained"\n',
                "",
            ),
        ),
        (
            "the verifier declares a type constant and no case writes it",
            lambda r: edit(
                r,
                "agent-stack-go/cmd/agent-conform/watchdir.go",
                "case typeChainUnchained:",
                "case typeChainQuiet:",
            ),
        ),
        (
            "the verifier writes a source other than the one it declares",
            lambda r: edit(
                r,
                "agent-stack-go/cmd/agent-conform/watchdir.go",
                "Source: watchSource,",
                'Source: "agent-conform",',
            ),
        ),
    ],
    # THE RESERVED BRANCH NO LONGER HAS A STANDING SUBJECT, SO EACH CASE PLANTS
    # ONE.
    #
    # idryx was the estate's only RESERVED row and stopped being one on
    # 2026-08-10, when it gained a writer and 6.2 was corrected in the same
    # wave. The branch stays, because the next reserved row must not ship with
    # nothing checking it, and the state it guards is the expensive one: a row
    # telling consumers "do not expect these events" while a writer quietly
    # exists.
    #
    # Planting is stronger than the old shape, which relied on the fixture
    # happening to hold a reserved source. These cases now CREATE the exact
    # contradiction and require the gate to name it.
    "c4.reserved-unverifiable": [
        # RESERVED plus a scan that could not cover the repository. Two ways to
        # not cover it, and they are different code paths.
        (
            "a RESERVED row whose repo has a Go file that cannot be read",
            lambda r: [
                edit(
                    r,
                    "agent-passport/SPEC.md",
                    "| `idryx` | `identity_finding` |",
                    "| `idryx` | RESERVED, not emitted today: `identity_finding` |",
                ),
                drop(r, "idryx/internal/ingest/tokenfuse/tokenfuse.go"),
                drop(r, "idryx/internal/events/events.go"),
            ],
        ),
        (
            "a RESERVED row whose repo has no Go files to look in at all",
            lambda r: [
                edit(
                    r,
                    "agent-passport/SPEC.md",
                    "| `idryx` | `identity_finding` |",
                    "| `idryx` | RESERVED, not emitted today: `identity_finding` |",
                ),
                git(r / "idryx", "rm", "-q", "internal/ingest/tokenfuse/tokenfuse.go"),
                git(r / "idryx", "rm", "-q", "internal/events/events.go"),
                git(r / "idryx", "rm", "-q", "internal/events/second.go"),
            ],
        ),
    ],
    "c4.reserved-source-emits": [(
        "a row says RESERVED while the repo has a writer, which is the state "
        "this branch exists for",
        lambda r: edit(
            r,
            "agent-passport/SPEC.md",
            "| `idryx` | `identity_finding` |",
            "| `idryx` | RESERVED, not emitted today: `identity_finding` |",
        ),
    )],
    # A RESERVED row about a repository estate.json does not register. It used
    # to abort the whole runner with an uncaught Missing (found 2026-10-18, when
    # 6.2 carried `keyryx` before estate.json did); now it is a finding.
    "c4.reserved-unregistered": [(
        "a RESERVED row names a source estate.json does not register",
        lambda r: edit(
            r,
            "agent-passport/SPEC.md",
            "| `idryx` | `identity_finding` |",
            "| `idryx` | `identity_finding` |\n| `keyring` | RESERVED, not emitted today: `keyring_event` |",
        ),
    )],
    "c4.registered-source-silent": [(
        "a registered producer's code is gone entirely",
        lambda r: drop(r, "mockryx/internal/events/events.go"),
    )],
    "c4.stale-ahead": [
        (
            "a type listed ahead of its writer is being written",
            lambda r: registry_ahead(r, "tokenfuse", ["listed_ahead", "run_killed"]),
        ),
        (
            "a type listed ahead of its writer left 6.2",
            lambda r: registry_ahead(r, "tokenfuse", ["listed_ahead", "gone_type"]),
        ),
    ],
    "c4.registered-type-not-emitted": [
        (
            # The allowance names a type, never a row.
            "a second type is ahead of its writer and estate.json does not name it",
            lambda r: registry_ahead(r, "tokenfuse", []),
        ),
        # wardryx moved policy_allow onto recordDecision (W2a). A search that read
        # only s.emit( could not see it, and reported it as never emitted.
        (
            "wardryx stops writing policy_allow through recordDecision, which 6.2 lists",
            lambda r: edit(
                r,
                "wardryx/internal/api/api.go",
                '\tif !s.recordDecision(evPolicyAllow, "info", "", "", nil, nil) {\n\t\treturn\n\t}\n',
                "",
            ),
        ),
        (
            "keyryx's custody stops announcing a revocation its 6.2 row lists",
            lambda r: edit(
                r,
                "keyryx/internal/api/api.go",
                '\t_ = announce.Revoked("k", "a", "ES256")\n',
                "",
            ),
        ),
        (
            "keyryx's custody constructs its rotation under another type",
            lambda r: edit(
                r,
                "keyryx/internal/announce/announce.go",
                "return Announcement{Type: KeyRotated,",
                "return Announcement{Type: KeyRevoked,",
            ),
        ),
        (
            "keyryx's witness stops raising a finding its 6.2 row lists",
            lambda r: edit(
                r,
                "keyryx/internal/witness/witness.go",
                "\tt.find(RootMissing, false, nil)\n",
                "",
            ),
        ),
        (
            "a registered type has no emit site",
            lambda r: edit(
                r, "tokenfuse/crates/core/src/agent_event.rs",
                'EventType::RunKilled => "run_killed",', ""
            ),
        ),
        (
            "6.2 lists a type the on-box verifier never writes",
            lambda r: edit(
                r, "agent-passport/SPEC.md",
                "`chain_restarted` |",
                "`chain_restarted` . `chain_phantom` |",
            ),
        ),
    ],
    "c4.unregistered-source": [
        (
            "a producer emits under a source 6.2 does not carry",
            lambda r: edit(
                r, "genaryx/crates/core/src/command.rs",
                'Value::String("console".to_string())', 'Value::String("gonsole".to_string())'
            ),
        ),
        (
            "the on-box verifier's source constant is changed and 6.2 is not",
            lambda r: edit(
                r, "agent-stack-go/cmd/agent-conform/watchdir.go",
                'watchSource     = "agent-conform"', 'watchSource     = "agent-verify"',
            ),
        ),
    ],
    "c4.unregistered-type": [
        (
            "idryx writes a second finding type from a second file, which 6.2 does not list",
            lambda r: plant(
                r,
                "idryx/internal/events/unlisted.go",
                'package events\n\nimport "github.com/TAIPANBOX/agent-stack-go/event"\n\n'
                'func (s *Sink) unlisted(agentID string) error {\n'
                '\te := event.Event{Source: Source, Type: "identity_unlisted", AgentID: agentID}\n'
                '\treturn s.w.Write(e)\n}\n',
            ),
        ),
        (
            "typryx answers with a type from a second file through its helper, which 6.2 does not list",
            lambda r: plant(
                r,
                "typryx/internal/record/unlisted.go",
                'package record\n\nfunc (j *Journal) Unlisted(agentID string) Outcome {\n'
                '\treturn j.emit("typed_unlisted", agentID)\n}\n',
            ),
        ),
        (
            "engram emits a type from a second module, which 6.2 does not list",
            lambda r: plant(
                r,
                "engram/engram/unlisted.py",
                'class Unlisted:\n    def go(self, agent_id):\n'
                '        self._events.emit("memory_unlisted", agent_id, {})\n',
            ),
        ),
        (
            "genaryx writes a console line of a type 6.2 does not list, from a second file",
            lambda r: plant(
                r,
                "genaryx/crates/core/src/unlisted.rs",
                'pub fn build_unlisted() -> Value {\n    let mut obj = Map::new();\n'
                '    obj.insert("source".to_string(), Value::String("console".to_string()));\n'
                '    obj.insert("type".to_string(), Value::String("console_unlisted".to_string()));\n'
                '    Value::Object(obj)\n}\n',
            ),
        ),
        (
            # wardryx's identity-mismatch emit, shaped as it is on wardryx's
            # feature branch: a constant declared in the emitting file and used
            # there, in a file other than api.go. A registry without its row
            # goes red; the row landing is the other half of the pair.
            "wardryx emits identity_mismatch from a second file, and 6.2 has no row for it",
            lambda r: plant(
                r,
                "wardryx/internal/api/identity.go",
                'package api\n\nconst evIdentityMismatch = "identity_mismatch"\n\n'
                'func (s *Server) identityMismatch() {\n'
                '\ts.emit(evIdentityMismatch, "high", "", "", nil, nil)\n}\n',
            ),
        ),
        (
            "wardryx records a decision from a second file that 6.2 does not list",
            lambda r: plant(
                r,
                "wardryx/internal/api/decision.go",
                'package api\n\nconst evUnlistedDecision = "decision_unlisted"\n\n'
                'func (s *Server) unlistedDecision() {\n'
                '\ts.recordDecision(evUnlistedDecision, "info", "", "", nil, nil)\n}\n',
            ),
        ),
        (
            # vouchryx's delegation emits live in three files, and the reader
            # read api.go alone. A type from a second file that 6.2 does not list
            # is the hole: nothing reading api.go could see it.
            "vouchryx emits a delegation type from a second file that 6.2 does not list",
            lambda r: plant(
                r,
                "vouchryx/internal/api/revoke_all.go",
                'package api\n\nfunc (s *Server) revokeAll() {\n'
                '\ts.emit("delegation_unlisted", "", nil, nil)\n}\n',
            ),
        ),
        (
            "wardryx writes a decision type through recordDecision that 6.2 does not list",
            lambda r: [
                edit(
                    r,
                    "wardryx/internal/api/api.go",
                    '\tevPolicyDeny  = "policy_deny"\n',
                    '\tevPolicyDeny  = "policy_deny"\n\tevUnlisted    = "decision_unlisted"\n',
                ),
                edit(
                    r,
                    "wardryx/internal/api/api.go",
                    "func (s *Server) decide() {\n",
                    'func (s *Server) decide() {\n\ts.recordDecision(evUnlisted, "info", "", "", nil, nil)\n',
                ),
            ],
        ),
        (
            "the verifier's restart constant is renamed and 6.2 still says chain_restarted",
            lambda r: edit(
                r,
                "agent-stack-go/cmd/agent-conform/watchdir.go",
                'typeChainRestarted = "chain_restarted"',
                'typeChainRestarted = "chain_resumed"',
            ),
        ),
        (
            "the on-box verifier's type constant is changed and 6.2 is not",
            lambda r: edit(
                r, "agent-stack-go/cmd/agent-conform/watchdir.go",
                'typeChainUnchained = "chain_unchained"', 'typeChainUnchained = "chain_forged"',
            ),
        ),
        (
            "a producer emits a type 6.2 does not list",
            lambda r: edit(
                r, "mockryx/internal/events/events.go", 'Type: "sim_run",',
                'Type: "sim_run",\n\t})\n}\n\nfunc (e *Emitter) SimFinding() error {\n'
                '\treturn e.write(event.Event{\n\t\tType: "sim_finding",'
            ),
        ),
    ],
    # ---- C5
    "c5.expectations-gone": [(
        "the expectations file is not there",
        lambda r: None,  # handled specially: the path is redirected
    )],
    "c5.deployment-unreadable": [(
        "a deployment's anchor file is deleted",
        lambda r: drop(r, "stack-up/routines.sh"),
    ), (
        # Without the map there is nothing to read the loops from, and reading
        # that as "no routines" would bring the old allowances back to life.
        "stack-single's manifest stops saying which routines it runs",
        lambda r: manifest_edit(
            r, "stack-single",
            lambda m: m["components"][0]["checked"].pop("schedules_routines"),
        ),
    ), (
        # The manifest is a claim; the compose file is what runs.
        "stack-single declares a routine no compose service runs",
        lambda r: edit(r, "stack-single/compose.yaml", "  idryx-detect:\n    image: stack/idryx:dev\n", ""),
    ), (
        "the list of profiles the installer starts is renamed",
        lambda r: edit(r, "stack-single/install.sh", "PROFILES_INSTALLED=", "PROFILES_STARTED="),
    )],
    "c5.too-few-deployments": [(
        "only one deployment can be read",
        lambda r: (drop(r, "stack-up/routines.sh"), drop(r, "stack-single/compose.yaml")),
    )],
    "c5.routine-unmapped": [(
        # `template-run` is the last name on the array either way, so `edit`'s
        # anchor stays stable whatever comes before it. Named that rather than
        # `costcrew-crew` since 2026-09-03; see the other case below for why.
        "a deployment installs a routine with an unknown name",
        lambda r: edit(
            r, "stack-up/routines.sh", "template-run)", "template-run weekly-sweep)"
        ),
    ), (
        # The other direction, and the one the manual-job reader could have
        # switched off in silence. `template-run` is in the launcher's routine
        # list and out of the routine QUESTION, because the launcher declares it
        # a manual job. Take that declaration away and the finding must come
        # back: a check that drops a CronJob from its subject set on nobody's
        # word has stopped asking rather than been answered.
        #
        # This is the mutation that pays for reading `manual_jobs` at all.
        # Named `costcrew-crew` here until 2026-09-03: mapping it into
        # ROUTINE_KIND would have been the easy way to make C5 green on
        # 2026-09-01, and stack-k8s's own manifest said in as many words why
        # that would have been a falsehood then, when the real CronJob of
        # that name was suspended: it would put a schedule nobody keeps into
        # the record of what runs where, on the one job in that namespace
        # that spends outside the cluster.
        #
        # stack-k8s un-suspended it on 2026-09-03 and ROUTINE_KIND gained a
        # real entry for it, which made the old name here a trap: `manual`
        # is checked before ROUTINE_KIND, but popping `manual_jobs` would then
        # have resolved `costcrew-crew` through the now-real mapping instead
        # of falling out unmapped, and this case would have stopped proving
        # what its name says without ever going red to announce it. Renamed
        # to `template-run`, a name tied to nothing real, so no future entry
        # in ROUTINE_KIND can retire this case by accident again.
        "the launcher stops declaring its manual job",
        lambda r: manifest_edit(
            r, "stack-up",
            lambda m: m["components"][0]["checked"].pop("manual_jobs"),
        ),
    )],
    "c5.unread-scheduler": [(
        "the deployment that schedules nothing mentions a scheduler",
        lambda r: (r / "stack-single" / "install.sh").write_text(
            (r / "stack-single" / "install.sh").read_text() + "\ncrontab -l\n"
        ),
    )],
    "c5.service-unmapped": [(
        "a deployment brings up a component with an unknown name",
        lambda r: edit(
            r, "stack-single/compose.yaml", "  caddy:\n", "  caddy:\n\n  newthing:\n"
        ),
    )],
    "c5.unrecorded-divergence": [
        (
            "stack-single's installer stops starting a routine's profile",
            lambda r: edit(r, "stack-single/install.sh", "openai-door routines\"", "openai-door\""),
        ),
        (
            "stack-single stops declaring a routine it used to run",
            lambda r: manifest_edit(
                r, "stack-single",
                lambda m: m["components"][0]["checked"]["schedules_routines"].pop("idryx-detect"),
            ),
        ),
        # keyryx's witness is a second `register` name for one component. With
        # the mapping it is the kind keyryx, and stack-up's extra is unrecorded.
        # Without the mapping the name is unmapped and only c5.service-unmapped
        # fires, so this case is what proves the two names are mapped.
        (
            "stack-up registers the keyryx witness, and the name is mapped to keyryx",
            lambda r: edit(
                r,
                "stack-up/up.sh",
                'register vouchryx "$!" TERM\n',
                'register vouchryx "$!" TERM\nregister keyryx-witness "$!" TERM\n',
            ),
        ),
        # One per fact family, because each family computes its divergence keys
        # with its own code. A single case would prove the reporting works and
        # leave three of the four computations unexercised.
        (
            "a deployment's severity floor changes and nothing records it",
            lambda r: edit(
                r, "stack-k8s/manifests/45-heraldyx.yaml",
                'value: "high"', 'value: "critical"'
            ),
        ),
        (
            "a deployment drops a governance routine and nothing records it",
            lambda r: edit(
                r, "stack-k8s/manifests/40-routines.yaml", "  name: crypto-trend", "  name: drills"
            ),
        ),
        (
            # A routine whose deployment-local name this check has no mapping
            # for is `c5.routine-unmapped`, one case up. This is the other
            # half: a name it CAN map, mapped onto a kind the estate does not
            # agree on, which is how a sixth routine would arrive dressed as
            # one of the five.
            "a deployment installs a routine the agreed set does not carry",
            lambda r: edit(
                r, "stack-k8s/manifests/40-routines.yaml",
                "  name: crypto-trend", "  name: identity-sweep"
            ),
        ),
        (
            "a deployment moves a component to another port",
            lambda r: edit(
                r, "stack-k8s/manifests/10-planes.yaml",
                "port: 8081, targetPort: http", "port: 8181, targetPort: http"
            ),
        ),
        (
            "a deployment stops bringing up a component",
            lambda r: edit(
                r, "stack-single/compose.yaml",
                "  heraldyx:\n    image: stack/heraldyx:dev\n", ""
            ),
        ),
        (
            # The cheapest way to silence the coverage family, which is why the
            # check asks its question in both directions: a repository that
            # claims nothing disappears from a check whose subject is components
            # nobody installs. Here wardryx keeps its service running in the
            # deployments and stops admitting it contributes one.
            "a repository stops claiming a component it still ships",
            lambda r: registry_runs(r, "wardryx", []),
        ),
        (
            # The fifth family, and the one the other four cannot express: a
            # component absent from EVERY deployment at once. The four above
            # all compare deployments with each other, so a thing nobody
            # installs is not a divergence between them. This is what vouchryx
            # was between 2026-08-26 and this check.
            # trailryx, not vouchryx: the fixture's stack-up now installs
            # vouchryx, so claiming it would be claiming something true.
            "a repository runs a component no deployment installs",
            lambda r: registry_runs(r, "trailryx", ["trailryx-seal"]),
        ),
    ],
    "c5.runs-undeclared": [(
        "a repository does not say whether it runs anything",
        lambda r: registry_drop_runs(r, "wardryx"),
    )],
    "c5.stale-expectation": [(
        "a recorded divergence stops being one",
        lambda r: edit(r, "stack-single/compose.yaml", "  wg:\n    image: stack/wg:dev\n", ""),
    )],
    # ---- C15
    "c15.manifest-unreadable": [(
        "a manifest that is not JSON",
        lambda r: (r / "vouchryx" / "components.json").write_text("{ this is not json\n"),
    )],
    "c15.no-manifest-anywhere": [(
        # The estate has one manifest today. Take it away and this check is
        # reporting agreement over an empty set, which is the shape this whole
        # harness exists to refuse.
        # BOTH, and the count matters: this case went stale the moment a
        # second repository adopted a manifest, because dropping one left the
        # check with something to read and nothing to complain about.
        # And stale again on 2026-08-28, when stack-up gained a LAUNCHER
        # manifest. The count keeps mattering: every adoption leaves one more
        # thing for this check to read and nothing to complain about.
        "not one repository carries a manifest",
        lambda r: [
            drop(r, "vouchryx/components.json"),
            drop(r, "costcrew/components.json"),
            drop(r, "stack-up/components.json"),
            drop(r, "stack-single/components.json"),
        ],
    )],
    "c15.unknown-schema": [(
        "a manifest written to a contract this reader does not have",
        lambda r: manifest_edit(r, "vouchryx", lambda m: m.__setitem__("schema", "taipanbox.dev/components/v9")),
    )],
    "c15.manifest-declares-nothing": [(
        "a manifest with an empty component list",
        lambda r: manifest_edit(r, "vouchryx", lambda m: m.__setitem__("components", [])),
    )],
    "c15.registry-names-what-the-repo-does-not": [(
        # The direction that catches drift: the central file claims a component
        # and the repository that would build it denies it.
        "the registry names a component the repository does not declare",
        lambda r: manifest_edit(r, "vouchryx", lambda m: m["components"][0].__setitem__("name", "vouchryx-renamed")),
    )],
    "c15.declared-without-a-reason": [(
        "a declared entry with no why",
        lambda r: manifest_edit(
            r, "vouchryx",
            lambda m: m["components"][0]["declared"]["a_launcher_may_probe_something_else"].__setitem__("why", "  "),
        ),
    )],
    # ---- C16
    #
    # Both sides are mutated, because both sides can be wrong. A launcher that
    # hands over a name nobody reads is the defect this check was written for;
    # a repository that stops declaring what it reads makes the same comparison
    # come out clean for the opposite reason.
    "c16.no-reader": [(
        # The WARDRYX_DSN shape: a correct value under a name no binary reads.
        "a launcher hands over a variable nobody declares reading",
        lambda r: edit(r, "stack-up/up.sh", "VOUCHRYX_ADDR=", "VOUCHRYX_DSN="),
    ), (
        # And the same finding from the other direction: the delivery is
        # unchanged and the declaration is what moved. A check comparing only
        # one side would stay green through this.
        "the repository stops declaring the variable the launcher hands it",
        lambda r: manifest_edit(
            r, "vouchryx",
            lambda m: m["components"][0]["checked"]["env"].pop("VOUCHRYX_ADDR"),
        ),
    ), (
        # The third direction, and the one the substitution reader could have
        # switched off in silence. `COSTCREW_HOST` is delivered only so an
        # argument can substitute it, so its reader is the FLAG. Take that flag
        # out of the declaration and the finding must come back: a check that
        # follows a substitution into a flag NOBODY declares has stopped
        # checking and started excusing.
        #
        # This is the mutation that pays for the fixture case above. Without
        # it, "C16 now passes more things" would be indistinguishable from
        # "C16 now passes everything of this shape", and the real finding it
        # kept on the live estate, costcrew-run's undeclared `-ceiling`, would
        # have no counterpart here.
        "the flag a substituted variable lands on stops being declared",
        lambda r: manifest_edit(
            r, "costcrew",
            lambda m: m["components"][0]["checked"]["flags"].pop("stack-host"),
        ),
    )],
    "c16.declarations": [(
        "not one repository declares what it reads",
        lambda r: [
            manifest_edit(r, "vouchryx", lambda m: m["components"][0]["checked"].pop("env")),
            manifest_edit(r, "costcrew", lambda m: m["components"][0]["checked"].pop("env")),
        ],
    )],
    "c16.manifest-unreadable": [(
        # One manifest unreadable while another still declares: the finding has
        # to be about THAT repository, not swallowed by the empty-answer case.
        "a declaring manifest that is not JSON",
        lambda r: (r / "costcrew" / "components.json").write_text("{ not json\n"),
    )],
    "c16.nothing-delivered": [(
        # Three launchers install this estate. If none of them hands over a
        # single service-prefixed variable, the delivery forms have stopped
        # matching and the check is comparing an empty set.
        #
        # TWO edits, and the second is the price of the flag reader's baseline.
        # Adding `COSTCREW_HOST` to the routines manifest gave this fixture a
        # second delivery, so removing only stack-up's left one standing and
        # this FAIL path could no longer fire at all. The self-test caught it
        # on the first run, which is the entire argument for having it: a
        # fixture case added for one check had quietly turned another check's
        # red path into a label.
        "no launcher hands over anything the estate declares",
        lambda r: [
            edit(r, "stack-up/up.sh", 'VOUCHRYX_ADDR="127.0.0.1:4310" \\\n', ""),
            edit(r, "stack-k8s/manifests/40-routines.yaml",
                 "              env:\n                - name: COSTCREW_HOST\n", ""),
        ],
    )],
    "c16.launcher-unreadable": [(
        "the launcher whose environment is read is gone",
        lambda r: drop(r, "stack-up/up.sh"),
    )],
    "c15.probe-unreadable": [(
        "the launcher whose probes are read is gone",
        lambda r: drop(r, "stack-up/up.sh"),
    )],
    "c15.probe-anchor-matched-nothing": [(
        # An anchor that matches nothing is a finding and not a clean run: the
        # deployment's probes were simply not read.
        "the launcher stops calling the function this check reads",
        lambda r: edit(r, "stack-up/up.sh", "wait_health ", "await_ready ", every=True),
    )],
    # The check the whole per-repo declaration was for. It could not be asked
    # until every repository carried one: a central registry cannot see a
    # component nobody told it about, which is invariant 18's own admission.
    "c15.nothing-installs-it": [(
        # tokenfuse-cluster is the case this was written from: a service the
        # real estate builds, tests and cannot install. The fixture reproduces
        # the SHAPE rather than the repository, by taking a service out of the
        # launcher's list while nothing records why.
        "a service nothing installs and nothing records why",
        lambda r: manifest_edit(
            r, "stack-up",
            lambda m: m["components"][0]["checked"].__setitem__(
                "installs_services",
                [s for s in m["components"][0]["checked"]["installs_services"] if s != "costcrew"],
            ),
        ),
    )],
    "c15.no-service-to-judge": [(
        # Every component a dev-tool or a tool, and the question "can anything
        # install this" no longer applies to anything. Reporting a clean run
        # then would be agreement about an empty set.
        "not one component in the estate is a service or a daemon",
        lambda r: [
            manifest_edit(
                r, repo,
                lambda m: [comp.__setitem__("class", "dev-tool") for comp in m["components"]],
            )
            for repo in ("costcrew", "vouchryx")
        ],
    )],
    "c15.no-launcher-manifest": [(
        # Without one, "nothing installs it" is a statement about an absence of
        # readers rather than about the estate.
        # The fixture has two launcher manifests, stack-up's and stack-single's.
        # Dropping both leaves the check with no reader, which is the state this
        # line reports.
        "not one launcher declares what it installs",
        lambda r: [drop(r, f"{repo}/components.json") for repo in ("stack-up", "stack-single")],
    )],
    "c15.launchers-install-nothing": [(
        # A launcher manifest that names nothing would make every service in the
        # estate read as an orphan. That is a broken reading, not a finding.
        "the launcher declares itself and installs nothing",
        lambda r: [
            manifest_edit(
                r, repo,
                lambda m: m["components"][0]["checked"].update(
                    {
                        "installs_services": [],
                        "installs_python_tools": [],
                        "schedules_routines": [],
                    }
                ),
            )
            for repo in ("stack-up", "stack-single")
        ],
    )],
    "c15.probe-disagrees": [(
        # The recorded reason is what makes this a decision. Remove the reason
        # and the same two facts are a disagreement again.
        "a launcher probes elsewhere and nothing records why",
        lambda r: manifest_edit(
            r, "vouchryx",
            lambda m: m["components"][0].__setitem__("declared", {}),
        ),
    ), (
        # The call passes no path, so the launcher polls the default, /healthz.
        # A component serving another path is a disagreement, and a reader that
        # took the `then` after the call for a path, or the missing path for no
        # probe, would not be comparing the right thing.
        "a launcher passes no path, polls the default, and the component serves another",
        lambda r: manifest_edit(
            r, "costcrew",
            lambda m: m["components"][0]["checked"].__setitem__("health_path", "/ready"),
        ),
    ), (
        "a launcher polls a path the component does not serve",
        lambda r: edit(r, "stack-up/up.sh", 'if wait_health costcrew 4300 "$!"; then', 'if wait_health costcrew 4300 "$!" "/ready"; then'),
    )],
    # ---- C6
    "c6.copy-unreadable": [(
        # A FIFTH language pins the vectors and this gate has no extractor for
        # it. The list of copies used to be hand-written here, so this case
        # could not exist: an unknown language was invisible rather than a
        # finding. Now copies are found by the hash they quote, and a copy the
        # gate cannot READ must be a finding, because reporting agreement about
        # the four it can read is the silence this check exists to end.
        "a fifth language pins the vectors in a form the gate cannot read",
        lambda r: plant(
            r,
            "qryx/internal/agentstack/chain_vectors.ts",
            'export const VEC1 = "' + fixture.VEC1_HASH + '";\n',
        ),
    )],
    "c6.no-copies": [(
        # The subjects are DISCOVERED by the hash they quote. A gate that finds
        # no copy at all must say it measured nothing rather than report that
        # every copy it knows about agrees.
        "nothing in the estate quotes the canonical hash any more",
        # Every hash in every copy, because the gate probes with all of them:
        # blanking one would leave the copies findable by the others, which is
        # the fix the harness forced on the gate one case earlier.
        lambda r: [
            edit(r, path, h, "sha256:" + str(i) * 64, every=True)
            for path in (
                "agent-stack-go/event/chain_test.go",
                "tokenfuse/crates/core/src/agent_event.rs",
                "engram/tests/test_events.py",
                "verdryx/tests/test_events.py",
            )
            for i, h in enumerate(fixture.ALL_VECTOR_HASHES, start=5)
        ],
    )],
    "c6.canonical-gone": [(
        "the pinned vector file is deleted",
        lambda r: drop(r, "agent-stack-go/event/testdata/chain-vectors.json"),
    )],
    "c6.copy-count-differs": [(
        # A language stops pinning the vectors. Discovery cannot see an absence,
        # so the stated count is what notices: removing a copy is allowed and
        # doing it silently is not.
        "a language quietly stops pinning the vectors",
        lambda r: drop(r, "engram/tests/test_events.py"),
    )],
    "c6.copy-unparsed": [(
        "the vector constants are renamed",
        lambda r: edit(r, "verdryx/tests/test_events.py", "_VEC_", "_V_", every=True),
    )],
    "c6.vector-count-differs": [(
        "a copy pins one vector fewer than the file",
        lambda r: edit(
            r, "verdryx/tests/test_events.py",
            f'_VEC_CANONICAL_2 = (\n    {fixture.VEC2_CANON!r}\n)\n'
            f'_VEC_HASH_2 = "{fixture.VEC2_HASH}"\n',
            "",
        ),
    )],
    "c6.canonical-differs": [
        (
            "a copy's canonical string differs by one ASCII byte",
            lambda r: edit(
                r, "engram/tests/test_events.py",
                '"type":"policy_deny"', '"type":"policy_denied"'
            ),
        ),
        (
            # The vector carries non-ASCII text precisely so an encoding
            # difference between Go, Rust and Python cannot hide. A comparison
            # that normalised unicode would pass the ASCII case above.
            "a copy's canonical string differs in its non-ASCII bytes",
            lambda r: edit(
                r, "verdryx/tests/test_events.py", "обмеження", "обмеженнЯ"
            ),
        ),
    ],
    "c6.hash-differs": [(
        "a copy's chain hash differs by one byte",
        lambda r: edit(
            r, "engram/tests/test_events.py",
            fixture.VEC1_HASH, fixture.VEC1_HASH[:-1] + "0"
        ),
    )],
    # ---- C13
    #
    # Where a check ANDs, so must the mutations. This one compares three sides
    # against one sentence and, separately, asks whether the file that maps
    # `act` into a chain states BOTH units. Each of those is a different way to
    # be wrong and each has its own case.
    "c13.spec-cap-gone": [
        (
            "SPEC 5.1's sentence is reworded away",
            lambda r: edit(
                r,
                "agent-passport/SPEC.md",
                "Maximum chain\ndepth is 32 entries.",
                "The chain does not go on for ever.",
            ),
        ),
        (
            "the 5.1 heading is gone, so the sentence has no section",
            lambda r: edit(
                r, "agent-passport/SPEC.md", "### 5.1 Cycle safety (normative)", "### Cycle safety"
            ),
        ),
        (
            "5.1 states the cap twice",
            lambda r: edit(
                r,
                "agent-passport/SPEC.md",
                "Maximum chain\ndepth is 32 entries.",
                "Maximum chain\ndepth is 32 entries. Maximum chain depth is 31 entries.",
            ),
        ),
        ("the SPEC is gone", lambda r: drop(r, "agent-passport/SPEC.md")),
    ],
    "c13.spec-unit-unknown": [
        (
            "5.1 starts counting hops instead of entries",
            lambda r: edit(
                r,
                "agent-passport/SPEC.md",
                "Maximum chain\ndepth is 32 entries.",
                "Maximum chain\ndepth is 32 hops.",
            ),
        )
    ],
    "c13.schema-cap-differs": [
        (
            "a vendored copy bounds the chain one lower",
            lambda r: edit(
                r,
                "verdryx/tests/fixtures/agent-event.v0.2.schema.json",
                '"maxItems": 32',
                '"maxItems": 31',
            ),
        )
    ],
    "c13.schema-unbounded": [
        (
            "a consumer declares the member and bounds nothing",
            lambda r: edit(
                r,
                "engram/tests/fixtures/agent-event.v0.2.schema.json",
                ', "maxItems": 32',
                "",
            ),
        )
    ],
    "c13.no-schema-bounds": [
        (
            "no schema in the estate declares the member any more",
            lambda r: [
                edit(r, rel, '"on_behalf_of"', '"acted_for"', every=True)
                for rel in _ON_BEHALF_SCHEMAS
            ],
        )
    ],
    # A directory that is there and is not a repository. `Estate.dir_of` hands
    # it back, because the checkout exists, and then git refuses to list or
    # search it. Both halves of C13's discovery go through git, so both have to
    # say they could not look rather than report an estate with nothing in it.
    "c13.schema-search-failed": [
        (
            "a repository's .git is gone, so nothing can be searched in it",
            lambda r: shutil.rmtree(r / "mockryx" / ".git"),
        )
    ],
    "c13.source-listing-failed": [
        (
            "a repository's .git is gone, so nothing can be listed in it",
            lambda r: shutil.rmtree(r / "mockryx" / ".git"),
        )
    ],
    "c13.no-code-caps": [
        (
            "every producer's cap constant is renamed out of the anchor",
            lambda r: [
                edit(r, rel, old, new, every=True)
                for rel, old, new in (
                    ("agent-stack-go/chain/chain.go", "MaxDepth", "Ceiling"),
                    ("agent-stack-go/delegation/chain.go", "MaxDepth", "Ceiling"),
                    (
                        "agent-stack-go/delegation/chain.go",
                        "MaxActorsWithSubject",
                        "ActorCeiling",
                    ),
                    ("tokenfuse/crates/delegation/src/lib.rs", "MAX_CHAIN_ENTRIES", "CEILING"),
                    ("tokenfuse/crates/gateway/src/chainproof.rs", "MAX_CHAIN_ENTRIES", "CEILING"),
                    (
                        "tokenfuse/crates/delegation/src/lib.rs",
                        "MAX_ACTORS_WITH_SUBJECT",
                        "ACTOR_CEILING",
                    ),
                )
            ],
        )
    ],
    "c13.cap-unparsed": [
        (
            "a cap is set to something this check cannot evaluate",
            lambda r: edit(
                r,
                "tokenfuse/crates/delegation/src/lib.rs",
                "const MAX_CHAIN_ENTRIES: usize = 32;",
                "const MAX_CHAIN_ENTRIES: usize = default_cap();",
            ),
        ),
        (
            "a Rust cap alias names a crate the gateway does not depend on",
            lambda r: edit(
                r, "tokenfuse/crates/gateway/Cargo.toml",
                "tokenfuse-delegation.workspace = true", "other-crate.workspace = true",
            ),
        ),
        (
            "a Rust cap alias points through a workspace path to another crate",
            lambda r: edit(
                r, "tokenfuse/Cargo.toml",
                'path = "crates/delegation"', 'path = "crates/elsewhere"',
            ),
        ),
        (
            "a Rust cap alias points at a constant the crate does not export",
            lambda r: edit(
                r, "tokenfuse/crates/delegation/src/lib.rs",
                "pub const MAX_CHAIN_ENTRIES: usize = 32;",
                "const MAX_CHAIN_ENTRIES: usize = 32;",
            ),
        ),
        (
            "a Rust cap alias targets a crate with a nonstandard library source",
            lambda r: edit(
                r, "tokenfuse/crates/delegation/Cargo.toml",
                'version = "0.0.1"',
                'version = "0.0.1"\n[lib]\npath = "../shared.rs"',
            ),
        ),
    ],
    "c13.entry-cap-differs": [
        (
            "the record's cap drifts below the SPEC",
            lambda r: edit(r, "agent-stack-go/chain/chain.go", "MaxDepth = 32", "MaxDepth = 24"),
        )
    ],
    "c13.actor-cap-differs": [
        (
            "the actor bound is the entry bound, which is the 2026-08-27 defect",
            lambda r: edit(
                r,
                "tokenfuse/crates/delegation/src/lib.rs",
                "const MAX_ACTORS_WITH_SUBJECT: usize = MAX_CHAIN_ENTRIES - 1;",
                "const MAX_ACTORS_WITH_SUBJECT: usize = MAX_CHAIN_ENTRIES;",
            ),
        )
    ],
    "c13.actor-cap-retyped": [
        (
            "the actor bound is a second literal that happens to agree today",
            lambda r: edit(
                r,
                "agent-stack-go/delegation/chain.go",
                "const MaxActorsWithSubject = MaxDepth - 1",
                "const MaxActorsWithSubject = 31",
            ),
        )
    ],
    "c13.no-actor-cap": [
        (
            "the producer states one bound where it maps two quantities",
            lambda r: edit(
                r,
                "agent-stack-go/delegation/chain.go",
                "const MaxActorsWithSubject = MaxDepth - 1",
                "",
            ),
        )
    ],
    "c13.no-mapping-found": [
        (
            "no file under a chain or delegation path declares an `act` claim",
            lambda r: [
                edit(r, "agent-stack-go/delegation/chain.go", "type Act struct", "type Hop struct"),
                edit(r, "tokenfuse/crates/delegation/src/lib.rs", "struct Act {", "struct Hop {"),
            ],
        )
    ],
    # ---- C17
    #
    # One fixture file, `tokenfuse/.github/workflows/release.yml`, carries both
    # halves clean: a pull_request trigger scoped to its own path, and a
    # publish job guarded with `if: github.event_name != 'pull_request'`. The
    # `binaries` job has no publish step, which is what proves the baseline is
    # green because nothing flags it, not because nothing was checked.
    "c17.no-pull-request-for-self": [
        (
            # The shape ten repositories actually have today: no escape hatch
            # at all, so the file is first exercised by the tag that cuts it.
            "the pull_request trigger is removed entirely",
            lambda r: edit(
                r,
                "tokenfuse/.github/workflows/release.yml",
                '  pull_request:\n    paths: [".github/workflows/release.yml"]\n',
                "",
            ),
        ),
        (
            # A trigger that exists and watches the wrong file is a different
            # cause of the same failure: the workflow is still untested by any
            # pull request that changes IT.
            "the pull_request trigger's paths name a different file",
            lambda r: edit(
                r,
                "tokenfuse/.github/workflows/release.yml",
                'paths: [".github/workflows/release.yml"]',
                'paths: ["Dockerfile"]',
            ),
        ),
    ],
    "c17.publish-job-unguarded": [(
        "the publish job's if: guard is removed, and its trigger stays clean",
        lambda r: edit(
            r,
            "tokenfuse/.github/workflows/release.yml",
            "  publish:\n    if: github.event_name != 'pull_request'\n",
            "  publish:\n",
        ),
    )],
    "c17.no-subjects": [(
        # The only `v*`-tag-triggered workflow anywhere in the fixture is
        # gone, so nothing is left to hold either requirement, and a run
        # over zero subjects must refuse rather than report agreement.
        "every tag-triggered workflow in the estate is removed",
        lambda r: drop(r, "tokenfuse/.github/workflows/release.yml"),
    )],
    # ---- C30
    # Every fixture workflow with a pull_request trigger (agent-passport's ci,
    # tokenfuse's release) carries the estate's concurrency block: a new commit
    # in a PR branch cancels that PR's older run, and a run on main or a tag
    # gets a group of its own (github.run_id), so it is never cancelled and
    # never replaced while pending. tokenfuse's sign.yml runs on push alone and
    # has no block: it is the non-fault, and the green baseline proves it.
    "c30.no-concurrency": [(
        "a pull-request workflow loses its concurrency block",
        lambda r: edit(
            r,
            "agent-passport/.github/workflows/ci.yml",
            "concurrency:\n  group: ${{ github.workflow }}-${{ github.event_name == 'pull_request' && github.event.pull_request.number || github.run_id }}\n  cancel-in-progress: ${{ github.event_name == 'pull_request' }}\n",
            "",
        ),
    )],
    "c30.cancels-beyond-pr": [
        (
            # cancel-in-progress: true also cancels a run on main the moment
            # the next merge lands, which is the after-merge check lost.
            "cancel-in-progress is true for every event",
            lambda r: edit(
                r,
                "tokenfuse/.github/workflows/release.yml",
                "  cancel-in-progress: ${{ github.event_name == 'pull_request' }}\n",
                "  cancel-in-progress: true\n",
            ),
        ),
        (
            "cancel-in-progress is missing, so nothing is cancelled at all",
            lambda r: edit(
                r,
                "tokenfuse/.github/workflows/release.yml",
                "  cancel-in-progress: ${{ github.event_name == 'pull_request' }}\n",
                "",
            ),
        ),
    ],
    "c30.group-shared-off-pr": [(
        # A group keyed on the ref alone puts every run on main in one group,
        # and GitHub replaces a pending run in a group with the newer one even
        # when cancel-in-progress is false: a merge's check silently skipped.
        "the group is keyed on github.ref, so runs on main share one group",
        lambda r: edit(
            r,
            "agent-passport/.github/workflows/ci.yml",
            "  group: ${{ github.workflow }}-${{ github.event_name == 'pull_request' && github.event.pull_request.number || github.run_id }}\n",
            "  group: ${{ github.workflow }}-${{ github.ref }}\n",
        ),
    )],
    "c30.no-subjects": [(
        "no workflow anywhere runs on a pull request",
        lambda r: (
            drop(r, "agent-passport/.github/workflows/ci.yml"),
            drop(r, "tokenfuse/.github/workflows/release.yml"),
        ),
    )],
    # ---- C26
    "c26.legacy-flag-missing": [
        (
            # `@decided 2026-10-19`: the legacy bundle format is the one the
            # verifier reads. Dropping the first flag leaves the image signed
            # in the format nothing admits, and the sign step still succeeds.
            "a sign line drops --new-bundle-format=false",
            lambda r: edit(
                r,
                "tokenfuse/.github/workflows/sign.yml",
                "cosign sign --yes --new-bundle-format=false \\\n",
                "cosign sign --yes \\\n",
            ),
        ),
        (
            "a sign line drops --use-signing-config=false",
            lambda r: edit(
                r,
                "tokenfuse/.github/workflows/sign.yml",
                '--use-signing-config=false "$IMAGE"',
                '"$IMAGE"',
            ),
        ),
        (
            # pflag booleans: the space form sets the flag to TRUE and passes
            # "false" as an argument, so it signs in the format C26 refuses.
            "a sign line passes --new-bundle-format as a space-separated false",
            lambda r: edit(
                r,
                "tokenfuse/.github/workflows/sign.yml",
                "--new-bundle-format=false",
                "--new-bundle-format false",
            ),
        ),
        (
            "a sign line sets --new-bundle-format=true",
            lambda r: edit(
                r,
                "tokenfuse/.github/workflows/sign.yml",
                "--new-bundle-format=false",
                "--new-bundle-format=true",
            ),
        ),
    ],
    "c26.no-subjects": [(
        # The only workflow that signs an image in the fixture is gone, so the
        # gate has nothing to judge and must say it measured nothing.
        "no workflow in the estate signs an image",
        lambda r: drop(r, "tokenfuse/.github/workflows/sign.yml"),
    )],
    # ---- C27
    "c27.block-differs": [
        (
            # The defect that started this: a rule of one stack reaching further
            # than the same rule of the other.
            "stack-k8s narrows the floor to ids with a scheme",
            lambda r: edit(r, "stack-k8s/lib/tool-hold.sh", """'  target: "*"'""", """'  target: "agent://*"'"""),
        ),
        (
            "stack-single grants a tool stack-k8s does not",
            lambda r: edit(r, "stack-single/install.sh", "'  grant_tool: [ask]'", "'  grant_tool: [ask, list_questions]'"),
        ),
        (
            "one stack carries a seed the other has not",
            lambda r: edit(r, "stack-single/install.sh", "    '- name: grant-install-check' \\\n", "    '- name: grant-extra' \\\n    '- name: grant-install-check' \\\n"),
        ),
        (
            # A comparison that stopped at the shorter body would call this equal.
            "one body ends a line early",
            lambda r: edit(r, "stack-k8s/lib/tool-hold.sh", "  printf '%s\\n' '# tool-hold: end'\n", ""),
        ),
        (
            # The same lines under another condition are not the same rule.
            "the condition around the web grant differs",
            lambda r: edit(r, "stack-k8s/lib/tool-hold.sh", "if tool_hold_web_wanted; then", "if tool_hold_web_wanted && false; then"),
        ),
        (
            "two lines swap places",
            lambda r: edit(
                r,
                "stack-k8s/lib/tool-hold.sh",
                "    '  require_identity_source: [client-key]' \\\n    '  deny_if_chain_unproven: true'\n",
                "    '  deny_if_chain_unproven: true' \\\n    '  require_identity_source: [client-key]'\n",
            ),
        ),
    ],
    "c27.sources-differ": [(
        # Two identical bodies, and one renders a grant a static key can reach.
        "stack-k8s prints an identity list stack-single cannot",
        lambda r: edit(r, "stack-k8s/lib/tool-hold.sh", "*) printf 'agent-token, none' ;;", "*) printf 'agent-token, client-key, none' ;;"),
    )],
    "c27.no-floor": [(
        "both stacks agree on a floor that holds nothing",
        lambda r: (
            edit(r, "stack-single/install.sh", "'  when_no_grant: hold'", "'  when_no_grant: allow'"),
            edit(r, "stack-k8s/lib/tool-hold.sh", "'  when_no_grant: hold'", "'  when_no_grant: allow'"),
        ),
    )],
    "c27.no-preview": [(
        # Both bodies agree, so nothing else sees it.
        "both stacks drop the argument preview from the floor",
        lambda r: (
            edit(r, "stack-single/install.sh", "'  require_preview: true'", "'  require_preview: false'"),
            edit(r, "stack-k8s/lib/tool-hold.sh", "'  require_preview: true'", "'  require_preview: false'"),
        ),
    ), (
        "both stacks ask for the preview on a condition of their own",
        lambda r: (
            edit(r, "stack-single/install.sh", "if tool_hold_preview_wanted;", "if false;"),
            edit(r, "stack-k8s/lib/tool-hold.sh", "if tool_hold_preview_wanted;", "if false;"),
        ),
    )],
    "c27.marker-missing": [(
        "a stack rewords the line it renders and removes by",
        lambda r: edit(r, "stack-k8s/lib/tool-hold.sh", "# tool-hold: begin (managed by", "# tool hold begins here (managed by"),
    )],
    "c27.anchor-missing": [
        (
            "the function is renamed in stack-k8s",
            lambda r: edit(r, "stack-k8s/lib/tool-hold.sh", "tool_hold_block() {", "tool_hold_body() {"),
        ),
        (
            "the sources function is renamed in stack-single",
            lambda r: edit(r, "stack-single/install.sh", "tool_hold_sources() {", "tool_hold_doors() {"),
        ),
        (
            # Two empty lists read as agreement.
            "the sources function stops printing with printf",
            lambda r: edit(r, "stack-k8s/lib/tool-hold.sh", "printf 'agent-token,", "echo 'agent-token,", every=True),
        ),
    ],
    "c27.file-missing": [
        (
            "stack-k8s loses lib/tool-hold.sh",
            lambda r: drop(r, "stack-k8s/lib/tool-hold.sh"),
        ),
        (
            "stack-single loses install.sh",
            lambda r: drop(r, "stack-single/install.sh"),
        ),
    ],
    # ---- C33
    "c33.differs-from-commit": [
        ("verdryx's copy says another figure, its SOURCE hash with it",
         lambda r: _changed_copy(r, "verdryx", "expected.json", "x")),
        # A comparison of stripped or parsed text would pass this one.
        ("costcrew's export gains one trailing newline",
         lambda r: _changed_copy(r, "costcrew", "export-default.csv", "\n")),
    ],
    "c33.behind-release": [
        ("tokenfuse releases a changed fixture and no copy follows",
         lambda r: _release_changed(r, "v0.39.0")),
        # Sorted as text, v0.100.0 comes before v0.38.0 and nothing would fire.
        ("the newest release is not the last one by name",
         lambda r: _release_changed(r, "v0.100.0")),
    ],
    "c33.hash-differs": [(
        "verdryx's SOURCE states a hash its own file does not have",
        lambda r: edit(r, "verdryx/tests/parity/SOURCE", fixture._sha(fixture.OUTCOME_FILES["calls.parquet"]), "0" * 64),
    )],
    "c33.unlisted": [(
        "costcrew's SOURCE stops naming one of its copies",
        lambda r: edit(
            r, "costcrew/" + _SOURCES["costcrew"],
            fixture._sha(fixture.OUTCOME_FILES["export-default.csv"]) + "  export-default.csv\n", ""),
    )],
    "c33.source-unreadable": [
        ("verdryx's SOURCE names no commit",
         lambda r: _source_commit_line(r, "verdryx", "")),
        ("costcrew's SOURCE names a short commit",
         lambda r: _source_commit_line(r, "costcrew", "commit: abc1234")),
        ("a hash line has one character too few",
         lambda r: edit(r, "verdryx/tests/parity/SOURCE", "sha256: ", "sha256: q")),
        ("SOURCE names another repository",
         lambda r: edit(r, "verdryx/tests/parity/SOURCE", "TAIPANBOX/tokenfuse", "TAIPANBOX/wardryx")),
        ("SOURCE names another directory",
         lambda r: edit(r, "costcrew/" + _SOURCES["costcrew"], "path: contracts/fixtures/outcomes", "path: contracts/fixtures/other")),
    ],
    "c33.commit-unknown": [(
        "SOURCE names a commit tokenfuse does not have",
        lambda r: _source_commit_line(r, "verdryx", "commit: " + "0" * 40),
    )],
    "c33.not-published": [
        ("SOURCE lists a file tokenfuse never published",
         lambda r: [
             plant(r, "verdryx/tests/parity/extra.csv", "a\n"),
             edit(r, "verdryx/tests/parity/SOURCE", "path: contracts/fixtures/outcomes\n",
                  "path: contracts/fixtures/outcomes\nsha256: " + fixture._sha("a\n") + "  extra.csv\n"),
         ]),
        ("the latest release no longer publishes a copied file",
         lambda r: [drop(r, "tokenfuse/contracts/fixtures/outcomes/calls.parquet"),
                    _release(r, "tokenfuse", "v0.39.0")]),
    ],
    "c33.file-missing": [
        ("verdryx loses a copied file", lambda r: drop(r, "verdryx/tests/parity/expected.json")),
        ("costcrew loses SOURCE", lambda r: drop(r, "costcrew/" + _SOURCES["costcrew"])),
    ],
    "c33.no-release": [(
        "tokenfuse has no release tag",
        lambda r: git(r / "tokenfuse", "tag", "-d", "v0.38.0"),
    )],
    # ---- C32
    "c32.signer-differs": [
        (
            "stack-single names another repository in one row",
            lambda r: edit(r, "stack-single/install.sh", "tokenfuse tokenfuse release.yml", "tokenfuse wardryx release.yml"),
        ),
        (
            "stack-k8s names another workflow in one row",
            lambda r: edit(r, "stack-k8s/policy/image-policy.yaml", "tunnel-images\\.yml", "release\\.yml"),
        ),
        (
            "an exact identity names another repository",
            lambda r: edit(r, "stack-k8s/policy/image-policy.yaml", "TAIPANBOX/wardryx/.github", "TAIPANBOX/idryx/.github"),
        ),
        (
            "stack-single composes every identity in another account",
            lambda r: edit(r, "stack-single/install.sh", "/TAIPANBOX/%s/", "/elsewhere/%s/"),
        ),
        (
            # Either identity admits, so a second one widens who may sign.
            "stack-k8s adds a second signer to one image",
            lambda r: edit(
                r,
                "stack-k8s/policy/image-policy.yaml",
                "            subject: \"https://github.com/TAIPANBOX/wardryx/",
                "            subject: \"https://github.com/TAIPANBOX/idryx/.github/workflows/release.yml@refs/tags/v1\"\n          - issuer: https://token.actions.githubusercontent.com\n            subject: \"https://github.com/TAIPANBOX/wardryx/",
            ),
        ),
    ],
    "c32.unreadable": [
        (
            "a stack-single row loses its workflow",
            lambda r: edit(r, "stack-single/install.sh", "wardryx wardryx release.yml", "wardryx wardryx"),
        ),
        (
            "stack-single lists one image twice with two signers",
            lambda r: edit(r, "stack-single/install.sh", "wardryx wardryx release.yml", "wardryx wardryx release.yml\nwardryx idryx release.yml"),
        ),
        (
            "an identity accepts any repository",
            lambda r: edit(r, "stack-k8s/policy/image-policy.yaml", "TAIPANBOX/tokenfuse/", "TAIPANBOX/.*/"),
        ),
        (
            "an identity takes an alternative",
            lambda r: edit(r, "stack-k8s/policy/image-policy.yaml", "[A-Za-z0-9._+-]*$'", "[A-Za-z0-9._+-]*$|.*'"),
        ),
        (
            "an identity has no subject",
            lambda r: edit(r, "stack-k8s/policy/image-policy.yaml", "            subject: \"https", "            url: \"https"),
        ),
        (
            "a glob covers every image",
            lambda r: edit(r, "stack-k8s/policy/image-policy.yaml", "ghcr.io/taipanbox/qryx@sha256:*", "ghcr.io/taipanbox/**"),
        ),
        (
            "an image of ours is admitted without a signature",
            lambda r: edit(r, "stack-k8s/policy/image-policy.yaml", "index.docker.io/library/postgres@sha256:a0aa83bb", "ghcr.io/taipanbox/qryx@sha256:*"),
        ),
    ],
    "c32.anchor-missing": [
        (
            "the table is renamed in stack-single",
            lambda r: edit(r, "stack-single/install.sh", "IMAGE_SIGNERS='", "SIGNERS='"),
        ),
        (
            "the function that reads the table is renamed",
            lambda r: edit(r, "stack-single/install.sh", "image_signer_for() {", "signer_of() {"),
        ),
    ],
    "c32.table-empty": [
        (
            "stack-single's table is emptied",
            lambda r: edit(
                r,
                "stack-single/install.sh",
                "wardryx wardryx release.yml\ntokenfuse tokenfuse release.yml\nstack-wg stack-k8s tunnel-images.yml\nagent-conform agent-stack-go release.yml\n",
                "",
            ),
        ),
        (
            "stack-k8s's policy file holds no policy",
            lambda r: (r / "stack-k8s/policy/image-policy.yaml").write_text("# nothing\n", encoding="utf-8"),
        ),
    ],
    "c32.no-common": [(
        "the two tables share no image name",
        lambda r: edit(r, "stack-k8s/policy/image-policy.yaml", "ghcr.io/taipanbox/", "ghcr.io/taipanbox/other-", every=True),
    )],
    "c32.file-missing": [
        (
            "stack-k8s loses policy/image-policy.yaml",
            lambda r: drop(r, "stack-k8s/policy/image-policy.yaml"),
        ),
        (
            "stack-single loses install.sh",
            lambda r: drop(r, "stack-single/install.sh"),
        ),
    ],
    # ---- C31
    "c31.not-allowed": [
        (
            "stack-k8s marks a fifth key shared",
            lambda r: edit(r, "stack-k8s/lib/identity-mint.sh", '{"key_id":"broker-caller","unit":"broker","agents"', '{"key_id":"broker-caller","unit":"broker","shared":true,"agents"'),
        ),
        (
            "stack-single's felyx names two agents, so it becomes shared",
            lambda r: edit(r, "stack-single/install.sh", '"agent://$MINT_DOMAIN/genaryx/felyx")', '"agent://$MINT_DOMAIN/genaryx/felyx" "agent://$MINT_DOMAIN/genaryx/other")'),
        ),
    ],
    "c31.too-wide": [
        (
            "the costcrew key grows to every agent of the domain",
            lambda r: edit(r, "stack-k8s/lib/identity-mint.sh", '"agent://%s/costcrew/*"', '"agent://%s/*"'),
        ),
        (
            "the drills' key names every agent",
            lambda r: edit(r, "stack-k8s/lib/identity-mint.sh", '"shared":true,"agents":["agent://mockryx.local/*"]', '"shared":true,"agents":["agent://*"]'),
        ),
        (
            "stack-single's costcrew names a wildcard domain",
            lambda r: edit(r, "stack-single/install.sh", '"agent://$MINT_DOMAIN/costcrew/*"', '"agent://*/costcrew/*"'),
        ),
        (
            "stack-single's drills-broker reaches a domain it may not",
            lambda r: edit(r, "stack-single/install.sh", "agent://ungranted.invalid/rehearsal/no-grant", "agent://prod.example/agents/ops"),
        ),
    ],
    "c31.allow-list-wider": [
        (
            "stack-k8s allows a fifth shared id",
            lambda r: edit(r, "stack-k8s/lib/identity-mint.sh", 'IDM_SHARED_IDS="drills drills-broker broker costcrew"', 'IDM_SHARED_IDS="drills drills-broker broker costcrew agents"'),
        ),
        (
            "stack-single's gate allows a fifth shared id",
            lambda r: edit(r, "stack-single/scripts/a-key-speaks-for-one-agent.sh", '"costcrew"}', '"costcrew", "agents"}'),
        ),
    ],
    "c31.unmarked-many": [(
        "a cluster key names two agents and says nothing of shared",
        lambda r: edit(r, "stack-k8s/lib/identity-mint.sh", '{"key_id":"felyx","unit":"console","agents":["agent://%s/genaryx/felyx"]}', '{"key_id":"felyx","unit":"console","agents":["agent://%s/genaryx/felyx","agent://%s/genaryx/b"]}'),
    )],
    "c31.anchor-missing": [
        (
            "stack-k8s loses its allow-list",
            lambda r: edit(r, "stack-k8s/lib/identity-mint.sh", "IDM_SHARED_IDS=", "IDM_SHARED_LIST="),
        ),
        (
            "stack-single loses the drills-broker list",
            lambda r: edit(r, "stack-single/install.sh", "MINT_DRILLS_BROKER_AGENTS=", "MINT_DRILLS_BROKER_LIST="),
        ),
        (
            "stack-single's gate loses SHARED_OK",
            lambda r: edit(r, "stack-single/scripts/a-key-speaks-for-one-agent.sh", "SHARED_OK =", "SHARED_SET ="),
        ),
    ],
    "c31.file-missing": [
        (
            "stack-k8s loses lib/identity-mint.sh",
            lambda r: drop(r, "stack-k8s/lib/identity-mint.sh"),
        ),
        (
            "stack-single's gate is gone",
            lambda r: drop(r, "stack-single/scripts/a-key-speaks-for-one-agent.sh"),
        ),
    ],
    # ---- C28
    # The section a README kept to list what was not proven, planted into a
    # public fixture repository's README. The fixture's lower-case protocol
    # wording ("a chain that is not proven") is the non-fault and stays green.
    "c28.gap-framing": [
        (
            "a public README grows a NOT PROVEN section",
            lambda r: edit(r, "catalog/README.md", "# catalog\n", "# catalog\n\n## NOT PROVEN\n\n- a run on a real cluster\n"),
        ),
        (
            "a public README says a run has not been run, in prose",
            lambda r: edit(r, "catalog/README.md", "# catalog\n", "# catalog\n\nThe failover has not been run on a cluster.\n"),
        ),
    ],
    "c28.no-subjects": [(
        "no repository records a public GitHub remote",
        lambda r: registry_no_public_remotes(r),
    )],
    # ---- C29
    # The mutations edit the case's own copy of the baseline and of the record,
    # which is how a real change reaches this gate: somebody regenerates a
    # baseline file or edits the lifetimes. The five fixture repositories that
    # carry something are the non-faults, and the green baseline proves each.
    "c29.no-baseline": [(
        "the baseline directory is gone",
        lambda r: shutil.rmtree(r / "_cbom-baseline"),
    )],
    "c29.baseline-missing": [(
        "one repository has no baseline file",
        lambda r: drop(r, "_cbom-baseline/catalog.json"),
    )],
    "c29.baseline-unreadable": [(
        "a baseline file does not parse",
        lambda r: (r / "_cbom-baseline" / "catalog.json").write_text("{not json"),
    )],
    "c29.lifetimes-unreadable": [(
        "the lifetime record does not parse, so no signature can be given a lifetime",
        lambda r: (r / "_cbom-lifetimes.json").write_text("{not json"),
    )],
    "c29.unclassified-signature": [
        (
            "a baseline gains a classical signature the record knows nothing about",
            lambda r: cbom_add(r, "catalog", "Ed25519", "signature", "quantum-vulnerable"),
        ),
        (
            "a recorded lifetime is not one of the classes",
            lambda r: lifetimes_edit(r, lambda d: d["signatures"]["catalog"]["ECDSA"].update(lifetime="forever")),
        ),
    ],
    # The case the whole gate exists for: a long-lived P-256-only signing key,
    # planted in a repository that had none. Recorded long-lived, no debt, no
    # post-quantum signature beside it.
    "c29.long-lived-classical-only": [
        (
            "a long-lived P-256-only signing key is planted in wardryx",
            lambda r: (
                cbom_add(r, "wardryx", "ECDSA", "signature", "quantum-vulnerable"),
                lifetimes_edit(r, lambda d: d["signatures"]["wardryx"].update(
                    ECDSA={"lifetime": "long-lived", "role": "planted", "curve": "P-256"})),
            ),
        ),
        (
            "a recorded debt is removed, so a known long-lived key is now unexplained",
            lambda r: lifetimes_edit(r, lambda d: d["signatures"]["tokenfuse"]["ECDSA"].pop("debt")),
        ),
        (
            "the ML-DSA beside a long-lived key is a reserved identifier and the record says unused",
            lambda r: lifetimes_edit(r, lambda d: d["signatures"]["genaryx"]["ECDSA"].update(pq_signature_in_use=False)),
        ),
    ],
    "c29.stale-rule": [(
        "the baseline no longer holds the RSA the record gives a lifetime",
        lambda r: cbom_remove(r, "wardryx", "RSA"),
    )],
    "c29.debt-paid": [(
        "tokenfuse gains an ML-DSA-87 beside its ES256 key and the debt is still recorded",
        lambda r: cbom_add(r, "tokenfuse", "ML-DSA-87", "signature", "none"),
    )],
    "c29.post-quantum-removed": [
        (
            "trailryx loses the ML-KEM its record requires",
            lambda r: cbom_remove(r, "trailryx", "ML-KEM-768"),
        ),
        (
            "genaryx loses the ML-DSA its record requires",
            lambda r: cbom_remove(r, "genaryx", "ML-DSA-87"),
        ),
    ],
    "c29.cnsa-family-grade": [
        (
            "the baseline grades ML-KEM-768 compliant, as qryx did before parameter-set grading",
            lambda r: cnsa_status(r, "trailryx", "ML-KEM-768", "compliant"),
        ),
        (
            "the baseline grades a bare ML-DSA compliant",
            lambda r: cnsa_add(r, "trailryx", "ML-DSA", "compliant"),
        ),
    ],
    # ---- C18
    "c18.expectations-unreadable": [(
        "the pending list cannot be read, so nothing may be called pending",
        lambda r: (r / "_architecture-expectations.json").write_text("{not json"),
    )],
    "c18.no-files": [(
        "the architecture record has no service file at all",
        lambda r: [drop(r, f"architecture/services/{n}.md") for n in fixture.ESTATE
                   if n != "architecture" and n not in fixture.PENDING],
    )],
    "c18.file-missing": [(
        "a service with no file and no pending entry",
        lambda r: drop(r, "architecture/services/wardryx.md"),
    )],
    "c18.stale-pending": [(
        "a file exists for a service still recorded as pending",
        lambda r: plant(r, "architecture/services/mockryx.md",
                        fixture.SERVICE_FILE.format(name="mockryx", sha=fixture._head(r, "mockryx"))),
    )],
    "c18.frontmatter": [(
        "the file lost its verified_at",
        lambda r: edit(r, "architecture/services/wardryx.md", "verified_at: ", "checked_at: "),
    )],
    "c18.verified-at-unknown": [(
        "verified_at names a commit the repository never had",
        lambda r: edit(r, "architecture/services/wardryx.md",
                       fixture._head(r, "wardryx"), "f" * 40),
    )],
    "c18.verified-at-unreachable": [(
        "verified_at is a commit on a side branch, not on main",
        lambda r: _side_branch_sha(r, "wardryx") and None,
    )],
    "c18.stale": [(
        "a code commit landed on main after verified_at",
        lambda r: _commit_code(r, "wardryx", "internal/new.go", "package internal\n"),
    )],
    "c18.dangling-gate": [
        (
            "the asterisk-form gate marker cites a script the repository does not have",
            lambda r: edit(
                r,
                "architecture/services/wardryx.md",
                "*(gate: `scripts/present.sh`)*",
                "*(gate: `scripts/not-there.sh`)*",
            ),
        ),
        (
            # trailryx's own form: a plain "(gate: ...)" with no asterisks.
            # Targeted by "the plain form." rather than the bare marker text,
            # or this replace would hit the asterisk-wrapped line above
            # first: "(gate: `scripts/present.sh`)" is also a substring of
            # "*(gate: `scripts/present.sh`)*".
            "the plain-parens gate marker cites a script the repository does not have",
            lambda r: edit(
                r,
                "architecture/services/wardryx.md",
                "the plain form. (gate: `scripts/present.sh`)",
                "the plain form. (gate: `scripts/not-there.sh`)",
            ),
        ),
        (
            # costcrew/idryx/tokenfuse's own form: a table cell.
            "the table-cell gate marker cites a script the repository does not have",
            lambda r: edit(
                r,
                "architecture/services/wardryx.md",
                "the table form | gate: `scripts/present.sh` |",
                "the table form | gate: `scripts/not-there.sh` |",
            ),
        ),
        (
            # stack-single.md's own form: "gate:" ends one line, the script
            # sits on the next, indented, line. Targeted at the closing
            # backtick, not the opening one, or this replace would hit the
            # asterisk form above first: both lines carry the literal text
            # "`scripts/present.sh`)*".
            "the wrapped asterisk-form gate marker cites a script the repository does not have",
            lambda r: edit(
                r,
                "architecture/services/wardryx.md",
                "   `scripts/present.sh`)*\n\n| # | Invariant",
                "   `scripts/not-there.sh`)*\n\n| # | Invariant",
            ),
        ),
    ],
    "c18.no-gates-section": [(
        "the file has no ## 8. Invariants and gates heading at all",
        lambda r: edit(
            r,
            "architecture/services/wardryx.md",
            "## 8. Invariants and gates\n\n"
            "1. A fixture rule, the asterisk form. *(gate: `scripts/present.sh`)*\n"
            "2. A fixture rule, the plain form. (gate: `scripts/present.sh`)\n"
            "3. A fixture rule, the wrapped asterisk form, gate on one line and the\n"
            "   script on the next, indented, line. *(gate:\n"
            "   `scripts/present.sh`)*\n\n"
            "| # | Invariant | Held by |\n"
            "|---|---|---|\n"
            "| 4 | A fixture rule, the table form | gate: `scripts/present.sh` |\n\n",
            "",
        ),
    )],
    # ---- C23
    "c23.price-differs": [
        (
            # The 2026-10-13 finding itself: the book's Sonnet 5.5 cache read at
            # 0.20 where the page says 0.10.
            "the gateway's book carries Sonnet 5.5's cache read at twice the page's",
            lambda r: edit(r, TF_ART, '"model": "claude-sonnet-5-5", "input_per_mtok_microusd": 2000000, "output_per_mtok_microusd": 10000000, "cache_read_per_mtok_microusd": 100000',
                           '"model": "claude-sonnet-5-5", "input_per_mtok_microusd": 2000000, "output_per_mtok_microusd": 10000000, "cache_read_per_mtok_microusd": 200000'),
        ),
        (
            # Half a percent is the tolerance; one percent is a price, not a
            # rounding, and must be red.
            "a price one percent off",
            lambda r: edit(r, TF_ART, '"cache_read_per_mtok_microusd": 100000,', '"cache_read_per_mtok_microusd": 101000,'),
        ),
        (
            "the vendor raises a price and the table stays where it was",
            lambda r: edit(r, f"{PRICE_DIR}/anthropic.html", "<td>$10 / MTok</td><td>$2.50 / MTok</td>", "<td>$12 / MTok</td><td>$2.50 / MTok</td>"),
        ),
        (
            # An id that NAMES a regional endpoint is held to the regional
            # price, so a profile priced at list is under-charging by ten percent.
            "a regional Bedrock profile priced at the global list price",
            lambda r: edit(r, TF_ART,
                           '"model": "us.anthropic.claude-sonnet-5-5", "input_per_mtok_microusd": 2200000, "output_per_mtok_microusd": 11000000, "cache_read_per_mtok_microusd": 110000, "cache_write_per_mtok_microusd": 2750000, "cache_write_1h_per_mtok_microusd": 4400000',
                           '"model": "us.anthropic.claude-sonnet-5-5", "input_per_mtok_microusd": 2000000, "output_per_mtok_microusd": 10000000, "cache_read_per_mtok_microusd": 100000, "cache_write_per_mtok_microusd": 2500000, "cache_write_1h_per_mtok_microusd": 4000000'),
        ),
        (
            # An id that names no endpoint may equal either price, but every
            # component from the SAME one: this check ANDs, so it gets a case.
            "an id naming no endpoint, its input at the global price and the rest at the regional one",
            lambda r: edit(r, TF_ART, '"model": "anthropic.claude-sonnet-5-5", "input_per_mtok_microusd": 2200000',
                           '"model": "anthropic.claude-sonnet-5-5", "input_per_mtok_microusd": 2000000'),
        ),
        (
            "a row taking its input from one prompt-length tier and its output from the other",
            lambda r: edit(r, TF_ART, '"model": "claude-haiku-5-5", "input_per_mtok_microusd": 100000, "output_per_mtok_microusd": 500000',
                           '"model": "claude-haiku-5-5", "input_per_mtok_microusd": 100000, "output_per_mtok_microusd": 2500000'),
        ),
        (
            # The day a dated price takes effect, a row with no step of its
            # own for it is wrong.
            "a dated price change has taken effect and the row kept the old price",
            lambda r: [
                edit(r, f"{PRICE_DIR}/vertex.html", "through December 31, 2026", "through October 1, 2026", every=True),
                edit(r, f"{PRICE_DIR}/vertex.html", "Starting January 1, 2027", "Starting October 2, 2026"),
            ],
        ),
        (
            # costcrew's 2026-10-13 shape: Sonnet 5 at 3 / 15 against 2 / 10.
            "costcrew's own table disagrees with the vendor",
            lambda r: edit(r, "costcrew/internal/engines/prices.go", "InPerM: 2.00, OutPerM: 10.00", "InPerM: 3.00, OutPerM: 15.00"),
        ),
        (
            # A row billed through OpenRouter is the price of the provider that
            # served the call: no provider charging it is a disagreement.
            "no OpenRouter provider charges the row's price",
            lambda r: edit(r, f"{PRICE_DIR}/openrouter-endpoints/moonshotai/kimi-k2.json", '"prompt": "0.00000057"', '"prompt": "0.0000006"'),
        ),
        (
            # The match is per provider, every component from the same one: a
            # row whose input one provider charges and whose output another does
            # is a price nobody charges.
            "a row matching one provider's input and another provider's output",
            lambda r: [
                edit(r, f"{PRICE_DIR}/openrouter-endpoints/moonshotai/kimi-k2.json", '"completion": "0.0000023"', '"completion": "0.0000024"'),
                edit(r, f"{PRICE_DIR}/openrouter-endpoints/moonshotai/kimi-k2.json", '"completion": "0.0000025"', '"completion": "0.0000023"'),
            ],
        ),
        (
            "the mirror carries a price the vendor does not",
            lambda r: edit(r, "verdryx/verdryx/pricing.py", "ModelPrice(0.10, 0.50, 0.01, 0.125)", "ModelPrice(0.10, 0.50, 0.02, 0.125)"),
        ),
        (
            # The exception is what made the row green; without it the dated
            # price ahead of its date is a disagreement like any other.
            "a row at a dated price ahead of its date with its exception removed",
            lambda r: price_exceptions(r, lambda e: e.pop("price-differs:tokenfuse:google/gemini-3.7-flash")),
        ),
        (
            "a long-prompt tier's price differs from the vendor's",
            lambda r: edit(r, TF_ART, '"above_prompt_tokens": 100000, "input_per_mtok_microusd": 500000', '"above_prompt_tokens": 100000, "input_per_mtok_microusd": 600000'),
        ),
        (
            "a long-prompt tier starts at another threshold than the vendor's",
            lambda r: edit(r, TF_ART, '"above_prompt_tokens": 100000', '"above_prompt_tokens": 200000'),
        ),
        (
            # A book that can carry a tier and carries none bills every long
            # prompt of that model at the base rate.
            "a table that carries tiers has none for a model the vendor prices by prompt length",
            lambda r: edit(r, TF_ART, '      { "model": "claude-haiku-5-5", "above_prompt_tokens": 100000, "input_per_mtok_microusd": 500000, "output_per_mtok_microusd": 2500000, "cache_read_per_mtok_microusd": 50000, "cache_write_per_mtok_microusd": 625000, "cache_write_1h_per_mtok_microusd": 1000000 },\n', ""),
        ),
        (
            "a tier for a model the vendor prices at one rate",
            lambda r: edit(r, TF_ART, '    "long_context": [\n', '    "long_context": [\n      { "model": "claude-sonnet-5-5", "above_prompt_tokens": 200000, "input_per_mtok_microusd": 4000000, "output_per_mtok_microusd": 15000000, "cache_read_per_mtok_microusd": 400000, "cache_write_per_mtok_microusd": 5000000 },\n'),
        ),
        (
            # In a table that carries tiers the base row must be the base price:
            # "either tier" is only for a flat table.
            "a base row at the long-prompt price in a table that carries tiers",
            lambda r: edit(r, TF_ART,
                           '"model": "claude-haiku-5-5", "input_per_mtok_microusd": 100000, "output_per_mtok_microusd": 500000, "cache_read_per_mtok_microusd": 10000, "cache_write_per_mtok_microusd": 125000, "cache_write_1h_per_mtok_microusd": 200000',
                           '"model": "claude-haiku-5-5", "input_per_mtok_microusd": 500000, "output_per_mtok_microusd": 2500000, "cache_read_per_mtok_microusd": 50000, "cache_write_per_mtok_microusd": 625000, "cache_write_1h_per_mtok_microusd": 1000000'),
        ),
        # Dated prices: a row is compared at the price its own schedule gives it
        # on the day. Each case below is red only where the day is read right.
        (
            # Red only if the step is applied: the base price agrees.
            "a step in effect carries a price the vendor does not",
            lambda r: tf_step(r, "google/gemini-3.8-flash", "2026-10-01", 990_000),
        ),
        (
            # Applied a day late, the base price would agree.
            "a step taking effect today carries a price the vendor does not",
            lambda r: tf_step(r, "google/gemini-3.8-flash", fixture.PRICE_TODAY, 990_000),
        ),
        (
            # The row is wrong today and its step, right, begins tomorrow.
            # Applied a day early, the step would hide the wrong row.
            "a wrong row whose right price is dated tomorrow",
            lambda r: [
                edit(r, TF_ART,
                     '"model": "google/gemini-3.8-flash", "input_per_mtok_microusd": 825000',
                     '"model": "google/gemini-3.8-flash", "input_per_mtok_microusd": 990000'),
                tf_step(r, "google/gemini-3.8-flash", "2026-10-14", 825_000),
            ],
        ),
        (
            # Red only if the reroute is read: the mirror then bills the row as
            # another model, whose cache read is twice the row's.
            "the mirror reroutes a row to a model at another price",
            lambda r: edit(r, "verdryx/verdryx/pricing.py", "        return book\n",
                           '        book.with_reroute("claude-sonnet-5-5", None, "gpt-6-sol")\n        return book\n'),
        ),
        (
            "the mirror's step in effect carries a price the vendor does not",
            lambda r: edit(r, "verdryx/verdryx/pricing.py", "PriceStep(date(2027, 1, 1), flash_standard)",
                           "PriceStep(date(2026, 10, 1), flash_standard)"),
        ),
        (
            # A cache write Vertex prices from a date is judged from that date,
            # on an id that names Vertex.
            "a step's cache-write price differs from the one Vertex dates",
            lambda r: gemini_4_neon(r, write=3_300_000),
        ),
        # served-by: a row the vendor reroutes to another model is held to that
        # model's row in the same table, every component and every tier.
        (
            "a rerouted row that no longer equals its replacement row",
            lambda r: edit(r, TF_ART, '"model": "gemini-2.5-pro", "input_per_mtok_microusd": 1650000', '"model": "gemini-2.5-pro", "input_per_mtok_microusd": 1700000'),
        ),
        (
            "the mirror's rerouted row no longer equals its replacement row",
            lambda r: edit(r, "verdryx/verdryx/pricing.py", '.with_price("gemini-2.5-pro", ModelPrice(1.65, 8.25, 0.165, 1.65))', '.with_price("gemini-2.5-pro", ModelPrice(1.65, 8.25, 0.165, 1.70))'),
        ),
        (
            # The tier is the page's own long price for the OLD model: right for
            # that model, wrong for a call billed as its replacement, which has none.
            "a rerouted row carries a long-prompt tier its replacement does not",
            lambda r: edit(r, TF_ART, '    "long_context": [\n', '    "long_context": [\n      { "model": "gemini-2.5-pro", "above_prompt_tokens": 200000, "input_per_mtok_microusd": 2500000, "output_per_mtok_microusd": 15000000, "cache_read_per_mtok_microusd": 250000, "cache_write_per_mtok_microusd": 2500000 },\n'),
        ),
    ],
    "c23.current-model-missing": [
        (
            # The 2026-10-13 finding: Haiku 5.5 released, no row, billed at the
            # fallback, about 150 times its price.
            "the gateway's book has no row for a current model",
            lambda r: edit(r, TF_ART, '      { "model": "claude-haiku-5-5", "input_per_mtok_microusd": 100000, "output_per_mtok_microusd": 500000, "cache_read_per_mtok_microusd": 10000, "cache_write_per_mtok_microusd": 125000, "cache_write_1h_per_mtok_microusd": 200000 },\n', ""),
        ),
        (
            "the vendor's page lists a new current model the book has never heard of",
            lambda r: edit(r, f"{PRICE_DIR}/anthropic.html", "</thead><tbody>\n",
                           "</thead><tbody>\n<tr><td><a>Claude Opus 9</a></td><td>$5 / MTok</td><td>$25 / MTok</td><td>$6.25 / MTok</td><td>$10 / MTok</td><td>$0.50 / MTok</td></tr>\n"),
        ),
    ],
    "c23.fallback-below-current": [
        (
            "the gateway's fallback lowered below a current model's input price",
            lambda r: edit(r, TF_ART, '"input_per_mtok_microusd": 15000000', '"input_per_mtok_microusd": 1500000'),
        ),
        (
            "the recorded fallback exception is removed",
            lambda r: price_exceptions(r, lambda e: e.pop("fallback-below-current:tokenfuse:gpt-6-sol")),
        ),
        (
            # And the other direction: the table did not move, the vendor did.
            "a vendor raises a current model above the fallback",
            lambda r: edit(r, f"{PRICE_DIR}/anthropic.html", "<td>$10 / MTok</td><td>$2.50 / MTok</td>", "<td>$80 / MTok</td><td>$2.50 / MTok</td>"),
        ),
    ],
    "c23.source-unparseable": [
        ("Anthropic renames a column the table is read by",
         lambda r: edit(r, f"{PRICE_DIR}/anthropic.html", "<th>Hits and refreshes</th>", "<th>Cache hits</th>")),
        ("Anthropic's page stops separating its current models from the rest",
         lambda r: edit(r, f"{PRICE_DIR}/anthropic.html", 'aria-label="Additional models">Additional models', 'aria-label="Older models">Older models')),
        ("the sentence stating the regional premium is gone",
         lambda r: edit(r, f"{PRICE_DIR}/anthropic.html", "Regional and multi-region endpoints include a 10 percent premium over global endpoints.", "Regional endpoints are priced separately.")),
        # Looser than the two spellings the reader knows is a different
        # sentence, and a guess at a premium is a price nobody stated.
        ("the premium is spelled in words the reader does not know",
         lambda r: edit(r, f"{PRICE_DIR}/anthropic.html", "include a 10 percent premium", "include a ten percent premium")),
        ("OpenAI's standard table is no longer marked standard",
         lambda r: edit(r, f"{PRICE_DIR}/openai.html", "&quot;standard&quot;", "&quot;default&quot;")),
        # The columns are read by position after the headings are checked, so
        # a reorder under the same values must stop the read, not shift it.
        ("OpenAI's column headings change order",
         lambda r: edit(r, f"{PRICE_DIR}/openai.html", "<th>Cached input</th><th>Cache writes</th>", "<th>Cache writes</th><th>Cached input</th>")),
        ("OpenAI's page stops saying which rows are the latest models",
         lambda r: edit(r, f"{PRICE_DIR}/openai.html", "&quot;collapsedLatestRowCount&quot;", "&quot;collapsedRowCount&quot;")),
        # Two tables of one tier are read together. Where they price one model
        # differently the model is read from neither, and the page is reported.
        ("OpenAI's two standard tables price gpt-6-sol differently",
         lambda r: edit(r, f"{PRICE_DIR}/openai.html",
                        "[0, &quot;gpt-6-sol&quot;], [0, 2], [0, 0.2], [0, 2.5], [0, 10]]], [1, [[0, &quot;gpt-6-sol-cyber&quot;]",
                        "[0, &quot;gpt-6-sol&quot;], [0, 2], [0, 0.2], [0, 2.5], [0, 12]]], [1, [[0, &quot;gpt-6-sol-cyber&quot;]")),
        # The headings of the second table are the only thing that says which
        # rendered column is which, and its data rows carry no headings: a
        # swapped pair has to stop the read, not shift the prices.
        ("OpenAI's second standard table is rendered in an order its data does not follow",
         lambda r: edit(r, f"{PRICE_DIR}/openai.html", "<span><span>Output</span></span></th><th>Cached input</th>",
                        "<span><span>Cached input</span></span></th><th>Output</th>")),
        # Two tables with no group between them: which one marks the latest
        # models cannot be told, and neither is picked.
        ("OpenAI's two standard tables are both ungrouped",
         lambda r: edit(r, f"{PRICE_DIR}/openai.html", "&quot;modelGroup&quot;: [0, &quot;cyber&quot;], ", "")),
        ("Vertex AI's Standard tab is renamed, so every table reads as another tier",
         lambda r: edit(r, f"{PRICE_DIR}/vertex.html", 'track-metadata-eventdetail="Standard Model">Standard Model', 'track-metadata-eventdetail="On demand">On demand')),
        ("OpenRouter's provider list is not JSON",
         lambda r: edit(r, f"{PRICE_DIR}/openrouter-endpoints/moonshotai/kimi-k2.json", '{"data": {', "<html><body>")),
    ],
    "c23.table-unreadable": [
        ("costcrew's price map is renamed",
         lambda r: edit(r, "costcrew/internal/engines/prices.go", "var prices = map[string]Price{", "var rates = map[string]Price{")),
        ("costcrew sets a price to an expression this gate cannot evaluate",
         lambda r: edit(r, "costcrew/internal/engines/prices.go", "InPerM: 0.57,", "InPerM: 0.57 * 2,")),
        ("the gateway's artifact changes its price unit",
         lambda r: edit(r, TF_ART, '"units": "microusd_per_mtok"', '"units": "usd_per_mtok"')),
        ("estate.json declares a format this gate has no reader for",
         lambda r: registry_price(r, "costcrew", lambda e: e["price_table"].update(format="yaml-prices"))),
        ("estate.json exempts a table from current models without saying why",
         lambda r: registry_price(r, "verdryx", lambda e: e["price_table"].pop("why"))),
        ("the declared table file is gone",
         lambda r: drop(r, "costcrew/internal/engines/prices.go")),
        ("the long-prompt tiers are not a list",
         lambda r: edit(r, TF_ART, '    "long_context": [\n', '    "long_context": "see long_context_rows",\n    "long_context_rows": [\n')),
        ("a long-prompt tier with no threshold",
         lambda r: edit(r, TF_ART, '"above_prompt_tokens": 272000', '"above_prompt_tokens": "lots"')),
        # A schedule that cannot be read is never answered with the base price:
        # every base row in these agrees with the page.
        ("the gateway's book has no schedule at all",
         lambda r: edit(r, TF_ART, '"schedule": [', '"schedule_moved": [')),
        ("the schedule is not a list",
         lambda r: edit(r, TF_ART, '"schedule": [', '"schedule": "see elsewhere", "was": [')),
        ("a model with no schedule row",
         lambda r: edit(r, TF_ART, '{"model": "gpt-4o", "status"', '{"model": "gpt-4o-renamed", "status"')),
        ("a schedule status the reader does not know",
         lambda r: edit(r, TF_ART, '"status": "not_announced"', '"status": "maybe"')),
        ("a step whose date cannot be read",
         lambda r: tf_step(r, "google/gemini-3.8-flash", "January 2027", 825_000)),
        ("a step dated the 13th month",
         lambda r: tf_step(r, "google/gemini-3.8-flash", "2026-13-01", 825_000)),
        ("a step with no rate for a component",
         lambda r: [tf_step(r, "google/gemini-3.8-flash", "2027-01-01", 825_000),
                    edit(r, TF_ART, '"output_per_mtok_microusd": 4125000, "step"', '"step"')]),
        ("a step that does not say what its long-prompt tier is",
         lambda r: [tf_step(r, "google/gemini-3.8-flash", "2027-01-01", 825_000),
                    edit(r, TF_ART, ', "long_context": null}]', '}]')]),
        ("the mirror's step is dated by something the reader cannot evaluate",
         lambda r: edit(r, "verdryx/verdryx/pricing.py", "PriceStep(date(2027, 1, 1), flash_standard)",
                        "PriceStep(NEW_YEAR, flash_standard)")),
        ("the mirror schedules a price under a condition",
         lambda r: edit(r, "verdryx/verdryx/pricing.py", '        for vertex_flash in ("google/gemini-3.8-flash",):',
                        '        if FLASH:\n         for vertex_flash in ("google/gemini-3.8-flash",):')),
        ("the mirror reroutes a row to one it does not have",
         lambda r: edit(r, "verdryx/verdryx/pricing.py", "        return book\n",
                        '        book.with_reroute("gpt-4o", None, "gpt-9")\n        return book\n')),
        ("the mirror gains a long-prompt tier in a shape the reader cannot read",
         lambda r: edit(r, "verdryx/verdryx/pricing.py", '.with_price("gpt-6-sol"', '.with_long_context("gpt-6-sol", "long")\n            .with_price("gpt-6-sol"')),
    ],
    "c23.stale-exception": [
        (
            "an exception for a row that agrees with today's price",
            lambda r: price_exceptions(r, lambda e: e.update({"price-differs:tokenfuse:google/gemini-3.8-flash": {
                "price_from": "2027-01-01", "why": "x", "recorded": "2026-10-13", "provenance": "x"}})),
        ),
        (
            "an exception whose date has passed",
            lambda r: price_exceptions(r, lambda e: e["price-differs:tokenfuse:google/gemini-3.7-flash"].update(price_from="2026-10-01")),
        ),
        (
            "an exception with no reason",
            lambda r: price_exceptions(r, lambda e: e["price-differs:tokenfuse:google/gemini-3.7-flash"].pop("why")),
        ),
        (
            # The row moved to a price neither date has: the exception now
            # describes nothing, and the row is red in its own right.
            "an excepted row changes to a price neither date has",
            lambda r: edit(r, TF_ART, '"model": "google/gemini-3.7-flash", "input_per_mtok_microusd": 1650000', '"model": "google/gemini-3.7-flash", "input_per_mtok_microusd": 9990000'),
        ),
        (
            "a fallback exception for a model the fallback is not below",
            lambda r: price_exceptions(r, lambda e: e.update({"fallback-below-current:tokenfuse:claude-sonnet-5-5": {
                "why": "x", "recorded": "2026-10-13", "provenance": "x"}})),
        ),
        (
            "an exception for a row the table no longer has",
            lambda r: price_exceptions(r, lambda e: e.update({"price-differs:tokenfuse:google/gemini-1.0-flash": {
                "price_from": "2027-01-01", "why": "x", "recorded": "2026-10-13", "provenance": "x"}})),
        ),
        (
            # A declared not-judged row that no table carries: the cause's list
            # must shrink with the table, so the id it names excuses nothing.
            "a not-judged cause that names a row no table has",
            lambda r: price_exceptions(r, lambda e: e["not-judged-cause:family-name-not-on-page"]["rows"].append("tokenfuse:claude-opus-9")),
        ),
        (
            # The declared id is priced now: its row is judged, so the cause
            # no longer describes it and must be removed.
            "a not-judged cause that names a row the table now prices",
            lambda r: price_exceptions(r, lambda e: e["not-judged-cause:family-name-not-on-page"]["rows"].append("tokenfuse:claude-haiku-5-5")),
        ),
        (
            "a not-judged cause that names a row id which is not repo:row",
            lambda r: price_exceptions(r, lambda e: e["not-judged-cause:family-name-not-on-page"]["rows"].append("claude-opus-9")),
        ),
        (
            # The fixture has no tier row for this id, so a declaration that the
            # page shows no tier for it excuses nothing.
            "a tier declared off the page for a tier the page does show",
            lambda r: price_exceptions(r, lambda e: e.update({"tier-not-on-page:tokenfuse:gpt-6-astra:above-272000": {
                "why": "x", "recorded": "2026-10-13", "provenance": "x"}})),
        ),
        (
            "an exception of a kind the gate does not excuse",
            lambda r: price_exceptions(r, lambda e: e.update({"current-model-missing:tokenfuse:claude-opus-9": {
                "why": "x", "recorded": "2026-10-13", "provenance": "x"}})),
        ),
        (
            "the exceptions file is not JSON",
            lambda r: (r / fixture.PRICE_EXCEPTIONS_FILE).write_text("{ not json"),
        ),
        # served-by: a recorded reroute that no longer describes the table.
        (
            "a reroute whose replacement row the table does not have",
            lambda r: price_exceptions(r, lambda e: e["served-by:tokenfuse:gemini-2.5-pro"].update(replacement="google/gemini-9-flash")),
        ),
        (
            # The row equals its replacement AND the page's own price for its id:
            # nothing needed excusing, so the record must go.
            "a reroute that excuses nothing, the page's own price for the id being the row's",
            lambda r: [
                edit(r, f"{PRICE_DIR}/vertex.html", "<td>$1.25</td><td>$2.50</td><td>$0.125</td><td>$0.25</td>",
                     "<td>$1.65</td><td>$1.65</td><td>$0.165</td><td>$0.165</td>", every=True),
                edit(r, f"{PRICE_DIR}/vertex.html", "<td>$10</td><td>$15</td>", "<td>$8.25</td><td>$8.25</td>", every=True),
            ],
        ),
        (
            "a reroute for a row the table no longer has",
            lambda r: price_exceptions(r, lambda e: e.update({"served-by:tokenfuse:gemini-1.5-pro": {
                **e["served-by:tokenfuse:gemini-2.5-pro"]}})),
        ),
        (
            "a reroute with no source",
            lambda r: price_exceptions(r, lambda e: e["served-by:tokenfuse:gemini-2.5-pro"].pop("source")),
        ),
        (
            "a reroute to the row itself",
            lambda r: price_exceptions(r, lambda e: e["served-by:tokenfuse:gemini-2.5-pro"].update(replacement="gemini-2.5-pro")),
        ),
        (
            "a reroute that starts after today",
            lambda r: price_exceptions(r, lambda e: e["served-by:tokenfuse:gemini-2.5-pro"].update(since="2026-12-01")),
        ),
    ],
    "c23.no-endpoints": [
        (
            "OpenRouter lists no provider for a model a row is billed through",
            lambda r: (r / PRICE_DIR / "openrouter-endpoints/moonshotai/kimi-k2.json").write_text(
                '{"data": {"id": "moonshotai/kimi-k2", "endpoints": []}}\n'),
        ),
        (
            # OpenRouter's own 404 for a model it does not know.
            "OpenRouter does not know the model a row is billed through",
            lambda r: (r / PRICE_DIR / "openrouter-endpoints/moonshotai/kimi-k2.json").write_text(
                '{"error": {"message": "Not Found", "code": 404}}\n'),
        ),
    ],
    "c23.nothing-matched": [(
        "not one row of a table maps to a price on a page this gate reads",
        lambda r: [
            edit(r, "costcrew/internal/engines/prices.go", '"anthropic/claude-sonnet-5-5"', '"deepseek/deepseek-chat"'),
            edit(r, "costcrew/internal/engines/prices.go", '"openrouter/moonshotai/kimi-k2"', '"bedrock/eu.amazon.nova-lite-v1:0"'),
        ],
    )],
    "c23.no-subjects": [(
        "no repository declares a price table",
        lambda r: [registry_price(r, repo, lambda e: e.pop("price_table")) for repo in ("tokenfuse", "verdryx", "costcrew")],
    )],
}


def dated_prices_are_read_by_day(base: pathlib.Path, work: pathlib.Path, registry: pathlib.Path) -> list[str]:
    """The green half of the dated-price cases: a step that matches the vendor
    passes from its day and raises no WARN ahead of it; one that does not is
    named ahead of it."""
    TEETH_RAN.append("c23.dated-prices-by-day")
    problems: list[str] = []

    def at(case, day):
        return run_c23(case, registry, ESTATE_GATES_TODAY=day,
                       ESTATE_GATES_PRICE_SOURCES=str(case / PRICE_DIR),
                       ESTATE_GATES_PRICE_EXCEPTIONS=str(case / fixture.PRICE_EXCEPTIONS_FILE))

    def warns(text):
        return "\n".join(line for line in text.splitlines() if "WARN:" in line)

    # The mirror has its step and the book has none: only the book is named.
    _v, _i, text, _ = at(base, "2026-12-10")
    if "tokenfuse:google/gemini-3.8-flash" not in warns(text) or "verdryx:google/gemini-3.8-flash" in warns(text):
        problems.append(f"C23 three weeks ahead did not warn about the book's row alone:\n{warns(text)[:600]}")

    stepped = fresh_copy(base, work, 910)
    tf_step(stepped, "google/gemini-3.8-flash", "2027-01-01", 1_650_000, 8_250_000, 165_000)
    _v, _i, text, _ = at(stepped, "2026-12-10")
    if "google/gemini-3.8-flash" in warns(text):
        problems.append(f"a step that matches the announced price still raised a WARN:\n{warns(text)[:600]}")
    _v, _i, text, _ = at(stepped, "2027-01-01")
    for repo in ("tokenfuse", "verdryx"):
        if f"ok   [c23.row:{repo}:google/gemini-3.8-flash]" not in text:
            problems.append(f"on the day of a matching step, {repo}'s google/gemini-3.8-flash row did not pass")

    wrong = fresh_copy(base, work, 911)
    tf_step(wrong, "google/gemini-3.8-flash", "2027-01-01", 1_700_000, 8_250_000, 165_000)
    _v, ids, text, _ = at(wrong, "2026-12-10")
    if "tokenfuse:google/gemini-3.8-flash" not in warns(text) or "1.7" not in warns(text):
        problems.append(f"a step that differs from the announced price was not named ahead:\n{warns(text)[:600]}")

    # A step the vendor announces nothing for is named too.
    alone = fresh_copy(base, work, 912)
    tf_step(alone, "google/gemini-3.8-flash", "2026-11-01", 990_000)
    _v, _i, text, _ = at(alone, "2026-10-13")
    if "tokenfuse:google/gemini-3.8-flash" not in warns(text) or "2026-11-01" not in warns(text):
        problems.append(f"a step the vendor does not announce was not named ahead:\n{warns(text)[:600]}")

    neon = fresh_copy(base, work, 913)
    gemini_4_neon(neon, write=4_125_000)
    _v, _i, text, _ = at(neon, "2026-10-13")
    if "ok   [c23.row:tokenfuse:google/gemini-4-neon]" not in text:
        problems.append("a step carrying the cache-write price Vertex dates did not pass on that row")
    return problems


def reordered_signer_tables_pass(base: pathlib.Path, work: pathlib.Path, registry: pathlib.Path, expectations: pathlib.Path) -> list[str]:
    """C32 compares what the two tables say, not their order: another order passes."""
    case = fresh_copy(base, work, 901)
    edit(
        case,
        "stack-single/install.sh",
        "wardryx wardryx release.yml\ntokenfuse tokenfuse release.yml\n",
        "tokenfuse tokenfuse release.yml\nwardryx wardryx release.yml\n",
    )
    policy = case / "stack-k8s/policy/image-policy.yaml"
    head, *docs = policy.read_text(encoding="utf-8").split("---\n")
    policy.write_text(head + "".join("---\n" + d for d in reversed(docs)), encoding="utf-8")
    seen, verdicts, out = run_checks(case, registry, expectations)
    if "C32=" + E.OK not in verdicts:
        return [f"C32 is not clean on two tables that only changed order: {verdicts}"]
    return []


def outcome_copies_from_an_old_commit_pass(base: pathlib.Path, work: pathlib.Path, registry: pathlib.Path, expectations: pathlib.Path) -> list[str]:
    """C33: a newer release that did not touch the fixture leaves an old commit
    fine, an unreleased change on main is not judged, and a file beside the copy
    that SOURCE does not name is the repository's own."""
    case = fresh_copy(base, work, 902)
    _commit_code(case, "tokenfuse", "crates/core/src/later.rs", "// later\n")
    git(case / "tokenfuse", "tag", "v0.39.0")
    p = case / "tokenfuse/contracts/fixtures/outcomes/expected.json"
    p.write_text("unreleased\n", encoding="utf-8")
    git(case / "tokenfuse", "commit", "--quiet", "-am", "unreleased change")
    plant(case, "costcrew/internal/finops/testdata/parity/export-1.5.csv", "costcrew's own\n")
    seen, verdicts, out = run_checks(case, registry, expectations)
    if "C33=" + E.OK not in verdicts:
        return [f"C33 is not clean on copies of a fixture no release has changed since: {verdicts}\n{out[-900:]}"]
    return []


def outcome_copies_without_a_repository_are_not_clean(base: pathlib.Path, work: pathlib.Path, registry: pathlib.Path, expectations: pathlib.Path) -> list[str]:
    """C33: a copy's repository, or tokenfuse, that cannot be read is never OK."""
    problems = []
    for n, repo in ((903, "verdryx"), (904, "tokenfuse")):
        case = fresh_copy(base, work, n)
        shutil.rmtree(case / repo)
        seen, verdicts, out = run_checks(case, registry, expectations)
        if "C33=" + E.UNAVAILABLE not in verdicts or "NOT MEASURED" not in out:
            problems.append(f"with {repo} gone, C33 reported {verdicts} instead of saying it measured nothing.")
    return problems


def a_shallow_clone_reads_the_named_commit(work: pathlib.Path) -> list[str]:
    """CI reads depth-1 clones, where the commit a SOURCE names is usually not
    there: it has to be fetched, and one that does not exist has to say so."""
    origin = work / "origin"
    origin.mkdir()
    git(origin, "init", "--quiet", "-b", "main")
    (origin / "f").write_text("old\n", encoding="utf-8")
    git(origin, "add", "f")
    git(origin, "commit", "--quiet", "-m", "old")
    old = subprocess.run(["git", "-C", str(origin), "rev-parse", "HEAD"], capture_output=True, text=True, check=True).stdout.strip()
    (origin / "f").write_text("new\n", encoding="utf-8")
    git(origin, "commit", "--quiet", "-am", "new")
    git(origin, "config", "uploadpack.allowReachableSHA1InWant", "true")
    cache = work / "shallow"
    subprocess.run(["git", "clone", "--quiet", "--depth", "1", origin.as_uri(), str(cache / "x")], check=True, capture_output=True)
    estate = E.Estate({"repos": {"x": {"github": "example/x"}}}, mode="clone", cache=cache)
    problems = []
    try:
        got = estate.read_bytes_at("x", old, "f")
    except (E.Missing, AttributeError) as e:
        return [f"a shallow clone could not read an older commit by name: {e}"]
    if got != b"old\n":
        problems.append(f"a shallow clone read {got!r} at the older commit, not its own bytes")
    try:
        estate.read_bytes_at("x", "0" * 40, "f")
        problems.append("a commit that does not exist was read")
    except E.Missing:
        pass
    return problems


# ----------------------------------------------------- reading the gates' AST


def declared_red_paths() -> dict[str, str]:
    """Every finding ID a gate can print FAIL with, read from its source.

    Anchored on the calls, not on a list somebody maintains: a list would be
    another mirror with the same failure mode as the ones this repository was
    built to catch.
    """
    out: dict[str, str] = {}
    for name in GATE_FILES:
        path = HERE / "gates" / name
        tree = ast.parse(path.read_text(encoding="utf-8"))
        for node in ast.walk(tree):
            if not isinstance(node, ast.Call) or not node.args:
                continue
            attr = getattr(node.func, "attr", "")
            if attr not in ("drift", "missing"):
                continue
            first = node.args[0]
            ident = None
            if isinstance(first, ast.Constant) and isinstance(first.value, str):
                ident = first.value
            elif isinstance(first, ast.JoinedStr) and first.values:
                head = first.values[0]
                if isinstance(head, ast.Constant) and isinstance(head.value, str):
                    ident = head.value.rstrip(":")
            if ident:
                out[ident] = name
    return out


# --------------------------------------------------------------------- main


def main() -> int:
    problems: list[str] = []

    # -- 3. every red path has a mutation, and no mutation is stale ---------
    declared = declared_red_paths()
    if not declared:
        print("FAIL: no finding IDs could be read out of the gates, so this")
        print("      script measured nothing at all.")
        return 1

    for ident, gate in sorted(declared.items()):
        if ident not in MUTATIONS:
            problems.append(
                f"{gate} can print FAIL with '{ident}' and nothing here makes it "
                f"do so. Add a mutation to MUTATIONS. Until then that line is a "
                f"label, not a check."
            )
    for ident in sorted(MUTATIONS):
        if ident not in declared:
            problems.append(
                f"MUTATIONS has an entry for '{ident}' and no gate prints that "
                f"finding any more. Remove it: a mutation nothing exercises is "
                f"the same decoration one level down."
            )

    # A duplicate key in MUTATIONS is silently lost: Python keeps the last one
    # and the dict never says so. That happened while writing the G4.4 cases,
    # which were added under a key that already existed forty lines further
    # down, ran nothing, and left the count unchanged at a number nobody was
    # watching. Read from the source rather than the dict, because by the time
    # it IS a dict the evidence is gone.
    _keys = re.findall(r'^    "([a-z0-9]+\.[a-z-]+)":', pathlib.Path(__file__).read_text(), re.M)
    _dupes = sorted({k for k in _keys if _keys.count(k) > 1})
    if _dupes:
        problems.append(
            f"MUTATIONS declares {_dupes} more than once. Python keeps the last "
            f"one and discards the rest silently, so those cases run nothing "
            f"while reading as added. Merge them into one entry."
        )

    work = pathlib.Path(tempfile.mkdtemp(prefix="estate-gates-selftest-"))
    try:
        base = work / "baseline"
        base.mkdir()
        build_estate(base)
        fixture.write_price_sources(base / PRICE_DIR)
        (base / POSTURE_FILE).write_text(
            json.dumps(fixture.POSTURE_EXPECTATIONS, indent=2), encoding="utf-8"
        )
        fixture.write_cbom_baseline(base)
        # C29 reads the case's own `_cbom-baseline/` when it exists; where a case
        # removes it the gate must fall to THIS path, which does not exist, and
        # say it measured nothing, rather than fall through to the real one.
        os.environ["ESTATE_GATES_CBOM_BASELINE"] = str(work / "no-such-cbom-baseline")
        os.environ["ESTATE_GATES_CBOM_LIFETIMES"] = str(work / "no-such-lifetimes.json")
        os.environ["ESTATE_GATES_TODAY"] = fixture.PRICE_TODAY

        registry = work / "estate.json"
        registry.write_text(json.dumps(fixture.REGISTRY, indent=2), encoding="utf-8")
        expectations = work / "expectations.json"
        expectations.write_text(json.dumps(fixture.EXPECTATIONS, indent=2), encoding="utf-8")
        arch_expectations = work / "architecture-expectations.json"
        arch_expectations.write_text(json.dumps(fixture.ARCHITECTURE_EXPECTATIONS, indent=2), encoding="utf-8")
        os.environ["ESTATE_GATES_ARCHITECTURE_EXPECTATIONS"] = str(arch_expectations)
        releases = work / "releases.json"
        releases.write_text(json.dumps(fixture.RELEASES, indent=2), encoding="utf-8")
        os.environ["ESTATE_GATES_RELEASES"] = str(releases)
        action_refs = work / "action-refs.json"
        action_refs.write_text(json.dumps(fixture.ACTION_REFS, indent=2), encoding="utf-8")
        os.environ["ESTATE_GATES_ACTION_REFS"] = str(action_refs)

        # -- 1. the baseline is green --------------------------------------
        seen, verdicts, text = run_checks(base, registry, expectations)
        reds = sorted(k for k, v in seen.items() if v == E.DRIFT)
        if reds:
            problems.append(
                f"the fixture estate does not pass today, so it cannot be the "
                f"baseline. Red: {reds}. Either a gate changed or "
                f"selftest/fixture.py did; fix the fixture rather than the gate."
            )
            print(text)
        else:
            print(
                f"OK: the fixture estate passes every check "
                f"({', '.join(verdicts)})."
            )

        # -- 1b. every gate can be RUN, on its own -------------------------
        #
        # `run-gates.py` imports each gate and calls its `run(estate)`, so a
        # gate whose own `main()` is broken runs perfectly through the runner
        # and crashes when a person invokes the file. Measured 2026-08-26: C8,
        # C9 and C10 called `Estate.run_one`, a method that does not exist.
        # All three shipped, all three read as `clean` in every summary, and
        # every single-gate invocation in the README raised AttributeError.
        #
        # A mutation harness cannot see this: it proves what a gate FINDS, and
        # this is about whether the gate can be started at all.
        if not problems:
            for name in GATE_FILES:
                done = subprocess.run(
                    [
                        sys.executable,
                        str(HERE / "gates" / name),
                        "--root",
                        str(base),
                        "--registry",
                        str(registry),
                    ],
                    capture_output=True,
                    text=True,
                    env=dict(
                        os.environ,
                        ESTATE_GATES_EXPECTATIONS=str(expectations),
                        ESTATE_GATES_PRICE_SOURCES=str(base / PRICE_DIR),
                        ESTATE_GATES_PRICE_EXCEPTIONS=str(base / fixture.PRICE_EXCEPTIONS_FILE),
                        ESTATE_GATES_POSTURE_EXPECTATIONS=str(base / POSTURE_FILE),
                    ),
                )
                # Exactly clean, because the fixture IS clean and every gate
                # just reported so through the runner. Accepting "any exit code
                # a gate is allowed to produce" would accept 1, and an uncaught
                # Python exception exits 1: the first version of this check
                # passed with C9's crash planted back in, which is how it was
                # found to be measuring nothing.
                if done.returncode != E.EXIT_CLEAN:
                    problems.append(
                        f"{name} does not run cleanly on its own against the "
                        f"fixture every gate just passed: exit "
                        f"{done.returncode}.\n{done.stderr.strip()[-400:]}"
                    )
            if not problems:
                print(
                    f"OK: all {len(GATE_FILES)} gates run standalone, not only "
                    f"through run-gates.py."
                )

        # -- 2. each red path fires ----------------------------------------
        if not problems:
            n = 0
            for ident, cases in sorted(MUTATIONS.items()):
                for label, mutate in cases:
                    n += 1
                    case = fresh_copy(base, work, n)
                    exp = expectations
                    if ident == "c5.expectations-gone":
                        exp = work / "no-such-expectations.json"
                    elif mutate is not None:
                        try:
                            mutate(case)
                        except AssertionError as e:
                            problems.append(str(e))
                            continue
                    got, _, out = run_checks(case, registry, exp)
                    if not fired(got, ident):
                        problems.append(
                            f"'{ident}' stayed silent with {label}. It cannot see "
                            f"that failure, which makes it a label for that case "
                            f"rather than a check of it."
                        )

        # -- 2b. C32 passes a harmless reorder ------------------------------
        if not problems:
            problems += reordered_signer_tables_pass(base, work, registry, expectations)

        # -- 2c. C33: what must stay clean, and what must not -------------
        if not problems:
            problems += outcome_copies_from_an_old_commit_pass(base, work, registry, expectations)
        if not problems:
            problems += outcome_copies_without_a_repository_are_not_clean(base, work, registry, expectations)
        if not problems:
            problems += a_shallow_clone_reads_the_named_commit(work)

        # -- 4. an unreadable repository is not a pass ----------------------
        #
        # Removes the FIXTURE's "taipan", which is not a claim about the real
        # repository's remote status: taipan has been public since 2026-08-28
        # and estate.json records a github slug for it. This fixture entry is
        # picked because it is the one repo C4 actually reads
        # (PRODUCERS["taipan"] in gates/c4-event-registry.py) while also being
        # marked `github: None` in the fixture's own registry
        # (selftest/fixture.py), so removing it demonstrates a producer going
        # unreadable rather than a subject nothing was ever looking at.
        # bank-in-a-box is the fixture's other no-remote entry and cannot
        # substitute: its own estate.json role says "No check reads it
        # today", so removing it would trip nothing and prove nothing. The
        # fixture need not track estate.json's current facts, only exercise
        # the mechanism; see CLAUDE.md's "the fixture is not the estate".
        unavailable_case = work / "unavailable"
        if not problems:
            case = unavailable_case
            shutil.copytree(base, case)
            shutil.rmtree(case / "taipan")
            got, verdicts, out = run_checks(case, registry, expectations)
            if "C4=" + E.UNAVAILABLE not in verdicts:
                problems.append(
                    f"with taipan removed, C4 reported {verdicts} instead of "
                    f"partial. A repository nothing could read must never come "
                    f"back as agreement."
                )
            if "NOT MEASURED" not in out:
                problems.append(
                    "with taipan removed, no check said out loud that something "
                    "went unmeasured."
                )

        # -- 5. the runner's four exit codes each happen --------------------
        #
        # The exit code is what CI reads, and until this was written it was the
        # one claim in the repository with nothing behind it: exit 3 in
        # particular had never once been produced by a real run, because every
        # real run so far also found drift. A documented exit code no run has
        # ever returned is a comment.
        if not problems:
            no_pages = work / "no-pages"
            no_pages.mkdir()
            for label, expect, root, only, sources in [
                ("a clean, complete estate", 0, base, None, None),
                ("an estate that drifted", 1, None, None, None),
                ("a repository that should have been reachable", 2, work / "nowhere", None, base / PRICE_DIR),
                ("only a repo with no public remote unread", 3, unavailable_case, "c4", None),
                # A vendor page is never excused the way a private repository
                # is: a run that could not fetch one is incomplete, not partial.
                ("a vendor price page nobody could fetch", 2, base, "c23", no_pages),
            ]:
                if root is None:  # the drift case needs a broken estate
                    root = fresh_copy(base, work, 900)
                    edit(
                        root,
                        "genaryx/crates/core/src/schemas/agent-event.v0.2.schema.json",
                        '"prev_hash"',
                        '"previous_hash"',
                    )
                got = run_runner(root, registry, expectations, only, sources)
                if got != expect:
                    problems.append(
                        f"run-gates.py returned {got} for {label}, and README and "
                        f"the workflow both say {expect}. CI reads the exit code "
                        f"and nothing else."
                    )

        # -- 6. a price is a claim with a date, and a page can be missing ---
        if not problems:
            pages = base / PRICE_DIR
            excs = str(base / fixture.PRICE_EXCEPTIONS_FILE)
            verdict, _ids, text, _ = run_c23(base, registry, ESTATE_GATES_TODAY="2026-12-10",
                                             ESTATE_GATES_PRICE_SOURCES=str(pages),
                                             ESTATE_GATES_PRICE_EXCEPTIONS=excs)
            if verdict != E.OK or "WARN: Google Vertex AI Gemini 3.8 Flash changes price on 2027-01-01" not in text:
                problems.append(
                    "C23 on 2026-12-10, three weeks before a dated Vertex price change, "
                    f"did not stay clean and print the WARN line (verdict {verdict}).\n{text[-600:]}"
                )
            problems += dated_prices_are_read_by_day(base, work, registry)
            verdict, ids, text, _ = run_c23(base, registry, ESTATE_GATES_TODAY="2027-01-02",
                                            ESTATE_GATES_PRICE_SOURCES=str(pages),
                                            ESTATE_GATES_PRICE_EXCEPTIONS=excs)
            if (E.DRIFT, "c23.price-differs") not in ids or "google/gemini-3.8-flash" not in text:
                problems.append(
                    "C23 on 2027-01-02 did not turn the fixture's Gemini row red, though the "
                    "price it carries ended on 2026-12-31. A dated change nobody acts on must "
                    "be red the day it lands."
                )
            if (E.MISSING, "c23.stale-exception") not in ids or "price-differs:tokenfuse:google/gemini-3.7-flash" not in text:
                problems.append(
                    "C23 on 2027-01-02 did not report the Gemini 3.7 exception as stale, though "
                    "the price it accepted early is in effect from that day, so it excuses nothing."
                )
            partial = work / "pages-without-anthropic"
            shutil.copytree(pages, partial)
            (partial / "anthropic.html").unlink()
            verdict, ids, text, est = run_c23(base, registry, ESTATE_GATES_PRICE_SOURCES=str(partial),
                                              ESTATE_GATES_PRICE_EXCEPTIONS=excs)
            if verdict != E.UNAVAILABLE or "NOT MEASURED [c23.source-unreachable:anthropic]" not in text \
                    or "measured nothing for Anthropic" not in text or "Anthropic" not in est.unreachable_sources():
                problems.append(
                    "with Anthropic's page unfetchable, C23 did not report NOT MEASURED for "
                    f"Anthropic and record the source for the runner (verdict {verdict})."
                )
            if "c23.row:tokenfuse:claude-sonnet-5-5" in text:
                problems.append("with Anthropic's page unfetchable, C23 still reported a Claude row as agreeing.")
            if (E.MISSING, "c23.stale-exception") in ids:
                problems.append(
                    "with Anthropic's page unfetchable, C23 called an exception stale. An exception "
                    "whose subject was not measured was not evaluated, and must say so instead."
                )

        # -- 6a. a rerouted row passes as an EXCEPTION, never in silence -----
        #
        # The baseline proves a served-by row equal to its replacement is not
        # red; this proves it is printed as an exception on every run, and is
        # not reported as agreeing with the vendor's price for its own id.
        if not problems:
            verdict, _ids, text, _ = run_c23(base, registry,
                                             ESTATE_GATES_PRICE_SOURCES=str(base / PRICE_DIR),
                                             ESTATE_GATES_PRICE_EXCEPTIONS=str(base / fixture.PRICE_EXCEPTIONS_FILE))
            for repo in ("tokenfuse", "verdryx"):
                key = f"served-by:{repo}:gemini-2.5-pro"
                if verdict != E.OK or f"EXCEPTION {key}" not in text or f"c23.row:{repo}:gemini-2.5-pro]" in text:
                    problems.append(
                        f"C23 did not print the fixture's rerouted row as EXCEPTION {key} on a clean run "
                        f"(verdict {verdict}). A recorded reroute is never a silent pass.\n{text[-600:]}"
                    )

        # -- 6b. a tier row nobody can judge is counted, not summarised as clean
        #
        # C23 printed a long-prompt tier row it could not judge as NOT MEASURED,
        # counted it nowhere, and the runner still said "every subject was
        # measured" with exit 0. This plants exactly that row and requires the
        # summary to stop claiming it, while the exit code stays 0.
        if not problems:
            problems += unmeasured_row_is_counted(base, work, registry, expectations,
                                                  "c23.unmeasured-row-public", public=True)
        if not problems:
            problems += unmeasured_row_is_counted(base, work, registry, expectations,
                                                  "c23.unmeasured-row-private", public=False)
        # -- 6c. a not-judged subject nobody declares is counted, not printed as
        # a note: a row no source prices, and a Vertex model no table prices.
        if not problems:
            problems += undeclared_not_judged_is_counted(
                base, work, registry, expectations, "c23.undeclared-not-judged-row-public",
                plant_undeclared_row, "qwen-probe-9")
        if not problems:
            problems += undeclared_not_judged_is_counted(
                base, work, registry, expectations, "c23.undeclared-not-judged-vertex",
                plant_undeclared_vertex_model, "gemini-3.8-flash")
        # -- 6d. a wardryx tree with no emit left says it measured nothing ---
        if not problems:
            problems += wardryx_without_emits_says_measured_nothing(base, work, registry)
        if not problems:
            problems += producer_without_emits_says_measured_nothing(
                base, work, registry, "c4.go-measured-nothing", "idryx",
                [
                    ("renamed away", lambda r: [
                        edit(r, "idryx/internal/events/events.go", "event.Event{", "event.Evt{", every=True),
                        edit(r, "idryx/internal/events/second.go", "event.Event{", "event.Evt{", every=True),
                    ]),
                    ("file gone", lambda r: drop(r, "idryx/internal/events/second.go")),
                ],
                9101,
            )
        if not problems:
            problems += producer_without_emits_says_measured_nothing(
                base, work, registry, "c4.python-measured-nothing", "engram",
                [
                    ("renamed away", lambda r: [
                        edit(r, "engram/engram/core.py", "self._events.emit(", "self._events.dispatch(", every=True),
                        edit(r, "engram/engram/extra.py", "self._events.emit(", "self._events.dispatch(", every=True),
                    ]),
                    ("file gone", lambda r: drop(r, "engram/engram/core.py")),
                ],
                9103,
            )
        if not problems:
            problems += producer_without_emits_says_measured_nothing(
                base, work, registry, "c4.rust-measured-nothing", "genaryx",
                [
                    ("renamed away", lambda r: [
                        edit(r, "genaryx/crates/core/src/command.rs", '"type".to_string(),', '"kind".to_string(),'),
                        edit(r, "genaryx/crates/core/src/second.rs", '"type".to_string(),', '"kind".to_string(),'),
                    ]),
                    ("file gone", lambda r: drop(r, "genaryx/crates/core/src/second.rs")),
                ],
                9105,
            )
        if not problems and sorted(TEETH_RAN) != sorted(TEETH_CASES):
            problems.append(
                f"the teeth cases that ran were {TEETH_RAN}, not the {list(TEETH_CASES)} "
                f"that features/ binds to. A scenario bound to a case that never runs proves nothing."
            )

        # -- 7. the page readers survive real pages and hostile bytes ------
        if not problems:
            problems += price_pages.run()

        # -- 8. the launcher reader reads every shape of the call ----------
        if not problems:
            problems += probe_shapes.run()
    finally:
        shutil.rmtree(work, ignore_errors=True)

    # -- 9. C1 reads a major-suffixed module path as the same module --------
    #
    # vouchryx moved to agent-stack-go/v2 on 2026-10-19. C1's pin anchor stopped
    # matching that line, so C1 reported require-unparsed for a consumer it could
    # read, and said nothing about its pin. This is vouchryx's go.mod at
    # origin/main, verbatim: the anchor must read the pin as v2.0.0, and must not
    # take the module's own replace directive for one.
    import importlib.util as _ilu

    _c1_spec = _ilu.spec_from_file_location("c1_pin_currency", HERE / "gates" / "c1-pin-currency.py")
    _c1 = _ilu.module_from_spec(_c1_spec)  # type: ignore[arg-type]
    _c1_spec.loader.exec_module(_c1)  # type: ignore[union-attr]
    _vouchryx_gomod = (
        "module github.com/TAIPANBOX/vouchryx\n\n"
        "go 1.27\n\n"
        "toolchain go1.27.2\n\n"
        "require github.com/TAIPANBOX/agent-stack-go/v2 v2.0.0\n\n"
        "require github.com/gowebpki/jcs v1.0.1 // indirect\n"
    )
    _hit = _c1._REQUIRE.search(_vouchryx_gomod)
    if _hit is None or _hit.group(1) != "v2.0.0":
        problems.append(
            "C1 does not read vouchryx's go.mod shape (a /v2 require) as the pin "
            "v2.0.0, so every consumer that moved to the major path reads as "
            "require-unparsed."
        )
    if _c1._REPLACE.search(_vouchryx_gomod):
        problems.append("C1 takes a /v2 require line for a replace directive.")

    if problems:
        print()
        for p in problems:
            print(f"FAIL: {p}")
        print()
        print("A check that cannot fail is worse than no check, because it reports")
        print("green forever. See CLAUDE.md invariant 1.")
        return 1

    cases = sum(len(v) for v in MUTATIONS.values())
    print(
        f"OK: {cases} separate broken estates each turn their own finding red, "
        f"covering"
    )
    print(
        f"    all {len(declared)} FAIL paths across {len(GATE_FILES)} gates, and a repository "
        f"nobody could"
    )
    print("    read comes back partial rather than clean.")
    print("    All four of run-gates.py's exit codes were produced by a real run.")
    print("    C23 warned before a dated price change, went red the day it took effect,")
    print("    said NOT MEASURED for a page nobody could fetch, and for an undeclared tier")
    print("    row said PARTIAL with the count, exit 2 in a public repository, exit 3 in a")
    print("    private one. Its page readers")
    print("    read the 2026-10-13 pages and survived a seeded sweep of hostile bytes.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
