import json
import math

import pytest

from invoice_processor import (
    calculate_discount,
    calculate_line_total,
    export_invoice,
    main,
    process_invoice,
    process_invoice_json,
)

AMOUNT_KEYS = ("subtotal", "discount", "net", "vat", "total")


def invoice_with(*lines, **fields):
    """Build an invoice from (quantity, unit price) pairs."""
    items = [
        {"description": f"Item {number}", "quantity": quantity, "unit_price": price}
        for number, (quantity, price) in enumerate(lines, start=1)
    ]
    return {"invoice_id": "INV-TEST", "customer": "Example Corp", "date": "2026-12-22",
            "items": items, **fields}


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


def test_amounts_are_always_floats():
    # Callers get floats as before, not Decimal. Integer-only input used to
    # give int here (round(1 * 1, 2) == 1): the type depended on the input.
    result = process_invoice(invoice_with((2, 25.00), discount_code="WINTER10"))

    for key in AMOUNT_KEYS + ("discount_percent",):
        assert type(result[key]) is float, key
    assert type(result["items"][0]["line_total"]) is float
    assert type(calculate_line_total({"quantity": 1, "unit_price": 1})) is float
    assert type(calculate_discount(100, "WINTER10")) is float


# --- Edge cases: empty lists and zero values ---------------------------------


@pytest.mark.parametrize("invoice", [{"items": []}, {"items": None}, {}],
                         ids=["empty list", "null", "missing"])
def test_invoice_without_items_gives_zero_amounts(invoice):
    # Used to fail with ZeroDivisionError (discount_percent) or TypeError (null)
    result = process_invoice({**invoice, "discount_code": "WINTER10"})

    assert result["items"] == []
    for key in AMOUNT_KEYS:
        assert result[key] == 0, key


@pytest.mark.parametrize("line", [(0, 25.00), (3, 0), (0, 0)])
def test_zero_quantity_or_unit_price(line):
    result = process_invoice(invoice_with(line, discount_code="WINTER10"))

    assert result["items"][0]["line_total"] == 0
    for key in AMOUNT_KEYS:
        assert result[key] == 0, key


def test_amount_rounding_to_zero_is_not_negative_zero():
    # -0.001 rounds to 0.00; it must not show up as "-0.0" / "-0,00"
    line_total = calculate_line_total({"quantity": -1, "unit_price": 0.001})

    assert line_total == 0
    assert math.copysign(1, line_total) == 1


# --- Rounding: commercial (half up) on the decimal value, not on the float -----


@pytest.mark.parametrize(
    "quantity, unit_price, expected",
    [
        (1, 1.005, 1.01),    # float 1.005 is 1.00499999...
        (1, 2.675, 2.68),    # float 2.675 is 2.67499999...
        (0.5, 0.25, 0.13),   # exactly 0.125: half up, not half to even
        (3, 0.1, 0.3),
        (1, 1.004, 1.00),    # below the half cent: down
    ],
)
def test_line_total_rounds_half_up(quantity, unit_price, expected):
    assert calculate_line_total({"quantity": quantity, "unit_price": unit_price}) == expected


@pytest.mark.parametrize(
    "unit_price, vat, total",
    [(2.50, 0.48, 2.98), (4.50, 0.86, 5.36), (0.50, 0.10, 0.60)],  # 0.475, 0.855, 0.095
)
def test_vat_rounds_half_up(unit_price, vat, total):
    result = process_invoice(invoice_with((1, unit_price)))

    assert result["vat"] == vat
    assert result["total"] == total


@pytest.mark.parametrize("subtotal, expected", [(0.15, 0.02), (1.25, 0.13), (0.25, 0.03)])
def test_discount_rounds_half_up(subtotal, expected):
    # 10 % of each subtotal lies exactly on half a cent
    assert calculate_discount(subtotal, "WINTER10") == expected


def test_mixed_invoice_with_discount_is_exact_to_the_cent():
    result = process_invoice(
        invoice_with((3, 19.99), (2, 0.125), (1, 7.455), discount_code="WINTER10")
    )

    assert [pos["line_total"] for pos in result["items"]] == [59.97, 0.25, 7.46]
    assert result["subtotal"] == 67.68
    assert result["discount"] == 6.77    # 6.768
    assert result["net"] == 60.91
    assert result["vat"] == 11.57        # 11.5729
    assert result["total"] == 72.48


def test_many_small_items_have_no_float_drift():
    result = process_invoice(invoice_with(*[(1, 0.10)] * 1000, discount_code="LOYALTY5"))

    assert result["subtotal"] == 100.00
    assert result["discount"] == 5.00
    assert result["total"] == 113.05


# --- Discount codes -------------------------------------------------------------


@pytest.mark.parametrize("code, discount", [(" winter10 ", 10.00), ("loyalty5", 5.00)])
def test_discount_code_ignores_case_and_blanks(code, discount):
    result = process_invoice(invoice_with((4, 25.00), discount_code=code))

    assert result["discount"] == discount
    assert result["net"] == 100.00 - discount


@pytest.mark.parametrize("code", ["SUMMER25", "UNKNOWN", "", "   ", None, 123])
def test_invalid_or_expired_code_gives_no_discount(code):
    # Used to crash with TypeError (percentage None) or AttributeError (no str)
    result = process_invoice(invoice_with((1, 100.00), discount_code=code))

    assert result["discount"] == 0
    assert result["discount_percent"] == 0
    assert result["total"] == 119.00


def test_discount_percent_is_not_distorted_by_rounding():
    # The rounded discount 3.33 is 9.99 % of 33.33; the code grants 10 %
    result = process_invoice(invoice_with((1, 33.33), discount_code="WINTER10"))

    assert result["discount"] == 3.33
    assert result["discount_percent"] == 10


# --- Invalid input --------------------------------------------------------------


@pytest.mark.parametrize("value", ["abc", None, float("nan"), float("inf")])
def test_invalid_number_raises_value_error(value):
    with pytest.raises(ValueError):
        calculate_line_total({"quantity": 1, "unit_price": value})


def test_nan_from_json_is_rejected():
    # json.loads accepts NaN; it used to run silently into all totals
    with pytest.raises(ValueError):
        process_invoice_json('{"items": [{"quantity": 1, "unit_price": NaN}]}')


# --- Export and command line -----------------------------------------------------


def test_json_export_round_trip():
    result = process_invoice(invoice_with((2, 25.00), discount_code="WINTER10"))

    assert json.loads(export_invoice(result, "json")) == result


def test_unknown_export_format_raises_value_error():
    with pytest.raises(ValueError):
        export_invoice({}, "xml")


def test_legacy_export_keeps_one_record_per_line():
    invoice = invoice_with((1, 2.675), customer="Miller; Sons\nLtd", date=None)
    invoice["items"][0]["description"] = "Setup;\r\nfee"

    lines = export_invoice(process_invoice(invoice), "legacy").split("\n")

    assert lines == [
        "INV;INV-TEST;Miller, Sons Ltd;",
        "POS;Setup, fee;1;2,68;2,68",
        "SUM;2,68;0,00;2,68;0,51;3,19",
    ]


def test_cli_reads_file_with_byte_order_mark(tmp_path, capsys):
    path = tmp_path / "invoice.json"
    path.write_text(json.dumps(invoice_with((1, 100))), encoding="utf-8-sig")

    main([str(path), "--format", "json"])

    assert json.loads(capsys.readouterr().out)["total"] == 119.00
