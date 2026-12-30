"""The checks on an invoice. Plain Python: no model and no web code."""

import re
from decimal import ROUND_HALF_UP, Decimal

from pydantic import ValidationError

from app.schemas.invoice import CheckResponse, ExtractedInvoice, Invoice, Issue

CENT = Decimal("0.01")

# Every number in a text. Letters may touch it, as in USD108.00 or 19.20EUR.
# A comma counts only as a thousands or lakh separator, so that "3,78" is not read as 378.
_NUMBER = re.compile(
    r"(?<!\d)(?<!\d[.,])"  # not the tail of a longer number; "Rs." before it is fine
    r"(?:\d{1,3}(?:,\d{3})+|\d{1,2}(?:,\d{2})*,\d{3}|\d+)"
    r"(?:\.\d+)?"
    r"(?!\d|,\d)"
)
# An extra value that is written as money, such as 200.00. Reference numbers have no point.
_MONEY_VALUE = re.compile(r"\d[\d,]*\.\d+")


def check_invoice(
    extracted: ExtractedInvoice, text: str | None, tolerance: Decimal
) -> CheckResponse:
    """Type the values, then run every rule. `not_in_text` needs the invoice text."""
    try:
        invoice = Invoice.model_validate(extracted.model_dump())
    except ValidationError as error:
        invoice, issues = None, _schema_issues(error)
    else:
        issues = check_rules(invoice, tolerance)
        if text is not None:
            issues += _not_in_text(invoice, text)
    status = "needs_review" if issues else "passed"
    return CheckResponse(status=status, extracted=extracted, invoice=invoice, issues=issues)


def check_rules(invoice: Invoice, tolerance: Decimal) -> list[Issue]:
    """The sums and the dates. All problems are collected."""
    issues = []
    for index, line in enumerate(invoice.line_items):
        if line.quantity is None or line.unit_price is None:
            continue
        expected = (line.quantity * line.unit_price).quantize(CENT, ROUND_HALF_UP)
        if abs(expected - line.amount) > tolerance:
            message = f"{line.quantity} x {line.unit_price} = {expected}, extracted {line.amount}"
            issues.append(
                Issue(rule="line_amount", field=f"line_items[{index}].amount", message=message)
            )

    issues += _sum_issues(invoice, tolerance)
    if invoice.issue_date and invoice.due_date and invoice.due_date < invoice.issue_date:
        issues.append(
            Issue(rule="dates", field="due_date", message="due date is before issue date")
        )
    return issues


def _sum_issues(invoice: Invoice, tolerance: Decimal) -> list[Issue]:
    """The subtotal and total rules. Invoices lay these out differently, so more than one
    honest layout is accepted."""

    def close(first: Decimal, second: Decimal) -> bool:
        return abs(first - second) <= tolerance

    issues = []
    subtotal = invoice.subtotal
    lines = sum((line.amount for line in invoice.line_items), Decimal(0))
    has_lines = bool(invoice.line_items)
    # A discount may be printed with or without a minus sign.
    discounts = [abs(item.amount) for item in invoice.discounts]
    discount = sum(discounts, Decimal(0))
    discounted = None  # True when the subtotal already has the discounts taken off

    if subtotal is not None and has_lines:
        discounted = bool(discounts) and close(lines - discount, subtotal)
        if not discounted and not close(lines, subtotal):
            message = f"line items sum to {lines}, extracted {subtotal}"
            issues.append(Issue(rule="subtotal", field="subtotal", message=message))

    base = subtotal if subtotal is not None else lines if has_lines else None
    if base is None:
        return issues

    taxes = [tax.amount for tax in invoice.taxes]
    charges = [item.amount for item in invoice.charges]
    taken = [] if discounted else discounts
    before_tax = base - sum(taken, Decimal(0)) + sum(charges, Decimal(0))
    expected = before_tax + sum(taxes, Decimal(0))
    accepted = [expected]
    if subtotal is None:
        accepted.append(before_tax)  # the tax is already in the prices
    elif not has_lines:
        accepted.append(expected + discount)  # no lines to show which form the subtotal is
    if not any(close(value, invoice.total) for value in accepted):
        added = str(base) + "".join(f" - {value}" for value in taken)
        added += "".join(f" + {value}" for value in [*taxes, *charges])
        plain = not (taken or taxes or charges)
        added = f"{added} with no tax" if plain else f"{added} = {expected}"
        message = f"{added}, extracted {invoice.total}"
        issues.append(Issue(rule="total", field="total", message=message))
    return issues


def _schema_issues(error: ValidationError) -> list[Issue]:
    return [
        Issue(
            rule="schema",
            field=_field_path(found["loc"]),
            message="missing" if found["input"] is None else found["msg"],
        )
        for found in error.errors()
    ]


def _field_path(location: tuple[int | str, ...]) -> str:
    """('line_items', 0, 'amount') as line_items[0].amount."""
    path = ""
    for part in location:
        path += f"[{part}]" if isinstance(part, int) else f".{part}"
    return path.removeprefix(".")


def _not_in_text(invoice: Invoice, text: str) -> list[Issue]:
    """A model can quietly correct a wrong number. The corrected one is not printed anywhere."""
    numbers = {Decimal(found.replace(",", "")) for found in _NUMBER.findall(text)}
    words = [("supplier_name", invoice.supplier_name), ("invoice_number", invoice.invoice_number)]
    amounts_as_text = []
    for index, other in enumerate(invoice.other_fields):
        found = _MONEY_VALUE.fullmatch(other.value.strip())
        (amounts_as_text if found else words).append((f"other_fields[{index}].value", other.value))
    amounts = [("subtotal", invoice.subtotal), ("total", invoice.total)]
    amounts += [(f"taxes[{index}].amount", tax.amount) for index, tax in enumerate(invoice.taxes)]
    amounts += [
        (f"line_items[{index}].amount", line.amount)
        for index, line in enumerate(invoice.line_items)
    ]
    for name, entries in (("discounts", invoice.discounts), ("charges", invoice.charges)):
        amounts += [(f"{name}[{index}].amount", item.amount) for index, item in enumerate(entries)]
    flat = " ".join(text.split())  # once, not for every value
    missing = [(field, value) for field, value in words if value and not _is_printed(value, flat)]
    # OCR can leave out a space, as in GBP200.00, so money is looked up as a number.
    missing += [
        (field, value)
        for field, value in amounts_as_text
        if Decimal(value.strip().replace(",", "")) not in numbers
    ]
    # The search finds no minus sign, so a negative amount is looked up without it.
    missing += [
        (field, value)
        for field, value in amounts
        if value is not None and abs(value) not in numbers
    ]
    return [
        Issue(
            rule="not_in_text",
            field=field,
            message=f"{value} is not printed in the invoice text",
        )
        for field, value in missing
    ]


def _is_printed(value: str, flat_text: str) -> bool:
    """Whole words only, ignoring case and extra spaces: 417 is not printed in 000417."""
    wanted = re.escape(" ".join(value.split()))
    return re.search(rf"(?<!\w){wanted}(?!\w)", flat_text, re.IGNORECASE) is not None
