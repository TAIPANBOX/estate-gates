#!/usr/bin/env python3
"""C32: the two tables of image signers agree.

WHY

`@decided 2026-12-29`, paraphrased: an image is accepted only on the signature of the
workflow of its own repository. stack-single holds who that is in the table
IMAGE_SIGNERS of install.sh; stack-k8s holds it in the ClusterImagePolicy documents
of policy/image-policy.yaml. Each repository's own gate holds its copy. Neither can
see the other, so a signer changed in one stack and not the other is an image that
installs on one and is refused on the other, or, worse, is accepted on one from a
signer the other would refuse.

WHAT IS READ

  stack-single  install.sh                  IMAGE_SIGNERS, one `name repository
                                            workflow` row per image, and the
                                            identity image_signer_for composes from
                                            a row
  stack-k8s     policy/image-policy.yaml    every ClusterImagePolicy: the image
                                            globs and the keyless identities that
                                            admit them

What is compared is the meaning, not the text: the signing repository (owner/name)
and the workflow file of each identity, for every image name under
ghcr.io/taipanbox/ that both sides list. An identity is read as a regexp anchored at
`^` whose part before `@` is literal (the form both stacks write, and a regexp that
stops after `refs/tags/v` is a prefix of the same), or as an exact `subject` URL.
stack-single's identity is composed with the printf of image_signer_for, so a change
of the account or of the path there is seen as well as a change of a row. Every
identity of an image admits it, so a second one that names another signer is a
difference too.

A name only one side lists is printed and is not a fault: each stack refuses a name
it has no signer for, so a stack that does not run an image needs no row for it.
Nothing in either file asks for the same set of names on both.

WHAT COUNTS AS A FAILURE

  c32.signer-differs   a name both sides list has another repository or workflow, or
                       more than one signer on one side
  c32.unreadable       a row or an identity in a form this check cannot read, named
                       with its line: never skipped. That includes a glob that
                       reaches images of this account in another form, an image of
                       this account admitted without a signature, and a row listed
                       twice with two signers
  c32.anchor-missing   IMAGE_SIGNERS or image_signer_for is not where this looks
  c32.table-empty      a side lists no image at all
  c32.no-common        the two sides share no name, so nothing was compared
  c32.file-missing     a file is gone

WHAT IT DOES NOT CATCH

  - The ref of an identity (`@refs/tags/v...`) and its OIDC issuer: each stack's own
    gate holds them.
  - That a published image carries the signature the tables name. That is a
    measurement of the registry.
  - That the table is what the installer or the cluster uses: each stack's own gate
    holds that (stack-single `images-are-verified.sh`, stack-k8s
    `verified-images-are-enforced.sh`).
"""

from __future__ import annotations

import argparse
import pathlib
import re
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

import _estate as E  # noqa: E402

SINGLE = ("stack-single", "install.sh")
K8S = ("stack-k8s", "policy/image-policy.yaml")
PREFIX = "ghcr.io/taipanbox/"

_ASSIGN = re.compile(r"^\s*(?:(?:declare|export|readonly|local)\s+)*IMAGE_SIGNERS\+?=")
_ROW = re.compile(r"^([a-z0-9._-]+)[ \t]+([A-Za-z0-9._-]+)[ \t]+([A-Za-z0-9._-]+\.ya?ml)$")
_GLOB = re.compile(r"^ghcr\.io/taipanbox/([a-z0-9._-]+)@sha256:\*$")
_HEAD = re.compile(r"^https://github\.com/([A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+)/\.github/workflows/([A-Za-z0-9_.-]+)$")

#: (owner/repository, workflow file)
Signer = tuple[str, str]


class Unreadable(Exception):
    """An identity this check cannot read. Its message says why."""


