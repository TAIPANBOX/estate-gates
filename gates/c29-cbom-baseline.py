#!/usr/bin/env python3
"""C29: the estate CBOM baseline holds no new classical-only long-lived signature.

WHY THIS EXISTS

@decided 2026-12-05, paraphrased: the estate keeps one CBOM per repository,
produced by qryx, and CI fails on a new classical-only long-lived primitive or
on a post-quantum primitive that was removed. A long-lived signature is the
"trust now, forge later" exposure: a record signed today with P-256 or P-384
alone is forgeable once a quantum computer exists, and an audit trail's whole
value is that nobody can do that. A short-lived one (a token, a TLS
certificate) is not, so the question is not "is there an ECDSA key" but "is
this one long-lived and does it have no post-quantum partner".

qryx cannot answer lifetime by itself: it sees the algorithm, not what the key
is for. So the lifetime of each classical signature is a recorded decision in
expectations/cbom-lifetimes.json, and this gate holds the two together.

WHAT IS READ

  cbom-baseline/<repo>.json   written by scripts/cbom-baseline.py: the CycloneDX
                              CBOM and the CNSA 2.0 grading qryx produced for the
                              repository at the commit the file names.
  expectations/cbom-lifetimes.json
                              the decision record: per repository and algorithm,
                              a lifetime class, a role and, for a long-lived
                              classical-only signature that is accepted for now,
                              a debt id naming where the plan tracks it.

It reads those two and nothing in the repositories, so it needs no checkout and
runs the same in every mode. Regenerating the baseline is what reads the repos.

WHAT IT FLAGS

  c29.no-baseline / c29.baseline-missing / c29.baseline-unreadable
      no baseline at all, or one repository without one, or one that does not
      parse: measured nothing, never green.
  c29.unclassified-signature
      a classical signature in a baseline with no recorded lifetime. A new key
      has to say how long it lives before it can be merged.
  c29.long-lived-classical-only
      a classical signature recorded long-lived, with no post-quantum signature
      beside it in the same repository and no debt id. This is the fault: a new
      long-lived P-256 or P-384 signing key nobody agreed to.
  c29.stale-rule
      a lifetime rule for an algorithm the baseline no longer holds. The record
      shrinks as the estate migrates; it never keeps entries for what is gone.
  c29.debt-paid
      a debt entry on an asset that now has a post-quantum partner and is not
      marked unused. Remove the debt; leaving it hides the next regression.
  c29.post-quantum-removed
      a post-quantum primitive the record requires (a hybrid key wrap, a dual
      signature) is no longer in the repository's baseline.
  c29.cnsa-family-grade
      the baseline's CNSA 2.0 grading calls a post-quantum asset compliant
      without its parameter set, or at a size CNSA 2.0 does not approve. It was
      produced by a qryx that predates parameter-set grading (qryx PR 97), and
      every conclusion drawn from it is suspect.

WHAT IT DOES NOT DO

It does not check that the baseline is current: the file names the commit it was
read at, and a repository that moved since is not noticed here. Re-run
scripts/cbom-baseline.py to refresh it. It does not see what qryx cannot: qryx's
Go detectors do not read crypto/mldsa yet, so keyryx's ML-DSA-65 partner is
invisible to the baseline and is recorded as debt with that reason.
"""
from __future__ import annotations

import argparse
import json
import os
import pathlib
import re
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

import _estate as E  # noqa: E402

LIFETIMES = {"long-lived", "short-lived", "verify-only", "test-fixture"}
PQ_SIGNATURE = re.compile(r"^(ML-?DSA|SLH-?DSA|LMS|HSS|XMSS)", re.IGNORECASE)

# CNSA 2.0 approves exactly these parameter sets of the families that carry one.
APPROVED = {"ML-KEM": "1024", "ML-DSA": "87"}


def baseline_dir(estate: E.Estate) -> pathlib.Path:
    """A case plants `_cbom-baseline/` at the estate root; the self-test points the
    environment at a path of its own; a real run reads this repository's directory."""
    override = estate.root / "_cbom-baseline"
    if override.is_dir():
        return override
    env = os.environ.get("ESTATE_GATES_CBOM_BASELINE")
    if env:
        return pathlib.Path(env)
    return E.REPO_ROOT / "cbom-baseline"


def lifetimes_path(estate: E.Estate) -> pathlib.Path:
    override = estate.root / "_cbom-lifetimes.json"
    if override.exists():
        return override
    env = os.environ.get("ESTATE_GATES_CBOM_LIFETIMES")
    if env:
        return pathlib.Path(env)
    return E.REPO_ROOT / "expectations" / "cbom-lifetimes.json"


def prop(component: dict, name: str) -> str:
    for p in component.get("properties") or []:
        if p.get("name") == name:
            return str(p.get("value"))
    return ""


def primitive(component: dict) -> str:
    return (((component.get("cryptoProperties") or {}).get("algorithmProperties")) or {}).get("primitive") or ""


def classical_signatures(components: list[dict]) -> list[str]:
    """Names of the signature components qryx graded quantum-vulnerable."""
    return sorted(
        {
            c.get("name", "")
            for c in components
            if primitive(c) == "signature" and prop(c, "qryx:risk") == "quantum-vulnerable"
        }
    )


def has_pq_signature(components: list[dict]) -> bool:
    return any(PQ_SIGNATURE.match(c.get("name", "")) for c in components)


