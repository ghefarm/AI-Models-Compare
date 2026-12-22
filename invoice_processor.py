"""Invoice processing.

Reads invoice data as JSON (line items with quantity and unit price, plus an
optional discount code), calculates subtotal, discount, net amount, 19 % VAT
and gross total, and exports the result in different formats.

Example input:

    {
        "invoice_id": "INV-2026-0042",
        "customer": "Example Corp",
        "date": "2026-12-22",
        "items": [
            {"description": "Consulting", "quantity": 2, "unit_price": 25.00}
        ],
        "discount_code": "WINTER10"
    }

Command line usage:

    python invoice_processor.py invoice.json --format json
"""

import argparse
import json
from collections.abc import Mapping
from decimal import ROUND_HALF_UP, Decimal

VAT_RATE = 0.19

# Discount codes in percent
DISCOUNT_CODES = {
    "WINTER10": 10,
    "LOYALTY5": 5,
    "SUMMER25": None,  # campaign ended
}

_CENT = Decimal("0.01")


# --- internal helpers -------------------------------------------------------
# All money arithmetic is done with Decimal and commercial rounding
# (ROUND_HALF_UP). Binary floats and round() (round-half-even on the binary
# value) give wrong cents, e.g. round(1.005, 2) == 1.0 or round(0.475, 2) == 0.47.
# The public functions still take and return plain floats.


def _to_decimal(value, name):
    """Convert a JSON number to Decimal; reject non-numbers, NaN and infinity."""
    if isinstance(value, bool) or not isinstance(value, (int, float, Decimal)):
        raise ValueError(f"{name} must be a number, got {value!r}")
    result = Decimal(str(value))  # str() avoids binary float noise (0.1 -> 0.1)
    if not result.is_finite():
        raise ValueError(f"{name} must be a finite number, got {value!r}")
    return result


def _round_money(value):
    """Round a Decimal to whole cents, half up."""
    return value.quantize(_CENT, rounding=ROUND_HALF_UP)


def _as_float(value):
    """Decimal -> float; "+ 0.0" turns a negative zero into 0.0."""
    return float(value) + 0.0


def _text(value):
    """None becomes an empty string instead of the text "None"."""
    return "" if value is None else value


def _discount_percent(discount_code):
    """Percentage for a discount code; unknown, ended or empty codes give 0."""
    if not isinstance(discount_code, str):
        return Decimal(0)
    percent = DISCOUNT_CODES.get(discount_code.strip().upper())
    if percent is None:
        return Decimal(0)
    return Decimal(str(percent))


def _line_total(item):
    quantity = _to_decimal(item["quantity"], "quantity")
    unit_price = _to_decimal(item["unit_price"], "unit_price")
    return _round_money(quantity * unit_price)


def _discount_amount(subtotal, discount_code):
    return _round_money(subtotal * _discount_percent(discount_code) / 100)


# --- public API --------------------------------------------------------------


def load_invoice(json_text):
    """Load an invoice from a JSON string."""
    return json.loads(json_text)


def calculate_line_total(item):
    """Calculate the amount of a line item (quantity x unit price)."""
    return _as_float(_line_total(item))


def calculate_discount(subtotal, discount_code=None):
    """Calculate the discount amount for a discount code.

    Unknown codes and codes of ended campaigns give no discount (0.0).
    """
    return _as_float(_discount_amount(_to_decimal(subtotal, "subtotal"), discount_code))


def process_invoice(invoice):
    """Process an invoice (dict) and return all amounts."""
    if not isinstance(invoice, Mapping):
        raise ValueError(f"invoice must be an object, got {type(invoice).__name__}")

    items = []
    line_totals = []
    for item in invoice.get("items") or []:
        line_total = _line_total(item)
        line_totals.append(line_total)
        items.append(
            {
                "description": _text(item.get("description")),
                "quantity": item["quantity"],
                "unit_price": item["unit_price"],
                "line_total": _as_float(line_total),
            }
        )

    discount_code = invoice.get("discount_code")
    subtotal = sum(line_totals, Decimal(0))
    discount = _discount_amount(subtotal, discount_code)
    net = _round_money(subtotal - discount)
    vat = _round_money(net * Decimal(str(VAT_RATE)))
    total = _round_money(net + vat)

    return {
        "invoice_id": _text(invoice.get("invoice_id")),
        "customer": _text(invoice.get("customer")),
        "date": _text(invoice.get("date")),
        "items": items,
        "subtotal": _as_float(subtotal),
        "discount_code": discount_code,
        "discount": _as_float(discount),
        "discount_percent": _as_float(_discount_percent(discount_code)),
        "net": _as_float(net),
        "vat": _as_float(vat),
        "total": _as_float(total),
    }


def process_invoice_json(json_text):
    """Process an invoice given as a JSON string."""
    return process_invoice(load_invoice(json_text))


def export_invoice(data, fmt="json"):
    """Export a processed invoice in the requested format."""
    exporter = globals().get(f"export_{fmt}_format")
    if exporter is None:
        raise ValueError(f"Unknown export format: {fmt}")
    return exporter(data)


def export_json_format(data):
    """Export a processed invoice as JSON."""
    return json.dumps(data, ensure_ascii=False, indent=2)


def export_legacy_format(data):
    """Export a processed invoice in the old accounting format.

    One record per line, fields separated by semicolons, amounts with a
    decimal comma:

        INV;<invoice no>;<customer>;<date>
        POS;<description>;<quantity>;<unit price>;<amount>
        SUM;<subtotal>;<discount>;<net>;<VAT>;<gross>
    """

    def money(value):
        text = f"{float(value):.2f}"
        if text == "-0.00":
            text = "0.00"
        return text.replace(".", ",")

    def field(value):
        # A ";" or line break inside a text would shift or split the record.
        text = str(_text(value))
        return text.replace(";", ",").replace("\r", " ").replace("\n", " ")

    lines = [
        f"INV;{field(data['invoice_id'])};{field(data['customer'])};{field(data['date'])}"
    ]
    for pos in data["items"]:
        lines.append(
            f"POS;{field(pos['description'])};{pos['quantity']};"
            f"{money(pos['unit_price'])};{money(pos['line_total'])}"
        )
    lines.append(
        f"SUM;{money(data['subtotal'])};{money(data['discount'])};"
        f"{money(data['net'])};{money(data['vat'])};{money(data['total'])}"
    )
    return "\n".join(lines)


def main(argv=None):
    parser = argparse.ArgumentParser(description="Process an invoice from a JSON file")
    parser.add_argument("path", help="Path to the JSON file")
    parser.add_argument("--format", default="json", help="Export format: json or legacy")
    args = parser.parse_args(argv)

    with open(args.path, encoding="utf-8") as fh:
        result = process_invoice_json(fh.read())
    print(export_invoice(result, args.format))


if __name__ == "__main__":
    main()