def _signer(form: str, value: str) -> Signer:
    """The repository and workflow an identity names. `form` is `regexp` or `exact`."""
    if form == "regexp":
        if not value.startswith("^"):
            raise Unreadable("the regexp is not anchored at its start with ^")
        if "|" in value:
            raise Unreadable("the regexp has an alternative (|), so it admits more than one identity")
        value = value[1:]
    head, at, _ = value.partition("@")
    if not at:
        raise Unreadable("it names no workflow ref (no @)")
    if form == "regexp":
        literal = []
        i = 0
        while i < len(head):
            ch = head[i]
            if ch == "\\" and i + 1 < len(head) and head[i + 1] in ".-_/":
                literal.append(head[i + 1])
                i += 2
                continue
            if ch in "\\*+?()[]{}^$":
                raise Unreadable(f"the part before @ is not literal ({ch!r}), so it can name more than one workflow")
            literal.append(ch)
            i += 1
        head = "".join(literal)
    m = _HEAD.match(head)
    if not m:
        raise Unreadable("the part before @ is not https://github.com/<owner>/<repository>/.github/workflows/<file>")
    return m.group(1), m.group(2)


class Side:
    """What one stack says: name to {signer: line}, and what could not be read."""

    def __init__(self) -> None:
        self.names: dict[str, dict[Signer, int]] = {}
        self.bad: list[tuple[int, str]] = []
        self.bad_names: set[str] = set()


# ------------------------------------------------------------- stack-single


def _function(lines: list[str], name: str) -> list[tuple[int, str]] | None:
    for i, line in enumerate(lines):
        if line.startswith(f"{name}() {{"):
            body = []
            for n in range(i + 1, len(lines)):
                if lines[n] == "}":
                    return body
                stripped = lines[n].strip()
                if stripped and not stripped.startswith("#"):
                    body.append((n + 1, stripped))
            return None
    return None


def _read_single(text: str) -> Side | str:
    """The side, or the name of the anchor that is not there."""
    lines = text.splitlines()
    starts = [i for i, line in enumerate(lines) if _ASSIGN.match(line)]
    if len(starts) != 1 or lines[starts[0]] != "IMAGE_SIGNERS='":
        return "single `IMAGE_SIGNERS='` table"
    body = _function(lines, "image_signer_for")
    if body is None:
        return "function image_signer_for"
    if not any("read -r name repo wf" in line for _, line in body):
        return "`read -r name repo wf` in image_signer_for that gives a row its fields"

    side = Side()
    rows: list[tuple[int, str, str, str]] = []
    for n in range(starts[0] + 1, len(lines)):
        if lines[n] == "'":
            break
        row = lines[n].strip()
        if not row:
            continue
        m = _ROW.match(row)
        if not m:
            side.bad.append((n + 1, f"the row {row!r} is not `name repository workflow`"))
            side.bad_names.add(row.split()[0])
            continue
        rows.append((n + 1, *m.groups()))
    else:
        return "closing quote of IMAGE_SIGNERS"

    printed = [(n, line) for n, line in body if re.search(r"\bprintf\b", line)]
    m = (
        re.match(r"""^printf '([^']*)' "\$repo" "\$(?:wf|\{wf[^"]*\})"$""", printed[0][1])
        if len(printed) == 1
        else None
    )
    if m is None or m.group(1).count("%s") != 2:
        at = printed[0][0] if printed else starts[0] + 1
        side.bad.append((at, "image_signer_for does not compose the identity with one printf of repository and workflow"))
        return side
    line_no = printed[0][0]
    template = m.group(1).removesuffix("\\n").replace("\\\\", "\\")

    listed: dict[str, tuple[str, str]] = {}
    for n, name, repo, wf in rows:
        if name in listed:
            if listed[name] != (repo, wf):
                side.bad.append((n, f"{name} is listed twice with two signers, and only the first is used"))
                side.bad_names.add(name)
            continue
        listed[name] = (repo, wf)
        first, middle, last = template.split("%s")
        identity = first + repo + middle + wf.replace(".", "\\.") + last
        try:
            side.names[name] = {_signer("regexp", identity): n}
        except Unreadable as why:
            side.bad.append((line_no, f"the identity composed for {name} (row at line {n}) cannot be read: {why}"))
            side.bad_names.add(name)
    return side


