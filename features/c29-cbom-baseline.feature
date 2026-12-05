# language: en

Feature: The estate CBOM baseline holds no new classical-only long-lived signature

  @decided 2026-12-05
  """
  The estate keeps one CBOM per repository, produced by qryx, and CI fails on a
  new classical-only long-lived primitive or on a post-quantum primitive that
  was removed. A long-lived signature with only P-256 or P-384 behind it is the
  one a quantum computer lets somebody forge after the fact; a token or a TLS
  certificate is not. qryx cannot tell which a key is, so the lifetime of every
  classical signature is a recorded decision and this check holds the two
  together.
  """

  @fires:c29.no-baseline
  Scenario: There is no baseline at all
    Given a cbom-baseline directory with no file in it
    When the check runs
    Then it says it measured nothing
    Because agreement over an empty set is the failure this suite exists to end

  @fires:c29.baseline-missing
  Scenario: One repository has no baseline file
    Given a baseline for every repository but one
    When the check runs
    Then the repository is named as missing, not skipped

  @fires:c29.baseline-unreadable
  Scenario: A baseline file does not parse
    Given a baseline file that is not JSON
    When the check runs
    Then the file is named and the repository is not reported clean

  @fires:c29.lifetimes-unreadable
  Scenario: The lifetime record does not parse
    Given an expectations/cbom-lifetimes.json that is not JSON
    When the check runs
    Then it says it measured nothing, because no signature can be given a lifetime

  @fires:c29.unclassified-signature
  Scenario: A classical signature has no recorded lifetime
    Given a baseline that gains an Ed25519 signature the record does not mention
    When the check runs
    Then the repository and the algorithm are named and the fix is to record how long the key lives

  @fires:c29.long-lived-classical-only
  Scenario: A long-lived P-256-only signing key appears
    Given a repository whose baseline gains an ECDSA signature recorded long-lived
    And no post-quantum signature beside it and no debt id
    When the check runs
    Then the check fails and names the repository, the curve and the role
    But the same key with an ML-DSA-87 beside it, a recorded debt id, a short-lived role or a verify-only role passes

  @fires:c29.stale-rule
  Scenario: The record keeps a lifetime for a signature the baseline no longer has
    Given a baseline from which an RSA signature has gone
    When the check runs
    Then the leftover rule is named, so the record shrinks as the estate migrates

  @fires:c29.debt-paid
  Scenario: A debt is still recorded after the signature got its partner
    Given a repository that gained an ML-DSA-87 beside a debt-carrying ES256 key
    When the check runs
    Then the stale debt is named, so it cannot hide the next regression

  @fires:c29.post-quantum-removed
  Scenario: A required post-quantum primitive is gone
    Given a baseline that no longer holds the ML-KEM or ML-DSA the record requires
    When the check runs
    Then the repository and the role of what was removed are named

  @fires:c29.cnsa-family-grade
  Scenario: The baseline was graded by a qryx that grades the family
    Given a baseline whose CNSA 2.0 grading calls ML-KEM-768 or a bare ML-DSA compliant
    When the check runs
    Then the check fails and says to regenerate with a qryx that grades parameter sets
