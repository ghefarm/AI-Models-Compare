from invoice_processor import process_invoice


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
