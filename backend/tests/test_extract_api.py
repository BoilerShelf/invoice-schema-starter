"""POST /invoices/extract and the sample routes."""

import pytest

from app.routers.dependencies import get_model_builder
from tests.builders import changed, copy_of, sample_text
from tests.fakes import FakeModel
from tests.test_rules import SAMPLE_RESULTS

EXTRACT = "/api/v1/invoices/extract"
SAMPLES = "/api/v1/samples"


def use(app, reply) -> None:
    app.dependency_overrides[get_model_builder] = lambda: lambda: FakeModel(reply=reply)


def rules_and_fields(result: dict) -> list[tuple[str, str]]:
    return [(issue["rule"], issue["field"]) for issue in result["issues"]]


@pytest.mark.parametrize("name, expected", SAMPLE_RESULTS.items())
def test_each_sample_gives_exactly_its_result(app, client, name, expected):
    use(app, copy_of(name))
    reply = client.post(f"{SAMPLES}/{name}/extract")
    assert reply.status_code == 200
    assert rules_and_fields(reply.json()) == expected


def test_extract_checks_what_the_model_read(app, client):
    use(app, changed(copy_of("total-wrong"), total="378.00"))
    result = client.post(EXTRACT, json={"text": sample_text("total-wrong")}).json()
    assert result["status"] == "needs_review"
    assert rules_and_fields(result) == [("not_in_text", "total")]


def test_a_model_error_has_the_common_shape(app, client):
    use(app, ValueError("boom"))
    reply = client.post(EXTRACT, json={"text": "an invoice"})
    assert reply.status_code == 502
    assert reply.json()["error"]["code"] == "PROVIDER_ERROR"


def test_the_samples_are_listed(client):
    assert client.get(SAMPLES).json() == {"samples": sorted(SAMPLE_RESULTS)}


@pytest.mark.parametrize(
    "url, body", [(EXTRACT, {"text": "x"}), (f"{SAMPLES}/clean/extract", None)]
)
def test_without_a_key_the_error_names_the_variable(client, url, body):
    reply = client.post(url, json=body)
    assert reply.status_code == 400
    assert reply.json()["error"]["code"] == "PROVIDER_KEY_MISSING"
    assert "OPENAI_API_KEY" in reply.json()["error"]["message"]


@pytest.mark.parametrize(
    "body", [{}, {"text": ""}, {"text": "  \n "}, {"text": "x" * 20_001}, {"text": 5}]
)
def test_bad_text_is_a_422_even_without_a_key(client, body):
    reply = client.post(EXTRACT, json=body)
    assert reply.status_code == 422
    assert reply.json()["error"]["code"] == "VALIDATION_ERROR"
    assert len(reply.json()["error"]["details"]["fields"]) == 1


@pytest.mark.parametrize("name", ["missing", "clean.txt", "..%5Cmain"])
def test_an_unknown_sample_is_a_404_even_without_a_key(client, name):
    reply = client.post(f"{SAMPLES}/{name}/extract")
    assert reply.status_code == 404
    assert reply.json()["error"]["code"] == "SAMPLE_NOT_FOUND"