# ---------------------------------------------------------------- stack-k8s


def _scalar(raw: str) -> str:
    """One YAML scalar on one line: plain, single or double quoted."""
    raw = raw.strip()
    if raw.startswith("'"):
        m = re.match(r"^'((?:[^']|'')*)'\s*(?:#.*)?$", raw)
        if not m:
            raise Unreadable("a single-quoted value that does not close on its line")
        return m.group(1).replace("''", "'")
    if raw.startswith('"'):
        m = re.match(r'^"((?:[^"\\]|\\\\|\\")*)"\s*(?:#.*)?$', raw)
        if not m:
            raise Unreadable("a double-quoted value with an escape this check does not read")
        return re.sub(r"\\(.)", r"\1", m.group(1))
    value = re.sub(r"\s+#.*$", "", raw)
    if not value or value[0] in "[{&*|>":
        raise Unreadable("a value that is not a plain or quoted string on its line")
    return value


Lines = list[tuple[int, int, str]]  # (line number, indentation, content)


def _items(doc: Lines, key: str) -> list[tuple[int, list[Lines]]]:
    """Every `key:` among the lines, with the items of the list under it.

    Each item is its lines, the first with its `- ` taken off and its indentation
    moved to where the content starts. A key with a value on its own line, or with
    no list under it, has no items.
    """
    found = []
    for i, (n, indent, content) in enumerate(doc):
        m = re.match(rf"^(- )?{key}:(.*)$", content)
        if not m:
            continue
        base = indent + (2 if m.group(1) else 0)
        items: list[Lines] = []
        dash = None
        if not m.group(2).strip():
            for num, ind, text in doc[i + 1:]:
                if dash is None and ind >= base and text.startswith("- "):
                    dash = ind
                if dash is None or ind < dash or (ind == dash and not text.startswith("- ")):
                    break
                if ind == dash:
                    items.append([(num, ind + 2, text[2:].strip())])
                else:
                    items[-1].append((num, ind, text))
        found.append((n, items))
    return found


def _read_k8s(text: str) -> Side:
    side = Side()
    docs: list[Lines] = [[]]
    for n, line in enumerate(text.splitlines(), 1):
        stripped = line.strip()
        if line.rstrip() == "---":
            docs.append([])
        elif stripped and not stripped.startswith("#"):
            docs[-1].append((n, len(line) - len(line.lstrip(" ")), stripped))

    for doc in docs:
        if not any(content == "kind: ClusterImagePolicy" for _, _, content in doc):
            continue
        start = doc[0][0]
        names: list[str] = []
        globs = 0
        for at, items in _items(doc, "images"):
            if not items:
                side.bad.append((at, "`images:` is not a list of `- glob:` lines"))
            for item in items:
                n, _, content = item[0]
                if len(item) != 1 or not content.startswith("glob:"):
                    side.bad.append((n, "an image that is not one `- glob:` line"))
                    continue
                globs += 1
                try:
                    glob = _scalar(content[len("glob:"):])
                except Unreadable as why:
                    side.bad.append((n, f"the glob cannot be read: {why}"))
                    continue
                m = _GLOB.match(glob)
                if m:
                    names.append(m.group(1))
                elif "*" in glob or "taipanbox" in glob.lower():
                    side.bad.append((n, f"the glob {glob!r} is not {PREFIX}<name>@sha256:*"))
        if not globs:
            side.bad.append((start, "a ClusterImagePolicy whose images this check cannot read"))
            continue
        if not names:
            continue

        who = ", ".join(names)
        signers: dict[Signer, int] = {}
        readable = True
        identities = 0
        for _, authorities in _items(doc, "authorities"):
            for authority in authorities:
                level = authority[0][1]
                keys = {c.split(":", 1)[0] for _, ind, c in authority if ind == level}
                if "keyless" not in keys or keys & {"static", "key"}:
                    side.bad.append((authority[0][0], f"{who}: an authority that is not a keyless identity admits it"))
                    readable = False
                    continue
                for at, items in _items(authority, "identities"):
                    if not items:
                        side.bad.append((at, f"{who}: `identities:` is not a list"))
                        readable = False
                    for item in items:
                        identities += 1
                        subjects = [(n, c) for n, _, c in item if re.match(r"^(subject|subjectRegExp):", c)]
                        if len(subjects) != 1:
                            side.bad.append((item[0][0], f"{who}: an identity without exactly one `subject` or `subjectRegExp`"))
                            readable = False
                            continue
                        n, content = subjects[0]
                        key, _, raw = content.partition(":")
                        try:
                            signers[_signer("exact" if key == "subject" else "regexp", _scalar(raw))] = n
                        except Unreadable as why:
                            side.bad.append((n, f"the identity of {who} cannot be read: {why}"))
                            readable = False
        if not identities and readable:
            side.bad.append((start, f"{who}: no identity this check can read admits it"))
            readable = False
        for name in names:
            if not readable:
                side.bad_names.add(name)
            side.names.setdefault(name, {}).update(signers)
    return side


