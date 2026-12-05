#!/usr/bin/env python3
"""Regenerate cbom-baseline/: one qryx CBOM and CNSA 2.0 grading per estate repository.

WHAT IT DOES

For every repository estate.json records a local checkout for, it exports the
tree at a ref (default origin/main) with `git archive`, runs a qryx binary over
that export and stores two documents in cbom-baseline/<repo>.json:

  "cbom"  the CycloneDX 1.6 CBOM (`qryx scan --format cbom`)
  "cnsa"  the CNSA 2.0 grading (`qryx scan --format cnsa`)

plus the commit of the repository and the qryx build they came from. The
timestamps are dropped so a rerun against an unchanged tree writes the same
bytes, which is what makes a diff of this directory a diff of the estate.

It READS sibling checkouts and never writes to them (CLAUDE.md): `git archive`
reads an object, nothing else. It does not fetch; fetch first if the ref is
stale. Test code is excluded by qryx's own default, which is the right scope:
a fixture is not production crypto debt.

WHAT IT DOES NOT DO

It does not classify lifetimes. That is a decision, kept in
expectations/cbom-lifetimes.json and read by gates/c29-cbom-baseline.py.

USAGE

  scripts/cbom-baseline.py --qryx /path/to/qryx [--ref origin/main]
                           [--repos-dir ~/Development] [--out cbom-baseline]
"""
from __future__ import annotations

import argparse
import json
import pathlib
import subprocess
import sys
import tempfile

ROOT = pathlib.Path(__file__).resolve().parent.parent


def sh(args: list[str], **kw) -> subprocess.CompletedProcess:
    return subprocess.run(args, capture_output=True, text=True, **kw)


def export(repo_dir: pathlib.Path, ref: str, dest: pathlib.Path) -> str:
    rev = sh(["git", "-C", str(repo_dir), "rev-parse", ref])
    if rev.returncode != 0:
        raise RuntimeError(f"{repo_dir}: cannot resolve {ref}: {rev.stderr.strip()}")
    commit = rev.stdout.strip()
    dest.mkdir(parents=True)
    arch = subprocess.run(
        ["git", "-C", str(repo_dir), "archive", commit], capture_output=True
    )
    if arch.returncode != 0:
        raise RuntimeError(f"{repo_dir}: git archive failed: {arch.stderr.decode()[:200]}")
    tar = subprocess.run(["tar", "-x", "-C", str(dest)], input=arch.stdout, capture_output=True)
    if tar.returncode != 0:
        raise RuntimeError(f"{repo_dir}: untar failed: {tar.stderr.decode()[:200]}")
    return commit


def qryx_scan(qryx: str, fmt: str, tree: pathlib.Path) -> dict:
    # Flags precede the positional (qryx's own rule). Exit 0 even with findings.
    p = sh([qryx, "scan", "--format", fmt, str(tree)])
    if p.returncode != 0:
        raise RuntimeError(f"qryx scan --format {fmt} {tree.name}: exit {p.returncode}: {p.stderr[:300]}")
    return json.loads(p.stdout)


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--qryx", required=True, help="path to a qryx binary built from the fixed source")
    ap.add_argument("--ref", default="origin/main")
    ap.add_argument("--repos-dir", default=str(pathlib.Path.home() / "Development"))
    ap.add_argument("--out", default=str(ROOT / "cbom-baseline"))
    ap.add_argument("--qryx-commit", default="", help="commit the qryx binary was built from, recorded as given")
    args = ap.parse_args()

    registry = json.loads((ROOT / "estate.json").read_text())["repos"]
    out = pathlib.Path(args.out)
    out.mkdir(exist_ok=True)
    version = sh([args.qryx, "version"]).stdout.strip()

    wrote, failed = [], []
    for repo, entry in sorted(registry.items()):
        local = entry.get("local")
        if not local:
            failed.append((repo, "estate.json records no local checkout"))
            continue
        repo_dir = pathlib.Path(args.repos_dir) / local
        try:
            with tempfile.TemporaryDirectory() as td:
                tree = pathlib.Path(td) / repo
                commit = export(repo_dir, args.ref, tree)
                cbom = qryx_scan(args.qryx, "cbom", tree)
                cnsa = qryx_scan(args.qryx, "cnsa", tree)
        except (RuntimeError, OSError, json.JSONDecodeError) as e:
            failed.append((repo, str(e)))
            continue
        cbom.get("metadata", {}).pop("timestamp", None)
        cnsa.pop("generatedAt", None)
        cnsa["root"] = repo
        cbom.get("metadata", {}).get("component", {})["name"] = repo
        doc = {
            "repo": repo,
            "source": {"ref": args.ref, "commit": commit},
            "qryx": {"version": version, "commit": args.qryx_commit},
            "cbom": cbom,
            "cnsa": cnsa,
        }
        (out / f"{repo}.json").write_text(json.dumps(doc, indent=1, sort_keys=True) + "\n")
        wrote.append(repo)

    print(f"wrote {len(wrote)} baseline file(s) to {out}")
    for repo, why in failed:
        print(f"NOT WRITTEN {repo}: {why}", file=sys.stderr)
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
