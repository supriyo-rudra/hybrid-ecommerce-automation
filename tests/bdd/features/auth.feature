Feature: Customer Authentication
  As a customer on Automation Exercise
  I want to sign in with valid credentials and see clear errors for invalid ones
  So that I can securely access my account

  @bdd @smoke @e2e @regression
  Scenario: API-provisioned customer logs in and logs out cleanly
    Given a registered customer exists
    When the customer logs in with the provisioned credentials
    Then the logged-in banner should display the customer's name
    When the customer logs out
    Then the customer should be redirected to the login page

  @bdd @regression @negative
  Scenario Outline: Customer sees an error message with invalid credentials
    When the customer attempts to log in with email "<email>" and password "<password>"
    Then an authentication error mentioning "<expected_text>" should be displayed

    Examples:
      | email                         | password     | expected_text |
      | invalid.qa.user@example.com   | WrongPass!1  | incorrect     |
      | another.missing@example.com   | BadPassword!2| incorrect     |
