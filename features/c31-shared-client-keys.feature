# language: en

Feature: Only four client keys are shared, each narrowed to the agents it serves

  @decided 2026-12-10
  """
  A launcher mints one client key per agent and marks a key shared only where
  one process speaks for many agents and is none of them: the fire drills, the
  MCP broker and the crew's runner. Anything else shared, or a shared key that
  reaches every agent, lets one leaked key spend as any agent.
  """

  @fires:c31.not-allowed
  Scenario: A fifth key is marked shared
    Given a launcher whose minted map marks a key shared that is not one of the four
    When the check runs
    Then the key and its file are named

  @fires:c31.too-wide
  Scenario: A shared key reaches further than its namespace
    Given a shared key that names agent://*, a wildcard domain or an agent outside its namespace
    When the check runs
    Then the entry is named

  @fires:c31.allow-list-wider
  Scenario: A launcher's own allow-list grows
    Given an allow-list that holds a fifth key id
    When the check runs
    Then the list is named

  @fires:c31.unmarked-many
  Scenario: A cluster key names many agents and is not shared
    Given a key entry with several agents and no shared mark
    When the check runs
    Then the gateway would refuse the map, and the entry is named

  @fires:c31.anchor-missing
  Scenario: A thing to read is gone
    Given a launcher that no longer holds its allow-list or its drills' list
    When the check runs
    Then it says it measured nothing

  @fires:c31.file-missing
  Scenario: A file is gone
    Given a launcher file that does not exist
    When the check runs
    Then it says it measured nothing
