#!/usr/bin/env python3
"""C31: only four client keys may be shared, each narrowed to the agents it serves.

WHY

tokenfuse invariant 159 (tokenfuse#582) refuses a client key that may speak for more
than one agent unless its map entry says `"shared": true`. A shared key is the escape
hatch: whoever holds it speaks as any agent it names. Both launchers mint one key per
agent and mark shared only the processes that speak for many agents and are none of
them: `drills` and `drills-broker` (the fire drills, `agent://mockryx.local/...` and
the one ungranted rehearsal id), `broker` (the MCP broker relaying the agents' tokens,
`agent://<trust domain>/agents/...`) and `costcrew` (the crew's runner,
`agent://<trust domain>/costcrew/...`; CostCrew v0.12.0 has no per-analyst key).
Each launcher's own gate holds its own list. Neither sees that the other mints a
fifth, or that a pattern grew to `agent://*`, and that is the day one key can spend as
any agent of either stack. So the allowed set lives here, once.

WHAT IS READ

  stack-k8s     lib/identity-mint.sh   the IDM_SHARED_IDS list and every key entry the
                                       printf of the minted map writes
  stack-single  install.sh             every `mint_key_entry <id> <unit> <agents>` call
                                       (the drills' agent lists resolved from their
                                       variables) and the drills-broker binding
  stack-single  scripts/a-key-speaks-for-one-agent.sh   its SHARED_OK set

A stack-single entry is shared when it names more than one agent or a pattern: that is
what its mint_key_entry does. A stack-single `broker` that names the operator agent
alone is not shared and is narrower than the cluster's; it is fine.

WHAT COUNTS AS A FAILURE

  c31.not-allowed       an entry marked shared whose key id is not one of the four
  c31.too-wide          a shared entry names `*`, `agent://*`, a wildcard domain, or an
                        agent outside the namespace its key may serve
  c31.allow-list-wider  a launcher's own allow-list holds a key id this check does not
  c31.unmarked-many     a cluster entry names a pattern or several agents and is not
                        marked shared (the gateway would refuse the map)
  c31.anchor-missing    a thing to read is not in its file
  c31.file-missing      a file is gone

WHAT IT DOES NOT CATCH

  - A map an operator writes by hand; each launcher's preflight asks the pinned gateway.
  - Whether the gateway enforces `shared`; tokenfuse's own gate and each launcher's live
    CI run do.
  - Once CostCrew mints a key per analyst, `costcrew` leaves ALLOWED here.
"""

from __future__ import annotations

import argparse
import pathlib
import re
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

import _estate as E  # noqa: E402

# key id -> (domains the agents may sit in, path prefix the agent must start with or None).
# A domain written as a placeholder (`%s`, `$MINT_DOMAIN`) is the box's own trust domain.
OWN = "<own>"
ALLOWED: dict[str, tuple[frozenset[str], str | None]] = {
    "drills": (frozenset({"mockryx.local"}), None),
    "drills-broker": (frozenset({"mockryx.local", "ungranted.invalid"}), None),
    "broker": (frozenset({OWN}), "agents/"),
    "costcrew": (frozenset({OWN}), "costcrew/"),
}

K8S = ("stack-k8s", "lib/identity-mint.sh")
SINGLE = ("stack-single", "install.sh")
SINGLE_GATE = ("stack-single", "scripts/a-key-speaks-for-one-agent.sh")

_K8S_ENTRY = re.compile(r'\{"key_id":"([^"]+)"[^{}]*?"agents":\[([^\]]*)\]')
_K8S_SHARED = re.compile(r'"shared":true')
_SINGLE_CALL = re.compile(r'mint_key_entry\s+([a-z][a-z-]*)\s+([a-z][a-z-]*)\s+(.+?)(?:\)"|$)', re.M)
_AGENT = re.compile(r'agent://[^"\s)\]]+|"\*"')
_VAR = re.compile(r'^(MINT_DRILL_AGENTS|MINT_DRILLS_BROKER_AGENTS)="([^"]*)"', re.M)


def _split(agent: str) -> tuple[str, str] | None:
    m = re.fullmatch(r"agent://([^/]+)/(.*)", agent)
    return (m.group(1), m.group(2)) if m else None


def _own(domain: str) -> bool:
    return domain.startswith("%s") or domain.startswith("$")


def _too_wide(kid: str, agents: list[str]) -> str | None:
    """Why this shared entry is wider than its key may be, or None."""
    domains, prefix = ALLOWED[kid]
    for a in agents:
        a = a.strip('"')
        parts = _split(a)
        if a in ("*", "agent://*") or parts is None:
            return f"names {a!r}, which is every agent"
        domain, path = parts
        kind = OWN if _own(domain) else domain
        if kind not in domains:
            return f"names {a!r}, a domain a {kid} key may not serve"
        if prefix is not None and not path.startswith(prefix):
            return f"names {a!r}, outside {prefix}"
    return None


