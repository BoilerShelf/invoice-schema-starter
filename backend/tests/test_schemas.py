import json

import pytest
from pydantic import ValidationError

from app.schemas.invoice import CheckRequest, ExtractedInvoice, ExtractRequest, Invoice
from tests.builders import changed, changed_line, copy_of


def invoice(extracted: ExtractedInvoice) -> Invoice:
    return Invoice.model_validate(extracted.model_dump())


def failing_fields(extracted: ExtractedInvoice) -> list[tuple]:
    with pytest.raises(ValidationError) as error:
        invoice(extracted)
    return [e["loc"] for e in error.value.errors()]


@pytest.mark.parametrize(
    "written, read",
    [
        ("1,250.00", "1250.00"),
        ("1 250.00", "1250.00"),
        ("1250", "1250"),
        ("1,00,000.00", "100000.00"),
    ],
)
def test_an_amount_with_separators_is_read(written, read):
    assert str(invoice(changed(copy_of("clean"), total=written)).total) == read


@pytest.mark.parametrize("written", ["108,00", "1.080,00", "1e3", "NaN", "USD 108.00", "12,50.00"])
def test_any_other_way_of_writing_an_amount_is_refused(written):
    assert failing_fields(changed(copy_of("clean"), total=written)) == [("total",)]


@pytest.mark.parametrize("quantity", ["1e30", "9" * 30, "0", "-1"])
def test_a_huge_or_impossible_quantity_is_refused(quantity):
    fields = failing_fields(changed_line(copy_of("clean"), quantity=quantity))
    assert fields == [("line_items", 0, "quantity")]


def test_only_spaces_is_not_a_value():
    assert invoice(changed(copy_of("clean"), supplier_name="   ")).supplier_name is None
    checked = invoice(changed_line(copy_of("clean"), description="  "))
    assert checked.line_items[0].description is None


def test_the_invoice_number_keeps_its_zeros_and_the_currency_is_upper_case():
    checked = invoice(changed(copy_of("clean"), currency=" usd "))
    assert checked.invoice_number == "000417"
    assert checked.currency == "USD"
    assert checked.schema_version == "invoice-v2"


def test_money_goes_to_json_as_text_and_back_without_change():
    first = invoice(copy_of("clean-large-amounts"))
    sent = json.loads(json.dumps(first.model_dump(mode="json")))
    assert isinstance(sent["total"], str)
    assert Invoice.model_validate(sent) == first


def test_a_number_where_text_is_expected_is_refused():
    values = {**copy_of("clean").model_dump(), "total": 108.0}
    with pytest.raises(ValidationError):
        CheckRequest(extracted=values)


def test_every_extracted_field_is_required():
    schema = ExtractedInvoice.model_json_schema()
    assert set(schema["required"]) == set(schema["properties"])


@pytest.mark.parametrize("text", ["", "   \n", "x" * 20_001])
def test_empty_blank_and_too_long_text_is_refused(text):
    with pytest.raises(ValidationError):
        ExtractRequest(text=text)