# --------------------------------------------------------------------- run


def _say(signers: dict[Signer, int]) -> str:
    return "; ".join(f"{repo} {wf} (line {n})" for (repo, wf), n in sorted(signers.items()))


def run(estate: E.Estate) -> E.Check:
    c = E.Check("C32", "the two tables of image signers agree", estate)
    sides: list[Side] = []

    for (repo, path), read in ((SINGLE, _read_single), (K8S, _read_k8s)):
        where = estate.where(repo, path)
        try:
            text = estate.read_text(repo, path)
        except E.Missing:
            c.missing(
                "c32.file-missing",
                f"{where} is gone, so the image signers of {repo} were not compared with anything.",
            )
            continue
        except E.Unavailable as u:
            c.unavailable(f"c32.unavailable:{repo}", str(u))
            continue
        side = read(text)
        if isinstance(side, str):
            c.missing(
                "c32.anchor-missing",
                f"{where} has no {side}, so the image signers of {repo} were not compared with anything.",
            )
            continue
        for n, why in side.bad:
            c.drift("c32.unreadable", f"{where} line {n}: {why}.")
        if not side.names and not side.bad:
            c.missing(
                "c32.table-empty",
                f"{where} lists no image under {PREFIX}, so nothing was measured about {repo}.",
            )
            continue
        sides.append(side)

    # Every side that was not read has said why, above.
    if len(sides) < 2:
        return c

    single, k8s = sides
    place_single, place_k8s = estate.where(*SINGLE), estate.where(*K8S)
    unread = single.bad_names | k8s.bad_names
    for side, other, place in ((single, k8s, place_single), (k8s, single, place_k8s)):
        only = sorted(set(side.names) - set(other.names) - unread)
        if only:
            c.note(f"listed only in {place}, so not compared and not a fault: {', '.join(only)}")

    common = sorted((set(single.names) & set(k8s.names)) - unread)
    if not common:
        c.missing(
            "c32.no-common",
            f"{place_single} and {place_k8s} have no image name in common that could be read, "
            f"so nothing was compared.",
        )
        return c

    agree = []
    for name in common:
        if set(single.names[name]) == set(k8s.names[name]):
            agree.append(name)
            continue
        c.drift(
            "c32.signer-differs",
            f"{name}: the two stacks do not accept the same signer, so one installs what the other refuses.",
            [
                f"  {place_single}: {_say(single.names[name])}",
                f"  {place_k8s}: {_say(k8s.names[name])}",
            ],
        )
    if agree:
        c.ok(
            "c32.signers",
            f"{len(agree)} of {len(common)} image names both stacks list name the same repository "
            f"and workflow: {', '.join(agree)}.",
        )
    return c


def main() -> int:
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    E.add_common_args(p)
    args = p.parse_args()
    estate = E.estate_from_args(args)
    return run(estate).render()


if __name__ == "__main__":
    sys.exit(main())
