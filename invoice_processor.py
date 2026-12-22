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

CENT = Decimal("0.01")
HUNDRED = Decimal("100")


def _to_decimal(value):
    """Convert a number or numeric string to Decimal.

    Going through str() keeps the value as written (1.005 stays 1.005) instead
    of the binary float approximation (1.00499999...).
    """
    try:
        result = Decimal(str(value))
    except (InvalidOperation, TypeError, ValueError):
        raise ValueError(f"Not a number: {value!r}") from None
    if not result.is_finite():
        raise ValueError(f"Not a finite number: {value!r}")
    return result


def _round_cents(value):
    """Round to whole cents, half up (commercial rounding, not banker's rounding).

    Adding zero turns a negative zero (-0.00) into a plain 0.00.
    """
    return value.quantize(CENT, rounding=ROUND_HALF_UP) + Decimal("0")


def load_invoice(json_text):
    """Load an invoice from a JSON string."""
    return json.loads(json_text)


def _line_total(item):
    """Line amount (quantity x unit price) as Decimal, rounded to cents."""
    return _round_cents(_to_decimal(item["quantity"]) * _to_decimal(item["unit_price"]))


def calculate_line_total(item):
    """Calculate the amount of a line item (quantity x unit price)."""
    return float(_line_total(item))


def _discount(subtotal, discount_code):
    """Discount for a subtotal (Decimal) as Decimal, rounded to cents."""
    if discount_code is None or not str(discount_code).strip():
        return Decimal("0")
    code = str(discount_code).strip().upper()
    if code not in DISCOUNT_CODES:
        raise ValueError(f"Unknown discount code: {discount_code!r}")
    percent = DISCOUNT_CODES[code]
    if percent is None:  # campaign ended: the code is known but grants nothing
        return Decimal("0")
    return _round_cents(subtotal * Decimal(percent) / HUNDRED)


def calculate_discount(subtotal, discount_code=None):
    """Calculate the discount amount for a discount code.

    Returns 0.0 if no code is given or the code has expired. Raises ValueError
    for a code that does not exist.
    """
    return float(_discount(_to_decimal(subtotal), discount_code))


def process_invoice(invoice):
    """Process an invoice (dict) and return all amounts."""
    items = []
    subtotal = Decimal("0")
    for item in invoice.get("items") or []:
        line_total = _line_total(item)
        subtotal += line_total
        items.append(
            {
                "description": item.get("description") or "",
                "quantity": item["quantity"],
                "unit_price": item["unit_price"],
                "line_total": float(line_total),
            }
        )

    discount = _discount(subtotal, invoice.get("discount_code"))
    net = subtotal - discount
    vat = _round_cents(net * _to_decimal(VAT_RATE))
    total = net + vat

    # An empty invoice has no subtotal to relate the discount to.
    discount_percent = _round_cents(discount / subtotal * HUNDRED) if subtotal else Decimal("0")

    return {
        "invoice_id": invoice.get("invoice_id") or "",
        "customer": invoice.get("customer") or "",
        "date": invoice.get("date") or "",
        "items": items,
        "subtotal": float(subtotal),
        "discount_code": invoice.get("discount_code"),
        "discount": float(discount),
        "discount_percent": float(discount_percent),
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

    Semicolons and line breaks inside text fields are replaced, because they
    would otherwise split a record into more fields or lines than it has.
    """

    def money(value):
        return format(_round_cents(_to_decimal(value)), "f").replace(".", ",")

    def field(value):
        text = "" if value is None else str(value)
        return text.replace(";", ",").replace("\r", " ").replace("\n", " ")

    lines = [
        f"INV;{field(data['invoice_id'])};{field(data['customer'])};{field(data['date'])}"
    ]
    for pos in data["items"]:
        lines.append(
            f"POS;{field(pos['description'])};{field(pos['quantity'])};"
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

    # utf-8-sig also accepts files saved with a byte order mark (e.g. by Notepad)
    with open(args.path, encoding="utf-8-sig") as fh:
        result = process_invoice_json(fh.read())
    print(export_invoice(result, args.format))


if __name__ == "__main__":
    main()
