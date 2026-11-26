# Corner Shop: white-box practice code

Small, plain Python functions for practising white-box testing. There is no website, so you can't test these from the outside: you have to read the code.

Each function's docstring is its **requirement**. Work out the expected result from the requirement, not from what the code does. Some functions break their requirement on purpose, and some are correct, so a test that passes is just as useful as one that fails.

| File | What it has |
|---|---|
| `billing.py` | Shipping charges, coupons, order totals, sales tax, bill splitting, loyalty points |
| `inventory.py` | Finding items, reserving stock, restock alerts, reading quantities and prices |
| `accounts.py` | Password and username rules, age discounts, membership levels, a database lookup |
| `practice_cases.csv` | 28 ready-made test cases you can upload (Test cases → Upload test cases, pick this code) |

## How to use it in Validex

1. **Start testing → White box → Practice code → Corner Shop**. Validex analyses the code.
2. **Issues** tab: the problems found just by reading the code (code review / static analysis).
3. **Summary** tab: pick a function, click **Suggest inputs** for boundary values and equivalence classes, fill in the expected values from the docstring, and run. Look at the statement and branch coverage it shows.
4. Upload `practice_cases.csv` to get all 28 cases at once, then run them and compare with the answer key below.
5. Download the **code report** to see everything in one document.

## What to practise

| Technique | Try it on |
|---|---|
| Boundary value analysis | `shipping_cost` (5 kg), `apply_coupon` (1000), `is_strong_password` (8 characters), `member_level` (5000), `age_discount` (12 and 60) |
| Equivalence partitioning | `sales_tax` (known vs unknown provinces), `username_ok` (valid vs invalid names) |
| Branch coverage | `loyalty_points`: one branch can never be reached; can you find it? |
| Loop testing | `order_total` (0, 1 and 2+ items), `find_item` (match first, match later, no match) |
| Error handling | `split_bill`, `reserve`, `parse_quantity`, `safe_price` |
| Cyclomatic complexity | `loyalty_points` is the most complex function: how many test cases cover every path? |
| Code review | hard-coded secrets, `eval`, SQL built from strings, a bare `except`, a mutable default argument |

---

## Answer key (spoilers)

Try first, then check.

### Bugs a test case finds

| Function | Bug | Test that shows it | Expected | Actual |
|---|---|---|---|---|
| `shipping_cost` | `<` instead of `<=` for local parcels | `shipping_cost(5, 'local')` | 150 | 250 |
| `apply_coupon` | `>` instead of `>=` for SAVE10 | `apply_coupon(1000, 'SAVE10')` | 900 | 1000 |
| `order_total` | the loop stops one item early (`range(len(items) - 1)`) | `order_total([(100, 2), (50, 1)])` | 250 | 200 |
| `sales_tax` | an unknown province returns `None` instead of raising | `sales_tax(100, 'Gilgit')` | raises ValueError | None |
| `split_bill` | 0 people is not checked | `split_bill(100, 0)` | raises ValueError | raises ZeroDivisionError |
| `find_item` | returns `None` after checking only the first item | `find_item([{'sku': 'A1'}, {'sku': 'B2'}], 'b2')` | `{'sku': 'B2'}` | None |
| `reserve` | 0 or negative quantities are allowed | `reserve(10, 0)` | raises ValueError | 10 |
| `parse_quantity` | uses `eval`, so bad text gives the wrong error (and is a security hole) | `parse_quantity('abc')` | raises ValueError | raises NameError |
| `safe_price` | a bare `except` hides bad input | `safe_price('abc')` | raises ValueError | 0.0 |
| `is_strong_password` | `>` instead of `>=` for the length | `is_strong_password('Abcdefg1')` | True | False |
| `member_level` | `>` instead of `>=` for silver | `member_level(5000)` | 'silver' | 'bronze' |

### Found by reading the code

| Where | Problem |
|---|---|
| `accounts.py` | Hard-coded secrets: `PAYMENT_API_KEY`, `ADMIN_PASSWORD` (fake, for practice) |
| `accounts.find_customer` | SQL built with an f-string: SQL injection |
| `inventory.parse_quantity` | `eval()` on user input |
| `inventory.safe_price` | bare `except:` swallows every error |
| `billing.order_total` | mutable default argument `notes=[]` |
| `billing.loyalty_points` | `elif amount > 5000` can never run, because `amount > 1000` is checked first: dead code that branch coverage exposes |

### Correct functions (their tests should pass)

`needs_restock`, `stock_value`, `username_ok`, `age_discount`, and most of `loyalty_points`.

In `practice_cases.csv`, cases CS-02, 06, 10, 12, 14, 16, 19, 20, 23, 24, 25 and 28 fail because of the bugs above. All the others pass.

CS-12 (members get 5% off) fails even though the discount code is right: the loop bug in `order_total` skips the only item, so the total is 0 before any discount. One bug can fail several tests. Fix the loop and CS-10 and CS-12 both pass.
