"""POST /api/v1/invoices/check. No key is set anywhere in these tests."""

import pytest

from tests.builders import changed, copy_of, sample_text

URL = "/api/v1/invoices/check"


def body(extracted, text: str | None = None) -> dict:
    return {"extracted": extracted.model_dump(), **({"text": text} if text else {})}


def test_a_wrong_total_needs_review_and_money_is_text(client):
    reply = client.post(URL, json=body(copy_of("total-wrong"), sample_text("total-wrong")))
    assert reply.status_code == 200
    result = reply.json()
    assert result["status"] == "needs_review"
    assert result["issues"] == [
        {"rule": "total", "field": "total", "message": "350.00 + 28.00 = 378.00, extracted 387.00"}
    ]
    assert result["invoice"]["total"] == "387.00"
    assert result["extracted"]["total"] == "387.00"


def test_the_corrected_total_passes_without_the_text(client):
    corrected = changed(copy_of("total-wrong"), total="378.00")
    assert client.post(URL, json=body(corrected)).json()["status"] == "passed"


def test_the_corrected_total_is_not_printed_in_the_text(client):
    corrected = changed(copy_of("total-wrong"), total="378.00")
    result = client.post(URL, json=body(corrected, sample_text("total-wrong"))).json()
    assert [issue["rule"] for issue in result["issues"]] == ["not_in_text"]


def test_a_fix_that_breaks_another_rule_shows_the_new_problem(client):
    worse = changed(copy_of("total-wrong"), subtotal="359.00")
    result = client.post(URL, json=body(worse)).json()
    assert [issue["rule"] for issue in result["issues"]] == ["subtotal"]


def test_a_schema_problem_returns_no_invoice(client):
    result = client.post(URL, json=body(copy_of("total-missing"))).json()
    assert result["invoice"] is None
    assert result["issues"] == [{"rule": "schema", "field": "total", "message": "missing"}]


@pytest.mark.parametrize(
    "request_body",
    [
        {},
        {"extracted": {"total": "1.00"}},
        {"extracted": {**copy_of("clean").model_dump(), "total": 108.0}},
        {"extracted": copy_of("clean").model_dump(), "text": "  "},
    ],
)
def test_a_bad_body_is_a_422_in_the_common_shape(client, request_body):
    reply = client.post(URL, json=request_body)
    assert reply.status_code == 422
    assert reply.json()["error"]["code"] == "VALIDATION_ERROR"


@pytest.mark.parametrize("field", ["line_items", "taxes", "discounts", "charges", "other_fields"])
def test_a_very_long_list_is_refused(client, field):
    entry = {"label": "a", "value": "b", "amount": "1.00", "description": "c"}
    entry |= {"quantity": "1", "unit_price": "1.00"}
    values = {**copy_of("clean").model_dump(), field: [entry] * 501}
    reply = client.post(URL, json={"extracted": values})
    assert reply.status_code == 422
    assert reply.json()["error"]["code"] == "VALIDATION_ERROR"
