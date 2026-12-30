from decimal import Decimal

import pytest

from app.schemas.invoice import CheckResponse, ExtractedInvoice
from app.services.rules import check_invoice
from tests.builders import changed, changed_line, copy_of, sample_text

TOLERANCE = Decimal("0.01")

SAMPLE_RESULTS = {
    "clean": [],
    "clean-large-amounts": [],
    "line-amount-wrong": [("line_amount", "line_items[0].amount")],
    "subtotal-wrong": [("subtotal", "subtotal")],
    "total-wrong": [("total", "total")],
    "dates-wrong": [("dates", "due_date")],
    "total-missing": [("schema", "total")],
}


def check(extracted: ExtractedInvoice, text: str | None = None) -> CheckResponse:
    return check_invoice(extracted, text, TOLERANCE)


def found(result: CheckResponse) -> list[tuple[str, str]]:
    return [(issue.rule, issue.field) for issue in result.issues]


@pytest.mark.parametrize("name, expected", SAMPLE_RESULTS.items())
def test_each_sample_gives_exactly_its_result(name, expected):
    result = check(copy_of(name), sample_text(name))
    assert found(result) == expected
    assert result.status == ("needs_review" if expected else "passed")


@pytest.mark.parametrize(
    "extracted, expected, message",
    [
        (
            changed_line(copy_of("clean"), quantity="11"),
            ("line_amount", "line_items[0].amount"),
            "11 x 8.50 = 93.50, extracted 85.00",
        ),
        (
            changed(copy_of("clean"), subtotal="99.00", total="107.00"),
            ("subtotal", "subtotal"),
            "line items sum to 100.00, extracted 99.00",
        ),
        (
            changed(copy_of("clean"), total="110.00"),
            ("total", "total"),
            "100.00 + 8.00 = 108.00, extracted 110.00",
        ),
        (
            changed(copy_of("clean"), due_date="2026-11-02"),
            ("dates", "due_date"),
            "due date is before issue date",
        ),
    ],
)
def test_each_rule_reports_with_a_reason(extracted, expected, message):
    result = check(extracted)
    assert found(result) == [expected]
    assert result.issues[0].message == message


def test_all_problems_are_collected():
    result = check(changed(copy_of("clean"), subtotal="1.00", due_date="2026-01-01"))
    assert [issue.rule for issue in result.issues] == ["subtotal", "total", "dates"]


def test_after_a_schema_problem_no_other_rule_runs():
    broken = changed_line(copy_of("clean"), amount=None)
    broken = changed(broken, total="999.00", due_date="2026-01-01")
    result = check(broken, sample_text("clean"))
    assert found(result) == [("schema", "line_items[0].amount")]
    assert result.issues[0].message == "missing"
    assert result.invoice is None


def test_a_schema_problem_in_a_line_names_the_line():
    result = check(changed_line(copy_of("clean"), amount=None))
    assert found(result) == [("schema", "line_items[0].amount")]


def test_no_due_date_is_fine():
    assert check(changed(copy_of("clean"), due_date=None)).status == "passed"


@pytest.mark.parametrize("total, status", [("108.01", "passed"), ("108.02", "needs_review")])
def test_one_cent_is_accepted_and_two_are_not(total, status):
    assert check(changed(copy_of("clean"), total=total)).status == status


def test_a_line_is_rounded_half_up():
    values = changed_line(copy_of("clean"), quantity="0.5", unit_price="0.05", amount="0.03")
    assert ("line_amount", "line_items[0].amount") not in found(check(values))


def test_a_model_that_corrects_the_total_is_caught():
    corrected = changed(copy_of("total-wrong"), total="378.00")
    result = check(corrected, sample_text("total-wrong"))
    assert found(result) == [("not_in_text", "total")]


def test_without_the_text_the_same_values_pass():
    assert check(changed(copy_of("total-wrong"), total="378.00")).status == "passed"


@pytest.mark.parametrize(
    "field, value", [("invoice_number", "417"), ("supplier_name", "Northwind Trading")]
)
def test_lost_zeros_and_an_invented_supplier_are_caught(field, value):
    result = check(changed(copy_of("clean"), **{field: value}), sample_text("clean"))
    assert found(result) == [("not_in_text", field)]


