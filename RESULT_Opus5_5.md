All 40 tests pass. 27 of them fail on the original code, so they actually catch the bugs. Nothing is committed.

**Bugs found and fixed in `invoice_processor.py`** (names and signatures unchanged):

1. **Wrong rounding:** amounts were calculated as floats with `round()`. That doesn't give commercial rounding (always round half up):
   - Line amounts: 1.005 became 1.00 instead of 1.01, 2.675 became 2.67, 0.125 became 0.12.
   - VAT: for 85 of the 20,000 net amounts up to 200.00 it was off by one cent (2.50 gave 0.47 instead of 0.48).
   - Discount: wrong for 1,000 of those 20,000 subtotals (0.15 gave 0.01 instead of 0.02).
   - Fix: calculations now use `Decimal` with round-half-up internally and still return `float`.
2. **Invalid codes crash:** an expired code (`SUMMER25`), an unknown code or a code of only blanks crashed with a `TypeError`.
3. **Non-text codes crash:** a code that isn't text (e.g. `123`) crashed with an `AttributeError`.
4. **Division by zero:** `discount_percent` was calculated as discount ÷ subtotal. An empty item list or values of 0 crashed with a `ZeroDivisionError`.
5. **Distorted percentage:** for the same reason it showed 9.99 % instead of 10 % for 33.33.
6. **Empty item field:** `"items": null` crashed with a `TypeError`.
7. **Invalid numbers:** `NaN` and `Infinity` from the JSON input passed silently into every amount. Text like `"abc"` gave a `TypeError` instead of a `ValueError`.
8. **Negative zero:** small negative amounts that round to zero showed as `-0.0` or `-0,00`.
9. **Broken legacy export:** a `;` or line break in a text field broke the record structure, `None` was written out as the text "None", and unit prices were rounded wrongly (2,67 instead of 2,68).
10. **Command line:** a UTF-8 file with a byte order mark (BOM, e.g. saved by Notepad) failed with a `JSONDecodeError`.

**Two deliberate behaviour changes:**

- Amounts are now always `float`. Previously, integer-only input returned `int`, so the JSON export now writes `50.0` instead of `50`.
- `discount_percent` now returns the code's percentage. With a valid code and an empty invoice it shows 10, with a discount of 0.

**Final test output** (`python -m pytest -v`; 40 tests from `test_invoice.py`):

```
platform win32 -- Python 3.14.4, pytest-9.2.0, pluggy-1.7.0
collected 40 items
...
============================= 40 passed in 0.20s ==============================
```

**Note on the model comparison:** at the start, the folder already had uncommitted changes, probably the Haiku run's result brought over with the branch switch. I parked them in the stash ("Uebernommen aus Model-Haiku5_5") and started from the original version. You can restore them with `git switch Model-Haiku5_5` followed by `git stash pop`. I had read that code once before parking it, so this run isn't completely independent of it.
