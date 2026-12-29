# language: en

Feature: The copies of tokenfuse's fixtures are tokenfuse's bytes

  @decided 2026-12-29
  """
  tokenfuse publishes one set of trace rows and the cost per outcome it reduces
  them to, and verdryx and costcrew are held to the same figures through copies.
  Each copy's own test sees only the copy, so only this repository can see it
  beside the original.
  """

  Every file a copy's SOURCE lists is read three times: the copy, tokenfuse at the
  commit SOURCE names, and tokenfuse at its latest released tag. All three are the
  same bytes. An old commit is fine while no release has changed the file since.

  @fires:c33.differs-from-commit
  Scenario: A copy is edited
    Given a copied file and the hash SOURCE states for it are changed together
    When the copy is compared with tokenfuse at the named commit
    Then the finding is red, naming the file and the commit
    Because the copying repository's own test would still pass

  @fires:c33.behind-release
  Scenario: tokenfuse releases a changed fixture and a copy stays behind
    Given a release holds other bytes than the copy
    When the copy is compared with the highest vX.Y.Z tag
    Then the finding is red, naming the file and the release
    Because the two sides would count the same trace differently

  @fires:c33.hash-differs
  Scenario: SOURCE states a hash the file does not have
    Given a sha256 line of SOURCE is changed
    When the file is hashed
    Then the finding is red, naming the file
    Because SOURCE is what a reader of the copy trusts

  @fires:c33.unlisted
  Scenario: SOURCE stops naming a copied file
    Given a file this check expects is no longer listed
    When SOURCE is read
    Then the finding is red, naming the file
    Because an unlisted copy is compared with nothing

  @fires:c33.source-unreadable
  Scenario: SOURCE cannot be read
    Given the commit, the repository, the path or a hash line is missing or malformed
    When SOURCE is read
    Then the finding is red, saying what could not be read
    Because a line skipped is a file nobody compared

  @fires:c33.commit-unknown
  Scenario: SOURCE names a commit tokenfuse does not have
    Given the named commit cannot be read, not even fetched into a shallow clone
    When the copy is compared
    Then the check says it was not compared
    Because a commit nobody can open proves nothing about where the bytes came from

  @fires:c33.not-published
  Scenario: tokenfuse does not publish a listed file
    Given the file is not in the fixture at the named commit or at the latest release
    When it is read
    Then the check names what is not there
    Because a comparison against nothing is never clean

  @fires:c33.file-missing
  Scenario: A copied file or SOURCE is gone
    Given it is not at the ref the run reads
    When the copy is read
    Then the check names what vanished
    Because a missing subject is never a pass

  @fires:c33.no-release
  Scenario: tokenfuse shows no release
    Given no vX.Y.Z tag can be seen
    When the latest release is looked for
    Then the check says it compared nothing
    Because the released fixture is half of what a copy is held to