def test_case_and_extra_spaces_do_not_matter():
    values = changed(copy_of("clean"), supplier_name="northwind   paper co.")
    assert check(values, sample_text("clean")).status == "passed"


@pytest.mark.parametrize("written", ["USD108.00", "108.00EUR", "$108.00", "108.00."])
def test_a_number_is_found_when_something_touches_it(written):
    text = sample_text("clean").replace("USD 108.00", written)
    assert check(copy_of("clean"), text).status == "passed"


def test_a_printed_negative_line_is_found():
    values = copy_of("clean").model_dump()
    discount = {"description": "Discount", "quantity": "1", "unit_price": "-10.00"}
    values["line_items"].append({**discount, "amount": "-10.00"})
    values |= {"subtotal": "90.00", "total": "98.00"}
    text = (
        sample_text("clean")
        .replace("\n\nSubtotal", "\nDiscount | 1 | -10.00 | -10.00\n\nSubtotal")
        .replace("USD 100.00", "USD 90.00")
        .replace("USD 108.00", "USD 98.00")
    )
    assert check(ExtractedInvoice.model_validate(values), text).issues == []


def taxes(*amounts: str) -> list[dict]:
    return [{"label": f"Tax {index}", "amount": value} for index, value in enumerate(amounts)]


def test_every_tax_is_added_to_the_subtotal():
    assert check(changed(copy_of("clean"), taxes=taxes("4.00", "4.00"))).status == "passed"
    result = check(changed(copy_of("clean"), taxes=taxes("4.00", "5.00")))
    assert result.issues[0].message == "100.00 + 4.00 + 5.00 = 109.00, extracted 108.00"


def test_no_tax_counts_as_zero():
    assert check(changed(copy_of("clean"), taxes=[], total="100.00")).status == "passed"
    result = check(changed(copy_of("clean"), taxes=[]))
    assert result.issues[0].message == "100.00 with no tax, extracted 108.00"


def test_a_tax_line_without_an_amount_is_reported():
    broken = changed(copy_of("clean"), taxes=[{"label": "Tax", "amount": None}])
    assert found(check(broken)) == [("schema", "taxes[0].amount")]


@pytest.mark.parametrize("missing", [None, "", "  "])
def test_a_missing_optional_value_is_not_a_problem(missing):
    names = ("supplier_name", "invoice_number", "issue_date", "due_date", "currency")
    result = check(changed(copy_of("clean"), **dict.fromkeys(names, missing)), sample_text("clean"))
    assert result.issues == []


def test_other_fields_must_be_printed_in_the_text():
    printed = {"label": "Address", "value": "12 Example Street, Sampletown"}
    invented = {"label": "Patient Name", "value": "Ali Khan"}
    result = check(
        changed(copy_of("clean"), other_fields=[printed, invented]), sample_text("clean")
    )
    assert found(result) == [("not_in_text", "other_fields[1].value")]


def test_an_invented_tax_is_caught():
    values = changed(copy_of("clean"), taxes=taxes("2.50", "5.50"))
    result = check(values, sample_text("clean"))
    assert found(result) == [("not_in_text", "taxes[0].amount"), ("not_in_text", "taxes[1].amount")]


@pytest.mark.parametrize(
    "value, status", [("200.00", "passed"), ("201.00", "needs_review"), ("17", "needs_review")]
)
def test_extra_money_may_touch_letters_but_a_reference_may_not(value, status):
    text = sample_text("clean") + "\nAmount Due: GBP200.00\nRef: HB0017"
    values = changed(copy_of("clean"), other_fields=[{"label": "x", "value": value}])
    assert check(values, text).status == status


@pytest.mark.parametrize("written", ["Rs.108.00", "$.108.00", "Total.....108.00"])
def test_a_dot_before_an_amount_does_not_hide_it(written):
    text = sample_text("clean").replace("USD 108.00", written)
    assert check(copy_of("clean"), text).status == "passed"


