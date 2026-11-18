"""Greenfield Library: business rules (practice code with deliberate bugs for Validex)."""
import os
import json

MAX_BOOKS = 5
FINE_PER_DAY = 10          # rupees
BOOKS = ["The Silent Sea", "Numbers Everywhere", "A Short History of Karachi", "Clean Code", "Software Testing Basics"]
MEMBERS = {"student": "library123", "teacher": "staff2026"}


def check_login(username: str, password: str) -> bool:
    """True when the username and password match a library member (username is case-insensitive)."""
    if not username or not password:
        return False
    return MEMBERS.get(username.strip().lower()) == password


def calculate_fine(days_late: int, member_type: str = "student") -> int:
    """Fine for a late book. Students pay half. Fines are capped at 500.

    Deliberate bug: a book returned exactly 1 day late should be fined,
    but the check uses > 1 instead of >= 1 (a boundary value bug).
    """
    if days_late < 0:
        raise ValueError("days_late can't be negative")
    if days_late > 1:
        fine = days_late * FINE_PER_DAY
    else:
        fine = 0
    if member_type == "student":
        fine = fine // 2
    elif member_type == "staff":
        fine = 0
    return min(fine, 500)


def can_borrow(age: int, books_out: int, has_unpaid_fine: bool = False) -> bool:
    """Members aged 12+ can borrow up to MAX_BOOKS books if they have no unpaid fines.

    Deliberate bug: books_out <= MAX_BOOKS lets a member take a 6th book.
    """
    if has_unpaid_fine:
        return False
    if age < 12:
        return False
    return books_out <= MAX_BOOKS


def apply_discount(price: float, percent: float) -> float:
    """Price after a percentage discount, rounded to 2 decimals. 0-100% only."""
    if percent < 0 or percent > 100:
        raise ValueError("percent must be between 0 and 100")
    return round(price * (1 - percent / 100), 2)


def is_valid_isbn(isbn: str) -> bool:
    """True for a valid ISBN-10 (digits, last one may be X; weighted sum divisible by 11)."""
    isbn = isbn.replace("-", "").replace(" ", "")
    if len(isbn) != 10:
        return False
    total = 0
    for i, ch in enumerate(isbn):
        if ch.isdigit():
            total += (10 - i) * int(ch)
        elif ch in "Xx" and i == 9:
            total += 10
        else:
            return False
    return total % 11 == 0


def search_books(books: list, query: str) -> list:
    """Titles containing the query, case-insensitive. An empty query returns nothing.

    Deliberate bug: the search is case-sensitive.
    """
    if not query.strip():
        return []
    results = []
    for title in books:
        if query in title:
            results.append(title)
    return results


def grade_member(points: int) -> str:
    """Membership level from reward points: Gold 1000+, Silver 500+, Bronze 100+, otherwise Basic."""
    if points >= 1000:
        level = "Gold"
    elif points >= 500:
        level = "Silver"
    elif points >= 100:
        level = "Bronze"
    else:
        level = "Basic"
    return level


def due_in_days(loan_days, renewals=[]):
    total = loan_days
    unused = 0
    for r in renewals:
        total += r
    return total
