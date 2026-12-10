# language: en

Feature: A pull-request workflow cancels its own superseded run, and nothing else

  @decided 2026-12-09
  """
  Every GitHub Actions workflow in the estate that runs on pull requests cancels
  the older run of the same pull request when a new commit lands in its branch,
  and a run on main or on a tag is never cancelled. The account runs a capped
  number of jobs at once, and a run on a head that has already been replaced
  holds runners for a verdict nobody reads.
  """

  @fires:c30.no-concurrency
  Scenario: A pull-request workflow has no concurrency block
    Given a workflow with a pull_request trigger and no top-level concurrency block
    When the check runs
    Then the file is named and the estate's block is printed as the fix
    But a workflow that runs on push alone is not a subject and passes

  @fires:c30.cancels-beyond-pr
  Scenario: The block cancels on every event, or on none
    Given a pull-request workflow whose cancel-in-progress is true, or is missing
    When the check runs
    Then the file is named
    Because true cancels a run on main when the next merge lands, and missing cancels nothing

  @fires:c30.group-shared-off-pr
  Scenario: Runs on main share one group
    Given a pull-request workflow whose group is keyed on github.ref alone
    When the check runs
    Then the file is named
    Because GitHub replaces a pending run in a group with the newer one, so a merge's check is skipped

  @fires:c30.no-subjects
  Scenario: No workflow anywhere runs on a pull request
    Given an estate in which no workflow has a pull_request trigger
    When the check runs
    Then it says it measured nothing
