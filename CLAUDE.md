# CLAUDE.md, working instructions for estate-gates

These instructions apply to any model working in this repo. Read this file
before changing anything. It holds process and invariants only: **no status.**
Status goes stale, and a stale instruction file is worse than none. For what
the checks found, run them.

## What this repo is

The cross-repo gate suite. Checks that each compare two or more OTHER
repositories in the estate, plus a self-test that proves each of them can
fail. How many there are is not written here: it is a number that moves, and
this file holds no status. There is no list anywhere: `run-gates.py` and
`selftest.py` both DISCOVER the gate files in `gates/`, which is the only
arrangement in which the two cannot disagree about what exists.

**It is the only repository allowed to know about more than one repository at
once**, and that is its whole reason to exist. Every other repo in the estate
gates itself well and none of them can see the space between them, which is
where the estate's real defects have lived.

## Read before you change anything

1. `README.md`, in full. It states the two rules, what each check does, and
   what is deliberately not covered. The last of those is the part people
   assume rather than read.
2. `selftest.py`. Understand the mutation harness before adding a check,
   because a check without a mutation will not get past it.
3. `selftest/fixture.py`, the miniature estate everything is proved against.
4. `expectations/deployment-parity.json`, which is a decision record, not
   configuration.

## This repository READS other repositories and never writes to them

Never edit, commit to, or push a sibling checkout from here. When a check
finds drift, the fix belongs in the repository that drifted, opened as its own
change with its own review. A gate that fixes what it measures is a gate
measuring its own output.

Prefer `--mode ref --ref origin/main` when correctness matters. Sibling
working trees may be mid-edit by somebody else, and a finding read out of
somebody's uncommitted work is a finding they did not make yet.

## The working loop

1. Branch off `main`, one logical increment per branch.
2. Run the gates below. All must pass.
3. Commit with Conventional Commits. End the message with the standard
   co-author trailer naming the model that actually did the work.
4. Push the branch, open a PR with `gh`.
5. Wait for CI to go green.
6. **Ask the user before merging.** Do not self-merge.

## Gates

```sh
./selftest.py
./scripts/no-long-dashes.sh --prove
./scripts/features-are-bound.sh --prove
(cd tools/secretscan && go test -count=1 ./... && go run . -C ../.. tree)
(cd tools/diffcover && go test -race -count=1 ./...)
./run-gates.py --mode ref --ref origin/main
```

CI runs every line above except the last, then `./run-gates.py --mode clone`.
Only that last one is allowed to be red: it is a report about the estate.

The vulnerability scan has its own workflow and its own teeth, because it needs
real tools and the network (invariant 32). On a machine that has the four
pinned tools: `python3 scripts/vuln-scan-selftest.py`, then
`python3 scripts/vuln-scan.py`. Nothing is installed from here; the tool list
is in the docstring of `scripts/vuln-scan.py` and the workflow installs it.

## Hard invariants

Each carries how it is held today. Use `(gate: ...)`, `(test: ...)`,
`(partly gated: ...)` or `(not enforced)`, and use the weakest one that is
true. An invariant with no check, written as though it had one, is worse than
an absent invariant.

1. **Every check must be proven capable of failing.** A check that cannot fail
   is worse than no check, because it reports green forever and somebody
   trusts it. `selftest.py` builds a miniature estate, breaks one thing at a
   time, and requires the matching finding to fire. It also reads every gate's
   AST for `c.drift(...)` and `c.missing(...)` calls, so a FAIL path added
   without a mutation fails the self-test, and a mutation left behind for a
   finding that no longer exists fails it too.

   **Where a check ANDs, or claims to be stricter than the obvious
   comparison, one case is not enough.** C2 had a single mutation that renamed
   a field, and rewriting C2 to compare tokens instead of bytes left every
   mutation firing and the self-test green while the check had stopped
   enforcing the byte-identity its own docstring argues for. A mutation a
   WEAKENED check still catches proves the check runs, not that it checks.
   *(gate: `selftest.py`; verified by adding a `c.drift` with no mutation,
   which fails it, and by weakening C2 two ways, both of which now fail it)*

2. **A check whose subject has vanished fails loudly.** A missing file, an
   absent repository or an anchor that matches nothing is a red naming what
   disappeared, never a skip and never a pass. `_estate.Missing` exists so
   those three arrive at the same place, and `Check.verdict` returns red for a
   check that produced no findings at all.
   *(gate: `selftest.py`; twelve of the mutations delete a subject or rename
   an anchor)*

3. **A repository nobody could read is never reported as agreement.** Distinct
   from invariant 2: this is about the RUN, not the estate. An unreadable repo
   downgrades its check to PARTIAL, names itself in the summary, and gives the
   run its own exit code. Only repositories `estate.json` records as having no
   public remote may end a run at exit 3.

   The distinction has teeth in both directions. C5 used to report
   `too-few-deployments` as red when all three deployment repos were merely
   unreachable, which said the estate was broken when the truth was that
   nothing had looked.
   *(gate: `selftest.py` removes taipan and requires PARTIAL plus a
   NOT MEASURED line, and separately produces all four of the runner's exit
   codes from real runs. Exit 3 had never been returned by anything until that
   test was written, because every real run so far had also found drift, and
   CI reads the exit code and nothing else.)*

4. **Every failure names BOTH SIDES, with a path a reader can open.** A
   finding that says two things disagree without saying where they live is a
   search task, and a reader who has to go looking will stop reading.
   *(not enforced: this is prose in every message and nothing checks it. The
   nearest structural help is that `Estate.where` exists and takes both a repo
   and a path, so the easy thing to write is the correct thing.)*

5. **Nothing here writes to another repository.** This suite reads. The fix
   for a finding belongs in the repository that drifted.
   *(not enforced: no check opens a file for writing outside this repo today,
   and nothing stops one being added)*

