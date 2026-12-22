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
from decimal import ROUND_HALF_UP, Decimal, InvalidOperation

VAT_RATE = 0.19

# Discount codes in percent
DISCOUNT_CODES = {
    "WINTER10": 10,
    "LOYALTY5": 5,
    "SUMMER25": None,  # campaign ended
}

_CENT = Decimal("0.01")

# Amounts are calculated with Decimal internally, so binary float errors
# (1.005 * 1 == 1.00499999...) cannot shift a cent. The public functions
# still take and return floats.


def _to_decimal(value):
    """Convert a number (int, float, Decimal or numeric string) to Decimal.

    Floats go through str(), which yields their shortest decimal notation
    (0.1 -> "0.1"), not their exact binary value. Missing, non-numeric and
    non-finite values (None, "abc", NaN, inf) raise ValueError.
    """
    try:
        number = Decimal(str(value))
    except InvalidOperation:
        raise ValueError(f"Invalid number: {value!r}") from None
    if not number.is_finite():
        raise ValueError(f"Invalid number: {value!r}")
    return number


def _round_money(value):
    """Round to whole cents, half up (commercial rounding)."""
    rounded = _to_decimal(value).quantize(_CENT, rounding=ROUND_HALF_UP)
    # A negative amount that rounds to zero would otherwise stay "-0.00".
    return abs(rounded) if rounded == 0 else rounded


def _discount_percent(discount_code):
    """Return the percentage of a discount code as Decimal.

    The code is matched without surrounding blanks and case. Missing,
    unknown and expired codes (percentage None) give 0.
    """
    if discount_code is None:
        return Decimal(0)
    percent = DISCOUNT_CODES.get(str(discount_code).strip().upper())
    return _to_decimal(percent) if percent else Decimal(0)


def _line_amount(item):
    return _round_money(_to_decimal(item["quantity"]) * _to_decimal(item["unit_price"]))


def _discount_amount(subtotal, discount_code):
    return _round_money(_to_decimal(subtotal) * _discount_percent(discount_code) / 100)


def load_invoice(json_text):
    """Load an invoice from a JSON string."""
    return json.loads(json_text)


def calculate_line_total(item):
    """Calculate the amount of a line item (quantity x unit price)."""
    return float(_line_amount(item))


def calculate_discount(subtotal, discount_code=None):
    """Calculate the discount amount for a discount code.

    Unknown or expired codes give no discount.
    """
    return float(_discount_amount(subtotal, discount_code))


def process_invoice(invoice):
    """Process an invoice (dict) and return all amounts."""
    items = []
    subtotal = Decimal("0.00")
    # "items" may be missing or explicitly null
    for item in invoice.get("items") or []:
        line_total = _line_amount(item)
        subtotal += line_total
        items.append(
            {
                "description": item.get("description", ""),
                "quantity": item["quantity"],
                "unit_price": item["unit_price"],
                "line_total": float(line_total),
            }
        )

    discount_code = invoice.get("discount_code")
    discount = _discount_amount(subtotal, discount_code)
    net = subtotal - discount
    vat = _round_money(net * _to_decimal(VAT_RATE))
    total = net + vat

    return {
        "invoice_id": invoice.get("invoice_id", ""),
        "customer": invoice.get("customer", ""),
        "date": invoice.get("date", ""),
        "items": items,
        "subtotal": float(subtotal),
        "discount_code": discount_code,
        "discount": float(discount),
        # The code's percentage, not discount / subtotal: that ratio is
        # distorted by the rounded discount (9.99 instead of 10 for 33.33)
        # and undefined for a subtotal of 0.
        "discount_percent": float(_discount_percent(discount_code)),
        "net": float(net),
        "vat": float(vat),
        "total": float(total),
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

    The format knows no escaping: in text fields, semicolons become commas
    and line breaks become spaces, so every record stays on one line with a
    fixed number of fields.
    """

    def text(value):
        if value is None:
            return ""
        return " ".join(str(value).replace(";", ",").splitlines())

    def money(value):
        return f"{_round_money(value):.2f}".replace(".", ",")

    lines = [f"INV;{text(data['invoice_id'])};{text(data['customer'])};{text(data['date'])}"]
    for pos in data["items"]:
        lines.append(
            f"POS;{text(pos['description'])};{text(pos['quantity'])};"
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

    # utf-8-sig also reads files saved with a byte order mark (e.g. by Notepad)
    with open(args.path, encoding="utf-8-sig") as fh:
        result = process_invoice_json(fh.read())
    print(export_invoice(result, args.format))


if __name__ == "__main__":
    main()
