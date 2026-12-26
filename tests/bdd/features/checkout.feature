Feature: End-to-End Hybrid Checkout
  As a registered customer
  I want to search for a product, verify my delivery details, and pay for my order
  So that I receive an order confirmation

  @bdd @e2e @regression
  Scenario: API-provisioned customer completes an order end to end
    Given a registered customer exists
    When the customer logs in with the provisioned credentials
    And the shopper navigates to the products page
    And the shopper searches for "Blue Top" and adds the first product to the cart
    Then the added product should appear in the shopping cart
    When the customer proceeds to checkout
    Then the delivery address should include the customer's city and country
    When the customer places the order and submits a valid test card
    Then the order confirmation screen should display "ORDER PLACED"