def _read(estate, c, repo_path):
    repo, path = repo_path
    try:
        return estate.read_text(repo, path)
    except E.Missing:
        c.missing("c31.file-missing", f"{estate.where(repo, path)} is gone, so the shared keys of {repo} were not compared with anything.")
    except E.Unavailable as u:
        c.unavailable(f"c31.unavailable:{repo}", str(u))
    return None


def _judge(c, place, entries):
    """entries: (key id, agents, shared). Judges the shared ones."""
    n = 0
    for kid, agents, shared in entries:
        many = len(agents) > 1 or any("*" in a for a in agents)
        if not shared:
            continue
        n += 1
        if kid not in ALLOWED:
            c.drift("c31.not-allowed", f"{place}: key {kid!r} is marked shared, and only {', '.join(sorted(ALLOWED))} may be.", [f"  {place}: {kid} {agents}"])
        else:
            why = _too_wide(kid, agents)
            if why:
                c.drift("c31.too-wide", f"{place}: shared key {kid!r} {why}.", [f"  {place}: {kid} {agents}"])
    return n


def run(estate: E.Estate) -> E.Check:
    c = E.Check("C31", "only four client keys are shared, each narrowed to its agents", estate)
    judged = 0

    k8s = _read(estate, c, K8S)
    if k8s is not None:
        place = estate.where(*K8S)
        entries = []
        for m in _K8S_ENTRY.finditer(k8s):
            body = m.group(0)
            agents = [a.strip() for a in m.group(2).split(",") if a.strip()]
            shared = bool(_K8S_SHARED.search(body))
            entries.append((m.group(1), agents, shared))
            if not shared and (len(agents) > 1 or any("*" in a for a in agents)):
                c.drift("c31.unmarked-many", f"{place}: key {m.group(1)!r} names {agents} and is not marked shared.", [f"  {place}: {m.group(1)}"])
        listed = re.search(r'^IDM_SHARED_IDS="([^"]*)"', k8s, re.M)
        if not entries or listed is None:
            c.missing("c31.anchor-missing", f"{place} holds no minted key entry or no IDM_SHARED_IDS, so its shared keys were not compared with anything.")
        else:
            for kid in listed.group(1).split():
                if kid not in ALLOWED:
                    c.drift("c31.allow-list-wider", f"{place}: IDM_SHARED_IDS allows {kid!r}, and only {', '.join(sorted(ALLOWED))} may be shared.", [f"  {place}"])
            judged += _judge(c, place, entries)

    single = _read(estate, c, SINGLE)
    if single is not None:
        place = estate.where(*SINGLE)
        variables = {m.group(1): _AGENT.findall(m.group(2)) for m in _VAR.finditer(single)}
        entries = []
        for m in _SINGLE_CALL.finditer(single):
            agents = []
            for tok in re.findall(r'\$(MINT_[A-Z_]+)|(agent://[^"\s)]+)', m.group(3)):
                agents += variables.get(tok[0], []) if tok[0] else [tok[1]]
            if agents:
                entries.append((m.group(1), agents, len(agents) > 1 or any("*" in a for a in agents)))
        brokers = variables.get("MINT_DRILLS_BROKER_AGENTS")
        if brokers:
            entries.append(("drills-broker", brokers, len(brokers) > 1))
        if not entries or not brokers:
            c.missing("c31.anchor-missing", f"{place} has no mint_key_entry call or no MINT_DRILLS_BROKER_AGENTS, so its shared keys were not compared with anything.")
        else:
            judged += _judge(c, place, entries)

    gate = _read(estate, c, SINGLE_GATE)
    if gate is not None:
        place = estate.where(*SINGLE_GATE)
        m = re.search(r"SHARED_OK\s*=\s*\{([^}]*)\}", gate)
        if m is None:
            c.missing("c31.anchor-missing", f"{place} has no SHARED_OK set, so the allow-list of stack-single was not compared with anything.")
        else:
            for kid in re.findall(r'"([^"]+)"', m.group(1)):
                if kid not in ALLOWED:
                    c.drift("c31.allow-list-wider", f"{place}: SHARED_OK allows {kid!r}, and only {', '.join(sorted(ALLOWED))} may be shared.", [f"  {place}"])

    if judged:
        c.ok("c31.shared", f"{judged} shared key entries across both launchers are among {', '.join(sorted(ALLOWED))} and inside their patterns.")
    return c


def main() -> int:
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    E.add_common_args(p)
    args = p.parse_args()
    estate = E.estate_from_args(args)
    return run(estate).render()


if __name__ == "__main__":
    sys.exit(main())
