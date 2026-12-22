import io
import json
import sys
from decimal import ROUND_HALF_UP, Decimal

import pytest

from invoice_processor import (
    calculate_discount,
    calculate_line_total,
    export_invoice,
    main,
    process_invoice,
    process_invoice_json,
)


def make_invoice(*lines, **fields):
    """Build an invoice from (quantity, unit_price) pairs."""
    items = [
        {"description": "Item", "quantity": quantity, "unit_price": unit_price}
        for quantity, unit_price in lines
    ]
    return {"invoice_id": "INV-1", "customer": "Example Corp", "date": "2026-12-22",
            "items": items, **fields}


def amounts(result):
    keys = ("subtotal", "discount", "discount_percent", "net", "vat", "total")
    return {key: result[key] for key in keys}


ALL_ZERO = {"subtotal": 0.0, "discount": 0.0, "discount_percent": 0.0,
            "net": 0.0, "vat": 0.0, "total": 0.0}


def test_process_invoice_standard():
    invoice = {
        "invoice_id": "INV-2026-0042",
        "customer": "Example Corp",
        "date": "2026-12-22",
        "items": [
            {"description": "Consulting (hours)", "quantity": 2, "unit_price": 25.00},
            {"description": "Software license", "quantity": 4, "unit_price": 12.50},
        ],
    }

    result = process_invoice(invoice)

    assert result["subtotal"] == 100.00
    assert result["discount"] == 0.00
    assert result["net"] == 100.00
    assert result["vat"] == 19.00
    assert result["total"] == 119.00


# --- Empty invoices and zero values ---


@pytest.mark.parametrize("code", [None, "WINTER10"])
@pytest.mark.parametrize("items", [
    [],
    None,
    [{"quantity": 0, "unit_price": 99.99}],
    [{"quantity": 3, "unit_price": 0}],
])
def test_zero_subtotal_gives_zero_amounts(items, code):
    result = process_invoice({"items": items, "discount_code": code})

    assert amounts(result) == ALL_ZERO


def test_missing_items_key_gives_zero_amounts():
    result = process_invoice({})

    assert result["items"] == []
    assert amounts(result) == ALL_ZERO


# --- Rounding ---


@pytest.mark.parametrize("quantity, unit_price, expected", [
    (1, 1.005, 1.01),
    (1, 2.675, 2.68),
    (1, 1.004, 1.00),
    (3, 0.1, 0.30),
    (-1, 1.005, -1.01),
])
def test_line_total_is_rounded_half_up(quantity, unit_price, expected):
    item = {"quantity": quantity, "unit_price": unit_price}

    assert calculate_line_total(item) == expected


def test_vat_and_discount_are_rounded_half_up_for_every_cent_amount():
    def half_up(value):
        return float(value.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP))

    for cents in range(1, 2001):
        exact = Decimal(cents) / 100
        result = process_invoice(make_invoice((1, float(exact))))

        assert result["vat"] == half_up(exact * Decimal("0.19")), exact
        assert calculate_discount(float(exact), "WINTER10") == half_up(exact / 10), exact


def test_many_small_items_do_not_accumulate_float_errors():
    result = process_invoice(make_invoice(*[(1, 0.1)] * 1000))

    assert result["subtotal"] == 100.00
    assert result["total"] == 119.00


# --- Discount codes ---


def test_valid_discount_is_applied_before_vat():
    result = process_invoice(make_invoice((1, 200.00), discount_code=" winter10 "))

    assert amounts(result) == {"subtotal": 200.0, "discount": 20.0, "discount_percent": 10.0,
                               "net": 180.0, "vat": 34.2, "total": 214.2}


@pytest.mark.parametrize("code", ["SUMMER25", "UNKNOWN", "", "   ", None, 12345])
def test_expired_unknown_or_blank_code_gives_no_discount(code):
    result = process_invoice(make_invoice((1, 100.00), discount_code=code))

    assert calculate_discount(100.00, code) == 0.0
    assert result["discount_percent"] == 0.0
    assert result["total"] == 119.00


@pytest.mark.parametrize("unit_price", [0.05, 33.33])
def test_discount_percent_is_the_agreed_rate(unit_price):
    result = process_invoice(make_invoice((1, unit_price), discount_code="WINTER10"))

    assert result["discount_percent"] == 10.0


# --- Invalid input ---


def test_numeric_strings_are_accepted():
    assert calculate_line_total({"quantity": "2", "unit_price": "12.50"}) == 25.00


@pytest.mark.parametrize("value", ["NaN", "Infinity", "null", '"abc"', '""'])
def test_invalid_numbers_are_rejected(value):
    text = f'{{"items": [{{"quantity": 1, "unit_price": {value}}}]}}'

    with pytest.raises(ValueError, match="Invalid unit price"):
        process_invoice_json(text)


# --- Export and command line ---


def test_json_export_round_trip():
    result = process_invoice(make_invoice((2, 25.00), customer="Müller GmbH"))

    assert json.loads(export_invoice(result)) == result


def test_legacy_export_format():
    result = process_invoice(make_invoice((2, 25.00), discount_code="LOYALTY5"))

    assert export_invoice(result, "legacy") == (
        "INV;INV-1;Example Corp;2026-12-22\n"
        "POS;Item;2;25,00;50,00\n"
        "SUM;50,00;2,50;47,50;9,03;56,53"
    )


def test_legacy_export_text_cannot_break_the_record_structure():
    invoice = make_invoice((1, 1.00), customer="Smith; Sons", date=None)
    invoice["items"][0]["description"] = "Line 1\r\nLine 2;3"

    lines = export_invoice(process_invoice(invoice), "legacy").split("\n")

    assert lines[0] == "INV;INV-1;Smith, Sons;"
    assert lines[1] == "POS;Line 1 Line 2,3;1;1,00;1,00"
    assert len(lines) == 3


def test_unknown_export_format_raises():
    with pytest.raises(ValueError, match="Unknown export format: xml"):
        export_invoice(process_invoice(make_invoice()), "xml")


def test_main_reads_file_with_bom(tmp_path, capsys):
    path = tmp_path / "invoice.json"
    path.write_text(json.dumps(make_invoice((1, 100.00))), encoding="utf-8-sig")

    main([str(path)])

    assert json.loads(capsys.readouterr().out)["total"] == 119.00


def test_main_survives_characters_the_output_encoding_lacks(tmp_path, monkeypatch):
    path = tmp_path / "invoice.json"
    path.write_text(json.dumps(make_invoice(customer="Łódź Müller")), encoding="utf-8")
    buffer = io.BytesIO()
    monkeypatch.setattr("sys.stdout", io.TextIOWrapper(buffer, encoding="cp1252"))

    main([str(path)])
    sys.stdout.flush()

    assert json.loads(buffer.getvalue().decode("cp1252"))["customer"] == "Łódź Müller"
