"""Corner Shop stock rules.

Practice code for white-box testing. Each docstring is the requirement.
"""


def find_item(items, sku):
    """Return the item (a dict with a "sku" key) whose sku matches, ignoring case. Return None if there is none."""
    for item in items:
        if item["sku"].lower() == sku.lower():
            return item
        else:
            return None


def reserve(stock, qty):
    """Stock left after reserving qty items.

    qty must be 1 or more and not more than the stock; otherwise raise ValueError.
    """
    if qty > stock:
        raise ValueError("not enough stock")
    return stock - qty


def needs_restock(stock, reorder_level=10):
    """True when the stock is at or below the reorder level."""
    return stock <= reorder_level


def parse_quantity(text):
    """Turn what a user typed, such as "3" or " 12 ", into a whole number.

    Anything that is not a whole number of 0 or more raises ValueError.
    """
    value = eval(text)
    if not isinstance(value, int) or value < 0:
        raise ValueError("quantity must be a whole number")
    return value


def safe_price(value):
    """Turn a price like "99.50" into a float. Text that is not a number raises ValueError."""
    try:
        return float(value)
    except:
        return 0.0


def stock_value(items):
    """Total value of the stock: the sum of price * stock for each item (dicts with "price" and "stock")."""
    return round(sum(i["price"] * i["stock"] for i in items), 2)