def bad_cnsa_grades(cnsa: dict) -> list[str]:
    """Post-quantum assets the baseline's CNSA grading calls compliant when CNSA 2.0 does not.

    The parameter-set grading never calls a bare family or a below-list size
    compliant, so any such row means the file came from the old grader.
    """
    out: list[str] = []
    for a in cnsa.get("assets") or []:
        if a.get("status") != "compliant":
            continue
        name = str(a.get("algorithm", ""))
        m = re.match(r"^(ML-?KEM|ML-?DSA)(?:[-_ ]?(\d+))?$", name, re.IGNORECASE)
        if not m:
            continue
        family = "ML-KEM" if "kem" in m.group(1).lower() else "ML-DSA"
        if m.group(2) != APPROVED[family]:
            out.append(f"{name} graded compliant")
    return out


def run(estate: E.Estate) -> E.Check:
    c = E.Check("C29", "estate CBOM baseline holds no new classical-only long-lived signature", estate)

    bdir = baseline_dir(estate)
    if not bdir.is_dir() or not any(bdir.glob("*.json")):
        c.missing(
            "c29.no-baseline",
            f"{bdir} holds no baseline file, so there is no CBOM to judge. This check measured nothing.",
        )
        return c

    lpath = lifetimes_path(estate)
    try:
        record = json.loads(lpath.read_text(encoding="utf-8"))
        rules: dict = record["signatures"]
        required: dict = record.get("required_post_quantum", {})
    except (OSError, json.JSONDecodeError, KeyError) as exc:
        c.missing(
            "c29.lifetimes-unreadable",
            f"{lpath} could not be read ({exc}), so no signature can be given a lifetime. "
            "This check measured nothing.",
        )
        return c

    debts = 0
    for repo in sorted(estate.repos):
        path = bdir / f"{repo}.json"
        if not path.is_file():
            c.missing(
                f"c29.baseline-missing:{repo}",
                f"{path} is not there, so {repo} has no CBOM in the baseline.",
            )
            continue
        try:
            doc = json.loads(path.read_text(encoding="utf-8"))
            components = doc["cbom"].get("components") or []
            cnsa = doc.get("cnsa") or {}
        except (OSError, json.JSONDecodeError, KeyError, AttributeError) as exc:
            c.missing(f"c29.baseline-unreadable:{repo}", f"{path} could not be read ({exc}).")
            continue

        repo_rules = rules.get(repo, {})
        sigs = classical_signatures(components)
        partner = has_pq_signature(components)
        before = len(c.findings)

        for name in sigs:
            rule = repo_rules.get(name)
            if rule is None:
                c.drift(
                    f"c29.unclassified-signature:{repo}",
                    f"{repo}: a classical {name} signature is in the baseline with no recorded lifetime.",
                    [
                        f"  Add it to expectations/cbom-lifetimes.json under {repo} with a lifetime "
                        f"({', '.join(sorted(LIFETIMES))}) and the role of the key."
                    ],
                )
                continue
            life = rule.get("lifetime")
            if life not in LIFETIMES:
                c.drift(
                    f"c29.unclassified-signature:{repo}",
                    f"{repo}: {name} is recorded with lifetime {life!r}, which is not one of {sorted(LIFETIMES)}.",
                )
                continue
            if life != "long-lived":
                continue
            in_use = partner and rule.get("pq_signature_in_use", True) is not False
            curve = f" ({rule['curve']})" if rule.get("curve") else ""
            if in_use:
                if rule.get("debt"):
                    c.drift(
                        f"c29.debt-paid:{repo}",
                        f"{repo}: {name}{curve} now has a post-quantum signature beside it, but the record still "
                        f"carries debt {rule['debt']}.",
                        ["  Remove the debt entry; leaving it hides the next regression."],
                    )
                continue
            if rule.get("debt"):
                debts += 1
                continue
            c.drift(
                f"c29.long-lived-classical-only:{repo}",
                f"{repo}: a long-lived classical-only {name}{curve} signature "
                f"({rule.get('role', 'role not recorded')}) with no post-quantum signature beside it and no recorded debt.",
                [
                    "  A signature that must still hold in ten years needs a post-quantum or hash-based "
                    "partner (ML-DSA-87, SLH-DSA) beside the classical one, or a debt id from the plan "
                    "that says why not yet."
                ],
            )

        for name in sorted(set(repo_rules) - set(sigs)):
            c.drift(
                f"c29.stale-rule:{repo}",
                f"{repo}: the record has a lifetime rule for {name}, which the baseline no longer holds.",
                ["  Remove it: the record shrinks as the estate migrates."],
            )

        for req in required.get(repo, []):
            needle = req["match"].lower()
            if not any(needle in str(comp.get("name", "")).lower() for comp in components):
                c.drift(
                    f"c29.post-quantum-removed:{repo}",
                    f"{repo}: the record requires {req['match']} ({req.get('role', 'role not recorded')}) "
                    "and the baseline no longer has it.",
                )

        bad = bad_cnsa_grades(cnsa)
        if bad:
            c.drift(
                f"c29.cnsa-family-grade:{repo}",
                f"{repo}: the baseline's CNSA 2.0 grading is from a qryx that grades a family, not a parameter set.",
                [f"  {b}" for b in bad[:10]] + ["  Regenerate with scripts/cbom-baseline.py and a qryx at or after PR 97."],
            )

        if len(c.findings) == before:
            c.ok(
                f"c29.clean:{repo}",
                f"{repo}: {len(sigs)} classical signature(s), every one recorded; baseline read at "
                f"{str(doc.get('source', {}).get('commit', '?'))[:10]}.",
            )

    if debts:
        c.note(
            f"{debts} long-lived classical-only signature(s) are recorded as debt, each with the plan id "
            "that tracks it. They are accepted for now and counted here so the number can only go down."
        )
    return c


def main() -> int:
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    E.add_common_args(p)
    args = p.parse_args()
    return run(E.estate_from_args(args)).render()


if __name__ == "__main__":
    sys.exit(main())
