# Bugfixes in invoice_processor.py

Gefundene Bugs (alle in `invoice_processor.py` behoben, öffentliche Namen und Signaturen unverändert):

1. **Division durch null:** `discount_percent = discount / subtotal` stürzt bei leerer Rechnung oder Zwischensumme 0 ab. Der Wert ist jetzt der Prozentsatz des Codes und keine gerundete Quote mehr. Vorher ergab ein Rabatt von 0,01 € auf 0,05 € fälschlich 20 %.
2. **Abgelaufene oder unbekannte Rabattcodes:** `SUMMER25`, unbekannte Codes und `"   "` lösen einen `TypeError` aus (`None` wird multipliziert). Sie ergeben jetzt 0 € Rabatt.
3. **Rundung:** Das Python-`round()` auf Binär-Floats rundet falsch, zum Beispiel `1.005` auf `1.00` und `2.5 × 19 %` auf `0.47`. Ich rechne jetzt mit `Decimal` und kaufmännischer Rundung (half-up). Das gilt auch für die Summe, wo sich Float-Drift aufsummierte.
4. **Negative Null:** Ein Ergebnis von `-0.0` wurde als `-0,00` exportiert. Es wird jetzt zu `0.0` normalisiert.
5. **Unsaubere Eingaben:**
   - `"items": null` stürzt ab.
   - Strings, `None`, `bool`, `NaN` und `inf` als Zahl führten zu undurchsichtigen Fehlern oder stillen Falschwerten. Es gibt jetzt ein `ValueError` mit klarer Meldung.
   - Eine JSON-Liste statt eines Objekts gab einen `AttributeError`. Sie gibt jetzt ebenfalls ein `ValueError`.
   - `null` bei Kunde, ID, Datum oder Beschreibung erschien als Text `"None"` im Export.
6. **Legacy-Export:** Ein `;` oder Zeilenumbruch in einem Textfeld verschob oder spaltete die Datensätze. Die Zeichen werden jetzt ersetzt.

**Entscheidungen zum Verhalten:** Abgelaufene oder unbekannte Codes werden still ignoriert, statt eine Rechnung abzulehnen. Eine Rechnung mit falschem Code geht also zum vollen Preis raus. Wenn du lieber einen Fehler willst, ist das eine Zeile in `_discount_percent`. Negative Mengen bleiben erlaubt (Gutschriften).

Ich habe die Tests von 1 auf 30 erweitert (22 Testfunktionen, Parametrisierungen mitgezählt). Gegen den Originalcode scheitern 20 davon. Der Test auf Float-Drift in der Summe besteht auch gegen das Original, weil dort das spätere `round()` die Abweichung verdeckt.

## Finale Test-Ausgabe

```
platform win32 -- Python 3.14.4, pytest-9.2.0, pluggy-1.7.0
rootdir: AI-Models-Compare
plugins: anyio-4.16.0
collected 30 items

test_invoice.py ..............................                           [100%]

============================= 30 passed in 0.03s ==============================
```