6. **The output says what it read.** Every run prints its mode, and C3 prints
   which of its two sources it used. A comparison whose reader does not know
   what was compared is one somebody will quote wrongly later.
   *(partly gated: `Check.render` always prints `estate.label()`, so the mode
   cannot be omitted. C3's mode line is a `c.note` call that nothing enforces.)*

7. **A divergence between the three deployments is either recorded with a
   reason or red.** And an expectation recorded for a divergence that no
   longer exists is red as well, so the file cannot become a graveyard.
   stack-single's routines are loops named in its `components.json`, held
   against its compose services and the profiles its installer starts. Its
   scheduler check reads scheduling forms, not service
   ordering under `docker.service.d`: the latter falsely fired in the
   2026-09-19 estate run. The self-test fixture includes that non-fault and
   plants `crontab -l` as the fault that must still fire. It also removes the
   manifest's routine map, a declared routine's service, one declared routine
   and the started profile.
   *(gate: `gates/c5-deployment-parity.py`; verified by four unrecorded
   divergences, one per fact family, and by one stale expectation)*

8. **Dependency-free.** python3, bash and git. The estate's gate scripts are
   dependency-free by conviction, and a suite that needs `pip install` before
   it can say the estate is broken is a suite that runs less often.
   One exception, by decision: `tools/secretscan` is Go, standard library
   only, because it runs as a pre-push hook in repositories of every language
   and has to be one static binary with nothing to install beside it
   (`@decided 2026-10-09`: the secret gate is one Go tool in this repository).
   `tools/diffcover` is Go and standard library only for the same reason: it
   is one binary that a caller builds from a pinned commit.
   *(not enforced: no import outside the standard library today, and neither
   `tools/secretscan/go.mod` nor `tools/diffcover/go.mod` has a require line)*

9. **Nothing metered.** This repository is public, so standard-runner Actions
   minutes and the nightly cron cost nothing. A matrix, a larger runner, a
   self-hosted runner or any paid service is a spending decision and needs the
   user's agreement first, in advance.
   *(not enforced: the reason is written at the top of the workflow, where
   somebody about to add a matrix will read it)*

10. **No long dashes** anywhere in this repository.
    *(gate: `scripts/no-long-dashes.sh`, which decodes bytes in python rather
    than trusting a grep build; `--prove` plants one and requires itself to
    find it)*

## Decisions that have no gate yet

This list is debt, and it is here to stay visible rather than to be tidy.

**Held by this file alone: invariants 4, 5, 8 and 9.**

- **The fixture is not the estate.** `selftest.py` proves the machinery: each
  check can see a break, can pass a clean estate, and fails loudly on a
  missing subject. It does NOT prove that the shapes in
  `selftest/fixture.py` still resemble the real repositories. What catches an
  anchor going stale in the real estate is the nightly run, where an anchor
  that matches nothing is a FAIL by construction. Keep it that way: an anchor
  that degrades to a skip would make the fixture the only thing being
  measured.
- **There is no coverage check.** Nothing links "repositories in
  `estate.json`" to "repositories some gate actually reads". A repository
  could join the estate and be covered by nothing. The honest fix is for each
  gate to report the repos it touched and for the runner to compare that with
  the registry; it is not built.
- **`expectations/deployment-parity.json` is @claude throughout.** Every
  reason in it is my reading of the three deployment repositories on
  2026-08-06, not a decision anybody stated. Several entries say plainly that
  the divergence is a gap rather than a decision. Do not promote any of them
  to `@decided` without a decision the owner actually made, and do not quietly
  reword one into sounding decided.
- **C4's Rust, Go and Python parsers are anchors, not compilers.** Each is
  narrow on purpose and each fails loudly when it stops matching, which is the
  best available answer, not a good one. The real answer is what tokenfuse is
  doing with `contracts/tokenfuse-constants.json`: a producer that PUBLISHES
  its vocabulary as a generated artifact needs no parser at all. Every time a
  repository does that, delete the parser here.

## Standing rule

An approved architecture decision is **not finished** until it is two things:
a numbered invariant in this file, and a gate in a script if it can be checked
structurally. Until then it is a document, and documents do not stop code.

## Escalate, do not push through

Stop and tell the user, then wait:

- Weakening a check so that a red run goes green. A red here is a finding
  about the estate, and the fix is in the repository that drifted. This is the
  one change that would make this repository worthless.
- Adding a matrix, a larger runner, or any metered service to the workflow.
- Recording a new divergence in `expectations/deployment-parity.json` as
  DELIBERATE when it might be a gap. Recording it as a gap needs nobody;
  calling it a decision is a claim about what somebody decided.
- Changing an `agreed` value in the expectations file. That is a statement
  about what the product is, not a way to make a check pass.

## Conventions

- **No long dashes** anywhere: not in code, docs, JSON, commit messages or PR
  bodies. Use a comma, a colon, parentheses, or a short hyphen.
- Nothing paid or metered gets enabled without telling the user first and
  getting agreement.
- Do not delete or revoke keys, tokens or certificates on your own initiative.

11. **A check about a trust boundary belongs on the side that can see across
    it.** wardryx believes `chain_proven` and says so in its own comment. That
    is the right design: a PDP deciding at 3.2 ms p50 must not verify a
    signature per decision. It also means no amount of care inside wardryx can
    tell a verified claim from an asserted one, because the evidence is in
    another repository.

    This repository is where that evidence meets the claim, and C11 is the
    shape: for every producer, does the file that asserts also call. It
    generalises past this one field. Any time a plane documents "the caller is
    believed here", ask what would notice a caller who lied, and if the answer
    is nothing, the check belongs in this repository rather than in either of
    theirs. *(gate: `gates/c11-proven-means-verified.py`, with three cases in
    `selftest.py`: an assertion with no verifier, a verifier left in an import
    and a comment with the call gone, and the field vanishing from the estate
    entirely, which is the "measured nothing" answer rather than a clean one.)*

12. **A gate the runner can call is not a gate a person can run, and the
    self-test could not tell the difference.** `run-gates.py` imports each gate
    and calls its `run(estate)` directly, so a gate whose own `main()` is broken
    works perfectly through the runner. Measured 2026-08-26: C8, C9 and C10 all
    called `Estate.run_one`, a method that does not exist. All three shipped,
    all three read as `clean` in every summary this repository ever printed, and
    every single-gate invocation in the README raised `AttributeError`. The
    mutation harness could not see it either, because it proves what a gate
    FINDS and this is about whether the gate can be started at all.

    So the self-test now runs each gate file as a subprocess against the clean
    fixture and requires **exactly** `EXIT_CLEAN`. Exactly, and this is the
    point: the first version of the check accepted any exit code a gate is
    allowed to produce, an uncaught Python exception exits 1, and 1 is
    `EXIT_DRIFT`. It passed with C9's crash planted back in. A check that
    accepts the failure it was written to catch is worse than none, because it
    reports that the question was asked.

    **And neither the runner nor the self-test carries a list any more.** Both
    discover `gates/c<N>-*.py`. A literal list is a second place a gate has to
    be registered, and the failure it invites is the silent one: a gate added to
    `gates/` and forgotten in the list never runs, while the summary says every
    gate is clean because it counted the ones it knew about. That is the same
    shape this suite exists to find in other repositories, and 2026-08-26 found
    it four times across the estate before finding it here.
    *(test: `selftest.py`, the standalone-invocation check, proved red by
    planting C9's original `run_one` call back in. The discovery is proved by
    dropping a twelfth gate file into `gates/` and watching the summary count
    twelve.)*

13. **A member the record plane has never heard of is not refused, it is
    ERASED.** C8 asks whether every event TYPE has an answer at the store. This
    asks it of the envelope's MEMBERS, and the failure is worse, because a
    member has no refusal path at all: trailryx partitions every member into a
    typed list that is kept and a payload plane that a per-event key destroys,
    and its own rule says "a member this version has never seen is by definition
    something this version cannot classify". So an unknown member is filed in
    the erasable half, silently, and nothing counts it.

    Found on 2026-08-26: `delegation_proof`, SPEC 5.2, in the v0.2 and v0.3
    envelopes and emitted by tokenfuse from that day. It records that the
    `on_behalf_of` chain was PROVED. The chain is typed and kept; the proof went
    to the erasable plane. SPEC 5.2 reads a chain with no proof beside it as NOT
    proven, so a routine erasure turns a proven chain into an unproven one, in
    the store whose whole claim is that nobody can quietly alter what it holds.
    5.2 spends a MUST on exactly that downgrade.

    The sharpest part is that the identical argument had been made INSIDE
    tokenfuse the same day, against putting the proof in `data`, and accepted
    there. Nobody checked whether the store one repository over made the same
    mistake for the same reason. That distance is what this suite is for.

    **Coverage, never which answer.** Payload is right for most members and is
    the only correct answer for `data`. The rule is that an answer EXISTS: a
    member is consumed into typed metadata, or named in the mapper's own
    plane-boundary passage with the reason it belongs in the erasable half.

    **Subjects come from the SCHEMA files, unioned across every version**, so a
    member added in a newer envelope is a subject the day it lands rather than
    the day somebody remembers this file. Finding no schema, or no members, is a
    finding and not a pass.
    *(gate: `gates/c12-envelope-members-have-a-plane.py`, four mutations in
    `selftest.py` covering the missing decision, a mention outside the passage
    that decides, the anchors going away, and the schemas going away)*

14. **A gate that reads TEXT will one day read prose that disagrees with it.**
    C11 counted literal `chain_proven: true` and missed the real doors, which
    set the value from a match arm; on 2026-08-26 it was changed to count
    mentions, and on 2026-08-27 it reported tokenfuse's `agent_event.rs` as a
    file asserting a proved chain with nothing behind it. The only occurrence
    there is a doc comment ARGUING AGAINST the boolean: "`chain_proven: true`
    says trust me, something checked". A comment that disagrees with the pattern
    was read as the pattern, one day after the opposite mistake.

    Both directions have the same cause: the subject is CODE, and text is not
    code. `code_only()` strips comments before either check runs, and it is
    deliberately crude rather than a parser, because the only direction it can
    err in is seeing LESS, which makes this gate fire less rather than more, and
    the mention count that guards against seeing nothing at all runs on the same
    stripped text.

    **The case for it lives in the fixture, not in the mutations.** An overeager
    gate is not a red path, so no mutation can express it: the proof is that the
    BASELINE passes. The prose sits in a fixture file that calls no verifier, on
    ONE line, and both of those matter. In a file that calls a verifier the case
    proves nothing, because the verifier check would pass anyway; split across
    two lines the needle stops matching, which is the same split-needle trap
    this estate hit in a teeth harness the day before.
    *(proved by removing `code_only` and watching the baseline go red with the
    exact sentence the real estate produced)*

15. **A rule written once and applied twice needs a third party to compare the
    two applications, and the thing they disagree about may be a UNIT rather
    than a value.** agent-passport SPEC 5.1 caps the `on_behalf_of` chain at 32
    entries. SPEC 5.3 maps `on_behalf_of = [sub] + reverse(act)`, so a producer
    reading a token bounds an ACTOR list while every consumer bounds a CHAIN,
    and the two are one apart.

    Measured 2026-08-27: both producers had applied the 32 to the actors. A
    token carrying 32 actors verified at the door and every record it produced
    was refused by the v0.2 and v0.3 schemas, by `chain.Validate` and by
    `agent-conform -chain`, with `maxItems: got 33, want 32`. The enforcement
    point reported success and the audit trail it existed to leave did not
    exist.

    **Every number in the estate read 32.** That is the part worth keeping. C3
    compares values, and a value comparison would have reported agreement all
    day. What disagreed was what the number counted, which is a fact about two
    files that no single repository may hold open at once.

    So the check asks a different question of a producer: a file that maps an
    `act` claim into a chain bounds two quantities and must state two numbers,
    with the second DERIVED from the first rather than retyped. That question
    does not depend on the cap anchor matching, which is what stops a rename
    from switching the check off in silence.
    A Rust cap re-exported from another crate is read through the source
    crate's Cargo dependency and the target crate's exported constant; a
    same-named constant elsewhere does not establish the compiled bound.
    *(gate: `gates/c13-delegation-cap.py`, with twenty-one cases across
    fourteen findings in `selftest.py`: the SPEC's sentence reworded, its heading gone, the cap
    stated twice, the SPEC deleted, the unit changed from entries to hops, a
    vendored schema bounding one lower, a consumer declaring the member and
    bounding nothing, the member renamed out of every schema in the estate,
    every cap renamed out of the anchor, a cap set to something unevaluable,
    four broken Rust alias links (dependency, workspace path, export,
    nonstandard library path),
    the record's cap drifting below the SPEC, the actor bound set equal to the
    entry bound, the actor bound retyped as a literal, the actor bound removed
    from a mapping file, the `Act` declaration renamed everywhere, and a
    repository whose `.git` is gone, which must say it could not look rather
    than report an estate with nothing in it.

    Proved against the real estate rather than only against the fixture: run at
    `origin/main` as it stood before the fixes it names both producers, and run
    against the estate after them it reports 18 comparisons and no
    disagreement.)*

16. **Some rules cannot be shared, so they are answered from one TABLE, and a
    vendored table is the table.** `agent-stack-go/chain` holds what the record
    accepts of a delegation chain; `agent-stack-go/delegation` is a door that
    `deps-layering.sh` forbids from importing it; `tokenfuse/crates/delegation`
    is a third implementation in another language with no seam to either. The
    rules exist three times by construction.

    Three of them were found disagreeing on 2026-08-27, in one afternoon. Prose
    did not hold them and a source-reading gate could not: **a regex over two
    languages says a rule is MENTIONED, never that it ANSWERS.** The answer was
    a table each implementation RUNS, which a comment cannot satisfy, and it
    found two further disagreements on its first run, both in an assembler
    neither door could reach.

    **A table only holds while every copy of it is the same table.** Let one
    drift and each implementation passes its own copy, and the estate is back
    where it started with a green check on top.

    Copies are found by `$source`, which every canonical table carries and which
    names its own path, so a new language vendoring one is checked the day it
    lands. C6 does this job for the hash vectors through a hand-written COPIES
    list; this is that check with the list taken out.

    **A copy nobody runs is a copy that proves nothing**, and byte-identical
    copies of a table nobody reads are files that agree about nothing. Worse,
    this gate keeping them byte-perfect is what makes that look like agreement.
    So every copy must also be NAMED from a file carrying a test declaration in
    its own language: `#[test]`, `func Test`, `def test_`. A path called
    `tests/` proves where a file sits; a declaration proves a suite enters it.

    The name, and not a name that merely starts with it. The first draft grepped
    for the file name, and `chain-verdict-vectors.json.disabled` contains it as
    a substring, so a disabled reference read as a live one and the mutation
    that renamed it stayed silent.

    **The distance still left, stated rather than implied away:** this proves a
    test file OPENS the table, not that it asserts every case in it. Nothing a
    read-only gate can do reaches further, since it would have to run another
    repository's suite and this one reads `git show` and builds nothing. What it
    does close is the shape that actually happens: a table vendored during a
    migration, wired to nothing, and read by a reviewer as proof of an agreement
    it never had.
    *(gate: `gates/c14-vendored-tables-are-the-table.py`. Six mutations: a copy
    that answers a case differently, a copy that drifts without changing any
    answer, the canonical moving away from the path its copies name, and the
    marker going away entirely)*

17. **Discovery cannot miss a new copy and cannot notice a removed one, so a
    found set needs a stated COUNT beside it.** C6 held four copies of the chain
    vectors in a hand-written list, which goes stale in the direction that
    matters: a fifth language pins them, nobody adds a row, and the gate reports
    agreement among the four it knew about. Copies are now FOUND, by the thing
    that makes a copy a copy, which is that it quotes one of the canonical
    hashes. A 64-hex digest appears nowhere by accident.

    That trade is not free, and the harness charged for it twice in one sitting.

    **A language that STOPS pinning the vectors simply is not found**, and its
    implementation goes unchecked in silence. So the count is stated and the
    discovered number must equal it: removing a copy is allowed, doing it
    silently is not. Same bargain `readme-numbers.sh` makes, and the reason it
    works is that somebody has to edit the number deliberately.

    **The first draft probed with ONE hash.** A mutation changing that hash in a
    copy made the copy vanish from the search instead of disagreeing, so the
    check written to catch a drifting hash was blind to a drift in the hash it
    searched by. It probes with all of them now.

    **And a copy the gate cannot READ is a finding, never a skip.** A fifth
    language in a form with no extractor must go red: reporting agreement about
    the four it can read is the silence this check exists to end.

    One FAIL path died in the move and was REMOVED rather than kept. `Missing`
    on a discovered path is unreachable by construction, since the path came out
    of a grep over that same tree, and a FAIL path nothing can produce is a
    label rather than a check.
    *(gate: `gates/c6-chain-vectors.py`. Mutations: a language quietly stops
    pinning, a fifth language in a form the gate cannot read, and every hash
    blanked in every copy so the discovery finds nothing at all)*

18. **A gate that compares deployments WITH EACH OTHER cannot see a component
    absent from all of them, so the subjects come from the registry and not
    from a list in the expectations file.** C5's four fact families all ask
    "do the three deployments agree", and its services family asked it against
    a hand-written `agreed` list of eight names. A component nobody installs is
    not a disagreement between deployments, so it is invisible to the one gate
    whose stated subject is which components come up.

    That is not hypothetical. vouchryx entered the estate on 2026-08-26 as the
    delegation plane's issuer and revocation list, was added to `estate.json`
    and to SPEC 6.2 the same day, and no deployment installed it. Every family
    stayed green. It was installable by nothing for nineteen hours, and
    stack-up's `--with-delegation` closed it the same day this check found it,
    which is the lifecycle the expectation entry described for itself: recorded
    as a dated gap, then red as stale, then gone. Measured 2026-08-27, the consequence reaches further than the
    binary: the three variables tokenfuse needs to open its delegation door
    (`TOKENFUSE_DELEGATION_ISSUER`, `_JWKS`, `_URL`) appear in none of stack-up,
    stack-single, stack-k8s or taipan, and `chainproof::from_env` returns `None`
    and stays quiet when they are unset. Two days of delegation work reachable
    by nobody, with fourteen green gates over it.

    So every registry entry now carries `runs`, naming the components that
    repository contributes in the canonical kind names C5 already compares by.
    **An empty list is a valid answer and no answer is a FAIL**, because a
    repository nobody classified is one this check passes over silently, which
    is the state that let this happen.

    **A component is not always a service or a routine.** engram contributes
    `engram-mcp`, a stdio MCP server a harness launches on demand: stack-up
    installs it as a console script and supervises nothing. Classifying it as
    either would have put a false statement into the one file the coverage
    check trusts, so C5 reads installed tools as a third observation. The first
    draft did call it a service, and the finding it produced read like a gap in
    two deployments that was really a misclassification in this repository.
    **And the question is asked in BOTH directions, because one of them is free
    to silence.** Forwards it asks whether everything a repository claims is
    installed somewhere; a repository that claims nothing then has nothing to
    answer for, and `runs: []` is a valid, common and completely unverified
    answer, so declaring yourself inert removes you from the check whose subject
    is components nobody installs. Backwards it asks whether everything
    installed is claimed by somebody. A component now has to be wrong in both
    places at once to stay invisible. Running it the second way found `verdryx`:
    stack-up installs that repository's Python console script as a tool, and the
    repository claimed only its routine. Five more are upstream software or
    one-shots that belong to no repository here (`policy-db`, `dashboard`, `wg`,
    `caddy`, `init-volumes`), recorded as decisions rather than filtered out in
    code, because "this one does not count" is a judgement and judgements belong
    where somebody can disagree with them.
    *(gate: `gates/c5-deployment-parity.py`, coverage family. Three mutations: a
    repository claiming a component no deployment installs, a repository that
    stops claiming one it still ships, and a registry entry with no `runs` field
    at all. The second needed a harness change: the
    fixture registry was one file shared by every case, so a mutation to it
    would have leaked into every case after it, and a case may now carry its
    own `estate.json`)*

19. **A component that was FORGOTTEN cannot be seen from here, so the repository
    declares and this repository only reads across.** Invariant 18 gave every
    registry entry a `runs` field and says in its own words that nothing reads a
    repository to confirm it. That is structural rather than unfinished work:
    the only thing that knows which binaries a repository builds is the
    repository, so `runs: []` is a valid answer no central file can contradict.
    vouchryx was installable by nothing for nineteen hours on 2026-08-26 for
    exactly that reason.

    Nor can the checks that matter most happen here. What separates vouchryx,
    which exits 2 without any of three variables, from wardryx, which starts
    happily with an empty environment and installs a built-in `devkey` admin
    key, is invisible to every source-reading check and obvious to one that
    STARTS the binary. This repository has no Go, Rust or Python toolchain, and
    building twenty-two repositories in its CI is a matrix it does not have.

    So a component repository may carry `components.json`, two buckets:
    `checked`, asserted by that repository's own suite in its own CI, and
    `declared`, which nobody can verify and which must carry its own `why`.
    A richer declaration that were equally unverified would be WORSE than the
    field it supplements, because it looks like more assurance and is not.

    **What C15 owns is three things and it is modest about them**: that a
    manifest and the registry name the same components, that no `declared`
    entry lacks a reason, and the one comparison a single repository could
    never make, which is the health path a component declares against the path
    each deployment actually polls. Those were two facts in two repositories
    and nothing compared them until now. The first run found the pair
    disagreeing and read the reason out of the component's own `declared`
    bucket, which is where a reason belongs: kept here it would go stale
    separately from the thing it explains.

    **Adoption is incremental and a repository without one is not a finding.**
    One of twenty-two carries a manifest today, reported as a count. Finding
    NONE is a finding, because then this check reports agreement over an empty
    set. And a repository nothing could READ is neither: on an estate where
    every checkout is missing, "not one carries a manifest" would be a
    statement about content drawn from an absence of access, and it changes the
    runner's exit code from 2 to 1. That distinction was found by the harness,
    not by reading.
    *(gate: `gates/c15-component-manifests.py`, nine mutations in
    `selftest.py`: a manifest that is not JSON, no manifest anywhere, an
    unknown schema, a manifest declaring nothing, the registry naming what the
    repository denies, a declared entry with no why, the launcher gone, its
    probe anchor matching nothing, and a probe that disagrees with nothing
    recording why. From 2026-10-28 two more probe cases: a launcher call that
    passes no path polls the default, and one that polls a path the component
    does not serve. `selftest/probe_shapes.py` (property 8) reads every
    `wait_health` call of stack-up's `up.sh` as it stood that day and the
    shapes that follow the pid, because `if wait_health keyryx "$P" "$!"; then`
    was read as a probe of the path `then` and a call with no path was not read
    at all)*

20. **A workflow that runs only on a tag is first exercised by the release
    itself, unless a pull request exercises it first.** Measured 2026-09-02:
    tokenfuse's binaries job, published in `.github/workflows/release.yml`,
    failed on both Linux runners the first time tag `v0.4.2` ever reached a
    step copied from `ci.yml` that had lost the line pinning the apt
    snapshot on the way. `git blame` found nothing recent, because nothing
    was recent: the step had been wrong since the day it was written and
    every commit since had simply never run it. A workflow gated on
    `push: tags: v*` and nothing else is tested by exactly one event in its
    whole life, and that event is the one where a mistake is public.

    The fix, TAIPANBOX/tokenfuse#251, is two things done together, because
    either alone recreates the failure it closes. A `pull_request` trigger
    scoped to the workflow file's own path makes an edit to the file the
    thing that exercises its build jobs, on every edit rather than on the
    one occasion that is public. Guarding every job that PUBLISHES off that
    same event is what stops the pull request this adds from also pushing an
    image or cutting a release page: add the trigger without the guard and a
    fork's pull request publishes; add the guard without the trigger and the
    workflow is exactly as untested as it was.

    A hand survey of `~/Development/*/.github/workflows/*.yml` on
    2026-09-02 found ten repositories with a tag trigger and no
    `pull_request` trigger at all. This gate's own discovery, which reads
    every workflow file in every repository `estate.json` names rather than
    trusting that list, found twelve: engram and terraform-provider-taipan
    both publish, to PyPI and to the Terraform Registry respectively, on a
    bare `push: tags: v*` with no escape hatch anywhere, and neither was in
    the hand survey. That gap is the argument for discovery over a list
    repeated in every other invariant here, landing on its own subject one
    more time.

    **What counts as publishing is a named, closed list**, because a job's
    `if:` guard is only worth checking on a job that actually pushes
    something: `docker/build-push-action` with `push` or `push-by-digest`
    true, `docker buildx imagetools create`, `softprops/action-gh-release`,
    `actions/upload-release-asset`, `gh release`, `docker push`, `cosign`,
    `crane`, `oras`. A job outside that list is not asked for a guard, which
    is a stated limit rather than a silent one: engram's `pypi-publish` job
    and terraform-provider-taipan's `goreleaser` job both plainly publish and
    neither is on it, so this gate has no opinion on their guards and still
    refuses both files under the trigger requirement, which does not depend
    on what a job does. **Four expressions are accepted as an equivalent
    guard**, because the estate's own clean files use more than one:
    `github.event_name != 'pull_request'`, `startsWith(github.ref,
    'refs/tags/')`, `github.event_name == 'push'`, `github.ref_type ==
    'tag'`. All four are false on every pull_request event, which is the one
    property this check needs from a guard, and this check reads the
    guard's TEXT rather than the scheduler's actual decision, the same limit
    C11 states about `chain_proven`.
    *(gate: `gates/c17-tag-workflow-pr-guard.py`, four mutations in
    `selftest.py`: the pull_request trigger removed entirely, its `paths`
    naming a different file, a publishing job's `if:` guard removed with its
    trigger left clean, and every tag-triggered workflow in the estate taken
    away, which must read as measured nothing rather than as agreement)*

21. **A description of a service that nobody re-checks against the code is
    the wiki again.** The architecture record names, per service, the commit
    of main it was checked against, and this gate turns "checked against" into
    a verdict: exists or recorded pending, commit on main, no code after it,
    gates it names exist. The hooks in archguard count the same drift to
    advise; only this gate decides.

    The gates-exist half reads `## 8. Invariants and gates` specifically,
    and only what follows a `gate:`/`gates:`/`partly gated:` token there,
    never every backticked `scripts/...` path in the section: a dossier can
    say in prose that a script does NOT exist there any more (one does,
    about code that moved to another repository), and matching that
    sentence would be OVEREAGER, not thorough. The token is read under any
    of four real shapes: an asterisk parenthetical, a plain parenthetical, a
    table cell, or any of those wrapped onto a second line with the script
    on an indented continuation. This half was widened twice against the
    real estate in one day: the first version read the asterisk form only
    (single-line or wrapped) and stayed toothless against a table cell in
    `services/tokenfuse.md`, citing a script that does not exist; the
    second read the table cell and the plain parenthetical but lost the
    wrapped form, and stayed toothless against it in `services/stack-single.md`
    until the third. A dossier with no `## 8.` heading at all
    is red as `c18.no-gates-section`, measured nothing, rather than a
    silent pass on an empty read.

    **What this half does not read, named here so the silence is a stated
    limit and not a gap nobody knows about**, over the 22 registered
    repositories it visits (the eight dossiers outside `estate.json`,
    `architecture` and `itrat-console` among them, are never opened by it):
    `services/agent-passport.md` puts the marker AFTER the path ("Held by:
    `scripts/x.sh`, ..., `*(gate)*`", eight scripts) and twice names a path
    outside `scripts/` (`.github/scripts/validate_examples.py`, invariants 3
    and 12); `services/stack-single.md`'s closing paragraph names two gates
    by path with no `gate:` word before them, and one row cites a script
    under `partly gated:` by bare file name without the `scripts/` prefix
    (read only because a later row cites the same script in full);
    `services/taipan.md`
    invariant 5 puts a comma between the word and its qualifier ("`*(gate,
    signalling half: ...)*`"), the same shape as the "Gate cited in
    CLAUDE.md" sentence this half must not read as a citation, just spelled
    differently. Bringing those two dossiers' own rows to the `gate:`/
    `gates:` form the rest of the estate already uses is the next change;
    it is not a reason to widen this half further.
    *(gate: `gates/c18-architecture-is-current.py`, thirteen cases across
    ten findings in `selftest.py`; the fixture's service files are rendered
    from the sibling fixtures' real commits at build time, so the baseline
    is current by construction)*

22. **An optional add-on stays off the path every agent request takes.**
    `@decided 2026-09-26`: an optional add-on, typryx first, is integrated
    beside the core and never inside it. Three rules, of which this repository
    can hold only the first: the repositories every agent request passes
    through (tokenfuse, wardryx) name no add-on in any file, code, config or
    docs; the add-on reaches the rest of the stack through the shared event bus
    by default; and a direct link a consumer adds is optional, off by default,
    and fails open, so the consumer runs exactly as without the add-on when it
    is slow or down.

    The first is estate-shaped: every repository may mention every other, and
    nothing inside tokenfuse could tell that a mention of typryx is the start
    of a dependency on the request path. Subjects come from the registry,
    `"addon": true` and `"request_path": true`, never a list here; either set
    empty is `missing`. Launchers are not request-path repositories: wiring an
    add-on by configuration there is the point. What it does not catch: a
    dependency that never spells the name, such as an add-on's address or port
    hard-coded into the core.
    *(gate: `gates/c22-addons-stay-off-the-request-path.py`, four cases in
    `selftest.py` across three findings: a docs page naming the add-on in the
    money plane, the add-on named in another case in the policy plane's code,
    no add-on marked, no request-path repository marked. The second and third
    rules are held by each consumer's own suite, not here. `@claude`
    2026-09-26: the one direct consumer today, verdryx, is opt-in (its typed
    grader is registered only when a typryx URL is given,
    `test_build_graders_registers_typed_grader_when_client_given`); where
    typryx IS the grader an operator asked for, a refusal fails that eval run
    rather than scoring it (`test_eval_command_typed_refusal_still_fails_the_run_and_saves_nothing`),
    which blocks nothing else and is the honest reading of "fails open" for a
    consumer whose answer is the add-on's answer)*

23. **No secret reaches a repository, and the check never prints one.** The
    2026-10-08 audit found three shapes a vendor-prefix check cannot see: a
    bare 64-hex value after `API_KEY=`, a Wi-Fi passphrase in a lab note, and
    keys with no prefix at all. `tools/secretscan` reads vendor formats,
    assignments whose NAME is a secret word, and passphrases written into
    prose, and prints a mask and a fingerprint, never a value. An exception is
    a fingerprint and a path glob in `.secretscan-allow` with a mandatory
    reason. `tree` and `history` that read nothing exit 3, not 0. What it does
    not catch is in `tools/secretscan/README.md` section 7.
    *(gate: CI runs `go test` (36 mutants, each caught by a named test, listed
    in the README) and `secretscan tree` on this repository. Other
    repositories are not wired from here, by invariant 5; each wires its own.)*

24. **Two repositories that enforce one bound hold the same number.** `@decided
    2026-10-13`, paraphrased: tokenfuse's cap on the tool-call arguments it
    sends to the policy plane follows wardryx's bound, and this repository
    holds the two equal. A call between two different bounds is refused by the
    policy plane with no verdict, or decided without its arguments, so the
    finding names the direction and what each one costs. A value the check
    cannot evaluate is refused by its text, never guessed.
    *(gate: `gates/c3-mirrored-constants.py`, its fourth mirror; `selftest.py`
    plants tokenfuse at 16 KiB and at 8 KiB, removes each constant, and renames
    and breaks the expression of each, and requires the matching finding every
    time. A comment next to each constant quotes the old value, and the
    baseline must stay green with it.)*

25. **A price is a claim about somebody else's list, true on the day it was
    copied, so the copy is compared with the list every day.** Measured
    2026-10-13 (`./run-gates.py --mode ref --ref origin/main --only c23`
    against tokenfuse `d3e1f65`, verdryx `bef9589`, costcrew `e51de87`): the
    gateway's book had no row for Claude Haiku 5.5, a current model, and billed
    it at the 15 / 75 fallback, about 150 times its price; Sonnet 5.5's cache
    read was 0.20 against 0.10; none of OpenAI's latest models had a row;
    Gemini 3.x Flash was at its 2027 rate while the introductory one was in
    force; costcrew carried Sonnet 5 and Opus 5 at their old prices. Every
    repository was consistent with itself, which is the shape this suite
    exists for: the other side of the comparison is a vendor's page.

    C23 is the one gate that reads outside the estate. Its subjects still come
    from `estate.json` (`price_table`: path, format, `every_current_model`,
    and a `why` when false), its readers live in `gates/_prices.py`, shared
    with C3 so the gateway's book and verdryx's mirror have one reader each,
    and its sources are public pages fetched with no key, which costs nothing
    (invariant 9). A page nobody could fetch is NOT MEASURED and ends the run
    at exit 2, never 3: `estate.json` can excuse a private repository, and
    nothing excuses a vendor page that did not answer (invariant 3, extended).
    A row no source here can judge is declared by cause in
    `expectations/model-prices.json` (`not-judged-cause:<cause>`, with its
    explicit row ids), printed on every run as declared not judged, and never
    counted as measured; a row no cause declares is NOT MEASURED and counted,
    exit 2 in a public repository. A declared row that is priced now, or gone,
    is red, so each list can only shrink.
    A page whose shape stopped parsing is red, because then the reader needs a
    change. `@claude` 2026-10-13, the matching rules, each a reading rather
    than a decision anybody stated: a row is compared with the price in effect
    today, and from 2027-01-01 the row is the one its own table dates for today
    (tokenfuse's `price_book.schedule`, verdryx's `with_schedule` and
    `with_reroute`), never the undated row when the dates cannot be read; an id naming a regional endpoint pays the premium the vendor's page
    states, and an id naming none (or a model priced in prompt-length tiers)
    must equal one of the prices with every component from the same one;
    "current" is only what a vendor's page marks (Anthropic's rows above
    "Additional models", OpenAI's latest rows), so Vertex AI's Gemini models
    are not current-model findings: a Gemini model no table prices is declared
    by cause or NOT MEASURED against the gateway's book. A missing current model
    is red rather than a warning, because the fallback bills it at many times
    its price and this suite has no warning level. Prompt-length tiers are
    compared on both sides once a table can express them (tokenfuse's
    `long_context`, from
    tokenfuse#416): the vendor's threshold, the long price, and no tier the
    vendor does not have; a flat table may carry either tier.

    **A choice a repository made on purpose is recorded, never absorbed.**
    `expectations/model-prices.json` holds each one with its reason and its
    provenance, the bargain invariant 7 makes for the deployments: printed as
    an EXCEPTION on every run, red as stale once it excuses nothing. The first
    two were tokenfuse's own (its invariant 99, decisions 2 and 6, themselves
    `@claude` under delegated authority): Gemini 3.6 to 3.8 Flash at the
    standard rate that takes effect on 2027-01-01, and the fallback kept below
    gpt-6-astra's long price. Recording them here is a reading of tokenfuse's
    record, not a decision of this repository's. The first is gone too: tokenfuse
    dates that change in its own schedule now. The second went stale on
    2026-10-28, when OpenAI's page stopped stating gpt-6-astra's long price (it
    computes the price in script), and was removed; the long-prompt tiers of
    gpt-6-astra, gpt-6-luna and gpt-6.1-sol, which the page no longer states
    either, are recorded as `tier-not-on-page`, so the run says not judged.
    A row the vendor serves with another model is recorded as
    `served-by:<repo>:<row>` (`replacement`, `source`, `since`). `@claude`
    2026-12-09, from the scheduled run on main that day: Google's Gemini API
    deprecations page routes gemini-2.5-pro to gemini-3.8-flash at that model's
    rates from 2026-12-01, and gemini-3.5-flash to gemini-3.6-flash;
    tokenfuse#562 priced the bare ids at the replacement's rate, and C23, which
    reads only Vertex AI for Google, held them to Vertex's price for the old
    model. Such a row is held to the replacement row of the same table, every
    component and every tier, printed as an EXCEPTION on every run, and is not
    compared with the page for its own model; the replacement is judged as any
    row is. A missing replacement row, a row that is gone, and a row that
    equals the page's own price for its id are red as stale.
    A row billed through OpenRouter is held to the providers its
    `/models/{id}/endpoints` lists, exactly, one provider for every component,
    and never to OpenRouter's model list: measured 2026-10-13, that list showed
    DeepInfra's 0.32 / 0.89 for deepseek-chat while StreamLake served the same
    model at 0.2574 / 1.0287, costcrew's row, so a rule against the list would
    flap with whichever provider it shows.
    **A reader of a page is rewritten the day the page changes shape, and the
    new shape is saved beside the old.** Measured 2026-10-28, both readers broke
    on the same day and the scheduled run went red: Anthropic wrote
    its regional premium as "10 percent" where the reader knew "10%", and OpenAI
    split its standard text-token prices over a flagship table and a group of
    models of its own, both marked tier `standard`, with the rendered columns in
    a new order. The reader reads both spellings and nothing looser, reads every
    standard table together, takes each price from the column its heading names
    and proves that against the rows the table renders, reads a model both
    tables price identically as one row, and reads a model they price
    differently from neither and reports the page. Which models are current is
    the flagship table's to say. `@claude` 2026-10-28, a reading and not a
    decision: a group's own latest rows are not counted current.
    *(gate: `gates/c23-model-prices-match-the-vendors.py`, eighty-five cases
    across nine findings in `selftest.py`, among them a price one percent
    off, a regional profile at the list price, an unnamed-endpoint row and a
    tiered row each mixing two prices, a dated change taking effect, a tier at
    the wrong threshold, a tier for a one-rate model, a tiered model with no
    tier, a row matching no OpenRouter provider or one provider's input and
    another's output, a model OpenRouter lists no provider for or does not
    know, each of four page anchors going away, and eight stale or unreadable
    exceptions; for `served-by`, three rows that differ from their replacement
    (a price, the mirror's price, a tier the replacement lacks) and six stale or
    invalid records (no replacement row, nothing excused, the row gone, no
    source, the row as its own replacement, a start after today); for dated prices, a step
    in effect, one taking effect today and a wrong row whose right price is dated
    tomorrow, the mirror's step and reroute, a dated cache-write fee, and a schedule or a step
    that cannot be read, with `dated_prices_are_read_by_day` requiring that a
    matching step passes from its day and warns of nothing ahead of it, with property
    6a requiring the EXCEPTION line on a clean run; property 6 of `selftest.py` proves the WARN line before a
    dated change, the red and the stale exception the day after, and NOT
    MEASURED plus exit 2 for a page nobody could fetch; property 7 runs
    `selftest/price_pages.py`, the readers against the pages as saved on
    2026-10-13 and 2026-10-28, the premium sentence in twelve spellings (five
    read, seven refused), the two-table shapes, and a seeded sweep of hostile bytes)*
26. **No public repository quotes the owner, or names him as the one who
    decided.** `@decided 2026-10-13`, paraphrased: every public repository the
    registry names is free of quotations of the owner and of the old provenance
    marker that carried his first name, and each decision is recorded as a date
    and a paraphrase in English. The owner's name stays allowed as copyright
    holder, author or maintainer. Four shapes are refused on their own line, and
    the output names the file and the line without printing the text, because a
    CI log is public too. A repository recorded as private is skipped and said so.
    *(gate: `gates/c24-no-owner-quotes.py`. `selftest.py` plants each shape into a
    public fixture repository and requires its finding: the marker, a guillemet
    quotation, Ukrainian prose, the name as the one who found something, a
    deleted tracked file, a repository tracking nothing, and no public remote at
    all. Its baseline carries the non-faults: the name on a copyright line, a
    URL that carries the name, and a Cyrillic string literal in a Go test and in a
    Python test.)*

27. **Every `cosign sign` of a container image in an estate workflow carries
    both legacy bundle flags.** `@decided 2026-10-19`, paraphrased: image
    signatures use the bundle format that policy-controller reads, so each
    image-signing command sets `--new-bundle-format=false` and
    `--use-signing-config=false`. A signing step that drops either one writes a
    signature no verifier in the cluster reads, and nothing fails at signing
    time. `sign-blob` and attestations are not images and are not judged.
    *(gate: `gates/c26-cosign-legacy-bundle-flags.py`, two findings and two
    mutations in `selftest.py`: each flag dropped from a real sign line, and
    every sign line removed, which must read as measured nothing. Its baseline
    carries the non-faults: a `sign-blob` line with no flags, and a sign line
    in a YAML comment.)*

28. **New and changed code is covered by tests, and the coverage floor never
    drops.** `@decided 2026-10-18`, paraphrased: on every pull request, at least
    90% of the executable lines the change adds are covered by tests, and
    whole-repository line coverage never falls below its committed baseline and
    is raised toward 90% over time. `tools/diffcover` measures both, from a
    coverage file and the diff, and `.github/workflows/diff-coverage.yml` is the
    reusable workflow a service repository calls. A run that measures nothing
    fails: an empty coverage file, a diff that names no covered file, or a diff
    with no executable line. An added line in a file that no coverage record
    names is excluded and printed, never counted.
    *(test: `tools/diffcover/diffcover_test.go`, a table row per rule and one
    integration test against a real git repository, run with `-race` by
    `gates.yml` on every pull request here. The rows were first run against
    stubs and failed; five hand-made mutants of the implementation were each
    caught, in a scratch copy and not wired into CI. Not proven: the LCOV reader
    against a real `cargo llvm-cov` or `coverage lcov` run, any service
    repository's own floor (none calls the workflow yet), and whether a test
    asserts anything, which coverage cannot show.)*

29. **Each security posture a launcher sets is read from that launcher, and a
    launcher that lacks one is either recorded with a reason or red.** The
    2026-10-17 review found that the products ship permissive defaults and rely
    on their launchers to switch enforcement on, and that nothing gated what the
    launchers set. C25 reads the three launchers together. A posture a launcher
    does not hold is a FAIL unless `expectations/deployment-posture.json` records
    it with a reason and a provenance; an entry with no reason, or one that
    excuses nothing any more, is red; and a posture whose anchor matches nothing
    is MISSING, never a skip. The rule holds the value a launcher's TEXT sets. That
    a product enforces it is the product's own suite's question, and this rule
    does not claim it.
    *(gate: `gates/c25-deployment-posture.py`. `selftest.py` breaks each posture on
    one launcher at a time in that launcher's own shape, and requires its finding
    every time; a vanished launcher file, a renamed service, a wardryx-wired start
    without its `else`, a missing role line, and a missing expectations file each
    read red by name.)*

30. **A producer's event emits are read from every non-test source file of its code directories, not from the one file that first held them.** `@claude 2026-10-19`, my reading, applied to each producer: a second emitting file is invisible to a reader of one file, and a registered row then reads as complete. Go producers resolve constants per package and read event literals or emit helpers from every file; Python producers read every module of their package; genaryx reads every crate file that inserts a literal console type. A type that cannot be read is refused, and an empty read says it measured nothing. Four exceptions, each held on its own reason rather than by this gate: tokenfuse's vocabulary is one closed enum whose `as_wire_str` match has no wildcard arm (a wildcard is refused); costcrew declares its wire types in one list that its own test holds to its call sites; taipan replays other products' envelopes from one table; genaryx's demo and mock generators insert computed types to replay or display, not to emit. *(partly gated: `gates/c4-event-registry.py`, for every producer but the exceptions above; `selftest.py` plants a second-file emit per language family (Go literal and helper, Python, Rust), a type computed at runtime, and each family with its emit sites renamed away, which must say it measured nothing.)*

31. **The tool hold is one block in both stacks.** `@decided 2026-11-07`, paraphrased: a tool call nothing grants is held for a person on a default install of either stack, a model call passes, and only an explicit grant lifts the hold. Each stack writes the block with a function of its own and each stack's gate holds its own copy, so the space between them is this repository's. The body of `tool_hold_block` is compared line by line, the condition around the web grant included, and the begin marker alone may differ, by the file and invariant number it names. `tool_hold_sources` is compared by what it can print, because a body that says `$(tool_hold_sources)` renders two grants from one text if the two functions differ. stack-up is not a subject: its block goes with a flag and grants its own printed example, and its own gate holds it.
    *(gate: `gates/c27-tool-hold-block.py`, seven findings and sixteen mutations in `selftest.py`: a rule narrowed, a tool added, a seed in one stack, a body that ends a line early, the condition around the web grant, two lines swapped, an identity list in one stack, both stacks agreeing on no floor, both dropping the argument preview or asking for it on another condition, a marker reworded, each function renamed, a function that prints nothing this check can read, and each file gone. Its baseline carries the non-faults: the two markers, and a comment that differs.)*

33. **Only four client keys are shared, each narrowed to the agents it serves.** `@decided 2026-12-10`, paraphrased: a launcher mints one client key per agent and marks a key shared only where one process speaks for many agents and is none of them. The allowed set is `drills` and `drills-broker` (the fire drills, `mockryx.local` and the one ungranted rehearsal id), `broker` (the MCP broker, the trust domain's `agents/`) and `costcrew` (the crew's runner, the trust domain's `costcrew/`; it leaves the list when CostCrew mints a key per analyst). stack-k8s's minted map and its `IDM_SHARED_IDS`, stack-single's `mint_key_entry` calls, its drills' agent lists and its gate's `SHARED_OK` are read: a shared entry outside the four, one that names `*`, `agent://*` or a wildcard domain or an agent outside its namespace, an allow-list that grew, and a cluster entry that names many agents without saying shared are red. *(gate: `gates/c31-shared-client-keys.py`, six finding ids and fourteen mutations in `selftest.py`, scenarios in `features/c31-shared-client-keys.feature`. It reads source text, not a running gateway: each launcher's own live CI asks the pinned gateway.)*

32. **Every repository's main branch is read for known vulnerabilities every
    night, from here, and a subject the scan could not read is never clean.**
    `@decided 2026-11-11`, paraphrased: a new advisory is published on nobody's
    schedule and a repository audits only when somebody pushes, so the estate
    is scanned nightly in one place. It is not a schedule in each repository,
    because GitHub switches a scheduled workflow off in a public repository
    after 60 days without activity and the quiet repositories would stop being
    checked without a word. Subjects come from `estate.json`; a repository
    with no recognised manifest must say so there (`vuln_scan: {manifests:
    none, why}`), and a declaration that a manifest has outgrown is red. The
    tool is the one each repository already runs as a required check
    (govulncheck, cargo-audit, pip-audit, and osv-scanner where there is no
    native one), at a pinned version that the script reads before trusting it,
    so a red night means the next pull request there is red too. The
    repositories' own accepted advisories stay in their own files
    (`.cargo/audit.toml`, the `--ignore-vuln` ids in a workflow) and are
    printed, never copied; this repository carries no list of exceptions.
    A tool that cannot start or reports another version, a clone that failed,
    a repository nobody can read, and a run that scanned nothing are each
    COULD NOT MEASURE, exit 2, never OK. A finding outranks that (exit 1);
    repositories with no public remote end a clean run at exit 3, as in the
    gates. It sits in `scripts/` and its own workflow and not in `gates/`,
    because a gate is dependency-free (invariant 8) and compares the
    estate with itself, while this needs four tools and the network, and an
    event outside the estate must not turn the drift gates red.
    *(test: `scripts/vuln-scan-selftest.py`, eighteen cases run by
    `.github/workflows/vulnerability-scan.yml` before the scan: a crate, a
    called Go function, a JavaScript lock and a Python pin each with a known
    advisory are FINDINGs; a vulnerable package that is imported and never
    called, and clean modules, are clean; a nested lock file and a nested Go
    module are scanned; no manifest and no declaration, a declaration with a
    manifest, a registry subject with no checkout, a missing, a broken and a
    wrong-version tool, and a run of nothing are not clean; a private
    repository is exit 3; a finding outranks a gap. Each case was first run
    against a scanner stub that says clean about everything, and the three
    clean cases against one that accuses everything, and failed. Bound by
    `features/vuln-scan.feature` through `scripts/features-are-bound.sh`, which
    reads the case names with `@scan:`. Not enforced: that the workflow's pins
    equal the script's `PINS`, which the version check catches on the first
    run rather than at review. The scan does not read container base images,
    `.terraform.lock.hcl`, or a dependency named in no manifest, and a
    declared repository's own CI installs, such as agent-passport's
    `jsonschema`, are outside it.)*

34. **The two tables of image signers agree.** `@decided 2026-12-29`, paraphrased: an image is accepted only on the signature of the workflow of its own repository. stack-single says who that is in `IMAGE_SIGNERS` of `install.sh`, stack-k8s in the ClusterImagePolicy documents of `policy/image-policy.yaml`, and each repository's gate holds its own copy, so the space between them is this repository's. For every image name both list, the signing repository and the workflow are the same, read by meaning: a literal regexp, a prefix or an exact URL, and stack-single's identity as `image_signer_for` composes it. A row or an identity in a form the gate cannot read is red with its line. A name only one side lists is printed and is not a fault (`@claude`: each stack refuses a name it has no signer for, and nothing in either file asks for equal sets). *(gate: `gates/c32-image-signer-tables.py`, six finding ids and nineteen mutations in `selftest.py`, a reorder of both tables that must stay clean, scenarios in `features/c32-image-signer-tables.feature`. It reads source text: not the registry, and not the ref or the issuer of an identity, which each stack's own gate holds.)*

35. **A copy of a tokenfuse fixture is tokenfuse's bytes.** `@decided 2026-12-29`, paraphrased: tokenfuse publishes the outcome data set, verdryx and costcrew are held to the same cost per outcome through copies of it, and the copies are compared with the original here. Every file a copy's `SOURCE` lists is byte for byte tokenfuse's file at the commit `SOURCE` names and at tokenfuse's latest released `vX.Y.Z` tag, so an old commit is fine while no release has changed the file. `@claude`: the two comparisons replace "the commit is not older than the last release", which would turn red at every release with nothing wrong. The copies are data (`COPIES` in the gate), each row naming the files its `SOURCE` must list; a file beside `SOURCE` that neither names is the repository's own and is printed. *(gate: `gates/c33-outcome-fixture-copies.py`, nine finding ids and seventeen mutations in `selftest.py`, a clean case for an old commit, two for a repository that is gone, one for a shallow clone, scenarios in `features/c33-outcome-fixture-copies.feature`. Not enforced: that a repository which copies the fixture has a row.)*
