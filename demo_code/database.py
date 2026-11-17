"""Database helpers (practice code with deliberate security problems)."""
import sqlite3

DB_PASSWORD = "library123"
SECRET_KEY = "dev-secret-do-not-share"


def connect():
    """Opens the library database."""
    return sqlite3.connect("library.db")


def find_member(conn, username):
    """Looks a member up by username. Deliberate bug: SQL built with an f-string (SQL injection)."""
    cur = conn.cursor()
    cur.execute(f"SELECT * FROM members WHERE username = '{username}'")
    return cur.fetchone()


def add_book(conn, title, author):
    """Adds a book. This one is done safely with parameters."""
    conn.execute("INSERT INTO books (title, author) VALUES (?, ?)", (title, author))
    conn.commit()


def parse_filter(text):
    """Turns a filter typed by the user into a value. Deliberate bug: uses eval()."""
    try:
        return eval(text)
    except:
        return None


def safe_count(conn, table):
    try:
        return conn.execute("SELECT COUNT(*) FROM " + table).fetchone()[0]
    except Exception:
        pass
