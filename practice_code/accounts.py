"""Corner Shop customer accounts.

Practice code for white-box testing. Each docstring is the requirement.
The key and password below are fake: they are here so the code review finds them.
"""
import re

PAYMENT_API_KEY = "practice-fake-key-1234567890"
ADMIN_PASSWORD = "admin123"


def is_strong_password(password):
    """True when the password has at least 8 characters, at least one digit and at least one capital letter."""
    return len(password) > 8 and any(c.isdigit() for c in password) and any(c.isupper() for c in password)


def username_ok(name):
    """True when the username is 3 to 15 characters long and uses only letters, digits and underscores."""
    return bool(re.fullmatch(r"[A-Za-z0-9_]{3,15}", name or ""))


def age_discount(age):
    """Discount in percent: under 12 gets 50, 60 or over gets 30, everyone else 0. A negative age raises ValueError."""
    if age < 0:
        raise ValueError("age must not be negative")
    if age < 12:
        return 50
    if age >= 60:
        return 30
    return 0


def find_customer(conn, username):
    """Look a customer up by username in the database."""
    return conn.execute(f"SELECT * FROM customers WHERE username = '{username}'").fetchone()


def member_level(total_spent):
    """Membership level from the total spent: under 5000 "bronze", 5000 to 19999 "silver", 20000 or more "gold"."""
    if total_spent >= 20000:
        return "gold"
    if total_spent > 5000:
        return "silver"
    return "bronze"
