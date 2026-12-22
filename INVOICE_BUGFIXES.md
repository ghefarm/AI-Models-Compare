# Invoice-Processor: Bugfixes und Testergebnis

## Gefundene Bugs (in invoice_processor.py)

1. Leere Positionsliste (`items: []`) löst `ZeroDivisionError` bei `discount_percent` aus.
2. `items: null` löst `TypeError` aus.
3. Abgelaufener Rabattcode `SUMMER25` (`None` in der Tabelle) löst `TypeError` aus.
4. Unbekannte Rabattcodes lösen ebenfalls `TypeError` aus, statt eine klare Fehlermeldung zu liefern. Leere oder nur aus Leerzeichen bestehende Codes führen zum selben Fehler.
5. Rundung auf binären Floats: `3 × 1,005` ergibt 3,01 statt 3,02.
6. Kaufmännisches Runden fehlt: MwSt. auf 2,50 ergibt 0,47 statt 0,48, Rabatt von 1,25 bei 10 % ergibt 0,12 statt 0,13.
7. Zwischensumme und Rabatt wurden aus ungerundeten Float-Summen berechnet. Die Berechnung läuft jetzt durchgängig mit `Decimal`.
8. Legacy-Export: Ein `;` oder ein Zeilenumbruch in Beschreibung oder Kundenname zerstört den Datensatz.
9. Ungültige Zahlenwerte (Strings, NaN, Inf) werden nicht abgefangen. Sie geben jetzt eine klare `ValueError`.
10. Eine Eingabedatei mit UTF-8-BOM (z. B. aus Notepad) führt zu `JSONDecodeError`.

## Hinweise

- Ein abgelaufener Code ergibt 0 Rabatt ohne Fehler. Ein unbekannter Code wirft `ValueError`. Falls unbekannte Codes stattdessen ohne Rabatt durchlaufen sollen, ist das eine kleine Änderung in `_discount`.
- Öffentliche Funktionsnamen, Signaturen und Rückgabetypen (float) sind unverändert.
- Gegen den alten Code (HEAD, in einer Kopie geprüft) schlagen 12 der 16 Tests fehl. Die übrigen 4 sind Absicherungstests.

## Finale Test-Ausgabe

Befehl: `python -m pytest -v` (in test_invoice.py)

```
============================= test session starts =============================
platform win32 -- Python 3.14.4, pytest-9.2.0, pluggy-1.7.0 -- C:\Python314\python.exe
cachedir: .pytest_cache
rootdir: AI-Models-Compare
plugins: anyio-4.16.0
collecting ... collected 16 items

test_invoice.py::test_process_invoice_standard PASSED                    [  6%]
test_invoice.py::test_empty_items_list_gives_zero_totals PASSED          [ 12%]
test_invoice.py::test_missing_or_null_items_are_treated_as_empty PASSED  [ 18%]
test_invoice.py::test_zero_quantity_or_zero_price_gives_zero_amounts PASSED [ 25%]
test_invoice.py::test_discount_on_zero_subtotal_does_not_fail PASSED     [ 31%]
test_invoice.py::test_line_total_rounds_half_up PASSED                   [ 37%]
test_invoice.py::test_vat_on_half_cent_rounds_half_up PASSED             [ 43%]
test_invoice.py::test_discount_on_half_cent_rounds_half_up PASSED        [ 50%]
test_invoice.py::test_ten_small_items_add_up_exactly PASSED              [ 56%]
test_invoice.py::test_expired_discount_code_grants_no_discount PASSED    [ 62%]
test_invoice.py::test_unknown_discount_code_is_rejected PASSED           [ 68%]
test_invoice.py::test_discount_code_ignores_case_and_whitespace PASSED   [ 75%]
test_invoice.py::test_blank_discount_code_means_no_discount PASSED       [ 81%]
test_invoice.py::test_legacy_export_keeps_record_structure PASSED        [ 87%]
test_invoice.py::test_unknown_export_format_is_rejected PASSED           [ 93%]
test_invoice.py::test_main_reads_file_saved_with_bom PASSED              [100%]

============================= 16 passed in 0.04s ==============================
```
