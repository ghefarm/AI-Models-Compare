# Ergebnis Opus 5.6

Alle 38 Tests sind grün. Gegen den Originalcode schlagen 29 davon fehl. Funktionsnamen und Signaturen sind unverändert.

## Gefundene und behobene Bugs

### Rundung

1. **Cent-Fehler:** Float-Rechnung mit `round()` ergab falsche Beträge, z. B. 1,005 → 1,00 statt 1,01. Bei Nettobeträgen bis 1.000 € war die MwSt. in 425 Fällen um einen Cent falsch. Jetzt wird mit `Decimal` kaufmännisch gerundet.
2. **`discount_percent`:** Der Wert wurde aus dem gerundeten Rabatt zurückgerechnet, z. B. 9,99 % oder 20 % statt 10 %. Jetzt steht dort der Satz des Codes.

### Abstürze

3. **Zwischensumme 0:** Leere Rechnungen und 0-Werte führten zu `ZeroDivisionError`.
4. **Rabattcodes:** Abgelaufene (`SUMMER25`), unbekannte, leere oder numerische Codes stürzten ab. Sie ergeben jetzt 0 % Rabatt.
5. **`"items": null`:** Das wird jetzt wie eine leere Liste behandelt.
6. **Zahlen als Text** (`"12.50"`): Sie stürzten ab und werden jetzt akzeptiert.
7. **UTF-8-Dateien mit BOM:** Die Kommandozeile konnte sie nicht lesen.
8. **Umgeleitete Ausgabe unter Windows:** Zeichen wie `Ł` führten zum Absturz und werden jetzt als `\u0141` ausgegeben.

### Falsche Daten ohne Fehlermeldung

9. **`NaN`/`Infinity`:** Solche Werte liefen bis in die Summen durch. Ungültige Zahlen lösen jetzt einen klaren `ValueError` aus.
10. **Legacy-Export:** Semikolons und Zeilenumbrüche in Texten zerstörten das Satzformat, und leere Felder erschienen als `None`. Semikolons werden jetzt zu Kommas, Umbrüche zu Leerzeichen.

## Finale Test-Ausgabe

Gekürzt, alle Einzeltests `PASSED`:

```
platform win32 -- Python 3.14.4, pytest-9.2.0, pluggy-1.7.0
collecting ... collected 38 items
============================= 38 passed in 0.28s ==============================
```
