import json

import pytest

from invoice_processor import (
    calculate_discount,
    calculate_line_total,
    export_invoice,
    process_invoice,
    process_invoice_json,
)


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


def test_empty_items_and_missing_items_give_zero_amounts():
    # used to crash with ZeroDivisionError (discount_percent = discount / subtotal)
    for invoice in ({"items": []}, {}, {"items": None}):
        result = process_invoice(invoice)
        assert result["items"] == []
        assert result["subtotal"] == 0.0
        assert result["discount"] == 0.0
        assert result["discount_percent"] == 0.0
        assert result["net"] == 0.0
        assert result["vat"] == 0.0
        assert result["total"] == 0.0


def test_empty_items_with_valid_discount_code_does_not_crash():
    result = process_invoice({"items": [], "discount_code": "WINTER10"})

    assert result["discount"] == 0.0
    assert result["total"] == 0.0


def test_zero_quantity_and_zero_price():
    invoice = {
        "items": [
            {"description": "Free sample", "quantity": 5, "unit_price": 0},
            {"description": "Nothing", "quantity": 0, "unit_price": 99.99},
        ],
        "discount_code": "LOYALTY5",
    }

    result = process_invoice(invoice)

    assert [pos["line_total"] for pos in result["items"]] == [0.0, 0.0]
    assert result["subtotal"] == 0.0
    assert result["discount"] == 0.0
    assert result["total"] == 0.0


def test_discount_code_is_applied_before_vat_and_normalized():
    invoice = {
        "items": [{"description": "Consulting", "quantity": 2, "unit_price": 100.00}],
        "discount_code": "  winter10 ",
    }

    result = process_invoice(invoice)

    assert result["subtotal"] == 200.00
    assert result["discount"] == 20.00
    assert result["discount_percent"] == 10.0
    assert result["net"] == 180.00
    assert result["vat"] == 34.20
    assert result["total"] == 214.20


@pytest.mark.parametrize("code", ["SUMMER25", "DOESNOTEXIST", "", "   ", None])
def test_ended_unknown_or_empty_discount_code_gives_no_discount(code):
    # SUMMER25 (ended) and unknown codes used to crash with a TypeError
    invoice = {"items": [{"quantity": 1, "unit_price": 50.00}], "discount_code": code}

    result = process_invoice(invoice)

    assert result["discount"] == 0.0
    assert result["discount_percent"] == 0.0
    assert result["net"] == 50.00
    assert result["total"] == 59.50
    assert calculate_discount(50.00, code) == 0.0


@pytest.mark.parametrize(
    "quantity, unit_price, expected",
    [
        (1, 1.005, 1.01),  # round(1.005, 2) == 1.0 in plain float arithmetic
        (1, 0.125, 0.13),  # round(0.125, 2) == 0.12 (half-even)
        (3, 0.835, 2.51),
        (0.5, 0.05, 0.03),
        (2, 19.99, 39.98),
    ],
)
def test_line_total_rounds_half_up(quantity, unit_price, expected):
    item = {"quantity": quantity, "unit_price": unit_price}

    assert calculate_line_total(item) == expected


def test_vat_rounds_half_up():
    # net 2.50 * 19 % = 0.475 -> 0.48 (round(2.5 * 0.19, 2) gave 0.47)
    result = process_invoice({"items": [{"quantity": 1, "unit_price": 2.50}]})

    assert result["net"] == 2.50
    assert result["vat"] == 0.48
    assert result["total"] == 2.98


def test_sum_of_many_small_items_has_no_float_drift():
    # 3 x 0.1 is 0.30000000000000004 as a float sum; 10 x 0.1 is 0.9999999999999999
    invoice = {"items": [{"quantity": 1, "unit_price": 0.1}] * 10}

    result = process_invoice(invoice)

    assert result["subtotal"] == 1.00
    assert result["vat"] == 0.19
    assert result["total"] == 1.19


def test_discount_percent_is_the_code_percentage_not_a_rounded_ratio():
    # subtotal 0.05: 10 % = 0.005 -> 0.01; discount / subtotal would give 20 %
    result = process_invoice(
        {"items": [{"quantity": 1, "unit_price": 0.05}], "discount_code": "WINTER10"}
    )

    assert result["discount"] == 0.01
    assert result["discount_percent"] == 10.0
    assert result["net"] == 0.04


def test_negative_zero_is_never_returned():
    result = process_invoice({"items": [{"quantity": -1, "unit_price": 0}]})

    for key in ("subtotal", "net", "vat", "total"):
        assert str(result[key]) == "0.0"


def test_credit_note_with_negative_quantity():
    result = process_invoice({"items": [{"quantity": -2, "unit_price": 10.00}]})

    assert result["subtotal"] == -20.00
    assert result["vat"] == -3.80
    assert result["total"] == -23.80


@pytest.mark.parametrize(
    "bad_item",
    [
        {"quantity": "2", "unit_price": 1.0},
        {"quantity": 1, "unit_price": None},
        {"quantity": True, "unit_price": 1.0},
        {"quantity": float("nan"), "unit_price": 1.0},
        {"quantity": 1, "unit_price": float("inf")},
    ],
)
def test_invalid_numbers_raise_value_error(bad_item):
    with pytest.raises(ValueError):
        process_invoice({"items": [bad_item]})


def test_invoice_must_be_an_object():
    with pytest.raises(ValueError):
        process_invoice_json("[1, 2, 3]")


def test_process_invoice_json_roundtrip():
    text = json.dumps(
        {
            "invoice_id": "INV-1",
            "customer": "Müller GmbH",
            "items": [{"description": "Item", "quantity": 3, "unit_price": 10.0}],
            "discount_code": "LOYALTY5",
        }
    )

    result = process_invoice_json(text)

    assert result["subtotal"] == 30.00
    assert result["discount"] == 1.50
    assert result["net"] == 28.50
    assert result["vat"] == 5.42  # 28.50 * 0.19 = 5.415
    assert result["total"] == 33.92
    assert json.loads(export_invoice(result, "json")) == result


def test_legacy_export_format():
    result = process_invoice(
        {
            "invoice_id": "INV-7",
            "customer": "Example Corp",
            "date": "2026-12-22",
            "items": [{"description": "Consulting", "quantity": 2, "unit_price": 25.0}],
        }
    )

    assert export_invoice(result, "legacy").split("\n") == [
        "INV;INV-7;Example Corp;2026-12-22",
        "POS;Consulting;2;25,00;50,00",
        "SUM;50,00;0,00;50,00;9,50;59,50",
    ]


def test_legacy_export_cannot_be_corrupted_by_text_fields():
    result = process_invoice(
        {
            "invoice_id": None,
            "customer": "A;B\nC",
            "items": [{"description": "x;y", "quantity": 1, "unit_price": 1}],
        }
    )

    lines = export_invoice(result, "legacy").split("\n")

    assert len(lines) == 3
    assert lines[0] == "INV;;A,B C;"
    assert lines[1] == "POS;x,y;1;1,00;1,00"
    assert all(len(line.split(";")) == n for line, n in zip(lines, (4, 5, 6)))


def test_unknown_export_format_raises():
    with pytest.raises(ValueError):
        export_invoice(process_invoice({}), "xml")
