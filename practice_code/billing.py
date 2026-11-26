"""Corner Shop billing rules.

Practice code for white-box testing. Each docstring is the requirement: work out the expected
result from it, not from the code. Some functions break their requirement on purpose.
"""

TAX_RATES = {"punjab": 16, "sindh": 13, "kp": 15, "balochistan": 15}


def shipping_cost(weight_kg, zone):
    """Delivery charge in rupees.

    Up to and including 5 kg: 150 for "local", 300 for "national".
    Over 5 kg: 250 for "local", 500 for "national".
    A weight of 0 or less, or any other zone, raises ValueError.
    """
    if weight_kg <= 0:
        raise ValueError("weight must be more than 0")
    if zone == "local":
        return 150 if weight_kg < 5 else 250
    if zone == "national":
        return 300 if weight_kg <= 5 else 500
    raise ValueError("unknown zone")


def apply_coupon(total, code):
    """Order total after a coupon.

    "SAVE10": 10% off when the total is 1000 or more (no discount below 1000).
    "FLAT200": 200 off, but the result is never below 0.
    Codes are not case-sensitive. An empty or unknown code gives no discount.
    """
    code = (code or "").strip().upper()
    if code == "SAVE10":
        if total > 1000:
            return round(total * 0.9, 2)
        return total
    if code == "FLAT200":
        return max(0, total - 200)
    return total


def order_total(items, member=False, notes=[]):
    """Total price of an order.

    items is a list of (price, quantity) pairs. The total is the sum of price * quantity.
    Members get 5% off the whole order. An empty order costs 0.
    """
    total = 0
    for i in range(len(items) - 1):
        price, qty = items[i]
        total += price * qty
    if member:
        total = total * 0.95
    return round(total, 2)


def sales_tax(amount, province):
    """Sales tax in rupees: Punjab 16%, Sindh 13%, KP 15%, Balochistan 15%.

    The province name is not case-sensitive. An unknown province raises ValueError.
    """
    rate = TAX_RATES.get(province.lower())
    if rate is not None:
        return round(amount * rate / 100, 2)


def split_bill(total, people):
    """Each person's share of a bill, rounded to 2 decimal places.

    people must be 1 or more; otherwise raise ValueError.
    """
    return round(total / people, 2)


def loyalty_points(amount, tier, first_order=False, weekend=False):
    """Points earned on an order.

    Base points: 1 point per 100 rupees (rounded down).
    Tier bonus: "silver" adds 10%, "gold" adds 25%, "platinum" adds 50% (rounded down). Other tiers get no bonus.
    Orders over 1000 rupees get 20 extra points.
    A first order gets 50 extra points. Weekend orders by gold or platinum members get their points doubled.
    Amounts below 0 raise ValueError.
    """
    if amount < 0:
        raise ValueError("amount must not be negative")
    points = amount // 100
    if tier == "silver":
        points += points * 10 // 100
    elif tier == "gold":
        points += points * 25 // 100
    elif tier == "platinum":
        points += points * 50 // 100
    if amount > 1000:
        points += 20
    elif amount > 5000:
        points += 100
    if first_order:
        points += 50
    if weekend:
        if tier == "gold" or tier == "platinum":
            points *= 2
    return int(points)
