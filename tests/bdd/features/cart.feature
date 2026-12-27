Feature: Product Search and Shopping Cart
  As a shopper on Automation Exercise
  I want to search for products and manage items in my cart
  So that I can prepare my order before checkout

  @bdd @regression
  Scenario Outline: Shopper searches catalog and views matching products
    Given the shopper is on the products page
    When the shopper searches for "<search_term>"
    Then the searched products heading should be visible
    And at least one matching product should be listed

    Examples:
      | search_term |
      | Top         |
      | Dress       |

  @bdd @smoke @regression
  Scenario: Shopper adds a product to the cart and removes it
    Given the shopper is on the products page
    When the shopper searches for "Blue Top" and adds the first product to the cart
    Then the added product should appear in the shopping cart
    When the shopper removes the first item from the cart
    Then the shopping cart should be empty
