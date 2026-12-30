"""The two invoice types, the issue type, and the request and response bodies.

`ExtractedInvoice` holds what was read, all as text. `Invoice` holds the same values once they
are clean and typed. With two types, one missing value does not lose all the others.
"""

import re
from datetime import date
from decimal import Decimal
from typing import Annotated, Literal

from pydantic import (
    AfterValidator,
    BaseModel,
    BeforeValidator,
    Field,
    StringConstraints,
    field_validator,
)

MAX_TEXT_LENGTH = 20_000
MAX_LIST_LENGTH = 500

# Plain digits, thousands commas or lakh commas, then an optional decimal point.
_AMOUNT = re.compile(r"-?(\d+|\d{1,3}(,\d{3})+|\d{1,2}(,\d{2})*,\d{3})(\.\d+)?")


def clean_amount(value: object) -> object:
    """Remove spaces and thousands commas. Refuse floats and any other way of writing a number.

    Removing every comma would read "108,00" as 10800, and the sums could still agree.
    """
    if isinstance(value, float):
        raise ValueError("send amounts as strings, not floats")
    if not isinstance(value, str):
        return value
    digits = value.replace(" ", "")
    if not _AMOUNT.fullmatch(digits):
        raise ValueError("not an amount written like 1,250.00")
    return digits.replace(",", "")


Money = Annotated[Decimal, BeforeValidator(clean_amount), Field(max_digits=12, decimal_places=2)]
# max_digits keeps a huge quantity from overflowing the line calculation.
Quantity = Annotated[Decimal, BeforeValidator(clean_amount), Field(gt=0, max_digits=12)]
Text = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1)]


def _blank_is_missing(value: object) -> object:
    """Some models answer "" instead of null for a value that is not printed."""
    return None if isinstance(value, str) and not value.strip() else value


OptionalText = Annotated[Text | None, BeforeValidator(_blank_is_missing)]


class ExtractedLine(BaseModel):
    """One line of the invoice, as printed."""

    # No defaults anywhere here: structured output needs every field to be required.
    description: str | None
    quantity: str | None
    unit_price: str | None
    amount: str | None


class ExtractedAmount(BaseModel):
    """One printed tax, discount or charge."""

    label: str | None
    amount: str | None


class OtherField(BaseModel):
    """A printed value that has no field of its own."""

    label: str
    value: str


class ExtractedInvoice(BaseModel):
    """Values copied from one invoice, exactly as printed. Null when not printed."""

    supplier_name: str | None
    invoice_number: str | None
    issue_date: str | None = Field(description="YYYY-MM-DD")
    due_date: str | None = Field(description="YYYY-MM-DD")
    currency: str | None
    line_items: list[ExtractedLine]
    subtotal: str | None = Field(
        description="The amount before tax, for example Subtotal or Taxable Amount."
    )
    taxes: list[ExtractedAmount] = Field(
        description="One entry for each printed tax line, for example VAT, GST, CGST or Sales Tax. "
        "Leave out a line that only adds up other tax lines. Empty when no tax is printed."
    )
    total: str | None = Field(
        description="The invoice total with tax, for example Total, Grand Total or Net Payable. "
        "If a Total and an Amount Due are both printed, use the Total."
    )
    discounts: list[ExtractedAmount] = Field(
        description="One entry for each printed discount on the whole invoice. Empty when none."
    )
    charges: list[ExtractedAmount] = Field(
        description="Amounts added to the total besides tax, for example Shipping, Handling, Tip "
        "or Rounding. Never repeat a line item. Empty when none."
    )
    other_fields: list[OtherField] = Field(
        description="Every other labelled value printed on the invoice, for example Patient Name, "
        "Reference or Amount Due. The label and the value exactly as printed. "
        "Include the supplier's address, with the label Address, even when it has no label. "
        "Do not repeat a value that has its own field."
    )


class LineItem(BaseModel):
    # Invoices differ: a labour line often prints only a description and an amount.
    description: OptionalText = None
    quantity: Quantity | None = None
    unit_price: Money | None = None
    amount: Money

    @field_validator("quantity", "unit_price", mode="before")
    @classmethod
    def blank_number(cls, value: object) -> object:
        return _blank_is_missing(value)


class AmountLine(BaseModel):
    label: OptionalText = None
    amount: Money


class Invoice(BaseModel):
    schema_version: Literal["invoice-v2"] = "invoice-v2"
    # Not printed is not a problem, printed in a wrong form is. Only the total must be there.
    supplier_name: OptionalText = None
    invoice_number: OptionalText = None  # text, so that 000417 keeps its zeros
    issue_date: date | None = None
    due_date: date | None = None
    currency: OptionalText = None  # as printed: a code such as USD, or a symbol
    line_items: list[LineItem]
    subtotal: Money | None = None
    taxes: list[AmountLine]
    total: Money
    discounts: list[AmountLine]
    charges: list[AmountLine]
    other_fields: list[OtherField]

    @field_validator("issue_date", "due_date", "subtotal", mode="before")
    @classmethod
    def blank_value(cls, value: object) -> object:
        return _blank_is_missing(value)

    @field_validator("currency", mode="before")
    @classmethod
    def upper_currency(cls, value: object) -> object:
        # Only a three letter code is upper-cased: "Rs." stays as printed.
        if isinstance(value, str) and re.fullmatch(r"\s*[A-Za-z]{3}\s*", value):
            return value.upper()
        return value


class Issue(BaseModel):
    rule: Literal["schema", "line_amount", "subtotal", "total", "dates", "not_in_text"]
    field: str
    message: str


def _not_blank(value: str) -> str:
    if not value.strip():
        raise ValueError("text must not be blank")
    return value


InvoiceText = Annotated[
    str, Field(min_length=1, max_length=MAX_TEXT_LENGTH), AfterValidator(_not_blank)
]


class ExtractRequest(BaseModel):
    text: InvoiceText


class CheckRequest(BaseModel):
    extracted: ExtractedInvoice
    text: InvoiceText | None = None

    # Limited here and not on ExtractedInvoice, which is also the schema sent to the model.
    @field_validator("extracted")
    @classmethod
    def lists_are_short(cls, value: ExtractedInvoice) -> ExtractedInvoice:
        for name, entries in value:
            if isinstance(entries, list) and len(entries) > MAX_LIST_LENGTH:
                raise ValueError(f"{name} has more than {MAX_LIST_LENGTH} entries")
        return value


class SamplesResponse(BaseModel):
    samples: list[str]


class CheckResponse(BaseModel):
    status: Literal["passed", "needs_review"]
    extracted: ExtractedInvoice
    invoice: Invoice | None
    issues: list[Issue]


class PdfCheckResponse(CheckResponse):
    text: str  # what was read from the PDF, so that a person can compare and use /check
