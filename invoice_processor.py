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

VAT_RATE = 0.19

# Discount codes in percent
DISCOUNT_CODES = {
    "WINTER10": 10,
    "LOYALTY5": 5,
    "SUMMER25": None,  # campaign ended
}


def load_invoice(json_text):
    """Load an invoice from a JSON string."""
    return json.loads(json_text)


def calculate_line_total(item):
    """Calculate the amount of a line item (quantity x unit price)."""
    return round(item["quantity"] * item["unit_price"], 2)


def calculate_discount(subtotal, discount_code=None):
    """Calculate the discount amount for a discount code."""
    if not discount_code:
        return 0.0
    percent = DISCOUNT_CODES.get(discount_code.strip().upper())
    return round(subtotal * percent / 100, 2)


def process_invoice(invoice):
    """Process an invoice (dict) and return all amounts."""
    items = []
    for item in invoice.get("items", []):
        items.append(
            {
                "description": item.get("description", ""),
                "quantity": item["quantity"],
                "unit_price": item["unit_price"],
                "line_total": calculate_line_total(item),
            }
        )

    subtotal = sum(pos["line_total"] for pos in items)
    discount = calculate_discount(subtotal, invoice.get("discount_code"))
    net = round(subtotal - discount, 2)
    vat = round(net * VAT_RATE, 2)
    total = round(net + vat, 2)

    return {
        "invoice_id": invoice.get("invoice_id", ""),
        "customer": invoice.get("customer", ""),
        "date": invoice.get("date", ""),
        "items": items,
        "subtotal": round(subtotal, 2),
        "discount_code": invoice.get("discount_code"),
        "discount": discount,
        "discount_percent": round(discount / subtotal * 100, 2),
        "net": net,
        "vat": vat,
        "total": total,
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
        return f"{value:.2f}".replace(".", ",")

    lines = [f"INV;{data['invoice_id']};{data['customer']};{data['date']}"]
    for pos in data["items"]:
        lines.append(
            f"POS;{pos['description']};{pos['quantity']};"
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
