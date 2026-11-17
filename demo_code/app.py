"""Web routes for the library site (practice code)."""
from flask import Flask, jsonify, request

from library import calculate_fine, search_books

app = Flask(__name__)
BOOKS = ["Clean Code", "The Pragmatic Programmer", "Software Testing Basics"]


@app.get("/api/books")
def books():
    """Search the catalogue."""
    return jsonify(search_books(BOOKS, request.args.get("q", "")))


@app.get("/api/fine")
def fine():
    """Fine for a late return."""
    return jsonify(fine=calculate_fine(int(request.args.get("days", 0)), request.args.get("type", "student")))


if __name__ == "__main__":
    app.run(debug=True)
