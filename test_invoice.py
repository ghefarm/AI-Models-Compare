import json

import pytest

from invoice_processor import (
    calculate_discount,
    calculate_line_total,
    export_invoice,
    export_legacy_format,
    main,
    process_invoice,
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


def test_empty_items_list_gives_zero_totals():
    result = process_invoice({"items": []})

    assert result["subtotal"] == 0.0
    assert result["discount_percent"] == 0.0  # used to raise ZeroDivisionError
    assert result["total"] == 0.0


def test_missing_or_null_items_are_treated_as_empty():
    assert process_invoice({})["total"] == 0.0
    assert process_invoice({"items": None})["total"] == 0.0


def test_zero_quantity_or_zero_price_gives_zero_amounts():
    invoice = {
        "items": [
            {"description": "Free sample", "quantity": 0, "unit_price": 25.00},
            {"description": "Donation", "quantity": 3, "unit_price": 0},
        ],
        "discount_code": "WINTER10",
    }

    result = process_invoice(invoice)

    assert result["subtotal"] == 0.0
    assert result["discount"] == 0.0
    assert result["discount_percent"] == 0.0
    assert result["total"] == 0.0


def test_discount_on_zero_subtotal_does_not_fail():
    assert calculate_discount(0, "LOYALTY5") == 0.0


def test_line_total_rounds_half_up():
    # 3 x 1.005 = 3.015 exactly; the binary float is slightly below and round() gives 3.01
    assert calculate_line_total({"quantity": 3, "unit_price": 1.005}) == 3.02


def test_vat_on_half_cent_rounds_half_up():
    # 2.50 x 19 % = 0.475 -> 0.48 (round() on the float gave 0.47)
    result = process_invoice({"items": [{"quantity": 1, "unit_price": 2.50}]})

    assert result["vat"] == 0.48
    assert result["total"] == 2.98


def test_discount_on_half_cent_rounds_half_up():
    # 1.25 x 10 % = 0.125 -> 0.13 (round() on the float gave 0.12)
    invoice = {"items": [{"quantity": 1, "unit_price": 1.25}], "discount_code": "WINTER10"}

    result = process_invoice(invoice)

    assert result["discount"] == 0.13
    assert result["net"] == 1.12
    assert result["vat"] == 0.21  # 1.12 x 19 % = 0.2128
    assert result["total"] == 1.33


def test_ten_small_items_add_up_exactly():
    # Binary floats: sum of ten 0.10 is 0.9999999999999999, must be exactly 1.00
    invoice = {"items": [{"quantity": 1, "unit_price": 0.10}] * 10, "discount_code": "LOYALTY5"}

    result = process_invoice(invoice)

    assert result["subtotal"] == 1.00
    assert result["discount"] == 0.05
    assert result["net"] == 0.95
    assert result["vat"] == 0.18  # 0.95 x 19 % = 0.1805
    assert result["total"] == 1.13


def test_expired_discount_code_grants_no_discount():
    invoice = {"items": [{"quantity": 2, "unit_price": 25.00}], "discount_code": "SUMMER25"}

    result = process_invoice(invoice)

    assert result["discount"] == 0.0
    assert result["total"] == 59.50


def test_unknown_discount_code_is_rejected():
    with pytest.raises(ValueError):
        calculate_discount(100, "NOPE")


def test_discount_code_ignores_case_and_whitespace():
    assert calculate_discount(100, " winter10 ") == 10.0


def test_blank_discount_code_means_no_discount():
    assert calculate_discount(100, "   ") == 0.0
    assert calculate_discount(100) == 0.0


def test_legacy_export_keeps_record_structure():
    invoice = {
        "invoice_id": "INV-1",
        "customer": "Smith; Jones",
        "items": [{"description": "a;b\nc", "quantity": 1, "unit_price": 1}],
    }

    lines = export_legacy_format(process_invoice(invoice)).splitlines()

    assert lines[0] == "INV;INV-1;Smith, Jones;"
    assert lines[1] == "POS;a,b c;1;1,00;1,00"
    assert [len(line.split(";")) for line in lines] == [4, 5, 6]


def test_unknown_export_format_is_rejected():
    with pytest.raises(ValueError):
        export_invoice(process_invoice({"items": []}), "xml")


def test_main_reads_file_saved_with_bom(tmp_path, capsys):
    path = tmp_path / "invoice.json"
    payload = {"invoice_id": "INV-2", "items": [{"quantity": 1, "unit_price": 10}]}
    path.write_bytes(b"\xef\xbb\xbf" + json.dumps(payload).encode("utf-8"))

    main([str(path), "--format", "legacy"])

    assert capsys.readouterr().out.splitlines()[-1] == "SUM;10,00;0,00;10,00;1,90;11,90"
