# language: en

Feature: The two tables of image signers agree

  @decided 2026-12-29
  """
  An image is accepted only on the signature of the workflow of its own
  repository. Each stack holds its own table of who that is and each stack's gate
  holds its own copy, so only this repository can see the two side by side.
  """

  stack-single's install.sh and stack-k8s's policy/image-policy.yaml are read at
  the ref the run is given. What is compared is the signing repository and the
  workflow file for every image name both sides list, whatever form the identity
  is written in. A name only one side lists is printed and is not a fault.

  @fires:c32.signer-differs
  Scenario: One stack accepts another signer than the other
    Given a row, a policy identity or the composed identity names another repository or workflow
    When the two tables are read
    Then the finding is red, naming the image, both files and both lines
    Because one stack would install what the other refuses

  @fires:c32.unreadable
  Scenario: A row or an identity is in a form this check cannot read
    Given a row loses a field, an identity is not literal, or an image of this account is admitted unsigned
    When the file is read
    Then the finding is red, naming the file and the line
    Because a row skipped is a row nobody compared

  @fires:c32.anchor-missing
  Scenario: The table is not where this check looks
    Given IMAGE_SIGNERS or image_signer_for is renamed
    When install.sh is read
    Then the check says it measured nothing about that stack
    Because an absent table would read as agreement

  @fires:c32.table-empty
  Scenario: A side lists no image
    Given the table is emptied, or the policy file holds no policy
    When the file is read
    Then the check says it measured nothing about that stack
    Because two empty tables agree about nothing

  @fires:c32.no-common
  Scenario: The two sides share no image name
    Given every image of one side has another name than every image of the other
    When the two tables are read
    Then the check says nothing was compared
    Because a comparison of nothing is never clean

  @fires:c32.file-missing
  Scenario: A file this check reads is gone
    Given install.sh or policy/image-policy.yaml is not at the ref
    When the file is read
    Then the check names what vanished
    Because a missing subject is never a pass
