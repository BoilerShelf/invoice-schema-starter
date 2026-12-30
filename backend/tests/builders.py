"""Builds the values the tests work with. `copy_of` stands in for a model that copies exactly."""

import re
from pathlib import Path

from app.schemas.invoice import ExtractedInvoice

SAMPLES = Path(__file__).resolve().parents[1] / "samples"


def sample_text(name: str) -> str:
    return (SAMPLES / f"{name}.txt").read_text(encoding="utf-8")


def copy_of(name: str) -> ExtractedInvoice:
    """Every value of a sample, copied as printed, with amounts as numbers only."""
    text = sample_text(name)

    def labelled(label: str) -> str | None:
        found = re.search(rf"^{label}: (.+)$", text, re.MULTILINE)
        return found.group(1) if found else None

    def amount(label: str) -> str | None:
        value = labelled(label)
        return value.split()[-1] if value else None

    rows = text.split("Amount\n")[1].split("\n\n")[0].splitlines()
    names = ("description", "quantity", "unit_price", "amount")
    return ExtractedInvoice(
        supplier_name=text.splitlines()[0],
        invoice_number=labelled("Invoice number"),
        issue_date=labelled("Issue date"),
        due_date=labelled("Due date"),
        currency=labelled("Subtotal").split()[0],
        line_items=[dict(zip(names, row.split(" | "), strict=True)) for row in rows],
        subtotal=amount("Subtotal"),
        taxes=[{"label": "Tax", "amount": amount("Tax")}],
        total=amount("Total"),
        discounts=[],
        charges=[],
        other_fields=[],
    )


def changed(extracted: ExtractedInvoice, **values: object) -> ExtractedInvoice:
    return ExtractedInvoice.model_validate({**extracted.model_dump(), **values})


def changed_line(extracted: ExtractedInvoice, **values: object) -> ExtractedInvoice:
    """The same invoice with the first line changed."""
    first, *rest = extracted.model_dump()["line_items"]
    return changed(extracted, line_items=[{**first, **values}, *rest])
