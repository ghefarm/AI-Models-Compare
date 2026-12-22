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
import re
import sys
from decimal import ROUND_HALF_UP, Decimal, InvalidOperation

VAT_RATE = 0.19

# Discount codes in percent
DISCOUNT_CODES = {
    "WINTER10": 10,
    "LOYALTY5": 5,
    "SUMMER25": None,  # campaign ended
}


def _to_decimal(value, name="amount"):
    """Convert a number or numeric string to an exact, finite Decimal."""
    try:
        # Via str(), so that 1.005 stays 1.005 and not 1.00499999999999989...
        number = Decimal(str(value))
    except InvalidOperation:
        number = None
    if number is None or not number.is_finite():
        raise ValueError(f"Invalid {name}: {value!r}")
    return number


def _round_cents(value):
    """Round a Decimal commercially (half up) to two decimal places."""
    return value.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)


def _discount_percent(discount_code):
    """Return the percentage of a code, 0 if it is missing, unknown or expired."""
    code = str(discount_code or "").strip().upper()
    return _to_decimal(DISCOUNT_CODES.get(code) or 0, "discount percentage")


def load_invoice(json_text):
    """Load an invoice from a JSON string."""
    return json.loads(json_text)


def calculate_line_total(item):
    """Calculate the amount of a line item (quantity x unit price)."""
    quantity = _to_decimal(item["quantity"], "quantity")
    unit_price = _to_decimal(item["unit_price"], "unit price")
    return float(_round_cents(quantity * unit_price))


def calculate_discount(subtotal, discount_code=None):
    """Calculate the discount amount for a discount code.

    Unknown and expired codes give no discount.
    """
    percent = _discount_percent(discount_code)
    return float(_round_cents(_to_decimal(subtotal, "subtotal") * percent / 100))


def process_invoice(invoice):
    """Process an invoice (dict) and return all amounts."""
    items = []
    for item in invoice.get("items") or []:
        items.append(
            {
                "description": item.get("description", ""),
                "quantity": item["quantity"],
                "unit_price": item["unit_price"],
                "line_total": calculate_line_total(item),
            }
        )

    discount_code = invoice.get("discount_code")
    subtotal = sum((_to_decimal(pos["line_total"]) for pos in items), Decimal(0))
    discount = calculate_discount(subtotal, discount_code)
    net = subtotal - _to_decimal(discount)
    vat = _round_cents(net * _to_decimal(VAT_RATE, "VAT rate"))
    total = net + vat

    return {
        "invoice_id": invoice.get("invoice_id", ""),
        "customer": invoice.get("customer", ""),
        "date": invoice.get("date", ""),
        "items": items,
        "subtotal": float(subtotal),
        "discount_code": discount_code,
        "discount": discount,
        # The agreed rate; deriving it from the rounded discount would give
        # 9.99 instead of 10 for a subtotal of 33.33.
        "discount_percent": float(_discount_percent(discount_code)) if subtotal else 0.0,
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

    The format has no escaping, so semicolons in text fields become commas and
    line breaks become spaces.
    """

    def money(value):
        return f"{_round_cents(_to_decimal(value)):.2f}".replace(".", ",")

    def text(value):
        if value is None:
            return ""
        return re.sub(r"[\r\n]+", " ", str(value)).replace(";", ",")

    lines = [
        f"INV;{text(data['invoice_id'])};{text(data['customer'])};{text(data['date'])}"
    ]
    for pos in data["items"]:
        lines.append(
            f"POS;{text(pos['description'])};{pos['quantity']};"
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

    # utf-8-sig also accepts files that Windows tools saved with a BOM.
    with open(args.path, encoding="utf-8-sig") as fh:
        result = process_invoice_json(fh.read())
    output = export_invoice(result, args.format)

    # Redirected output on Windows is often cp1252: escape characters it cannot
    # represent instead of crashing.
    encoding = sys.stdout.encoding or "utf-8"
    print(output.encode(encoding, "backslashreplace").decode(encoding))


if __name__ == "__main__":
    main()
