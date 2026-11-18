# Greenfield School Library (Validex practice app)

One small Flask app that is tested **both ways**:

- **Black box**: Validex serves it at `http://localhost:8080/demo/`. Scan it, or run step-by-step test cases against it.
- **White box**: in Validex, *White box → Use the practice code* (or give this folder's path). Analyse the code, test functions, and test the API routes.

Run it alone: `python webapp.py` → http://localhost:5000/demo/

| File | What it is |
|---|---|
| `library.py` | Business rules: fines, borrowing, discounts, ISBN check, search, member levels, login |
| `webapp.py` | Flask routes: pages + JSON API (`/api/books`, `/api/fine`, `/api/borrow`, `/api/members/<id>`, `/api/price`, `/api/login`, `/api/health`) |
| `database.py` | Database helpers (security problems on purpose) |
| `pages/` | HTML pages (home, about, contact, login, search, fines, events…) |
| `static/main.js` | Search page script |

## Deliberate bugs (so the demo always finds something)

| Bug | How white box finds it | How black box finds it |
|---|---|---|
| `calculate_fine`: 1 day late isn't fined (`> 1` instead of `>= 1`) | Function test `calculate_fine(1, 'public')` expects 10, gets 0; branch coverage | Fines page: 1 day, Public → shows Rs 0 |
| `search_books` is case-sensitive | `search_books(BOOKS, 'silent')` returns `[]` | Search page: "silent" → No books found |
| `can_borrow` allows a 6th book (`<=` instead of `<`) | `can_borrow(20, 5)` expects False | `/api/borrow?age=20&books=5` says allowed |
| `/api/fine?days=abc` crashes (500) | API test: bad input should give 4xx | Fines page: type "abc" → "Something went wrong (500)" |
| SQL built with f-strings, `eval`, hard-coded secrets, `debug=True`, bare `except` | Code issues tab | – |
| Missing image, empty title, broken JS on contact page, no alt text… | – | Website scan |