@pytest.mark.parametrize("stray", ["3,78", "3,7800", "1.378", "1,378"])
def test_part_of_another_number_is_not_a_printed_amount(stray):
    corrected = changed(copy_of("total-wrong"), total="378.00")
    result = check(corrected, sample_text("total-wrong") + f"Ref: {stray}\n")
    assert found(result) == [("not_in_text", "total")]


def test_a_decimal_comma_is_not_read_as_a_whole_number():
    text = sample_text("clean").replace("USD 108.00", "USD 108,00")
    assert found(check(copy_of("clean"), text)) == [("not_in_text", "total")]


@pytest.mark.parametrize(
    "written, total", [("1,00,000.00", "100000.00"), ("12,34,567.00", "1234567.00")]
)
def test_lakh_grouping_in_the_text_is_read(written, total):
    line = {"description": "Item", "quantity": "1", "unit_price": total, "amount": total}
    values = changed(copy_of("clean"), line_items=[line], subtotal=total, taxes=[], total=total)
    text = f"Northwind Paper Co.\n000417\nTotal: INR {written}"
    assert check(values, text).issues == []


def test_an_invoice_without_a_subtotal_is_checked_from_its_lines():
    values = changed(copy_of("clean"), subtotal=None)
    assert check(values, sample_text("clean")).issues == []
    wrong = check(changed(values, total="110.00"))
    assert found(wrong) == [("total", "total")]
    assert wrong.issues[0].message == "100.00 + 8.00 = 108.00, extracted 110.00"


@pytest.mark.parametrize("field", ["quantity", "unit_price", "description"])
def test_a_line_may_print_only_some_of_its_values(field):
    assert check(changed_line(copy_of("clean"), **{field: None}), sample_text("clean")).issues == []


def test_an_invoice_with_only_a_total_passes():
    values = changed(copy_of("clean"), line_items=[], subtotal=None, taxes=[])
    assert check(values, sample_text("clean")).issues == []


@pytest.mark.parametrize("printed", ["$", "\u20ac", "Rs."])
def test_a_currency_may_be_printed_as_a_symbol(printed):
    result = check(changed(copy_of("clean"), currency=printed))
    assert result.issues == []
    assert result.invoice.currency == printed


def extra(amount: str) -> list[dict]:
    return [{"label": "x", "amount": amount}]


@pytest.mark.parametrize("discount", ["10.00", "-10.00"])
def test_a_discount_and_shipping_are_part_of_the_total(discount):
    values = changed(copy_of("clean"), discounts=extra(discount), charges=extra("5.00"))
    assert check(changed(values, total="103.00")).issues == []
    wrong = check(changed(values, total="108.00"))
    assert found(wrong) == [("total", "total")]
    assert wrong.issues[0].message == "100.00 - 10.00 + 8.00 + 5.00 = 103.00, extracted 108.00"


def test_a_discount_already_in_the_subtotal_is_not_taken_twice():
    values = changed(copy_of("clean"), discounts=extra("10.00"), subtotal="90.00", total="98.00")
    assert check(values).issues == []
    assert found(check(changed(values, total="88.00"))) == [("total", "total")]


@pytest.mark.parametrize("subtotal", ["100.00", "90.00"])
def test_without_lines_either_form_of_subtotal_is_accepted(subtotal):
    total = "98.00"
    values = changed(
        copy_of("clean"), line_items=[], subtotal=subtotal, discounts=extra("10.00"), total=total
    )
    assert check(values).issues == []


def test_tax_may_already_be_in_the_prices_when_there_is_no_subtotal():
    included = changed(copy_of("clean"), subtotal=None, total="100.00")
    assert check(included).issues == []
    assert found(check(changed(included, total="101.00"))) == [("total", "total")]


def test_with_a_subtotal_the_tax_must_be_added():
    assert found(check(changed(copy_of("clean"), total="100.00"))) == [("total", "total")]


@pytest.mark.parametrize("field", ["discounts", "charges"])
def test_an_invented_discount_or_charge_is_caught(field):
    result = check(changed(copy_of("clean"), **{field: extra("3.33")}), sample_text("clean"))
    assert ("not_in_text", f"{field}[0].amount") in found(result)
